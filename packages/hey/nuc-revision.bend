import Base
import ./os.bend as OS
import ./posix.bend as Posix
import ./nuc-cli.bend as NucCli
import ./nuc-plan.bend as Plan
import ./nuc-effects.bend as Effects
import ./repository-policy.bend as Repository

def agents_revision(root: String, revision: Repository.GitRevision) -> IO(Repository.GitRevision):
  match revision:
    case Repository.GitRevision{value}:
      do IO<Repository.GitRevision>:
        lock : String <- OS.output(["git", "-C", root, "show", value ++ ":flake.lock"])
        temporary : String <- Posix.temporary_directory()
        +path : String = temporary ++ "/flake.lock"
        Posix.write_text(path, lock)
        agents : String <- OS.output(["jq", "-er", ".nodes as $nodes | $nodes[$nodes[.root].inputs[\"agents-workspace\"]].locked.rev | select(type == \"string\" and length == 40 and test(\"^[0-9a-f]{40}$\"))", path])
        Repository.require_revision(agents)

def deployment_flags(repair: Bool, preserve: Bool) -> List<&2, String>:
  match repair:
    case True{}:
      ["--nuc-deploy-repair-transaction"]
    case False{}:
      match preserve:
        case True{}:
          ["--nuc-deploy-preserve-home-assistant"]
        case False{}:
          []

def guard_flag(guard: NucCli.RevisionGuard, revision: String) -> String:
  match guard:
    case NucCli.ExactMain{}:
      "--nuc-deploy-expected-main=" ++ revision
    case NucCli.PublishedMain{}:
      "--nuc-deploy-published=" ++ revision

# Arguments for the published guard wrapper the worker materializes on the host.
def deployment_argv(guard: NucCli.RevisionGuard, +revision: String) -> List<&2, String>:
  [guard_flag(guard, revision), "--nuc-deploy-source-head=" ++ revision, "--nuc-deploy-source-base=" ++ revision, "--nuc-deploy-source-owner=github-nuc-deploy", "nixos-rebuild", "switch", "--flake", "github:edmundmiller/dotfiles/" ++ revision ++ "#nuc", "--show-trace", "--accept-flake-config", "--max-jobs", "1"]

def revision_command(root: String, dotfiles: Repository.GitRevision, agents: Repository.GitRevision, guard: NucCli.RevisionGuard, source: Repository.GitRevision, preserve: String, repair: String) -> IO(String):
  match dotfiles agents source:
    case Repository.GitRevision{+revision} Repository.GitRevision{agents_revision} Repository.GitRevision{guard_revision}:
      argv = List.append(&2, String, deployment_flags(String.eq(repair, "true"), String.eq(preserve, "true")), deployment_argv(guard, revision))
      Effects.worker_command(root, "nuc-revision.sh", List.append(&2, String, ["nuc", "dotfiles=" ++ revision ++ ";agents-workspace=" ++ agents_revision, "tailscaled.service", "sshd.service", "nixos-upgrade.timer", "Linux", Plan.privilege_program(), guard_revision], argv))

def deploy_revision(+root: String, +revision: Repository.GitRevision, +guard: NucCli.RevisionGuard) -> IO(Unit):
  do IO<Unit>:
    preserve : String <- OS.env("NUC_PRESERVE_HA")
    repair : String <- OS.env("NUC_REPAIR_TRANSACTION")
    agents : Repository.GitRevision <- agents_revision(root, revision)
    # Use the dispatching source's guard even if rollout selects an older target.
    head : String <- OS.output(["git", "-C", root, "rev-parse", "HEAD"])
    source : Repository.GitRevision <- Repository.require_revision(head)
    command : String <- revision_command(root, revision, agents, guard, source, preserve, repair)
    OS.checked(["tailscale", "ssh", "emiller@nuc.cinnamon-rooster.ts.net", command])
