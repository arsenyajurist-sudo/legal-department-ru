import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import calc  # noqa: E402


class CalcTests(unittest.TestCase):
    def test_duty_arbitration(self):
        result = calc.duty("860100", "arbitration")
        self.assertEqual(result["duty"], "48005.00")
        self.assertEqual(result["scaleVersion"], "09.09.2024")

    def test_duty_court(self):
        result = calc.duty("1050000", "court")
        self.assertEqual(result["duty"], "19250.00")

    def test_penalty_with_payment(self):
        result = calc.penalty(
            "1060100", "0.1", "2026-05-01", "2026-12-08",
            [("2026-05-15", "200000")],
        )
        self.assertEqual(result["total"], "193742.20")
        self.assertEqual(len(result["segments"]), 2)

    def test_deadline_rolls_holiday(self):
        result = calc.deadline("2026-12-15", 30, "forward")
        self.assertEqual(result["result"], "2027-01-14")
        weekend = calc.deadline("2026-12-18", 1, "forward")
        self.assertEqual(weekend["raw"], "2026-12-19")
        self.assertEqual(weekend["result"], "2026-12-21")

    def test_sum_in_words(self):
        self.assertEqual(
            calc.sum_in_words("860100.50"),
            "восемьсот шестьдесят тысяч сто рублей 50 копеек",
        )

    def test_interest_uses_days_in_year(self):
        with tempfile.TemporaryDirectory() as tmp:
            rates = Path(tmp) / "rates.json"
            rates.write_text(json.dumps({"2026-01-01": 21.0}), encoding="utf-8")
            result = calc.interest("100000", "2026-01-01", "2026-01-10", str(rates))
        self.assertEqual(result["total"], "575.34")
        self.assertEqual(result["segments"][0]["daysInYear"], 365)

    def test_cli_output_is_json(self):
        completed = subprocess.run(
            [sys.executable, "tools/calc.py", "sum", "--amount", "1000"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["words"], "одна тысяча рублей 00 копеек")


if __name__ == "__main__":
    unittest.main()
