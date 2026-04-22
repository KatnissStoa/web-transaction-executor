from __future__ import annotations

import json
import os
import secrets
import shutil
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional


class WebTxError(Exception):
    pass


class ConfigError(WebTxError):
    pass


class ValidationError(WebTxError):
    def __init__(self, message: str, missing_fields: Optional[list[str]] = None):
        super().__init__(message)
        self.missing_fields = missing_fields or []


class FlowError(WebTxError):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def isoformat(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_iso8601(value: str) -> datetime:
    # Accept either Z or offset.
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def generate_run_id(prefix: str = "run") -> str:
    # Not UUID to keep compact, still highly unique in practice.
    return f"{prefix}_{secrets.token_hex(8)}"


def skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def runtime_root() -> Path:
    return skill_root() / "runtime"


def runs_dir() -> Path:
    return runtime_root() / "runs"


def artifacts_dir() -> Path:
    return runtime_root() / "artifacts"


def ensure_dirs() -> None:
    runs_dir().mkdir(parents=True, exist_ok=True)
    artifacts_dir().mkdir(parents=True, exist_ok=True)


def atomic_write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def remove_tree(path: Path) -> None:
    if not path.exists():
        return
    if path.is_file() or path.is_symlink():
        path.unlink(missing_ok=True)
        return
    shutil.rmtree(path, ignore_errors=True)


def redact_ws_endpoint(ws_endpoint: str) -> str:
    # Redact apiKey query param value if present.
    # Keep structure for debugging without leaking secrets into run files.
    if "apiKey=" not in ws_endpoint:
        return ws_endpoint
    before, after = ws_endpoint.split("apiKey=", 1)
    if "&" in after:
        _, rest = after.split("&", 1)
        return f"{before}apiKey=***&{rest}"
    return f"{before}apiKey=***"


def load_dotenv_file(path: Path) -> None:
    """Load KEY=VALUE pairs into os.environ if the key is not already set."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line.removeprefix("export ").strip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key not in os.environ:
            os.environ[key] = value


def env_flag(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass(frozen=True)
class SkillPolicy:
    require_final_approval: bool = True
    ttl_hours: int = 24
    writeback_allowed: bool = False

    @staticmethod
    def from_input(policy: Dict[str, Any] | None) -> "SkillPolicy":
        policy = policy or {}
        return SkillPolicy(
            require_final_approval=bool(policy.get("require_final_approval", True)),
            ttl_hours=int(policy.get("ttl_hours", 24)),
            writeback_allowed=bool(policy.get("writeback_allowed", False)),
        )


def sleep_ms(ms: int) -> None:
    time.sleep(ms / 1000.0)

