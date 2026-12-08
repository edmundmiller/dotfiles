import Base
import ./os.bend as OS
import ./posix.bend as Posix
import ./resources.bend as Resources
import ./task-context.bend as Context
import ./system-guards.bend as Guards
import ./task-text.bend as Text
import ./flake-inputs.bend as FlakeInputs
import ./task-cli.bend as TaskCli
import ./cli/cli.bend as Cli

type SupRequest is Data:
  RunSup{host: String, show_all: Bool, inputs: List<&2, String>}

type PackageEntry is Data:
  PackageEntry{name: String, version: String}

type UpstreamLookup is Data:
  FoundUpstream{version: String}
  MissingUpstream{}

type SupRow is Data:
  SupRow{name: String, change: String}

def sup_task() -> Cli.Item:
  TaskCli.task("sup", "Show installed host package version changes available upstream", [
    Cli.arg("-H, --host <HOST>", "Host configuration to inspect, default current host", []),
    Cli.arg("-a, --all", "Show every package, not only version changes", []),
    Cli.arg("[INPUTS]...", "Optional flake inputs or globs to check", [])])

# --host= names no configuration; omitting --host selects the current host.
def host_valid(host: Maybe<&2, String>) -> Bool:
  match host:
    case Some{SNil{}}:
      False{}
    case host:
      True{}

def checked_sup(valid: Bool, host: String, show_all: Bool, inputs: List<&2, String>) -> Cli.Dec(SupRequest):
  match valid:
    case True{}:
      Cli.Dec.pure(SupRequest, RunSup{host, show_all, inputs})
    case False{}:
      Cli.fail(SupRequest, "the host must not be empty and an input must not be a bare !")

def sup_request(+host: Maybe<&2, String>, show_all: Bool, +inputs: List<&2, String>) -> Cli.Dec(SupRequest):
  checked_sup(Bool.and(host_valid(host), Bool.not(FlakeInputs.contains_bare_negation(inputs))), Maybe.default(&2, String, host, ""), show_all, inputs)

def decode_sup(+m: Cli.Matches) -> Cli.Dec(SupRequest):
  do Cli.Dec<SupRequest>:
    host : Maybe<&2, String> <- Cli.str_opt(m, "host")
    show_all : Bool <- Cli.flag(m, "all")
    inputs : List<&2, String> <- Cli.strs(m, "inputs")
    sup_request(host, show_all, inputs)

def pair_to_entry(pair: FlakeInputs.TabPair) -> Maybe<&2, PackageEntry>:
  match pair:
    case FlakeInputs.TabPair{SNil{}, ver}:
      None{}
    case FlakeInputs.TabPair{name, ver}:
      Some{PackageEntry{name, ver}}

def prepend_maybe_entry(maybe_entry: Maybe<&2, PackageEntry>, tail: List<&2, PackageEntry>) -> List<&2, PackageEntry>:
  match maybe_entry:
    case None{}:
      tail
    case Some{entry}:
      entry <> tail

def collect_entries(lines: List<&2, String>) -> List<&2, PackageEntry>:
  match lines:
    case Nil{}:
      []
    case line <> rest:
      prepend_maybe_entry(pair_to_entry(FlakeInputs.split_tab_pair(line)), collect_entries(rest))

def parse_tsv_entries(raw: String) -> List<&2, PackageEntry>:
  lines = FlakeInputs.split_raw_lines_loop(raw, "", [])
  sorted_lines = List.sort(~String, ~String.is_le, lines)
  collect_entries(sorted_lines)

def lookup_step(matched: Bool, ver: String, fallback: UpstreamLookup) -> UpstreamLookup:
  match matched:
    case True{}:
      FoundUpstream{ver}
    case False{}:
      fallback

def lookup_upstream(entries: List<&2, PackageEntry>, +target: String) -> UpstreamLookup:
  match entries:
    case Nil{}:
      MissingUpstream{}
    case PackageEntry{+name, ver} <> rest:
      lookup_step(String.eq(name, target), ver, lookup_upstream(rest, target))

