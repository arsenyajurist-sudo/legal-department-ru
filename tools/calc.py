#!/usr/bin/env python3
"""Детерминированные расчёты юридического отдела.

Считает пошлина, неустойка, проценты по ст. 395 ГК, процессуальный срок
и сумма прописью. Числа из вывода можно вставлять в документ, но редакцию
нормы, ставки и производственный календарь нужно сверять на дату применения.

Примеры:
  python3 tools/calc.py duty --claim 860100 --kind arbitration
  python3 tools/calc.py penalty --debt 850000 --rate 0.1 --from 2026-05-01 \
      --to 2026-12-08 --payment 2026-05-15:200000
  python3 tools/calc.py deadline --start 2026-12-15 --days 30 --roll forward
  python3 tools/calc.py sum --amount 860100.50
"""
from __future__ import annotations

import argparse
import calendar
import json
import sys
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

MONEY = Decimal("0.01")

# Шкалы госпошлины. Версия указана рядом: при изменении редакции числа недействительны.
ARBITRATION_SCALE = (
    "09.09.2024",
    "ст. 333.21 НК РФ (ред. с 09.09.2024)",
    [
        (100_000, None, 10_000, 0),
        (1_000_000, 100_000, 10_000, 5),
        (10_000_000, 1_000_000, 55_000, 3),
        (50_000_000, 10_000_000, 325_000, 1),
        (None, 50_000_000, 725_000, 0.5),
    ],
    10_000_000,
)

COURT_SCALE = (
    "09.09.2024",
    "ст. 333.19 НК РФ (ред. с 09.09.2024)",
    [
        (100_000, None, 4_000, 0),
        (300_000, 100_000, 4_000, 3),
        (500_000, 300_000, 10_000, 2),
        (1_000_000, 500_000, 14_000, 1),
        (3_000_000, 1_000_000, 19_000, 0.5),
        (8_000_000, 3_000_000, 29_000, 0.3),
        (24_000_000, 8_000_000, 44_000, 0.2),
        (50_000_000, 24_000_000, 76_000, 0.1),
        (None, 50_000_000, 102_000, 0.05),
    ],
    900_000,
)

# Нерабочие праздничные дни по ст. 112 ТК РФ. Переносы выходных не учитываются.
HOLIDAYS = {
    2025: ["01-01", "01-02", "01-03", "01-04", "01-05", "01-06", "01-07", "01-08",
           "02-23", "03-08", "05-01", "05-09", "06-12", "11-04"],
    2026: ["01-01", "01-02", "01-03", "01-04", "01-05", "01-06", "01-07", "01-08",
           "02-23", "03-08", "05-01", "05-09", "06-12", "11-04"],
    2027: ["01-01", "01-02", "01-03", "01-04", "01-05", "01-06", "01-07", "01-08",
           "02-23", "03-08", "05-01", "05-09", "06-12", "11-04"],
}

