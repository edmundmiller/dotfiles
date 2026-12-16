"""Add encrypted legacy vocabulary and Hex words exports to a running Hex."""

import argparse
import http.client
import json
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

# Hex's /control CONTROL_VERSION (docs/cli.md); bump with packages/hex.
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
    parser.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    vocabulary, replacements = [], []
    try:
        # Validate every selected file before making any changes to Hex.
        for path in args.files:
            decrypted = subprocess.run(
                [args.age, "--decrypt", "--identity", str(args.identity), str(path)],
                check=True,
                capture_output=True,
                timeout=30,
            )
            terms, rules = read_words(decrypted.stdout.decode("utf-8-sig"))
            vocabulary.extend(terms)
            replacements.extend(rules)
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
        subprocess.SubprocessError,
        http.client.HTTPException,
    ):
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
