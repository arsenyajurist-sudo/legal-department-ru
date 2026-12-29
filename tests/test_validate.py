import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import validate  # noqa: E402


class ValidateTests(unittest.TestCase):
    def test_valid_inn(self):
        self.assertTrue(validate.inn_valid("7707083893"))

    def test_invalid_inn(self):
        self.assertFalse(validate.inn_valid("7707083894"))
        self.assertFalse(validate.inn_valid("123"))

    def test_ogrn(self):
        self.assertTrue(validate.ogrn_valid("1027700132195"))
        self.assertFalse(validate.ogrn_valid("1027700132196"))

    def test_kpp(self):
        self.assertTrue(validate.kpp_valid("773601001"))
        self.assertFalse(validate.kpp_valid("77360100"))
        self.assertFalse(validate.kpp_valid("7736A-001"))

    def test_json_result(self):
        result = validate.check("inn", "7707083893")
        self.assertTrue(result["valid"])
        self.assertIn("контрольная сумма", result["note"])


if __name__ == "__main__":
    unittest.main()
