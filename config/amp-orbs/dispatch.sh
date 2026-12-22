#!/usr/bin/env bash
# Prepared pilot only. Run under a dedicated rootless Podman account.
set -euo pipefail
umask 077

fail() {
  echo "amp-orbs: $*" >&2
  exit 1
}

# Podman starts long-lived conmon/fuse-overlayfs children. Only this shell owns
# the lifecycle lock; its children must not retain the descriptor after exit.
podman() {
  command podman "$@" 9>&-
}

# NUC keeps its existing two-orb ceiling; NAS opts into one via its user unit.
max_active=${AMP_ORB_MAX_ACTIVE:-2}
[[ $max_active == 1 || $max_active == 2 ]] || fail "invalid active orb limit"

# Amp strips AMP_* variables before dispatch. Keep this host policy outside
# that namespace so NUC's 8-GiB setting reaches creation and stopped-orb resume.
memory_gib=${DOTFILES_ORB_MEMORY_GIB:-2}
case "$memory_gib" in
  2) aggregate_memory_gib=5 ;;
  8) aggregate_memory_gib=16 ;;
  *) fail "invalid orb memory limit" ;;
esac

[[ ${ORB_ID:-} =~ ^amp-[a-zA-Z0-9_.-]+$ ]] || fail "invalid ORB_ID"
case "${ORB_OPERATION:-}" in spawn | pause | delete | serial-enable | dji-capture-enable) ;; *) fail "invalid operation" ;; esac
[[ $(id -u) != 0 ]] || fail "run as a dedicated non-root account"
[[ $(podman info --format '{{.Host.Security.Rootless}}') == true ]] || fail "rootless Podman required"

state="${XDG_STATE_HOME:-$HOME/.local/state}/amp-orbs"
mkdir -p "$state"
exec 9>"$state/dispatch.lock"
flock -x -w 240 9

maintenance="$state/$ORB_ID-serial-migration"
[[ ! -e $maintenance ]] || fail "inspect incomplete serial migration recorded in $maintenance before continuing"
[[ ! -e $state/$ORB_ID-dji-capture-migration ]] || fail "inspect incomplete DJI capture migration before continuing"

label=io.dotfiles.amp-orb
exists=false
if podman container exists "$ORB_ID"; then
  exists=true
  [[ $(podman inspect --format '{{index .Config.Labels "io.dotfiles.amp-orb"}}' "$ORB_ID") == true ]] || fail "container belongs to another workload"
else
  status=$?
  [[ $status == 1 ]] || fail "cannot inspect container"
fi

check_space() {
  local root available
  root=$(podman info --format '{{.Store.GraphRoot}}')
  available=$(df -Pk "$root" | awk 'END {print $4}')
  [[ $available =~ ^[0-9]+$ ]] || fail "cannot determine free space"
  ((available >= 20 * 1024 * 1024)) || fail "less than 20 GiB free in container storage"
}

note4c_orb() {
  local authorized
  authorized=$(cat /etc/amp-orbs/note4c-type 2>/dev/null) || return 1
  [[ $authorized == note4c && ${ORB_TYPE:-} == "$authorized" ]]
}

dji_capture_orb() {
  local authorized
  authorized=$(cat /etc/amp-orbs/dji-capture-orb 2>/dev/null) || return 1
  [[ $ORB_ID == "$authorized" ]]
}