def count_versioned(entries: List<&2, PackageEntry>) -> Nat:
  match entries:
    case Nil{}:
      0n
    case PackageEntry{name, SNil{}} <> rest:
      count_versioned(rest)
    case PackageEntry{name, ver} <> rest:
      1n+count_versioned(rest)

def missing_change(version: String) -> String:
  match version:
    case SNil{}:
      "-> gone upstream"
    case version:
      version ++ " -> gone upstream"

def found_change_if(same: Bool, have_ver: String, up_ver: String) -> String:
  match same:
    case True{}:
      have_ver
    case False{}:
      Text.concat_task_text([have_ver, " -> ", up_ver])

def found_change(+have_ver: String, +up_ver: String) -> String:
  found_change_if(String.eq(have_ver, up_ver), have_ver, up_ver)

def some_row_if(include: Bool, name: String, change: String) -> Maybe<&2, SupRow>:
  match include:
    case True{}:
      Some{SupRow{name, change}}
    case False{}:
      None{}

def row_for_entry(name: String, +have_ver: String, lookup: UpstreamLookup, show_all: Bool) -> Maybe<&2, SupRow>:
  match lookup:
    case MissingUpstream{}:
      has_ver = Bool.not(String.eq(have_ver, ""))
      some_row_if(Bool.or(show_all, has_ver), name, missing_change(have_ver))
    case FoundUpstream{+up_ver}:
      has_ver = Bool.not(String.eq(have_ver, ""))
      changed = Bool.and(has_ver, Bool.not(String.eq(have_ver, up_ver)))
      some_row_if(Bool.or(show_all, changed), name, found_change(have_ver, up_ver))

def prepend_maybe_row(maybe_row: Maybe<&2, SupRow>, tail: List<&2, SupRow>) -> List<&2, SupRow>:
  match maybe_row:
    case None{}:
      tail
    case Some{row}:
      row <> tail

def moved_rows(have: List<&2, PackageEntry>, +upstream: List<&2, PackageEntry>, +show_all: Bool) -> List<&2, SupRow>:
  match have:
    case Nil{}:
      []
    case PackageEntry{+name, +ver} <> rest:
      tail = moved_rows(rest, upstream, show_all)
      prepend_maybe_row(row_for_entry(name, ver, lookup_upstream(upstream, name), show_all), tail)

def max_nat(a: Nat, b: Nat) -> Nat:
  match a b:
    case 0n b:
      b
    case a 0n:
      a
    case 1n+ra 1n+rb:
      1n+max_nat(ra, rb)

def sub_nat(a: Nat, b: Nat) -> Nat:
  match a b:
    case 0n b:
      0n
    case a 0n:
      a
    case 1n+ra 1n+rb:
      sub_nat(ra, rb)

def max_row_width(rows: List<&2, SupRow>, current: Nat) -> Nat:
  match rows:
    case Nil{}:
      current
    case SupRow{name, change} <> rest:
      max_row_width(rest, max_nat(current, String.length(name)))

def spaces(count: Nat) -> String:
  match count:
    case 0n:
      ""
    case 1n+rest:
      SCon{Chr{32}, spaces(rest)}

def pad_right(+text: String, width: Nat) -> String:
  text ++ spaces(sub_nat(width, String.length(text)))

def format_rows(rows: List<&2, SupRow>, +width: Nat) -> List<&2, String>:
  match rows:
    case Nil{}:
      []
    case SupRow{name, change} <> rest:
      Text.concat_task_text([pad_right(name, width), "  ", change]) <> format_rows(rest, width)

def join_lines(lines: List<&2, String>) -> String:
  match lines:
    case Nil{}:
      ""
    case single <> Nil{}:
      single
    case head <> rest:
      Text.concat_task_text([head, "\n", join_lines(rest)])

