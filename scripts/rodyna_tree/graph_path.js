/*
 * Схема зв'язку двох людей: кнопка «Зв'язок двох людей» відкриває над деревом два поля, а коли обох вибрано, на місце
 * дерева стає схема переходів. Вона – таке саме полотно, тому масштаб, пересування, PNG і друк працюють із нею самі;
 * які люди на схемі, каже wrap.ftScheme (його читає збереження GED, JSON і CSV). Дані вкладає graph_path.py.
 *
 * Крок угору – до батька чи матері, униз – до дитини, вбік – шлюб. Там, де шлях повертає згори вниз, стоять обоє
 * спільних батьків. Якщо шляхів кілька, їх можна гортати. Файл копіюють до інших проєктів без змін.
 */
(() => {
  const W = 200, H = 130, PAD = 32, ACROSS = 320, DOWN = 216;     // картка й відстані між сусідніми картками
  const BUS = 56;                                                 // лінія від батьків повертає на стільки вище картки дитини
  const MOST = 6, LONGER = 6, TRIES = 80;                         // скільки шляхів показувати й наскільки довших за найкоротший

  // ---- шляхи ----

  function graphOf(people) {
    const at = new Map(people.map((p) => [p.id, { ...p, children: [], kind: new Map(p.spouses) }]));
    for (const p of at.values()) for (const up of p.parents) at.get(up).children.push(p.id);
    return at;
  }
  const next = (p) => [...p.parents.map((id) => [id, 'U']), ...p.children.map((id) => [id, 'D']), ...[...p.kind.keys()].map((id) => [id, 'S'])];
  const linked = (g, a, b) => { const p = g.get(a); return p.parents.includes(b) || p.children.includes(b) || p.kind.has(b); };
  const price = (steps) => [...steps].reduce((sum, s) => sum + (s === 'S' ? 3 : 2), 0);

  // Найкоротший шлях; кровний крок дешевший за шлюб. Порядок і ціни – як у graph.py (_paths_from).
  function shortest(g, from, to, closed) {
    const best = new Map([[from, { cost: 0, steps: '', ids: [from] }]]), queue = [from];
    for (let i = 0; i < queue.length; i++) {
      const here = best.get(queue[i]);
      for (const [id, step] of next(g.get(queue[i]))) {
        if (closed && closed.has(id)) continue;
        const cost = here.cost + (step === 'S' ? 3 : 2), had = best.get(id);
        if (!had || cost < had.cost) {
          best.set(id, { cost, steps: here.steps + step, ids: [...here.ids, id] });
          queue.push(id);
        }
      }
    }
    return best.get(to) || null;
  }

  // Подружжя, від якого шлях іде вниз: якщо обоє – батьки обох сусідів на шляху, це одна й та сама пара.
  function pairs(g, way) {
    const out = new Map();
    way.ids.forEach((id, i) => {
      if (way.steps[i - 1] !== 'U' || way.steps[i] !== 'D') return;
      const a = g.get(way.ids[i - 1]).parents, b = g.get(way.ids[i + 1]).parents;
      const other = a.find((x) => x !== id && b.includes(x));
      if (other) out.set(i, other);
    });
    return out;
  }
  const keyOf = (g, way) => {
    const two = pairs(g, way);
    return way.ids.map((id, i) => (two.has(i) ? [id, two.get(i)].sort().join('+') : id)).join('>');
  };
  // Без гаків: двоє не сусідніх на шляху людей не мають бути прямо пов'язані між собою.
  // Виняток – подружжя, яке водночас має спільних предків: кровний шлях між ними теж потрібен.
  const straight = (g, { ids, steps }) => ids.every((a, i) => ids.slice(i + 2).every((b, k) => !linked(g, a, b)
    || (!i && i + 2 + k === ids.length - 1 && g.get(a).kind.has(b) && /^U+D+$/.test(steps))));

  function ancestors(g, id) {
    const up = new Map([[id, [id]]]), queue = [id];
    for (let i = 0; i < queue.length; i++) {
      for (const p of g.get(queue[i]).parents) if (!up.has(p)) { up.set(p, [...up.get(queue[i]), p]); queue.push(p); }
    }
    return up;
  }

  // Усі варті уваги шляхи: найкоротший, через кожних спільних предків і обхідні. Перший – найкоротший.
  function find(g, from, to) {
    const first = shortest(g, from, to);
    if (!first || from === to) return [];
    const found = new Map();
    const add = (way) => {
      if (way.steps.length > first.steps.length + LONGER || !straight(g, way)) return;
      const key = keyOf(g, way);
      if (!found.has(key)) found.set(key, way);
    };
    found.set(keyOf(g, first), first);
    const mine = ancestors(g, from), theirs = ancestors(g, to);
    for (const [top, up] of mine) {
      const down = theirs.get(top);
      if (!down || up.some((id) => id !== top && down.includes(id))) continue;
      const steps = 'U'.repeat(up.length - 1) + 'D'.repeat(down.length - 1);
      add({ steps, ids: [...up, ...down.slice(0, -1).reverse()], cost: price(steps) });
    }
    // обхідні: закриваємо по одній ланці вже знайдених шляхів і шукаємо знову
    const waits = [{ way: first, closed: [] }], seen = new Set();
    for (let tries = 0; waits.length && tries < TRIES;) {
      const { way, closed } = waits.shift(), two = pairs(g, way);
      for (let i = 1; i < way.ids.length - 1 && tries < TRIES; i++) {
        const shut = [...new Set([...closed, way.ids[i], ...(two.has(i) ? [two.get(i)] : [])])].filter((x) => x !== from && x !== to).sort();
        const mark = shut.join('>');
        if (seen.has(mark)) continue;
        seen.add(mark);
        tries++;
        const other = shortest(g, from, to, new Set(shut));
        if (!other || other.steps.length > first.steps.length + LONGER) continue;
        add(other);
        waits.push({ way: other, closed: shut });
      }
    }
    const main = keyOf(g, first);
    return [...found].sort(([a, x], [b, y]) => (b === main) - (a === main) || x.cost - y.cost).slice(0, MOST).map(([, way]) => way);
  }

  // ---- розкладка ----

  const word = (sex, he, she, any) => (sex === 'male' ? he : sex === 'female' ? she : any);
  const wed = (kind, sex) => (kind === 'ex' ? word(sex, 'колишній чоловік', 'колишня дружина', 'колишнє подружжя')
    : kind === 'partner' ? word(sex, 'цивільний чоловік', 'цивільна дружина', 'цивільне подружжя')
      : kind === 'affair' ? "позашлюбний зв'язок" : word(sex, 'чоловік', 'дружина', 'подружжя'));

  /* Кожен відрізок угору чи вниз – свій стовпчик. Людина, на якій шлях повертає, стоїть між двома стовпчиками,
     а спільні батьки – над обома. Шлюб – сусідній стовпчик у тому самому рядку. */
  function layout(g, way) {
    const { ids, steps } = way, two = pairs(g, way), last = ids.length - 1;
    const spots = [], lines = [];
    let col = 0, row = 0;
    ids.forEach((id, i) => {
      const from = steps[i - 1], to = steps[i];
      const turn = (from === 'U' && to === 'D') || (from === 'D' && to === 'U');
      if (turn && two.has(i)) {
        const pair = [id, two.get(i)].sort((a, b) => (g.get(b).sex === 'male') - (g.get(a).sex === 'male'));
        spots.push({ id: pair[0], col, row }, { id: pair[1], col: col + 1, row });
      } else spots.push({ id, col: col + (turn ? 0.5 : 0), row });
      if (turn || to === 'S') col++;
      if (to === 'U') row--;
      if (to === 'D') row++;
    });
    const left = Math.min(...spots.map((s) => s.col)), top = Math.min(...spots.map((s) => s.row));
    const at = new Map(spots.map((s) => [s.id, { x: Math.round(PAD + (s.col - left) * ACROSS), y: PAD + (s.row - top) * DOWN, step: '' }]));
    const line = (x1, y1, x2, y2, cls) => { if (x1 !== x2 || y1 !== y2) lines.push({ x1, y1, x2, y2, cls }); };
    const marriage = (a, b) => {
      const [l, r] = [a, b].sort((x, y) => at.get(x).x - at.get(y).x), kind = g.get(a).kind.get(b);
      line(at.get(l).x + W, at.get(l).y + H / 2, at.get(r).x, at.get(r).y + H / 2,
        'ft-graph-line--wed' + (['ex', 'partner', 'affair'].includes(kind) ? ' ft-graph-line--' + kind : ''));
    };
    for (const [i, other] of two) marriage(ids[i], other);
    for (let i = 0; i < last; i++) {
      const a = ids[i], b = ids[i + 1];
      if (steps[i] === 'S') {
        marriage(a, b);
        at.get(b).step = '→ ' + wed(g.get(a).kind.get(b), g.get(b).sex);
        at.get(b).side = true;
        continue;
      }
      const up = steps[i] === 'U', child = up ? a : b, parent = up ? b : a, other = two.get(up ? i + 1 : i);
      const c = at.get(child), p = at.get(parent), cls = 'ft-graph-line--way' + (g.get(child).unsure ? ' ft-graph-line--unsure' : '');
      const x = other ? (p.x + at.get(other).x + W) / 2 : p.x + W / 2, y = p.y + (other ? H / 2 : H), bus = c.y - BUS;
      if (x === c.x + W / 2) line(x, y, x, c.y, cls);
      else { line(x, y, x, bus, cls); line(x, bus, c.x + W / 2, bus, cls); line(c.x + W / 2, bus, c.x + W / 2, c.y, cls); }
      // від дитини вгору можуть іти два кроки (спільна дитина двох людей): тоді підпис лишається першому
      const says = up ? '↑ ' + (other ? 'батьки' : word(g.get(parent).sex, 'батько', 'мати', 'батько чи мати'))
        : '↓ ' + word(g.get(child).sex, 'син', 'дочка', 'дитина');
      if (c.step && !c.side) c.step += ', ' + says; else if (c.step) c.over = says; else c.step = says;
    }
    return { at, lines, width: Math.max(...[...at.values()].map((s) => s.x)) + W + PAD, height: Math.max(...[...at.values()].map((s) => s.y)) + H + PAD };
  }

  const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  // спорідненість на схемі часто довга, тому місцю народження – на рядок менше
  const roomy = (card) => card.replace(/ft-place--([23])/, (_, n) => 'ft-place--' + (n - 1));
  function stage(g, way) {
    const { at, lines, width, height } = layout(g, way), ends = [way.ids[0], way.ids[way.ids.length - 1]];
    const label = (s, side) => (s ? '<div class="ft-step ft-step--' + (side ? 'h' : 'v') + '"><span>' + esc(s) + '</span></div>' : '');
    return { ids: [...at.keys()], html: '<div class="ft-graph-stage" data-ft-graph-stage><div class="ft-graph" data-ft-graph data-width="' + width + '" data-height="' + height +
      '" style="width: ' + width + 'px; height: ' + height + 'px;"><svg class="ft-graph-lines" viewBox="0 0 ' + width + ' ' + height + '" aria-hidden="true" focusable="false">' +
      lines.map((l) => '<line class="ft-graph-line ' + l.cls + '" x1="' + l.x1 + '" y1="' + l.y1 + '" x2="' + l.x2 + '" y2="' + l.y2 + '" />').join('') + '</svg>' +
      [...at].map(([id, s]) => '<div class="ft-graph-node' + (ends.includes(id) ? ' is-end' : '') + '" data-node-id="' + esc(id) + '" style="left: ' + s.x + 'px; top: ' + s.y + 'px;">' +
        roomy(g.get(id).card) + label(s.step, s.side) + label(s.over) + '</div>').join('') + '</div></div>' };
  }

  // ---- пошук людини: усі написання імені, як у same_name.py ----

  function speller(spell) {
    const bones = (w) => {
      let s = [...w.normalize('NFC').toLowerCase()].map((c) => (c in spell.letters ? spell.letters[c] : c)).join('').normalize('NFKD').replace(/\p{M}/gu, '');
      if (/[a-z]/.test(w.toLowerCase())) for (const [a, b] of spell.latin) s = s.replaceAll(a, b);
      return s.replaceAll('ie', 'e').replace(/[^a-z]/g, '').replace(/(.)\1+/g, '$1');
    };
    const groups = new Map();
    spell.given.forEach((line, n) => line.forEach((w) => { const b = bones(w); if (!groups.has(b)) groups.set(b, new Set()); groups.get(b).add(n); }));
    const words = (s) => s.normalize('NFC').match(/[\p{L}]+(?:['\u2019\u02bc`-][\p{L}]+)*/gu) || [];
    const same = (w, h) => { const a = groups.get(w), b = groups.get(h); return Boolean(a && b && [...a].some((n) => b.has(n))); };
    // повне ім'я має збігтися цілком («Анна» – не «Анастасія»), недописане слово може бути початком
    const parts = (s) => words(s).map((w) => ({ raw: w.toLocaleLowerCase('uk'), bone: bones(w) }));
    const fits = (w, h) => h.raw.startsWith(w.raw) || (groups.has(w.bone) ? w.bone === h.bone || same(w.bone, h.bone) : h.bone.startsWith(w.bone));
    return { parts, hit: (want, have) => want.every((w) => w.bone && have.some((h) => fits(w, h))) };
  }

  if (typeof module !== 'undefined') { module.exports = { graphOf, shortest, find, layout, stage, speller, keyOf }; return; }

  // ---- сторінка ----

  async function start() {
    const packed = document.querySelector('script[data-ft-people]');
    const wrap = document.querySelector('.ft-wrap');
    const tools = wrap && wrap.querySelector('.ft-graph-tools');
    if (!packed || !tools) return;
    let data;
    try {
      const bytes = Uint8Array.from(atob(packed.textContent.trim()), (c) => c.charCodeAt(0));
      data = JSON.parse(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'))).text());
    } catch (e) { return; }                                 // дуже старий браузер: дерево лишається без цієї кнопки
    if (data.people.length < 2) return;
    const g = graphOf(data.people), spell = speller(data.spell);
    data.people.forEach((p) => { p.words = spell.parts(p.name + ' ' + p.also); });

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-light ft-graph-tool';
    button.dataset.ftPath = '';
    button.textContent = "Зв'язок двох людей";
    button.title = 'Вибрати двох людей і побачити всі переходи від однієї до іншої';
    button.setAttribute('aria-pressed', 'false');
    tools.insertBefore(button, tools.querySelector('.ft-pick-go') || tools.querySelector('[data-ft-fit]'));

    const box = document.createElement('div');
    box.className = 'ft-path';
    box.hidden = true;
    const one = (n, title) => '<div class="ft-path-one"><label for="ft-path-' + n + '">' + title + '</label><input id="ft-path-' + n +
      '" type="text" autocomplete="off" autocorrect="off" spellcheck="false" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-controls="ft-path-list-' + n +
      '" placeholder="Почніть писати ім\'я"><ul class="ft-path-list" id="ft-path-list-' + n + '" role="listbox" hidden></ul></div>';
    box.innerHTML = '<div class="ft-path-panel" role="group" aria-label="Зв\'язок двох людей"><div class="ft-path-row">' + one(0, 'Перша людина') +
      '<button type="button" class="btn" data-path="swap" title="Поміняти місцями" aria-label="Поміняти місцями">⇄</button>' + one(1, 'Друга людина') +
      '<button type="button" class="btn" data-path="close">Закрити</button></div><div class="ft-path-says"><span role="status"></span><span class="ft-path-ways" hidden>' +
      '<button type="button" class="btn" data-path="less" aria-label="Попередній шлях">‹</button><span></span>' +
      '<button type="button" class="btn" data-path="more" aria-label="Наступний шлях">›</button></span></div></div>';
    tools.after(box);
    const slots = [...box.querySelectorAll('.ft-path-one')], inputs = slots.map((s) => s.querySelector('input'));
    const lists = slots.map((s) => s.querySelector('ul')), says = box.querySelector('[role="status"]');
    const waysBox = box.querySelector('.ft-path-ways'), [less, waysText, more] = waysBox.children;

    let chosen = [null, null], ways = [], n = 0, aim = null;       // aim – поле, яке заповнить натиснута картка
    const other = (i) => (i ? 0 : 1);
    const free = () => (aim !== null ? aim : chosen.indexOf(null));

    // панель вікна (верх) буває у два рядки або зовсім схована (додаток для Mac)
    const seat = () => { box.style.top = tools.offsetHeight + 'px'; };
    new ResizeObserver(seat).observe(tools);

    function text() {
      inputs.forEach((input, i) => { if (document.activeElement !== input || chosen[i]) input.value = chosen[i] ? g.get(chosen[i]).name : ''; });
      slots.forEach((s, i) => s.classList.toggle('is-next', !wrap.ftScheme && free() === i));
      waysBox.hidden = ways.length < 2;
      waysText.textContent = 'Шлях ' + (n + 1) + ' з ' + ways.length;
      less.disabled = !n;
      more.disabled = n >= ways.length - 1;
      const [a, b] = chosen;
      if (a && a === b) says.textContent = 'Це та сама людина. Виберіть двох різних.';
      else if (a && b && !ways.length) says.textContent = "У цьому дереві між ними немає зв'язку.";
      else if (ways.length) {
        const steps = ways[n].steps, label = wrap.ftRelation && wrap.ftRelation(a, b), count = steps.length;
        const form = count % 10 === 1 && count % 100 !== 11 ? 'перехід' : count % 10 > 1 && count % 10 < 5 && (count % 100 < 10 || count % 100 > 20) ? 'переходи' : 'переходів';
        const how = steps.includes('S') ? 'через шлюб' : /^U*D*$/.test(steps) ? 'кровний зв\'язок' : 'через спільну дитину';
        const name = document.createElement('b');
        name.textContent = g.get(b).name;
        says.replaceChildren(name, (label ? ' – ' + label + ' (щодо: ' + g.get(a).name + ')' : '') + ' · ' + count + ' ' + form + ' · ' + how);
      } else says.textContent = 'Впишіть ім\'я або натисніть картку в дереві.';
    }

    function draw() {
      const [a, b] = chosen;
      ways = a && b && a !== b ? find(g, a, b) : [];
      n = 0;
      show();
    }
    function show() {
      if (!ways.length) { if (wrap.ftScheme) wrap.ftCloseStage(); text(); return; }
      aim = null;
      const [a, b] = chosen, made = stage(g, ways[n]);
      text();
      wrap.ftStage({ ...made, name: "Зв'язок: " + g.get(a).name + ' – ' + g.get(b).name, top: box.firstElementChild.offsetHeight,
        state: { chosen: [a, b], ways, n } }, a);
    }
    function choose(i, id) {
      chosen[i] = id;
      aim = null;
      close(i);
      draw();
      if (!wrap.ftScheme && !chosen[other(i)]) inputs[other(i)].focus({ preventScroll: true });
    }

    function open(on) {
      if (on === !box.hidden) return;
      box.hidden = !on;
      button.setAttribute('aria-pressed', String(on));
      if (!on) { chosen = [null, null]; ways = []; aim = null; if (wrap.ftScheme) wrap.ftCloseStage(); return; }
      const picked = wrap.dataset.person;
      chosen = [g.has(picked) ? picked : null, null];             // уже вибрана в дереві людина – перша
      inputs.forEach((input) => { input.value = ''; });
      seat();
      text();
      inputs[free()].focus({ preventScroll: true });
    }
    button.addEventListener('click', () => open(box.hidden));

    // Полотно змінили повз цю панель: «Назад», «На початок», ім'я в таблиці
    wrap.addEventListener('ft-stage', (e) => {
      const scheme = e.detail;
      if (scheme) {
        if (scheme.state.ways === ways && scheme.state.n === n) return;
        ({ ways, n } = scheme.state);
        chosen = [...scheme.state.chosen];
        box.hidden = false;
        button.setAttribute('aria-pressed', 'true');
        text();
      } else if (ways.length) open(false);
    });
    // Доки схеми немає, натиснута картка (чи знайдена людина) заповнює поле; «+N» і «Назад» лише показують інше полотно.
    let moving = false;
    document.addEventListener('click', (e) => {
      moving = Boolean(e.target.closest('.ft-hidden-badge, .ft-graph-tools'));
      if (moving) setTimeout(() => { moving = false; });
    }, true);
    wrap.addEventListener('ft-person', () => {
      const id = wrap.dataset.person;
      if (box.hidden || wrap.ftScheme || moving || !g.has(id)) return;
      setTimeout(() => {                                          // подія приходить посеред зміни полотна – нехай воно спершу стане
        const i = free();
        if (!box.hidden && !wrap.ftScheme && i >= 0 && chosen[other(i)] !== id) choose(i, id);
      });
    });

    // ---- поля ----

    function close(i) { lists[i].hidden = true; inputs[i].setAttribute('aria-expanded', 'false'); inputs[i].removeAttribute('aria-activedescendant'); }
    function parentsOf(p) { return p.parents.length ? 'батьки: ' + p.parents.map((id) => g.get(id).name).join(', ') : ''; }
    function suggest(i) {
      const want = spell.parts(inputs[i].value);
      if (!want.length) return close(i);
      const plain = inputs[i].value.trim().toLocaleLowerCase('uk');
      const found = data.people.filter((p) => p.id !== chosen[other(i)] && spell.hit(want, p.words))
        .map((p) => ({ p, far: p.name.toLocaleLowerCase('uk').startsWith(plain) ? 0 : 1 }))
        .sort((x, y) => x.far - y.far || x.p.name.localeCompare(y.p.name, 'uk') || x.p.about.localeCompare(y.p.about, 'uk', { numeric: true }));
      lists[i].replaceChildren(...found.slice(0, 60).map(({ p }, k) => {
        const li = document.createElement('li'), small = document.createElement('small');
        li.id = 'ft-path-' + i + '-' + k;
        li.setAttribute('role', 'option');
        li.dataset.id = p.id;
        li.textContent = p.name;
        small.textContent = [p.about, parentsOf(p)].filter(Boolean).join(' · ') || 'дат і місця немає';
        li.append(small);
        return li;
      }));
      if (!found.length) {
        const li = document.createElement('li');
        li.className = 'is-none';
        li.textContent = 'Такої людини в дереві немає';
        lists[i].append(li);
      }
      lists[i].hidden = false;
      lists[i].scrollTop = 0;
      inputs[i].setAttribute('aria-expanded', 'true');
      mark(i, 0);
    }
    function mark(i, k) {
      const all = [...lists[i].querySelectorAll('[role="option"]')];
      if (!all.length) return;
      const at = (k + all.length) % all.length;
      all.forEach((li, j) => li.setAttribute('aria-selected', String(j === at)));
      inputs[i].setAttribute('aria-activedescendant', all[at].id);
      const li = all[at], ul = lists[i];                          // без scrollIntoView: він посунув би й сторінку
      if (li.offsetTop < ul.scrollTop) ul.scrollTop = li.offsetTop;
      else if (li.offsetTop + li.offsetHeight > ul.scrollTop + ul.clientHeight) ul.scrollTop = li.offsetTop + li.offsetHeight - ul.clientHeight;
    }
    inputs.forEach((input, i) => {
      input.addEventListener('focus', () => { aim = i; input.select(); if (!wrap.ftScheme) text(); });
      input.addEventListener('input', () => suggest(i));
      input.addEventListener('blur', () => {
        close(i);
        if (chosen[i]) input.value = g.get(chosen[i]).name;       // не вибрали іншої – лишається попередня
      });
      input.addEventListener('keydown', (e) => {
        const all = [...lists[i].querySelectorAll('[role="option"]')], k = all.findIndex((li) => li.getAttribute('aria-selected') === 'true');
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          if (lists[i].hidden) suggest(i); else mark(i, k + (e.key === 'ArrowDown' ? 1 : -1));
        } else if (e.key === 'Enter' && !lists[i].hidden && k >= 0) { e.preventDefault(); choose(i, all[k].dataset.id); }
        else if (e.key === 'Escape') { e.preventDefault(); if (lists[i].hidden) open(false); else close(i); }
      });
      lists[i].addEventListener('pointerdown', (e) => {           // раніше за blur, інакше список встигне зникнути
        if (e.target.closest('li')) e.preventDefault();
      });
      lists[i].addEventListener('click', (e) => { const li = e.target.closest('[role="option"]'); if (li) choose(i, li.dataset.id); });
    });
    box.addEventListener('pointerdown', (e) => e.stopPropagation());        // панель не тягне дерево за собою
    box.addEventListener('click', (e) => {
      const b = e.target.closest('[data-path]');
      if (!b) return;
      if (b.dataset.path === 'close') open(false);
      if (b.dataset.path === 'swap') { chosen.reverse(); draw(); }
      if (b.dataset.path === 'less' || b.dataset.path === 'more') { n += b.dataset.path === 'more' ? 1 : -1; show(); }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
