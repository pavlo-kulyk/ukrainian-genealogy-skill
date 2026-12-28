"""Дерево з осіб і зв'язків: спорідненість, покоління, сторінка HTML.

Частина rodyna (c) Pavlo Kulyk, ліцензія MIT, як у всього скіла.
"""
from __future__ import annotations
import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from .nodes import Card, GraphEdge, Person, Tree
SPOUSE_TYPES = ("current", "ex", "partner", "affair")


@dataclass
class GraphPerson:
    id: str
    name: str = ""
    sex: str = "unknown"            # male | female | unknown
    years: str = ""
    note: str = ""
    sources: list[str] = field(default_factory=list)
    url: str = ""
    placeholder: bool = False
    uncertain: bool = False          # зв'язок з батьками – припущення
    parents: list[str] = field(default_factory=list)
    spouses: list[tuple[str, str]] = field(default_factory=list)  # (id, type)
    extra: dict = field(default_factory=dict)


@dataclass
class GraphInput:
    people: dict[str, GraphPerson]
    focus: str
    title: str = ""
    sources: dict[str, str] = field(default_factory=dict)
    unplaced: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)   # прибрані зв'язки, що замикали коло (integrity.clean)

    @classmethod
    def from_dict(cls, data: dict) -> "GraphInput":
        from .integrity import clean
        people: dict[str, GraphPerson] = {}
        raw_people, problems = clean(list(data.get("people", [])))
        for raw in raw_people:
            pid = str(raw["id"])
            spouses = []
            for s in raw.get("spouses", []):
                if isinstance(s, dict):
                    spouses.append((str(s["id"]), s.get("type") or "current"))
                else:
                    spouses.append((str(s), "current"))
            extra = {k: v for k, v in raw.items() if k not in {
                "id", "name", "sex", "years", "note", "sources", "url", "placeholder",
                "uncertain", "parents", "spouses",
            }}
            people[pid] = GraphPerson(
                id=pid,
                name=raw.get("name") or "",
                sex=_norm_sex(raw.get("sex")),
                years=str(raw.get("years") or ""),
                note=raw.get("note") or "",
                sources=list(raw.get("sources") or []),
                url=raw.get("url") or "",
                placeholder=bool(raw.get("placeholder")) or not (raw.get("name") or "").strip(),
                uncertain=bool(raw.get("uncertain")),
                parents=[str(p) for p in raw.get("parents", [])],
                spouses=spouses,
                extra=extra,
            )
        focus = str(data.get("focus") or next(iter(people), ""))
        result = cls(
            people=people,
            focus=focus,
            title=data.get("title") or "",
            sources=dict(data.get("sources") or {}),
            unplaced=list(data.get("unplaced") or []),
            problems=problems,
        )
        result.validate()
        return result

    def validate(self) -> None:
        if self.focus not in self.people:
            raise ValueError(f"головна особа «{self.focus}» відсутня серед people")
        for p in self.people.values():
            for pid in p.parents:
                if pid not in self.people:
                    raise ValueError(f"{p.id}: невідомий батько/мати «{pid}»")
            if len(p.parents) > 2:
                raise ValueError(f"{p.id}: більше двох батьків: {p.parents}")
            for sid, kind in p.spouses:
                if sid not in self.people:
                    raise ValueError(f"{p.id}: невідомий партнер «{sid}»")
                if kind not in SPOUSE_TYPES:
                    raise ValueError(f"{p.id}: тип шлюбу «{kind}» (можна: {', '.join(SPOUSE_TYPES)})")

    def to_dict(self) -> dict:
        people = []
        for p in self.people.values():
            item = {"id": p.id, "name": p.name, "sex": p.sex}
            for key in ("years", "note", "url"):
                if getattr(p, key):
                    item[key] = getattr(p, key)
            if p.sources:
                item["sources"] = p.sources
            if p.placeholder:
                item["placeholder"] = True
            if p.uncertain:
                item["uncertain"] = True
            if p.parents:
                item["parents"] = p.parents
            if p.spouses:
                item["spouses"] = [{"id": s, "type": t} for s, t in p.spouses]
            item.update(p.extra)
            people.append(item)
        out = {"title": self.title, "focus": self.focus, "sources": self.sources, "people": people}
        if self.unplaced:
            out["unplaced"] = self.unplaced
        return out


