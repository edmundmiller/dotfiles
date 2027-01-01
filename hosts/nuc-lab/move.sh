#!/usr/bin/env bash
# Started only by a signed handoff after verification of the new boot.
set -euo pipefail
cd /srv/workloads
test "$(findmnt -M . -no FSROOT)" = /@workloads
for dir in nuc-cutover audiobookshelf jellyfin-12 sonarr radarr private/prowlarr nixos-containers torrential-arr containers sparkyfitness open-wearables latitude; do
  test "$(findmnt -M "/var/lib/$dir" -no FSROOT)" = "/@workloads/$dir"
done
for mount in /audiobooks /data/media/{video/shows,video/movies,downloads}; do
  test "$(findmnt -M "$mount" -no FSTYPE)" = nfs4
done
remote=(ssh -4 -a -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o ClearAllForwardings=yes
  -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile="${KNOWN_HOSTS:?}" -o StrictHostKeyChecking=yes
  -o ConnectTimeout=8 -o ServerAliveInterval=10 -i /persist/lab-transfer/id_ed25519 "emiller@${HOME_IP:?}")

receive() {
  local stage old path unit key value pid trailer
  echo receiving > "$progress"
  stage=$(mktemp -d ".incoming-$app.XXXXXXXX")
  coproc SOURCE { exec "${remote[@]}" "move:$app" 2> "$progress.stderr"; }
  pid=$SOURCE_PID
  # Read exactly the padded tar records. EOF, a bad trailer or a failed restore
  # closes the SSH input without a commit, so Home can restart safely.
  if ! tar -C "$stage" --read-full-records --numeric-owner --acls --xattrs -xpf - <&"${SOURCE[0]}" ||
    ! IFS= read -r -t 15 trailer <&"${SOURCE[0]}" || [[ $trailer != "complete:$app" ]]; then
    echo incomplete-archive > "$progress"
    while IFS= read -r line; do
      if [[ $line =~ ^export:([a-zA-Z_-]{1,27})$ ]]; then
        echo "home-${BASH_REMATCH[1],,}" > "$progress"
        break
      fi
    done < "$progress.stderr"
    return 1
  fi
  echo restoring > "$progress"
  old=$(mktemp -d ".previous-$app.XXXXXXXX")
  for path in "${paths[@]}"; do
    test -d "$stage/$path" && test ! -L "$stage/$path" || return 1
    mkdir -p "$old/$path" "$path"
    # Keep the bind mount's inode. Quarantine any interrupted import without
    # merging stale WAL files or replacing the Podman volume registration.
    find "$path" -mindepth 1 -maxdepth 1 -exec mv -t "$old/$path" -- {} +
    cp -a --reflink=always "$stage/$path/." "$path/"
    rsync -aHAXnic --numeric-ids --delete "$stage/$path/" "$path/" > "$old/compare"
    test ! -s "$old/compare"
  done
  if [[ $app == jellyfin ]]; then chown -R jellyfin:jellyfin jellyfin-12; fi
  if [[ $app == media ]]; then
    # Only the leaf state was archived. Guest processes must be able to traverse
    # the parent directories tar created under the receiver's private umask.
    chmod 0755 nixos-containers/qb{,/etc,/var,/var/lib}
    test -s nixos-containers/qb/etc/machine-id
  fi
  echo validating > "$progress"
  for unit in "${writers[@]}"; do
    while IFS='=' read -r key value; do
      case "$key" in
        ConditionFileNotEmpty) test -s "$value" ;;
        ConditionPathIsDirectory) test -d "$value" ;;
      esac
    done < "/etc/systemd/system/$unit.service"
  done
  touch "nuc-cutover/$app-prepared"
  sync -f .
  echo committing > "$progress"
  echo "commit:$app" >&"${SOURCE[1]}"
  wait "$pid"
}

for app in audiobookshelf jellyfin media sparkyfitness open-wearables latitude; do
  progress=/run/lab-preflight/$app
  echo checking > "$progress"
  writers=("$app")
  paths=("$app")
  extra=()
  case "$app" in
    audiobookshelf)
      probes=(audiobookshelf/)
      extra=(restic-backups-audiobooks.timer restic-backups-audiobookshelf-state.timer) ;;
    jellyfin)
      paths=(jellyfin-12)
      probes=(jellyfin/health)
      extra=(jellyfin-playback-check jellyfin-network-check) ;;
    media)
      paths=(sonarr radarr private/prowlarr torrential-arr nixos-containers/qb)
      writers=(sonarr radarr prowlarr container@qb)
      probes=(sonarr/ping radarr/ping prowlarr/ping)
      extra=(torrential-rpc.socket qb-prowlarr-api sonarr-https radarr-https prowlarr-https) ;;
    sparkyfitness)
      probes=(sparkyfitness/)
      extra=(restic-backups-sparkyfitness-state.timer) ;;
    open-wearables)
      probes=(open-wearables/docs)
      extra=(apple-health-sync-check.timer) ;;
    latitude)
      paths+=(containers/storage/volumes/latitude_{postgres,redis,redis_bullmq,clickhouse,seaweedfs}_data/_data)
      writers=(latitude-compose)
      probes=(latitude-web/api/health latitude-api/health latitude-ingest/health) ;;
  esac
  if [[ ! -f nuc-cutover/$app-live ]]; then
    for unit in "${writers[@]}"; do
      test "$(systemctl show -p ActiveState --value "$unit")" = inactive
    done
    # Resolve a lost acknowledgement from Home before considering another copy.
    state=$("${remote[@]}" "status:$app")
    if [[ $state == pending ]]; then receive; else test "$state" = committed; fi
    test "$("${remote[@]}" "status:$app")" = committed
    mv -T "nuc-cutover/$app-prepared" "nuc-cutover/$app-live"
    sync -f .
  fi
  # A service can be auto-restarting while the guest and proxies come up.
  # Start the group together, then require every unit to settle before probing.
  echo starting > "$progress"
  systemctl start --no-block "${writers[@]}" "${extra[@]}"
  deadline=$((SECONDS + 240))
  for unit in "${writers[@]}" "${extra[@]}"; do
    echo "start-${unit//[@.]/-}" > "$progress"
    until systemctl is-active --quiet "$unit"; do
      ((SECONDS < deadline)) || exit 1
      sleep 2
    done
  done
  for probe in "${probes[@]}"; do
    vip=${probe%%/*}
    echo "probe-$vip" > "$progress"
    curl -fsS --retry 45 --retry-max-time 180 --retry-all-errors --retry-delay 3 --max-time 5 -o /dev/null \
      "https://$vip.cinnamon-rooster.ts.net/${probe#*/}"
    systemctl is-active --quiet "tailscale-$vip"
  done
  if [[ $app == media ]]; then
    for unit in tailscaled qbittorrent torrential torrential-rpc torrential-arr.timer qb-https qb-tailscale-serve; do
      echo "guest-${unit//./-}" > "$progress"
      for _ in {1..40}; do
        if systemctl -M qb is-active --quiet "$unit"; then break; fi
        sleep 2
      done
      systemctl -M qb is-active --quiet "$unit"
    done
  fi
  for unit in "${writers[@]}" "${extra[@]}"; do
    echo "check-${unit//[@.]/-}" > "$progress"
    systemctl is-active --quiet "$unit"
  done
  echo verified > "$progress"
done
