"""Розкладка v4 пакета rodyna: дерево від головної особи – її родина «віялом», без перетинів гілок.

Правила й заміри – ``docs/RODYNA_LAYOUT.md``. Коротко:

1. **Пара** – чоловік ліворуч, жінка праворуч, між ними коротка лінія посередині висоти карток.
   Кілька шлюбів: у чоловіка дружини праворуч від нього в порядку шлюбів, у жінки чоловіки
   ліворуч; лінія до другої й наступних дружин іде на тій самій висоті далі, а діти такого шлюбу
   звисають з низу картки цієї дружини (цього чоловіка).
2. **Діти** – рядком нижче, за роком народження; пара стоїть по центру над дітьми (середина між
   першою й останньою дитиною).
3. **Предки головної особи** – «віялом»: лінія батька ліворуч, лінія матері праворуч. Брати й
   сестри предків стоять назовні: по батьковій лінії – ліворуч від предка, по материній – праворуч.
4. **Одна дитина в предків** – над дитиною стоїть той із батьків, хто ближче до середини:
   бабуся по батькові над батьком, дід по матері над матір'ю; далі вгору так само.
5. **Лінії** – від середини лінії пари вниз до шини над дітьми; кінці шини заокруглені вниз до
   крайніх дітей, вертикаль, що заходить у шину збоку, теж заокруглена.
6. **Видно лише родину головної особи** (``visible_people``): прямих предків, рідних братів і сестер,
   дядьків і тіток з усіма їхніми нащадками, усіх нащадків і подружжя кожного з них. Родина
   подружжя (його батьки, брати й сестри, інші шлюби) – «інше дерево»: її сховано, на картці, за
   якою вона прилягає, – значок «+N» з переліком (``hidden_count`` / ``hidden_title``). Тому гілки
   не перетинаються. У переліку «Усі особи» сторінки приховані лишаються.
7. **Копія картки**: якщо обоє одружених мають свою родину в дереві (сестра батька й брат матері),
   справжня картка одного стоїть з його батьками, а біля подружжя – копія ``<id>_1`` (клас
   ``ft-ghost``), від неї – шлюб і спільні діти.
8. **Рівні ліній** (``_tracks``): шини різних родин, що заходять одна над одну, стоять на різній
   висоті, тож не зливаються; проміжок між рядками ширшає лише там, де це потрібно.

Старі версії (v1–v3, ``graph._layout_graph``) цей модуль не змінює й не використовує.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import replace

from . import compact
from .nodes import Tree

COUPLE_GAP = 32         # між подружжям
SIB_GAP = 52            # між сусідніми родинами в рядку
ROW_GAP = 96            # між поколіннями; шина «батьки → діти» – посередині
RADIUS = 24             # заокруглення ліній
ARC_STEPS = 4           # заокруглення – ламаною: полотно малює лише відрізки
EXTRA_DROP = 14         # лінія до подружжя подружжя (колишня дружина та її новий чоловік) – нижче
TRACK_GAP = 22          # між горизонталями різних родин в одному проміжку, якщо вони заходять одна над одну
TRACK_GAP_MIN = 8       # не щільніше, коли рівнів дуже багато
TRACKS_MAX = 260        # на стільки пікселів (не більше, поки щільність дозволяє) ширшає проміжок
TRACK_SIDE = 12         # ближче цього кінці двох горизонталей на одній висоті зливаються в одну
UP_LIMIT = 5            # стільки поколінь предків видно завжди; давніші – якщо лінії не переплутаються

_YEAR = re.compile(r"(\d{4})")


def _birth_year(years: str) -> int | None:
    s = (years or "").strip()
    if not s or s.startswith("†"):
        return None
    m = _YEAR.search(s)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------------------
# кого видно: решту сховано, на картці – значок «+N»
# ---------------------------------------------------------------------------


def visible_people(idx, focus: str, nodes: set[str], older: str = "all",
                   closed: frozenset = frozenset()) -> set[str]:
    """Хто видно в дереві з головною особою focus:

    * предки – лише прямі (інших шлюбів предків не видно). Давніші за UP_LIMIT поколінь – за ``older``:
      «all» – усі; «apart» – крім гілок, що сходяться з уже видимими (шлюби між родичами); «none» – жодного.
      ``closed`` – предки на межі UP_LIMIT, вище від яких не йти;
    * рідні брати й сестри головної особи (діти тієї самої пари батьків) і рідні брати й сестри
      батьків (дядьки й тітки) – з усіма нащадками; братів і сестер дідів уже не видно;
    * усі нащадки головної особи;
    * подружжя кожного видимого кровного родича (крім предків – у них лише другий предок).

    Не видно родини подружжя (його батьків, братів і сестер, інших шлюбів) – це «інше дерево»."""
    par = lambda p: [q for q in idx.parents.get(p, []) if q in nodes]
    kids = lambda p: [c for c in idx.children.get(p, []) if c in nodes]
    out = {focus}
    frontier = [focus]
    level = 0

    def joins(p: str, ps: list[str]) -> bool:
        """Чи пов'язані батьки ps з уже видимими людьми ще якось, крім дитини p."""
        return any(q in out or any(r in out for r in par(q)) or any(c in out and c != p for c in kids(q))
                   or any(s in out for s in idx.spouses.get(q, {})) for q in ps)

    while frontier and (level < UP_LIMIT or older != "none"):
        nxt = []
        for p in frontier:
            ps = par(p)
            if level >= UP_LIMIT and older == "apart" and joins(p, ps):
                continue
            if level == UP_LIMIT and p in closed:
                continue
            for q in ps:
                if q not in out:
                    out.add(q)
                    nxt.append(q)
        frontier = nxt
        level += 1
    ancestors = out - {focus}

    def full_siblings(pid: str) -> list[str]:
        ps = set(par(pid))
        if not ps:
            return []
        common = set.intersection(*(set(kids(p)) for p in ps))
        return sorted(c for c in common if set(par(c)) == ps and c != pid)

    roots = full_siblings(focus) + [s for p in par(focus) for s in full_siblings(p)]
    stack = [focus] + roots
    out.update(roots)
    while stack:
        for c in kids(stack.pop()):
            if c not in out:
                out.add(c)
                stack.append(c)
    blood = set(out)
    for p in sorted(blood - ancestors):
        for s in idx.spouses.get(p, {}):
            if s in nodes:
                out.add(s)
    return out