def _norm_sex(value) -> str:
    v = str(value or "").strip().lower()
    if v in {"m", "male", "ч", "чол", "♂"}:
        return "male"
    if v in {"f", "female", "ж", "жін", "♀"}:
        return "female"
    return "unknown"


class _Index:
    def __init__(self, g: GraphInput) -> None:
        self.g = g
        self.parents: dict[str, list[str]] = {pid: list(p.parents) for pid, p in g.people.items()}
        self.children: dict[str, list[str]] = defaultdict(list)
        self.spouses: dict[str, dict[str, str]] = defaultdict(dict)
        for pid, p in g.people.items():
            for parent in p.parents:
                self.children[parent].append(pid)
            for sid, kind in p.spouses:
                self.spouses[pid][sid] = kind
                self.spouses[sid].setdefault(pid, kind)

    def sex(self, pid: str) -> str:
        return self.g.people[pid].sex

    def neighbours(self, pid: str):
        for parent in self.parents.get(pid, []):
            yield parent, "U"
        for child in self.children.get(pid, []):
            yield child, "D"
        for spouse in self.spouses.get(pid, {}):
            yield spouse, "S"


def _paths_from(idx: _Index, start: str) -> dict[str, tuple[str, list[str]]]:
    """Найкоротший шлях до кожної особи: (рядок кроків U/D/S, вузли).

    Кровні кроки дешевші за шлюбні, тож «дочка сестри» перемагає «падчерку»."""
    best: dict[str, tuple[int, str, list[str]]] = {start: (0, "", [start])}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        cost, steps, nodes = best[node]
        for nxt, step in idx.neighbours(node):
            # не повертатися одразу назад тим самим ребром
            new_steps = steps + step
            new_cost = cost + (3 if step == "S" else 2)
            if nxt not in best or new_cost < best[nxt][0]:
                best[nxt] = (new_cost, new_steps, nodes + [nxt])
                queue.append(nxt)
    return {k: (v[1], v[2]) for k, v in best.items()}
_WORDS = {
    "U": ("батько", "мати", "батько/мати"),
    "D": ("син", "дочка", "дитина"),
    "S": ("чоловік", "дружина", "чоловік/дружина"),
}
_NOUN_GEN = {
    "батько": "батька", "мати": "матері", "син": "сина", "дочка": "дочки", "дитина": "дитини",
    "чоловік": "чоловіка", "дружина": "дружини", "брат": "брата", "сестра": "сестри",
    "дід": "діда", "баба": "баби", "онук": "онука", "онука": "онуки",
    "дядько": "дядька", "тітка": "тітки", "племінник": "племінника", "племінниця": "племінниці",
    "зять": "зятя", "невістка": "невістки", "тесть": "тестя", "теща": "тещі",
    "свекор": "свекра", "свекруха": "свекрухи", "партнер": "партнера", "партнерка": "партнерки",
    "сват": "свата", "сваха": "свахи", "шурин": "шурина", "своячка": "своячки",
    "дівер": "дівера", "зовиця": "зовиці", "вітчим": "вітчима", "мачуха": "мачухи",
    "пасинок": "пасинка", "падчерка": "падчерки", "родич": "родича",
}


def _genitive(phrase: str) -> str:
    """Родовий відмінок назви спорідненості: «внучата двоюрідна племінниця» →
    «внучатої двоюрідної племінниці». Дужки й скісні риски – пословно."""
    def word(w: str) -> str:
        if "/" in w:
            return "/".join(word(x) for x in w.split("/"))
        core = w.lstrip("(")
        lead = w[: len(w) - len(core)]
        stem = core
        pra = ""
        while stem.startswith("пра") and len(stem) > 3:
            pra += "пра"
            stem = stem[3:]
        if stem in _NOUN_GEN:
            return lead + pra + _NOUN_GEN[stem]
        if stem.endswith("ій"):
            return lead + stem[:-2] + "ього"
        if stem.endswith("ий"):
            return lead + stem[:-2] + "ого"
        if stem.endswith("ня"):
            return lead + stem[:-1] + "ьої"
        if stem.endswith("а") and len(stem) > 3:
            return lead + stem[:-1] + "ої"
        return w
    if "(" in phrase:
        phrase = phrase.split(" (", 1)[0]
    return " ".join(word(w) for w in phrase.split())


def _g(sex: str, male: str, female: str, unknown: str | None = None) -> str:
    if sex == "male":
        return male
    if sex == "female":
        return female
    return unknown or f"{male}/{female}"


