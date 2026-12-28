"""Карта місць народження під деревом: одна точка – одна людина (static/birth_map.js, друк – static/poster.js).

Усе потрібне вкладено в сторінку, тому карта працює без інтернету й нікуди не надсилає назв місць.
Файл копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import re
import zlib
from html import escape
from pathlib import Path

from . import places

WIDE, TALL = 2.6, 1.5          # запас довкола точок, щоб карти вистачило і широкому вікну, і вузькому


def _file(*names: str) -> Path:
    here = Path(__file__).parent
    return next(p for p in (here.joinpath(*names), here / names[-1]) if p.exists())


def _y(lat: float) -> float:
    return math.degrees(math.asinh(math.tan(math.radians(lat))))


def _lat(y: float) -> float:
    return math.degrees(math.atan(math.sinh(math.radians(y))))


def frame(points: list[tuple]) -> tuple:
    """(захід, південь, схід, північ) – шматок карти, який кладемо в сторінку."""
    xs, ys = [p[1] for p in points], [_y(p[0]) for p in points]
    w, h = max(max(xs) - min(xs), 4) * 1.5, max(max(ys) - min(ys), 4) * 1.9
    x, y = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    w, h = max(w, h * WIDE), max(h, w / WIDE * TALL)
    south, north = max(y - h / 2, _y(-58)), min(y + h / 2, _y(80))
    return max(x - w / 2, -180), _lat(south), min(x + w / 2, 180), _lat(north)


def _points(ints: list[int]) -> list[tuple]:
    x = y = 0
    out = []
    for i in range(0, len(ints), 2):
        x += ints[i]
        y += ints[i + 1]
        out.append((x, y))
    return out


def _pack(points: list[tuple]) -> list[int]:
    out, a, b = [], 0, 0
    for x, y in points:
        out += [x - a, y - b]
        a, b = x, y
    return out


def _clip(points: list[tuple], box: tuple) -> list[tuple]:
    """Багатокутник усередині прямокутника (Сазерленд – Годжмен)."""
    for axis, limit, sign in ((0, box[0], 1), (0, box[2], -1), (1, box[1], 1), (1, box[3], -1)):
        out = []
        for a, b in zip(points[-1:] + points[:-1], points):
            ia, ib = (a[axis] - limit) * sign >= 0, (b[axis] - limit) * sign >= 0
            if ia != ib:
                t = (limit - a[axis]) / (b[axis] - a[axis])
                cut = [round(a[0] + t * (b[0] - a[0])), round(a[1] + t * (b[1] - a[1]))]
                cut[axis] = limit
                out.append(tuple(cut))
            if ib:
                out.append(b)
        points = out
        if not points:
            break
    return points


def base(box: tuple) -> dict:
    data = json.loads(gzip.decompress(_file("data", "map_base.json.gz").read_bytes()))
    b = tuple(round(v * 1000) for v in box)

    def meets(p):
        return min(x for x, _ in p) <= b[2] and max(x for x, _ in p) >= b[0] and min(y for _, y in p) <= b[3] and max(y for _, y in p) >= b[1]
    big = (b[2] - b[0]) / 1500                              # острівці, менші за крапку на всій карті, лише збільшують файл
    out = {}
    for kind in ("land", "home", "lakes"):
        rings = [_points(r) for r in data[kind]]
        rings = [_clip(r, b) for r in rings if meets(r) and (kind == "home" or max(x for x, _ in r) - min(x for x, _ in r) > big)]
        out[kind] = [_pack(r) for r in rings if len(r) > 2]
    for kind in ("borders", "inner"):
        out[kind] = [r for r in data[kind] if meets(_points(r))]
    out["rivers"] = [r for r in data["rivers"] if meets(_points(r[1:]))]
    return out


def towns(box: tuple, points: list[tuple]) -> list[list]:
    """Підписи: міста всього шматка карти й усі села неподалік від місць народження."""
    grid = {(round(a * 4), round(b * 4)) for a, b, *_ in points}
    near = {(i + di, j + dj) for i, j in grid for di in (-1, 0, 1) for dj in (-1, 0, 1)}
    out = []
    for _, lat, lon, _, pop, name in places.gazetteer():
        if name and "район" not in name and box[1] < lat < box[3] and box[0] < lon < box[2] and (pop >= 9000 or (round(lat * 4), round(lon * 4)) in near):
            out.append([name, round(lat, 3), round(lon, 3), pop])
    return sorted(out, key=lambda t: -t[3])


def _born(p: dict) -> tuple:
    ev = p.get("birth") or {}
    m = re.search(r"\d{4}", f'{ev.get("gdate") or ""} {ev.get("date") or ""}')
    return (int(m[0]) if m else 9999, p.get("name") or "")


def build(people: list[dict]) -> dict | None:
    """Дані для сторінки або None, якщо жодного місця на карті немає."""
    texts = [((p.get("birth") or {}).get("place") or "").strip() for p in people]
    where = places.locate([t for t in texts if t])
    spots: dict[tuple, dict] = {}
    lost: dict[str, int] = {}
    none = 0
    for p, text in sorted(zip(people, texts), key=lambda x: _born(x[0])):          # найстарші – посередині
        if not text:
            none += 1
            continue
        at = where[text]
        if not at:
            lost[text] = lost.get(text, 0) + 1
            continue
        spot = spots.setdefault(at[:2], {"names": {}, "people": []})
        name = places.settlement(text) or text
        spot["names"][name] = spot["names"].get(name, 0) + 1
        sex = {"male": "m", "female": "f"}.get(p.get("sex"), "")
        spot["people"].append([p["id"], p.get("name") or "невідомо", sex, p.get("card_dates") or p.get("years") or "", text, int(at[2])])
    if not spots:
        return None
    points = list(spots)
    box = frame(points)
    return {"box": [round(v, 3) for v in box], "base": base(box), "towns": towns(box, points), "none": none,
            "lost": sorted(lost.items(), key=lambda x: (-x[1], x[0])),
            "spots": [[*at, max(s["names"], key=s["names"].get), s["people"]] for at, s in spots.items()]}


def map_html(people: list[dict], *, name: str) -> str:
    """Готовий розділ сторінки; порожній рядок, якщо показувати нічого."""
    data = build(people)
    if not data:
        return ""
    packed = base64.b64encode(zlib.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9)).decode("ascii")
    everyone = [p for s in data["spots"] for p in s[3]]
    count = {k: sum(p[2] == k for p in everyone) for k in ("m", "f", "")}
    legend = "".join(f'<span><i class="bm-key bm-key--{k or "u"}"></i>{label}: {count[k]}</span>'
                     for k, label in (("m", "Чоловіки"), ("f", "Жінки"), ("", "Стать невідома")) if count[k])
    if any(p[5] for p in everyone):
        legend += '<span><i class="bm-key bm-key--about"></i>Місце приблизне</span>'
    notes = []
    if data["none"]:
        notes.append(f'Без місця народження в дереві: {data["none"]}.')
    if data["lost"]:
        notes.append("Не знайдено на карті: " + "; ".join(f"{escape(t)} ({n})" for t, n in data["lost"]) + ".")
    chips = "".join(
        f'<button type="button" class="bm-chip" data-bm-spot="{i}">{escape(s[2])} <b>{len(s[3])}</b></button>'
        for i, s in sorted(enumerate(data["spots"]), key=lambda x: -len(x[1][3])))
    return (
        f'<section class="bm" id="birth-map" data-name="{escape(name, quote=True)}"><h2>Місця народження</h2>'
        f'<div class="bm-chips"><button type="button" class="bm-chip bm-chip--all" data-bm-all>Усі місця</button>{chips}</div>'
        '<div class="bm-box"><canvas class="bm-canvas" tabindex="0" role="img" aria-label="Карта місць народження: одна точка – одна людина"></canvas>'
        '<div class="bm-tools"><button type="button" class="btn" data-bm-zoom="1.5" aria-label="Збільшити">+</button>'
        '<button type="button" class="btn" data-bm-zoom="0.6667" aria-label="Зменшити">−</button>'
        '<button type="button" class="btn bm-print" data-poster="map">PDF для друку</button></div>'
        '<div class="bm-tip" hidden></div></div>'
        f'<p class="bm-legend small">{legend}<span class="muted">Одна точка – одна людина</span></p>'
        f'<p class="muted small">{" ".join(notes)} Карта: Natural Earth, GeoNames.</p>'
        f'<script type="application/octet-stream" data-bm-data>{packed}</script></section>'
    )