def hidden_notes(idx, visible: set[str], nodes: set[str]) -> dict[str, tuple[int, str]]:
    """Для видимої картки: скільки людей сховано за нею (уся прихована гілка, що до неї
    прилягає) і підказка: хто саме прилягає (батько, дружина…)."""
    g = idx.g
    words = {"P": ("батько", "мати", "батько/мати"), "C": ("син", "дочка", "дитина"),
             "S": ("чоловік", "дружина", "чоловік/дружина")}

    def word(kind, pid):
        m, f, u = words[kind]
        sx = idx.sex(pid)
        return m if sx == "male" else f if sx == "female" else u

    def links(pid):
        for q in idx.parents.get(pid, []):
            yield q, "P"
        for c in idx.children.get(pid, []):
            yield c, "C"
        for s in idx.spouses.get(pid, {}):
            yield s, "S"

    out = {}
    for pid in sorted(visible):
        direct = [(q, k) for q, k in links(pid) if q in nodes and q not in visible]
        if not direct:
            continue
        seen, stack = set(), [q for q, _ in direct]
        while stack:
            q = stack.pop()
            if q in seen:
                continue
            seen.add(q)
            stack.extend(r for r, _ in links(q) if r in nodes and r not in visible and r not in seen)
        names = "; ".join(f"{g.people[q].name or 'невідомо'} – {word(k, q)}" for q, k in direct)
        more = len(seen) - len(direct)
        title = f"Сховано іншу гілку ({len(seen)}): {names}" + (f"; і ще {more}" if more > 0 else "")
        out[pid] = (len(seen), title)
    return out


# ---------------------------------------------------------------------------
# порядок у рядках
# ---------------------------------------------------------------------------