def _prefix_cousin(n: int) -> str:
    return {1: "", 2: "двоюрідн", 3: "троюрідн", 4: "четвероюрідн"}.get(n, f"{n}-юрідн")


def _cousin_word(n: int, sex: str, male: str, female: str) -> str:
    """«двоюрідний брат», «троюрідна сестра»…"""
    if n <= 1:
        return _g(sex, male, female)
    stem = _prefix_cousin(n)
    return _g(sex, f"{stem}ий {male}", f"{stem}а {female}", f"{stem}ий {male}/{stem}а {female}")


def _blood_term(up: int, down: int, sex: str) -> str | None:
    """Назва кровної спорідненості: up кроків угору до спільного предка, down – униз."""
    if up == 0 and down == 0:
        return "головна особа"
    if down == 0:
        if up == 1:
            return _g(sex, "батько", "мати")
        if up == 2:
            return _g(sex, "дід", "баба")
        return _g(sex, "пра" * (up - 2) + "дід", "пра" * (up - 2) + "баба")
    if up == 0:
        if down == 1:
            return _g(sex, "син", "дочка")
        if down == 2:
            return _g(sex, "онук", "онука")
        return _g(sex, "пра" * (down - 2) + "онук", "пра" * (down - 2) + "онука")
    degree = min(up, down)          # 1 – брат/сестра, 2 – двоюрідні, 3 – троюрідні
    diff = down - up
    if diff == 0:
        return _cousin_word(degree, sex, "брат", "сестра")
    if diff > 0:                    # молодше покоління: племінники
        base = _cousin_word(degree, sex, "племінник", "племінниця")
        if diff == 1:
            return base
        grand = "пра" * (diff - 2) + _g(sex, "внучатий", "внучата", "внучатий")
        return f"{grand} {base}"
    # старше покоління: дядьки / тітки; брат діда – «двоюрідний дід»
    if diff == -1:
        return _cousin_word(degree, sex, "дядько", "тітка")
    word = _cousin_word(degree + 1, sex, "дід", "баба")
    if diff < -2:
        stem, _, noun = word.rpartition(" ")
        word = f"{stem} {'пра' * (-diff - 2)}{noun}".strip()
    return word


def _spouse_word(kind: str, sex: str) -> str:
    if kind == "ex":
        return _g(sex, "колишній чоловік", "колишня дружина", "колишній партнер")
    if kind == "partner":
        return _g(sex, "цивільний чоловік", "цивільна дружина", "цивільний партнер")
    if kind == "affair":
        return "позашлюбний зв'язок"
    return _g(sex, "чоловік", "дружина")


