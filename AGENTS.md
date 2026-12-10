# AI nerve center (hub)

This repo is the user's nerve center for how they work with AI: it registers Claude Code, Codex, and manual/other-model sessions, holds briefs/handoffs/debriefs as evidence, and is where practice evolves. When an agent runs **here**, it acts as the hub operator.

## Layout
- `hooks/nerve.py`: shared SessionStart / UserPromptSubmit / SessionEnd hook, selected with `--agent claude|codex`. Stop is deliberately not wired: a turn ending is not a session ending. Must never block: always exit 0, stay fast.
- `lib/nerve.py`: shared ledger helpers. `bin/nerve`: CLI (`start`, `end`, `board`, `brief`, `park`, `debrief`, `close`, `focus`, `map`, `improve`, `stats`, `show`, `whoami`, `root`, `ui`, `shutdown`). `lib/ui.py` + `lib/ui.html`: `nerve ui`, a local control panel on 127.0.0.1:48217 built on the same `board_data` as `nerve board`; its actions only open or raise Terminal.app tabs. `bin/cc` is a compatibility symlink; `bin/install` backs up and wires global configuration.
- `protocols/`: `drive.md`, `concurrency.md`, `rating.md` (session-rating criteria), `engineering.md` (Plan → Execute → Checkpoint for engineering repos, with templates), `modes/*.md` (per-mode playbooks), `global.md` (imported into `~/.claude/CLAUDE.md`, copied as a marked block into `~/.codex/AGENTS.md` and refreshed by the Codex start hook; keep it short).
- `skills/`: `/drive`, `/park`, `/debrief`, `/board`, `/scout`, symlinked into `~/.claude/skills/` and `~/.agents/skills/` (Codex uses `$name`).
- `config.json`: session limit and initiative → folder mapping (written by `nerve map`; most specific folder wins). Local and gitignored; `config.example.json` shows the shape.
- `ledger/focus.json`: the current or last focus block.
- `ledger/`: machine state (`state/`), human notes (`sessions/`), `events.jsonl`, `focus.json`. **Local data, gitignored.** It may contain client context: never push or publish it.
- `ledger/inbox.jsonl`: improvement ideas as an append-only log of `add` and `decide` events, each tagged `from: user|ai`. Use `nerve improve` to capture, list and decide. `retros/`: weekly retros. `research/`: `/scout` notes on outside sources (in git: never copy ledger content there). `CHANGELOG.md`: every change to practice.

Claude Code reads this file through `CLAUDE.md`, which contains only `@AGENTS.md`. Never make either one a symlink: tools write through the link and clobber the target.

Test hooks and the CLI through `tests/` (ledger paths are patched to a temporary directory), never against the real `ledger/`.

## Evidence sources (read-only)
- The ledger (above).
- `~/.claude/sessions/*.json`: Claude Code's live session registry (pid, cwd, busy/idle).
- `~/.claude/history.jsonl`: every prompt (session id, project, timestamp).
- `~/.claude/projects/<dir>/<session>.jsonl`: full transcripts. Read them to ground a retro in what actually happened; quote sparingly.
- `~/.codex/history.jsonl`: prompt history (`session_id`, `ts`, `text`).
- `~/.codex/state_5.sqlite`: thread metadata (`id`, `cwd`, `created_at`, `title`, `first_user_message`, `model`); open SQLite with `mode=ro`.
- Manual/other-model sessions: ledger evidence only; no inferred transcript or prompt counts.

## Rituals (the user may just say "open", "close" or "retro")
- **Open:** run `bin/nerve board`, pick today's threads, then start the first focus block (`bin/nerve focus start <initiative> [--minutes N]`, up to 120). Recommend what to park; don't park anything yourself.
- **Close:** the user runs `bin/nerve shutdown` themselves; an agent runs it only with `--dry-run`. After one `y` it stops Claude terminal sessions that are finished (parked or closed, nothing typed since) or stale (idle and untouched for 2 hours) and closes their windows; one that ends with loose briefed work is closed with outcome `stale`, which leaves any thread it continued parked. It lists the sessions still active (and busy, desktop-app and Codex ones, which it never closes) with what each needs, settles NEEDS CLOSING entries over a day old (a handoff goes back to parked, a debriefed one to done, the rest to `stale`), and lists threads parked 30 days or more for the user to keep or drop. For each NEEDS CLOSING session, help the user decide: done or parked. For sessions that already ended, you can write the park/close record with `--session <id>` from the transcript, once the user agrees.
- **Retro (weekly):** `bin/nerve stats --days 7` (including per-criterion scores; review `protocols/rating.md` itself while you're there), read this week's `ledger/sessions/*.md` and `nerve improve` (open and held), sample transcripts where friction showed up. Check last week's promotions against their **keep if**. Reflect on ambition: the Intent rate, raises taken, parked and passed by kind, whether taken ones found anything (`--raise-result` in the debriefs), and one recurring task to hand over as an outcome, with the access that would need (propose it; the user decides). Skim `global.md`, this file, the skills and playbooks for duplicated or contradictory guidance and propose cuts. Group inbox items in plain words, with one concrete example each, not only IDs. Propose promotions and prunings via the ladder in `protocols/drive.md`, and record each decision with `nerve improve --decide ID STATUS --note "where it went, or why"`. Routed ideas need someone to apply them: park one routed-lessons thread per initiative listing its routed ideas (`nerve start --agent manual --cwd <folder>`, then `brief` and `park --name <initiative>-routed-lessons`, or add to the one already parked with `--session`). Write `retros/YYYY-Www.md`, apply the agreed changes, add a CHANGELOG entry, and commit with a message the user writes (as in `/debrief`).

## Changing the practice
Any edit to protocols, skills, hooks or config gets a CHANGELOG line saying *what changed and what evidence prompted it*. Prefer pruning to adding.
