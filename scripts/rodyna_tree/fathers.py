"""Картка батька з по батькові: «Валентина Федорівна Мельханова» – її батько Федір Мельханов.

``father_name`` – ім'я батька з по батькові, ``fill`` – додати відсутніх батьків до переліку людей.
Прізвище батька – прізвище дитини від народження в чоловічій формі; якщо воно невідоме, лишається порожнім.
Файл копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import re
import unicodedata

_SUFFIX = re.compile(r"(.{2,}?)(йович|ович|євич|евич|ївна|івна|овна|євна|евна)")
_FEMALE = re.compile(r"(вна|ична|інічна)$")
# по батькові, які не розкладаються на ім'я й закінчення
_WHOLE = {
    "ілліч": "Ілля", "іллівна": "Ілля", "ільївна": "Ілля", "ильич": "Ілля", "ильинична": "Ілля",
    "кузьмич": "Кузьма", "кузьминична": "Кузьма", "лукич": "Лука", "лукинична": "Лука", "хомич": "Хома", "фомич": "Хома",
    "фоминична": "Хома", "савич": "Сава", "саввич": "Сава", "савична": "Сава", "микитич": "Микита", "никитич": "Микита", "никитична": "Микита",
    "яремич": "Ярема", "яківна": "Яків", "львович": "Лев", "львівна": "Лев", "львовна": "Лев",
}
# основа без закінчення -> ім'я; решту імен правило складає саме (Богданівна -> Богдан, Сергійович -> Сергій)
_STEMS = {
    "петр": "Петро", "дмитр": "Дмитро", "дмитрі": "Дмитро", "дмитри": "Дмитро", "павл": "Павло", "михайл": "Михайло", "данил": "Данило",
    "кирил": "Кирило", "кирилл": "Кирило", "гаврил": "Гаврило", "самійл": "Самійло", "марк": "Марко", "ониськ": "Онисько", "грицьк": "Грицько",
    "федор": "Федір", "сидор": "Сидір", "прокоп": "Прокіп", "яков": "Яків", "яковл": "Яків", "тимош": "Тиміш", "нестер": "Нестор",
    "григор": "Григорій", "терент": "Терентій", "порфир": "Порфирій", "леонт": "Леонтій", "валер": "Валерій", "анатол": "Анатолій",
    "васил": "Василь", "василь": "Василь", "ігорь": "Ігор", "игор": "Ігор", "игорь": "Ігор",
    "микола": "Микола", "микол": "Микола", "ярем": "Ярема", "микит": "Микита", "никит": "Микита", "сав": "Сава", "лук": "Лука",
    "хом": "Хома", "кузьм": "Кузьма", "ілл": "Ілля",
    # російські написання: у документах радянського часу
    "владимир": "Володимир", "никола": "Микола", "николае": "Микола", "алексе": "Олексій", "александр": "Олександр", "иван": "Іван",
    "андре": "Андрій", "серге": "Сергій", "евгень": "Євген", "евген": "Євген", "виктор": "Віктор", "филипп": "Пилип", "ефим": "Юхим",
    "игнать": "Ігнат", "игнат": "Ігнат", "константин": "Костянтин", "семен": "Семен", "афанась": "Панас", "виталь": "Віталій",
    "архип": "Архип", "никифор": "Никифор", "антон": "Антон", "леонид": "Леонід", "архипп": "Архип", "тимофе": "Тимофій", "матве": "Матвій",
}
# прізвища-іменники на -ина: у чоловіка вони такі самі
_NOUNS = {"билина", "година", "горобина", "деревина", "долина", "дубина", "калина", "княжина", "кропивина", "людина", "малина", "машина",
          "перина", "скотина", "тростина", "хмарина", "шаблина", "ялина", "ярина"}


def _plain(text: str) -> str:
    return re.sub("[\u2019\u02bc\u2018`]", "'", unicodedata.normalize("NFC", text or "")).strip()


def father_name(patronymic: str) -> str:
    """Ім'я батька українською; порожньо, якщо слово не схоже на по батькові."""
    word = _plain(patronymic).lower()
    if word in _WHOLE:
        return _WHOLE[word]
    m = _SUFFIX.fullmatch(word)
    if not m or not re.fullmatch(r"[а-яіїєґ']+", word):
        return ""
    stem, end = m.groups()
    if stem in _STEMS:
        return _STEMS[stem]
    if stem[-1] == "ь" and end in ("евич", "евна"):         # Григорьевич, Юрьевна
        name = _STEMS.get(stem[:-1]) or stem[:-1] + "ій"
    elif stem[-1] in "еи" and end in ("евич", "евна"):      # Мойсеевич
        name = stem[:-1] + "ій"
    elif end in ("йович", "ївна", "євич", "євна"):          # Сергійович, Сергіївна
        name = stem + "й"
    else:
        name = stem
    return name[0].upper() + name[1:]


