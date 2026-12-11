"""Escaped, script-free HTML from saved D8 facts. All navigation is local."""
import base64
from collections import Counter
from html import escape
import json
import re
from drift_data.storage.store import canonical,digest

VERSION='d9-html-v1'
CSS='''
:root{color-scheme:light;--ink:#142b36;--muted:#516874;--line:#d9e3e7;--paper:#f3f6f6;--teal:#12695e;--red:#a12e36;--amber:#86591a}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
a{color:var(--teal);text-underline-offset:3px}a:focus-visible,summary:focus-visible{outline:3px solid #bf7614;outline-offset:4px}header{background:#142b36;color:white;padding:34px max(24px,calc((100vw - 1200px)/2))}header .eyebrow{color:#91d4c2;letter-spacing:.13em;font-size:12px;font-weight:700}h1{font-size:clamp(27px,4vw,40px);line-height:1.2;letter-spacing:-.035em;margin:12px 0}header p{color:#d5e3e7;max-width:850px}nav{display:flex;gap:18px;flex-wrap:wrap;padding:14px max(24px,calc((100vw - 1200px)/2));background:white;border-bottom:1px solid var(--line)}nav a{font-size:13px;font-weight:600}main{max-width:1248px;margin:auto;padding:26px 24px 64px}section{margin:0 0 30px;scroll-margin-top:20px}h2{font-size:23px;letter-spacing:-.025em;margin:0 0 13px}h3{font-size:17px;margin:0 0 10px}p{margin:8px 0 16px}.muted,small{color:var(--muted)}.notice{background:#fff7e8;border-left:4px solid #b27625;padding:18px 21px;border-radius:4px;margin-bottom:24px}.notice.failure{border-color:var(--red);background:#fff0f1}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-bottom:20px}.card,.panel,details{background:white;border:1px solid var(--line);border-radius:9px}.card{padding:18px 20px}.card span{display:block;color:var(--muted);font-size:12px;font-weight:650;text-transform:uppercase;letter-spacing:.05em}.card strong{display:block;font-size:29px;line-height:1.3;margin-top:7px}.panel{padding:20px}.table-wrap{overflow:auto;border:1px solid var(--line);border-radius:8px;background:white}table{border-collapse:collapse;width:100%;font-size:13px}caption{text-align:left;padding:14px 16px;font-weight:650;color:var(--muted)}th,td{padding:11px 14px;border-bottom:1px solid #e6ecef;text-align:left;vertical-align:top}th{font-weight:650;background:#edf3f3;white-space:nowrap}tr:last-child td{border-bottom:0}.badge{display:inline-block;border-radius:4px;padding:2px 8px;font-size:11px;font-weight:750;letter-spacing:.04em;white-space:nowrap}.error,.blocked{color:var(--red);background:#fce8eb}.warning,.partial{color:var(--amber);background:#fff0d1}.info{color:#365c87;background:#e9f0fa}.ready{color:#126349;background:#e1f3e9}.unavailable{color:var(--muted);background:#edf0f2}details{margin:10px 0}summary{cursor:pointer;font-weight:600;padding:14px 17px;overflow-wrap:anywhere}details>.inside{padding:0 18px 18px}details[open]>summary{border-bottom:1px solid var(--line);margin-bottom:15px}code{font:12px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;overflow-wrap:anywhere;white-space:pre-wrap}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf3f3;padding:14px;border-radius:5px;font:12px/1.7 ui-monospace,SFMono-Regular,Menlo,monospace}dt{font-size:12px;font-weight:700;color:var(--muted)}dd{margin:2px 0 13px;overflow-wrap:anywhere}.trace-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}.trace-node{background:#f6f9f9;border:1px solid var(--line);border-radius:6px;padding:16px;min-width:0}.evidence-links a{font-size:12px;margin-right:12px}.empty{padding:18px;color:var(--muted);background:white;border:1px solid var(--line);border-radius:7px}ul{padding-left:22px}.id{display:block;color:var(--muted);font-size:11px;margin-top:7px}footer{color:var(--muted);font-size:12px;margin-top:32px} :target{outline:2px solid #b27625;outline-offset:4px}
@media(max-width:1000px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:600px){.cards{grid-template-columns:1fr}header{padding:26px 18px}main{padding:20px 14px 40px}nav{padding:12px 18px;gap:12px}th,td{padding:9px 10px}.card{padding:15px}.trace-grid{grid-template-columns:1fr}.panel{padding:15px}}
@media print{body{background:white}header{background:white;color:#142b36}header p,header .eyebrow{color:#516874}nav{display:none}.table-wrap{overflow:visible}details,section{break-inside:avoid}a{color:inherit}main{max-width:none;padding:15px}}
'''

