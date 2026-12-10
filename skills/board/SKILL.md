---
name: board
description: Show the nerve-center board of all open agent sessions (grouped by initiative, with mode and Done), parked threads, and sessions that ended without closure. Use when the user asks "what's open", "what am I working on", "show the board", "where was I", or feels overloaded by concurrent sessions.
---

# board

Invoke with `/board` in Claude Code or `$board` in Codex. For manual sessions, follow these steps with `--session ID` on write commands (and `nerve show ID`).

1. Run `nerve board` and show its output as-is, in a code block.
2. Add at most three lines of triage:
   - over the session limit → which session(s) to park, and why
   - sessions tagged [interrupt] (outside the running focus block) → park or finish
   - sessions with no brief that look substantive → suggest a DRIVE brief
   - no focus block running → suggest `nerve focus start <initiative>`
   - an initiative that is really a repo name (unmapped folder) → suggest `nerve map <initiative> --path <folder>`
3. Don't act on other sessions yourself. The user decides.
