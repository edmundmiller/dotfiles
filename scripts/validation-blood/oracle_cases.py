"""Run the existing public planner cases on the built Blood executable unchanged."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

from compare import clean_env, write
from tests.test_validation import ValidationTests, v


PLANNER_CASES = (
    "default_unions_branch_staged_unstaged_untracked_and_deletions",
    "rename_selects_old_and_new_owner",
    "native_task_sources_select_native_and_caller_checks_without_the_retired_nu_gate",
    "hunk_changes_select_runtime_config_compatibility",
    "mcp_sources_select_shared_reconciliation_tests",
    "ha_changes_select_linux_contract_and_runtime_checks",
    "callstack_manifest_lock_and_generator_select_package_evidence",
    "flue_and_repair_changes_select_observability_and_policy",
    "task_scopes_do_not_select_unrelated_dirt_or_prefix_siblings",
    "invalid_base_fails_not_empty_success",
    "ci_base_matches_local_and_empty_base_escalates",
    "native_package_checks_are_explicit_but_source_contracts_remain",
    "ci_platform_routes_both_sides_of_dependency_boundary",
    "herdr_selection_keeps_native_checks_without_legacy_binary_checks",
    "platform_plan_does_not_require_a_native_builder",
    "plan_and_empty_scope_run_no_checker_and_create_no_snapshot",
    "full_includes_clean_sources_and_does_not_imply_platform_checks",
    "orb_lifecycle_changes_select_the_lifecycle_suite",
    "ci_host_vm_selection",
    "host_vms_run_separately_from_portable_plans",
    "shared_lock_and_tests_only_changes_check_all_packages",
    "transitive_dependents_not_unrelated_packages",
    "removed_package_and_unknown_explicit_package",
)


class BloodPlannerCases(ValidationTests):
    def invoke(self, *args):
        # Existing tests patch platform.system/machine on the Python side. At
        # the process boundary, feed the same values through a fixture uname.
        tool = Path(self.temp.name) / "bin/uname"
        if not tool.exists():
            write(tool.parent, tool.name, f"#!{sys.executable}\nimport os, sys\n"
                  "print(os.environ['FIXTURE_OS' if sys.argv[1] == '-s' else 'FIXTURE_ARCH'])\n")
            tool.chmod(0o755)
        env = clean_env(
            DOTFILES_VALIDATION_ROOT=str(self.root),
            VALIDATION_BASE=os.environ.get("VALIDATION_BASE", ""),
            PATH=str(tool.parent) + os.pathsep + os.environ["PATH"],
            FIXTURE_OS=v.platform.system(), FIXTURE_ARCH=v.platform.machine(),
            TMPDIR=self.temp.name,
        )
        result = subprocess.run([os.environ["BLOOD_VALIDATION_BINARY"], *args], cwd=self.temp.name,
                                env=env, capture_output=True, text=True, timeout=30)
        return result.returncode, result.stdout, result.stderr


if __name__ == "__main__":
    suite = unittest.TestSuite(BloodPlannerCases("test_" + name) for name in PLANNER_CASES)
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