class _Order:
    """Порядок карток у рядках за правилами v4: покоління → список блоків зліва направо
    (блок – картки впритул: пара або одна особа)."""

    def __init__(self, tree: Tree, idx, focus: str) -> None:
        self.idx = idx
        self.focus = focus
        self.gen = {c.node_id: c.generation for c in tree.graph_cards}
        ordered = sorted(tree.graph_cards, key=lambda c: (c.generation, c.x_order))
        self.rank = {c.node_id: i for i, c in enumerate(ordered)}
        self.nodes = set(self.gen)
        self.by = {pid: _birth_year(idx.g.people[pid].years) for pid in self.nodes}
        self.rows: dict[int, list[list[str]]] = defaultdict(list)
        self.placed: set[str] = set()
        self.far: dict[frozenset, str] = {}     # шлюб не впритул → з чиєї картки звисають діти
        self.extra: set[frozenset] = set()      # подружжя подружжя – лінія нижче
        self.cursor: dict[tuple, list[str]] = {}
        self.host: dict[int, list[str]] = {}    # блок, приставлений до чужого (родина подружжя), → той блок
        self.main: dict[int, str] = {}          # блок пари → особа, за чиїми батьками він стоїть у рядку
        # копії (id «<особа>_1»): подружжя, що має власну родину в дереві, стоїть
        # справжньою карткою з батьками, а біля чоловіка/дружини – копія; діти пари звисають від копії
        self.ghost_of: dict[str, str] = {}
        self.ghost_pair: dict[str, str] = {}     # копія → з ким у парі
        self.ancestors = self._up(focus)
        fp = [p for p in self.parents(focus) if self.sex(p) == "male"]
        self.paternal = ({fp[0]} | self._up(fp[0])) if fp else set()

    # ---- довідкове ---------------------------------------------------------------------------------
    def _up(self, pid: str) -> set[str]:
        out, stack = set(), [pid]
        while stack:
            for p in self.idx.parents.get(stack.pop(), []):
                if p in self.nodes and p not in out:
                    out.add(p)
                    stack.append(p)
        return out

    def sex(self, pid: str) -> str:
        return self.idx.sex(self.ghost_of.get(pid, pid))

    def parents(self, pid: str) -> list[str]:
        if pid in getattr(self, "ghost_of", {}):
            return []                          # у копії батьків немає: вони – біля справжньої картки
        return [p for p in self.idx.parents.get(pid, []) if p in self.nodes]

    def spouses(self, pid: str) -> list[str]:
        """Подружжя того самого покоління в порядку даних (перший шлюб – перший)."""
        if pid in getattr(self, "ghost_of", {}):
            return []
        return [s for s in self.idx.spouses.get(pid, {}) if s in self.nodes and self.gen.get(s) == self.gen.get(pid)]

    def children(self, pid: str) -> list[str]:
        return [c for c in self.idx.children.get(pid, []) if c in self.nodes]

    def real(self, pid: str) -> str:
        return self.ghost_of.get(pid, pid)

    def needs_ghost(self, pid: str, s: str) -> bool:
        """Подружжя s має власну родину в дереві (батьки видно), особа pid – теж, і це не пара предків:
        справжня картка s стане в рідній родині, біля pid – копія (так гілки не перетинаються)."""
        if s in self.ancestors and pid in self.ancestors:
            return False
        if pid == self.focus or s == self.focus:
            return False
        return bool(self.parents(s)) and bool(self.parents(pid))

    def kid_key(self, kid: str):
        return (self.by[kid] is None, self.by[kid] or 0, self.rank[kid])

    def left_of(self, a: str, b: str) -> bool:
        """Чи стоїть a ліворуч від b у парі: чоловік ліворуч, жінка праворуч."""
        sa, sb = self.sex(a), self.sex(b)
        if sa == "female" and sb != "female":
            return False
        if sb == "female" and sa != "female":
            return True
        if sa == "male" and sb != "male":
            return True
        if sb == "male" and sa != "male":
            return False
        return self.rank[a] <= self.rank[b]

    # ---- блоки особи -------------------------------------------------------------------------------
    def unit(self, pid: str) -> list[list[str]]:
        """Особа з подружжям, зліва направо: [[чоловік, дружина 1], [дружина 2], …] або
        [[чоловік 2], [чоловік 1, жінка]]. Подружжя подружжя – окремим блоком на краю, лінія нижче."""
        self.placed.add(pid)
        sps = []
        for s in self.spouses(pid):
            if s in self.placed:
                continue
            if self.needs_ghost(pid, s):
                g = f"{s}_1"
                self.ghost_of[g] = s
                self.ghost_pair[g] = pid
                self.gen[g] = self.gen[s]
                self.rank[g] = self.rank[s]
                self.by[g] = self.by[s]
                sps.append(g)
                continue
            sps.append(s)
        self.placed.update(x for x in sps if x not in self.ghost_of)
        right = [s for s in sps if self.left_of(pid, s)]
        left = [s for s in sps if not self.left_of(pid, s)]
        ext_r, ext_l = [], []
        for side, ext in ((right, ext_r), (left, ext_l)):
            for s in side:
                for t in self.spouses(s):
                    if t not in self.placed:
                        self.placed.add(t)
                        ext.append(t)
                        self.extra.add(frozenset((s, t)))
                        self.far[frozenset((s, t))] = t
        core = ([left[0]] if left else []) + [pid] + ([right[0]] if right else [])
        blocks = [[t] for t in reversed(ext_l)] + [[s] for s in reversed(left[1:])] + [core] \
            + [[s] for s in right[1:]] + [[t] for t in ext_r]
        for s in left[1:] + right[1:]:
            self.far[frozenset((pid, s))] = s
        self.main[id(core)] = pid
        return blocks

    def groups(self, blocks: list[list[str]], skip: str | None = None) -> list[list[str]]:
        """Діти людей блоків – групами зліва направо (за місцем пари), у групі – за роком народження."""
        members = [p for b in blocks for p in b]
        mset = {self.real(p): p for p in members}      # справжня особа → картка в блоці (або її копія)
        pos = {p: i for i, p in enumerate(members)}
        out: dict[float, list[str]] = defaultdict(list)
        seen: set[str] = set()
        for p in members:
            if p in self.ghost_of:
                continue                                # діти копії – разом із дітьми її пари
            for c in self.children(p):
                if c in seen or c == skip or c in self.placed:
                    continue
                ps = [mset[q] for q in self.parents(c) if q in mset]
                seen.add(c)
                key = sum(pos[q] for q in ps) / len(ps)
                fars = [q for q in ps if frozenset(ps) in self.far and self.far[frozenset(ps)] == q]
                if fars:
                    key = pos[fars[0]]
                out[key].append(c)
        return [sorted(out[k], key=self.kid_key) for k in sorted(out)]

    def emit(self, blocks: list[list[str]], gen: int) -> None:
        self.rows[gen].extend(blocks)

    def insert(self, blocks: list[list[str]], gen: int, *, after: list[str] | None = None,
               before: list[str] | None = None) -> None:
        row = self.rows[gen]
        if after is not None and after in row:
            key = tuple(after)
            cur = self.cursor.get(key)
            i = row.index(cur) + 1 if cur is not None and cur in row else row.index(after) + 1
            row[i:i] = blocks
            self.cursor[key] = blocks[-1]
        elif before is not None and before in row:
            i = row.index(before)
            row[i:i] = blocks
        else:
            row.extend(blocks)

    # ---- нащадки -----------------------------------------------------------------------------------
    def row_keys(self, g: int) -> list[float]:
        """Місце кожного блоку рядка за його батьками: середній номер блоків батьків у рядку вище.
        Приставлений блок (родина подружжя, наступні дружини) – як той, до кого приставлено;
        без батьків у дереві – як сусід ліворуч."""
        row = self.rows[g]
        where = {}
        for j, ub in enumerate(self.rows.get(g - 1, [])):
            for q in ub:
                where[q] = j
        own: list[float | None] = []
        for b in row:
            who = [self.main[id(b)]] if id(b) in self.main else b
            vals = [where[q] for p in who for q in self.parents(p) if q in where]
            if not vals:
                vals = [where[q] for p in b for q in self.parents(p) if q in where]
            own.append(sum(vals) / len(vals) if vals else None)
        pos = {id(b): i for i, b in enumerate(row)}
        keys: list[float] = []
        for i, b in enumerate(row):
            h = self.host.get(id(b))
            if h is not None and id(h) in pos and own[pos[id(h)]] is not None:
                keys.append(own[pos[id(h)]])
            elif own[i] is not None and h is None:
                keys.append(own[i])
            else:
                keys.append(keys[-1] if keys else -1.0)
        return keys

    def insert_by_parents(self, blocks: list[list[str]], pid: str) -> None:
        """Блоки дитини – у рядку одразу за тими, чиї батьки стоять лівіше або там само."""
        g = self.gen[pid]
        row = self.rows[g]
        upper = self.rows.get(g - 1, [])
        vals = [j for q in self.parents(pid) for j, ub in enumerate(upper) if q in ub]
        if not vals:
            row.extend(blocks)
            return
        mine = sum(vals) / len(vals)
        pos = 0
        for i, k in enumerate(self.row_keys(g)):
            if k <= mine + 1e-9:
                pos = i + 1
        row[pos:pos] = blocks
        for b in blocks[1:]:
            self.host[id(b)] = blocks[0]

    def place_desc(self, pid: str) -> None:
        """Особа з подружжям і всіма нащадками; кожна дитина стає в рядку за місцем своїх батьків."""
        if pid in self.placed:
            return
        blocks = self.unit(pid)
        self.insert_by_parents(blocks, pid)
        self.inlaws(blocks, pid)
        for grp in self.groups(blocks):
            for c in grp:
                self.place_desc(c)

    def inlaws(self, blocks: list[list[str]], pid: str) -> None:
        """Родина подружжя (батьки, брати й сестри) – рядком вище над ним і поруч з ним, на його боці."""
        members = [p for b in blocks for p in b]
        for s in members:
            if s == pid:
                continue
            ps = [p for p in self.parents(s) if p not in self.placed]
            if not ps or any(p in self.ancestors for p in ps):
                continue                            # предки головної особи – у «віялі», не тут
            on_left = members.index(s) < members.index(pid)
            h = next((p for p in ps if self.sex(p) == "male"), None)
            par = self.couple_unit(h, next((p for p in ps if p != h), None))
            own = [b for b in self.rows[self.gen[pid] - 1] if any(p in b for p in self.parents(pid))]
            if own:
                if on_left:
                    self.insert(par, self.gen[s] - 1, before=own[0])
                else:
                    self.insert(par, self.gen[s] - 1, after=own[-1])
            else:
                self.emit(par, self.gen[s] - 1)
            own_block = next(b for b in self.rows[self.gen[s]] if s in b)
            host = next(b for b in self.rows[self.gen[s]] if pid in b)
            for grp in self.groups(par, skip=s):
                for c in grp:
                    if c in self.placed:
                        continue
                    sub = self.unit(c)
                    if on_left:
                        self.insert(sub, self.gen[c], before=own_block)
                    else:
                        self.insert(sub, self.gen[c], after=own_block)
                    for b in sub:
                        self.host[id(b)] = host        # брати й сестри подружжя тримаються біля нього
                    for g2 in self.groups(sub):
                        for k in g2:
                            self.place_desc(k)

    # ---- «віяло» предків головної особи ----------------------------------------------------------
    def parent_pair(self, pid: str) -> tuple[str | None, str | None]:
        ps = [p for p in self.parents(pid) if p not in self.placed]
        h = next((p for p in ps if self.sex(p) == "male"), None)
        w = next((p for p in ps if p != h), None)
        return h, w

    def couple_unit(self, h: str | None, w: str | None) -> list[list[str]]:
        """Пара батьків: перший блок – саме ця пара (навіть якщо шлюбу в даних немає)."""
        first = h or w
        if first is None:
            return []
        blocks = self.unit(first)
        other = w if (h and w) else None
        if other and not any(other in b for b in blocks):
            self.placed.add(other)
            core = next(b for b in blocks if first in b)
            core.insert(core.index(first) + 1, other)
        return blocks

    def _ancestor_once(self, d: str) -> bool:
        """Запобіжник від кола предків (особа – сама собі предок): кожного предка обходимо лише раз.
        Дані чистить integrity.clean, але розкладка не має падати й на зіпсованих."""
        seen = self.__dict__.setdefault("_ancestors_seen", set())
        if d in seen:
            return False
        seen.add(d)
        return True

    def emit_left(self, d: str) -> None:
        """Родина предка d по батьковій лінії – ліворуч від d (самого d ставить той, хто викликав)."""
        if not self._ancestor_once(d):
            return
        h, w = self.parent_pair(d)
        if not (h or w):
            return
        if h:
            self.emit_left(h)
        if w:
            self.emit_left(w)
        blocks = self.couple_unit(h, w)
        self.emit(blocks, self.gen[h or w])
        for grp in self.groups(blocks, skip=d):
            for c in grp:
                self.place_desc(c)

    def emit_right(self, d: str) -> None:
        """Родина предка d по материній лінії – праворуч від d."""
        if not self._ancestor_once(d):
            return
        h, w = self.parent_pair(d)
        if not (h or w):
            return
        blocks = self.couple_unit(h, w)
        self.emit(blocks, self.gen[h or w])
        for grp in self.groups(blocks, skip=d):
            for c in grp:
                self.place_desc(c)
        if h:
            self.emit_right(h)
        if w:
            self.emit_right(w)

    def build(self) -> dict[int, list[list[str]]]:
        f = self.focus
        father, mother = self.parent_pair(f)
        if father or mother:
            if father:
                self.emit_left(father)
            blocks = self.couple_unit(father, mother)
            self.emit(blocks, self.gen[father or mother])
            for grp in self.groups(blocks):
                for c in grp:
                    self.place_desc(c)
            if mother:
                self.emit_right(mother)
        else:
            self.place_desc(f)
        for pid in sorted(self.nodes - self.placed, key=lambda n: (self.gen[n], self.rank[n])):
            if pid not in self.placed:
                self._place_rest(pid)
        return self.rows

    def _place_rest(self, pid: str) -> None:
        """Хто не підпав під правила (батько свата тощо): над своїми дітьми, під своїми батьками
        або біля подружжя – там, де в сусідньому рядку стоять ті, з ким він зв'язаний."""
        blocks = self.unit(pid)
        g = self.gen[pid]
        members = [p for b in blocks for p in b]
        below = {}
        for j, b in enumerate(self.rows.get(g + 1, [])):
            for q in b:
                below[q] = j
        kids = [below[c] for p in members for c in self.children(p) if c in below]
        if kids:
            mine = sum(kids) / len(kids)
            row = self.rows[g]
            keys = []
            for b in row:
                v = [below[c] for p in b for c in self.children(p) if c in below]
                keys.append(sum(v) / len(v) if v else (keys[-1] if keys else -1.0))
            pos = 0
            for i, k in enumerate(keys):
                if k <= mine + 1e-9:
                    pos = i + 1
            row[pos:pos] = blocks
            for b in blocks[1:]:
                self.host[id(b)] = blocks[0]
        elif any(q in self.placed for q in self.parents(pid)):
            self.insert_by_parents(blocks, pid)
        else:
            row = self.rows[g]
            near = next((i for i, b in enumerate(row) if set(b) & {t for p in members for t in self.idx.spouses.get(p, {})}), None)
            if near is None:
                row.extend(blocks)
            else:
                row[near + 1:near + 1] = blocks
                for b in blocks:
                    self.host[id(b)] = row[near]
        for grp in self.groups(blocks):
            for c in grp:
                self.place_desc(c)