def relation_label(idx: _Index, focus: str, target: str, steps: str, nodes: list[str]) -> str:
    """Назва спорідненості target щодо focus за шляхом steps (U/D/S)."""
    sex = idx.sex(target)
    focus_sex = idx.sex(focus)
    if not steps:
        return "головна особа"

    # Розкладаємо шлях на сегменти, розділені шлюбами.
    segments: list[tuple[str, list[str]]] = []
    cur, cur_nodes = "", [nodes[0]]
    for step, node in zip(steps, nodes[1:]):
        if step == "S":
            if cur:
                segments.append((cur, cur_nodes))
            segments.append(("S", [cur_nodes[-1], node]))
            cur, cur_nodes = "", [node]
        else:
            cur += step
            cur_nodes.append(node)
    if cur:
        segments.append((cur, cur_nodes))

    def blood(seg: str) -> tuple[int, int] | None:
        m = re.fullmatch(r"(U*)(D*)", seg)
        return (len(m.group(1)), len(m.group(2))) if m else None

    # Один кровний сегмент.
    if len(segments) == 1 and segments[0][0] != "S":
        ud = blood(segments[0][0])
        if ud:
            term = _blood_term(ud[0], ud[1], sex)
            if ud == (1, 1):
                shared = set(idx.parents.get(focus, [])) & set(idx.parents.get(target, []))
                if len(shared) == 1 and len(idx.parents.get(focus, [])) == 2 and len(idx.parents.get(target, [])) == 2:
                    term = _g(sex, "зведений брат", "зведена сестра")
            return term

    # Подружжя головної особи.
    if steps == "S":
        return _spouse_word(idx.spouses[focus][target], sex)

    kinds = [seg for seg, _ in segments]
    # Свояки через подружжя головної особи: тесть/теща, свекор/свекруха, шурин…
    if kinds[0] == "S" and len(segments) == 2 and idx.spouses[focus][segments[0][1][1]] not in ("current", "ex"):
        ud = blood(kinds[1])
        via = segments[0][1][1]
        if ud:
            base = _blood_term(ud[0], ud[1], sex)
            return f"{base} {_genitive(_spouse_word(idx.spouses[focus][via], idx.sex(via)))}"
    if kinds[0] == "S" and len(segments) == 2:
        ud = blood(kinds[1])
        via = segments[0][1][1]
        if ud == (1, 0):
            if focus_sex == "male":
                return _g(sex, "тесть", "теща")
            if focus_sex == "female":
                return _g(sex, "свекор", "свекруха")
        if ud == (0, 1):
            return _g(sex, "пасинок", "падчерка")
        if ud == (1, 1):
            if focus_sex == "male":
                return _g(sex, "шурин", "своячка")
            if focus_sex == "female":
                return _g(sex, "дівер", "зовиця")
        if ud:
            base = _blood_term(ud[0], ud[1], sex)
            return f"{base} {_genitive(_spouse_word(idx.spouses[focus][via], idx.sex(via)))}"
    # Подружжя кровного родича: зять, невістка, вітчим…
    if len(segments) == 2 and kinds[1] == "S":
        ud = blood(kinds[0])
        via = segments[0][1][-1]
        kind = idx.spouses[via][target]
        if ud == (0, 1) and kind == "partner":
            return f"{_spouse_word(kind, sex)} {_genitive(_blood_term(0, 1, idx.sex(via)))}"
        if ud == (0, 1):
            return _g(sex, "зять", "невістка") + (" (колишній)" if kind == "ex" and sex == "male" else " (колишня)" if kind == "ex" else "")
        if ud == (1, 0):
            return _g(sex, "вітчим", "мачуха")
        if ud == (1, 1):
            return _g(sex, "зять (чоловік сестри)", "невістка (дружина брата)") if kind != "ex" else _spouse_word(kind, sex) + " " + _genitive(_blood_term(1, 1, idx.sex(via)))
        if ud:
            base = _blood_term(ud[0], ud[1], idx.sex(via))
            return f"{_spouse_word(kind, sex)} {_genitive(base)}"
    # Батьки зятя/невістки – свати.
    if len(segments) == 3 and kinds[1] == "S" and blood(kinds[0]) == (0, 1) and blood(kinds[2]) == (1, 0):
        return _g(sex, "сват", "сваха")

    # Загальний випадок: «X Y-а Z-а…» від цілі до головної особи.
    words: list[str] = []
    for seg, seg_nodes in segments:
        if seg == "S":
            a, b = seg_nodes
            words.append(_spouse_word(idx.spouses[a][b], idx.sex(b)))
            continue
        ud = blood(seg)
        last = seg_nodes[-1]
        if ud:
            words.append(_blood_term(ud[0], ud[1], idx.sex(last)) or "родич")
        else:  # D…U – напр. інший батько спільної дитини
            for step, node in zip(seg, seg_nodes[1:]):
                w = _WORDS[step]
                words.append(_g(idx.sex(node), w[0], w[1], w[2]))
    words.reverse()
    return " ".join([words[0]] + [_genitive(w) for w in words[1:]])


@dataclass
class GraphResult:
    input: GraphInput
    tree: Tree
    graph: dict
    people: list[dict]
    unreachable: list[str]


def _generations(idx: _Index, focus: str, nodes: set[str]) -> dict[str, int]:
    gen = {focus: 0}
    queue = deque([focus])
    while queue:
        node = queue.popleft()
        for nxt, step in idx.neighbours(node):
            if nxt not in nodes or nxt in gen:
                continue
            gen[nxt] = gen[node] + {"U": -1, "D": 1, "S": 0}[step]
            queue.append(nxt)
    # Узгодження: подружжя – на одному рядку, діти – нижче за обох батьків.
    for _ in range(len(nodes)):
        changed = False
        for node in sorted(nodes):          # не обходити set напряму: порядок залежить від PYTHONHASHSEED
            for parent in idx.parents.get(node, []):
                if parent in gen and node in gen and gen[node] <= gen[parent]:
                    gen[node] = gen[parent] + 1
                    changed = True
            for spouse in idx.spouses.get(node, {}):
                if spouse in gen and node in gen and gen[spouse] != gen[node]:
                    hi = max(gen[spouse], gen[node])
                    # підтягуємо того, хто вище (менше значення), якщо в нього немає батьків у дереві
                    low = spouse if gen[spouse] < hi else node
                    if not any(p in gen for p in idx.parents.get(low, [])):
                        gen[low] = hi
                        changed = True
        if not changed:
            break
    return gen


