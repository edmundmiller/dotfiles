import Base
import ./os.bend as OS
import ./posix.bend as Posix
import ./system-guards.bend as Guards
import ./task-text.bend as Text

type UpdateRequest is Data:
  UpdateAllInputs{}
  UpdateLiteralInputs{inputs: List<&2, String>}
  UpdateMatchingInputs{patterns: List<&2, String>}
  OverrideInputs{specs: List<&2, String>}
  InvalidUpdateRequest{}

type UpdateParseState is Data:
  ParseUpdateOptions{override: Bool, items: List<&2, String>}
  ParseUpdatePositional{override: Bool, items: List<&2, String>}
  BadUpdateOptions{}

type OverrideSpec is Data:
  UriOverride{name: String, uri: String}
  RevOverride{name: String, rev: String}
  BadOverride{}

type ResolvedOverrides is Data:
  ResolvedOverrides{flake_text: String, flake_changed: Bool, nix_args: List<&2, String>}

type ScopedReplace is Data:
  ScopedReplace{text: String, replaced: Bool}

type TabPair is Data:
  TabPair{left: String, right: String}

def char_is_wildcard(ch: Char) -> Bool:
  match ch:
    case Chr{42}:
      True{}
    case Chr{63}:
      True{}
    case ch:
      False{}

def string_has_wildcard(text: String) -> Bool:
  match text:
    case SNil{}:
      False{}
    case SCon{head, rest}:
      Bool.or(char_is_wildcard(head), string_has_wildcard(rest))

def is_pattern_argument(text: String) -> Bool:
  match text:
    case SCon{Chr{33}, rest}:
      True{}
    case text:
      string_has_wildcard(text)

def any_pattern_argument(items: List<&2, String>) -> Bool:
  match items:
    case Nil{}:
      False{}
    case +item <> rest:
      Bool.or(is_pattern_argument(item), any_pattern_argument(rest))

def bare_negation(text: String) -> Bool:
  String.eq(text, "!")

def classify_positional(value: String, invalid: Bool, override: Bool, items: List<&2, String>) -> UpdateParseState:
  match invalid:
    case True{}:
      BadUpdateOptions{}
    case False{}:
      ParseUpdateOptions{override, value <> items}

def step_positional_value(value: String, override: Bool, items: List<&2, String>) -> UpdateParseState:
  match value:
    case "!":
      BadUpdateOptions{}
    case value:
      ParseUpdatePositional{override, value <> items}

def step_option_value(+value: String, override: Bool, items: List<&2, String>) -> UpdateParseState:
  match value:
    case "-o":
      ParseUpdateOptions{True{}, items}
    case "--override":
      ParseUpdateOptions{True{}, items}
    case "--":
      ParseUpdatePositional{override, items}
    case +other:
      classify_positional(other, Bool.or(String.starts_with(other, "-"), bare_negation(other)), override, items)

def step_update_arg(state: UpdateParseState, value: String) -> UpdateParseState:
  match state:
    case BadUpdateOptions{}:
      BadUpdateOptions{}
    case ParseUpdatePositional{override, items}:
      step_positional_value(value, override, items)
    case ParseUpdateOptions{override, items}:
      step_option_value(value, override, items)

def parse_update_loop(args: List<&2, String>, state: UpdateParseState) -> UpdateParseState:
  match args:
    case Nil{}:
      state
    case head <> rest:
      parse_update_loop(rest, step_update_arg(state, head))

def finalize_non_override(items: List<&2, String>, patterned: Bool) -> UpdateRequest:
  match items patterned:
    case Nil{} patterned:
      UpdateAllInputs{}
    case items True{}:
      UpdateMatchingInputs{items}
    case items False{}:
      UpdateLiteralInputs{items}

def finalize_override(items: List<&2, String>) -> UpdateRequest:
  match items:
    case Nil{}:
      InvalidUpdateRequest{}
    case items:
      OverrideInputs{items}

