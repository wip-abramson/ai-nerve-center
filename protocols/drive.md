# DRIVE

Adapted from [The DRIVE method](https://www.robertpeake.com/ai/drive) by Robert Peake: Decide · Request · Iterate · Validate · Evolve. This file is how this repo applies it.

| | Step | Question | Artifact |
|---|---|---|---|
| **D** | Decide | What does "done" mean? Should AI do this, and with how much autonomy? | Mode, `Done =`, tier |
| **R** | Request | Intent, context, assumptions, success criteria | The brief (`/drive`) |
| **I** | Iterate | Are we still heading to Done? | Steering; re-brief if needed |
| **V** | Validate | Does the result meet Done, checked against each criterion? | Pass / fail / not verified, with evidence |
| **E** | Evolve | What should change next time? | Debrief (scored against `rating.md`) → inbox → retro |

Skill invocation: `/drive`, `/park`, `/debrief` in Claude Code; `$drive`, `$park`, `$debrief` in Codex. Manual sessions follow the shared skill instructions with `--session ID`.

## The brief
```
Mode:      explore | learn | plan | build | debug | write | operate
Done =     <observable end state>
Intent:    <why; the goal beyond the goal>
Raise:     <deeper | wider | higher: one line; taken, parked or passed>
Context:   <files, links, prior sessions>
Assume:    <what's given; what not to question>
Success:   <checkable criteria>
Tier:      T0–T3
Out:       <out of scope>
```
Mode, Done and Intent are expected; `/drive` says when to offer a Raise. Quick questions don't need a brief at all.

## Tiers (autonomy)
- **T0** throwaway: auto everything, no review.
- **T1** normal: auto edits; review the diff at the end.
- **T2** careful: confirm plans before acting; review each meaningful step.
- **T3** high stakes (prod, money, other people's data, public posts): the human approves every action.

## Iterate rules
- If you've steered the same thing twice → re-brief (drive again; the old brief is kept as evidence).
- If the mode changes (explore → build) → re-brief in this session. Start a fresh session, carrying the artifact across, only when the initiative changes or the context has grown heavy.
- If you're stuck → take over for a step rather than prompting harder.

## Offboarding
Every session ends one of two ways:
- **done** → debrief (validates, records learnings, closes)
- **pausing** → park (handoff note so a cold start can resume)

## Promotion ladder (Evolve)
note → memory → agent-instructions rule → skill → hook.
Promote one level only when the level below demonstrably failed. Prune rules that never fire.
Every promotion names its sensor: a **keep if** saying how we'd see it fire or fail (a criterion score, a count in the ledger, a phrase in transcripts), recorded in the `--decide` note. The next retro checks it against sessions after the change only; no evidence either way → revert or hold. (A rule with no sensor fails silently: the gitignored-files rule in `global.md` was broken in c44995 and nobody noticed.)
