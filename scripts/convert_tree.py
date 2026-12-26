#!/usr/bin/env python3
"""Перетворює дерево користувача: GED або JSON -> GED, JSON, таблиця CSV чи робочі таблиці.

convert_tree.py tree.ged tree.json          уся інформація у JSON; так само .ged і .csv
convert_tree.py tree.ged --tables work/     people.csv, families.csv і records.csv для make_gedcom.py
convert_tree.py tree.ged --gaps P1          прямі предки людини і чого про кожного бракує
Вхідний файл не змінюється, нікуди в мережу нічого не надсилається.
Фото, контактів і посилань на джерела сторонніх програм тут немає: первісний файл зберігай.
"""
import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_gedcom import BASES, DATE, GRADES  # noqa: E402
from rodyna_tree import export, gedcom_import, records  # noqa: E402
from show_tree import GRADE  # noqa: E402


def load(path):
    if not path.lower().endswith(".json"):
        return gedcom_import.load(path)
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict) or data.get("format") != "ukrainian-genealogy-tree":
        sys.exit(f"{path}: це не дерево, збережене цим скілом")
    return data


def grades_of(people):
    return {p["id"]: m[0] for p in people if (m := GRADE.search(p.get("note") or ""))}


def gdate(ev):
    """Дата для таблиці й залишок, який туди не вміщається."""
    d = " ".join(((ev or {}).get("gdate") or "").upper().split())
    return (d, "") if not d or DATE.fullmatch(d) else ("", (ev or {}).get("gdate"))


def tables(data, folder, source, force):
    people = data["people"]
    sex = {"male": "M", "female": "F"}
    rows, fams = [], {}
    for p in people:
        note = p.get("note") or ""
        head = re.match(r"(%s), (%s)\. (.+?)\.(?: |$)" % ("|".join(GRADES), "|".join(BASES)), note, re.S)
        extra = [] if head else [note] if note else []
        if head:
            extra = [note[head.end():]] if note[head.end():] else []
        birth, more = gdate(p.get("birth"))
        extra += [f"народження: {more}"] if more else []
        death, more = gdate(p.get("death"))
        extra += [f"смерть: {more}"] if more else []
        for k, word in (("birth", "про народження"), ("death", "про смерть")):
            ev = p.get(k) or {}
            extra += [f"{word}: {x}" for x in (ev.get("cause"), ev.get("note")) if x]
        if p.get("deceased") and not death:
            extra.append("помер(ла), дати немає")
        if p.get("married"):
            extra.append("прізвище в шлюбі: " + ", ".join(p["married"]))
        for f in p.get("facts") or []:
            extra.append(f"{f.get('type')}: " + ", ".join(x for x in (f.get("value"), f.get("date"), f.get("place")) if x))
        if p.get("burial"):
            extra.append("поховання: " + ", ".join(x for x in (p["burial"].get("date"), p["burial"].get("place")) if x))
        rows.append([code(p["id"]), sex.get(p.get("sex"), "U"), p.get("given", ""), p.get("surname", ""),
                     birth, (p.get("birth") or {}).get("place", ""), death, (p.get("death") or {}).get("place", ""),
                     head[1] if head else "МОЖЛИВО", head[2] if head else "зі слів", head[3] if head else source,
                     "; ".join(extra)])
    if len({r[0] for r in rows}) != len(rows):
        sys.exit("коди людей збігаються після очищення; таблиці не створено")
    kind = {p["id"]: p.get("sex") for p in people}

    def fam(a, b):
        if kind.get(a) == "female" or kind.get(b) == "male":
            a, b = b, a
        return fams.setdefault((a, b), {"kids": [], "date": "", "place": ""})

    for p in people:
        for s in p.get("spouses") or []:
            f = fam(p["id"], s["id"])
            f["date"], f["place"] = f["date"] or gdate(s)[0], f["place"] or s.get("place", "")
    for p in people:
        up = [i for i in p.get("parents") or [] if i in kind]
        if up:
            fam(up[0], up[1] if len(up) > 1 else "")["kids"].append(p["id"])
    os.makedirs(folder, exist_ok=True)
    sheets = {
        "people.csv": [["id", "sex", "given", "surname", "birth", "birth_place", "death", "death_place", "grade",
                        "basis", "source", "note"], *rows],
        "families.csv": [["id", "husband", "wife", "children", "marriage", "marriage_place"],
                         *([f"F{n}", code(h), code(w), " ".join(map(code, f["kids"])), f["date"], f["place"]]
                           for n, ((h, w), f) in enumerate(fams.items(), 1))]}
    recs = [[code(p["id"]), *(r.get(k, "") for k in records.KEYS)] for p in people for r in records.of(p)]
    if recs:
        sheets["records.csv"] = [["person", *records.KEYS], *recs]
    for name in sheets:
        if os.path.exists(os.path.join(folder, name)) and not force:
            sys.exit(f"{os.path.join(folder, name)} вже існує; додай --force, щоб перезаписати")
    for name, sheet in sheets.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(sheet)
    print(f"{folder}: {len(rows)} осіб, {len(fams)} родин")


