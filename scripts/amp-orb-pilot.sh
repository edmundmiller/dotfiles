#!/usr/bin/env bash
# Run by the existing exact-revision NUC deployment workflow, not an orb SSH session.
set -euo pipefail

printf 'hostname=%s\n' "$(hostname)"
uname -a
[[ $(hostname) == nuc ]] || { echo 'Wrong host' >&2; exit 1; }

case "${1:-}" in
  memory-reclaim)
    # One cache-only maintenance pass. Never stop workloads or lower admission.
    sudo -n bash -s <<'RECLAIM'
    set -euo pipefail
    home=/var/lib/amp-orbs
    cd "$home"
    uid=$(id -u amp-orbs)
    exec 9<"$home/.local/state/amp-orbs/dispatch.lock"
    flock -n 9 || { echo 'FAIL: orb lifecycle operation is active' >&2; exit 1; }
    running=$(sudo -n -u amp-orbs env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" \
      CONTAINERS_STORAGE_CONF=/etc/amp-orbs/storage.conf podman ps -q 9>&-)
    test -z "$running" || { echo 'FAIL: pause active orbs safely before reclaim' >&2; exit 1; }
    revision=$(nixos-version --configuration-revision)
    systemctl is-active --quiet home-assistant.service
    ha_before=$(systemctl show home-assistant.service -p ActiveState -p MainPID -p ExecMainStartTimestampMonotonic)
    available_before=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
    [[ $available_before =~ ^[0-9]+$ ]]
    if ((available_before < 10 * 1024 * 1024)); then
      # sync preserves dirty data; drop_caches evicts only recreatable caches.
      timeout 60 sync
      printf '3\n' > /proc/sys/vm/drop_caches
    fi
    available_after=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
    test "$(nixos-version --configuration-revision)" = "$revision"
    test "$(systemctl show home-assistant.service -p ActiveState -p MainPID -p ExecMainStartTimestampMonotonic)" = "$ha_before"
    printf 'configurationRevision=%s\nMemAvailableBeforeKiB=%s\nMemAvailableAfterKiB=%s\nhaRuntimeUnchanged=true\n' "$revision" "$available_before" "$available_after"
    [[ $available_after =~ ^[0-9]+$ ]] && ((available_after >= 10 * 1024 * 1024)) || {
      echo 'FAIL: cache reclaim did not restore 8 GiB plus 2 GiB host reserve' >&2; exit 1;
    }
    echo 'PASS: host has admission headroom; all orb disks retained'
RECLAIM
    ;;
  preflight)
    cpus=$(getconf _NPROCESSORS_ONLN)
    available_kib=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
    free_kib=$(df -Pk /var/lib | awk 'END {print $4}')
    printf 'CPUs=%s MemAvailableKiB=%s LocalFreeKiB=%s\n' "$cpus" "$available_kib" "$free_kib"
    printf 'Load=%s\n' "$(cat /proc/loadavg)"
    [[ $(stat -fc %T /sys/fs/cgroup) == cgroup2fs ]]
    # Reserve 2 GiB for the host above the pilot's 3 GiB memory limit.
    if ! (( cpus >= 4 && available_kib >= 5 * 1024 * 1024 && free_kib >= 100 * 1024 * 1024 )); then
      echo 'FAIL: pilot requires 4 CPUs, 5 GiB available RAM and 100 GiB free local storage' >&2
      exit 1
    fi
    echo 'PASS: live NUC pilot capacity preflight'
    ;;
  recover)
    # Explicit approved maintenance only. Never delete containers, images or disks.
    home=/var/lib/amp-orbs
    uid=$(id -u amp-orbs)
    sudo -n -u amp-orbs env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" \
      DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
      CONTAINERS_STORAGE_CONF=/etc/amp-orbs/storage.conf bash -s <<'RECOVER'
    set -euo pipefail
    cd "$HOME"
    systemctl --user stop amp-orb-provider.service
    containers=$(podman ps -a --filter label=io.dotfiles.amp-orb=true --format '{{.Names}}')
    while IFS= read -r container; do
      test -n "$container" || continue
      test "$(podman inspect --format '{{index .Config.Labels "io.dotfiles.amp-orb"}}' "$container")" = true
      podman stop --time 10 "$container"
    done <<<"$containers"
    # Do not unlink the lock: that would allow two independently locked inodes.
    exec 9>"$HOME/.local/state/amp-orbs/dispatch.lock"
    flock -n 9 || { echo 'FAIL: inherited pilot lock still held after container stop' >&2; exit 1; }
    echo 'PASS: pilot containers stopped, disks retained, dispatch lock released'
    echo 'Controller remains stopped until the post-deployment backend verification succeeds.'
