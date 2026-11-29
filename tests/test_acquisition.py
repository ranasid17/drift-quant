"""D4 integration tests use synthetic pages, fake time, and inherited DNS guards."""
from datetime import datetime, time, timezone
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
from zoneinfo import ZoneInfo

from drift_data.config import Config
from drift_data.acquisition.plan import create_plan,load_plan
from drift_data.acquisition.fetch import fetch,read_state
from drift_data.provider.auth import Credential
from drift_data.provider.errors import ProviderError
from drift_data.provider.probe_calendar import freeze,milliseconds
from drift_data.storage.store import Store,StorageError,canonical,_seal
import test_transport as fixtures

ASOF=datetime(2026,11,28,12,tzinfo=timezone.utc)
NY=ZoneInfo("America/New_York")

class Provider:
    def __init__(self,calendar,mutate=None):self.calendar=calendar;self.calls=[];self.mutate=mutate
    def send(self,url,headers,**options):
        self.calls.append(url)
        path=urlsplit(url).path;query=parse_qs(urlsplit(url).query)
        if "/reference/tickers/" in path:
            symbol=path.rsplit("/",1)[1];endpoint="identity"
            body={"status":"OK","results":{"ticker":symbol,"active":True,"type":"CS" if symbol=="XOM" else "ETF",
                 "primary_exchange":"XNYS" if symbol=="XOM" else "ARCX","locale":"us","market":"stocks","currency_name":"usd",
                 "list_date":"1960-01-01" if symbol=="XOM" else "1998-12-16","composite_figi":"SYNTHETIC"}}
        elif "/aggs/" in path:
            symbol=path.split("/")[4];endpoint=path.split("/")[-3]
            lower,upper=path.split("/")[-2:]
            if endpoint=="minute":times=range(int(lower),int(upper)+1,60000)
            else:times=[int(datetime.combine(datetime.fromisoformat(s["date"]).date(),time(),NY).timestamp()*1000) for s in self.calendar["sessions"] if lower<=s["date"]<=upper]
            body={"status":"OK","ticker":symbol,"adjusted":False,"results":[{"t":t,"o":10,"c":11,"h":12,"l":9,"v":100} for t in times]}
            body.update(resultsCount=len(body["results"]),queryCount=len(body["results"]))
        else:
            endpoint=path.rsplit("/",1)[1];symbol=query["ticker"][0]
            field="ex_dividend_date" if endpoint=="dividends" else "execution_date"
            lower,upper=query[field+".gte"][0],query[field+".lte"][0]
            rows=[dict(fixtures.cash(date="2026-11-16"),ticker=symbol)] if endpoint=="dividends" and lower<="2026-11-16"<=upper else []
            body={"results":rows,"status":"OK"}
        if self.mutate:
            transformed=self.mutate(endpoint,body)
            if transformed is not None:return transformed
        return fixtures.response(body)

class AcquisitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.calendar=freeze(ASOF)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.config=Config(1,("XOM","XLE"),"USD",root/"data",root/"reports")
        self.clock=fixtures.FakeTime();self.provider=Provider(self.calendar)
    def plan(self,**kwargs):
        with patch("drift_data.acquisition.plan.freeze",return_value=self.calendar):
            return create_plan(self.config,start="2026-11-16",end="2026-11-27",now=ASOF,**kwargs)
    def run_fetch(self,**kwargs):
        return fetch(self.config,credential=Credential(fixtures.SECRET),adapter=self.provider,
                     clock=self.clock.clock,sleep=self.clock.sleep,**kwargs)

    def test_daily_plan_batches_sessions_and_retains_minute_separation(self):
        plan=self.plan()
        self.assertEqual(plan["selection"],"daily")
        self.assertEqual(len(plan["tasks"]),8)
        self.assertFalse(any(t["endpoint"]=="minute" for t in plan["tasks"]))
        self.assertTrue(all(t["end"]=="2026-11-27" for t in plan["tasks"]))
        allplan=self.plan(selection="all",minute_start="2026-11-27",actions_start="2026-09-01")
        self.assertEqual(allplan["dates"]["actions_start"],"2026-09-01")
        minutes=[i for i,t in enumerate(allplan["tasks"]) if t["endpoint"]=="minute"]
        self.assertEqual(len(minutes),2)
        self.assertTrue(all(t["endpoint"]!="minute" for t in allplan["tasks"][:minutes[0]]))
        self.assertEqual(self.provider.calls,[])

    def test_plan_is_deterministic_and_bounds_are_explicit(self):
        first=self.plan();second=self.plan()
        self.assertEqual(first,second)
        for args in ({"end":"2026-11-30"},{"start":"2000-01-01"},{"as_of":datetime(2027,1,1,tzinfo=timezone.utc)}):
            params=dict(start="2026-11-16",now=ASOF);params.update(args)
            with self.assertRaises(ValueError):create_plan(self.config,**params)
        self.assertEqual(self.provider.calls,[])

    def test_daily_acquisition_and_verified_cache_never_load_credentials(self):
        plan=self.plan();result=self.run_fetch(plan_id=plan["plan_id"],online=True)
        self.assertEqual(result["status"],"complete")
        self.assertTrue(result["groups"]["daily"]["coverage_complete"])
        self.assertTrue(result["groups"]["actions"]["acquisition_complete"])
        self.assertFalse(result["groups"]["minute"]["requested"])
        self.assertFalse(result["dataset_ready"])
        self.assertEqual(len(self.provider.calls),8)
        self.assertTrue(result["retrieval_interval"]["start"])
        for online in (False,True):
            with patch("drift_data.acquisition.fetch.resolve_credential",side_effect=AssertionError("credential access")):
                cached=fetch(self.config,plan_id=plan["plan_id"],online=online)
            self.assertEqual(cached,result)
        self.assertEqual(len(self.provider.calls),8)

    def test_offline_cache_miss_and_refresh_do_not_dispatch(self):
        plan=self.plan()
        with patch("drift_data.acquisition.fetch.resolve_credential",side_effect=AssertionError("credential access")):
            self.assertEqual(fetch(self.config,plan_id=plan["plan_id"])["status"],"cache_miss")
            with self.assertRaises(ProviderError):fetch(self.config,refresh="a"*32)
        self.assertEqual(self.provider.calls,[])
        self.assertFalse((self.config.data_root/"acquisitions").exists())

    def test_budget_resume_skips_verified_partitions_and_preserves_plan(self):
        plan=self.plan();first=self.run_fetch(plan_id=plan["plan_id"],online=True,max_attempts=3)
        self.assertEqual(first["status"],"attempt_budget_exhausted")
        urls=list(self.provider.calls)
        partial=fetch(self.config,resume=first["acquisition_id"])
        self.assertEqual(partial,first)
        result=self.run_fetch(resume=first["acquisition_id"],online=True)
        self.assertEqual(result["status"],"complete")
        self.assertEqual(result["as_of"],plan["as_of"])
        self.assertEqual(len(self.provider.calls),8)
        self.assertTrue(all(url not in urls for url in self.provider.calls[3:]))
        self.assertGreaterEqual(len(self.clock.waits),7)

    def test_daily_completion_remains_visible_when_minutes_pending(self):
        plan=self.plan(selection="all",minute_start="2026-11-27")
        result=self.run_fetch(plan_id=plan["plan_id"],online=True,max_attempts=8)
        self.assertTrue(result["groups"]["daily"]["acquisition_complete"])
        self.assertTrue(result["groups"]["actions"]["acquisition_complete"])
        self.assertFalse(result["groups"]["minute"]["acquisition_complete"])
        result=self.run_fetch(resume=result["acquisition_id"],online=True)
        self.assertEqual(result["status"],"complete")
        minutes=[p for p in result["partitions"] if p["endpoint"]=="minute"]
        self.assertTrue(all(p["diagnostic"]["expected_minutes"]==210 and p["diagnostic"]["boundary_bars_present"] for p in minutes))

    def test_action_denial_cannot_be_zero_actions_or_publish_complete(self):
        def deny(endpoint,body):
            if endpoint=="splits":return fixtures.response({"message":fixtures.SECRET},status=403)
        self.provider=Provider(self.calendar,deny)
        result=self.run_fetch(plan_id=self.plan()["plan_id"],online=True)
        self.assertEqual(result["status"],"incomplete")
        self.assertFalse(result["groups"]["actions"]["acquisition_complete"])
        denied=[p for p in result["partitions"] if p["endpoint"]=="splits"]
        self.assertTrue(all(p["status"]=="denied" and p["diagnostic"] is None for p in denied))
        self.assertFalse((self.config.data_root/"acquisitions"/result["acquisition_id"]/"manifest.json").exists())

    def test_missing_daily_session_and_minute_boundaries_are_not_filled(self):
        def omit(endpoint,body):
            if endpoint in {"day","minute"}:
                body["results"]=body["results"][1:];body["resultsCount"]=len(body["results"]);body["queryCount"]=len(body["results"])
        self.provider=Provider(self.calendar,omit)
        result=self.run_fetch(plan_id=self.plan(selection="all",minute_start="2026-11-27")["plan_id"],online=True)
        self.assertEqual(result["status"],"complete")
        self.assertFalse(result["groups"]["daily"]["coverage_complete"])
        self.assertFalse(result["groups"]["minute"]["coverage_complete"])
        minute=next(p for p in result["partitions"] if p["endpoint"]=="minute")
        self.assertFalse(minute["diagnostic"]["boundary_bars_present"])
        self.assertEqual(len(minute["diagnostic"]["missing"]),1)

    def test_duplicate_outside_and_truncation_signal_quarantine(self):
        modes=("duplicate","outside","truncation")
        for mode in modes:
            def corrupt(endpoint,body):
                if endpoint=="day":
                    if mode=="duplicate":body["results"].append(body["results"][0])
                    elif mode=="outside":body["results"][0]["t"]=1
                    else:body["queryCount"]=5000
                    body["resultsCount"]=len(body["results"])
            self.provider=Provider(self.calendar,corrupt)
            result=self.run_fetch(plan_id=self.plan()["plan_id"],online=True) if mode==modes[0] else self.run_fetch(refresh=result["acquisition_id"],online=True)
            self.assertEqual(result["status"],"incomplete")
            self.assertTrue(any(p["status"]=="quarantined" for p in result["partitions"]))

    def test_refresh_keeps_old_acquisition_and_raw_snapshots(self):
        plan=self.plan();old=self.run_fetch(plan_id=plan["plan_id"],online=True)
        old_path=self.config.data_root/"acquisitions"/old["acquisition_id"]/"state.json";before=old_path.read_bytes()
        new=self.run_fetch(refresh=old["acquisition_id"],online=True)
        self.assertNotEqual(old["acquisition_id"],new["acquisition_id"])
        self.assertEqual(new["parent_acquisition_id"],old["acquisition_id"])
        self.assertTrue(set(p["snapshot_id"] for p in old["partitions"]).isdisjoint(p["snapshot_id"] for p in new["partitions"]))
        self.assertEqual(old_path.read_bytes(),before)
        self.assertEqual(fetch(self.config,resume=old["acquisition_id"]),old)

    def test_corrupt_cached_page_and_wrong_snapshot_binding_fail_closed(self):
        result=self.run_fetch(plan_id=self.plan()["plan_id"],online=True)
        path=self.config.data_root/"acquisitions"/result["acquisition_id"]/"state.json"
        original=path.read_bytes();state=json.loads(original);state.pop("manifest_hash")
        first,second=list(state["partitions"].values())[:2]
        first["snapshot_id"]=second["snapshot_id"];first["snapshots"]=[second["snapshot_id"]]
        path.write_bytes(canonical(_seal(state)))
        with self.assertRaises(StorageError):fetch(self.config,resume=result["acquisition_id"])
        path.write_bytes(original)
        page=next((self.config.data_root/"raw"/result["partitions"][0]["snapshot_id"]).glob("fetch--*/page-000001.json.gz"))
        page.write_bytes(b"corrupt")
        with self.assertRaises(StorageError):fetch(self.config,resume=result["acquisition_id"])
        self.assertEqual(len(self.provider.calls),8)

    def test_auth_stops_and_credentials_missing_does_not_dispatch(self):
        plan=self.plan()
        with patch("drift_data.acquisition.fetch.resolve_credential",side_effect=ProviderError("credential_unavailable")):
            result=fetch(self.config,plan_id=plan["plan_id"],online=True)
        self.assertEqual(result["status"],"credentials_unavailable")
        self.assertEqual(self.provider.calls,[])
        self.provider=Provider(self.calendar,lambda endpoint,body:fixtures.response({"message":fixtures.SECRET},status=401))
        result=self.run_fetch(resume=result["acquisition_id"],online=True)
        self.assertEqual(result["status"],"authentication_failed")
        self.assertEqual(len(self.provider.calls),1)

    def test_dispatch_ledger_failure_is_not_a_network_retry(self):
        plan=self.plan()
        with patch("drift_data.acquisition.fetch.record_dispatch",side_effect=OSError("synthetic disk failure")):
            with self.assertRaises(StorageError):self.run_fetch(plan_id=plan["plan_id"],online=True)
        self.assertEqual(self.provider.calls,[])
        latest=json.loads((self.config.data_root/"acquisition_plans"/plan["plan_id"]/"latest.json").read_text())
        state=json.loads((self.config.data_root/"acquisitions"/latest["acquisition_id"]/"state.json").read_text())
        self.assertEqual(state["attempts_total"],1)

    def test_interruption_retains_acquisition_and_restarts_incomplete_chain(self):
        def stop(endpoint,body):raise KeyboardInterrupt()
        self.provider=Provider(self.calendar,stop)
        first=self.run_fetch(plan_id=self.plan()["plan_id"],online=True)
        self.assertEqual(first["status"],"interrupted")
        self.provider=Provider(self.calendar)
        result=self.run_fetch(resume=first["acquisition_id"],online=True)
        self.assertEqual(result["status"],"complete")
        self.assertEqual(len(result["partitions"][0]["snapshots"]),2)

    def test_process_exit_after_snapshot_publication_is_recovered_without_refetch(self):
        plan=self.plan()
        config_path=Path(self.tmp.name)/"config.toml"
        config_path.write_text('schema_version=1\n[data]\nsymbols=["XOM","XLE"]\ncurrency="USD"\n[storage]\ndata_root="data"\nreports_root="reports"\n')
        worker=Path(__file__).with_name("acquisition_process_worker.py")
        child=subprocess.run([sys.executable,str(worker),str(config_path),plan["plan_id"]],capture_output=True,timeout=15)
        self.assertEqual(child.returncode,27,child.stderr.decode()[-1000:])
        latest=json.loads((self.config.data_root/"acquisition_plans"/plan["plan_id"]/"latest.json").read_text())
        result=self.run_fetch(resume=latest["acquisition_id"],online=True)
        self.assertEqual(result["status"],"complete")
        self.assertEqual(len(self.provider.calls),7)
        self.assertEqual(len(result["partitions"][0]["snapshots"]),1)

    def test_reports_do_not_contain_secret_and_plan_tampering_is_rejected(self):
        plan=self.plan();self.run_fetch(plan_id=plan["plan_id"],online=True)
        for path in self.config.reports_root.rglob("*"):
            if path.is_file():self.assertNotIn(fixtures.SECRET,path.read_text())
        path=self.config.data_root/"acquisition_plans"/plan["plan_id"]/"plan.json"
        data=json.loads(path.read_text());data["tasks"][0]["symbol"]="OTHER";path.write_text(json.dumps(data))
        with self.assertRaises(StorageError):load_plan(self.config,plan["plan_id"])

    def test_fetch_and_doctor_share_the_same_invocation_lock(self):
        plan=self.plan();store=Store(self.config.data_root,lock_timeout=.01)
        with store._lock("doctor","invocation"),patch("drift_data.acquisition.fetch.Store",return_value=store):
            with self.assertRaises(StorageError):self.run_fetch(plan_id=plan["plan_id"],online=True)
        self.assertEqual(self.provider.calls,[])


    def test_pagination_budget_retains_prefix_and_resume_restarts_page_one(self):
        class Paged(Provider):
            def __init__(self,calendar):super().__init__(calendar);self.first_pages=0
            def send(self,url,headers,**options):
                if "/dividends" in url:
                    self.calls.append(url);query=parse_qs(urlsplit(url).query);symbol=query["ticker"][0]
                    body={"status":"OK","results":[dict(fixtures.cash(date="2026-11-27"),ticker=symbol)]}
                    if "cursor" not in query:
                        self.first_pages+=1
                        body["next_url"]=url+"&cursor=second"
                    return fixtures.response(body)
                return super().send(url,headers,**options)
        self.provider=Paged(self.calendar)
        plan=self.plan(selection="minute",minute_start="2026-11-27")
        first=self.run_fetch(plan_id=plan["plan_id"],online=True,max_attempts=3)
        self.assertEqual(first["status"],"attempt_budget_exhausted")
        part=next(p for p in first["partitions"] if p["endpoint"]=="dividends" and p["symbol"]=="XOM")
        self.assertEqual(part["status"],"incomplete")
        snapshot=part["snapshot_id"]
        prefix=list((self.config.data_root/"raw"/snapshot/"checkpoints").glob("fetch--*/page-000001"))
        self.assertEqual(len(prefix),1)
        result=self.run_fetch(resume=first["acquisition_id"],online=True)
        self.assertEqual(result["status"],"complete")
        part=next(p for p in result["partitions"] if p["endpoint"]=="dividends" and p["symbol"]=="XOM")
        self.assertEqual(len(part["snapshots"]),2)
        self.assertEqual(part["diagnostic"]["row_count"],2)
        self.assertEqual(self.provider.first_pages,3)

    def test_deadline_stops_before_second_dispatch_and_reports_attempt_span(self):
        result=self.run_fetch(plan_id=self.plan()["plan_id"],online=True,deadline_seconds=5)
        self.assertEqual(result["status"],"deadline_exceeded")
        self.assertEqual(len(self.provider.calls),1)
        self.assertTrue(result["retrieval_interval"]["start"])
        self.assertTrue(result["retrieval_interval"]["end"])

    def test_identity_mismatch_blocks_dependent_symbol_requests(self):
        def wrong_identity(endpoint,body):
            if endpoint=="identity" and body["results"]["ticker"]=="XOM":body["results"]["type"]="ETF"
        self.provider=Provider(self.calendar,wrong_identity)
        result=self.run_fetch(plan_id=self.plan()["plan_id"],online=True)
        self.assertEqual(result["status"],"incomplete")
        self.assertFalse(any("/ticker/XOM/" in url for url in self.provider.calls))
        self.assertTrue(all(p["status"]=="pending" for p in result["partitions"] if p["symbol"]=="XOM" and p["endpoint"]!="identity"))

    def test_resume_rejects_changed_code_but_offline_cache_remains_readable(self):
        result=self.run_fetch(plan_id=self.plan()["plan_id"],online=True,max_attempts=1)
        with patch("drift_data.acquisition.fetch.source_fingerprint",return_value="f"*64):
            with self.assertRaises(StorageError):self.run_fetch(resume=result["acquisition_id"],online=True)
            self.assertEqual(fetch(self.config,resume=result["acquisition_id"]),result)
        self.assertEqual(len(self.provider.calls),1)

    def test_shared_rate_ledger_is_restored_for_different_acquisition(self):
        self.run_fetch(plan_id=self.plan()["plan_id"],online=True,max_attempts=1)
        self.assertEqual(self.clock.waits,[])
        other=self.plan(selection="minute",minute_start="2026-11-27")
        self.run_fetch(plan_id=other["plan_id"],online=True,max_attempts=1)
        self.assertGreater(self.clock.waits[0],10)

    def test_cli_plan_and_offline_cache_miss(self):
        from drift_data.cli import main
        path=Path(self.tmp.name)/"config.toml"
        path.write_text('schema_version=1\n[data]\nsymbols=["XOM","XLE"]\ncurrency="USD"\n[storage]\ndata_root="data"\nreports_root="reports"\n')
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["plan-fetch","--config",str(path),"--start","2026-11-16","--end","2026-11-27"]),0)
            plan=json.loads(output.getvalue())
        with contextlib.redirect_stdout(io.StringIO()),patch("drift_data.acquisition.fetch.resolve_credential",side_effect=AssertionError("credential access")):
            self.assertEqual(main(["fetch","--config",str(path),"--plan",plan["plan_id"]]),4)
        self.assertEqual(self.provider.calls,[])

    def test_cache_index_cannot_select_another_plans_acquisition(self):
        first_plan=self.plan();first=self.run_fetch(plan_id=first_plan["plan_id"],online=True)
        second_plan=self.plan(selection="minute",minute_start="2026-11-27")
        second=self.run_fetch(plan_id=second_plan["plan_id"],online=True)
        path=self.config.data_root/"acquisition_plans"/first_plan["plan_id"]/"latest.json"
        path.write_bytes(canonical(_seal({"plan_id":first_plan["plan_id"],"acquisition_id":second["acquisition_id"]})))
        with self.assertRaises(StorageError):fetch(self.config,plan_id=first_plan["plan_id"])


    def test_oversized_base_count_is_quarantined_without_integer_conversion_failure(self):
        def oversized(endpoint,body):
            if endpoint=="day":
                body.pop("queryCount",None)
                raw=json.dumps(body).encode()[:-1]+b',"queryCount":'+b'9'*5000+b'}'
                return fixtures.response(raw=raw)
        self.provider=Provider(self.calendar,oversized)
        result=self.run_fetch(plan_id=self.plan()["plan_id"],online=True)
        self.assertEqual(result["status"],"incomplete")
        self.assertTrue(all("possible_base_bar_truncation" in p["diagnostic"]["errors"] for p in result["partitions"] if p["endpoint"]=="day"))


    def test_runtime_roots_are_owner_only_without_changing_repository_parent(self):
        root=Path(self.tmp.name)
        before=root.stat().st_mode
        plan=self.plan()
        self.run_fetch(plan_id=plan["plan_id"],online=True)
        self.assertEqual(self.config.data_root.stat().st_mode & 0o777,0o700)
        self.assertEqual(self.config.reports_root.stat().st_mode & 0o777,0o700)
        self.assertEqual(root.stat().st_mode,before)


    def test_manual_smoke_requires_opt_in_and_sanitizes_storage_errors(self):
        import importlib.util, sqlite3
        script=Path(__file__).resolve().parents[1]/"scripts/online_smoke.py"
        spec=importlib.util.spec_from_file_location("drift_manual_smoke",script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with patch.object(module,"load_config",side_effect=AssertionError("unexpected read")),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main([]),2)
        with patch.object(module,"load_config",side_effect=sqlite3.OperationalError(fixtures.SECRET)),contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(module.main(["--online"]),2)
        self.assertEqual(output.getvalue().strip(),"online_smoke_failed")
