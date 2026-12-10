"""D7 independent numerical oracles, calendar gaps and immutable offline builds."""
from copy import deepcopy
from fractions import Fraction
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from drift_data.normalization.daily import (PRICE_METHOD,calculate_return,daily_prices,returns,aligned_pair,
                                            validate_daily_report,DAILY_PRICE_CONTRACT,RETURN_CONTRACT,counts)
from drift_data.normalization.contracts import DAILY_CONTRACT
from drift_data.normalization.daily_run import derive
from drift_data.normalization.run import normalize
from drift_data.normalization.artifacts import read
from drift_data.normalization.parquet import parquet_rows
from drift_data.schemas import ContractError
from drift_data.storage.store import Store,StorageError,canonical,digest

ID='a'*64
DAYS=['2026-11-16','2026-11-17','2026-11-18','2026-11-19','2026-11-20']
SESSIONS=[{'session_date':day,'previous_session':DAYS[i-1] if i else None,
           'next_session':DAYS[i+1] if i+1<len(DAYS) else None} for i,day in enumerate(DAYS)]
REF={'snapshot_id':'b'*32,'partition_id':'fetch','page_index':1,'json_pointer':'/results/0','content_hash':'c'*64}

def bar(symbol,day,close='100',**kw):
    row={'instrument_id':symbol,'source_timestamp':day+'T05:00:00.000000Z','endpoint_contract_id':DAILY_CONTRACT,
         'adjusted':False,'open':close,'high':close,'low':close,'close':close,'volume':'1000','source_refs':[REF]}
    row.update(kw);return row

def fixture(closes=('100','105','108','110','112')):
    bars=[bar(s,d,c) for s in ('XOM','XLE') for d,c in zip(DAYS,closes) if c is not None]
    prices=daily_prices(ID,SESSIONS,bars)
    effects=[{'instrument_id':s,'session_date':r['session_date'],'previous_session':r['previous_session'],
              'actions_valid':True,'reasons':[],'split_factor':'1','cash_per_prior_share':'0',
              'action_keys':[],'payment_metadata_ready':True} for s in ('XOM','XLE') for r in SESSIONS]
    instruments=[{'instrument_id':s,'identity_verified':True} for s in ('XOM','XLE')]
    return bars,prices,effects,instruments

def effect_for(effects,day,symbol='XOM'):
    return next(r for r in effects if r['instrument_id']==symbol and r['session_date']==day)

def row_for(rows,day,symbol='XOM'):
    return next(r for r in rows if r.get('instrument_id',symbol)==symbol and r['session_date']==day)

