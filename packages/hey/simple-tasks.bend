import Base
import ./os.bend as OS
import ./posix.bend as Posix
import ./task-context.bend as Context
import ./host-tasks.bend as Host
import ./remote-arguments.bend as Remote
import ./system-rebuild.bend as System
import ./flake-inputs.bend as FlakeInputs
import ./task-cli.bend as TaskCli
import ./cli/cli.bend as Cli

type TaskRequest is Data:
  ExternalCommand{argv: List<&2, String>}
  CommandSequence{commands: List<&2, List<&2, String>>}
  ProjectCommands{commands: List<&2, List<&2, String>>}
  ProjectScript{prefix: List<&2, String>, path: String, args: List<&2, String>}
  UpdateInputs{request: FlakeInputs.UpdateRequest}
  UpdateSkills{after: List<&2, List<&2, String>>}
  UpdatePi{version: String}
  BenchmarkFile{directory: String, extension: String, missing: String}
  HostOperation{task: Host.HostTask}
  SystemOperation{task: System.SystemTask}

def update_request(request: FlakeInputs.UpdateRequest) -> Cli.Dec(TaskRequest):
  match request:
    case FlakeInputs.InvalidUpdateRequest{}:
      Cli.fail(TaskRequest, "a bare ! or an empty override list selects no flake input")
    case request:
      Cli.Dec.pure(TaskRequest, UpdateInputs{request})

def spec() -> Cli.Cmd:
  TaskCli.tasks([
    TaskCli.task("rebuild", "Rebuild the current host with activation guards", [
      Cli.arg("[ACTION]", "Rebuild action", [Cli.default("switch")]),
      Cli.arg("[ARGS]...", "Rebuild arguments", [])]),
    TaskCli.forwarded("test", "Test a host generation without making it the boot default", "Arguments passed to the test activation"),
    TaskCli.plain("rollback", "Roll back the current host generation"),
    TaskCli.forwarded("agent:adopt", "Adopt an agent workspace", "Arguments passed to agent-run"),
    TaskCli.forwarded("agent:checkpoint", "Record an agent task checkpoint", "Arguments passed to agent-run"),
    TaskCli.forwarded("agent:complete", "Complete an agent task receipt", "Arguments passed to agent-run"),
    TaskCli.forwarded("agent:start", "Start an agent task receipt", "Arguments passed to agent-run"),
    TaskCli.forwarded("agent:sweep", "Inspect agent task receipts", "Arguments passed to agent-run"),
    TaskCli.task("search", "Search nixpkgs", [Cli.arg("<QUERY>", "Search expression", [])]),
    TaskCli.task("shell", "Open a shell with a nixpkgs package", [Cli.arg("<PACKAGE>", "nixpkgs package", [])]),
    TaskCli.plain("show", "Show flake outputs"),
    TaskCli.task("update", "Update selected or all flake inputs, with glob and override support", [
      Cli.arg("-o, --override", "Repin each INPUT@REV or INPUT=FLAKE_URI", []),
      Cli.arg("[INPUTS]...", "Flake inputs or globs (prefix ! excludes)", [])]),
    TaskCli.plain("upgrade", "Update flake inputs and rebuild the host"),
    TaskCli.plain("skills:update", "Update the skills catalog"),
    TaskCli.plain("skills:sync", "Sync the skills pin and activate the host"),
    TaskCli.plain("skills:bump", "Bump the parent skills input"),
    TaskCli.task("pi:update", "Pin an exact Pi release and rebuild the current host", [Cli.arg("<VERSION>", "Exact Pi release", [])]),
    TaskCli.forwarded("qa-changed", "Run QA for changed paths", "Arguments passed to bin/qa-changed"),
    TaskCli.forwarded("reclaim-mac-development", "Preview or apply targeted Mac development cleanup", "Arguments passed to the cleanup script"),
    TaskCli.task("unas:recover", "Recover an installed UNAS system from a mounted root", [
      Cli.arg("<ROOT>", "Mounted root", []),
      Cli.arg("<SYSTEM>", "Built system", [])]),
    TaskCli.task("deploy", "Deploy a host with deploy-rs", [Cli.arg("<HOST>", "Target host", [])]),
    TaskCli.task("deploy:dry", "Dry-run a deployment", [Cli.arg("<HOST>", "Target host", [])]),
    TaskCli.task("unas", "Deploy the UNAS", [
      Cli.arg("[MODE]", "Where to build", [Cli.one_of(["remote", "local"]), Cli.default("remote")])]),
    TaskCli.task("gc", "Collect Nix garbage and optionally keep generations", [
      Cli.arg("--keep-generations", "Keep system generations", [])]),
    TaskCli.plain("mole:upgrade", "Upgrade only Mole through Homebrew"),
    TaskCli.plain("opencode:update", "Update OpenCode"),
    TaskCli.task("nuc:service", "Show a NUC service", [Cli.arg("<SERVICE>", "Systemd service", [])]),
    TaskCli.task("nuc:logs", "Read NUC logs", [
      Cli.arg("[UNIT]", "Optional systemd unit", []),
      Cli.arg("[LINES]", "Number of entries", [Cli.as_u32(), Cli.default("50")])]),
    TaskCli.plain("nuc:orb-quota", "Raise the existing NUC orb storage quota to 175 GiB without restarting orbs"),
    TaskCli.plain("nuc:status", "Show NUC system status"),
    TaskCli.plain("deploy:check", "Check the NUC deploy path with remote dry-activate"),
    TaskCli.plain("ergodox:build-flash", "Build and flash Ergodox firmware"),
    TaskCli.plain("nuc:rebuild", "Rebuild the NUC"),
    TaskCli.plain("nuc:test", "Dry-activate the NUC"),
    TaskCli.plain("nuc:ssh", "Connect to the NUC"),
    TaskCli.plain("unas:ssh", "Connect to the UNAS"),
    TaskCli.plain("nuc:generations", "List NUC generations"),
    TaskCli.plain("nuc:rollback", "Roll back the NUC generation"),
    TaskCli.plain("zbench:baseline", "Show the Zsh benchmark baseline"),
    TaskCli.plain("zbench:history", "Show Zsh benchmark history")])

