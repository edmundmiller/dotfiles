import Base
import ./os.bend as OS
import ./posix.bend as Posix
import ./privilege.bend as Privilege
import ./resources.bend as Resources
import ./system-guards.bend as Guards

type OwnedSudoPane is Data:
  OwnedSudoPane{session: String, block: String}

def scoped_process(argv: List<&2, String>, path: String, config: String, capture: Bool) -> IO(OS.ProcessResult):
  OS.run_with_environment(OS.linear_arguments("/usr/bin/env" <> ("PATH=" ++ path) <> argv), capture, "NIX_CONFIG", config)

def succeeded(result: OS.ProcessResult) -> Bool:
  match result:
    case OS.ProcessResult{0, out, error}:
      True{}
    case result:
      False{}

def prompt_probe(sudo: String, path: String, available: Bool) -> IO(Bool):
  match available:
    case False{}:
      IO.pure(Bool, False{})
    case True{}:
      do IO<Bool>:
        result : OS.ProcessResult <- OS.run(["/usr/bin/env", "PATH=" ++ path, sudo, "-n", "true"], True{})
        return Bool.not(succeeded(result))

def needs_prompt(eligible: Bool, sudo: String, path: String) -> IO(Bool):
  match eligible:
    case False{}:
      IO.pure(Bool, False{})
    case True{}:
      do IO<Bool>:
        available : Bool <- Posix.command_exists("rex")
        prompt_probe(sudo, path, available)

def anchor_arguments(block: String) -> List<&2, String>:
  match block:
    case SNil{}:
      []
    case block:
      ["-b", block]

def print_capture(result: OS.ProcessResult) -> IO(Unit):
  match result:
    case OS.ProcessResult{0, out, error}:
      IO.write(out)
    case OS.ProcessResult{status, out, error}:
      IO.print_err("hey: sudo pane output could not be captured: " ++ error)

def require_absent_result(pane: OwnedSudoPane, is_absent: Bool) -> IO(Unit):
  match pane is_absent:
    case OwnedSudoPane{session, block} True{}:
      IO.pure(Unit, Unit{})
    case OwnedSudoPane{session, block} False{}:
      IO.die(Unit, 1, "hey: owned sudo pane did not close: " ++ block)

def require_absent(pane: OwnedSudoPane, absent: String) -> IO(Unit):
  require_absent_result(pane, String.eq(absent, "true"))

def verify_absent(pane: OwnedSudoPane) -> IO(Unit):
  match pane:
    case OwnedSudoPane{+session, +block}:
      do IO<Unit>:
        inventory : String <- OS.output(["rex", "block", "ls", "-s", session, "--json"])
        absent : String <- Guards.json_field(inventory, ".blocks | select(type == \"array\") | all(.block_id != " ++ String.quote(block) ++ ") | tostring")
        require_absent(OwnedSudoPane{session, block}, absent)

def handle_owned_pane(+pane: OwnedSudoPane, status: U32, error: String) -> IO(Unit):
  match pane:
    case OwnedSudoPane{+session, +block}:
      do IO<Unit>:
        cleanup : U32 <- Resources.defer_command(["rex", "block", "close", "-s", session, block])
        captured : OS.ProcessResult <- OS.run(["rex", "capture", "-s", session, "-b", block, "--trim"], True{})
        print_capture(captured)
        closed : OS.ProcessResult <- OS.run(["rex", "block", "close", "-s", session, block], True{})
        verify_absent(OwnedSudoPane{session, block})
        Resources.cancel_cleanup(cleanup)
        OS.check(OS.ProcessResult{status, "", error})

def handle_rex_result(session: String, result: OS.ProcessResult) -> IO(Unit):
  match result:
    case OS.ProcessResult{status, out, error}:
      do IO<Unit>:
        block : String <- Guards.json_field(out, ".block_ids[0] | select(type == \"string\" and length > 0)")
        handle_owned_pane(OwnedSudoPane{session, block}, status, error)

def run_prompted(sudo: String, args: List<&2, String>, +path: String, +session: String, anchor: String) -> IO(Unit):
  do IO<Unit>:
    IO.print_err("hey: sudo needs a password; enter it in the Rex pane that opens beside this one.")
    prefix : List<&2, String> = List.append(&2, String, ["rex", "split", "-s", session], anchor_arguments(anchor))
    command : List<&2, String> = List.append(&2, String, prefix, List.append(&2, String, ["--wait", "--keep-open", "--json", "--label", "hey: sudo", "--shell", "none", "--", "/usr/bin/env", "PATH=" ++ path, sudo], args))
    Resources.report_status("blocked", "auth", "sudo password needed in the hey: sudo pane")
    result : OS.ProcessResult <- OS.run_with_environment(OS.linear_arguments(command), True{}, "PATH", path)
    Resources.report_status("working", "", "")
    handle_rex_result(session, result)

