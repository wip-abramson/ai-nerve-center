#!/usr/bin/env python3
"""Claude Code / Codex hook: registers sessions in the shared ledger.

Use --agent claude|codex in the agent hook configuration.
It must never block or break a session: every failure is swallowed and it always exits 0.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from nerve import (MODES_DIR, BLOCK_MAX, all_states, config, get_state, live_sessions,  # noqa: E402
                   locate, log_event, now, put_state, start_session, end_session,
                   agent_process, agent_of, skill_name, initiative_of, default_map_path,
                   active_block, last_block, minutes_left, parse_ts, refresh_codex_instructions,
                   improvements, folder_notes, ROOT, _git_root)

CLI = Path(__file__).resolve().parent.parent / "bin" / "nerve"
NUDGE = ("No DRIVE brief yet. If the user's request is more than a quick question, propose a "
         "one-line brief (mode: explore|learn|plan|build|debug|write|operate, plus 'Done =' and "
         "checkable success criteria, plus Intent and one Raise offered before recording), record it with the {drive} skill once agreed (existing task authorization counts). "
         "Don't hold up quick questions for this.")
RENUDGE_AT = 6
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def context(event, text, notices=()):
    out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
    if notices:
        out["systemMessage"] = "\n".join(notices)
    return out


def on_start(sid, cwd, source, agent="claude", agent_pid=None):
    st = start_session(sid, cwd, agent, source, agent_pid)
    if agent == "codex":
        try:
            if refresh_codex_instructions():
                log_event("codex-instructions-refreshed", sid)
        except OSError as e:
            log_event("hook-error", sid, error=repr(e))

    limit = config()["session_limit"]
    live = live_sessions()
    ids = {d["sessionId"] for d in live} | {sid}
    initiatives = {locate(d.get("cwd"))[0] for d in live} | {st["initiative"]}
    ctx = [f"[nerve-center] Session {sid[:8]} registered · initiative: {st['initiative']} · "
           f"repo: {st['repo']} · open sessions: {len(ids)}/{limit} across "
           f"{len(initiatives)} initiative(s). CLI: {CLI}"]
    notices = []
    if len(ids) > limit:
        notices.append(f"⚠ {len(ids)} open agent sessions (limit {limit}). Park or close one before going deeper.")

    quiet = source == "compact"
    root = _git_root(st["cwd"])
    shared = [d["sessionId"][:8] for d in live if d["sessionId"] != sid and d.get("cwd")
              and _git_root(d["cwd"]) == root] if (root / ".git").exists() else []
    if shared:
        if not quiet:
            notices.append(f"⚠ {len(shared)} other open session(s) use the same checkout: {', '.join(shared)}")
        ctx.append(f"Other open sessions use the same checkout ({root}): {', '.join(shared)}. Before editing, offer a git "
                   f"worktree; if you stay, commit only your own paths and never stash or check out over their changes.")
    if not initiative_of(st["cwd"]):
        known = ", ".join(sorted(config()["initiatives"])) or "none yet"
        if not quiet:
            notices.append(f"? {st['cwd']} isn't mapped to an initiative yet.")
        ctx.append(f"FIRST, before anything else: this folder isn't mapped to an initiative, so it is being filed as "
                   f"'{st['initiative']}'. Ask the user which initiative (client, programme or product) it belongs to "
                   f"(known: {known}), or whether it is a new one. Suggest the broadest folder that belongs to it "
                   f"(e.g. the client or programme folder, not just this repo; default {default_map_path(st['cwd'])}), "
                   f"then run: {CLI} map <initiative> --path <folder>")

    for note in folder_notes(st["cwd"]):
        ctx.append(f"How the user works in this folder (their own procedure, not team rules): {note}")

    block = active_block()
    if not block:
        if not quiet:
            notices.append(f"⏱ No focus block running. Pick one: nerve focus start <initiative> (up to {BLOCK_MAX} min).")
        ctx.append(f"No focus block is running. Early on, ask the user what to focus on for the next block (one "
                   f"initiative, up to {BLOCK_MAX} min; this session's is {st['initiative']}) and start it with: "
                   f"{CLI} focus start <initiative> [--minutes N]. Don't hold up a quick question for this.")
    elif block["initiative"] != st["initiative"]:
        left = minutes_left(block)
        if not quiet:
            notices.append(f"↪ Focus block: {block['initiative']} ({left}m left). This session is outside it.")
        ctx.append(f"The user is in a focus block on {block['initiative']} ({left} min left) and this session is in "
                   f"{st['initiative']}. Ask whether to end the block and switch ({CLI} focus start {st['initiative']}), "
                   f"or treat this as a short interrupt: keep it tight, then {skill_name(agent, 'park')}.")
    else:
        ctx.append(f"In a focus block on {block['initiative']} ({minutes_left(block)} min left).")

    if st["cwd"] == str(ROOT) or st["cwd"].startswith(str(ROOT) + "/"):
        untriaged = sum(1 for i in improvements() if i["status"] == "open")
        if untriaged:
            if not quiet:
                notices.append(f"✎ {untriaged} untriaged improvement idea(s): nerve improve")
            ctx.append(f"{untriaged} untriaged nerve-center improvement idea(s); list them with {CLI} improve.")

    brief = st.get("brief")
    if brief:
        ctx.append(f"Existing brief: mode {brief['mode']}; Done = {brief['done']}. "
                   f"Playbook: {MODES_DIR / (brief['mode'] + '.md')}")
    else:
        ctx.append(NUDGE.format(drive=skill_name(agent, "drive")))
        if source != "compact":
            notices.append(f"No brief yet: say what you're working on, or {skill_name(agent, 'drive')}.")
    if st.get("handoff"):
        h = st["handoff"]
        ctx.append(f"Handoff from last time. Aim: {h.get('aim', '?')}. State: {h.get('state')}. Next action: {h.get('next')}")

    parked = [s for s in all_states() if s["status"] == "parked"
              and s["initiative"] == st["initiative"] and s["id"] != sid]
    if parked and not brief:
        names = ", ".join(p.get("thread") or p["id"][:8] for p in parked)
        notices.append(f"↩ Parked in {st['initiative']}: {names}. Say \"pick up <name>\" to continue one.")
        ctx.append(f"Parked threads in this initiative (the user may want to pick one up rather than start fresh; "
                   f"use the {skill_name(agent, 'pickup')} skill): "
                   + "; ".join(f"{p.get('thread') or p['id'][:8]} Done = {p.get('brief', {}).get('done', '?')}, "
                               f"aim: {p.get('handoff', {}).get('aim', '?')}, next: {p.get('handoff', {}).get('next', '?')}" for p in parked[:3]))
    return context("SessionStart", "\n".join(ctx), notices)


def on_prompt(sid, cwd, prompt, agent="claude", agent_pid=None):
    st = get_state(sid)
    late = st is None
    if late:
        st = start_session(sid, cwd, agent, "late", agent_pid)
    if agent_of(st) != agent:
        raise ValueError("session belongs to a different agent")
    st["agent"] = agent
    st["agent_pid"] = agent_pid or st.get("agent_pid")
    st["prompts"] = st.get("prompts", 0) + 1
    st["last_prompt_at"] = now()
    if st["status"] in ("unclosed", "parked", "closed"):
        st["status"] = "open"
        st.pop("ended_at", None)
        st.pop("auto_closed", None)
    text = " ".join((prompt or "").split())
    if not st.get("first_prompt") and text and not text.startswith(("/", "$")):
        st["first_prompt"] = text[:100]
    ctx, notices = [], []
    block = last_block()
    if (block and not block.get("ended_at") and not active_block()
            and st.get("block_noticed") != (block.get("id") or block["started_at"])
            and parse_ts(st["started_at"]) < parse_ts(block["ends_at"])):
        st["block_noticed"] = (block.get("id") or block["started_at"])
        notices.append(f"⏱ Focus block on {block['initiative']} has ended.")
        ctx.append(f"[nerve-center] The focus block on {block['initiative']} ended. Before carrying on, ask the user: "
                   f"re-engage ({CLI} focus start <initiative>), switch focus, or wrap up "
                   f"({skill_name(agent, 'park')} or {skill_name(agent, 'debrief')}).")
    put_state(st)

    if not st.get("brief"):
        if late:
            ctx.append(NUDGE.format(drive=skill_name(agent, "drive")))
        elif st["prompts"] == RENUDGE_AT:
            ctx.append(f"[nerve-center] {RENUDGE_AT - 1} prompts and still no brief. If this has turned into "
                       f"real work, propose a brief (mode + Done =) via {skill_name(agent, 'drive')}.")
    return context("UserPromptSubmit", "\n".join(ctx), notices) if ctx else None


def on_tool(sid, tool, tool_input, agent="claude"):
    st = get_state(sid)
    brief = st and st.get("brief")
    if not brief or brief["mode"] != "explore" or st.get("explore_nudged") == brief.get("set_at"):
        return None
    command = (tool_input or {}).get("command", "")
    if tool not in EDIT_TOOLS and not (tool == "Bash" and "gh pr create" in command):
        return None
    st["explore_nudged"] = brief.get("set_at")
    put_state(st)
    return context("PostToolUse", f"[nerve-center] This session is briefed as explore but is now editing files or "
                   f"opening a PR. If the work has turned into building, say so and re-brief with "
                   f"{skill_name(agent, 'drive')} (mode build, a new Done =).")


def on_end(sid, reason):
    st = get_state(sid)
    if st is None:
        return None
    end_session(st, reason)
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", choices=("claude", "codex"), default="claude")
    agent = parser.parse_args().agent
    data = json.load(sys.stdin)
    sid = data.get("session_id")
    if not sid:
        return
    event, cwd = data.get("hook_event_name"), data.get("cwd")
    if event == "SessionStart":
        out = on_start(sid, cwd, data.get("source"), agent, agent_process(agent))
    elif event == "UserPromptSubmit":
        out = on_prompt(sid, cwd, data.get("prompt"), agent, agent_process(agent))
    elif event == "PostToolUse":
        out = on_tool(sid, data.get("tool_name"), data.get("tool_input"), agent)
    elif event == "SessionEnd":
        out = on_end(sid, data.get("reason"))
    else:
        out = None
    if out:
        print(json.dumps(out))


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as e:  # never break the session
        try:
            log_event("hook-error", None, error=repr(e))
        except Exception:
            pass
    sys.exit(0)
