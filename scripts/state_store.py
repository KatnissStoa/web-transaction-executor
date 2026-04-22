from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from .common import (
    atomic_write_json,
    artifacts_dir,
    isoformat,
    parse_iso8601,
    read_json,
    remove_tree,
    runs_dir,
    utc_now,
)


@dataclass(frozen=True)
class RunPaths:
    run_file: Path
    artifacts_dir: Path


def _paths(run_id: str) -> RunPaths:
    return RunPaths(
        run_file=runs_dir() / f"{run_id}.json",
        artifacts_dir=artifacts_dir() / run_id,
    )


def create_run(*, run_id: str, task_type: str, site: str, payload: Dict[str, Any], policy: Dict[str, Any]) -> Dict[str, Any]:
    now = utc_now()
    ttl_hours = int(policy.get("ttl_hours", 24))
    run = {
        "run_id": run_id,
        "task_type": task_type,
        "site": site,
        "status": "running",
        "payload": payload,
        "session": {},
        "step": "init",
        "policy": policy,
        "writeback_allowed": bool(policy.get("writeback_allowed", False)),
        "created_at": isoformat(now),
        "updated_at": isoformat(now),
        "expires_at": isoformat(now + timedelta(hours=ttl_hours)),
    }
    paths = _paths(run_id)
    paths.artifacts_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(paths.run_file, run)
    return run


def load_run(run_id: str) -> Dict[str, Any]:
    return read_json(_paths(run_id).run_file)


def save_run(run: Dict[str, Any]) -> None:
    run = dict(run)
    run["updated_at"] = isoformat(utc_now())
    atomic_write_json(_paths(run["run_id"]).run_file, run)


def delete_run(run_id: str) -> None:
    paths = _paths(run_id)
    remove_tree(paths.run_file)
    remove_tree(paths.artifacts_dir)


def is_expired(run: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    now = now or utc_now()
    expires_at = run.get("expires_at")
    if not isinstance(expires_at, str) or not expires_at:
        return True
    try:
        exp = parse_iso8601(expires_at)
    except Exception:
        return True
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return now >= exp.astimezone(timezone.utc)


def cleanup_expired_runs() -> int:
    count = 0
    if not runs_dir().exists():
        return 0
    for run_file in runs_dir().glob("*.json"):
        try:
            run = read_json(run_file)
        except Exception:
            # Corrupt run file: remove it + any artifacts.
            run_id = run_file.stem
            delete_run(run_id)
            count += 1
            continue
        if is_expired(run):
            delete_run(run.get("run_id", run_file.stem))
            count += 1
    return count


def run_artifacts_dir(run_id: str) -> Path:
    path = _paths(run_id).artifacts_dir
    path.mkdir(parents=True, exist_ok=True)
    return path