def render_sup_rows(host: String, have: List<&2, PackageEntry>, +rows: List<&2, SupRow>, show_all: Bool) -> String:
  match rows show_all:
    case Nil{} True{}:
      "No packages found for " ++ host ++ "."
    case Nil{} False{}:
      "Nothing has moved on without you."
    case +nonempty True{}:
      width = max_row_width(nonempty, 0n)
      join_lines(format_rows(nonempty, width))
    case +nonempty False{}:
      width = max_row_width(nonempty, 0n)
      moved_count = List.length(&2, SupRow, nonempty)
      total_count = count_versioned(have)
      Text.concat_task_text([join_lines(format_rows(nonempty, width)), "\n\n", Nat.show(moved_count), " of ", Nat.show(total_count), " behind. `hey update` to catch up."])

def format_sup_report(host: String, +have: List<&2, PackageEntry>, upstream: List<&2, PackageEntry>, +show_all: Bool) -> String:
  render_sup_rows(host, have, moved_rows(have, upstream, show_all), show_all)

def extract_packages_expr() -> String:
  "sys: let lib = sys.pkgs.lib or sys.config.nixpkgs.pkgs.lib; cfg = sys.config; nixpkgsPath = toString (sys.pkgs.path or cfg.nixpkgs.pkgs.path); outside = path: !(lib.hasPrefix nixpkgsPath (toString path)); defs = sys.options.environment.systemPackages.definitionsWithLocations or []; mine = lib.concatMap (d: d.value) (lib.filter (d: outside d.file) defs); sysPkgs = cfg.environment.systemPackages or []; foreign = lib.filter (p: lib.isDerivation p && outside (p.meta.position or nixpkgsPath)) sysPkgs; userName = cfg.user.name or null; nixOsUserPkgs = if userName != null && (cfg ? users) && (cfg.users ? users) && (cfg.users.users ? ${userName}) then cfg.users.users.${userName}.packages or [] else []; hmUsers = cfg.home-manager.users or {}; hmPkgs = lib.concatLists (map (u: u.home.packages or []) (lib.attrValues hmUsers)); candidates = lib.filter lib.isDerivation (mine ++ foreign ++ nixOsUserPkgs ++ hmPkgs); getVer = p: p.version or p.emacs.version or \"\"; clean = s: lib.replaceStrings [\"\\t\" \"\\n\" \"\\r\"] [\" \" \" \" \" \"] (toString s); byName = builtins.foldl' (acc: p: let k = clean (lib.getName p); v = clean (getVer p); in if (acc.${k} or \"\") != \"\" then acc else acc // { ${k} = v; }) {} candidates; in builtins.concatStringsSep \"\\n\" (lib.mapAttrsToList (k: v: \"${k}\\t${v}\") byName)"

def nix_output_with_config(argv: List<&2, String>, config: String) -> IO(String):
  match config:
    case SNil{}:
      OS.output(OS.linear_arguments(argv))
    case config:
      do IO<String>:
        result : OS.ProcessResult <- OS.run_with_environment(OS.linear_arguments(argv), True{}, "NIX_CONFIG", config)
        OS.output_value(result)

def handle_config_names_failure(missing_attr: Bool, status: U32, err: String) -> IO(List<&2, String>):
  match missing_attr:
    case True{}:
      IO.pure(List<&2, String>, [])
    case False{}:
      IO.die(List<&2, String>, status, String.trim(err))

def parse_configuration_names(result: OS.ProcessResult, kind: String) -> IO(List<&2, String>):
  match result:
    case OS.ProcessResult{0, json_text, err}:
      do IO<List<&2, String>>:
        lines : String <- Guards.json_field(json_text, ".[]")
        return FlakeInputs.nonempty_lines(lines)
    case OS.ProcessResult{status, out, +err}:
      handle_config_names_failure(String.contains(err, "does not provide attribute '" ++ kind ++ "'"), status, err)

def run_config_names_if(no_config: Bool, argv: List<&2, String>, config: String) -> IO(OS.ProcessResult):
  match no_config:
    case True{}:
      OS.run(OS.linear_arguments(argv), True{})
    case False{}:
      OS.run_with_environment(OS.linear_arguments(argv), True{}, "NIX_CONFIG", config)

def configuration_names(root: String, +kind: String, +config: String) -> IO(List<&2, String>):
  do IO<List<&2, String>>:
    argv : List<&2, String> = ["nix", "eval", "--json", "--no-warn-dirty", "--no-write-lock-file", root ++ "#" ++ kind, "--apply", "builtins.attrNames"]
    result : OS.ProcessResult <- run_config_names_if(String.eq(config, ""), argv, config)
    parse_configuration_names(result, kind)