def copy_card(base, node_id: str, where: str):
    """Копія картки base з id node_id; where – де ще є ця особа («ще раз – з батьками»)."""
    from dataclasses import replace

    note = f"Копія: ця особа є в дереві {where}"
    extra = dict(base.person.extra)
    extra["card_note"] = f"{note}. {extra['card_note']}" if extra.get("card_note") else note
    return replace(base, role="intermediate", css_role=(base.css_role + " ft-ghost").strip(), node_id=node_id,
                   person=replace(base.person, extra=extra))


def _with_ghosts(tree: Tree, order: "_Order") -> Tree:
    """Копії карток: картка-копія біля чоловіка/дружини, шлюб і спільні діти –
    від копії; справжня картка лишається з батьками й іншими шлюбами."""
    from dataclasses import replace

    by_id = {c.node_id: c for c in tree.graph_cards}
    cards = list(tree.graph_cards)
    swap: dict[frozenset, str] = {}
    for g, real in order.ghost_of.items():
        cards.append(copy_card(by_id[real], g, "ще раз – з батьками"))
        swap[frozenset((real, order.ghost_pair[g]))] = g
    parents: dict[str, set] = defaultdict(set)
    for e in tree.graph_edges:
        if e.edge_type == "parent_child":
            parents[e.to_id].add(e.from_id)
    edges = []
    for e in tree.graph_edges:
        if e.edge_type == "spouse" and frozenset((e.from_id, e.to_id)) in swap:
            g = swap[frozenset((e.from_id, e.to_id))]
            real = order.ghost_of[g]
            edges.append(replace(e, from_id=g if e.from_id == real else e.from_id, to_id=g if e.to_id == real else e.to_id))
            continue
        if e.edge_type == "parent_child":
            pair = frozenset(parents[e.to_id])
            if pair in swap and order.ghost_of[swap[pair]] == e.from_id:
                edges.append(replace(e, from_id=swap[pair]))
                continue
        edges.append(e)
    return Tree(title=tree.title, layout_mode=tree.layout_mode, graph_cards=cards, graph_edges=edges)


