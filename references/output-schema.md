# Output Schema (v1)

All responses are JSON objects.

```json
{
  "status": "needs_input" | "awaiting_login" | "awaiting_otp" | "awaiting_approval" | "succeeded" | "failed",
  "run_id": "run_...",
  "missing_fields": [],
  "checkpoint": {},
  "result": {},
  "evidence": []
}
```

## needs_input

- `missing_fields`: list of required payload keys still missing

## awaiting_login

- `checkpoint.type == "login"`
- `checkpoint.viewer_url`: Steel viewer URL (if available)
- `evidence`: includes `runtime/artifacts/<run_id>/login.png`

## awaiting_otp

- `checkpoint.type == "otp"`
- `checkpoint.channel_hint`: `sms` | `email` | `unknown`

## awaiting_approval

- `checkpoint.type == "approval"`
- `checkpoint.summary`: risk-relevant summary for the final action
- `evidence`: includes `runtime/artifacts/<run_id>/preview.png`

## succeeded

- `result`: site + action + (optional) effective_date/publish_at
- `evidence`: includes `runtime/artifacts/<run_id>/success.png`

## failed

- `error.message`
- `evidence`: best-effort includes `runtime/artifacts/<run_id>/failure.png`

