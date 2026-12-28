"""Збереження дерева: GEDCOM, JSON і таблиця CSV з одних і тих самих даних.

Частина rodyna (c) Pavlo Kulyk, ліцензія MIT, як у всього скіла.
"""
from __future__ import annotations

import csv
import io
import json
from html import escape
from pathlib import Path

from . import gedcom_import, records

SEX = {"male": "ч", "female": "ж"}
COLUMNS = ["Код", "Ім'я", "Прізвище", "Прізвище в шлюбі", "Стать", "Народження", "Місце народження", "Смерть",
           "Місце смерті", "Поховання", "Батько", "Мати", "Подружжя", "Діти", "Інші події", "Оцінка", "Примітка",
           *(f"Запис: {title.lower()}" for _, _, title in records.FIELDS)]


def clean(data: dict) -> dict:
    """Дані дерева без тимчасових полів, доданих лише для показу."""
    people = [{k: v for k, v in p.items() if k not in ("sources", "years", "also", "key_name")} for p in data["people"]]
    return {"title": data.get("title") or "", "focus": data.get("focus") or "", "people": people}


def to_ged(data: dict) -> str:
    return gedcom_import.dumps(data, title=data.get("title") or "")


def to_json(data: dict) -> str:
    return json.dumps({"format": "ukrainian-genealogy-tree", "version": 1, **clean(data)},
                      ensure_ascii=False, indent=1) + "\n"


def _when(ev: dict | None) -> str:
    return (ev or {}).get("date") or (ev or {}).get("gdate") or ""


def _cell(value) -> str:
    """Клітинку, яку редактор таблиць прийняв би за формулу, починаємо з апострофа."""
    s = str(value or "")
    return "'" + s if s[:1] in "=+-@\t\r" and s else s


def to_csv(data: dict, grades: dict | None = None) -> str:
    people = data["people"]
    by_id = {p["id"]: p for p in people}
    kids: dict[str, list[str]] = {}
    for p in people:
        for up in p.get("parents") or []:
            kids.setdefault(up, []).append(p["id"])

    def label(i):
        return f"{by_id[i].get('name') or 'невідомо'} ({i})" if i in by_id else ""

    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\r\n")
    w.writerow(COLUMNS)
    for p in people:
        up = [i for i in p.get("parents") or [] if i in by_id]
        father = next((i for i in up if by_id[i].get("sex") == "male"), "")
        mother = next((i for i in up if by_id[i].get("sex") == "female"), "")
        pairs = []
        for s in p.get("spouses") or []:
            when = ", ".join(x for x in (s.get("date"), s.get("place")) if x)
            pairs.append(label(s["id"]) + (f", шлюб: {when}" if when else ""))
        facts = [": ".join(x for x in (f.get("type"), ", ".join(
            y for y in (f.get("value"), f.get("date"), f.get("place")) if y)) if x) for f in p.get("facts") or []]
        recs = records.of(p)     # кілька записів – значення через « | », у кожному стовпці в тому самому порядку
        refs = [" | ".join(r.get(k, "") or "–" for r in recs) if any(r.get(k) for r in recs) else "" for k in records.KEYS]
        birth, death, burial = p.get("birth") or {}, p.get("death") or {}, p.get("burial") or {}
        w.writerow([_cell(x) for x in (
            p["id"], p.get("given") or ("" if p.get("surname") else p.get("name")), p.get("surname"),
            ", ".join(p.get("married") or []), SEX.get(p.get("sex"), ""),
            _when(birth), birth.get("place"), _when(death) or ("так" if p.get("deceased") else ""), death.get("place"),
            ", ".join(x for x in (_when(burial), burial.get("place")) if x),
            label(father), label(mother), "; ".join(pairs), "; ".join(label(i) for i in kids.get(p["id"], [])),
            "; ".join(facts), (grades or {}).get(p["id"], ""), p.get("note"), *refs)])
    return "\ufeff" + out.getvalue()


def buttons(data: dict, name: str, grades: dict | None = None) -> str:
    """Кнопки збереження для сторінки: файли вже всередині неї, інтернет не потрібен."""
    files = [("GED", f"{name}.ged", "text/plain", to_ged(data)),
             ("JSON", f"{name}.json", "application/json", to_json(data)),
             ("Таблиця CSV", f"{name}.csv", "text/csv", to_csv(data, grades))]
    packed = json.dumps([list(f[1:]) for f in files], ensure_ascii=False).replace("<", "\\u003c")
    row = "".join(f'<button type="button" class="btn" data-save="{i}">{f[0]}</button> ' for i, f in enumerate(files))
    row += (f'<button type="button" class="btn" data-save-png="{escape(name)}.png" '
            'title="Зображення всього дерева, яке зараз розкрите, разом із тим, що за межами вікна">PNG</button> '
            '<button type="button" class="btn" data-poster="tree" '
            'title="Дерево на кількох аркушах із полями для склеювання">PDF для друку</button>')
    js = Path(__file__).with_name("export.js").read_text("utf-8")
    return (f'<p class="save-tree"><span data-save-what>Зберегти дерево ({len(data["people"])} осіб, усі дані):</span> {row}</p>'
            f'<script type="application/json" id="save-data">{packed}</script><script>{js}</script>')
