"""Read-only Open Wearables schema and service diagnostics. No readings or IDs."""
import json
import socket
import subprocess

assert socket.gethostname() == "nuc"
sql = """
BEGIN READ ONLY;
SELECT json_build_object('columns', (SELECT json_agg(row_to_json(c)) FROM (
 SELECT table_name, column_name, data_type FROM information_schema.columns
 WHERE table_schema = 'public' ORDER BY table_name, ordinal_position
) c), 'appleConnections', (SELECT count(*) FROM user_connection WHERE lower(provider) = 'apple'),
'syncFresh', (SELECT count(*) = 1 AND max(last_synced_at) BETWEEN now() - interval '24 hours' AND now()
 FROM user_connection WHERE lower(provider) = 'apple'));
ROLLBACK;
"""
result = subprocess.run([
    "podman", "exec", "-i", "--user", "postgres", "postgres__open-wearables",
    "psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-U", "open-wearables", "-d", "open-wearables",
], input=sql, text=True, capture_output=True, timeout=30)
if result.returncode:
    raise SystemExit("Open Wearables read-only query failed; details suppressed")
report = json.loads(result.stdout)
report["revision"] = subprocess.check_output(["nixos-version", "--configuration-revision"], text=True).strip()
report["monitor"] = subprocess.run(["systemctl", "is-active", "--quiet", "apple-health-sync-check.timer"]).returncode == 0
print(json.dumps(report))
