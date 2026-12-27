// Збирач показника FamilySearch: виписує таблицю записів з кожного кадру книги, рік за роком.
// Лише текст, жодних зображень. Працює у вкладці користувача, який сам увійшов на сайт.
// Умови й порядок роботи: references/reading-whole-books.md, розділ «Збирач».
//
// Вставити в консоль сторінки https://www.familysearch.org/en/search/record/results?q.surname=x
//   FSC.go('1889:XXXX-XXX 1890:YYYY-YYY', {sig:'Шевчук|Бондар'})   рік:код будь-якого запису потрібної парафії
//   FSC.state()    що робиться     FSC.stop()    пауза     FSC.go()    продовжити збережену чергу
//   FSC.save('metryky.json')       зберегти все зібране файлом; FSC.clear() – прибрати за собою наприкінці
// Кілька вкладок: у кожній своя черга, FSC.go(черга, {tab:'a'}), FSC.go(…, {tab:'b'}). Не більше чотирьох.
(() => {
  // Таймери через Worker: у фоновій вкладці браузер сповільнює звичайні в десятки разів.
  const w = new Worker(URL.createObjectURL(new Blob(['onmessage=e=>setTimeout(()=>postMessage(e.data[0]),e.data[1])'])));
  const wait = {}; let id = 0;
  w.onmessage = e => { const f = wait[e.data]; delete wait[e.data]; f && f(); };
  const sleep = ms => new Promise(r => { wait[++id] = r; w.postMessage([id, ms]); });

  let frame, stop = false, busy = false, now = {}, opt = {};
  const log = [];
  const doc = () => frame.contentDocument;
  const num = () => +((doc() && doc().querySelector('input[type=number]')) || {}).value;
  const ark = () => (frame.contentWindow.location.pathname.match(/3:1:([A-Z0-9-]+)/) || [])[1];
  // Перевірка на робота, обмеження чи сторінка входу = повна зупинка. Далі вирішує користувач.
  const guard = () => {
    const d = doc(); if (!d || !d.body) { try { frame.contentWindow.location.host } catch (e) { throw 'ПОТРІБЕН ВХІД (вбудоване вікно пішло на інший сайт)' } return; }
    if (/unusual traffic|verify you are|Too Many Requests|Access Denied|are you a robot/i.test(d.body.innerText || '')) throw 'ПЕРЕВІРКА НА РОБОТА АБО ОБМЕЖЕННЯ';
    if (/\/(login|signin)|ident\./.test(frame.contentWindow.location.href)) throw 'ПОТРІБЕН ВХІД';
  };
  const rows = () => {
    const t = doc() && doc().querySelector('table'); if (!t) return [];
    return [...t.querySelectorAll('tr')].map(r => [
      [...r.querySelectorAll('a')].map(a => (a.href.match(/1:1:([A-Z0-9-]+)/) || [])[1]).filter(Boolean)[0] || '',
      ...[...r.cells].slice(2).map(c => c.innerText.replace(/\s+/g, ' ').trim())].join('|'));
  };
  // Таблиця з'являється порожнім каркасом («||||») і лише потім наповнюється. Без цієї перевірки губиться до половини шлюбів і смертей.
  const ready = () => rows().some(r => /Name.*Event/.test(r));
  const until = async (f, sec) => { for (let i = 0; i < sec * 3; i++) { await sleep(330); guard(); const r = f(); if (r) return r; } return null; };
  const open = async (url, f, sec) => { frame.src = url; await sleep(1500); return until(f, sec); };
  const step = async dir => {
    const f0 = num(), b = [...doc().querySelectorAll('button')].find(b => (b.getAttribute('aria-label') || b.innerText) === (dir < 0 ? 'Previous Image' : 'Next Image'));
    if (!b) return false;
    b.click(); if (!await until(() => num() && num() !== f0, 12)) return false;
    await sleep(500); await until(ready, 5); await sleep(500 + Math.random() * 700); return true;
  };
  const key = (y, c) => 'fsc_' + y + '_' + c;
  const book = async token => {
    const [y, code, dir] = token.split(':'), k = key(y, code), b = { year: y, start: code, frames: {}, ends: [] }, sig = new RegExp(opt.sig || '.');
    const put = () => { const f = num(), r = rows(); if (f) b.frames[f] = [ark(), ...(ready() ? r : [])]; now = { token, frame: f }; return r.join(); };
    const keep = () => { localStorage[k] = JSON.stringify(b); };
    let a = code.length > 10 ? code : await open('/ark:/61903/1:1:' + code + '?lang=en', () => [...doc().querySelectorAll('a')].map(x => (x.href.match(/3:1:([A-Z0-9-]+)/) || [])[1]).filter(Boolean)[0], 30);
    if (!a) { log.push(token + ' – кадру не знайдено'); return; }
    for (const d of dir ? [+dir] : [1, -1]) {
      await open('/ark:/61903/3:1:' + a + '?lang=en', () => num() && ready(), 20);
      if (!num()) { b.ends.push('не відкрилось'); continue; }
      b.film = (doc().body.innerText.match(/Film # (\d+)/) || [])[1];
      put(); let miss = 0, n = 0, end = '';
      // Книга закінчилася, коли 8 кадрів поспіль ЗІ ЗАПИСАМИ не мають жодного з прізвищ парафії.
      while (miss < 8 && n++ < (opt.max || 70)) { if (stop) { keep(); return; } if (!await step(d)) { end = 'край плівки '; break; } const t = put(); if (ready()) miss = sig.test(t) ? 0 : miss + 1; if (n % 15 === 0) keep(); }
      if (n > (opt.max || 70)) end = 'межа max '; b.ends.push(end + num());
    }
    keep();
    // Другий прохід: кадри, що під час гортання лишилися порожніми, відкрити напряму.
    let got = 0; const empty = Object.keys(b.frames).filter(f => b.frames[f].length < 2);
    for (const f of empty) { if (stop) { keep(); return; } now = { token, 'дочитую': f }; if (await open('/ark:/61903/3:1:' + b.frames[f][0] + '?lang=en', () => num() && ready(), 8)) { await sleep(300); b.frames[f] = [b.frames[f][0], ...rows()]; got++; } }
    b.done = true; b.blank = empty.length - got; keep();
    log.push(`${token} плівка ${b.film}, кінці ${b.ends.join(' і ')}, кадрів ${Object.keys(b.frames).length}, записів ${Object.values(b.frames).reduce((s, x) => s + Math.max(0, x.length - 2), 0)}, дочитано ${got}, без таблиці ${b.blank}`);
    return true;
  };
  window.FSC = {
    async go(queue, o = {}) {
      if (busy) return 'уже працює';
      const q = 'fscq_' + (o.tab || 'a');
      if (queue) localStorage[q] = JSON.stringify({ q: queue.trim().split(/\s+/), o });
      const s = JSON.parse(localStorage[q] || 'null'); if (!s) return 'черги немає';
      opt = s.o; busy = true; stop = false;
      if (!frame) { frame = document.createElement('iframe'); frame.style.cssText = 'position:fixed;left:0;top:0;width:1500px;height:800px;z-index:99999;background:#fff'; document.body.appendChild(frame); }
      try { while (s.q.length && !stop) { if (await book(s.q[0]) === undefined && stop) break; s.q.shift(); localStorage[q] = JSON.stringify(s); await sleep(1500); } log.push(stop ? 'ПАУЗА' : 'КІНЕЦЬ ЧЕРГИ'); }
      catch (e) { log.push('ЗУПИНКА: ' + e + ' ' + JSON.stringify(now)); }
      busy = false;
    },
    stop() { stop = true; return 'зупиняюся після цього кадру'; },
    state() { return { busy, now, log, черги: Object.keys(localStorage).filter(k => k.startsWith('fscq_')).map(k => k.slice(5) + ': ' + JSON.parse(localStorage[k]).q.length) }; },
    save(name = 'metryky.json') {
      const o = {}; for (const k of Object.keys(localStorage)) if (k.startsWith('fsc_')) o[k.slice(4)] = JSON.parse(localStorage[k]);
      const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(o)], { type: 'application/json' })); a.download = name; a.click(); return Object.keys(o).length + ' книг';
    },
    clear() { const k = Object.keys(localStorage).filter(k => /^fscq?_/.test(k)); k.forEach(x => localStorage.removeItem(x)); return 'прибрано ' + k.length; },
  };
})();
