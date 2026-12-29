#!/usr/bin/env python3
"""CLI юридического отдела: дела, стадии, проверка, реестр, чек-листы.

Только стандартная библиотека Python. Запуск из корня репозитория:

  python3 tools/department.py new-case --dept arbitration --slug dolg --title "..."
  python3 tools/department.py stage cases/2026-12-29_dolg --stage 03-fakty --status done
  python3 tools/department.py check cases/2026-12-29_dolg --complete
  python3 tools/department.py checklist --dept contracts --query "неустойка"
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STAGES_FILE = ROOT / "pipeline" / "stages.json"
DEPARTMENTS_DIR = ROOT / "departments"
PACKS_DIR = ROOT / "packs"
TEMPLATE_CASE = ROOT / "templates" / "case"

PLACEHOLDER_RE = re.compile(r"\[ЗАПОЛНИТЬ|\[заполнить|\{\{", re.IGNORECASE)
DATE_RE = re.compile(r"\b\d{2}\.\d{2}\.\d{4}\b|\b\d{4}-\d{2}-\d{2}\b")
REGISTRY_FIELDS = [
    "id", "department", "pack", "mode", "title", "client_label",
    "synthetic", "status", "current_stage", "next_deadline", "updated",
]
VALID_MODES = ("full", "light", "single")
VALID_STATUSES = ("pending", "in_progress", "done", "skipped")


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def load_stages() -> list[dict[str, Any]]:
    with STAGES_FILE.open(encoding="utf-8") as handle:
        data = json.load(handle)
    return data["stages"]


def stage_map() -> dict[str, dict[str, Any]]:
    return {stage["id"]: stage for stage in load_stages()}


def department_ids() -> list[str]:
    return sorted(p.name for p in DEPARTMENTS_DIR.iterdir() if (p / "department.json").is_file())


def pack_ids() -> list[str]:
    return sorted(p.name for p in PACKS_DIR.iterdir() if (p / "pack.json").is_file())


def load_department(dept: str) -> dict[str, Any]:
    path = DEPARTMENTS_DIR / dept / "department.json"
    if not path.is_file():
        raise SystemExit(f"Неизвестный отдел: {dept}. Доступные: {', '.join(department_ids())}")
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    data.setdefault("id", dept)
    return data


def load_pack(pack: str) -> dict[str, Any]:
    path = PACKS_DIR / pack / "pack.json"
    if not path.is_file():
        raise SystemExit(f"Неизвестный пак: {pack}. Доступные: {', '.join(pack_ids())}")
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    data.setdefault("id", pack)
    return data


def load_case(case_dir: Path) -> dict[str, Any]:
    path = case_dir / "case.json"
    if not path.is_file():
        raise SystemExit(f"Нет case.json в {case_dir}")
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def save_case(case_dir: Path, case: dict[str, Any]) -> None:
    case["updated"] = now_iso()
    with (case_dir / "case.json").open("w", encoding="utf-8") as handle:
        json.dump(case, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^\w]+", "-", value, flags=re.UNICODE)
    return value.strip("-_") or "case"


def add_registry_row(root: Path, case: dict[str, Any]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    path = root / "registry.csv"
    rows: list[dict[str, str]] = []
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
    rows = [row for row in rows if row.get("id") != case["id"]]
    rows.append({
        "id": case["id"],
        "department": case.get("department", ""),
        "pack": case.get("pack") or "",
        "mode": case.get("mode", ""),
        "title": case.get("title", ""),
        "client_label": case.get("client_label", ""),
        "synthetic": str(bool(case.get("synthetic"))).lower(),
        "status": case.get("status", "open"),
        "current_stage": case.get("current_stage", ""),
        "next_deadline": case.get("deadline", "") or "",
        "updated": case.get("updated", now_iso()),
    })
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REGISTRY_FIELDS)
        writer.writeheader()
        for row in sorted(rows, key=lambda r: r.get("id", "")):
            writer.writerow({field: row.get(field, "") for field in REGISTRY_FIELDS})


def update_registry(root: Path, case: dict[str, Any]) -> None:
    add_registry_row(root, case)


def case_root_for(case_dir: Path) -> Path:
    """Корень реестра: родитель папки дела. Для demo/tests реестр не обязателен."""
    return case_dir.parent


def artifact_issues(path: Path, display: str) -> list[str]:
    issues: list[str] = []
    if display.endswith("/"):
        directory = path
        if not directory.is_dir():
            return [f"{display}: нет папки"]
        docs = [
            p for p in directory.rglob("*")
            if p.is_file()
            and p.suffix.lower() in {".md", ".txt", ".docx", ".pdf"}
            and p.name.lower() != "readme.md"
        ]
        if not docs:
            issues.append(f"{display}: нет ни одного документа (кроме README)")
            return issues
        for doc in docs:
            if doc.suffix.lower() in {".md", ".txt"}:
                text = doc.read_text(encoding="utf-8", errors="replace")
                if PLACEHOLDER_RE.search(text):
                    issues.append(f"{display}: в {doc.name} остались шаблонные заглушки")
                elif len(text.strip()) < 80:
                    issues.append(f"{display}: {doc.name} слишком короткий для рабочего документа")
        return issues

    if not path.is_file():
        return [f"{display}: файл не создан"]
    if path.suffix.lower() in {".md", ".txt"}:
        text = path.read_text(encoding="utf-8", errors="replace")
        if PLACEHOLDER_RE.search(text):
            issues.append(f"{display}: остались шаблонные заглушки")
        if len(text.strip()) < 40:
            issues.append(f"{display}: файл слишком короткий")
    return issues


def check_artifacts(case_dir: Path, stage: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    for artifact in stage.get("artifacts", []):
        issues.extend(artifact_issues(case_dir / artifact, artifact))
    return issues


def content_gates(case_dir: Path, case: dict[str, Any]) -> list[str]:
    """Смысловые ворота сверх наличия файлов. Только для завершённых стадий."""
    issues: list[str] = []
    stages = case.get("stages", {})

    def done(stage_id: str) -> bool:
        return stages.get(stage_id) in ("done", "skipped")

    if done("02-proverka"):
        text = (case_dir / "00-priem.md").read_text(encoding="utf-8", errors="replace")
        if "Светофор" not in text:
            issues.append("00-priem.md: нет раздела «Светофор»")
        if not any(mark in text for mark in ("🟢", "🟡", "🔴", "зелёный", "зеленый", "красный", "жёлтый", "желтый")):
            issues.append("00-priem.md: не выставлен светофор")
    if done("04-pravo"):
        text = (case_dir / "03-normy-praktika-proverka.md").read_text(encoding="utf-8", errors="replace")
        if "Можно цитировать" not in text:
            issues.append("03-normy-praktika-proverka.md: нет раздела «Можно цитировать»")
    if done("05-strategiya"):
        text = (case_dir / "04-strategiya.md").read_text(encoding="utf-8", errors="replace")
        for marker in ("Шансы", "Цена", "План", "ломает"):
            if marker.lower() not in text.lower():
                issues.append(f"04-strategiya.md: нет раздела/маркера «{marker}»")
    if done("07-redtim"):
        text = (case_dir / "06-redtim.md").read_text(encoding="utf-8", errors="replace")
        if "вопрос" not in text.lower():
            issues.append("06-redtim.md: нет вопросов суда/оппонента")
    if done("09-klientu"):
        text = (case_dir / "08-klientu.md").read_text(encoding="utf-8", errors="replace")
        if "Что нужно от клиента" not in text:
            issues.append("08-klientu.md: нет раздела «Что нужно от клиента»")
    if done("10-sroki-zhurnal"):
        text = (case_dir / "09-sroki.md").read_text(encoding="utf-8", errors="replace")
        if not DATE_RE.search(text):
            issues.append("09-sroki.md: нет ни одной даты")
    return issues


def journal_issues(case_dir: Path, case: dict[str, Any]) -> list[str]:
    path = case_dir / "10-zhurnal.md"
    if not path.is_file():
        return ["10-zhurnal.md: файл не создан"]
    text = path.read_text(encoding="utf-8", errors="replace")
    issues: list[str] = []
    for stage_id, status in case.get("stages", {}).items():
        if status in ("done", "skipped") and stage_id not in text:
            issues.append(f"10-zhurnal.md: нет записи по стадии {stage_id}")
    return issues


def check_case(case_dir: Path, complete: bool, require_synthetic: bool) -> tuple[list[str], list[str], dict[str, Any]]:
    errors: list[str] = []
    warnings: list[str] = []
    case = load_case(case_dir)
    stages = stage_map()

    if case.get("department") not in department_ids():
        errors.append(f"case.json: неизвестный отдел {case.get('department!r')}")
    if case.get("pack"):
        try:
            pack = load_pack(str(case["pack"]))
            if pack.get("department") != case.get("department"):
                errors.append(
                    f"case.json: пак {case['pack']} относится к отделу {pack.get('department')}, "
                    f"а дело — к {case.get('department')}"
                )
        except SystemExit:
            errors.append(f"case.json: неизвестный пак {case.get('pack')!r}")
    if case.get("mode") not in VALID_MODES:
        errors.append(f"case.json: неизвестный режим {case.get('mode')!r}")
    if not case.get("title"):
        warnings.append("case.json: не заполнен title")

    stage_statuses = case.get("stages", {})
    for stage_id in stages:
        if stage_id not in stage_statuses:
            errors.append(f"case.json: нет стадии {stage_id}")
            continue
        status = stage_statuses[stage_id]
        if status not in VALID_STATUSES:
            errors.append(f"case.json: неверный статус стадии {stage_id}: {status!r}")
        if status == "done":
            errors.extend(check_artifacts(case_dir, stages[stage_id]))
        elif complete and status not in ("done", "skipped"):
            errors.append(f"стадия {stage_id} не завершена (статус {status})")

    if any(status in ("done", "skipped") for status in stage_statuses.values()):
        errors.extend(content_gates(case_dir, case))
        errors.extend(journal_issues(case_dir, case))

    if require_synthetic:
        if not case.get("synthetic"):
            errors.append("case.json: дело не помечено как synthetic")
        zadacha = case_dir / "00-zadacha.md"
        if zadacha.is_file():
            text = zadacha.read_text(encoding="utf-8", errors="replace")
            if "синтетическ" not in text.lower():
                errors.append("00-zadacha.md: нет пометки «синтетическое дело»")

    for artifact in ("00-zadacha.md", "00-priem.md", "01-fakty.md", "02-dokazatelstva.md",
                     "03-normy-praktika.md", "03-normy-praktika-proverka.md", "04-strategiya.md",
                     "06-redtim.md", "07-pravka.md", "08-klientu.md", "09-sroki.md", "10-zhurnal.md"):
        path = case_dir / artifact
        if not path.is_file():
            errors.append(f"{artifact}: файл отсутствует")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "[НЕ ПРОВЕРЕНО" in text:
            warnings.append(f"{artifact}: остались пометки [НЕ ПРОВЕРЕНО] — проверьте перед использованием")
        if "[___]" in text or "[указать]" in text:
            warnings.append(f"{artifact}: остались поля для заполнения человеком")

    return errors, warnings, case


def cmd_new_case(args: argparse.Namespace) -> int:
    dept = load_department(args.dept)
    if args.pack:
        pack = load_pack(args.pack)
        if pack.get("department") != args.dept:
            print(
                f"ОШИБКА: пак {args.pack} относится к отделу {pack.get('department')}, "
                f"а выбрано {args.dept}.",
                file=sys.stderr,
            )
            return 1
    root = Path(args.root).resolve()
    created = args.date or date.today().isoformat()
    slug = slugify(args.slug)
    case_dir = root / f"{created}_{slug}"
    if case_dir.exists():
        print(f"ОШИБКА: дело уже существует: {case_dir}", file=sys.stderr)
        return 1
    if not TEMPLATE_CASE.is_dir():
        print(f"ОШИБКА: нет шаблона {TEMPLATE_CASE}", file=sys.stderr)
        return 1
    root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(TEMPLATE_CASE, case_dir)
    (case_dir / "05-dokumenty").mkdir(exist_ok=True)
    case_id = case_dir.name
    stages = [stage["id"] for stage in load_stages()]
    case = {
        "schema": "legal-department-ru/case.v1",
        "id": case_id,
        "department": args.dept,
        "department_title": dept.get("title", args.dept),
        "pack": args.pack or "",
        "mode": args.mode,
        "title": args.title or slug,
        "client_label": args.client or "не указан",
        "synthetic": bool(args.synthetic),
        "created": created,
        "updated": now_iso(),
        "deadline": args.deadline or "",
        "status": "open",
        "current_stage": stages[0],
        "stages": {stage_id: "pending" for stage_id in stages},
        "route_note": args.note or "",
    }
    save_case(case_dir, case)
    add_registry_row(root, case)
    print(f"Создано дело: {case_dir}")
    print(f"Отдел: {args.dept} · режим: {args.mode} · id: {case_id}")
    print("Дальше: заполните 00-zadacha.md и 00-priem.md, затем отметьте стадии:")
    print(f"  python3 tools/department.py stage {case_dir} --stage 01-priem --status done --note \"...\"")
    return 0


def cmd_stage(args: argparse.Namespace) -> int:
    case_dir = Path(args.case).resolve()
    case = load_case(case_dir)
    stages = stage_map()
    if args.stage not in stages:
        print(f"ОШИБКА: неизвестная стадия {args.stage}. Доступные: {', '.join(stages)}", file=sys.stderr)
        return 1
    if args.status == "done" and not args.force:
        issues = check_artifacts(case_dir, stages[args.stage])
        if issues:
            print("ОШИБКА: стадия не проходит ворота:", file=sys.stderr)
            for issue in issues:
                print(f"  - {issue}", file=sys.stderr)
            print("Заполните артефакты или используйте --force (осознанно).", file=sys.stderr)
            return 1
        if args.stage == "04-pravo":
            text = (case_dir / "03-normy-praktika-proverka.md").read_text(encoding="utf-8", errors="replace")
            if "Можно цитировать" not in text:
                print("ОШИБКА: в проверке практики нет раздела «Можно цитировать»", file=sys.stderr)
                return 1
    case["stages"][args.stage] = args.status
    save_case(case_dir, case)

    journal = case_dir / "10-zhurnal.md"
    if journal.is_file():
        note = args.note or "стадия завершена"
        roles = stages[args.stage].get("roles", [])
        role = args.role or (roles[0] if roles else "отдел")
        artifacts = ", ".join(stages[args.stage].get("artifacts", []))
        line = f"- {now_iso()[:16]} · {args.stage} · {role} · {note} · {artifacts}\n"
        text = journal.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"^- \[ЗАПОЛНИТЬ: первая запись после приёма\]\n?", "", text, flags=re.IGNORECASE | re.MULTILINE)
        text = text.rstrip("\n") + "\n" + line
        journal.write_text(text, encoding="utf-8")

    ordered = [stage["id"] for stage in load_stages()]
    current = next((sid for sid in ordered if case["stages"].get(sid) not in ("done", "skipped")), None)
    case["current_stage"] = current or ""
    case["status"] = "done" if current is None else "open"
    save_case(case_dir, case)
    update_registry(case_root_for(case_dir), case)
    print(f"Стадия {args.stage}: {args.status}. Текущая: {case['current_stage'] or '—'}. Статус дела: {case['status']}.")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    case_dir = Path(args.case).resolve()
    errors, warnings, case = check_case(case_dir, args.complete, args.require_synthetic)
    payload = {
        "case": case.get("id"),
        "department": case.get("department"),
        "mode": case.get("mode"),
        "synthetic": bool(case.get("synthetic")),
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Проверка: {case_dir}")
        print(f"Отдел: {case.get('department')} · режим: {case.get('mode')} · синтетика: {'да' if case.get('synthetic') else 'нет'}")
        if errors:
            print(f"ОШИБКИ ({len(errors)}):")
            for issue in errors:
                print(f"  - {issue}")
        else:
            print("ОШИБКИ: нет")
        if warnings:
            print(f"ПРЕДУПРЕЖДЕНИЯ ({len(warnings)}):")
            for warning in warnings:
                print(f"  - {warning}")
        all_done = all(
            status in ("done", "skipped")
            for status in case.get("stages", {}).values()
        )
        if errors:
            print("ИТОГ: НЕ ГОТОВО")
        elif all_done:
            print("ИТОГ: ГОТОВО")
        else:
            print("ИТОГ: ПРОМЕЖУТОЧНАЯ ПРОВЕРКА — есть незавершённые стадии")
    return 0 if not errors else 1


def cmd_list(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    cases: list[dict[str, Any]] = []
    if root.is_dir():
        for path in sorted(root.iterdir()):
            if path.is_dir() and (path / "case.json").is_file():
                cases.append(load_case(path))
    if args.json:
        print(json.dumps(cases, ensure_ascii=False, indent=2))
        return 0
    if not cases:
        print(f"Дел в {root} пока нет.")
        return 0
    print(f"{'ID':<36} {'Отдел':<20} {'Режим':<6} {'Статус':<6} Текущая стадия")
    for item in cases:
        print(f"{item.get('id',''):<36} {item.get('department',''):<20} {item.get('mode',''):<6} {item.get('status',''):<6} {item.get('current_stage','')}")
    return 0


def stem(token: str) -> str:
    return token[:5] if len(token) >= 5 else token


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-zа-яё0-9]+", text.lower()) if len(t) >= 3]


def rank_checklists(dept: dict[str, Any], query: str) -> list[tuple[int, dict[str, Any]]]:
    q = query.lower()
    q_tokens = {stem(t) for t in tokenize(query)}
    ranked: list[tuple[int, dict[str, Any]]] = []
    for checklist in dept.get("checklists", []):
        score = 0
        for trigger in checklist.get("triggers", []):
            tl = trigger.lower().strip()
            if not tl:
                continue
            if tl in q:
                score += 5
                continue
            t_tokens = [stem(t) for t in tokenize(tl)]
            if t_tokens and all(t in q_tokens for t in t_tokens):
                score += 4
        title_tokens = {stem(t) for t in tokenize(checklist.get("title", "") + " " + checklist.get("summary", ""))}
        score += len(title_tokens & q_tokens)
        ranked.append((score, checklist))
    ranked.sort(key=lambda pair: (-pair[0], pair[1].get("id", "")))
    return ranked


def cmd_checklist(args: argparse.Namespace) -> int:
    dept = load_department(args.dept)
    ranked = rank_checklists(dept, args.query)
    matched = [(score, item) for score, item in ranked if score > 0] or ranked
    if args.json:
        print(json.dumps([
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "file": item.get("file"),
                "summary": item.get("summary", ""),
                "score": score,
            }
            for score, item in matched
        ], ensure_ascii=False, indent=2))
    else:
        print(f"Отдел: {dept.get('title', args.dept)}. Запрос: {args.query}")
        for score, item in matched:
            print(f"- {item.get('id')}: {item.get('title')} ({item.get('file')}) — score {score}")
        if not matched or matched[0][0] == 0:
            print("Точных совпадений нет — прочитайте чек-листы отдела и выберите вручную.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Юридический отдел: управление делами и качеством")
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new-case", help="создать папку дела из шаблона")
    new.add_argument("--dept", required=True, choices=department_ids())
    new.add_argument("--slug", required=True)
    new.add_argument("--title", default="")
    new.add_argument("--client", default="")
    new.add_argument("--date", default="")
    new.add_argument("--deadline", default="")
    new.add_argument("--mode", choices=VALID_MODES, default="full")
    new.add_argument("--pack", choices=[""] + pack_ids(), default="")
    new.add_argument("--synthetic", action="store_true", help="пометить дело как вымышленное")
    new.add_argument("--note", default="")
    new.add_argument("--root", default=str(ROOT / "cases"))
    new.set_defaults(func=cmd_new_case)

    stage = sub.add_parser("stage", help="отметить стадию дела")
    stage.add_argument("case")
    stage.add_argument("--stage", required=True, choices=[s["id"] for s in load_stages()])
    stage.add_argument("--status", choices=VALID_STATUSES, default="done")
    stage.add_argument("--note", default="")
    stage.add_argument("--role", default="")
    stage.add_argument("--force", action="store_true", help="обойти проверку артефактов (осознанно)")
    stage.set_defaults(func=cmd_stage)

    check = sub.add_parser("check", help="проверить папку дела")
    check.add_argument("case")
    check.add_argument("--complete", action="store_true", help="требовать все стадии завершёнными")
    check.add_argument("--require-synthetic", action="store_true")
    check.add_argument("--json", action="store_true")
    check.set_defaults(func=cmd_check)

    listing = sub.add_parser("list", help="список дел")
    listing.add_argument("--root", default=str(ROOT / "cases"))
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=cmd_list)

    checklist = sub.add_parser("checklist", help="подобрать чек-лист отдела по запросу")
    checklist.add_argument("--dept", required=True, choices=department_ids())
    checklist.add_argument("--query", required=True)
    checklist.add_argument("--json", action="store_true")
    checklist.set_defaults(func=cmd_checklist)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
