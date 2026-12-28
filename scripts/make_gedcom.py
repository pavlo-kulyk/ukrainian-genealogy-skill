#!/usr/bin/env python3
"""Збирає окреме дослідницьке дерево GEDCOM 5.5.1 з двох таблиць CSV.

make_gedcom.py people.csv families.csv out.ged [--records records.csv]
Кожна людина мусить мати оцінку, основу (оригінал, індекс або зі слів) і джерело.
Стовпець married у people.csv – прізвище після шлюбу; surname тоді дівоче. Його можна пропустити.
Відомості зі слів не можуть мати оцінки ДОВЕДЕНО.
Реквізити книг – третя таблиця: person, event, book, archive, fond, opys, sprava, page, number,
film, frame, basis, url. Рядок на кожен запис; порожні клітинки дозволено, стовпці можна пропускати.
Наприкінці показує, у кого немає жодного запису, де бракує посилання і які зв'язки в родинах не мають
спільного запису; дерево при цьому все одно складається.
Вхідні файли не змінюються. Наявний вихідний файл перезаписується лише з --force.
"""
import argparse
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rodyna_tree import records as refs  # noqa: E402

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


def check_records(rows, people):
    err, ids = [], {p["id"] for p in people}
    for n, r in enumerate(rows, 2):
        w = f"records, рядок {n} ({r['person'] or 'без людини'})"
        if r["person"] not in ids:
            err.append(f"{w}: такої людини немає в таблиці people")
        if r.get("basis") not in ("оригінал", "індекс"):
            err.append(f"{w}: basis має бути «оригінал» або «індекс»")
        if not r["event"]:
            err.append(f"{w}: немає події")
        if r.get("url") and "url" not in refs.clean(r):
            err.append(f"{w}: посилання має починатися з https:// і бути без пробілів")
        extra = set(r) - {"person", *refs.KEYS}
        if extra and n == 2:
            err.append(f"records: невідомі стовпці {', '.join(sorted(extra))}")
    return err


def documents(rows):
    """Ознаки документів людини. Двоє мають спільний документ, якщо збігається хоч одна: адреса, аркуш або той самий список двору."""
    out = set()
    for r in rows:
        if r.get("url"):
            out.add(r["url"])
        if r.get("sprava") and (r.get("page") or r.get("number")):
            out.add(tuple(r.get(k, "") for k in ("archive", "fond", "opys", "sprava", "page", "number")))
        if r.get("book") and re.match("сповідний|перепис|ревізія|родинний", r["event"], re.I):
            out.add(tuple(r.get(k, "") for k in ("event", "book", "page", "number", "frame")))   # інший аркуш – інший двір
    return out


def gaps(people, families, records):
    """Чого бракує таблиці під деревом: люди без записів, записи без посилання, зв'язки без спільного документа."""
    name = {p["id"]: f"{p['given']} {p['surname']}".strip() + f" ({p['id']})" for p in people}
    seen = {r["person"] for r in records}
    bare = [name[p["id"]] for p in people if p["id"] not in seen and p["basis"] != "зі слів"]
    nolink = [f"{name[r['person']]}: {r['event']}" for r in records if not r.get("url")]
    docs = {i: documents([r for r in records if r["person"] == i]) for i in name}
    loose = []
    for f in families:
        parents = [f[k] for k in ("husband", "wife") if f[k]]
        pairs = [tuple(parents)] if len(parents) == 2 else []
        pairs += [(p, c) for c in f["children"].split() for p in parents]
        loose += [f"{name[a]} – {name[b]}" for a, b in pairs if seen & {a, b} and not docs[a] & docs[b]]
    return [f"{title} – {len(rows)}: " + "; ".join(rows[:20]) + ("; …" if len(rows) > 20 else "")
            for title, rows in (("Без жодного запису в records", bare), ("Записи без посилання", nolink),
                                ("Зв'язки без спільного запису", loose)) if rows]


def build(people, families, records=()):
    out = ["0 HEAD", "1 SOUR ukrainian-genealogy", "1 GEDC", "2 VERS 5.5.1",
           "2 FORM LINEAGE-LINKED", "1 CHAR UTF-8", "1 SUBM @SUBM1@",
           "0 @SUBM1@ SUBM", "1 NAME Research tree"]
    for p in people:
        i = p["id"]
        out += [f"0 @I{i}@ INDI", f"1 NAME {p['given']} /{p['surname']}/",
                *([f"2 _MARNM {p['married']}"] if p.get("married") else []), f"1 SEX {p['sex']}"]
        for tag, d, pl in (("BIRT", "birth", "birth_place"), ("DEAT", "death", "death_place")):
            if p[d] or p[pl]:
                out.append(f"1 {tag}")
                if p[d]:
                    out.append(f"2 DATE {p[d]}")
                if p[pl]:
                    out += text(2, "PLAC", p[pl])
        note = f"{p['grade']}, {p['basis']}. {p['source']}."
        out += text(1, "NOTE", note + (f" {p['note']}" if p["note"] else ""))
        out += refs.to_gedcom({"records": [r for r in records if r["person"] == i]})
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
    a.add_argument("--records", metavar="CSV", help="таблиця реквізитів книг")
    a.add_argument("--force", action="store_true", help="перезаписати наявний вихідний файл")
    a = a.parse_args()
    if os.path.realpath(a.out) in {os.path.realpath(x) for x in (a.people, a.families, a.records) if x}:
        sys.exit("Вихідний файл збігається із вхідним")
    if os.path.exists(a.out) and not a.force:
        sys.exit(f"{a.out} уже існує; додайте --force, щоб перезаписати")
    people = read(a.people, {"id", "sex", "given", "surname", "birth", "birth_place", "death",
                             "death_place", "grade", "basis", "source", "note"})
    families = read(a.families, {"id", "husband", "wife", "children", "marriage", "marriage_place"})
    records = read(a.records, {"person", "event", "basis"}) if a.records else []
    err = check(people, families) + check_records(records, people)
    if err:
        sys.exit("\n".join(err))
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(build(people, families, records))
    print(f"{a.out}: {len(people)} осіб, {len(families)} родин" + (f", {len(records)} записів у книгах" if a.records else ""))
    for line in gaps(people, families, records):
        print(line)


if __name__ == "__main__":
    main()
