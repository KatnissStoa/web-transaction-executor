# Checkpoint Rules (v1)

This skill must pause and return a checkpoint object when:

## Login required

- Return `status=awaiting_login`
- Capture `runtime/artifacts/<run_id>/login.png`
- Never attempt to bypass login or guess credentials

## OTP required

- Return `status=awaiting_otp`
- Never read or output OTP values

## High-risk submit

High-risk actions include (not limited to):
- Publishing / posting content
- Canceling a subscription or turning off auto-renew

Rules:
- Before the final submit click, always return `status=awaiting_approval`
- Include a concise `checkpoint.summary` with the key risk parameters (site, account context if visible, publish time / effective date, cancel mode)
- Capture `runtime/artifacts/<run_id>/preview.png` (or confirmation page screenshot)

## Evidence rules

- Always capture screenshots for: login, approval, success, failure
- Return evidence paths relative to the skill root (e.g. `runtime/artifacts/run_xxx/preview.png`)

