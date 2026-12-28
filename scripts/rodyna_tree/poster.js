/*
 * Друк великого зображення на кількох аркушах: PDF, який роздруковують, розрізають і склеюють.
 * Кнопка data-poster="map" бере карту (birth_map.js), data-poster="tree" – розкрите дерево (graph_png.js).
 *
 * Аркуші названо, як клітинки шахівниці: ряд – літера, місце в ряду – число. Праворуч і знизу кожного аркуша, де є сусід,
 * – поле для клею з назвою аркуша, який сюди лягає; на ньому блідо повторено малюнок, щоб краї зійшлися. Ліворуч і
 * зверху сусіда – лінія розрізу з підписом, куди його клеїти. Файл PDF складаємо самі: сторінка – одне зображення.
 */
(() => {
  const PAPER = { A4: [210, 297], A3: [297, 420] };
  const EDGE = 7, GLUE = 12, BLEED = 2;                       // мм: недрукований край, поле для клею, запас за лінією розрізу
  const PX = 0.28;                                            // мм в одній точці малюнка
  const DOTS = 220 / 25.4;                                    // точок на мм у PDF
  const ROWS = 'АБВГДЕЖИКЛМНПРСТ', MOST = 80;
  const FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
  const pause = () => new Promise((go) => setTimeout(go, 10));

  function plan(poster, paper, turn, cols) {
    const [a, b] = PAPER[paper], shape = poster(1000).ratio;
    const lay = (wide) => {
      const pw = wide ? b : a, ph = wide ? a : b, w = pw - 2 * EDGE - GLUE, h = ph - 2 * EDGE - GLUE;
      const need = shape * cols * w / h, rows = Math.max(1, Math.ceil(need - 0.02));          // нічого не обрізаємо
      return { pw, ph, w, h, rows, full: need / rows };
    };
    const across = lay(true), along = lay(false);                    // автоматично – так, щоб лишалося менше порожнього
    const { pw, ph, w, h, rows } = turn === 'wide' || (turn === 'auto' && across.full >= along.full) ? across : along;
    const width = cols * w / PX, height = rows * h / PX, art = poster(width);
    const shift = art.stretch ? 0 : (height - art.ratio * width) / 2;
    return { art, pw, ph, w, h, cols, rows, width, height, total: rows * cols,
      name: (r, c) => ROWS[r] + (c + 1),
      // шматок плаката в міліметрах від його лівого верхнього кута
      paint: (c, x, y, pwide, phigh) => {
        c.save(); c.scale(PX, PX);
        art.paint(c, x / PX, y / PX - shift, pwide / PX, phigh / PX, height);
        c.restore();
      } };
  }

  function text(c, s, x, y, size, o = {}) {
    c.save();
    c.translate(x, y); c.rotate(o.turn || 0);
    c.font = (o.bold ? '600 ' : '') + size + 'px ' + FONT;
    c.fillStyle = o.color || '#334155'; c.textAlign = o.align || 'center'; c.textBaseline = 'middle';
    c.fillText(s, 0, 0, o.max);
    c.restore();
  }
  function line(c, x0, y0, x1, y1, color, width, dash) {
    c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1);
    c.strokeStyle = color; c.lineWidth = width; c.setLineDash(dash || []); c.stroke(); c.setLineDash([]);
  }

  // Поле для клею: блідий малюнок, навскісні лінії й підпис
  function glue(c, p, x, y, w, h, px, py, next, side) {
    c.save();
    c.beginPath(); c.rect(x, y, w, h); c.clip();
    c.save(); c.translate(x, y); p.paint(c, px, py, w, h); c.restore();
    c.fillStyle = 'rgba(255,255,255,.66)'; c.fillRect(x, y, w, h);
    for (let i = -h; i < w; i += 5) line(c, x + i, y + h, x + i + h, y, 'rgba(100,116,139,.28)', 0.2);
    const along = side === 'right' ? h : w, times = Math.max(1, Math.round(along / 90));
    const says = 'КЛЕЙ ТУТ  ·  сюди аркуш ' + next + (side === 'right' ? ', лівим краєм' : ', верхнім краєм');
    for (let i = 0; i < times; i++) {
      const at = (i + 0.5) * along / times, cx = side === 'right' ? x + w / 2 : x + at, cy = side === 'right' ? y + at : y + h / 2;
      c.save(); c.translate(cx, cy); if (side === 'right') c.rotate(-Math.PI / 2);
      c.font = '600 3.6px ' + FONT;
      const tw = c.measureText(says).width + 5;
      c.fillStyle = 'rgba(255,255,255,.92)'; c.fillRect(-tw / 2, -3, tw, 6);
      c.restore();
      text(c, says, cx, cy, 3.6, { bold: true, turn: side === 'right' ? -Math.PI / 2 : 0 });
    }
    c.restore();
    c.strokeStyle = '#94a3b8'; c.lineWidth = 0.2; c.strokeRect(x, y, w, h);
  }

  function sheet(c, p, r, q, title) {
    const { w, h, pw, ph } = p, E = EDGE, id = p.name(r, q), n = r * p.cols + q + 1;
    const left = q > 0, up = r > 0, right = q < p.cols - 1, down = r < p.rows - 1;
    const bl = left ? BLEED : 0, bt = up ? BLEED : 0;
    c.save(); c.translate(E - bl, E - bt); p.paint(c, q * w - bl, r * h - bt, w + bl, h + bt); c.restore();
    if (right) glue(c, p, E + w, E, GLUE, h, (q + 1) * w, r * h, p.name(r, q + 1), 'right');
    if (down) glue(c, p, E, E + h, w, GLUE, q * w, (r + 1) * h, p.name(r + 1, q), 'down');
    // лінія розрізу продовжена на весь аркуш, щоб було куди прикласти лінійку
    if (left) {
      line(c, E, 0, E, ph, '#dc2626', 0.25, [2.5, 1.5]);
      text(c, 'РІЗАТИ ПО ЛІНІЇ  ·  цей край – на поле аркуша ' + p.name(r, q - 1), 2.6, E + h / 2, 2.8, { turn: -Math.PI / 2, color: '#b91c1c' });
    }
    if (up) {
      line(c, 0, E, pw, E, '#dc2626', 0.25, [2.5, 1.5]);
      text(c, 'РІЗАТИ ПО ЛІНІЇ  ·  цей край – на поле аркуша ' + p.name(r - 1, q), E + w / 2, 2.6, 2.8, { color: '#b91c1c' });
    }
    if (p.total > 1) {
      const y = down ? ph - E / 2 : ph - E - GLUE / 2;
      text(c, 'Аркуш ' + id, E + 4, y, 4, { bold: true, align: 'left' });
      text(c, n + ' з ' + p.total + '  ·  ' + title, E + 29, y, 3, { align: 'left', color: '#64748b', max: w - 35 });
    }
  }

  function scheme(c, p, x, y, w, h) {
    const k = Math.min(w / (p.cols * p.w), h / (p.rows * p.h)), W = p.cols * p.w, H = p.rows * p.h;
    c.save(); c.translate(x + (w - W * k) / 2, y + (h - H * k) / 2); c.scale(k, k);
    c.fillStyle = '#fff'; c.fillRect(0, 0, W, H);
    p.paint(c, 0, 0, W, H);
    for (let i = 1; i < p.cols; i++) line(c, i * p.w, 0, i * p.w, H, '#dc2626', 0.5 / k, [2 / k, 1.4 / k]);
    for (let i = 1; i < p.rows; i++) line(c, 0, i * p.h, W, i * p.h, '#dc2626', 0.5 / k, [2 / k, 1.4 / k]);
    c.strokeStyle = '#8fb1f8'; c.lineWidth = 0.5 / k; c.strokeRect(0, 0, W, H);
    const size = Math.min(p.w * 0.22, p.h * 0.3, 9 / k);
    if (p.total > 1) for (let r = 0; r < p.rows; r++) for (let q = 0; q < p.cols; q++) {
      const cx = (q + 0.5) * p.w, cy = (r + 0.5) * p.h;
      c.beginPath(); c.arc(cx, cy, size * 0.95, 0, 7); c.fillStyle = 'rgba(255,255,255,.88)'; c.fill();
      text(c, p.name(r, q), cx, cy, size, { bold: true, color: '#0f172a' });
    }
    c.restore();
  }

  function guide(c, p, title, paper) {
    const { pw, ph } = p, L = 15;
    text(c, title, L, 17, 7, { bold: true, align: 'left', color: '#0f172a', max: pw - 2 * L });
    text(c, 'Як скласти: ' + p.total + ' арк. ' + paper + ', разом ' + Math.round(p.cols * p.w / 10) + ' × ' + Math.round(p.rows * p.h / 10) + ' см', L, 26, 4.2, { align: 'left' });
    const steps = [
      '1.  Друкуйте в масштабі 100 % («Реальний розмір»), не «За розміром сторінки».',
      '2.  На кожному аркуші відріжте лівий і верхній край по червоній лінії, якщо вона там є.',
      '     Праві й нижні смуги зі штрихуванням не відрізайте – це поля для клею.',
      '3.  Складіть кожен ряд: ' + (p.cols > 1 ? 'на поле аркуша А1 наклейте А2' + (p.cols > 2 ? ', на поле А2 – А3 і так далі.' : '.') : 'у ряду один аркуш, клеїти не треба.'),
      '4.  Склейте ряди згори вниз: ' + (p.rows > 1 ? 'на нижнє поле ряду А наклейте ряд Б' + (p.rows > 2 ? ', далі – В і так далі.' : '.') : 'ряд один, клеїти не треба.'),
      '     На полі написано, який аркуш сюди лягає; блідий малюнок має збігтися з краєм.'];
    const foot = ph - 24, first = foot - 12 - steps.length * 6.6;
    scheme(c, p, L, 34, pw - 2 * L, first - 42);
    steps.forEach((s, i) => text(c, s, L, first + i * 6.6, 3.9, { align: 'left', color: '#0f172a', max: pw - 2 * L }));
    line(c, L, foot, L + 100, foot, '#0f172a', 0.4);
    for (let i = 0; i <= 10; i++) line(c, L + i * 10, foot - (i % 5 ? 1.5 : 3), L + i * 10, foot, '#0f172a', 0.3);
    text(c, 'Перевірка: ця лінійка на папері має бути завдовжки рівно 10 см.', L, foot + 6, 3.4, { align: 'left', color: '#64748b', max: pw - 2 * L });
  }

  async function page(p, draw) {
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(p.pw * DOTS); canvas.height = Math.round(p.ph * DOTS);
    const c = canvas.getContext('2d');
    c.fillStyle = '#fff'; c.fillRect(0, 0, canvas.width, canvas.height);
    c.scale(DOTS, DOTS);
    draw(c);
    const blob = await new Promise((ok) => canvas.toBlob(ok, 'image/jpeg', 0.93));
    if (!blob) throw new Error('порожнє зображення');
    const out = { w: canvas.width, h: canvas.height, data: new Uint8Array(await blob.arrayBuffer()) };
    canvas.width = canvas.height = 0;                          // Safari тримає пам'ять полотна, доки його не зменшити
    return out;
  }

  function pdf(pages, pw, ph) {
    const parts = [], starts = [], enc = new TextEncoder(), pt = (mm) => (mm * 72 / 25.4).toFixed(2);
    let size = 0;
    const put = (d) => { const b = typeof d === 'string' ? enc.encode(d) : d; parts.push(b); size += b.length; };
    const object = (n, head, body) => {
      starts[n] = size;
      put(n + ' 0 obj\n' + head + '\n');
      if (body) { put('stream\n'); put(body); put('\nendstream\n'); }
      put('endobj\n');
    };
    put('%PDF-1.4\n'); put(new Uint8Array([37, 226, 227, 207, 211, 10]));
    object(1, '<< /Type /Catalog /Pages 2 0 R /ViewerPreferences << /PrintScaling /None >> >>');
    object(2, '<< /Type /Pages /Count ' + pages.length + ' /Kids [' + pages.map((_, i) => (3 + i * 3) + ' 0 R').join(' ') + '] >>');
    pages.forEach((p, i) => {
      const n = 3 + i * 3, show = enc.encode('q ' + pt(pw) + ' 0 0 ' + pt(ph) + ' 0 0 cm /I Do Q');
      object(n, '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + pt(pw) + ' ' + pt(ph) + '] /Contents ' + (n + 1) + ' 0 R /Resources << /XObject << /I ' + (n + 2) + ' 0 R >> >> >>');
      object(n + 1, '<< /Length ' + show.length + ' >>', show);
      object(n + 2, '<< /Type /XObject /Subtype /Image /Width ' + p.w + ' /Height ' + p.h + ' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ' + p.data.length + ' >>', p.data);
    });
    const at = size;
    put('xref\n0 ' + starts.length + '\n0000000000 65535 f \n' + starts.slice(1).map((s) => String(s).padStart(10, '0') + ' 00000 n \n').join(''));
    put('trailer\n<< /Size ' + starts.length + ' /Root 1 0 R >>\nstartxref\n' + at + '\n%%EOF\n');
    return new Blob(parts, { type: 'application/pdf' });
  }

  async function build(p, title, paper, tell) {
    const pages = [], draws = [];
    if (p.total > 1) draws.push((c) => guide(c, p, title, paper));
    for (let r = 0; r < p.rows; r++) for (let q = 0; q < p.cols; q++) draws.push((c) => sheet(c, p, r, q, title));
    for (const d of draws) { tell(pages.length + 1, draws.length); await pause(); pages.push(await page(p, d)); }
    return pdf(pages, p.pw, p.ph);
  }

  let box = null;
  function dialog(poster, name) {
    if (box) box.remove();
    const what = poster(1000), title = what.title + (name && !what.alone && name !== what.title ? ' – ' + name : '');
    box = document.createElement('dialog');
    box.className = 'po';
    box.innerHTML = '<h2>Друк на аркушах</h2><div class="po-row">' +
      '<label>Папір<select data-po="paper"><option>A4</option><option>A3</option></select></label>' +
      '<label>Аркуш<select data-po="turn"><option value="auto">Автоматично</option><option value="wide">Горизонтально</option><option value="tall">Вертикально</option></select></label>' +
      '<label>Аркушів завширшки<span class="po-size"><button type="button" class="btn" data-po="less" aria-label="Менше">−</button><output></output>' +
      '<button type="button" class="btn" data-po="more" aria-label="Більше">+</button></span></label></div>' +
      '<canvas></canvas><div class="po-says"></div><div class="muted small">' + what.hint + '</div>' +
      '<div class="po-end"><button type="button" class="btn" data-po="close">Закрити</button><button type="button" class="btn po-go" data-po="go">Зберегти PDF</button></div>';
    document.body.append(box);
    const get = (k) => box.querySelector('[data-po="' + k + '"]'), canvas = box.querySelector('canvas'), says = box.querySelector('.po-says');
    let cols = Math.max(1, Math.min(24, Math.round(what.sheets || 2))), p, working = false;
    // дерево: трохи вужче, якщо так зникає майже порожній ряд аркушів
    if (!what.stretch) for (let c = cols, least = Infinity; c >= Math.max(1, cols * 0.8 - 0.5); c--) {
      const total = plan(poster, 'A4', 'auto', c).total;
      if (total < least * 0.85) { least = total; what.best = c; }
    }
    cols = what.best || cols;
    function show() {
      p = plan(poster, get('paper').value, get('turn').value, cols);
      const fits = p.total <= MOST && p.rows <= ROWS.length;
      box.querySelector('output').textContent = cols;
      get('less').disabled = working || cols < 2; get('more').disabled = working || !fits || cols > 39; get('go').disabled = working || !fits;
      says.textContent = fits ? 'Аркушів: ' + p.total + ' (' + p.cols + ' × ' + p.rows + '). Склеєний розмір – ' + Math.round(p.cols * p.w / 10) + ' × ' + Math.round(p.rows * p.h / 10) + ' см.' + (p.art.card ? ' Картка людини – ' + Math.round(p.art.card * PX) + ' мм завширшки.' : '')
        : 'Забагато аркушів: ' + p.total + '. Зменште ширину.';
      const sharp = window.devicePixelRatio || 1, W = canvas.clientWidth, H = Math.round(Math.min(window.innerHeight * 0.42, 360));
      canvas.style.height = H + 'px'; canvas.width = W * sharp; canvas.height = H * sharp;
      const c = canvas.getContext('2d');
      c.scale(sharp, sharp);
      if (fits) scheme(c, p, 12, 12, W - 24, H - 24);
    }
    box.addEventListener('change', show);
    box.addEventListener('cancel', (e) => { if (working) e.preventDefault(); });
    box.addEventListener('click', async (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.po === 'less') { cols--; show(); }
      if (b.dataset.po === 'more') { cols++; show(); }
      if (b.dataset.po === 'close' && !working) box.close();
      if (b.dataset.po !== 'go' || working) return;
      working = true; show();
      box.querySelectorAll('select, [data-po="close"]').forEach((x) => { x.disabled = true; });
      try {
        const url = URL.createObjectURL(await build(p, title, get('paper').value, (n, all) => { b.textContent = 'Аркуш ' + n + ' з ' + all + '…'; }));
        const a = document.createElement('a');
        a.href = url; a.download = title.replace(/[\\/:*?"<>|]/g, ' ').replace(/ +/g, ' ') + '.pdf';
        document.body.append(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 60000);
        says.textContent = 'Готово. Друкуйте в масштабі 100 %.';
      } catch (err) {
        says.textContent = 'Не вдалося створити PDF: ' + err.message;
      }
      const done = says.textContent;
      working = false; b.textContent = 'Зберегти PDF';
      box.querySelectorAll('select, [data-po="close"]').forEach((x) => { x.disabled = false; });
      show(); says.textContent = done;
    });
    box.showModal();
    show();
  }

  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-poster]');
    if (!b) return;
    const from = document.querySelector(b.dataset.poster === 'map' ? '.bm' : '.ft-wrap');
    if (from && from.ftPoster) dialog(from.ftPoster, (document.querySelector('h1') || {}).textContent || '');
  });
  window.rodynaPoster = { plan, build };                       // для перевірки
})();
