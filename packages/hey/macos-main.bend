import Base
import ./macos-tasks.bend as Tasks
import ./task-cli.bend as TaskCli
import ./cli/cli.bend as Cli

def act(+t: Cli.Term, task: Tasks.XcodeTask) -> IO(U32):
  do IO<U32>:
    Tasks.execute_macos_task(task)
    return 0

def main() -> IO(Unit):
  TaskCli.run(~Tasks.XcodeTask, ~Tasks.decode, ~act, Tasks.spec())
