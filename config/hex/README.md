# Hex dictation

Hex (`anomalyco/hex`) is the dictation app on both Macs. It replaced Handy and
FluidVoice on 2026-11-30; MacWhisper is still installed for file transcription.

| Piece                  | Where                                            |
| ---------------------- | ------------------------------------------------ |
| Package (source build) | `packages/hex/` (see its README for Xcode/Metal) |
| Module                 | `modules/desktop/apps/hex.nix`                   |
| Shared preferences     | `config/hex/managed-settings.json`               |
| Vocabulary lists       | `hosts/shared/secrets/hex-vocabulary-*.age`      |
| Recipients             | `hosts/shared/secrets/secrets.nix`               |
| Tracking issue         | `br show dotfiles-hex-vocabulary-hen3`           |

## Hosts

| Host           | `apps.hex`                                                | Vocabulary     |
| -------------- | --------------------------------------------------------- | -------------- |
| MacTraitor-Pro | enabled, signed with the local Apple Development identity | personal       |
| Seqeratop      | enabled, ad-hoc signed                                    | personal, work |

## Hotkeys

`managed-settings.json` sets three ways to dictate:

- Right Option (hold, double-tap to lock).
- F13, which the PCsensor foot pedal sends while held. The pedal stores the key
  itself; program it with `footswitch-f13` ([docs/footswitch.md](../../docs/footswitch.md)).
  Nothing else may bind bare F13: a Raycast hotkey on F13 swallows the pedal.
- Ctrl+Option+Command+M, which is the ErgoDox thumb Hyper key plus M
  (`config/ergodox/README.md`).

Option+Shift+V pastes the last dictation.

## Preferences

Activation runs `hex settings apply` with `managed-settings.json`. Declared keys
overwrite Hex's values; anything not listed stays as set in the window. An
unknown key or bad value applies nothing and prints a warning without failing
the switch. The JSON lands in the Nix store, so it must never hold credentials
or private terms.

## Vocabulary

Hex biases transcription toward a list of terms, each with optional "sounds
like" spellings. The lists are private, so they live in agenix files rather
than `managed-settings.json`:

- `hex-vocabulary-personal.age` decrypts on MacTraitor-Pro and Seqeratop.
- `hex-vocabulary-work.age` decrypts only on Seqeratop, so work terms never
  reach the personal Mac.

A host picks its lists with `modules.desktop.apps.hex.vocabularySecrets`.

### File format

One term per line, spellings after a pipe, comma-separated. `#` starts a
comment line.

```
Nextflow | next flow, next floor
nf-core | nf core
FluidVoice
```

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

### How it reaches Hex

On `hey re`, the `hexVocabulary` activation step decrypts each selected file
with `~/.ssh/id_ed25519` and runs `hex vocabulary add` for every line. The
plaintext stays in memory. It does not use the agenix launchd agent, which is
not ordered with activation.

`hex vocabulary add` talks to the running app, so Hex must be open. If it is
not, the step prints `add failed (is Hex running?)` and the rebuild still
succeeds; open Hex and run `hey re` again. A file the host cannot decrypt is
skipped with a message.

Merging only adds. Deleting a line from a file does not remove the term from
Hex; run `hex vocabulary remove <term>` on each host. Terms added in the Hex
window stay until removed.

Check the result with:

```sh
hex vocabulary list --json
hex settings get labs.vocabulary_biasing   # must be true for Parakeet
```

## Adding a host or a list

1. Add the host's `~/.ssh/id_ed25519.pub` to `host-keys.nix` and to the
   recipients of each list it should read, then re-key from
   `hosts/shared/secrets/` with `agenix -r -i ~/.ssh/id_ed25519`.
2. For a new list, extend the `enum` in `vocabularySecrets` and add the
   `hex-vocabulary-<name>.age` entry to `secrets.nix`.
3. Set `vocabularySecrets` in the host file, run `hey check --platform darwin`,
   then `hey re` with Hex open.
