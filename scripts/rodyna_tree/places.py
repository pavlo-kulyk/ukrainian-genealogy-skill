"""Де на карті місце, записане в дереві: «Приклад, Зразковий повіт» -> (50.4, 30.5).

Працює без інтернету за довідником GeoNames (places.tsv.gz, CC BY 4.0; збирає tools/build_map_data.py). Однакових назв
багато, тому шукаємо біля міста, за яким названо повіт чи район, – так годяться і старий, і новий поділ. Село, якого вже
немає, часто записане в довіднику іншою мовою: «Біла Церква» – «Белая Церковь». Якщо напевно сказати не можна, місце
має позначку ``approx``; не знайдене повертаємо як None, а не ставимо навмання. Файл копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import gzip
import math
import re
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

try:
    from .same_name import skeleton, words
except ImportError:
    from same_name import skeleton, words

NEAR, DISTRICT, REGION = 60, 95, 420            # км: пошук за схожістю, повіт або район, область або губернія
COUNTRIES = {k: cc for cc, names in {
    "UA": "Україна Украина Ukraine УРСР УССР", "RU": "Росія Россия Russia РРФСР РСФСР", "PL": "Польща Польша Poland Polska",
    "BY": "Білорусь Беларусь Belarus БРСР", "MD": "Молдова Moldova", "KZ": "Казахстан Kazakhstan", "LT": "Литва Lithuania",
    "RO": "Румунія Румыния Romania", "SK": "Словаччина Словакия Slovakia", "HU": "Угорщина Венгрия Hungary", "DE": "Німеччина Германия Germany",
    "US": "США USA", "CA": "Канада Canada", "FR": "Франція Франция France", "GB": "Англія Британія England", "IT": "Італія Италия Italy",
    "CZ": "Чехія Чехия Czechia", "AT": "Австрія Австрия Austria", "AR": "Аргентина Argentina", "BR": "Бразилія Бразилия Brazil",
    "LV": "Латвія Латвия Latvia", "EE": "Естонія Эстония Estonia", "GE": "Грузія Грузия Georgia", "AU": "Австралія Australia", "IL": "Ізраїль Israel"}.items()
    for k in (skeleton(n) for n in names.split())}
# назви, які не походять від міста або змінюють його: прикметник без «ський» -> місто
ODD = {skeleton(a): b for a, b in {
    "Волин": "Житомир", "Поділь": "Кам'янець-Подільський", "Подоль": "Кам'янець-Подільський", "Острозь": "Острог", "Острож": "Острог", "Ризь": "Рига",
    "Білоцерків": "Біла Церква", "Белоцерков": "Біла Церква", "Запорізь": "Запоріжжя", "Запорож": "Запоріжжя", "Закарпат": "Мукачево",
    "Симбір": "Сенгилей", "Симбир": "Сенгилей", "Таврій": "Мелітополь", "Таврич": "Мелітополь", "Бессараб": "Кишинів", "Катеринослав": "Дніпро",
    "Екатеринослав": "Дніпро", "Кіровоград": "Кропивницький", "Дніпропетров": "Дніпро", "Днепропетров": "Дніпро", "Крим": "Сімферополь",
    "Проскурів": "Хмельницький", "Новоград-Волин": "Звягель", "Буковин": "Чернівці", "Буковина": "Чернівці", "Галичина": "Львів", "Поділля": "Вінниця", "Волинь": "Луцьк", "Вятській": "Киров", "Вят": "Киров"}.items()}
_DISTRICT = re.compile(r"\b(повіт|пов|уезд|у|район|р-н|рн|powiat|raion|district|громада|волость|вол)\b\.?", re.I)
_REGION = re.compile(r"\b(область|обл|губернія|губерния|губ|край|воєводство|województwo|oblast|region|АРСР|АССР|республіка|республика|земля)\b\.?", re.I)
_KIND = re.compile(r"^\s*(?:село|селище міського типу|селище|селo|сільце|с-ще|смт|с|місто|містечко|м-ко|м|город|гор|г|хутір|хутор|х|деревня|дер|д|"
                   r"слобода(?=\s+[А-ЯІЇЄҐ])|посёлок|поселок|пос|пгт|станиця|станица|ст|village|city|town)(?:\.\s*|\s+)", re.I)


def km(a, b) -> float:
    x = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371 * math.hypot(x, math.radians(b[0] - a[0]))


@lru_cache(1)
def gazetteer() -> list[tuple]:
    """[(написання, широта, довгота, країна, людей, українська назва)]"""
    here = Path(__file__).parent
    file = next(p for p in (here / "data" / "places.tsv.gz", here / "places.tsv.gz") if p.exists())
    out = []
    for line in gzip.decompress(file.read_bytes()).decode("utf-8").split("\n"):
        k, lat, lon, cc, pop, name = line.split("\t")
        out.append((k, float(lat), float(lon), cc, int(pop or 0), name))
    return out


@lru_cache(1)
def _towns() -> list[tuple]:
    return [g for g in gazetteer() if g[4] >= 500]


@lru_cache(1)
def _grid() -> dict:
    out: dict = {}
    for g in gazetteer():
        out.setdefault((int(g[1]), int(g[2])), []).append(g)
    return out


def _around(hint):
    if not hint or hint[2] != DISTRICT:
        return gazetteer()
    a, b, grid = int(hint[0]), int(hint[1]), _grid()
    return [g for i in range(a - 1, a + 2) for j in range(b - 2, b + 3) for g in grid.get((i, j), [])]


def _key(text: str) -> str:
    return " ".join(skeleton(w) for w in words(text))


def _fold(key: str) -> str:
    return re.sub("[eio]", "e", key)                    # однакова основа для и, ы, е


def settlement(text: str) -> str:
    """Назва населеного пункту без слова «село» й без повіту: її пишемо на карті."""
    return parse(text)["name"]


def parse(text: str) -> dict:
    out = {"name": "", "districts": [], "regions": [], "cc": ""}
    rest = []
    for part in re.split(r"[,;]", re.sub(r"\([^)]*\)|\?", " ", text)):
        part = " ".join(part.split())
        if not part:
            continue
        if _key(part) in COUNTRIES:
            out["cc"] = COUNTRIES[_key(part)]
        elif _DISTRICT.search(part) and len(words(part)) > 1:
            out["districts"].append(_DISTRICT.sub(" ", part).strip())
        elif _REGION.search(part):
            out["regions"].append(_REGION.sub(" ", part).strip())
        else:
            rest.append(_KIND.sub("", part).strip())
    if rest:                                             # «село, місто» – перше; «Росія, область, село» – теж єдине, що лишилося
        out["name"] = rest[0]
        out["regions"] += [r for r in rest[1:] if r]
    return out


@lru_cache(4096)
def _capital(name: str, cc: str, around: tuple | None) -> tuple | None:
    """Місто, за яким названо повіт, район чи область: «Радомишльський» -> Радомишль."""
    word = words(name)[-1] if words(name) else ""
    s = skeleton(word)
    stem = re.sub(r"(sk|ck|zk)(a|e|i|ii|oe|oi|oho|ei)?$", lambda m: {"c": "c", "z": "z"}.get(m[1][0], ""), s)
    if stem in ODD or s in ODD:
        want, stems = _key(ODD.get(stem) or ODD[s]), []
    else:
        want, stems = stem, [stem]
        if stem != s:
            if stem[-1:] == "c":
                stems += [stem[:-1] + x for x in ("k", "ck", "h")]
            m = re.sub(r"(iv|ev|ov|in|en|an|i)$", "", stem)
            if len(m) > 3:
                stems.append(m)
    best = None
    for keys, lat, lon, land, pop, _ in _towns():
        if (cc and land != cc) or (around and km(around, (lat, lon)) > REGION):
            continue
        for k in keys.split("|"):
            if k == want:
                rank = 0
            elif stem != s and any(len(x) > 2 and k.startswith(x) and len(k) - len(x) < 4 for x in stems):
                rank = 1 if k.startswith(stem) else 2
            elif stem != s and pop > 20000 and _fold(k).startswith(_fold(stem)) and len(k) - len(stem) < 4:
                rank = 3                                 # «Ульянівська» – Ульяновск
            else:
                continue
            score = (rank, land != "UA", -pop)
            if best is None or score < best[0]:
                best = (score, (lat, lon))
    return best and best[1]


def _hint(p: dict) -> tuple | None:
    """(широта, довгота, радіус) – де шукати."""
    region = next((c for r in p["regions"] if (c := _capital(r, p["cc"], None))), None)
    for d in p["districts"]:
        c = _capital(d, p["cc"], region) or (_capital(d, p["cc"], None) if region else None)
        if c:
            return (*c, DISTRICT)
    return (*region, REGION) if region else None


def _one(p: dict, others: list[tuple]) -> tuple | None:
    """(широта, довгота, приблизно). ``others`` – уже знайдені місця дерева: серед однакових назв ближче до них."""
    want, hint = _key(p["name"]), _hint(p)
    if not want:
        return (*hint[:2], True) if hint and hint[2] == DISTRICT else None
    flat = _fold(want)
    same, alike, near = [], [], []
    for g in _around(hint):
        keys = g[0].split("|")
        if p["cc"] and g[3] != p["cc"]:
            continue
        far = km(hint, g[1:3]) if hint else 0
        if hint and far > hint[2]:
            continue
        if want in keys:
            same.append(g)
        elif hint and any(_fold(k) == flat for k in keys):
            alike.append(g)
        elif hint and hint[2] == DISTRICT:
            score = max(1 if flat in _fold(k).split() or _fold(k) in flat.split() else
                        SequenceMatcher(None, flat, _fold(k)).ratio() if k[:2] == want[:2] else 0 for k in keys)
            if score >= (.8 if far <= NEAR else .85):
                near.append((score, g))
    home = lambda g: min((km(o, g[1:3]) for o in others), default=0)      # noqa: E731
    for found, sure in ((same, True), (alike, True)):
        if not found:
            continue
        if hint and hint[2] == DISTRICT:
            g = min(found, key=lambda g: km(hint, g[1:3]))
            return g[1], g[2], km(hint, g[1:3]) > NEAR and len(found) > 1
        if len(found) == 1:
            g, known = found[0], hint or p["cc"] or found[0][4] >= 1000 or home(found[0]) < NEAR
            return (g[1], g[2], not known) if known or not others else None
        if hint:                                         # область: спершу те, що ближче до її центру
            found = [g for g in found if km(hint, g[1:3]) <= 160] or found
        top = max(found, key=lambda g: (g[4], -home(g)))
        if top[4] >= (1000 if hint else 20000):                              # «Київ», «Львів» – саме місто, а не хутір
            return top[1], top[2], False
        g = min(found, key=home)
        return (g[1], g[2], True) if others and (hint or home(g) < NEAR) else None
    if near:
        top = max(s for s, _ in near)
        g = min((g for s, g in near if s > top - .01), key=home)
        return g[1], g[2], True
    if p["regions"] and not p["districts"]:
        return (*r[:2], True) if (r := _one({**p, "regions": []}, others)) else None
    return (*hint[:2], True) if hint and hint[2] == DISTRICT else None


def locate(texts) -> dict[str, tuple | None]:
    """{запис: (широта, довгота, приблизно) або None}. Спершу – записи з повітом чи областю, за ними – голі назви."""
    parsed = {t: parse(t) for t in dict.fromkeys(texts) if t}
    weight = Counter(t for t in texts if t)
    out: dict[str, tuple | None] = {}
    for t in sorted(parsed, key=lambda t: (not parsed[t]["districts"], not parsed[t]["regions"], -weight[t], t)):
        out[t] = _one(parsed[t], [v[:2] for v in out.values() if v and not v[2]])
    known = [v[:2] for v in out.values() if v and not v[2]]     # непевні – ще раз, коли решту вже знайдено
    out.update({t: _one(parsed[t], known) for t, v in out.items() if not v or v[2]})
    return out
