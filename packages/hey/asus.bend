import Base
import ./cli/cli.bend as Cli
import ./os.bend as OS
import ./posix.bend as Posix
import ./task-text.bend as Text

type Request is Data:
  Status{}
  Level{code: String, label: String}
  Input{}
  Boost{}
  SetLevel{code: String, label: String, value: U32}
  Switch{code: U32}
  SetBoost{enabled: Bool}
  Recover{}

def spec() -> Cli.Item:
  Cli.sub("asus", "Control the ASUS XG32UCWMG over DisplayPort", [
    Cli.arg("[CONTROL]", "Read status or select a control", [Cli.one_of(["status", "brightness", "contrast", "input", "boost"]), Cli.default("status")]),
    Cli.arg("[VALUE]", "0-100, dp/hdmi1/hdmi2/usb-c, or on/off/recover (Boost briefly blanks the panel)", [])])

def source_request(index: U32) -> Cli.Dec(Request):
  match index:
    case 0:
      Cli.Dec.pure(Request, Switch{15})
    case 1:
      Cli.Dec.pure(Request, Switch{17})
    case 2:
      Cli.Dec.pure(Request, Switch{18})
    case 3:
      Cli.Dec.pure(Request, Switch{26})
    case _:
      Cli.fail(Request, "expected dp, hdmi1, hdmi2 or usb-c")

def boost_request(index: U32) -> Cli.Dec(Request):
  match index:
    case 0:
      Cli.Dec.pure(Request, SetBoost{False{}})
    case 1:
      Cli.Dec.pure(Request, SetBoost{True{}})
    case 2:
      Cli.Dec.pure(Request, Recover{})
    case _:
      Cli.fail(Request, "expected on, off or recover")

def valid_level(text: String, +n: U32) -> Bool:
  Bool.and(U32.is_le(n, 100), String.eq(U32.show(n), text))

def with_value(control: Request, value: Maybe<&2, String>) -> Cli.Dec(Request):
  match control value:
    case control None{}:
      Cli.Dec.pure(Request, control)
    case Level{code, label} Some{+text}:
      +n = Maybe.default(&2, U32, U32.read(text), 101)
      Bool.pick(Cli.Dec(Request), valid_level(text, n), Cli.Dec.pure(Request, SetLevel{code, label, n}), Cli.fail(Request, "expected a level from 0 to 100"))
    case Input{} Some{source}:
      source_request(Text.task_text_find(source, ["dp", "hdmi1", "hdmi2", "usb-c"], 0))
    case Boost{} Some{value}:
      boost_request(Text.task_text_find(value, ["off", "on", "recover"], 0))
    case _ _:
      Cli.fail(Request, "status takes no value")

def decode(+m: Cli.Matches) -> Cli.Dec(Request):
  do Cli.Dec<Request>:
    control : Request <- Cli.choose(Request, m, "control", [("status", Status{}), ("brightness", Level{"10", "Brightness"}), ("contrast", Level{"12", "Contrast"}), ("input", Input{}), ("boost", Boost{})])
    value : Maybe<&2, String> <- Cli.str_opt(m, "value")
    with_value(control, value)

# ddcutil mixes cache and lock diagnostics into stdout after hotplug.
def vcp_line(line: String) -> Bool:
  String.starts_with(line, "VCP ")

def fields(code: String, lines: List<&2, String>) -> IO(List<&2, String>):
  match lines:
    case [+line]:
      Bool.pick(IO(List<&2, String>), String.starts_with(line, "VCP " ++ code ++ " "), IO.pure(List<&2, String>, String.split(line, Chr{32})), IO.die(List<&2, String>, 1, "Wrong VCP reply"))
    case _:
      IO.die(List<&2, String>, 1, "Expected one VCP reply for " ++ code)

def read(+code: String) -> IO(List<&2, String>):
  do IO<List<&2, String>>:
    raw : String <- OS.output(["timeout", "10", "ddcutil", "--model", "XG32UCWMG", "getvcp", code, "--terse"])
    fields(code, List.filter(~String, ~vcp_line, String.split(raw, Chr{10})))

