# Hex dictation

Hex (`anomalyco/hex`) is the dictation app on both Macs. It replaced Handy and
FluidVoice on 2026-11-30. MacWhisper and its data were removed from Seqeratop on
2026-12-08.
Their meetings, dictation history, and settings from Seqeratop are archived in
`~/Documents/Archive/dictation-2026-11-30` on that Mac; their app data and
models were deleted. Homebrew cleanup is off, so MacTraitor-Pro keeps the Handy
cask until `brew uninstall --cask handy` runs there.

| Piece                  | Where                                            |
| ---------------------- | ------------------------------------------------ |
| Package (source build) | `packages/hex/` (see its README for Xcode/Metal) |
| Module                 | `modules/desktop/apps/hex.nix`                   |
| Shared preferences     | `config/hex/managed-settings.json`               |
| Vocabulary lists       | `hosts/shared/secrets/hex-vocabulary-*.age`      |
| Phone words exports    | `hosts/shared/secrets/hex-words-*.age`           |
| Runtime words loader   | `config/hex/sync-words.py`                       |
| Recipients             | `hosts/shared/secrets/secrets.nix`               |
| Tracking issue         | `br show dotfiles-hex-vocabulary-hen3`           |

## Hosts

| Host           | `apps.hex`                                                | Vocabulary     |
| -------------- | --------------------------------------------------------- | -------------- |
| MacTraitor-Pro | enabled, signed with the local Apple Development identity | personal       |
| Seqeratop      | enabled, ad-hoc signed                                    | personal, work |
| Meshify        | Arch/Omarchy service, no Nix                              | personal       |

Meshify's personal-only selection is declared in its `hex-sync-words` helper.
Both personal files are encrypted for the two Macs and Meshify's dedicated
`~/.ssh/hex_words_ed25519` identity. Its public key is in `host-keys.nix` and
both personal entries in `secrets.nix`. Meshify is not a work recipient.
No private key needs to leave its host.

## Hotkeys

`managed-settings.json` sets three ways to dictate:

- The MacBook's microphone key, F5 without fn (hold, double-tap to lock;
  `labs.microphone_key`).
- F13, which the PCsensor foot pedal sends while held. On Seqeratop, `pedal-meet`
  (`modules.desktop.apps.pedalMeet`) owns F13 instead: in a Google Meet call in
  Helium each press toggles Meet's mute (Command-D), otherwise holding dictates
  through `hex dictation start/stop`. Hex's own F13 binding is unset there. The pedal stores the key
  itself; program it with `footswitch-f13` ([docs/footswitch.md](../../docs/footswitch.md)).
  The ErgoDox Dictate keys, on the bottom row below V and below M, send the
  same F13 (`config/ergodox/README.md`).
  Nothing else may bind bare F13: a Raycast hotkey on F13 swallows the pedal, and
  BetterDisplay's passive media-key remapping turns Volume Down into F13, so the
  pedal then lowers the volume to mute. `hex.nix` turns that off
  (`audioMediaKeyDisabled`); restart BetterDisplay after a fresh install. Check `hidutil property --get UserKeyMapping`
  for a destination of `30064771176` (0x700000068, F13).
- Hyper+M, from either side's modifiers (`config/ergodox/README.md`).

Hyper is Control+Option+Command without Shift, the chord Spaceman uses. Never
bind Hyper held alone here: it would start dictation on every Spaceman
shortcut. On the MacBook keyboard Raycast's Hyper Key turns Right Option into
Hyper; that setting lives in Raycast's own database and is set by hand
(Settings, Advanced, Hyper Key: Right Option, "Include Shift" off).

Option+Shift+V pastes the last dictation.

## Preferences

Activation runs `hex settings apply` with `managed-settings.json`. Declared keys
overwrite Hex's values; anything not listed stays as set in the window. An
unknown key or bad value applies nothing and prints a warning without failing
the switch. `cancel_hotkey` is deliberately unlisted: Hex 3.7.0 prints its
default as `esc` but rejects `esc` as input, which skipped every other setting.
The JSON lands in the Nix store, so it must never hold credentials
or private terms.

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

On `hey re`, the `hexVocabulary` activation step decrypts each selected file
with `~/.ssh/id_ed25519` using `sync-words.py`. It does not use the agenix
launchd agent, which is not ordered with activation. Plaintext stays in memory,
outside the Nix store, process arguments and loader logs. Hex itself persists
the resulting private words in its normal user-owned application state.

Hex 3.4.0 has no native `.hexwords` import command. The loader uses its
documented, authenticated loopback `/control` API, protocol v4, on both
platforms. It adds vocabulary through `vocabulary-add`, which merges spellings,
and merges replacements into `dictation_processing.default_mode`. Declared
replacement phrases override matching local phrases, ignoring case and
normalizing whitespace for comparison. Later selected files win a replacement
clash. Other local replacements, Global transformations, rewriting settings,
and app-specific modes remain untouched.

All selected files must decrypt and parse before any Hex writes. If one fails,
or Hex is not running, the loader reports failure without printing the words.
The Mac activation still succeeds. Open Hex, make the identity available,
and run `hey re` again. API writes are not one transaction: a failed request
can leave earlier changes applied; rerunning safely completes the merge.

Deleting an entry from a source does not delete it from Hex. Remove retired
terms and replacements in Hex on each host. Terms added locally remain local
unless included in a later encrypted export.

On Meshify, Omarchy installs `hex-sync-words` and the `age` dependency. The
Hex service invokes the helper after startup, without making dictation fail
when enrollment is missing. It reads the shared loader and personal sources
from `~/.config/dotfiles`. After updating that checkout, run `hex-sync-words`
to apply the current personal files without restarting Hex. See the
[Omarchy guide](../../hosts/meshify/omarchy/README.md#encrypted-personal-words).

Check the result with:

```sh
hex vocabulary list --json
hex settings get dictation_processing.default_mode --json
hex settings get labs.vocabulary_biasing   # Hex 3.4: must be true for Parakeet
# Meshify's Hex 3.5.2 instead exposes off/light/normal/strong:
hex settings get vocabulary_boost         # normal on Meshify
```

The first two commands print private words. Inspect them on the host; do not
paste their output into public logs. Offline tests use synthetic words and a
loopback API fixture, not the real app:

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
   then `hey re` with Hex open.
