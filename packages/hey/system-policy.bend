import Base
import ./posix.bend as Posix
import ./task-text.bend as Text

type DarwinPlan is Data:
  UserBuild{}
  PrebuiltSwitch{}
  PrebuiltCheck{}
  UpstreamAction{action: String}

def agent_mode(+agent: String, +pi: String, claude: String) -> Bool:
  Bool.or(String.eq(agent, "1"), Bool.or(String.eq(pi, "true"), String.eq(claude, "1")))

def rebuild_flags(agent: Bool) -> List<&2, String>:
  match agent:
    case True{}:
      ["--no-write-lock-file", "--show-trace"]
    case False{}:
      ["--no-write-lock-file"]

def passthrough_flag(arg: String) -> Bool:
  Text.task_text_contains(arg, ["--flake", "--no-flake", "-p", "--profile-name", "--rollback", "-G", "--switch-generation", "--list-generations", "--dry-run"])

def has_passthrough_flag(args: List<&2, String>) -> Bool:
  match args:
    case Nil{}:
      False{}
    case arg <> rest:
      Bool.or(passthrough_flag(arg), has_passthrough_flag(rest))

def plan_darwin_action_index(action: String, index: U32) -> DarwinPlan:
  match index:
    case 0:  # switch
      PrebuiltSwitch{}
    case 1:  # check
      PrebuiltCheck{}
    case 2:  # build
      UserBuild{}
    case index:
      UpstreamAction{action}

def plan_darwin_action(+action: String) -> DarwinPlan:
  plan_darwin_action_index(action, Text.task_text_find(action, ["switch", "check", "build"], 0))

def choose_darwin_plan(action: String, passthrough: Bool) -> DarwinPlan:
  match passthrough:
    case True{}:
      UpstreamAction{action}
    case False{}:
      plan_darwin_action(action)

def darwin_plan(action: String, args: List<&2, String>) -> DarwinPlan:
  choose_darwin_plan(action, has_passthrough_flag(args))

def escape_nix_interpolation(text: String) -> String:
  match text:
    case SNil{}:
      ""
    case SCon{Chr{36}, SCon{Chr{123}, rest}}:
      "\\${" ++ escape_nix_interpolation(rest)
    case SCon{head, rest}:
      SCon{head, escape_nix_interpolation(rest)}

def nix_string_literal(text: String) -> String:
  escape_nix_interpolation(String.quote(text))

def render_prebuilt_flake(derivation: String, path: String) -> String:
  "{\n  outputs = _: {\n    darwinConfigurations.hey.system = {\n      type = \"derivation\";\n      name = \"darwin-system\";\n      outputName = \"out\";\n      outputs = [ \"out\" ];\n      drvPath = builtins.storePath " ++ nix_string_literal(derivation) ++ ";\n      outPath = builtins.storePath " ++ nix_string_literal(path) ++ ";\n    };\n  };\n}\n"

def warning_if(condition: Bool, message: String) -> List<&2, String>:
  match condition:
    case True{}:
      [message]
    case False{}:
      []

# Half-percent thresholds avoid overflowing a full memory count times 100.
def rounded_percent_threshold(+total: U32, percent: U32) -> U32:
  +weight = (2 * percent - 1 : U32)
  (total / 200 * weight + (U32.mod(total, 200) * weight + 199) / 200 : U32)

def rounded_percent_search(fuel: Nat, +total: U32, +used: U32, +current: U32) -> U32:
  match fuel:
    case 0n:
      current
    case 1n+rest:
      +next = (current + 1 : U32)
      Bool.pick(U32, (used >= rounded_percent_threshold(total, next) : U32), rounded_percent_search(rest, total, used, next), current)

def swap_warning(total: U32, +used: U32) -> List<&2, String>:
  match total:
    case 0:
      []
    case +total:
      +percent = rounded_percent_search(100n, total, used, 0)
      warning_if((percent >= 85 : U32), "swap is " ++ U32.show(percent) ++ "% full (" ++ U32.show(used) ++ " MiB of " ++ U32.show(total) ++ " MiB)")

def available_warning(total: U32, +available: U32) -> List<&2, String>:
  match total:
    case 0:
      []
    case +total:
      warning_if((available < total / 10 + Bool.to_u32(U32.is_gt(U32.mod(total, 10), 0)) : U32), "only " ++ U32.show(available) ++ " MiB of " ++ U32.show(total) ++ " MiB memory is available")

def pressure_warning_high(level: U32, critical: Bool) -> List<&2, String>:
  match critical:
    case True{}:
      ["macOS reports CRITICAL memory pressure"]
    case False{}:
      warning_if((level >= 2 : U32), "macOS reports memory pressure (warn)")

def evaluator_warnings(evaluators: List<&2, String>) -> List<&2, String>:
  match evaluators:
    case Nil{}:
      []
    case +head <> +rest:
      (Nat.show(1n+List.length(&2, String, rest)) ++ " other full-system evaluation(s) running:") <> head <> rest

# Darwin's vm.swapusage total is swap allocated so far and grows on demand, so
# used/total sits near full on a healthy Mac. Only Linux has a fixed capacity.
def capacity_swap_warning(darwin: Bool, total: U32, +used: U32) -> List<&2, String>:
  match darwin:
    case True{}:
      []
    case False{}:
      swap_warning(total, used)

def memory_warnings(memory: Posix.SystemMemory, evaluators: List<&2, String>, darwin: Bool) -> List<&2, String>:
  match memory:
    case Posix.SystemMemory{+total, available, swap_total, swap_used, +level}:
      List.concat(&2, String, [capacity_swap_warning(darwin, swap_total, swap_used), available_warning(total, available), pressure_warning_high(level, (level >= 4 : U32)), evaluator_warnings(evaluators)])

def gib_text(+mib: U32) -> String:
  +tenths = (mib / 1024 * 10 + (U32.mod(mib, 1024) * 10 + 512) / 1024 : U32)
  U32.show((tenths / 10 : U32)) ++ "." ++ U32.show(U32.mod(tenths, 10))

def swap_usage_info(total: U32, +used: U32) -> List<&2, String>:
  match total:
    case 0:
      []
    case +total:
      ["hey re: swap: " ++ gib_text(used) ++ " of " ++ gib_text(total) ++ " GiB used"]

def swap_info(darwin: Bool, memory: Posix.SystemMemory) -> List<&2, String>:
  match darwin memory:
    case True{} Posix.SystemMemory{total, available, swap_total, swap_used, level}:
      swap_usage_info(swap_total, swap_used)
    case False{} memory:
      []

def bullet_lines(items: List<&2, String>) -> List<&2, String>:
  match items:
    case Nil{}:
      []
    case item <> rest:
      ("  - " ++ item) <> bullet_lines(rest)

def warning_block(warnings: List<&2, String>) -> List<&2, String>:
  match warnings:
    case Nil{}:
      []
    case head <> tail:
      List.concat(&2, String, [["hey re: warning: this machine is under memory pressure; evaluation may be slow:"], bullet_lines(head <> tail), ["hey re: continuing; stop other Nix evaluations or agent sessions if this drags on."]])

# Every stderr line the rebuild memory guard prints.
def memory_report(+memory: Posix.SystemMemory, evaluators: List<&2, String>, +darwin: Bool) -> List<&2, String>:
  List.concat(&2, String, [swap_info(darwin, memory), warning_block(memory_warnings(memory, evaluators, darwin))])
