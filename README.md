# ai-nerve-center

The nerve center for how I work with AI. Claude Code and Codex register sessions through shared hooks; web chats and other models can register manually. This repo holds the evidence and the practice, and it's where the practice evolves.

- **Onboard** a session: drive (mode + Done = + success criteria)
- **Pause** it: park (a named handoff); a fresh session continues it with "pick up <name>", superseding the old park
- **Finish** it: debrief (validate against criteria → learnings → close)
- **See everything:** board, or `nerve board`
- **Hub:** run your agent here for the open / close / retro rituals (see [AGENTS.md](AGENTS.md); CLAUDE.md imports it).

Invoke skills as `/drive`, `/park`, `/debrief`, `/board`, `/scout` in Claude Code; `$drive`, `$park`, `$debrief`, `$board`, `$scout` in Codex. Both use the same skill files. Manual users can follow those files and pass `--session ID` to CLI write commands.

The practice follows [The DRIVE method](https://www.robertpeake.com/ai/drive) by Robert Peake, made concrete as hooks, skills and a session ledger.

## Local installation

Requires Python 3.11+ and `~/.local/bin` on your PATH. Clone anywhere; skills find the checkout with `nerve root`. From this checkout:

```sh
bin/install --dry-run
bin/install
```

The installer preserves unrelated configuration and backs up every global file it changes before writing anything. Backups and an inventory of newly created paths are in `~/.local/state/ai-nerve-center/backups/<timestamp>/manifest.json`. To roll back, restore each recorded backup to its original path and remove only paths marked `existed: false`. Keep this checkout at its installed location; global links point here.

It wires:

- `~/.claude/settings.json` and `~/.codex/hooks.json`: SessionStart, UserPromptSubmit, SessionEnd with `--agent claude|codex` and the nonblocking `|| true` guard. Stop is intentionally unused: finishing a turn does not end a session.
- `~/.claude/CLAUDE.md`: imports `protocols/global.md`; `~/.codex/AGENTS.md`: a copy of that file between `nerve-center` marker comments, because Codex has no `@imports`. The Codex start hook keeps the copy in step with `global.md`; content outside the markers is left alone. It is never a symlink, which would let Codex write through it into `global.md`.
- Shared skills into `~/.claude/skills/` and `~/.agents/skills/`.
- `~/.local/bin/nerve`: symlink to `bin/nerve`. `bin/cc` remains a compatibility symlink.

Map your folders to initiatives with `nerve map <initiative> --path <folder>`; it writes `config.json`, which is local and gitignored (see `config.example.json`).
- Codex `[sandbox_workspace_write].writable_roots`: this checkout, so sessions in other repos can write ledger entries, promotion candidates, and retros. Other sandbox settings are preserved.

**In Codex, review and trust the new hooks once through `/hooks`, then start a fresh session to load the configuration.** Installing files does not grant hook trust. Confirm with `nerve whoami` and `nerve board`. Claude sessions also need to reload their hooks. These bindings follow the verified Codex CLI 0.155.1 interface; SessionEnd's `reason: other` is recorded verbatim, not interpreted as an outcome.

## Manual and other models

```sh
nerve start --agent chatgpt --cwd /path/to/project
# Use the printed ID in subsequent commands:
nerve brief --session ID --mode explore --done "Choose an approach"
nerve park --session ID --state "Compared options" --next "Choose one"
nerve end --agent chatgpt --session ID
# Reopen the same conversation and ledger entry later:
nerve start --agent chatgpt --session ID
nerve debrief --session ID --worked "Clear tradeoffs"
nerve end --agent chatgpt --session ID --outcome done
```

Agent names are labels such as `manual`, `chatgpt`, or `gemini`. Manual sessions have no process ID and remain open until explicitly parked, closed, or ended. Ending without a park or outcome marks the session as needing closure. No transcript or prompt count is inferred for a manual conversation.

## Tracking and evidence

`nerve` resolves an explicit `--session` first, then `CODEX_THREAD_ID`, `CODEX_SESSION_ID`, or `CLAUDE_CODE_SESSION_ID`, then the nearest `codex` / `claude` process in the parent chain and its live session. If process inspection is sandboxed or a process owns multiple sessions, use `--session`; it never guesses by working directory. Codex's environment variables are undocumented, so the PID fallback is retained.

The board merges Claude's live registry, ledger entries with a live `agent_pid`, and explicitly open manual sessions, deduplicated by session ID. Older ledger records default to Claude. Resume commands are `claude --resume ID` and `codex resume ID`.

`nerve stats --days 7` combines Claude and Codex prompt histories with the ledger, reports sessions/prompts by agent, and reads Codex's `state_5.sqlite` in read-only mode to resolve project directories. Missing history or database files are tolerated; counts reflect available evidence. Hourly activity is not a measure of simultaneous concurrency. Ledger-only records supply counts when no history is available; matching history and ledger records count once.

The ledger is local and gitignored. Use debrief or `nerve improve` → improvement log → weekly retro → agreed protocol/skill/hook changes to evolve practice, with evidence recorded in `CHANGELOG.md`.

## Validation

```sh
python3 -m unittest discover -s tests -v
```

Tests use temporary ledgers and homes, covering agent hooks, manual lifecycle, process lookup, legacy state, history merging, and backup-preserving, repeatable installation.

Protocols: [DRIVE](protocols/drive.md) · [concurrency & focus](protocols/concurrency.md) · [mode playbooks](protocols/modes/)
