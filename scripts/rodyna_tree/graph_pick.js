/*
 * Вибір людини на сторінці-файлі: натиснута картка виділяється, а вгорі з'являється кнопка,
 * що переносить до рядка цієї людини в таблиці «Усі особи» (рядки мають data-person).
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

    const go = document.createElement('button');
    go.type = 'button';
    go.className = 'btn btn-light ft-graph-tool ft-pick-go';
    go.textContent = 'До запису в таблиці ↓';
    go.hidden = true;
    tools.insertBefore(go, tools.querySelector('[data-ft-fit]'));

    let picked = null;

    // Позначити вибрану людину на полотні (разом із копіями картки) і показати кнопку.
    function mark() {
      let name = '';
      wrap.querySelectorAll('.ft-graph-node').forEach((node) => {
        const on = picked !== null && personOf(node) === picked;
        node.classList.toggle('is-picked', on);
        if (on) name = node.querySelector('.ft-name').textContent;
      });
      const before = tools.offsetHeight;
      go.hidden = !name || !rowsOf(picked).length;
      go.title = go.hidden ? '' : 'Показати в таблиці: ' + name;
      wrap.scrollTop += tools.offsetHeight - before;      // кнопка могла додати рядок – дерево не зсувається
    }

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
      picked = d.node ? personOf(d.node) : null;
      mark();
    });
    wrap.addEventListener('pointercancel', () => { down = null; });

    go.addEventListener('click', () => {
      const rows = rowsOf(picked);
      if (!rows.length) return;
      document.querySelectorAll('tr.is-picked').forEach((r) => r.classList.remove('is-picked'));
      rows.forEach((r) => r.classList.add('is-picked'));
      const tall = rows[0].offsetHeight > window.innerHeight * 0.8;
      rows[0].scrollIntoView({ block: tall ? 'start' : 'center', inline: 'nearest' });
      rows[0].tabIndex = -1;
      rows[0].focus({ preventScroll: true });
    });

    // «+N», «Назад» і «На початок» ставлять нове полотно – виділення треба повернути.
    new MutationObserver((changes) => {
      if (changes.some((c) => [...c.addedNodes].some((n) => n.matches && n.matches('[data-ft-graph-stage]')))) mark();
    }).observe(wrap, { childList: true, subtree: true });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
