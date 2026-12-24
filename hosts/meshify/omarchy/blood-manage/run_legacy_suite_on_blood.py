"""Run the untouched Linux oracle cases with their copied manage selecting Blood."""

import importlib.util
import os
import shutil
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ORACLE = PACKAGE.parents[3] / "tests/test_meshify_omarchy_manage.py"
SPEC = importlib.util.spec_from_file_location("omarchy_legacy_tests", ORACLE)
oracle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(oracle)


class ManageBloodCliTest(oracle.ManageCliTest):
    def setUp(self):
        super().setUp()
        adapters = self.module / PACKAGE.name
        adapters.mkdir()
        for adapter in PACKAGE.glob("*-effects.sh"):
            shutil.copy2(adapter, adapters)


if __name__ == "__main__":
    os.environ["MESHIFY_OMARCHY_ENGINE"] = "blood"
    planner = Path(os.environ["OMARCHY_BLOOD_PLAN"])
    if not planner.is_absolute() or not os.access(planner, os.X_OK):
        raise SystemExit("set OMARCHY_BLOOD_PLAN to the built planner")
    unittest.main()
