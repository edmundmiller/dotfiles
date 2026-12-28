"""Merge private words through classic Hex's API or prepare the Blood release profile."""

import argparse
import http.client
import json
import os
import re
import sqlite3
import subprocess
import sys
import unicodedata
from pathlib import Path

# Hex's /control CONTROL_VERSION (docs/cli.md) on Meshify.
CONTROL_VERSION = 6


class VersionMismatch(ValueError):
    """The running Hex speaks a different /control version."""


def read_words(text):
    if not text.lstrip().startswith(("{", "[")):
        vocabulary = []
        for line in text.splitlines():
            term, _, spellings = line.partition("|")
            term = term.strip()
            if term and not term.startswith("#"):
                vocabulary.append(
                    {
                        "term": term,
                        "soundsLike": [s.strip() for s in spellings.split(",") if s.strip()],
                    }
                )
        return vocabulary, []

    words = json.loads(text)
    if (
        not isinstance(words, dict)
        or words.get("format") != "hex.words"
        or type(words.get("version")) is not int
        or words["version"] != 1
    ):
        raise ValueError("unsupported words format")
    vocabulary = words.get("vocabulary", [])
    replacements = words.get("replacements", [])
    if not isinstance(vocabulary, list) or not isinstance(replacements, list):
        raise TypeError("invalid words lists")
    for entry in vocabulary:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("term"), str)
            or not entry["term"].strip()
            or not isinstance(entry.get("soundsLike", []), list)
            or not all(isinstance(s, str) for s in entry.get("soundsLike", []))
        ):
            raise ValueError("invalid vocabulary entry")
    for entry in replacements:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("heard"), str)
            or not entry["heard"].strip()
            or not isinstance(entry.get("write"), str)
        ):
            raise ValueError("invalid replacement entry")
    return vocabulary, replacements


def word_key(text):
    return " ".join(unicodedata.normalize("NFC", text).split()).lower().replace("ς", "σ")


class Hex:
    """Use Hex's documented control API so words and tokens never enter argv."""

    def __init__(self, data_dir):
        self.discovery = json.loads((data_dir / "local-api.json").read_text())

    def call(self, command, expected, **fields):
        body = json.dumps({"version": CONTROL_VERSION, "command": command, **fields}).encode()
        if len(body) > 65536:
            raise ValueError("Hex control request exceeds 64 KiB")
        connection = http.client.HTTPConnection("127.0.0.1", self.discovery["port"], timeout=15)
        try:
            connection.request(
                "POST",
                "/control",
                body,
                {
                    "Authorization": "Bearer " + self.discovery["token"],
                    "Content-Type": "application/json",
                },
            )
            response = connection.getresponse()
            payload = response.read(1048577)
            if response.status != 200 or len(payload) > 1048576:
                raise ValueError("Hex control request failed")
            result = json.loads(payload)
            if isinstance(result, dict) and result.get("code") == "version-mismatch":
                version = result.get("version")
                raise VersionMismatch(version if type(version) is int else "unknown")
            if (
                not isinstance(result, dict)
                or result.get("version") != CONTROL_VERSION
                or result.get("status") != expected
            ):
                # Hex's error messages can quote private words. Never log them.
                raise ValueError("Hex refused the control request")
            return result
        finally:
            connection.close()

    def merge(self, vocabulary, replacements):
        if replacements:
            key = "dictation_processing.default_mode"
            settings = self.call("settings-get", "settings", key=key)["settings"]
            mode = next(setting["value"] for setting in settings if setting["key"] == key)
            current = mode.get("replacements", [])
            merged = [dict(entry) for entry in current]
            for entry in replacements:
                replacement = {
                    "matched_phrase": entry["heard"],
                    "output": entry["write"],
                }
                index = next(
                    (
                        i
                        for i, old in enumerate(merged)
                        if word_key(old["matched_phrase"]) == word_key(entry["heard"])
                    ),
                    None,
                )
                if index is None:
                    merged.append(replacement)
                else:
                    merged[index] = replacement
            if merged != current:
                # Keep the rest of Global, including transformations and rewriting.
                mode["replacements"] = merged
                self.call("settings-set", "done", key=key, value=json.dumps(mode))
        for entry in vocabulary:
            self.call(
                "vocabulary-add",
                "done",
                term=entry["term"],
                sounds_like=entry.get("soundsLike", []),
            )


