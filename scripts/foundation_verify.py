"""D12 offline native acceptance; prints local evidence, never a release approval."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import socket
import tempfile
from unittest.mock import patch

from drift_data.config import load_config, ConfigError
from drift_data.quality.artifacts import read as read_audit
from drift_data.reporting.run import report
from drift_data.reproduction.bundle import verify as verify_bundle, replay
from drift_data.reproduction.run import reproduce, safe_path, environment
from drift_data.storage.store import Store, StorageError, digest
from drift_data.schemas import ContractError


def blocked(*args, **kwargs):
    raise StorageError('Network access forbidden during foundation verification.')


def inventory(config):
    """Hash existing evidence only; SQLite/lock internals are mutable bookkeeping."""
    result = {}
    for root in (config.data_root, config.reports_root):
        safe_path(root)
        for path in root.rglob('*'):
            safe_path(path)
            if path.is_file() and not (root == config.data_root and
                    (path.name.startswith('catalog.sqlite3') or 'locks' in path.relative_to(root).parts)):
                result[path] = digest(path.read_bytes())
    return result


def unchanged(before):
    if any(not p.is_file() or p.is_symlink() or digest(p.read_bytes()) != h for p,h in before.items()):
        raise StorageError('Existing foundation evidence changed.')


def verify(config, dataset, audit_id, bundle):
    """All checks are guarded, including callers importing this module in tests."""
    with ExitStack() as stack:
        for target in ('socket.socket.connect','socket.socket.connect_ex',
                       'socket.create_connection','socket.getaddrinfo',
                       'drift_data.provider.auth.resolve_credential'):
            stack.enter_context(patch(target, side_effect=blocked))
        before = inventory(config)
        sealed = verify_bundle(bundle)
        inputs = sealed['build_inputs']
        if (inputs['dataset_id'], inputs['audit_id']) != (dataset, audit_id):
            raise StorageError('Acceptance bundle selects different evidence.')
        saved = read_audit(config, Store(config.data_root), dataset, audit_id)
        first, code = reproduce(config, dataset, audit_id)
        second, again = reproduce(config, dataset, audit_id)
        if code or again or first != second or not first['saved_audit_compared']:
            raise StorageError('Repeated foundation reproduction failed.')
        html = report(config, dataset, audit_id)
        if html != report(config, dataset, audit_id) or html['audit_dataset_ready'] != saved['dataset_ready']:
            raise StorageError('Saved audit/HTML reconciliation failed.')
        with tempfile.TemporaryDirectory(prefix='drift-d12-') as temporary:
            portable = replay(bundle, Path(temporary)/'replay')
            if not portable['matched'] or portable['reproduction_id'] != first['reproduction_id']:
                raise StorageError('Portable foundation reproduction differs.')
        unchanged(before)
        gates = saved['capabilities']['aggregate']
        # Daily-first requirements exclude minute/payment metadata capabilities.
        required = ('raw_prices_ready','total_returns_ready','aligned_pair_ready')
        real_data_accepted = all(gates[name]['ready'] is True for name in required)
        return {'version':1, 'scope':'native_offline_acceptance_only',
            'dataset_id':dataset, 'audit_id':audit_id, 'bundle_id':sealed['bundle_id'],
            'environment':environment(), 'native_reproduction':first,
            'html':html, 'portable_replay_matched':True,
            'portable_workspace_retained':False, 'existing_files_unchanged':len(before),
            'counts':saved['counts'], 'envelopes':saved['envelopes'],
            'capabilities':gates, 'source_evidence':saved['source_evidence'],
            'issue_rules':sorted({r['rule'] for r in saved['issues']}),
            'severity_counts':{s:sum(r['severity']==s for r in saved['issues']) for s in ('error','warning','info')},
            'required_capabilities':list(required), 'real_data_accepted':real_data_accepted,
            'engineering_complete':False,
            'pending':['local_mac_docker','saved_market_data_container_parity','final_human_acceptance'],
            'network_guard_active':True, 'network_requests':0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True)
    parser.add_argument('--dataset',required=True)
    parser.add_argument('--audit',required=True)
    parser.add_argument('--bundle',required=True,type=Path)
    args = parser.parse_args()
    try:
        value = verify(load_config(args.config), args.dataset, args.audit, args.bundle)
    except (StorageError, ConfigError, ContractError, OSError, ValueError, KeyError):
        print(json.dumps({'error':'foundation_verification_failed','engineering_complete':False,'real_data_accepted':False}))
        return 6
    print(json.dumps(value,sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