def done(request: TaskRequest) -> Cli.Dec(TaskRequest):
  Cli.Dec.pure(TaskRequest, request)

def agent_run(+m: Cli.Matches, command: String) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    args : List<&2, String> <- Cli.strs(m, "args")
    return ExternalCommand{"agent-run" <> command <> args}

def unas_request(local: Bool) -> TaskRequest:
  HostOperation{Host.DeployUnas{local}}

def dry_deploy(+host: String) -> TaskRequest:
  match host:
    case "nuc":
      ExternalCommand{["mise", "run", "nuc", "--", "dry-activate"]}
    case host:
      HostOperation{Host.DeployHost{host, True{}}}

type TaskName is Data:
  RebuildTask{}
  TestTask{}
  RollbackTask{}
  AgentTask{command: String}
  SearchTask{}
  ShellTask{}
  ShowTask{}
  UpdateTask{}
  UpgradeTask{}
  SkillsUpdateTask{}
  SkillsSyncTask{}
  SkillsBumpTask{}
  PiUpdateTask{}
  QaChangedTask{}
  ReclaimMacTask{}
  UnasRecoverTask{}
  DeployTask{}
  DeployDryTask{}
  UnasTask{}
  GcTask{}
  MoleUpgradeTask{}
  OpenCodeUpdateTask{}
  NucServiceTask{}
  NucLogsTask{}
  NucOrbQuotaTask{}
  NucStatusTask{}
  DeployCheckTask{}
  ErgodoxBuildFlashTask{}
  NucRebuildTask{}
  NucTestTask{}
  NucSshTask{}
  UnasSshTask{}
  NucGenerationsTask{}
  NucRollbackTask{}
  ZbenchBaselineTask{}
  ZbenchHistoryTask{}
  UnknownTask{name: String}

