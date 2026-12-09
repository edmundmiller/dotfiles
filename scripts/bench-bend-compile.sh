#!/usr/bin/env bash
# Compile one native Hey controller with Bend; report compile time and peak memory.
# Usage: scripts/bench-bend-compile.sh [ENTRYPOINT]   (default task-main.bend)
# Prints bend_peak_mib=<n> for `hey bench`; the runner times the whole command.
# Measures the real compiler behind the bend wrapper: the macOS wrapper runs it
# under flock, and /usr/bin/time would report flock's footprint instead.
# Run it as an exclusive `hey bench` case so no other compile competes.
set -euo pipefail
entry=${1:-task-main.bend}
root=$(cd "$(dirname "$0")/.." && pwd)
wrapper=$(command -v bend)
bend=${BENCH_BEND:-$(dirname "$(realpath "$wrapper")")/../libexec/bend}
[[ -x $bend ]] || bend=$wrapper
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Same stack budget as packages/hey/build.
stack_kib=$(ulimit -Hs)
if [[ $stack_kib == unlimited ]] || ((stack_kib > 65536)); then
  stack_kib=65536
fi
ulimit -s "$stack_kib"
export BEND_NO_TELEMETRY=1 BUN_JSC_maxPerThreadStackUsage=33554432

case $(uname -s) in
  Darwin)
    # Footprint counts compressed and swapped pages; RSS hides them on macOS.
    /usr/bin/time -l "$bend" "$root/packages/hey/$entry" -o "$work/out.c" \
      >"$work/log" 2>"$work/time" || { cat "$work/log" "$work/time" >&2; exit 1; }
    peak_bytes=$(awk '/peak memory footprint/ {print $1}' "$work/time")
    ;;
  *)
    /usr/bin/env time -f '%M' -o "$work/time" "$bend" "$root/packages/hey/$entry" -o "$work/out.c" \
      >"$work/log" 2>&1 || { cat "$work/log" >&2; exit 1; }
    peak_bytes=$(( $(tail -1 "$work/time") * 1024 ))
    ;;
esac
[[ -s $work/out.c && -n $peak_bytes ]] || { echo 'bench-bend-compile: no output or peak' >&2; exit 1; }
echo "bend_peak_mib=$(( peak_bytes / 1048576 ))"