def patronymic(given: str) -> str:
    """По батькові з поля імені: «Галина Єгорівна» -> «Єгорівна»."""
    words = re.sub(r"\([^)]*\)", " ", _plain(given)).split()
    return next((w for w in reversed(words) if father_name(w)), "")


def sex_of(word: str) -> str:
    return "F" if _FEMALE.search(_plain(word).lower()) else "M" if word else ""


def masculinize_surname(surname: str) -> str:
    """Прізвище в чоловічій формі: Мусатова -> Мусатов, Ковальська -> Ковальський; Іваненко лишається як є."""
    if not surname:
        return surname
    s = surname.strip()
    for female, male in (("ська", "ський"), ("зька", "зький"), ("цька", "цький"), ("єва", "єв"), ("ьова", "ьов"), ("ова", "ов"),
                         ("ева", "ев"), ("їна", "їн"), ("іна", "ін"), ("ина", "ин")):
        if s.lower().endswith(female):
            return s[: -len(female)] + male
    return s


def _surname(child: dict, sex: str, men: set[str]) -> str:
    s = (child.get("surname") or "").strip()
    if sex != "F" or s in men or s.lower() in _NOUNS:
        return s
    return masculinize_surname(s)


def fill(people: list[dict], marriages: list[dict] = ()) -> tuple[list[str], list[str]]:
    """Додати до people батьків, яких називає по батькові. Повертає коди нових карток і зауваження.

    Людина – словник з id, given, surname, sex, father, mother, spouses. Виведена картка має поле derived (код дитини) і
    код «код дитини + f». Поки її не правили, вона йде за дитиною: виправили по батькові – зміниться ім'я, указали
    справжнього батька – вона зникне. Батька, якого прибрали, вдруге не додає (no_father у дитини).
    """
    by = {p["id"]: p for p in people}
    linked = {x for p in people for x in p.get("spouses") or []} | {x for m in marriages for x in (m["husband"], m["wife"])}
    men = {(p.get("surname") or "").strip() for p in people if (p.get("sex") or "").upper()[:1] in ("M", "Ч") and not p.get("derived")} - {""}

    def describe(card: dict, child: dict) -> bool:
        word = patronymic(child.get("given") or "")
        if not word:
            return False
        surname = _surname(child, (child.get("sex") or "").upper()[:1].replace("Ж", "F").replace("Ч", "M") or sex_of(word), men)
        card.update(given=father_name(word), surname=surname, sex="M", derived=child["id"],
                    note=f"Ім'я виведено з по батькові: {child['given']}." + (" Прізвище – за прізвищем дитини." if surname else ""))
        return True

    for card in [p for p in people if p.get("derived")]:
        kids = [p for p in people if p.get("father") == card["id"]]
        used = card["id"] in linked or card.get("father") or card.get("mother")
        child = next((p for p in kids if p["id"] == card["derived"]), kids[0] if kids else None)
        if not (child and describe(card, child)) and not used:
            for p in kids:
                p["father"] = ""
            people.remove(card)
            del by[card["id"]]

    added, remarks = [], []
    for p in list(people):
        word = patronymic(p.get("given") or "")
        if not word:
            continue
        name = father_name(word)
        father = by.get(p.get("father") or "")
        if father:
            first = (father.get("given") or "").split()
            if not first:
                father["given"] = name
            elif _plain(first[0]).lower() != name.lower():
                remarks.append(f"{p['given']}: по батькові вказує на ім'я {name}, а батько в дереві – {first[0]}")
            continue
        if p.get("father") or p.get("no_father"):
            continue
        mother = p.get("mother")
        near = {q.get("father") for q in people if mother and q.get("mother") == mother}        # батько братів і сестер, чоловік матері
        near |= {m["husband"] for m in marriages if mother and m["wife"] == mother}
        near |= {q["id"] for q in people if mother and mother in (q.get("spouses") or [])}
        near |= set(by.get(mother, {}).get("spouses") or [])
        same = [i for i in sorted(near - {None, "", p["id"]}) if i in by and _plain(by[i].get("given") or "").lower().split()[:1] == [name.lower()]]
        if len(same) == 1:
            p["father"] = same[0]
            continue
        card = {"id": p["id"] + "f"}
        while card["id"] in by:
            card["id"] += "f"
        describe(card, p)
        people.append(card)
        by[card["id"]] = card
        p["father"] = card["id"]
        added.append(card["id"])
    return added, remarks
