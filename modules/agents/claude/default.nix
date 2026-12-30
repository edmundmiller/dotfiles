{
  config,
  inputs,
  lib,
  pkgs,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.agents.claude;
  inherit (config.dotfiles) configDir;

  statusline = pkgs.writeShellApplication {
    name = "claude-statusline";
    runtimeInputs = with pkgs; [
      coreutils
      git
      jq
    ];
    text = builtins.readFile "${configDir}/claude/statusline.sh";
  };

  agentCore = builtins.readFile "${configDir}/agents/core.md";

  miseCfg = attrByPath [ "modules" "shell" "mise" ] { enable = false; } config;
  # https://mise.jdx.dev/agents.html: Claude sources $CLAUDE_ENV_FILE before each
  # Bash command, so this line gives every command the tools and [env] of the
  # directory it runs in. The path is absolute because app-launched sessions
  # lack Homebrew on PATH.
  miseEnvHook = pkgs.writeShellScript "claude-mise-env" ''
    [ -n "''${CLAUDE_ENV_FILE:-}" ] || exit 0
    case "''${SHELL:-}" in */zsh) shell=zsh ;; *) shell=bash ;; esac
    printf 'eval "$(%s hook-env -s %s)"\n' ${escapeShellArg miseCfg.bin} "$shell" >>"$CLAUDE_ENV_FILE"
  '';

  # Claude only auto-loads CLAUDE.md. Tell it to fall back to a repo's
  # AGENTS.md so repos that standardize on that file still get read.
  claudeAgentsFileFallback = ''
    # Agents file

    If no `CLAUDE.md` file is found in the root of the repo, check if there is a root-level
    `AGENTS.md`. If there is, read it and treat it as if it were a `CLAUDE.md` file.

    # Pstack

    Pstack playbooks do not grant authority for external writes or deployment.
    The plugin is Nix-managed and read-only. Before running a bundled TypeScript
    helper, copy the entire poteto-mode scripts directory to a fresh writable
    temporary directory and make the copy user-writable. Run the helper from
    the task's working directory using the copied script's absolute path.
    Its Bun bootstrap may install frozen-lockfile dependencies only in that
    temporary copy and only when network access is allowed. Remove it afterward.
  '';
