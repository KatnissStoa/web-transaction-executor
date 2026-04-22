# Input Schema (v1)

Only two input modes are supported.

## start

```json
{
  "mode": "start",
  "task_type": "social_publish" | "subscription_cancel",
  "site": "xiaohongshu" | "linkedin" | "iqiyi",
  "payload": {},
  "policy": {
    "require_final_approval": true,
    "ttl_hours": 24,
    "writeback_allowed": false
  }
}
```

Notes:
- `payload` keys are task/site specific.
- For `social_publish`, v1 requires: `caption`, `asset_urls` and if `publish_mode == "schedule"` then `publish_at`.
- Missing required fields returns `needs_input` with a `run_id`.

## resume

```json
{
  "mode": "resume",
  "task_type": "social_publish" | "subscription_cancel",
  "site": "xiaohongshu" | "linkedin" | "iqiyi",
  "run_id": "run_...",
  "resume_payload": {
    "approval": "approved",
    "payload_patch": {}
  }
}
```

Notes:
- `approval` is only used at `awaiting_approval` checkpoints.
- `payload_patch` can be used to supply missing fields (e.g. continue after `needs_input`).