def finalize_update_state(state: UpdateParseState) -> UpdateRequest:
  match state:
    case BadUpdateOptions{}:
      InvalidUpdateRequest{}
    case ParseUpdateOptions{True{}, reversed}:
      finalize_override(List.reverse(&2, String, reversed))
    case ParseUpdatePositional{True{}, reversed}:
      finalize_override(List.reverse(&2, String, reversed))
    case ParseUpdateOptions{False{}, reversed}:
      +items = List.reverse(&2, String, reversed)
      finalize_non_override(items, any_pattern_argument(items))
    case ParseUpdatePositional{False{}, reversed}:
      +items = List.reverse(&2, String, reversed)
      finalize_non_override(items, any_pattern_argument(items))

def parse_update_request(args: List<&2, String>) -> UpdateRequest:
  finalize_update_state(parse_update_loop(args, ParseUpdateOptions{False{}, []}))

def contains_string(items: List<&2, String>, +target: String) -> Bool:
  match items:
    case Nil{}:
      False{}
    case +head <> rest:
      Bool.or(String.eq(head, target), contains_string(rest, target))

def insert_unique_if(present: Bool, item: String, items: List<&2, String>) -> List<&2, String>:
  match present:
    case True{}:
      items
    case False{}:
      List.append(&2, String, items, [item])

def insert_unique_string(+item: String, +items: List<&2, String>) -> List<&2, String>:
  insert_unique_if(contains_string(items, item), item, items)

def merge_unique_strings(source: List<&2, String>, acc: List<&2, String>) -> List<&2, String>:
  match source:
    case Nil{}:
      acc
    case head <> rest:
      merge_unique_strings(rest, insert_unique_string(head, acc))

def epsilon_closure(pattern: String) -> List<&2, String>:
  match pattern:
    case SCon{Chr{42}, +rest}:
      insert_unique_string(SCon{Chr{42}, rest}, epsilon_closure(rest))
    case pattern:
      [pattern]

def advance_char_match(matched: Bool, rest: String) -> List<&2, String>:
  match matched:
    case True{}:
      epsilon_closure(rest)
    case False{}:
      []

def step_glob_state(state: String, ch: Char) -> List<&2, String>:
  match state:
    case SNil{}:
      []
    case SCon{Chr{42}, +rest}:
      epsilon_closure(SCon{Chr{42}, rest})
    case SCon{Chr{63}, rest}:
      epsilon_closure(rest)
    case SCon{expected, rest}:
      advance_char_match(Char.is_eq(expected, ch), rest)

def step_glob_states(states: List<&2, String>, +ch: Char, acc: List<&2, String>) -> List<&2, String>:
  match states:
    case Nil{}:
      acc
    case state <> rest:
      step_glob_states(rest, ch, merge_unique_strings(step_glob_state(state, ch), acc))

def run_glob_nfa(text: String, states: List<&2, String>) -> Bool:
  match text:
    case SNil{}:
      contains_string(states, "")
    case SCon{+ch, rest}:
      run_glob_nfa(rest, step_glob_states(states, ch, []))

def glob_matches(pattern: String, text: String) -> Bool:
  run_glob_nfa(text, epsilon_closure(pattern))

def exclude_if(matched: Bool, item: String, tail: List<&2, String>) -> List<&2, String>:
  match matched:
    case True{}:
      tail
    case False{}:
      item <> tail

def filter_not_matching(items: List<&2, String>, +pattern: String) -> List<&2, String>:
  match items:
    case Nil{}:
      []
    case +item <> rest:
      exclude_if(glob_matches(pattern, item), item, filter_not_matching(rest, pattern))

def include_unique_if(matched: Bool, item: String, selected: List<&2, String>) -> List<&2, String>:
  match matched:
    case True{}:
      insert_unique_string(item, selected)
    case False{}:
      selected

def collect_matching(all_inputs: List<&2, String>, +pattern: String, selected: List<&2, String>) -> List<&2, String>:
  match all_inputs:
    case Nil{}:
      selected
    case +item <> rest:
      next = include_unique_if(glob_matches(pattern, item), item, selected)
      collect_matching(rest, pattern, next)

