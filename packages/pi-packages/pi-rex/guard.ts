// Rex cleanup guard: Pi may close the sessions and tabs it created, and never renames any.
// Ownership comes only from creation results seen in this Pi session (or /rex own).

export type Owned = { sessions: Set<string>; windows: Set<string> };
export type Verdict = { block: true; reason: string } | undefined;

const ID = /^(session|window):[\w-]+$/;
const SESSION_IDS = /session:[\w-]+/g;
const WINDOW_IDS = /window:[\w-]+/g;
// Server methods reachable through `rex do`, `rex api call` and generic SDK tools.
const RENAME_METHOD = /\bset_(?:window_|block_)?label\b/;
const DESTROY_METHOD = /\bsession\.(?:destroy|close_window)\b|\bserver\.stop\b/;
const GLOBAL_WITH_VALUE = new Set(["-S", "--server", "-C", "--client", "--timeout", "--color"]);
const OPERATORS = new Set([";", "&&", "||", "|", "&", "(", ")", "$(", "`", "\n"]);

const RENAME =
  "pi-rex blocks renaming Rex sessions, tabs and panes. Name only what you create, when you create it (rex new LABEL, rex window new NAME, --label). Ask the user to rename existing ones.";
const NOT_OWNED =
  "pi-rex lets Pi kill only Rex sessions and close only tabs this Pi session created, by literal full ID (rex kill session:ID, rex window close window:ID or -s session:ID). Leave it, or ask the user; they can grant it with /rex own ID.";

/** Split a shell command into words and operators. Quotes are removed; `$` and backticks survive. */
function words(command: string): string[] {
  const out: string[] = [];
  let word = "";
  let quote = "";
  let started = false;
  const flush = () => {
    if (started) out.push(word);
    word = "";
    started = false;
  };
  for (let i = 0; i < command.length; i++) {
    const c = command[i]!;
    if (quote) {
      if (c === quote) quote = "";
      else word += c;
      continue;
    }
    if (c === "'" || c === '"') {
      quote = c;
      started = true;
      continue;
    }
    if (c === "\\" && i + 1 < command.length) {
      word += command[++i];
      started = true;
      continue;
    }
    const two = command.slice(i, i + 2);
    if (two === "&&" || two === "||" || two === "$(") {
      flush();
      out.push(two);
      i++;
      continue;
    }
    if (OPERATORS.has(c)) {
      flush();
      out.push(c);
      continue;
    }
    if (/\s/.test(c)) {
      flush();
      continue;
    }
    word += c;
    started = true;
  }
  flush();
  return out;
}

/** Each `rex` invocation in a shell command, as its arguments after global options. */
export function rexInvocations(command: string): string[][] {
  const tokens = words(command);
  const found: string[][] = [];
  for (let i = 0; i < tokens.length; i++) {
    // Any bare `rex` word counts, so prefixes (env, xargs, sudo) cannot hide a command.
    // A false match such as `grep rex file` only classifies as an unrelated command.
    if (tokens[i] !== "rex" && !tokens[i]!.endsWith("/rex")) continue;
    const args: string[] = [];
    let j = i + 1;
    while (j < tokens.length && !OPERATORS.has(tokens[j]!)) args.push(tokens[j++]!);
    found.push(stripGlobals(args));
    i = j;
  }
  return found;
}

function stripGlobals(args: string[]): string[] {
  let i = 0;
  while (i < args.length && args[i]!.startsWith("-")) {
    i += GLOBAL_WITH_VALUE.has(args[i]!) ? 2 : 1;
  }
  return args.slice(i);
}

/** Positional arguments and the value of `-s`/`--session`, skipping other options and their values. */
function operands(args: string[], valued: string[]) {
  const positional: string[] = [];
  let session: string | undefined;
  for (let i = 0; i < args.length; i++) {
    const arg = args[i]!;
    if (arg === "-s" || arg === "--session") session = args[++i];
    else if (arg.startsWith("--session=")) session = arg.slice(10);
    else if (valued.includes(arg)) i++;
    else if (!arg.startsWith("-")) positional.push(arg);
  }
  return { positional, session };
}

type Action =
  | { kind: "rename" }
  | { kind: "kill"; targets: string[] }
  | { kind: "close"; targets: string[]; session?: string }
  | { kind: "destroy" }
  | { kind: "create"; sessions: boolean }
  | { kind: "other" };

