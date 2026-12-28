/*
 * Спільна робота з ШІ (tree_ai.py): поки він працює, рамка дерева помаранчева, а вгорі написано, хто саме;
 * коли він просить показати людину, сторінка переходить до її картки, а коли доповнив дерево – перечитує його. Діє лише на сторінці, яку віддає checks.py.
 * Файл копіюють до інших проєктів без змін.
 */
(() => {
  if (!['127.0.0.1', 'localhost'].includes(location.hostname)) return;
  const SHOWN = 'ai-shown';

  function start() {
    const wrap = document.querySelector('.ft-wrap');
    const tools = wrap && wrap.querySelector('.ft-graph-tools');
    if (!tools || !wrap.ftGo) return;
    const tree = decodeURIComponent(location.pathname.split('/').pop()).normalize('NFC');
    const now = document.createElement('span');
    now.className = 'ft-ai-now';
    now.setAttribute('role', 'status');
    now.hidden = true;
    tools.insertBefore(now, tools.querySelector('.ft-pick-go'));

    // graph_views.js спершу розпаковує й ставить полотна; за згорнутого вікна він чекає, тому довше 10 секунд не чекаємо
    let waits = document.querySelector('script[data-ft-views]') ? 10 : 0;
    const ready = () => wrap.ftReady || waits-- <= 0;

    let stamp = 0;
    async function ask() {
      try {
        const r = await fetch('api/ai?' + new URLSearchParams({ tree, person: wrap.dataset.person || '' }), { cache: 'no-store' });
        if (r.status === 404) return;                     // стара програма: ШІ під'єднати не можна
        const ai = await r.json();
        wrap.classList.toggle('is-ai', ai.active);
        const text = ai.active ? 'Працює ' + ai.who : '';
        if (now.textContent !== text) now.textContent = text;
        now.hidden = !ai.active;
        if (stamp && ai.stamp && ai.stamp !== stamp) { location.reload(); return; }     // ШІ доповнив це дерево
        stamp = ai.stamp || stamp;
        const show = ai.show;
        if (show && show.n > Number(sessionStorage.getItem(SHOWN))) {
          if (show.tree !== tree) { location.href = encodeURIComponent(show.tree); return; }
          if (ready()) {
            sessionStorage.setItem(SHOWN, show.n);
            wrap.ftGo(show.person);
          }
        }
      } catch (e) { wrap.classList.remove('is-ai'); now.hidden = true; }
      setTimeout(ask, 1000);
    }
    setTimeout(ask, 300);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