_SECRET_KEY=re.compile(r'^(?:polygon_api_key|massive_api_key|api[_-]?key|authorization|client[_-]?secret|access[_-]?token|private[_-]?key|password|token|secret)$',re.I)
_SECRET_VALUE=re.compile(r'\b(?:polygon_api_key|massive_api_key|api[_-]?key|authorization|client[_-]?secret|access[_-]?token|private[_-]?key|password)\b\s*[:=]\s*(?:Bearer\s+)?[^\s<>\"\'&]+',re.I)
_PRIVATE_PATH=re.compile(r'(?:[A-Z]:[\\/]|/(?:Users|home|private|tmp|var)/)[^\s<>\"\']+|[\w./\\:-]+\.(?:pem|key)\b|\.?config/drift/github-app/[^\s<>\"\']+',re.I)
_PEM=re.compile(r'-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----',re.S)


def safe(value):
    if isinstance(value,dict):return {str(k):'[REDACTED]' if _SECRET_KEY.fullmatch(str(k)) else safe(v) for k,v in value.items()}
    if isinstance(value,list):return [safe(v) for v in value]
    if isinstance(value,str):
        value=_PEM.sub('[REDACTED PRIVATE KEY]',value)
        value=_SECRET_VALUE.sub('[REDACTED CREDENTIAL]',value)
        value=re.sub(r'\bBearer\s+[^\s<>\"\']+','[REDACTED AUTHORIZATION]',value,flags=re.I)
        return _PRIVATE_PATH.sub('[REDACTED PRIVATE PATH]',value)
    return value


