"""Схема зв'язку двох людей на сторінці-файлі: вибрали двох – і видно всі переходи від першої до другої.

Пара може бути будь-яка, тому шлях і розкладку рахує браузер (graph_path.js), а сторінка містить стислий граф
(батьки, подружжя), готові картки й правила написання імен (same_name.py) для пошуку. Найкоротший шлях шукаємо
так само, як ``_paths_from`` у graph.py, тож він завжди той, з якого взято назву спорідненості.

Цей файл разом із graph_path.js і graph_path.css копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import base64
import json
import zlib
from pathlib import Path

from . import same_name


def path_html(idx, cards: dict[str, str]) -> str:
    """Готовий шматок сторінки. ``idx`` – зв'язки (graph._Index), ``cards`` – {особа: HTML картки без спорідненості}."""
    people = []
    for pid, p in idx.g.people.items():                 # порядок той самий, що в graph.py: від нього залежить вибір серед рівних
        if pid not in cards:
            continue
        one = {"id": pid, "name": p.name or "невідомо", "sex": p.sex, "card": cards[pid], "also": p.extra.get("also", ""),
               "about": " \u00b7 ".join(x for x in (p.extra.get("card_dates") or p.years, p.extra.get("card_place")) if x),
               "parents": [x for x in idx.parents.get(pid, []) if x in cards],
               "spouses": [[x, kind] for x, kind in idx.spouses.get(pid, {}).items() if x in cards]}
        if p.uncertain:
            one["unsure"] = 1
        people.append(one)
    spell = {"letters": same_name._CYRILLIC, "latin": same_name._LATIN,
             "given": [line.split() for line in same_name.GIVEN.strip().splitlines()]}
    data = json.dumps({"people": people, "spell": spell}, ensure_ascii=False, separators=(",", ":"))
    packed = base64.b64encode(zlib.compress(data.encode("utf-8"), 9)).decode("ascii")
    here = Path(__file__)
    css = next(p for p in (here.with_name("graph_path.css"), here.parent / "static" / "graph_path.css") if p.exists())
    return (f"<style>{css.read_text('utf-8')}</style>"
            f'<script type="application/octet-stream" data-ft-people>{packed}</script>'
            f"<script>{css.with_suffix('.js').read_text('utf-8')}</script>")
