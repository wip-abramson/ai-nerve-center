"""nerve ui: a local control panel over the ledger. The page watches; every action lands in a Terminal tab.

Bound to 127.0.0.1 only. Actions open terminals, so a POST must carry the token written into the page at
startup, the expected Host, and no foreign Origin. Session IDs and thread names never reach a shell: the new
tab runs a fixed launcher that reads an argv list from a one-time file and execs it.
"""
import collections
import hmac
import json
import os
import secrets
import shlex
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from nerve import agent_of, ago, all_states, board_data, close_state, get_state, label, minutes_left, session_title

PORT = 48217
PAGE = Path(__file__).with_name("ui.html")
TOKEN = secrets.token_urlsafe(32)

FOCUS_TAB = """on run argv
  tell application "Terminal"
    repeat with w in windows
      repeat with t in tabs of w
        if tty of t is item 1 of argv then
          set selected of t to true
          set index of w to 1
          activate
          return "ok"
        end if
      end repeat
    end repeat
  end tell
  return "missing"
end run"""
NEW_TAB = """on run argv
  tell application "Terminal"
    activate
    do script item 1 of argv
  end tell
end run"""


def osascript(script, arg):
    r = subprocess.run(["osascript", "-e", script, arg], capture_output=True, text=True, timeout=10)
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or "osascript failed")
    return r.stdout.strip()


def tty_of(pid):
    r = subprocess.run(["ps", "-o", "tty=", "-p", str(pid)], capture_output=True, text=True)
    tty = r.stdout.strip()
    return f"/dev/{tty}" if tty and tty not in ("?", "??") else None


def session_row(st, d=None):
    st = st or {}
    brief = st.get("brief", {})
    return {"id": (d or st).get("sessionId") or st.get("id"), "agent": (d or {}).get("agent") or agent_of(st),
            "name": (d or {}).get("name"), "status": (d or {}).get("status") or st.get("status"),
            "mode": brief.get("mode"), "label": label(st or None), "title": st and session_title(st),
            "aim": st.get("handoff", {}).get("aim"), "repo": st.get("repo"),
            "initiative": st.get("initiative"), "thread": st.get("thread"),
            "age": ago(st.get("last_prompt_at") or st.get("started_at")),
            "next": st.get("handoff", {}).get("next"), "parked": ago(st.get("handoff", {}).get("parked_at")),
            "ended": ago(st.get("ended_at") or st.get("updated_at"))}


def snapshot():
    b = board_data()
    block = b["block"]
    projects = collections.OrderedDict((init, {"live": [session_row(st, d) for d, st in rows],
                                               "parked": [], "loose": []})
                                       for init, rows in b["groups"].items())
    for key in ("parked", "loose"):
        for s in b[key]:
            projects.setdefault(s["initiative"], {"live": [], "parked": [], "loose": []})[key].append(session_row(s))
    return {"focus": block and {"initiative": block["initiative"], "left": minutes_left(block)},
            "limit": b["limit"], "open": len(b["live"]), "ideas": b["ideas"],
            "projects": [{"initiative": k, **v} for k, v in projects.items()]}


OUTCOMES = ("done", "abandoned", "superseded")


def act(action, target):
    """Focus a live session's tab, resume an ended session, or pick up a parked thread in a new tab.

    close:<outcome> is the one action that writes to the ledger: only for sessions on the needs-closing list.
    """
    if action.startswith("close:") and action[6:] in OUTCOMES:
        st = next((s for s in board_data()["loose"] if s["id"] == target), None)
        if not st:
            raise LookupError("only sessions that need closing can be closed here")
        close_state(st, action[6:], "closed from nerve ui without a debrief")
        return f"closed {target[:8]} ({action[6:]})"
    if action == "focus":
        d = next((d for d in board_data()["live"] if d["sessionId"] == target), None)
        tty = d and tty_of(d.get("pid"))
        if not tty:
            raise LookupError("no terminal found for that session")
        if osascript(FOCUS_TAB, tty) != "ok":
            raise LookupError(f"{tty} isn't a Terminal.app tab")
        return f"focused {tty}"
    if action == "resume":
        st = get_state(target)
        if not st or st.get("manual") or agent_of(st) not in ("claude", "codex"):
            raise LookupError("only Claude and Codex sessions can be resumed from here")
        argv = ["claude", "--resume", st["id"]] if agent_of(st) == "claude" else ["codex", "resume", st["id"]]
    elif action == "pickup":
        st = next((s for s in all_states() if s["status"] == "parked" and s.get("thread") == target), None)
        if not st:
            raise LookupError("no parked thread with that name")
        argv = ["codex" if agent_of(st) == "codex" else "claude", f"pick up {st['thread']}"]
    else:
        raise LookupError("unknown action")
    fd, spec = tempfile.mkstemp(prefix="nerve-ui-", suffix=".json")  # private to this user (0600)
    with os.fdopen(fd, "w") as f:
        json.dump({"cwd": st["cwd"], "argv": argv}, f)
    osascript(NEW_TAB, shlex.join(["exec", sys.executable, __file__, "launch", spec]))
    return " ".join(argv)


def launch(spec):
    """Run in the new Terminal tab: read the one-time spec, delete it, exec the agent without a shell."""
    with open(spec) as f:
        s = json.load(f)
    os.remove(spec)
    os.chdir(s["cwd"])
    os.execvp(s["argv"][0], s["argv"])


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def trusted(self):
        port = self.server.server_address[1]
        origins = (f"http://127.0.0.1:{port}", f"http://localhost:{port}")
        return (self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")
                and self.headers.get("Origin", origins[0]) in origins
                and self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none"))

    def do_GET(self):
        if not self.trusted():
            return self.send(403, {"error": "bad host"})
        if self.path == "/":
            return self.send(200, PAGE.read_text().replace("__TOKEN__", TOKEN).encode(), "text/html; charset=utf-8")
        if self.path == "/api/state":
            return self.send(200, snapshot())
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if (not self.trusted() or self.headers.get("Content-Type") != "application/json"
                or not hmac.compare_digest(self.headers.get("X-Nerve-Token", ""), TOKEN)):
            return self.send(403, {"error": "refused"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            self.send(200, {"ok": act(self.path.strip("/").removeprefix("api/"), str(body.get("target", "")))})
        except (LookupError, RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
            self.send(400, {"error": str(e)})

    def log_message(self, *args):
        pass


AGENT = "com.ai-nerve-center.ui"
PLIST = Path.home() / "Library/LaunchAgents" / f"{AGENT}.plist"
LOG = Path.home() / ".local/state/ai-nerve-center/ui.log"


def background(port, cli):
    """Install a launchd agent that runs nerve ui at login and restarts it if it dies."""
    import plistlib
    stop()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plistlib.dumps({
        "Label": AGENT, "ProgramArguments": [sys.executable, str(cli), "ui", "--port", str(port)],
        "RunAtLoad": True, "KeepAlive": True, "StandardOutPath": str(LOG), "StandardErrorPath": str(LOG)}))
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(PLIST)], check=True)
    return f"nerve ui running in the background at http://127.0.0.1:{port}/ (log: {LOG}). Stop: nerve ui --stop"


def stop():
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{AGENT}"], capture_output=True)
    if PLIST.exists():
        PLIST.unlink()
        return "background nerve ui stopped and removed"
    return "no background nerve ui installed"


def serve(port=PORT):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"nerve ui · http://127.0.0.1:{port}/ · Ctrl-C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__" and sys.argv[1:2] == ["launch"]:
    launch(sys.argv[2])