def e(value):return escape(str(safe(value)),quote=True)
def code(value):return '<code>'+e(canonical(safe(value)).decode() if isinstance(value,(dict,list)) else value)+'</code>'
def badge(status):return '<span class="badge '+e(status if status in {'ready','partial','blocked','error','warning','info','unavailable'} else 'unavailable')+'">'+e(status.upper())+'</span>'
def anchor(prefix,value):return prefix+'-'+digest(canonical(value))
def link(target,label):return '<a href="#'+e(target)+'">'+e(label)+'</a>'
def pretty(value):return '<pre>'+escape(json.dumps(safe(value),indent=2,ensure_ascii=True,allow_nan=False),quote=True)+'</pre>'
def details(title,content,identifier=None):return '<details'+(' id="'+e(identifier)+'"' if identifier else '')+'><summary>'+title+'</summary><div class="inside">'+content+'</div></details>'
def table(headers,rows,caption=None):
    return '<div class="table-wrap"><table>'+('<caption>'+e(caption)+'</caption>' if caption else '')+'<thead><tr>'+''.join('<th scope="col">'+e(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+v+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def metric(symbol,name,value):return '<span data-symbol="'+e(symbol)+'" data-metric="'+e(name)+'" data-value="'+e(canonical(value).decode())+'">'+e(value)+'</span>'
def refs_links(refs):
    return '<div class="evidence-links">'+(' '.join(link(anchor('evidence',r),'Page '+str(r['page_index'])+' '+r['json_pointer']) for r in refs) or '<small>No raw row exists; see the saved query/calendar evidence.</small>')+'</div>'
def _all_refs(value):
    result=[]
    if isinstance(value,dict):
        if set(value)=={'snapshot_id','partition_id','page_index','json_pointer','content_hash'}:result.append(value)
        else:
            for v in value.values():result.extend(_all_refs(v))
    elif isinstance(value,list):
        for v in value:result.extend(_all_refs(v))
    return result


def render(audit,tables):
    """Present only saved facts. Validation and table binding precede this call."""
    severity=Counter(r['severity'] for r in audit['issues']);counts=audit['counts'];aggregate=audit['capabilities']['aggregate']
    partial=any(not r['ready'] for r in aggregate.values());verified=audit['artifact_verified']
    scope=audit['envelopes'].get('XOM',{}).get('requested_prices',{})
    period=(scope.get('start','Unknown')+' to '+scope.get('end','unknown')) if scope else 'Scope unavailable — saved failure audit'
    out=['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">']
    style_hash=base64.b64encode(__import__('hashlib').sha256(CSS.encode()).digest()).decode()
    out+=['<meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;; style-src &#39;sha256-'+style_hash+'&#39;; base-uri &#39;none&#39;; form-action &#39;none&#39;"><meta name="referrer" content="no-referrer"><title>Drift · XOM/XLE data quality</title><style>'+CSS+'</style></head><body>']
    out+=['<header><div class="eyebrow">DRIFT / DATA FOUNDATION</div><h1>XOM &amp; XLE · Data quality</h1><p>'+e(period)+' · USD · '+e(audit['price_method'])+'</p></header><nav aria-label="Report sections">']
    for ident,label in [('overview','Overview'),('coverage','Coverage & gaps'),('readiness','Readiness'),('findings','Findings'),('actions','Actions'),('traces','Traces'),('sources','Sources'),('reproduce','Reproduce')]:out.append(link(ident,label))
    out.append('</nav><main><section id="overview">')
    if not verified:
        out.append('<div class="notice failure"><strong>Saved audit verification failed. All readiness gates are blocked.</strong><p>This HTML is a presentation of saved failure evidence. Canonical prices and action tables are unavailable; report rendering does not certify the dataset.</p></div>')
    elif partial:
        out.append('<div class="notice"><strong>Daily measurements and readiness are separate verdicts.</strong><p>Unresolved blockers remain below. Rendering this report does not change the saved audit, acquisition journal or dataset readiness.</p></div>')
    else:out.append('<div class="notice"><strong>Selected audit capabilities are ready.</strong><p>The input artifact lifecycle and historical availability remain separate; no execution or point-in-time assurance is implied.</p></div>')
    pair=counts.get('pair',{})
    cards=[('Daily measurements','Complete' if audit['daily_measurements_complete'] else 'Incomplete'),
           ('Aligned return pairs',str(pair.get('valid_returns','—'))+' / '+str(pair.get('expected_returns','—'))),
           ('Findings',str(severity['error'])+' errors · '+str(severity['warning'])+' warnings'),
           ('Dataset ready','Yes' if audit['dataset_ready'] else 'No')]
    out.append('<div class="cards">'+''.join('<div class="card"><span>'+e(label)+'</span><strong>'+e(value)+'</strong></div>' for label,value in cards)+'</div>')
    out.append('<p class="muted">Historical availability: '+code(audit['historical_availability'])+' · Independent vendor event completeness: '+code(audit['vendor_event_completeness'])+'. The first close is a disclosed seed, outside the declared return interval.</p>')
    out.append(details('Audit identity &amp; frozen contracts', '<dl><dt>Dataset ID</dt><dd>'+code(audit['dataset_id'])+'</dd><dt>Audit ID</dt><dd>'+code(audit['audit_id'])+'</dd><dt>Portable findings hash</dt><dd>'+code(audit['logical_findings_hash'])+'</dd></dl>'+pretty({'price_contract':audit['price_contract'],'return_contract':audit['return_contract'],'rule_contract':audit['rule_contract'],'build_inputs':audit['build_inputs']})))
    out.append('</section><section id="coverage"><h2>Coverage &amp; gaps</h2><p>Denominators use expected sessions, including internal gaps. Daily references and minute-session references retain separate methods.</p>')
    if counts:
        fields=[('expected_prices','Expected prices'),('observed_daily','Observed daily'),('daily_opens','Daily opens'),('daily_closes','Daily closes'),('expected_returns','Expected returns'),('valid_returns','Valid returns'),('regular_closes','Minute closes')]
        rows=[]
        for symbol in ('XOM','XLE','pair'):
            row=[e(symbol.upper() if symbol=='pair' else symbol)]
            for field,_ in fields:row.append(metric(symbol,field,counts[symbol][field]) if field in counts[symbol] else '—')
            rows.append(row)
        out.append(table(['Series']+[label for _,label in fields],rows,'Saved validity counts; minute references use regular-session-method-v2.'))
        for symbol in ('XOM','XLE','pair'):
            ranges=audit['envelopes'][symbol];body=[]
            for name,value in ranges.items():
                label=name.replace('_',' ').capitalize()
                if isinstance(value,dict) and 'spans' in value:
                    body.append('<h3>'+e(label)+'</h3><p>'+code({k:v for k,v in value.items() if k!='spans'})+'</p>'+table(['Start','End','Expected sessions'],[[e(s['start']),e(s['end']),e(s['sessions'])] for s in value['spans']]))
                elif isinstance(value,list):
                    body.append('<h3>'+e(label)+'</h3>'+(table(['Start','End','Expected sessions'],[[e(s['start']),e(s['end']),e(s['sessions'])] for s in value]) if value else '<p>None in the saved audit.</p>'))
                else:body.append('<h3>'+e(label)+'</h3>'+code(value))
            out.append(details(e(symbol.upper())+' · ranges, missing spans &amp; segments',''.join(body)+('<h3>Saved counts and invalidity reasons</h3>'+pretty(counts[symbol]))))
    else:out.append('<p class="empty">No trusted coverage counts are available in this saved failure audit.</p>')
    out.append('</section><section id="readiness"><h2>Readiness gates</h2><p>Each verdict is copied from the saved audit. Blocker links resolve to its findings; minute gaps do not become daily gaps.</p>')
    rows=[]
    for cap,verdict in aggregate.items():
        cells=[e(cap)]
        for symbol in ('XOM','XLE','aggregate'):
            v=verdict if symbol=='aggregate' else audit['capabilities']['instruments'][symbol][cap]
            cells.append('<span data-scope="'+symbol+'" data-capability="'+e(cap)+'" data-ready="'+str(v['ready']).lower()+'" data-status="'+e(v['status'])+'">'+badge(v['status'])+'</span><br>'+(' '.join(link('issue-'+i,'Blocker '+str(n+1)) for n,i in enumerate(v['blocker_ids'])) or '<small>No blockers</small>'))
        rows.append(cells)
    out.append(table(['Capability','XOM','XLE','Aggregate'],rows))
    out.append('</section><section id="findings"><h2>Findings &amp; remediation</h2><p>'+e(len(audit['issues']))+' saved findings · '+e(severity['info'])+' informational. Warnings do not delete or clip data; seed information does not create a gap.</p>')
    for item in sorted(audit['issues'],key=lambda r:({'error':0,'warning':1,'info':2}[r['severity']],r['instrument_id'] or '',r['interval_start'] or '',r['rule'],r['issue_id'])):
        title=badge(item['severity'])+' '+e(item['rule'])+' · '+e(item['instrument_id'] or 'Dataset')+' · '+e(item['interval_start'] or 'Unavailable')+(' → '+e(item['interval_end']) if item['interval_end']!=item['interval_start'] and item['interval_end'] else '')
        body='<dl><dt>Expected</dt><dd>'+e(item['expected'] or 'Not recorded')+'</dd><dt>Actual</dt><dd>'+e(item['actual'] or 'Not recorded')+'</dd><dt>Entity key</dt><dd>'+code(item['entity_key'])+'</dd><dt>Affected capabilities</dt><dd>'+code(item['affected_capabilities'])+'</dd><dt>Remediation</dt><dd>'+e(audit['remediation'].get(item['rule'],'Informational observation; retain its evidence.'))+'</dd></dl>'+refs_links(item['source_refs'])+'<span class="id">Issue '+e(item['issue_id'])+' · '+e(item['rule_version'])+' · '+e(item['resolution_state'])+'</span>'
        out.append(details(title,body,'issue-'+item['issue_id']))
    out.append('</section><section id="actions"><h2>Actions &amp; share units</h2><p>Values below come from the audited action table. Cash is per prior-session share when supported; missing payment metadata is judged independently.</p>')
    if 'actions' in tables:
        rows=[]
        for row in sorted(tables['actions'],key=lambda r:(r['instrument_id'],r['effective_date'] or '',r['action_key'])):
            rows.append([e(row['instrument_id']),e(row['effective_date'] or 'Unknown'),'<span data-action-key="'+e(row['action_key'])+'">'+e(row['event_type'])+'</span>',code(row['split_from']),code(row['split_to']),code(row['cash_amount']),code(row['prior_share_cash']),e(row['pay_date'] or ('Missing' if row['event_type']=='cash_distribution' else 'Not applicable')),e(row['verification_state']),refs_links(row['source_refs'])])
        out.append(table(['Ticker','Effective / ex-date','Type','Split from','Split to','Original cash','Prior-share cash','Pay date','State','Raw pointers'],rows,'Original cash, split ratios and dates are preserved; no adjustment factor is substituted.'))
    else:out.append('<p class="empty">No trusted canonical action table is available for this saved failure audit.</p>')
    if audit['normalization_summary'] is not None:out.append(details('Normalization outcomes &amp; duplicate counts',pretty(audit['normalization_summary'])))
    out.append('</section><section id="traces"><h2>Raw page → price / action → return</h2><p>These are saved audit examples, checked against canonical table keys. Raw-pointer links identify a saved page and JSON pointer; they do not fetch a provider URL.</p>')
    for i,trace in enumerate(audit['traces']):
        title={'ordinary':'Ordinary adjacent return','cash_event':'Cash-event return','invalid_or_seed':'Invalid observation / disclosed seed'}[trace['kind']]
        nodes=[]
        for role,label in [('previous_price','Previous expected-session price'),('current_price','Current daily price')]:
            row=trace[role];ident=f'trace-{i}-{role}'
            nodes.append('<article class="trace-node" id="'+ident+'"><h3>'+e(label)+'</h3>'+(pretty(row)+refs_links(row['source_refs']) if row else '<p>No prior price exists within this declared envelope.</p>')+'</article>')
        actions=''.join(pretty(row)+refs_links(row['source_refs']) for row in trace['actions']) or '<p>No action selected for this saved transition.</p>'
        nodes.append('<article class="trace-node" id="trace-'+str(i)+'-actions"><h3>Supported action inputs</h3>'+actions+'</article>')
        nodes.append('<article class="trace-node"><h3>Saved return observation</h3><p>'+link(f'trace-{i}-previous_price','Prior price')+' · '+link(f'trace-{i}-current_price','Current price')+' · '+link(f'trace-{i}-actions','Actions')+'</p>'+pretty(trace['return'])+'</article>')
        out.append(details(e(title)+' · '+e(trace['return']['instrument_id'])+' '+e(trace['return']['session_date'])+' · '+('Synthetic example' if trace['synthetic'] else 'Saved source evidence'),'<div class="trace-grid">'+''.join(nodes)+'</div>'))
    present={t['kind'] for t in audit['traces']}
    if 'cash_event' not in present:out.append('<p class="muted">No valid cash-event trace was available in this saved audit. No synthetic cash event has been invented.</p>')
    if not audit['traces']:out.append('<p class="empty">No trusted trace examples are available in this saved failure audit.</p>')
    out.append('</section><section id="sources"><h2>Source &amp; access evidence</h2><p>Original request status and later normalization status are separate facts. Successful sparse queries do not establish the oldest entitlement date or independent event-database completeness.</p>')
    snapshots={}
    for source in audit['source_evidence']:
        for part in source['partitions']:
            if part['snapshot_id']:snapshots.setdefault(part['snapshot_id'],[]).append(part)
        rows=[[e(p['symbol']),e(p['endpoint']),e(p['start']+' → '+p['end']),e(str(p['observed_start'] or 'Unknown')+' → '+str(p['observed_end'] or 'unknown')),e(p['row_count'] if p['row_count'] is not None else 'Unknown'),e(p['status']),e(p['normalized_status']),e(p['access_evidence']),link(anchor('snapshot',p['snapshot_id']),'Snapshot') if p['snapshot_id'] else 'None'] for p in source['partitions']]
        meta={k:v for k,v in source.items() if k!='partitions'}
        out.append(details(e(source['selection'].capitalize())+' acquisition · '+e(source['status'])+' · as of '+e(source['as_of']),pretty(meta)+table(['Ticker','Endpoint','Requested','Observed','Rows','Original status','Normalized status','Access evidence','Binding'],rows)))
    for snapshot,parts in sorted(snapshots.items()):out.append(details('Snapshot '+code(snapshot),pretty(parts),anchor('snapshot',snapshot)))
    references={canonical(r):r for r in _all_refs(audit)+_all_refs(tables.get('actions',[]))}
    for _,ref in sorted(references.items()):
        content=pretty(ref)+(link(anchor('snapshot',ref['snapshot_id']),'Captured snapshot / endpoint binding') if ref['snapshot_id'] in snapshots else '<p>Binding is retained in the saved audit manifest.</p>')
        out.append(details('Raw pointer · page '+e(ref['page_index'])+' '+e(ref['json_pointer']),content,anchor('evidence',ref)))
    if audit['input_manifest'] is not None:out.append(details('Canonical table inventory &amp; hashes',pretty(audit['input_manifest'])))
    out.append('</section><section id="reproduce"><h2>Reproduce this presentation offline</h2><p>Use the locked Drift environment and the saved audit. This command renders; it does not rerun the audit or recalculate returns.</p>')
    command='conda activate drift\npython -m drift_data report --config configs/data_v1.toml \\\n  --dataset '+audit['dataset_id']+' \\\n  --audit '+audit['audit_id']
    out.append('<pre>'+e(command)+'</pre>')
    base='../../../'+audit['audit_id']+'/'
    out.append('<p>'+' · '.join('<a href="'+base+name+'">'+label+'</a>' for name,label in [('quality.json','Authoritative quality JSON'),('issues.csv','Findings CSV'),('coverage.csv','Coverage CSV'),('manifest.json','Audit manifest')])+'</p><h3>Limitations retained from the saved audit</h3><ul>'+''.join('<li>'+e(value)+'</li>' for value in audit['limitations'])+'</ul>')
    out.append('<p class="muted">Credential-like values and private paths are omitted from HTML. JSON remains authoritative. The original audit’s stage limitations are historical evidence; rendering does not rewrite them. Portable rebuild, Docker and final data acceptance remain separate work.</p></section><footer>Drift data foundation · '+e(VERSION)+' · Local, script-free presentation of saved evidence. No profitability, signals, portfolios or execution results.</footer></main></body></html>')
    return ''.join(out).encode()
