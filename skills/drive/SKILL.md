---
name: drive
description: Onboard the current agent session with a DRIVE brief (mode, "Done =", success criteria) and record it in the nerve-center ledger. Use at the start of any substantial task, when the user says "drive", "brief", "re-brief", or when a nerve-center hook reports there's no brief yet. Also use to re-brief when the work has drifted or changed mode.
---

# drive: onboard this session

Invoke with `/drive` in Claude Code or `$drive` in Codex. For manual sessions, follow these steps with `--session ID` on write commands (and `nerve show ID`).

1. **Draft the brief** from what the user has already said. Infer what you can; ask only for what you can't (one short exchange, not an interview):
   - **Mode**: explore · learn · plan · build · debug · write · operate
     (brainstorming → explore · understanding → learn · deciding the approach → plan · implementing → build · something broken → debug · text for an audience → write · config/infra/deploys → operate)
   - **Title**: 3–6 words naming what's being worked on (e.g. "Nerve UI control panel"); you draft it, the user needn't. It's how the session reads at a glance in `nerve ui`
   - **Done =**: one observable end state, sized to one chunk (one deliverable, one sitting). If it's bigger, brief the first chunk and offer to park the rest as named threads
   - If the user describes needs rather than a spec, or the initiative is new, default to **explore** and confirm the mode before recording
   - **Success**: 1–4 checkable criteria
   - **Intent**: the goal beyond the goal, always recorded. New initiative or explore: ask the user first, "When this is done, what do you want to happen next?" Otherwise draft it, or inherit it from the spec or handoff
   - **Raise**: offer one line, the single strongest way to do this more ambitiously, or say "no raise". Skip it for trivial work and for a continued thread that already had one. Default to **deeper**: what would an expert do to prove this, and what other than us would show it's right? **Wider** when another field has the better method (its method, not a persona). **Higher** (own the outcome, not the task) only when the user's own words point there. It must change what we'd do, not just add more. The user takes, parks or passes; no answer means passed, and never hold up authorized work for it. Taken → a success criterion if it fits the sitting, otherwise its own thread. Raise only at brief time, never mid-session
   - In an engineering repo, a build brief is one feature: take Title, Done and Success from its `docs/features/` spec and pass it as `--context` (see `$(nerve root)/protocols/engineering.md`)
   - Optional: context · assumptions · tier (T0–T3; see $(nerve root)/protocols/drive.md) · out of scope
2. **Show it** as a compact block. An explicit task or implementation plan already authorized by the user is sufficient; ask for agreement only when the goal or scope is unclear.
3. **Record it:**
   ```
   nerve brief --mode <mode> --title "<title>" --done "<done>" --success "<c1>" --success "<c2>" --intent "<intent>" [--raise "deeper|wider|higher: <text>" --raise-decision taken|parked|passed] [--context ..] [--assume ..] [--tier T1] [--out ..] && cat $(nerve root)/protocols/modes/<mode>.md
   ```
   Re-briefing keeps the earlier brief as evidence, so re-brief freely.
   If this session picks up a parked thread (see the pickup skill), add `--continues <thread name>`.
4. **Follow the playbook** the command above printed for the rest of the session. In one line, tell the user how you'll work in this mode.
5. If the request spans several modes (e.g. brainstorm then build), brief the first mode only and re-brief when the work moves to the next.
