"""Shared, credential-free dispatch reservations for sequential local callers."""
from datetime import datetime, timezone
import json
from drift_data.storage.store import canonical, _seal, _verify_manifest, StorageError


def read_dispatch(root):
    path=root/"provider_dispatch.json"
    if not path.exists():return None
    value=_verify_manifest(json.loads(path.read_bytes()))
    if set(value)!={"schema_version","last_dispatch_utc","manifest_hash"} or value["schema_version"]!=1:
        raise StorageError("Invalid provider dispatch ledger")
    remaining_wait(value["last_dispatch_utc"])
    return value["last_dispatch_utc"]


def record_dispatch(root,stamp,writer):
    writer(root/"provider_dispatch.json",canonical(_seal({"schema_version":1,"last_dispatch_utc":stamp})))


def remaining_wait(*stamps):
    values=[]
    for stamp in stamps:
        if stamp:
            value=datetime.fromisoformat(stamp)
            if value.tzinfo is None:raise StorageError("Invalid dispatch timestamp")
            values.append(value)
    return max(0.0,12-(datetime.now(timezone.utc)-max(values)).total_seconds()) if values else 0.0
