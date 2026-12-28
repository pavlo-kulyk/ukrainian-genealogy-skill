#!/usr/bin/env python3
"""Створює дерево одним кроком зі слів користувача або доповнює створене раніше.

new_tree.py ТЕКА < люди.json                          нове дерево: ТЕКА/Дерево_ПРІЗВИЩЕ.html
new_tree.py ТЕКА --add Дерево_ПРІЗВИЩЕ < люди.json    додати людей або виправити тих, що є
--name НАЗВА   своя назва нового дерева; без неї – за прізвищем першої людини
--show         лише надрукувати, хто вже є в дереві (разом з --add)

На вході JSON. Обов'язкові лише id (латинські літери й цифри) та ім'я або прізвище; невідоме пропускай:
{"people": [
  {"id": "1", "given": "Іван", "surname": "Зразковий", "sex": "M", "birth": "01.05.1996", "birth_place": "Київ",
   "father": "2", "mother": "3"},
  {"id": "2", "given": "Петро", "surname": "Зразковий", "sex": "M", "birth": "бл. 1970"},
  {"id": "3", "given": "Олена", "surname": "Приклад", "married": "Зразкова", "sex": "F", "spouses": ["2"]}]}
surname – прізвище від народження (у жінки дівоче), married – після шлюбу. Ще можна: death, death_place, note,
source, grade, basis, records (список реквізитів книг, поля як у records.csv), а поруч із people –
"marriages": [{"husband": "2", "wife": "3", "date": "1990", "place": "Київ"}] і "remove": ["5"].
На картці дівоче прізвище стоїть у дужках, а невідоме позначено: «(ім'я ???)», «(прізвище: ???)». Сам у поля цього не вписуй.
По батькові пиши в given: «Галина Єгорівна». Якщо батька в дереві немає, програма сама додасть його картку (Єгор) і назве її
у fathers; прізвище – від дитини, у чоловічій формі. Прибраного батька вдруге не додає.
З --add наявна людина (той самий id або її код у дереві, як-от I2) отримує лише названі поля, порожнє значення стирає поле.

Зібране лежить у ТЕКА/Дані дерев/НАЗВА.json, попередній стан – поруч у НАЗВА.попередня.json.
Дерев, створених інакше, ця програма не змінює.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_gedcom as gedcom  # noqa: E402
from rodyna_tree import fathers  # noqa: E402
from rodyna_tree import records as refs  # noqa: E402

DATA = "Дані дерев"
MONTHS = gedcom.MON.split("|")
TEXT = ("given", "surname", "married", "sex", "birth", "birth_place", "death", "death_place", "grade", "basis", "source", "note",
        "father", "mother")
INNER = {"derived", "no_father"}       # службові поля: картка батька, виведена з по батькові, і відмова від неї
WORDS = {"бл": "ABT", "близько": "ABT", "приблизно": "ABT", "десь": "ABT", "до": "BEF", "після": "AFT"}


def date(value):
    """«01.05.1996», «1996-05-01», «05.1996», «бл. 1910», «1910-1912» – у форматі GEDCOM."""
    v = " ".join(str(value or "").split())
    if not v or gedcom.DATE.fullmatch(v):
        return v
    low = re.sub(r"\s*(року|рік|р\.?)$", "", v.lower())
    m = re.fullmatch(r"(\d{4})\s*[-\u2013]\s*(\d{4})", low)
    if m:
        return f"BET {m[1]} AND {m[2]}"
    m = re.fullmatch(r"([а-яіїєґ]+)\.?\s+(.+)", low)
    if m and m[1] in WORDS:
        return f"{WORDS[m[1]]} {date(m[2])}"
    m = re.fullmatch(r"(\d{4})-(\d\d?)-(\d\d?)", low)
    day, month, year = (m[3], m[2], m[1]) if m else (None, None, None)
    m = re.fullmatch(r"(?:(\d\d?)\.)?(\d\d?)\.(\d{4})", low)
    if m:
        day, month, year = m.groups()
    if re.fullmatch(r"\d{4}", low):
        return low
    try:
        datetime.date(int(year), int(month), int(day or 1))
    except (TypeError, ValueError):
        sys.exit(f"дата «{v}» незрозуміла; напиши ДД.ММ.РРРР, РРРР або «бл. РРРР»")
    return " ".join(x for x in (str(int(day)) if day else "", MONTHS[int(month) - 1], year) if x)


def code(value):
    """Код людини; I2 з дерева – це та сама людина 2."""
    v = str(value if value is not None else "").strip()
    return v[1:] if re.fullmatch(r"I\d+f*", v) else v


def another(old, raw):
    """Чи під наявним кодом прийшла інша людина: не збігаються ні ім'я, ні прізвище."""
    pairs = [(str(old.get(k) or "").lower().split(), str(raw.get(k) or "").lower().split()) for k in ("given", "surname")]
    return not old.get("derived") and all(a and b and a[0][:3] != b[0][:3] for a, b in pairs)


