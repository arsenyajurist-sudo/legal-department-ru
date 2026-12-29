#!/usr/bin/env python3
"""Проверка реквизитов: ИНН, ОГРН/ОГРНИП, КПП.

  python3 tools/validate.py inn 7707083893
  python3 tools/validate.py ogrn 1027700132195
  python3 tools/validate.py kpp 773601001 --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

INN10_WEIGHTS = [2, 4, 10, 3, 5, 9, 4, 6, 8]
INN12_WEIGHTS_11 = [7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
INN12_WEIGHTS_12 = [3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
KPP_RE = re.compile(r"^\d{4}[0-9A-Z]{2}\d{3}$")


def inn_valid(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if len(digits) == 10:
        control = sum(int(d) * w for d, w in zip(digits, INN10_WEIGHTS)) % 11 % 10
        return control == int(digits[9])
    if len(digits) == 12:
        first = sum(int(d) * w for d, w in zip(digits, INN12_WEIGHTS_11)) % 11 % 10
        second = sum(int(d) * w for d, w in zip(digits, INN12_WEIGHTS_12)) % 11 % 10
        return first == int(digits[10]) and second == int(digits[11])
    return False


def ogrn_valid(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if len(digits) == 13:
        return int(digits[:12]) % 11 % 10 == int(digits[12])
    if len(digits) == 15:
        return int(digits[:14]) % 13 % 10 == int(digits[14])
    return False


def kpp_valid(value: str) -> bool:
    return bool(KPP_RE.match(value.strip().upper()))


def check(kind: str, value: str) -> dict[str, Any]:
    digits = re.sub(r"\D", "", value) if kind in ("inn", "ogrn") else value.strip().upper()
    if kind == "inn":
        valid = inn_valid(value)
        expected_length = "10 или 12 цифр"
    elif kind == "ogrn":
        valid = ogrn_valid(value)
        expected_length = "13 или 15 цифр"
    else:
        valid = kpp_valid(value)
        expected_length = "9 символов: 4 цифры + 2 буквы/цифры + 3 цифры"
    return {
        "kind": kind,
        "value": digits,
        "valid": valid,
        "expected": expected_length,
        "note": "Проверена только контрольная сумма; существование реквизита в реестре не проверяется.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Проверка реквизитов")
    parser.add_argument("kind", choices=["inn", "ogrn", "kpp"])
    parser.add_argument("value")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = check(args.kind, args.value)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"{args.kind.upper()}: {result['value']} — {'КОРРЕКТНО' if result['valid'] else 'НЕКОРРЕКТНО'}")
        print(f"Ожидается: {result['expected']}")
        print(result["note"])
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
