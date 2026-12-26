"""Спорідненість щодо будь-якої людини на сторінці-файлі: вибрали іншу – і всі назви перерахувалися.

Назви рахує Python (одне джерело правил), а сторінка містить їх готовими й стиснутими: рядок на кожну людину,
у ньому номери назв для всіх інших. Показує їх graph_relations.js, вибір людини – graph_pick.js.

Цей файл разом із graph_relations.js копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import base64
import json
import zlib
from pathlib import Path

CELLS = 2_250_000        # для дерев понад 1500 людей рядки є не для всіх, щоб сторінка будувалася за розумний час


def relations_html(ids: list[str], labels_of, *, start: str, cells: int = CELLS) -> str:
    """Готовий шматок сторінки. ``labels_of(особа)`` – {інша особа: назва спорідненості щодо цієї}.

    ``start`` – від кого побудовано перше полотно: її рядок є завжди."""
    known: dict[str, int] = {"": 0}
    rows: dict[str, list[int]] = {}
    order = [start, *(i for i in ids if i != start)]
    for pid in order[: max(1, cells // max(len(ids), 1))]:
        labels = labels_of(pid)
        rows[pid] = [known.setdefault(labels.get(i, ""), len(known)) for i in ids]
    data = json.dumps({"ids": ids, "labels": list(known), "rows": rows}, ensure_ascii=False, separators=(",", ":"))
    packed = base64.b64encode(zlib.compress(data.encode("utf-8"), 9)).decode("ascii")
    here = Path(__file__)
    js = next(p for p in (here.with_name("graph_relations.js"), here.parent / "static" / "graph_relations.js") if p.exists())
    return (f'<script type="application/octet-stream" data-ft-relations>{packed}</script>'
            f"<script>{js.read_text('utf-8')}</script>")
