# Hex dictation

Hex (`anomalyco/hex`) is the dictation app on both Macs. It replaced Handy and
FluidVoice on 2026-11-30. MacWhisper and its data were removed from Seqeratop on
2026-12-08.
Their meetings, dictation history, and settings from Seqeratop are archived in
`~/Documents/Archive/dictation-2026-11-30` on that Mac; their app data and
models were deleted. Homebrew cleanup is off, so MacTraitor-Pro keeps the Handy
cask until `brew uninstall --cask handy` runs there.

| Piece                | Where                                       |
| -------------------- | ------------------------------------------- |
| Signed release       | `packages/blood-hex/`                       |
| Module               | `modules/desktop/apps/hex.nix`              |
| Shared preferences   | `config/hex/managed-settings.json`          |
| Blood row renderer   | `modules/desktop/apps/_hex-blood.nix`       |
| Dictation mode spec  | `config/hex/dictation-modes.json`           |
| Vocabulary lists     | `hosts/shared/secrets/hex-vocabulary-*.age` |
| Phone words exports  | `hosts/shared/secrets/hex-words-*.age`      |
| Runtime words loader | `config/hex/sync-words.py`                  |
| Recipients           | `hosts/shared/secrets/secrets.nix`          |
| Tracking issue       | `br show dotfiles-hex-vocabulary-hen3`      |

## Hosts

| Host           | `apps.hex`                   | Vocabulary     |
| -------------- | ---------------------------- | -------------- |
| MacTraitor-Pro | vendor-signed Blood          | personal       |
| Seqeratop      | vendor-signed Blood          | personal, work |
| Meshify        | Arch/Omarchy service, no Nix | personal       |

MacTraitor-Pro and Meshify also add directory names from `hosts/` on each
sync, skipping `shared`, `spares` and names starting with `.` or `_`.
Seqeratop skips discovery. Explicit vocabulary takes precedence over directory
names, and removing a directory does not delete a word from Hex.

Meshify's personal-only selection is declared in its `hex-sync-words` helper.
Both personal files are encrypted for the two Macs and Meshify's dedicated
`~/.ssh/hex_words_ed25519` identity. Its public key is in `host-keys.nix` and
both personal entries in `secrets.nix`. Meshify is not a work recipient.
No private key needs to leave its host.

## Blood installation