# ---------------------------------------------------------------------------
# координати
# ---------------------------------------------------------------------------


def _pav(desired: list[float], widths: list[float], gaps: list[float]) -> list[float]:
    """Ліві краї блоків у заданому порядку без накладань, якомога ближче до бажаних центрів
    (ізотонічна регресія; gaps[i] – найменший проміжок перед блоком i)."""
    offsets, acc = [], 0.0
    for i, w in enumerate(widths):
        if i:
            acc += gaps[i]
        offsets.append(acc + w / 2)
        acc += w
    ys = [d - o for d, o in zip(desired, offsets)]
    stack: list[list[float]] = []
    for y in ys:
        stack.append([y, 1.0, 1])
        while len(stack) > 1 and stack[-2][0] / stack[-2][1] > stack[-1][0] / stack[-1][1]:
            s2, w2, c2 = stack.pop()
            stack[-1][0] += s2
            stack[-1][1] += w2
            stack[-1][2] += c2
    fitted: list[float] = []
    for s_, w_, c_ in stack:
        fitted.extend([s_ / w_] * c_)
    return [f + o - w / 2 for f, o, w in zip(fitted, offsets, widths)]


def layout(tree: Tree, idx, focus: str, *, show_all: set[str] | None = None) -> dict:
    """Полотно від головної особи; show_all – особи для режиму «показати всіх» (``layout_all``)."""
    all_ids = {c.node_id for c in tree.graph_cards}
    if show_all is not None:
        from . import layout_all
        shown = (show_all & all_ids) | {focus}
        part = Tree(title=tree.title, layout_mode=tree.layout_mode,
                    graph_cards=[c for c in tree.graph_cards if c.node_id in shown], graph_edges=[])
        graph = layout_all.layout(part, idx, focus, hidden_notes(idx, shown, all_ids))
        graph["hidden"] = sorted(all_ids - shown)
        return graph
    # Усі предки, скільки їх є. Якщо через шлюби між родичами ліній перетинається більше, ніж без давніших
    # за UP_LIMIT поколінь, – сховати за «+N» лише гілки, що сходяться; як і цього замало – перевірити
    # давніші гілки по одній і лишити ті, від яких перетинів не більшає.
    def attempt(older: str, closed=frozenset()):
        shown = visible_people(idx, focus, all_ids, older, closed)
        return shown, _layout_shown(tree, idx, focus, shown, all_ids)

    base_shown, base = attempt("none")
    if visible_people(idx, focus, all_ids) == base_shown:
        return base
    for older in ("all", "apart"):
        graph = attempt(older)[1]
        if graph["crossings"] <= base["crossings"]:
            return graph
    edge = _ancestors_at(idx, focus, all_ids, UP_LIMIT)
    best, closed = base, frozenset(edge)
    for p in edge:
        graph = attempt("apart", closed - {p})[1]
        if graph["crossings"] <= best["crossings"]:
            best, closed = graph, closed - {p}
    return best


def _ancestors_at(idx, focus: str, nodes: set[str], level: int) -> list[str]:
    """Предки рівно на стільки поколінь вище (за найкоротшим шляхом), у яких є батьки."""
    seen, row = {focus}, [focus]
    for _ in range(level):
        row = [q for p in row for q in idx.parents.get(p, []) if q in nodes and q not in seen and not seen.add(q)]
    return [p for p in row if any(q in nodes for q in idx.parents.get(p, []))]


