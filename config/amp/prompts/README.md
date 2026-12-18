# Amp prompts

These Markdown files are the source for personal saved prompts in Amp Settings → Prompts. Amp stores saved prompts in account settings; this directory is not an automatically discovered prompt directory and Nix does not deploy it.

To create or update a saved prompt, use the file's stem as its name and its full contents as the prompt body. In an Amp thread with access to these dotfiles, ask Amp to sync that file to the personal saved prompt with the same name.

## Engineering prompts

Run `test-first`, `implement-spec`, `resolve-conflicts`, `try-prototype` or `draft-spec` by name in Amp. Their portable source is the [shared prompt catalog](../../../skills/catalog/using-amp-prompts/SKILL.md). Outside Amp, invoke `using-amp-prompts` with the prompt name, for example `/using-amp-prompts test-first` in Claude Code.

## help-me-help-you

Run `help-me-help-you` at the end of a session with vague feedback to get precise domain terms, clearer feedback wording, and a reusable glossary grounded in that session.

Source: [Rhys Sullivan's post](https://x.com/RhysSullivan/status/2130103968063992187). The prompt adds session evidence and uncertainty handling to the supplied wording.
