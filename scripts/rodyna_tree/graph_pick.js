/*
 * Вибір людини на сторінці-файлі: натиснута картка стає темнішою, спорідненість рахується щодо неї
 * (graph_relations.js), а вгорі з'являється кнопка до рядка цієї людини в таблиці «Усі особи».
 * І навпаки: натиснуте ім'я в таблиці плавно переносить до картки (рядки мають data-person).
 * Вибрана людина – у wrap.dataset.person; про зміну каже подія «ft-person».
 * Файл копіюють до інших проєктів без змін.
 */
(() => {
  const DRAG = 3;      // такий самий поріг, як у пересуванні полотна (family_tree.js)

  function start() {
    const wrap = document.querySelector('.ft-wrap');
    const tools = wrap && wrap.querySelector('.ft-graph-tools');
    if (!tools) return;
    const rowsOf = (id) => document.querySelectorAll('tr[data-person="' + CSS.escape(id) + '"]');
    const personOf = (node) => node.dataset.copyOf || node.dataset.nodeId;

    // люди в таблиці через одного сірі; кілька записів однієї людини – одного кольору
    let last = null, alt = false;
    document.querySelectorAll('tr[data-person]').forEach((r) => {
      if (r.dataset.person !== last) { last = r.dataset.person; alt = !alt; }
      r.classList.toggle('is-alt', alt);
    });

    const go = document.createElement('button');
    go.type = 'button';
    go.className = 'btn btn-light ft-graph-tool ft-pick-go';
    go.textContent = 'До запису в таблиці ↓';
    go.hidden = true;
    tools.insertBefore(go, tools.querySelector('[data-ft-fit]'));

    let picked = wrap.dataset.person || null;

    // Плавно зсунути сторінку на dy, а полотно – на wx, wy. Таблиця буває на сотню екранів завдовжки, тому здалеку
    // спершу стаємо за кілька екранів від мети: рух завжди короткий і встигає намалюватися.
    let ride = 0;
    function glide(dy, wx = 0, wy = 0) {
      const mine = ++ride, far = window.innerHeight * 3;
      if (Math.abs(dy) > far) {
        window.scrollBy({ top: dy - Math.sign(dy) * far, behavior: 'instant' });
        dy = Math.sign(dy) * far;
      }
      const y = window.scrollY, left = wrap.scrollLeft, top = wrap.scrollTop;
      let t = 0, last = 0;
      const still = document.hidden || matchMedia('(prefers-reduced-motion: reduce)').matches;
      const step = (now) => {
        if (mine !== ride) return;                          // людина сама почала гортати або вибрала когось іншого
        // довгий кадр (таблиця саме перемальовується) не з'їдає рух: за кадр не більше 40 мс
        t = still ? 1 : Math.min(1, t + (last ? Math.min(now - last, 40) : 0) / 700);
        last = now;
        const k = t * t * (3 - 2 * t);
        window.scrollTo({ top: y + dy * k, behavior: 'instant' });
        if (wx || wy) wrap.scrollTo({ left: left + wx * k, top: top + wy * k, behavior: 'instant' });
        if (t < 1) requestAnimationFrame(step);
      };
      if (still) step(0); else requestAnimationFrame(step);
    }
    ['wheel', 'touchstart', 'pointerdown', 'keydown'].forEach((type) =>
      window.addEventListener(type, () => { ride += 1; }, { passive: true, capture: true }));
    wrap.addEventListener('ft-stage', () => { ride += 1; });     // нове полотно ставить себе саме

    // Позначити вибрану людину на полотні (разом із копіями картки) і показати кнопку.
    function mark() {
      let name = '';
      wrap.querySelectorAll('.ft-graph-node').forEach((node) => {
        const on = picked !== null && personOf(node) === picked;
        node.classList.toggle('is-picked', on);
        node.querySelector('.ft-card').classList.toggle('self', on);   // темніший колір – завжди у вибраної людини
        if (on) name = node.querySelector('.ft-name').textContent;
      });
      go.hidden = !name || !rowsOf(picked).length;
      go.title = go.hidden ? '' : 'Показати в таблиці: ' + name;
    }

    function pick(id) {
      const before = tools.offsetHeight;
      picked = id || null;
      const rows = picked === null ? [] : rowsOf(picked);
      wrap.dataset.person = picked || '';
      wrap.dataset.personName = rows.length ? rows[0].querySelector('.ft-who').textContent : '';
      mark();
      wrap.dispatchEvent(new CustomEvent('ft-person'));
      const grown = tools.offsetHeight - before;          // панель могла стати на рядок вищою – дерево не зсувається
      if (grown) wrap.scrollTop += grown;
    }
    wrap.ftPick = pick;
    wrap.ftGo = goTo;                                     // перехід на прохання ШІ (graph_ai.js)

    // Плавно перенести до картки людини; якщо її немає на цьому полотні – поставити те, де вона є (graph_views.js).
    function goTo(id) {
      const find = () => [...wrap.querySelectorAll('.ft-graph-node')].filter((n) => personOf(n) === id)
        .sort((a, b) => Boolean(a.dataset.copyOf) - Boolean(b.dataset.copyOf))[0];
      let node = find();
      if (node) pick(id);
      else if (wrap.ftOpen && wrap.ftOpen(id)) node = find();
      if (!node) return;
      const box = wrap.getBoundingClientRect(), card = node.getBoundingClientRect();
      wrap.tabIndex = -1;
      wrap.focus({ preventScroll: true });
      glide(box.top + box.height / 2 - window.innerHeight / 2,
        card.left + card.width / 2 - box.left - wrap.clientLeft - wrap.clientWidth / 2,
        card.top + card.height / 2 - box.top - wrap.clientTop - wrap.clientHeight / 2);
    }
    document.addEventListener('click', (e) => {
      const name = e.target.closest('.ft-who button');
      if (name) goTo(name.closest('tr').dataset.person);
    });

    // Під час пересування полотно перехоплює вказівник, тому картку запам'ятовуємо, коли її натиснуто.
    let down = null;
    wrap.addEventListener('pointerdown', (e) => {
      down = e.button || e.target.closest('a, button, .ft-graph-tools') ? null
        : { x: e.clientX, y: e.clientY, node: e.target.closest('.ft-graph-node') };
    });
    wrap.addEventListener('pointerup', (e) => {
      const d = down;
      down = null;
      if (!d || Math.abs(e.clientX - d.x) > DRAG || Math.abs(e.clientY - d.y) > DRAG) return;
      if (d.node) pick(personOf(d.node));                 // порожнє місце нічого не змінює
    });
    wrap.addEventListener('pointercancel', () => { down = null; });

    go.addEventListener('click', () => {
      const rows = rowsOf(picked);
      if (!rows.length) return;
      document.querySelectorAll('tr.is-picked').forEach((r) => r.classList.remove('is-picked'));
      rows.forEach((r) => r.classList.add('is-picked'));
      const tall = rows[0].offsetHeight > window.innerHeight * 0.8;
      const row = rows[0].getBoundingClientRect();
      glide(tall ? row.top : row.top + row.height / 2 - window.innerHeight / 2);
      rows[0].tabIndex = -1;
      rows[0].focus({ preventScroll: true });
    });

    // «+N», «Назад» і «На початок» ставлять нове полотно – виділення треба повернути.
    new MutationObserver((changes) => {
      if (changes.some((c) => [...c.addedNodes].some((n) => n.matches && n.matches('[data-ft-graph-stage]')))) mark();
    }).observe(wrap, { childList: true, subtree: true });
    pick(picked);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
