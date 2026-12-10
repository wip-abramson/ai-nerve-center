---
name: pickup
description: Continue a parked thread in this fresh session by reading its handoff and briefing with --continues, so the old park is superseded when this one parks or closes. Use when the user says "pick up <name>", "continue <name>", "carry on with <name>", or chooses one of the parked threads the start hook lists.
---

# pickup: continue a parked thread

Invoke with `/pickup <name>` in Claude Code or `$pickup <name>` in Codex. For manual sessions, add `--session ID` to write commands.

1. **Find the thread.** If the user didn't give a name, or it doesn't match, run `nerve board` and ask which parked thread they mean.
2. **Read the handoff:** `nerve show <name>`. Treat its state, next action and open questions as your starting context. The record's Done is the last session's chunk, not this one's. Check them against the repo (for example `git status`, `git log -5` and `git worktree list`) before you trust them, and tell the user about any drift before restating the thread.
3. **Restate the thread in three lines** before anything else: its aim (who it serves and why), where it stands in the plan, and what the next step unlocks. Then ask for this session's one deliverable (the handoff's next action is the usual answer). Don't offer options or exploration first.
4. **Brief this session** with the drive skill once the user confirms, adding `--continues <name>`. Size the Done to that one chunk; it's often a new mode, so a fresh brief is normal. The thread keeps its name.

When this session parks (the name is inherited) or closes as done, the earlier park is marked superseded. If it closes as abandoned, the earlier park stays. `claude --resume <id>` / `codex resume <id>` reopens the old conversation itself; use it only when that conversation's context matters more than the handoff.