def _layout_shown(tree: Tree, idx, focus: str, shown: set[str], all_ids: set[str]) -> dict:
    """Полотно, на якому стоять саме ці особи."""
    from .nodes import GraphEdge
    from .graph import _generations

    notes = hidden_notes(idx, shown, all_ids)
    cards = [replace(c) for c in tree.graph_cards if c.node_id in shown]
    edges = [e for e in tree.graph_edges if e.from_id in shown and e.to_id in shown]
    gen = _generations(idx, focus, shown)
    if any(gen.get(c.node_id, c.generation) != c.generation for c in cards):
        # Покоління – лише за видимою родиною: сховані гілки (батьки дружини, пов'язані з іншою видимою
        # гілкою) не мають опускати чи піднімати картку відносно подружжя. Шлюбні лінії – заново, бо
        # build_graph не проводить їх між різними поколіннями.
        rank = {c.node_id: c.x_order for c in cards}
        for c in cards:
            c.generation = gen.get(c.node_id, c.generation)
        spouse_edges, seen = [], set()
        for pid in sorted(shown):
            for sid, kind in idx.spouses.get(pid, {}).items():
                key = frozenset((pid, sid))
                if sid in shown and key not in seen and gen.get(sid) == gen.get(pid):
                    seen.add(key)
                    a, b = sorted((pid, sid))
                    spouse_edges.append(GraphEdge(from_id=a, to_id=b, edge_type="spouse", link_type=kind))
        edges = [e for e in edges if e.edge_type != "spouse"] + spouse_edges
        edges.sort(key=lambda e: (e.edge_type, rank.get(e.from_id, 0), rank.get(e.to_id, 0)))
    tree = Tree(title=tree.title, layout_mode=tree.layout_mode, graph_cards=cards, graph_edges=edges)
    order = _Order(tree, idx, focus)
    rows = order.build()
    if order.ghost_of:
        tree = _with_ghosts(tree, order)
    graph = draw(tree, order, rows, notes)
    graph["hidden"] = sorted(all_ids - shown)
    return graph


def draw(tree: Tree, order, rows: dict[int, list[list[str]]], notes: dict) -> dict:
    """Координати карток і лінії за готовим порядком у рядках."""
    from .render import GRAPH_CARD_H, GRAPH_CARD_W, GRAPH_PAD_X, GRAPH_PAD_Y, _graph_card_dict
    from .graph import _row_crossings

    W, H = GRAPH_CARD_W, GRAPH_CARD_H
    gens = sorted(g for g in rows if rows[g])
    parents: dict[str, list[str]] = defaultdict(list)
    for e in tree.graph_edges:
        if e.edge_type == "parent_child":
            parents[e.to_id].append(e.from_id)
    kids: dict[frozenset, list[str]] = defaultdict(list)
    for c, ps in parents.items():
        kids[frozenset(ps)].append(c)
    spouse_pairs = {frozenset((e.from_id, e.to_id)) for e in tree.graph_edges if e.edge_type == "spouse"}

    where: dict[str, tuple[int, int]] = {}
    for g in gens:
        for bi, b in enumerate(rows[g]):
            for p in b:
                where[p] = (g, bi)

    def width(b):
        return len(b) * W + (len(b) - 1) * COUPLE_GAP

    def gaps(row):
        out = [0.0]
        for a, b in zip(row, row[1:]):
            linked = any(frozenset((p, q)) in spouse_pairs for p in a for q in b)
            out.append(COUPLE_GAP if linked else SIB_GAP)
        return out

    row_gaps = {g: gaps(rows[g]) for g in gens}
    x: dict[str, float] = {}          # центр картки

    def place(g, desired):
        row = rows[g]
        lefts = _pav(desired, [width(b) for b in row], row_gaps[g])
        for b, left in zip(row, lefts):
            for i, p in enumerate(b):
                x[p] = left + i * (W + COUPLE_GAP) + W / 2

    def drop_x(ps: frozenset) -> float:
        """Звідки йде вертикаль до дітей: середина лінії пари або картка «далекого» подружжя."""
        ps_ = [p for p in ps if p in x]
        if len(ps_) == 1:
            return x[ps_[0]]
        far = order.far.get(frozenset(ps_))
        if far:
            return x[far]
        return sum(x[p] for p in ps_) / len(ps_)

    # предки з однією дитиною (теж предком): над дитиною – той із батьків, що ближче до середини
    single: dict[frozenset, str] = {}
    for ps, ks in kids.items():
        if len(ps) == 2 and len(ks) == 1 and ks[0] in order.ancestors and ps <= order.ancestors:
            single[ps] = ks[0]

    def inner_parent(ps: frozenset, d: str, spot: dict[str, int]) -> str:
        h, w = sorted(ps, key=spot.get)
        dg, dbi = where[d]
        blk = rows[dg][dbi]
        if len(blk) > 1:
            left_member = blk.index(d) < len(blk) - 1
        else:
            left_member = d in order.paternal
        return w if left_member else h

    # усе полотно розв'язуємо одразу (compact.py): прохід за проходом широкі родини не сходилися
    # й роз'їжджалися – діти однієї пари опинялися за тисячі пікселів одне від одного
    blocks = [b for g in gens for b in rows[g]]
    at: dict[str, tuple[int, float]] = {}                 # особа → (номер блоку, зсув від його центру)
    for n, b in enumerate(blocks):
        for i, p in enumerate(b):
            at[p] = (n, i * (W + COUPLE_GAP) + W / 2 - width(b) / 2)

    def expr(*parts: tuple[str, float]) -> tuple[dict[int, float], float]:
        coef: dict[int, float] = defaultdict(float)
        const = 0.0
        for p, k in parts:
            coef[at[p][0]] += k
            const += k * at[p][1]
        return {n: k for n, k in coef.items() if k}, const

    def drop(ps: frozenset, k: float) -> list[tuple[str, float]]:
        """Те саме, що drop_x, – як сума місць карток."""
        ps_ = sorted(p for p in ps if p in at)
        far = order.far.get(frozenset(ps_)) if len(ps_) > 1 else None
        return [(far, k)] if far else [(p, k / len(ps_)) for p in ps_]

    centers, pulls = [], []
    spot = {p: i for g in gens for i, p in enumerate(p for b in rows[g] for p in b)}
    for ps, ks in kids.items():
        ks = sorted((k for k in ks if k in at), key=spot.get)
        if not ks or not any(p in at for p in ps):
            continue
        if ps in single and all(p in at for p in ps):
            centers.append(expr((ks[0], 1.0), (inner_parent(ps, ks[0], spot), -1.0)))
            continue
        # батьки, що стоять нарізно (шлюб між родичами), не центруються: середина між ними – на чужому місці
        if len({at[p][0] for p, _ in drop(ps, 1.0)}) == 1:
            centers.append(expr((ks[0], 0.5), (ks[-1], 0.5), *drop(ps, -1.0)))
        pulls += [(*expr((k, 1.0), *drop(ps, -1.0)), 1 / len(ks)) for k in ks]
    # друга й наступні дружини – біля чоловіка
    for pair in sorted(spouse_pairs, key=sorted):
        a, b = sorted(pair)
        if a in at and b in at and at[a][0] != at[b][0]:
            pulls.append((*expr((a, 1.0), (b, -1.0)), 1.0))
    middles = iter(compact.solve([[width(b) for b in rows[g]] for g in gens], [row_gaps[g] for g in gens],
                                 centers, pulls))
    for g in gens:
        place(g, [next(middles) for _ in rows[g]])

    min_x = min(x.values()) - W / 2
    levels, extra_gap = _tracks(kids, x, {p: g for p, (g, _) in where.items()}, drop_x)
    positions: dict[str, dict[str, float]] = {}
    y = GRAPH_PAD_Y
    for i, g in enumerate(gens):
        if i:
            y += H + ROW_GAP + extra_gap.get(g, 0)
        for b in rows[g]:
            for p in b:
                positions[p] = {"x": x[p] - W / 2 - min_x + GRAPH_PAD_X, "y": y}
    for c in tree.graph_cards:
        c.x_order = round(positions[c.node_id]["x"])

    lines = _lines(tree, positions, order, kids, levels, W, H)
    xpos = {n: positions[n]["x"] for n in positions}
    by_gen = {g: [p for b in rows[g] for p in b] for g in gens}
    crossings = sum(_row_crossings({n: xpos[n] for n in by_gen[gens[i]]}, xpos, by_gen[gens[i + 1]], parents)
                    for i in range(len(gens) - 1))
    out_cards = [_graph_card_dict(c, positions[c.node_id], tree, positions) for c in tree.graph_cards]
    for card in out_cards:
        if card["id"] in notes:
            card["hidden_count"], card["hidden_title"] = notes[card["id"]]
        if card["id"] in order.ghost_of:
            card["copy_of"] = order.ghost_of[card["id"]]
    return {
        "title": tree.title,
        "rows": [],
        "layout": "graph",
        "cards": out_cards,
        "edges": [{"from": e.from_id, "to": e.to_id, "type": e.edge_type, "link_type": e.link_type}
                  for e in tree.graph_edges],
        "lines": lines,
        "width": round(max(p["x"] for p in positions.values()) + W + GRAPH_PAD_X),
        "height": round(max(p["y"] for p in positions.values()) + H + GRAPH_PAD_Y),
        "layout_version": "v4",
        "crossings": crossings,
        "hidden": [],
    }


