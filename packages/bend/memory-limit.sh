#!/usr/bin/env bash
# Choose the RAM heuristic using the enclosing cgroup as well as physical RAM,
# and decide whether output builds share one machine-wide compiler lock.
# Leave larger Linux builders and explicit caller tuning alone.
memory_bytes=0
if [[ -r /proc/meminfo ]]; then
  while read -r key kib rest; do
    if [[ $key == MemTotal: ]]; then
      memory_bytes=$((kib * 1024))
      break
    fi
  done </proc/meminfo
fi

if [[ -r /proc/self/cgroup ]]; then
  while IFS=: read -r hierarchy _ group; do
    [[ $hierarchy == 0 ]] || continue
    while :; do
      limit_file="/sys/fs/cgroup${group%/}/memory.max"
      if [[ -r $limit_file ]] && read -r limit <"$limit_file" \
        && [[ $limit =~ ^[0-9]+$ ]] && ((limit < memory_bytes)); then
        memory_bytes=$limit
      fi
      [[ $group == / ]] && break
      group=${group%/*}
      group=${group:-/}
    done
  done </proc/self/cgroup
fi

# Nix hides cgroupfs. Orb setup forwards its detected budget as a read-only
# file, rather than exposing the writable cgroup control hierarchy to builds.
if [[ ! -d /sys/fs/cgroup && -r /etc/nix/bend-memory-max ]] \
  && read -r limit </etc/nix/bend-memory-max \
  && [[ $limit =~ ^[0-9]+$ ]] && ((limit > 0 && limit < memory_bytes)); then
  memory_bytes=$limit
fi

bend_lock=${bend_serialize:-0}
if ((memory_bytes > 0 && memory_bytes <= 4294967296)); then
  # A GC scheduling hint, not a hard heap cap. The largest Hey controller
  # needs about 2.4 GiB RSS with this hint instead of exhausting a 3 GiB Orb.
  export BUN_JSC_forceRAMSize=${BUN_JSC_forceRAMSize:-1073741824}
  bend_lock=1
fi

# Lock output builds, not programs that may themselves invoke Bend. The
# executable is shared across Nix sandboxes; a per-/tmp lock would not be.
# The macOS wrapper sets bend_serialize=1: agent sessions there share one store,
# and a Hey controller compile can exceed 7 GiB, so concurrent compiles thrash.
if [[ $bend_lock == 1 ]]; then
  for argument in "$@"; do
    [[ $argument == -- ]] && break
    if [[ $argument == -o && -n ${bend_compiler:-} ]]; then
      exec "${bend_flock:?}" --exclusive "$bend_compiler" "$bend_compiler" "$@"
    fi
  done
fi