def write(code: String, n: U32, verify: Bool) -> IO(Unit):
  OS.checked(["timeout", "10", "ddcutil", "--model", "XG32UCWMG", "setvcp", code, U32.show(n), Bool.pick(String, verify, "--verify", "--noverify")])

def nibble(c: Char) -> IO(U32):
  +x = Char.to_u32(Char.to_lower(c))
  Bool.pick(IO(U32), Bool.and(U32.is_ge(x, 48), U32.is_le(x, 57)), IO.pure(U32, (x - 48 : U32)),
    Bool.pick(IO(U32), Bool.and(U32.is_ge(x, 97), U32.is_le(x, 102)), IO.pure(U32, (x - 87 : U32)), IO.die(U32, 1, "Invalid DDC hex digit")))

def byte(text: String) -> IO(U32):
  match text:
    case SCon{Chr{120}, SCon{a, SCon{b, SNil{}}}}:
      do IO<U32>:
        high : U32 <- nibble(a)
        low : U32 <- nibble(b)
        return (high * 16 + low : U32)
    case _:
      IO.die(U32, 1, "Invalid DDC byte")

def parse_input(parts: List<&2, String>) -> IO(U32):
  match parts:
    case [_, _, kind, source]:
      Bool.pick(IO(U32), String.eq(kind, "SNC"), byte(source), IO.die(U32, 1, "Invalid input type"))
    case _:
      IO.die(U32, 1, "Invalid input reply")

def input() -> IO(U32):
  do IO<U32>:
    parts : List<&2, String> <- read("60")
    parse_input(parts)

def input_name(n: U32) -> String:
  match n:
    case 15:
      "dp"
    case 17:
      "hdmi1"
    case 18:
      "hdmi2"
    case 26:
      "usb-c"
    case n:
      U32.hex(n)

def show_level(label: String, parts: List<&2, String>) -> IO(Unit):
  match parts:
    case [_, _, kind, +value, limit]:
      valid = valid_level(value, Maybe.default(&2, U32, U32.read(value), 101))
      Bool.pick(IO(Unit), Bool.and(valid, Bool.and(String.eq(kind, "C"), String.eq(limit, "100"))), IO.print(label ++ ": " ++ value), IO.die(Unit, 1, "Invalid monitor level"))
    case _:
      IO.die(Unit, 1, "Invalid level reply")

def level(code: String, label: String) -> IO(Unit):
  do IO<Unit>:
    parts : List<&2, String> <- read(code)
    show_level(label, parts)

# A game can select 1080p at native settings. Inspect the advertised modes.
type Panel is Data:
  Panel{description: String, mode: String}

def mode(native: Bool, fast: Bool) -> String:
  match native fast:
    case True{} False{}:
      "off"
    case False{} True{}:
      "on"
    case _ _:
      "unknown"

def panel_fields(parts: List<&2, String>) -> Panel:
  match parts:
    case [description, +modes]:
      Panel{description, mode(String.contains(modes, "3840x2160@"), String.contains(modes, "1920x1080@480."))}
    case _:
      Panel{"", "unknown"}

def output(result: OS.ProcessResult) -> String:
  match result:
    case OS.ProcessResult{0, text, _}:
      String.trim(text)
    case _:
      ""

def panel() -> IO(Panel):
  do IO<Panel>:
    screens : OS.ProcessResult <- OS.run(["timeout", "4", "hyprctl", "monitors", "-j"], True{})
    filter : String = "$screens[] | select(.model == \"XG32UCWMG\" and .dpmsStatus) | [\"XG32UCWMG \\(.name): \\(.width)×\\(.height) @ \\(((.refreshRate // 0) * 100 | round) / 100) Hz\", (.availableModes | join(\" \"))] | @tsv"
    info : OS.ProcessResult <- OS.run(["jq", "-nr", "--argjson", "screens", output(screens), filter], True{})
    return panel_fields(String.split(output(info), Chr{9}))

def current(panel: Panel) -> String:
  match panel:
    case Panel{_, value}:
      value