def choose_unmatched(matches: List<&2, String>, pattern: String, fallback: Maybe<&2, String>) -> Maybe<&2, String>:
  match matches:
    case Nil{}:
      Some{pattern}
    case matches:
      fallback

def check_one_positive(pattern: String, +all_inputs: List<&2, String>, fallback: Maybe<&2, String>) -> Maybe<&2, String>:
  match pattern:
    case SCon{Chr{33}, inner}:
      fallback
    case +pos:
      choose_unmatched(collect_matching(all_inputs, pos, []), pos, fallback)

def first_unmatched_positive(patterns: List<&2, String>, +all_inputs: List<&2, String>) -> Maybe<&2, String>:
  match patterns:
    case Nil{}:
      None{}
    case pattern <> rest:
      check_one_positive(pattern, all_inputs, first_unmatched_positive(rest, all_inputs))

def apply_input_pattern(+all_inputs: List<&2, String>, selected: List<&2, String>, pattern: String) -> List<&2, String>:
  match pattern:
    case SCon{Chr{33}, inner}:
      filter_not_matching(selected, inner)
    case pattern:
      collect_matching(all_inputs, pattern, selected)

def apply_input_patterns(patterns: List<&2, String>, +all_inputs: List<&2, String>, selected: List<&2, String>) -> List<&2, String>:
  match patterns:
    case Nil{}:
      selected
    case pattern <> rest:
      apply_input_patterns(rest, all_inputs, apply_input_pattern(all_inputs, selected, pattern))

def select_matching_inputs(+all_inputs: List<&2, String>, patterns: List<&2, String>) -> List<&2, String>:
  match patterns:
    case Nil{}:
      []
    case SCon{Chr{33}, inner} <> rest:
      apply_input_patterns(SCon{Chr{33}, inner} <> rest, all_inputs, all_inputs)
    case patterns:
      apply_input_patterns(patterns, all_inputs, [])

def include_trimmed_line(line: String, lines: List<&2, String>) -> List<&2, String>:
  match line:
    case SNil{}:
      lines
    case line:
      line <> lines

def append_nonempty_line(reversed: String, lines: List<&2, String>) -> List<&2, String>:
  include_trimmed_line(String.trim(String.reverse(reversed)), lines)

def include_raw_line(line: String, lines: List<&2, String>) -> List<&2, String>:
  match line:
    case SNil{}:
      lines
    case line:
      line <> lines

def split_raw_lines_loop(text: String, current: String, lines: List<&2, String>) -> List<&2, String>:
  match text:
    case SNil{}:
      List.reverse(&2, String, include_raw_line(String.reverse(current), lines))
    case SCon{Chr{10}, rest}:
      split_raw_lines_loop(rest, "", include_raw_line(String.reverse(current), lines))
    case SCon{head, rest}:
      split_raw_lines_loop(rest, SCon{head, current}, lines)

def split_all_lines_loop(text: String, current: String, lines: List<&2, String>) -> List<&2, String>:
  match text:
    case SNil{}:
      List.reverse(&2, String, String.reverse(current) <> lines)
    case SCon{Chr{10}, rest}:
      split_all_lines_loop(rest, "", String.reverse(current) <> lines)
    case SCon{head, rest}:
      split_all_lines_loop(rest, SCon{head, current}, lines)

def join_all_lines(lines: List<&2, String>) -> String:
  match lines:
    case Nil{}:
      ""
    case single <> Nil{}:
      single
    case head <> rest:
      Text.concat_task_text([head, "\n", join_all_lines(rest)])

def split_lines_loop(text: String, current: String, lines: List<&2, String>) -> List<&2, String>:
  match text:
    case SNil{}:
      List.reverse(&2, String, append_nonempty_line(current, lines))
    case SCon{Chr{10}, rest}:
      split_lines_loop(rest, "", append_nonempty_line(current, lines))
    case SCon{head, rest}:
      split_lines_loop(rest, SCon{head, current}, lines)

