import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import department  # noqa: E402

REQUIRED_ROOT = [
    "README.md", "SKILL.md", "LICENSE", "DISCLAIMER.md", "CONTRIBUTING.md",
    "CHANGELOG.md", "AGENTS.md",
]
REQUIRED_DOCS = [
    "architecture.md", "pipeline.md", "quality.md", "install.md",
    "packs.md", "customization.md", "faq.md",
]
COMMON_ROLES = [
    "upravlyayushchiy.md", "sekretar.md", "analitik.md", "verifikator.md",
    "strateg.md", "dokumentoved.md", "advokat-dyavola.md", "redaktor.md",
    "klientskiy.md",
]
DEPARTMENTS = {"contracts", "arbitration", "criminal", "general-jurisdiction"}


class StructureTests(unittest.TestCase):
    def test_required_root_files(self):
        for name in REQUIRED_ROOT:
            self.assertTrue((ROOT / name).is_file(), name)

    def test_docs(self):
        for name in REQUIRED_DOCS:
            self.assertTrue((ROOT / "docs" / name).is_file(), name)

    def test_nine_common_roles(self):
        actual = sorted(p.name for p in (ROOT / "roles" / "common").glob("*.md"))
        self.assertEqual(actual, sorted(COMMON_ROLES))
        for name in COMMON_ROLES:
            text = (ROOT / "roles" / "common" / name).read_text(encoding="utf-8")
            self.assertGreater(len(text), 500, name)

    def test_pipeline_has_ten_stages(self):
        stages = department.load_stages()
        self.assertEqual(len(stages), 10)
        ids = [stage["id"] for stage in stages]
        self.assertEqual(ids, [
            "01-priem", "02-proverka", "03-fakty", "04-pravo", "05-strategiya",
            "06-dokumenty", "07-redtim", "08-pravka", "09-klientu", "10-sroki-zhurnal",
        ])
        for stage in stages:
            for artifact in stage["artifacts"]:
                target = ROOT / "templates" / "case" / artifact
                if artifact.endswith("/"):
                    self.assertTrue(target.is_dir(), artifact)
                else:
                    self.assertTrue(target.is_file(), artifact)

    def test_four_departments_complete(self):
        ids = department.department_ids()
        self.assertEqual(set(ids), DEPARTMENTS)
        for dept_id in ids:
            dept = department.load_department(dept_id)
            base = ROOT / "departments" / dept_id
            self.assertTrue((base / "README.md").is_file(), dept_id)
            self.assertTrue((base / "specialist.md").is_file(), dept_id)
            self.assertGreater(len((base / "specialist.md").read_text(encoding="utf-8")), 1000)
            self.assertTrue(dept.get("specialist"))
            self.assertGreaterEqual(len(dept.get("checklists", [])), 2, dept_id)
            for checklist in dept["checklists"]:
                self.assertTrue(checklist.get("id"))
                self.assertTrue(checklist.get("title"))
                self.assertTrue(checklist.get("triggers"))
                path = base / checklist["file"]
                self.assertTrue(path.is_file(), path)
                self.assertGreater(len(path.read_text(encoding="utf-8")), 400, path)

    def test_document_templates(self):
        templates = list((ROOT / "templates" / "documents").glob("*.md"))
        self.assertGreaterEqual(len(templates), 8)
        for path in templates:
            self.assertGreater(len(path.read_text(encoding="utf-8")), 300, path)

    def test_demos_are_synthetic_and_complete(self):
        demos = sorted(ROOT.glob("demo/*/*/"))
        self.assertEqual(len(demos), 4)
        seen = set()
        for demo in demos:
            case = json.loads((demo / "case.json").read_text(encoding="utf-8"))
            seen.add(case["department"])
            self.assertTrue(case["synthetic"], demo)
            self.assertEqual(case["status"], "done", demo)
            self.assertTrue(all(v == "done" for v in case["stages"].values()), demo)
            zadacha = (demo / "00-zadacha.md").read_text(encoding="utf-8")
            self.assertIn("СИНТЕТИЧЕСКОЕ", zadacha)
            self.assertIn("вымышлен", zadacha.lower())
            docs = [p for p in (demo / "05-dokumenty").glob("*") if p.suffix.lower() == ".md"]
            self.assertTrue(docs, demo)
        self.assertEqual(seen, DEPARTMENTS)

    def test_skill_frontmatter(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("name: legal-department-ru", text)
        self.assertIn("description:", text)
        self.assertIn("10 стадий", text)
        self.assertIn("Не требуется ни один платный скилл", text)

    def test_license_and_disclaimer(self):
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", license_text)
        disclaimer = (ROOT / "DISCLAIMER.md").read_text(encoding="utf-8")
        self.assertIn("не юридическая консультация", disclaimer.lower())
        self.assertIn("вымышлен", disclaimer.lower())

    def test_public_safety_no_internal_paths(self):
        forbidden = [
            "/Users/", "Obsidian", "Google Диск", "Google Drive", "dsh-bundles",
            "legal-cases", "ugolovnye-dela", "Штаб",
        ]
        problems = []
        for path in ROOT.rglob("*.md"):
            text = path.read_text(encoding="utf-8", errors="replace")
            for marker in forbidden:
                if marker in text:
                    problems.append(f"{path.relative_to(ROOT)}: {marker}")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_relative_markdown_links(self):
        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        problems = []
        for path in ROOT.rglob("*.md"):
            text = path.read_text(encoding="utf-8", errors="replace")
            for raw in link_re.findall(text):
                target = raw.strip()
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                target = target.split("#")[0].strip()
                if not target:
                    continue
                if target.startswith("<") and target.endswith(">"):
                    target = target[1:-1]
                resolved = (path.parent / target)
                if not resolved.exists():
                    problems.append(f"{path.relative_to(ROOT)} -> {raw}")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_no_template_placeholders_in_demos(self):
        for path in ROOT.glob("demo/**/*.md"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("[ЗАПОЛНИТЬ", text, path)
            self.assertNotIn("{{", text, path)


if __name__ == "__main__":
    unittest.main()
