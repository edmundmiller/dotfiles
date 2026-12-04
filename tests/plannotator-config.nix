{
  inputs,
  root ? ../.,
  pkgs ? import inputs.nixpkgs {
    system = builtins.currentSystem;
    config = { };
    overlays = [ ];
  },
}:
let
  inherit (inputs.nixpkgs) lib;
  runtimes = [
    "pi"
    "claude"
    "codex"
    "opencode"
    "amp"
  ];
  moduleLib = lib // {
    my = (import ../lib/options.nix { inherit lib; }) // (import ../lib/registry.nix { inherit lib; });
  };
  hmLib = lib // {
    hm.dag = {
      entryBefore = before: data: { inherit before data; };
      entryAfter = after: data: { inherit after data; };
    };
  };
  noteFile = lib.types.submodule {
    options = {
      text = lib.mkOption {
        type = lib.types.lines;
        default = "";
      };
      source = lib.mkOption { type = lib.types.path; };
    };
  };
  evaluate =
    {
      darwin ? true,
      agents ? runtimes,
      overrides ? { },
      service ? false,
    }:
    let
      result = lib.evalModules {
        specialArgs = {
          lib = moduleLib;
          inherit pkgs;
          isDarwin = darwin;
        };
        modules = [
          ../modules/agents/plannotator
          ../modules/services/plannotator
          ({ lib, ... }: {
            options = {
              assertions = lib.mkOption {
                type = lib.types.listOf lib.types.attrs;
                default = [ ];
              };
              user = {
                name = lib.mkOption { default = "tester"; };
                home = lib.mkOption { default = "/tmp/plannotator-module-test"; };
                packages = lib.mkOption {
                  type = lib.types.listOf lib.types.package;
                  default = [ ];
                };
              };
              env = lib.mkOption {
                type = lib.types.attrsOf lib.types.str;
                default = { };
              };
              networking.hostName = lib.mkOption { default = "inbox-test"; };
              dotfiles.configDir = lib.mkOption { default = root + /config; };
              home.file = lib.mkOption {
                type = lib.types.attrs;
                default = { };
              };
              home-manager.users = lib.mkOption {
                default = { };
                type = lib.types.attrsOf (
                  lib.types.submoduleWith {
                    specialArgs.lib = hmLib;
                    modules = [
                      {
                        options = {
                          home = {
                            file = lib.mkOption {
                              type = lib.types.attrsOf noteFile;
                              default = { };
                            };
                            activation = lib.mkOption {
                              type = lib.types.attrs;
                              default = { };
                            };
                          };
                          xdg.configFile = lib.mkOption {
                            type = lib.types.attrsOf noteFile;
                            default = { };
                          };
                        };
                      }
                    ];
                  }
                );
              };
              modules.shell.herdr.enable = lib.mkOption { default = false; };
              modules.agents =
                (lib.genAttrs [ "pi" "claude" "codex" "opencode" ] (_: {
                  enable = lib.mkOption { default = false; };
                }))
                // {
                  pi = {
                    enable = lib.mkOption { default = false; };
                    extraPackages = lib.mkOption {
                      type = lib.types.listOf lib.types.attrs;
                      default = [ ];
                    };
                  };
                  mcp = {
                    enable = lib.mkOption { default = false; };
                    agents = lib.genAttrs runtimes (name: lib.mkOption { default = builtins.elem name agents; });
                    servers = lib.mkOption {
                      default = { };
                      type = lib.types.attrsOf (
                        lib.types.submodule {
                          options = {
                            enable = lib.mkOption { default = false; };
                            transport = lib.mkOption { default = "stdio"; };
                            command = lib.mkOption { type = lib.types.str; };
                            args = lib.mkOption {
                              type = lib.types.listOf lib.types.str;
                              default = [ ];
                            };
                            excludeAgents = lib.mkOption {
                              type = lib.types.listOf lib.types.str;
                              default = [ ];
                            };
                          };
                        }
                      );
                    };
                  };
                };
            }
            // (
              if darwin then
                {
                  launchd.user.agents = lib.mkOption {
                    type = lib.types.attrs;
                    default = { };
                  };
                }
              else
                {
                  systemd.services = lib.mkOption {
                    type = lib.types.attrs;
                    default = { };
                  };
                }
            );
            config = {
              modules.services.plannotator.enable = service;
              modules.agents = lib.genAttrs (builtins.filter (n: n != "amp") agents) (_: {
                enable = true;
              });
            };
          })
          overrides
        ];
      };
      cfg = result.config;
      hm =
        cfg.home-manager.users.tester or {
          home = {
            file = { };
            activation = { };
          };
          xdg.configFile = { };
        };
    in
    {
      enabled = cfg.modules.agents.plannotator.enable;
      command = cfg.modules.agents.plannotator.command;
      startScript =
        if darwin && service then
          builtins.readFile (
            builtins.head cfg.launchd.user.agents.plannotator-inbox.serviceConfig.ProgramArguments
          )
        else
          null;
      packages = map (p: p.pname or p.name) cfg.user.packages;
      piPackages = cfg.modules.agents.pi.extraPackages;
      files = builtins.attrNames cfg.home.file;
      notes = lib.mapAttrs (_: file: file.text) (
        hm.home.file
        // lib.mapAttrs' (name: value: lib.nameValuePair (".config/" + name) value) hm.xdg.configFile
      );
      mcp = cfg.modules.agents.mcp;
      inherit (cfg) env;
      migration = hm.home.activation.plannotator-note-migration.data or "";
      inherit (cfg) assertions;
      services = if darwin then cfg.launchd.user.agents else cfg.systemd.services;
      homepage = cfg.modules.services.plannotator.registry.homepage;
    };
  perAgentOff = lib.genAttrs runtimes (
    name:
    evaluate {
      overrides.modules.agents.plannotator.agents.${name}.enable = false;
    }
  );
  runtimeOff = lib.genAttrs runtimes (name: evaluate { agents = lib.remove name runtimes; });
in
{
  inherit perAgentOff runtimeOff;
  enabled = evaluate { };
  disabled = evaluate { overrides.modules.agents.plannotator.enable = false; };
  noAgents = evaluate { agents = [ ]; };
  claudeOnly = evaluate { agents = [ "claude" ]; };
  noPrompts = evaluate { overrides.modules.agents.plannotator.prompts.enable = false; };
  noMcp = evaluate { overrides.modules.agents.mcp.enable = false; };
  noServer = evaluate { overrides.modules.agents.mcp.servers.plannotator-inbox.enable = false; };
  darwin = evaluate { service = true; };
  nativeDarwin = evaluate {
    service = true;
    overrides = {
      modules.agents.plannotator.package = null;
      user.home = "/tmp/plannotator native-module-test";
    };
  };
  nativeLinux = evaluate {
    darwin = false;
    service = true;
    overrides = {
      modules.agents.plannotator.package = null;
      modules.services.plannotator.tailscale.enable = false;
    };
  };
  linux = evaluate {
    darwin = false;
    service = true;
    overrides.modules.services.plannotator.allowedLogins = [ "owner@example.com" ];
  };
  linuxLocal = evaluate {
    darwin = false;
    service = true;
    overrides.modules.services.plannotator.tailscale.enable = false;
  };
  missingLogins = evaluate {
    darwin = false;
    service = true;
  };
  serviceWithoutAgent = evaluate {
    service = true;
    overrides.modules.agents.plannotator.enable = false;
  };
}
