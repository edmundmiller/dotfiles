import Base
import ./nuc-cli.bend as Policy
import ./nuc-tasks.bend as Tasks
import ./task-cli.bend as TaskCli
import ./cli/cli.bend as Cli

def act(+t: Cli.Term, task: Policy.NucTask) -> IO(U32):
  do IO<U32>:
    Tasks.execute_nuc_task(task)
    return 0

def main() -> IO(Unit):
  TaskCli.run(~Policy.NucTask, ~Policy.decode, ~act, Policy.spec())
