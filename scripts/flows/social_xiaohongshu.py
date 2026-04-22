from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ..browser import capture, detect_login_checkpoint, detect_otp_checkpoint
from ..state_store import run_artifacts_dir, save_run


DEFAULT_ENTRY_URL = "https://www.xiaohongshu.com/"


def _compose_url(payload: Dict[str, Any]) -> str:
    # Allow callers to override with a known-good entry point (platforms change often).
    url = payload.get("start_url") or payload.get("composer_url")
    if isinstance(url, str) and url.strip():
        return url.strip()
    return DEFAULT_ENTRY_URL


def _upload_assets(page, asset_paths: List[str]) -> None:
    # Heuristic: find first <input type=file>.
    file_input = page.locator("input[type='file']").first
    if file_input.count() == 0:
        raise RuntimeError("no file input found for asset upload")
    file_input.set_input_files(asset_paths)


def _fill_caption(page, caption: str) -> None:
    # Heuristic: common editor patterns.
    candidates = [
        "textarea",
        "[contenteditable='true']",
        "textarea[placeholder*='\u5199']",
        "textarea[placeholder*='\u5185\u5bb9']",
    ]
    for sel in candidates:
        loc = page.locator(sel).first
        if loc.count() == 0:
            continue
        try:
            loc.click(timeout=5000)
            loc.fill(caption, timeout=5000)
            return
        except Exception:
            continue
    raise RuntimeError("no caption editor found")


def _set_schedule_if_requested(page, payload: Dict[str, Any]) -> None:
    if payload.get("publish_mode") != "schedule":
        return
    # Scheduling UX varies; best-effort click into schedule UI, but do not guess.
    # We only record intent and leave final confirmation to awaiting_approval.
    return


def start(run: Dict[str, Any], page, payload: Dict[str, Any]) -> Dict[str, Any]:
    run_id = run["run_id"]
    page.goto(_compose_url(payload), wait_until="domcontentloaded")

    if detect_login_checkpoint(page):
        path = run_artifacts_dir(run_id) / "login.png"
        evidence = [capture(page, path)]
        run["status"] = "awaiting_login"
        run["step"] = "login"
        run["last_url"] = page.url
        save_run(run)
        return {
            "status": "awaiting_login",
            "run_id": run_id,
            "checkpoint": {"type": "login", "viewer_url": run.get("session", {}).get("viewer_url")},
            "evidence": evidence,
        }

    otp_channel = detect_otp_checkpoint(page)
    if otp_channel:
        run["status"] = "awaiting_otp"
        run["step"] = "otp"
        run["last_url"] = page.url
        save_run(run)
        return {
            "status": "awaiting_otp",
            "run_id": run_id,
            "checkpoint": {"type": "otp", "channel_hint": otp_channel},
            "evidence": [],
        }

    # Try to proceed with upload + caption on current page (may require manual navigation).
    asset_urls = payload.get("asset_urls") or []
    caption = payload.get("caption") or ""

    if asset_urls:
        _upload_assets(page, asset_urls)
    if caption:
        _fill_caption(page, caption)
    _set_schedule_if_requested(page, payload)

    path = run_artifacts_dir(run_id) / "preview.png"
    evidence = [capture(page, path)]

    run["status"] = "awaiting_approval"
    run["step"] = "approval_publish"
    run["last_url"] = page.url
    save_run(run)

    summary = {
        "site": run.get("site"),
        "publish_mode": payload.get("publish_mode", "immediate"),
        "publish_at": payload.get("publish_at"),
    }
    return {
        "status": "awaiting_approval",
        "run_id": run_id,
        "checkpoint": {"type": "approval", "summary": summary},
        "evidence": evidence,
    }


def resume(run: Dict[str, Any], page, resume_payload: Dict[str, Any]) -> Dict[str, Any]:
    run_id = run["run_id"]

    # Always re-check for login/otp first.
    if detect_login_checkpoint(page):
        path = run_artifacts_dir(run_id) / "login.png"
        evidence = [capture(page, path)]
        run["status"] = "awaiting_login"
        run["step"] = "login"
        run["last_url"] = page.url
        save_run(run)
        return {
            "status": "awaiting_login",
            "run_id": run_id,
            "checkpoint": {"type": "login", "viewer_url": run.get("session", {}).get("viewer_url")},
            "evidence": evidence,
        }

    otp_channel = detect_otp_checkpoint(page)
    if otp_channel:
        run["status"] = "awaiting_otp"
        run["step"] = "otp"
        run["last_url"] = page.url
        save_run(run)
        return {
            "status": "awaiting_otp",
            "run_id": run_id,
            "checkpoint": {"type": "otp", "channel_hint": otp_channel},
            "evidence": [],
        }

    approval = (resume_payload or {}).get("approval")
    if approval != "approved":
        # Stay in approval checkpoint.
        path = run_artifacts_dir(run_id) / "preview.png"
        evidence = [capture(page, path)]
        run["status"] = "awaiting_approval"
        run["step"] = "approval_publish"
        run["last_url"] = page.url
        save_run(run)
        payload = run.get("payload", {})
        summary = {
            "site": run.get("site"),
            "publish_mode": payload.get("publish_mode", "immediate"),
            "publish_at": payload.get("publish_at"),
        }
        return {
            "status": "awaiting_approval",
            "run_id": run_id,
            "checkpoint": {"type": "approval", "summary": summary},
            "evidence": evidence,
        }

    # Approved: attempt to click publish button.
    # NOTE: Selector will likely need tuning for the live site.
    publish_candidates = [
        "text=\u53d1\u5e03",
        "text=\u53d1\u5e03\u7b14\u8bb0",
        "button:has-text('\u53d1\u5e03')",
        "button:has-text('Publish')",
    ]
    for sel in publish_candidates:
        try:
            page.locator(sel).first.click(timeout=8000)
            break
        except Exception:
            continue

    path = run_artifacts_dir(run_id) / "success.png"
    evidence = [capture(page, path)]

    run["status"] = "succeeded"
    run["step"] = "done"
    run["last_url"] = page.url
    save_run(run)

    payload = run.get("payload", {})
    return {
        "status": "succeeded",
        "run_id": run_id,
        "result": {
            "site": run.get("site"),
            "action": "publish",
            "publish_mode": payload.get("publish_mode", "immediate"),
            "publish_at": payload.get("publish_at"),
        },
        "evidence": evidence,
    }