def wait_mode(fuel: Nat, +deadline: Nat, +target: String, done: Bool, expired: Bool) -> IO(Unit):
  match fuel done expired:
    case _ True{} _:
      IO.pure(Unit, Unit{})
    case 1n+rest False{} False{}:
      do IO<Unit>:
        OS.checked(["sleep", "0.5"])
        screen : Panel <- panel()
        now : Nat <- IO.now()
        wait_mode(rest, deadline, target, String.eq(current(screen), target), Nat.is_ge(now, deadline))
    case _ _ _:
      IO.die(Unit, 1, "Boost switch not confirmed. Check Gaming → Frame Rate Boost.")

# ASUS SetFrameRateBoost changes bit 8 of the shared FD word. Check support
# and agreement with the advertised mode before preserving all other flags.
def boost_word(parts: List<&2, String>, before: String) -> IO(U32):
  match parts:
    case [_, _, kind, mh, ml, sh, sl]:
      do IO<U32>:
        mask : U32 <- byte(mh)
        low_mask : U32 <- byte(ml)
        +high : U32 <- byte(sh)
        low : U32 <- byte(sl)
        observed : String = Bool.pick(String, U32.is_even(high), "off", "on")
        supported : Bool = Bool.and(String.eq(kind, "CNC"), Bool.not(U32.is_even(mask)))
        Bool.pick(IO(U32), Bool.and(supported, String.eq(before, observed)), IO.pure(U32, (U32.xor(high, 1) * 256 + low : U32)), IO.die(U32, 1, "Cannot confirm Boost state; no write sent."))
    case _:
      IO.die(U32, 1, "Invalid Boost reply")

def change(before: String, target: String) -> IO(Unit):
  do IO<Unit>:
    parts : List<&2, String> <- read("FD")
    word : U32 <- boost_word(parts, before)
    write("FD", word, False{})
    start : Nat <- IO.now()
    wait_mode(30n, Nat.add(start, 15000n), target, False{}, False{})

def recover(marker: String, manual: Bool, native: Bool, fast: Bool) -> IO(Unit):
  match manual native fast:
    case True{} True{} _:
      OS.checked(["rm", "-f", marker])
    case False{} _ True{}:
      do IO<Unit>:
        source : U32 <- input()
        Bool.pick(IO(Unit), U32.is_eq(source, 15), change("on", "off"), IO.pure(Unit, Unit{}))
    case _ _ _:
      IO.pure(Unit, Unit{})

def manage(request: Request, +before: String, +marker: String) -> IO(Unit):
  match request:
    case Recover{}:
      do IO<Unit>:
        manual : Bool <- Posix.path_exists(marker)
        recover(marker, manual, String.eq(before, "off"), String.eq(before, "on"))
    case SetBoost{+enabled}:
      do IO<Unit>:
        +target : String = Bool.pick(String, enabled, "on", "off")
        Bool.pick(IO(Unit), String.eq(before, target), IO.pure(Unit, Unit{}), change(before, target))
        OS.checked(Bool.pick(List<String>, enabled, ["touch", marker], ["rm", "-f", marker]))
        IO.print("Frame Rate Boost: " ++ target)
    case _:
      IO.print("Frame Rate Boost: " ++ before)

def show_input() -> IO(Unit):
  do IO<Unit>:
    source : U32 <- input()
    IO.print("Input: " ++ input_name(source))

def status(screen: Panel) -> IO(Unit):
  match screen:
    case Panel{description, state}:
      do IO<Unit>:
        IO.print(description ++ "\nFrame Rate Boost: " ++ state)
        level("10", "Brightness")
        level("12", "Contrast")
        show_input()

def execute(request: Request) -> IO(Unit):
  match request:
    case Status{}:
      do IO<Unit>:
        screen : Panel <- panel()
        status(screen)
    case Input{}:
      show_input()
    case Switch{+code}:
      do IO<Unit>:
        write("60", code, False{})
        IO.print("Requested input: " ++ input_name(code) ++ ". Switching away can disconnect DDC.")
    case Level{code, label}:
      level(code, label)
    case SetLevel{+code, label, n}:
      do IO<Unit>:
        write(code, n, True{})
        level(code, label)
    case request:
      do IO<Unit>:
        runtime : String <- OS.required_environment("XDG_RUNTIME_DIR")
        session : String <- OS.required_environment("HYPRLAND_INSTANCE_SIGNATURE")
        screen : Panel <- panel()
        manage(request, current(screen), runtime ++ "/asus-boost-" ++ session ++ ".manual")