def merge(state, new):
    """Додати нове до того, що є. Повертає коди доданих і змінених."""
    people = {p["id"]: p for p in state["people"]}
    added, changed = [], []
    used = set(state.get("used") or [])      # коди видалених людей: вдруге їх не видаємо
    free = max([0] + [int(m[0]) for i in used | set(people) | {code(p.get("id")) for p in new.get("people") or []} if (m := re.match(r"\d+", i))]) + 1
    for raw in new.get("people") or []:
        i = code(raw.get("id"))
        if not i:
            sys.exit("у кожної людини має бути id")
        extra = set(raw) - {"id", "spouses", "records", *INNER, *TEXT}
        if extra:
            sys.exit(f"людина {i}: невідомі поля {', '.join(sorted(extra))}")
        if i in used and i not in people:
            sys.exit(f"код {i} належав людині, яку видалено, і вдруге не видається. Візьми новий, наприклад {free}.")
        if i in people and another(people[i], raw):
            was = f"{people[i]['given']} {people[i]['surname']}"
            sys.exit(f"код {i} уже має {was}. Для нової людини візьми інший, наприклад {free}; якщо це виправлення тієї самої, спершу зміни лише ім'я або лише прізвище.")
        (changed if i in people else added).append(i)
        p = people.setdefault(i, {"id": i})
        p.pop("derived", None)               # правлену картку далі не змінюємо
        for k in TEXT:
            if k in raw:
                v = str(raw[k] if raw[k] is not None else "").strip()
                p[k] = code(v) if k in ("father", "mother") else date(v) if k in ("birth", "death") else v
        if "spouses" in raw:
            p["spouses"] = [code(x) for x in raw["spouses"] or []]
        if "records" in raw:
            p["records"] = [{k: str(v or "").strip() for k, v in r.items()} for r in raw["records"] or []]
    gone = {code(x) for x in new.get("remove") or []}
    if gone - set(people):
        sys.exit(f"немає кого прибрати: {', '.join(sorted(gone - set(people)))}")
    state["used"] = sorted(used | gone)
    for p in people.values():
        for k in ("father", "mother"):
            if p.get(k) in gone:
                p[k] = ""
                if k == "father":
                    p["no_father"] = True
        p["spouses"] = [x for x in p.get("spouses") or [] if x not in gone]
    state["people"] = [p for i, p in people.items() if i not in gone]
    weddings = {(m["husband"], m["wife"]): m for m in state.get("marriages") or []}
    for m in new.get("marriages") or []:
        pair = code(m.get("husband")), code(m.get("wife"))
        weddings[pair] = {"husband": pair[0], "wife": pair[1], "date": date(m.get("date")), "place": str(m.get("place") or "").strip()}
    state["marriages"] = [m for pair, m in weddings.items() if not gone & set(pair)]
    return added, changed


