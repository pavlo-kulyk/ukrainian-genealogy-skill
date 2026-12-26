"""Компактні координати блоків: усе полотно розв'язується одразу, а не рядок за рядком.

Порядок блоків у рядках заданий і не змінюється. Шукаємо такі місця, щоб

* батьки стояли по центру над дітьми (``CENTER`` – головна вимога);
* кожна дитина була якомога ближче до своїх батьків, а сусіди в рядку – один до одного (слабкі сили:
  вони прибирають порожнечу, але не зсувають батьків із центру);
* сусідні блоки не підходили ближче за свій проміжок (жорстка умова).

Це опукла задача з єдиним розв'язком; розв'язуємо її методом внутрішньої точки, без сторонніх бібліотек.
Цей файл копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import math

UNIT = 232.0            # картка з проміжком – одиниця довжини в розрахунку
CENTER = 20.0           # батьки по центру над дітьми
PULL = 0.004            # дитина – до батьків (на родину, порівну між дітьми)
NEAR = 0.002            # сусіди в рядку – один до одного
YIELD = 0.008           # сила, з якою батьки тримаються центру: якщо це коштує забагато ширини, вони поступаються
STEPS = 80


def _elimination(n: int, links: set[tuple[int, int]]) -> list[int]:
    """Порядок виключення невідомих: щоразу те, що має найменше сусідів (так система лишається розрідженою)."""
    near: list[set[int]] = [set() for _ in range(n)]
    for a, b in links:
        near[a].add(b)
        near[b].add(a)
    buckets: list[set[int]] = [set() for _ in range(n + 1)]
    for v in range(n):
        buckets[len(near[v])].add(v)
    order, low = [], 0
    for _ in range(n):
        while not buckets[low]:
            low += 1
        v = min(buckets[low])
        buckets[low].discard(v)
        order.append(v)
        ring = near[v]
        for u in ring:
            buckets[len(near[u])].discard(u)
            near[u] |= ring
            near[u] -= {u, v}
            buckets[len(near[u])].add(u)
            low = min(low, len(near[u]))
    return order


def _solve(diag: list[float], upper: list[dict[int, float]], rhs: list[float]) -> list[float]:
    """Симетрична додатно визначена система; upper[i] – елементи праворуч від діагоналі. Псує аргументи."""
    n = len(diag)
    for i in range(n):
        row = upper[i]
        diag[i] = max(diag[i], 1e-9)                    # похибка округлення не має зробити його нулем
        for j, v in row.items():
            f = v / diag[i]
            diag[j] -= f * v
            rhs[j] -= f * rhs[i]
            target = upper[j]
            for k, w in row.items():
                if k > j:
                    target[k] = target.get(k, 0.0) - f * w
    for i in reversed(range(n)):
        rhs[i] = (rhs[i] - sum(v * rhs[j] for j, v in upper[i].items())) / diag[i]
    return rhs


def solve(rows: list[list[float]], gaps: list[list[float]], centers: list[tuple[dict[int, float], float]],
          pulls: list[tuple[dict[int, float], float, float]]) -> list[float]:
    """Центри блоків, пронумерованих підряд за рядками.

    ``rows`` – ширини блоків, ``gaps[r][i]`` – найменший проміжок перед блоком i рядка r.
    ``centers`` – (коефіцієнти за номерами блоків, стала): сума має бути якомога ближче до нуля.
    ``pulls`` – так само, третім – вага; ця сила стала, скільки б не було до мети."""
    x: list[float] = []
    pairs: list[tuple[int, int, float]] = []           # (лівий, правий, найменша відстань між центрами)
    for widths, gap in zip(rows, gaps):
        for i, w in enumerate(widths):
            if not i:
                x.append(0.0)
                continue
            least = (widths[i - 1] / 2 + gap[i] + w / 2) / UNIT
            pairs.append((len(x) - 1, len(x), least))
            x.append(x[-1] + least + 0.5)
    n = len(x)
    if n < 2:
        return [v * UNIT for v in x]
    # доданки: коефіцієнти, стала, вага (сила росте з відстанню), далі якої відстані сила вже не росте
    terms = [(c, k / UNIT, CENTER, YIELD / CENTER) for c, k in centers]
    terms += [(c, k / UNIT, 4 * PULL * w, 0.25) for c, k, w in pulls]
    terms += [({a: -1.0, b: 1.0}, -least, 4 * NEAR, 0.25) for a, b, least in pairs]
    links = {(a, b) if a < b else (b, a) for c, *_ in terms for a in c for b in c if a != b}
    place = [0] * n
    for i, v in enumerate(_elimination(n, links)):
        place[v] = i
    flat = [([(place[a], v) for a, v in sorted(c.items())], k, w, far) for c, k, w, far in terms]
    pairs = [(place[a], place[b], least) for a, b, least in pairs]
    at = [0.0] * n
    for v, i in enumerate(place):
        at[i] = x[v]
    slack = [at[b] - at[a] - least for a, b, least in pairs]
    force = [0.05] * len(pairs)
    for _ in range(STEPS):
        mu = sum(s * f for s, f in zip(slack, force)) / max(len(pairs), 1)
        aim = mu * 0.15
        diag, upper, rhs = [1e-7] * n, [{} for _ in range(n)], [0.0] * n
        for c, k, w, far in flat:
            t = k + sum(v * at[i] for i, v in c)
            w /= math.sqrt(1 + (t / far) ** 2)
            for i, v in c:
                rhs[i] -= w * t * v
                diag[i] += w * v * v
                for j, u in c:
                    if j > i:
                        upper[i][j] = upper[i].get(j, 0.0) + w * v * u
        for (a, b, _least), s, f in zip(pairs, slack, force):
            w = f / s
            diag[a] += w
            diag[b] += w
            i, j = (a, b) if a < b else (b, a)
            upper[i][j] = upper[i].get(j, 0.0) - w
            rhs[a] -= aim / s
            rhs[b] += aim / s
        step = _solve(diag, upper, rhs)
        ds = [step[b] - step[a] for a, b, _least in pairs]
        df = [aim / s - f - f / s * d for s, f, d in zip(slack, force, ds)]
        go = min([1.0] + [-0.95 * s / d for s, d in zip(slack, ds) if d < 0])
        gf = min([1.0] + [-0.95 * f / d for f, d in zip(force, df) if d < 0])
        at = [v + go * d for v, d in zip(at, step)]
        slack = [max(s + go * d, 1e-8) for s, d in zip(slack, ds)]
        force = [max(f + gf * d, 1e-11) for f, d in zip(force, df)]
        if mu < 1e-7 and go * (max(step) - min(step)) < 1e-3:
            break
    return [at[i] * UNIT for i in place]
