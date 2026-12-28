#!/usr/bin/env bash
# Usage: voice-memos-to-vault.test.sh /path/to/voice-memos-to-vault
set -euo pipefail

bin="$1"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export TZ=UTC HOME="$work/home"
export VOICE_MEMOS_ENGINE=bash
mkdir -p "$work/rec" "$work/vault" "$HOME"

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

# Core Data dates count seconds from 2001-01-01 UTC (978307200 Unix).
# old: 2026-03-01 09:00, new: 2026-12-28 07:30:05 UTC.
sqlite3 "$work/rec/CloudRecordings.db" <<'SQL'
CREATE TABLE ZCLOUDRECORDING (ZUNIQUEID TEXT, ZPATH TEXT, ZDATE REAL, ZDURATION REAL);
INSERT INTO ZCLOUDRECORDING VALUES
  ('OLD-1', 'old memo.wav', 1772355600 - 978307200, 10.2),
  ('NEW-1', 'new memo.wav', 1798443005 - 978307200, 1199.6),
  ('GONE-1', 'not downloaded.wav', 1798443100 - 978307200, 5);
SQL
for memo in old new; do
  ffmpeg -nostdin -loglevel error -f lavfi -i anullsrc=r=16000:cl=mono -t 1 "$work/rec/$memo memo.wav"
done

# Fake transcriber: writes mlx-audio JSON, including an empty (silent) chunk.
cat >"$work/transcribe" <<'SH'
#!/usr/bin/env bash
echo call >>"$HOME/transcriptions"
cat >"$2" <<'JSON'
{"text": "unused", "segments": [
  {"start": 0.0, "end": 31.5, "text": " First chunk, verbatim. "},
  {"start": 31.5, "end": 64.0, "text": ""},
  {"start": 64.0, "end": 95.2, "text": "Third chunk."}]}
JSON
SH

# Fake Hex: records calls and leaves a Parakeet transcript and export behind.
cat >"$work/hex" <<SH
#!/usr/bin/env bash
echo "\$*" >>"$work/hex-calls"
dir="$work/meetings/1798000000001"
mkdir -p "\$dir"
echo '{"source":"system","start_ms":0,"end_ms":900,"text":"Parakeet guess."}' >"\$dir/transcript.ndjson"
echo "Parakeet guess." >"$work/export.md"
echo '{"id":"1798000000001","export_path":"$work/export.md"}' >"\$dir/manifest.json"
echo "saved 1798000000001 (1 lines, echo_suppressed=0): \$dir"
SH
chmod +x "$work/hex" "$work/transcribe"

run() {
  local args=()
  if [[ ${VOICE_MEMOS_ENGINE:-} == bash ]]; then args=(--transcriber "$work/transcribe"); fi
  "$bin" run --vault "$work/vault" --since 2026-12-01 --hex "$work/hex" \
    "${args[@]}" --recordings "$work/rec" --state "$work/state" "$@"
}

run >/dev/null
note="$work/vault/00_Inbox/Voice Memos/2026-12-28 073005 Voice memo.md"
[[ -f "$note" ]] || fail "expected note $note"
[[ "$(find "$work/vault" -name '*.md' | wc -l)" -eq 1 ]] || fail "memos before --since or not downloaded must be skipped"
grep -q -- '--title Voice memo 2026-12-28 07:30' "$work/hex-calls" || fail "Hex import title"
grep -qx 'duration_seconds: 1200' "$note" || fail "rounded duration"
grep -qx 'voice_memo_id: "NEW-1"' "$note" || fail "memo id"
grep -qx 'transcriber: cohere-transcribe-2.0' "$note" || fail "transcriber provenance"
[[ "$(sed '1,/^# /d' "$note")" == $'\nFirst chunk, verbatim.\n\nThird chunk.' ]] ||
  fail "one trimmed paragraph per non-empty chunk"