def _x_order(idx: _Index, focus: str, nodes: set[str], gen: dict[str, int]) -> dict[str, int]:
    """Початковий порядок у рядку: обхід у глибину від найстарших предків,
    подружжя поруч, діти – одразу після батьків. Рушій далі вирівнює."""
    order: dict[str, int] = {}
    counter = [0]

    def visit(node: str) -> None:
        if node in order or node not in nodes:
            return
        order[node] = counter[0]
        counter[0] += 1
        for spouse in sorted(idx.spouses.get(node, {}), key=lambda s: (idx.spouses[node][s] != "current", s)):
            if spouse in nodes and spouse not in order:
                # батьки дружини/чоловіка йдуть перед ним
                for parent in idx.parents.get(spouse, []):
                    if parent in nodes and parent not in order:
                        visit_root(parent)
                if spouse not in order:
                    order[spouse] = counter[0]
                    counter[0] += 1
        for child in idx.children.get(node, []):
            visit(child)
        for spouse in idx.spouses.get(node, {}):
            for child in idx.children.get(spouse, []):
                visit(child)

    def visit_root(node: str) -> None:
        # піднятися до найстаршого предка за першою лінією
        seen = set()
        while True:
            parents = [p for p in idx.parents.get(node, []) if p in nodes and p not in order]
            if not parents or node in seen:
                break
            seen.add(node)
            males = [p for p in parents if idx.sex(p) == "male"]
            node = (males or parents)[0]
        visit(node)

    visit_root(focus)
    for node in sorted(nodes, key=lambda n: (gen.get(n, 0), n)):
        if node not in order:
            visit_root(node)
    return order


# версії, де позначка особи – кружечок біля імені, а колір картки – лише стать
MARKER_LAYOUTS = ("v3", "v4")


def _highlight_fields(extra: dict, layout: str) -> dict:
    """Позначка особи: v1/v2 – колір картки (card_highlight), v3 і v4 – кружечок біля імені."""
    hl = extra.get("highlight", "")
    if layout in MARKER_LAYOUTS:
        return {"card_highlight": "", "card_marker": hl, "card_marker_title": extra.get("highlight_title", "")}
    return {"card_highlight": hl}


