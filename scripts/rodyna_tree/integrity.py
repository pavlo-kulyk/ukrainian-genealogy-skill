"""Цілісність родинних зв'язків: особа не може бути власним батьком, партнером чи предком.

Такі зв'язки з'являються з хибних даних (тезки: батько й син «Володимир Володимирович», злиті в одну картку;
перехресні записи «мати ↔ син» і «дружина ↔ чоловік» на ту саму особу). Розкладка дерева йде від особи вгору
по батьках і на колі предків зациклюється (RecursionError → помилка 500 на сайті), тож:

* ``clean(people)`` – перед показом і збереженням прибирає такі зв'язки й повертає перелік того, що прибрано;
* ``creates_cycle(parents, child, parent)`` – перевірка перед додаванням зв'язку в редакторі;
* ``cycle_edges(parents)`` – ребра «дитина → батько», які замикають коло (для сторонніх конвеєрів, що будують
  дерева: tools/wiki/kin_trees.py на сайті санкцій бере правило звідси).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping


def ancestors(parents: Mapping[str, Iterable[str]], pid: str) -> set[str]:
    """Усі предки pid (без самого pid, якщо немає кола)."""
    seen: set[str] = set()
    stack = list(parents.get(pid, ()))
    while stack:
        x = stack.pop()
        if x not in seen:
            seen.add(x)
            stack.extend(parents.get(x, ()))
    return seen


def creates_cycle(parents: Mapping[str, Iterable[str]], child: str, parent: str) -> bool:
    """Чи замкне коло зв'язок «parent – батько/мати child»: та сама особа або child уже є предком parent."""
    return child == parent or child in ancestors(parents, parent)


def cycle_edges(parents: Mapping[str, Iterable[str]]) -> list[tuple[str, str]]:
    """Ребра (дитина, батько), після вилучення яких предки не утворюють кіл. Порядок детермінований:
    спершу «сам собі батько», далі обхід осіб і їхніх батьків за алфавітом; ребро вилучається, лише якщо
    решта зв'язків уже веде від батька назад до дитини."""
    kept: dict[str, list[str]] = {c: [] for c in parents}
    removed: list[tuple[str, str]] = []
    for child in sorted(parents):
        for parent in sorted(set(parents[child])):
            if creates_cycle(kept, child, parent):
                removed.append((child, parent))
            else:
                kept[child].append(parent)
    return removed


def clean(people: list[dict]) -> tuple[list[dict], list[str]]:
    """Особи у форматі GraphInput.from_dict → (копія без зв'язків, що замикають коло, перелік прибраного).

    Прибирає: себе серед власних батьків чи партнерів, повтори батьків, ребра кіл предків."""
    names = {str(p["id"]): (p.get("name") or "").strip() or str(p["id"]) for p in people}
    problems: list[str] = []
    out: list[dict] = []
    parents: dict[str, list[str]] = {}
    for p in people:
        pid = str(p["id"])
        ps: list[str] = []
        for x in p.get("parents") or []:
            x = str(x)
            if x == pid:
                problems.append(f"{names[pid]}: особа серед власних батьків – зв'язок прибрано")
            elif x not in ps:
                ps.append(x)
        parents[pid] = ps
    drop = set(cycle_edges(parents))
    for child, parent in sorted(drop):
        problems.append(f"{names.get(child, child)} ← {names.get(parent, parent)}: зв'язок замикає коло предків "
                        "– прибрано")
    for p in people:
        pid = str(p["id"])
        item = dict(p)
        if "parents" in p:
            item["parents"] = [x for x in parents[pid] if (pid, x) not in drop]
        if p.get("spouses"):
            spouses = []
            for s in p["spouses"]:
                sid = str(s["id"] if isinstance(s, dict) else s)
                if sid == pid:
                    problems.append(f"{names[pid]}: особа серед власних партнерів – зв'язок прибрано")
                else:
                    spouses.append(s)
            item["spouses"] = spouses
        out.append(item)
    return out, problems
