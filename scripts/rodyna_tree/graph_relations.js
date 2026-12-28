/*
 * Спорідненість щодо вибраної людини: на картках і в стовпці таблиці. Готові назви вкладено в сторінку
 * (graph_relations.py), хто вибраний – каже graph_pick.js подією «ft-person».
 * Файл копіюють до інших проєктів без змін.
 */
(() => {
  async function start() {
    const packed = document.querySelector('script[data-ft-relations]');
    const wrap = document.querySelector('.ft-wrap');
    if (!packed || !wrap) return;
    let data;
    try {
      const bytes = Uint8Array.from(atob(packed.textContent.trim()), (c) => c.charCodeAt(0));
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'));
      data = JSON.parse(await new Response(stream).text());
    } catch (e) { return; }                                 // дуже старий браузер: лишаються назви, з якими побудовано сторінку
    const place = new Map(data.ids.map((id, i) => [id, i]));
    const heads = document.querySelectorAll('[data-ft-rel-who]');

    function paint() {
      const person = wrap.dataset.person || '';
      const row = data.rows[person];
      const label = (id) => (id === person ? 'вибрана людина' : row && place.has(id) ? data.labels[row[place.get(id)]] : '');
      wrap.querySelectorAll('.ft-graph-node').forEach((node) => {
        const id = node.dataset.copyOf || node.dataset.nodeId;
        const card = node.querySelector('.ft-card');
        const text = label(id);
        let rel = card.querySelector('.ft-rel');
        if (!rel && text) {
          rel = document.createElement('div');
          rel.className = 'ft-rel';
          card.querySelector('.ft-name').after(rel);
        }
        if (rel) { rel.textContent = text; rel.title = text; }
        card.classList.toggle('self', id === person);
      });
      return label;
    }
    function table(label) {
      document.querySelectorAll('td.ft-relation').forEach((cell) => {
        cell.textContent = label(cell.parentElement.dataset.person);
      });
      const person = wrap.dataset.person;
      heads.forEach((head) => {
        head.textContent = !person ? 'виберіть людину'
          : data.rows[person] ? 'щодо: ' + wrap.dataset.personName : 'для цієї людини не пораховано';
      });
    }

    // ким є друга людина для першої (graph_path.js); порожньо – для цієї людини не пораховано
    wrap.ftRelation = (from, to) => (data.rows[from] && place.has(to) ? data.labels[data.rows[from][place.get(to)]] : '');

    wrap.addEventListener('ft-person', () => table(paint()));
    // «+N», «Назад» і «На початок» ставлять нове полотно з назвами щодо іншої людини.
    new MutationObserver((changes) => {
      if (changes.some((c) => [...c.addedNodes].some((n) => n.matches && n.matches('[data-ft-graph-stage]')))) paint();
    }).observe(wrap, { childList: true, subtree: true });
    table(paint());
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
