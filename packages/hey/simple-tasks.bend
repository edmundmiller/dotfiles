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

def dry_deploy_to(host: String, is_nuc: Bool) -> TaskRequest:
  match is_nuc:
    case True{}:
      ExternalCommand{["mise", "run", "nuc", "--", "dry-activate"]}
    case False{}:
      HostOperation{Host.DeployHost{host, True{}}}

def dry_deploy(+host: String) -> TaskRequest:
  dry_deploy_to(host, String.eq(host, "nuc"))

def decode_rebuild(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    action : String <- Cli.str(m, "action")
    args : List<&2, String> <- Cli.strs(m, "args")
    return SystemOperation{System.RebuildHost{action, args}}

def decode_test(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    args : List<&2, String> <- Cli.strs(m, "args")
    return SystemOperation{System.TestHost{args}}

def decode_rollback(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(SystemOperation{System.RollbackHost{}})

def decode_agent_adopt(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  agent_run(m, "adopt")

def decode_agent_checkpoint(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  agent_run(m, "checkpoint")

def decode_agent_complete(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  agent_run(m, "complete")

def decode_agent_start(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  agent_run(m, "start")

def decode_agent_sweep(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  agent_run(m, "sweep")

def decode_search(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    query : String <- Cli.str(m, "query")
    return ExternalCommand{["nix", "search", "nixpkgs", query]}

def decode_shell(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    package : String <- Cli.str(m, "package")
    return ExternalCommand{["nix", "shell", "nixpkgs#" ++ package]}

def decode_show(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ProjectCommands{[["nix", "flake", "show"]]})

def decode_update(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    override : Bool <- Cli.flag(m, "override")
    inputs : List<&2, String> <- Cli.strs(m, "inputs")
    update_request(FlakeInputs.update_request(override, inputs))

def decode_upgrade(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(CommandSequence{[["mise", "run", "update"], ["mise", "run", "rebuild"]]})

def decode_skills_update(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(UpdateSkills{[]})

def decode_skills_sync(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ProjectCommands{[["nix", "flake", "update", "skills-catalog"], ["mise", "run", "rebuild"]]})

def decode_skills_bump(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(UpdateSkills{[["nix", "flake", "update", "skills-catalog"], ["mise", "run", "rebuild"]]})

def decode_pi_update(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    version : String <- Cli.str(m, "version")
    return UpdatePi{version}

def decode_qa_changed(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    args : List<&2, String> <- Cli.strs(m, "args")
    return ProjectScript{[], "bin/qa-changed", args}

def decode_reclaim_mac_development(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    args : List<&2, String> <- Cli.strs(m, "args")
    return ProjectScript{["python3"], "scripts/reclaim-mac-development.py", args}

def decode_unas_recover(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    root : String <- Cli.str(m, "root")
    system : String <- Cli.str(m, "system")
    return ProjectScript{["bash"], "bin/unas-recover", [root, system]}

def decode_deploy(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    host : String <- Cli.str(m, "host")
    return HostOperation{Host.DeployHost{host, False{}}}

def decode_deploy_dry(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    host : String <- Cli.str(m, "host")
    return dry_deploy(host)

def decode_unas(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    local : Bool <- Cli.choose(Bool, m, "mode", [("remote", False{}), ("local", True{})])
    return unas_request(local)

def decode_gc(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    keep : Bool <- Cli.flag(m, "keep-generations")
    return HostOperation{Host.GarbageCollection{keep}}

def decode_mole_upgrade(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(HostOperation{Host.UpgradeMole{}})

def decode_opencode_update(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(HostOperation{Host.CleanOpenCode{}})

def decode_nuc_service(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    service : String <- Cli.str(m, "service")
    return ExternalCommand{["ssh", "nuc", Remote.service_status_command(service)]}

def decode_nuc_logs(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  do Cli.Dec<TaskRequest>:
    unit : Maybe<&2, String> <- Cli.str_opt(m, "unit")
    lines : U32 <- Cli.u32(m, "lines")
    return ExternalCommand{["ssh", "nuc", Remote.journal_command(Maybe.default(&2, String, unit, ""), lines)]}

def decode_nuc_orb_quota(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "nuc", "set -eu; echo \"hostname=$(hostname)\"; uname -a; test \"$(hostname)\" = nuc; dataset=zroot/system/amp-orbs; test \"$(sudo -n zfs get -H -o value mountpoint \"$dataset\")\" = /var/lib/amp-orbs; test \"$(sudo -n zfs get -H -o value mounted \"$dataset\")\" = yes; quota=$(sudo -n zfs get -Hp -o value quota \"$dataset\"); case \"$quota\" in 68719476736|103079215104|187904819200) ;; *) echo \"Refusing to change an unexpected orb storage quota: $quota\" >&2; exit 1 ;; esac; sudo -n zfs set quota=175G \"$dataset\"; test \"$(sudo -n zfs get -Hp -o value quota \"$dataset\")\" = 187904819200; sudo -n zfs get -Hp -o name,property,value quota,used,available \"$dataset\"; df -h /var/lib/amp-orbs"]})

def decode_nuc_status(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["ssh", "nuc", "echo \"Hostname: $(hostname)\"; echo \"Uptime: $(uptime)\"; echo; echo 'Current Generation:'; sudo nix-env --list-generations --profile /nix/var/nix/profiles/system | tail -1"]})

def decode_deploy_check(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["mise", "run", "nuc", "--", "dry-activate"]})

def decode_ergodox_build_flash(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(CommandSequence{[["mise", "run", "ergodox:build"], ["mise", "run", "ergodox:flash"]]})

def decode_nuc_rebuild(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["mise", "run", "nuc"]})

def decode_nuc_test(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["mise", "run", "nuc", "--", "dry-activate"]})

def decode_nuc_ssh(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["ssh", "-t", "nuc"]})

def decode_unas_ssh(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["ssh", "-t", "192.168.1.206"]})

def decode_nuc_generations(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["ssh", "nuc", "sudo nix-env --list-generations --profile /nix/var/nix/profiles/system"]})

def decode_nuc_rollback(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(ExternalCommand{["ssh", "-t", "nuc", "sudo nix-private-github nixos-rebuild --rollback switch"]})

def decode_zbench_baseline(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(BenchmarkFile{"", ".json", "No baseline saved. Run: hey zbench-save"})

def decode_zbench_history(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  done(BenchmarkFile{"history/", ".tsv", "No history. Run: hey zbench-save"})

# One row per task in spec(): Cli.route rejects a row that names no task and
# reports a task without a row, so names never need a match.
def decode(+m: Cli.Matches) -> Cli.Dec(TaskRequest):
  Cli.route(TaskRequest, m, [
    ("rebuild", decode_rebuild),
    ("test", decode_test),
    ("rollback", decode_rollback),
    ("agent:adopt", decode_agent_adopt),
    ("agent:checkpoint", decode_agent_checkpoint),
    ("agent:complete", decode_agent_complete),
    ("agent:start", decode_agent_start),
    ("agent:sweep", decode_agent_sweep),
    ("search", decode_search),
    ("shell", decode_shell),
    ("show", decode_show),
    ("update", decode_update),
    ("upgrade", decode_upgrade),
    ("skills:update", decode_skills_update),
    ("skills:sync", decode_skills_sync),
    ("skills:bump", decode_skills_bump),
    ("pi:update", decode_pi_update),
    ("qa-changed", decode_qa_changed),
    ("reclaim-mac-development", decode_reclaim_mac_development),
    ("unas:recover", decode_unas_recover),
    ("deploy", decode_deploy),
    ("deploy:dry", decode_deploy_dry),
    ("unas", decode_unas),
    ("gc", decode_gc),
    ("mole:upgrade", decode_mole_upgrade),
    ("opencode:update", decode_opencode_update),
    ("nuc:service", decode_nuc_service),
    ("nuc:logs", decode_nuc_logs),
    ("nuc:orb-quota", decode_nuc_orb_quota),
    ("nuc:status", decode_nuc_status),
    ("deploy:check", decode_deploy_check),
    ("ergodox:build-flash", decode_ergodox_build_flash),
    ("nuc:rebuild", decode_nuc_rebuild),
    ("nuc:test", decode_nuc_test),
    ("nuc:ssh", decode_nuc_ssh),
    ("unas:ssh", decode_unas_ssh),
    ("nuc:generations", decode_nuc_generations),
    ("nuc:rollback", decode_nuc_rollback),
    ("zbench:baseline", decode_zbench_baseline),
    ("zbench:history", decode_zbench_history)])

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
