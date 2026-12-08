{
  config,
  lib,
  pkgs,
  ...
}:
let
  agent = "mill-docs-coding-agent.service";
  # After=/Wants= do not propagate stops. NixOS folds the service convenience
  # options into unitConfig, so follow those effective settings, including cycles.
  guardedUnits = map (entry: entry.key) (
    lib.genericClosure {
      startSet = [ { key = agent; } ];
      operator =
        entry:
        let
          service = config.systemd.services.${lib.removeSuffix ".service" entry.key} or null;
        in
        if service == null || !lib.hasSuffix ".service" entry.key then
          [ ]
        else
          map (unit: { key = unit; }) (
            lib.concatMap
              (
                relationship:
                lib.filter (unit: builtins.isString unit && unit != "") (
                  builtins.split "[[:space:]]+" (toString (service.unitConfig.${relationship} or ""))
                )
              )
              [
                "Requires"
                "BindsTo"
                "PartOf"
              ]
          );
    }
  );
  guard = pkgs.writeShellApplication {
    name = "nuc-agent-restart-guard";
    runtimeInputs = [ pkgs.systemd ];
    text = ''
      guarded_units=(${lib.escapeShellArgs guardedUnits})
      while IFS= read -r line; do
        case "$line" in
          "would stop "*|"would restart "*|"stopping the following units:"*|"restarting the following units:"*) ;;
          *) continue ;;
        esac
        read -r -a units <<<"''${line//,/ }"
        for unit in "''${units[@]}"; do
          for guarded in "''${guarded_units[@]}"; do
            [[ "$unit" == "$guarded" ]] || continue
            state="$(systemctl show ${lib.escapeShellArg agent} -p ActiveState --value)" || state=unknown
            case "$state" in
              inactive|failed) ;;
              *)
                echo "nix-private-github: NUC agent restart deferred: ${agent} is ''${state:-unknown}; affected unit: $unit" >&2
                exit 75
                ;;
            esac
          done
        done
      done
    '';
  };
in
{
  system.build.nuc-agent-restart-guard = guard;
  environment.systemPackages = [ guard ];
}
