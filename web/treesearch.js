/* Pasif ağaç araması: /agac (tree.js) ve /build haritası (minitree.js) ortak kullanır.
   Ad ve stat satırlarında arar; Türkçe sitede hazır Türkçe satırlar ve esanlamlilar.json kökleri de eşleşir ("can" -> life).
   Üst kısım saf mantıktır (test: tests/treesearch.test.js); attach() sonuç listesini kurar. */
(() => {
  const LIMIT = 60;
  // server.py fold() ile aynı: büyük/küçük harf ve Türkçe karakter farkı yok; uzunluk korunur (vurgulama bu yüzden tutar).
  const fold = text => text.replace(/İ/g, 'i').replace(/I/g, 'i').toLowerCase().replace(/[çğıöşüâîû]/g, c => 'cgiosuaiu'['çğıöşüâîû'.indexOf(c)]);

  // Sorgu -> her sözcük için seçenekler: sözcüğün kendisi ve kökü eşleşen oyun terimleri. İki sözcüklü kökler ("yakin dovus") önce.
  function termsOf(query, synonyms = {}) {
    let rest = fold(query).trim().replace(/\s+/g, ' ');
    if (rest.length < 2) return [];
    const out = [];
    for (const [stem, values] of Object.entries(synonyms)) {
      const key = fold(stem);
      if (key.includes(' ') && rest.includes(key)) { out.push([key, ...values.map(fold)]); rest = rest.replace(key, ' '); }
    }
    for (const word of rest.split(' ').filter(Boolean)) {
      const alts = [];
      for (const [stem, values] of Object.entries(synonyms)) if (word.startsWith(fold(stem))) alts.push(...values.map(fold));
      // Üç harflik Türkçe kök ("can", "hiz") yalnız oyun terimiyle aranır: sözcüğün kendisi İngilizce metinde ilgisiz yerleri ("you can") bulur.
      out.push(alts.length && word.length <= 3 ? alts : [word, ...alts]);
    }
    return out;
  }

  // Eşleşmeler sözcük başında aranır ("can", "cannot" içinde değil ama "canlı" içinde bulunur).
  const boundary = ch => !ch || !/[a-z0-9]/.test(ch);
  function spots(text, alts) {
    const found = [];
    for (const alt of alts) {
      for (let at = text.indexOf(alt); at >= 0; at = text.indexOf(alt, at + 1)) {
        if (boundary(text[at - 1])) found.push([at, at + alt.length]);
      }
    }
    return found.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  }

  const RANK = { keystone: 0, notable: 1, jewel: 2, small: 3 };
  // rows: [{id, name, kind, lines: [[İngilizce, Türkçe ya da '']]}] -> [{id, name, kind, line, marks}], en alakalı önce.
  function search(rows, query, synonyms) {
    const terms = termsOf(query, synonyms);
    if (!terms.length) return [];
    const out = [];
    for (const row of rows) {
      const all = fold([row.name, ...row.lines.flat()].join(' \n '));
      if (!terms.every(alts => spots(all, alts).length)) continue;
      const alts = terms.flat(), name = fold(row.name);
      const best = row.lines.find(([en, tr]) => spots(fold(`${en} \n ${tr}`), alts).length) || row.lines[0] || ['', ''];
      const shown = best[1] || best[0];
      const byName = terms.every(a => spots(name, a).length);
      out.push({ id: row.id, name: row.name, kind: row.kind, line: shown, marks: spots(fold(shown), alts), byName });
    }
    return out.sort((a, b) => b.byName - a.byName || (RANK[a.kind] ?? 4) - (RANK[b.kind] ?? 4) || a.name.localeCompare(b.name));
  }

  if (typeof module !== 'undefined') { module.exports = { fold, termsOf, search, spots }; return; }

  /* ---- Türkçe satırlar (yalnız Türkçe sitede, bir kez) ---- */
  let extra = { lines: {}, synonyms: {} }, loading = null;
  const load = () => loading ||= (SITE_LANG === 'tr'
    ? fetch('/api/tree-search').then(r => (r.ok ? r.json() : Promise.reject(new Error(r.status)))).then(d => { extra = d; }).catch(() => { loading = null; })
    : Promise.resolve());

  const kindName = kind => ({ keystone: 'Keystone', notable: 'Notable', jewel: _('Mücevher soketi') })[kind] || _('Küçük node');
  function marked(text, marks) {
    const out = [];
    let at = 0;
    for (const [from, to] of marks) {
      if (from < at) continue;
      out.push(text.slice(at, from), el('mark', { textContent: text.slice(from, to) }));
      at = to;
    }
    out.push(text.slice(at));
    return out;
  }

  /* input'a sonuç listesi bağlar. rows(): aranacak node'lar; taken(id): alınmış mı; onPick(id): node'a git;
     onFound(ids): ağaçta işaretlenecekler. Dönen node input'un yakınına yerleştirilir. */
  function attach(input, { rows, taken, onPick, onFound }) {
    const count = el('div', { className: 'ts-count', role: 'status' }), list = el('ul', {});
    const node = el('div', { className: 'ts-results', hidden: true }, count, list);
    let found = [], at = -1;
    const select = i => {
      at = i;
      [...list.children].forEach((li, n) => li.classList.toggle('on', n === at));
      const li = list.children[at];
      if (li) list.scrollTop = Math.max(0, li.offsetTop - list.offsetTop - 40);
      onPick(found[at].id);
    };
    const paint = () => {
      count.textContent = !found.length ? _('Eşleşme yok') : [_('{0} eşleşme', found.length), _('Enter: sıradaki'), found.length > LIMIT ? _('ilk {0} tanesi listede', LIMIT) : ''].filter(Boolean).join(' · ');
      list.replaceChildren(...found.slice(0, LIMIT).map((r, i) => el('li', {}, el('button', { type: 'button', onclick: () => {
        select(i);
        if (matchMedia('(max-width: 700px)').matches) node.hidden = true;   // telefonda liste ağacı kapatmasın
      } }, el('i', { className: 'ts-dot ' + r.kind }), el('span', {}, el('b', { textContent: r.name }),
        el('small', { textContent: ' ' + kindName(r.kind) + (taken(r.id) ? ' · ' + _('alındı ✓') : '') }), el('span', { className: 'ts-line' }, ...marked(r.line, r.marks)))))));
    };
    const run = async () => {
      await load();
      const query = input.value;
      const ready = rows().map(r => ({ ...r, lines: r.lines.map(en => [en, extra.lines[en] || '']) }));
      found = search(ready, query, extra.synonyms);
      at = -1;
      const active = query.trim().length >= 2;
      node.hidden = !active;
      paint();
      onFound(found.map(r => r.id));
    };
    input.addEventListener('input', run);
    input.addEventListener('focus', () => { load(); if (input.value.trim().length >= 2) node.hidden = false; });
    input.addEventListener('keydown', e => {
      if (e.key === 'Enter' && found.length) { e.preventDefault(); node.hidden = false; select((at + 1) % Math.min(found.length, LIMIT)); }
      if (e.key === 'Escape') node.hidden = true;
    });
    // Ağacın başka yerine tıklanınca liste kapanır (işaretler kalır).
    document.addEventListener('pointerdown', e => { if (e.target !== input && !node.contains(e.target)) node.hidden = true; });
    return { node, run };
  }

  window.TreeSearch = { fold, search, attach };
})();
