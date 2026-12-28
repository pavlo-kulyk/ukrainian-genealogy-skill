"""Картки, лінії й полотно дерева.

Частина rodyna (c) Pavlo Kulyk, ліцензія MIT, як у всього скіла.
"""
from __future__ import annotations
from .nodes import Card, Tree
GRAPH_CARD_W = 200
GRAPH_CARD_H = 130
GRAPH_PAD_X = 24
GRAPH_PAD_Y = 24
_CARD_EXTRA_KEYS = ("card_years", "card_place", "card_note", "card_url", "card_highlight", "card_marker", "card_marker_title")


def _card_dict(card: Card) -> dict:
    p = card.person
    out = {
        "type": "card",
        "person": {
            "name": p.name,
            "first_name": p.first_name,
            "patronymic": p.patronymic,
            "current_surname": p.current_surname,
            "gender": p.gender,
            "relations": p.relation_label,
            "placeholder": p.placeholder,
            "provenance": p.provenance,
            "provenance_short": p.provenance_short,
            "gender_dispute": p.gender_dispute,
            "role": card.role,
        },
        "extra_classes": card.css_role,
    }
    for key in _CARD_EXTRA_KEYS:
        if p.extra.get(key):
            out["person"][key] = p.extra[key]
    return out


def _graph_card_dict(card: Card, pos: dict, tree: Tree, positions: dict[str, dict[str, float]]) -> dict:
    out = _card_dict(card)
    collapsed_count = int(card.person.extra.get("collapsed_count") or 0)
    out.update({
        "id": card.node_id,
        "generation": card.generation,
        "x_order": card.x_order,
        "x": round(pos["x"]),
        "y": round(pos["y"]),
        "w": GRAPH_CARD_W,
        "h": GRAPH_CARD_H,
        "collapsed_count": collapsed_count,
        "collapsed_title": card.person.extra.get("collapsed_title", ""),
        "collapsed_branch_id": card.person.extra.get("collapsed_branch_id", ""),
    })
    return out


def _segment(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    kind: str,
    link_type: str = "current",
    from_id: str = "",
    to_id: str = "",
) -> dict:
    return {
        "x1": round(x1),
        "y1": round(y1),
        "x2": round(x2),
        "y2": round(y2),
        "kind": kind,
        "link_type": link_type,
        "from_id": from_id,
        "to_id": to_id,
    }


from html import escape
from pathlib import Path
PAGE_CSS = """
:root {
  --c-border: #e2e8f0;
  --c-text: #0f172a;
  --c-muted: #64748b;
  --c-bg: #ffffff;
  --c-panel: #ffffff;
  --c-accent: #0f766e;
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: 24px 16px 48px;
  font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
  color: var(--c-text); background: var(--c-bg);
}
.page { max-width: 1400px; margin: 0 auto; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 18px; margin: 32px 0 6px; }
h3 { font-size: 15px; margin: 0 0 6px; }
.muted { color: var(--c-muted); }
.small { font-size: 12px; }
.panel { background: var(--c-panel); border: 1px solid var(--c-border); border-radius: 10px; padding: 16px; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; vertical-align: top; padding: 8px 10px; border-bottom: 1px solid var(--c-border); }
th { font-size: 12px; color: var(--c-muted); font-weight: 600; background: #f8fafc; }
.tag { display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 11px; background: #f1f5f9; color: #334155; }
.tag-warn { background: #fef3c7; color: #92400e; }
.tag-muted { background: #f1f5f9; color: #64748b; }
.btn { font: inherit; padding: 6px 12px; border-radius: 6px; border: 1px solid #cbd5e1; background: #fff; cursor: pointer; }
.btn-light { background: #fff; }
.notice { margin: 12px 0; padding: 10px 14px; border-radius: 8px; background: #fffbeb; border: 1px solid #f59e0b; color: #92400e; }
footer { margin-top: 40px; }
"""


def _asset(name: str) -> str:
    return Path(__file__).with_name(name).read_text("utf-8")


def _e(value) -> str:
    return escape("" if value is None else str(value), quote=True)