def task_name(+name: String) -> TaskName:
  TaskCli.lookup_task(TaskName, [
    TaskCli.TaskEntry{"rebuild", RebuildTask{}},
    TaskCli.TaskEntry{"test", TestTask{}},
    TaskCli.TaskEntry{"rollback", RollbackTask{}},
    TaskCli.TaskEntry{"agent:adopt", AgentTask{"adopt"}},
    TaskCli.TaskEntry{"agent:checkpoint", AgentTask{"checkpoint"}},
    TaskCli.TaskEntry{"agent:complete", AgentTask{"complete"}},
    TaskCli.TaskEntry{"agent:start", AgentTask{"start"}},
    TaskCli.TaskEntry{"agent:sweep", AgentTask{"sweep"}},
    TaskCli.TaskEntry{"search", SearchTask{}},
    TaskCli.TaskEntry{"shell", ShellTask{}},
    TaskCli.TaskEntry{"show", ShowTask{}},
    TaskCli.TaskEntry{"update", UpdateTask{}},
    TaskCli.TaskEntry{"upgrade", UpgradeTask{}},
    TaskCli.TaskEntry{"skills:update", SkillsUpdateTask{}},
    TaskCli.TaskEntry{"skills:sync", SkillsSyncTask{}},
    TaskCli.TaskEntry{"skills:bump", SkillsBumpTask{}},
    TaskCli.TaskEntry{"pi:update", PiUpdateTask{}},
    TaskCli.TaskEntry{"qa-changed", QaChangedTask{}},
    TaskCli.TaskEntry{"reclaim-mac-development", ReclaimMacTask{}},
    TaskCli.TaskEntry{"unas:recover", UnasRecoverTask{}},
    TaskCli.TaskEntry{"deploy", DeployTask{}},
    TaskCli.TaskEntry{"deploy:dry", DeployDryTask{}},
    TaskCli.TaskEntry{"unas", UnasTask{}},
    TaskCli.TaskEntry{"gc", GcTask{}},
    TaskCli.TaskEntry{"mole:upgrade", MoleUpgradeTask{}},
    TaskCli.TaskEntry{"opencode:update", OpenCodeUpdateTask{}},
    TaskCli.TaskEntry{"nuc:service", NucServiceTask{}},
    TaskCli.TaskEntry{"nuc:logs", NucLogsTask{}},
    TaskCli.TaskEntry{"nuc:orb-quota", NucOrbQuotaTask{}},
    TaskCli.TaskEntry{"nuc:status", NucStatusTask{}},
    TaskCli.TaskEntry{"deploy:check", DeployCheckTask{}},
    TaskCli.TaskEntry{"ergodox:build-flash", ErgodoxBuildFlashTask{}},
    TaskCli.TaskEntry{"nuc:rebuild", NucRebuildTask{}},
    TaskCli.TaskEntry{"nuc:test", NucTestTask{}},
    TaskCli.TaskEntry{"nuc:ssh", NucSshTask{}},
    TaskCli.TaskEntry{"unas:ssh", UnasSshTask{}},
    TaskCli.TaskEntry{"nuc:generations", NucGenerationsTask{}},
    TaskCli.TaskEntry{"nuc:rollback", NucRollbackTask{}},
    TaskCli.TaskEntry{"zbench:baseline", ZbenchBaselineTask{}},
    TaskCli.TaskEntry{"zbench:history", ZbenchHistoryTask{}}], name, UnknownTask{name})

