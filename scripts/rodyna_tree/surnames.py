"""Прізвища жінок: на картці «Ірина Зразкова (Приклад)» – після шлюбу, а в дужках дівоче; шукати можна за обома.

``fill`` доповнює дівочі прізвища з прізвища батька, ``show`` складає ім'я для картки й усі прізвища для пошуку.
Прізвище після шлюбу часто ніде не записане: тоді на картці стоїть прізвище чоловіка в жіночій формі, але до самих
даних (поле married і збережені файли) воно не потрапляє. Записане в married завжди переважає; якщо жінка лишила своє
прізвище, у married має стояти воно саме. Файл копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import re

try:
    from .same_name import skeleton
except ImportError:                             # запущено як окремий файл
    from same_name import skeleton

_ENDS = (("ий", "а"), ("ов", "ова"), ("ев", "ева"), ("єв", "єва"), ("ін", "іна"), ("їн", "їна"))
UNKNOWN = "(ім'я ???)"
NO_SURNAME = "(прізвище: ???)"
FROM_FATHER = "Дівоче прізвище – за прізвищем батька."


def feminine(surname: str, known: set[str] = frozenset()) -> str:
    """Сивий -> Сива, Мусатов -> Мусатова, Сорокін -> Сорокіна; Іваненко й Коваль не змінюються.

    ``known`` – прізвища жінок дерева: за ними видно, чи «Волошин» дає «Волошина»."""
    s = (surname or "").strip()
    two = re.fullmatch(r"([^()]+?)\s*\(([^()]+)\)", s)     # два написання: «Садовський (Садівський)»
    if two:
        return f"{feminine(two[1], known)} ({feminine(two[2], known)})"
    for male, female in _ENDS:
        if s.lower().endswith(male) and len(s) > len(male) + 1:
            return s[: -len(male)] + female
    return s + "а" if s + "а" in known else s


def _first(surname: str) -> str:
    """Перше з двох написань: «Гаєр (Гайєр)» -> «Гаєр»."""
    return re.sub(r"\s*\([^()]*\)$", "", surname or "").strip()


def _spouses(p: dict) -> list[tuple[str, str]]:
    return [(s["id"], s.get("type") or "current") if isinstance(s, dict) else (s, "current") for s in p.get("spouses") or []]


class _Tree:
    def __init__(self, people: list[dict]) -> None:
        self.by = {p["id"]: p for p in people}
        self.known = {p["surname"].strip() for p in people if p.get("sex") == "female" and p.get("surname")}
        self.husbands: dict[str, list[tuple[str, str]]] = {}
        for p in people:                        # шлюб буває записаний лише в одного з двох
            for other, kind in _spouses(p):
                for wife, man in ((p["id"], other), (other, p["id"])):
                    if self.sex(wife) == "female" and self.sex(man) == "male" and all(m != man for m, _ in self.husbands.get(wife, [])):
                        self.husbands.setdefault(wife, []).append((man, kind))

    def sex(self, pid: str) -> str:
        return self.by.get(pid, {}).get("sex") or ""

    def father(self, p: dict) -> dict:
        return next((self.by[x] for x in p.get("parents") or [] if self.sex(x) == "male"), {})

    def by_husband(self, p: dict, man: str) -> str:
        """Прізвище чоловіка в жіночій формі, тією самою абеткою, що й у жінки (Koval -> Коваль, як у його батька)."""
        husband = up = self.by[man]
        surname = _first(husband.get("surname"))
        latin = re.compile("[A-Za-z]")
        for _ in range(5):
            if not surname or not latin.search(surname) or latin.search(p.get("given") or ""):
                break
            up = self.father(up)
            other = _first(up.get("surname"))
            if other and not latin.search(other) and skeleton(other) == skeleton(surname):
                surname = other
        return feminine(surname, self.known)


def fill(people: list[dict]) -> list[str]:
    """Дописати дівочі прізвища, яких бракує, з прізвища батька. Повертає коди доповнених жінок."""
    tree, done = _Tree(people), []
    for p in people:
        if p.get("sex") != "female":
            continue
        surname, father = (p.get("surname") or "").strip(), (tree.father(p).get("surname") or "").strip()
        maiden = feminine(father, tree.known)
        # обидва прізвища в одному полі: «Петрова (Сидорова)»
        both = re.fullmatch(r"([^()]+?)\s*\(([^()]+)\)", surname)
        taken = {skeleton(x) for x in [*(p.get("married") or []), *(tree.by_husband(p, m) for m, _ in tree.husbands.get(p["id"], []))] if x}
        if both and skeleton(both[1]) in taken and skeleton(both[2]) == skeleton(_first(maiden)):
            p["surname"], p["married"] = both[2].strip(), p.get("married") or [both[1].strip()]
            continue
        if not maiden or surname and (skeleton(_first(surname)) not in taken or skeleton(_first(surname)) == skeleton(_first(maiden))):
            continue
        if surname:                             # у полі стояло прізвище чоловіка
            p["married"] = p.get("married") or [surname]
        p["surname"] = maiden
        p["note"] = " ".join(x for x in ((p.get("note") or "").strip(), FROM_FATHER) if x)
        done.append(p["id"])
    return done


def show(people: list[dict], *, marks: bool = False) -> None:
    """Ім'я на картці й у таблиці (name) і всі прізвища, за якими людину шукають (also).

    ``marks`` – позначати невідоме: «(ім'я ???)», «(прізвище: ???)»."""
    tree = _Tree(people)
    no_name, none = (UNKNOWN, NO_SURNAME) if marks else ("", "")
    parents = {x for p in people for x in p.get("parents") or []}
    for p in people:
        given, surname = p.get("given") or "", (p.get("surname") or "").strip()
        married = [m for m in p.get("married") or [] if m]
        men = tree.husbands.get(p["id"], [])
        names = [surname, *married, *(tree.by_husband(p, m) for m, _ in men)]
        p["also"] = " ".join(dict.fromkeys(n for n in names if n))
        last = married[-1] if married else next((n for n in (tree.by_husband(p, m) for m, kind in reversed(men) if kind == "current") if n), "")
        wife = p.get("sex") == "female" and (men or p.get("spouses") or p["id"] in parents)
        born = re.sub(r"\s*\(([^()]*)\)", r", \1", surname)       # без дужок у дужках
        if not wife:
            tail = f"{married[-1]} ({surname})" if surname and married and married[-1] != surname else surname or (married[-1] if married else none)
        elif married and last == surname:       # лишила своє прізвище
            tail = surname
        else:
            tail = " ".join(x for x in (last, f"({born})" if surname else "" if last else none) if x)
        if given or tail:                       # картка без жодного імені лишається, як була
            p["name"] = f"{given or no_name} {tail}".strip()
