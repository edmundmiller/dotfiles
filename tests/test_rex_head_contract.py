"""Run real Lua entrypoints with a deterministic Rex API fixture, not a native app."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
LUA = shutil.which("lua5.1") or shutil.which("lua")
HAS_JSON = LUA and subprocess.run(
    [LUA, "-e", 'require("cjson")'], capture_output=True
).returncode == 0

FIXTURE = r'''
local json = require("cjson")
local function read(path)
  local f = assert(io.open(path)); local text = f:read("*a"); f:close(); return text
end
local function write(path, text)
  local f = assert(io.open(path, "w")); f:write(text); f:close()
end
local input = json.decode(read(arg[1]))
local root, action, queued = input.root, nil, {}
local function quote(s) return "'" .. s:gsub("'", "'\"'\"'") .. "'" end
rex = {
  args = input.args, session_id = input.session_id, block_id = input.block_id,
  json = { encode = function(value) return json.encode(value) end, decode = json.decode },
  action = function(value)
    if not input.action or value.name == input.action then action = value end
  end,
  stop = os.exit,
  call = function(method)
    if method == "server.version" then return { api_revision = input.api_revision or 17 } end
    if input.status_script then
      if method == "session.attach" then return {} end
      if method == "session.list_blocks" then return { blocks = input.live_blocks } end
      if method == "com.superlogical.terminal.process" then return { child = { pid = 123 } } end
    end
    error("unexpected RPC: " .. method)
  end,
  client = { queue = function(name, args)
    assert(name == "session.select", name)
    queued[#queued + 1] = args
  end },
  session = { list_blocks = function(target)
    assert(target.session_id == input.session_id)
    if input.missing_block then return { blocks = {} } end
    return { blocks = {
      { block_id = "other-worker", placement = "placed", window_id = "other-window" },
      { block_id = "exact-worker", placement = input.detached_block and "detached" or "placed",
        window_id = "exact-window" },
    } }
  end, focus_block = function(target)
    if input.missing_block then return nil, "not_found" end
    write(root .. "/focused.json", json.encode(target)); return { revision = 4 }
  end, new_window = function(window)
    write(root .. "/window.json", json.encode(window)); return window
  end },
  layout = { block = function(value) return value end },
  ui = { pick = function(prompt)
    write(root .. "/prompt.json", json.encode(prompt))
    if input.changed_block then
      local path = root .. "/tasks/second/task.json"
      local task = json.decode(read(path)); task.block_id = "replacement"
      write(path, json.encode(task))
    end
    if input.changed_session then
      local path = root .. "/space.json"
      local state = json.decode(read(path)); state.session_id = "replacement"
      write(path, json.encode(state))
    end
    if input.reason then return nil, input.reason, input.detail end
    return input.selected or "second"
  end },
}
rex.exec = setmetatable({}, { __call = function(_, argv)
  if argv[1] == "lockf" then
    return { ok = true, stdout = read(argv[#argv]), stderr = "" }
  elseif argv[1] == "mkdir" then
    local words = {}; for _, word in ipairs(argv) do words[#words+1] = quote(word) end
    local code = os.execute(table.concat(words, " ") .. " 2>/dev/null")
    return { ok = code == 0, stdout = "", stderr = "claim exists" }
  elseif argv[1] == "find" then
    if input.status_script and argv[2] == root .. "/tasks" then
      local paths = {}
      for _, task in ipairs(input.snapshot.tasks) do
        paths[#paths + 1] = root .. "/tasks/" .. task.name .. "/task.json"
      end
      return { ok = true, stdout = table.concat(paths, "\0") .. "\0" }
    end
    return { ok = true, stdout = table.concat(input.roots, "/space.json\0") .. "/space.json\0" }
  elseif argv[1] == "fixture-rex" then
    assert(argv[2] == "-S" and argv[3] == "unix://fixture")
    local request = json.decode(argv[#argv])
    assert(request.command == "status" and request.space == root)
    if input.status_script then
      local output = {}
      local previous_args, previous_write, previous_flush = rex.args, io.write, io.flush
      rex.args = request
      io.write = function(text) output[#output + 1] = text end
      io.flush = function() end
      dofile(input.status_script)
      rex.args, io.write, io.flush = previous_args, previous_write, previous_flush
      return { ok = true, stdout = table.concat(output), stderr = "" }
    end
    return { ok = true, stdout = json.encode(input.snapshot) }
  elseif argv[1] == "rex" then
    return nil, "rex: executable file not found in PATH"
  end
  error("unexpected command: " .. table.concat(argv, " "))
end })
rex.exec.start = function(argv, options)
  local session
  for i, word in ipairs(argv) do if word == "--session" then session = argv[i+1] end end
  write(root .. "/launched", "deterministic Pi stand-in")
  write(session, "saved conversation\n")
  options.stdout("worker-started\n")
  return { wait = function()
    if input.hold then
      while not io.open(root .. "/release") do os.execute("sleep 0.05") end
    end
    return { code = 0 }
  end }
end
if input.mode == "worker" then dofile(input.script)
elseif input.mode == "durable" then
  dofile(input.script)(input.runner)
  action.run()
else
  dofile(input.script)({ rex = "fixture-rex", script = "fixture-space.lua" })
  assert(action.name == "head_inspect_worker")
  write(root .. "/visible.json", json.encode({ session_id = input.session_id, block_id = "competing-visible-block" }))
  local ctx = { session_id = input.session_id, block_id = "competing-focused-block" }
  if not input.no_client_context then ctx.client_id = "originating-client" end
  action.run(ctx, input.args or {})
  for _, target in ipairs(queued) do
    assert(ctx.client_id == "originating-client")
    assert(target.session_id == input.session_id and target.window_id == "exact-window")
    write(root .. "/visible.json", json.encode({ session_id = target.session_id, block_id = "exact-worker" }))
  end
end
'''


@unittest.skipUnless(HAS_JSON, "requires Lua 5.1 and lua-cjson")
class RexHeadContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rex head contract ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.space = self.root / "saved space"
        self.space.mkdir()
        self.state = {"name": "head", "session_id": "exact-session", "endpoint": "unix://fixture",
                      "cwd": str(self.root), "pi": "fixture-pi"}
        self.tasks = [
            {"name": "first", "status": "done", "block_id": "other-worker", "attempt": "attempt-one"},
            {"name": "second", "status": "running", "block_id": "exact-worker", "attempt": "attempt-two"},
        ]
        self.save(self.space / "space.json", self.state)
        for task in self.tasks:
            directory = self.space / "tasks" / task["name"]
            directory.mkdir(parents=True)
            self.save(directory / "task.json", task)
            (directory / "prompt.txt").write_text("read-only fixture task")
        self.runner = self.root / "fixture.lua"
        self.runner.write_text(FIXTURE)

    def save(self, path, value):
        path.write_text(json.dumps(value))

    def start(self, mode="picker", **changes):
        values = {"mode": mode, "root": str(self.space), "session_id": "exact-session",
                  "block_id": "exact-worker", "roots": [str(self.space)],
                  "snapshot": self.state | {"tasks": self.tasks},
                  "script": str(ROOT / "config/rex" / ("space.lua" if mode == "worker" else "head.lua"))}
        if mode == "worker":
            values["args"] = {"command": "_worker", "space": str(self.space),
                              "task": "second", "attempt": "attempt-two"}
        values.update(changes)
        path = self.root / f"input-{time.monotonic_ns()}.json"
        self.save(path, values)
        process = subprocess.Popen([LUA, str(self.runner), str(path)],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, process)
        return process

    def stop(self, process):
        if process.poll() is None:
            process.terminate()
        process.communicate(timeout=5)

    def run_case(self, mode="picker", error=None, **changes):
        process = self.start(mode, **changes)
        stdout, stderr = process.communicate(timeout=5)
        if error:
            self.assertNotEqual(process.returncode, 0, stdout)
            self.assertIn(error, stderr)
        else:
            self.assertEqual(process.returncode, 0, stderr)
        return stdout

    def evidence(self):
        return {str(path.relative_to(self.space)): path.read_bytes()
                for path in self.space.rglob("*") if path.is_file()}

    def test_picker_lists_state_and_targets_recorded_worker_despite_changed_focus(self):
        self.run_case()
        prompt = json.loads((self.space / "prompt.json").read_text())
        self.assertEqual([(row["id"], row["detail"]) for row in prompt["items"]],
                         [("first", "done"), ("second", "running")])
        self.assertEqual(json.loads((self.space / "focused.json").read_text()),
                         {"session_id": "exact-session", "block_id": "exact-worker"})
        self.assertEqual(json.loads((self.space / "visible.json").read_text()),
                         {"session_id": "exact-session", "block_id": "exact-worker"})
        self.assertFalse((self.space / "launched").exists())

    def test_picker_reads_real_worker_status_without_rex_on_path(self):
        first = self.space / "tasks/first/result.json"
        self.save(first, {"status": "done", "exit_code": 0})
        closed = {"name": "third", "status": "running", "block_id": "closed-worker",
                  "attempt": "attempt-three"}
        (self.space / "tasks/third").mkdir()
        self.save(self.space / "tasks/third/task.json", closed)
        self.run_case(status_script=str(ROOT / "config/rex/space.lua"),
                      live_blocks=[{"block_id": "exact-worker"}],
                      snapshot=self.state | {"tasks": self.tasks + [closed]})
        prompt = json.loads((self.space / "prompt.json").read_text())
        self.assertEqual([(row["id"], row["detail"]) for row in prompt["items"]],
                         [("first", "done"), ("second", "running"), ("third", "interrupted")])
        self.assertEqual(json.loads((self.space / "focused.json").read_text()),
                         {"session_id": "exact-session", "block_id": "exact-worker"})
        self.assertFalse((self.space / "launched").exists())

    def test_durable_previews_keep_plan_stderr_and_exit_status_readable(self):
        runner = self.root / "preview runner 'quoted'"
        runner.write_text(
            "#!/bin/sh\n"
            "test \"$2\" = palette=true && test \"$3\" = dry_run=true || exit 91\n"
            "printf 'Recovery plan for %s\\n' \"$1\"\n"
            "if [ \"$1\" = mode=repair ]; then echo 'snapshot is locked' >&2; exit 7; fi\n"
        )
        runner.chmod(0o755)
        for action, mode, code in (("durable_preview", "reopen", 0),
                                   ("durable_repair_preview", "repair", 7)):
            with self.subTest(action=action):
                self.run_case("durable", action=action, runner=str(runner),
                              script=str(ROOT / "config/rex/durable.lua"))
                window = json.loads((self.space / "window.json").read_text())
                options = window["layout"]["options"]
                result = subprocess.run(options["command"], capture_output=True, text=True)
                self.assertFalse(options["exit"]["on_completion"])
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(f"Recovery plan for mode={mode}", result.stdout)
                self.assertIn(f"Durable preview exited with status {code}", result.stdout)
                if code:
                    self.assertIn("snapshot is locked", result.stderr)

    def test_picker_cancel_and_prompt_failures_do_not_focus_or_write_task_state(self):
        before = self.evidence()
        for reason in ("cancelled", "timeout", "no_client", "unsupported", "busy", "failed"):
            with self.subTest(reason=reason):
                self.run_case(reason=reason, error=None if reason == "cancelled" else reason)
                self.assertFalse((self.space / "focused.json").exists())
                self.assertEqual(json.loads((self.space / "visible.json").read_text())["block_id"],
                                 "competing-visible-block")
                self.assertEqual({key: value for key, value in self.evidence().items()
                                  if key not in ("prompt.json", "visible.json")}, before)

    def test_picker_refuses_stale_block_and_session_without_fallback(self):
        for change in ({"missing_block": True}, {"detached_block": True},
                       {"changed_block": True}, {"changed_session": True}):
            with self.subTest(change=change):
                self.save(self.space / "space.json", self.state)
                self.save(self.space / "tasks/second/task.json", self.tasks[1])
                self.run_case(error="unavailable" if "missing_block" in change or "detached_block" in change
                              else "identity changed", **change)
                self.assertFalse((self.space / "focused.json").exists())
                self.assertEqual(json.loads((self.space / "visible.json").read_text())["block_id"],
                                 "competing-visible-block")

    def test_picker_requires_resolved_client_context_without_changing_focus(self):
        self.run_case(no_client_context=True, error="client")
        self.assertFalse((self.space / "prompt.json").exists())
        self.assertFalse((self.space / "focused.json").exists())

    def test_picker_refuses_old_api_ambiguous_or_wrong_session(self):
        self.run_case(api_revision=16, error="revision 17")
        self.run_case(session_id="unrelated", error="no saved head")
        self.run_case(roots=[str(self.space), str(self.space)], error="multiple spaces")
        self.assertFalse((self.space / "prompt.json").exists())

    def test_worker_rejects_wrong_identity_and_existing_evidence_without_writes(self):
        before = self.evidence()
        for changes in ({"session_id": "other"}, {"block_id": "other"},
                        {"args": {"command": "_worker", "space": str(self.space),
                                  "task": "second", "attempt": "wrong"}}):
            self.run_case("worker", error="identity does not match", **changes)
            self.assertEqual(self.evidence(), before)
        directory = self.space / "tasks/second"
        for name in ("result.json", "output.txt", "session.jsonl"):
            path = directory / name
            path.write_bytes(b"existing evidence\x00\n")
            before = self.evidence()
            self.run_case("worker", error="refusing replay")
            self.assertEqual(self.evidence(), before)
            path.unlink()
        self.assertFalse((self.space / "launched").exists())

    def test_worker_runs_once_and_completed_attempt_cannot_truncate_evidence(self):
        self.run_case("worker")
        result = json.loads((self.space / "tasks/second/result.json").read_text())
        self.assertEqual(result, {"status": "done", "exit_code": 0})
        before = self.evidence()
        self.run_case("worker", error="refusing replay")
        self.assertEqual(self.evidence(), before)

    def test_worker_crash_claim_and_competing_launch_are_single_use(self):
        # Crash before Pi/output still cannot turn a saved launcher into a retry.
        claim = self.space / "tasks/second/started"
        claim.mkdir()
        before = self.evidence()
        self.run_case("worker", error="refusing replay")
        self.assertEqual(self.evidence(), before)
        claim.rmdir()  # Reset only this disposable fixture, never real state.
        first = self.start("worker", hold=True)
        deadline = time.monotonic() + 5
        while not (self.space / "launched").exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue((self.space / "launched").exists())
        self.run_case("worker", error="refusing replay")
        first.kill()
        first.communicate(timeout=5)
        before = self.evidence()
        self.run_case("worker", error="refusing replay")
        self.assertEqual(self.evidence(), before)


if __name__ == "__main__":
    unittest.main()