def decode_named_task(+m: Cli.Matches, name: TaskName) -> Cli.Dec(TaskRequest):
  match name:
    case RebuildTask{}:
      do Cli.Dec<TaskRequest>:
        action : String <- Cli.str(m, "action")
        args : List<&2, String> <- Cli.strs(m, "args")
        return SystemOperation{System.RebuildHost{action, args}}
    case TestTask{}:
      do Cli.Dec<TaskRequest>:
        args : List<&2, String> <- Cli.strs(m, "args")
        return SystemOperation{System.TestHost{args}}
    case RollbackTask{}:
      done(SystemOperation{System.RollbackHost{}})
    case AgentTask{command}:
      agent_run(m, command)
    case SearchTask{}:
      do Cli.Dec<TaskRequest>:
        query : String <- Cli.str(m, "query")
        return ExternalCommand{["nix", "search", "nixpkgs", query]}
    case ShellTask{}:
      do Cli.Dec<TaskRequest>:
        package : String <- Cli.str(m, "package")
        return ExternalCommand{["nix", "shell", "nixpkgs#" ++ package]}
    case ShowTask{}:
      done(ProjectCommands{[["nix", "flake", "show"]]})
    case UpdateTask{}:
      do Cli.Dec<TaskRequest>:
        override : Bool <- Cli.flag(m, "override")
        inputs : List<&2, String> <- Cli.strs(m, "inputs")
        update_request(FlakeInputs.update_request(override, inputs))
    case UpgradeTask{}:
      done(CommandSequence{[["mise", "run", "update"], ["mise", "run", "rebuild"]]})
    case SkillsUpdateTask{}:
      done(UpdateSkills{[]})
    case SkillsSyncTask{}:
      done(ProjectCommands{[["nix", "flake", "update", "skills-catalog"], ["mise", "run", "rebuild"]]})
    case SkillsBumpTask{}:
      done(UpdateSkills{[["nix", "flake", "update", "skills-catalog"], ["mise", "run", "rebuild"]]})
    case PiUpdateTask{}:
      do Cli.Dec<TaskRequest>:
        version : String <- Cli.str(m, "version")
        return UpdatePi{version}
    case QaChangedTask{}:
      do Cli.Dec<TaskRequest>:
        args : List<&2, String> <- Cli.strs(m, "args")
        return ProjectScript{[], "bin/qa-changed", args}
    case ReclaimMacTask{}:
      do Cli.Dec<TaskRequest>:
        args : List<&2, String> <- Cli.strs(m, "args")
        return ProjectScript{["python3"], "scripts/reclaim-mac-development.py", args}
    case UnasRecoverTask{}:
      do Cli.Dec<TaskRequest>:
        root : String <- Cli.str(m, "root")
        system : String <- Cli.str(m, "system")
        return ProjectScript{["bash"], "bin/unas-recover", [root, system]}
    case DeployTask{}:
      do Cli.Dec<TaskRequest>:
        host : String <- Cli.str(m, "host")
        return HostOperation{Host.DeployHost{host, False{}}}
    case DeployDryTask{}:
      do Cli.Dec<TaskRequest>:
        host : String <- Cli.str(m, "host")
        return dry_deploy(host)
    case UnasTask{}:
      do Cli.Dec<TaskRequest>:
        mode : String <- Cli.str(m, "mode")
        return unas_request(String.eq(mode, "local"))
    case GcTask{}:
      do Cli.Dec<TaskRequest>:
        keep : Bool <- Cli.flag(m, "keep-generations")
        return HostOperation{Host.GarbageCollection{keep}}
    case MoleUpgradeTask{}:
      done(HostOperation{Host.UpgradeMole{}})
    case OpenCodeUpdateTask{}:
      done(HostOperation{Host.CleanOpenCode{}})
    case NucServiceTask{}:
      do Cli.Dec<TaskRequest>:
        service : String <- Cli.str(m, "service")
        return ExternalCommand{["ssh", "nuc", Remote.service_status_command(service)]}
    case NucLogsTask{}:
      do Cli.Dec<TaskRequest>:
        unit : Maybe<&2, String> <- Cli.str_opt(m, "unit")
        lines : U32 <- Cli.u32(m, "lines")
        return ExternalCommand{["ssh", "nuc", Remote.journal_command(Maybe.default(&2, String, unit, ""), lines)]}
    case NucOrbQuotaTask{}:
      done(ExternalCommand{["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "nuc", "set -eu; echo \"hostname=$(hostname)\"; uname -a; test \"$(hostname)\" = nuc; dataset=zroot/system/amp-orbs; test \"$(sudo -n zfs get -H -o value mountpoint \"$dataset\")\" = /var/lib/amp-orbs; test \"$(sudo -n zfs get -H -o value mounted \"$dataset\")\" = yes; quota=$(sudo -n zfs get -Hp -o value quota \"$dataset\"); case \"$quota\" in 68719476736|103079215104|187904819200) ;; *) echo \"Refusing to change an unexpected orb storage quota: $quota\" >&2; exit 1 ;; esac; sudo -n zfs set quota=175G \"$dataset\"; test \"$(sudo -n zfs get -Hp -o value quota \"$dataset\")\" = 187904819200; sudo -n zfs get -Hp -o name,property,value quota,used,available \"$dataset\"; df -h /var/lib/amp-orbs"]})
    case NucStatusTask{}:
      done(ExternalCommand{["ssh", "nuc", "echo \"Hostname: $(hostname)\"; echo \"Uptime: $(uptime)\"; echo; echo 'Current Generation:'; sudo nix-env --list-generations --profile /nix/var/nix/profiles/system | tail -1"]})
    case DeployCheckTask{}:
      done(ExternalCommand{["mise", "run", "nuc", "--", "dry-activate"]})
    case ErgodoxBuildFlashTask{}:
      done(CommandSequence{[["mise", "run", "ergodox:build"], ["mise", "run", "ergodox:flash"]]})
    case NucRebuildTask{}:
      done(ExternalCommand{["mise", "run", "nuc"]})
    case NucTestTask{}:
      done(ExternalCommand{["mise", "run", "nuc", "--", "dry-activate"]})
    case NucSshTask{}:
      done(ExternalCommand{["ssh", "-t", "nuc"]})
    case UnasSshTask{}:
      done(ExternalCommand{["ssh", "-t", "192.168.1.206"]})
    case NucGenerationsTask{}:
      done(ExternalCommand{["ssh", "nuc", "sudo nix-env --list-generations --profile /nix/var/nix/profiles/system"]})
    case NucRollbackTask{}:
      done(ExternalCommand{["ssh", "-t", "nuc", "sudo nix-private-github nixos-rebuild --rollback switch"]})
    case ZbenchBaselineTask{}:
      done(BenchmarkFile{"", ".json", "No baseline saved. Run: hey zbench-save"})
    case ZbenchHistoryTask{}:
      done(BenchmarkFile{"history/", ".tsv", "No history. Run: hey zbench-save"})
    case UnknownTask{name}:
      Cli.bug(TaskRequest, "no decoder for task " ++ name)

