import Base
import ./prepare-tasks.bend as Tasks
import ./sup-tasks.bend as Sup
import ./resources.bend as Resources
import ./os.bend as OS
import ./task-cli.bend as Cli

def run_selected_task(name: String, args: List<&2, String>) -> IO(Unit):
  match name:
    case "sup":
      Sup.execute_sup_task(Sup.parse_sup_request(args))
    case name:
      Tasks.execute_prepare_task(Tasks.task_request(name, args))

def dispatch_help(+name: String, args: List<&2, String>, help: Bool) -> IO(Unit):
  match help:
    case True{}:
      IO.print("Usage: hey " ++ name ++ "\n\nParameters:\n" ++ Cli.task_parameters(name))
    case False{}:
      run_selected_task(name, args)

def dispatch_task(args: List<String>) -> IO(Unit):
  match args:
    case program <> name <> rest:
      +shared = Cli.share_arguments(rest)
      dispatch_help(name, shared, Cli.wants_help(shared))
    case args:
      IO.die(Unit, 2, "hey: task runner requires a canonical task name")

def main() -> IO(Unit):
  do IO<Unit>:
    OS.validate_task_arguments()
    args : List<String> <- IO.args()
    dispatch_task(args)
    Resources.finish_task(0)
