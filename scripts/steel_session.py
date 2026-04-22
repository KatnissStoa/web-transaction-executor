from __future__ import annotations

import os
from typing import Any, Dict, Optional, Tuple

from .common import ConfigError, redact_ws_endpoint


def _require_api_key() -> str:
    api_key = os.getenv("STEEL_API_KEY")
    if not api_key:
        raise ConfigError("missing STEEL_API_KEY env var")
    return api_key


def build_ws_endpoint(*, api_key: str, session_id: str) -> str:
    return f"wss://connect.steel.dev?apiKey={api_key}&sessionId={session_id}"


def create_session(options: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], str]:
    """
    Returns (session_info_for_run_file, ws_endpoint_for_runtime_use)
    - session_info_for_run_file: redacted, safe to persist in sandbox run store
    - ws_endpoint_for_runtime_use: includes apiKey, do NOT persist
    """
    api_key = _require_api_key()
    options = options or {}

    try:
        from steel import Steel  # type: ignore
    except Exception as e:  # pragma: no cover
        raise ConfigError("steel-sdk is required (pip install steel-sdk)") from e

    client = Steel(steel_api_key=api_key)

    create_kwargs: Dict[str, Any] = {}
    # Accept both snake_case and camelCase keys from callers.
    if "use_proxy" in options or "useProxy" in options:
        create_kwargs["use_proxy"] = bool(options.get("use_proxy", options.get("useProxy")))
    if "solve_captcha" in options or "solveCaptcha" in options:
        create_kwargs["solve_captcha"] = bool(options.get("solve_captcha", options.get("solveCaptcha")))
    if "timeout" in options and options["timeout"] is not None:
        create_kwargs["timeout"] = int(options["timeout"])
    if "user_agent" in options or "userAgent" in options:
        create_kwargs["user_agent"] = options.get("user_agent", options.get("userAgent"))
    if "block_ads" in options or "blockAds" in options:
        create_kwargs["block_ads"] = bool(options.get("block_ads", options.get("blockAds")))

    session = client.sessions.create(**create_kwargs)

    session_id = getattr(session, "id", None)
    if not session_id:
        raise ConfigError("Steel session create returned no session id")

    viewer_url = (
        getattr(session, "session_viewer_url", None)
        or getattr(session, "sessionViewerUrl", None)
        or getattr(session, "viewer_url", None)
        or getattr(session, "viewerUrl", None)
    )

    ws_endpoint = build_ws_endpoint(api_key=api_key, session_id=session_id)
    session_info = {
        "steel_session_id": session_id,
        "viewer_url": viewer_url,
        "ws_endpoint": redact_ws_endpoint(ws_endpoint),
    }
    return session_info, ws_endpoint


def release_session(session_id: str) -> None:
    api_key = _require_api_key()
    try:
        from steel import Steel  # type: ignore
    except Exception:  # pragma: no cover
        return
    client = Steel(steel_api_key=api_key)
    try:
        client.sessions.release(session_id)
    except Exception:
        # Best-effort cleanup only.
        return

