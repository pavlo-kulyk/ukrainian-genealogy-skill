"""Реквізити записів: у якій саме книзі знайдено подію і посилання на її зображення.

Поле особи ``records`` – список словників. Усі значення – рядки, порожніх полів немає:

* ``event`` – подія («Народження», «Шлюб», «Сповідний розпис 1841»); ``book`` – книга, село, рік;
* ``archive``, ``fond``, ``opys``, ``sprava``, ``page`` (аркуш або сторінка), ``number`` (№ запису);
* ``film``, ``frame`` – плівка й кадр FamilySearch або номер скану;
* ``basis`` – «оригінал» (прочитано саму сторінку) або «індекс» (лише розшифровка);
* ``url`` – де відкрити зображення; береться лише адреса http(s).

У GEDCOM запис – джерело особи: ``1 SOUR <усе одним рядком>``, а окремі поля – у власних тегах (``2 _FOND 127``).
Інші програми покажуть рядок, а rodyna прочитає поля. Чужі джерела (без ``_EVT``) не переносяться.

Цей файл копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import hashlib
import re
from html import escape

FIELDS = (("event", "_EVT", "Подія"), ("book", "_BOOK", "Книга"), ("archive", "_ARCH", "Архів"),
          ("fond", "_FOND", "Фонд"), ("opys", "_OPYS", "Опис"), ("sprava", "_SPR", "Справа"),
          ("page", "_PAGE", "Аркуш, стор."), ("number", "_NUM", "№ запису"), ("film", "_FILM", "Плівка"),
          ("frame", "_FRAME", "Кадр"), ("basis", "_BASIS", "Прочитано"), ("url", "_URL", "Посилання"))
KEYS = tuple(k for k, _, _ in FIELDS)
_WEB = re.compile(r"https?://[^\s<>\"']+$", re.I)


def clean(record: dict) -> dict:
    """Лише відомі непорожні поля; адреса, що не веде на сторінку в мережі, відкидається."""
    out = {k: " ".join(str(record.get(k) or "").split()) for k in KEYS}
    if not _WEB.match(out["url"]):
        out["url"] = ""
    return {k: v for k, v in out.items() if v}


def of(person: dict) -> list[dict]:
    return [r for r in (clean(x) for x in person.get("records") or [] if isinstance(x, dict)) if r]


def label(r: dict) -> str:
    """Посилання на джерело одним рядком, як його пишуть у профілі людини."""
    words = (("archive", "{}"), ("fond", "ф. {}"), ("opys", "оп. {}"), ("sprava", "спр. {}"), ("page", "арк. (стор.) {}"),
             ("number", "запис № {}"), ("film", "плівка {}"), ("frame", "кадр {}"))
    place = ", ".join(w.format(r[k]) for k, w in words if r.get(k))
    return "; ".join(x for x in (r.get("event"), r.get("book"), place, r.get("basis"), r.get("url")) if x)


def from_gedcom(indi) -> list[dict]:
    """Записи з джерел особи (``indi`` – вузол INDI з gedcom_import)."""
    out = []
    for s in indi.all("SOUR"):
        if s.first("_EVT") is not None:
            r = clean({k: s.text(tag) for k, tag, _ in FIELDS})
            if r:
                out.append(r)
    return out


def to_gedcom(person: dict) -> list[str]:
    out = []
    for r in of(person):
        out.append("1 SOUR " + label(r).replace("@", "@@"))
        out += [f"2 {tag} {r[k]}" for k, tag, _ in FIELDS if r.get(k)]
        if not r.get("event"):
            out.append("2 _EVT")
    return out


# ---------------------------------------------------------------------------
# таблиця на сторінці
# ---------------------------------------------------------------------------

COLUMNS = tuple((k, title) for k, _, title in FIELDS if k != "url")
_PICTURE = '<path d="M3 5h18v14H3z"/><circle cx="8.5" cy="10" r="1.6"/><path d="m4 18 5-5 3 3 4-5 5 6"/>'
_PAGE = '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>'


def is_image(url: str) -> bool:
    """Чи відкриє посилання відразу зображення (на FamilySearch сторінки індексу мають код 1:1)."""
    return "/ark:/61903/1:1:" not in url


def link_html(r: dict) -> str:
    url = r.get("url")
    if not url:
        return ""
    tip = "Відкрити зображення сторінки" if is_image(url) else "Відкрити запис в індексі, звідти – зображення"
    return (f'<a class="ft-rec-link" href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"'
            f' title="{tip}" aria-label="{tip}"><svg viewBox="0 0 24 24" width="20" height="20" fill="none"'
            f' stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">'
            f'{_PICTURE if is_image(url) else _PAGE}</svg></a>')


def check_keys(people: list[dict]) -> dict[str, list[str]]:
    """Ключі, за якими зберігаються відмітки перевірки (checks.py): {код особи: ключ кожного її запису}.

    Ключ – з імені, події й посилання (без посилання – з реквізитів), а не з коду особи: після перебудови дерева
    коди можуть зсунутися, і відмітка дісталася б іншій людині. Тезок з одного документа розрізняють роки, а
    якщо й вони однакові – код. ``key_name`` – написання імені, з яким ключі вже були, коли на картці воно змінилося. Змінилося посилання чи подія – запис треба перевірити знову."""
    def digest(*parts) -> str:
        return hashlib.sha256("\x1f".join(str(x or "") for x in parts).encode("utf-8")).hexdigest()[:20]

    levels = []
    for extra in ((), ("years",), ("years", "id")):
        keys, owners = {}, {}
        for p in people:
            keys[p.get("id")] = [
                digest(p.get("key_name") or p.get("name"), r.get("event"), *([r["url"]] if r.get("url") else [r.get(k) for k in KEYS[1:-2]]),
                       *(p.get(k) for k in extra)) for r in of(p)]
            for key in keys[p.get("id")]:
                owners.setdefault(key, set()).add(p.get("id"))
        levels.append((keys, owners))
    out = {}
    for p in people:
        i = p.get("id")
        out[i] = [next((keys[i][n] for keys, owners in levels if len(owners[keys[i][n]]) == 1), levels[-1][0][i][n])
                  for n in range(len(levels[0][0][i]))]
    return out


def head_html(people: list[dict]) -> str:
    """Заголовки додаткових стовпців; порожньо, якщо в жодної людини реквізитів немає."""
    if not any(of(p) for p in people):
        return ""
    return "<th>Перевірка</th><th>Запис</th>" + "".join(f"<th>{t}</th>" for _, t in COLUMNS)


def rows_html(person_cells: list[tuple[str, str]], person: dict, wide: bool, after: list[tuple[str, str]] = (),
              keys: list[str] = ()) -> str:
    """Рядки таблиці про людину: ``person_cells`` – (атрибути, вміст) спільних клітинок, далі рядок на
    кожен запис; ``after`` – спільні клітинки після реквізитів (довга примітка, щоб не відсувала їх за край).
    ``keys`` – ключі відміток перевірки (``check_keys``), кнопки в клітинку ставить graph_check.js.
    ``data-person`` – за ним кнопка над деревом знаходить рядок вибраної людини (graph_pick.js)."""
    row = f'<tr data-person="{escape(str(person["id"]), quote=True)}">' if person.get("id") else "<tr>"
    recs = of(person) if wide else []
    span = f' rowspan="{len(recs)}"' if len(recs) > 1 else ""
    first, last = ("".join(f"<td{attrs}{span}>{body}</td>" for attrs, body in cells) for cells in (person_cells, after))
    if not wide:
        return f"{row}{first}{last}</tr>"
    blank = "<td></td>" * (len(COLUMNS) + 2)
    checks = [f'<td class="ft-check" data-check="{k}"></td>' for k in keys] or ["<td></td>"] * len(recs)
    lines = [f"{check}<td>{link_html(r)}</td>" + "".join(f'<td class="small ft-{k}">{escape(r.get(k, ""))}</td>' for k, _ in COLUMNS)
             for check, r in zip(checks, recs)] or [blank]
    return "".join(f"{row}{first if n == 0 else ''}{line}{last if n == 0 else ''}</tr>" for n, line in enumerate(lines))


CSS = """
.ft-rec-link { display: inline-flex; padding: 5px; border: 1px solid #cbd5e1; border-radius: 6px; color: #0f766e; background: #fff; }
.ft-rec-link:hover, .ft-rec-link:focus-visible { background: #0f766e; color: #fff; }
.ft-people--records td, .ft-people--records th { padding: 7px 8px; min-width: 48px; }
.ft-people--records th { vertical-align: bottom; }
.ft-people--records .ft-who, .ft-people--records th:first-child { min-width: 130px; max-width: 190px; }
.ft-people--records .ft-who, .ft-people--records th:first-child { position: sticky; left: 0; z-index: 1; background: #fff; box-shadow: 1px 0 0 #e2e8f0; }
.ft-people--records td.ft-event { min-width: 120px; }
.ft-people--records td.ft-book { min-width: 150px; }
.ft-people--records td.ft-note { min-width: 340px; }
"""
