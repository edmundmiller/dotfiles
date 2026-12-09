import Base
import ./cli/cli.bend as Cli
import ./cli/run.bend as Run
import ./os.bend as OS
import ./resources.bend as Resources

# Task runners declare their arguments with bend-cli (hub cli@0.1.0.0,
# 0x846aad52831f8111f93a9c322d7de83c), vendored in cli/ because Nix builds
# cannot fetch hub imports.

def share_arguments(args: List<String>) -> List<&2, String>:
  match args:
    case Nil{}:
      Nil{}
    case head <> rest:
      head <> share_arguments(rest)

def wants_help(args: List<&2, String>) -> Bool:
  match args:
    case "--help" <> rest:
      True{}
    case "-h" <> rest:
      True{}
    case arg <> rest:
      wants_help(rest)
    case Nil{}:
      False{}

# These tasks hand their arguments to another program, so options such as
# --show-trace are operands; a help flag anywhere still shows hey's help.
def passes_through(name: String) -> Bool:
  match name:
    case "rebuild": True{}
    case "test": True{}
    case "agent:adopt": True{}
    case "agent:checkpoint": True{}
    case "agent:complete": True{}
    case "agent:start": True{}
    case "agent:sweep": True{}
    case "qa-changed": True{}
    case "reclaim-mac-development": True{}
    case "ztest": True{}
    case "zbench": True{}
    case "zbench:check": True{}
    case "zbench:compare": True{}
    case "zbench:save": True{}
    case name: False{}

def raw_argv(+name: String, args: List<&2, String>, help: Bool) -> List<&2, String>:
  match help:
    case True{}:
      [name, "--help"]
    case False{}:
      name <> "--" <> args

def task_argv(raw: Bool, +name: String, +args: List<&2, String>) -> List<&2, String>:
  match raw:
    case True{}:
      raw_argv(name, args, wants_help(args))
    case False{}:
      name <> args

# argv without the program: the canonical task name, then its arguments.
def request_argv(args: List<String>) -> List<&2, String>:
  match args:
    case program <> +name <> rest:
      task_argv(passes_through(name), name, share_arguments(rest))
    case args:
      Nil{}

def task(name: String, about: String, items: List<&2, Cli.Item>) -> Cli.Item:
  Cli.sub(name, about, items)

def plain(name: String, about: String) -> Cli.Item:
  Cli.sub(name, about, [])

def forwarded(name: String, about: String, help: String) -> Cli.Item:
  Cli.sub(name, about, [Cli.arg("[ARGS]...", help, [])])

def tasks(items: List<&2, Cli.Item>) -> Cli.Cmd:
  Cli.cmd("hey", "Run a native hey task", items)

# Large string-pattern dispatches duplicate fallback trees in Bend 2.0.40.
# Resolve names through a table before matching the task's constructor tag.
type TaskEntry<-A: Data> is Data:
  TaskEntry{name: String, task: A}

def lookup_task(-A: Data, entries: List<&2, TaskEntry<A>>, +name: String, fallback: A) -> A:
  match entries:
    case Nil{}: fallback
    case TaskEntry{key, task} <> rest:
      Bool.pick(A, String.eq(key, name), task, lookup_task(A, rest, name, fallback))

# Run.main with hey's argument validation, task-name argv and cleanup.
def run(~A: Type, ~decode: @+m: Cli.Matches -> Cli.Dec(A),
    ~act: @+t: Cli.Term -> A -> IO(U32), +c: Cli.Cmd) -> IO(Unit):
  do IO<Unit>:
    OS.validate_task_arguments()
    args : List<String> <- IO.args()
    h : Cli.Host <- Run.host(c)
    Run.stepped(~A, ~act, Cli.eval(~A, ~decode, c, h, request_argv(args)))
    Resources.finish_task(0)