RECOVER
    ;;
  verify)
    home=/var/lib/amp-orbs
    uid=$(id -u amp-orbs)
    sudo -n systemctl is-active amp-orb-storage.service
    sudo -n test -x "$home/.amp/bin/amp"
    sudo -n zfs get -Hp -o name,property,value quota,used zroot/system/amp-orbs
    # Run only under the dedicated account and its delegated user manager.
    sudo -n -u amp-orbs env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" \
      DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
      CONTAINERS_STORAGE_CONF=/etc/amp-orbs/storage.conf bash -s <<'SMOKE'
    set -euo pipefail
    cd "$HOME"
    test "$(podman info --format '{{.Host.Security.Rootless}}')" = true
    mkdir -p "$HOME/.local/state/amp-orbs"
    # Match dispatch: detached Podman helpers must not inherit the smoke lock.
    podman() { command podman "$@" 9>&-; }
    exec 9>"$HOME/.local/state/amp-orbs/dispatch.lock"
    flock -x -w 240 9
    running=$(podman ps --format '{{.Names}}')
    if test -n "$running"; then
      echo 'Refusing smoke tests while this account has running containers' >&2
      exit 1
    fi
    name="amp-pilot-smoke-$(date +%s)-$$"
    clone="$name-clone"
    snapshot="localhost/$name:snapshot"
    cleanup() {
      podman rm --force --ignore "$name" "$clone" >/dev/null
      podman image rm "$snapshot" >/dev/null 2>&1 || true
    }
    trap cleanup EXIT
    image=us-central1-docker.pkg.dev/amp-prod-0/amp-orb/amp-orb:latest
    podman run --detach --init --name "$name" --cpus 2 --memory 3g \
      --memory-swap 3g --pids-limit 512 --shm-size 1g --entrypoint sleep "$image" infinity
    podman exec "$name" sh -c 'printf live-pilot-sentinel > /home/user/pilot-sentinel'
    test "$(podman exec "$name" cat /sys/fs/cgroup/memory.max)" = 3221225472
    test "$(podman exec "$name" cat /sys/fs/cgroup/cpu.max)" = '200000 100000'
    podman stop --time 10 "$name"
    podman start "$name"
    test "$(podman exec "$name" cat /home/user/pilot-sentinel)" = live-pilot-sentinel
    podman stop --time 10 "$name"
    podman commit "$name" "$snapshot"
    podman run --detach --init --name "$clone" --cpus 2 --memory 3g \
      --memory-swap 3g --pids-limit 512 --shm-size 1g --entrypoint sleep "$snapshot" infinity
    test "$(podman exec "$clone" cat /home/user/pilot-sentinel)" = live-pilot-sentinel
    echo 'PASS: live rootless image, CPU/memory limits, disk resume and snapshot clone'
    echo 'This is a container-backend smoke test, not an Amp thread/provider end-to-end test.'
    if test -e "$HOME/.config/amp/orb-provider-ready"; then
      systemctl --user start amp-orb-provider.service
      systemctl --user is-active amp-orb-provider.service
    else
      echo 'PENDING: dedicated Amp sign-in and nuc-orbs provider registration on NUC'
    fi