create_orb() {
  local devices=()
  if note4c_orb; then
    # This root-owned directory exists even while USB is absent. udev adds and
    # removes only the individually pinned device node inside it. A read-only
    # directory bind follows hotplug without exposing /dev or a stale tty inode.
    devices+=(--mount "type=bind,src=/dev/amp-note4c-port,dst=/dev/note4c,ro=true")
  fi
  if dji_capture_orb; then
    # A broker passes an already-open, verified capture handle on request.
    # No reusable ALSA node, control/mixer, playback or USB bus is exported.
    devices+=(--mount "type=bind,src=/run/amp-dji-capture,dst=/run/dji-capture,ro=true")
  fi
  if ((${#devices[@]})); then
    devices=(--runtime crun --group-add keep-groups "${devices[@]}")
  fi
  podman create --name "$ORB_ID" --label "$label=true" \
    --platform linux/amd64 --init --cpus 2 --memory "${memory_gib}g" --memory-swap "${memory_gib}g" \
    --pids-limit 512 --shm-size 1g "${devices[@]}" --entrypoint sleep "$1" infinity
}

check_capacity() {
  local running_orbs running memory cpu extra used available cpus
  local count=1 assigned_memory=$((memory_gib * 1024 * 1024 * 1024)) assigned_cpu=2000000000
  # Repeated spawn of an already running orb allocates no additional resources.
  if [[ $target_running == true ]]; then return; fi
  local remaining=0 budget_gib
  # Include every running container in this dedicated account, not just labels.
  running_orbs=$(podman ps --format '{{.Names}}')
  while IFS= read -r running; do
    [[ -n $running ]] || continue
    [[ $(podman inspect --format '{{index .Config.Labels "io.dotfiles.amp-orb"}}' "$running") == true ]] || fail "unmanaged container in provider account"
    read -r memory cpu extra <<<"$(podman inspect --format '{{.HostConfig.Memory}} {{.HostConfig.NanoCpus}}' "$running")"
    [[ $memory =~ ^[1-9][0-9]*$ && $cpu =~ ^[1-9][0-9]*$ && -z $extra ]] || fail "cannot determine running orb limits"
    # Use the raw integer statistic, not the human-formatted MemUsage value.
    used=$(podman stats --no-stream --format '{{.ContainerStats.MemUsage}}' "$running")
    [[ $used =~ ^[0-9]+$ ]] && ((used <= memory)) || fail "cannot determine running orb memory usage"
    count=$((count + 1))
    assigned_memory=$((assigned_memory + memory))
    assigned_cpu=$((assigned_cpu + cpu))
    remaining=$((remaining + memory - used))
  done <<<"$running_orbs"
  ((count <= max_active)) || fail "provider already has $max_active active orbs"
  # Running orbs stay intact; stopped orbs adopt the host policy on resume.
  ((assigned_memory <= aggregate_memory_gib * 1024 * 1024 * 1024 && assigned_cpu <= 4000000000)) || fail "aggregate orb limits exceed $aggregate_memory_gib GiB or 4 CPUs"
  cpus=$(getconf _NPROCESSORS_ONLN)
  [[ $cpus =~ ^[0-9]+$ ]] && ((assigned_cpu <= (cpus - 4) * 1000000000)) || fail "less than four CPUs reserved for the host"
  available=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
  [[ $available =~ ^[0-9]+$ ]] || fail "cannot determine available host memory"
  # MemAvailable already excludes current usage. Reserve all remaining container
  # allowances as well as 2 GiB for host services; low current use is not spare RAM.
  budget_gib=$(((available * 1024 - remaining) / 1073741824 - 2))
  ((budget_gib >= 2)) || fail "insufficient memory for orb limits plus 2 GiB host headroom (available: $available KiB, running orbs can grow by $remaining bytes)"
  if ((budget_gib < memory_gib)); then
    memory_gib=$budget_gib
    echo "amp-orbs: limiting $ORB_ID to $memory_gib GiB to preserve host headroom" >&2
  fi
}

case "$ORB_OPERATION" in
  spawn)
    : "${ORB_TOKEN:?missing ORB_TOKEN}" "${ORB_IMAGE:?missing ORB_IMAGE}"
    case "${ORB_TYPE:-small}" in
      small) ;;
      note4c) note4c_orb || fail "Note 4C type is not enabled on this host" ;;
      *) fail "unsupported orb type" ;;
    esac
    target_running=false
    if [[ $exists == true ]]; then
      target_running=$(podman inspect --format '{{.State.Running}}' "$ORB_ID")
      [[ $target_running == true || $target_running == false ]] || fail "cannot determine orb state"
    fi
    # The lifecycle lock also serializes admission, including resume.
    check_capacity
    check_space
    if [[ $exists == false ]]; then
      image=$ORB_IMAGE
      if [[ -n ${ORB_SNAPSHOT_ID:-} ]]; then
        [[ $ORB_SNAPSHOT_ID != -* ]] || fail "invalid snapshot name"
        if podman image exists "$ORB_SNAPSHOT_ID"; then
          image=$ORB_SNAPSHOT_ID
        else
          status=$?
          [[ $status == 1 ]] || fail "cannot inspect snapshot"
        fi
      fi
      [[ $image != -* ]] || fail "invalid image"
      create_orb "$image"
    elif [[ $target_running == false ]]; then
      # Apply the small type's current limits before restart, never during work.
      # Podman update changes resource configuration without replacing the disk.
      podman update --cpus 2 --memory "${memory_gib}g" --memory-swap "${memory_gib}g" "$ORB_ID"
    fi
    podman start "$ORB_ID"
    # Do not store the short-lived token in container configuration or images.
    # An unset AMP_URL must not inherit a value saved in a snapshot.
    export AMP_URL="${AMP_URL:-https://ampcode.com}"
    podman exec --detach --env ORB_TOKEN --env AMP_URL "$ORB_ID" amp orb bootstrap
    ;;
  serial-enable | dji-capture-enable)
    # Explicit maintenance only, after Amp has paused the thread. Keep its full
    # writable filesystem, including ignored/untracked work, and the original
    # stopped container. Never substitute the project's clean base image.
    if [[ $ORB_OPERATION == serial-enable ]]; then
      note4c_orb || fail "serial access is not authorized for this orb"
      scope=note4c
    else
      dji_capture_orb || fail "DJI capture access is not authorized for this orb"
      scope=dji-capture
      maintenance="$state/$ORB_ID-dji-capture-migration"
    fi
    [[ $exists == true ]] || fail "authorized orb does not exist"
    [[ $(podman inspect --format '{{.State.Running}}' "$ORB_ID") == false ]] || fail "pause the authorized thread first"
    [[ $(podman inspect --format '{{len .Mounts}}' "$ORB_ID") == 0 ]] || fail "orb has mounts that a commit would not preserve"
    check_space
    backup="$ORB_ID-pre-$scope-$(date -u +%Y%m%d-%H%M%S)-$$"
    snapshot="localhost/$backup:disk"
    podman commit "$ORB_ID" "$snapshot"
    # If interrupted after rename, a later spawn must not create a clean orb
    # under the old name. Block this orb only until its retained disk is restored.
    printf '%s\n' "$backup" > "$maintenance"
    podman rename "$ORB_ID" "$backup"
    if ! create_orb "$snapshot"; then
      # Retain even a partially created replacement for investigation.
      # The lifecycle lock prevents concurrent spawn throughout the replacement.
      if podman container exists "$ORB_ID"; then
        podman rename "$ORB_ID" "$backup-failed"
      fi
      podman rename "$backup" "$ORB_ID"
      rm -- "$maintenance"
      fail "replacement failed; original stopped orb restored"
    fi
    rm -- "$maintenance"
    printf 'PASS: stopped orb replaced from its complete disk snapshot\nrollbackContainer=%s\nsnapshot=%s\n' "$backup" "$snapshot"
    if [[ $scope == note4c ]]; then
      echo 'Wake the Note 4C thread to bootstrap it; hotplug serial path is /dev/note4c/serial.'
    else
      echo 'Wake the feedback-loop thread; DJI capture handle requests use /run/dji-capture/capture.sock.'
    fi
    ;;
  pause)
    if [[ $exists == true ]]; then
      podman stop --time 10 "$ORB_ID"
      if [[ -n ${ORB_SNAPSHOT_ID:-} ]]; then
        [[ $ORB_SNAPSHOT_ID != -* ]] || fail "invalid snapshot name"
        check_space
        podman commit "$ORB_ID" "$ORB_SNAPSHOT_ID"
      fi
    fi
    ;;
  delete)
    if [[ $exists == true ]]; then podman rm --force "$ORB_ID"; fi
    ;;
esac
