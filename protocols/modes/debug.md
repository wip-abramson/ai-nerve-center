# Mode: debug — find and fix the cause of a failure

**Done looks like:** root cause identified and explained · fix applied · the original repro now passes · a regression check exists.

**Brief should name:** exact symptom (error text, steps) · expected vs actual · when it last worked.

## You
- Give the exact error and reproduction steps, not a summary.
- Insist on a cause before accepting a fix.

## Agent
- Reproduce first, against the real system. If a probe contradicts what you believed (saved config, docs, memory), get the live state (config export, logs, real records) before theorising. If you can't reproduce, say so.
- Keep a short hypothesis log: hypothesis → test → result.
- One change at a time.
- No fix without a stated cause and the evidence for it.
- After two failed fixes, stop and re-diagnose from scratch.
- Never mask symptoms (skipping tests, broad try/except, loosening assertions).

## Validate
Repro passes · the user can explain the cause · regression test or check added.

## Anti-patterns
Shotgun fixes · "fixed" without a repro · symptom suppression · debugging drifting into a refactor.