def tables(state):
    """Рядки для make_gedcom.py: люди, родини, записи."""
    said = f"Розповідь користувача, {datetime.date.today():%d.%m.%Y}"
    sex = {p["id"]: (p.get("sex") or "").upper()[:1] for p in state["people"]}
    for p in state["people"]:
        for k, s in (("father", "M"), ("mother", "F")):
            if p.get(k) in sex and not sex[p[k]]:
                sex[p[k]] = s
    people = []
    for p in state["people"]:
        if not p.get("given") and not p.get("surname"):
            sys.exit(f"людина {p['id']}: немає ні імені, ні прізвища")
        p.setdefault("source", said)
        row = {k: p.get(k) or "" for k in TEXT}
        people.append({**row, "id": p["id"], "sex": {"Ч": "M", "Ж": "F"}.get(sex[p["id"]], sex[p["id"]]) or "U",
                       "grade": row["grade"] or "ЙМОВІРНО", "basis": row["basis"] or "зі слів", "source": row["source"] or said})
    sexes = {p["id"]: p["sex"] for p in people}
    families = {}

    def family(a, b):
        for x in (a, b):
            if x and x not in sexes:
                sys.exit(f"людини {x} немає в переліку")
        return families.setdefault((a, b), {"husband": a, "wife": b, "children": [], "marriage": "", "marriage_place": ""})
    for p in state["people"]:
        if p.get("father") or p.get("mother"):
            family(p.get("father") or "", p.get("mother") or "")["children"].append(p["id"])
    for m in state["marriages"]:
        family(m["husband"], m["wife"]).update(marriage=m["date"], marriage_place=m["place"])
    for p in state["people"]:
        for s in p.get("spouses") or []:
            if (p["id"], s) not in families and (s, p["id"]) not in families:
                family(*((s, p["id"]) if sexes[p["id"]] == "F" else (p["id"], s)))
    families = [{**f, "id": f"F{n}", "children": " ".join(f["children"])} for n, f in enumerate(families.values(), 1)]
    records = [{"person": p["id"], **dict.fromkeys(refs.KEYS, ""), **r} for p in state["people"] for r in p.get("records") or []]
    err = gedcom.check(people, families) + (gedcom.check_records(records, people) if records else [])
    seen = {p["id"]: [x for x in (p["father"], p["mother"]) if x] for p in people}
    for i in seen:                       # ніхто не може бути власним предком
        up, met = list(seen[i]), set()
        while up:
            x = up.pop()
            if x == i:
                err.append(f"людина {i} виходить власним предком")
                break
            if x not in met:
                met.add(x)
                up += seen.get(x, [])
    if err:
        sys.exit("\n".join(err))
    return people, families, records


def put(path, text):
    """Файл або старий, або вже повністю новий."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, path)


def plain(name):
    return re.sub(r"[^\w'-]+", "_", unicodedata.normalize("NFC", name).replace("\u2019", "'")).strip("_")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", type=Path)
    a.add_argument("--add", metavar="ДЕРЕВО")
    a.add_argument("--name")
    a.add_argument("--show", action="store_true")
    o = a.parse_args()
    if not o.folder.is_dir():
        sys.exit(f"теки {o.folder} немає")
    store = o.folder / DATA
    if o.add:
        name = plain(re.sub(r"\.html$", "", o.add))
        path = store / f"{name}.json"
        if not path.exists():
            sys.exit(f"Дерево «{name}» створено не цією програмою, змінювати його не можна.")
        state = json.loads(path.read_text("utf-8"))
        if o.show:
            print(json.dumps(state, ensure_ascii=False, indent=1))
            return
    else:
        state = {"people": [], "marriages": []}
    try:
        new = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except ValueError as e:
        sys.exit(f"на вході не JSON: {e}")
    if not isinstance(new, dict) or not (new.get("people") or o.add):
        sys.exit("немає людей: очікую {\"people\": [...]}")
    added, changed = merge(state, new)
    if not state["people"]:
        sys.exit("у дереві має лишитися хоч одна людина")
    derived, remarks = fathers.fill(state["people"], state["marriages"])
    people, families, records = tables(state)
    if not o.add:
        first = people[0]
        base = plain(o.name or f"Дерево {first['surname'] or first['given']}")
        name, n = base, 2
        while (o.folder / f"{name}.html").exists() or (store / f"{name}.json").exists():
            name, n = f"{base}_{n}", n + 1
        path = store / f"{name}.json"
    with tempfile.TemporaryDirectory() as tmp:       # спершу зібрати все, потім міняти файли користувача
        ged, html = Path(tmp) / "tree.ged", Path(tmp) / f"{name}.html"
        ged.write_text(gedcom.build(people, families, records), "utf-8")
        done = subprocess.run([sys.executable, str(HERE / "show_tree.py"), str(ged), str(html), "--birth-names", "--title", name.replace("_", " ")],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stderr.strip()[-800:] or "дерево не склалося")
        store.mkdir(exist_ok=True)
        if path.exists():
            put(path.with_name(f"{name}.попередня.json"), path.read_text("utf-8"))
        put(path, json.dumps(state, ensure_ascii=False, indent=1))
        put(o.folder / f"{name}.html", html.read_text("utf-8"))
    tree = lambda i: "I" + i  # noqa: E731
    names = [{"id": tree(p["id"]), "name": f"{p['given']} {p['surname']}".strip()} for p in people]
    print(json.dumps({"tree": f"{name}.html", "first": tree((added or changed or [people[0]["id"]])[0]), "added": len(added), "changed": len(changed),
                      "fathers": [n for n in names if n["id"][1:] in derived], **({"remarks": remarks} if remarks else {}),
                      "people": names}, ensure_ascii=False))


if __name__ == "__main__":
    main()
