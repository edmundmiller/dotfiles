_final: prev: {
  # Patch only the resolver used by the service, without replacing PID 1 or rebuilding its consumers.
  # Upstream: https://github.com/systemd/systemd/commit/a09e5f553768889056de49793744b226092580e1
  systemd-resolved-mdns = (prev.systemd.override { withTests = true; }).overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [ ./patches/0001-no-mdns-conflict-advisories.patch ];
    # The resolver tests use sd-bus, not the optional libdbus test suite.
    mesonFlags = old.mesonFlags ++ [ "-Ddbus=disabled" ];
    doCheck = true;
    checkPhase = ''
      runHook preCheck
      ./test-dns-scope
      runHook postCheck
    '';
  });
}
