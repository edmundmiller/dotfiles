inputs: final: prev:
let
  # Use Pi's own stable flake without changing the other llm-agents packages.
  upstream = inputs.pi.packages.${final.stdenv.hostPlatform.system}.default;
  updater = final.writeShellApplication {
    name = "pi-update";
    runtimeInputs = [
      final.python3
      final.nix
    ];
    text = ''exec python3 ${./update.py} "$@"'';
  };
in
{
  llm-agents = (prev.llm-agents or { }) // {
    pi = upstream.overrideAttrs (old: {
      passthru = (old.passthru or { }) // {
        inherit updater;
      };
    });
  };
}
