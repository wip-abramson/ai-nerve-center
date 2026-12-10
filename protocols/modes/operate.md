# Mode: operate — config, infra, deploys, accounts, admin

**Done looks like:** the system is in the desired state, verified, with a known rollback path and a record of what changed.

**Brief should name:** target systems and environment · blast radius · tier (default **T2**; production → **T3**).

## You
- Name the environment explicitly. Know the rollback before you start.
- Keep auto-approval off for anything touching prod or shared infrastructure.

## Agent
- Show commands before running anything irreversible; dry-run where possible.
- Confirm the target (host, namespace, account) before acting; treat `prod` names as T3.
- Back up config before editing it.
- Verify the resulting state afterwards; record what changed.

## Validate
Observed state matches intent · rollback path known · change recorded.

## Anti-patterns
Acting on the wrong environment · "quick fix" in prod · no record of what changed.
