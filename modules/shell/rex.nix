{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.shell.rex;
  rexJj = pkgs.writeShellScriptBin "rex-jj" ''
    exec ${pkgs.python3}/bin/python3 ${../../config/rex/jj-workspace.py} "$@"
  '';
  # Read-only survey of agents lost in a Rex restart; `--resume BLOCK` relaunches picked panes.
  rexResumeAgents = pkgs.writeShellScriptBin "rex-resume-agents" ''
    exec ${pkgs.python3}/bin/python3 ${../../config/rex/resume-agents.py} "$@"
  '';
  undoRoot = "${pkgs.my.rex-undo}/share/rex-undo-extension";
  annotationRoot = "${pkgs.my.rex-annotation}/share/rex-annotation";
  # Rex ships its CLI inside the app bundle; put it on PATH for agent shells,
  # which inherit neither the Rex pane's environment nor a login PATH.
  rexCli = pkgs.writeShellScriptBin "rex" ''
    for cli in \
      ''${REX_BIN_DIR:+"$REX_BIN_DIR/rex"} \
      "$HOME/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex" \
      "/Applications/Rex.app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex" \
      "$HOME/Applications/Rex.app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex"; do
      if [ -x "$cli" ]; then exec "$cli" "$@"; fi
    done
    echo "rex: cannot find the Rex CLI; install the Rex app" >&2
    exit 127
  '';
  undoSetup = optionalString isDarwin ''
    dofile("${undoRoot}/rex-undo/undo.lua").setup{
      dir = "${undoRoot}/rex-undo",
      rex = "${rexCli}/bin/rex",
      key = "cmd+shift+t",
      history = 50,
    }
  '';
  undoHook = pkgs.writeShellScript "rex-undo-claude-session-start" ''
    exec /bin/sh ${undoRoot}/hooks/claude-session-start.sh
  '';
  leafSetup = optionalString cfg.leaf.enable ''
    dofile("${pkgs.my.leaf-reader}/share/leaf-reader/leaf/init.lua").setup{
      bin = { "${pkgs.my.leaf-reader}/bin/leaf" },
    }
  '';
  slackRex = pkgs.my.slack-rex;
  # Upstream's five Alt+Cmd shortcuts are off; Ctrl+C Shift+S opens or focuses
  # the dedicated Slack session. The palette still lists every Slack action.
  slackSetup = optionalString cfg.slack.enable ''
    dofile("${slackRex}/share/slack-rex/slack.lua").setup{
      bin = "${slackRex}/bin/slack-rex",
      bindings = false,
    }
    rex.bind("ctrl+c>shift+s", "slack_open")
  '';
  durable = pkgs.my.rex-durable;
  durableSetup = optionalString cfg.durable.enable ''
    dofile("${../../config/rex/durable.lua}")("${durable}/bin/rex-durable")
  '';
  headSetup = optionalString cfg.head.enable ''
    dofile("${../../config/rex/head.lua}"){
      rex = "${if isDarwin then "${rexCli}/bin/rex" else "rex"}",
      script = "${../../config/rex/space.lua}",
    }
  '';
  rexImage = pkgs.writeShellApplication {
    name = "rex-image";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.chafa
    ];
    text = builtins.readFile ../../config/rex/image.sh;
  };
  themeFile =
    {
      catppuccin = ../../config/rex/themes-catppuccin.json;
      seqera = ../../config/rex/themes-seqera.json;
    }
    .${config.modules.desktop.term.themeStack.variant};
  agentStatus = pkgs.writeTextFile {
    name = "rex-agent-status";
    destination = "/bin/rex-agent-status";
    executable = true;
    text = builtins.readFile ../../config/rex/hooks/agent-status.sh;
  };
  agentStatusCmd = "${agentStatus}/bin/rex-agent-status";
  # Agent -> hook event -> [ state, message ] for Rex's OSC 7501 program status.
  agentHooks = builtins.toJSON {
    claude = {
      file = ".claude/settings.json";
      events = {
        SessionStart = [
          "idle"
          ""
        ];
        UserPromptSubmit = [
          "working"
          ""
        ];
        PreToolUse = [
          "working"
          ""
        ];
        Notification = [
          "blocked"
          "Needs attention"
        ];
        Stop = [
          "done"
          ""
        ];
        SessionEnd = [
          "clear"
          ""
        ];
      };
    };
    codex = {
      file = ".codex/hooks.json";
      events = {
        SessionStart = [
          "idle"
          ""
        ];
        UserPromptSubmit = [
          "working"
          ""
        ];
        PostToolUse = [
          "working"
          ""
        ];
        PermissionRequest = [
          "blocked"
          "Needs approval"
        ];
        Stop = [
          "done"
          ""
        ];
      };
    };
  };
  themeIDs = listToAttrs (
    map (theme: nameValuePair theme.appearance theme.id) (
      builtins.fromJSON (builtins.readFile themeFile)
    )
  );
