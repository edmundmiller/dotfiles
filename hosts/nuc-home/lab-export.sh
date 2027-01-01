#!/usr/bin/env bash
# Invoked by lab-handoff's forced command. The sole input is a commit receipt.
set -euo pipefail
cd /var/lib
name=${1#*:}
aux=()
jobs=()
vips=("$name")
case "$name" in
  audiobookshelf)
    paths=(audiobookshelf)
    units=(audiobookshelf)
    aux=(nuc-lan-13378.socket restic-backups-audiobooks.timer restic-backups-audiobookshelf-state.timer)
    jobs=(restic-backups-audiobooks restic-backups-audiobookshelf-state) ;;
  jellyfin)
    paths=(jellyfin-12/live)
    units=(jellyfin) ;;
  media)
    paths=(sonarr radarr private/prowlarr torrential-arr nixos-containers/qb/var/lib/{qBittorrent,torrential,tailscale})
    units=(sonarr radarr prowlarr container@qb qb-prowlarr-api)
    aux=(torrential-rpc.socket sonarr-https radarr-https prowlarr-https)
    vips=(sonarr radarr prowlarr) ;;
  sparkyfitness)
    paths=(sparkyfitness)
    units=(sparkyfitness)
    aux=(restic-backups-sparkyfitness-state.timer)
    jobs=(restic-backups-sparkyfitness-state) ;;
  open-wearables)
    paths=(open-wearables)
    units=(open-wearables)
    aux=(apple-health-sync-check.timer)
    jobs=(apple-health-sync-check) ;;
  latitude)
    paths=(latitude containers/storage/volumes/latitude_{postgres,redis,redis_bullmq,clickhouse,seaweedfs}_data/_data)
    units=(latitude-compose)
    vips=(latitude-web latitude-api latitude-ingest) ;;
  *) exit 64 ;;
esac
exec 9>/run/lock/lab-export.lock
flock -n 9
base=nuc-cutover/$name
if [[ $1 == status:* ]]; then
  if [[ -f $base-lab && ! -e $base-live ]]; then echo committed; else echo pending; fi
  exit 0
fi
# Report only a fixed stage to Lab, never journal text or application state.
stage=markers
trap 'echo "export:$stage" >&2' ERR
test -f "$base-live"
test ! -e "$base-moving"
test ! -e "$base-lab"
for path in "${paths[@]}"; do
  stage="path-${path##*/}"
  test -d "$path"
  test ! -L "$path"
done
if [[ $name == media ]]; then
  stage=machine-id
  test -s nixos-containers/qb/etc/machine-id
  paths+=(nixos-containers/qb/etc/machine-id)
fi
for unit in "${units[@]}"; do
  stage="inactive-${unit/@/-}"
  systemctl is-active --quiet "$unit"
done
recover() {
  if [[ -f $base-moving ]]; then
    mv -T "$base-moving" "$base-live"
    systemctl start "${units[@]}" "${aux[@]}" "${vips[@]/#/tailscale-}" >&2
  fi
}
trap recover EXIT
trap 'exit 1' HUP TERM INT
stage=auxiliary
mv -T "$base-live" "$base-moving"
# Each Serve process updates the same tailscaled configuration on exit.
for unit in "${aux[@]}"; do systemctl stop "$unit" >&2; done
for job in "${jobs[@]}"; do
  test "$(systemctl show -p ActiveState --value "$job")" = inactive
done
if [[ $name == media ]]; then systemctl stop torrential-rpc.service >&2; fi
if [[ $name == audiobookshelf ]]; then systemctl stop nuc-lan-13378.service >&2; fi
stage=withdraw
for vip in "${vips[@]}"; do systemctl stop "tailscale-$vip" >&2; done
stage=writers
systemctl stop "${units[@]}" >&2
for unit in "${units[@]}" "${vips[@]/#/tailscale-}"; do
  test "$(systemctl show -p ActiveState --value "$unit")" = inactive
done
stage=advertisement
for vip in "${vips[@]}"; do
  tailscale serve status --json | jq -e --arg vip "svc:$vip" '(.Services // {}) | has($vip) | not' >/dev/null
done
stage=containers
case "$name" in
  sparkyfitness|open-wearables|latitude)
    running=$(podman ps -q --filter "label=com.docker.compose.project=$name")
    test -z "$running" ;;
esac
# GNU tar pads to 10 KiB records. The receiver reads full records, checks the
# trailer and syncs the restored tree before acknowledging on the same SSH pipe.
stage=archive
tar --acls --xattrs --sparse --numeric-owner --exclude=torrential-arr/transmission.sock -cf - "${paths[@]}"
printf 'complete:%s\n' "$name"
IFS= read -r -t 180 reply
test "$reply" = "commit:$name"
mv -T "$base-moving" "$base-lab"
sync -f nuc-cutover
