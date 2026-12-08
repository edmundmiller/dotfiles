import Base
import ./nuc-policy.bend as Policy
import ./task-cli.bend as TaskCli
import ./cli/cli.bend as Cli

type SnapshotRequest is Data:
  PrepareSnapshot{action: Policy.NucAction, configuration: Policy.NucConfiguration}
  InvalidSnapshotArguments{}

def snapshot_request(action: Maybe<&2, Policy.NucAction>, configuration: Maybe<&2, Policy.NucConfiguration>) -> SnapshotRequest:
  match action configuration:
    case Some{operation} Some{target}:
      PrepareSnapshot{operation, target}
    case action configuration:
      InvalidSnapshotArguments{}

def snapshot_task_request(args: List<&2, String>) -> SnapshotRequest:
  match args:
    case Nil{}:
      PrepareSnapshot{Policy.Activate{Policy.DryActivate{}}, Policy.NucConfiguration{"nuc"}}
    case mode <> Nil{}:
      snapshot_request(Policy.parse_action(mode), Some{Policy.NucConfiguration{"nuc"}})
    case mode <> configuration <> Nil{}:
      snapshot_request(Policy.parse_action(mode), Policy.parse_configuration(configuration))
    case args:
      InvalidSnapshotArguments{}

def spec() -> Cli.Cmd:
  TaskCli.tasks([
    TaskCli.task("nuc:worktree", "Deploy an isolated NUC snapshot; defaults to dry-activate", [
      Cli.arg("[MODE]", "dry-activate (default), test, switch, build, vm or validate", []),
      Cli.arg("[CONFIGURATION]", "NUC configuration, default nuc", [])])])

def present(found: Maybe<&2, String>, rest: List<&2, String>) -> List<&2, String>:
  match found:
    case Some{value}:
      value <> rest
    case None{}:
      rest

# The words, not the request: snapshot-main parses them after its IO bind.
def decode_snapshot(+m: Cli.Matches) -> Cli.Dec(List<&2, String>):
  do Cli.Dec<List<&2, String>>:
    mode : Maybe<&2, String> <- Cli.str_opt(m, "mode")
    configuration : Maybe<&2, String> <- Cli.str_opt(m, "configuration")
    return present(mode, present(configuration, []))

def decode_path(+m: Cli.Matches, path: List<&2, String>) -> Cli.Dec(List<&2, String>):
  match path:
    case ["nuc:worktree"]:
      decode_snapshot(m)
    case path:
      Cli.bug(List<&2, String>, "a task runner reads exactly one task")

def decode(+m: Cli.Matches) -> Cli.Dec(List<&2, String>):
  decode_path(m, Cli.path(m))
