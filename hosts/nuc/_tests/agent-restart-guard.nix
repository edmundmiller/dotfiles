{ pkgs }:
pkgs.testers.runNixOSTest {
  name = "nuc-agent-restart-guard";
  nodes.machine = { pkgs, ... }: {
    imports = [ ../_agent-restart-guard.nix ];
    systemd.services = {
      mill-docs-coding-agent = {
        requires = [ "opnix-secrets.service" ];
        after = [
          "opnix-secrets.service"
          "ordering-only.service"
        ];
        wants = [ "ordering-only.service" ];
        bindsTo = [ "agent-bound.service" ];
        partOf = [ "agent-group.service" ];
        unitConfig = {
          Requires = [ "raw-required.service raw-second.service" ];
          BindsTo = [ "raw-bound.service" ];
          PartOf = [ "raw-group.service" ];
        };
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
          TimeoutStartSec = "infinity";
        };
        script = ''
          test ! -e /run/agent-fail
          touch /run/agent-started
          until test -e /run/agent-finish; do sleep 0.1; done
        '';
        postStop = ''
          until test -e /run/agent-stopped; do sleep 0.1; done
        '';
      };
      opnix-secrets = {
        requires = [ "agent-base.service" ];
        after = [ "agent-base.service" ];
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = "true";
      };
      agent-base = {
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = "true";
      };
      ordering-only.script = "true";
      agent-bound.script = "sleep infinity";
      agent-group.script = "sleep infinity";
      raw-required = {
        unitConfig.Requires = "raw-base.service";
        script = "sleep infinity";
      };
      raw-second.script = "sleep infinity";
      raw-bound.script = "sleep infinity";
      raw-group.script = "sleep infinity";
      raw-base.script = "sleep infinity";
    };
    environment.systemPackages = [ pkgs.coreutils ];
  };
  testScript = ''
    import shlex

    machine.wait_for_unit("multi-user.target")
    agent = "mill-docs-coding-agent.service"

    def state(expected):
        machine.wait_until_succeeds(
            f"test $(systemctl show {agent} -p ActiveState --value) = {expected}"
        )

    def check(plan, deferred):
        machine.succeed("rm -f /run/activation-proceeded")
        status, output = machine.execute(
            "printf '%s\\n' " + shlex.quote(plan) +
            " | nuc-agent-restart-guard 2>&1 && touch /run/activation-proceeded"
        )
        assert status == (75 if deferred else 0), (plan, status, output)
        machine.succeed("test " + ("! " if deferred else "") + "-e /run/activation-proceeded")
        if deferred:
            assert "NUC agent restart deferred:" in output, output
            assert agent in output, output

    machine.succeed(f"systemctl start --no-block {agent}")
    machine.wait_for_file("/run/agent-started")
    state("activating")
    # Every accepted plan form and a dynamically discovered transitive dependency.
    for unit in (agent, "opnix-secrets.service", "agent-base.service",
                 "agent-bound.service", "agent-group.service", "raw-required.service",
                 "raw-second.service", "raw-bound.service", "raw-group.service", "raw-base.service"):
        for prefix in ("would stop the following units:", "would restart the following units:",
                       "stopping the following units:", "restarting the following units:"):
            check(f"{prefix} sshd.service, {unit}", True)
    for plan in (
        "would stop the following units: ordering-only.service",
        "would stop the following units: network-online.target",
        "would restart the following units: sshd.service",
        f"would restart the following units: other-{agent}",
        f"would stop the following units: {agent}.backup",
        f"would start the following units: {agent}",
        f"would reload the following units: {agent}",
        "would reload the following units: opnix-secrets.service",
        "unchanged",
    ):
        check(plan, False)

    # A completed but active service still defers. Only inactive/failed is idle.
    machine.succeed("touch /run/agent-finish")
    state("active")
    check(f"would restart {agent}", True)
    # Real systemd propagation, not a fake systemctl response.
    machine.succeed("systemctl stop --no-block opnix-secrets.service")
    state("deactivating")
    check(f"would stop {agent}", True)
    machine.succeed("touch /run/agent-stopped")
    state("inactive")
    check("would restart the following units: opnix-secrets.service", False)
    check(f"would stop {agent}", False)
    machine.succeed("touch /run/agent-fail")
    machine.fail(f"systemctl start {agent}")
    state("failed")
    check(f"would restart {agent}", False)

    # A real systemctl that cannot reach the system bus must fail closed.
    status, output = machine.execute(
        f"echo 'would restart {agent}' | systemd-run --quiet --pipe --wait "
        "-p 'InaccessiblePaths=/run/systemd /run/dbus' "
        "/run/current-system/sw/bin/nuc-agent-restart-guard 2>&1"
    )
    assert status == 75, (status, output)
    assert "NUC agent restart deferred:" in output, output
  '';
}
