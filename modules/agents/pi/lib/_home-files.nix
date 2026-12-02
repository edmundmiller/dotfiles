{
  builtins,
  configDir,
  agentCore,
  classifierModel,
  piPkgDeps,
  piPstack,
  piThimble,
  piMpl,
  piSettingsValidated,
  piPermissionSystemConfig,
  promptLinks,
  statusUi,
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
  ".pi/agent/@wierdbytes/pi-autoname/settings.json".text = builtins.toJSON {
    enabled = true;
    target = "both";
    mode = "first";
    model = "openai-codex/gpt-6-luna";
    thinking = "off";
    fallback = false;
  };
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
  ".pi/agent/packages/pi-mpl".source = piMpl;
  ".pi/agent/extensions/process-info.ts".source = "${piExtensions}/process-info.ts";
  ".pi/agent/extensions/selective-discovery.ts".source = "${piExtensions}/selective-discovery.ts";
  ".pi/agent/extensions/tool-feedback.ts".source = "${piExtensions}/tool-feedback.ts";
  ".pi/agent/extensions/critique.ts".source = "${piExtensions}/critique.ts";
  ".pi/agent/extensions/commit-review.ts".source = "${piExtensions}/commit-review.ts";
  ".pi/agent/extensions/review.ts".source = "${piExtensions}/review.ts";
  ".pi/agent/extensions/lib/commit-review-logic.ts".source =
    "${piExtensions}/lib/commit-review-logic.ts";
  ".pi/agent/extensions/lib/commit-config.ts".source = "${piExtensions}/lib/commit-config.ts";
  ".pi/agent/extensions/lib/commit-model.ts".source = "${piExtensions}/lib/commit-model.ts";
  ".pi/agent/extensions/lib/review-git.ts".source = "${piExtensions}/lib/review-git.ts";
  ".pi/agent/extensions/lib/review-screen.ts".source = "${piExtensions}/lib/review-screen.ts";
  ".pi/agent/extensions/generate-commit-message.ts".source =
    "${piExtensions}/generate-commit-message.ts";
  ".pi/agent/extensions/sub-limits.ts" = {
    enable = statusUi;
    source = "${piExtensions}/sub-limits.ts";
  };
  # pi-sub-bar reads this preset; without it the default boxed widget wraps.
  ".pi/agent/pi-sub-bar-settings.json" = {
    enable = statusUi;
    source = "${configDir}/pi/pi-sub-bar-settings.json";
  };
  ".pi/agent/extensions/compact-footer.ts".source = "${piExtensions}/compact-footer.ts";

  ".pi/agent/extensions/prompt-url-widget.ts".source = "${piExtensions}/prompt-url-widget.ts";
  ".pi/agent/extensions/session-highlights.ts" = {
    enable = classifierModel != null;
    text = ''
      import sessionHighlights from "${piExtensions}/session-highlights.ts";
      export default (pi) => sessionHighlights(pi, ${builtins.toJSON classifierModel});
    '';
  };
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
  ".config/dotfiles/packages/pi-packages/pi-dcp/node_modules".source =
    "${piPkgDeps.pi-dcp}/node_modules";
}
