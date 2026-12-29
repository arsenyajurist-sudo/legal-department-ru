import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import department  # noqa: E402


class PackTests(unittest.TestCase):
    def test_two_packs_exist(self):
        ids = sorted(p.name for p in (ROOT / "packs").iterdir() if (p / "pack.json").is_file())
        self.assertEqual(ids, ["bankruptcy-citizens", "debt-collection"])

    def test_pack_schema_and_files(self):
        for pack_dir in sorted((ROOT / "packs").iterdir()):
            if not (pack_dir / "pack.json").is_file():
                continue
            with self.subTest(pack=pack_dir.name):
                pack = json.loads((pack_dir / "pack.json").read_text(encoding="utf-8"))
                self.assertEqual(pack["id"], pack_dir.name)
                self.assertTrue(pack["title"].strip())
                self.assertTrue(pack["summary"].strip())
                self.assertIn(pack["department"], department.department_ids())
                self.assertTrue(pack["triggers"])
                self.assertTrue((pack_dir / "README.md").is_file())
                self.assertTrue(pack["checklists"])
                for checklist in pack["checklists"]:
                    self.assertTrue(checklist["triggers"])
                    self.assertTrue((pack_dir / checklist["file"]).is_file())

    def test_pack_is_mentioned_in_readme(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for pack_id in ("bankruptcy-citizens", "debt-collection"):
            self.assertIn(pack_id, readme)


if __name__ == "__main__":
    unittest.main()
