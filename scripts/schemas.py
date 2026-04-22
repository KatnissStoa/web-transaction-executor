from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional, Tuple

from .common import SkillPolicy, ValidationError

Mode = Literal["start", "resume"]
TaskType = Literal["social_publish", "subscription_cancel"]


@dataclass(frozen=True)
class TaskInput:
    mode: Mode
    task_type: TaskType
    site: str
    payload: Dict[str, Any]
    policy: SkillPolicy
    run_id: Optional[str] = None
    resume_payload: Optional[Dict[str, Any]] = None


def _missing(fields: List[str], key: str, payload: Dict[str, Any]) -> None:
    value = payload.get(key)
    if value is None:
        fields.append(key)
        return
    if isinstance(value, str) and not value.strip():
        fields.append(key)
        return
    if isinstance(value, list) and len(value) == 0:
        fields.append(key)


def validate_and_normalize_input(raw: Dict[str, Any]) -> Tuple[TaskInput, List[str]]:
    if not isinstance(raw, dict):
        raise ValidationError("input must be a JSON object")

    mode = raw.get("mode")
    if mode not in ("start", "resume"):
        raise ValidationError("mode must be 'start' or 'resume'")

    task_type = raw.get("task_type")
    if task_type not in ("social_publish", "subscription_cancel"):
        raise ValidationError("task_type must be 'social_publish' or 'subscription_cancel'")

    site = raw.get("site")
    if not isinstance(site, str) or not site.strip():
        raise ValidationError("site must be a non-empty string")

    payload = raw.get("payload") if mode == "start" else raw.get("payload", {})
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValidationError("payload must be an object")

    policy = SkillPolicy.from_input(raw.get("policy") or {})

    run_id = raw.get("run_id")
    resume_payload = raw.get("resume_payload")
    if mode == "resume":
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValidationError("run_id is required for resume")
        if resume_payload is None:
            resume_payload = {}
        if not isinstance(resume_payload, dict):
            raise ValidationError("resume_payload must be an object")

    missing_fields: List[str] = []
    if mode == "start":
        missing_fields = missing_fields_for_start(task_type, payload)

    task_input = TaskInput(
        mode=mode,
        task_type=task_type,
        site=site.strip().lower(),
        payload=payload,
        policy=policy,
        run_id=run_id,
        resume_payload=resume_payload,
    )
    return task_input, missing_fields


def missing_fields_for_start(task_type: TaskType, payload: Dict[str, Any]) -> List[str]:
    missing_fields: List[str] = []
    if task_type == "social_publish":
        _missing(missing_fields, "caption", payload)
        _missing(missing_fields, "asset_urls", payload)
        publish_mode = payload.get("publish_mode")
        if publish_mode == "schedule":
            _missing(missing_fields, "publish_at", payload)
    elif task_type == "subscription_cancel":
        # Minimal v1 input: allow cancel_mode missing; flow can infer.
        pass
    return missing_fields


def output_needs_input(run_id: str, missing_fields: List[str]) -> Dict[str, Any]:
    return {
        "status": "needs_input",
        "run_id": run_id,
        "missing_fields": missing_fields,
    }


def output_failed(run_id: str, message: str, evidence: Optional[List[str]] = None) -> Dict[str, Any]:
    obj: Dict[str, Any] = {
        "status": "failed",
        "run_id": run_id,
        "error": {"message": message},
        "evidence": evidence or [],
    }
    return obj
