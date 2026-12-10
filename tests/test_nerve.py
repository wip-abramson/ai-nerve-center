import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import nerve

spec = importlib.util.spec_from_file_location("nerve_hook", ROOT / "hooks/nerve.py")
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        for name, value in {
            "STATE": self.root / "ledger/state", "NOTES": self.root / "ledger/sessions",
            "EVENTS": self.root / "ledger/events.jsonl", "CLAUDE_HOME": self.root / "claude",
            "CODEX_HOME": self.root / "codex", "FOCUS": self.root / "focus.json",
            "CONFIG": self.root / "config.json", "INBOX": self.root / "ledger/inbox.jsonl",
        }.items():
            p = patch.object(nerve, name, value)
            p.start()
            self.addCleanup(p.stop)
        nerve.save_json(nerve.CONFIG, {"initiatives": {"alpha": [str(self.root / "alpha")],
                                                       "beta": [str(self.root / "beta")]}})
        for d in ("alpha/repo", "beta/repo", "client/repo/.git", "client/repo/sub"):
            (self.root / d).mkdir(parents=True)

    def start(self, sid, where, source="startup"):
        out = hook.on_start(sid, str(self.root / where), source, "claude", os.getpid())
        return out["hookSpecificOutput"]["additionalContext"], out.get("systemMessage", "")

    def test_codex_start_refreshes_only_an_installed_block(self):
        glob = self.root / "global.md"
        glob.write_text("rule one\n")
        with patch.object(nerve, "GLOBAL", glob):
            agents = nerve.CODEX_HOME / "AGENTS.md"
            agents.parent.mkdir(parents=True)
            agents.write_text("my own notes\n\n" + nerve.codex_instructions("") + "after\n")
            glob.write_text("rule two\n")
            hook.on_start("cx", str(self.root / "alpha/repo"), "startup", "codex", None)
            text = agents.read_text()
            self.assertIn("rule two", text)
            self.assertNotIn("rule one", text)
            self.assertTrue(text.startswith("my own notes\n") and text.endswith("after\n"))
            self.assertEqual(text.count("nerve-center:begin"), 1)
            hook.on_start("cl", str(self.root / "alpha/repo"), "startup", "claude", None)  # Claude never touches it
            agents.write_text("no markers\n")
            self.assertFalse(nerve.refresh_codex_instructions())
            agents.unlink()
            agents.symlink_to(glob)
            self.assertFalse(nerve.refresh_codex_instructions())
            self.assertEqual(glob.read_text(), "rule two\n")

    def test_improvement_log_folds_adds_and_decisions(self):
        a = nerve.add_improvement("  Capture   ideas ", "user", "s1", "alpha")
        b = nerve.add_improvement("Show a count", "ai")
        self.assertEqual(a["text"], "Capture ideas")
        with self.assertRaises(ValueError):
            nerve.add_improvement("x", "someone")
        with self.assertRaises(ValueError):
            nerve.add_improvement("  ", "ai")
        with self.assertRaises(ValueError):
            nerve.decide_improvement(a["id"], "done")
        with self.assertRaisesRegex(ValueError, "no improvement"):
            nerve.decide_improvement("zzzzzz", "held")
        with nerve.INBOX.open("a") as f:
            f.write("not json\n")
        nerve.decide_improvement(b["id"], "held", "wait for a second case")
        nerve.decide_improvement(b["id"], "promoted", "board")
        items = {i["id"]: i for i in nerve.improvements()}
        self.assertEqual((items[a["id"]]["status"], items[a["id"]]["from"]), ("open", "user"))
        self.assertEqual((items[b["id"]]["status"], items[b["id"]]["note"]), ("promoted", "board"))
        self.assertEqual(len(nerve.INBOX.read_text().splitlines()), 5)  # append-only: history kept

    def test_hub_sessions_see_the_untriaged_count(self):
        nerve.add_improvement("An idea", "user")
        out = hook.on_start("hub", str(nerve.ROOT), "startup", "claude", None)
        self.assertIn("1 untriaged improvement idea(s)", out["systemMessage"])
        self.assertNotIn("untriaged", self.start("elsewhere", "alpha/repo")[1])

    def test_folder_notes_reach_sessions_below_them(self):
        nerve.save_json(nerve.CONFIG, {**nerve.load_json(nerve.CONFIG, {}), "notes": {
            str(self.root / "alpha"): "Broad note.", str(self.root / "alpha/repo"): "Repo note."}})
        ctx = self.start("n1", "alpha/repo")[0]
        self.assertLess(ctx.index("Broad note."), ctx.index("Repo note."))
        self.assertNotIn("note.", self.start("n2", "beta/repo")[0])

    def test_explore_session_is_nudged_once_when_it_edits(self):
        self.start("ex", "alpha/repo")
        self.assertIsNone(hook.on_tool("ex", "Edit", {}))
        st = nerve.get_state("ex")
        st["brief"] = {"mode": "explore", "done": "Map it", "set_at": "t1"}
        nerve.put_state(st)
        self.assertIsNone(hook.on_tool("ex", "Bash", {"command": "ls"}))
        self.assertIn("re-brief", hook.on_tool("ex", "Bash", {"command": "gh pr create"})["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(hook.on_tool("ex", "Write", {}))
        st = nerve.get_state("ex")
        st["brief"] = {"mode": "explore", "done": "Map more", "set_at": "t2"}
        nerve.put_state(st)
        self.assertIsNotNone(hook.on_tool("ex", "Write", {}))

    def test_ui_state_actions_and_guards(self):
        import http.client, threading, ui
        self.start("live1", "alpha/repo")
        st = nerve.get_state("live1")
        st.update(status="parked", agent_pid=None, thread="alpha-thread", handoff={"next": "Do it", "parked_at": nerve.now()})
        nerve.put_state(st)
        server = ui.ThreadingHTTPServer(("127.0.0.1", 0), ui.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        def call(method, path, body=None, host=f"127.0.0.1:{port}", kind="application/json", token=ui.TOKEN, **extra):
            c = http.client.HTTPConnection("127.0.0.1", port)
            c.request(method, path, body and json.dumps(body),
                      {"Host": host, "Content-Type": kind, "X-Nerve-Token": token, **extra})
            r = c.getresponse()
            return r.status, json.loads(r.read() or b"{}") if path != "/" else None

        code, state = call("GET", "/api/state")
        self.assertEqual(code, 200)
        alpha = next(p for p in state["projects"] if p["initiative"] == "alpha")
        self.assertEqual(alpha["parked"][0]["next"], "Do it")
        self.assertEqual(call("GET", "/api/state", host="evil.example:80")[0], 403)
        for bad in ({"kind": "text/plain"}, {"token": "guess"}, {"Origin": "https://evil.example"},
                    {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(call("POST", "/api/pickup", {"target": "alpha-thread"}, **bad)[0], 403, bad)
        with patch.object(ui, "osascript", return_value="ok") as osa:
            code, body = call("POST", "/api/pickup", {"target": "alpha-thread"}, Origin=f"http://127.0.0.1:{port}")
            self.assertEqual(code, 200, body)
            cmd = osa.call_args[0][1].split()
            self.assertEqual(cmd[:4], ["exec", sys.executable, ui.__file__, "launch"])
            spec = cmd[4]
            self.assertEqual(json.loads(Path(spec).read_text()),
                             {"cwd": str(self.root / "alpha/repo"), "argv": ["claude", "pick up alpha-thread"]})
            with patch.object(ui.os, "execvp") as execvp, patch.object(ui.os, "chdir") as chdir:
                ui.launch(spec)
            chdir.assert_called_once_with(str(self.root / "alpha/repo"))
            execvp.assert_called_once_with("claude", ["claude", "pick up alpha-thread"])
            self.assertFalse(Path(spec).exists())
            self.assertEqual(call("POST", "/api/pickup", {"target": "nope"})[0], 400)
            self.assertEqual(call("POST", "/api/resume", {"target": "live1"})[1]["ok"], "claude --resume live1")
            self.assertEqual(call("POST", "/api/rm", {"target": "x"})[0], 400)
        loose = {**nerve.get_state("live1"), "id": "loose1", "status": "unclosed", "thread": None,
                 "brief": {"mode": "build", "done": "x"}, "ended_at": nerve.now()}
        nerve.put_state(loose)
        self.assertEqual(call("POST", "/api/close:abandoned", {"target": "live1"})[0], 400)
        self.assertEqual(call("POST", "/api/close:bogus", {"target": "loose1"})[0], 400)
        self.assertEqual(call("POST", "/api/close:done", {"target": "loose1"})[0], 200)
        closed = nerve.get_state("loose1")
        self.assertEqual((closed["status"], closed["outcome"], closed["close_note"]),
                         ("closed", "done", "closed from nerve ui without a debrief"))
        with patch.object(ui, "tty_of", return_value="/dev/ttys999"), \
             patch.object(ui, "osascript", return_value="ok") as osa, \
             patch.object(ui, "board_data", return_value={"live": [{"sessionId": "s", "pid": 1}]}):
            self.assertEqual(call("POST", "/api/focus", {"target": "s"})[1]["ok"], "focused /dev/ttys999")
            self.assertEqual(osa.call_args[0][1], "/dev/ttys999")

    def test_session_title_prefers_brief_then_agent_title_then_prompt(self):
        st = {"id": "abc", "agent": "claude", "first_prompt": "Fix the thing"}
        self.assertEqual(nerve.session_title(st), "Fix the thing")
        transcript = nerve.CLAUDE_HOME / "projects/-x/abc.jsonl"
        transcript.parent.mkdir(parents=True)
        transcript.write_text("\n".join(json.dumps(d) for d in (
            {"type": "ai-title", "aiTitle": "Old title"}, {"type": "user"}, {"type": "ai-title", "aiTitle": "New title"})))
        self.assertEqual(nerve.session_title(st), "New title")
        self.assertEqual(nerve.session_title({**st, "brief": {"title": "Brief title"}}), "Brief title")
        nerve.CODEX_HOME.mkdir()
        db = sqlite3.connect(nerve.CODEX_HOME / "state_5.sqlite")
        db.execute("CREATE TABLE threads (id TEXT, title TEXT)")
        db.execute("INSERT INTO threads VALUES ('cdx', 'Review   the\nsuite')")
        db.commit()
        db.close()
        self.assertEqual(nerve.session_title({"id": "cdx", "agent": "codex"}), "Review the suite")

    def test_old_daily_focus_is_never_applied(self):
        nerve.save_json(nerve.FOCUS, {"primary": "beta", "secondary": [], "set_on": "2026-09-24"})
        ctx, msg = self.start("s", "alpha/repo")
        self.assertIn("No focus block is running", ctx)
        self.assertIn("No focus block running", msg)
        self.assertNotIn("outside", ctx + msg)

    def test_unmapped_folder_is_asked_first_and_map_refiles(self):
        ctx, msg = self.start("u", "client/repo/sub")
        self.assertIn("isn't mapped", msg)
        self.assertEqual(nerve.get_state("u")["initiative"], "repo")
        self.assertLess(ctx.index("FIRST"), ctx.index("No focus block"))
        self.assertLess(ctx.index("No focus block"), ctx.index("No DRIVE brief"))
        self.assertNotIn("isn't mapped", self.start("u", "client/repo/sub", "compact")[1])
        st = nerve.get_state("u")
        st["brief"] = {"mode": "build", "done": "x"}
        nerve.put_state(st)
        before = nerve.get_state("u")["updated_at"]
        self.assertEqual(nerve.map_initiative("client", str(self.root / "client")), 1)
        self.assertEqual((nerve.get_state("u")["initiative"], nerve.get_state("u")["updated_at"]), ("client", before))
        self.assertIn("initiative / repo: client / repo", nerve.notes_path(nerve.get_state("u")).read_text())
        nerve.map_initiative("client", str(self.root / "client"))
        self.assertEqual(nerve.config()["initiatives"]["client"], [str(self.root / "client")])
        nerve.map_initiative("inner", str(self.root / "client/repo"))  # most specific folder wins
        self.assertEqual(nerve.locate(str(self.root / "client/repo/sub"))[0], "inner")
        self.assertEqual(nerve.locate(str(self.root / "client"))[0], "client")
        self.assertNotIn("isn't mapped", self.start("u2", "client/repo")[1])

    def test_start_warns_about_a_shared_checkout(self):
        self.assertNotIn("same checkout", self.start("s1", "client/repo")[0])
        ctx, msg = self.start("s2", "client/repo/sub")
        self.assertIn("same checkout", ctx)
        self.assertIn("s1", ctx)
        self.assertIn("same checkout", msg)
        self.assertNotIn("same checkout", self.start("s3", "alpha/repo")[0])
        self.assertNotIn("same checkout", self.start("s4", "alpha/repo")[0])  # not a git checkout

    def test_block_flags_sessions_outside_it(self):
        nerve.start_block("alpha", 30)
        ctx, msg = self.start("in", "alpha/repo")
        self.assertIn("In a focus block on alpha", ctx)
        self.assertNotIn("Focus block", msg)
        ctx, msg = self.start("out", "beta/repo")
        self.assertIn("↪ Focus block: alpha", msg)
        self.assertIn("Ask whether to end the block and switch", ctx)
        nerve.start_block("beta")  # replaces the running block
        self.assertEqual(nerve.active_block()["initiative"], "beta")
        self.assertEqual(nerve.minutes_left(nerve.active_block()), nerve.BLOCK_MAX - 1)
        nerve.end_block()
        self.assertIsNone(nerve.active_block())
        self.assertIn("No focus block", self.start("after", "beta/repo")[0])

    def test_block_expiry_is_flagged_once_to_sessions_it_covered(self):
        self.start("during", "alpha/repo")
        st = nerve.get_state("during")
        st["started_at"] = "2020-01-01T00:00:00+00:00"
        nerve.put_state(st)
        nerve.start_block("alpha", 30)
        block = nerve.last_block()
        block["ends_at"] = "2020-01-01T01:00:00+00:00"
        nerve.save_json(nerve.FOCUS, block)
        out = hook.on_prompt("during", str(self.root / "alpha/repo"), "go on", "claude")
        self.assertIn("has ended", out["systemMessage"])
        self.assertIn("re-engage", out["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(hook.on_prompt("during", str(self.root / "alpha/repo"), "again", "claude"))
        self.start("later", "alpha/repo")
        self.assertIsNone(hook.on_prompt("later", str(self.root / "alpha/repo"), "hi", "claude"))
        nerve.start_block("alpha", 30)
        nerve.end_block()  # ended by hand: nobody needs telling
        self.assertIsNone(hook.on_prompt("during", str(self.root / "alpha/repo"), "more", "claude"))

    def test_both_hook_lifecycles_and_compaction(self):
        for agent, skill in (("claude", "/drive"), ("codex", "$drive")):
            sid = agent + "-session"
            out = hook.on_start(sid, str(self.root), "startup", agent, os.getpid())
            self.assertIn(skill, out["hookSpecificOutput"]["additionalContext"])
            self.assertIn(f"No brief yet: say what you're working on, or {skill}.", out["systemMessage"])
            self.assertNotIn("systemMessage", hook.on_start(sid, str(self.root), "compact", agent, os.getpid()))
            hook.on_prompt(sid, str(self.root), "Build something", agent, os.getpid())
            st = nerve.get_state(sid)
            self.assertEqual((st["agent"], st["agent_pid"], st["prompts"]), (agent, os.getpid(), 1))
            st["status"] = "parked"
            nerve.put_state(st)
            hook.on_start(sid, str(self.root), "compact", agent, os.getpid())
            self.assertEqual(nerve.get_state(sid)["status"], "parked")
            hook.on_start(sid, str(self.root), "resume", agent, os.getpid())
            hook.on_start(sid, str(self.root), "compact", agent, os.getpid())
            hook.on_end(sid, "other")
            self.assertEqual(nerve.get_state(sid)["status"], "parked")
            self.assertIsNone(nerve.get_state(sid)["agent_pid"])
            hook.on_start(sid, str(self.root), "resume", agent, os.getpid())
            hook.on_prompt(sid, str(self.root), "More work", agent, os.getpid())
            st = nerve.get_state(sid)
            st["brief"] = {"mode": "build", "done": "Built"}
            nerve.put_state(st)
            hook.on_end(sid, "other")
            self.assertEqual(nerve.get_state(sid)["status"], "unclosed")

    def test_late_prompt_and_renudge_use_codex_syntax(self):
        out = hook.on_prompt("late", str(self.root), "$drive", "codex")
        self.assertIn("$drive", out["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("first_prompt", nerve.get_state("late"))
        for _ in range(5):
            out = hook.on_prompt("late", str(self.root), "Continue", "codex")
        self.assertIn("$drive", out["hookSpecificOutput"]["additionalContext"])

    def test_unbriefed_session_closes_itself_and_skips_the_board(self):
        for sid, brief in (("quick", None), ("briefed", {"mode": "build", "done": "Built"})):
            hook.on_start(sid, str(self.root), "startup", "claude", os.getpid())
            for _ in range(4):
                hook.on_prompt(sid, str(self.root), "question", "claude", os.getpid())
            if brief:
                st = nerve.get_state(sid)
                st["brief"] = brief
                nerve.put_state(st)
            hook.on_end(sid, "other")
        quick = nerve.get_state("quick")
        self.assertEqual((quick["status"], quick["outcome"], quick["auto_closed"]), ("closed", "done", True))
        self.assertEqual(nerve.get_state("briefed")["status"], "unclosed")
        hook.on_prompt("quick", str(self.root), "resumed", "claude", os.getpid())
        self.assertNotIn("auto_closed", nerve.get_state("quick"))

    def test_a_park_survives_one_more_prompt_and_the_tab_closing(self):
        def parked_then_prompted(sid, brief=None):
            hook.on_start(sid, str(self.root), "startup", "claude", os.getpid())
            hook.on_prompt(sid, str(self.root), "work", "claude", os.getpid())
            st = nerve.get_state(sid)
            st.update(thread=sid, handoff={"state": "s", "next": "n", "parked_at": nerve.now()}, status="parked",
                      **({"brief": brief} if brief else {}))  # what nerve park writes
            nerve.put_state(st)
            hook.on_prompt(sid, str(self.root), "Yep close it", "claude", os.getpid())
            return nerve.get_state(sid)

        for sid, brief in (("quick", None), ("briefed", {"mode": "build", "done": "d", "set_at": "2000"})):
            st = parked_then_prompted(sid, brief)
            self.assertEqual((st["status"], nerve.close_hint(st)), ("open", "close: parked"))
            hook.on_end(sid, "other")
            self.assertEqual(nerve.get_state(sid)["status"], "parked")
            self.assertIn(sid, [s["id"] for s in nerve.board_data()["parked"]])
        # A brief recorded after the park is new work: it still needs closing.
        st = parked_then_prompted("moved-on")
        st["brief"] = {"mode": "build", "done": "next chunk", "set_at": "9999"}
        nerve.put_state(st)
        self.assertEqual(nerve.close_hint(st), "/park or /debrief")
        hook.on_end("moved-on", "other")
        self.assertEqual(nerve.get_state("moved-on")["status"], "unclosed")
        # Resumed and worked on: the handoff is stale, so it needs closing, even with no brief...
        for sid, outcome, lands in (("stale", None, "unclosed"), ("finished", "done", "closed")):
            st = parked_then_prompted(sid)
            hook.on_end(sid, "other")
            if outcome:  # ...unless its thread was already closed
                nerve.close_state(nerve.get_state(sid), outcome)
            hook.on_start(sid, str(self.root), "resume", "claude", os.getpid())
            hook.on_prompt(sid, str(self.root), "one more thing", "claude", os.getpid())
            hook.on_end(sid, "other")
            self.assertEqual(nerve.get_state(sid)["status"], lands)
            self.assertEqual(sid in [s["id"] for s in nerve.board_data()["loose"]], lands == "unclosed")
        # No brief and no handoff closes itself; a session already closed just needs its tab closed.
        hook.on_start("q", str(self.root), "startup", "claude", os.getpid())
        self.assertEqual(nerve.close_hint(nerve.get_state("q")), "close: no brief")
        self.assertEqual(nerve.close_hint({**nerve.get_state("q"), "status": "closed"}), "close: done")

    def test_shutdown_closes_finished_and_stale_and_flags_the_rest(self):
        long_ago = "2000-01-01T00:00:00+00:00"
        for sid, status, pid in (("stale", "idle", os.getpid()), ("fresh", "idle", os.getpid()), ("parked", "idle", os.getpid()),
                                 ("busy", "busy", os.getpid()), ("me", "idle", os.getpid()), ("app", "idle", os.getppid())):
            nerve.save_json(nerve.CLAUDE_HOME / f"sessions/{sid}.json",
                            {"sessionId": sid, "pid": pid, "status": status, **({"entrypoint": "claude-desktop"} if sid == "app" else {})})
            hook.on_start(sid, str(self.root), "startup", "claude", pid)
        for sid in ("stale", "busy", "me", "app"):
            nerve.put_state({**nerve.get_state(sid), "started_at": long_ago, "brief": {"mode": "build", "done": "d"}})
        nerve.put_state({**nerve.get_state("parked"), "status": "parked", "thread": "t", "handoff": {"next": "n"}})
        hook.on_start("cx", str(self.root), "startup", "codex", os.getpid())
        in_terminal = lambda pid: "/dev/ttys001" if pid == os.getpid() else None
        close, flag = nerve.shutdown_plan("me", in_terminal)
        self.assertEqual({d["sessionId"]: d["why"] for d in close}, {"stale": "stale", "parked": "parked"})
        self.assertEqual({d["sessionId"]: d["why"] for d in flag},
                         {"fresh": "no brief", "busy": "busy", "me": "this session", "app": "in the Claude app",
                          "cx": "not a Claude terminal"})
        # A registry status change counts as a touch: the agent finished something the user may not have read.
        import time
        nerve.save_json(nerve.CLAUDE_HOME / "sessions/stale.json",
                        {"sessionId": "stale", "pid": os.getpid(), "status": "idle", "updatedAt": time.time() * 1000})
        self.assertEqual([d["sessionId"] for d in nerve.shutdown_plan("me", in_terminal)[0]], ["parked"])
        self.assertIsNone(nerve.terminal_of(os.getpid()))  # this test process is not a claude process

    def test_settle_takes_a_session_off_needs_closing_without_losing_a_thread(self):
        def ended(sid, **extra):
            hook.on_start(sid, str(self.root), "startup", "claude", os.getpid())
            nerve.put_state({**nerve.get_state(sid), "brief": {"mode": "build", "done": "d"}, **extra})
            hook.on_end(sid, "other")
            return nerve.get_state(sid)
        old = ended("old", status="parked", thread="thread-a", handoff={"next": "n"})
        self.assertEqual(old["status"], "parked")
        self.assertEqual(nerve.settle(ended("picked-up", continues="old", thread="thread-a")), "stale")
        st = nerve.get_state("picked-up")
        self.assertEqual((st["status"], st["outcome"], st["close_note"]), ("closed", "stale", "closed stale by nerve shutdown, no debrief"))
        self.assertEqual(nerve.get_state("old")["status"], "parked")  # the thread it continued is still there
        self.assertEqual(nerve.settle(ended("debriefed", debrief={"rating": "4"})), "done")
        self.assertEqual(nerve.settle(ended("holds", thread="thread-b", handoff={"next": "n"}, resumed_from="parked", prompts=3)), "parked")
        self.assertEqual(nerve.get_state("holds")["status"], "parked")
        self.assertEqual(nerve.board_data()["loose"], [])

    def test_shutdown_stops_the_process_and_records_the_end(self):
        from importlib.machinery import SourceFileLoader
        loader = SourceFileLoader("nerve_cli", str(ROOT / "bin/nerve"))
        cli = importlib.util.module_from_spec(importlib.util.spec_from_loader("nerve_cli", loader))
        loader.exec_module(cli)
        # A grandchild, so the shell reaps it when it dies, as happens to a real claude process.
        sh = subprocess.Popen(["sh", "-c", "sleep 60 & echo $!; wait"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(sh.kill)
        pid = int(sh.stdout.readline())
        hook.on_start("s", str(self.root), "startup", "claude", pid)
        nerve.put_state({**nerve.get_state("s"), "brief": {"mode": "build", "done": "d"}})
        with patch.object(cli.subprocess, "run") as run:  # no real Terminal window to close
            stuck = cli.stop_and_close([{"sessionId": "s", "pid": pid, "tty": "/dev/ttys999"}], wait=5)
        self.assertEqual((stuck, nerve._alive(pid)), ([], False))
        self.assertIn("/dev/ttys999", run.call_args.args[0])
        st = nerve.get_state("s")
        self.assertEqual((st["status"], st["end_reason"]), ("unclosed", "shutdown"))
        # The whole command: nothing happens without a y; with one it closes the stale session and clears the old entry.
        aged = (nerve.datetime.now(nerve.timezone.utc) - nerve.timedelta(days=2)).isoformat(timespec="seconds")
        nerve.save_json(nerve.state_path("s"), {**st, "ended_at": aged})
        import argparse, contextlib, io
        sh2 = subprocess.Popen(["sh", "-c", "sleep 60 & echo $!; wait"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(sh2.kill)
        pid2 = int(sh2.stdout.readline())
        hook.on_start("t", str(self.root), "startup", "claude", pid2)
        nerve.put_state({**nerve.get_state("t"), "brief": {"mode": "build", "done": "d", "title": "Loose work"}})
        plan = ([{"sessionId": "t", "pid": pid2, "tty": "/dev/ttys999", "why": "stale", "hours": 5}],
                [{"sessionId": "k", "pid": 1, "tty": None, "why": "busy", "hours": 0.5}])
        for answer, said in (("n", "Nothing closed."), ("y", "Closed 1 terminals. Settled 2 without a debrief: 2 stale.")):
            out = io.StringIO()
            with patch.object(cli, "shutdown_plan", return_value=plan), patch.object(cli, "current_session", side_effect=ValueError), \
                    patch("builtins.input", return_value=answer) as ask, patch.object(cli.subprocess, "run"), \
                    contextlib.redirect_stdout(out):
                cli.cmd_shutdown(argparse.Namespace(dry_run=False))
            self.assertIn("Close 1 terminals and clear 1 old entries?", ask.call_args.args[0])
            self.assertIn("Loose work", out.getvalue())
            self.assertIn(said, out.getvalue())
            self.assertEqual(nerve._alive(pid2), answer == "n")
        self.assertEqual([nerve.get_state(x)["outcome"] for x in ("t", "s")], ["stale", "stale"])

    def test_closed_session_stays_closed_at_end(self):
        st = nerve.start_session("done", str(self.root), "codex")
        st["status"] = "closed"
        nerve.put_state(st)
        hook.on_end("done", "other")
        self.assertEqual(nerve.get_state("done")["status"], "closed")

    def test_live_registry_deduplicates_and_rejects_missing_pid(self):
        nerve.save_json(nerve.CLAUDE_HOME / "sessions/a.json", {"sessionId": "old", "pid": os.getpid()})
        nerve.save_json(nerve.CLAUDE_HOME / "sessions/b.json", {"sessionId": "invalid"})
        nerve.start_session("old", str(self.root), "claude", agent_pid=os.getpid())
        nerve.start_session("new", str(self.root), "codex", agent_pid=os.getpid())
        nerve.start_session("web", str(self.root), "chatgpt", manual=True)
        nerve.start_session("dead", str(self.root), "codex", agent_pid=99999999)
        self.assertEqual({s["sessionId"] for s in nerve.live_sessions()}, {"old", "new", "web"})
        self.assertEqual(len(nerve.live_sessions()), 3)
        nerve.end_session(nerve.get_state("web"), "manual")
        self.assertNotIn("web", {s["sessionId"] for s in nerve.live_sessions()})
        for pid in (None, "12", -1, 0, 1, True):
            self.assertFalse(nerve._alive(pid))

    def test_env_then_ancestry_resolution_and_ambiguity(self):
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "thread", "CODEX_SESSION_ID": "other"}, clear=True):
            self.assertEqual(nerve.current_session(), ("thread", "codex"))
        with patch.dict(os.environ, {"CODEX_SESSION_ID": "session"}, clear=True):
            self.assertEqual(nerve.current_session(), ("session", "codex"))
        nerve.start_session("ancestor", str(self.root), "codex", agent_pid=os.getpid())
        with patch.dict(os.environ, {}, clear=True), patch.object(nerve, "agent_ancestors", return_value=[("codex", os.getpid())]):
            self.assertEqual(nerve.current_session(), ("ancestor", "codex"))
            nerve.start_session("ambiguous", str(self.root), "codex", agent_pid=os.getpid())
            with self.assertRaisesRegex(ValueError, "multiple sessions"):
                nerve.current_session()

    def test_process_chain_and_sandbox_denial(self):
        rows = ["30 zsh", "1 /opt/bin/codex"]
        with patch.object(nerve.subprocess, "run", side_effect=[subprocess.CompletedProcess([], 0, r) for r in rows]):
            self.assertEqual(nerve.agent_ancestors(), [("codex", 30)])
        with patch.object(nerve.subprocess, "run", side_effect=PermissionError):
            self.assertEqual(nerve.agent_ancestors(), [])

    def test_legacy_notes_and_resume_commands(self):
        st = nerve.new_state("legacy", str(self.root))
        st.pop("agent")
        st["brief"] = {"mode": "build", "done": "A result"}
        nerve.put_state(st)
        self.assertIn("claude --resume legacy", nerve.notes_path(st).read_text())
        st["agent"] = "codex"
        nerve.put_state(st)
        self.assertIn("codex resume legacy", nerve.notes_path(st).read_text())
        st["manual"] = True
        self.assertIn("nerve start --agent codex", nerve.resume_command(st))

    def test_history_stats_merge_read_only_metadata_and_legacy(self):
        import time
        ts = int(time.time())
        nerve.CLAUDE_HOME.mkdir()
        nerve.CODEX_HOME.mkdir()
        (nerve.CLAUDE_HOME / "history.jsonl").write_text(json.dumps({"sessionId": "c", "timestamp": ts * 1000, "project": str(self.root)}) + "\ninvalid\n")
        (nerve.CODEX_HOME / "history.jsonl").write_text(json.dumps({"session_id": "x", "ts": ts, "text": "hello"}) + "\nnull\n")
        dbpath = nerve.CODEX_HOME / "state_5.sqlite"
        with sqlite3.connect(dbpath) as db:
            db.execute("CREATE TABLE threads(id TEXT, cwd TEXT)")
            db.execute("INSERT INTO threads VALUES (?, ?)", ("x", str(self.root / "project")))
        before = dbpath.read_bytes()
        nerve.start_session("x", str(self.root / "project"), "codex")
        nerve.start_session("m", str(self.root), "gemini", manual=True)
        sessions, hours = nerve.evidence_sessions(ts - 60)
        self.assertEqual(len(sessions), 3)
        self.assertEqual(sum(s["prompts"] for s in sessions.values()), 2)
        self.assertEqual(sessions[("codex", "x")]["project"], str(self.root / "project"))
        self.assertEqual(max(map(len, hours.values())), 2)
        self.assertEqual(dbpath.read_bytes(), before)
        dbpath.write_bytes(b"unavailable database")
        self.assertEqual(len(nerve.evidence_sessions(ts - 60)[0]), 3)

    def test_invalid_ids_and_cross_agent_collision(self):
        with self.assertRaises(ValueError):
            nerve.state_path("../escape")
        nerve.start_session("shared", str(self.root), "claude")
        with self.assertRaisesRegex(ValueError, "different agent"):
            nerve.start_session("shared", str(self.root), "codex")


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "checkout"
        self.root.mkdir()
        for name in ("bin", "lib", "hooks", "protocols", "skills"):
            shutil.copytree(ROOT / name, self.root / name, symlinks=True)
        shutil.copy2(ROOT / "config.example.json", self.root / "config.json")
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.env = {k: v for k, v in os.environ.items() if k not in ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CLAUDE_CODE_SESSION_ID")}
        self.env["HOME"] = str(self.home)

    def cli(self, *args, ok=True):
        r = subprocess.run([sys.executable, str(self.root / "bin/nerve"), *args], env=self.env,
                           cwd=self.root, capture_output=True, text=True)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        else:
            self.assertNotEqual(r.returncode, 0)
        return r.stdout

    def test_manual_full_workflow(self):
        sid = self.cli("start", "--agent", "chatgpt").strip()
        self.assertIn("chatgpt", self.cli("board"))
        self.cli("brief", "--session", sid, "--mode", "build", "--done", "Tests pass")
        self.assertIn('"pick up manual-flow"', self.cli("park", "--session", sid, "--name", "manual-flow", "--state", "Ready", "--next", "Check it"))
        self.cli("end", "--agent", "chatgpt", "--session", sid)
        self.assertIn("PARKED", self.cli("board"))
        self.cli("start", "--agent", "chatgpt", "--session", sid)
        self.assertIn("Closed", self.cli("debrief", "--session", sid, "--worked", "Manual workflow",
                                         "--promote", "Review manual evidence", "--note", "All committed"))
        self.assertIn("closed** (done)", self.cli("show", sid))
        self.assertIn("All committed", self.cli("show", sid))
        self.cli("end", "--agent", "chatgpt", "--session", sid, "--outcome", "done")
        self.assertIn("closed", self.cli("show", sid))
        self.assertNotIn("NEEDS CLOSING", self.cli("board"))
        self.assertIn("chatgpt", self.cli("stats"))
        self.cli("brief", "--session", sid, "--mode", "explore", "--done", "Other")
        self.assertIn("first brief:    build 1", self.cli("stats"))
        self.assertRegex(self.cli("improve"), r"ai\s+open .*Review manual evidence")

    def test_picking_up_a_named_thread_supersedes_it_unless_abandoned(self):
        def parked_thread(name):
            sid = self.cli("start", "--agent", "manual").strip()
            self.cli("brief", "--session", sid, "--mode", "build", "--done", "First part")
            self.cli("park", "--session", sid, "--state", "Half done", "--next", "Finish it", ok=False)
            self.cli("park", "--session", sid, "--name", "Bad Name", "--state", "Half done", "--next", "Finish it", ok=False)
            self.cli("park", "--session", sid, "--name", name, "--state", "Half done", "--next", "Finish it")
            self.cli("end", "--agent", "manual", "--session", sid)
            return sid

        def pick_up(name):
            sid = self.cli("start", "--agent", "manual").strip()
            self.cli("brief", "--session", sid, "--mode", "build", "--done", "Second part", "--continues", name)
            return sid

        old = parked_thread("api")
        self.assertIn("Finish it", self.cli("show", "api"))
        self.assertIn('"pick up api"', self.cli("board"))
        self.cli("brief", "--session", old, "--mode", "build", "--done", "x", "--continues", "api", ok=False)
        other = self.cli("start", "--agent", "manual").strip()
        self.cli("park", "--session", other, "--name", "api", "--state", "s", "--next", "n", ok=False)
        new = pick_up("api")
        self.cli("park", "--session", new, "--state", "Nearly", "--next", "Ship it")  # name inherited
        self.assertIn("(superseded)", self.cli("show", old))
        self.assertIn("Ship it", self.cli("show", "api"))
        board = self.cli("board")
        self.assertEqual(board.count('"pick up api"'), 1)

        old = parked_thread("ui")
        new = pick_up("ui")
        self.cli("close", "--session", new, "--outcome", "abandoned")
        self.assertIn("status: **parked**", self.cli("show", old))
        self.assertIn("Finish it", self.cli("show", "ui"))

        old = parked_thread("docs")
        new = pick_up(old[:8])
        self.cli("end", "--agent", "manual", "--session", new, "--outcome", "done")
        self.assertIn("(superseded)", self.cli("show", old))
        self.assertNotIn("pick up docs", self.cli("board"))

    def test_parking_a_second_thread_keeps_the_first(self):
        sid = self.cli("start", "--agent", "manual").strip()
        self.cli("brief", "--session", sid, "--mode", "build", "--done", "Two threads")
        self.cli("park", "--session", sid, "--name", "main-work", "--state", "s1", "--next", "Do main")
        self.cli("park", "--session", sid, "--state", "s1b", "--next", "Do main again")  # same thread: update
        self.assertIn("own record", self.cli("park", "--session", sid, "--name", "side-quest",
                                             "--state", "s2", "--next", "Do side"))
        self.assertIn("Do main again", self.cli("show", "main-work"))
        self.assertIn("Do side", self.cli("show", "side-quest"))
        board = self.cli("board")
        self.assertIn('"pick up main-work"', board)
        self.assertIn('"pick up side-quest"', board)

    def state(self, sid):
        return json.loads((self.root / f"ledger/state/{sid}.json").read_text())

    def parked(self, name, *brief):
        sid = self.cli("start", "--agent", "manual").strip()
        self.cli("brief", "--session", sid, "--mode", "build", "--done", "d", *brief)
        self.cli("park", "--session", sid, "--name", name, "--state", "s", "--next", "Do " + name)
        return sid

    def test_parking_another_thread_first_keeps_the_continued_one(self):
        old = self.parked("thread-x")
        sid = self.parked("thread-y", "--continues", "thread-x")  # parks Y before X
        self.assertEqual(self.state(old)["status"], "parked")
        self.assertEqual(self.state(sid)["thread"], "thread-x")
        self.cli("park", "--session", sid, "--state", "s2", "--next", "More x")  # name inherited: X, not Y
        self.assertIn("More x", self.cli("show", "thread-x"))
        self.assertIn("Do thread-y", self.cli("show", "thread-y"))
        self.assertIn("(superseded)", self.cli("show", old))

    def test_second_park_restores_the_first_when_a_prompt_reopened_it(self):
        sid = self.parked("first")
        path = self.root / f"ledger/state/{sid}.json"
        path.write_text(json.dumps({**self.state(sid), "status": "open"}))  # what the prompt hook does
        self.cli("park", "--session", sid, "--name", "second", "--state", "s", "--next", "n")
        self.assertEqual(self.state(sid)["status"], "parked")

    def test_debrief_keeps_a_park_unless_resumed_or_told_otherwise(self):
        sid = self.parked("kept")
        path = self.root / f"ledger/state/{sid}.json"
        path.write_text(json.dumps({**self.state(sid), "status": "open"}))
        self.assertIn("Still parked", self.cli("debrief", "--session", sid, "--worked", "w"))
        self.assertEqual(self.state(sid)["status"], "parked")
        self.cli("debrief", "--session", sid, "--outcome", "done")
        self.assertEqual(self.state(sid)["status"], "closed")

    def test_later_debrief_adds_to_the_first(self):
        sid = self.cli("start", "--agent", "manual").strip()
        self.cli("debrief", "--session", sid, "--worked", "w", "--promote", "one", "--score", "A2=2:e", "--outcome", "abandoned")
        self.cli("debrief", "--session", sid, "--rating", "5", "--user-score", "A2=4")
        st = self.state(sid)
        self.assertEqual((st["debrief"]["worked"], st["debrief"]["rating"], st["debrief"]["promote"]), ("w", "5", ["one"]))
        self.assertEqual(st["debrief"]["scores"]["A2"], {"ai": 2, "evidence": "e", "user": 4})
        self.assertEqual(st["outcome"], "abandoned")
        self.assertEqual(self.cli("improve").count(" one"), 1)

    def test_continuing_a_reopened_park(self):
        old = self.parked("again")
        self.cli("start", "--agent", "manual", "--session", old)  # reopened and live
        new = self.cli("start", "--agent", "manual").strip()
        brief = ("brief", "--session", new, "--mode", "build", "--done", "d", "--continues", "again")
        self.cli(*brief, ok=False)
        path = self.root / f"ledger/state/{old}.json"
        path.write_text(json.dumps({**self.state(old), "status": "unclosed", "ended_at": self.state(old)["updated_at"]}))
        self.assertIn("may be out of date", self.cli(*brief))
        self.cli("close", "--session", new, "--outcome", "done")
        self.assertIn("(superseded)", self.cli("show", old))

    def test_thread_aim_carries_across_parks_and_pickups(self):
        sid = self.cli("start", "--agent", "manual").strip()
        self.cli("brief", "--session", sid, "--mode", "build", "--done", "First chunk")
        out = self.cli("park", "--session", sid, "--name", "kit", "--aim", "Participants get a working agent in an hour",
                       "--state", "s", "--next", "n")
        self.assertIn('Done was "First chunk"', out)  # flags the Done the park carries
        self.cli("end", "--agent", "manual", "--session", sid, "--outcome", "done", ok=False)  # would close the thread
        out = self.cli("park", "--session", sid, "--name", "other", "--state", "s", "--next", "n")  # split: no aim
        self.assertIn("If this is a rename", out)
        self.assertNotIn("working agent", self.cli("show", "other"))
        self.cli("end", "--agent", "manual", "--session", sid)
        new = self.cli("start", "--agent", "manual").strip()
        self.cli("brief", "--session", new, "--mode", "build", "--done", "Second chunk", "--continues", "kit")
        self.cli("park", "--session", new, "--state", "s2", "--next", "n2")
        self.assertIn("**Aim** Participants get a working agent in an hour", self.cli("show", "kit"))

    def test_debrief_scores_against_criteria(self):
        sid = self.cli("start", "--agent", "manual").strip()
        self.cli("brief", "--session", sid, "--mode", "build", "--done", "Scored")
        self.cli("debrief", "--session", sid, "--rating", "3", "--score", "A2=1", ok=False)  # no evidence
        self.cli("debrief", "--session", sid, "--rating", "3", "--score", "Z9=1:x", ok=False)
        self.cli("debrief", "--session", sid, "--rating", "3", "--score", "A2=0:x", ok=False)  # 1-5 only
        self.cli("debrief", "--session", sid, "--rating", "3", "--score", "A2=2:two option lists unasked",
                 "--score", "U4=5:parked the side thread", "--user-score", "A2=4")
        notes = self.cli("show", sid)
        self.assertIn("## Scores (1-5)", notes)
        self.assertIn("**A2 Answered at the size asked** AI 2 · user 4: two option lists unasked", notes)
        self.assertIn("**U4 Kept side quests out** AI 5", notes)
        # A debrief from before the 1-5 scale scored 0/1/2: stats reads its 1 as 3.
        old = self.cli("start", "--agent", "manual").strip()
        path = self.root / f"ledger/state/{old}.json"
        st = json.loads(path.read_text())
        st["debrief"] = {"scores": {"A2": {"ai": 1, "evidence": "old"}}}
        path.write_text(json.dumps(st))
        stats = self.cli("stats")
        self.assertRegex(stats, r"A2 Answered at the size asked\s+3\.5\s+\(n=2, AI/user differ 1\)")

    def test_brief_records_intent_and_raise(self):
        sid = self.cli("start", "--agent", "manual").strip()
        base = ("brief", "--session", sid, "--mode", "build", "--done", "x")
        self.cli(*base, "--raise", "deeper: fuzz it", ok=False)  # no decision
        self.cli(*base, "--raise", "bigger: more", "--raise-decision", "taken", ok=False)
        self.cli(*base, "--raise", "deeper:", "--raise-decision", "taken", ok=False)
        self.cli(*base, "--raise-decision", "taken", ok=False)
        self.assertIn("with intent:    0% of briefed", (self.cli(*base), self.cli("stats"))[1])
        self.cli(*base, "--intent", "why", "--raise", "deeper: fuzz it", "--raise-decision", "taken")
        self.cli(*base, "--intent", "why")  # a re-brief keeps the earlier raise countable
        self.cli("debrief", "--session", sid, "--raise-result", "caught a crash")
        stats = self.cli("stats")
        self.assertIn("with intent:    100% of briefed", stats)
        self.assertIn("raises deeper:  taken 1, parked 0, passed 0", stats)
        notes = self.cli("show", sid)
        self.assertIn("**Raise** deeper: fuzz it", notes)
        self.assertIn("**What the raise found** caught a crash", notes)

    def test_focus_block_and_map_commands(self):
        folder = Path(self.tmp.name) / "work/newclient"
        folder.mkdir(parents=True)
        self.cli("focus", "start", "newclient", ok=False)
        self.cli("map", "Bad Name", "--path", str(folder), ok=False)
        self.cli("map", "newclient", "--path", str(folder / "missing"), ok=False)
        self.assertIn("re-filed 0", self.cli("map", "newclient", "--path", str(folder)))
        self.assertIn(str(folder), json.loads((self.root / "config.json").read_text())["initiatives"]["newclient"][0])
        self.assertIn("no focus block", self.cli("focus"))
        self.cli("focus", "start", "newclient", "--minutes", "121", ok=False)
        self.cli("focus", "start", "newclient", "ai-nerve-center", ok=False)
        self.assertIn("of 30m left", self.cli("focus", "start", "newclient", "--minutes", "30"))
        self.assertIn("focus: newclient · 29m left", self.cli("board"))
        self.assertIn("last: newclient", self.cli("focus", "end"))
        self.assertIn("no focus block", self.cli("board"))
        self.assertIn("no focus block running", self.cli("focus", "end"))

    def test_improve_captures_source_lists_and_decides(self):
        self.cli("improve", "Only text", ok=False)  # the source is required
        sid = self.cli("start", "--agent", "manual").strip()
        out = self.cli("improve", "Make a web panel", "--from", "user", "--session", sid)
        iid = out.split()[1]
        self.assertIn("from user", out)
        self.assertIn("improve: 1 untriaged", self.cli("board"))
        self.assertRegex(self.cli("improve"), rf"{iid}\s+user open .*{sid[:8]}\s+Make a web panel")
        self.cli("improve", "--decide", iid, "shipped", ok=False)
        self.assertIn("promoted: nerve ui", self.cli("improve", "--decide", iid[:4], "promoted", "--note", "nerve ui"))
        self.assertIn("No open improvements", self.cli("improve"))
        self.assertIn("↳ nerve ui", self.cli("improve", "--all"))
        self.assertIn("improve: 0 untriaged", self.cli("board"))

    def test_explicit_session_overrides_env_and_unknown_is_not_created(self):
        sid = self.cli("start", "--agent", "manual").strip()
        self.env["CODEX_THREAD_ID"] = "current-codex"
        self.assertIn(sid, self.cli("whoami", "--session", sid))
        self.assertIn("current-codex", self.cli("whoami"))
        self.cli("close", "--session", "typo", "--outcome", "done", ok=False)
        self.assertFalse((self.root / "ledger/state/typo.json").exists())

    def test_hook_process_fail_open_and_stop_is_not_session_end(self):
        for payload in ("not json", json.dumps({"session_id": "../invalid", "hook_event_name": "SessionStart"})):
            r = subprocess.run([sys.executable, str(self.root / "hooks/nerve.py"), "--agent", "codex"], input=payload, text=True, capture_output=True, env=self.env)
            self.assertEqual(r.returncode, 0)
        for event in ("SessionStart", "UserPromptSubmit", "Stop", "SessionEnd"):
            r = subprocess.run([sys.executable, str(self.root / "hooks/nerve.py"), "--agent", "codex"],
                input=json.dumps({"session_id": "hooked", "cwd": str(self.root), "hook_event_name": event, "prompt": "Hello", "reason": "other"}),
                text=True, capture_output=True, env=self.env)
            self.assertEqual(r.returncode, 0)
            st = json.loads((self.root / "ledger/state/hooked.json").read_text())
            self.assertEqual(st["status"], "closed" if event == "SessionEnd" else "open")  # unbriefed: auto-closed

    def test_install_preserves_config_backs_up_and_is_idempotent(self):
        import tomllib
        cfg = self.home / ".codex/config.toml"
        cfg.parent.mkdir()
        original = 'model = "keep-me"\n[sandbox_workspace_write]\nwritable_roots = [\n  "/existing",\n]\nnetwork_access = false\n'
        cfg.write_text(original)
        settings = self.home / ".claude/settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"command": "keep-this"}]}]}, "other": True}))
        install = [sys.executable, str(self.root / "bin/install")]
        r = subprocess.run([*install, "--dry-run"], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(cfg.read_text(), original)
        r = subprocess.run(install, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        parsed = tomllib.loads(cfg.read_text())
        self.assertEqual(parsed["model"], "keep-me")
        self.assertEqual(parsed["sandbox_workspace_write"]["writable_roots"], ["/existing", str(self.root)])
        self.assertFalse(parsed["sandbox_workspace_write"]["network_access"])
        self.assertIn("keep-this", settings.read_text())
        backups = list((self.home / ".local/state/ai-nerve-center/backups").glob("*/.codex/config.toml"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), original)
        agents = self.home / ".codex/AGENTS.md"
        self.assertFalse(agents.is_symlink())
        self.assertIn((self.root / "protocols/global.md").read_text().strip(), agents.read_text())
        r = subprocess.run(install, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Already installed", r.stdout)
        hooks = json.loads((self.home / ".codex/hooks.json").read_text())["hooks"]
        self.assertEqual(len(hooks["SessionStart"]), 1)
        self.assertNotIn("PostToolUse", hooks)
        claude = json.loads(settings.read_text())["hooks"]
        self.assertEqual([g.get("matcher") for g in claude["PostToolUse"]], ["Edit|Write|MultiEdit|NotebookEdit|Bash"])
        self.assertTrue(hooks["UserPromptSubmit"][0]["hooks"][0]["command"].endswith("--agent codex || true"))


    def test_install_replaces_old_agents_link_and_keeps_own_content(self):
        install = [sys.executable, str(self.root / "bin/install")]
        glob = self.root / "protocols/global.md"
        original = glob.read_text()
        agents = self.home / ".codex/AGENTS.md"
        agents.parent.mkdir()
        agents.symlink_to(self.home / "elsewhere.md")
        r = subprocess.run(install, env=self.env, capture_output=True, text=True)
        self.assertIn("Refusing to replace unrelated content", r.stderr)
        agents.unlink()
        agents.symlink_to(glob)
        r = subprocess.run(install, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(agents.is_symlink())
        self.assertEqual(glob.read_text(), original)
        self.assertTrue(list((self.home / ".local/state/ai-nerve-center/backups").glob("*/.codex/AGENTS.md")))
        agents.write_text("mine\n\n" + agents.read_text())
        r = subprocess.run(install, env=self.env, capture_output=True, text=True)
        self.assertIn("Already installed", r.stdout)
        self.assertTrue(agents.read_text().startswith("mine\n"))


if __name__ == "__main__":
    unittest.main()