def nonempty_lines(text: String) -> List<&2, String>:
  split_lines_loop(text, "", [])

def root_flake_inputs(+root: String) -> IO(List<&2, String>):
  do IO<List<&2, String>>:
    Guards.check_flake_lock(root)
    out : String <- OS.output(["jq", "-er", ".nodes[.root].inputs | keys[]", root ++ "/flake.lock"])
    return nonempty_lines(out)

def require_matched_inputs(unmatched: Maybe<&2, String>, matched: List<&2, String>) -> IO(List<&2, String>):
  match unmatched matched:
    case Some{pattern} matched:
      IO.die(List<&2, String>, 1, "hey: no matching flake inputs: " ++ pattern)
    case None{} Nil{}:
      IO.die(List<&2, String>, 1, "hey: no matching flake inputs")
    case None{} matched:
      IO.pure(List<&2, String>, matched)

def resolve_requested_if(patterned: Bool, root: String, +specs: List<&2, String>) -> IO(List<&2, String>):
  match patterned:
    case False{}:
      IO.pure(List<&2, String>, specs)
    case True{}:
      do IO<List<&2, String>>:
        +all_inputs : List<&2, String> <- root_flake_inputs(root)
        require_matched_inputs(first_unmatched_positive(specs, all_inputs), select_matching_inputs(all_inputs, specs))

def resolve_requested_inputs(root: String, +specs: List<&2, String>) -> IO(List<&2, String>):
  resolve_requested_if(any_pattern_argument(specs), root, specs)

def print_selected_inputs(inputs: List<&2, String>) -> IO(Unit):
  match inputs:
    case Nil{}:
      IO.pure(Unit, Unit{})
    case name <> rest:
      do IO<Unit>:
        IO.print("  - " ++ name)
        print_selected_inputs(rest)

def run_nix_with_config(argv: List<&2, String>, config: String) -> IO(Unit):
  match config:
    case SNil{}:
      OS.checked(OS.linear_arguments(argv))
    case config:
      do IO<Unit>:
        result : OS.ProcessResult <- OS.run_with_environment(OS.linear_arguments(argv), False{}, "NIX_CONFIG", config)
        OS.check(result)

def run_nix_result_with_config(argv: List<&2, String>, config: String) -> IO(OS.ProcessResult):
  match config:
    case SNil{}:
      OS.run(OS.linear_arguments(argv), False{})
    case config:
      OS.run_with_environment(OS.linear_arguments(argv), False{}, "NIX_CONFIG", config)

def update_matched_inputs(+root: String, patterns: List<&2, String>) -> IO(Unit):
  do IO<Unit>:
    +selected : List<&2, String> <- resolve_requested_inputs(root, patterns)
    IO.print("> Updating matching inputs:")
    print_selected_inputs(selected)
    Posix.change_directory(root)
    config : String <- Guards.authenticated_nix_config()
    run_nix_with_config(List.append(&2, String, ["nix", "flake", "update"], selected), config)

def valid_input_name_char(+ch: Char) -> Bool:
  +value : U32 = Char.to_u32(ch)
  Bool.or(Bool.or(Bool.and(U32.is_le(48, value), U32.is_le(value, 57)), Bool.and(U32.is_le(65, value), U32.is_le(value, 90))), Bool.or(Bool.and(U32.is_le(97, value), U32.is_le(value, 122)), Bool.or(Char.is_eq(ch, '.'), Bool.or(Char.is_eq(ch, '_'), Char.is_eq(ch, '-')))))

def valid_input_name_chars(text: String) -> Bool:
  match text:
    case SNil{}:
      True{}
    case SCon{head, rest}:
      Bool.and(valid_input_name_char(head), valid_input_name_chars(rest))

def valid_input_name(text: String) -> Bool:
  match text:
    case SNil{}:
      False{}
    case SCon{head, rest}:
      valid_input_name_chars(SCon{head, rest})