class DailyReturnTests(unittest.TestCase):
    def assertClose(self,a,b):self.assertTrue(math.isclose(a,b,abs_tol=1e-12,rel_tol=1e-10),(a,b))

    def test_independent_split_cash_and_combined_oracles(self):
        for previous,current,k,cash,pr,tr in [('100','50','2','0',0,0),('50','100','0.5','0',0,0),
                                            ('100','99','1','1',-.01,0),('100','49.5','2','1',-.01,0),
                                            ('100','110','1','2',.10,.12)]:
            price,total,gross=calculate_return(previous,current,k,cash)
            self.assertClose(price,pr);self.assertClose(total,tr)
            self.assertEqual(gross,(Fraction(k)*Fraction(current)+Fraction(cash))/Fraction(previous))

    def test_invalid_units_and_float_inputs_fail_closed(self):
        for args in [('0','1','1','0'),('1','-1','1','0'),('1','1','0','0'),('1','1','1','-1'),
                     ('1','NaN','1','0'),('1','1e16','1','0'),('1',1.1,'1','0')]:
            with self.assertRaises(ContractError):calculate_return(*args)

    def test_daily_references_keep_exact_values_and_cannot_use_minute_bars(self):
        bars,prices,_,_=fixture()
        self.assertEqual(len(prices),10);self.assertTrue(all(r['price_method']==PRICE_METHOD for r in prices))
        self.assertTrue(all(r['historical_availability']=='unknown' for r in prices))
        self.assertEqual(prices[0]['source_refs'],[REF])
        minute=bar('XOM',DAYS[0],endpoint_contract_id='aggregates-minute-v2')
        empty=daily_prices(ID,SESSIONS,[minute])
        self.assertTrue(all(r['close'] is None for r in empty))
        self.assertEqual(daily_prices(ID,SESSIONS,list(reversed(bars))),prices)

    def test_duplicate_conflicts_adjusted_and_bad_values_are_explicit(self):
        for extra,reason in [(bar('XOM',DAYS[0],'101'),'duplicate_conflict'),
                             (bar('XOM',DAYS[0],adjusted=True),'adjustment_mismatch'),
                             (bar('XOM',DAYS[0],volume='-1'),'invalid_volume'),
                             (bar('XOM',DAYS[0],low='110'),'invalid_price')]:
            rows=daily_prices(ID,SESSIONS,[bar('XOM',DAYS[0]),extra])
            self.assertIn(reason,rows[0]['reasons']);self.assertIsNone(rows[0]['close'])
        identical=daily_prices(ID,SESSIONS,[bar('XOM',DAYS[0]),bar('XOM',DAYS[0])])
        self.assertEqual(identical[0]['close'],'100');self.assertEqual(identical[0]['source_refs'],[REF])

    def test_initial_seed_and_exact_gross_index_compounding(self):
        _,p,e,i=fixture();rows=returns(ID,SESSIONS,p,e,i)
        first=row_for(rows,DAYS[0]);last=row_for(rows,DAYS[-1])
        self.assertFalse(first['valid']);self.assertIsNone(first['total_return']);self.assertEqual(first['total_return_index'],100)
        self.assertEqual(first['reasons'],['initial_seed']);self.assertIsNone(first['previous_price_key'])
        self.assertClose(last['total_return_index'],112)
        self.assertEqual(first['segment_id'],last['segment_id'])

    def test_missing_wednesday_invalidates_wednesday_thursday_not_friday(self):
        _,p,e,i=fixture(('100','105',None,'110','112'));rows=returns(ID,SESSIONS,p,e,i)
        self.assertFalse(row_for(rows,DAYS[2])['valid']);self.assertIsNone(row_for(rows,DAYS[2])['total_return_index'])
        thursday=row_for(rows,DAYS[3]);friday=row_for(rows,DAYS[4])
        self.assertFalse(thursday['valid']);self.assertEqual(thursday['reasons'],['previous_close_missing'])
        self.assertEqual(thursday['previous_expected_session'],DAYS[2]);self.assertEqual(thursday['total_return_index'],100)
        self.assertTrue(friday['valid']);self.assertClose(friday['total_return'],112/110-1)
        self.assertEqual(thursday['segment_id'],friday['segment_id'])
        self.assertNotEqual(row_for(rows,DAYS[1])['segment_id'],thursday['segment_id'])

    def test_action_only_gap_seeds_current_close_and_next_return_compounds(self):
        _,p,e,i=fixture();gap=effect_for(e,DAYS[2]);gap.update(actions_valid=False,reasons=['unknown_dividends_coverage'],split_factor=None,cash_per_prior_share=None)
        rows=returns(ID,SESSIONS,p,e,i);wednesday=row_for(rows,DAYS[2]);thursday=row_for(rows,DAYS[3])
        self.assertEqual(wednesday['reasons'],['action_coverage_unknown']);self.assertEqual(wednesday['total_return_index'],100)
        self.assertTrue(thursday['valid']);self.assertClose(thursday['total_return_index'],100*110/108)
        self.assertNotEqual(wednesday['segment_id'],row_for(rows,DAYS[1])['segment_id'])

    def test_unsupported_continuity_prevents_all_subsequent_seeds(self):
        _,p,e,i=fixture()
        for d in DAYS[2:]:effect_for(e,d).update(actions_valid=False,reasons=['unresolved_share_continuity'],split_factor=None,cash_per_prior_share=None)
        rows=returns(ID,SESSIONS,p,e,i)
        for d in DAYS[2:]:
            r=row_for(rows,d);self.assertFalse(r['valid']);self.assertIsNone(r['segment_id']);self.assertIsNone(r['total_return_index'])
            self.assertIn('continuity_blocked',r['reasons'])

    def test_missing_pay_date_does_not_invalidate_supported_cash_return(self):
        _,p,e,i=fixture();cash=effect_for(e,DAYS[1]);cash.update(cash_per_prior_share='1',payment_metadata_ready=False,action_keys=['d'*64])
        r=row_for(returns(ID,SESSIONS,p,e,i),DAYS[1]);self.assertTrue(r['valid']);self.assertClose(r['total_return'],.06)
        self.assertEqual(r['action_keys'],['d'*64])

    def test_future_values_and_artifact_ids_do_not_change_earlier_semantics(self):
        _,p,e,i=fixture();before=returns(ID,SESSIONS,p,e,i)
        changed=deepcopy(p);changed[-1]['close']='999';new_id='e'*64
        for r in changed:r['dataset_id']=new_id
        after=returns(new_id,SESSIONS,changed,e,i)
        semantic=('price_return','total_return','valid','reasons','segment_id','total_return_index')
        for a,b in zip(before,after):
            if a['session_date']<DAYS[-1]:self.assertEqual({k:a[k] for k in semantic},{k:b[k] for k in semantic})

    def test_pair_spine_flags_and_next_session_do_not_skip_missing_leg(self):
        _,p,e,i=fixture();next(r for r in p if r['instrument_id']=='XLE' and r['session_date']==DAYS[1])['open_valid']=False
        rows=returns(ID,SESSIONS,p,e,i);pairs=aligned_pair(ID,SESSIONS,p,rows)
        self.assertEqual(len(pairs),5);r=pairs[1]
        self.assertFalse(r['pair_open_valid']);self.assertTrue(r['pair_close_valid']);self.assertTrue(r['pair_return_valid'])
        self.assertEqual(pairs[0]['next_session'],DAYS[1]);self.assertEqual(r['xle_return_key'],[ID,'XLE',DAYS[1]])

    def test_identity_failure_blocks_returns_and_index_seeding(self):
        _,p,e,i=fixture();i[0]['identity_verified']=False
        for r in returns(ID,SESSIONS,p,e,i):
            if r['instrument_id']=='XOM':self.assertFalse(r['valid']);self.assertIsNone(r['segment_id'])

    def test_incomplete_duplicate_or_mismatched_inputs_fail_closed(self):
        _,p,e,i=fixture()
        for bad in (p[:-1],p+[p[0]]):
            with self.assertRaises(ContractError):returns(ID,SESSIONS,bad,e,i)
        effect_for(e,DAYS[2])['previous_session']=DAYS[0]
        with self.assertRaises(ContractError):returns(ID,SESSIONS,p,e,i)

    def test_fractional_precision_preserved_until_final_float(self):
        p,t,g=calculate_return('3','1','1','0.000000000001')
        self.assertEqual(g,Fraction('1.000000000001')/3)
        self.assertClose(t,float(g-1))

    def test_index_overflow_fails_without_nonfinite_publication(self):
        _,p,e,i=fixture()
        for r in e:r['split_factor']='9999999999999999'
        # Extend the mathematical fixture enough to exceed float64 index range.
        from datetime import date,timedelta
        sessions=[];prices=[];effects=[]
        days=[(date(2026,1,1)+timedelta(days=n)).isoformat() for n in range(30)]
        for symbol in ('XOM','XLE'):
            for n,day in enumerate(days):
                if symbol=='XOM':sessions.append({'session_date':day,'previous_session':days[n-1] if n else None,'next_session':days[n+1] if n+1<len(days) else None})
                prices.append(dict(p[0],instrument_id=symbol,session_date=day))
                effects.append(dict(e[0],instrument_id=symbol,session_date=day,previous_session=days[n-1] if n else None))
        with self.assertRaises(ContractError):returns(ID,sessions,prices,effects,i)

class DailyIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import test_actions
        test_actions.ActionIntegrationTests.setUpClass.__func__(cls)
    def setUp(self):
        import test_actions
        test_actions.ActionIntegrationTests.setUp(self)
        self.parent=normalize(self.config,self.acquisition,with_actions=True)['normalization_id']

    def test_offline_reproduction_parent_integrity_keys_and_typed_tables(self):
        store=Store(self.config.data_root);root=store.root/'normalizations'/self.parent
        before={p.name:digest(p.read_bytes()) for p in root.iterdir()};calls=len(self.provider.calls)
        with patch('drift_data.provider.http.HTTPSAdapter.send',side_effect=AssertionError('network')):
            a=derive(self.config,self.parent);b=derive(self.config,self.parent)
        self.assertEqual(a,b);self.assertEqual(len(self.provider.calls),calls)
        self.assertEqual(before,{p.name:digest(p.read_bytes()) for p in root.iterdir()})
        self.assertFalse(a['dataset_ready']);self.assertEqual(a['network_requests'],0)
        directory=store.root/'normalizations'/a['normalization_id'];manifest=read(store,a['normalization_id'])
        self.assertEqual(manifest['kind'],'d7_normalization');self.assertEqual(len(manifest['row_counts']),10)
        n=manifest['row_counts']['sessions'];self.assertEqual(a['row_counts']['daily_prices'],2*n)
        self.assertEqual(a['coverage']['pair']['return'],n-1)
        for row in parquet_rows('returns',(directory/'returns.parquet').read_bytes()):
            self.assertEqual(row['current_price_key'],[a['normalization_id'],row['instrument_id'],row['session_date']])
        cov=json.loads((directory/'coverage.json').read_bytes());self.assertEqual(cov['daily_returns']['historical_identity_continuity'],'unverified')
        (directory/'aligned_pair.parquet').write_bytes(b'corrupt')
        with self.assertRaises(StorageError):read(store,a['normalization_id'])
        self.assertEqual(before,{p.name:digest(p.read_bytes()) for p in root.iterdir()})

    def test_wrong_stage_corrupt_parent_and_inconsistent_derivation_rejected(self):
        d5=normalize(self.config,self.acquisition)['normalization_id']
        with self.assertRaises(ContractError):derive(self.config,d5)
        import drift_data.normalization.daily_run as module
        real=module.returns
        def wrong(*args):
            rows=real(*args);rows[-1]['total_return']=99.;return rows
        with patch.object(module,'returns',side_effect=wrong):
            with self.assertRaises(ContractError):derive(self.config,self.parent)
        (self.config.data_root/'normalizations'/self.parent/'actions.parquet').write_bytes(b'corrupt')
        with self.assertRaises(StorageError):derive(self.config,self.parent)

    def test_process_interruption_leaves_orphan_and_prior_artifact_unchanged(self):
        worker='''
import os,sys
from pathlib import Path
from unittest.mock import patch
from drift_data.config import Config
from drift_data.normalization.daily_run import derive
root=Path(sys.argv[1]);rename=os.rename
def crash(*args):
    rename(*args)
    os._exit(29)
with patch('drift_data.normalization.artifacts.os.rename',side_effect=crash):
    derive(Config(1,('XOM','XLE'),'USD',root/'data',root/'reports'),sys.argv[2])
'''
        child=subprocess.run([sys.executable,'-c',worker,self.tmp.name,self.parent],capture_output=True,timeout=30)
        self.assertEqual(child.returncode,29,child.stderr.decode()[-300:])
        store=Store(self.config.data_root);orphans=store.reconcile()['orphan_directories']
        self.assertEqual(len(orphans),1)
        with self.assertRaises(StorageError):read(store,orphans[0][1])
        self.assertEqual(read(store,self.parent)['kind'],'d6_normalization')

    def test_cli_is_offline_and_errors_are_safe(self):
        from drift_data.cli import main
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result=main(['derive-returns','--config',str(self.write_config()),'--normalization',self.parent])
        self.assertEqual(result,0);self.assertEqual(json.loads(output.getvalue())['network_requests'],0)
        with contextlib.redirect_stderr(io.StringIO()) as error:
            result=main(['derive-returns','--config',str(self.write_config()),'--normalization','../unsafe'])
        self.assertEqual(result,6);self.assertEqual(error.getvalue().strip(),'daily_return_integrity_failed')

    def write_config(self):
        path=Path(self.tmp.name)/'config.toml'
        path.write_text('schema_version=1\n[data]\nsymbols=["XOM","XLE"]\ncurrency="USD"\n[storage]\ndata_root="data"\nreports_root="reports"\n')
        return path

if __name__=='__main__':unittest.main()
