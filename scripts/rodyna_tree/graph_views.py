"""Розгортання гілок на сторінці-файлі: натиснути «+N» – і дерево перебудовується навколо цієї людини.

На сайті нове полотно рахує сервер. Сторінка-файл працює без інтернету, тому всі потрібні полотна
побудовано наперед, стиснуто й вкладено в неї; браузер розпаковує їх сам (graph_views.js).

Цей файл разом із graph_views.js і graph_views.css копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import base64
import json
import zlib
from collections import deque
from dataclasses import replace
from html import escape
from pathlib import Path


def _limit(people: int) -> int:
    """Скільки полотен вкладати: для великих дерев менше, щоб сторінка будувалася за розумний час."""
    return max(40, min(400, 2_000_000 // max(people, 1)))


def _doors(graph: dict) -> list[str]:
    """Люди зі значком «+N» (для копії картки – сама людина)."""
    return [c.get("copy_of") or c["id"] for c in graph.get("cards", []) if c.get("hidden_count")]


def build_views(result, build, stage_html, *, limit: int | None = None) -> dict[str, str]:
    """Полотна всіх людей, до яких можна дійти за значками, від найближчих: {особа: HTML полотна}.

    ``build(дані)`` будує граф, ``stage_html(граф)`` малює полотно. Без значків – порожній словник."""
    if not _doors(result.graph):
        return {}
    limit = limit or _limit(len(result.input.people))
    start = result.input.focus
    views = {start: stage_html(result.graph)}
    queue, seen = deque(_doors(result.graph)), {start}
    while queue and len(views) < limit:
        pid = queue.popleft()
        if pid in seen or pid not in result.input.people:
            continue
        seen.add(pid)
        graph = build(replace(result.input, focus=pid)).graph
        views[pid] = stage_html(graph)
        queue.extend(p for p in _doors(graph) if p not in seen)
    return views


def widest(result, build, *, limit: int | None = None) -> str:
    """Людина, від якої на полотні видно найбільше карток: з неї відкривають загальне дерево."""
    views = build_views(result, build, lambda graph: len(graph["cards"]), limit=limit)
    return max(views, key=views.get) if views else result.input.focus


def views_html(result, build, stage_html, *, limit: int | None = None) -> str:
    """Готовий шматок сторінки: стиснуті полотна, стилі й скрипт. Порожньо, якщо розгортати нічого."""
    views = build_views(result, build, stage_html, limit=limit)
    if len(views) < 2:
        return ""
    names = {pid: result.input.people[pid].name or "невідомо" for pid in views}
    data = json.dumps({"start": result.input.focus, "names": names, "views": views},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    packed = base64.b64encode(zlib.compress(data, 9)).decode("ascii")
    here = Path(__file__)
    css = next(p for p in (here.with_name("graph_views.css"), here.parent / "static" / "graph_views.css") if p.exists())
    return (
        f"<style>{css.read_text('utf-8')}</style>"
        f'<script type="application/octet-stream" data-ft-views="{escape(str(len(views)), quote=True)}">{packed}</script>'
        f"<script>{css.with_suffix('.js').read_text('utf-8')}</script>"
    )
