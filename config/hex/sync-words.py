"""Merge private words through classic Hex's API, or apply and export the Blood profile."""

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


# Blood keys that hold app state or private words, never declared preferences.
BLOOD_STATE_KEYS = {"dictation_modes", "replacements", "updater_rollout_bucket", "vocab_v2_hexwords"}
# Columns of Blood's dictation_modes TSV (src/dictation_modes.blood) with defaults.
MODE_FIELDS = {
    "id": None,
    "name": None,
    "global": False,
    "apps": [],
    "hosts": [],
    "style": "polished",
    "cjk_spacing": True,
    "cleanup": True,
    "auto_submit": False,
    "model": "",
    "language": "",
    "replacements": "",
    "transform": "",
}
MODE_STYLES = {"verbatim", "polished", "casual", "notes"}
MODE_ESCAPES = {"\\": "\\\\", "\t": "\\t", "\n": "\\n", "\r": "\\r", "|": "\\|"}


def blood_value(value):
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, (int, str)):
        return str(value)
    raise TypeError("Blood settings take booleans, integers or strings")


def mode_field(text):
    return "".join(MODE_ESCAPES.get(c, c) for c in text) or "\\e"


def mode_unfield(text):
    codes = {"t": "\t", "n": "\n", "r": "\r", "|": "|", "\\": "\\", "e": ""}
    return re.sub(r"\\([tnr|\\e])", lambda m: codes[m[1]], text)


def mode_list(raw):
    # Split on unescaped pipes; an empty column is an empty list.
    items, start, i = [], 0, 0
    while raw and i <= len(raw):
        if i + 1 < len(raw) and raw[i] == "\\":
            i += 2
            continue
        if i == len(raw) or raw[i] == "|":
            items.append(mode_unfield(raw[start:i]))
            start = i + 1
        i += 1
    return items


def serialize_modes(modes):
    if not 0 < len(modes) <= 64 or sum(bool(m.get("global")) for m in modes) != 1:
        raise ValueError("Blood needs 1-64 dictation modes with exactly one global mode")
    rows, ids = [], set()
    for entry in modes:
        if set(entry) - set(MODE_FIELDS):
            raise ValueError("unknown dictation mode field")
        mode = {**MODE_FIELDS, **entry}
        if not mode["id"] or not mode["name"] or mode["id"] in ids:
            raise ValueError("dictation modes need unique ids and names")
        if mode["style"] not in MODE_STYLES:
            raise ValueError("unknown dictation style")
        ids.add(mode["id"])
        row = [mode_field(mode["id"]), mode_field(mode["name"]), blood_value(mode["global"])]
        row += ["|".join(map(mode_field, mode[key])) for key in ("apps", "hosts")]
        row.append(mode_field(mode["style"]))
        row += [blood_value(mode[key]) for key in ("cjk_spacing", "cleanup", "auto_submit")]
        row += [mode_field(mode[key]) for key in ("model", "language", "replacements")]
        if mode["transform"]:
            row.append(mode_field(mode["transform"]))
        rows.append("\t".join(row))
    return "\n".join(rows)


def parse_modes(raw):
    modes = []
    for line in filter(None, raw.splitlines()):
        fields = line.split("\t")
        mode = {key: mode_unfield(fields[i]) for i, key in enumerate(MODE_FIELDS) if i < len(fields)}
        for key in ("apps", "hosts"):
            mode[key] = mode_list(fields[list(MODE_FIELDS).index(key)])
        for key in ("global", "cjk_spacing", "cleanup", "auto_submit"):
            mode[key] = mode[key] == "1"
        modes.append({k: v for k, v in mode.items() if v != MODE_FIELDS[k]})
    return modes


def blood_settings(config):
    # The declared preferences and modes, as Blood persists them.
    values = {key: blood_value(value) for key, value in config["settings"].items()}
    if BLOOD_STATE_KEYS & values.keys():
        raise ValueError("Blood state keys are not preferences")
    if not values.get("history_retention"):
        # Never fall through to Blood's fresh-profile default (forever).
        raise ValueError("declare history_retention")
    values["dictation_modes"] = serialize_modes(config["modes"])
    return values


def export_blood(database):
    # Print the live profile in managed-settings.json's shape, without words.
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        values = dict(db.execute("SELECT key,value FROM settings"))
    config = {
        "settings": {k: v for k, v in sorted(values.items()) if k not in BLOOD_STATE_KEYS},
        "modes": parse_modes(values.get("dictation_modes", "")),
    }
    print(json.dumps(config, indent=2, ensure_ascii=False))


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
    retention = values["history_retention"]
    cli("--setting", "history_retention", retention)
    if cli("--setting", "history_retention").decode().strip() != "history_retention=" + retention:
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
        stored = dict(db.execute("SELECT key,value FROM settings"))
        if not values.items() <= stored.items():
            raise ValueError("Blood settings check failed")
    local = sorted(stored.keys() - values.keys() - BLOOD_STATE_KEYS)
    if local:
        print("Blood Hex: undeclared local settings: " + ", ".join(local), file=sys.stderr)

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
    parser.add_argument(
        "--export",
        type=Path,
        metavar="DATABASE",
        help="print a Blood profile as managed settings JSON and exit",
    )
    parser.add_argument("files", type=Path, nargs="*")
    args = parser.parse_args()
    if args.export:
        export_blood(args.export)
        return 0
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