def code(i):
    return re.sub(r"[^A-Za-z0-9]", "", i or "")


def gaps(data, who):
    by_id = {p["id"]: p for p in data["people"]}
    start = next((i for i in (who.strip("@"), "I" + who.strip("@")) if i in by_id), None)
    if not start:
        sys.exit(f"людини {who} у файлі немає")
    row, seen, level = [start], set(), 0
    while row:
        print(f"\n## Покоління {level}")
        up = []
        for i in row:
            if i in seen:
                continue
            seen.add(i)
            p, no = by_id[i], []
            kin = [by_id[x].get("sex") for x in p.get("parents") or [] if x in by_id]
            birth, death = p.get("birth") or {}, p.get("death") or {}
            no += [] if birth.get("date") else ["дати народження"]
            no += [] if birth.get("place") else ["місця народження"]
            no += [] if p.get("surname") else ["прізвища" + (" (дівочого)" if p.get("sex") == "female" else "")]
            no += [] if "male" in kin else ["батька"]
            no += [] if "female" in kin else ["матері"]
            no += [] if any(s.get("date") for s in p.get("spouses") or []) else ["шлюбу"]
            no += [] if death.get("date") else ["смерті"]
            print(f"- {p.get('name') or 'невідомо'} ({i}{', ' + p['years'] if p.get('years') else ''}): "
                  + ("бракує " + ", ".join(no) if no else "усе є"))
            up += [x for x in p.get("parents") or [] if x in by_id]
        row, level = up, level + 1


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("tree")
    a.add_argument("out", nargs="?")
    a.add_argument("--tables", metavar="ТЕКА")
    a.add_argument("--gaps", metavar="КОД")
    a.add_argument("--source", help="що записати як джерело в робочих таблицях")
    a.add_argument("--force", action="store_true", help="перезаписати наявні файли")
    o = a.parse_args()
    if not (o.out or o.tables or o.gaps):
        a.error("вкажи вихідний файл, --tables або --gaps")
    data = load(o.tree)
    if not data.get("people"):
        sys.exit(f"{o.tree}: людей не знайдено, це не дерево GEDCOM")
    if o.out:
        ext = os.path.splitext(o.out)[1].lower()
        make = {".ged": export.to_ged, ".json": export.to_json,
                ".csv": lambda d: export.to_csv(d, grades_of(d["people"]))}.get(ext)
        if not make:
            sys.exit("вихідний файл має закінчуватися на .ged, .json або .csv")
        if os.path.exists(o.out) and (os.path.samefile(o.out, o.tree) or not o.force):
            sys.exit(f"{o.out} вже існує; додай --force, щоб перезаписати (вхідний файл перезаписати не можна)")
        with open(o.out, "w", encoding="utf-8", newline="") as f:
            f.write(make(data))
        print(f"{o.out}: {len(data['people'])} осіб")
    if o.tables:
        tables(data, o.tables, o.source or f"Дерево користувача, файл {os.path.basename(o.tree)}", o.force)
    if o.gaps:
        gaps(data, o.gaps)


if __name__ == "__main__":
    main()
