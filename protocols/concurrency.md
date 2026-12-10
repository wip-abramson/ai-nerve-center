# Concurrency & focus

## Model
**Initiative** (the unit of focus: a client, programme or product; `config.json` maps folders to initiatives, most specific folder wins. An unmapped folder gets asked about at session start: `nerve map <initiative> --path <folder>`.)
→ **repo** → **thread** (a named goal that outlives sessions) → **session** (one worker on a thread toward one Done: one chunk, one deliverable, one sitting).

Switching *between initiatives* is the expensive kind of context switch. Several sessions inside one initiative are fairly cheap.

## Limits
- **5 open sessions.** The SessionStart hook warns when you exceed it.
- **Focus blocks: one initiative, up to 2 hours, one block at a time.** `nerve focus start <initiative> [--minutes N]` (starting another replaces it). Run as many sessions as you like inside a block, all on its initiative; one anywhere else gets flagged, and you choose between switching the block and a short interrupt you then park. When a block ends, running sessions ask once on your next prompt: re-engage (start another block), switch, or wrap up. With no block running, each session asks you to pick one.

## Rules
- **One thread per goal.** Park hands a named thread off; a fresh session picks it up ("pick up <name>") from the handoff instead of starting over. That session's park supersedes the old one, so each thread has one current handoff. Reopening the old conversation (`claude --resume <id>`, `codex resume <id>`) is the exception, for when its context matters more than the handoff.
- **Keep work flowing in small batches.** A thread is a queue of chunks; each session takes one, finishes it, and parks the next. Unplanned work that turns up mid-session is parked as its own thread straight away (`nerve park --name <new>` splits it off), not done on the side.
- **Parallel only when independent:** research alongside a build is fine, and separate builds get separate worktrees.
- **Mode change → re-brief.** A fresh session only when the initiative changes or the context is heavy.
- **Nothing ends half-open.** Every briefed session is either debriefed (done) or parked. Quick questions without a brief close themselves when they end.

## Rituals (run from the hub: your agent in the folder `nerve root` prints)
- **Open (5 min):** `nerve board` → pick today's threads → park the rest → `nerve focus start <initiative>` for the first block.
- **Close (1 min, any terminal):** `nerve shutdown` → `y`. It closes Claude terminal sessions that are finished (parked or debriefed) or stale (idle, untouched for 2 hours), lists the active ones with what each needs, clears NEEDS CLOSING entries over a day old, and lists threads parked 30 days or more. `/park` or `/debrief` first where a handoff matters: a stale session with loose work is closed as `stale`, without one.
- **Weekly retro (20 min):** `nerve stats --days 7` + the week's debriefs + `nerve improve` → promote or prune → `retros/YYYY-Www.md` + CHANGELOG.
