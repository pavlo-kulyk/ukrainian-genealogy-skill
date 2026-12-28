"""Що стоїть на короткій картці дерева-файлу: дати життя й місце народження.

Дата повна, якщо вона відома («01.05.1996»), інакше рік; якщо обидві дати не вміщаються в рядок – лише роки.
Оцінки й інші подробиці – у таблиці під деревом. Файл копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import re

_MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
_EXACT = re.compile(rf"(?:(\d\d?) )?({'|'.join(_MONTHS)}) (\d{{4}})")
FITS = 25           # стільки знаків уміщається в рядок картки


def _exact(event: dict | None) -> str:
    m = _EXACT.fullmatch(((event or {}).get("gdate") or "").strip().upper())
    if not m:
        return ""
    return (f"{int(m[1]):02d}." if m[1] else "") + f"{_MONTHS.index(m[2]) + 1:02d}.{m[3]}"


def dates(person: dict) -> str:
    """Рядок дат замість ``years``: приблизні роки («~1818») лишаються такими, як у ``years``."""
    years = person.get("years") or ""
    born, dash, died = years.partition("\u2013")
    born, died = _exact(person.get("birth")) or born, _exact(person.get("death")) or died
    full = f"{born} \u2013 {died}" if dash and "." in born + died else born + dash + died
    return full if len(full) <= FITS else years


def describe(people: list[dict]) -> None:
    """Дописати кожній людині рядки картки; оцінка (sources) лишається в таблиці, на картці її не буде."""
    for p in people:
        p["card_dates"] = dates(p)
        p["card_place"] = (p.get("birth") or {}).get("place") or ""