UNITS_M = ["", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
UNITS_F = ["", "одна", "две", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
TEENS = ["десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать",
         "пятнадцать", "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят",
        "семьдесят", "восемьдесят", "девяносто"]
HUNDREDS = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот",
            "семьсот", "восемьсот", "девятьсот"]


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(MONEY, ROUND_HALF_UP)


def plural(count: int, forms: tuple[str, str, str]) -> str:
    tail = abs(count) % 100
    if 11 <= tail <= 19:
        return forms[2]
    tail %= 10
    if tail == 1:
        return forms[0]
    if 2 <= tail <= 4:
        return forms[1]
    return forms[2]


def trio(value: int, feminine: bool = False) -> str:
    words: list[str] = []
    hundreds, rest = divmod(value, 100)
    if hundreds:
        words.append(HUNDREDS[hundreds])
    tens, units = divmod(rest, 10)
    if tens == 1:
        words.append(TEENS[units])
    else:
        if tens:
            words.append(TENS[tens])
        if units:
            words.append((UNITS_F if feminine else UNITS_M)[units])
    return " ".join(words)


def sum_in_words(amount) -> str:
    total = Decimal(str(amount)).quantize(MONEY, ROUND_HALF_UP)
    rubles = int(total)
    kopecks = int((total - rubles) * 100)
    groups: list[str] = []
    rest = rubles
    names = [
        ("", "", ""),
        ("тысяча", "тысячи", "тысяч"),
        ("миллион", "миллиона", "миллионов"),
        ("миллиард", "миллиарда", "миллиардов"),
    ]
    index = 0
    while rest > 0 or index == 0:
        rest, part = divmod(rest, 1000)
        if part or index == 0:
            word = trio(part, feminine=(index == 1))
            name = ""
            if index > 0 and part:
                name = plural(part, names[index])
            groups.append(" ".join(x for x in (word, name) if x).strip())
        index += 1
    body = " ".join(reversed([g for g in groups if g])) or "ноль"
    rub = plural(rubles, ("рубль", "рубля", "рублей"))
    kop = plural(kopecks, ("копейка", "копейки", "копеек"))
    return f"{body} {rub} {kopecks:02d} {kop}"


def duty(claim, kind: str) -> dict:
    version, label, rows, cap = ARBITRATION_SCALE if kind == "arbitration" else COURT_SCALE
    claim_dec = Decimal(str(claim))
    if claim_dec <= 0:
        raise SystemExit("Цена иска должна быть больше нуля")
    for upper, base_from, fixed, percent in rows:
        if upper is None or claim_dec <= upper:
            extra = Decimal(0) if base_from is None else (claim_dec - Decimal(base_from))
            total = Decimal(fixed) + extra * Decimal(percent) / Decimal(100)
            capped = False
            if cap is not None and total > Decimal(cap):
                total = Decimal(cap)
                capped = True
            return {
                "kind": kind,
                "scale": label,
                "scaleVersion": version,
                "claim": str(money(claim_dec)),
                "duty": str(money(total)),
                "fixed": fixed,
                "percent": percent,
                "overBase": str(money(extra)),
                "capped": capped,
                "note": "Проверить редакцию НК РФ и льготы на дату подачи: ставки меняются.",
            }
    raise SystemExit("Не удалось подобрать шкалу")


def parse_payments(values) -> list[tuple[date, Decimal]]:
    out: list[tuple[date, Decimal]] = []
    for raw in values or []:
        try:
            when, amount = raw.split(":")
            out.append((date.fromisoformat(when), Decimal(amount)))
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(f"Платёж должен быть в виде ГГГГ-ММ-ДД:сумма, получено: {raw}") from exc
    return sorted(out)


def penalty(debt, rate_percent, start, end, payments) -> dict:
    debt_dec = Decimal(str(debt))
    rate = Decimal(str(rate_percent)) / Decimal(100)
    start_date, end_date = date.fromisoformat(start), date.fromisoformat(end)
    if start_date > end_date:
        raise SystemExit("Дата окончания раньше даты начала")
    schedule = []
    for pay_date, amount in payments:
        if isinstance(pay_date, str):
            pay_date = date.fromisoformat(pay_date)
        schedule.append((pay_date, Decimal(str(amount))))
    schedule = [(pay_date, amount) for pay_date, amount in schedule if pay_date <= end_date]
    segments: list[dict] = []
    cursor = start_date
    balance = debt_dec
    index = 0
    while cursor <= end_date:
        while index < len(schedule) and schedule[index][0] <= cursor:
            balance -= schedule[index][1]
            index += 1
        segment_end = end_date
        if index < len(schedule):
            segment_end = schedule[index][0] - timedelta(days=1)
        days = (segment_end - cursor).days + 1
        if days > 0 and balance > 0:
            amount = money(balance * rate * days)
            segments.append({
                "from": cursor.isoformat(),
                "to": segment_end.isoformat(),
                "days": days,
                "balance": str(money(balance)),
                "penalty": str(amount),
            })
        cursor = segment_end + timedelta(days=1)
    total = sum((Decimal(s["penalty"]) for s in segments), Decimal(0))
    return {
        "ratePercentPerDay": str(rate_percent),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "segments": segments,
        "total": str(money(total)),
        "note": "Проверить основание (договор/закон), базу начисления и правило оплаты в день платежа.",
    }


def is_holiday(day: date) -> bool:
    return f"{day.month:02d}-{day.day:02d}" in HOLIDAYS.get(day.year, [])


def deadline(start: str, days: int, roll: str) -> dict:
    start_date = date.fromisoformat(start)
    raw = start_date + timedelta(days=days)
    day = raw
    if roll == "forward":
        while day.weekday() >= 5 or is_holiday(day):
            day += timedelta(days=1)
    elif roll == "back":
        while day.weekday() >= 5 or is_holiday(day):
            day -= timedelta(days=1)
    return {
        "start": start_date.isoformat(),
        "days": days,
        "raw": raw.isoformat(),
        "result": day.isoformat(),
        "rolled": raw != day,
        "weekday": ["пн", "вт", "ср", "чт", "пт", "сб", "вс"][day.weekday()],
        "note": "См. ст. 114 АПК / ст. 108 ГПК; праздники и переносы выходных сверить с календарём года.",
    }


def days_in_year(year: int) -> int:
    return 366 if calendar.isleap(year) else 365


def interest(debt, start, end, rates_file) -> dict:
    if not rates_file:
        raise SystemExit(
            "Для процентов по ст. 395 ГК нужен файл ставок: "
            '--rates rates.json с {"2026-01-01": 21.0, ...}'
        )
    with open(rates_file, encoding="utf-8") as handle:
        table = json.load(handle)
    points = sorted((date.fromisoformat(k), Decimal(str(v))) for k, v in table.items())
    debt_dec = Decimal(str(debt))
    start_date, end_date = date.fromisoformat(start), date.fromisoformat(end)
    if start_date > end_date:
        raise SystemExit("Дата окончания раньше даты начала")
    segments: list[dict] = []
    cursor = start_date
    while cursor <= end_date:
        current = None
        for when, value in points:
            if when <= cursor:
                current = value
        if current is None:
            raise SystemExit(f"Нет ставки на {cursor.isoformat()}")
        next_change = end_date + timedelta(days=1)
        for when, _ in points:
            if when > cursor:
                next_change = min(next_change, when)
                break
        next_year = date(cursor.year + 1, 1, 1)
        segment_end = min(end_date, next_change - timedelta(days=1), next_year - timedelta(days=1))
        days = (segment_end - cursor).days + 1
        amount = debt_dec * current / Decimal(100) * Decimal(days) / Decimal(days_in_year(cursor.year))
        segments.append({
            "from": cursor.isoformat(),
            "to": segment_end.isoformat(),
            "days": days,
            "rate": str(current),
            "daysInYear": days_in_year(cursor.year),
            "interest": str(money(amount)),
        })
        cursor = segment_end + timedelta(days=1)
    total = sum((Decimal(s["interest"]) for s in segments), Decimal(0))
    return {
        "basis": "ст. 395 ГК РФ",
        "debt": str(money(debt_dec)),
        "segments": segments,
        "total": str(money(total)),
        "note": "Ставки и правило расчёта проверить на дату; АПК/ГПК могут предусматривать иной порядок.",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Калькулятор юридического отдела")
    sub = parser.add_subparsers(dest="command", required=True)

    duty_parser = sub.add_parser("duty", help="госпошлина по цене иска")
    duty_parser.add_argument("--claim", required=True)
    duty_parser.add_argument("--kind", choices=["arbitration", "court"], default="arbitration")

    penalty_parser = sub.add_parser("penalty", help="неустойка по периодам с учётом платежей")
    penalty_parser.add_argument("--debt", required=True)
    penalty_parser.add_argument("--rate", required=True, help="процент в день, например 0.1")
    penalty_parser.add_argument("--from", dest="start", required=True)
    penalty_parser.add_argument("--to", dest="end", required=True)
    penalty_parser.add_argument("--payment", action="append", default=[],
                                help="ГГГГ-ММ-ДД:сумма, можно повторять")

    deadline_parser = sub.add_parser("deadline", help="расчёт срока и перенос")
    deadline_parser.add_argument("--start", required=True)
    deadline_parser.add_argument("--days", type=int, required=True)
    deadline_parser.add_argument("--roll", choices=["none", "forward", "back"], default="forward")

    interest_parser = sub.add_parser("interest", help="проценты по ст. 395 ГК РФ")
    interest_parser.add_argument("--debt", required=True)
    interest_parser.add_argument("--from", dest="start", required=True)
    interest_parser.add_argument("--to", dest="end", required=True)
    interest_parser.add_argument("--rates", help="JSON со ставками по датам")

    sum_parser = sub.add_parser("sum", help="сумма прописью")
    sum_parser.add_argument("--amount", required=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "duty":
        result = duty(args.claim, args.kind)
    elif args.command == "penalty":
        result = penalty(args.debt, args.rate, args.start, args.end, parse_payments(args.payment))
    elif args.command == "deadline":
        result = deadline(args.start, args.days, args.roll)
    elif args.command == "interest":
        result = interest(args.debt, args.start, args.end, args.rates)
    else:
        result = {"amount": str(money(args.amount)), "words": sum_in_words(args.amount)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