in
{
  options.modules.agents.claude = {
    enable = mkBoolOpt false;
    pstack.enable = mkBoolOpt cfg.enable;
    # Hosts that use Anthropic's native installer (~/.local/bin/claude) set this false.
    package.enable = mkBoolOpt true;
  };

  config = mkIf (cfg.enable || cfg.pstack.enable) {
    user.packages = mkIf (cfg.enable && cfg.package.enable) [
      pkgs.llm-agents.claude-code
    ];

    home.file =
      optionalAttrs cfg.enable {
        # Claude's global instruction file receives the same bounded semantic core.
        ".claude/CLAUDE.md".text = agentCore + "\n" + claudeAgentsFileFallback;
        ".claude/rules/working-defaults.md".source = "${configDir}/claude/rules/working-defaults.md";
        ".claude/rules/seqera-mcp.md".source = "${configDir}/claude/rules/seqera-mcp.md";
        ".claude/rules/ui-sdk.md".source = "${configDir}/claude/rules/ui-sdk.md";
        ".claude/rules/pr-context.md".source = "${configDir}/claude/rules/pr-context.md";
        ".claude/rules/terraform-freeze.md".source = "${configDir}/claude/rules/terraform-freeze.md";
        ".claude/statusline.sh".source = "${statusline}/bin/claude-statusline";
        # Saved dynamic workflows run as /<name>. Link files, not the directory,
        # so /workflows -> `s` can still save new personal workflows beside them.
        ".claude/workflows" = {
          source = "${configDir}/claude/workflows";
          recursive = true;
        };
        ".claude/skills/rex-workflows".source = "${configDir}/claude/skills/rex-workflows";
      }
      // optionalAttrs (cfg.enable && miseCfg.enable) {
        ".claude/hooks/mise-env.sh".source = miseEnvHook;
      }
      // optionalAttrs cfg.pstack.enable {
        ".claude/pstack-marketplace".source = pkgs.applyPatches {
          name = "pstack-marketplace";
          src = inputs.skills-catalog.inputs.pstack.outPath;
          patches = [ ../../../skills/overlays/pstack/claude-skill-names.patch ];
        };
      };

    home-manager.users.${config.user.name} =
      { lib, ... }:
      {
        # Claude does not discover ~/.agents/skills natively. Expose the shared
        # skills it needs through Claude's own directory.
        home.activation.claude-shared-skill-links = mkIf cfg.enable (
          lib.hm.dag.entryAfter
            [
              "remove-legacy-claude-skills"
              "dotfiles-agent-skills"
              "mise-agent-skill"
            ]
            ''
              ${pkgs.coreutils}/bin/mkdir -p "$HOME/.claude/skills"
              for skill in test-quality github-cli-media lore pe-verify routing-browsers using-amp-prompts version-control${optionalString config.modules.desktop.apps.tldraw.enable " tldraw-offline"}; do
                shared="$HOME/.agents/skills/$skill"
                if [ ! -f "$shared/SKILL.md" ]; then
                  echo "ERROR: shared skill is missing: $shared/SKILL.md" >&2
                  exit 1
                fi
                ${pkgs.coreutils}/bin/ln -sfn \
                  "$shared" \
                  "$HOME/.claude/skills/$skill"
                if [ ! -f "$HOME/.claude/skills/$skill/SKILL.md" ]; then
                  echo "ERROR: Claude skill link did not resolve: $skill" >&2
                  exit 1
                fi
              done
              # mise links its built-in skill itself, and only once it ships one.
              if [ -f "$HOME/.agents/skills/mise/SKILL.md" ]; then
                ${pkgs.coreutils}/bin/ln -sfn "$HOME/.agents/skills/mise" "$HOME/.claude/skills/mise"
              fi
            ''
        );

        # The bootstrap keeps the runtime's hook list, so register this one in place.
        home.activation.claude-mise-env-hook = mkIf (cfg.enable && miseCfg.enable) (
          lib.hm.dag.entryAfter [ "claude-settings-bootstrap" ] ''
            ${pkgs.python3}/bin/python3 ${./claude-mise-env-hook.py} "$HOME/.claude/settings.json"
          ''
        );

        # T3's explicit provider path must follow the selected Claude installation.
        home.activation.t3-claude-settings = mkIf cfg.enable (
          lib.hm.dag.entryAfter [ "writeBoundary" ] ''
            ${pkgs.python3}/bin/python3 ${./t3-claude-settings.py} \
              "$HOME/.t3/userdata/settings.json" \
              ${
                if cfg.package.enable then
                  "\"${pkgs.llm-agents.claude-code}/bin/claude\""
                else
                  "\"$HOME/.local/bin/claude\""
              }
          ''
        );

        home.activation.claude-settings-bootstrap = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
          ${pkgs.python3}/bin/python3 - "$HOME/.claude/settings.json" "${configDir}/claude/settings.json" "${boolToString cfg.enable}" "${boolToString cfg.pstack.enable}" <<'PY'
          import copy
          import json
          import os
          import pathlib
          import sys

          target = pathlib.Path(sys.argv[1])
          template = pathlib.Path(sys.argv[2])
          managed_settings = sys.argv[3] == "true"
          pstack_enabled = sys.argv[4] == "true"
          target.parent.mkdir(parents=True, exist_ok=True)

          try:
              data = json.loads(template.read_text(encoding="utf-8"))
          except Exception:
              data = {}

          try:
              existing = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
          except Exception:
              if not managed_settings:
                  raise
              existing = {}

          retention_days = data["cleanupPeriodDays"]

          if not managed_settings:
              # Plugin-only hosts retain their existing permissions and settings.
              template_data = data
              data = copy.deepcopy(existing)
              for key, name in (
                  ("extraKnownMarketplaces", "cursor-plugins"),
                  ("enabledPlugins", "pstack@cursor-plugins"),
              ):
                  data.setdefault(key, {})[name] = template_data[key][name]

          # Three-way merge against the template applied last time, so runtime
          # writes (auto-mode setup, "always allow" rules, /config toggles,
          # plugin installs) survive rebuilds. Template scalars win; template
          # list entries come first; anything the template dropped since the
          # last rebuild is removed. Retired plugin ids stay removed.
          applied = target.with_name("settings.dotfiles-template.json")
          try:
              previous_template = json.loads(applied.read_text(encoding="utf-8"))
          except Exception:
              previous_template = None

          def merge(template_value, live, previous):
              if isinstance(template_value, dict) and isinstance(live, dict):
                  previous = previous if isinstance(previous, dict) else {}
                  merged = {
                      key: value
                      for key, value in live.items()
                      if key in template_value or key not in previous
                  }
                  for key, value in template_value.items():
                      merged[key] = merge(value, live.get(key), previous.get(key)) if key in live else value
                  return merged
              if isinstance(template_value, list) and isinstance(live, list):
                  previous = previous if isinstance(previous, list) else []
                  return template_value + [
                      item for item in live if item not in template_value and item not in previous
                  ]
              return template_value

          retired = {
              "enabledPlugins": {
                  "claude-code-wakatime@wakatime",
                  "duckdb-skills@claude-plugins-official",
                  "plannotator@plannotator",
                  "plannotator-run@plannotator",
              },
              "extraKnownMarketplaces": {"wakatime", "plannotator"},
          }
          applied_template = copy.deepcopy(data)
          if managed_settings and isinstance(existing, dict):
              data = merge(data, existing, previous_template)
              for section, names in retired.items():
                  for name in names:
                      data.get(section, {}).pop(name, None)

          # Claude deletes transcripts older than this (30 days when unset), so
          # apply it on plugin-only hosts too and never shorten a longer live value.
          data["cleanupPeriodDays"] = max(retention_days, existing.get("cleanupPeriodDays", 0))

          if pstack_enabled:
              data["extraKnownMarketplaces"]["cursor-plugins"]["source"]["path"] = str(
                  target.parent / "pstack-marketplace"
              )
          else:
              data["extraKnownMarketplaces"].pop("cursor-plugins", None)
              data["enabledPlugins"].pop("pstack@cursor-plugins", None)

          # Herdr's Claude installer mutates settings.json to register hooks.
          # Keep those runtime hooks while refreshing the rest from the repo
          # template, and replace old Home Manager symlinks with a writable file.
          if isinstance(existing, dict) and existing.get("hooks"):
              data["hooks"] = existing["hooks"]

          stale_git_ai = "/Users/emiller/.git-ai/bin/git-ai checkpoint claude --hook-input stdin"
          hooks = data.get("hooks") if managed_settings else None
          if isinstance(hooks, dict):
              for event, entries in list(hooks.items()):
                  if not isinstance(entries, list):
                      continue
                  next_entries = []
                  for entry in entries:
                      if not isinstance(entry, dict):
                          next_entries.append(entry)
                          continue
                      hook_list = entry.get("hooks")
                      if not isinstance(hook_list, list):
                          next_entries.append(entry)
                          continue
                      filtered_hooks = [
                          hook
                          for hook in hook_list
                          if not (
                              isinstance(hook, dict)
                              and hook.get("command") == stale_git_ai
                          )
                      ]
                      if filtered_hooks:
                          entry = dict(entry)
                          entry["hooks"] = filtered_hooks
                          next_entries.append(entry)
                  if next_entries:
                      hooks[event] = next_entries
                  else:
                      hooks.pop(event, None)

          if target.is_symlink() or not target.exists() or existing != data:
              tmp = target.with_suffix(target.suffix + ".tmp")
              tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
              if target.exists() or target.is_symlink():
                  target.unlink()
              tmp.replace(target)

          os.chmod(target, 0o600)
          if managed_settings:
              applied.write_text(json.dumps(applied_template, indent=2) + "\n", encoding="utf-8")
          PY
        '';

        # Removes hook entries whose ~/.claude/hooks target is gone, plus the
        # dangling links themselves; the bootstrap never prunes runtime hooks.
        home.activation.claude-stale-hook-cleanup = mkIf cfg.enable (
          lib.hm.dag.entryAfter [ "linkGeneration" "claude-settings-bootstrap" "claude-mise-env-hook" ] ''
            ${pkgs.python3}/bin/python3 ${./claude-stale-hook-cleanup.py} "$HOME/.claude/settings.json"
          ''
        );

        home.activation.claude-mcp-cleanup = mkIf cfg.enable (
          lib.hm.dag.entryAfter [ "writeBoundary" ] ''
            ${pkgs.python3}/bin/python3 ${./claude-mcp-cleanup.py} "$HOME/.claude.json"
          ''
        );
      };
  };
}
