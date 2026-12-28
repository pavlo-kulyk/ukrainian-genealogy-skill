/*
 * Перевірка записів людиною: у таблиці кожен запис можна позначити «перевірено» або «скасовано», а лінія під карткою
 * показує, яку частку записів людини перевірено. Відмітки зберігає програма checks.py у SQLite; якщо сторінку
 * відкрито просто як файл, зберігати нікуди – тоді кнопки неактивні, ліній немає, а під деревом пояснення.
 * Файл копіюють до інших проєктів без змін.
 */
(() => {
  const HOME = 'http://127.0.0.1:18971/';      // той самий порт, що в checks.py
  const NAMES = { ok: 'Перевірено', no: 'Скасовано' };

  function start() {
    const cells = [...document.querySelectorAll('td[data-check]')];
    const wrap = document.querySelector('.ft-wrap');
    if (!cells.length || !wrap) return;

    let states = {};
    let ready = false;
    const byPerson = new Map();
    cells.forEach((cell) => {
      const id = cell.parentElement.dataset.person;
      if (!byPerson.has(id)) byPerson.set(id, []);
      byPerson.get(id).push(cell);
      for (const [state, sign] of [['ok', '✓'], ['no', '✕']]) {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'is-' + state;
        b.dataset.set = state;
        b.textContent = sign;
        b.title = NAMES[state];
        b.setAttribute('aria-label', NAMES[state]);
        b.disabled = true;
        cell.append(b);
      }
    });

    const status = document.createElement('p');
    status.className = 'ft-check-status small';
    status.setAttribute('role', 'status');
    (document.querySelector('.ft-about') || wrap).after(status);      // під деревом і кнопками збереження

    function count(list) {
      const n = { ok: 0, no: 0, all: list.length };
      list.forEach((cell) => { const s = states[cell.dataset.check]; if (s) n[s] += 1; });
      n.text = 'Перевірено ' + n.ok + ' з ' + n.all + ' записів (' + Math.floor(n.ok / n.all * 100) + ' %), скасовано ' + n.no;
      return n;
    }
    function bars() {
      wrap.querySelectorAll('.ft-graph-node').forEach((node) => {
        let bar = node.querySelector('.ft-check-bar');
        if (!ready) { if (bar) bar.remove(); return; }
        if (!bar) {
          bar = document.createElement('div');
          bar.className = 'ft-check-bar';
          bar.setAttribute('role', 'img');
          node.append(bar);
        }
        const list = byPerson.get(node.dataset.copyOf || node.dataset.nodeId);
        const n = list ? count(list) : { ok: 0, no: 0, all: 1, text: 'Немає записів, які можна перевірити' };
        bar.replaceChildren(...['ok', 'no'].filter((s) => n[s]).map((s) => {
          const part = document.createElement('i');
          part.className = 'is-' + s;
          part.style.width = (n[s] / n.all * 100) + '%';
          return part;
        }));
        bar.title = n.text;
        bar.setAttribute('aria-label', n.text);
      });
    }
    function paint() {
      cells.forEach((cell) => {
        const state = states[cell.dataset.check] || '';
        cell.dataset.state = state;
        cell.querySelectorAll('button').forEach((b) => {
          b.disabled = !ready;
          b.setAttribute('aria-pressed', String(b.dataset.set === state));
        });
      });
      bars();
      if (ready) say(count(cells).text + '.');
    }
    function say(text, off) {
      status.textContent = text;
      status.classList.toggle('is-off', Boolean(off));
    }

    async function load() {
      try {
        const r = await fetch('api/checks', { cache: 'no-store' });
        states = (await r.json()).checks;
        ready = r.ok && Boolean(states);
      } catch (e) { ready = false; }
      states = states || {};
      paint();
      if (ready) return;
      say('Відмітки перевірки зараз недоступні, бо сторінку відкрито без програми перевірки. Запустіть її й відкрийте ', true);
      const link = document.createElement('a');
      link.href = HOME + (location.pathname.split('/').pop() || '');
      link.textContent = 'це дерево з відмітками';
      status.append(link, '.');
    }

    let saving = 0;
    async function set(cell, state) {
      const key = cell.dataset.check;
      const before = states[key];
      const row = cell.parentElement;
      const who = byPerson.get(row.dataset.person)[0].parentElement.querySelector('.ft-who');
      const link = row.querySelector('.ft-rec-link');
      const apply = (s) => { if (s) states[key] = s; else delete states[key]; paint(); };
      saving += 1;
      apply(state);
      try {
        const r = await fetch('api/checks', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ key, state, person: who ? who.textContent : '',
            event: row.querySelector('.ft-event').textContent, url: link ? link.href : '' }),
        });
        if (!r.ok) throw new Error(String(r.status));
      } catch (e) {
        apply(before);
        say('Відмітку не збережено: програма перевірки не відповідає. Запустіть її знову й повторіть.', true);
      } finally { saving -= 1; }
    }
    document.addEventListener('click', (e) => {
      const b = e.target.closest('td[data-check] button');
      if (!b || !ready) return;
      const cell = b.closest('td');
      set(cell, b.getAttribute('aria-pressed') === 'true' ? '' : b.dataset.set);      // ще раз – зняти відмітку
    });

    // Відмітки одні на всі дерева теки: повернувшись на вкладку, показати зроблене в іншій.
    document.addEventListener('visibilitychange', () => { if (!document.hidden && !saving) load(); });
    // «+N», «Назад» і «На початок» ставлять нове полотно без ліній.
    new MutationObserver((changes) => {
      if (changes.some((c) => [...c.addedNodes].some((n) => n.matches && n.matches('[data-ft-graph-stage]')))) bars();
    }).observe(wrap, { childList: true, subtree: true });
    load();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
