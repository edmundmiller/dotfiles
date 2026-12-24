"""Pin the independent Python sources used for the unswitched parity contract."""
import hashlib
import unittest

from test_fixture_driver import ROOT


class OracleDriftTests(unittest.TestCase):
    def test_python_oracles_have_not_changed_since_parity_review(self):
        reviewed = {
            "scripts/nuc_shipping.py": "605554b8fb2f5223d850db33c04a3df03def07c66984a092526f56aa2149d815",
            "scripts/nuc_repair.py": "79632b5d5e078b100363062c260d4224f42ced43e3f61d9db66e74f3a3f23f8e",
            "scripts/nuc_service_repair.py": "73a98daa78ce77566199665f1628916d70d6a3b541354e19e8e00f81b98f8aa2",
        }
        for path, expected in reviewed.items():
            with self.subTest(path=path):
                source = (ROOT / path).read_bytes()
                self.assertEqual(hashlib.sha256(source).hexdigest(), expected,
                                 f"{path} changed: rerun the oracle comparison before refreshing this pin")
