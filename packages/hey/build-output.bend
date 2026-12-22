import Base
import ./os.bend as OS
import ./posix.bend as Posix
import ./system-policy.bend as Policy
import ./task-text.bend as Text

# ROM is presentation only: JSON stdout and the build exit status stay authoritative.
def monitored_build_arguments(args: List<&2, String>, monitor: Bool) -> IO(List<String>):
  match monitor:
    case True{}:
      do IO<List<String>>:
        program : String <- OS.build_monitor_program()
        return program <> "--platform" <> "nix" <> "build" <> "--" <> OS.linear_arguments(args)
    case False{}:
      IO.pure(List<String>, "nix" <> "build" <> "--log-format" <> "raw" <> OS.linear_arguments(args))

def choose_build_monitor(index: U32, terminal: Bool, agent: Bool) -> IO(Bool):
  match index:
    case 0:  # unset
      IO.pure(Bool, Bool.and(terminal, Bool.not(agent)))
    case 1:  # auto
      IO.pure(Bool, Bool.and(terminal, Bool.not(agent)))
    case 2:  # plain
      IO.pure(Bool, False{})
    case 3:  # rom
      IO.pure(Bool, True{})
    case index:
      IO.die(Bool, 2, "hey: HEY_BUILD_OUTPUT must be auto, plain or rom")

# Agent and redirected builds use plain Nix logs, without terminal redraws.
def build_output_arguments(args: List<&2, String>) -> IO(List<String>):
  do IO<List<String>>:
    mode : String <- OS.env("HEY_BUILD_OUTPUT")
    agent : String <- OS.env("AGENT")
    pi : String <- OS.env("PI_CODING_AGENT")
    claude : String <- OS.env("CLAUDECODE")
    terminal : Bool <- Posix.stderr_terminal()
    index : U32 = Text.task_text_find(mode, ["", "auto", "plain", "rom"], 0)
    monitor : Bool <- choose_build_monitor(index, terminal, Policy.agent_mode(agent, pi, claude))
    monitored_build_arguments(args, monitor)

# Keep logs live on stderr while hey captures Nix's machine-readable build result.
def run_build_output(args: List<&2, String>, config: String) -> IO(OS.ProcessResult):
  do IO<OS.ProcessResult>:
    argv : List<String> <- build_output_arguments(args)
    OS.run_stdout_with_environment(argv, True{}, "NIX_CONFIG", config)
