/*
 * Розгортання гілок на сторінці-файлі: «+N» перебудовує дерево навколо цієї людини й ставить її посередині.
 * Полотна вкладено в сторінку стиснутими (graph_views.py). Потрібні функції з family_tree.js.
 */
(() => {
  const START_SCALE = 0.7;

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
    const remember = () => trail.push({ view: current, person: wrap.dataset.person || '' });
    const graph = () => wrap.querySelector('[data-ft-graph]');
    const scale = () => Number(graph().dataset.scale || 1);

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
      home.hidden = current === data.start && (wrap.dataset.person || '') === firstPerson;
      label.textContent = wrap.dataset.person ? 'Спорідненість щодо: ' + wrap.dataset.personName
        : 'Натисніть людину, щоб побачити спорідненість щодо неї';
    }

    function show(id, person) {
      const k = scale();
      const box = document.createElement('template');
      box.innerHTML = data.views[id];
      pad.replaceChildren(box.content);
      current = id;
      ftSetGraphScale(wrap, k, 'manual');
      badges();
      wrap.ftPick(person);
      status();
      centerPerson();
      wrap.focus({ preventScroll: true });
    }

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
      if (last) show(last.view, last.person);
    });
    home.addEventListener('click', () => { trail.length = 0; show(data.start, firstPerson); });

    // Масштаб змінюється навколо середини вікна, а не від кута полотна.
    let kept = null;
    tools.addEventListener('click', () => { kept = look(); }, true);
    tools.addEventListener('click', (e) => {
      if (e.target.closest('[data-ft-fit]')) lookAt({ x: graph().offsetWidth / 2, y: graph().offsetHeight / 2 });
      else if (kept && !e.target.closest('[data-nav]')) lookAt(kept);
    });
    let point = null;
    wrap.addEventListener('scroll', () => { point = look(); }, { passive: true });
    window.addEventListener('resize', () => {
      const p = point;
      setPad();
      if (p) lookAt(p);
    });

    badges();
    status();
    requestAnimationFrame(() => {
      setPad();
      ftFitGraphToWidth(wrap);
      ftSetGraphScale(wrap, Math.max(START_SCALE, scale()), 'manual');
      centerPerson();
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
