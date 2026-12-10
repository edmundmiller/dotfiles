import Base
import ./repository-policy.bend as Repository
import ./task-text.bend as Text

def snapshot_storage_root() -> String:
  "/tmp"

type ActivationAction is Data:
  DryActivate{}
  TestGeneration{}
  SwitchGeneration{}

type InspectionAction is Data:
  BuildSystem{}
  BuildVirtualMachine{}
  ValidateSnapshot{}

type NucAction is Data:
  Activate{action: ActivationAction}
  Inspect{action: InspectionAction}

type NucConfiguration is Data:
  NucConfiguration{name: String}

# Bend 2.0.40 expands a match on string literals into a very large decision
# tree, so names are looked up in a list and matched by position instead.
def action_at(index: U32) -> Maybe<&2, NucAction>:
  match index:
    case 0:  # dry-activate
      Some{Activate{DryActivate{}}}
    case 1:  # test
      Some{Activate{TestGeneration{}}}
    case 2:  # switch
      Some{Activate{SwitchGeneration{}}}
    case 3:  # build
      Some{Inspect{BuildSystem{}}}
    case 4:  # vm
      Some{Inspect{BuildVirtualMachine{}}}
    case 5:  # validate
      Some{Inspect{ValidateSnapshot{}}}
    case index:
      None{}

def parse_action(mode: String) -> Maybe<&2, NucAction>:
  action_at(Text.task_text_find(mode, ["dry-activate", "test", "switch", "build", "vm", "validate"], 0))

def known_configuration(name: String, known: Bool) -> Maybe<&2, NucConfiguration>:
  match known:
    case True{}:
      Some{NucConfiguration{name}}
    case False{}:
      None{}

def parse_configuration(+name: String) -> Maybe<&2, NucConfiguration>:
  known_configuration(name, Text.task_text_contains(name, [
    "nuc", "nuc-buzz-scintillate", "nuc-buzz-scintillate-finn",
    "nuc-buzz-scintillate-finn-amosburton", "nuc-buzz-scintillate-finn-amosburton-anne"]))

def activation_name(action: ActivationAction) -> String:
  match action:
    case DryActivate{}:
      "dry-activate"
    case TestGeneration{}:
      "test"
    case SwitchGeneration{}:
      "switch"

def action_name(action: NucAction) -> String:
  match action:
    case Activate{activation}:
      activation_name(activation)
    case Inspect{BuildSystem{}}:
      "build"
    case Inspect{BuildVirtualMachine{}}:
      "vm"
    case Inspect{ValidateSnapshot{}}:
      "validate"

type CleanSource is Data:
  CleanSource{head: Repository.GitRevision, base: Repository.GitRevision, owner: String}

type SnapshotSource is Data:
  CommittedSource{source: CleanSource}
  WorktreeSource{head: Repository.GitRevision, base: Repository.GitRevision, owner: String}

type DeploymentIntent is Data:
  ActivateSnapshot{action: ActivationAction, source: CleanSource}
  InspectSnapshot{action: InspectionAction, source: SnapshotSource}

def authorize_snapshot(action: NucAction, source: SnapshotSource) -> IO(DeploymentIntent):
  match action source:
    case Activate{activation} CommittedSource{clean}:
      IO.pure(DeploymentIntent, ActivateSnapshot{activation, clean})
    case Activate{activation} WorktreeSource{head, base, owner}:
      IO.die(DeploymentIntent, 1, "NUC activation requires a clean committed source. Use build, vm or validate to inspect dirty snapshots.")
    case Inspect{inspection} source:
      IO.pure(DeploymentIntent, InspectSnapshot{inspection, source})

def source_head(source: SnapshotSource) -> Repository.GitRevision:
  match source:
    case CommittedSource{CleanSource{head, base, owner}}:
      head
    case WorktreeSource{head, base, owner}:
      head

def source_base(source: SnapshotSource) -> Repository.GitRevision:
  match source:
    case CommittedSource{CleanSource{head, base, owner}}:
      base
    case WorktreeSource{head, base, owner}:
      base

def source_owner(source: SnapshotSource) -> String:
  match source:
    case CommittedSource{CleanSource{head, base, owner}}:
      owner
    case WorktreeSource{head, base, owner}:
      owner

def source_revision(source: SnapshotSource) -> String:
  match source:
    case CommittedSource{CleanSource{Repository.GitRevision{head}, base, owner}}:
      head
    case WorktreeSource{Repository.GitRevision{head}, base, owner}:
      head ++ "-dirty"

def source_phase(source: SnapshotSource) -> String:
  match source:
    case CommittedSource{clean}:
      "clean"
    case WorktreeSource{head, base, owner}:
      "dirty"

def intent_source(intent: DeploymentIntent) -> SnapshotSource:
  match intent:
    case ActivateSnapshot{action, clean}:
      CommittedSource{clean}
    case InspectSnapshot{action, source}:
      source

def intent_action(intent: DeploymentIntent) -> NucAction:
  match intent:
    case ActivateSnapshot{action, source}:
      Activate{action}
    case InspectSnapshot{action, source}:
      Inspect{action}
