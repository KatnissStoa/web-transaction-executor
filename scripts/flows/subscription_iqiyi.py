from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

from ..browser import capture, detect_login_checkpoint, detect_otp_checkpoint
from ..state_store import run_artifacts_dir, save_run


DEFAULT_ENTRY_URL = "https://vip.iqiyi.com/"


def _entry_url(payload: Dict[str, Any]) -> str:
    url = payload.get("start_url") or payload.get("account_url")
    if isinstance(url, str) and url.strip():
        return url.strip()
    return DEFAULT_ENTRY_URL


def _extract_effective_date(text: str) -> Optional[str]:
    # Match ISO-style dates or Chinese-written calendar dates on the page.
    m = re.search(r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if m:
        y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
        return f"{y}-{mo:02d}-{d:02d}"
    m = re.search(r"(20\d{2})\s*" + "\u5e74" + r"\s*(\d{1,2})\s*" + "\u6708" + r"\s*(\d{1,2})\s*" + "\u65e5", text)
    if m:
        y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
        return f"{y}-{mo:02d}-{d:02d}"
    return None


def _best_effort_navigate_to_autorenew(page) -> None:
    # Try common navigation texts. Site UI may change; this is best-effort only.
    candidates = [
        "text=\u7eed\u8d39\u7ba1\u7406",
        "text=\u81ea\u52a8\u7eed\u8d39",
        "text=\u7ba1\u7406\u81ea\u52a8\u7eed\u8d39",
        "text=\u6211\u7684\u4f1a\u5458",
        "text=\u4f1a\u5458\u4e2d\u5fc3",
    ]
    for sel in candidates:
        try:
            page.locator(sel).first.click(timeout=8000)
            page.wait_for_timeout(800)
        except Exception:
            continue


def _detect_cancel_mode_and_date(page) -> Tuple[str, Optional[str]]:
    content = ""
    try:
        content = page.content()
    except Exception:
        pass
    text = content
    effective = _extract_effective_date(text) if text else None

    cancel_mode = "turn_off_auto_renew"
    if page.locator("text=\u7acb\u5373\u53d6\u6d88").count() > 0 or page.locator("text=\u53d6\u6d88\u4f1a\u5458").count() > 0:
        cancel_mode = "cancel_membership"
    if page.locator("text=\u5173\u95ed\u81ea\u52a8\u7eed\u8d39").count() > 0:
        cancel_mode = "turn_off_auto_renew"
    return cancel_mode, effective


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

    _best_effort_navigate_to_autorenew(page)
    cancel_mode, effective = _detect_cancel_mode_and_date(page)

    path = run_artifacts_dir(run_id) / "preview.png"
    evidence = [capture(page, path)]

    run["status"] = "awaiting_approval"
    run["step"] = "approval_cancel"
    run["payload"] = dict(run.get("payload", {}), cancel_mode=cancel_mode, effective_date=effective)
    run["last_url"] = page.url
    save_run(run)

    summary = {
        "site": run.get("site"),
        "cancel_mode": cancel_mode,
        "effective_date": effective,
    }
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
    payload = run.get("payload", {})
    cancel_mode = payload.get("cancel_mode", "turn_off_auto_renew")
    effective = payload.get("effective_date")

    if approval != "approved":
        path = run_artifacts_dir(run_id) / "preview.png"
        evidence = [capture(page, path)]
        run["status"] = "awaiting_approval"
        run["step"] = "approval_cancel"
        run["last_url"] = page.url
        save_run(run)
        summary = {"site": run.get("site"), "cancel_mode": cancel_mode, "effective_date": effective}
        return {
            "status": "awaiting_approval",
            "run_id": run_id,
            "checkpoint": {"type": "approval", "summary": summary},
            "evidence": evidence,
        }

    # Approved: best-effort click for close-auto-renew / confirm / submit (zh-CN UI strings).
    clickers = [
        "text=\u5173\u95ed\u81ea\u52a8\u7eed\u8d39",
        "text=\u786e\u8ba4\u5173\u95ed",
        "text=\u786e\u8ba4",
        "button:has-text('\u786e\u8ba4')",
        "button:has-text('\u63d0\u4ea4')",
        "button:has-text('\u786e\u8ba4\u5173\u95ed\u81ea\u52a8\u7eed\u8d39')",
    ]
    for sel in clickers:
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
        "result": {
            "site": run.get("site"),
            "action": cancel_mode,
            "effective_date": effective,
        },
        "evidence": evidence,
    }