SMOKE
    ;;
  serial-enable)
    # This operation is separate from deployment and needs explicit approval.
    [[ ${2:-} =~ ^[0-9a-f]{40}$ ]]
    [[ ${3:-} =~ ^amp-[a-zA-Z0-9_.-]+$ ]] || {
      echo 'Name the exact approved existing orb for serial migration' >&2
      exit 1
    }
    [[ $(nixos-version --configuration-revision) == "dotfiles=$2;"* ]] || {
      echo 'Deploy the exact approved revision before serial migration' >&2
      exit 1
    }
    [[ $(cat /etc/amp-orbs/note4c-type) == note4c ]] || {
      echo 'Note 4C admission is not enabled on this host' >&2
      exit 1
    }
    # Live NixOS switches exclude /dev from tmpfiles setup. Create only this
    # export directory without requiring a reboot or the physical USB device.
    if ! test -d /dev/amp-note4c-port; then
      echo 'Initializing absent Note 4C export directory from deployed tmpfiles rule'
    fi
    sudo -n systemd-tmpfiles --create --prefix=/dev/amp-note4c-port
    test -d /dev/amp-note4c-port || {
      echo 'Note 4C export directory was not created' >&2
      exit 1
    }
    # Apply only the Note 4C's new rule, never retrigger the Home Assistant radio.
    for tty in /sys/class/tty/ttyACM*; do
      [[ -e $tty/device ]] || continue
      usb=$(readlink -f "$tty/device/..")
      [[ $(cat "$usb/idVendor" 2>/dev/null) == 303a &&
        $(cat "$usb/idProduct" 2>/dev/null) == 1001 &&
        $(cat "$usb/serial" 2>/dev/null) == 80:45:6B:37:55:E8 ]] || continue
      sudo -n udevadm trigger --action=add "$tty"
    done
    # The empty export directory is intentional while the device sleeps.
    sudo -n udevadm settle
    home=/var/lib/amp-orbs
    uid=$(id -u amp-orbs)
    sudo -n -u amp-orbs env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" \
      DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
      CONTAINERS_STORAGE_CONF=/etc/amp-orbs/storage.conf ORB_ID="$3" \
      ORB_TYPE=note4c bash -s <<'SERIAL'
    set -euo pipefail
    cd "$HOME"
    export ORB_OPERATION=serial-enable
    exec /etc/amp-orbs/dispatch
SERIAL
    ;;
  dji-capture-enable)
    # Separate grant and paused-orb migration; never touch Note4C admission/export.
    [[ ${2:-} =~ ^[0-9a-f]{40}$ ]]
    [[ $(nixos-version --configuration-revision) == "dotfiles=$2;"* ]] || {
      echo 'Deploy the exact approved revision before DJI capture migration' >&2
      exit 1
    }
    test -r /etc/amp-orbs/dji-capture-orb
    sudo -n systemd-tmpfiles --create --prefix=/run/amp-dji-capture
    sudo -n systemctl is-active --quiet amp-dji-capture.socket
    sudo -n -u amp-orbs test -S /run/amp-dji-capture/capture.sock
    [[ $(sudo -n -u amp-orbs stat -c '%U:%G:%a' /run/amp-dji-capture) == root:amp-orbs:750 ]]
    [[ $(sudo -n -u amp-orbs stat -c '%U:%G:%a' /run/amp-dji-capture/capture.sock) == root:amp-orbs:660 ]]
    # Do not connect to the broker here. Access activation does not open ALSA
    # or start capture, and the receiver need not be plugged in for migration.
    home=/var/lib/amp-orbs
    uid=$(id -u amp-orbs)
    sudo -n -u amp-orbs env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" \
      DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
      CONTAINERS_STORAGE_CONF=/etc/amp-orbs/storage.conf bash -s <<'CAPTURE'
    set -euo pipefail
    cd "$HOME"
    ORB_ID=$(cat /etc/amp-orbs/dji-capture-orb)
    export ORB_ID ORB_OPERATION=dji-capture-enable
    exec /etc/amp-orbs/dispatch
