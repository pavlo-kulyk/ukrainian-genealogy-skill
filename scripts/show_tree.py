#!/usr/bin/env python3
"""Показує дослідницьке дерево: з файлу GEDCOM робить одну сторінку HTML, що працює без інтернету.

show_tree.py research.ged tree.html [--focus P1] [--all] [--title "..."] [--hide-living] [--force]
--focus        від кого рахувати спорідненість спочатку (код з таблиці людей або GEDCOM). Без цього дерево загальне:
               спершу нікого не вибрано. На сторінці спорідненість перераховується щодо будь-якої вибраної людини
--all          усі люди на полотні; без цього віддалені гілки сховано за значком «+N»
--hide-living  людей, які можуть бути живі, показати без імені, дат і приміток
Натиснути «+N» – дерево розгорнеться навколо цієї людини, і вона стане посередині.
Натиснути ім'я в таблиці – сторінка плавно перейде до картки цієї людини.
Під деревом є кнопки, що зберігають усе дерево як GED, JSON або таблицю CSV.
Вхідний файл не змінюється, нікуди в мережу нічого не надсилається.
"""
import argparse
import copy
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rodyna_tree import export, gedcom_import, graph, graph_views  # noqa: E402

LIMIT = 1500
LIFE = 110
GRADE = re.compile(r"(ДОВЕДЕНО|ЙМОВІРНО|МОЖЛИВО|НЕ ВИРІШЕНО|СПРОСТОВАНО)(?:, (?:оригінал|індекс|зі слів))?")


def year(value):
    m = re.search(r"\d{4}", value or "")
    return int(m[0]) if m else None


def maybe_living(people):
    """Усі, про кого не видно, що вони померли або народилися понад 110 років тому."""
    edge = datetime.date.today().year - LIFE
    gone, queue = set(), []
    for p in people:
        born = year((p.get("birth") or {}).get("gdate") or p.get("years"))
        if p.get("death") or p.get("deceased") or p.get("burial"):
            gone.add(p["id"])
        if born and born <= edge:
            gone.add(p["id"])
            queue.append(p["id"])
    parents = {p["id"]: p.get("parents") or [] for p in people}
    while queue:  # предки людини, що народилася так давно, теж не живі
        for up in parents.get(queue.pop(), []):
            if up not in gone:
                gone.add(up)
                queue.append(up)
    return {p["id"] for p in people} - gone


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("gedcom")
    a.add_argument("html")
    a.add_argument("--focus")
    a.add_argument("--title", default="Дослідницьке дерево")
    a.add_argument("--all", action="store_true")
    a.add_argument("--hide-living", action="store_true")
    a.add_argument("--force", action="store_true", help="перезаписати наявний файл")
    o = a.parse_args()
    if os.path.exists(o.html) and not o.force:
        sys.exit(f"{o.html} вже існує; додай --force, щоб перезаписати")
    data = gedcom_import.load(o.gedcom)
    ids = {p["id"] for p in data["people"]}
    if o.focus:
        code = o.focus.strip("@")
        found = next((c for c in (code, "I" + code) if c in ids), None)
        if not found:
            sys.exit(f"людини {o.focus} у файлі немає")
        data["focus"] = found
    hidden = maybe_living(data["people"]) if o.hide_living else set()
    data["people"] = [
        {**{k: p[k] for k in ("id", "sex", "parents", "spouses") if k in p}, "name": "Можливо, жива особа"}
        if p["id"] in hidden else p for p in data["people"]]
    data["title"] = o.title
    kept, grades = copy.deepcopy(data), {}
    for p in data["people"]:  # оцінку з примітки видно просто на картці
        m = GRADE.search(p.get("note") or "")
        if m:
            p["sources"] = [m[0].lower()]
            grades[p["id"]] = m[0]
    if o.all and len(ids) > LIMIT:
        sys.exit(f"--all показує не більше {LIMIT} людей, у файлі {len(ids)}; вибери --focus")
    result = graph.build_graph(data, show_all=ids if o.all else None)
    if not o.focus and not o.all:  # загальне дерево відкриваємо там, де видно найбільше людей
        data["focus"] = graph_views.widest(result, graph.build_graph)
        result = graph.build_graph(data)
    with open(o.html, "w", encoding="utf-8") as f:
        name = os.path.splitext(os.path.basename(o.html))[0]
        f.write(graph.render_graph_html(result, title=o.title, general=not o.focus,
                                        after_tree=export.buttons(kept, name, grades)))
    away = 0 if o.all else len(result.graph.get("hidden") or [])
    print(f"{o.html}: людей {len(ids)}, за значками «+N» {away}, "
          f"без зв'язку з головною особою {len(result.unreachable)}, приховано як можливо живих {len(hidden)}")


if __name__ == "__main__":
    main()
