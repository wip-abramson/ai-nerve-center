# Mode: plan — turn a decision into an executable approach

**Done looks like:** an approved plan a fresh build session could execute without you: steps, files touched, risks, and **acceptance criteria**.

**Brief should name:** the decision/goal being planned · constraints · what "approved" requires.

## You
- Start from a decision (often an explore output), not an open question.
- Make the calls that are yours: trade-offs, scope, risk appetite.

## Agent
- In an engineering repo, the plan is feature specs in `docs/features/` plus `DECISIONS.md`: follow PLAN in `$(nerve root)/protocols/engineering.md`.
- Read the relevant code and docs before proposing. Ground the plan in what exists.
- Early, map where the piece sits (layering, what it must not know, every key or role it touches) and ask which parts are in scope.
- Before estimating or fixing a part, ask whether it needs to exist and whether the spec's own design already removes the problem.
- Surface the decisions the user must make; don't bury them in the plan.
- Write acceptance criteria that are checkable (commands, observable behaviour).
- Name what's out of scope.
- Use plan mode where available.

## Validate
Could a fresh session execute this with only the plan as context? Are the acceptance criteria checkable?

## Transition
plan → build: the plan file becomes the build session's context and its success criteria.

## Anti-patterns
Plans that are really essays · criteria like "works well" · starting to implement mid-plan.
