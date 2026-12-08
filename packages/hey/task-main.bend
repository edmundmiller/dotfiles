import Base
import ./simple-tasks.bend as Tasks
import ./task-cli.bend as TaskCli
import ./cli/cli.bend as Cli

def act(+t: Cli.Term, request: Tasks.TaskRequest) -> IO(U32):
  do IO<U32>:
    Tasks.execute_request(request)
    return 0

def main() -> IO(Unit):
  TaskCli.run(~Tasks.TaskRequest, ~Tasks.decode, ~act, Tasks.spec())