def build_graph(data: GraphInput | dict, *, show_all: set[str] | None = None) -> GraphResult:
    """Граф із координатами: дерево від головної особи; гілки, що не вміщаються, сховано за значком «+N».

    ``show_all`` – ці особи всі стоять на полотні (див. ``layout_all.py``)."""
    g = data if isinstance(data, GraphInput) else GraphInput.from_dict(data)
    idx = _Index(g)
    paths = _paths_from(idx, g.focus)
    nodes = set(paths)
    unreachable = [pid for pid in g.people if pid not in paths]
    if show_all is not None:
        nodes |= {n for n in show_all if n in g.people}      # і ті, хто з головною особою не пов'язаний

    if show_all is None:
        gen = _generations(idx, g.focus, nodes)
        order = _x_order(idx, g.focus, nodes, gen)
    else:                                               # рядки й порядок рахує layout_all
        gen = {n: (paths[n][0].count("D") - paths[n][0].count("U")) if n in paths else 0 for n in nodes}
        order = {n: i for i, n in enumerate(p for p in g.people if p in nodes)}

    cards: list[Card] = []
    people: list[dict] = []
    for pid in sorted(nodes, key=lambda n: (gen[n], order[n])):
        p = g.people[pid]
        steps, path_nodes = paths.get(pid, ("", []))
        label = relation_label(idx, g.focus, pid, steps, path_nodes) if pid in paths else ""
        if p.uncertain:
            label += " (?)"
        source_names = [s for s in p.sources]
        card = Card(
            role="start" if pid == g.focus else "intermediate",
            person=Person(
                name=p.name or "невідомо",
                gender=p.sex,
                relation_label=label,
                placeholder=p.placeholder,
                provenance=", ".join(g.sources.get(s, s) for s in source_names),
                provenance_short="" if "card_place" in p.extra else ", ".join(source_names),     # cards.py
                extra={**p.extra, "card_years": p.extra.get("card_dates") or p.years, "card_note": p.note, "card_url": p.url,
                       **_highlight_fields(p.extra, "v4")},
            ),
            css_role="self" if pid == g.focus else "",
            node_id=pid,
            generation=gen[pid],
            x_order=order[pid],
        )
        cards.append(card)
        people.append({
            "id": pid, "name": p.name, "sex": p.sex, "relation": label, "years": p.years,
            "note": p.note, "url": p.url, "sources": source_names, "placeholder": p.placeholder,
            "generation": gen[pid], "path": steps, **p.extra,
        })

    edges: list[GraphEdge] = []
    seen_spouse: set[frozenset] = set()
    for pid in sorted(nodes):
        for parent in g.people[pid].parents:
            if parent in nodes:
                edges.append(GraphEdge(from_id=parent, to_id=pid, edge_type="parent_child"))
        for sid, kind in idx.spouses.get(pid, {}).items():
            key = frozenset((pid, sid))
            if sid in nodes and key not in seen_spouse and gen.get(sid) == gen.get(pid):
                seen_spouse.add(key)
                a, b = sorted((pid, sid))
                edges.append(GraphEdge(from_id=a, to_id=b, edge_type="spouse", link_type=kind))
    edges.sort(key=lambda e: (e.edge_type, order[e.from_id], order[e.to_id]))

    tree = Tree(title=g.title, layout_mode="graph", graph_cards=cards, graph_edges=edges)
    from . import layout_rodyna
    graph = layout_rodyna.layout(tree, idx, g.focus, show_all=show_all)
    graph["layout_version"] = "v4"
    return GraphResult(input=g, tree=tree, graph=graph, people=people, unreachable=unreachable)


def _row_crossings(upper_pos: dict, lower_pos: dict, lower_ids, parents) -> int:
    """Перетини ліній «батьки → діти» між двома сусідніми рядками.
    Позиції – будь-яка монотонна шкала (порядкові номери або x)."""
    edges = []
    for c in lower_ids:
        ps = [p for p in parents.get(c, []) if p in upper_pos]
        if ps:
            edges.append((sum(upper_pos[p] for p in ps) / len(ps), lower_pos[c]))
    n = 0
    for i in range(len(edges)):
        a1, b1 = edges[i]
        for j in range(i + 1, len(edges)):
            a2, b2 = edges[j]
            if (a1 - a2) * (b1 - b2) < 0:
                n += 1
    return n


def _e(value) -> str:
    return escape("" if value is None else str(value), quote=True)


def relation_labels(idx: _Index, focus: str) -> dict[str, str]:
    """Спорідненість усіх, хто пов'язаний із ``focus``, щодо цієї людини."""
    return {pid: relation_label(idx, focus, pid, *path) + (" (?)" if idx.g.people[pid].uncertain else "")
            for pid, path in _paths_from(idx, focus).items()}


