#!/usr/bin/env python3
"""Звіряє вік людини в усіх подіях її життя.

check_ages.py events.csv
Стовпці: person, event, date, age, basis, source. Дата: РРРР, РРРР-ММ або РРРР-ММ-ДД.
Події: народження, шлюб, народження дитини, смерть, розпис, перепис, інше.
Усі дати однієї людини мають бути за одним стилем. Файл лише читається.
"""
import calendar
import csv
import re
import sys
from datetime import date, timedelta

MAIN = ["народження", "шлюб", "народження дитини", "смерть"]
EVENTS = set(MAIN) | {"розпис", "перепис", "інше"}


def span(s):
    """Найраніший і найпізніший день для неповної дати."""
    m = re.fullmatch(r"(\d{4})(?:-(\d\d))?(?:-(\d\d))?", s)
    if not m:
        raise ValueError(f"дата «{s}» не РРРР, РРРР-ММ або РРРР-ММ-ДД")
    y, mo, d = int(m[1]), m[2] and int(m[2]), m[3] and int(m[3])
    if d:
        return date(y, mo, d), date(y, mo, d)
    if mo:
        return date(y, mo, 1), date(y, mo, calendar.monthrange(y, mo)[1])
    return date(y, 1, 1), date(y, 12, 31)


def back(d, years):
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def born(when, age):
    """Межі народження за віком у повних роках."""
    lo, hi = span(when)
    return back(lo, age + 1) + timedelta(days=1), back(hi, age)


def gap(a, b):
    """Відстань між двома проміжками в роках; 0, якщо вони перетинаються."""
    return max(0, (max(a[0], b[0]) - min(a[1], b[1])).days / 365.25)


def years(p):
    a, b = p[0].year, p[1].year
    return str(a) if a == b else f"{a}–{b}"


def fmt(x):
    return f"{x:.1f}".replace(".", ",")


def report(name, rows):
    print(f"\n{name}")
    births = [r for r in rows if r["event"] == "народження"]
    ref = span(births[0]["date"]) if births else None
    est = []
    for r in sorted(rows, key=lambda r: r["date"]):
        line = f"  {r['date']}  {r['event']}"
        if r["age"]:
            b = born(r["date"], int(r["age"]))
            est.append(b)
            line += f", вік {r['age']} → народження {years(b)}"
            if ref:
                line += f" (розбіжність {fmt(gap(b, ref))} р.)"
        elif ref and r["event"] != "народження":
            lo, hi = span(r["date"])
            a, b = int((lo - ref[1]).days / 365.25), int((hi - ref[0]).days / 365.25)
            line += f", насправді мав(ла) {a if a == b else f'{a}–{b}'} р."
        print(f"{line} [{r['basis'] or 'основу не вказано'}]")
    pts = est + ([ref] if ref else [])
    worst = max((gap(a, b) for a in pts for b in pts), default=0)
    if len(pts) > 1:
        verdict = ("звичайна" if worst <= 2 else
                   "допустима, якщо збігаються батько, подружжя й село" if worst <= 5 else
                   "ЗАВЕЛИКА: перевір, чи це не тезка")
        print(f"  Найбільша розбіжність: {fmt(worst)} р. – {verdict}")
    else:
        print("  Порівнювати ще нема з чим")
    if len(births) > 1:
        print("  УВАГА: кілька записів про власне народження, звір їх")
    if ref:
        for r in rows:
            if span(r["date"])[1] < ref[0]:
                print(f"  УВАГА: {r['event']} {r['date']} раніше за народження")
    deaths = [span(r["date"])[1] for r in rows if r["event"] == "смерть"]
    if deaths:
        for r in rows:
            late = 300 if r["event"] == "народження дитини" else 0
            if (span(r["date"])[0] - min(deaths)).days > late:
                print(f"  УВАГА: {r['event']} {r['date']} після смерті")
    miss = [e for e in MAIN if not any(r["event"] == e for r in rows)]
    if miss:
        print(f"  Ще шукати: {', '.join(miss)}")


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        lack = {"person", "event", "date", "age", "basis", "source"} - set(rd.fieldnames or [])
        if lack:
            sys.exit(f"Бракує стовпців: {', '.join(sorted(lack))}")
        rows = [{k: (v or "").strip() for k, v in r.items() if k} for r in rd]
    err, people = [], {}
    for n, r in enumerate(rows, 2):
        if not r["person"]:
            err.append(f"рядок {n}: немає імені")
        if r["event"] not in EVENTS:
            err.append(f"рядок {n}: невідома подія «{r['event']}»")
        if r["age"] and not re.fullmatch(r"\d{1,3}", r["age"]):
            err.append(f"рядок {n}: вік має бути цілим числом")
        try:
            span(r["date"])
        except ValueError as e:
            err.append(f"рядок {n}: {e}")
        people.setdefault(r["person"], []).append(r)
    if err:
        sys.exit("\n".join(err))
    for name, rs in people.items():
        report(name, rs)


if __name__ == "__main__":
    main()
