import Base
import ./snapshot-cli.bend as Policy
import ./snapshot-tasks.bend as Tasks
import ./task-cli.bend as TaskCli
import ./task-context.bend as Context
import ./cli/cli.bend as Cli

# Bend 2.0.40 overflows C generation if the parsed action/configuration record
# is captured across this IO bind. Resolve the read-only context first.
def execute_args(args: List<&2, String>) -> IO(Unit):
  do IO<Unit>:
    context : Context.TaskContext <- Context.task_context()
    Tasks.execute_snapshot_task(context, Policy.snapshot_task_request(args))

def act(+t: Cli.Term, args: List<&2, String>) -> IO(U32):
  do IO<U32>:
    execute_args(args)
    return 0

def main() -> IO(Unit):
  TaskCli.run(~List<&2, String>, ~Policy.decode, ~act, Policy.spec())
