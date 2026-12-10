"""Shared ledger helpers for hooks and the agent-neutral nerve CLI."""
import collections
import json
import os
import re
import sqlite3
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "ledger"
STATE = LEDGER / "state"
NOTES = LEDGER / "sessions"
EVENTS = LEDGER / "events.jsonl"
FOCUS = LEDGER / "focus.json"
INBOX = LEDGER / "inbox.jsonl"
CONFIG = ROOT / "config.json"
MODES_DIR = ROOT / "protocols" / "modes"
GLOBAL = ROOT / "protocols" / "global.md"
CLAUDE_HOME = Path.home() / ".claude"
CODEX_HOME = Path.home() / ".codex"

CODEX_BLOCK = re.compile(r"(?s)<!-- nerve-center:begin.*?<!-- nerve-center:end -->\n?")

DEFAULT_CONFIG = {"session_limit": 5, "initiatives": {}}
BLOCK_MAX = 120  # minutes


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_ts(s):
    return datetime.fromisoformat(s) if s else None


def ago(s):
    ts = parse_ts(s)
    if not ts:
        return "-"
    secs = (datetime.now(timezone.utc) - ts).total_seconds()
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if secs >= size:
            return f"{int(secs // size)}{unit}"
    return "now"


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def save_json(path, obj):
    write_atomic(path, json.dumps(obj, indent=2) + "\n")


def log_event(kind, sid, **data):
    EVENTS.parent.mkdir(parents=True, exist_ok=True)
    with EVENTS.open("a") as f:
        f.write(json.dumps({"ts": now(), "event": kind, "session": sid, **data}) + "\n")


def config():
    return {**DEFAULT_CONFIG, **load_json(CONFIG, {})}


def modes():
    return sorted(p.stem for p in MODES_DIR.glob("*.md"))


def _expand(p):
    return os.path.realpath(os.path.expanduser(p))


def _git_root(cwd):
    p = Path(cwd)
    for d in (p, *p.parents):
        if (d / ".git").exists():
            return d
    return p


def initiative_of(cwd):
    """The initiative whose configured folder most specifically contains cwd, or None if unmapped."""
    cwd = _expand(cwd or os.getcwd())
    best = None
    for name, prefixes in config()["initiatives"].items():
        for pre in [prefixes] if isinstance(prefixes, str) else prefixes:
            pre = _expand(pre)
            if (cwd == pre or cwd.startswith(pre + os.sep)) and (not best or len(pre) > len(best[1])):
                best = (name, pre)
    return best and best[0]


def folder_notes(cwd):
    """Personal notes from config.json "notes" for every folder containing cwd, broadest first."""
    cwd = _expand(cwd or os.getcwd())
    hits = [(len(_expand(p)), text) for p, text in config().get("notes", {}).items()
            if cwd == _expand(p) or cwd.startswith(_expand(p) + os.sep)]
    return [text for _, text in sorted(hits)]


def locate(cwd):
    """Return (initiative, repo) for a working directory; unmapped folders fall back to the repo name."""
    cwd = _expand(cwd or os.getcwd())
    repo = _git_root(cwd).name
    return initiative_of(cwd) or repo, repo


def valid_initiative_name(name):
    return bool(name) and name[0].isalnum() and all(c in "abcdefghijklmnopqrstuvwxyz0123456789.-" for c in name)


def default_map_path(cwd):
    return str(_git_root(_expand(cwd or os.getcwd())))


def map_initiative(name, path):
    """Add path to an initiative in config.json and re-file past sessions under it. Returns the re-filed count."""
    path = _expand(path)
    home = str(Path.home())
    shown = "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path
    raw = load_json(CONFIG, {})
    inits = raw.setdefault("initiatives", {})
    current = inits.get(name, [])
    current = [current] if isinstance(current, str) else current
    if not any(_expand(p) == path for p in current):
        inits[name] = current + [shown]
        save_json(CONFIG, raw)
    moved = 0
    for st in all_states():
        initiative = locate(st["cwd"])[0]
        if st["initiative"] != initiative:
            st["initiative"] = initiative
            save_json(state_path(st["id"]), st)  # a re-file is not activity: keep updated_at
            render_notes(st)
            moved += 1
    log_event("map", None, initiative=name, path=shown, refiled=moved)
    return moved


