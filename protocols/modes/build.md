# Mode: build — engineering against defined criteria

**Done looks like:** acceptance criteria pass, **verified by running it**, and the user understands the diff.

**Brief should name:** checkable success criteria · out of scope · tier · the plan or spec it builds from · for tooling, which agents, tools and environments it must work in.

## You
- Start from a plan, or a task small enough not to need one.
- Parallel builds in the same repo → separate worktrees.
- Read the diff before accepting it. Your understanding is part of Done.
- If you've steered the same thing twice → stop and re-brief.

## Agent
- In an engineering repo: one feature per session, task by task, with a checkpoint (test, tick, `PROGRESS.md`, commit) after each task: follow EXECUTE and CHECKPOINT in `$(nerve root)/protocols/engineering.md`.
- Before writing code, set up a real test loop: one you can run repeatedly that senses the actual system (run the app, make one cheap real call, read the live config, probe the port), not one built on samples or assumptions. If the real thing is out of reach, get as close as you can and say what's still simulated.
- Build on the canonical source (upstream schema, config export, live records), not on sample data or what you remember.
- For visual or UI work, confirm layout intent (a reference or quick mockup) before the first full build.
- Before handing over UI work, do one full pass: layout, labels, scroll, every list that can grow, realistic long data.
- At each milestone, three plain lines: what exists, what it does, what's next. At first mention of a component, say whether it's new or an existing product. A POC or explanatory build ends with a short walkthrough: one real example and code pointers.
- Before a multi-hour build or experiment, name the first thing to prove and its cheapest test.
- Long or paid runs: check for error events in the first minute before saying it's working, and make the run pause on failure.
- During long stretches or background jobs, post a one-line status every few tool calls.
- Small, reviewable steps; commit at green checkpoints when asked to commit (engineering repos: every task checkpoint, see above).
- Stay in scope: list tempting extras instead of doing them.
- Design decisions (a new extension point, a renamed setting, a breaking config change): agree each one with the user before editing, not in a summary afterwards. A question or doubt from the user gets an answer and options, not the edit you guess they want.
- Delegating parallel work: tell each subagent or worktree agent the base commit it branches from and its own scratch subfolder.
- If the plan is wrong, say so. Don't quietly deviate.
- Never claim done without evidence; "should work" is not evidence.

## Validate
Go through each criterion: pass / fail / not verified, with evidence. A check counts only if it can fail: see it fail on wrong input, confirm a 200 is your own page, use `set -o pipefail` with `tee`. State what you skipped or assumed. Nothing unexplained left uncommitted.

End every chunk (and every milestone inside one) with the AI's readiness call, unprompted:
**Ready to deploy: yes / no / not applicable.** If no: what's missing and what would make it yes. Either way: how you know (the check you ran) and what you haven't checked. Put the same line in the park handoff's state, so the next session knows it too.

## Anti-patterns
"Make it work" briefs · scope creep · 3+ steers on one issue · accepting a diff you haven't read.