hexdir="$work/meetings/1798000000001"
[[ "$(jq -c . "$hexdir/transcript.ndjson")" == '{"source":"system","start_ms":0,"end_ms":31500,"text":"First chunk, verbatim."}
{"source":"system","start_ms":64000,"end_ms":95200,"text":"Third chunk."}' ]] || fail "Hex serves the Cohere transcript"
grep -qx '\*\*01:04 Speaker\*\*  Third chunk.' "$hexdir/transcript.md" || fail "Hex Markdown transcript timestamps"
[[ ! -e "$work/export.md" ]] || fail "stale Parakeet export must be removed"

run >/dev/null
[[ "$(wc -l <"$work/hex-calls")" -eq 1 ]] || fail "second run must not re-import"

# The native engine must use a private mic-only meeting, never rewrite Hex's
# files, and recover even if no saved ID reached the caller.
cp "$note" "$work/reference.md"
rm "$note" "$HOME/transcriptions"
echo EXISTING >"$work/state"
unset VOICE_MEMOS_ENGINE
meetings="$HOME/.blood-hex/meetings"
cat >"$work/hex" <<'SH'
#!/usr/bin/env bash
set -eu
[[ $1 == --meetings && $2 == transcribe-tracks && $3 == --mic ]] || exit 65
[[ $(ffprobe -v error -show_entries stream=sample_rate,channels -of csv=p=0 "$4") == 16000,1 ]] || exit 66
[[ $5 == --model && $6 == *cohere-transcribe-2.0-Q8_0.gguf && -s $6 ]] || exit 67
[[ $7 == --db && $9 == --meetings-dir && ${11} == --export-dir && ${13} == --title ]] || exit 68
if [[ -e $HOME/missing ]]; then echo 'invalid model' >&2; exit 1; fi
echo call >>"$HOME/transcriptions"
id=1798000000002
error=null
if [[ -e $HOME/partial ]]; then id=1798000000003; error='"skipped chunk"'; fi
dir="${10}/$id"
mkdir "$dir"
jq -n --arg id "$id" --arg title "${14}" --argjson error "$error" \
  '{id:$id,title:$title,status:"complete",microphone:{samples:16000},live_transcription_error:$error}' >"$dir/manifest.json"
cat >"$dir/transcript.ndjson" <<'JSON'
{"source":"microphone","start_ms":0,"end_ms":31500,"text":" First chunk, verbatim. "}
{"source":"microphone","start_ms":64000,"end_ms":95200,"text":"Third chunk."}
JSON
if [[ -e $HOME/interrupt ]]; then kill -KILL "$$"; fi
SH
touch "$HOME/missing"
if run; then fail "expected missing model failure"; fi
[[ ! -e $HOME/transcriptions && ! -e $note ]] || fail "model fallback"
rm "$HOME/missing"
touch "$HOME/partial"
if run; then fail "expected skipped segment failure despite Hex success"; fi
[[ ! -e $note && ! -d $meetings/1798000000003 && $(cat "$work/state") == EXISTING ]] || fail "partial decode published"
rm "$HOME/partial"
touch "$HOME/interrupt"
if run; then fail "expected interrupted Hex"; fi
[[ ! -e "$note" && $(cat "$work/state") == EXISTING ]] || fail "interrupted memo marked done"
rm "$HOME/interrupt"
VOICE_MEMOS_ENGINE=bash run
id=1798000000002
mkdir -p "$meetings/$id"
touch "$meetings/$id/historical"
if run; then fail "expected meeting ID collision"; fi
[[ -f $meetings/$id/historical && ! -e $meetings/$id/manifest.json ]] || fail "overwrote historical meeting"
mv "$meetings/$id" "$work/historical"
mkdir "$note"
if run; then fail "expected blocked note"; fi
[[ $(cat "$work/state") == EXISTING ]] || fail "vault failure marked done"
rmdir "$note"
run
run
[[ $(cat "$work/state") == $'EXISTING\nNEW-1' ]] || fail "processed ID migration or retry"
[[ $(cat "$HOME/transcriptions") == $'call\ncall' ]] || fail "expected one partial and one complete transcription"
[[ $(find "$meetings" -name manifest.json) == "$meetings/$id/manifest.json" ]] || fail "duplicate meeting"
[[ $(find "$work/vault" -name '*.md') == "$note" ]] || fail "duplicate note"
sed "s/1798000000001/$id/" "$work/reference.md" | cmp - "$note" || fail "Bash note parity"
jq -se '.[0].source == "microphone" and .[0].text == " First chunk, verbatim. "' "$meetings/$id/transcript.ndjson" >/dev/null

# A failed publisher leaves a local commit. Retry even with no new memos.
export GIT_AUTHOR_NAME=Test GIT_AUTHOR_EMAIL=test@example.invalid
export GIT_COMMITTER_NAME=Test GIT_COMMITTER_EMAIL=test@example.invalid
git init -q --bare -b main "$work/remote"
git init -q -b main "$work/vault"
mkdir "$work/vault/scripts"
cat >"$work/vault/scripts/publish-vault-mutation.sh" <<'SH'
[[ -e "$HOME/online" ]] || exit 1
git push -q origin main
SH
git -C "$work/vault" add scripts
git -C "$work/vault" commit -qm initial
git -C "$work/vault" remote add origin "$work/remote"
git -C "$work/vault" push -qu origin main
if run --publish; then fail "expected publisher failure"; fi
[[ $(git -C "$work/vault" rev-list --count '@{upstream}..HEAD') == 1 ]] || fail "expected one unpublished commit"
touch "$HOME/online"
run --publish
[[ $(git -C "$work/remote" rev-list --count HEAD) == 2 ]] || fail "publication retry"
[[ $(wc -l <"$HOME/transcriptions") -eq 2 ]] || fail "publication repeated transcription"
# Backups copy recordings and keep them, with their metadata, after the memo
# is deleted from Voice Memos.
echo audio >"$work/rec/backup memo.m4a"
sqlite3 "$work/rec/CloudRecordings.db" \
  "INSERT INTO ZCLOUDRECORDING VALUES ('BAK-1', 'backup memo.m4a', 1772355600 - 978307200, 3.0)"
run --backup "$work/backup" >/dev/null
[[ $(cat "$work/backup/recordings/backup memo.m4a") == audio ]] || fail "backup copies recordings"
[[ ! -e "$work/backup/recordings/new memo.wav" ]] || fail "backup copies only Voice Memos audio"
rm "$work/rec/backup memo.m4a"
sqlite3 "$work/rec/CloudRecordings.db" "DELETE FROM ZCLOUDRECORDING WHERE ZUNIQUEID = 'BAK-1'"
run --backup "$work/backup" >/dev/null
[[ -f "$work/backup/recordings/backup memo.m4a" ]] || fail "backup must keep deleted memos"
grep -qx $'backup memo.m4a\tBAK-1\t2026-03-01 09:00:00\t3.0' "$work/backup/manifest.tsv" ||
  fail "manifest must keep deleted memos' metadata"
echo "voice-memos-to-vault tests passed"
