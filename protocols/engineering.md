# Engineering repos: Plan → Execute → Checkpoint

POC and research repos are exempt from this loop unless the user or the repo's instructions say otherwise.

DRIVE wraps every session; inside an engineering repo the work itself runs this loop. Plan sessions write feature specs; each build session executes **one feature**, task by task, checkpointing each task.

## Files (in the repo)
- `docs/features/NN-<slug>.md`: one feature spec (template below). A build session opens exactly one.
- `PROGRESS.md`: append-only log, one entry per checkpoint, newest last. The first place a fresh session reads.
- `DECISIONS.md`: one entry per design decision: what was decided, why, what was rejected. Never rewrite an entry; supersede it with a new one.

**Setup:** the first plan or build session in a repo without these files asks the user once: commit them, or keep them local (add them to `.git/info/exclude`)? Team repos often want local. Then create them from the templates below.

## PLAN (plan mode)
- Break the goal into features a single session can finish. Each feature breaks into isolated, ordered tasks; a task is one commit's worth.
- Every task has **criteria** (observable behaviour) and a **test** (a command, a request, a check someone can run). No test, not a task.
- Every feature has a **Done =** and one **feature test** that proves it end to end: a committed script, seen to exit non-zero on a broken variant, for the named reason (with a positive control, and a negative that reaches any independent verifier).
- Record design choices in `DECISIONS.md` as they're made, with the user. Take the next decision number at commit time, after checking unmerged branches and the working tree for ones already used.
- Done for the plan session: specs written, the user has approved them, and they're committed.

## EXECUTE (build mode, one feature per session)
- Brief from the spec: title = the feature, `Done =` its Done, success criteria = its tasks' criteria, `--context docs/features/NN-<slug>.md`.
- Read `PROGRESS.md` (latest entries) and the spec; start at the first unticked task.
- Work on branch `feature/<slug>`, never on main.
- A task that turns out bigger than one commit, or a new task you discover: stop, add it to the spec, tell the user. Anything outside this feature becomes a note in the spec's **Later** list, not work.

## CHECKPOINT (after every task)
1. Run the task's test and show it pass (and, where cheap, fail without the change). Mutation checks run on a committed or stashed tree; never `git checkout -- <file>` over uncommitted work.
2. Tick the task in the spec.
3. Append to `PROGRESS.md`.
4. Commit code, spec and log together on the feature branch, message `<slug>: <task>` plus a body saying what changed and how it was tested. These checkpoint commits are pre-authorised; pushing, PRs and merging still need the user.

Before "feature done", review the diff for what the tests miss: inputs the untrusted side controls, what the test client hides, production config that differs from the rig.

Feature done = every task ticked, the feature test passes, that review is done, a final `PROGRESS.md` entry says so. Then debrief. If the session ends mid-feature, park: the handoff names the spec and the next unticked task.

## Templates

`docs/features/NN-<slug>.md`
```markdown
# NN <Feature name>
Goal: <who it serves and what changes for them>
Done = <one observable end state>
Feature test: <command or steps that prove Done>
Out of scope: <...>
Decisions: <DECISIONS.md entries this relies on>

## Tasks
- [ ] 1. <task>
      Criteria: <observable behaviour>
      Test: <command>
- [ ] 2. ...

## Later
- <things noticed, not done>
```

`PROGRESS.md`
```markdown
# Progress
## YYYY-MM-DD NN-<slug> task N: <task>  (<short sha>)
Done: <what changed>. Tested: <command> → pass. Next: <next task or "feature done">.
```

`DECISIONS.md`
```markdown
# Decisions
## D-NNN YYYY-MM-DD <decision in one line>
Context: <the problem>. Decision: <what>. Why: <reason>. Rejected: <options and why>. Supersedes: <D-NNN, if any>.
```
