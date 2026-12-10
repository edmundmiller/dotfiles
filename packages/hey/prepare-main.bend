import Base
import ./prepare-tasks.bend as Tasks
import ./sup-tasks.bend as Sup
import ./task-cli.bend as TaskCli
import ./cli/cli.bend as Cli

type PrepareRun is Data:
  Prepare{task: Tasks.PrepareTask}
  CheckUpstream{request: Sup.SupRequest}

def spec() -> Cli.Cmd:
  TaskCli.tasks([Tasks.prepare_task(), Sup.sup_task()])

def decode_agents_prepare(+m: Cli.Matches) -> Cli.Dec(PrepareRun):
  do Cli.Dec<PrepareRun>:
    task : Tasks.PrepareTask <- Tasks.decode_prepare(m)
    return Prepare{task}

def decode_sup(+m: Cli.Matches) -> Cli.Dec(PrepareRun):
  do Cli.Dec<PrepareRun>:
    request : Sup.SupRequest <- Sup.decode_sup(m)
    return CheckUpstream{request}

def decode(+m: Cli.Matches) -> Cli.Dec(PrepareRun):
  Cli.route(PrepareRun, m, [
    ("agents:prepare", decode_agents_prepare),
    ("sup", decode_sup)])

def execute(run: PrepareRun) -> IO(Unit):
  match run:
    case Prepare{task}:
      Tasks.execute_prepare_task(task)
    case CheckUpstream{request}:
      Sup.execute_sup_task(request)

def act(+t: Cli.Term, run: PrepareRun) -> IO(U32):
  do IO<U32>:
    execute(run)
    return 0

def main() -> IO(Unit):
  TaskCli.run(~PrepareRun, ~decode, ~act, spec())
