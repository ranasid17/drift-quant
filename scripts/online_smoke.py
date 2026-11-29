"""Manual bounded live acceptance. No raw values, credentials or paths in stdout."""
import argparse
from datetime import datetime, timedelta, timezone, date
import json
import sqlite3
from drift_data.config import load_config, ConfigError
from drift_data.acquisition.plan import create_plan
from drift_data.acquisition.fetch import fetch
from drift_data.provider.probe_calendar import freeze, availability_calendar, diagnostics
from drift_data.storage.store import StorageError
from drift_data.provider.errors import ProviderError


def main(argv=None):
    parser=argparse.ArgumentParser(description="Explicit online XOM/XLE acquisition smoke; at most 20 reserved attempts.")
    parser.add_argument("--online",action="store_true")
    parser.add_argument("--config",default="configs/data_v1.toml")
    args=parser.parse_args(argv)
    if not args.online:
        print("online_required");return 2
    try:
        config=load_config(args.config)
        captured=datetime.now(timezone.utc)
        calendar=availability_calendar(freeze(captured),captured)
        end=calendar["sessions"][-1]["date"]
        start=(date.fromisoformat(end)-timedelta(days=85)).isoformat()
        early=diagnostics(calendar)["early_close"]["date"]
        remaining=20;outputs=[]
        for selection,lower,upper in (("daily",start,end),("minute",early,early)):
            if remaining<1:break
            plan=create_plan(config,start=lower,end=upper,selection=selection,as_of=captured)
            result=fetch(config,plan_id=plan["plan_id"],online=True,max_attempts=remaining,deadline_seconds=600)
            remaining-=result["attempts_total"]
            outputs.append({k:result[k] for k in ("acquisition_id","plan_id","status","attempts_total","groups")})
            if result["status"]!="complete" or any(g["requested"] and not g["coverage_complete"] for g in result["groups"].values()):
                print(json.dumps({"status":"not_accepted","runs":outputs,"attempts_reserved":20-remaining},sort_keys=True));return 4
            if selection=="daily" and not any(p["endpoint"]=="dividends" and p["diagnostic"] and p["diagnostic"]["row_count"] for p in result["partitions"]):
                print(json.dumps({"status":"dividend_sample_missing","runs":outputs},sort_keys=True));return 5
        accepted=len(outputs)==2
        print(json.dumps({"status":"accepted" if accepted else "attempt_budget_exhausted","runs":outputs,"attempts_reserved":20-remaining},sort_keys=True))
        return 0 if accepted else 4
    except (ConfigError,StorageError,ProviderError,OSError,sqlite3.Error,ValueError,TypeError,KeyError):
        print("online_smoke_failed");return 2

if __name__=="__main__":raise SystemExit(main())