Both Macs pin the [vendor-signed beta.25 build 2364](https://github.com/anomalyco/hex/actions/runs/52562110134).
Quit Hex before switching. Run `hey check --platform darwin` and
`hey re`, then open `~/Applications/Hex.app`. Update through Nix only.

Run `hey re` from a terminal with App Management (System Settings, Privacy &
Security). Without it darwin-rebuild aborts after the sudo prompt, so `hey re`
now probes first and names the app to allow.

### Permissions

Hex asks for Microphone, Input Monitoring and Accessibility; Accessibility is
only for pasting. Click each **Open Settings** button in Hex so macOS lists the
app. On macOS 27 the Accessibility grant appears as a System & App Protection
Override sheet for Hex.app ("Your Mac will not be able to protect your data
from Hex.app"); confirm each section with OK.

Grants follow the signature. When it changes (Rust Hex to Blood), Settings keeps
stale entries with the old icon and `+` cannot add the new app. The
`hexPermissions` activation step resets them when the designated requirement
changes and says so. By hand, then relaunch Hex and use the buttons again:

```sh
for s in Microphone Accessibility ListenEvent PostEvent; do tccutil reset $s anomaly.hex; done
```

Blood activation verifies seven-day dictation retention before importing
anything. It leaves Rust dictations in place. A separate `hexMeetings` step
copies meetings (including audio) once to `~/.blood-hex/meetings`, the
release MCP archive. It writes the Blood profile in `managed-settings.json`
(see Preferences) rather than importing classic state. The loader pipes
terms to Blood's importer and merges phone replacements in SQLite. Restart
Blood to pick up new settings and words.

Hex Shortcuts registers only its configured global hotkeys with macOS. It
needs no Input Monitoring, Accessibility or System & App Protection Override.
It sends `start`, `cancel` and `stop` to `~/.blood-hex/ctl.sock`. Hold to
dictate, or double-tap the same shortcut to lock and press again to stop.
Hex itself handles the Mic key and pasting, with its own permissions.
Check Mic without macOS Dictation, bare
F13, both sides of Hyper+M, Option+Shift+V and a real meeting. On Seqeratop
the separate Meet agent still needs keyboard access for F13 and sends
`start`/`stop` to `~/.blood-hex/ctl.sock` outside calls.

## Hotkeys

Three ways to dictate:

- The MacBook's microphone key, F5 without fn (hold, double-tap to lock;
  Blood's `hotkey` setting, `custom:auto:Key176`).
- F13, which the PCsensor foot pedal sends while held. On Seqeratop, `pedal-meet`
  (`modules.desktop.apps.pedalMeet`) owns F13 instead: in a Google Meet call in
  Helium each press toggles Meet's mute (Command-D), otherwise holding dictates
  through the Blood control socket. Hex's own F13 binding is unset there. The pedal stores the key
  itself; program it with `footswitch-f13` ([docs/footswitch.md](../../docs/footswitch.md)).
  The ErgoDox Dictate keys, on the bottom row below V and below M, send the
  same F13 (`config/ergodox/README.md`).
  Nothing else may bind bare F13: a Raycast hotkey on F13 swallows the pedal, and
  BetterDisplay's passive media-key remapping turns Volume Down into F13, so the
  pedal then lowers the volume to mute. `hex.nix` turns that off
  (`audioMediaKeyDisabled`); restart BetterDisplay after a fresh install. Check `hidutil property --get UserKeyMapping`
  for a destination of `30064771176` (0x700000068, F13).
- Hyper+M, from either side's modifiers (`config/ergodox/README.md`).

Hex Shortcuts registers F13 and Hyper+M (`apps.hex.shortcuts.f13` and
`.hyperM`, both on by default).

Hyper is Control+Option+Command without Shift, the chord Spaceman uses. Never
bind Hyper held alone here: it would start dictation on every Spaceman
shortcut. On the MacBook keyboard Raycast's Hyper Key turns Right Option into
Hyper; that setting lives in Raycast's own database and is set by hand
(Settings, Advanced, Hyper Key: Right Option, "Include Shift" off).

Keep the seven capture shortcuts set to `none`. Removing those rows makes
Hex claim Hyper+1 through Hyper+7 again, including Hyper+3 for text capture.
Spaceman uses those digits to switch workspaces.

Option+Shift+V pastes the last dictation (`paste_last_hotkey`).

## Preferences

`managed-settings.json` is the Blood profile both Macs share:

- `settings`: rows of Blood's `settings` table in
  `~/.blood-hex/history.sqlite`, as Blood stores them (`"1"`/`"0"` for
  switches). Blood's defaults apply to absent keys. `history_retention` is
  required.
- `modes`: per-app dictation modes, replacing Blood's list on every
  activation. One mode is `global`; the others match `apps` (names or bundle
  IDs) or website `hosts`, with a `style` of `verbatim`, `polished`,
  `casual` or `notes`. Other fields and defaults are in
  `dictation-modes.json`, which Nix and `--export` both read.

The module types these options and renders the exact Blood rows at
evaluation time (`_hex-blood.nix`). A missing `history_retention`, a Blood
state key, an unknown mode field or style, duplicate ids, or not exactly one
global mode fails `hey check`, before activation. Activation receives one
manifest (rows, public vocabulary, encrypted list paths) and only writes and
verifies it. Meshify has no Nix, so `sync-words.py --settings` renders its
`hosts/meshify/omarchy/config/blood-hex/settings.json` in Python; the Hex
tests require both renderers to produce identical rows for both profiles.

Vocabulary, replacements and updater state are not preferences and stay out
of the file. Activation lists any other local rows it does not declare, by
name, so drift is visible.

To keep a change made in Hex's window, export the live profile, review the
diff and rebuild:

```sh
python3 config/hex/sync-words.py --export ~/.blood-hex/history.sqlite \
  > config/hex/managed-settings.json
jj diff config/hex/managed-settings.json
```

Activation otherwise overwrites declared keys and the whole mode list; restart
Hex afterwards. Never put private terms or credentials in the JSON: it goes
into the Nix store.

## Vocabulary

Hex biases transcription toward a list of terms, each with optional "sounds
like" spellings. The lists are private, so they live in agenix files rather
than `managed-settings.json`:

- `hex-vocabulary-personal.age` decrypts on MacTraitor-Pro, Seqeratop and Meshify.
- `hex-vocabulary-work.age` decrypts only on Seqeratop, so work terms never
  reach the personal Mac.
- `hex-words-personal.age` contains the personal phone export, encrypted for
  the same personal recipients. It supplements the original personal vocabulary;
  re-keying preserved the original list's plaintext byte-for-byte.

A Mac picks its lists with `modules.desktop.apps.hex.vocabularySecrets`.
Each selection reads its legacy vocabulary and its words export if present.

Public tool names need no encryption. The module that enables a tool adds
them to `modules.desktop.apps.hex.vocabulary` (term to spellings), which
the manifest carries in plaintext; an encrypted list's entry for the same
term wins. For example
`agents.pi.roam` adds "Pi Roam". These values reach the Nix store, so never
private or work words. Meshify has no Nix modules and gets none of them.

### File format

One term per line, spellings after a pipe, comma-separated. `#` starts a
comment line.

```
Nextflow | next flow, next floor
nf-core | nf core
FluidVoice
```

The `hex-words-<name>.age` plaintext is a version 1 `.hexwords` JSON export.
It carries vocabulary with optional `soundsLike` spellings, and replacements
with `heard` and `write` fields. An empty `write` deletes the heard phrase.
The loader accepts valid v1 exports, not arbitrary future versions. It rejects
malformed fields instead of partially accepting an export.

Hex replaces an exact "sounds like" match every time it hears one, without
scoring. Never use everyday phrases as spellings: "and of course" as a spelling
of nf-core turns every "and of course" into "nf-core". Parakeet reads only the
first 64 terms across all lists.

### Editing a list

From `hosts/shared/secrets/`, with a terminal attached:

```sh
agenix -e hex-vocabulary-personal.age -i ~/.ssh/id_ed25519
```

The editing Mac must be a recipient of that file. Only Seqeratop can edit the
work list. `agenix -e` copies stdin instead of opening `$EDITOR` when stdin is
not a terminal, and that copy fails here, so scripts must encrypt with `age -r`
for each recipient in `secrets.nix` instead. Commit the new `.age` file before
rebuilding; the flake ignores untracked files.

### Updating from the phone

Export **Words file → Share…** from Hex on the phone. Keep the plaintext
export outside the checkout. Encrypt it for the declared recipients before
placing it in Git. For a personal export, from `hosts/shared/secrets/`:

```sh
age -R <(nix eval --raw --file secrets.nix \
  --apply 's: builtins.concatStringsSep "\n" s."hex-words-personal.age".publicKeys') \
  -o hex-words-personal.age /path/outside/checkout/hex-words.hexwords
```

Do not replace the legacy file with a fresh phone export: it would drop the
original desktop terms and their spellings. Split mixed personal/work exports
before encryption. Never put private words in `managed-settings.json`, tests,
documentation or an unencrypted tracked export. This is one-way distribution
from encrypted Git sources, not automatic phone/cloud synchronization.

### How it reaches Hex

On `hey re`, the `hexSettings` activation step decrypts each selected file
with `~/.ssh/id_ed25519` using `sync-words.py`. It does not use the agenix
launchd agent, which is not ordered with activation. Plaintext stays in memory,
outside the Nix store, process arguments and loader logs. Hex itself persists
the resulting private words in its normal user-owned application state.

The Mac loader decrypts and validates all selected files before writing. It
verifies retention and vocabulary through the Blood CLI and merges settings
and replacements in a SQLite transaction. Failure stops activation; correct
the cause and rerun `hey re`. Earlier CLI writes may already have succeeded.

Deleting an entry from a source does not delete it from Hex. Remove retired
terms and replacements in Hex on each host. Terms added locally remain local
unless included in a later encrypted export.

On Meshify, Omarchy installs `hex-sync-words` and the `age` dependency. The
Hex service invokes the helper after startup, without making dictation fail
when enrollment is missing. It reads the shared loader and personal sources
from `~/.config/dotfiles`. After updating that checkout, run `hex-sync-words`
to apply the current personal files without restarting Hex. See the
[Omarchy guide](../../hosts/meshify/omarchy/README.md#encrypted-personal-words).

On Macs, inspect `hex vocab export-hexwords` privately. Meshify uses the
classic control API; inspect `hex vocabulary list --json` there. Do not paste
either output into logs. Offline tests use synthetic words:

```sh
python3 -m unittest -v tests.test_hex_words
hey check config/hex modules/desktop/apps/hex.nix hosts/shared/secrets
```

The `hex-words` Nix check also runs the fixture tests with real age encryption.
These checks do not prove host activation or actual dictation output.

## Weekly review

Once a week, open a local coding agent in this dotfiles checkout on the machine
you dictate on and send:

```text copy Copy Weekly Review
Use reviewing-hex-vocabulary for my weekly Hex review.
```

The [review skill](../../.agents/skills/reviewing-hex-vocabulary/SKILL.md)
reads the last seven days, proposes at most five recurring mishearings, and
asks which fixes to apply. Reply with the numbers or "apply all". It verifies
the saved vocabulary without changing the pedal, models, or history retention.
Repeat on each machine whose dictations you want reviewed.

History enters the current agent's model context, so use a work-approved agent
on Seqeratop. Run locally, not in an Amp orb. The skill lives in this checkout
and needs no Nix rebuild; if your agent does not discover it, ask it to read
`.agents/skills/reviewing-hex-vocabulary/SKILL.md` directly. Update the checkout
on each host before first use.

Fixes remain local unless you also ask to save them to the encrypted personal
or work source. No weekly job or reminder is installed.

## Adding a host or a list

1. Add the host's public recipient key to `host-keys.nix` and to the
   recipients of each list it should read. Re-encrypt only those files on
   an existing recipient host, preserving plaintext and existing recipients.
   Keep private keys on-device. Macs use `~/.ssh/id_ed25519`; Meshify's helper
   explicitly selects `~/.ssh/hex_words_ed25519`.
2. For a new list, extend the `enum` in `vocabularySecrets` and add the
   `hex-vocabulary-<name>.age` entry to `secrets.nix`. A phone words export
   uses `hex-words-<name>.age` with the same recipients.
3. Set `vocabularySecrets` in the host file, run `hey check --platform darwin`,
   then `hey re` with Hex closed.