in
{
  options.modules.shell.rex = {
    enable = mkBoolOpt false;
    leaf.enable = mkBoolOpt false;
    # Terminal Slack client (macOS: credentials live in the login Keychain).
    slack.enable = mkBoolOpt false;
    head.enable = mkBoolOpt false;
    image.enable = mkBoolOpt false;
    durable.enable = mkBoolOpt false;
    durable.watch = mkBoolOpt false;
  };

  config = mkIf cfg.enable (
    {
      # The Rex app (currently macOS-only) is installed separately. Nix owns its config
      # and installs neorex on Darwin.
      # The Linux Rex server is configured separately through services.rex.
      home.configFile."rex/git-changes.lua".source = ../../config/rex/git-changes.lua;
      home.configFile."rex/init.lua".text =
        builtins.replaceStrings
          [ "@rexJj@" "@rexOrchestrate@" "-- @rexUndo@" "-- @rexLeaf@" "-- @rexDurable@" "-- @rexHead@" ]
          [
            "${rexJj}/bin/rex-jj"
            "${config.dotfiles.configDir}/rex/orchestrate.lua"
            undoSetup
            leafSetup
            durableSetup
            headSetup
          ]
          (builtins.readFile "${config.dotfiles.configDir}/rex/init.lua")
        + slackSetup
        # Load only the patched component. A second rexd install would bind
        # the upstream send, review, merge and cleanup actions again.
        + optionalString isDarwin ''
          dofile("${pkgs.my.neorex}/share/neorex/runtime/rex/neorex.lua")
          -- Module mode skips the default Cmd+Shift+O and bookmark bindings.
          assert(loadfile("${annotationRoot}/rex/annotate.lua"))("module").setup{
            key = "ctrl+s>o", bookmarks_key = false,
          }
          do
            local root = "${pkgs.my.rex-stack-github}"
            local path = package.path
            package.path = root .. "/share/?.lua;" .. path
            require("rexstack.github"){ dir = root, rex = "${rexCli}/bin/rex" }
            package.path = path
          end
        '';
      "user.packages" = [
        rexJj
        rexResumeAgents
      ]
      ++ optionals isDarwin [
        pkgs.my.neorex
        pkgs.my.rexd
        pkgs.go
        pkgs.gh
        rexCli
      ]
      ++ optionals cfg.leaf.enable [ pkgs.my.leaf-reader ]
      ++ optionals cfg.slack.enable [ slackRex ]
      ++ optionals cfg.image.enable [ rexImage ]
      ++ optionals cfg.durable.enable [ durable ];
      modules.shell.bypane.enable = mkDefault true;
      # Rex SDK tools for Claude's Code Mode; Pi loads them natively.
      modules.agents.mcp.servers.rex.enable = mkDefault config.modules.agents.claude.enable;
    }
    // optionalAttrs isDarwin {
      modules.agents.pi.extraPackages = mkIf config.modules.agents.pi.enable [ annotationRoot ];
      # Same job as `slack-rex service install`, minus auto-update: Nix owns the binary.
      launchd.user.agents.slack-rex = mkIf cfg.slack.enable {
        serviceConfig = {
          Label = "com.kvkenyon.slack-rex.daemon";
          ProgramArguments = [
            "${slackRex}/bin/slack-rex"
            "daemon"
          ];
          RunAtLoad = true;
          KeepAlive = true;
          ThrottleInterval = 3;
          ProcessType = "Background";
        };
      };
      launchd.user.agents.rex-durable = mkIf (cfg.durable.enable && cfg.durable.watch) {
        command = "${durable}/bin/rex-durable mode=watch";
        serviceConfig = {
          RunAtLoad = true;
          KeepAlive = true;
          ThrottleInterval = 10;
          ProcessType = "Background";
          EnvironmentVariables = {
            HOME = config.user.home;
            PATH = "${config.user.home}/.nix-profile/bin:/etc/profiles/per-user/${config.user.name}/bin:/run/current-system/sw/bin:/usr/bin:/bin:/usr/sbin:/sbin";
          };
          StandardOutPath = "${config.user.home}/Library/Logs/rex-durable.log";
          StandardErrorPath = "${config.user.home}/Library/Logs/rex-durable.err.log";
        };
      };
      system.defaults.CustomUserPreferences."com.superlogical.rex" = {
        "Workspace.tabStyle" = "vertical";
        "Workspace.lightThemeID" = themeIDs.light;
        "Workspace.darkThemeID" = themeIDs.dark;
        "Workspace.terminalUseThemePalette" = true;
      };

      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          # Rex stores imported themes as JSON inside NSData, not a plist array.
          # Merge Rex status hooks into the runtime-mutated Claude and Codex hook
          # files. Existing hooks are kept; stale rex-agent-status entries are replaced.
          home.activation.rexAgentStatusHooks = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
            ${pkgs.python3}/bin/python3 - "$HOME" ${lib.escapeShellArg agentStatusCmd} ${lib.escapeShellArg agentHooks} ${lib.escapeShellArg (toString undoHook)} <<'PY'
            import json, pathlib, sys

            home, cmd, spec, undo_hook = pathlib.Path(sys.argv[1]), sys.argv[2], json.loads(sys.argv[3]), sys.argv[4]
            for agent, conf in spec.items():
                path = home / conf["file"]
                if not path.is_file() or path.is_symlink():
                    continue
                data = json.loads(path.read_text(encoding="utf-8"))
                hooks = data.setdefault("hooks", {})
                for event, (state, msg) in conf["events"].items():
                    entries = []
                    for entry in hooks.get(event, []):
                        entry["hooks"] = [
                            h for h in entry.get("hooks", [])
                            if "rex-agent-status" not in h.get("command", "")
                            and not (agent == "claude" and event == "SessionStart" and (
                                "rex-undo-claude-session-start" in h.get("command", "")
                                or ("rex-undo" in h.get("command", "") and "claude-session-start.sh" in h.get("command", ""))
                            ))
                        ]
                        if entry["hooks"]:
                            entries.append(entry)
                    command = f"{cmd} {agent} {state}" + (f" '{msg}'" if msg else "")
                    entries.append({"hooks": [{"type": "command", "command": command, "timeout": 5}]})
                    if agent == "claude" and event == "SessionStart":
                        entries.append({"hooks": [{"type": "command", "command": undo_hook, "timeout": 5}]})
                    hooks[event] = entries
                tmp = path.with_suffix(path.suffix + ".tmp")
                tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
                tmp.replace(path)
            PY
          '';

          home.activation.rexThemes = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
            run /usr/bin/defaults write com.superlogical.rex Workspace.customThemes -data \
              "$(/usr/bin/xxd -p ${themeFile} | /usr/bin/tr -d '\n')"
          '';
        };
    }
  );
}
