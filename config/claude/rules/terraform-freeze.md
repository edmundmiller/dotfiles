## Seqera Terraform freeze (from 2026-12-09)

<!-- Source: dotfiles config/claude/rules/. Deployed to ~/.claude/rules/ by modules/agents/claude. -->

Seqera infra froze Terraform upgrades.
It holds **until** HashiCorp says Terraform is safe again.

- **Never** run `terraform init -upgrade` (or `tofu`/`tf` with `-upgrade`).
  Plain `terraform init` against the existing lock file is allowed.
- **Never** merge or approve Renovate PRs that bump Terraform or providers.
- **Only** use provider and module versions released before 2026-12-05.
  Do not edit `.terraform.lock.hcl` or version constraints to newer ones.
- A task that needs an upgrade: stop and ask; name the package and version.
- Pass this rule to subagents working on Terraform.
