---
name: debrief
description: Offboard a finished agent session. Validates the work against the brief's success criteria with evidence, captures a short debrief (what worked, where steering was needed, missing context, what to promote into tooling), and closes the session in the nerve-center ledger. Use when the user says "debrief", "wrap up", "we're done", "close this out", or the work in the brief is finished.
---

# debrief: validate, learn, close

Invoke with `/debrief` in Claude Code or `$debrief` in Codex. For manual sessions, follow these steps with `--session ID` on write commands (and `nerve show ID`).

1. **Validate** (the V in DRIVE). Show the brief with `nerve show`. For each success criterion, give **pass / fail / not verified**, with evidence: a command you ran, output, a file, a screenshot. If the user says they tested it, that is **pass (verified by user)**, not "not verified". Then state plainly what you skipped, assumed or didn't check. Before calling a PR, deploy or branch open or pending, re-check its live state (e.g. `gh pr view`); the user may have merged it meanwhile. For build work, give the readiness call from the build playbook: ready to deploy yes/no/n.a., what's missing, and how you know. If something fails, ask whether to fix it now or close anyway.
2. **Debrief** (the E). Draft short answers from the session itself, then ask the user to correct them. Their view outranks yours, especially on friction:
   - **worked**: what went well
   - **steer**: where the user had to redirect you, and why
   - **missing**: context that would have helped at the start
   - **oneshot**: what would have made this a one-shot
   - **raise result** (only if a raise was taken): what it caught or changed, or "nothing"
   - **promote**: 0–3 concrete changes to tooling or practice (an agent-instructions line, a skill, a hook, a playbook edit). Only real candidates; empty is fine.
   - **scores**: score the session against `$(nerve root)/protocols/rating.md`: each criterion 1–5 (anchors for 1, 3 and 5 are in that file) with one line of evidence from the session, the user's side (U) as candidly as your own (A). Skip criteria that didn't apply. Show them as a compact table and ask the user to correct any they disagree with; record their corrections as well, not instead.
   - **rating**: ask the user: was this session worth it, 1–5?
3. **Record and close** as soon as the rating is in, before anything else can end the conversation. One command records the debrief and closes the session:
   ```
   nerve debrief --worked ".." --steer ".." --missing ".." --oneshot ".." [--promote ".."]... [--raise-result ".."] --score A1=2:"<evidence>"... [--user-score A2=1]... --rating N [--outcome done|abandoned|superseded] [--note ".."]
   ```
   The outcome defaults to `done`, except that a session parked in this conversation stays parked; if its thread is finished, pass `--outcome done`. A later debrief adds to the first, so a late rating needs only `--rating N`. Promote items go to the improvement log (`nerve improve`) as `from: ai` for the weekly retro. If the user raised an idea themselves, capture it with `nerve improve "<idea>" --from user` instead, so the log shows it came from them.
4. **Clean up git.** A session doesn't end with a messy tree. Run `git status` in every repo this session touched. Task checkpoint commits in engineering repos are already made (see `$(nerve root)/protocols/engineering.md`); for those, check the spec is ticked and `PROGRESS.md` has a final entry. Summarize this session's other uncommitted changes, then ask the user for the commit message: they write it, you don't draft one. Commit with their words. Leave other sessions' changes alone, but list them. Remove stray branches or stashes this session created, or ask about them. If this session's PR has merged (check live), offer to remove its worktree and its local and remote branches. Never delete untracked or gitignored files without listing them to the user first. If the user chooses to leave something uncommitted, record why: `nerve close --outcome done --note ".."`.
