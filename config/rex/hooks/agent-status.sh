#!/bin/sh
# Report agent state as an OSC 7501 program status to Rex or native Herdr
# (no-op in other terminals).
# Usage: agent-status.sh AGENT STATE [MESSAGE]
# Hooks run without a controlling terminal, so find the pane's tty by walking
# up the process tree.
[ -n "$REX_BLOCK" ] || [ -n "$HC_TERMINAL_ID" ] || exit 0
agent=$1 state=$2 msg=${3:-}

# Rex mobile lists a tab by its label, else by its terminal title, which Claude
# prefixes with a spinning ◐/◑ or ✳. When Claude finishes a turn, name a tab that
# still has a default label (or one set here) after Claude's task title.
if [ "$agent" = claude ] && [ "$state" = done ] && [ -n "$REX_BLOCK" ] &&
  [ ! -t 0 ] && command -v rex >/dev/null 2>&1; then
  transcript=$(sed -n 's/.*"transcript_path" *: *"\([^"]*\)".*/\1/p' | head -n 1)
  if [ -f "$transcript" ]; then
    titles=$(grep -oE '"(customTitle|aiTitle)": *"[^"]*"' "$transcript" |
      sed 's/^"[A-Za-z]*": *"//; s/"$//')
    title=$(grep -oE '"customTitle": *"[^"]*"' "$transcript" | tail -n 1)
    [ -n "$title" ] || title=$(grep -oE '"aiTitle": *"[^"]*"' "$transcript" | tail -n 1)
    title=$(printf '%s' "$title" | sed 's/^"[A-Za-z]*": *"//; s/"$//' | tr -d '\000-\037\177')
    label=$(rex window inspect --json 2>/dev/null |
      sed -n 's/^  "label": "\(.*\)",\{0,1\}$/\1/p' | head -n 1)
    if [ -n "$title" ] && [ "$label" != "$title" ] && {
      [ -z "$label" ] || printf '%s\n' "$label" | grep -Eq '^Window [0-9a-f]+$' ||
        printf '%s\n' "$titles" | grep -Fxq -- "$label"
    }; then
      rex window rename -- "$title" >/dev/null 2>&1
    fi
  fi
fi
pid=$$
tty=
while [ -n "$pid" ] && [ "$pid" -gt 1 ] 2>/dev/null; do
  t=$(ps -o tty= -p "$pid" 2>/dev/null | tr -d ' ')
  case $t in
    '' | '?' | '??') ;;
    *) tty=/dev/$t; break ;;
  esac
  pid=$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ')
done
[ -w "$tty" ] || exit 0
extra=
case $state in
  blocked) extra=":kind=permission" ;;
esac
if [ -n "$msg" ]; then
  extra="$extra:msg=$(printf '%s' "$msg" | base64 | tr -d '\n')"
fi
printf '\033]7501;state=%s:app=%s%s\033\\' "$state" "$agent" "$extra" >"$tty" 2>/dev/null
exit 0
