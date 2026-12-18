{ lib, ... }:
rec {
  # Patched copy of one module file. `root` is the upstream tree (a flake input
  # or path), `module` the file's path inside it, and `patches` ordinary -p1
  # diffs against `root`. Only the module's directory is copied, so sibling
  # imports keep working; a hunk outside it, fuzz, or a reversed patch fails
  # the build.
  patchedModuleSource =
    {
      pkgs,
      root,
      module,
      patches,
    }:
    let
      dir = dirOf module;
      src = if builtins.isPath root then root + "/${dir}" else "${root}/${dir}";
    in
    pkgs.runCommand "patched-module-${lib.strings.sanitizeDerivationName (baseNameOf module)}"
      { nativeBuildInputs = [ pkgs.patch ]; }
      ''
        mkdir -p "$out/${dir}"
        cp -R ${src}/. "$out/${dir}/"
        chmod -R u+w "$out"
        ${lib.concatMapStrings (patch: ''
          echo "applying ${patch}"
          patch --batch --forward --fuzz=0 --no-backup-if-mismatch -p1 -d "$out" < ${patch}
        '') patches}
      '';

  # Replace a NixOS, nix-darwin or home-manager module with its patched copy.
  # `imports` cannot depend on module arguments, so pass a `pkgs` that does not
  # come from `config` (for example the flake's per-system package set).
  patchModule =
    args@{ root, module, ... }:
    {
      disabledModules = [ (toString root + "/${module}") ];
      imports = [ "${patchedModuleSource args}/${module}" ];
    };
}
