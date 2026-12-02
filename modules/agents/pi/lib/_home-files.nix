{
  builtins,
  configDir,
  agentCore,
  piPkgDeps,
  piPstack,
  piThimble,
  piSettingsValidated,
  piPermissionSystemConfig,
  promptLinks,
  sessionSearchFiles,
}:

let
  # One store copy so ./lib imports still resolve after Pi follows the symlinks.
  piExtensions = builtins.path {
    path = "${configDir}/pi/extensions";
    name = "pi-extensions";
  };
in
promptLinks
// {
  ".pi/agent/AGENTS.md".text = agentCore;
  ".pi/agent/settings.json".text = piSettingsValidated;
  ".pi/agent/keybindings.json".source = "${configDir}/pi/keybindings.json";
  ".pi/agent/themes/dotfiles-herdr.json".source = "${configDir}/pi/themes/dotfiles-herdr.json";
  ".pi/agent/themes/dotfiles-herdr-seqera.json".source =
    "${configDir}/pi/themes/dotfiles-herdr-seqera.json";
  ".pi/agent/extensions/pi-permission-system/config.json" = {
    text = piPermissionSystemConfig;
    # The extension saves toggles by replacing this symlink. Reclaim the
    # repository-owned policy on activation without accumulating backup files.
    force = true;
  };
  ".pi/agent/packages/pistack".source = piPstack;
  ".pi/agent/packages/pi-thimble".source = piThimble;
}
// sessionSearchFiles
// {
  ".pi/agent/extensions/process-info.ts".source = "${piExtensions}/process-info.ts";
  ".pi/agent/extensions/critique.ts".source = "${piExtensions}/critique.ts";
  ".pi/agent/extensions/commit-review.ts".source = "${piExtensions}/commit-review.ts";
  ".pi/agent/extensions/review.ts".source = "${piExtensions}/review.ts";
  ".pi/agent/extensions/lazy-plannotator.ts".source = "${piExtensions}/lazy-plannotator.ts";
  ".pi/agent/extensions/lib/lazy-extension.ts".source = "${piExtensions}/lib/lazy-extension.ts";
  ".pi/agent/extensions/lib/commit-review-logic.ts".source =
    "${piExtensions}/lib/commit-review-logic.ts";
  ".pi/agent/extensions/lib/commit-config.ts".source = "${piExtensions}/lib/commit-config.ts";
  ".pi/agent/extensions/lib/commit-model.ts".source = "${piExtensions}/lib/commit-model.ts";
  ".pi/agent/extensions/lib/review-git.ts".source = "${piExtensions}/lib/review-git.ts";
  ".pi/agent/extensions/lib/review-screen.ts".source = "${piExtensions}/lib/review-screen.ts";
  ".pi/agent/extensions/generate-commit-message.ts".source =
    "${piExtensions}/generate-commit-message.ts";
  ".pi/agent/extensions/sub-limits.ts".source = "${piExtensions}/sub-limits.ts";
  ".pi/agent/extensions/pi-tool-display/config.json".text = builtins.toJSON {
    registerReadToolOverride = false;
    registerBashToolOverride = false;
    registerToolOverrides = {
      read = false;
      bash = false;
    };
  };

  ".pi/agent/extensions/prompt-url-widget.ts".source = "${piExtensions}/prompt-url-widget.ts";
  ".pi/overwatch/config.json".text = ''
    {
      "dashboard": {
        "identity": "both",
        "showColumnHeader": true
      }
    }
  '';

  ".config/dotfiles/packages/pi-packages/pi-agentmap/node_modules".source =
    "${piPkgDeps.pi-agentmap}/node_modules";
  ".config/dotfiles/packages/pi-packages/pi-ast-grep/node_modules".source =
    "${piPkgDeps.pi-ast-grep}/node_modules";
  ".config/dotfiles/packages/pi-packages/pi-dcp/node_modules".source =
    "${piPkgDeps.pi-dcp}/node_modules";
}