def blood_settings(settings):
    # Only map preferences with a Blood equivalent. Unknown retention must
    # never fall through to Blood's fresh-profile default (forever).
    keys = {
        "avoid_bluetooth_microphone": "avoid_bt_hfp",
        "clean_up_what_i_say": "cleanup_enabled",
        "screen_vocabulary": "screen_vocab_enabled",
        "show_dock_icon": "show_dock_icon",
        "labs.live_text": "live_preview",
        "labs.keep_recordings": "save_audio",
        "labs.spoken_symbols": "spoken_symbols_enabled",
        "labs.stop_phrase": "stop_phrase_enabled",
        "labs.caps_lock_dictation": "caps_lock_dictation",
        "labs.middle_mouse_dictation": "middle_mouse_dictation",
        "meetings.enabled": "meetings_enabled",
        "meetings.show_recording_indicator": "meetings_indicator",
        "meetings.stop_when_call_ends": "meetings_stop_on_end",
        "meetings.speaker_names": "meetings_speaker_names",
        "meetings.export.descriptive_filenames": "meetings_descriptive_filenames",
    }
    values = {dest: str(int(settings[src])) for src, dest in keys.items() if src in settings}
    mode = {
        ("hold", True, False): "auto:",
        ("hold", False, False): "",
    }[settings["shortcut_mode"], settings["double_tap_lock"], settings["double_tap_only"]]
    values.update(
        history_retention={"week": "7d"}[settings["history_retention"]],
        hotkey={"mic": "custom:" + mode + "Mic"}[settings["dictation_hotkey"]],
        paste_last_hotkey={"option+shift+v": "custom:tap:opt+shift+V"}[
            settings["paste_last_hotkey"]
        ],
        keep_mic_open=str(int(not settings["release_microphone_while_idle"])),
        while_dictating_media={"pause_media": "pause"}[settings["recording_audio_behavior"]],
        sfx_preset=settings["sound_theme"] if settings["sound_effects"] else "off",
        compute_device=settings["transcription_device"],
        typing_wpm=str(settings["typing_wpm"]),
        meetings_policy=settings["meetings.default_policy"],
    )
    return values


def blood_rules(raw, replacements):
    # Blood's text_pipeline.blood splits on unescaped semicolons or newlines.
    # Leave unrelated rules (including ~substring matches) byte-for-byte intact.
    def escape(text):
        return (
            text.replace("\\", "\\\\").replace(";", "\\;").replace("\n", "\\n").replace("\r", "\\r")
        )

    managed = {}
    for entry in replacements:
        heard = entry["heard"].strip()
        if heard.startswith("~") or "=>" in heard:
            raise ValueError("unrepresentable Blood replacement")
        managed[word_key(heard)] = escape(heard) + "=>" + escape(entry["write"])
    kept = []
    for match in re.finditer(r"(?:\\[\\;]|[^;\n\\]|\\(?![\\;]))+", raw):
        rule = match.group()
        lhs = rule.partition("=>")[0].strip()
        decoded = re.sub(r"\\([\\;nr])", lambda m: {"n": "\n", "r": "\r"}.get(m[1], m[1]), lhs)
        if word_key(decoded.removeprefix("~")) not in managed:
            kept.append(rule)
    return "\n".join([*kept, *managed.values()])


