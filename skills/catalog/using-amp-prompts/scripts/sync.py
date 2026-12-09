#!/usr/bin/env python3
"""Import Amp personal prompt exports or print personal restore payloads."""

import argparse
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
BUILTINS = {"ship", "update-base", "refactor-commits", "review"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import-personal", help="Import the prompts settings list JSON")
    importer.add_argument("source", type=Path)
    commands.add_parser("export-personal", help="Print name/title/body objects for prompts set")
    args = parser.parse_args()
    manifest_path = ROOT / "prompts.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if args.command == "export-personal":
        print(json.dumps([
            {"name": entry["name"], "title": entry["title"],
             "body": (ROOT / "references" / f"{entry['name']}.txt").read_bytes().decode("utf-8")}
            for entry in manifest if entry["scope"] == "personal"
        ], ensure_ascii=False, indent=2))
        return

    prompts = json.loads(args.source.read_text(encoding="utf-8"))
    if not isinstance(prompts, list):
        parser.error("Expected the JSON array returned by prompts list")
    seen = set()
    for prompt in prompts:
        if not isinstance(prompt, dict) or not all(isinstance(prompt.get(k), str) for k in ("name", "title", "body")):
            parser.error("Every prompt needs string name, title, and body fields")
        name = prompt["name"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or name in seen:
            parser.error(f"Invalid or duplicate prompt name: {name!r}")
        if name in BUILTINS:
            parser.error(f"{name} is a built-in; refresh its resolved snapshot separately")
        seen.add(name)

    entries = {entry["name"]: entry for entry in manifest}
    for prompt in prompts:
        name = prompt["name"]
        (ROOT / "references" / f"{name}.txt").write_bytes(prompt["body"].encode("utf-8"))
        entries[name] = {"name": name, "title": prompt["title"], "scope": "personal"}
    manifest_path.write_text(json.dumps(list(entries.values()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Imported {len(prompts)} personal prompts; built-ins and absent entries unchanged")


if __name__ == "__main__":
    main()
