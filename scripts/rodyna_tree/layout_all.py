"""Розкладка v4 у режимі «показати всіх»: усі особи дерева на одному полотні без перетинів ліній.

Правила – ``docs/RODYNA_LAYOUT.md``, розділ «Режим «показати всіх»». Коротко:

1. Дерево росте від головної особи родинами (батьки + діти). Спершу – її шлюби й діти, усі прямі предки
   її та її подружжя (предки чоловіка ліворуч, дружини праворуч), далі їхні брати й сестри, далі решта.
2. Родина стає на полотно, лише якщо порядок у рядках лишається без перетинів (``_Part.valid``):
   діти лівішої родини – ліворуч від дітей правішої.
3. Родина, якій місця без перетину немає, іде окремою гілкою нижче; спільна особа показана там копією
   картки (``<id>_1``, ``<id>_2`` …, клас ``ft-ghost``). Кожна родина намальована один раз.

Координати й лінії кожної гілки рахує ``layout_rodyna.draw``.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from .nodes import GraphEdge, Tree

PART_GAP = 110          # між гілками на полотні
SHELF_MIN = 3600        # гілки стають поруч, поки полиця не ширша за це (або за головне дерево)


class _Part:
    """Одна гілка: рядки → «зчепи» (особа з усіма подружжями) → блоки (картки впритул) → картки."""

    def __init__(self) -> None:
        self.units: dict[int, list[list[list[str]]]] = defaultdict(list)
        self.gen: dict[str, int] = {}
        self.fams: dict[int, list[tuple[tuple[str, ...], list[str]]]] = defaultdict(list)   # рядок батьків → родини
        self.far: dict[frozenset, str] = {}
        self.card: dict[str, str] = {}          # особа → її картка тут (перша)
        self.has_parents: set[str] = set()
        self.order: list[str] = []

    def index(self, g: int) -> tuple[dict[str, int], dict[str, int]]:
        """Картка → місце в рядку; картка → номер зчепу."""
        pos, unit, n = {}, {}, 0
        for u, blocks in enumerate(self.units.get(g, ())):
            for b in blocks:
                for c in b:
                    pos[c], unit[c] = n, u
                    n += 1
        return pos, unit

    def drop(self, ps: tuple[str, ...], pos: dict[str, int]) -> float:
        far = self.far.get(frozenset(ps))
        return pos[far] if far else sum(pos[p] for p in ps) / len(ps)

    def spans(self, g: int) -> list[tuple[float, int, int]]:
        """Родини між рядками g і g + 1: (звідки йде лінія, перша дитина, остання дитина)."""
        up, low = self.index(g)[0], self.index(g + 1)[0]
        return sorted((self.drop(ps, up), min(low[k] for k in ks), max(low[k] for k in ks))
                      for ps, ks in self.fams.get(g, ()) if ks)

    def valid(self, g: int) -> bool:
        s = self.spans(g)
        return all(a[2] < b[1] and a[0] < b[0] for a, b in zip(s, s[1:]))

    def save(self, *gens: int):
        return ([(g, [[list(b) for b in u] for u in self.units.get(g, [])],
                  [(ps, list(ks)) for ps, ks in self.fams.get(g, [])]) for g in gens],
                dict(self.far), len(self.order), set(self.has_parents))

    def restore(self, saved) -> list[str]:
        rows, self.far, n, self.has_parents = saved
        for g, units, fams in rows:
            self.units[g], self.fams[g] = units, fams
        gone, self.order = self.order[n:], self.order[:n]
        for c in gone:
            del self.gen[c]
        return gone


class _All:
    def __init__(self, tree: Tree, idx, focus: str) -> None:
        from .layout_rodyna import _birth_year

        self.idx, self.focus = idx, focus
        self.cards = {c.node_id: c for c in tree.graph_cards}
        self.nodes = set(self.cards)
        ordered = sorted(tree.graph_cards, key=lambda c: (c.generation, c.x_order))
        self.rank = {c.node_id: i for i, c in enumerate(ordered)}
        year = {p: _birth_year(idx.g.people[p].years) for p in self.nodes}
        self.age = {p: (year[p] is None, year[p] or 0, self.rank[p]) for p in self.nodes}
        self.copy_of: dict[str, str] = {}
        self.shown: set[str] = set()
        self.done: set[frozenset] = set()
        self.kids: dict[frozenset, list[str]] = defaultdict(list)
        self.up: dict[str, frozenset] = {}
        self.down: dict[str, list[frozenset]] = defaultdict(list)
        for p in sorted(self.nodes, key=self.age.get):
            ps = frozenset(q for q in idx.parents.get(p, []) if q in self.nodes and q != p)
            if ps:
                self.up[p] = ps
                self.kids[ps].append(p)
        for p in self.nodes:
            fams = [f for f in (frozenset((p,)),) if f in self.kids]
            fams += [frozenset((p, s)) for s in idx.spouses.get(p, {}) if s in self.nodes and s != p]
            fams += sorted((f for c in idx.children.get(p, []) if (f := self.up.get(c)) and p in f and f not in fams),
                           key=lambda f: min(self.age[k] for k in self.kids[f]))
            self.down[p] = list(dict.fromkeys(fams))
        self.pending: list[tuple[frozenset, str]] = []
        self.parts: list[_Part] = []

    # ---- картки --------------------------------------------------------------------------------------
    def person(self, card: str) -> str:
        return self.copy_of.get(card, card)

    def new(self, part: _Part, pid: str, g: int) -> str:
        card = pid
        if pid in self.shown:
            n = 1
            while (card := f"{pid}_{n}") in self.copy_of or card in self.nodes:
                n += 1
            self.copy_of[card] = pid
        else:
            self.shown.add(pid)
        part.gen[card] = g
        part.order.append(card)
        return card

    def undo(self, part: _Part, saved) -> None:
        for card in part.restore(saved):
            if part.card.get(self.person(card)) == card:
                del part.card[self.person(card)]
            if card in self.copy_of:
                del self.copy_of[card]
            else:
                self.shown.discard(card)

    def commit(self, part: _Part, start: int) -> None:
        for card in part.order[start:]:
            part.card.setdefault(self.person(card), card)

    def left_of(self, a: str, b: str) -> bool:
        w = {"male": 0, "unknown": 1, "female": 2}
        sa, sb = w.get(self.idx.sex(a), 1), w.get(self.idx.sex(b), 1)
        return sa < sb if sa != sb else self.rank[a] <= self.rank[b]

    # ---- родина вниз: до особи – подружжя й діти -----------------------------------------------------
    def add_down(self, part: _Part, fam: frozenset, pc: str) -> bool:
        g, p = part.gen[pc], self.person(pc)
        s = next((q for q in fam if q != p), None)
        kids = self.kids.get(fam, [])
        linkable = [k for k in kids if k in part.card and part.gen[part.card[k]] == g + 1
                    and part.card[k] not in part.has_parents]
        sides = [None] if s is None else (["right", "left"] if self.left_of(p, s) else ["left", "right"])
        for side in sides:
            for link in ([True, False] if linkable else [False]):
                saved, start = part.save(g, g + 1), len(part.order)
                ps = (pc,) if side is None else (pc, self._beside(part, pc, s, side))
                part.fams[g].append((ps, []))
                ok = True
                have = [part.card[k] for k in linkable] if link else []
                part.fams[g][-1][1].extend(have)
                part.has_parents.update(have)
                rest = [k for k in kids if not (link and k in linkable)]
                if rest and not have:
                    ok = self._first_kids(part, g, ps, rest)
                elif rest:
                    ok = part.valid(g) and all(self._one_kid(part, g, ps, k) for k in rest)
                if ok and part.valid(g):
                    self.commit(part, start)
                    self.done.add(fam)
                    return True
                self.undo(part, saved)
        return False

    def _beside(self, part: _Part, pc: str, s: str, side: str) -> str:
        """Подружжя s біля картки pc: впритул, якщо з того боку вільно, інакше – на краю зчепу."""
        g = part.gen[pc]
        unit = next(u for u in part.units[g] if any(pc in b for b in u))
        block = next(b for b in unit if pc in b)
        card = self.new(part, s, g)
        if side == "right":
            if block[-1] == pc:
                block.append(card)
                return card
            unit.append([card])
        else:
            if block[0] == pc:
                block.insert(0, card)
                return card
            unit.insert(0, [card])
        part.far[frozenset((pc, card))] = card
        return card

    def _first_kids(self, part: _Part, g: int, ps: tuple, kids: list[str]) -> bool:
        """Діти нової родини – разом, одразу за дітьми лівішої родини."""
        up = part.index(g)[0]
        unit = part.index(g + 1)[1]
        mine = part.drop(ps, up)
        left = right = None
        for qs, ks in part.fams[g]:
            if not ks or qs == ps:
                continue
            d = part.drop(qs, up)
            if d <= mine:
                left = max([left or 0] + [unit[k] + 1 for k in ks])
            else:
                right = min([len(part.units[g + 1]) if right is None else right] + [unit[k] for k in ks])
        at = left if left is not None else right if right is not None else len(part.units[g + 1])
        if right is not None and at > right:
            return False
        cards = [self.new(part, k, g + 1) for k in kids]
        part.units[g + 1][at:at] = [[[c]] for c in cards]
        next(f for f in part.fams[g] if f[0] == ps)[1].extend(cards)
        part.has_parents.update(cards)
        return True

    def _one_kid(self, part: _Part, g: int, ps: tuple, k: str) -> bool:
        """Ще одна дитина родини, де хтось уже стоїть: за роком народження, інакше – на зовнішній край."""
        ks = next(f for f in part.fams[g] if f[0] == ps)[1]
        pos, unit = part.index(g + 1)
        row = sorted(ks, key=pos.get)
        later = next((c for c in row if self.age[self.person(c)] > self.age[k]), None)
        first, last = unit[row[0]], unit[row[-1]] + 1
        tries = dict.fromkeys([unit[later] if later else last, first, last])
        for at in tries:
            saved = part.save(g, g + 1)
            card = self.new(part, k, g + 1)
            part.units[g + 1].insert(at, [[card]])
            next(f for f in part.fams[g] if f[0] == ps)[1].append(card)
            part.has_parents.add(card)
            if part.valid(g):
                part.card.setdefault(k, card)
                return True
            self.undo(part, saved)
        return False

    # ---- родина вгору: до особи – її батьки ----------------------------------------------------------
    def add_up(self, part: _Part, dc: str) -> tuple | None:
        """Батьки картки dc рядком вище (без інших дітей) → картки батьків або None, якщо місця немає."""
        g = part.gen[dc] - 1
        fam = self.up[self.person(dc)]
        me = part.index(g + 1)[0][dc]
        up, unit = part.index(g)
        low = part.index(g + 1)[0]
        lo, hi = 0, len(part.units[g])
        for ps, ks in part.fams[g]:
            if not ks:
                continue
            at = [low[k] for k in ks]
            if max(at) < me:
                lo = max([lo] + [unit[p] + 1 for p in ps])
            elif min(at) > me:
                hi = min([hi] + [unit[p] for p in ps])
            else:
                return None
        if lo > hi:
            return None
        starts = []                                    # місце картки, перед якою стане пара
        n = 0
        for u in part.units[g]:
            starts.append(n)
            n += sum(len(b) for b in u)
        starts.append(n)
        above = part.spans(g - 1)
        inside = lambda i: any(a < starts[i] <= b for _, a, b in above)      # noqa: E731  під чужою шиною
        # від сусіда, який є (ліворуч або праворуч); не розривати чужих братів і сестер
        order = sorted(range(lo, hi + 1), key=lambda i: (inside(i), i - lo if lo else hi - i))
        ps = sorted(fam, key=lambda p: self.rank[p])
        if len(ps) == 2 and not self.left_of(ps[0], ps[1]):
            ps.reverse()
        for at in order:
            saved, start = part.save(g, g + 1), len(part.order)
            cards = tuple(self.new(part, p, g) for p in ps)
            part.units[g].insert(at, [list(cards)])
            part.fams[g].append((cards, [dc]))
            part.has_parents.add(dc)
            if part.valid(g):
                self.commit(part, start)
                self.done.add(fam)
                return cards
            self.undo(part, saved)
        return None

    def add_siblings(self, part: _Part, dc: str, ps: tuple) -> None:
        d, g = self.person(dc), part.gen[dc] - 1
        fam = self.up[d]
        for k in sorted((k for k in self.kids[fam] if k != d), key=self.age.get):
            if not self._one_kid(part, g, ps, k):
                self.done.discard(fam)                 # не вмістилися всі – родина ще раз окремою гілкою
        if fam not in self.done:
            self.pending.append((fam, self.person(ps[0])))

    # ---- гілка ---------------------------------------------------------------------------------------
    def grow(self, pid: str) -> None:
        part = _Part()
        self.parts.append(part)
        start = self.new(part, pid, 0)
        part.units[0].append([[start]])
        part.card[pid] = start

        def downs(card):
            for fam in self.down[self.person(card)]:
                if fam not in self.done and not self.add_down(part, fam, card):
                    self.pending.append((fam, self.person(card)))

        downs(start)
        # прямі предки особи та її подружжя: спершу найближчі
        line = [c for c in part.order if part.gen[c] == 0]
        families = []
        while line:
            above = []
            for c in line:
                fam = self.up.get(self.person(c))
                if not fam or fam in self.done or c in part.has_parents or (c in self.copy_of and c != start):
                    continue
                ps = self.add_up(part, c)
                if ps is None:
                    self.pending.append((fam, self.person(c)))
                    continue
                families.append((c, ps))
                above.extend(ps)
            line = above
        for c, ps in families:
            self.add_siblings(part, c, ps)
        i = 0
        while i < len(part.order):
            c = part.order[i]
            i += 1
            if c in self.copy_of and c != start:
                continue                                # копія – лише посилання: її родина – біля справжньої картки
            downs(c)
            fam = self.up.get(self.person(c))
            if not fam or fam in self.done or c in part.has_parents or any(part.card.get(p) == p for p in fam):
                continue
            ps = self.add_up(part, c)
            if ps is None:
                self.pending.append((fam, self.person(c)))
            else:
                self.add_siblings(part, c, ps)

    def build(self) -> None:
        self.grow(self.focus)
        rest = sorted(self.nodes, key=self.rank.get)
        while True:
            while self.pending:
                fam, pid = self.pending.pop(0)
                if fam not in self.done:
                    self.grow(pid)
                    self.done.add(fam)                  # запобіжник: ту саму родину не починати безкінечно
            pid = next((p for p in rest if p not in self.shown), None)
            if pid is None:
                left = [p for f in self.kids if f not in self.done for p in f][:1]
                if not left:
                    return
                pid = left[0]
            self.grow(pid)


class _Order:
    """Те, що потрібно layout_rodyna.draw від порядку карток."""

    def __init__(self, a: _All, part: _Part, main: bool) -> None:
        self.far, self.extra, self.ghost_of = part.far, set(), a.copy_of
        self.ancestors: set[str] = set()
        self.paternal: set[str] = set()
        if main:
            up: dict[str, tuple] = {}
            for fams in part.fams.values():
                for ps, ks in fams:
                    up.update({k: ps for k in ks})
            # предки головної особи та її подружжя: «одна дитина – над нею внутрішній із батьків»
            for c in [c for c in part.order if part.gen[c] == 0 and
                      (c == a.focus or frozenset((c, a.focus)) in a.down[a.focus])]:
                stack = list(up.get(c, ()))
                while stack:
                    q = stack.pop()
                    if q not in self.ancestors:
                        self.ancestors.add(q)
                        stack.extend(up.get(q, ()))
            ps = up.get(a.focus, ())
            stack = list(ps[:1])
            while stack:
                q = stack.pop()
                if q not in self.paternal:
                    self.paternal.add(q)
                    stack.extend(up.get(q, ()))


def layout(tree: Tree, idx, focus: str, notes: dict) -> dict:
    """Полотно з усіма картками tree: головне дерево вгорі, під ним – окремі гілки."""
    from .render import GRAPH_PAD_X, GRAPH_PAD_Y
    from .layout_rodyna import copy_card, draw

    a = _All(tree, idx, focus)
    a.build()
    out = {"title": tree.title, "rows": [], "layout": "graph", "cards": [], "edges": [], "lines": [],
           "width": 0, "height": 0, "layout_version": "v4", "crossings": 0, "hidden": [], "parts": len(a.parts)}
    x = y = shelf_h = 0
    limit = 0
    for n, part in enumerate(a.parts):
        cards = []
        for c in part.order:
            card = copy_card(a.cards[a.copy_of[c]], c, "ще раз") if c in a.copy_of else a.cards[c]
            cards.append(replace(card, generation=part.gen[c]))
        edges = []
        for fams in part.fams.values():
            for ps, ks in fams:
                edges += [GraphEdge(from_id=p, to_id=k, edge_type="parent_child") for p in ps for k in ks]
                if len(ps) == 2:
                    kind = idx.spouses.get(a.person(ps[0]), {}).get(a.person(ps[1]))
                    if kind is not None:
                        edges.append(GraphEdge(from_id=ps[0], to_id=ps[1], edge_type="spouse", link_type=kind))
        rows = {g: [b for u in units for b in u] for g, units in part.units.items() if units}
        g = draw(Tree(title=tree.title, layout_mode=tree.layout_mode, graph_cards=cards, graph_edges=edges),
                 _Order(a, part, n == 0), rows, notes)
        w, h = g["width"] - 2 * GRAPH_PAD_X, g["height"] - 2 * GRAPH_PAD_Y
        if n == 0:
            limit = max(w, SHELF_MIN)
        elif n == 1 or x + w > limit:                   # нова полиця; головне дерево – завжди саме
            x, y, shelf_h = 0, y + shelf_h + PART_GAP, 0
        for c in g["cards"]:
            c["x"], c["y"] = c["x"] + x, c["y"] + y
        for ln in g["lines"]:
            ln["x1"], ln["x2"], ln["y1"], ln["y2"] = ln["x1"] + x, ln["x2"] + x, ln["y1"] + y, ln["y2"] + y
        for key in ("cards", "lines", "edges"):
            out[key] += g[key]
        out["crossings"] += g["crossings"]
        out["width"] = max(out["width"], round(x + g["width"]))
        out["height"] = max(out["height"], round(y + g["height"]))
        x += w + PART_GAP
        shelf_h = max(shelf_h, h)
    return out