def build_override_if(valid: Bool, name: String, value: String, delimiter: U32) -> OverrideSpec:
  match valid delimiter:
    case False{} delimiter:
      BadOverride{}
    case True{} 61:
      UriOverride{name, value}
    case True{} 64:
      RevOverride{name, value}
    case True{} delimiter:
      BadOverride{}

def build_override_spec(+name: String, +value: String, delimiter: U32) -> OverrideSpec:
  build_override_if(Bool.and(valid_input_name(name), Bool.not(String.eq(value, ""))), name, value, delimiter)

def scan_override_spec(text: String, prefix: String) -> OverrideSpec:
  match text:
    case SNil{}:
      BadOverride{}
    case SCon{Chr{61}, rest}:
      build_override_spec(String.reverse(prefix), rest, 61)
    case SCon{Chr{64}, rest}:
      build_override_spec(String.reverse(prefix), rest, 64)
    case SCon{head, rest}:
      scan_override_spec(rest, SCon{head, prefix})

def split_tab_pair_loop(text: String, left: String) -> TabPair:
  match text:
    case SNil{}:
      TabPair{String.reverse(left), ""}
    case SCon{Chr{9}, rest}:
      TabPair{String.reverse(left), rest}
    case SCon{head, rest}:
      split_tab_pair_loop(rest, SCon{head, left})

def split_tab_pair(text: String) -> TabPair:
  split_tab_pair_loop(text, "")

def starts_input_block(+trimmed: String, +name: String) -> Bool:
  +quoted = Text.concat_task_text(["\"", name, "\""])
  named = Bool.or(String.starts_with(trimmed, name ++ " ="), Bool.or(String.starts_with(trimmed, name ++ "="), Bool.or(String.starts_with(trimmed, quoted ++ " ="), String.starts_with(trimmed, quoted ++ "="))))
  Bool.and(named, String.contains(trimmed, "{"))

def starts_direct_url(+trimmed: String, +name: String) -> Bool:
  quoted = Text.concat_task_text(["\"", name, "\""])
  Bool.or(String.starts_with(trimmed, name ++ ".url"), String.starts_with(trimmed, quoted ++ ".url"))

def ends_input_block(trimmed: String) -> Bool:
  String.starts_with(trimmed, "};")

type ScopedScanState is Data:
  ScopedScanState{in_block: Bool, replaced: Bool, reversed_lines: List<&2, String>}

def step_in_block(has_old: Bool, closes: Bool, +line: String, reversed: List<&2, String>, old_quoted: String, new_quoted: String) -> ScopedScanState:
  match has_old closes:
    case True{} closes:
      ScopedScanState{False{}, True{}, Text.replace_task_text(line, old_quoted, new_quoted) <> reversed}
    case False{} True{}:
      ScopedScanState{False{}, False{}, line <> reversed}
    case False{} False{}:
      ScopedScanState{True{}, False{}, line <> reversed}

def step_out_block(direct_hit: Bool, block_start: Bool, has_old: Bool, +line: String, reversed: List<&2, String>, old_quoted: String, new_quoted: String) -> ScopedScanState:
  match direct_hit block_start has_old:
    case True{} block_start True{}:
      ScopedScanState{False{}, True{}, Text.replace_task_text(line, old_quoted, new_quoted) <> reversed}
    case direct_hit True{} True{}:
      ScopedScanState{False{}, True{}, Text.replace_task_text(line, old_quoted, new_quoted) <> reversed}
    case direct_hit True{} False{}:
      ScopedScanState{True{}, False{}, line <> reversed}
    case direct_hit False{} has_old:
      ScopedScanState{False{}, False{}, line <> reversed}