# ---------------------------------------------------------------------------
# лінії
# ---------------------------------------------------------------------------


def _tracks(kids: dict, x: dict, row: dict, drop_x) -> tuple[dict, dict]:
    """Висота горизонталей («шин») в проміжках між рядками, щоб лінії різних родин не зливалися.

    Дві шини, що заходять одна над одну, стоять на різних рівнях; вище та, при якій вертикалі одної
    не перетинають горизонталі другої (якщо батьки зсунуті праворуч від дітей, вище – ліва родина,
    якщо ліворуч – права). Решта лишається посередині проміжку, як і раніше.

    → (родина → на скільки її шина вища за звичне місце, рядок дітей → на скільки ширший проміжок)."""
    by_row: dict[int, list] = defaultdict(list)
    for ps, ks in kids.items():
        xs = sorted(x[k] for k in ks if k in x)
        if not xs or not any(p in x for p in ps):
            continue
        dx = drop_x(ps)
        if len(xs) == 1 and abs(xs[0] - dx) < 1:
            continue                                    # пряма вниз – шини немає
        top = min(row[k] for k in ks if k in x)
        by_row[top].append((min(xs[0], dx), max(xs[-1], dx), dx, xs, ps))
    levels: dict[frozenset, float] = {}
    extra: dict[int, float] = {}
    for g, fams in by_row.items():
        fams.sort(key=lambda f: (f[0], f[1], f[2], sorted(f[4])))
        n = len(fams)

        def hits(up, low) -> int:
            """Скільки перетинів, якщо шина up вища: її вертикалі до дітей і вертикаль low від батьків."""
            return sum(low[0] <= k <= low[1] for k in up[3]) + (up[0] <= low[2] <= up[1])

        below: list[dict[int, int]] = [{} for _ in range(n)]     # хто має бути нижче → на скільки це краще
        above: list[set[int]] = [set() for _ in range(n)]
        comp = list(range(n))

        def root(i):
            while comp[i] != i:
                comp[i] = comp[comp[i]]
                i = comp[i]
            return i

        active: list[int] = []
        for j in range(n):
            active = [i for i in active if fams[i][1] + TRACK_SIDE > fams[j][0]]
            for i in active:
                ij, ji = hits(fams[i], fams[j]), hits(fams[j], fams[i])
                up, low = (i, j) if ij < ji or (ij == ji and fams[i][2] <= fams[j][2]) else (j, i)
                below[up][low] = abs(ij - ji)
                above[low].add(up)
                comp[root(i)] = root(j)
            active.append(j)
        level = [0] * n
        left = set(range(n))
        ready = [i for i in range(n) if not above[i]]
        while left:
            if not ready:                               # коло вимог: поступається той, кому це найдешевше
                i = min(left, key=lambda q: (sum(below[u][q] for u in above[q]), q))
                for u in above[i]:
                    del below[u][i]
                above[i] = set()
                ready = [i]
            i = ready.pop()
            left.discard(i)
            for low in below[i]:
                level[low] = max(level[low], level[i] + 1)
                above[low].discard(i)
                if not above[low]:
                    ready.append(low)
        depth: dict[int, int] = defaultdict(int)
        for i in range(n):
            depth[root(i)] = max(depth[root(i)], level[i])
        most = max(depth.values(), default=0)
        if not most:
            continue
        step = max(TRACK_GAP_MIN, min(TRACK_GAP, TRACKS_MAX / most))
        extra[g] = round(most * step)
        for i, f in enumerate(fams):
            levels[f[4]] = extra[g] / 2 + (depth[root(i)] / 2 - level[i]) * step
    return levels, extra