def render_graph_html(result: GraphResult, *, title: str | None = None, standalone: bool = True,
                      general: bool = False, after_tree: str = "", births: bool = True) -> str:
    """Сторінка-файл. ``general`` – загальне дерево, не прив'язане до людини: спершу нікого не вибрано,
    спорідненість з'являється щодо тієї, на яку натиснули. ``after_tree`` – готовий HTML просто під деревом."""
    from . import birth_map, records
    from .graph_path import path_html
    from .graph_relations import relations_html
    from .graph_views import views_html
    from .render import PAGE_CSS, _asset, _card_dict, _card_html, graph_html, graph_stage_html

    g = result.input
    heading = title or g.title or "Родинне дерево"
    rows = []
    rec_head = records.head_html(result.people)         # реквізити книг – лише коли вони є
    keys = records.check_keys(result.people)            # за ними зберігаються відмітки перевірки (checks.py)
    for p in sorted(result.people, key=lambda x: (x["generation"], x["name"])):
        name = _e(p["name"] or "невідомо")
        also = f' data-names="{_e(p["also"])}"' if p.get("also") else ""         # усі прізвища для пошуку (surnames.py)
        name = f'<button type="button" title="Показати в дереві"{also}>{name}</button>'     # перехід – graph_pick.js
        if p.get("url"):
            name += f' <a href="{_e(p["url"])}" target="_blank" rel="noopener" aria-label="Сторінка особи"></a>'
        rows.append(records.rows_html([
            (' class="ft-who"', name), (' class="ft-relation"', "" if general else _e(p["relation"])), ("", _e(p.get("years")))], p, bool(rec_head), [
            (' class="small ft-note"', _e(p.get("note"))), (' class="small"', _e(", ".join(p.get("sources") or [])))],
            keys[p["id"]]))
    table = (
        f'<div class="panel" style="padding:0;"><table{" class=ft-people--records" if rec_head else ""}><thead><tr>'
        "<th>Особа</th><th>Спорідненість <span data-ft-rel-who></span></th><th>Роки</th>"
        f"{rec_head}<th>Примітка</th><th>Оцінка</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
    )
    extra = ""
    unplaced = list(g.unplaced) + [
        {"name": g.people[pid].name, "note": "немає зв'язку з головною особою в даних"}
        for pid in result.unreachable
    ]
    if unplaced:
        items = "".join(
            f"<li><b>{_e(u.get('name'))}</b>"
            + (f" – {_e(u.get('note'))}" if u.get("note") else "")
            + "</li>"
            for u in unplaced
        )
        extra = (
            "<h2>Пов'язані особи поза деревом</h2>"
            '<p class="muted small">Джерело називає їх родичами або близькими, але не вказує, '
            "через кого саме проходить зв'язок.</p>"
            f'<ul class="small">{items}</ul>'
        )
    sources = ""
    if g.sources:
        items = "".join(
            f'<li><b>{_e(k)}</b>: <a href="{_e(v)}" target="_blank" rel="noopener">{_e(v)}</a></li>'
            for k, v in g.sources.items()
        )
        sources = f'<h2>Джерела</h2><ul class="small">{items}</ul>'
    start = "" if general else g.focus
    births = birth_map.map_html(result.people, name=heading) if births else ""
    body = (
        f'<div class="page"><h1>{_e(heading)}</h1>'
        f'<div class="ft-wrap" data-start="{_e(start)}" data-person="{_e(start)}">{graph_html(result.graph)}</div>{after_tree}{births}'
        f'<p class="muted small ft-about">Осіб у дереві: {len(result.people)}. Спорідненість рахується щодо вибраної людини: '
        "натисніть її картку в дереві або ім'я в таблиці. «(?)» – зв'язок із батьками є припущенням.</p>"
        f"<h2>Усі особи</h2>{table}{extra}{sources}"
        '<footer class="muted small">Дерево побудовано кодом rodyna.</footer></div>'
    )
    css = PAGE_CSS + _asset("family_tree.css") + _asset("graph_pick.css")
    js = _asset("family_tree.js") + _asset("graph_pick.js")      # graph_pick: вибір картки й перехід до таблиці
    if rec_head:                                        # graph_check: відмітки перевірки кожного запису
        css += records.CSS + _asset("graph_check.css")
        js += _asset("graph_check.js")
    css += _asset("graph_ai.css")                       # graph_ai: рамка й переходи, поки працює ШІ
    js += _asset("graph_ai.js")
    js += _asset("graph_png.js")                        # кнопка data-save-png: усе розкрите дерево зображенням
    if births:                                          # birth_map: карта місць народження
        css += _asset("birth_map.css")
        js += _asset("birth_map.js")
    css += _asset("poster.css")                         # poster: PDF на кількох аркушах для склеювання
    js += _asset("poster.js")
    # значки «+N» розгортають дерево навколо своєї людини
    views = views_html(result, build_graph, graph_stage_html)
    idx = _Index(g)
    views = relations_html([p["id"] for p in result.people], lambda pid: relation_labels(idx, pid), start=g.focus) + views
    # graph_path: схема зв'язку двох людей; назви спорідненості на її картках ставить graph_relations.js
    views += path_html(idx, {c.node_id: _card_html({**_card_dict(c)["person"], "relations": ""}) for c in result.tree.graph_cards})
    if not standalone:
        return f"<style>{css}</style>{body}<script>{js}</script>{views}"
    return (
        "<!doctype html>\n<html lang=\"uk\"><head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_e(heading)}</title><style>{css}</style></head>"
        f"<body>{body}<script>{js}</script>{views}</body></html>\n"
    )
