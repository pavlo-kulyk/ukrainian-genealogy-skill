/*
 * Кнопки «GED», «JSON» і «Таблиця CSV» під деревом. Файли з усіма людьми вже всередині сторінки (export.py). Коли на місці
 * дерева стоїть схема зв'язку двох людей (wrap.ftScheme, graph_path.js), у файл ідуть лише люди зі схеми.
 * Порядок людей в усіх трьох файлах той самий, тому в GED і CSV їх вибираємо за номером.
 */
(() => {
  // Запис GEDCOM без людей поза схемою: родина лишається, якщо в ній є хоча б двоє
  function ged(text, keep, title) {
    const all = text.trim().split(/\n(?=0 )/), people = all.filter((r) => /^0 @[^@]+@ INDI/.test(r));
    const code = (r) => r.match(/^0 (@[^@]+@)/)[1], on = new Set(people.filter((_, i) => keep[i]).map(code));
    const families = all.filter((r) => /^0 @[^@]+@ FAM(\n|$)/.test(r))
      .map((r) => r.split('\n').filter((l) => { const m = l.match(/^1 (?:HUSB|WIFE|CHIL) (@[^@]+@)/); return !m || on.has(m[1]); }).join('\n'))
      .filter((r) => (r.match(/^1 (?:HUSB|WIFE|CHIL) /gm) || []).length > 1);
    const homes = new Set(families.map(code));
    const head = all[0].replace(/^1 FILE .*$/m, () => '1 FILE ' + title);
    return [head, ...people.filter((r) => on.has(code(r))).map((r) => r.split('\n').filter((l) => {
      const m = l.match(/^1 FAM[SC] (@[^@]+@)/);
      return !m || homes.has(m[1]);
    }).join('\n')), ...families, '0 TRLR'].join('\n') + '\n';
  }
  function json(text, ids, title) {
    const data = JSON.parse(text), on = new Set(ids);
    data.title = title;
    data.focus = ids[0];
    data.people = data.people.filter((p) => on.has(p.id)).map((p) => {
      const out = { ...p };
      if (p.parents) out.parents = p.parents.filter((x) => on.has(x));
      if (p.spouses) out.spouses = p.spouses.filter((s) => on.has(s.id || s));
      return out;
    });
    return JSON.stringify(data, null, 1) + '\n';
  }
  function csv(text, keep) {
    const rows = [''];                                      // кінець рядка в лапках – частина клітинки
    let quoted = false;
    for (const part of text.split(/(\r\n)/)) {
      if (part === '\r\n' && !quoted) { rows.push(''); continue; }
      rows[rows.length - 1] += part;
      if ((part.match(/"/g) || []).length % 2) quoted = !quoted;
    }
    return rows.filter((r, i) => r && (!i || keep[i - 1])).join('\r\n') + '\r\n';
  }
  if (typeof module !== 'undefined') { module.exports = { ged, json, csv }; return; }

  const files = JSON.parse(document.getElementById('save-data').textContent);
  const wrap = document.querySelector('.ft-wrap'), what = document.querySelector('[data-save-what]'), whole = what.textContent;
  let order = null;

  if (wrap) wrap.addEventListener('ft-stage', () => {
    what.textContent = wrap.ftScheme ? "Зберегти схему зв'язку (осіб: " + wrap.ftScheme.ids.length + ', усі дані):' : whole;
  });
  document.querySelectorAll('[data-save]').forEach((button) => button.addEventListener('click', () => {
    const k = Number(button.dataset.save), scheme = wrap && wrap.ftScheme;
    let [name, type, text] = files[k];
    if (scheme) {
      order = order || JSON.parse(files[1][2]).people.map((p) => p.id);
      const on = new Set(scheme.ids), keep = order.map((id) => on.has(id));
      text = [() => ged(text, keep, scheme.name), () => json(text, [scheme.state.chosen[0], ...scheme.ids], scheme.name), () => csv(text, keep)][k]();
      name = scheme.name.replace(/[\\/:*?"<>|]/g, ' ').replace(/ +/g, ' ') + name.slice(name.lastIndexOf('.'));
    }
    const a = document.createElement('a'), url = URL.createObjectURL(new Blob([text], { type: type + ';charset=utf-8' }));
    a.href = url;
    a.download = name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }));
})();
