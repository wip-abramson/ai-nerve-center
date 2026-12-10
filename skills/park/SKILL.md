---
name: park
description: Pause the current thread of work by writing a named handoff (state, next action, open questions) to the nerve-center ledger so a fresh session can pick it up. Use when the user says "park", "pause", "pick this up later", "switching to something else", or is about to close a session with unfinished work.
---

# park: pause with a handoff

Invoke with `/park` in Claude Code or `$park` in Codex. For manual sessions, follow these steps with `--session ID` on write commands (and `nerve show ID`).

1. **Gather the state** (check, don't recall from memory):
   - what's done and what's in flight
   - where the work lives (files, branches, docs)
   - uncommitted changes: run `git status --short` if this is a repo and mention anything uncommitted
2. **Write the handoff** for a *fresh* session with zero context. That session picks up the thread; nobody reopens this conversation:
   - **name**: a short kebab-case thread name for the goal, not this session (e.g. `payments-api-auth`). New thread? Check `nerve board` first: if one with the same purpose is parked, extend it with `--session <its id>` instead. If this session continued a thread, keep its name by omitting `--name`
   - **aim**: one sentence on who the thread serves and why, so the next session knows what it's for. Inherited when continuing a thread; restate it only if it changed
   - **state**: 2–4 sentences, including where this sits in the plan (engineering repo, see `$(nerve root)/protocols/engineering.md`: the feature spec path, the next unticked task, and whether the last checkpoint is committed)
   - **next**: one concrete next action (a verb and an object, e.g. "run the e2e suite against the staging gateway")
   - **questions**: open decisions, if any
3. **Record it:**
   ```
   nerve park [--name <thread-name>] [--aim "<aim>"] --state "<state>" --next "<next action>" [--questions "<q>"]
   ```
   A second thread from this session? Park it with its own `--name`: it gets its own record and the first handoff stays.
4. Tell the user how to continue: in a new session, say "pick up <thread-name>". They can now close this terminal.