def decode_task(+m: Cli.Matches, name: String) -> Cli.Dec(TaskRequest):
  decode_named_task(m, task_name(name))

def decode_path(+m: Cli.Matches, path: List<&2, String>) -> Cli.Dec(TaskRequest):
  match path:
    case [name]:
      decode_task(m, name)
    case path:
      Cli.bug(TaskRequest, "a task runner reads exactly one task")

def decode(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  decode_path(m, Cli.path(m))

def run_commands(commands: List<&2, List<&2, String>>) -> IO(Unit):
  match commands:
    case Nil{}:
      IO.pure(Unit, Unit{})
    case Con{argv, rest}:
      do IO<Unit>:
        OS.checked(OS.linear_arguments(argv))
        run_commands(rest)

def run_project_commands(ctx: Context.TaskContext, commands: List<&2, List<&2, String>>) -> IO(Unit):
  match ctx:
    case Context.TaskContext{root, host, platform}:
      do IO<Unit>:
        Posix.change_directory(root)
        run_commands(commands)

def run_project_script(ctx: Context.TaskContext, prefix: List<&2, String>, path: String, args: List<&2, String>) -> IO(Unit):
  match ctx:
    case Context.TaskContext{root, host, platform}:
      OS.checked(OS.linear_arguments(List.append(&2, String, prefix, (root ++ "/" ++ path) <> args)))

def update_remaining_inputs(inputs: List<&2, String>) -> IO(Unit):
  match inputs:
    case Nil{}:
      IO.pure(Unit, Unit{})
    case Con{input, rest}:
      do IO<Unit>:
        OS.checked(["nix", "flake", "update", input])
        update_remaining_inputs(rest)

def update_inputs(inputs: List<&2, String>) -> IO(Unit):
  match inputs:
    case Nil{}:
      OS.checked(["nix", "flake", "update"])
    case Con{input, rest}:
      do IO<Unit>:
        OS.checked(["nix", "flake", "update", input])
        update_remaining_inputs(rest)

def execute_update_request(ctx: Context.TaskContext, request: FlakeInputs.UpdateRequest) -> IO(Unit):
  match ctx request:
    case Context.TaskContext{root, host, platform} FlakeInputs.UpdateAllInputs{}:
      do IO<Unit>:
        Posix.change_directory(root)
        OS.checked(["nix", "flake", "update"])
    case Context.TaskContext{root, host, platform} FlakeInputs.UpdateLiteralInputs{inputs}:
      do IO<Unit>:
        Posix.change_directory(root)
        update_inputs(inputs)
    case Context.TaskContext{root, host, platform} FlakeInputs.UpdateMatchingInputs{patterns}:
      FlakeInputs.update_matched_inputs(root, patterns)
    case Context.TaskContext{root, host, platform} FlakeInputs.OverrideInputs{specs}:
      FlakeInputs.execute_override_inputs(root, specs)
    case ctx FlakeInputs.InvalidUpdateRequest{}:
      IO.die(Unit, 2, "hey: invalid task arguments; use --help for usage")

def update_skills_inputs(ctx: Context.TaskContext, after: List<&2, List<&2, String>>) -> IO(Unit):
  match ctx:
    case Context.TaskContext{+root, host, platform}:
      do IO<Unit>:
        Posix.change_directory(root ++ "/skills")
        OS.checked(["nix", "flake", "update"])
        Posix.change_directory(root)
        run_commands(after)

def update_pi(ctx: Context.TaskContext, version: String) -> IO(Unit):
  match ctx:
    case Context.TaskContext{+root, host, platform}:
      do IO<Unit>:
        OS.checked(["nix", "run", root ++ "#pi.updater", "--", root ++ "/overlays/pi", version])
        OS.checked(["mise", "--cd", root, "run", "rebuild"])

def show_benchmark_file(+path: String, missing: String, exists: Bool) -> IO(Unit):
  match exists:
    case True{}:
      do IO<Unit>:
        content : String <- Posix.read_text(path)
        IO.write(content)
    case False{}:
      IO.print(missing)

def benchmark_file(ctx: Context.TaskContext, directory: String, extension: String, missing: String) -> IO(Unit):
  match ctx:
    case Context.TaskContext{root, host, platform}:
      do IO<Unit>:
        +path : String = root ++ "/benchmarks/zsh-bench/" ++ directory ++ host ++ extension
        exists : Bool <- Posix.path_exists(path)
        show_benchmark_file(path, missing, exists)

def execute_request(request: TaskRequest) -> IO(Unit):
  match request:
    case ExternalCommand{argv}:
      OS.checked(OS.linear_arguments(argv))
    case CommandSequence{commands}:
      run_commands(commands)
    case ProjectCommands{commands}:
      do IO<Unit>:
        ctx : Context.TaskContext <- Context.task_context()
        run_project_commands(ctx, commands)
    case ProjectScript{prefix, path, args}:
      do IO<Unit>:
        ctx : Context.TaskContext <- Context.task_context()
        run_project_script(ctx, prefix, path, args)
    case UpdateInputs{request}:
      do IO<Unit>:
        ctx : Context.TaskContext <- Context.task_context()
        execute_update_request(ctx, request)
    case UpdatePi{version}:
      do IO<Unit>:
        ctx : Context.TaskContext <- Context.task_context()
        update_pi(ctx, version)
    case UpdateSkills{after}:
      do IO<Unit>:
        ctx : Context.TaskContext <- Context.task_context()
        update_skills_inputs(ctx, after)
    case BenchmarkFile{directory, extension, missing}:
      do IO<Unit>:
        ctx : Context.TaskContext <- Context.task_context()
        benchmark_file(ctx, directory, extension, missing)
    case HostOperation{task}:
      Host.execute_host_task(task)
    case SystemOperation{task}:
      System.execute_system_task(task)
