/*
 * Карта місць народження: одна точка – одна людина, без об'єднання. Люди з одного села стоять колом на однаковій
 * відстані, найстарші посередині. Коли сусіднім селам тісно, їхні кола розсуваються, а риска веде до справжнього місця;
 * що ближче карта, то точніше коло стоїть на своєму місці.
 * Той самий малюнок іде на екран і на аркуші для друку (poster.js). Дані вкладено в сторінку (birth_map.py).
 */
(() => {
  const FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
  const FILL = { m: '#a9cdfb', f: '#fbb6d9', '': '#e2e8f0' }, EDGE = { m: '#3b82f6', f: '#ec4899', '': '#64748b' };
  const MAX = 9000;                                                  // точок на градус: ближче подробиць уже немає
  const X = (lon) => lon, Y = (lat) => -Math.asinh(Math.tan(lat * Math.PI / 180)) * 180 / Math.PI;

  // кільця точок довкола середини: шестикутна сітка, від найближчих
  const cells = [];
  for (let q = -45; q <= 45; q++) for (let r = -45; r <= 45; r++) {
    const x = q + r / 2, y = r * Math.sqrt(3) / 2, d = x * x + y * y;
    if (d < 1600) cells.push([x, y, d]);
  }
  cells.sort((a, b) => a[2] - b[2]);

  async function start(section) {
    const canvas = section.querySelector('canvas'), box = section.querySelector('.bm-box'), tip = section.querySelector('.bm-tip');
    const tree = document.querySelector('.ft-wrap');
    let data;
    try {
      const bytes = Uint8Array.from(atob(section.querySelector('[data-bm-data]').textContent.trim()), (c) => c.charCodeAt(0));
      data = JSON.parse(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'))).text());
    } catch (e) { section.hidden = true; return; }                   // дуже старий браузер

    function path(ints, close) {
      const p = new Path2D();
      let x = 0, y = 0;
      for (let i = 0; i < ints.length; i += 2) {
        x += ints[i]; y += ints[i + 1];
        if (i) p.lineTo(X(x / 1000), Y(y / 1000)); else p.moveTo(X(x / 1000), Y(y / 1000));
      }
      if (close) p.closePath();
      return p;
    }
    const join = (list, close) => { const all = new Path2D(); for (const r of list) all.addPath(path(r, close)); return all; };
    const B = data.base, land = join(B.land, true), home = join(B.home, true), lakes = join(B.lakes, true);
    const borders = join(B.borders), inner = join(B.inner), rivers = [[], [], []];
    for (const r of B.rivers) rivers[r[0] < 5 ? 0 : r[0] < 8 ? 1 : 2].push(r.slice(1));
    const water = rivers.map((r) => join(r));
    const west = X(data.box[0]), east = X(data.box[2]), top = Y(data.box[3]), bottom = Y(data.box[1]);
    const spots = data.spots.map(([lat, lon, name, people], i) => ({ i, x: X(lon), y: Y(lat), name, people }));
    const towns = data.towns.map(([name, lat, lon, pop]) => ({ name, x: X(lon), y: Y(lat), pop }));

    const radius = (k) => Math.max(2.2, Math.min(7, 2.2 + Math.log2(k / 14) * 0.75));

    // Розставити всіх за масштабу k (точок на градус). Координати – у точках від нуля карти.
    const memo = new Map();
    function place(k) {
      if (memo.has(k)) return memo.get(k);
      const r = radius(k), gap = r * 2.45;
      const rings = spots.map((s) => ({ s, hx: s.x * k, hy: s.y * k, x: s.x * k, y: s.y * k,
        R: s.people.length > 1 ? gap * (Math.sqrt(s.people.length * 0.2757) + 0.55) : r + 2 }));
      for (let turn = 0; turn < 260; turn++) {
        let moved = false;
        if (turn < 160) for (const a of rings) { a.x += (a.hx - a.x) * 0.06; a.y += (a.hy - a.y) * 0.06; }
        for (let i = 0; i < rings.length; i++) for (let j = i + 1; j < rings.length; j++) {
          const a = rings[i], b = rings[j], need = a.R + b.R + 5, high = (need + 20) / need;     // згори – місце для назви
          let dx = b.x - a.x, dy = (b.y - a.y) / high;
          if (Math.abs(dx) >= need || Math.abs(dy) >= need) continue;
          let d = Math.hypot(dx, dy);
          if (d >= need - 0.05) continue;
          if (d < 0.01) { dx = Math.cos(i * 2.4 + j); dy = Math.sin(i * 2.4 + j); d = 1; }
          const push = (need - Math.min(d, need)) / d, share = b.R * b.R / (a.R * a.R + b.R * b.R);
          a.x -= dx * push * share; a.y -= dy * push * share * high;
          b.x += dx * push * (1 - share); b.y += dy * push * (1 - share) * high;
          moved = true;
        }
        if (!moved && turn >= 160) break;
      }
      const dots = [];
      for (const g of rings) g.s.people.forEach((who, n) => dots.push({ x: g.x + cells[n % cells.length][0] * gap, y: g.y + cells[n % cells.length][1] * gap, who, spot: g.s }));
      const done = { dots, rings };
      memo.set(k, done);
      if (memo.size > 6) memo.delete(memo.keys().next().value);
      return done;
    }

    // Намалювати шматок карти: x, y – лівий верхній кут у точках за масштабу k; w, h – розмір.
    function paint(c, k, x, y, w, h, picked) {
      c.save();
      c.beginPath(); c.rect(0, 0, w, h); c.clip();
      const sea = c.createLinearGradient(-x + west * k, 0, -x + east * k, 0);
      sea.addColorStop(0, '#d9e6f8'); sea.addColorStop(1, '#e4e1f4');
      c.fillStyle = sea; c.fillRect(0, 0, w, h);
      c.translate(-x, -y);
      c.save();
      c.scale(k, k);
      c.lineJoin = 'round'; c.lineCap = 'round';
      const line = (p, color, width, dash) => { c.strokeStyle = color; c.lineWidth = width / k; c.setLineDash((dash || []).map((v) => v / k)); c.stroke(p); };
      c.fillStyle = '#f7f6fa'; c.fill(land, 'evenodd');
      const warm = c.createLinearGradient(22, Y(52), 40, Y(45));
      warm.addColorStop(0, '#ffffff'); warm.addColorStop(1, '#fffaf0');
      c.fillStyle = warm; c.fill(home, 'evenodd');
      line(inner, '#d9dbe8', 1, [4, 4]);
      line(water[0], '#bcd3f1', k > 60 ? 2.2 : 1.4);
      if (k > 25) line(water[1], '#c8dbf4', 1.2);
      if (k > 70) line(water[2], '#d3e2f6', 1);
      c.fillStyle = '#d5e4f8'; c.fill(lakes); line(lakes, '#bcd3f1', 0.8);
      line(borders, '#c3c6d6', 1.1);
      line(home, '#8fb1f8', 2);
      c.restore();

      const { dots, rings } = place(k), r = radius(k), busy = [];
      const inside = (px, py, m) => px > x - m && px < x + w + m && py > y - m && py < y + h + m;
      const clash = (b) => busy.some((o) => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]);
      const tag = (text, size, weight) => { c.font = weight + ' ' + size + 'px ' + FONT; return c.measureText(text).width; };
      c.textBaseline = 'middle';
      // підписи своїх сіл – над колом точок, найбільші першими; порядок не залежить від вікна, тож на аркушах збігається
      const labels = [];
      for (const g of [...rings].sort((a, b) => b.R - a.R || a.s.i - b.s.i)) {
        const n = g.s.people.length, text = g.s.name + (n > 1 ? '  ' + n : ''), tw = tag(text, 12.5, 600) + 14;
        const spot = (x, y) => [x - tw / 2, y - 10, x + tw / 2, y + 10], side = g.R + tw / 2 + 5;
        const places = [spot(g.x, g.y - g.R - 13), spot(g.x, g.y + g.R + 13), spot(g.x + side, g.y), spot(g.x - side, g.y), spot(g.x, g.y - g.R - 34), spot(g.x, g.y + g.R + 34)];
        const open = places.filter((b) => !clash(b)), hides = (b) => rings.some((o) => {
          const x = Math.max(b[0], Math.min(b[2], o.x)) - o.x, y = Math.max(b[1], Math.min(b[3], o.y)) - o.y;
          return x * x + y * y < (o.R - 1) ** 2;
        });
        const b = open.find((v) => !hides(v)) || (n > 2 && open[0]);      // назва не закриває людей; тісно – з'явиться ближче
        if (b) { busy.push(b); labels.push([b, text]); }
      }
      const own = new Set(spots.map((s) => s.name));
      const ring = r * 1.2 + 2, held = new Set();
      for (const d of dots) for (const i of [-1, 1]) for (const j of [-1, 1]) held.add(Math.floor((d.x + i * r) / 16) + ':' + Math.floor((d.y + j * r) / 16));
      const covered = (b) => { for (let i = Math.floor(b[0] / 16); i <= b[2] / 16; i++) for (let j = Math.floor(b[1] / 16); j <= b[3] / 16; j++) if (held.has(i + ':' + j)) return true; return false; };
      const least = k > 900 ? 0 : k > 420 ? 1500 : k > 180 ? 9000 : k > 90 ? 60000 : k > 45 ? 200000 : k > 18 ? 700000 : 1500000;
      c.lineJoin = 'round';
      for (const t of towns) {
        if (t.pop < least || own.has(t.name)) continue;
        const px = t.x * k, py = t.y * k;
        if (!inside(px, py, 300)) continue;
        const size = t.pop > 700000 ? 13 : t.pop > 60000 ? 12 : 11, tw = tag(t.name, size, 500);
        const b = [px - 4, py - 8, px + 9 + tw, py + 8];
        if (covered(b) || clash(b)) continue;
        busy.push(b);
        c.beginPath(); c.arc(px, py, 2, 0, 7); c.fillStyle = '#8b93a7'; c.fill();
        c.strokeStyle = 'rgba(255,255,255,.9)'; c.lineWidth = 3; c.strokeText(t.name, px + 6, py);
        c.fillStyle = '#6b7389'; c.fillText(t.name, px + 6, py);
      }
      for (const g of rings) {
        if (g.s.people.length < 2 || !inside(g.x, g.y, g.R + 4)) continue;
        c.beginPath(); c.arc(g.x, g.y, g.R, 0, 7); c.fillStyle = 'rgba(255,255,255,.86)'; c.fill();
        c.strokeStyle = '#c5d6fb'; c.lineWidth = 1; c.stroke();
      }
      for (const g of rings) {
        if (Math.hypot(g.x - g.hx, g.y - g.hy) > g.R * 0.6) {         // коло відсунуто: риска до справжнього місця
          c.beginPath(); c.moveTo(g.hx, g.hy); c.lineTo(g.x, g.y); c.strokeStyle = '#8fb1f8'; c.lineWidth = 1.2; c.stroke();
          c.beginPath(); c.arc(g.hx, g.hy, 2.4, 0, 7); c.fillStyle = '#5b84dc'; c.fill();
        }
      }
      for (const d of dots) {
        if (!inside(d.x, d.y, ring + 8)) continue;
        const [id, , sex, , , about] = d.who;
        c.beginPath(); c.arc(d.x, d.y, r, 0, 7);
        c.fillStyle = about ? '#fff' : FILL[sex]; c.fill();
        c.strokeStyle = EDGE[sex]; c.lineWidth = Math.max(1, r * 0.28);
        c.stroke();
        if (picked && id === picked) {
          c.beginPath(); c.arc(d.x, d.y, r + 4, 0, 7); c.strokeStyle = '#d97706'; c.lineWidth = 3; c.stroke();
        }
      }
      for (const [b, text] of labels) {
        c.beginPath();
        const [l, t, q, m] = b, a = 10;
        c.moveTo(l + a, t); c.arcTo(q, t, q, m, a); c.arcTo(q, m, l, m, a); c.arcTo(l, m, l, t, a); c.arcTo(l, t, q, t, a); c.closePath();
        c.fillStyle = 'rgba(255,255,255,.94)'; c.fill(); c.strokeStyle = '#8fb1f8'; c.lineWidth = 1; c.stroke();
        c.font = '600 12.5px ' + FONT; c.fillStyle = '#0f172a'; c.fillText(text, l + 7, (t + m) / 2 + 0.5);
      }
      c.restore();
    }

    // --- вікно карти -------------------------------------------------------------------------------------------
    const view = { x: 0, y: 0, k: 1 };                                // x, y – середина в градусах
    let W = 0, H = 0, asked = 0, open = null;
    const person = () => (tree && tree.dataset.person) || '';
    function limit() {
      view.k = Math.min(MAX, Math.max(view.k, W / (east - west), H / (bottom - top)));
      const w = W / view.k / 2, h = H / view.k / 2;
      view.x = Math.min(east - w, Math.max(west + w, view.x));
      view.y = Math.min(bottom - h, Math.max(top + h, view.y));
    }
    function redraw() {
      if (asked) return;
      asked = requestAnimationFrame(() => {
        asked = 0;
        const sharp = window.devicePixelRatio || 1, c = canvas.getContext('2d');
        c.setTransform(sharp, 0, 0, sharp, 0, 0);
        paint(c, view.k, view.x * view.k - W / 2, view.y * view.k - H / 2, W, H, person());
      });
    }
    // Де живе більшість: з цього починаємо, щоб кілька далеких місць не стиснули решту
    function main() {
      const mid = (key) => {
        const s = [...spots].sort((a, b) => a[key] - b[key]), all = s.reduce((n, v) => n + v.people.length, 0);
        let n = 0;
        return s.find((v) => (n += v.people.length) * 2 >= all)[key];
      };
      const x = mid('x'), y = mid('y'), all = spots.reduce((n, v) => n + v.people.length, 0), out = [];
      let n = 0;
      for (const s of [...spots].sort((a, b) => Math.hypot(a.x - x, a.y - y) - Math.hypot(b.x - x, b.y - y))) {
        if (n >= all * 0.95) break;
        out.push(s); n += s.people.length;
      }
      return out;
    }
    function fit(list) {
      const mine = new Set(list);
      view.k = list.length > 1 ? W / (east - west) : 950;
      for (let i = 0; i < 12; i++) {                                   // розмір кіл не залежить від масштабу, тому уточнюємо
        const r = place(view.k).rings.filter((g) => mine.has(g.s));
        const x0 = Math.min(...r.map((g) => g.x - g.R)), x1 = Math.max(...r.map((g) => g.x + g.R));
        const y0 = Math.min(...r.map((g) => g.y - g.R)) - 26, y1 = Math.max(...r.map((g) => g.y + g.R));
        view.x = (x0 + x1) / 2 / view.k; view.y = (y0 + y1) / 2 / view.k;
        if (list.length < 2) break;
        view.k = Math.min(1400, view.k * Math.min((W - 90) / (x1 - x0), (H - 50) / (y1 - y0)) ** 0.8);
      }
      limit(); hide(); redraw();
    }
    function zoom(by, px = W / 2, py = H / 2) {
      const mx = view.x + (px - W / 2) / view.k, my = view.y + (py - H / 2) / view.k;
      view.k *= by; limit();
      view.x = mx - (px - W / 2) / view.k; view.y = my - (py - H / 2) / view.k;
      limit(); hide(); redraw();
    }
    let ready = false;
    new ResizeObserver(() => {
      W = box.clientWidth; H = box.clientHeight;
      if (!W || !H) return;
      const sharp = window.devicePixelRatio || 1;
      canvas.width = Math.round(W * sharp); canvas.height = Math.round(H * sharp);
      if (!ready) { ready = true; section.ftPoster = poster; fit(main()); } else { limit(); redraw(); }
    }).observe(box);

    // --- хто це ------------------------------------------------------------------------------------------------
    function find(px, py) {
      const x = view.x * view.k - W / 2 + px, y = view.y * view.k - H / 2 + py, near = radius(view.k) * 1.25;
      let best = null, far = near * near;
      for (const d of place(view.k).dots) { const q = (d.x - x) ** 2 + (d.y - y) ** 2; if (q <= far) { far = q; best = d; } }
      return best;
    }
    function hide() { open = null; tip.hidden = true; tip.classList.remove('is-open'); }
    function show(d, stay) {
      const [id, name, sex, dates, where, about] = d.who;
      tip.replaceChildren();
      const add = (tag, text) => { const e = document.createElement(tag); e.textContent = text; tip.append(e); return e; };
      add('b', name);
      if (dates) add('div', dates);
      add('div', where + (about ? ' – на карті приблизно' : ''));
      if (stay && tree && tree.ftGo) {
        const go = add('button', 'Показати в дереві');
        go.type = 'button'; go.className = 'btn'; go.onclick = () => tree.ftGo(id);
      }
      tip.classList.toggle('is-female', sex === 'f');
      tip.classList.toggle('is-open', Boolean(stay));
      tip.hidden = false;
      open = stay ? d : null;
      const px = d.x - view.x * view.k + W / 2, py = d.y - view.y * view.k + H / 2, r = radius(view.k) + 8;
      tip.style.left = Math.max(6, Math.min(W - tip.offsetWidth - 6, px - tip.offsetWidth / 2)) + 'px';
      tip.style.top = (py - r - tip.offsetHeight > 6 ? py - r - tip.offsetHeight : py + r) + 'px';
    }
    const at = (e) => { const b = canvas.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    const fingers = new Map();
    let down = null;
    canvas.addEventListener('pointerdown', (e) => {
      if (e.button) return;
      fingers.set(e.pointerId, at(e));
      canvas.setPointerCapture(e.pointerId);
      down = fingers.size === 1 ? { at: at(e), x: view.x, y: view.y, moved: false } : null;
    });
    canvas.addEventListener('pointermove', (e) => {
      const p = at(e);
      if (fingers.size === 2 && fingers.has(e.pointerId)) {            // два пальці на сенсорному екрані
        const span = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
        const was = span(); fingers.set(e.pointerId, p);
        const [a, b] = [...fingers.values()];
        if (was > 0) zoom(span() / was, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
        return;
      }
      if (down) {
        const dx = p[0] - down.at[0], dy = p[1] - down.at[1];
        if (!down.moved && Math.hypot(dx, dy) < 4) return;
        if (!down.moved) { down.moved = true; hide(); canvas.classList.add('is-panning'); }
        view.x = down.x - dx / view.k; view.y = down.y - dy / view.k;
        limit(); redraw();
        return;
      }
      if (open) return;
      const d = find(...p);
      canvas.classList.toggle('is-person', Boolean(d));
      if (d) show(d, false); else hide();
    });
    const up = (e) => {
      fingers.delete(e.pointerId);
      canvas.classList.remove('is-panning');
      if (down && !down.moved && e.type === 'pointerup') { const d = find(...at(e)); if (d) show(d, true); else hide(); }
      down = null;
    };
    canvas.addEventListener('pointerup', up);
    canvas.addEventListener('pointercancel', up);
    canvas.addEventListener('pointerleave', () => { if (!open && !down) hide(); });
    canvas.addEventListener('dblclick', (e) => zoom(2, ...at(e)));
    // звичайне гортання рухає сторінку, як і над деревом; щипок на тачпаді змінює масштаб
    canvas.addEventListener('wheel', (e) => { if (e.ctrlKey) { e.preventDefault(); zoom(Math.exp(-e.deltaY * 0.01), ...at(e)); } }, { passive: false });
    let pinch = 1;
    canvas.addEventListener('gesturestart', (e) => { e.preventDefault(); pinch = 1; });
    canvas.addEventListener('gesturechange', (e) => { e.preventDefault(); zoom(e.scale / pinch, ...at(e)); pinch = e.scale; });
    canvas.addEventListener('keydown', (e) => {
      const step = 80 / view.k, go = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
      if (go) { view.x += go[0]; view.y += go[1]; limit(); hide(); redraw(); }
      else if (e.key === '+' || e.key === '=') zoom(1.5); else if (e.key === '-') zoom(1 / 1.5); else return;
      e.preventDefault();
    });
    section.addEventListener('click', (e) => {
      const b = e.target.closest('[data-bm-zoom], [data-bm-spot], [data-bm-all]');
      if (!b) return;
      if (b.dataset.bmZoom) zoom(Number(b.dataset.bmZoom));
      else if (b.dataset.bmSpot) fit([spots[b.dataset.bmSpot]]);
      else fit(spots);
    });
    if (tree) tree.addEventListener('ft-person', redraw);

    // --- для друку: те, що зараз у вікні, але з більшою картою точки й написи лишаються того самого розміру -----
    const poster = (width) => {                                       // width – точок завширшки
      const k = view.k * width / W, vx = view.x, vy = view.y;
      return { title: 'Місця народження', ratio: H / W, stretch: true, sheets: 2,
        hint: 'Друкується та частина карти, яку зараз видно у вікні. Що більше аркушів, то більше сіл і підписів.',
        paint: (c, x, y, w, h, height) => {
          paint(c, k, vx * k - width / 2 + x, vy * k - height / 2 + y, w, h, '');
          legend(c, 16 - x, height - 60 - y, w, h);
        } };
    };
    // Назва й умовні знаки в лівому нижньому куті плаката
    function legend(c, x, y, w, h) {
      const all = spots.flatMap((s) => s.people), n = (sex) => all.filter((p) => p[2] === sex).length;
      const items = [['Чоловіки', FILL.m, EDGE.m, n('m')], ['Жінки', FILL.f, EDGE.f, n('f')], ['Стать невідома', FILL[''], EDGE[''], n('')],
        ['Місце приблизне', '#fff', '#64748b', all.some((p) => p[5])]].filter((i) => i[3]);
      c.save();
      c.beginPath(); c.rect(0, 0, w, h); c.clip();
      c.textBaseline = 'middle'; c.font = '12px ' + FONT;
      const wide = items.reduce((sum, i) => sum + c.measureText(i[0]).width + 34, 6);
      c.fillStyle = 'rgba(255,255,255,.95)'; c.strokeStyle = '#8fb1f8'; c.lineWidth = 1;
      c.beginPath(); c.rect(x, y, wide, 46); c.fill(); c.stroke();
      c.font = '600 13px ' + FONT; c.fillStyle = '#0f172a';
      c.fillText('Місця народження. Одна точка – одна людина', x + 10, y + 14, wide - 20);
      c.font = '12px ' + FONT;
      let at = x + 15;
      for (const [text, fill, edge] of items) {
        c.beginPath(); c.arc(at, y + 33, 4.5, 0, 7); c.fillStyle = fill; c.fill(); c.strokeStyle = edge; c.lineWidth = 1.4; c.stroke();
        c.fillStyle = '#0f172a'; c.fillText(text, at + 9, y + 33.5); at += c.measureText(text).width + 34;
      }
      c.restore();
    }
  }
  document.querySelectorAll('.bm').forEach((s) => start(s));
})();
