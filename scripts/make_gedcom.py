#!/usr/bin/env python3
"""Збирає окреме дослідницьке дерево GEDCOM 5.5.1 з двох таблиць CSV.

make_gedcom.py people.csv families.csv out.ged
Кожна людина мусить мати оцінку, основу (оригінал, індекс або зі слів) і джерело.
Відомості зі слів не можуть мати оцінки ДОВЕДЕНО.
Вхідні файли не змінюються. Наявний вихідний файл перезаписується лише з --force.
"""
import argparse
import csv
import os
import re
import sys

GRADES = {"ДОВЕДЕНО", "ЙМОВІРНО", "МОЖЛИВО", "НЕ ВИРІШЕНО", "СПРОСТОВАНО"}
BASES = {"оригінал", "індекс", "зі слів"}
MON = "JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC"
DAY = rf"(?:(?:\d{{1,2}} )?(?:{MON}) )?\d{{4}}"
DATE = re.compile(rf"(?:(?:ABT|BEF|AFT|EST|CAL) )?{DAY}|BET {DAY} AND {DAY}")
ID = re.compile(r"[A-Za-z0-9]+")


def read(path, need):
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        missing = need - set(r.fieldnames or [])
        if missing:
            sys.exit(f"{path}: бракує стовпців {', '.join(sorted(missing))}")
        rows = [{k: (v or "").strip() for k, v in row.items() if k} for row in r]
    return rows


def text(level, tag, value):
    """Рядки GEDCOM для довільного тексту: CONT для нових рядків, CONC для довгих."""
    out = []
    for i, line in enumerate(value.replace("@", "@@").splitlines() or [""]):
        parts = [line[j:j + 100] for j in range(0, len(line), 100)] or [""]
        for n, part in enumerate(parts):
            if n:
                out.append(f"{level + 1} CONC {part}")
            elif i:
                out.append(f"{level + 1} CONT {part}")
            else:
                out.append(f"{level} {tag} {part}")
    return out


def check(people, families):
    err, ids = [], set()
    for n, p in enumerate(people, 2):
        w = f"people, рядок {n} ({p['id'] or 'без id'})"
        if not ID.fullmatch(p["id"]):
            err.append(f"{w}: id має складатися з латинських літер і цифр")
        if p["id"] in ids:
            err.append(f"{w}: id повторюється")
        ids.add(p["id"])
        if p["sex"] not in {"M", "F", "U"}:
            err.append(f"{w}: sex має бути M, F або U")
        if p["grade"] not in GRADES:
            err.append(f"{w}: немає або невідома оцінка")
        if p["basis"] not in BASES:
            err.append(f"{w}: basis має бути «оригінал», «індекс» або «зі слів»")
        if p["basis"] == "зі слів" and p["grade"] == "ДОВЕДЕНО":
            err.append(f"{w}: зі слів не можна ставити ДОВЕДЕНО")
        if not p["source"]:
            err.append(f"{w}: немає джерела")
        for k in ("birth", "death"):
            if p[k] and not DATE.fullmatch(p[k]):
                err.append(f"{w}: дата «{p[k]}» не у форматі GEDCOM")
    fids, parents = set(), {}
    for n, f in enumerate(families, 2):
        w = f"families, рядок {n} ({f['id'] or 'без id'})"
        if not ID.fullmatch(f["id"]) or f["id"] in fids:
            err.append(f"{w}: id хибний або повторюється")
        fids.add(f["id"])
        kids = f["children"].split()
        for x in [f["husband"], f["wife"], *kids]:
            if x and x not in ids:
                err.append(f"{w}: людини {x} немає в таблиці people")
        for k in kids:
            if k in parents:
                err.append(f"{w}: {k} уже є дитиною родини {parents[k]}")
            if k in (f["husband"], f["wife"]):
                err.append(f"{w}: {k} записано і батьком чи матір'ю, і дитиною")
            parents[k] = f["id"]
        if f["marriage"] and not DATE.fullmatch(f["marriage"]):
            err.append(f"{w}: дата «{f['marriage']}» не у форматі GEDCOM")
    return err


def build(people, families):
    out = ["0 HEAD", "1 SOUR ukrainian-genealogy", "1 GEDC", "2 VERS 5.5.1",
           "2 FORM LINEAGE-LINKED", "1 CHAR UTF-8", "1 SUBM @SUBM1@",
           "0 @SUBM1@ SUBM", "1 NAME Research tree"]
    for p in people:
        i = p["id"]
        out += [f"0 @I{i}@ INDI", f"1 NAME {p['given']} /{p['surname']}/", f"1 SEX {p['sex']}"]
        for tag, d, pl in (("BIRT", "birth", "birth_place"), ("DEAT", "death", "death_place")):
            if p[d] or p[pl]:
                out.append(f"1 {tag}")
                if p[d]:
                    out.append(f"2 DATE {p[d]}")
                if p[pl]:
                    out += text(2, "PLAC", p[pl])
        note = f"{p['grade']}, {p['basis']}. {p['source']}."
        out += text(1, "NOTE", note + (f" {p['note']}" if p["note"] else ""))
        for f in families:
            if i in (f["husband"], f["wife"]):
                out.append(f"1 FAMS @F{f['id']}@")
            if i in f["children"].split():
                out.append(f"1 FAMC @F{f['id']}@")
    for f in families:
        out.append(f"0 @F{f['id']}@ FAM")
        out += [f"1 {t} @I{f[k]}@" for t, k in (("HUSB", "husband"), ("WIFE", "wife")) if f[k]]
        out += [f"1 CHIL @I{c}@" for c in f["children"].split()]
        if f["marriage"] or f["marriage_place"]:
            out.append("1 MARR")
            if f["marriage"]:
                out.append(f"2 DATE {f['marriage']}")
            if f["marriage_place"]:
                out += text(2, "PLAC", f["marriage_place"])
    return "\n".join(out + ["0 TRLR", ""])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("people")
    a.add_argument("families")
    a.add_argument("out")
    a.add_argument("--force", action="store_true", help="перезаписати наявний вихідний файл")
    a = a.parse_args()
    if os.path.realpath(a.out) in {os.path.realpath(a.people), os.path.realpath(a.families)}:
        sys.exit("Вихідний файл збігається із вхідним")
    if os.path.exists(a.out) and not a.force:
        sys.exit(f"{a.out} уже існує; додайте --force, щоб перезаписати")
    people = read(a.people, {"id", "sex", "given", "surname", "birth", "birth_place", "death",
                             "death_place", "grade", "basis", "source", "note"})
    families = read(a.families, {"id", "husband", "wife", "children", "marriage", "marriage_place"})
    err = check(people, families)
    if err:
        sys.exit("\n".join(err))
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(build(people, families))
    print(f"{a.out}: {len(people)} осіб, {len(families)} родин")


if __name__ == "__main__":
    main()
