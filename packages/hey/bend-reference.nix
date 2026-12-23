{
  clang,
  coreutils,
  git,
  jq,
  lib,
  mise,
  # An absolute mise outside the store, such as Homebrew's.
  misePath ? lib.getExe mise,
  my,
  python3,
  stdenvNoCC,
  unstable,
}:

let
  # Compile Bend sources to C once so mise overrides, check overrides and
  # Python/doc edits reuse the generated C instead of rerunning Bend.
  generated = stdenvNoCC.mkDerivation {
    pname = "hey-generated-c";
    version = "2.1.0";

    src = lib.fileset.toSource {
      root = ./.;
      fileset = lib.fileset.fileFilter (
        file: file.hasExt "bend" || file.hasExt "c" || file.hasExt "h" || file.hasExt "js"
      ) ./.;
    };

    nativeBuildInputs = [ my.bend ];
    dontConfigure = true;

    buildPhase = ''
      runHook preBuild
      export BEND_NO_TELEMETRY=1
      stack_kib=$(ulimit -Hs)
      if [[ $stack_kib == unlimited ]] || ((stack_kib > 65536)); then
        stack_kib=65536
      fi
      ulimit -s "$stack_kib"
      export BUN_JSC_maxPerThreadStackUsage=33554432

      # Bend 2.0.40 expands a match on string literals into a decision tree
      # costing about 50 MiB of compiler memory and 125 KiB of C per case,
      # which put one task program at 8 GiB. See "Compile cost" in README.md.
      if grep -nE '^[[:space:]]*case[[:space:]][^:#]*"' *.bend; then
        echo 'hey: match on a string literal; use Cli.route, Cli.choose or task-text.bend' >&2
        exit 1
      fi
      # Task names are dispatched by a Cli.route table, never read back as text.
      if grep -nF 'Cli.path(' *.bend; then
        echo 'hey: dispatch subcommands with a Cli.route table, not Cli.path' >&2
        exit 1
      fi

      mkdir -p "$out"
      bend PROOF.bend
      bend main.bend -o "$out/hey.c"
      for family in task desktop macos prepare nuc snapshot; do
        bend "''${family}-main.bend" -o "$out/''${family}.c"
      done
      runHook postBuild
    '';

    dontInstall = true;
  };
in
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "hey";
  version = "2.1.0";

  src = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.fileFilter (
      file: file.hasExt "c" || file.hasExt "h" || file.name == "build"
    ) ./.;
  };

  nativeBuildInputs = [ clang ];
  dontConfigure = true;

  buildPhase = ''
    runHook preBuild
    HEY_GENERATED_C=${generated}/hey.c \
      HEY_BUILD_PYTHON=${lib.getExe python3} \
      HEY_BUILD_FRESHNESS=${./freshness.py} \
      bash build hey ${misePath}
    HEY_BUILD_ROM=${lib.getExe unstable.rom} HEY_GENERATED_C=${generated}/task.c bash build hey-task ${misePath} task-main.bend
    HEY_GENERATED_C=${generated}/desktop.c bash build hey-desktop ${misePath} desktop-main.bend
    HEY_GENERATED_C=${generated}/macos.c bash build hey-macos ${misePath} macos-main.bend ${lib.getExe' coreutils "mv"}
    HEY_GENERATED_C=${generated}/prepare.c bash build hey-prepare ${misePath} prepare-main.bend
    HEY_GENERATED_C=${generated}/nuc.c bash build hey-nuc ${misePath} nuc-main.bend
    HEY_GENERATED_C=${generated}/snapshot.c bash build hey-snapshot ${misePath} snapshot-main.bend
    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall

    mkdir -p "$out/bin" "$out/libexec/hey"
    cp hey "$out/bin/hey"
    cp hey-task "$out/libexec/hey/task"
    cp hey-desktop "$out/libexec/hey/desktop"
    cp hey-macos "$out/libexec/hey/macos"
    cp hey-prepare "$out/libexec/hey/prepare"
    cp hey-nuc "$out/libexec/hey/nuc"
    cp hey-snapshot "$out/libexec/hey/snapshot"
    ln -s "$out/libexec/hey/task" "$out/bin/hey-task"
    ln -s "$out/libexec/hey/desktop" "$out/bin/hey-task-desktop"
    ln -s "$out/libexec/hey/macos" "$out/bin/hey-task-macos"
    ln -s "$out/libexec/hey/prepare" "$out/bin/hey-task-prepare"
    ln -s "$out/libexec/hey/nuc" "$out/bin/hey-task-nuc"
    ln -s "$out/libexec/hey/snapshot" "$out/bin/hey-task-snapshot"
    cp ${../../bin/agent-run} "$out/libexec/hey/agent-run.py"
    cat > "$out/bin/agent-run" <<EOF
    #!${stdenvNoCC.shell}
    exec ${lib.getExe python3} "$out/libexec/hey/agent-run.py" "\$@"
    EOF
    chmod +x "$out/bin/hey"
    chmod +x "$out/bin/agent-run"

    runHook postInstall
  '';

  passthru = {
    inherit generated;
    tests = stdenvNoCC.mkDerivation {
      name = "hey-tests";
      src = lib.fileset.toSource {
        root = ./.;
        fileset = lib.fileset.fileFilter (
          file:
          file.hasExt "bend"
          || file.hasExt "js"
          || file.hasExt "c"
          || file.hasExt "h"
          || file.hasExt "py"
          || file.hasExt "sh"
          || file.name == "build"
        ) ./.;
      };
      nativeBuildInputs = [
        clang
        my.bend
        git
        jq
        python3
      ];
      dontConfigure = true;
      dontBuild = true;
      doCheck = true;
      checkPhase = ''
        runHook preCheck
        # Runtime and checks consume the same compiled controllers. Fixtures
        # that rewrite OS boundaries still compile their changed sources.
        export HEY_TEST_TASK_BINARY=${finalAttrs.finalPackage}/libexec/hey/task
        export HEY_TEST_PREPARE_BINARY=${finalAttrs.finalPackage}/libexec/hey/prepare
        HEY_GENERATED_C=${generated}/hey.c HEY_TEST_LAUNCHER=${../../bin/hey} python3 -B test_hey.py
        python3 -B -m unittest test_freshness
        python3 -B test_process.py
        HEY_TEST_ROM=${lib.getExe unstable.rom} python3 -B test_build_output.py
        python3 -B test_posix.py
        python3 -B test_tasks.py
        python3 -B test_sup_tasks.py
        python3 -B test_task_text.py
        python3 -B test_desktop_tasks.py
        python3 -B -m unittest test_asus
        python3 -B test_macos_tasks.py
        python3 -B test_prepare_tasks.py
        python3 -B test_nuc_workers.py
        HEY_TEST_NUC_PRUNER=${../../bin/prune-nuc-deploy-snapshots} \
          HEY_TEST_NUC_REVISION_WRITER=${../../bin/write-nuc-deploy-revision} \
          python3 -B test_nuc_tasks.py
        HEY_TEST_NUC_PRUNER=${../../bin/prune-nuc-deploy-snapshots} python3 -B test_nuc_snapshots.py
        python3 -B test_evaluation_lock.py
        python3 -B test_system_guards.py
        python3 -B test_sudo_prompt.py
        runHook postCheck
      '';
      installPhase = "touch $out";
    };
  };

  meta = with lib; {
    description = "Compatibility spelling for project-local mise tasks";
    homepage = "https://github.com/edmundmiller/dotfiles";
    license = licenses.mit;
    maintainers = [ ];
    mainProgram = "hey";
    platforms = my.bend.meta.platforms;
  };
})