def run_selected(prompt: Bool, sudo: String, args: List<&2, String>, path: String, config: String, session: String, anchor: String) -> IO(Unit):
  match prompt:
    case True{}:
      run_prompted(sudo, args, path, session, anchor)
    case False{}:
      do IO<Unit>:
        result : OS.ProcessResult <- scoped_process(sudo <> args, path, config, False{})
        OS.check(result)

def keep_sudo_alive(sudo: String, path: String) -> IO(Unit):
  do IO<Unit>:
    pid : U32 <- Posix.process_id()
    # Refreshes the ticket every 50s (sudo's default lifetime is 5 min) until hey exits.
    result : OS.ProcessResult <- OS.run(["/usr/bin/env", "PATH=" ++ path, "/bin/sh", "-c", "(while kill -0 \"$1\" 2>/dev/null && \"$2\" -n -v 2>/dev/null; do sleep 50; done) </dev/null >/dev/null 2>&1 &", "hey-sudo-keepalive", U32.show(pid), sudo], True{})
    OS.check(result)

def primed_result(sudo: String, path: String, result: OS.ProcessResult) -> IO(Unit):
  match result:
    case OS.ProcessResult{0, out, error}:
      keep_sudo_alive(sudo, path)
    case result:
      IO.print_err("hey: sudo is not cached; the rebuild will ask again")

# Asks for the password with `sudo -v` while reporting blocked on auth, so the
# terminal can show that hey waits on the user.
def prime_password(+sudo: String, +path: String, notice: String, reason: String) -> IO(Unit):
  do IO<Unit>:
    IO.print_err(notice)
    Resources.report_status("blocked", "auth", reason)
    result : OS.ProcessResult <- OS.run(["/usr/bin/env", "PATH=" ++ path, sudo, "-v"], False{})
    Resources.report_status("working", "", "")
    primed_result(sudo, path, result)

def prime_uncached(+sudo: String, +path: String, cached: Bool) -> IO(Unit):
  match cached:
    case True{}:
      keep_sudo_alive(sudo, path)
    case False{}:
      prime_password(sudo, path, "hey: enter your sudo password now; hey keeps it cached and continues once the lock frees", "sudo password needed while waiting for the evaluation lock")

def prime_inline_uncached(+sudo: String, +path: String, cached: Bool) -> IO(Unit):
  match cached:
    case True{}:
      IO.pure(Unit, Unit{})
    case False{}:
      prime_password(sudo, path, "hey: sudo needs your password", "sudo password needed in this terminal")

# A terminal caller types sudo's password inline. Prime it first so the wait
# reports blocked on auth; a cached ticket runs the command unchanged.
def prime_inline(+sudo: String, +path: String, terminal: Bool) -> IO(Unit):
  match terminal:
    case False{}:
      IO.pure(Unit, Unit{})
    case True{}:
      do IO<Unit>:
        probe : OS.ProcessResult <- OS.run(["/usr/bin/env", "PATH=" ++ path, sudo, "-n", "true"], True{})
        prime_inline_uncached(sudo, path, succeeded(probe))

def run_sudo_command(+sudo: String, args: List<&2, String>, +config: String) -> IO(Unit):
  do IO<Unit>:
    current : String <- OS.env("PATH")
    +path : String <- Privilege.privileged_path(["/run/wrappers/bin", "/run/current-system/sw/bin", "/nix/var/nix/profiles/default/bin"], current)
    enabled : String <- OS.env("HEY_REX")
    +session : String <- OS.env("REX_SESSION")
    anchor : String <- OS.env("REX_BLOCK")
    +terminal : Bool <- Posix.stdin_terminal()
    +allowed : Bool = Bool.not(String.eq(enabled, "0"))
    eligible : Bool = Bool.and(allowed, Bool.and(Bool.not(String.is_empty(session)), Bool.not(terminal)))
    prompt : Bool <- needs_prompt(eligible, sudo, path)
    prime_inline(sudo, path, Bool.and(allowed, terminal))
    run_selected(prompt, sudo, args, path, config, session, anchor)

def prime_terminal(+sudo: String, terminal: Bool) -> IO(Unit):
  match terminal:
    case False{}:
      IO.pure(Unit, Unit{})
    case True{}:
      do IO<Unit>:
        current : String <- OS.env("PATH")
        +path : String <- Privilege.privileged_path(["/run/wrappers/bin", "/run/current-system/sw/bin", "/nix/var/nix/profiles/default/bin"], current)
        probe : OS.ProcessResult <- OS.run(["/usr/bin/env", "PATH=" ++ path, sudo, "-n", "true"], True{})
        prime_uncached(sudo, path, succeeded(probe))

# Asks for the sudo password while another task holds the evaluation lock, so
# the privileged step after the lock runs unattended. Only a terminal caller can
# share sudo's tty ticket; agents keep the Rex sudo pane. "" means unprivileged.
def prime_while_waiting(sudo: String) -> IO(Unit):
  match sudo:
    case SNil{}:
      IO.pure(Unit, Unit{})
    case +sudo:
      do IO<Unit>:
        terminal : Bool <- Posix.stdin_terminal()
        prime_terminal(sudo, terminal)
