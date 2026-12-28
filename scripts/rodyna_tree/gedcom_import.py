"""Імпорт родового дерева з GEDCOM (5.5 / 5.5.1, зокрема вивантаження генеалогічних сайтів).

    from rodyna import gedcom_import
    data = gedcom_import.load("tree.ged")          # словник для graph.GraphInput.from_dict
    result = graph.build_graph(data, layout="v4")

Що береться (решту пропущено):

* особа (INDI): ім'я (GIVN, SURN, прізвище після шлюбу _MARNM, NICK, NSFX або рядок NAME), стать,
  народження, смерть (і позначка «помер» без дати), поховання, заняття, освіта, інші події
  (EVEN з TYPE), примітки (NOTE, HTML – у простий текст);
* родина (FAM): чоловік, дружина, діти (порядок – як у файлі), шлюб (дата, місце), розлучення
  (DIV – колишній шлюб), цивільний шлюб (EVEN TYPE …PARTNERS / FRIENDS – «partner»).

* реквізити записів, які додав цей самий код (SOUR з полем _EVT, див. records.py), разом із посиланням на
  зображення книги.

Контакти (адреси, телефони, пошта, сторінки в мережах), фото й посилання на сайти НЕ
переносяться: дерево може бути опубліковане, а ці дані – приватні.

Ім'я на картці: «Ім'я Прізвище-після-шлюбу (Дівоче)» – якщо є прізвище після шлюбу, інакше
«Ім'я Прізвище». Особа без імені й прізвища – картка-заглушка («невідомо»).
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import records

__all__ = ["parse", "to_graph_data", "load", "loads", "dumps", "format_date", "year_of"]


# ---------------------------------------------------------------------------
# розбір рядків GEDCOM у дерево записів
# ---------------------------------------------------------------------------

@dataclass
class Node:
    tag: str
    value: str = ""
    xref: str = ""
    children: list["Node"] = field(default_factory=list)

    def first(self, tag: str) -> "Node | None":
        for c in self.children:
            if c.tag == tag:
                return c
        return None

    def all(self, tag: str) -> list["Node"]:
        return [c for c in self.children if c.tag == tag]

    def text(self, tag: str) -> str:
        n = self.first(tag)
        return n.full() if n else ""

    def full(self) -> str:
        """Значення разом із продовженнями CONC / CONT."""
        out = self.value
        for c in self.children:
            if c.tag == "CONC":
                out += c.value
            elif c.tag == "CONT":
                out += "\n" + c.value
        return _fix(out).replace("@@", "@")


_LINE = re.compile(r"^\s*(\d+)\s+(?:(@[^@]+@)\s+)?(\S+)(?: (.*))?$")


def parse(text: str) -> list[Node]:
    """Записи верхнього рівня (HEAD, INDI, FAM…)."""
    if text.startswith("﻿"):
        text = text[1:]
    roots: list[Node] = []
    stack: list[Node] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        m = _LINE.match(raw)
        if not m:
            # рядок без рівня – продовження попереднього значення (так буває в деяких вивантаженнях)
            if stack:
                stack[-1].value += "\n" + raw
            continue
        level = int(m.group(1))
        node = Node(tag=m.group(3), value=m.group(4) or "", xref=(m.group(2) or "").strip("@"))
        if level == 0:
            roots.append(node)
            stack = [node]
            continue
        del stack[level:]
        if stack:
            stack[-1].children.append(node)
        stack.append(node)
    return roots


def _fix(value: str) -> str:
    """Сайти ділять довгі рядки на CONC за байтами – посеред літери. Такі байти розкодовано як
    surrogateescape; після склеювання продовжень літера знову ціла."""
    if any("\udc80" <= ch <= "\udcff" for ch in value):
        return value.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
    return value


def _decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    # переважно UTF-8 з обрізаними посеред літери рядками → surrogateescape (див. _fix)
    text = data.decode("utf-8", "surrogateescape")
    bad = sum(1 for ch in text if "\udc80" <= ch <= "\udcff")
    if bad > len(text) // 50:
        return data.decode("cp1251", errors="replace")
    return text


# ---------------------------------------------------------------------------
# дати
# ---------------------------------------------------------------------------

_MONTHS = {"JAN": "січня", "FEB": "лютого", "MAR": "березня", "APR": "квітня", "MAY": "травня", "JUN": "червня",
           "JUL": "липня", "AUG": "серпня", "SEP": "вересня", "OCT": "жовтня", "NOV": "листопада", "DEC": "грудня"}
_MONTHS_NOM = {"JAN": "січень", "FEB": "лютий", "MAR": "березень", "APR": "квітень", "MAY": "травень",
               "JUN": "червень", "JUL": "липень", "AUG": "серпень", "SEP": "вересень", "OCT": "жовтень",
               "NOV": "листопад", "DEC": "грудень"}
_YEAR = re.compile(r"\b(\d{3,4})\b")


def _simple_date(s: str) -> str:
    parts = s.split()
    if len(parts) == 3 and parts[1].upper() in _MONTHS:
        return f"{int(parts[0]) if parts[0].isdigit() else parts[0]} {_MONTHS[parts[1].upper()]} {parts[2]}"
    if len(parts) == 2 and parts[0].upper() in _MONTHS:
        return f"{_MONTHS_NOM[parts[0].upper()]} {parts[1]}"
    return s


def format_date(value: str) -> str:
    """GEDCOM-дата українською: «29 JUL 1983» → «29 липня 1983», «ABT 1900» → «бл. 1900»."""
    s = (value or "").strip()
    if not s:
        return ""
    up = s.upper()
    m = re.match(r"^BET (.+) AND (.+)$", up)
    if m:
        return f"між {_simple_date(m.group(1))} і {_simple_date(m.group(2))}"
    m = re.match(r"^FROM (.+) TO (.+)$", up)
    if m:
        return f"з {_simple_date(m.group(1))} по {_simple_date(m.group(2))}"
    for prefix, word in (("ABT ", "бл. "), ("EST ", "бл. "), ("CAL ", "бл. "), ("BEF ", "до "), ("AFT ", "після "),
                         ("FROM ", "з "), ("TO ", "по ")):
        if up.startswith(prefix):
            return word + _simple_date(s[len(prefix):])
    return _simple_date(s)


def year_of(value: str) -> str:
    m = _YEAR.search(value or "")
    return m.group(1) if m else ""


def rough_year(value: str) -> str:
    """Рік із позначкою неточності: «~1818», «до 1822», «після 1864», «1819/1822»."""
    v = (value or "").strip().upper()
    years = _YEAR.findall(v)
    if not years:
        return ""
    if v.startswith("BET") and len(years) > 1:
        return f"{years[0]}/{years[1]}"
    mark = {"ABT": "~", "EST": "~", "CAL": "~", "BEF": "до ", "AFT": "після "}.get(v[:3], "")
    return mark + years[0]


def years_label(birth: str, death: str, deceased: bool) -> str:
    """Роки на картці: «1911–1999», «1983», «?–1999», «†» (помер, дат немає)."""
    b, d = rough_year(birth), rough_year(death)
    if b and (d or deceased):
        return f"{b}–{d}" if d else f"{b}–†"
    if b:
        return b
    if d:
        return f"?–{d}"
    return "†" if deceased else ""


# ---------------------------------------------------------------------------
# особи й родини
# ---------------------------------------------------------------------------

_TAGS = re.compile(r"<[^>]+>")
_FACT_TAGS = {"BIRT": "Народження", "CHR": "Хрещення", "BAPM": "Хрещення", "DEAT": "Смерть", "BURI": "Поховання",
              "CREM": "Кремація", "OCCU": "Заняття", "EDUC": "Освіта", "RELI": "Віра", "NATI": "Національність",
              "MILI": "Військова служба", "EMIG": "Еміграція", "IMMI": "Імміграція", "GRAD": "Випуск",
              "RETI": "Вихід на пенсію", "TITL": "Титул"}
_EVEN_TYPES = {"Military Service": "Військова служба", "Military Enlistment": "Призов", "Language spoken": "Мова",
               "Political view": "Політичні погляди", "Hobbies": "Захоплення", "Alternate Birth": "Народження (інші дані)",
               "Comment": "Коментар", "Misc": "Інше", "Namesake": None, "SSN issued": None}
# типи родинних подій EVEN TYPE: «<САЙТ>:REL_PARTNERS» / «…:REL_FRIENDS» (вивантаження сайтів) і власні rodyna
_PARTNER_TYPES = {"REL_PARTNERS": "partner", "REL_FRIENDS": "partner", "PARTNERS": "partner", "AFFAIR": "affair"}


def _note_text(value: str) -> str:
    s = value.replace("</p>", "\n").replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    s = html.unescape(_TAGS.sub("", s))
    lines = [ln.strip() for ln in s.splitlines()]
    out, blank = [], False
    for ln in lines:
        if not ln:
            blank = bool(out)
            continue
        if blank:
            out.append("")
        out.append(ln)
        blank = False
    return "\n".join(out).strip()


def _event(node: Node | None) -> dict:
    if node is None:
        return {}
    out = {}
    date = node.text("DATE")
    place = node.text("PLAC")
    if date:
        out["date"] = format_date(date)
        out["gdate"] = date.strip()
    if place:
        out["place"] = place.strip()
    cause = node.text("CAUS")
    if cause:
        out["cause"] = cause.strip()
    note = node.text("NOTE")
    if note and not note.startswith("@"):
        out["note"] = _note_text(note)
    return out


def _name_parts(indi: Node) -> dict:
    n = indi.first("NAME")
    if n is None:
        return {"given": "", "surname": "", "married": [], "nick": "", "suffix": ""}
    raw = n.full()
    given = n.text("GIVN").strip()
    surname = n.text("SURN").strip()
    if not given and not surname:
        m = re.match(r"^([^/]*)/([^/]*)/?(.*)$", raw)
        if m:
            given, surname = m.group(1).strip(), m.group(2).strip()
        else:
            given = raw.strip()
    married = [x.full().strip() for x in n.all("_MARNM") if x.value.strip()]
    return {"given": given, "surname": surname, "married": married,
            "nick": n.text("NICK").strip(), "suffix": n.text("NSFX").strip()}


def display_name(given: str, surname: str, married: list[str] | None = None) -> str:
    """«Ім'я Прізвище-після-шлюбу (Дівоче)» або «Ім'я Прізвище»."""
    married = [m for m in (married or []) if m and m != surname]
    if married:
        last = married[-1]
        rest = [surname] if surname else []
        rest += [m for m in married[:-1] if m not in rest]
        tail = f" ({', '.join(rest)})" if rest else ""
        return " ".join(x for x in (given, last) if x) + tail
    return " ".join(x for x in (given, surname) if x)


def _sex(indi: Node) -> str:
    v = indi.text("SEX").strip().upper()
    return {"M": "male", "F": "female"}.get(v, "unknown")


def to_graph_data(roots: list[Node], *, title: str = "", focus: str | None = None) -> dict:
    """Записи GEDCOM → словник для ``graph.GraphInput.from_dict`` (плюс поля ``extra`` для показу).

    Особа: id (xref без @), name, sex, years, note, parents (≤ 2: перша родина FAMC), spouses
    (у порядку FAMS: {"id", "type", "date", "place"}), given, surname, married, birth, death,
    burial, deceased, facts (інші події)."""
    indis = {r.xref: r for r in roots if r.tag == "INDI" and r.xref}
    fams = {r.xref: r for r in roots if r.tag == "FAM" and r.xref}
    head = next((r for r in roots if r.tag == "HEAD"), None)
    if not title and head is not None:
        f = head.text("FILE")
        m = re.search(r" from (.+?) in ", f or "")
        title = m.group(1).strip() if m else ""

    fam_info: dict[str, dict] = {}
    for fx, fam in fams.items():
        husb = (fam.text("HUSB") or "").strip("@ ")
        wife = (fam.text("WIFE") or "").strip("@ ")
        kids = [c.value.strip("@ ") for c in fam.all("CHIL") if c.value.strip("@ ") in indis]
        kind = "current"
        if fam.first("DIV") is not None or fam.first("ANUL") is not None:
            kind = "ex"
        for ev in fam.all("EVEN"):
            t = ev.text("TYPE").strip()
            key = t.upper().rsplit(":", 1)[-1]
            if key in _PARTNER_TYPES and kind == "current" and fam.first("MARR") is None:
                kind = _PARTNER_TYPES[key]
            elif t == "Separation":
                kind = "ex"
        marr = _event(fam.first("MARR"))
        div = _event(fam.first("DIV"))
        fam_info[fx] = {"husb": husb if husb in indis else "", "wife": wife if wife in indis else "",
                        "kids": kids, "kind": kind, "marriage": marr, "divorce": div}

    people = []
    for x, indi in indis.items():
        names = _name_parts(indi)
        birth = _event(indi.first("BIRT"))
        death_node = indi.first("DEAT")
        death = _event(death_node)
        deceased = death_node is not None
        burial = _event(indi.first("BURI"))
        facts = []
        for c in indi.children:
            if c.tag in ("BIRT", "DEAT", "BURI", "NAME", "SEX", "FAMS", "FAMC"):
                continue
            label = _FACT_TAGS.get(c.tag)
            if c.tag == "EVEN":
                t = c.text("TYPE").strip()
                if t in _EVEN_TYPES:
                    label = _EVEN_TYPES[t]
                else:
                    label = t or "Подія"
            if not label:
                continue
            ev = _event(c)
            if c.value and c.tag != "EVEN":
                ev["value"] = c.full().strip()
            elif c.value and c.tag == "EVEN":
                ev["value"] = c.full().strip()
            if ev:
                facts.append({"type": label, **ev})
        notes = [_note_text(n.full()) for n in indi.all("NOTE") if n.value and not n.value.startswith("@")]
        parents: list[str] = []
        famc = [c.value.strip("@ ") for c in indi.all("FAMC")]
        for fx in famc:
            f = fam_info.get(fx)
            if f:
                parents = [p for p in (f["husb"], f["wife"]) if p]
                break
        spouses = []
        for c in indi.all("FAMS"):
            f = fam_info.get(c.value.strip("@ "))
            if not f:
                continue
            other = f["wife"] if f["husb"] == x else f["husb"]
            if not other or other == x:
                continue
            item = {"id": other, "type": f["kind"]}
            if f["marriage"].get("date"):
                item["date"] = f["marriage"]["date"]
                item["gdate"] = f["marriage"]["gdate"]
            if f["marriage"].get("place"):
                item["place"] = f["marriage"]["place"]
            if f["divorce"].get("date"):
                item["divorce_date"] = f["divorce"]["date"]
                item["divorce_gdate"] = f["divorce"]["gdate"]
            spouses.append(item)
        name = display_name(names["given"], names["surname"], names["married"])
        person = {
            "id": x, "name": name, "sex": _sex(indi),
            "years": years_label(birth.get("gdate", ""), death.get("gdate", ""), deceased),
            "parents": parents, "spouses": spouses,
            "given": names["given"], "surname": names["surname"],
        }
        if names["married"]:
            person["married"] = names["married"]
        for key in ("nick", "suffix"):
            if names[key]:
                person[key] = names[key]
        for key, ev in (("birth", birth), ("death", death), ("burial", burial)):
            if ev:
                person[key] = ev
        if deceased:
            person["deceased"] = True
        if facts:
            person["facts"] = facts
        recs = records.from_gedcom(indi)
        if recs:
            person["records"] = recs
        if notes:
            person["note"] = "\n\n".join(n for n in notes if n)
        if not name:
            person["placeholder"] = True
        people.append(person)

    if focus is None or focus not in indis:
        focus = next(iter(indis), "")
    return {"title": title, "focus": focus, "sources": {}, "people": people}


def loads(data: bytes | str, *, title: str = "", focus: str | None = None) -> dict:
    text = _decode(data) if isinstance(data, bytes) else data
    return to_graph_data(parse(text), title=title, focus=focus)


def load(path: str | Path, *, title: str = "", focus: str | None = None) -> dict:
    return loads(Path(path).read_bytes(), title=title, focus=focus)


# ---------------------------------------------------------------------------
# вивантаження в GEDCOM
# ---------------------------------------------------------------------------

def _g(value: str) -> str:
    return " ".join(str(value or "").split())


def _date_value(ev: dict) -> str:
    if ev.get("gdate"):
        return ev["gdate"]
    d = _g(ev.get("date"))
    return f"({d})" if d else ""


def _long(level: int, tag: str, text: str) -> list[str]:
    lines = str(text or "").replace("@", "@@").splitlines() or [""]
    out = [f"{level} {tag} {lines[0]}".rstrip()]
    out += [f"{level + 1} CONT {ln}".rstrip() for ln in lines[1:]]
    return out


def _details(ev: dict, level: int = 2) -> list[str]:
    """Дата, місце, причина й примітка події."""
    d, place = _date_value(ev), _g(ev.get("place"))
    out = ([f"{level} DATE {d}"] if d else []) + ([f"{level} PLAC {place}"] if place else [])
    if ev.get("cause"):
        out.append(f"{level} CAUS {_g(ev['cause'])}")
    if ev.get("note"):
        out += _long(level, "NOTE", ev["note"])
    return out


_TAG_OF = {label: tag for tag, label in reversed(list(_FACT_TAGS.items())) if tag not in ("BIRT", "DEAT", "BURI")}


def _codes(ids: list[str]) -> dict[str, str]:
    """Код людини у файлі – той самий, що в дереві, а не її номер у переліку. Замінюємо лише той, якого GEDCOM не дозволяє."""
    good = {i for i in ids if re.fullmatch(r"[A-Za-z0-9_]{1,20}", i) and not re.fullmatch(r"F\d+", i)}
    out, n = {}, 1
    for i in ids:
        if i not in good and i not in out:
            while f"I{n}" in good:
                n += 1
            out[i], n = f"@I{n}@", n + 1
        elif i in good:
            out[i] = f"@{i}@"
    return out


def dumps(data: dict, *, title: str = "") -> str:
    """Дерево (формат GraphInput.from_dict + поля імпорту) → текст GEDCOM 5.5.1 (UTF-8)."""
    people = data.get("people") or []
    xref = _codes([str(p["id"]) for p in people])
    by_id = {str(p["id"]): p for p in people}
    fams: dict[tuple, dict] = {}

    def fam(h: str, w: str) -> dict:
        key = (h, w)
        if key not in fams:
            fams[key] = {"x": f"@F{len(fams) + 1}@", "husb": h, "wife": w, "kids": [], "kind": "current", "m": {}}
        return fams[key]

    def couple(a: str, b: str) -> tuple[str, str]:
        sa, sb = by_id.get(a, {}).get("sex"), by_id.get(b, {}).get("sex")
        if sa == "female" or sb == "male":
            return b, a
        return a, b

    for p in people:
        pid = str(p["id"])
        for s in p.get("spouses") or []:
            s = s if isinstance(s, dict) else {"id": s}
            o = str(s["id"])
            if o not in by_id:
                continue
            f = fam(*couple(pid, o))
            f["kind"] = s.get("type") or f["kind"]
            if s.get("date") or s.get("place"):
                f["m"] = s
    for p in people:
        pid = str(p["id"])
        ps = [q for q in p.get("parents") or [] if q in by_id]
        if not ps:
            continue
        h, w = couple(ps[0], ps[1]) if len(ps) == 2 else ((ps[0], "") if by_id[ps[0]].get("sex") != "female"
                                                           else ("", ps[0]))
        fam(h, w)["kids"].append(pid)

    out = ["0 HEAD", "1 SOUR RODYNA", "2 NAME rodyna", "1 GEDC", "2 VERS 5.5.1", "2 FORM LINEAGE-LINKED",
           "1 CHAR UTF-8"]
    t = _g(title or data.get("title"))
    if t:
        out.append(f"1 FILE {t}")
    fams_of: dict[str, list[str]] = {}
    famc_of: dict[str, str] = {}
    for f in fams.values():
        for x in (f["husb"], f["wife"]):
            if x:
                fams_of.setdefault(x, []).append(f["x"])
        for k in f["kids"]:
            famc_of[k] = f["x"]
    for p in people:
        pid = str(p["id"])
        given, surname = _g(p.get("given")), _g(p.get("surname"))
        if not given and not surname:
            given = _g(p.get("name"))
        out.append(f"0 {xref[pid]} INDI")
        out.append(f"1 NAME {given} /{surname}/".replace("  ", " "))
        if given:
            out.append(f"2 GIVN {given}")
        if surname:
            out.append(f"2 SURN {surname}")
        for m in p.get("married") or []:
            out.append(f"2 _MARNM {_g(m)}")
        for key, tag in (("nick", "NICK"), ("suffix", "NSFX")):
            if p.get(key):
                out.append(f"2 {tag} {_g(p[key])}")
        out.append("1 SEX " + {"male": "M", "female": "F"}.get(p.get("sex"), "U"))
        for key, tag in (("birth", "BIRT"), ("death", "DEAT"), ("burial", "BURI")):
            ev = p.get(key) or {}
            if not ev and not (key == "death" and p.get("deceased")):
                continue
            more = _details(ev)
            out.append(f"1 {tag}" + ("" if more else " Y"))
            out += more
        for ev in p.get("facts") or []:
            label = ev.get("type") or "Подія"
            tag, value = _TAG_OF.get(label, "EVEN"), _g(ev.get("value")).replace("@", "@@")
            out.append(f"1 {tag} {value}".rstrip())
            if tag == "EVEN":
                out.append(f"2 TYPE {_g(label)}")
            out += _details(ev)
        if p.get("note"):
            out += _long(1, "NOTE", p["note"])
        if p.get("url"):
            out.append(f"1 NOTE {_g(p['url'])}")
        out += records.to_gedcom(p)
        for fx in fams_of.get(pid, []):
            out.append(f"1 FAMS {fx}")
        if pid in famc_of:
            out.append(f"1 FAMC {famc_of[pid]}")
    for f in fams.values():
        out.append(f"0 {f['x']} FAM")
        if f["husb"]:
            out.append(f"1 HUSB {xref[f['husb']]}")
        if f["wife"]:
            out.append(f"1 WIFE {xref[f['wife']]}")
        if f["husb"] and f["wife"]:
            m = f["m"]
            d, place = _date_value(m), _g(m.get("place"))
            if f["kind"] in ("current", "ex"):
                out.append("1 MARR" + ("" if (d or place) else " Y"))
                if d:
                    out.append(f"2 DATE {d}")
                if place:
                    out.append(f"2 PLAC {place}")
            if f["kind"] == "ex":
                out += ["1 DIV", "2 DATE " + (m.get("divorce_gdate") or f"({_g(m['divorce_date'])})")] if m.get("divorce_date") else ["1 DIV Y"]
            elif f["kind"] in ("partner", "affair"):
                out.append("1 EVEN")
                out.append("2 TYPE " + ("Partners" if f["kind"] == "partner" else "Affair"))
        for k in f["kids"]:
            out.append(f"1 CHIL {xref[k]}")
    out.append("0 TRLR")
    return "\n".join(out) + "\n"