def _card_html(person: dict, extra_classes: str = "") -> str:
    classes = ["ft-card", person.get("gender") or "unknown"]
    if person.get("placeholder"):
        classes.append("placeholder")
    if person.get("gender_dispute"):
        classes.append("disputed")
    if person.get("card_highlight"):
        classes.append(f"ft-hl-{person['card_highlight']}")
    if extra_classes:
        classes.append(extra_classes)
    tip = f' title="{_e(person["card_note"])}"' if person.get("card_note") else ""
    name = _e(person.get("name"))
    if person.get("card_marker"):
        # v3: позначка особи – кружечок ліворуч від першої літери імені
        mt = _e(person.get("card_marker_title") or person["card_marker"])
        name = (f'<span class="ft-mark ft-mark-{_e(person["card_marker"])}" role="img"'
                f' title="{mt}" aria-label="{mt}"></span>{name}')
    parts = [
        f'<div class="{_e(" ".join(classes))}"{tip} data-rule-card="{_e(person.get("role") or "")}"'
        f' data-rule-scope="{_e(person.get("relations") or "")}">',
        (f'<a class="ft-name" href="{_e(person["card_url"])}" target="_blank" rel="noopener">{name}</a>'
         if person.get("card_url") else f'<div class="ft-name">{name}</div>'),
    ]
    if person.get("relations"):
        parts.append(f'<div class="ft-rel" title="{_e(person["relations"])}">{_e(person["relations"])}</div>')
    if person.get("card_years"):
        parts.append(f'<div class="ft-years">{_e(person["card_years"])}</div>')
    if person.get("card_place"):
        size = len(person.get("name") or "")            # що коротше ім'я, то більше рядків лишається місцю
        lines = 3 if size <= 20 else 2 if size <= 40 else 1
        parts.append(f'<div class="ft-place ft-place--{lines}" title="{_e(person["card_place"])}">{_e(person["card_place"])}</div>')

    if person.get("provenance_short"):
        parts.append(
            f'<span class="ft-prov" title="{_e(person.get("provenance"))}">{_e(person["provenance_short"])}</span>'
        )
    parts.append("</div>")
    return "".join(parts)


def graph_stage_html(scheme: dict) -> str:
    """Полотно дерева: SVG-лінії + картки з координатами."""
    width, height = scheme.get("width", 0), scheme.get("height", 0)
    out = [
        '<div class="ft-graph-stage" data-ft-graph-stage>',
        f'<div class="ft-graph" data-ft-graph data-width="{_e(width)}" data-height="{_e(height)}"'
        f' style="width: {_e(width)}px; height: {_e(height)}px;">',
        f'<svg class="ft-graph-lines" viewBox="0 0 {_e(width)} {_e(height)}" aria-hidden="true" focusable="false">',
    ]
    for line in scheme.get("lines", []):
        cls = f"ft-graph-line ft-graph-line--{line.get('kind')}"
        if line.get("link_type") in ("ex", "partner", "affair"):
            cls += f" ft-graph-line--{line['link_type']}"
        attrs = f'class="{_e(cls)}"'
        if line.get("from_id"):
            attrs += f' data-from="{_e(line["from_id"])}"'
        if line.get("to_id"):
            attrs += f' data-to="{_e(line["to_id"])}"'
        if line.get("color"):
            attrs += f' style="stroke: {_e(line["color"])}"'
        out.append(
            f'<line {attrs} x1="{_e(line["x1"])}" y1="{_e(line["y1"])}" x2="{_e(line["x2"])}" y2="{_e(line["y2"])}" />'
        )
    out.append("</svg>")
    for card in scheme.get("cards", []):
        copy = f' data-copy-of="{_e(card["copy_of"])}"' if card.get("copy_of") else ""
        out.append(
            f'<div class="ft-graph-node" data-node-id="{_e(card["id"])}"{copy} data-generation="{_e(card["generation"])}"'
            f' style="left: {_e(card["x"])}px; top: {_e(card["y"])}px;">'
        )
        out.append(_card_html(card["person"], card.get("extra_classes") or ""))
        if card.get("hidden_count"):
            # версія v4: за карткою сховано іншу гілку (родину подружжя тощо)
            out.append(f'<span class="ft-hidden-badge" title="{_e(card.get("hidden_title"))}">+{_e(card["hidden_count"])}</span>')
        if card.get("collapsed_count"):
            branch = card.get("collapsed_branch_id") or card["id"]
            out.append(
                f'<button type="button" class="ft-branch-badge ft-branch-badge--graph"'
                f' data-ft-expand-branch="{_e(branch)}" title="{_e(card.get("collapsed_title"))}">'
                f'{_e(card["collapsed_count"])}</button>'
            )
        out.append("</div>")
    out.append("</div></div>")
    return "".join(out)


def graph_html(scheme: dict) -> str:
    tools = (
        '<div class="ft-graph-tools" aria-label="Керування полотном родинного дерева">'
        '<button type="button" class="btn btn-light ft-graph-tool" data-ft-fit title="Підігнати дерево до ширини">За шириною</button>'
        '<button type="button" class="btn btn-light ft-graph-tool" data-ft-zoom-out title="Зменшити масштаб">−</button>'
        '<button type="button" class="btn btn-light ft-graph-tool" data-ft-zoom-reset title="Масштаб 100%">100%</button>'
        '<button type="button" class="btn btn-light ft-graph-tool" data-ft-zoom-in title="Збільшити масштаб">+</button>'
        "</div>"
    )
    return tools + graph_stage_html(scheme)
