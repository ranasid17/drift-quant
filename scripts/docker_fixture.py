"""Create only synthetic D7/D8 replay inputs for native/container parity."""
import argparse
import json
from pathlib import Path
import sys


def fixture(source_root, output, expected):
    sys.path.insert(0,str(source_root/'tests'))
    from test_quality import AuditIntegrationTests
    from drift_data.quality.run import audit
    from drift_data.reproduction.run import reproduce
    from drift_data.reproduction.bundle import export_bundle
    case=AuditIntegrationTests('test_saved_source_audit_reproduces_and_csv_counts_match')
    case.setUpClass();case.setUp()
    try:
        summary,code=audit(case.config,case.dataset);assert code==0
        replay,code=reproduce(case.config,case.dataset,summary['audit_id']);assert code==0 and replay['matched']
        bundle=export_bundle(case.config,case.dataset,output,audit_id=summary['audit_id'],source_root=source_root)
        result={'dataset_id':case.dataset,'audit_id':summary['audit_id'],'bundle_id':bundle['bundle_id'],
            'tables':{k:v['rebuilt_logical_hash'] for k,v in replay['tables'].items()},
            'logical_quality_hash':replay['logical_quality_hash'],'network_requests':0}
        expected.write_text(json.dumps(result,sort_keys=True)+'\n')
    finally:case.doCleanups()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--expected',type=Path,required=True)
    args=parser.parse_args();fixture(args.source_root,args.output,args.expected)