def step_scoped_line(state: ScopedScanState, +line: String, +name: String, +old_quoted: String, new_quoted: String) -> ScopedScanState:
  match state:
    case ScopedScanState{in_block, True{}, reversed}:
      ScopedScanState{False{}, True{}, line <> reversed}
    case ScopedScanState{True{}, False{}, reversed}:
      +trimmed = String.trim_start(line)
      step_in_block(String.contains(line, old_quoted), ends_input_block(trimmed), line, reversed, old_quoted, new_quoted)
    case ScopedScanState{False{}, False{}, reversed}:
      +trimmed = String.trim_start(line)
      step_out_block(starts_direct_url(trimmed, name), starts_input_block(trimmed, name), String.contains(line, old_quoted), line, reversed, old_quoted, new_quoted)

def scan_scoped_lines(lines: List<&2, String>, +name: String, +old_quoted: String, +new_quoted: String, state: ScopedScanState) -> ScopedScanState:
  match lines:
    case Nil{}:
      state
    case line <> rest:
      scan_scoped_lines(rest, name, old_quoted, new_quoted, step_scoped_line(state, line, name, old_quoted, new_quoted))

def finish_scoped_replace(state: ScopedScanState) -> ScopedReplace:
  match state:
    case ScopedScanState{in_block, replaced, reversed}:
      ScopedReplace{join_all_lines(List.reverse(&2, String, reversed)), replaced}

def replace_scoped_input_url(flake_text: String, name: String, old_quoted: String, new_quoted: String) -> ScopedReplace:
  all_lines = split_all_lines_loop(flake_text, "", [])
  finish_scoped_replace(scan_scoped_lines(all_lines, name, old_quoted, new_quoted, ScopedScanState{False{}, False{}, []}))

def apply_scoped_outcome(outcome: ScopedReplace, old_changed: Bool, name: String, target_uri: String, args: List<&2, String>) -> ResolvedOverrides:
  match outcome:
    case ScopedReplace{updated_text, True{}}:
      ResolvedOverrides{updated_text, True{}, List.append(&2, String, args, [name])}
    case ScopedReplace{unchanged_text, False{}}:
      ResolvedOverrides{unchanged_text, old_changed, List.append(&2, String, args, ["--override-input", name, target_uri])}

def apply_inline_if_pinned(has_pin: Bool, flake_text: String, old_changed: Bool, +name: String, +target_uri: String, old_uri: String, args: List<&2, String>) -> ResolvedOverrides:
  match has_pin:
    case False{}:
      ResolvedOverrides{flake_text, old_changed, List.append(&2, String, args, ["--override-input", name, target_uri])}
    case True{}:
      old_quoted = Text.concat_task_text(["\"", old_uri, "\""])
      new_quoted = Text.concat_task_text(["\"", target_uri, "\""])
      apply_scoped_outcome(replace_scoped_input_url(flake_text, name, old_quoted, new_quoted), old_changed, name, target_uri, args)

def apply_rev_pair(flake_text: String, old_changed: Bool, name: String, args: List<&2, String>, pair: TabPair) -> ResolvedOverrides:
  match pair:
    case TabPair{target_uri, +old_uri}:
      apply_inline_if_pinned(Bool.not(String.eq(old_uri, "")), flake_text, old_changed, name, target_uri, old_uri, args)

def rev_override_jq_query() -> String:
  ".nodes[.nodes[.root].inputs[$name]] as $n | select($n != null) | ($n.original // {}) as $o | if $o.type == \"indirect\" and ($o.id // \"\") != \"\" then \"\\($o.id)/\\($rev)\\t\" elif ($o.type // \"\") != \"\" and ($o.owner // \"\") != \"\" and ($o.repo // \"\") != \"\" then (if ($o.dir // \"\") != \"\" then \"?dir=\\($o.dir)\" else \"\" end) as $dir | (if ($o.rev // \"\") != \"\" then $o.rev elif (($o.ref // \"\") | test(\"^[vV]?[0-9]\")) then $o.ref else \"\" end) as $pin | \"\\($o.type):\\($o.owner)/\\($o.repo)/\\($rev)\\($dir)\\t\" + (if $pin != \"\" then \"\\($o.type):\\($o.owner)/\\($o.repo)/\\($pin)\\($dir)\" else \"\" end) else empty end"

