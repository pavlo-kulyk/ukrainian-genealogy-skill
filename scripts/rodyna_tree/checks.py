#!/usr/bin/env python3
"""Перевірка записів людиною: відкриває дерева з теки й зберігає відмітки в SQLite поруч із ними.

    python3 checks.py ТЕКА [--open] [--port 18971]

Сторінка-файл сама в базу писати не може, тому її віддає ця маленька програма: лише на цьому комп'ютері
(127.0.0.1), без інтернету й без додаткових пакетів. Відмітки лежать у файлі ``перевірка.sqlite`` у тій самій теці –
одні на всі її дерева. Таблиця ``checks``: ключ запису (``records.check_keys``), стан ``ok`` (перевірено) або
``no`` (скасовано), час, а також ім'я, подія й посилання – щоб відмітку можна було впізнати, коли запис змінився.
Немає рядка – не перевірено.

До тих самих дерев можна під'єднати ШІ без API: сторінка /chat, код у tree_ai.py.

Цей файл разом із tree_ai.py, graph_check.js і graph_check.css копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import sys

if __name__ == "__main__":           # поруч у репозиторії лежить html.py – стандартні модулі мають іти першими
    sys.path.append(sys.path.pop(0))

import argparse
import json
import re
import sqlite3
import unicodedata
import urllib.request
import webbrowser
from contextlib import closing
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

try:
    from . import tree_ai
except ImportError:                                 # запущено як окремий файл
    import tree_ai

DB_NAME = "перевірка.sqlite"
PORT = 18971                     # та сама адреса щоразу; її ж називає graph_check.js
STATES = {"ok": "перевірено", "no": "скасовано"}
_KEY = re.compile(r"[0-9a-f]{20}")
_CELL = re.compile(r'data-check="([0-9a-f]{20})"')
_SCHEMA = """CREATE TABLE IF NOT EXISTS checks (
    key TEXT PRIMARY KEY, state TEXT NOT NULL CHECK (state IN ('ok', 'no')), updated_at TEXT NOT NULL,
    person TEXT NOT NULL DEFAULT '', event TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '')"""


def _nfc(name: str) -> str:
    """Mac може записати «й» і «ї» у назві файлу двома знаками."""
    return unicodedata.normalize("NFC", name)


class Store:
    def __init__(self, folder: Path):
        self.folder = Path(folder).resolve()
        self.path = self.folder / DB_NAME
        with closing(self._open()) as db, db:
            db.execute(_SCHEMA)

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def states(self) -> dict[str, str]:
        with closing(self._open()) as db:
            return {r["key"]: r["state"] for r in db.execute("SELECT key, state FROM checks")}

    def save(self, key: str, state: str, person: str = "", event: str = "", url: str = "") -> None:
        if not _KEY.fullmatch(key) or state not in ("", *STATES):
            raise ValueError("невідомий запис або стан")
        url = url if re.match(r"https?://", url, re.I) else ""
        with closing(self._open()) as db, db:
            if not state:
                db.execute("DELETE FROM checks WHERE key = ?", (key,))
                return
            db.execute("INSERT OR REPLACE INTO checks (key, state, updated_at, person, event, url) VALUES (?,?,?,?,?,?)",
                       (key, state, datetime.now().isoformat(timespec="seconds"), person[:300], event[:500], url[:2000]))

    def pages(self) -> dict[str, list[str]]:
        """Дерева теки: {ім'я файлу: ключі всіх записів}. У щойно створеному дереві записів ще немає."""
        found = {}
        for p in sorted(self.folder.glob("*.html")):
            text = p.read_text("utf-8", "replace")
            keys = _CELL.findall(text)
            if keys or '<tr data-person="' in text:
                found[p.name] = keys
        return found

    def lost(self, pages: dict[str, list[str]]) -> list[dict]:
        """Відмітки, чийого запису немає вже в жодному дереві (його змінили або прибрали)."""
        known = {k for keys in pages.values() for k in keys}
        with closing(self._open()) as db:
            return [dict(r) for r in db.execute("SELECT * FROM checks ORDER BY person, event") if r["key"] not in known]


def index_html(store: Store) -> str:
    pages, states = store.pages(), store.states()
    rows = []
    for name, keys in pages.items():
        ok, no = (sum(states.get(k) == s for k in keys) for s in STATES)
        rows.append(f'<li><a href="/{quote(name)}">{escape(name[:-5].replace("_", " "))}</a>'
                    f"<br><small>{f'записів {len(keys)}, перевірено {ok}, скасовано {no}' if keys else 'архівних записів ще немає'}</small></li>")
    lost = "".join(
        f"<li>{escape(r['person'])} – {escape(r['event'])}: {STATES[r['state']]}"
        + (f' (<a href="{escape(r["url"], quote=True)}" target="_blank" rel="noopener noreferrer">запис</a>)' if r["url"] else "")
        + "</li>" for r in store.lost(pages))
    if lost:
        lost = ("<h2>Відмітки без запису</h2><p>Ці записи змінилися або зникли з дерев після вашої перевірки. "
                f"Перегляньте їх ще раз.</p><ul>{lost}</ul>")
    return ('<!doctype html><html lang="uk"><meta charset="utf-8"><title>Перевірка дерев</title>'
            '<meta name="viewport" content="width=device-width, initial-scale=1"><style>'
            "body{font:16px/1.5 -apple-system,BlinkMacSystemFont,sans-serif;max-width:720px;margin:32px auto;padding:0 16px;color:#0f172a;"
            "background:linear-gradient(180deg,#e6ecf5 0%,#ebe8f4 30%,#f5e9ec 58%,#f6f0e4 80%,#e6f0ea 100%) fixed}"
            "li{margin:10px 0}a{color:#0f766e}small{color:#475569}</style>"
            f"<h1>Перевірка дерев</h1><ul>{''.join(rows) or '<li>У цій теці ще немає дерев.</li>'}</ul>{lost}{tree_ai.SCRIPT}</html>")


class Handler(BaseHTTPRequestHandler):
    store: Store
    desk: tree_ai.Desk

    def _send(self, code: int, body: str | bytes, kind: str = "application/json") -> None:
        body = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _own(self) -> bool:
        """Лише власні сторінки: чужий сайт у браузері не має ні читати дерево, ні ставити відмітки."""
        port = self.server.server_address[1]
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
        if host in hosts and origin in (None, f"http://{host}"):
            return True
        self._send(403, '{"error": "чужа адреса"}')
        return False

    def do_GET(self) -> None:
        if not self._own():
            return
        path = unquote(urlsplit(self.path).path)
        if path == "/":
            self._send(200, index_html(self.store), "text/html")
        elif path == "/api/checks":
            self._send(200, json.dumps({"folder": str(self.store.folder), "checks": self.store.states()}, ensure_ascii=False))
        elif path == "/api/ai":
            query = parse_qs(urlsplit(self.path).query)
            tree, person = (query.get(k, [""])[0] for k in ("tree", "person"))
            self._send(200, json.dumps(self.desk.poll(_nfc(tree), person), ensure_ascii=False))
        elif path == "/api/chat":
            query = parse_qs(urlsplit(self.path).query)
            after, chat = (query.get(k, [""])[0] for k in ("after", "chat"))
            self._send(200, json.dumps(self.desk.talk(int(after) if after.isdecimal() else 0, _nfc(chat)), ensure_ascii=False))
        elif path == "/chat":
            self._send(200, tree_ai.chat_html(), "text/html")
        elif path.startswith("/chat-image/"):
            image = self.desk.image(path.removeprefix("/chat-image/"))
            if image:
                self._send(200, image.read_bytes(), tree_ai.IMAGE_KINDS[image.suffix[1:]])
            else:
                self._send(404, '{"error": "немає такого зображення"}')
        else:       # лише дерева просто з теки, жодних інших файлів
            page = next((p for p in self.store.folder.glob("*.html") if _nfc(p.name) == _nfc(path[1:])), None)
            if page:
                self._send(200, page.read_bytes(), "text/html")
            else:
                self._send(404, '{"error": "немає такої сторінки"}')

    def do_POST(self) -> None:
        if not self._own():
            return
        size = int(self.headers.get("Content-Length") or 0)
        kind = self.headers.get("Content-Type", "").split(";")[0].strip()
        if self.path == "/api/chat/image":
            return self._image(size)
        limit = {"/api/checks": 20_000, "/api/ai": 200_000, "/api/chat": 200_000}.get(self.path, 0)
        if kind != "application/json" or not 0 < size <= limit:
            self.close_connection = True
            self._send(400, '{"error": "неправильний запит"}')
            return
        try:
            data = json.loads(self.rfile.read(size))
            if self.path == "/api/chat" and not self.headers.get("Origin"):
                self._send(403, '{"error": "від імені користувача пише лише сторінка чату"}')
                return
            if self.path != "/api/checks":
                try:
                    if self.path == "/api/chat":
                        done = self.desk.show(str(data["show"]), int(data["n"])) if "show" in data else self.desk.write(
                            str(data["text"]), list(data.get("images") or []),
                            _nfc(str(data["chat"])) if "chat" in data else None)
                    else:
                        done = self.desk.call(str(data["tool"]), dict(data.get("args") or {}), str(data.get("who") or "ШІ")[:40])
                except tree_ai.Problem as e:
                    done = {"error": str(e)}
                self._send(200, json.dumps(done, ensure_ascii=False))
                return
            self.store.save(*(str(data.get(k) or "") for k in ("key", "state", "person", "event", "url")))
        except (ValueError, AttributeError, KeyError, TypeError):
            self._send(400, '{"error": "неправильний запит"}')
        except sqlite3.Error as e:
            self._send(500, json.dumps({"error": str(e)}, ensure_ascii=False))
        else:
            self._send(200, '{"ok": true}')

    def _image(self, size: int) -> None:
        """Зображення додає лише сторінка чату; саме повідомлення з ним надходить окремо."""
        if not self.headers.get("Origin") or not 0 < size <= tree_ai.IMAGE_LIMIT:
            self.close_connection = True
            self._send(400, '{"error": "зображення завелике або порожнє"}')
            return
        try:
            done = self.desk.save_image(self.rfile.read(size))
        except tree_ai.Problem as e:
            done = {"error": str(e)}
        except OSError as e:
            done = {"error": f"не вдалося зберегти: {e.strerror}"}
        self._send(200, json.dumps(done, ensure_ascii=False))

    def log_message(self, *args) -> None:
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(folder: Path, port: int = PORT) -> Server:
    store = Store(folder)
    return Server(("127.0.0.1", port), type("H", (Handler,), {"store": store, "desk": tree_ai.Desk(store)}))


def running(folder: Path, port: int) -> bool:
    """Чи на цьому порту вже працює перевірка саме цієї теки."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/checks", timeout=2) as r:
            return json.load(r).get("folder") == str(Path(folder).resolve())
    except (OSError, ValueError, AttributeError):
        return False


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", type=Path)
    a.add_argument("--port", type=int, default=PORT)
    a.add_argument("--open", action="store_true", help="відкрити перелік дерев у браузері")
    o = a.parse_args()
    if not o.folder.is_dir():
        sys.exit(f"теки {o.folder} немає")
    url = f"http://127.0.0.1:{o.port}/"
    try:
        server = serve(o.folder, o.port)
    except OSError:
        if not running(o.folder, o.port):
            sys.exit(f"порт {o.port} зайнятий іншою програмою; вибери інший: --port {o.port + 1}")
        print(f"Перевірка вже працює: {url}")
        if o.open:
            webbrowser.open(url)
        return
    print(f"Дерева: {url}\nЧат із ШІ: {url}chat\nВідмітки: {server.RequestHandlerClass.store.path}\n"
          "Не закривайте це вікно, поки перевіряєте. Зупинити: Ctrl+C.", flush=True)
    if o.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
