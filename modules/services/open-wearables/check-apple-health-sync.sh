#!/usr/bin/env bash
set -euo pipefail

ping_url=$(<"$CREDENTIALS_DIRECTORY/ping-url")
[[ $ping_url =~ ^https://hc-ping\.com/[a-f0-9-]{36}$ ]] || exit 1

if ! state=$(timeout 30 podman exec -i --user postgres postgres__open-wearables \
  psql -XAtq -v ON_ERROR_STOP=1 -U open-wearables -d open-wearables <<'SQL'
SELECT CASE
  WHEN count(*) <> 1 OR max(last_synced_at) IS NULL THEN 'unknown'
  WHEN max(last_synced_at) > now() THEN 'clock error'
  WHEN max(last_synced_at) <= now() - interval '24 hours' THEN 'stale'
  ELSE 'fresh'
END FROM user_connection WHERE lower(provider) = 'apple';
SQL
); then
  state='database unavailable'
fi

echo "Apple Health sync: $state"
if [[ $state != fresh ]]; then
  ping_url+=/fail
fi
printf 'url = "%s"\n' "$ping_url" | curl -fsS --max-time 10 --retry 2 --output /dev/null --config -
[[ $state == fresh ]]