def finish_rev_query(result: OS.ProcessResult, flake_text: String, changed: Bool, +name: String, args: List<&2, String>) -> IO(ResolvedOverrides):
  match result:
    case OS.ProcessResult{0, out, err}:
      IO.pure(ResolvedOverrides, apply_rev_pair(flake_text, changed, name, args, split_tab_pair(String.trim(out))))
    case result:
      IO.die(ResolvedOverrides, 1, "hey: cannot resolve flake input for @rev override: " ++ name)

def resolve_rev_override(root: String, +name: String, rev: String, state: ResolvedOverrides) -> IO(ResolvedOverrides):
  match state:
    case ResolvedOverrides{flake_text, changed, args}:
      do IO<ResolvedOverrides>:
        result : OS.ProcessResult <- OS.run(["jq", "-er", "--arg", "name", name, "--arg", "rev", rev, rev_override_jq_query(), root ++ "/flake.lock"], True{})
        finish_rev_query(result, flake_text, changed, name, args)

def resolve_one_override(root: String, raw: String, spec: OverrideSpec, state: ResolvedOverrides) -> IO(ResolvedOverrides):
  match spec state:
    case BadOverride{} state:
      IO.die(ResolvedOverrides, 2, "Malformed input spec: " ++ raw)
    case UriOverride{name, uri} ResolvedOverrides{flake_text, changed, args}:
      IO.pure(ResolvedOverrides, ResolvedOverrides{flake_text, changed, List.append(&2, String, args, ["--override-input", name, uri])})
    case RevOverride{name, rev} state:
      resolve_rev_override(root, name, rev, state)

def resolve_all_overrides(+root: String, specs: List<&2, String>, state: ResolvedOverrides) -> IO(ResolvedOverrides):
  match specs:
    case Nil{}:
      IO.pure(ResolvedOverrides, state)
    case +raw <> rest:
      do IO<ResolvedOverrides>:
        next : ResolvedOverrides <- resolve_one_override(root, raw, scan_override_spec(raw, ""), state)
        resolve_all_overrides(root, rest, next)

def write_flake_if_changed(changed: Bool, path: String, text: String) -> IO(Unit):
  match changed:
    case True{}:
      Posix.write_text(path, text)
    case False{}:
      IO.pure(Unit, Unit{})

def finish_override_update(result: OS.ProcessResult, changed: Bool, flake_path: String, original_text: String) -> IO(Unit):
  match result changed:
    case OS.ProcessResult{0, out, err} changed:
      IO.pure(Unit, Unit{})
    case OS.ProcessResult{status, out, err} True{}:
      do IO<Unit>:
        Posix.write_text(flake_path, original_text)
        IO.die(Unit, status, err)
    case OS.ProcessResult{status, out, err} False{}:
      IO.die(Unit, status, err)

def run_resolved_overrides(+root: String, original_text: String, resolved: ResolvedOverrides) -> IO(Unit):
  match resolved:
    case ResolvedOverrides{next_text, +changed, nix_args}:
      do IO<Unit>:
        +flake_path : String = root ++ "/flake.nix"
        write_flake_if_changed(changed, flake_path, next_text)
        Posix.change_directory(root)
        config : String <- Guards.authenticated_nix_config()
        result : OS.ProcessResult <- run_nix_result_with_config(List.append(&2, String, ["nix", "flake", "update", "--refresh"], nix_args), config)
        finish_override_update(result, changed, flake_path, original_text)

def execute_override_inputs(+root: String, specs: List<&2, String>) -> IO(Unit):
  do IO<Unit>:
    Guards.check_flake_lock(root)
    +flake_text : String <- Posix.read_text(root ++ "/flake.nix")
    resolved : ResolvedOverrides <- resolve_all_overrides(root, specs, ResolvedOverrides{flake_text, False{}, []})
    run_resolved_overrides(root, flake_text, resolved)
