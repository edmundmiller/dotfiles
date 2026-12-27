{
  lib,
  pkgs,
  fetchFromGitHub,
  git,
}:
let
  upstream = lib.importJSON ./package-harness.json;
  inherit (import ../../prototypes/hey-blood { inherit pkgs; }) blood;
  src = fetchFromGitHub {
    owner = "smarzban";
    repo = "file-viewer";
    rev = upstream.ref;
    hash = "sha256-AmMejfqEnpTACLOsRSJn2adbnfkXbx3IKHqRGQ+eCww=";
  };
in
pkgs.stdenv.mkDerivation {
  pname = "file-viewer";
  version = "2.0.0";
  inherit src;
  nativeBuildInputs = [ blood ];
  buildPhase = ''
    runHook preBuild
    mkdir -p worker parent bin libexec
    cp ${./blood}/*.blood ${./app}/*.blood worker/
    cp ${./supervisor}/*.blood parent/
    # ABI exports are separate capability roots in Blood. Only the library
    # test harness needs them; the executable calls ordinary functions.
    sed -i '/^@export/d' worker/*.blood
    substituteInPlace worker/capture.blood --replace-fail 'git_word("git")' 'git_word("${git}/bin/git")'
    substituteInPlace worker/online.blood \
      --replace-fail '"git"' '"${git}/bin/git"' \
      --replace-fail '"curl"' '"${pkgs.curl}/bin/curl"'
    (cd parent && blood build supervisor.main -o ../bin/file-viewer)
    (cd worker && blood build viewer.main -o ../libexec/file-viewer)
    sed -n -f ${./rex-template.sed} src/setup_rex.rs > libexec/rex.lua
    test -s libexec/rex.lua
    runHook postBuild
  '';
  doCheck = true;
  nativeCheckInputs = [
    git
    pkgs.python3
  ];
  checkPhase = ''
    runHook preCheck
    mkdir -p faults/{bin,libexec}
    cp bin/file-viewer faults/bin/
    cp ${./tests}/{child,package}.blood faults/
    (cd faults && blood build faults.main -o libexec/file-viewer)
    python ${./tests/supervisor.py} "$PWD/faults/bin/file-viewer"
    python ${./tests/viewer.py} "$PWD/bin/file-viewer"
    # Only this disposable worker resolves discovery tools from the fixture PATH.
    cp -f ${./app/online.blood} worker/online.blood
    (cd worker && blood build viewer.main -o ../faults/libexec/file-viewer)
    python ${./tests/online.py} "$PWD/faults/bin/file-viewer"
    test "$(bin/file-viewer --open-direction)" = right
    git init -q sample
    mkdir sample/subdir
    test "$(bin/file-viewer --print-root sample/subdir)" = "$(realpath sample)"
    runHook postCheck
  '';
  installPhase = ''
    runHook preInstall
    mkdir -p "$out"
    cp -r bin libexec "$out/"
    plugin="$out/share/herdr-file-viewer"
    mkdir -p "$plugin"/{scripts,target/release}
    ln -s "$out/bin/file-viewer" "$plugin/target/release/file-viewer"
    cp scripts/open-file-viewer*.sh "$plugin/scripts/"
    awk '/^#/ {next} /^\[\[build/ {skip=1} /^\[\[panes/ {skip=0}
         /^\[\[actions/ {getline id; skip=(id ~ /-windows"$/); if (!skip) print "[[actions]]\n" id; next}
         !skip {sub(/, "windows"/, ""); print}' herdr-plugin.toml > "$plugin/herdr-plugin.toml"
    install -Dm644 LICENSE "$out/share/licenses/file-viewer/LICENSE"
    runHook postInstall
  '';
  passthru.tests.upstream = pkgs.rustPlatform.buildRustPackage {
    pname = "file-viewer-upstream-tests";
    version = "2.0.0";
    inherit src;
    # Share Cargo artifacts between build and check. This derivation only
    # exercises compatibility, so it needs neither optimization nor symbols.
    buildType = "debug";
    checkType = "debug";
    env.CARGO_PROFILE_DEV_DEBUG = "0";
    cargoHash = "sha256-n9/erZrgxcSW1bN2M/Cl5yLlCYF8tS5Z1ZeiwdVmHds=";
    patches = map (path: ./. + "/${path}") upstream.patches;
    postPatch = ''
      # Upstream's process-reaping tests and launcher fixtures use host paths.
      substituteInPlace src/proc.rs --replace-fail /bin/kill ${pkgs.coreutils}/bin/kill
      patchShebangs scripts/open-file-viewer{,-tab}.sh
    '';

    nativeBuildInputs = [ blood ];
    preBuild = ''
      cp -r ${./blood} policy
      chmod u+w policy
      cp ${./tests/upstream.blood} policy/upstream.blood
      (cd policy && blood build viewer --emit staticlib -o libviewer.a)
      export RUSTFLAGS="''${RUSTFLAGS:-} -Lnative=$PWD/policy"
    '';
    nativeCheckInputs = [ git ];
    cargoTestFlags = [
      "--lib"
      "--test=rex_support"
      "--test=launch_decision_roots"
      "--test=open_direction"
      "--test=git_tree_markers"
      "--test=git_baseline"
      "--test=git_status"
      "--test=git_attr_source_compat"
      "--test=git_config_env_compat"
      "--test=root"
      "--test=worktree"
      "--test=presenter"
      "--test=presenter_narrow"
      "--test=presenter_pinned"
      "--test=pinned_preview"
      "--test=e2e_pinned_preview"
      "--test=e2e_open_target"
    ];
  };
  meta = {
    description = "Read-only terminal viewer with Blood Git capture and Rex and herdr integration";
    homepage = "https://github.com/smarzban/file-viewer";
    license = lib.licenses.mit;
    mainProgram = "file-viewer";
    platforms = [
      "aarch64-darwin"
      "aarch64-linux"
      "x86_64-linux"
    ];
  };
}
