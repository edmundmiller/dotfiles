import Base
import ./os.bend as OS
import ./nuc-effects.bend as Effects
import ./nuc-plan.bend as Plan

def post_deploy_check(target: Effects.ExecutionTarget, check: Plan.PostDeployCheck) -> IO(Unit):
  match check:
    case Plan.NoPostCheck{}:
      IO.pure(Unit, Unit{})
    case Plan.ObserveServices{}:
      do IO<Unit>:
        IO.print("=== post-deploy service observations ===")
        +shared : Effects.ExecutionTarget = target
        service : OS.ProcessResult <- Effects.run_command(shared, ["systemctl", "is-active", "tailscaled.service", "sshd.service"], False{})
        units : OS.ProcessResult <- Effects.run_command(shared, ["systemctl", "--failed", "--no-pager"], False{})
        IO.pure(Unit, Unit{})
