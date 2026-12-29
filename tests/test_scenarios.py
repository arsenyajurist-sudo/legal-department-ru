import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import department  # noqa: E402

EXPECTED_DEPARTMENTS = {"contracts", "arbitration", "criminal", "general-jurisdiction"}
REQUIRED_FIELDS = {
    "id", "department", "title", "synthetic", "query",
    "expected_mode", "expected_checklist", "expected_artifacts", "focus",
}


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = sorted((ROOT / "tests" / "cases").glob("*/*.json"))
        cls.scenarios = []
        for path in cls.files:
            with path.open(encoding="utf-8") as handle:
                cls.scenarios.append((path, json.load(handle)))

    def test_eight_scenarios_two_per_department(self):
        self.assertEqual(len(self.scenarios), 8)
        counts = Counter(item["department"] for _, item in self.scenarios)
        self.assertEqual(set(counts), EXPECTED_DEPARTMENTS)
        for dept in EXPECTED_DEPARTMENTS:
            self.assertEqual(counts[dept], 2, dept)

    def test_schema_and_synthetic_flag(self):
        ids = set()
        for path, item in self.scenarios:
            with self.subTest(path=path.name):
                self.assertTrue(REQUIRED_FIELDS <= set(item), set(REQUIRED_FIELDS) - set(item))
                self.assertTrue(item["synthetic"])
                self.assertIn(item["department"], EXPECTED_DEPARTMENTS)
                self.assertIn(item["expected_mode"], ("full", "light", "single"))
                self.assertNotIn(item["id"], ids)
                ids.add(item["id"])
                self.assertTrue(item["focus"].strip())

    def test_checklists_and_artifacts_exist(self):
        for path, item in self.scenarios:
            with self.subTest(path=path.name):
                dept = department.load_department(item["department"])
                ids = {checklist["id"] for checklist in dept["checklists"]}
                self.assertIn(item["expected_checklist"], ids)
                for artifact in item["expected_artifacts"]:
                    target = ROOT / "templates" / "case" / artifact
                    if artifact.endswith("/"):
                        self.assertTrue(target.is_dir(), artifact)
                    else:
                        self.assertTrue(target.is_file(), artifact)

    def test_expected_checklist_is_matched(self):
        for path, item in self.scenarios:
            with self.subTest(path=path.name):
                dept = department.load_department(item["department"])
                ranked = department.rank_checklists(dept, item["query"])
                positive = [cl["id"] for score, cl in ranked if score > 0]
                self.assertIn(item["expected_checklist"], positive)

    def test_each_scenario_scaffolds_a_case(self):
        for path, item in self.scenarios:
            with self.subTest(path=path.name), tempfile.TemporaryDirectory() as tmp:
                completed = subprocess.run(
                    [
                        sys.executable, "tools/department.py", "new-case",
                        "--dept", item["department"], "--slug", item["id"],
                        "--title", item["title"], "--date", "2026-12-29",
                        "--mode", item["expected_mode"], "--synthetic",
                        "--root", tmp,
                    ],
                    cwd=ROOT, capture_output=True, text=True,
                )
                self.assertEqual(completed.returncode, 0, msg=completed.stderr)
                case_dir = Path(tmp) / f"2026-12-29_{item['id']}"
                case = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
                self.assertEqual(case["department"], item["department"])
                self.assertEqual(case["mode"], item["expected_mode"])
                self.assertTrue(case["synthetic"])


if __name__ == "__main__":
    unittest.main()
