# web-transaction-executor

Sandbox-only browser transaction execution skill (v1).

## Supported tasks (v1)

- `social_publish`: post / publish (currently adapted for `xiaohongshu`, `linkedin`)
- `subscription_cancel`: turn off auto-renew / cancel subscription (currently adapted for `iqiyi`)

## Operating rules (hard constraints)

- Runs in sandbox only; state is stored under this directory in `runtime/` (24-hour TTL, expired runs are cleaned up).
- Parameters may be collected or patched inside the skill (via `resume_payload.payload_patch`).
- By default, do not write accounts, cookies, credentials, OTPs, or session secrets back to the parent agent.
- High-risk submits must stop at `awaiting_approval`; stop at `awaiting_login` / `awaiting_otp` when login or OTP is detected.
- Important pages must be screenshotted to `runtime/artifacts/<run_id>/`, with relative paths returned in `evidence`.
- Main path uses **Steel + Playwright** (Playwright connects to Steel via `chromium.connect_over_cdp()`).

## Dependencies and environment

- Python 3.10+
- `steel-sdk` (import name: `steel`)
- `playwright` (install browsers: `playwright install chromium`)
- Environment variable: `STEEL_API_KEY`

> Note: this skill returns `failed` when dependencies or `STEEL_API_KEY` are missing; it does not leak secrets.

Playwright’s default browser cache may be unwritable in this environment; pin install and runtime to this skill directory:

- Install: `PLAYWRIGHT_BROWSERS_PATH=./.playwright-browsers .venv/bin/python -m playwright install chromium`
- Run: `PLAYWRIGHT_BROWSERS_PATH=./.playwright-browsers .venv/bin/python scripts/run_task.py`

## Invocation (two modes only)

### 1) start

Input (example):

```json
{
  "mode": "start",
  "task_type": "social_publish",
  "site": "xiaohongshu",
  "payload": {
    "caption": "Scheduled post: new product teaser",
    "asset_urls": ["/tmp/1.png"],
    "publish_mode": "schedule",
    "publish_at": "2026-04-23T20:00:00+08:00"
  },
  "policy": {
    "require_final_approval": true
  }
}
```

Outputs:

- Missing fields: `needs_input` (returns a `run_id`)
- Login required: `awaiting_login`
- OTP required: `awaiting_otp`
- Final confirmation page: `awaiting_approval`
- Completed: `succeeded`

### 2) resume

Input (example):

```json
{
  "mode": "resume",
  "task_type": "social_publish",
  "site": "xiaohongshu",
  "run_id": "run_xxx",
  "resume_payload": {
    "approval": "approved"
  }
}
```

Patch parameters (when the last response was `needs_input`):

```json
{
  "mode": "resume",
  "task_type": "social_publish",
  "site": "xiaohongshu",
  "run_id": "run_xxx",
  "resume_payload": {
    "payload_patch": {
      "caption": "Patched caption text",
      "asset_urls": ["/tmp/1.png"]
    }
  }
}
```

## Entry point

Single script: `web-transaction-executor/scripts/run_task.py`

- Reads JSON from `stdin` and prints a unified JSON result
- Or pass a JSON file path: `python scripts/run_task.py input.json`

## Notes

- Site UIs and selectors change often: v1 targets a working path for start/resume/checkpoint/state/Steel+Playwright; tune selectors against the live site.
- This skill must not write credentials or OTPs into outputs; complete interaction via the Steel viewer when needed.
