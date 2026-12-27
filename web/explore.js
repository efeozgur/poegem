/* Keşfet (/mekanik): üç panelli mekanik keşif alanı. Sol: süzgeçler, orta: arama ve dört görünüm (fikirler, grafik, parçalar, karşılaştırma), sağ: seçilenin incelemesi,
   altta keşif listesi. Bütün cevaplar POST /api/explore'dan gelir (explore.py); burada kural, puan ya da oyun bilgisi üretilmez.
   Durum adres sorgusundadır (bkz. KEYS + q, v, sel, idea, g, cmp, kind, bad); keşif listesi yalnız bu tarayıcıda (poegems.explorelist).
   ?s= ile gelen adresler rehberli keşiftir (web/mechanics.js). Eski ?e= ?event= ?id= ?p= bağlantıları buradaki karşılığına çevrilir. */
(() => {
  const LIST = 'poegems.explorelist', LAST = 'poegems.explorelast', LAYOUT = 'poegems.explorelayout', MAX_LIST = 12, MAX_ROOTS = 5;
  const KEYS = { cls: 'cls', asc: 'asc', w: 'weapon', w2: 'weapon2', u: 'unique', k: 'skill', dmg: 'damage', st: 'style', tr: 'trigger', def: 'defence', res: 'resource', foc: 'focus' };
  const OLD_STYLE = { auto: 'walking', resource: 'mana', burst: 'boss', elebleed: 'bleed', self: '', heavy: '' };
  const VIEWS = () => [['ideas', _('Mekanik fikirleri')], ['graph', _('Mekanik grafiği')], ['parts', _('İlgili parçalar')], ['compare', _('Karşılaştırma')]];
  const KIND = () => ({ unique: _('Unique eşya'), skill: _('Skill'), support: _('Support'), ascendancy: 'Ascendancy', passive: _('Pasif'), event: _('Olay'), resource: _('Kaynak'), damage: _('Hasar türü') });
  const KINDS = () => ({ unique: _('Unique eşyalar'), skill: _('Skill\'ler'), support: _('Support\'lar'), ascendancy: 'Ascendancy', passive: _('Pasifler') });
  // İlişki: [grafikteki bağ türü, parça → olay cümlesi]. Yön her zaman işin akışıdır.
  const REL = () => ({ produces: ['make', _('Üretir')], requires: ['need', _('Gerektirir')], consumes: ['spend', _('Tüketir')], triggers: ['trigger', _('Tetikler')], fills: ['fill', _('Doldurur')], reaches: ['make', _('Eşiğe ulaşır')], unlocks: ['open', _('Kullanıma açar')], awaits: ['press', _('Senin basmanı bekler')], lowers: ['lower', _('Azaltır')], grants: ['give', _('Verir')], converts: ['convert', _('Dönüştürür')],
    scales: ['scale', _('Arttıkça büyütür')], enhances: ['boost', _('Güçlendirir')], prevents: ['stop', _('Engeller')], conflicts: ['conflict', _('Çelişir')], supports: ['support', _('Destekler')] });
  // Kaynağın rolü (linerules.demand): "Gerektirir" yalnız gerçekten zorunlu olana denir.
  const ROLE = { consumes: () => ({ bypass: _('Cooldown atlatır'), optional: _('Varsa harcar'), required: _('Harcaması şart') }), requires: () => ({ optional: _('Varsa güçlenir'), damage: _('Hasar koşulu'), trigger: _('Başlatır') }) };
  const relText = e => ROLE[e.rel]?.()[e.role] || REL()[e.rel]?.[1] || e.rel;
  const TRUST = () => ({ text: ['t-text', _('Oyun metni'), _('Oyunun kendi metni açıkça söylüyor.')], rule: ['t-rule', _('Kuralla çıkarım'), _('Oyun kurallarından çıkan olası bağ; metin birebir söylemiyor.')], helper: ['t-conditional', _('Dolaylı destek'), _('Mekaniği başlatmaz, yalnız güçlendirir.')],
    unverified: ['t-unknown', _('Doğrulanmamış'), _('Kesin değil; oyunda denemelisin.')], conflict: ['t-conflict', _('Uyumsuz'), _('Birlikte çalışmaz ya da birbirini keser.')] });

  // Uyumluluk kararı (conditions.py STATES). Kart, ayrıntı, grafik, karşılaştırma, liste ve Atölye aynı kararı okur.
  const VERDICT = () => ({ verified: ['ok', '✓', _('Oyun metniyle doğrulanan'), _('Zorunlu koşulların hepsi oyun metnine göre sağlanıyor. Oyunda denenmiş demek değildir.')], conditional: ['warn', '◐', _('Koşullu uyumlu'), _('Çalışması bir koşula ya da şansa bağlı.')], missing: ['warn', '!', _('Eksik mekanizma var'), _('Zorunlu bir halka yok: bu parçalar tek başına çalışmaz.')],
    supporting: ['info', '+', _('Destekleyici ilişki'), _('Mekaniği başlatmaz, yalnız güçlendirir.')], unverified: ['unk', '?', _('Doğrulanmamış hipotez'), _('Kesin değil; oyunda denemelisin.')], incompatible: ['bad', '✕', _('Uyumsuz'), _('Birlikte çalışmaz ya da birbirini keser.')] });

  let shell = null, facets = null, call = 0, list = [], S = null, watch = false, here = false, extra = [], graphs = new Map(), graphBox = null, group = '', open = new Set(['who', 'weapon', 'control', 'damage']), tray = false, others = null, edge = null, kit = null, shown = '', timer = 0;
  const root = () => document.getElementById('explore');
  const read = (store, key) => { try { return store.getItem(key) || ''; } catch { return ''; } };
  const write = (store, key, value) => { try { store.setItem(key, value); } catch { /* yalnız bu sayfada kalır */ } };

  /* ---------- sunucu ---------- */
  const kept = new Map();
  async function ask(op, body = {}) {
    const key = JSON.stringify([op, body]);
    if (kept.has(key)) return kept.get(key);
    const r = await fetch('/api/explore', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ op, lang: SITE_LANG, ...body }) });
    if (!r.ok) throw new Error(r.status);
    const data = await r.json();
    if (kept.size > 80) kept.clear();
    kept.set(key, data);
    return data;
  }
  const scope = () => ({ filters: S.f, q: S.q });

  /* ---------- durum ve adres ---------- */
  function parse() {
    const p = new URLSearchParams(location.search), f = {};
    for (const [key, name] of Object.entries(KEYS)) f[name] = name === 'cls' || name === 'asc' ? p.get(key) || '' : [...new Set(p.getAll(key))].slice(0, 12);
    if (p.get('p')) { const style = OLD_STYLE[p.get('p')] ?? p.get('p'); if (style && !f.style.includes(style)) f.style.push(style); }
    if (f.asc) f.cls = facets.classes.find(c => c.ascs.some(a => a.id === f.asc))?.name || f.cls;
    const event = p.get('e') || p.get('event'), sel = p.get('sel') || p.get('id') || (event ? 'e:' + event : ''), v = p.get('v');
    return { f, q: (p.get('q') || '').slice(0, 200), v: ['graph', 'parts', 'compare'].includes(v) ? v : (p.get('id') || event) && !v ? 'graph' : 'ideas', sel, idea: p.get('idea') || '', g: p.getAll('g').slice(0, MAX_ROOTS), cmp: p.getAll('cmp').slice(0, 2), kind: p.get('kind') || '', bad: p.get('bad') === '1' };
  }
  function query(s = S) {
    const p = new URLSearchParams();
    for (const [key, name] of Object.entries(KEYS)) for (const one of [s.f[name]].flat()) if (one) p.append(key, one);
    if (s.q) p.set('q', s.q);
    if (s.v !== 'ideas') p.set('v', s.v);
    for (const key of ['sel', 'idea', 'kind']) if (s[key]) p.set(key, s[key]);
    for (const one of s.g) p.append('g', one);
    for (const one of s.cmp) p.append('cmp', one);
    if (s.bad) p.set('bad', '1');
    return String(p);
  }
  // Tek değişiklik yolu: adres güncellenir (geri/ileri çalışır), ekran ona göre çizilir.
  function go(changes, { replace = false } = {}) {
    S = { ...S, ...changes };
    const next = query(), path = location.pathname + (next ? '?' + next : '');
    if (path !== location.pathname + location.search) history[replace ? 'replaceState' : 'pushState']({}, '', path);
    updateLangLinks();
    paint();
  }
  const filters = changes => go({ f: { ...S.f, ...changes }, idea: '', g: [] });
  const toggle = (name, value) => filters({ [name]: S.f[name].includes(value) ? S.f[name].filter(x => x !== value) : [...S.f[name], value] });
  const count = () => Object.values(S.f).flat().filter(Boolean).length;
  const select = id => { edge = null; go({ sel: id }); panel('right'); };
  const panel = key => { shell.node.dataset.panel = key; if (key === 'right') shell.openRight(); };

  /* ---------- küçük parçalar ---------- */
  const button = (text, onclick, className = 'wb-btn small', more = {}) => kit.button(text, onclick, className, more);
  const picture = (card, size = 34) => (card.img ? el('img', { className: 'ex-ico', src: card.img, alt: '', loading: 'lazy', style: `width:${size}px;height:${size}px` }) : card.node ? kit.nodeIcon(card.node, size) : el('span', { className: 'ex-ico none', ariaHidden: 'true', textContent: '✦', style: `width:${size}px;height:${size}px` }));
  const kindOf = card => [KIND()[card.kind], card.keystone ? 'Keystone' : '', card.ascName, card.kind === 'unique' ? card.type || card.base : card.kind === 'skill' ? card.type : ''].filter(Boolean).join(' · ');
  const trust = key => { const [cls, text, title] = TRUST()[key] || TRUST().unverified; return el('span', { className: 'ds-proof ' + cls, textContent: text, title }); };
  const verdict = key => { const [cls, sign, text, title] = VERDICT()[key] || VERDICT().unverified; return el('span', { className: 'ex-mark ' + cls, title }, el('i', { textContent: sign, ariaHidden: 'true' }), text); };
  const note = (text, className = '') => el('p', { className: 'wb-note ' + className, textContent: text });
  const line = row => kit.line(row);
  const cardButton = (card, small, className = '') => el('button', { type: 'button', className: 'ex-card ' + className + (S.sel === card.id ? ' on' : ''), onclick: () => select(card.id), title: _('İncele: {0}', card.name) }, picture(card), el('span', {}, el('b', { lang: 'en', textContent: card.name }), el('small', { textContent: small ?? kindOf(card) })));
  const addButton = id => button(list.includes(id) ? _('✓ Listede') : _('+ Listeye'), () => (list.includes(id) ? drop(id) : add([id])), 'wb-btn small' + (list.includes(id) ? ' on' : ''), { ariaPressed: String(list.includes(id)) });
  const bones = n => el('div', { className: 'ex-wait', role: 'status', ariaLabel: _('Yükleniyor') }, ...Array.from({ length: n }, (_unused, i) => el('span', { className: 'ds-bone ' + ['b2', 'w8', 'w5'][i % 3] })));
  const broken = retry => el('div', { className: 'ds-empty', role: 'alert' }, el('b', { textContent: _('Sunucuya ulaşılamadı') }), el('p', { textContent: _('Seçimlerin duruyor. Bağlantını kontrol edip tekrar dene.') }), button(_('Tekrar dene'), retry, 'wb-btn gold'));
  const chip = (text, on, onclick, more = {}) => el('button', { type: 'button', className: 'wb-chip' + (on ? ' on' : ''), ariaPressed: String(Boolean(on)), onclick, textContent: text, ...more });
  // Uzun liste: ilk n satır, gerisi istenince.
  function some(rows, n, draw) {
    const box = el('div', { className: 'ex-rows' }, ...rows.slice(0, n).map(draw));
    if (rows.length > n) { const more = button(_('{0} tane daha', rows.length - n), () => { more.remove(); box.append(...rows.slice(n).map(draw)); }); box.append(more); }
    return box;
  }
  const section = (title, ...inside) => { const all = inside.filter(Boolean); return all.length ? el('section', { className: 'ex-sec' }, el('h3', { textContent: title }), ...all) : null; };
  const warnText = w => MechanicText.warn(w);
  const warnings = rows => el('ul', { className: 'ex-warn' }, ...rows.map(w => el('li', { className: w.level === 'block' ? 'bad' : 'warn' }, el('b', { textContent: w.level === 'block' ? '✕ ' + _('Uyumsuz') : '! ' + _('Dikkat') }), el('span', { textContent: warnText(w) }))));

  /* ---------- yazarken öneri ---------- */
  function finder(label, body, onpick) {
    const input = el('input', { type: 'search', placeholder: label, ariaLabel: label, autocomplete: 'off', maxLength: 60 }), out = el('div', { className: 'ex-found', role: 'listbox' });
    let mine = 0, wait = 0;
    input.oninput = () => {
      clearTimeout(wait);
      const now = ++mine, q = input.value.trim();
      if (q.length < 2) return put(out);
      wait = setTimeout(async () => {
        let got;
        try { got = await ask('find', { ...body, q }); } catch { if (now === mine) put(out, note(_('Arama yapılamadı, tekrar dene.'), 'bad')); return; }
        if (now !== mine) return;
        put(out, ...(got.list.length ? got.list.map(n => el('button', { type: 'button', className: 'ex-card', role: 'option', onclick: () => { input.value = ''; put(out); onpick(n); } }, n.card ? picture(n.card, 28) : el('span', { className: 'ex-ico none', style: 'width:28px;height:28px', textContent: '◈' }), el('span', {}, el('b', { lang: 'en', textContent: n.name }), el('small', { textContent: KIND()[n.kind] })))) : [note(_('Bu adla bir şey bulunamadı.'))]));
      }, 160);
    };
    const box = el('div', { className: 'ex-finder' }, input, out);
    box.addEventListener('keydown', e => {
      const way = { ArrowDown: 1, ArrowUp: -1 }[e.key], all = [input, ...out.querySelectorAll('button')], at = all.indexOf(document.activeElement);
      if (way && at >= 0) { e.preventDefault(); all[Math.min(all.length - 1, Math.max(0, at + way))].focus(); }
      if (e.key === 'Enter' && at === 0) all[1]?.click();
      if (e.key === 'Escape') { put(out); input.focus(); }
    });
    return box;
  }

  /* ---------- sol: süzgeçler ---------- */
  function fold(key, title, chosen, ...inside) {
    const node = el('details', { className: 'ex-fold', open: open.has(key) }, el('summary', {}, el('span', { textContent: title }), chosen ? el('b', { textContent: chosen, title: _('{0} seçim', chosen) }) : null), ...inside.filter(Boolean));
    node.addEventListener('toggle', () => { if (node.open) open.add(key); else open.delete(key); });
    return node;
  }
  function paintLeft() {
    const f = S.f, chips = (name, rows) => el('div', { className: 'wb-chips' }, ...rows.map(r => chip(r.name, f[name].includes(r.key), () => toggle(name, r.key), { id: `ex-${name}-${r.key.replace(/\W/g, '')}`, title: r.say || '' })));
    const cls = el('select', { id: 'ex-cls', ariaLabel: _('Sınıf'), onchange: e => filters({ cls: e.target.value, asc: '' }) }, new Option(_('Bütün sınıflar'), ''), ...facets.classes.map(c => new Option(c.name, c.name, false, c.name === f.cls)));
    const pool = facets.classes.filter(c => !f.cls || c.name === f.cls), asc = el('select', { id: 'ex-asc', ariaLabel: 'Ascendancy', onchange: e => { const id = e.target.value; filters({ asc: id, cls: facets.classes.find(c => c.ascs.some(a => a.id === id))?.name || f.cls }); } }, new Option(_('Bütün Ascendancy\'ler'), ''),
      ...pool.map(c => (f.cls ? c.ascs.map(a => new Option(a.name, a.id, false, a.id === f.asc)) : [Object.assign(document.createElement('optgroup'), { label: c.name })].map(g => { g.append(...c.ascs.map(a => new Option(a.name, a.id, false, a.id === f.asc))); return g; }))).flat());
    cls.value = f.cls; asc.value = f.asc;
    const arms = name => el('div', { className: 'ex-arms' }, ...facets.weapons.map(w => el('button', { type: 'button', id: `ex-${name}-${w.key.replace(/\W/g, '')}`, className: 'ex-arm' + (f[name].includes(w.key) ? ' on' : ''), ariaPressed: String(f[name].includes(w.key)), title: w.name, onclick: () => (name === 'weapon2' ? filters({ weapon2: f.weapon2.includes(w.key) ? [] : [w.key] }) : toggle(name, w.key)) }, w.img ? el('img', { src: w.img, alt: '', loading: 'lazy' }) : null, el('span', { textContent: w.name }))));
    const chosen = (name, title) => (f[name].length ? el('div', { className: 'wb-chips' }, ...f[name].map(v => chip(title(v) + ' ✕', true, () => toggle(name, v), { lang: 'en' }))) : null);
    const n = (...names) => names.map(k => f[k]).flat().filter(Boolean).length;
    const old = shell.left.scrollTop, focus = document.activeElement?.id;
    put(shell.left, el('button', { type: 'button', className: 'ex-close', onclick: () => panel('mid'), textContent: _('Sonuçları göster') }),
      count() ? button(_('Süzgeçleri temizle ({0})', count()), () => filters(Object.fromEntries(Object.values(KEYS).map(k => [k, k === 'cls' || k === 'asc' ? '' : []]))), 'wb-btn small') : note(_('Hiçbirini seçmek zorunda değilsin. İstediğin kadarını birleştir.')),
      fold('who', _('Sınıf ve Ascendancy'), n('cls', 'asc'), cls, asc),
      fold('weapon', _('Silah türü'), n('weapon'), arms('weapon')),
      fold('weapon2', _('2. silah seti'), n('weapon2'), note(_('İkinci setteki silah: yalnız onunla çalışan skill\'ler de gelir.')), arms('weapon2')),
      fold('unique', _('Unique eşya'), n('unique'), finder(_('Unique adı yaz'), { kinds: ['unique'] }, x => { if (!f.unique.includes(x.name)) filters({ unique: [...f.unique, x.name] }); }), chosen('unique', v => v)),
      fold('skill', _('Aktif skill'), n('skill'), finder(_('Skill adı yaz'), { kinds: ['skill'] }, x => { const id = x.id.slice(4); if (!f.skill.includes(id)) filters({ skill: [...f.skill, id] }); }), chosen('skill', v => kit.gemName(v))),
      fold('dmg', _('Hasar türü'), n('damage'), el('div', { className: 'wb-chips' }, ...facets.damage.map(d => chip(d, f.damage.includes(d), () => toggle('damage', d), { id: 'ex-damage-' + d, className: 'wb-chip d-' + d + (f.damage.includes(d) ? ' on' : ''), lang: 'en' })))),
      ...facets.groups.map(g => fold(g.key, g.name, f.style.filter(k => g.list.some(s => s.key === k)).length, chips('style', g.list))),
      fold('trigger', _('Neyle tetiklensin?'), n('trigger'), chips('trigger', facets.triggers)),
      fold('defence', _('Savunma mekanizması'), n('defence'), chips('defence', facets.defences)),
      fold('resource', _('Kaynak'), n('resource'), chips('resource', facets.resources)),
      fold('focus', _('Harita ya da boss'), n('focus'), chips('focus', facets.focus)));
    shell.left.scrollTop = old;
    if (focus) document.getElementById(focus)?.focus({ preventScroll: true });
  }

  /* ---------- orta: arama, etiketler, sekmeler ---------- */
  let search = null, bar = null, tags = null, foot = null;
  function makeTop() {
    search = el('input', { type: 'search', id: 'ex-q', maxLength: 200, autocomplete: 'off', placeholder: _('Ne yapmak istediğini yaz: "Dondurduğum düşmanlar patlasın"'), ariaLabel: _('Mekanik arama') });
    search.oninput = () => { clearTimeout(timer); timer = setTimeout(() => go({ q: search.value.trim(), idea: '', g: [], v: S.v === 'compare' ? 'ideas' : S.v }, { replace: true }), 260); };
    const form = el('form', { className: 'ex-search', role: 'search', onsubmit: e => { e.preventDefault(); clearTimeout(timer); go({ q: search.value.trim(), idea: '', g: [], v: S.v === 'compare' ? 'ideas' : S.v }); } }, search, el('button', { type: 'submit', className: 'wb-btn gold', textContent: _('Ara') }));
    bar = el('button', { type: 'button', className: 'wb-btn ex-only', onclick: () => panel('left') });
    tags = el('div', { className: 'ex-tags' });
    foot = el('div', { className: 'ex-tray' });
    shell.tabs.before(el('div', { className: 'ex-top' }, form, bar), tags);
    shell.body.after(foot);
  }
  const nameOf = (name, v) => {
    const rows = { weapon: facets.weapons, weapon2: facets.weapons, trigger: facets.triggers, defence: facets.defences, resource: facets.resources, focus: facets.focus, style: facets.groups.flatMap(g => g.list) }[name];
    const text = name === 'asc' ? facets.classes.flatMap(c => c.ascs).find(a => a.id === v)?.name : name === 'skill' ? kit.gemName(v) : rows?.find(r => r.key === v)?.name;
    return (text || v) + (name === 'weapon2' ? ' ' + _('(2. set)') : '');
  };
  function paintTags(got) {
    const mine = Object.values(KEYS).flatMap(name => [S.f[name]].flat().filter(Boolean).map(v => (name === 'cls' && S.f.asc ? null : chip(nameOf(name, v) + ' ✕', true, () => (name === 'cls' || name === 'asc' ? filters({ cls: '', asc: '' }) : toggle(name, v)), { title: _('Kaldır') })))).filter(Boolean);
    const readout = got && S.q ? [...(got.chain.length ? [got.chain.map(c => c.name).join(' → ')] : []), ...got.names.map(c => c.name), ...got.read.map(r => r.name)] : [];
    put(tags, ...(mine.length ? [el('div', { className: 'wb-chips' }, ...mine, mine.length > 1 ? button(_('Temizle'), () => filters(Object.fromEntries(Object.values(KEYS).map(k => [k, k === 'cls' || k === 'asc' ? '' : []]))), 'ex-link') : null)] : []),
      ...(readout.length ? [el('p', { className: 'ex-read' }, el('b', { textContent: _('Cümlenden anladığım: ') }), readout.join(' · '))] : []),
      ...(got && S.q && got.unknown.length ? [el('p', { className: 'ex-read dim', textContent: _('Tanımadığım sözcükler: {0}', got.unknown.join(', ')) })] : []));
    bar.textContent = count() ? _('Süzgeçler ({0})', count()) : _('Süzgeçler');
  }
  function paintTabs() {
    put(shell.tabs, ...VIEWS().map(([key, text]) => button(text, () => go({ v: key }), S.v === key ? 'on' : '', { role: 'tab', ariaSelected: String(S.v === key) })));
  }

  /* ---------- fikirler ---------- */
  const mark = (cls, sign, text) => el('span', { className: 'ex-mark ' + cls }, el('i', { textContent: sign, ariaHidden: 'true' }), text);
  function ideaRow(x) {
    const on = S.idea === x.id, must = x.missing.filter(m => !m.optional && !m.choice), box = el('article', { className: 'ex-idea' + (on ? ' open' : '') });
    const head = el('button', { type: 'button', className: 'ex-ideahead', ariaExpanded: String(on), onclick: () => go({ idea: on ? '' : x.id }) },
      el('span', { className: 'ex-pics' }, ...x.pieces.map(c => picture(c, 42))),
      el('span', { className: 'ex-what' }, el('b', { lang: 'en', textContent: x.title }), el('span', { className: 'ex-logic', textContent: x.logic }), ...must.slice(0, 2).map(m => el('small', { className: 'ex-lack', textContent: '! ' + (m.name ? _('Eksik: {0}', m.name) : m.text) }))),
      el('span', { className: 'ex-meta' }, x.damage.types.length ? kit.types(x.damage.types) : null, verdict(x.state), must.length ? mark('warn', '!', _p(must.length, '{0} eksik')) : null, x.warnings.length ? mark('bad', '✕', _p(x.warnings.length, '{0} uyarı')) : null, x.boss === 'no' ? mark('dim', '◌', _('Boss\'ta tek başına çalışmaz')) : null));
    box.append(head);
    if (on) { const body = el('div', { className: 'ex-detail' }, bones(3)); box.append(body); detail(x, body); }
    return box;
  }
  const flowText = x => {
    const by = new Map(x.flow.nodes.map(n => [n.id, n]));
    const box = id => { const n = by.get(id); return n.loose || n.state === 'missing' ? el('span', { className: n.state === 'missing' ? 'ex-lack' : 'ex-step', textContent: (n.state === 'missing' ? '! ' : '') + n.name }) : el('button', { type: 'button', className: 'ex-link', textContent: n.name, onclick: () => select(id) }); };
    return el('ul', { className: 'ex-flow' }, ...x.flow.edges.map(e => el('li', {}, box(e.from), el('i', { className: e.trust === 'conflict' ? 'bad' : '', textContent: '→ ' + relText(e) + ' →' }), box(e.to), trust(e.trust), e.when.length ? el('small', { textContent: _('Koşul: {0}', e.when.join(' + ')) }) : null)));
  };
  // Eksik halka: ne, neden ve sağlayan parçalar. İsteğe bağlı halka eksik sayılmaz.
  const lacks = m => el('div', { className: 'ex-gap' + (m.optional || m.choice ? ' free' : '') }, el('p', {}, el('b', { textContent: m.choice ? '→ ' + _('Senin seçimin') : m.optional ? '+ ' + _('İsteğe bağlı') : '! ' + _('Eksik') }), ' ', m.text), m.line ? more(line(m.line)) : null,
    m.give?.length ? el('div', { className: 'wb-chips' }, el('small', { textContent: _('Sağlayabilecekler:') }), ...m.give.map(c => chip('+ ' + c.name, list.includes(c.id), () => add([c.id]), { lang: 'en', title: _('Listeye ekle') }))) : null, m.event ? button(_('Sağlayanları göster'), () => go({ v: 'graph', g: ['e:' + m.event], sel: 'e:' + m.event }), 'ex-link') : null);
  const more = (...rows) => el('details', { className: 'ex-more' }, el('summary', { textContent: _('Oyun metni') }), ...rows.filter(Boolean));
  const guarded = r => { const box = lined(r); box.append(el('div', { className: 'ex-use' }, el('small', { textContent: _('Ne zaman işe yarar: {0}', r.use) }), r.toll ? el('small', { className: 'ex-lack', textContent: _('Bedeli: {0}', r.toll[1] || r.toll[0]) }) : null)); return box; };
  const lined = r => el('div', { className: 'ex-lined' }, cardButton(r.card, r.event), line(r.line), addButton(r.card.id));
  async function detail(x, body) {
    let d;
    try { d = await ask('idea', { id: x.id, ...scope() }); } catch { return put(body, broken(() => detail(x, body))); }
    if (S.idea !== x.id) return;
    const ids = d.pieces.map(c => c.id);
    put(body, el('div', { className: 'wb-row' }, button(_('Atölyeye aktar'), () => transfer(ids), 'wb-btn small gold'), button(_('Hepsini listeye ekle'), () => add(ids)), button(_('Grafikte aç'), () => go({ v: 'graph', g: [], sel: '' }))),
      el('p', { className: 'ex-verdict' }, verdict(d.state), el('small', { textContent: VERDICT()[d.state][3] })),
      el('div', { className: 'ex-cols' },
        d.stone ? section(_('Ne yapar?'), el('p', {}, el('b', { textContent: _('Kazancı: ') }), d.start), d.then ? el('p', {}, el('b', { textContent: _('Bedeli: ') }), d.then) : null, flowText(d)) : section(_('Nasıl oynanır?'), el('p', { textContent: _('Başlangıç: {0}', d.start) }), el('p', { textContent: d.opens ? _('Kullanıma açılan: {0} (kendiliğinden çalışmaz, sen kullanırsın)', d.then) : _('Tetiklenen: {0}', d.then) }), d.when.length ? note(_('Koşul: {0}', d.when.join(' + '))) : null, flowText(d)),
        d.stone ? null : section(_('Ana hasar'), d.damage.types.length ? kit.types(d.damage.types) : null, el('p', { textContent: [d.damage.by, d.damage.text].filter(Boolean).join(': ') || _('Bilinmiyor') })),
        section(_('Gereken parçalar'), ...d.pieces.map(c => el('div', { className: 'ex-lined' }, cardButton(c), addButton(c.id)))),
        d.alt.length ? section(_('{0} yerine', d.altFor), ...d.alt.map(c => el('div', { className: 'ex-lined' }, cardButton(c), addButton(c.id)))) : null,
        section(_('Eksik halkalar'), ...(d.missing.length ? d.missing.map(lacks) : [note(_('Bu zincirde bilinen bir eksik yok.'))])),
        d.turned ? section(_('Hasar dönüşümü'), el('p', {}, el('b', { lang: 'en', textContent: d.turned.rows.join(' · ') })), el('p', { textContent: d.turned.text }), more(...d.turned.lines.map(line), d.turned.line ? line(d.turned.line) : null)) : null,
        d.warnings.length ? section(_('Olası uyumsuzluklar'), warnings(d.warnings)) : null,
        d.stone ? null : section(_('Kaynak ihtiyacı'), el('p', { textContent: [d.resource.spirit ? _('{0} Spirit', d.resource.spirit) : '', ...d.resource.needs.map(x => _('{0} dolmalı; {1} kullanınca harcanır', x.name, x.by)), d.resource.eats.length ? _('Tükettiği: {0}', d.resource.eats.join(', ')) : '', d.resource.weapon.length ? _('Silah: {0}', d.resource.weapon.join(' + ')) : ''].filter(Boolean).join(' · ') || _('Metinde özel bir kaynak yazmıyor.') })),
        section(_('Harita ve boss'), el('p', { textContent: _('Harita: {0}', d.mapText) }), el('p', { textContent: _('Boss: {0}', d.bossText) })),
        d.answers.length ? section(_('Kendiliğinden nasıl çalışır?'), answers(d.answers)) : null,
        d.stone ? null : section(_('Nasıl büyütülür?'), d.scaling.length ? some(d.scaling, 4, lined) : note(_('Bu zinciri açıkça büyüten bir parça bulunamadı.'))),
        d.stone ? null : section(_('Savunma seçenekleri'), d.defence.length ? some(d.defence, 3, guarded) : note(_('Süzgeçlerine uyan bir savunma parçası bulunamadı.'))),
        section(_('Dayanak'), ...d.lines.map(line))));
  }
  const answers = rows => el('dl', { className: 'ex-answers' }, ...rows.flatMap(a => [el('dt', { textContent: a.q }), el('dd', { textContent: a.text })]));
  function groupsView(groups) {
    const cur = groups.find(g => g.key === group) || groups[0];
    if (!cur) return null;
    group = cur.key;
    const body = el('div', { className: 'ex-rows' }, ...cur.list.map(r => el('details', { className: 'ex-auto' }, el('summary', {}, picture(r.card, 34), el('span', {}, el('b', { lang: 'en', textContent: r.card.name + (r.via ? ' → ' + r.via : '') }), el('small', { textContent: r.line[1] || r.line[0] }))), answers(r.answers), el('div', { className: 'wb-row' }, button(_('İncele'), () => select(r.card.id)), addButton(r.card.id)))),
      cur.total > cur.list.length ? note(_('Bu grupta {0} parça var, ilk {1} tanesi gösteriliyor. Süzgeç ekleyerek daralt.', cur.total, cur.list.length)) : null);
    const box = el('section', { className: 'ex-groups' }, el('h3', { textContent: _('Kendiliğinden çalışan etkiler, çalışma biçimine göre') }), el('div', { className: 'wb-chips', role: 'group', ariaLabel: _('Çalışma biçimi') }, ...groups.map(g => chip(`${g.name} (${g.total})`, g.key === cur.key, () => { group = g.key; box.replaceWith(groupsView(groups)); }))), body);
    return box;
  }
  const EXAMPLES = () => [_('Yürürken düşmanlara hasar vermek istiyorum'), _('Dondurduğum düşmanlar patlasın'), _('Tek tuşla oynamak istiyorum'), _('Mana üzerinden hasarımı artırmak istiyorum'), _('Vuruldukça düşmanlara hasar vermek istiyorum'), _('Çok dayanıklı bir zehir build\'i yapmak istiyorum')];
  const examples = () => el('div', { className: 'ex-examples' }, el('b', { textContent: _('Örnek aramalar') }), ...EXAMPLES().map(t => el('button', { type: 'button', className: 'ex-link', textContent: t, onclick: () => { search.value = t; go({ q: t, v: 'ideas', idea: '', g: [] }); } })));
  const emptyView = text => el('div', { className: 'ds-empty' }, el('b', { textContent: _('Sonuç yok') }), el('p', { textContent: text }), count() ? button(_('Süzgeçleri temizle ({0})', count()), () => filters(Object.fromEntries(Object.values(KEYS).map(k => [k, k === 'cls' || k === 'asc' ? '' : []]))), 'wb-btn gold') : null, examples());
  async function ideasView(mine) {
    const got = await ask('ideas', scope());
    if (mine !== call) return;
    paintTags(got);
    const bare = !count() && !S.q, rows = el('div', { className: 'ex-ideas' });
    let all = got.list, loaded = got.list.length + extra.length;
    if (S.idea && !got.sections?.some(s => s.list.some(x => x.id === S.idea)) && !all.some(x => x.id === S.idea)) { try { all = [await ask('idea', { id: S.idea, ...scope() }), ...all]; } catch { /* süzgeçlere uymuyor: liste olduğu gibi */ } }
    if (mine !== call) return;
    const grow = () => {
      rows.replaceChildren(...all.map(ideaRow));
      if (loaded < got.total) rows.append(button(_('Daha fazla fikir ({0})', got.total - loaded), async e => { e.target.disabled = true; try { const more = (await ask('ideas', { ...scope(), offset: loaded })).list; loaded += more.length; extra = [...extra, ...more]; all = [...all, ...more.filter(x => !all.some(y => y.id === x.id))]; grow(); } catch { e.target.disabled = false; e.target.textContent = _('Yüklenemedi, tekrar dene'); } }, 'wb-btn'));
    };
    if (extra.length) all = [...all, ...extra.filter(x => !all.some(y => y.id === x.id))];
    grow();
    const sections = got.sections?.length ? el('div', { className: 'ex-home' }, ...got.sections.map(s => el('section', { className: 'ex-sec' }, el('div', { className: 'ex-homehead' }, el('h3', { textContent: s.name }), el('small', { textContent: s.say }), button(_('Hepsini gör'), () => toggle('style', s.key), 'ex-link', { ariaLabel: _('Hepsini gör: {0}', s.name) })), el('div', { className: 'ex-ideas' }, ...s.list.map(ideaRow))))) : null;
    const groups = got.groups?.length ? groupsView(got.groups) : null;
    const stones = got.stones?.length ? el('div', { className: 'ex-stones' }, ...got.stones.map(c => { const host = el('div', {}, bones(2)); BenchStones.explain(c.node, host); return el('section', { className: 'wb-box' }, el('h3', {}, el('span', { lang: 'en', textContent: c.name })), ...(c.text || []).map(line), el('div', { className: 'wb-row' }, button(_('İncele'), () => select(c.id), 'wb-btn small'), button(_('Atölyeye aktar'), () => transfer([c.id]), 'wb-btn small gold'), button(_('Grafikte aç'), () => go({ v: 'graph', g: [c.id], sel: c.id })), addButton(c.id)), host); })) : null;
    put(shell.body, ...[bare ? examples() : null, stones, groups, el('p', { className: 'ex-sum', role: 'status', textContent: got.total ? (bare ? _('Bir süzgeç seç, ne istediğini yaz ya da bir türden başla:') : _p(got.total, '{0} mekanik zinciri. Hiçbiri hazır build değildir: başlangıç noktasıdır.')) : '' }),
      sections || (got.total ? rows : emptyView(groups ? _('Bu seçimle iki parçalı bir zincir kurulamadı; yukarıdaki parçalardan biriyle başlayabilirsin.') : _('Oyun metinleri bu birleşimi desteklemiyor. Bir süzgeci kaldır ya da cümleni başka türlü yaz.'))),
      weaponHint(got.filters)].filter(Boolean));
  }
  const weaponHint = f => (f.weapon.length || f.unique.length ? el('p', { className: 'ex-sum' }, button(_('Bu silahla kullanabildiğin bütün skill\'ler'), () => go({ v: 'parts', kind: 'weapon' }), 'ex-link')) : null);

  /* ---------- parçalar ve silah ---------- */
  async function partsView(mine) {
    const armed = S.f.weapon.length || S.f.unique.length;
    if (S.kind === 'weapon' && armed) return weaponView(mine);
    const kind = S.kind === 'weapon' ? '' : S.kind, got = await ask('parts', { ...scope(), kind, bad: S.bad });
    if (mine !== call) return;
    paintTags(got);
    const total = Object.values(got.counts).reduce((a, b) => a + b, 0);
    const tabs = el('div', { className: 'wb-chips', role: 'group', ariaLabel: _('Parça türü') }, chip(_('Hepsi ({0})', total), !kind, () => go({ kind: '' })), ...Object.entries(KINDS()).map(([k, text]) => chip(`${text} (${got.counts[k]})`, kind === k, () => go({ kind: k }), { disabled: !got.counts[k] })), armed ? chip(_('Silahına göre'), false, () => go({ kind: 'weapon' })) : null);
    let all = got.list;
    const rows = el('div', { className: 'ex-parts' }), draw = p => el('article', { className: 'ex-part' }, cardButton(p), el('div', {}, el('p', { className: 'ex-why', textContent: p.why.map(w => w.name).filter(Boolean).join(' · ') }), p.why[0]?.line ? line(p.why[0].line) : null), addButton(p.id));
    const grow = () => { rows.replaceChildren(...all.map(draw)); if (all.length < got.total) rows.append(button(_('Daha fazla ({0})', got.total - all.length), async e => { e.target.disabled = true; try { all = [...all, ...(await ask('parts', { ...scope(), kind, offset: all.length })).list]; grow(); } catch { e.target.disabled = false; e.target.textContent = _('Yüklenemedi, tekrar dene'); } }, 'wb-btn')); };
    grow();
    const bad = got.hidden ? el('div', { className: 'ex-bad' }, button(S.bad ? _('Uyumsuzları gizle') : _p(got.hidden, 'Seçimine uymayan {0} parçayı nedeniyle göster'), () => go({ bad: !S.bad }), 'ex-link'), ...(S.bad && got.bad ? got.bad.map(b => el('div', { className: 'ex-lined' }, cardButton(b.card), mark('bad', '✕', reason(b.why)))) : [])) : null;
    put(shell.body, tabs, ...[got.total ? rows : emptyView(_('Bu seçime metniyle uyan bir parça bulunamadı.')), bad].filter(Boolean));
  }
  const reason = w => ({ law: _('{0} bu skill\'i kapatıyor: "{1}"', w.need, w.line), weapon: _('Silah uymuyor, istenen: {0}', w.need), offhand: _('Yan el bu silahla boş değil: {0}', w.need), support: _('Şuna takılamıyor: {0}', w.need), asc: _('Başka bir Ascendancy\'nin: {0}', w.need), cls: _('Başka bir sınıfın: {0}', w.need) })[w.code] || w.need;
  async function weaponView(mine) {
    let w = null;
    try { w = await ask('weapon', { ...scope(), bad: S.bad }); } catch (error) { if (error.message !== '404') throw error; }
    if (mine !== call) return;
    paintTags();
    if (!w) return put(shell.body, el('div', { className: 'ds-empty' }, el('b', { textContent: _('Seçili eşya bir silah değil') }), el('p', { textContent: _('Soldan bir silah türü ya da unique silah seç.') }), button(_('Bütün parçalar'), () => go({ kind: '' }), 'wb-btn gold')));
    const STATE = { set2: _('2. silah setiyle'), Shield: _('kalkan ister'), Buckler: _('buckler ister'), dual: _('iki silah ister') };
    const skill = s => el('div', { className: 'ex-lined' }, cardButton(s.card, [STATE[s.state], s.card.type].filter(Boolean).join(' · ')), s.types.length ? kit.types(s.types) : null, addButton(s.card.id), s.how?.length && s.cls !== 'direct' ? el('div', { className: 'ex-use' }, el('small', { textContent: s.cls === 'worn' ? _('{0} sayesinde', s.by) : _('Ek parça gerekir: {0}', s.by) }), more(...s.how.map(line))) : null);
    const CLS = { direct: _('Doğrudan uyumlu'), worn: _('Seçili eşyanla uyumlu: hasarı çevirir ya da ekler'), via: _('Dönüşüm ya da ek hasar parçasıyla uyumlu') };
    const withLine = r => el('div', { className: 'ex-lined' }, cardButton(r.card), line(r.line), addButton(r.card.id));
    const WHAT = { scale: _('Hasarı büyüten satır'), convert: _('Hasar türünü değiştiren satır') };
    put(shell.body, el('div', { className: 'wb-row' }, button(_('← Bütün parçalar'), () => go({ kind: '' })), el('h3', { textContent: w.name, lang: 'en' }), note(w.types.join(', '))),
      el('div', { className: 'ex-cols' },
        section(_p(w.total, 'Kullanılabilen {0} skill'), w.other ? note(_('Hasar türü süzgecin {0} skill\'i gizledi.', w.other)) : null, S.f.damage.length ? note(_('Silah uyumu ile hasar türü uyumu ayrı sorulardır: skill silahınla çalışır, istediğin türde vurması için ek parça gerekebilir.')) : null,
          ...(S.f.damage.length ? Object.keys(CLS).filter(k => w.classes[k]).map(k => el('div', {}, el('h4', { className: 'ex-cls', textContent: `${CLS[k]} (${w.classes[k]})` }), some(w.skills.filter(s => s.cls === k), 6, skill))) : [some(w.skills, 12, skill)])),
        w.bridges.length ? section(_('Hasarı bu türe çeviren ya da ekleyen parçalar'), some(w.bridges, 4, withLine)) : null,
        w.eases.length ? section(_('Silahı takma kuralını değiştirenler'), ...w.eases.map(withLine)) : null,
        w.scaling.length ? section(_('Silahın kendi mekaniği'), ...w.scaling.map(r => el('div', {}, el('small', { textContent: WHAT[r.what] }), line(r.line)))) : null,
        w.granted.length ? section(_('Silahın verdiği skill\'ler'), ...w.granted.map(g => (g.card ? cardButton(g.card, _('{0} verir', g.by)) : el('p', { textContent: g.name })))) : null,
        w.set2.length ? section(_('Yalnız 2. silah setiyle'), some(w.set2, 5, skill)) : null,
        w.uniques.length ? section(_('Unique eşyalar'), some(w.uniques, 5, withLine)) : null, w.supports.length ? section(_('Support\'lar'), some(w.supports, 5, withLine)) : null,
        w.ascendancies.length ? section('Ascendancy', some(w.ascendancies, 5, withLine)) : null, w.passives.length ? section(_('Pasifler'), some(w.passives, 5, withLine)) : null,
        w.bad ? section(_('Kullanılamayanlar'), button(S.bad ? _('Gizle') : _p(w.bad, 'Bu silahla kullanılamayan {0} skill\'i göster'), () => go({ bad: !S.bad }), 'ex-link'), S.bad ? some(w.badList, 12, b => el('div', { className: 'ex-lined' }, cardButton(b.card), mark('bad', '✕', _('İstenen: {0}', b.need)))) : null) : null));
  }

  /* ---------- grafik ---------- */
  // Sunucunun ilişkisi → çizimin sınıfı (renk) ve bağ türü (simge).
  const edgeClass = (e, nodes) => (e.gap ? 'missing' : e.trust === 'conflict' || e.rel === 'prevents' || e.rel === 'lowers' ? 'conflict' : e.trust === 'unverified' ? 'unverified' : e.rel === 'triggers' ? 'trigger' : ['fills', 'reaches', 'unlocks', 'awaits'].includes(e.rel) ? 'resource' : e.when.length || e.trust === 'helper' ? 'conditional' : nodes.get(e.from)?.kind === 'resource' || nodes.get(e.to)?.kind === 'resource' ? 'resource' : 'direct');
  async function chainView(mine, id) {
    const d = await ask('idea', { id, ...scope() });
    if (mine !== call) return;
    paintTags();
    const nodes = new Map(d.flow.nodes.map(n => [n.id, n])), ids = d.pieces.map(c => c.id);
    graphBox = kit.drawGraph(d.flow.nodes.map(n => ({ ...n, kind: n.kind === 'damage' ? 'resource' : n.kind })), d.flow.edges.map(e => ({ ...e, cls: edgeClass(e, nodes), tie: REL()[e.rel]?.[0] || 'boost' })), (type, x) => {
      if (type === 'edge') { edge = { ...x, a: nodes.get(x.from), b: nodes.get(x.to) }; paintRight(); panel('right'); graphBox.mark(x.from + '>' + x.to); return; }
      if (x.loose) return graphBox.mark(x.id);
      edge = null; go({ sel: x.id }, { replace: true }); panel('right');
    });
    if (S.sel && nodes.has(S.sel)) graphBox.mark(S.sel);
    const must = d.missing.filter(m => !m.optional);
    put(shell.body, el('div', { className: 'wb-row' }, el('b', { lang: 'en', textContent: d.title }), verdict(d.state), button(_('Yan bağları da yükle'), () => go({ g: ids }), 'wb-btn small gold'), button(_('← Fikrin ayrıntısı'), () => go({ v: 'ideas', idea: id }))),
      ...must.map(lacks), graphBox.legend, graphBox.node, note(_('Seçili fikrin ana zinciri. Kırmızı çerçeveli kutu eksik halkadır; oka tıkla, bağın oyun metnini gör.')));
  }
  const rootsOf = () => (S.g.length ? S.g : S.sel ? [S.sel] : [...S.f.unique.map(u => 'unique:' + u), ...S.f.skill.map(g => 'gem:' + g)].slice(0, 2));
  async function graphView(mine) {
    if (S.idea && !S.g.length) { try { return await chainView(mine, S.idea); } catch (error) { if (error.message !== '404') throw error; } }
    let roots = rootsOf(), start = null;
    if (!roots.length) { start = await ask('ideas', scope()); if (mine !== call) return; roots = (start.stones || []).map(c => c.id); const first = !roots.length && (start.list[0] || start.sections?.[0]?.list[0]); if (first) return chainView(mine, first.id); }
    paintTags(start);
    if (!roots.length) return put(shell.body, emptyView(_('Grafiği başlatacak bir parça yok. Bir parça seç ya da ara.')));
    const got = [];
    for (const id of roots) for (const more of [null, ...(graphs.get(id) || [])]) { try { got.push([id, await ask('graph', { id, filters: S.f, ...(more || {}) }), more]); } catch (error) { if (error.message !== '404') throw error; } if (mine !== call) return; }
    if (!got.length) return put(shell.body, emptyView(_('Bu kayıt bulunamadı.')));
    const nodes = new Map(), edges = new Map();
    for (const [, g] of got) { for (const n of g.nodes) nodes.set(n.id, n); for (const e of g.edges) edges.set(e.from + '>' + e.to, e); }
    const seen = [...nodes.values()].map(n => ({ ...n, kind: n.kind === 'damage' ? 'resource' : n.kind, state: 'have' })), drawn = [...edges.values()].map(e => ({ ...e, cls: edgeClass(e, nodes), tie: REL()[e.rel]?.[0] || 'boost' }));
    graphBox = kit.drawGraph(seen, drawn, (type, x) => { if (type === 'edge') { edge = { ...x, a: nodes.get(x.from), b: nodes.get(x.to) }; paintRight(); panel('right'); graphBox.mark(x.from + '>' + x.to); } else { edge = null; go({ sel: x.id, g: roots }, { replace: true }); panel('right'); } });
    if (S.sel) graphBox.mark(S.sel);
    const cur = nodes.get(S.sel), left = got.filter(([, g, m]) => !m).flatMap(([id, g]) => g.more.map(m => ({ id, name: nodes.get(id).name, key: m.rel + (m.out ? '>' : '<'), left: m.left - (graphs.get(id) || []).filter(x => x.rel === m.rel + (m.out ? '>' : '<')).length * 12, rel: m.rel }))).filter(m => m.left > 0);
    put(shell.body, el('div', { className: 'wb-row' }, ...roots.map(id => chip((nodes.get(id)?.name || id) + (roots.length > 1 ? ' ✕' : ''), true, () => { if (roots.length > 1) go({ g: roots.filter(x => x !== id) }); else select(id); }, { title: roots.length > 1 ? _('Grafikten çıkar') : _('İncele: {0}', nodes.get(id)?.name || '') })),
      cur && !roots.includes(cur.id) ? button(_('Şunun bağlarını da aç: {0}', cur.name), () => go({ g: [...roots, cur.id].slice(-MAX_ROOTS) }), 'wb-btn small gold') : null, cur && (roots.length > 1 || !roots.includes(cur.id)) ? button(_('Yalnız bunu göster'), () => go({ g: [cur.id] })) : null),
      graphBox.legend, graphBox.node, left.length ? el('div', { className: 'wb-chips' }, el('small', { textContent: _('Kalan bağlar:') }), ...left.map(m => button(`${m.name}: ${REL()[m.rel][1]} (+${m.left})`, () => { const had = graphs.get(m.id) || []; graphs.set(m.id, [...had, { rel: m.key, offset: 6 + had.filter(x => x.rel === m.key).length * 12 }]); paintMid(); }, 'wb-chip'))) : null,
      note(_('Kutuya tıkla: sağda incele. Oka tıkla: bağın oyun metnini gör. Yalnız seçtiğin parçanın bağları yüklenir.')));
  }

  /* ---------- karşılaştırma ---------- */
  async function compareView(mine) {
    paintTags();
    const pick = (at, id, name) => el('div', { className: 'ex-pick' }, id ? el('div', { className: 'wb-row' }, el('b', { lang: 'en', textContent: name || id }), button(_('Değiştir'), () => go({ cmp: at ? [S.cmp[0]] : S.cmp.slice(1) }))) : finder(at ? _('İkinci parça ya da mekanik') : _('Birinci parça ya da mekanik'), { events: true }, n => go({ cmp: [...S.cmp, n.id].slice(0, 2) })));
    const hints = [...new Set([...list, S.sel].filter(id => id && !S.cmp.includes(id)))];
    const quick = S.cmp.length < 2 && hints.length ? await ask('cards', { ids: hints }).catch(() => null) : null;
    if (mine !== call) return;
    const suggest = quick?.nodes?.length ? el('div', { className: 'wb-chips' }, el('small', { textContent: _('Listenden:') }), ...quick.nodes.map(n => chip(n.name, false, () => go({ cmp: [...S.cmp, n.id].slice(0, 2) }), { lang: 'en' }))) : null;
    if (S.cmp.length < 2) {
      const one = S.cmp[0] ? (await ask('cards', { ids: S.cmp }).catch(() => null))?.nodes?.[0] : null;
      if (mine !== call) return;
      return put(shell.body, note(_('İki eşya, skill, pasif ya da mekanik seç; ne üretip ne kullandıklarını, hangi koşulla başladıklarını yan yana gör.')), el('div', { className: 'ex-two' }, pick(0, S.cmp[0], one?.name), S.cmp[0] ? pick(1) : null), ...[suggest].filter(Boolean));
    }
    let c;
    try { c = await ask('compare', { ids: S.cmp, filters: S.f }); } catch (error) { if (error.message !== '404') throw error; if (mine === call) put(shell.body, emptyView(_('Bu kayıt bulunamadı.')), button(_('Yeniden seç'), () => go({ cmp: [] }))); return; }
    if (mine !== call) return;
    const [a, b] = c.nodes, head = n => (n.card ? cardButton(n.card) : el('button', { type: 'button', className: 'ex-card', onclick: () => select(n.id) }, el('span', { className: 'ex-ico none', style: 'width:34px;height:34px', textContent: '◈' }), el('span', {}, el('b', { textContent: n.name }), el('small', { textContent: KIND()[n.kind] }))));
    put(shell.body, el('div', { className: 'wb-row' }, button(_('Yeniden seç'), () => go({ cmp: [] })), button(_('İkisini de listeye ekle'), () => add(S.cmp)), button(_('Grafikte birlikte aç'), () => go({ v: 'graph', g: S.cmp }))),
      el('table', { className: 'ex-table' }, el('thead', {}, el('tr', {}, el('th', { textContent: '' }), el('th', {}, head(a)), el('th', {}, head(b)))), el('tbody', {}, ...c.rows.map(r => el('tr', { className: r.same ? 'same' : '' }, el('th', { scope: 'row', textContent: r.name }), ...r.cells.map(x => el('td', { textContent: x })))))),
      section(_('Birlikte çalışırlar mı?'), ...(c.bond.length ? c.bond.map(x => el('div', { className: x.state === 'missing' ? 'ex-gap' : '' }, el('p', {}, verdict(x.state), ' ' + x.say), ...x.record.missing.map(m => more(line(m.line))))) : c.warnings.some(w => w.level === 'block') ? [] : [note(_('Oyun metinlerinde ikisini doğrudan bağlayan bir satır yok. Ortak etiket tek başına sinerji sayılmaz.'))]), c.warnings.length ? warnings(c.warnings) : null),
      ...(c.shared.length ? [section(_('Ortak mekanikler'), el('div', { className: 'wb-chips' }, ...c.shared.map(n => chip(n.name, false, () => select(n.id)))))] : []));
  }

  /* ---------- sağ: inceleme ---------- */
  function relRows(rows, empty) {
    if (!rows.length) return note(empty);
    return some(rows, 6, r => el('details', { className: 'ex-rel' }, el('summary', {}, el('i', { textContent: relText(r) }), el('b', { textContent: r.name }), trust(r.trust)), r.line ? line(r.line) : null, r.when?.length ? note(_('Koşul: {0}', r.when.join(' + '))) : null, r.clash ? note(r.clash, 'bad') : null, button(_('İncele'), () => select(r.id), 'ex-link')));
  }
  const FIT = () => ({ asc: 'Ascendancy', weapon: _('Silah'), slot: _('Yuva'), support: _('Takıldığı skill') });
  const FIT_STATE = () => ({ ok: ['ok', '✓', _('Uyuyor')], missing: ['bad', '✕', _('Seçimine uymuyor')], unknown: ['dim', '?', _('Seçim yapmadın')] });
  async function paintRight() {
    const mine = call, id = S.sel, at = id + (edge ? '|' + edge.from + edge.to : ''), close = el('button', { type: 'button', className: 'ex-close', onclick: () => panel('mid'), textContent: _('← Sonuçlara dön') });
    if (edge) {
      shell.right.scrollTop = 0;
      shown = '';
      return put(shell.right, close, el('h3', { className: 'ex-title', textContent: `${edge.a.name} → ${edge.b.name}` }), el('p', {}, el('b', { textContent: relText(edge) + ' ' }), trust(edge.trust)), note(TRUST()[edge.trust][2]),
        section(_('Dayandığı oyun metni'), edge.line ? line(edge.line) : note(_('Bu bağ için tek bir satır yok; oyun kurallarından çıkarıldı.'))), edge.gap ? note(_('Bu halka eksik: zincir burada durur.'), 'bad') : null, edge.when.length ? section(_('Koşullar'), el('p', { textContent: edge.when.join(' + ') })) : null, edge.clash || edge.trust === 'conflict' ? section(_('Çelişki'), note(edge.clash || _('Birlikte çalışmazlar.'), 'bad')) : null,
        el('div', { className: 'wb-row' }, ...[edge.a, edge.b].filter(n => !n.loose).map(n => button(_('İncele: {0}', n.name), () => select(n.id)))));
    }
    if (!id) return put(shell.right, close, el('div', { className: 'ex-hint' }, el('b', { textContent: _('Bir parça ya da mekanik seç') }), note(_('Ortadaki herhangi bir eşyaya, skill\'e, pasife ya da olaya tıkla. Ne yarattığını, neyi kullandığını, hangi koşulla çalıştığını ve neyle çeliştiğini burada görürsün.')),
      el('h3', { textContent: _('Uyumluluk kararları') }), ...Object.keys(VERDICT()).map(k => el('p', { className: 'ex-key' }, verdict(k), el('small', { textContent: VERDICT()[k][3] }))),
      el('h3', { textContent: _('Bağların dayanağı') }), ...Object.keys(TRUST()).map(k => el('p', { className: 'ex-key' }, trust(k), el('small', { textContent: TRUST()[k][2] })))));
    if (shown !== at) put(shell.right, close, bones(4));
    let d;
    try { d = await ask('inspect', { id, filters: S.f }); } catch (error) { if (mine === call && S.sel === id) put(shell.right, close, error.message === '404' ? note(_('Bu kayıt bulunamadı.')) : broken(paintRight)); return; }
    if (mine !== call || S.sel !== id || edge) return;
    if (shown !== at) shell.right.scrollTop = 0;
    shown = at;
    put(shell.right, close, ...(d.event ? eventPanel(d) : piecePanel(d)).filter(Boolean));
  }
  function eventPanel(d) {
    const graph = () => go({ v: 'graph', g: [d.id], idea: '' });
    return [el('header', { className: 'ex-insp' }, el('span', { className: 'ex-ico none', style: 'width:44px;height:44px', textContent: '◈' }), el('div', {}, el('h3', { textContent: d.name }), el('small', { textContent: KIND()[d.kind] }))),
      el('div', { className: 'wb-row' }, button(_('Grafikte göster'), graph), button(_('Karşılaştır'), () => go({ v: 'compare', cmp: [...S.cmp, d.id].slice(-2) })), addButton(d.id)),
      section(_('Nasıl çalışır?'), ...(d.text.length ? d.text.map(line) : [note(_('Oyunun sözlüğünde bunun ayrı bir açıklaması yok.'))])),
      section(_('Bağlantıları'), el('p', { textContent: [_('{0} parça yaratır', d.made), _('{0} parça kullanır', d.used), d.stopped ? _('{0} parça engeller', d.stopped) : ''].filter(Boolean).join(' · ') }), button(_('Hepsini grafikte gez'), graph, 'ex-link')),
      d.defined.length ? section(_('Oyun kuralı'), ...d.defined.map(x => el('div', {}, el('p', {}, el('b', { textContent: `${d.names[x.from]} → ${REL()[x.rel][1]} → ${d.names[x.to]}` })), x.line ? line(x.line) : null, x.when.length ? note(_('Koşul: {0}', x.when.join(' + '))) : null))) : null,
      d.ideas.length ? section(_('Bu mekanikle kurulan zincirler'), ...d.ideas.map(brief)) : null];
  }
  const brief = b => el('div', { className: 'ex-brief' }, el('div', {}, ...b.pieces.map(c => cardButton(c, b.event ? _('{0} üzerinden', b.event) : undefined))), verdict(b.state), line(b.line));
  function piecePanel(d) {
    const c = d.card, full = c.slug ? '/gem/' + c.slug : c.kind === 'unique' ? '/esyalar?ara=' + encodeURIComponent(c.name) : c.node ? '/agac?n=' + c.node : '';
    const asFilter = c.kind === 'unique' ? ['unique', c.name] : c.kind === 'skill' && c.gem ? ['skill', c.gem] : null, conditions = [...new Set([...d.uses.filter(u => ['requires', 'triggers', 'fills'].includes(u.rel)).map(u => u.name), ...d.parts.flatMap(p => p.when)])];
    const stone = c.keystone && c.node ? el('div', {}, note(_('Keystone ilişkileri okunuyor…'))) : null;
    if (stone) BenchStones.explain(c.node, stone);
    return [el('header', { className: 'ex-insp' }, picture(c, 52), el('div', {}, el('h3', { lang: 'en', textContent: c.name }), el('small', { textContent: kindOf(c) }))),
      d.blocked ? el('p', { className: 'ex-block' }, mark('bad', '✕', reason(d.blocked))) : null,
      el('div', { className: 'wb-row' }, addButton(d.id), button(_('Atölyeye aktar'), () => transfer([d.id]), 'wb-btn small gold'), button(_('Grafikte göster'), () => go({ v: 'graph', g: [d.id] })), button(_('Karşılaştır'), () => go({ v: 'compare', cmp: [...S.cmp.filter(x => x !== d.id), d.id].slice(-2) })), stone,
        asFilter && !S.f[asFilter[0]].includes(asFilter[1]) ? button(_('Bundan başla'), () => filters({ [asFilter[0]]: [...S.f[asFilter[0]], asFilter[1]] }), 'wb-btn small', { title: _('Süzgece ekler: fikirler bu parçayla kurulur.') }) : null, full ? el('a', { className: 'ex-link', href: L(full), textContent: _('Tam sayfası') }) : null),
      section(_('Oyun metni'), ...d.text.map(line)),
      ...d.auto.map(a => section(_('Kendiliğinden çalışır: {0}', a.name), line(a.line), answers(a.answers))),
      section(_('Yarattığı olaylar'), relRows(d.makes, _('Metninde yarattığı bir olay yazmıyor.'))),
      section(_('Kullandığı olaylar'), relRows(d.uses, _('Metninde kullandığı bir olay yazmıyor.'))),
      d.branches.length ? section(_('Bağımsız etkileri'), note(_('Her biri yalnız kendi şartını ister; birinin yokluğu ötekini durdurmaz.')), ...d.branches.map(b => el('div', {}, el('p', {}, el('b', { textContent: _('{0} varsa', b.name) })), more(line(b.line))))) : null,
      section(_('Tetiklenme koşulları'), ...d.strict.map(x => el('div', {}, el('p', {}, el('b', { textContent: _('Zorunlu: ') }), x.text), more(line(x.line)))), conditions.length ? el('p', { textContent: conditions.join(' · ') }) : d.strict.length ? null : note(_('Metinde bir koşul yazmıyor.'))),
      section(_('Gereksinimler'), ...d.fits.map(f => el('p', { className: 'ex-fit' }, el('b', { textContent: FIT()[f.key] + ': ' }), f.text + ' ', mark(...FIT_STATE()[f.state]))), d.cost.length ? el('p', {}, el('b', { textContent: _('Kaynak') + ': ' }), d.cost.join(' · ')) : note(_('Kaynak: metinde yazmıyor.'))),
      section(_('Sinerjiler'), ...(d.synergy.length ? [some(d.synergy, 3, brief)] : [note(_('Oyun metinlerinden kurulabilen bir bağ bulunamadı.'))])),
      d.support.length ? section(_('Takılabildiği skill\'ler'), el('div', { className: 'wb-chips' }, ...d.support.map(r => chip(r.name, false, () => select(r.id), { lang: 'en' })))) : null,
      section(_('Çelişkiler'), d.clash.length || d.stops.length ? relRows([...d.clash, ...d.stops], '') : note(_('Metinde bilinen bir çelişki yok.'))),
      d.guard.length ? section(_('Savunma ve bedel'), ...d.guard.map(g => el('div', {}, el('p', {}, mark(g.cost ? 'warn' : g.kind === 'convert' ? 'dim' : 'ok', g.cost ? '−' : g.kind === 'convert' ? '⇄' : '+', g.name), ' ' + g.say), line(g.line)))) : null,
      section(_('Sınırlar'), d.limits.length ? el('ul', { className: 'ex-plain' }, ...d.limits.map(x => el('li', { textContent: x }))) : d.rules.length ? null : note(_('Metinde bir sınır yazmıyor.')), ...d.rules.slice(0, 6).map(r => el('div', {}, el('b', { textContent: r.name + ': ' }), line(r.line)))),
      note(_('Oyun sürümü: {0}', d.version))];
  }

  /* ---------- keşif listesi ---------- */
  const keep = () => { write(localStorage, LIST, JSON.stringify(list)); };
  function add(ids) { list = [...new Set([...list, ...ids])].slice(0, MAX_LIST); keep(); others = null; paint({ quiet: true }); }
  function drop(id) { list = list.filter(x => x !== id); others = null; keep(); paint({ quiet: true }); }
  async function paintTray() {
    const mine = call;
    if (!list.length) { tray = false; return put(foot, el('p', { className: 'wb-note', textContent: _('Keşif listesi boş. Beğendiğin parçalarda "+ Listeye" de; birlikte ne yaptıklarını, neyin eksik kaldığını burada görürsün.') })); }
    let cards;
    try { cards = (await ask('cards', { ids: list })).nodes; } catch { return put(foot, note(_('Keşif listesi yüklenemedi.'), 'bad'), button(_('Tekrar dene'), paintTray)); }
    if (mine !== call) return;
    const row = el('div', { className: 'ex-trayrow' }, el('b', { textContent: _('Keşif listesi ({0})', cards.length) }), el('div', { className: 'ex-traylist' }, ...cards.map(n => el('span', { className: 'ex-pill' }, el('button', { type: 'button', title: n.name, onclick: () => select(n.id) }, n.card ? picture(n.card, 26) : el('i', { textContent: '◈' }), el('span', { textContent: n.name, lang: 'en' })), el('button', { type: 'button', ariaLabel: _('Listeden çıkar: {0}', n.name), textContent: '✕', onclick: () => drop(n.id) })))),
      el('div', { className: 'wb-row' }, button(tray ? _('Çözümlemeyi kapat') : _('Listeyi çözümle'), () => { tray = !tray; paintTray(); }, 'wb-btn small', { ariaExpanded: String(tray) }), cards.length > 1 ? button(_('Karşılaştır'), () => go({ v: 'compare', cmp: list.slice(0, 2) })) : null, button(_('Atölyeye aktar'), () => transfer(list), 'wb-btn small gold')));
    foot.classList.toggle('open', tray);
    if (!tray) return put(foot, row);
    const body = el('div', { className: 'ex-shelf' }, bones(2));
    put(foot, body, row);
    let d;
    try { d = await ask('list', { ids: list, filters: S.f }); } catch { return put(body, broken(paintTray)); }
    if (mine !== call) return;
    put(body, el('div', { className: 'ex-cols' },
      section(_('Ortak mekanikler'), ...(d.shared.length ? d.shared.slice(0, 6).map(s => el('p', {}, button(s.name, () => select('e:' + s.key), 'ex-link'), ' ', [s.makes.length ? _('yaratan: {0}', s.makes.join(', ')) : _('yaratan yok'), s.uses.length ? _('kullanan: {0}', s.uses.join(', ')) : ''].filter(Boolean).join(' · '))) : [note(_('Bu parçaların paylaştığı bir mekanik bulunamadı.'))])),
      section(_('Doğrudan bağlar'), ...(d.links.length ? d.links.slice(0, 5).map(x => el('p', {}, verdict(x.state), ' ', x.say)) : [note(_('Oyun metni bu parçaları birbirine bağlamıyor.'))])),
      section(_('Eksik halkalar'), ...(d.missing.length ? d.missing.map(m => el('div', {}, el('p', {}, mark('warn', '!', m.text)), el('small', { textContent: _('İsteyen: {0}', m.by.join(', ')) }), m.give.length ? el('div', { className: 'wb-chips' }, ...m.give.map(c => chip('+ ' + c.name, false, () => add([c.id]), { lang: 'en' }))) : null)) : [note(_('Bilinen bir eksik yok.'))])),
      section(_('Çelişkiler'), d.warnings.length ? warnings(d.warnings) : note(_('Bilinen bir çelişki yok.'))),
      section(_('Alternatifiyle değiştir'), el('div', { className: 'wb-chips' }, ...cards.filter(n => n.card).map(n => chip(n.name, others?.id === n.id, async () => { try { others = await ask('similar', { id: n.id, filters: S.f }); } catch { others = null; } paintTray(); }, { lang: 'en' }))),
        ...(others ? (others.list.length ? others.list.slice(0, 5).map(o => el('div', { className: 'ex-lined' }, cardButton(o.card, _('Ortak iş: {0}', o.both.join(', '))), button(_('Bununla değiştir'), () => { list = list.map(x => (x === others.id ? o.card.id : x)); add([]); }), button(_('Karşılaştır'), () => go({ v: 'compare', cmp: [others.id, o.card.id] })))) : [note(_('Aynı işi gören başka bir parça bulunamadı.'))]) : []))));
  }

  /* ---------- atölyeye aktarma ---------- */
  // load: aktarma özetini getiren iş. Kombo Keşfi (web/combo.js) aynı pencereyi kendi özetiyle açar; `extra(d)` özetin altına eklenir.
  async function transfer(ids, load = () => ask('transfer', { ids, ...scope() }), extra = null) {
    kit = Bench.kit;
    const body = el('div', { className: 'ex-move' }, bones(3)), win = kit.dialog(_('Atölyeye aktar'), 'small', body);
    let d, current;
    try { await kit.prepare(); [d, current] = [await load(), kit.current()]; } catch { return put(body, broken(() => { win.close(); transfer(ids, load, extra); })); }
    if (d.blocked) return put(body, el('p', {}, mark('bad', '✕', _('Bu zincir aktarılamaz'))), note(d.blocked), el('div', { className: 'wb-row' }, button(_('Keşfe devam et'), () => win.close())));
    const parts = { char: d.char.cls ? d.char : {}, slots: Object.fromEntries(Object.entries(d.slots).map(([slot, name]) => [slot, { name }])), skills: d.skills.map((s, i) => ({ gem: s.gem, supports: s.supports, role: s.role || '', ...(s.inside && { inside: s.inside }) })), nodes: [], ...(d.stones.length && { stones: d.stones.map(x => x.id) }), style: d.style, goal: d.goal };
    const ascName = d.ascName || (d.char.asc ? nameOf('asc', d.char.asc) : ''), SLOT = kit.SLOT(), rows = [[_('Sınıf'), [d.char.cls, d.char.asc ? ascName : ''].filter(Boolean).join(' · ') || _('Seçilmedi')], ...Object.entries(d.slots).map(([slot, name]) => [SLOT[slot], name]), ...d.skills.map(s => [_('Skill'), [kit.gemName(s.gem) + (s.inside ? ` (${s.inside.map(x => kit.gemName(x.gem)).join(', ')})` : ''), ...s.supports.map(kit.gemName)].join(' + ')]), ...d.stones.map(x => [_('Planlanan Keystone'), x.name]),
      ...[[_('Tarz'), d.goal.styles], [_('Hedef mekanikler'), d.goal.events], [_('Hedef düğümler'), d.goal.nodes]].filter(([, x]) => x.length).map(([k, x]) => [k, x.join(', ')]), ...(d.goal.weapon ? [[_('İstenen silah'), d.goal.weapon]] : [])];
    const name = el('input', { maxLength: 60, ariaLabel: _('Yeni build\'in adı'), placeholder: _('Yeni build\'in adı') }), said = el('p', { role: 'status' });
    const done = (text, more = [], whole = true) => put(body, el('p', { className: 'ex-done' }, mark(whole ? 'ok' : 'warn', whole ? '✓' : '!', text)), ...more, el('div', { className: 'wb-row' }, button(_('Atölyeyi aç'), () => { win.close(); navigate('/atolye'); }, 'wb-btn gold'), button(_('Keşfe devam et'), () => win.close())));
    const swap = d.ready ? d.ready.swaps.map(s => _('{0}: {1} yerine {2}', s.slotName, s.out.join(' + '), s.in)) : null;
    const short = [...d.goal.gaps, ...(d.ready ? d.ready.short.map(s => s.say) : [])].filter((x, i, all) => all.indexOf(x) === i), left = d.out.filter(o => !o.given), given = d.out.filter(o => o.given);
    const send = async how => {
      let out;
      try { out = await Bench.receive(how === 'merge' && d.merge ? { ...parts, slots: Object.fromEntries(Object.entries(d.merge).map(([slot, name]) => [slot, { name }])), goal: { ...d.goal, gaps: [...swap, ...left.map(o => `${o.card.name}: ${o.why}`), ...short] }, track: true } : { ...parts, track: true }, { how, name: name.value.trim() || [d.char.asc ? ascName : d.char.cls, ...Object.values(d.slots).slice(0, 1), ...d.skills.slice(0, 1).map(s => kit.gemName(s.gem))].filter(Boolean).join(' · ').slice(0, 60) }); } catch { said.textContent = _('Aktarılamadı, tekrar dene.'); return; }
      if (out.full) { said.textContent = _('Atölyede yer kalmadı (en çok 30 build). Eskilerden birini sil.'); return; }
      // Dolu yuva yüzünden giremeyen zorunlu parça varken "eklendi" denmez; ne girdi, ne kaldı ayrı ayrı yazılır.
      const change = how === 'merge' ? swap || out.swap : [], stuck = [...out.stuck, ...left.map(o => `${o.card.name}: ${o.why}`)], rest = how === 'merge' ? short : d.goal.gaps, open = rest.length || change.length || stuck.length;
      done(how === 'new' ? _('Yeni build açıldı: {0}', out.build.name) : open ? _('Boş yerlere eklendi ama henüz tamamlanmadı.') : _('Açık build\'ine eklendi.'), [[_('Eklenenler'), out.added], [_('Zaten vardı'), out.had], [_('Değişmesi gerekenler'), change], [_('Eklenemeyenler'), stuck], [_('Çözülmemiş gereksinimler'), rest]]
        .filter(([, rows]) => rows.length).map(([title, rows]) => section(title, el('ul', { className: 'ex-plain' }, ...[...new Set(rows)].map(r => el('li', { textContent: r })))))
        .concat(open ? [note(_('Kalanlar Atölyede bu build\'in hedefleri arasında durur.'))] : []), !open);
    };
    const nothing = !d.stones.length && !d.skills.length && !Object.keys(d.slots).length && !d.char.cls && !d.goal.nodes.length && !d.goal.events.length && !d.goal.styles.length && !d.goal.weapon;
    put(body, nothing ? note(_('Aktarılacak bir şey yok: önce bir parça seç.')) : null, el('table', { className: 'ex-table' }, el('tbody', {}, ...rows.map(([k, v]) => el('tr', {}, el('th', { scope: 'row', textContent: k }), el('td', { textContent: v }))))),
      d.warnings.length ? section(_('Uyumsuzluklar'), warnings(d.warnings)) : null, d.goal.gaps.length ? section(_('Eksik kalanlar (hedef olarak gider)'), el('ul', { className: 'ex-plain' }, ...d.goal.gaps.map(g => el('li', { textContent: g })))) : null,
      ...[[_('Aktarılamayanlar'), left], [_('Eşyasıyla gelenler'), given]].map(([title, rows]) => (rows.length ? section(title, ...rows.map(o => el('p', {}, el('b', { lang: 'en', textContent: o.card.name + ': ' }), o.why))) : null)),
      extra ? await extra(d, current) : null,
      nothing ? null : section(_('Yeni build olarak'), note(_('Atölyedeki build\'lerine dokunulmaz.')), name, button(_('Yeni build aç'), () => send('new'), 'wb-btn gold')),
      nothing || !current ? null : section(_('Açık build\'ine ekle: {0}', current), note(_('Yalnız boş yuvalara eklenir; dolu yuvalar, skill\'lerin ve ağacın değişmez.')), button(_('Boş yerlere ekle'), () => send('merge'))), said);
  }

  /* ---------- çizim ---------- */
  async function paintMid() {
    const mine = call;
    shell.node.classList.add('busy');
    const wait = setTimeout(() => { if (mine === call) put(shell.body, bones(6)); }, 220);
    try { await { ideas: ideasView, graph: graphView, parts: partsView, compare: compareView }[S.v](mine); }
    catch (error) { console.error('explore', error); if (mine === call) { paintTags(); put(shell.body, broken(() => paint())); } }
    clearTimeout(wait);
    if (mine === call) shell.node.classList.remove('busy');
  }
  let was = '';
  function paint({ quiet = false } = {}) {
    ++call;
    const now = JSON.stringify([S.f, S.q, S.v, S.kind, S.cmp, S.g]), top = shell.body.scrollTop, moved = now !== was;
    if (moved && !quiet) { extra = []; graphs = new Map(); }
    was = now;
    if (document.activeElement !== search) search.value = S.q;
    write(sessionStorage, LAST, query());
    paintTabs();
    paintLeft();
    paintMid().then(() => { shell.body.scrollTop = moved && !quiet ? 0 : top; });
    paintRight();
    paintTray();
  }

  /* Adres ?s= taşıyorsa rehberli keşif açılır; değilse çalışma alanı. */
  async function start() {
    const page = document.getElementById('mechanics'), p = new URLSearchParams(location.search), guided = p.has('s');
    page.classList.toggle('guided', guided);
    root().hidden = guided;
    if (guided) { here = false; return MechanicsGuide.open(); }
    if (!watch) { watch = true; new MutationObserver(() => { if (page.hidden) here = false; }).observe(page, { attributes: true, attributeFilter: ['hidden'] }); addEventListener('keydown', e => { if (e.key === 'Escape' && here && !document.querySelector('dialog[open]')) panel('mid'); }); }
    kit = Bench.kit;
    // Başka sayfadan boş adrese dönülürse bu sekmedeki son keşif geri gelir.
    if (!here && !location.search && read(sessionStorage, LAST)) { history.replaceState(history.state, '', location.pathname + '?' + read(sessionStorage, LAST)); updateLangLinks(); }
    here = true;
    if (!shell) {
      put(root(), bones(6));
      try { [facets] = await Promise.all([ask('facets'), MechanicText.ready()]); } catch { return put(root(), broken(start)); }
      if (shell) return paintAll();
      shell = kit.frame(root(), LAYOUT, [_('Süzgeçler'), _('Mekanik inceleme')], 'ex');
      const nav = document.querySelector('body>nav');
      new ResizeObserver(() => root()?.style.setProperty('--navh', nav.offsetHeight + 'px')).observe(nav);
      put(shell.head, el('h1', { textContent: _('Keşfet') }), el('p', { className: 'wb-note', textContent: _('Hazır build vermez; hangi parçanın neden birlikte çalıştığını gösterir. Bağlar oyun {0} metinlerinden kurallarla çıkarıldı, oyunda denenmedi.', facets.version) }), el('div', { className: 'wb-acts' }, el('a', { className: 'wb-btn small', href: L('/mekanik') + '?s=basla', textContent: _('Rehberli keşif') }), button(_('Bağlantıyı kopyala'), async e => { const b = e.target, old = _('Bağlantıyı kopyala'); try { await navigator.clipboard.writeText(location.href); b.textContent = _('Kopyalandı'); } catch { b.textContent = _('Kopyalanamadı'); } setTimeout(() => { b.textContent = old; }, 1600); })));
      makeTop();
      shell.node.addEventListener('click', e => { if (e.target === shell.node.querySelector('.wb-grid') || e.target.classList.contains('wb-grip')) panel('mid'); });
      try { list = JSON.parse(read(localStorage, LIST) || '[]').filter(x => typeof x === 'string').slice(0, MAX_LIST); } catch { list = []; }
    }
    paintAll();
  }
  function paintAll() { S = parse(); edge = null; shell.node.dataset.panel = 'mid'; was = ''; for (const [key, name] of Object.entries({ weapon2: 'weapon2', unique: 'unique', skill: 'skill', dmg: 'damage', trigger: 'trigger', defence: 'defence', resource: 'resource', focus: 'focus' })) if (S.f[name].length) open.add(key); for (const g of facets.groups) if (g.list.some(s => S.f.style.includes(s.key))) open.add(g.key); paint(); }
  window.openMechanics = start;
  window.ExploreMove = (load, extra) => transfer([], load, extra);
})();
