/*
 * Зображення дерева: кнопка з data-save-png="назва.png" зберігає все полотно, яке зараз розкрите, – і те, що за межами
 * вікна, незалежно від масштабу. Працює без інтернету.
 *
 * Картки, лінії й написи малюються на canvas за їхнім справжнім місцем і стилем на сторінці. Коротший шлях – сторінка
 * всередині SVG (foreignObject) – не годиться: у WebKit (Safari, додаток для Mac) він зсуває рамки й обрізає низ.
 * Вміє те, що є на полотні: тло й градієнти, однакову з усіх боків рамку, заокруглення, тіні, прозорість, текст.
 */
(() => {
  const SCALE = 2;              // чіткість: удвічі більше точок, ніж на екрані при 100 %
  const AREA = 1.2e8;           // більших зображень браузери не малюють або їм бракує пам'яті
  const SIDE = 32000;
  const px = (v) => parseFloat(v) || 0;
  const seen = (color) => color && color !== 'transparent' && !/^rgba\(.*, 0\)$/.test(color);

  // «a(1, 2) 3, b» → ['a(1, 2) 3', 'b']: коми в дужках не рахуються
  function split(value) {
    const out = [''];
    let deep = 0;
    for (const ch of value) {
      if (ch === '(') deep++;
      if (ch === ')') deep--;
      if (ch === ',' && !deep) out.push(''); else out[out.length - 1] += ch;
    }
    return out.map((x) => x.trim());
  }
  function rounded(c, b, r) {
    const q = Math.max(0, Math.min(r, b.w / 2, b.h / 2));
    c.moveTo(b.x + q, b.y);
    c.arcTo(b.x + b.w, b.y, b.x + b.w, b.y + b.h, q);
    c.arcTo(b.x + b.w, b.y + b.h, b.x, b.y + b.h, q);
    c.arcTo(b.x, b.y + b.h, b.x, b.y, q);
    c.arcTo(b.x, b.y, b.x + b.w, b.y, q);
    c.closePath();
  }
  const grow = (b, n) => ({ x: b.x - n, y: b.y - n, w: b.w + 2 * n, h: b.h + 2 * n });

  function gradient(c, image, b) {
    const m = image.match(/^(repeating-)?linear-gradient\((.*)\)$/);
    if (!m) return null;
    const parts = split(m[2]);
    const angle = /deg$/.test(parts[0]) ? px(parts.shift()) * Math.PI / 180 : Math.PI;
    const sin = Math.sin(angle), cos = Math.cos(angle);
    const long = Math.abs(b.w * sin) + Math.abs(b.h * cos), x = b.x + b.w / 2, y = b.y + b.h / 2;
    const fill = c.createLinearGradient(x - sin * long / 2, y + cos * long / 2, x + sin * long / 2, y - cos * long / 2);
    const stops = parts.map((part, i) => {
      const at = part.match(/ ([\d.]+)(px|%)$/);
      return { color: at ? part.slice(0, at.index) : part,
        at: at ? px(at[1]) / (at[2] === '%' ? 100 : long) : i / Math.max(1, parts.length - 1) };
    });
    const turn = m[1] ? stops[stops.length - 1].at : 0;
    for (let from = 0; from <= 1; from += turn) {
      for (const s of stops) if (from + s.at <= 1) fill.addColorStop(from + s.at, s.color);
      if (!(turn > 0)) break;
    }
    return fill;
  }

  function shadows(c, value, b, r, k) {
    for (const one of value === 'none' ? [] : split(value).reverse()) {
      const color = (one.match(/^(rgba?\([^)]*\)|#\w+)/) || [])[0];
      if (!color || /inset/.test(one)) continue;
      const [dx, dy, blur, spread] = one.slice(color.length).trim().split(/\s+/).map(px);
      const area = grow({ ...b, x: b.x + dx, y: b.y + dy }, spread);
      c.save();
      c.beginPath();                                       // тінь лише зовні картки
      const wide = grow(area, blur * 2 + 20);
      c.rect(wide.x, wide.y, wide.w, wide.h);
      rounded(c, b, r);
      c.clip('evenodd');
      c.beginPath();
      if (blur) {                                          // сама фігура далеко за краєм, на полотно лягає лише розмита тінь
        const far = 1e5;
        c.shadowColor = color;
        c.shadowBlur = blur * k;
        c.shadowOffsetX = far * k;
        rounded(c, { ...area, x: area.x - far }, r + spread);
        c.fillStyle = '#000';
      } else {
        rounded(c, area, r + spread);
        c.fillStyle = color;
      }
      c.fill();
      c.restore();
    }
  }

  // Рядки тексту – так, як їх розбив браузер; кожне слово (а з розрядкою – кожна літера) на своєму місці.
  function text(c, node, cs, place, box) {
    const raw = node.data, range = document.createRange(), lines = [];
    const letters = px(cs.letterSpacing) !== 0;
    for (const m of raw.matchAll(letters ? /\S/gu : /\S+/g)) {
      const bits = [];                                     // довге слово браузер міг розірвати між рядками
      for (let i = m.index; i < m.index + m[0].length; i++) {
        range.setStart(node, i);
        range.setEnd(node, i + 1);
        const r = range.getClientRects()[0];
        if (!r) continue;
        const last = bits[bits.length - 1];
        if (last && Math.abs(last.r.top - r.top) < 2) last.s += raw[i]; else bits.push({ r, s: raw[i] });
      }
      for (const bit of bits) {
        const at = place(bit.r), line = lines.find((l) => Math.abs(l.y - at.y) < 2);
        const word = { x: at.x, s: cs.textTransform === 'uppercase' ? bit.s.toUpperCase() : bit.s };
        if (line) line.words.push(word); else lines.push({ y: at.y, h: at.h, words: [word] });
      }
    }
    const shown = box ? lines.filter((l) => l.y + l.h / 2 < box.y + box.h) : lines;
    if (shown.length && shown.length < lines.length) shown[shown.length - 1].words.slice(-1)[0].s += '…';
    c.font = [cs.fontStyle, cs.fontWeight, cs.fontSize, cs.fontFamily].join(' ');
    c.fillStyle = cs.color;
    c.textAlign = 'left';
    c.textBaseline = 'alphabetic';
    for (const l of shown) {
      for (const w of l.words) {
        const size = c.measureText(w.s), up = size.fontBoundingBoxAscent, down = size.fontBoundingBoxDescent;
        c.fillText(w.s, w.x, l.y + (l.h - up - down) / 2 + up);
      }
    }
  }

  function draw(c, el, place, k, box) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return;
    c.save();
    c.globalAlpha *= Number(cs.opacity);
    const b = place(el.getBoundingClientRect()), line = px(cs.borderTopWidth);
    const r = /%/.test(cs.borderTopLeftRadius) ? b.w * px(cs.borderTopLeftRadius) / 100 : px(cs.borderTopLeftRadius);
    if (b.w && b.h) {
      shadows(c, cs.boxShadow, b, r, k);
      c.beginPath();
      rounded(c, b, r);
      for (const fill of [seen(cs.backgroundColor) && cs.backgroundColor, gradient(c, cs.backgroundImage, grow(b, -line))]) {
        if (fill) { c.fillStyle = fill; c.fill(); }
      }
      if (line && cs.borderTopStyle !== 'none' && seen(cs.borderTopColor)) {
        c.beginPath();
        rounded(c, grow(b, -line / 2), r - line / 2);
        c.lineWidth = line;
        c.strokeStyle = cs.borderTopColor;
        c.setLineDash(cs.borderTopStyle === 'dashed' ? [line * 3, line * 2] : cs.borderTopStyle === 'dotted' ? [line, line] : []);
        c.stroke();
        c.setLineDash([]);
      }
      if (cs.overflowY !== 'visible') {
        box = grow(b, -line);
        c.beginPath();
        rounded(c, box, r - line);
        c.clip();
      }
    }
    for (const child of el.childNodes) {
      if (child.nodeType === 3) text(c, child, cs, place, box);
      else if (child instanceof HTMLElement) draw(c, child, place, k, box);
    }
    c.restore();
  }

  // Розмір розкритого дерева без масштабу
  function size(wrap) {
    const graph = wrap.querySelector('[data-ft-graph]');
    return { w: Number(graph.dataset.width), h: Number(graph.dataset.height) };
  }
  // Намалювати дерево на c; k – точок полотна в одній точці дерева; part – видимий шматок (решту не чіпаємо)
  function paint(wrap, c, k, part) {
    const graph = wrap.querySelector('[data-ft-graph]');
    const { w } = size(wrap);
    // місце на полотні без масштабу, з яким дерево зараз видно
    const zero = graph.getBoundingClientRect(), z = zero.width / w;
    const place = (r) => ({ x: (r.left - zero.left) / z, y: (r.top - zero.top) / z, w: r.width / z, h: r.height / z });
    for (const line of graph.querySelectorAll('.ft-graph-lines line')) {
      const cs = getComputedStyle(line);
      c.beginPath();
      c.moveTo(line.x1.baseVal.value, line.y1.baseVal.value);
      c.lineTo(line.x2.baseVal.value, line.y2.baseVal.value);
      c.strokeStyle = cs.stroke;
      c.lineWidth = px(cs.strokeWidth);
      c.setLineDash(cs.strokeDasharray === 'none' ? [] : cs.strokeDasharray.split(/[ ,]+/).map(px));
      c.stroke();
    }
    c.setLineDash([]);
    for (const node of graph.querySelectorAll('.ft-graph-node')) {
      const b = place(node.getBoundingClientRect()), m = 130;            // запас: підпис переходу на схемі зв'язку стоїть збоку від картки
      if (part && (b.x > part.x + part.w + m || b.x + b.w < part.x - m || b.y > part.y + part.h + m || b.y + b.h < part.y - m)) continue;
      draw(c, node, place, k, null);
    }
  }

  function picture(wrap) {
    const { w, h } = size(wrap), k = Math.min(SCALE, Math.sqrt(AREA / (w * h)), SIDE / Math.max(w, h));
    const canvas = document.createElement('canvas');
    canvas.width = Math.floor(w * k);
    canvas.height = Math.floor(h * k);
    const c = canvas.getContext('2d');
    if (!c) throw new Error('немає полотна');
    c.fillStyle = '#fff';
    c.fillRect(0, 0, canvas.width, canvas.height);
    c.scale(k, k);
    paint(wrap, c, k);
    return new Promise((ok, no) => canvas.toBlob((b) => (b ? ok(b) : no(new Error('порожнє зображення'))), 'image/png'));
  }

  // для друку на аркушах (poster.js): те саме дерево, розтягнуте на width точок
  const tree = document.querySelector('.ft-wrap');
  if (tree) tree.ftPoster = (width) => {
    const { w, h } = size(tree), pad = 24, z = width / (w + 2 * pad), card = tree.querySelector('.ft-graph-node');
    return { title: tree.ftScheme ? tree.ftScheme.name : 'Родинне дерево', alone: Boolean(tree.ftScheme), ratio: (h + 2 * pad) / (w + 2 * pad), sheets: w * 0.19 / 250,
      card: card ? card.offsetWidth * z : 0,
      hint: tree.ftScheme ? 'Друкується вся схема зв\'язку, разом із тим, що за межами вікна.' : 'Друкується все дерево, яке зараз розкрите, разом із тим, що за межами вікна.',
      paint: (c, x, y, pw, ph) => {
        c.save();
        c.beginPath(); c.rect(0, 0, pw, ph); c.clip();
        c.fillStyle = '#fff'; c.fillRect(0, 0, pw, ph);
        c.translate(-x, -y); c.scale(z, z); c.translate(pad, pad);
        const m = c.getTransform();
        paint(tree, c, Math.hypot(m.a, m.b), { x: x / z - pad, y: y / z - pad, w: pw / z, h: ph / z });
        c.restore();
      } };
  };

  document.addEventListener('click', async (e) => {
    const button = e.target.closest('[data-save-png]');
    const wrap = document.querySelector('.ft-wrap');
    if (!button || !wrap || button.disabled) return;
    const text = button.textContent;
    button.disabled = true;
    button.textContent = 'Малюю…';
    try {
      await new Promise((go) => setTimeout(go, 30));          // щоб напис на кнопці встиг змінитися
      const url = URL.createObjectURL(await picture(wrap));
      const a = document.createElement('a');
      a.href = url;
      a.download = wrap.ftScheme ? wrap.ftScheme.name.replace(/[\\/:*?"<>|]/g, ' ').replace(/ +/g, ' ') + '.png' : button.dataset.savePng;
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (err) {
      alert('Не вдалося створити зображення: дерево завелике для цього браузера.');
    }
    button.textContent = text;
    button.disabled = false;
  });
})();
