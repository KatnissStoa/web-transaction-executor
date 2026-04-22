from __future__ import annotations

from typing import Any, Dict, List

from ..browser import capture, detect_login_checkpoint, detect_otp_checkpoint
from ..state_store import run_artifacts_dir, save_run


DEFAULT_ENTRY_URL = "https://www.linkedin.com/feed/"


def _entry_url(payload: Dict[str, Any]) -> str:
    url = payload.get("start_url") or payload.get("composer_url")
    if isinstance(url, str) and url.strip():
        return url.strip()
    return DEFAULT_ENTRY_URL


def _upload_assets(page, asset_paths: List[str]) -> None:
    # LinkedIn typically uses a hidden file input in the modal after clicking "Add media".
    # Best-effort: set any file inputs we can find.
    file_inputs = page.locator("input[type='file']")
    if file_inputs.count() == 0:
        raise RuntimeError("no file input found for asset upload")
    file_inputs.first.set_input_files(asset_paths)


def _open_composer(page) -> None:
    candidates = [
        "button:has-text('Start a post')",
        "button:has-text('\u5f00\u59cb\u53d1\u5e16')",
        "button:has-text('Create a post')",
        "div:has-text('Start a post')",
    ]
    for sel in candidates:
        try:
            page.locator(sel).first.click(timeout=8000)
            return
        except Exception:
            continue
    # If not found, continue without raising; user might already be in composer.


def _fill_caption(page, caption: str) -> None:
    # LinkedIn uses contenteditable div inside modal.
    candidates = [
        "div[contenteditable='true']",
        "textarea",
    ]
    for sel in candidates:
        loc = page.locator(sel).first
        if loc.count() == 0:
            continue
        try:
            loc.click(timeout=8000)
            loc.fill(caption, timeout=8000)
            return
        except Exception:
            continue
    raise RuntimeError("no caption editor found")


def start(run: Dict[str, Any], page, payload: Dict[str, Any]) -> Dict[str, Any]:
    run_id = run["run_id"]
    page.goto(_entry_url(payload), wait_until="domcontentloaded")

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

    _open_composer(page)

    asset_urls = payload.get("asset_urls") or []
    caption = payload.get("caption") or ""
    if caption:
        _fill_caption(page, caption)
    if asset_urls:
        _upload_assets(page, asset_urls)

    path = run_artifacts_dir(run_id) / "preview.png"
    evidence = [capture(page, path)]

    run["status"] = "awaiting_approval"
    run["step"] = "approval_publish"
    run["last_url"] = page.url
    save_run(run)

    summary = {"site": run.get("site"), "publish_mode": "immediate"}
    return {
        "status": "awaiting_approval",
        "run_id": run_id,
        "checkpoint": {"type": "approval", "summary": summary},
        "evidence": evidence,
    }


def resume(run: Dict[str, Any], page, resume_payload: Dict[str, Any]) -> Dict[str, Any]:
    run_id = run["run_id"]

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
        path = run_artifacts_dir(run_id) / "preview.png"
        evidence = [capture(page, path)]
        run["status"] = "awaiting_approval"
        run["step"] = "approval_publish"
        run["last_url"] = page.url
        save_run(run)
        summary = {"site": run.get("site"), "publish_mode": "immediate"}
        return {
            "status": "awaiting_approval",
            "run_id": run_id,
            "checkpoint": {"type": "approval", "summary": summary},
            "evidence": evidence,
        }

    publish_candidates = [
        "button:has-text('Post')",
        "button:has-text('\u53d1\u5e03')",
        "button:has-text('\u53d1\u5e03\u5e16\u5b50')",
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
    return {
        "status": "succeeded",
        "run_id": run_id,
        "result": {"site": run.get("site"), "action": "publish"},
        "evidence": evidence,
    }
