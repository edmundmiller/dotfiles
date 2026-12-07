# Open Plannotator reviews in a terminal-browser split beside the calling Rex pane.
# Adapted from https://gist.github.com/iliferov/bd6e55a4ee3c48ad4ac0bd5f8e130f2f
{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
with lib;
let
  cfg = config.modules.agents.plannotator.rexBrowser;
  browser = pkgs.writeShellScriptBin "plannotator-rex-browser" ''
    url="$1"
    # Plannotator runs this from agent processes, which may lack a login PATH.
    PATH="$PATH:/etc/profiles/per-user/${config.user.name}/bin:/opt/homebrew/bin"
    block="''${PLANNOTATOR_REX_BLOCK:-''${REX_BLOCK:-}}"

    if [ -n "$block" ] && command -v rex >/dev/null 2>&1; then
      # Absolute path: the Rex server resolves the split command on its own PATH.
      tb=$(command -v terminal-browser)
      if [ -n "$tb" ]; then
        rex split -b "$block" --split=right --focus=false --shell=none -- \
          "$tb" open "$url" >/dev/null 2>&1 && exit 0
      fi
      # Remote host without terminal-browser: Rex forwards the port to its app.
      rex open "$url" >/dev/null 2>&1 && exit 0
    fi

    if [ "$(uname -s)" = Darwin ]; then
      exec /usr/bin/open "$url"
    elif command -v xdg-open >/dev/null 2>&1; then
      exec xdg-open "$url"
    fi
    echo "plannotator-rex-browser: no browser found, open $url yourself" >&2
    exit 1
  '';
in
{
  options.modules.agents.plannotator.rexBrowser.enable = mkOption {
    type = types.bool;
    default = config.modules.agents.plannotator.enable && config.modules.shell.rex.enable;
    defaultText = literalExpression "plannotator.enable && shell.rex.enable";
    description = "Open Plannotator reviews in a terminal-browser split next to the agent's Rex pane.";
  };

  config = mkMerge [
    (mkIf cfg.enable {
      user.packages = [ browser ];
      env.PLANNOTATOR_BROWSER = getExe browser;
    })
    (optionalAttrs isDarwin {
      homebrew.casks = mkIf cfg.enable [ "terminal-browser" ];
    })
  ];
}
