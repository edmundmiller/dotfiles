import Base
import ./nuc-policy.bend as Policy
import ./repository-policy.bend as Repository
import ./task-cli.bend as TaskCli
import ./task-text.bend as Text
import ./cli/cli.bend as Cli

type NucTask is Data:
  AutoNuc{action: Policy.NucAction}
  LocalNuc{}
  DelegateWorktree{action: Policy.NucAction}
  RevisionNuc{revision: Repository.GitRevision, guard: RevisionGuard}
  InvalidNucArguments{}

# exact: the SHA must still be live main. published: continuous rollout may
# activate a green commit main has passed, but it must remain reachable from main.
type RevisionGuard is Data:
  ExactMain{}
  PublishedMain{}

def guard_at(index: U32) -> Maybe<&2, RevisionGuard>:
  match index:
    case 0:  # exact
      Some{ExactMain{}}
    case 1:  # published
      Some{PublishedMain{}}
    case index:
      None{}

def parse_guard(value: String) -> Maybe<&2, RevisionGuard>:
  guard_at(Text.task_text_find(value, ["exact", "published"], 0))

def delegated_request(action: Maybe<&2, Policy.NucAction>) -> NucTask:
  match action:
    case Some{operation}:
      DelegateWorktree{operation}
    case None{}:
      InvalidNucArguments{}

def auto_request(action: Maybe<&2, Policy.NucAction>) -> NucTask:
  match action:
    case Some{operation}:
      AutoNuc{operation}
    case None{}:
      InvalidNucArguments{}

def revision_request(revision: String, valid: Bool, guard: Maybe<&2, RevisionGuard>) -> NucTask:
  match valid guard:
    case True{} Some{selected}:
      RevisionNuc{Repository.GitRevision{revision}, selected}
    case valid guard:
      InvalidNucArguments{}

def auto_arguments(args: List<&2, String>) -> NucTask:
  match args:
    case Nil{}:
      AutoNuc{Policy.Activate{Policy.SwitchGeneration{}}}
    case mode <> Nil{}:
      auto_request(Policy.parse_action(mode))
    case args:
      InvalidNucArguments{}

def delegated_arguments(args: List<&2, String>) -> NucTask:
  match args:
    case Nil{}:
      DelegateWorktree{Policy.Activate{Policy.SwitchGeneration{}}}
    case mode <> Nil{}:
      delegated_request(Policy.parse_action(mode))
    case args:
      InvalidNucArguments{}

def local_arguments(args: List<&2, String>) -> NucTask:
  match args:
    case Nil{}:
      LocalNuc{}
    case args:
      InvalidNucArguments{}

def revision_arguments(args: List<&2, String>) -> NucTask:
  match args:
    case +revision <> Nil{}:
      revision_request(revision, Repository.valid_revision(revision), Some{ExactMain{}})
    case +revision <> guard <> Nil{}:
      revision_request(revision, Repository.valid_revision(revision), parse_guard(guard))
    case args:
      InvalidNucArguments{}

def direct_arguments(action: Maybe<&2, Policy.NucAction>, args: List<&2, String>) -> NucTask:
  match action args:
    case Some{operation} Nil{}:
      DelegateWorktree{operation}
    case action args:
      InvalidNucArguments{}

def nuc_mode_at(index: U32, mode: String, args: List<&2, String>) -> NucTask:
  match index:
    case 0:  # auto
      auto_arguments(args)
    case 1:  # local
      local_arguments(args)
    case 2:  # wt
      delegated_arguments(args)
    case 3:  # worktree
      delegated_arguments(args)
    case 4:  # revision
      revision_arguments(args)
    case index:
      direct_arguments(Policy.parse_action(mode), args)

def nuc_mode_request(+mode: String, args: List<&2, String>) -> NucTask:
  nuc_mode_at(Text.task_text_find(mode, ["auto", "local", "wt", "worktree", "revision"], 0), mode, args)

def nuc_arguments(args: List<&2, String>) -> NucTask:
  match args:
    case Nil{}:
      AutoNuc{Policy.Activate{Policy.SwitchGeneration{}}}
    case mode <> rest:
      nuc_mode_request(mode, rest)

def spec() -> Cli.Cmd:
  TaskCli.tasks([
    TaskCli.task("nuc", "Build, validate or activate the NUC with provenance guards", [
      Cli.arg("[MODE]", "auto (default), local, wt, worktree, dry-activate, test, switch, build, vm, validate or revision", []),
      Cli.arg("[TARGET]", "Worktree action or exact revision, default switch", []),
      Cli.arg("[GUARD]", "Revision guard: exact (default) or published", [])])])

def present(found: Maybe<&2, String>, rest: List<&2, String>) -> List<&2, String>:
  match found:
    case Some{value}:
      value <> rest
    case None{}:
      rest

# The mode decides what TARGET and GUARD mean, so nuc_arguments keeps that grammar.
def decode_nuc(+m: Cli.Matches) -> Cli.Dec(NucTask):
  do Cli.Dec<NucTask>:
    mode : Maybe<&2, String> <- Cli.str_opt(m, "mode")
    target : Maybe<&2, String> <- Cli.str_opt(m, "target")
    guard : Maybe<&2, String> <- Cli.str_opt(m, "guard")
    return nuc_arguments(present(mode, present(target, present(guard, []))))

def decode(+m: Cli.Matches) -> Cli.Dec(NucTask):
  Cli.route(NucTask, m, [("nuc", decode_nuc)])