def apply_blood(executable, settings, vocabulary, replacements):
    root = Path.home() / ".blood-hex"
    root.mkdir(mode=0o700, exist_ok=True)
    database = root / "history.sqlite"

    def cli(*args, data=None, timeout=30):
        return subprocess.run(
            [executable, *args, "--db", database],
            input=data,
            capture_output=True,
            check=True,
            timeout=timeout,
        ).stdout

    # Let Hex initialize its schema, then read the policy back before any imports.
    values = blood_settings(settings)
    cli("--setting", "history_retention", values["history_retention"])
    if cli("--setting", "history_retention").strip() != b"history_retention=7d":
        raise ValueError("Blood retention check failed")
    if vocabulary:
        payload = json.dumps({"version": 1, "terms": vocabulary}, ensure_ascii=False).encode()
        cli("vocab", "import-hexwords", "/dev/stdin", data=payload)
        # The native importer silently caps terms, alias counts and UTF-8 lengths.
        exported = json.loads(cli("vocab", "export-hexwords"))
        actual = {
            word_key(t["term"]): {word_key(s) for s in t["soundsLike"]} for t in exported["terms"]
        }
        for entry in vocabulary:
            term = word_key(entry["term"])
            aliases = {word_key(s) for s in entry.get("soundsLike", [])} - {term, ""}
            if not aliases <= actual[term]:
                raise ValueError("Blood omitted vocabulary")
    with sqlite3.connect(database.as_uri() + "?mode=rw", uri=True) as db:
        db.execute("BEGIN IMMEDIATE")
        if replacements:
            row = db.execute("SELECT value FROM settings WHERE key='replacements'").fetchone()
            values["replacements"] = blood_rules(row[0] if row else "", replacements)
        db.executemany(
            "INSERT INTO settings(key,value) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            values.items(),
        )
        if not values.items() <= dict(db.execute("SELECT key,value FROM settings")).items():
            raise ValueError("Blood settings check failed")

    # One copy, never a shared writable archive. Don't resurrect meetings that
    # the user subsequently removes in Blood on every Home Manager activation.
    classic = Path.home() / "Library/Application Support/hex/meetings"
    marker = root / ".classic-meetings-imported"
    if classic.is_dir() and not marker.exists():
        cli("--meetings", "import-hex", classic, "--meetings-dir", root / "meetings", timeout=1800)
        if any(
            not (root / "meetings" / item.name / "manifest.json").is_file()
            for item in classic.iterdir()
            if not item.is_symlink() and (item / "manifest.json").is_file()
        ):
            raise ValueError("incomplete meeting import")
        marker.touch(mode=0o600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--age", default="age")
    parser.add_argument("--identity", type=Path, default=Path.home() / ".ssh/id_ed25519")
    default_dir = (
        Path.home() / "Library/Application Support/hex"
        if sys.platform == "darwin"
        else Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "hex"
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(os.environ.get("HEX_APPLICATION_SUPPORT_DIR", default_dir)),
    )
    parser.add_argument("--blood", type=Path, metavar="EXECUTABLE")
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--hosts-dir", type=Path)
    parser.add_argument("files", type=Path, nargs="*")
    args = parser.parse_args()
    if bool(args.blood) != bool(args.settings) or not (args.blood or args.files):
        parser.error("supply --blood with --settings, or classic words files")
    vocabulary, replacements = [], []
    try:
        # Validate every selected file before making any changes to Hex.
        for path in args.files:
            if path.suffix == ".age":
                data = subprocess.run(
                    [args.age, "--decrypt", "--identity", str(args.identity), str(path)],
                    check=True,
                    capture_output=True,
                    timeout=30,
                ).stdout
            else:
                # Module-declared vocabulary is plaintext from the Nix store.
                data = path.read_bytes()
            terms, rules = read_words(data.decode("utf-8-sig"))
            vocabulary.extend(terms)
            replacements.extend(rules)
        if args.hosts_dir:
            declared = {word_key(entry["term"]) for entry in vocabulary}
            for host in sorted(args.hosts_dir.iterdir()):
                if host.name in {"shared", "spares"} or host.name.startswith((".", "_")):
                    continue
                if host.is_dir() and word_key(host.name) not in declared:
                    vocabulary.append({"term": host.name, "soundsLike": []})
        if args.blood:
            apply_blood(args.blood, json.loads(args.settings.read_text()), vocabulary, replacements)
        else:
            Hex(args.data_dir).merge(vocabulary, replacements)
    except VersionMismatch as error:
        print(
            f"Hex words: sync failed; running Hex speaks control version {error.args[0]}, "
            f"this script speaks {CONTROL_VERSION}; restart Hex or update sync-words.py",
            file=sys.stderr,
        )
        return 1
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        StopIteration,
        sqlite3.Error,
        subprocess.SubprocessError,
        http.client.HTTPException,
    ):
        if args.blood:
            print(
                "Blood Hex: check settings, age identity, words and meeting import", file=sys.stderr
            )
            return 1
        print(
            "Hex words: sync failed; check the selected files, age identity and running Hex",
            file=sys.stderr,
        )
        return 1
    print(
        f"Hex words: merged {len(vocabulary)} vocabulary entries and {len(replacements)} replacements"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