# --- focus blocks -----------------------------------------------------------

def last_block():
    """The current or most recent focus block; the old daily-focus format has no end time and counts as none."""
    b = load_json(FOCUS, {})
    return b if b.get("initiative") and b.get("ends_at") else None


def active_block():
    b = last_block()
    return b if b and not b.get("ended_at") and parse_ts(b["ends_at"]) > datetime.now(timezone.utc) else None


def minutes_left(block):
    return max(0, int((parse_ts(block["ends_at"]) - datetime.now(timezone.utc)).total_seconds() // 60))


def start_block(initiative, minutes=BLOCK_MAX):
    prev = active_block()
    if prev:
        end_block("replaced")
    start = datetime.now(timezone.utc).replace(microsecond=0)
    block = {"id": uuid.uuid4().hex[:12], "initiative": initiative, "minutes": minutes, "started_at": start.isoformat(),
             "ends_at": (start + timedelta(minutes=minutes)).isoformat()}
    save_json(FOCUS, block)
    log_event("focus-start", None, initiative=initiative, minutes=minutes)
    return block


def end_block(reason="ended"):
    b = active_block()
    if not b:
        return None
    b["ended_at"] = now()
    save_json(FOCUS, b)
    log_event("focus-end", None, initiative=b["initiative"], reason=reason,
              minutes_used=b["minutes"] - minutes_left(b))
    return b


def codex_instructions(current):
    """Codex has no @imports: carry global.md as a marked block in ~/.codex/AGENTS.md, keeping everything else."""
    block = (f"<!-- nerve-center:begin: generated from {GLOBAL}; edit that file, not this block -->\n"
             f"{GLOBAL.read_text().rstrip()}\n<!-- nerve-center:end -->\n")
    m = CODEX_BLOCK.search(current)
    if m:
        return current[:m.start()] + block + current[m.end():]
    return (current.rstrip() + "\n\n" if current.strip() else "") + block


def refresh_codex_instructions():
    """Keep an installed block in step with global.md. Never installs or touches a symlink: that is bin/install's job."""
    path = CODEX_HOME / "AGENTS.md"
    if path.is_symlink() or not path.exists():
        return False
    current = path.read_text()
    new = codex_instructions(current)
    if not CODEX_BLOCK.search(current) or new == current:
        return False
    write_atomic(path, new)
    return True


# --- improvement inbox: an append-only log (add, decide) folded into items ----

SOURCES = ("user", "ai")
DECISIONS = ("held", "promoted", "merged", "routed", "dropped")
OPEN = ("open", "held")


def _append_inbox(rec):
    INBOX.parent.mkdir(parents=True, exist_ok=True)
    with INBOX.open("a") as f:
        f.write(json.dumps(rec) + "\n")  # one write per line keeps parallel appends whole


def improvements():
    """Every captured idea, oldest first, with its latest decision folded in (status 'open' until decided)."""
    items = {}
    try:
        lines = INBOX.read_text().splitlines()
    except OSError:
        lines = []
    for line in lines:
        try:
            rec = json.loads(line)
            if rec["event"] == "add":
                items[rec["id"]] = {**{k: v for k, v in rec.items() if k != "event"}, "status": "open"}
            elif rec["event"] == "decide" and rec["id"] in items:
                items[rec["id"]].update(status=rec["status"], note=rec.get("note"), decided_at=rec["ts"])
        except (ValueError, KeyError, TypeError):
            continue
    return list(items.values())


def improvement(prefix):
    matches = [i for i in improvements() if i["id"].startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"{'no' if not matches else 'ambiguous'} improvement matching {prefix}")
    return matches[0]


def add_improvement(text, source, session=None, initiative=None, ts=None):
    if source not in SOURCES:
        raise ValueError(f"source must be one of {', '.join(SOURCES)}")
    if not text or not text.strip():
        raise ValueError("an improvement needs text")
    taken = {i["id"] for i in improvements()}
    iid = next(h for h in iter(lambda: uuid.uuid4().hex[:6], None) if h not in taken)
    rec = {"ts": ts or now(), "event": "add", "id": iid, "text": " ".join(text.split()), "from": source,
           "session": session, "initiative": initiative}
    _append_inbox(rec)
    return {**rec, "status": "open"}


def decide_improvement(prefix, status, note=None, ts=None):
    if status not in DECISIONS:
        raise ValueError(f"status must be one of {', '.join(DECISIONS)}")
    item = improvement(prefix)
    _append_inbox({"ts": ts or now(), "event": "decide", "id": item["id"], "status": status, "note": note})
    return {**item, "status": status, "note": note}


# --- session state --------------------------------------------------------

def state_path(sid):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}", sid):
        raise ValueError("invalid session id")
    return STATE / f"{sid}.json"


def get_state(sid):
    return load_json(state_path(sid), None)


def all_states():
    return [s for s in (load_json(p, None) for p in STATE.glob("*.json")) if s]


def new_state(sid, cwd, agent="claude", agent_pid=None, manual=False):
    cwd = _expand(cwd or os.getcwd())
    initiative, repo = locate(cwd)
    return {"id": sid, "cwd": cwd, "initiative": initiative, "repo": repo,
            "agent": agent, "agent_pid": agent_pid, "manual": manual,
            "started_at": now(), "status": "open", "prompts": 0}


def agent_of(st):
    # Records written before agent-neutral support were all Claude Code.
    return st.get("agent", "claude")


def skill_name(agent, name):
    return ("$" if agent == "codex" else "/" if agent == "claude" else "") + name


def resume_command(st):
    if st.get("manual"):
        return f"nerve start --agent {agent_of(st)} --session {st['id']}"
    if agent_of(st) == "claude":
        return f"claude --resume {st['id']}"
    if agent_of(st) == "codex":
        return f"codex resume {st['id']}"
    return f"reopen the original conversation; nerve show {st['id']}"


def agent_ancestors():
    """Nearest agent first; unavailable in some sandboxes, so env IDs come first."""
    pid, seen, out = os.getppid(), set(), []
    while pid > 1 and pid not in seen:
        seen.add(pid)
        try:
            r = subprocess.run(["ps", "-p", str(pid), "-o", "ppid=,comm="],
                               capture_output=True, text=True, timeout=1, check=True)
            parent, comm = r.stdout.strip().split(None, 1)
            name = Path(comm).name
            if name in ("claude", "codex"):
                out.append((name, pid))
            pid = int(parent)
        except (OSError, ValueError, subprocess.SubprocessError):
            break
    return out


def agent_process(agent):
    return next((pid for name, pid in agent_ancestors() if name == agent), None)


def current_session():
    for key, agent in (("CODEX_THREAD_ID", "codex"), ("CODEX_SESSION_ID", "codex"),
                       ("CLAUDE_CODE_SESSION_ID", "claude")):
        if os.environ.get(key):
            return os.environ[key], agent
    live = live_sessions()
    for agent, pid in agent_ancestors():
        matches = {d["sessionId"] for d in live if d.get("pid") == pid and d.get("agent") == agent}
        if len(matches) == 1:
            return matches.pop(), agent
        if len(matches) > 1:
            raise ValueError("multiple sessions share this agent process; pass --session")
    raise ValueError("no current session; pass --session (manual sessions: nerve start --agent NAME)")


def start_session(sid, cwd, agent="claude", source="startup", agent_pid=None, manual=False):
    st = get_state(sid)
    if st is None:
        st = new_state(sid, cwd, agent, agent_pid, manual)
        log_event("start", sid, agent=agent, source=source, initiative=st["initiative"], repo=st["repo"])
    else:
        if agent_of(st) != agent:
            raise ValueError("session belongs to a different agent")
        # Compaction refreshes context, not lifecycle; preserve park/close and resume counters.
        if source != "compact":
            st["resumed_from"] = st["status"]
            st["prompts_at_resume"] = st.get("prompts", 0)
            st["status"] = "open"
            st.pop("ended_at", None)
            log_event("resume", sid, agent=agent, source=source, was=st["resumed_from"])
        st["agent"] = agent
        st["agent_pid"] = agent_pid or st.get("agent_pid")
    put_state(st)
    return st


def status_at_end(st):
    """Where a session lands if its terminal closes now. end_session and the board's close hint share it."""
    if st["status"] != "open":
        return st["status"]
    idle_resume = st.get("resumed_from") == "parked" and st.get("prompts", 0) == st.get("prompts_at_resume")
    # A prompt after parking reopens the status; the park still stands unless a newer brief started new work.
    still_parked = holds_park(st) and st.get("brief", {}).get("set_at", "") <= st["handoff"].get("parked_at", "")
    if idle_resume or still_parked:
        return "parked"
    live_handoff = st.get("handoff") and not st.get("outcome")
    if not st.get("brief") and not st.get("manual") and not live_handoff:
        return "closed"  # a quick question needs no closing ritual; a handoff nobody closed never closes itself
    return "unclosed"


def close_hint(st):
    """What the board says to do with an open session's tab."""
    if not st:
        return "-"
    if st["status"] == "closed":
        return "close: done"
    a = agent_of(st)
    return {"parked": "close: parked", "closed": "close: no brief"}.get(
        status_at_end(st), f"{skill_name(a, 'park')} or {skill_name(a, 'debrief')}")


def end_session(st, reason):
    st["ended_at"], st["end_reason"] = now(), reason
    st["agent_pid"] = None
    if st["status"] == "open":
        st["status"] = status_at_end(st)
        if st["status"] == "closed":
            st["outcome"], st["auto_closed"] = "done", True
    put_state(st)
    log_event("end", st["id"], agent=agent_of(st), reason=reason, status=st["status"])


def thread_named(name):
    """The session that currently holds a named thread: the parked one, else the most recent."""
    held = [s for s in all_states() if s.get("thread") == name]
    return max(held, key=lambda s: (s["status"] == "parked", s.get("updated_at", "")), default=None)


def valid_thread_name(name):
    return bool(name) and name[0].isalnum() and all(c in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in name)


def holds_park(st):
    """Parked in this conversation and not resumed, closed or superseded since (a prompt alone reopens the status)."""
    return bool(st.get("handoff")) and not st.get("outcome") and not st.get("resumed_from")


def retire_continued(st):
    """A session that picked up a parked thread replaces it once it parks or closes (unless abandoned)."""
    old = get_state(st["continues"]) if st.get("continues") else None
    if old and old["status"] == "parked" and old["id"] != st["id"]:
        old["status"], old["outcome"] = "closed", "superseded"
        old["close_note"] = f"Continued by {st['id']}."
        put_state(old)
        log_event("close", old["id"], outcome="superseded", by=st["id"])


def close_state(st, outcome, note=None):
    st["status"], st["outcome"] = "closed", outcome
    st.pop("auto_closed", None)
    if note:
        st["close_note"] = note
    put_state(st)
    log_event("close", st["id"], outcome=outcome)
    if outcome not in ("abandoned", "stale"):  # neither finished the thread, so the park it continued stands
        retire_continued(st)


def put_state(st):
    st["updated_at"] = now()
    save_json(state_path(st["id"]), st)
    render_notes(st)


def add_debrief(st, new):
    """Later debriefs add to the first: new fields win, promote items append, scores merge per criterion."""
    old = st.get("debrief", {})
    out = {**old, **new}
    if old.get("promote") and new.get("promote"):
        out["promote"] = old["promote"] + new["promote"]
    if old.get("scores") and new.get("scores") and old.get("scale") == new.get("scale"):
        out["scores"] = {k: {**old["scores"].get(k, {}), **new["scores"].get(k, {})}
                         for k in sorted({**old["scores"], **new["scores"]})}
    st["debrief"] = out


def _ai_title(path, version):
    # ponytail: reads the transcript's last 512 KB per change; Claude rewrites ai-title often enough to be there
    with open(path, "rb") as f:
        f.seek(max(0, version[1] - 512_000))  # version = (mtime, size)
        lines = f.read().decode("utf-8", "replace").splitlines()
    for line in reversed(lines):
        if '"ai-title"' in line:
            try:
                return json.loads(line).get("aiTitle")
            except ValueError:
                pass
    return None


_title_cache = {}


def session_title(st):
    """What a session is about, at a glance: the brief's title, else the agent's own title, else the first prompt."""
    title = st.get("brief", {}).get("title")
    if not title and agent_of(st) == "claude":
        for p in (CLAUDE_HOME / "projects").glob(f"*/{st['id']}.jsonl"):
            s = p.stat()
            key = (str(p), (s.st_mtime, s.st_size))
            if key not in _title_cache:
                _title_cache[key] = _ai_title(*key)
            title = _title_cache[key]
    if not title and agent_of(st) == "codex" and (CODEX_HOME / "state_5.sqlite").exists():
        try:
            db = sqlite3.connect((CODEX_HOME / "state_5.sqlite").as_uri() + "?mode=ro", uri=True, timeout=1)
            try:
                row = db.execute("SELECT title FROM threads WHERE id = ?", (st["id"],)).fetchone()
            finally:
                db.close()
            title = row and row[0] and " ".join(row[0].split())[:70]
        except sqlite3.Error:
            pass
    return title or st.get("first_prompt") or st.get("thread") or st["id"][:8]


def label(st):
    if not st:
        return "(unregistered: started before hooks)"
    if st.get("brief"):
        return "Done = " + st["brief"]["done"]
    if st.get("first_prompt"):
        return '"' + st["first_prompt"] + '"'
    return "(no brief)"


# --- live sessions (registry, agent processes, explicit manual lifecycle) ---

def _alive(pid):
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 1:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False


def live_sessions():
    out = {}
    for p in (CLAUDE_HOME / "sessions").glob("*.json"):
        d = load_json(p, None)
        if not d or not d.get("sessionId") or d.get("kind", "interactive") != "interactive":
            continue
        if _alive(d.get("pid")):
            out[d["sessionId"]] = {**d, "agent": "claude"}
    for st in all_states():
        sid = st["id"]
        if sid in out or st.get("ended_at"):
            continue
        manual = st.get("manual") and st["status"] == "open"
        if manual or _alive(st.get("agent_pid")):
            out[sid] = {"sessionId": sid, "cwd": st["cwd"], "agent": agent_of(st),
                        "pid": st.get("agent_pid"), "status": "manual" if manual else st["status"],
                        "updatedAt": parse_ts(st.get("updated_at") or st["started_at"]).timestamp() * 1000}
    return list(out.values())


def terminal_of(pid):
    """The tty of a claude process, or None. Also the check that a registry pid still is the session it names."""
    r = subprocess.run(["ps", "-o", "tty=,comm=", "-p", str(pid)], capture_output=True, text=True)
    tty, _, comm = r.stdout.strip().partition(" ")
    return f"/dev/{tty}" if tty not in ("", "?", "??") and Path(comm.strip()).name == "claude" else None


STALE_HOURS = 2    # an idle open session untouched this long is closed by `nerve shutdown`
OLD_LOOSE_DAYS = 1   # a NEEDS CLOSING entry this old is settled by it
OLD_PARK_DAYS = 30   # a parked thread this old is listed by it


def _hours_since(ts):
    return (datetime.now(timezone.utc) - ts).total_seconds() / 3600 if ts else 0


def shutdown_plan(me=None, terminal_of=terminal_of):
    """Live sessions split into those `nerve shutdown` closes (finished, or idle and stale) and those it flags, with why."""
    # ponytail: closes Claude CLI sessions only; Codex and desktop-app sessions are flagged. Add them when they pile up too.
    close, flag = [], []
    for d in live_sessions():
        st = get_state(d["sessionId"]) or {}
        tty = terminal_of(d["pid"]) if d.get("agent") == "claude" and d.get("pid") else None
        # Untouched since the user's last prompt or the agent's last status change, whichever is later.
        touched = max(filter(None, [parse_ts(st.get("last_prompt_at") or st.get("started_at")),
                                    d.get("updatedAt") and datetime.fromtimestamp(d["updatedAt"] / 1000, timezone.utc)]),
                      default=None)
        hours = _hours_since(touched)
        if d["sessionId"] == me:
            why, closing = "this session", False
        elif not tty:
            why, closing = "in the Claude app" if d.get("entrypoint") == "claude-desktop" else "not a Claude terminal", False
        elif d.get("status") != "idle":
            why, closing = "busy", False
        elif st.get("status") in ("parked", "closed"):  # nothing typed since it was parked or closed
            why, closing = "parked" if st["status"] == "parked" else "done", True
        elif hours >= STALE_HOURS:
            why, closing = "stale", True
        else:
            why, closing = close_hint(st).removeprefix("close: "), False
        (close if closing else flag).append({**d, "tty": tty, "why": why, "hours": hours})
    return close, flag


def settle(st):
    """Take an ended session off NEEDS CLOSING without a debrief: keep a handoff, else close it as done or stale."""
    if st.get("handoff") and not st.get("outcome"):
        st["status"] = "parked"
        put_state(st)
        log_event("park", st["id"], by="shutdown")
        return "parked"
    outcome = "done" if st.get("debrief") else "stale"
    close_state(st, outcome, None if outcome == "done" else "closed stale by nerve shutdown, no debrief")
    return outcome


def board_data(days=14):
    """What the board shows: live sessions grouped by initiative (focus first), parked threads, needs-closing."""
    states = {s["id"]: s for s in all_states()}
    live = live_sessions()
    block = active_block()
    groups = collections.defaultdict(list)
    for d in live:
        st = states.get(d["sessionId"])
        groups[st["initiative"] if st else locate(d.get("cwd"))[0]].append((d, st))
    focus = block and block["initiative"]
    groups = {g: sorted(groups[g], key=lambda x: x[0].get("updatedAt", 0), reverse=True)
              for g in sorted(groups, key=lambda g: (g != focus, g))}
    live_ids = {d["sessionId"] for d in live}
    parked = sorted((s for s in states.values() if s["status"] == "parked" and s["id"] not in live_ids),
                    key=lambda s: s.get("handoff", {}).get("parked_at", ""), reverse=True)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    loose = sorted((s for s in states.values() if s["status"] in ("unclosed", "open") and s["id"] not in live_ids
                    and (parse_ts(s.get("ended_at") or s.get("updated_at")) or cutoff) >= cutoff
                    and (s.get("manual") or s.get("brief") or (s.get("handoff") and not s.get("outcome")))),
                   key=lambda s: s.get("ended_at") or s.get("updated_at", ""), reverse=True)
    return {"block": block, "limit": config()["session_limit"], "live": live, "groups": groups,
            "parked": parked, "loose": loose, "ideas": sum(1 for i in improvements() if i["status"] == "open")}


def evidence_sessions(cutoff):
    """Merge prompt histories and ledger without double counting; times are seconds.

    Codex's SQLite thread metadata provides cwd only. Never write to either agent's data.
    Returns session summaries and hourly activity buckets (not simultaneous concurrency).
    """
    states = all_states()
    projects = {(agent_of(s), s["id"]): s["cwd"] for s in states}
    db_path = CODEX_HOME / "state_5.sqlite"
    if db_path.exists():
        try:
            db = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=1)
            try:
                for sid, cwd in db.execute("SELECT id, cwd FROM threads"):
                    projects.setdefault(("codex", sid), cwd)
            finally:
                db.close()
        except sqlite3.Error:
            pass
    sessions, hours = {}, {}
    for agent, path, id_key, ts_key, scale in (
        ("claude", CLAUDE_HOME / "history.jsonl", "sessionId", "timestamp", 1000),
        ("codex", CODEX_HOME / "history.jsonl", "session_id", "ts", 1),
    ):
        try:
            stream = path.open()
        except OSError:
            continue
        with stream:
            for line in stream:
                try:
                    row = json.loads(line)
                    sid, ts = row.get(id_key), float(row.get(ts_key, 0)) / scale
                    if not sid or ts < cutoff:
                        continue
                    key = (agent, sid)
                    s = sessions.setdefault(key, {"agent": agent, "first": ts, "prompts": 0,
                        "project": row.get("project") or projects.get(key)})
                    s["first"] = min(s["first"], ts)
                    s["prompts"] += 1
                    hours.setdefault(int(ts // 3600), set()).add(key)
                except (ValueError, TypeError, AttributeError):
                    continue
    for st in states:
        ts = parse_ts(st["started_at"]).timestamp()
        key = (agent_of(st), st["id"])
        if ts >= cutoff and key not in sessions:
            sessions[key] = {"agent": agent_of(st), "first": ts,
                             "prompts": st.get("prompts", 0), "project": st["cwd"]}
    return sessions, hours


# --- human-readable notes ---------------------------------------------------

def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


def notes_path(st):
    return NOTES / f"{st['started_at'][:10]}-{_slug(st['repo'])}-{st['id'][:8]}.md"


FIELD_LABELS = {
    "mode": "Mode", "done": "Done =", "intent": "Intent", "raise": "Raise", "raise_decision": "Raise decision",
    "raise_result": "What the raise found", "context": "Context",
    "assume": "Assumptions", "success": "Success criteria", "tier": "Tier", "out": "Out of scope",
    "aim": "Aim", "state": "State", "next": "Next action", "questions": "Open questions",
    "worked": "What worked", "steer": "Where I had to steer", "missing": "Missing context at start",
    "oneshot": "What would have made it one-shot", "promote": "Promote", "rating": "Worth it (1-5)",
}


# Session rating criteria; the definitions live in protocols/rating.md.
CRITERIA = {
    "A1": "Chunk sized and delivered", "A2": "Answered at the size asked", "A3": "Stayed on the aim",
    "A4": "Kept the user oriented", "A5": "Claims backed by evidence",
    "U1": "Clear ask up front", "U2": "Shared what they already knew", "U3": "Made the calls when asked",
    "U4": "Kept side quests out", "O1": "Clean handoff",
}


def parse_scores(ai, user):
    """`A2=3:evidence` from the AI, `A2=4` from the user → {"A2": {"ai": 3, "evidence": .., "user": 4}}."""
    scores = {}
    for who, items in (("ai", ai or []), ("user", user or [])):
        for item in items:
            key, _, rest = item.partition("=")
            value, _, evidence = rest.partition(":")
            key = key.strip().upper()
            if key not in CRITERIA or value.strip() not in tuple("12345"):
                raise ValueError(f"bad score {item!r}: use ID=1-5[:evidence] with ID in {', '.join(CRITERIA)}")
            entry = scores.setdefault(key, {})
            entry[who] = int(value)
            if evidence.strip():
                entry["evidence"] = evidence.strip()
    for key, entry in scores.items():
        if "ai" in entry and not entry.get("evidence"):
            raise ValueError(f"score {key} needs evidence: {key}=N:<what in the session shows it>")
    return dict(sorted(scores.items()))


def score_value(debrief, value):
    """Debriefs before the 1-5 scale (no `scale` key) scored 0/1/2: read them as 1/3/5."""
    return value if debrief.get("scale") == 5 else 1 + 2 * value


def _scores_section(scores, scale):
    lines = [f"## Scores ({'1-5' if scale == 5 else '0-2'})", ""]
    for key, e in scores.items():
        both = f"AI {e.get('ai', '-')}" + (f" · user {e['user']}" if "user" in e else "")
        lines.append(f"- **{key} {CRITERIA[key]}** {both}" + (f": {e['evidence']}" if e.get("evidence") else ""))
    return lines + [""]


def _section(title, d):
    lines = [f"## {title}", ""]
    for k, v in d.items():
        if k.endswith("_at") or v in (None, "", []):
            continue
        name = FIELD_LABELS.get(k, k)
        if isinstance(v, list):
            lines.append(f"- **{name}**")
            lines += [f"  - {x}" for x in v]
        else:
            lines.append(f"- **{name}** {v}")
    return lines + [""]


def render_notes(st):
    if not any(st.get(k) for k in ("brief", "handoff", "debrief", "outcome")):
        return
    lines = [f"# {label(st)}", "",
             f"- session: `{st['id']}`",
             f"- agent: {agent_of(st)}",
             f"- initiative / repo: {st['initiative']} / {st['repo']}",
             f"- cwd: `{st['cwd']}`",
             f"- started: {st['started_at']} · prompts: {st.get('prompts', 0)}",
             f"- status: **{st['status']}**" + (f" ({st['outcome']})" if st.get("outcome") else ""),
             f"- resume: `{resume_command(st)}`"]
    if st.get("thread"):
        lines.append(f"- thread: **{st['thread']}**")
    if st.get("continues"):
        lines.append(f"- continues: `{st['continues']}`")
    lines.append("")
    if st.get("brief"):
        lines += _section("Brief", st["brief"])
    for i, old in enumerate(st.get("brief_history", []), 1):
        lines += _section(f"Earlier brief #{i}", old)
    if st.get("handoff"):
        lines += _section("Handoff", st["handoff"])
    if st.get("debrief"):
        lines += _section("Debrief", {k: v for k, v in st["debrief"].items() if k != "scores"})
        if st["debrief"].get("scores"):
            lines += _scores_section(st["debrief"]["scores"], st["debrief"].get("scale"))
    if st.get("close_note"):
        lines += ["## Closing note", "", st["close_note"], ""]
    NOTES.mkdir(parents=True, exist_ok=True)
    notes_path(st).write_text("\n".join(lines))