def _arc(cx: float, cy: float, r: float, a0: float, a1: float) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(a0 + (a1 - a0) * k / ARC_STEPS), cy + r * math.sin(a0 + (a1 - a0) * k / ARC_STEPS))
            for k in range(ARC_STEPS + 1)]


def _lines(tree: Tree, pos: dict, order: _Order, kids: dict, levels: dict, W: float, H: float) -> list[dict]:
    from .render import _segment

    lines: list[dict] = []
    cx = lambda p: pos[p]["x"] + W / 2
    kind: dict[frozenset, str] = {}
    for e in tree.graph_edges:
        if e.edge_type == "spouse":
            kind[frozenset((e.from_id, e.to_id))] = e.link_type

    def seg(x1, y1, x2, y2, k, lt="current", f="", t=""):
        if abs(x1 - x2) < 0.5 and abs(y1 - y2) < 0.5:
            return
        lines.append(_segment(x1, y1, x2, y2, k, lt, from_id=f, to_id=t))

    def poly(pts, f="", t=""):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            seg(x1, y1, x2, y2, "parent_child", f=f, t=t)

    # шлюб – посередині висоти карток; до подружжя подружжя – трохи нижче, щоб у проміжках було видно пару
    for pair, lt in kind.items():
        if not all(p in pos for p in pair):
            continue
        a, b = sorted(pair, key=lambda p: pos[p]["x"])
        y = pos[a]["y"] + H / 2 + (EXTRA_DROP if pair in order.extra else 0)
        seg(pos[a]["x"] + W, y, pos[b]["x"], y, "spouse", lt, f=a, t=b)

    r = RADIUS
    for ps, ks in kids.items():
        ps_in = sorted((p for p in ps if p in pos), key=lambda p: pos[p]["x"])
        ks = [k for k in ks if k in pos]
        if not ps_in or not ks:
            continue
        pid = ",".join(ps_in)
        pair = frozenset(ps_in)
        if len(ps_in) == 2 and pair in order.far:
            p = order.far[pair]
            dx, dy = cx(p), pos[p]["y"] + H
        elif len(ps_in) == 2 and pair in kind:
            a, b = ps_in
            dx = (pos[a]["x"] + W + pos[b]["x"]) / 2
            dy = pos[a]["y"] + H / 2 + (EXTRA_DROP if pair in order.extra else 0)
        elif len(ps_in) == 2:
            # батьки без шлюбу в даних: коротка планка під обома
            a, b = ps_in
            yb = pos[a]["y"] + H + 10
            seg(cx(a), pos[a]["y"] + H, cx(a), yb, "parent_child", f=pid)
            seg(cx(b), pos[b]["y"] + H, cx(b), yb, "parent_child", f=pid)
            seg(cx(a), yb, cx(b), yb, "parent_child", f=pid)
            dx, dy = (cx(a) + cx(b)) / 2, yb
        else:
            p = ps_in[0]
            dx, dy = cx(p), pos[p]["y"] + H
        top = min(pos[k]["y"] for k in ks)
        bus = top - ROW_GAP / 2 - levels.get(ps, 0)
        xs = sorted(cx(k) for k in ks)
        if len(xs) == 1 and abs(xs[0] - dx) < 1:
            seg(dx, dy, dx, top, "parent_child", f=pid, t=ks[0])
            continue
        # вертикаль від пари до шини: якщо заходить у шину збоку й до найближчої дитини далеко – заокруглена
        side_in = dx < xs[0] - 0.5 or dx > xs[-1] + 0.5
        near = min(abs(k - dx) for k in xs)
        if side_in and near >= 2 * r and bus - dy > r:
            s = 1 if dx < xs[0] else -1
            a0, a1 = (math.pi, math.pi / 2) if s > 0 else (0.0, math.pi / 2)
            poly([(dx, dy), (dx, bus - r)] + _arc(dx + s * r, bus - r, r, a0, a1), f=pid)
            start = dx + s * r
        else:
            seg(dx, dy, dx, bus, "parent_child", f=pid)
            start = dx
        # кінці шини – заокруглено вниз до крайніх дітей (якщо шина йде далі від них)
        nxt_l = xs[1] if len(xs) > 1 else dx
        nxt_r = xs[-2] if len(xs) > 1 else dx
        arc_l = dx > xs[0] + 0.5 and min(nxt_l, dx) - xs[0] >= 2 * r
        arc_r = dx < xs[-1] - 0.5 and xs[-1] - max(nxt_r, dx) >= 2 * r
        b0 = min(xs[0] + (r if arc_l else 0), start)
        b1 = max(xs[-1] - (r if arc_r else 0), start)
        seg(b0, bus, b1, bus, "parent_child", f=pid)
        for k in ks:
            k0 = cx(k)
            if arc_l and abs(k0 - xs[0]) < 0.5:
                poly(_arc(xs[0] + r, bus + r, r, -math.pi / 2, -math.pi) + [(xs[0], top)], f=pid, t=k)
            elif arc_r and abs(k0 - xs[-1]) < 0.5:
                poly(_arc(xs[-1] - r, bus + r, r, -math.pi / 2, 0.0) + [(xs[-1], top)], f=pid, t=k)
            else:
                seg(k0, bus, k0, top, "parent_child", f=pid, t=k)
    return lines