CAPTURE
    ;;
  diagnostics)
    home=/var/lib/amp-orbs
    uid=$(id -u amp-orbs)
    printf 'configurationRevision=%s\n' "$(nixos-version --configuration-revision)"
    date -u +capacitySampleUTC=%FT%TZ
    printf 'CPUs=%s Load=%s\n' "$(getconf _NPROCESSORS_ONLN)" "$(cat /proc/loadavg)"
    awk '/^(MemTotal|MemFree|MemAvailable|Buffers|Cached|SwapTotal|SwapFree|AnonPages|Shmem|Slab|SReclaimable|SUnreclaim|Unevictable|KernelStack|PageTables):/' /proc/meminfo
    # Distinguish workload memory from ZFS ARC before changing host capacity.
    # Process names and cgroup accounting only, never arguments or environments.
    printf 'residentMemoryKiBByProcess\n'
    ps -eo pid,comm,rss --sort=-rss | sed -n '1,16p'
    printf 'memoryBytesByCgroup\n'
    systemd-cgtop --batch --iterations=1 --depth=2 --order=memory --raw | sed -n '1,25p'
    if test -r /proc/spl/kstat/zfs/arcstats; then
      printf 'zfsArcMemoryBytes\n'
      awk '$1 ~ /^(size|c|c_min|c_max|memory_all_bytes|memory_free_bytes|memory_available_bytes)$/ {print $1 "=" $3}' /proc/spl/kstat/zfs/arcstats
    fi
    for resource in cpu memory io; do
      printf '%sPressure\n' "$resource"
      cat "/proc/pressure/$resource"
    done
    df -Pk /var/lib "$home"
    sudo -n zpool list -Hp -o name,size,allocated,free,capacity,health zroot
    sudo -n zfs get -Hp -o name,property,value available,quota,reservation,refreservation zroot zroot/system
    sudo -n zfs get -Hp -o name,property,value quota,used,available zroot/system/amp-orbs
    systemctl show home-assistant.service -p ActiveState -p MainPID -p ActiveEnterTimestamp
    sha256sum /etc/amp-orbs/dispatch
    # Print only selected state fields, never inspect container environments.
    sudo -n -u amp-orbs env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" \
      DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
      CONTAINERS_STORAGE_CONF=/etc/amp-orbs/storage.conf bash -s <<'DIAGNOSTICS'
    set -euo pipefail
    cd "$HOME"
    graphroot=$(podman info --format '{{.Store.GraphRoot}}')
    printf 'graphroot=%s\n' "$graphroot"
    df -Pk "$graphroot"
    available=$(df -Pk "$graphroot" | awk 'END {print $4}')
    if [[ $available =~ ^[0-9]+$ ]] && ((available >= 20 * 1024 * 1024)); then
      echo 'containerStorageReserve=pass minimumGiB=20'
    else
      echo 'containerStorageReserve=fail minimumGiB=20'
    fi
    systemctl --user show amp-orb-provider.service -p ActiveState -p SubState -p MainPID
    lock="$HOME/.local/state/amp-orbs/dispatch.lock"
    if test -f "$lock"; then
      if (exec 8<"$lock"; flock -n 8); then
        echo 'dispatchLock=available'
      else
        echo 'dispatchLock=held'
      fi
      # Only inspect the dispatch descriptor and process names, never argv or env.
      for fd in /proc/[0-9]*/fd/9; do
        test "$(readlink "$fd" 2>/dev/null || true)" = "$lock" || continue
        pid=${fd#/proc/}
        pid=${pid%%/*}
        printf 'dispatchLockFD9PID=%s command=%s\n' "$pid" "$(cat "/proc/$pid/comm" 2>/dev/null || true)"
      done
    fi
    containers=$(podman ps -a --filter label=io.dotfiles.amp-orb=true --format '{{.Names}}')
    while IFS= read -r container; do
      test -n "$container" || continue
      podman inspect --format '{{.Name}} running={{.State.Running}} started={{.State.StartedAt}} finished={{.State.FinishedAt}} memoryLimitBytes={{.HostConfig.Memory}} cpuNanoLimit={{.HostConfig.NanoCpus}}' "$container"
      if test "$(podman inspect --format '{{.State.Running}}' "$container")" = true; then
        podman stats --no-stream --format '{{.Name}} memoryUsageBytes={{.ContainerStats.MemUsage}} memoryLimitBytes={{.ContainerStats.MemLimit}}' "$container"
      fi
    done <<<"$containers"
DIAGNOSTICS
    # Amp redacts known token formats and this account's stored credentials
    # before journal text reaches the workflow. Do not use tracing or raw logs.
    sudo -n journalctl --no-pager --since '-30 min' -n 120 -o short-iso \
      _UID="$uid" _SYSTEMD_USER_UNIT=amp-orb-provider.service |
      sudo -n -u amp-orbs env HOME="$home" bash -c 'cd "$HOME"; exec .amp/bin/amp orb redact-output'
    ;;
  *) echo 'Usage: amp-orb-pilot.sh preflight|recover|verify|diagnostics|memory-reclaim|serial-enable|dji-capture-enable SHA [approved-orb-id for serial-enable]' >&2; exit 2 ;;
esac
