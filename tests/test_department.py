import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def run(*args):
    return subprocess.run(
        [sys.executable, "tools/department.py", *map(str, args)],
        cwd=ROOT, capture_output=True, text=True,
    )


class DepartmentCLITests(unittest.TestCase):
    def test_demo_cases_pass(self):
        demos = sorted(ROOT.glob("demo/*/*/"))
        self.assertEqual(len(demos), 4)
        for demo in demos:
            with self.subTest(demo=demo.name):
                completed = run("check", demo, "--complete", "--require-synthetic")
                self.assertEqual(
                    completed.returncode, 0,
                    msg=completed.stdout + "\n" + completed.stderr,
                )

    def test_new_case_creates_full_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            completed = run(
                "new-case", "--dept", "arbitration", "--pack", "debt-collection",
                "--slug", "test-case", "--title", "Тестовое дело",
                "--date", "2026-12-29", "--mode", "full", "--synthetic",
                "--root", tmp,
            )
            self.assertEqual(completed.returncode, 0, msg=completed.stderr)
            case_dir = Path(tmp) / "2026-12-29_test-case"
            self.assertTrue((case_dir / "case.json").is_file())
            self.assertTrue((case_dir / "05-dokumenty").is_dir())
            for name in (
                "00-zadacha.md", "00-priem.md", "01-fakty.md", "02-dokazatelstva.md",
                "03-normy-praktika.md", "03-normy-praktika-proverka.md",
                "04-strategiya.md", "06-redtim.md", "07-pravka.md",
                "08-klientu.md", "09-sroki.md", "10-zhurnal.md",
            ):
                self.assertTrue((case_dir / name).is_file(), name)
            case = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
            self.assertEqual(case["department"], "arbitration")
            self.assertEqual(case["pack"], "debt-collection")
            self.assertEqual(case["mode"], "full")
            self.assertTrue(case["synthetic"])
            self.assertEqual(len(case["stages"]), 10)
            self.assertEqual(case["status"], "open")
            self.assertTrue((Path(tmp) / "registry.csv").is_file())

    def test_stage_requires_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            run(
                "new-case", "--dept", "contracts", "--slug", "empty",
                "--title", "Пустое дело", "--date", "2026-12-29",
                "--root", tmp, "--synthetic",
            )
            case_dir = Path(tmp) / "2026-12-29_empty"
            completed = run("stage", case_dir, "--stage", "01-priem", "--status", "done")
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("ворота", completed.stderr.lower())

    def test_stage_appends_journal_and_updates_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            run(
                "new-case", "--dept", "contracts", "--slug", "filled",
                "--title", "Заполненное дело", "--date", "2026-12-29",
                "--root", tmp, "--synthetic",
            )
            case_dir = Path(tmp) / "2026-12-29_filled"
            (case_dir / "00-zadacha.md").write_text(
                "# Задача\n\nСинтетическое дело. Проверить договор поставки на 2 000 000 рублей, "
                "подготовить redline и переговорную позицию до 2027-01-15. "
                "Клиент — вымышленная компания. Вопросы: сумма предоплаты, срок поставки, качество.\n",
                encoding="utf-8",
            )
            completed = run(
                "stage", case_dir, "--stage", "01-priem", "--status", "done",
                "--note", "Задача зафиксирована",
            )
            self.assertEqual(completed.returncode, 0, msg=completed.stderr)
            case = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
            self.assertEqual(case["stages"]["01-priem"], "done")
            self.assertEqual(case["current_stage"], "02-proverka")
            journal = (case_dir / "10-zhurnal.md").read_text(encoding="utf-8")
            self.assertIn("01-priem", journal)
            self.assertIn("Задача зафиксирована", journal)
            registry = (Path(tmp) / "registry.csv").read_text(encoding="utf-8")
            self.assertIn("2026-12-29_filled", registry)
            self.assertIn("02-proverka", registry)

    def test_complete_check_fails_for_new_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            run(
                "new-case", "--dept", "general-jurisdiction", "--slug", "incomplete",
                "--title", "Незавершённое", "--date", "2026-12-29",
                "--root", tmp, "--synthetic",
            )
            case_dir = Path(tmp) / "2026-12-29_incomplete"
            completed = run("check", case_dir, "--complete", "--require-synthetic")
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("не завершена", completed.stdout)

    def test_check_detects_template_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = ROOT / "demo" / "contracts" / "2026-12-10_dogovor-postavki"
            dest = Path(tmp) / "case"
            shutil.copytree(source, dest)
            target = dest / "04-strategiya.md"
            target.write_text(
                target.read_text(encoding="utf-8") + "\n[ЗАПОЛНИТЬ: проверка]\n",
                encoding="utf-8",
            )
            completed = run("check", dest, "--complete", "--require-synthetic")
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("заглушки", completed.stdout)

    def test_check_requires_synthetic_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            run(
                "new-case", "--dept", "contracts", "--slug", "not-synthetic",
                "--title", "Не синтетика", "--date", "2026-12-29",
                "--root", tmp,
            )
            case_dir = Path(tmp) / "2026-12-29_not-synthetic"
            completed = run("check", case_dir, "--require-synthetic")
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("synthetic", completed.stdout)

    def test_list_shows_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            run(
                "new-case", "--dept", "criminal", "--slug", "list-case",
                "--title", "Список", "--date", "2026-12-29",
                "--root", tmp, "--synthetic",
            )
            completed = run("list", "--root", tmp, "--json")
            self.assertEqual(completed.returncode, 0, msg=completed.stderr)
            payload = json.loads(completed.stdout)
            self.assertEqual(len(payload), 1)
            self.assertEqual(payload[0]["id"], "2026-12-29_list-case")


if __name__ == "__main__":
    unittest.main()