function classify(args: string[]): Action {
  const [a = "", b = ""] = args;
  if (a === "do" || a === "api") {
    const text = args.join(" ");
    if (RENAME_METHOD.test(text)) return { kind: "rename" };
    if (DESTROY_METHOD.test(text)) return { kind: "destroy" };
    return { kind: "other" };
  }
  if (a === "rename" || (b === "rename" && ["session", "window", "block"].includes(a))) {
    return { kind: "rename" };
  }
  if (a === "kill") return { kind: "kill", targets: operands(args.slice(1), []).positional };
  if (a === "session" && b === "kill") {
    return { kind: "kill", targets: operands(args.slice(2), []).positional };
  }
  if (a === "window" && b === "close") {
    const { positional, session } = operands(args.slice(2), []);
    return { kind: "close", targets: positional, session };
  }
  if (a === "server" && b === "stop") return { kind: "destroy" };
  if (a === "new" || (a === "session" && b === "new")) return { kind: "create", sessions: true };
  if (a === "window" && b === "new") return { kind: "create", sessions: false };
  // `rex run` opens a new tab unless told where to put the block.
  if (
    a === "run" &&
    !args.some((x) => /^(-b|--block|-w|--window|--split|-s|--session)(=|$)/.test(x))
  ) {
    return { kind: "create", sessions: false };
  }
  return { kind: "other" };
}

function checkTargets(action: Action, owned: Owned, current?: string): Verdict {
  if (action.kind === "rename") return { block: true, reason: RENAME };
  if (action.kind === "destroy") return { block: true, reason: NOT_OWNED };
  if (action.kind === "kill") {
    if (current && action.targets.includes(current)) {
      return { block: true, reason: "pi-rex refuses to kill the Rex session hosting this Pi." };
    }
    const ok = action.targets.length > 0 && action.targets.every((t) => owned.sessions.has(t));
    return ok ? undefined : { block: true, reason: NOT_OWNED };
  }
  if (action.kind === "close") {
    if (action.session && owned.sessions.has(action.session)) return undefined;
    const ok = action.targets.length > 0 && action.targets.every((t) => owned.windows.has(t));
    return ok ? undefined : { block: true, reason: NOT_OWNED };
  }
  return undefined;
}

/** Decide a bash command before it runs. */
export function checkBash(command: string, owned: Owned, current?: string): Verdict {
  for (const args of rexInvocations(command)) {
    const verdict = checkTargets(classify(args), owned, current);
    if (verdict) return verdict;
  }
  return undefined;
}

/**
 * A string field of a tool call's JSON arguments. Pi passes rex-sdk tools a flat object;
 * a missing, nested or repeated field is ambiguous and reads as absent, which refuses the call.
 */
function field(argsJson: string, name: "sessionId" | "windowId"): string | undefined {
  const matches = [...argsJson.matchAll(new RegExp(`"${name}":"([^"]*)"`, "g"))];
  return matches.length === 1 ? matches[0]![1] : undefined;
}

/** Decide a rex-sdk tool call (rex_*), given its arguments as JSON, before it runs. */
export function checkSdk(tool: string, argsJson: string, owned: Owned, current?: string): Verdict {
  if (/^rex_\w+_setLabel$/.test(tool) && tool !== "rex_clients_setLabel") {
    return { block: true, reason: RENAME };
  }
  if (tool === "rex_server_stop") return { block: true, reason: NOT_OWNED };
  if (tool === "rex_sessions_destroy") {
    const id = field(argsJson, "sessionId");
    return checkTargets({ kind: "kill", targets: id ? [id] : [] }, owned, current);
  }
  if (tool === "rex_windows_close") {
    const id = field(argsJson, "windowId");
    const session = field(argsJson, "sessionId");
    return checkTargets({ kind: "close", targets: id ? [id] : [], session }, owned);
  }
  if (/^rex_(blocks_callMethod|clients_(action|perform|key))$/.test(tool)) {
    if (RENAME_METHOD.test(argsJson)) return { block: true, reason: RENAME };
    if (DESTROY_METHOD.test(argsJson)) return { block: true, reason: NOT_OWNED };
  }
  return undefined;
}

export type Ids = { sessions: string[]; windows: string[] };

/** Every Rex session and window ID in some text. */
export function idsIn(text: string, sessions = true): Ids {
  return {
    sessions: sessions ? [...new Set(text.match(SESSION_IDS) ?? [])] : [],
    windows: [...new Set(text.match(WINDOW_IDS) ?? [])],
  };
}

/**
 * IDs a successful call created, or undefined when it created none Pi can attribute.
 * `command` is the Bash command for `bash` calls.
 */
export function created(tool: string, command: string, output: string): Ids | undefined {
  let sessions = false;
  if (tool === "bash") {
    const actions = rexInvocations(command).map(classify);
    // Any listing or capture in the same command could print unrelated IDs.
    if (!actions.length || actions.some((a) => a.kind !== "create")) return undefined;
    sessions = actions.some((a) => a.kind === "create" && a.sessions);
  } else if (tool === "rex_sessions_create") sessions = true;
  else if (tool !== "rex_windows_create") return undefined;
  const found = idsIn(output, sessions);
  return found.sessions.length || found.windows.length ? found : undefined;
}

export const isRexId = (value: string) => ID.test(value);
