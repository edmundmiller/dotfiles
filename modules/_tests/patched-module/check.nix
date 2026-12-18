# Eval test for lib.my.patchModule: the patched copy replaces the original
# module (no duplicate option declaration), its option change takes effect,
# relative sibling imports still resolve, and a patch that does not apply
# fails the build instead of being skipped.
{ lib, pkgs }:
let
  root = ./upstream;
  module = "greeting.nix";
  eval =
    modules:
    (lib.evalModules {
      modules = [ (root + "/${module}") ] ++ modules;
    }).config.demo;

  original = eval [ ];
  patched = eval [
    (lib.my.patchModule {
      inherit pkgs root module;
      patches = [ greetingPatch ];
    })
  ];

  # Inline so the fixture is not a repository patch file; real module patches
  # live in modules/<path>/patches/*.patch.
  greetingPatch = pkgs.writeText "greeting.patch" ''
    --- a/greeting.nix
    +++ b/greeting.nix
    @@ -4,6 +4,6 @@
     
       options.demo.greeting = lib.mkOption {
         type = lib.types.str;
    -    default = "hello";
    +    default = "patched";
       };
     }
  '';
  stalePatch = pkgs.writeText "stale.patch" ''
    --- a/greeting.nix
    +++ b/greeting.nix
    @@ -4,6 +4,6 @@
     
       options.demo.greeting = lib.mkOption {
         type = lib.types.str;
    -    default = "goodbye";
    +    default = "patched";
       };
     }
  '';
  staleFailure = pkgs.testers.testBuildFailure (
    lib.my.patchedModuleSource {
      inherit pkgs root module;
      patches = [ stalePatch ];
    }
  );
in
assert original.greeting == "hello";
assert patched.greeting == "patched";
assert patched.sibling;
pkgs.runCommand "patched-module-tests" { } ''
  [ "$(cat ${staleFailure}/testBuildFailure.exit)" != 0 ]
  grep -q 'FAILED' ${staleFailure}/testBuildFailure.log
  touch "$out"
''
