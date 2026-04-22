from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, Tuple

# Allow running as a script: `python scripts/run_task.py ...`
if __package__ is None or __package__ == "":
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.browser import close_browser, connect_browser, capture  # type: ignore
from scripts.common import FlowError, ValidationError, ensure_dirs, generate_run_id, load_dotenv_file  # type: ignore
from scripts.schemas import (  # type: ignore
    TaskInput,
    missing_fields_for_start,
    output_failed,
    output_needs_input,
    validate_and_normalize_input,
)
from scripts.state_store import cleanup_expired_runs, create_run, is_expired, load_run, run_artifacts_dir, save_run  # type: ignore
from scripts.steel_session import build_ws_endpoint, create_session  # type: ignore

_REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv_file(_REPO_ROOT / ".env")


def _read_input() -> Dict[str, Any]:
    if len(sys.argv) >= 2 and sys.argv[1] not in {"-", "--"}:
        return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    return json.loads(raw)


def _merge_payload(run: Dict[str, Any], resume_payload: Dict[str, Any]) -> None:
    patch = (resume_payload or {}).get("payload_patch")
    if isinstance(patch, dict) and patch:
        run["payload"] = dict(run.get("payload", {}), **patch)


def _select_flow(task_type: str, site: str):
    if task_type == "social_publish":
        if site == "xiaohongshu":
            from scripts.flows import social_xiaohongshu as flow  # type: ignore

            return flow
        if site == "linkedin":
            from scripts.flows import social_linkedin as flow  # type: ignore

            return flow
        raise ValidationError(f"unsupported site for social_publish: {site}")
    if task_type == "subscription_cancel":
        if site == "iqiyi":
            from scripts.flows import subscription_iqiyi as flow  # type: ignore

            return flow
        raise ValidationError(f"unsupported site for subscription_cancel: {site}")
    raise ValidationError(f"unsupported task_type: {task_type}")


def _maybe_capture_failure(run_id: str, page) -> str | None:
    try:
        path = run_artifacts_dir(run_id) / "failure.png"
        return capture(page, path)
    except Exception:
        return None


def _execute_start(task: TaskInput, missing_fields: list[str]) -> Dict[str, Any]:
    run_id = generate_run_id()
    run = create_run(
        run_id=run_id,
        task_type=task.task_type,
        site=task.site,
        payload=task.payload,
        policy={
            "require_final_approval": task.policy.require_final_approval,
            "ttl_hours": task.policy.ttl_hours,
            "writeback_allowed": task.policy.writeback_allowed,
        },
    )

    if missing_fields:
        run["status"] = "needs_input"
        run["step"] = "needs_input"
        run["missing_fields"] = missing_fields
        save_run(run)
        return output_needs_input(run_id, missing_fields)

    try:
        session_info, ws_endpoint = create_session(
            {
                # Keep sessions alive long enough for interactive checkpoints.
                "timeout": task.policy.ttl_hours * 60 * 60 * 1000,
            }
        )
        run["session"] = session_info
        run["step"] = "connected"
        save_run(run)

        bundle = connect_browser(ws_endpoint)
        try:
            flow = _select_flow(task.task_type, task.site)
            out = flow.start(run, bundle.page, run.get("payload", {}))
            return out
        except Exception as e:
            evidence: list[str] = []
            failure = _maybe_capture_failure(run_id, bundle.page)
            if failure:
                evidence.append(failure)
            run["status"] = "failed"
            run["step"] = "failed"
            run["error"] = {"message": str(e)}
            save_run(run)
            return output_failed(run_id, str(e), evidence=evidence)
        finally:
            close_browser(bundle)
    except Exception as e:
        run["status"] = "failed"
        run["step"] = "failed"
        run["error"] = {"message": str(e)}
        save_run(run)
        return output_failed(run_id, str(e), evidence=[])


def _execute_resume(task: TaskInput) -> Dict[str, Any]:
    assert task.run_id
    run = load_run(task.run_id)
    if is_expired(run):
        return output_failed(task.run_id, "run expired (TTL exceeded); start a new run", evidence=[])

    resume_payload = task.resume_payload or {}
    _merge_payload(run, resume_payload)
    save_run(run)

    session_id = (run.get("session") or {}).get("steel_session_id")
    if not session_id:
        # Likely resuming a `needs_input` run; validate required fields again.
        missing = missing_fields_for_start(run.get("task_type"), run.get("payload", {}))
        if missing:
            run["status"] = "needs_input"
            run["step"] = "needs_input"
            run["missing_fields"] = missing
            save_run(run)
            return output_needs_input(task.run_id, missing)

        try:
            session_info, ws_endpoint = create_session(
                {
                    "timeout": int(run.get("policy", {}).get("ttl_hours", 24)) * 60 * 60 * 1000,
                }
            )
            run["session"] = session_info
            run["step"] = "connected"
            save_run(run)

            bundle = connect_browser(ws_endpoint)
            try:
                flow = _select_flow(run.get("task_type"), run.get("site"))
                out = flow.start(run, bundle.page, run.get("payload", {}))
                return out
            except Exception as e:
                evidence: list[str] = []
                failure = _maybe_capture_failure(task.run_id, bundle.page)
                if failure:
                    evidence.append(failure)
                run["status"] = "failed"
                run["step"] = "failed"
                run["error"] = {"message": str(e)}
                save_run(run)
                return output_failed(task.run_id, str(e), evidence=evidence)
            finally:
                close_browser(bundle)
        except Exception as e:
            run["status"] = "failed"
            run["step"] = "failed"
            run["error"] = {"message": str(e)}
            save_run(run)
            return output_failed(task.run_id, str(e), evidence=[])

    # Rebuild ws endpoint at runtime (do not persist apiKey).
    try:
        from scripts.steel_session import _require_api_key  # type: ignore

        api_key = _require_api_key()
        ws_endpoint = build_ws_endpoint(api_key=api_key, session_id=session_id)

        bundle = connect_browser(ws_endpoint)
        try:
            last_url = run.get("last_url")
            if isinstance(last_url, str) and last_url.strip():
                try:
                    bundle.page.goto(last_url.strip(), wait_until="domcontentloaded")
                except Exception:
                    pass
            flow = _select_flow(run.get("task_type"), run.get("site"))
            out = flow.resume(run, bundle.page, resume_payload)
            return out
        except Exception as e:
            evidence: list[str] = []
            failure = _maybe_capture_failure(task.run_id, bundle.page)
            if failure:
                evidence.append(failure)
            run["status"] = "failed"
            run["step"] = "failed"
            run["error"] = {"message": str(e)}
            save_run(run)
            return output_failed(task.run_id, str(e), evidence=evidence)
        finally:
            close_browser(bundle)
    except Exception as e:
        run["status"] = "failed"
        run["step"] = "failed"
        run["error"] = {"message": str(e)}
        save_run(run)
        return output_failed(task.run_id, str(e), evidence=[])


def main() -> None:
    ensure_dirs()
    cleanup_expired_runs()

    try:
        raw = _read_input()
        task, missing = validate_and_normalize_input(raw)

        if task.mode == "start":
            out = _execute_start(task, missing)
        else:
            out = _execute_resume(task)
    except ValidationError as e:
        # No run_id in this case.
        out = {"status": "failed", "run_id": "run_unknown", "error": {"message": str(e)}, "evidence": []}
    except Exception as e:
        out = {
            "status": "failed",
            "run_id": "run_unknown",
            "error": {"message": str(e), "trace": traceback.format_exc(limit=10)},
            "evidence": [],
        }

    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2))
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
