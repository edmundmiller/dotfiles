import Base
import ./desktop-tasks.bend as Tasks
import ./task-cli.bend as TaskCli
import ./cli/cli.bend as Cli

def act(+t: Cli.Term, task: Tasks.DesktopTask) -> IO(U32):
  do IO<U32>:
    Tasks.execute_desktop_task(task)
    return 0

def main() -> IO(Unit):
  TaskCli.run(~Tasks.DesktopTask, ~Tasks.decode, ~act, Tasks.spec())