def join_comma(items: List<&2, String>) -> String:
  match items:
    case Nil{}:
      "none"
    case single <> Nil{}:
      single
    case head <> rest:
      Text.concat_task_text([head, ", ", join_comma(rest)])

def select_host_installable(in_darwin: Bool, in_nixos: Bool, root: String, host: String, d_hosts: List<&2, String>, n_hosts: List<&2, String>) -> IO(String):
  match in_darwin in_nixos:
    case True{} in_nixos:
      IO.pure(String, root ++ "#darwinConfigurations." ++ host)
    case False{} True{}:
      IO.pure(String, root ++ "#nixosConfigurations." ++ host)
    case False{} False{}:
      all_hosts = List.sort(~String, ~String.is_le, FlakeInputs.merge_unique_strings(n_hosts, d_hosts))
      IO.die(String, 1, "hey: unknown host configuration: " ++ host ++ " (available: " ++ join_comma(all_hosts) ++ ")")

def resolve_host_installable(+root: String, +host: String, +config: String) -> IO(String):
  do IO<String>:
    +d_hosts : List<&2, String> <- configuration_names(root, "darwinConfigurations", config)
    +n_hosts : List<&2, String> <- configuration_names(root, "nixosConfigurations", config)
    select_host_installable(FlakeInputs.contains_string(d_hosts, host), FlakeInputs.contains_string(n_hosts, host), root, host, d_hosts, n_hosts)

def prepare_upstream_lock(+root: String, +lock_path: String, inputs: List<&2, String>, config: String) -> IO(Unit):
  match inputs:
    case Nil{}:
      FlakeInputs.run_nix_with_config(["nix", "flake", "update", "--refresh", "--output-lock-file", lock_path, "--flake", root], config)
    case specs:
      do IO<Unit>:
        selected : List<&2, String> <- FlakeInputs.resolve_requested_inputs(root, specs)
        FlakeInputs.run_nix_with_config(List.append(&2, String, ["nix", "flake", "update", "--refresh", "--reference-lock-file", root ++ "/flake.lock", "--output-lock-file", lock_path], List.append(&2, String, selected, ["--flake", root])), config)

def run_sup(ctx: Context.TaskContext, requested_host: String, show_all: Bool, inputs: List<&2, String>) -> IO(Unit):
  match ctx:
    case Context.TaskContext{+root, default_host, platform}:
      do IO<Unit>:
        Guards.check_flake_lock(root)
        +host : String = Context.host_alias(Context.default_value(requested_host, default_host))
        +config : String <- Guards.authenticated_nix_config()
        +installable : String <- resolve_host_installable(root, host, config)
        IO.print_err("> What " ++ host ++ " asks for...")
        have_raw : String <- nix_output_with_config(["nix", "eval", "--raw", "--no-warn-dirty", "--no-write-lock-file", installable, "--apply", extract_packages_expr()], config)
        raw_temp : String <- Posix.temporary_directory()
        +temp_dir : String <- Posix.absolute_path(raw_temp)
        cleanup : U32 <- Resources.defer_command(["rm", "-rf", "--", temp_dir])
        +lock_path : String = temp_dir ++ "/sup.lock"
        IO.print_err("> What upstream inputs have now...")
        prepare_upstream_lock(root, lock_path, inputs, config)
        up_raw : String <- nix_output_with_config(["nix", "eval", "--raw", "--no-warn-dirty", "--no-write-lock-file", "--reference-lock-file", lock_path, installable, "--apply", extract_packages_expr()], config)
        IO.print(format_sup_report(host, parse_tsv_entries(have_raw), parse_tsv_entries(up_raw), show_all))

def execute_sup_task(request: SupRequest) -> IO(Unit):
  match request:
    case RunSup{host, show_all, inputs}:
      do IO<Unit>:
        ctx : Context.TaskContext <- Context.task_context()
        run_sup(ctx, host, show_all, inputs)
