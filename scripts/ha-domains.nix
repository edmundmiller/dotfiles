{ base, source }:
let
  active = base.nixosConfigurations.nuc;
  requested = source.nixosConfigurations.nuc.config.services.home-assistant.config;
  inherit (active.pkgs) lib;
  reloadable =
    key: _:
    builtins.elem (builtins.head (lib.splitString " " key)) [
      "automation"
      "script"
      "scene"
    ];
  # Replace whole domains, including deletions and labeled YAML sections. All
  # options outside this allowlist still come from the active host's flake.
  merged =
    lib.filterAttrs (key: value: !reloadable key value) active.config.services.home-assistant.config
    // lib.filterAttrs reloadable requested;
  projected = active.extendModules {
    modules = [
      {
        services.home-assistant.config = lib.mkForce merged;
        environment.etc."home-assistant/domain-revision".text = source.rev;
      }
    ];
  };
in
projected.config.system.build.toplevel
