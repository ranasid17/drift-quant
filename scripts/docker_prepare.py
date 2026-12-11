"""Create a private, caller-owned Docker workspace; never read credentials."""
import argparse
import os
from pathlib import Path
from drift_data.reproduction.run import safe_path
from drift_data.storage.store import StorageError, _write


def prepare(root):
    root=safe_path(root)
    uid,gid=os.getuid(),os.getgid()
    if uid==0:raise StorageError('Use a non-root owner for the Docker workspace.')
    if any((p/'manifest.json').is_file() for p in (root,*root.parents)):
        raise StorageError('Docker workspace overlaps an immutable artifact.')
    # A single-quoted dotenv value preserves spaces and literal dollar signs.
    quoted=str(root).replace('\\','\\\\').replace("'","\\'")
    if '\n' in quoted or '\r' in quoted:raise StorageError('Invalid Docker workspace path.')
    content=f"DRIFT_UID={uid}\nDRIFT_GID={gid}\nDRIFT_WORKSPACE='{quoted}'\n".encode()
    if root.exists() and any(root.iterdir()) and not (root/'.env').is_file():
        raise StorageError('Docker workspace is not an initialized workspace.')
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    if root.stat().st_uid!=uid or root.stat().st_mode & 0o077:
        raise StorageError('Docker workspace must be private and caller-owned.')
    for name in ('data','reports','replay'):
        path=safe_path(root/name);path.mkdir(exist_ok=True,mode=0o700)
        if path.stat().st_uid!=uid or path.stat().st_mode & 0o077:raise StorageError('Docker workspace owner mismatch.')
    env=safe_path(root/'.env')
    if env.exists():
        if env.stat().st_uid!=uid or env.stat().st_mode & 0o077:
            raise StorageError('Docker workspace configuration must be private.')
        if env.read_bytes()!=content:raise StorageError('Docker workspace configuration mismatch.')
    else:
        _write(env,content);env.chmod(0o600)
    return str(env)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',default='configs/docker-work')
    args=parser.parse_args()
    try:print(prepare(Path(args.root)))
    except (OSError,StorageError,ValueError):raise SystemExit('docker_workspace_failed') from None
