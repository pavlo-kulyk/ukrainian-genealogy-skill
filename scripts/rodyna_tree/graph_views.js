/*
 * Розгортання гілок на сторінці-файлі: «+N» перебудовує дерево навколо цієї людини й ставить її посередині.
 * Полотна вкладено в сторінку стиснутими (graph_views.py). Потрібні функції з family_tree.js.
 */
(() => {
  const START_SCALE = 0.7;
  const SCHEME_SCALE = 0.45;  // дрібніше картки схеми вже не прочитати
  const ZOOM_MS = 320;      // скільки триває зміна масштабу

  async function unpack(node) {
    const bytes = Uint8Array.from(atob(node.textContent.trim()), (c) => c.charCodeAt(0));
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'));
    return JSON.parse(await new Response(stream).text());
  }

  async function start() {
    const packed = document.querySelector('script[data-ft-views]');
    const wrap = document.querySelector('.ft-wrap');
    const tools = wrap && wrap.querySelector('.ft-graph-tools');
    if (!packed || !tools || !wrap.querySelector('[data-ft-graph-stage]')) return;
    let data;
    try { data = await unpack(packed); } catch (e) { return; }      // дуже старий браузер: дерево лишається нерухомим

    const pad = document.createElement('div');
    pad.className = 'ft-views-pad';
    wrap.classList.add('ft-wrap--views');
    const first = wrap.querySelector('[data-ft-graph-stage]');
    first.replaceWith(pad);
    pad.append(first);

    const nav = document.createElement('div');
    nav.className = 'ft-views-nav';
    nav.innerHTML = '<button type="button" class="btn btn-light ft-graph-tool" data-nav="back">← Назад</button>' +
      '<button type="button" class="btn btn-light ft-graph-tool" data-nav="home">На початок</button>' +
      '<span class="ft-views-name" aria-live="polite"></span>';
    tools.prepend(nav);
    const [back, home, label] = nav.children;

    const trail = [];
    let current = data.start;
    const firstPerson = wrap.dataset.start || '';          // порожньо – загальне дерево, спершу нікого не вибрано
    let treeScale = 0;                                     // масштаб дерева, поки на його місці схема зв'язку
    wrap.ftScheme = null;                                  // схема зв'язку двох людей (graph_path.js), якщо вона на полотні
    const graph = () => wrap.querySelector('[data-ft-graph]');
    const scale = () => Number(graph().dataset.scale || 1);
    const remember = () => trail.push({ view: current, person: wrap.dataset.person || '', scheme: wrap.ftScheme, at: { k: scale(), p: look() } });

    // Порожні поля навколо полотна: тоді посередині може стати й людина з самого краю.
    function setPad() {
      pad.style.padding = Math.round(wrap.clientHeight / 2) + 'px ' + Math.round(wrap.clientWidth / 2) + 'px';
    }
    function middle() {
      const box = wrap.getBoundingClientRect();
      return { x: box.left + wrap.clientLeft + wrap.clientWidth / 2, y: box.top + wrap.clientTop + wrap.clientHeight / 2 };
    }
    // Точка полотна (без масштабу), що зараз посередині, і навпаки – поставити точку посередині.
    function look() {
      const m = middle(), r = graph().parentElement.getBoundingClientRect(), k = scale();
      return { x: (m.x - r.left) / k, y: (m.y - r.top) / k };
    }
    function lookAt(p) {
      const m = middle(), r = graph().parentElement.getBoundingClientRect(), k = scale();
      wrap.scrollLeft += r.left + p.x * k - m.x;
      wrap.scrollTop += r.top + p.y * k - m.y;
    }
    function centerPerson() {
      const at = (id) => id && wrap.querySelector('.ft-graph-node[data-node-id="' + CSS.escape(id) + '"]');
      const node = at(wrap.dataset.person) || at(current);
      if (node) lookAt({ x: node.offsetLeft + node.offsetWidth / 2, y: node.offsetTop + node.offsetHeight / 2 });
    }

    function badges() {
      wrap.querySelectorAll('.ft-hidden-badge').forEach((old) => {
        const node = old.closest('.ft-graph-node');
        const id = node.dataset.copyOf || node.dataset.nodeId;
        if (!data.views[id]) {
          old.title = (old.title ? old.title + '\n' : '') + 'Цю гілку сторінка не містить: побудуйте дерево від цієї людини.';
          return;
        }
        const b = document.createElement('button');
        b.type = 'button';
        b.className = old.className;
        b.title = old.title;
        b.textContent = old.textContent;
        b.setAttribute('aria-label', 'Розгорнути дерево: ' + data.names[id] + ', сховано ' + old.textContent.replace('+', ''));
        b.addEventListener('click', () => { remember(); show(id, id); });
        old.replaceWith(b);
      });
    }
    function status() {
      back.hidden = !trail.length;
      home.hidden = !wrap.ftScheme && current === data.start && (wrap.dataset.person || '') === firstPerson;
      label.textContent = wrap.dataset.person ? 'Спорідненість щодо: ' + wrap.dataset.personName
        : 'Натисніть людину, щоб побачити спорідненість щодо неї';
    }

    // at – масштаб і місце, до яких треба повернутися (після схеми зв'язку); без нього посередині стає вибрана людина
    function show(id, person, at) {
      stopZoom(true);
      const k = at ? at.k : wrap.ftScheme ? treeScale : scale();
      wrap.ftScheme = null;
      const box = document.createElement('template');
      box.innerHTML = data.views[id];
      pad.replaceChildren(box.content);
      current = id;
      ftSetGraphScale(wrap, k, 'manual');
      badges();
      wrap.ftPick(person);
      status();
      if (at) lookAt(at.p); else centerPerson();
      wrap.dispatchEvent(new CustomEvent('ft-stage', { detail: null }));
      wrap.focus({ preventScroll: true });
    }

    // Схема зв'язку на місці дерева: { html, ids, name, top, state }; top – висота панелі, що закриває верх полотна.
    function drawScheme(scheme, person) {
      stopZoom(true);
      if (!wrap.ftScheme) treeScale = scale();
      const box = document.createElement('template');
      box.innerHTML = scheme.html;
      pad.replaceChildren(box.content);
      wrap.ftScheme = scheme;
      wrap.ftPick(person);
      status();
      const g = graph(), top = tools.offsetHeight + scheme.top, room = wrap.clientHeight - top;
      ftSetGraphScale(wrap, Math.min(1, Math.max(SCHEME_SCALE, Math.min(wrap.clientWidth / g.offsetWidth, room / g.offsetHeight))), 'manual');
      const k = scale(), me = wrap.querySelector('.ft-graph-node[data-node-id="' + CSS.escape(person) + '"]');
      const wide = g.offsetWidth * k > wrap.clientWidth + 1, tall = g.offsetHeight * k > room + 1;      // не вміщається – починаємо з першої людини
      lookAt({ x: wide ? me.offsetLeft + me.offsetWidth / 2 : g.offsetWidth / 2,
        y: (tall ? me.offsetTop + me.offsetHeight / 2 : g.offsetHeight / 2) - top / 2 / k });
      wrap.dispatchEvent(new CustomEvent('ft-stage', { detail: scheme }));
    }
    wrap.ftStage = (scheme, person) => {
      if (!wrap.ftScheme) remember();
      drawScheme(scheme, person);
    };
    // Закрити схему: повертається дерево, яке було до неї, на тому самому місці.
    wrap.ftCloseStage = () => {
      let last;
      do last = trail.pop(); while (last && last.scheme);
      if (last) show(last.view, last.person, last.at); else show(data.start, firstPerson);
    };

    // Полотно, де є картка цієї людини: її власне або перше, на якому вона стоїть. Немає такого – false.
    wrap.ftOpen = (id) => {
      const mark = 'data-node-id="' + id.replace(/&/g, '&amp;').replace(/"/g, '&quot;') + '"';
      const view = data.views[id] ? id : Object.keys(data.views).find((v) => data.views[v].includes(mark));
      if (!view) {
        label.textContent = 'Картки цієї людини сторінка не містить: побудуйте дерево від неї.';
        return false;
      }
      remember();
      show(view, id);
      return true;
    };
    wrap.addEventListener('ft-person', status);

    wrap.tabIndex = -1;
    back.addEventListener('click', () => {
      const last = trail.pop();
      if (!last) return;
      if (last.scheme) drawScheme(last.scheme, last.person);
      else show(last.view, last.person, wrap.ftScheme ? last.at : null);
    });
    home.addEventListener('click', () => { trail.length = 0; show(data.start, firstPerson); });

    // Масштаб змінюється плавно й навколо середини вікна. Кнопки (family_tree.js) одразу ставлять новий масштаб;
    // ще до першого кадру повертаємо попередній вигляд і ведемо до нового: масштаб і прокрутка – разом у кожному кадрі.
    let zoom = null, before = null;                        // zoom – рух, що триває: { to: { k, p }, frame }
    function setView(k, p, target) {
      ftSetGraphScale(wrap, k);
      lookAt(p);
      const percent = tools.querySelector('[data-ft-zoom-reset]');
      if (percent) percent.textContent = Math.round(target * 100) + '%';      // напис одразу кінцевий, без миготіння
    }
    function stopZoom(finish) {                            // finish – одразу стати в кінець; інакше лишитися, де є
      if (!zoom) return;
      const to = zoom.to;
      cancelAnimationFrame(zoom.frame);
      zoom = null;
      if (finish) setView(to.k, to.p, to.k);
      else setView(scale(), look(), scale());
    }
    function zoomTo(from, to) {
      if (document.hidden || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
      const mine = zoom = { to, frame: 0 };
      let t = 0, last = 0;
      const step = (now) => {
        if (mine !== zoom) return;
        t = Math.min(1, t + (last ? Math.min(now - last, 40) : 0) / ZOOM_MS);
        last = now;
        const e = 1 - (1 - t) ** 3;
        setView(from.k * (to.k / from.k) ** e,
          { x: from.p.x + (to.p.x - from.p.x) * e, y: from.p.y + (to.p.y - from.p.y) * e }, to.k);
        if (t < 1) mine.frame = requestAnimationFrame(step); else zoom = null;
      };
      setView(from.k, from.p, to.k);
      mine.frame = requestAnimationFrame(step);
    }
    tools.addEventListener('click', () => {
      before = { k: scale(), p: look() };
      stopZoom(true);                                      // наступне натискання рахує від кінця попереднього руху
    }, true);
    tools.addEventListener('click', (e) => {
      const from = before;
      before = null;
      if (!from || !e.target.closest('[data-ft-fit], [data-ft-zoom-out], [data-ft-zoom-reset], [data-ft-zoom-in]')) return;
      const p = e.target.closest('[data-ft-fit]') ? { x: graph().offsetWidth / 2, y: graph().offsetHeight / 2 } : from.p;
      const to = { k: scale(), p };
      lookAt(p);
      zoomTo(from, to);
    });
    wrap.addEventListener('pointerdown', (e) => { if (!e.target.closest('.ft-graph-tools')) stopZoom(false); }, true);
    wrap.addEventListener('ft-person', () => stopZoom(true));                 // перехід до картки міряє вже кінцевий вигляд
    let point = null;
    wrap.addEventListener('scroll', () => { point = look(); }, { passive: true });
    window.addEventListener('resize', () => {
      stopZoom(true);
      const p = point;
      setPad();
      if (p) lookAt(p);
    });

    badges();
    status();
    requestAnimationFrame(() => {
      setPad();
      ftFitGraphToWidth(wrap);
      const g = graph(), room = wrap.clientHeight - tools.offsetHeight;      // невелике дерево видно цілком, без прокрутки
      ftSetGraphScale(wrap, Math.max(START_SCALE, Math.min(scale(), room / g.offsetHeight)), 'manual');
      const k = scale();
      if (g.offsetWidth * k <= wrap.clientWidth && g.offsetHeight * k <= room + 1) {
        lookAt({ x: g.offsetWidth / 2, y: g.offsetHeight / 2 - tools.offsetHeight / 2 / k });
      } else centerPerson();
      wrap.ftReady = true;                                 // відтепер можна переходити до карток (graph_ai.js)
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
