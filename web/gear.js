/* Eşya danışmanının arayüzü: Atölye'nin eşya penceresindeki dört sekme (Unique önerileri, Rare rehberi, Karşılaştır, Trade) ve Ekipman sekmesinin üstündeki özet.
   Cevaplar sunucudan gelir (POST /api/bench, op: gear | rare | uniques | versus; gearadvisor.py). Build'i yalnız ctx.change / ctx.wear değiştirir, o da düğmeye basınca. */
(() => {
  const G = window.GearData, K = () => window.Bench.kit, DEFAULT_LEAGUE = 'Conquerors of Wraeclast', LEAGUE = 'poegems.league';
  const CLS = () => ({ must: _('Zorunlu'), high: _('Yüksek öncelik'), useful: _('Faydalı'), maybe: _('Duruma bağlı'), none: _('Gereksiz'), clash: _('Çelişkili') });
  const CLS_SAY = () => ({ must: _('Karşılanmayan bir şartı kapatır: onsuz bir parça çalışmaz.'), high: _('Ana mekanizmana ya da açık bir savunma eksiğine doğrudan işler.'), useful: _('İşe yarar ama öncekilerden sonra gelir.'), maybe: _('Bir koşulu var ya da bilgin eksik.'), none: _('Bu build\'de karşılığı yok.'), clash: _('Build\'in kullandığı bir mekaniği bozar.') });
  const TRUST = () => ({ text: ['text', _('Oyun metniyle desteklenen')], rule: ['rule', _('Kurallarla çıkarılan')], cond: ['conditional', _('Koşullu')], open: ['verify', _('Doğrulanmamış')], clash: ['conflict', _('Uyumsuz')] });
  const STEP = () => ({ min: _('En az'), target: _('Hedef'), high: _('Yüksek kalite') });
  const GOAL = () => ({ balanced: _('Dengeli gelişim'), damage: _('Daha fazla hasar'), tough: _('Daha fazla dayanıklılık'), fast: _('Hızlı harita temizleme'), boss: _('Boss savaşları'), budget: _('Düşük bütçe'), own: _('Kendi hedefim') });
  const DEFENCE = () => ({ '': _('Takılı zırhlarıma göre'), armour: 'Armour', evasion: 'Evasion', es: 'Energy Shield', hybrid: 'Hybrid', block: 'Block', balanced: _('Dengeli'), own: _('Mekaniğe özel') });
  const WANT = () => ({ any: _('Dengeli'), rare: _('Rare ağırlıklı'), unique: _('Unique ağırlıklı') });
  const TABS = () => [['pick', _('Eşya seç')], ['uniques', _('Unique Önerileri')], ['rare', _('Rare Eşya Rehberi')], ['versus', _('Eşya Karşılaştır')], ['trade', _('Trade Ara')]];
  const PROBLEM = p => ({ cap: () => (p.affix === 'p' ? _('{0} ön ek seçili; bu eşyada en çok {1} olur.', p.have, p.max) : _('{0} son ek seçili; bu eşyada en çok {1} olur.', p.have, p.max)), group: () => _('Aynı mod grubundan iki satır birlikte çıkmaz: "{0}" ve "{1}".', p.a, p.b), level: () => _('"{0}" için eşya seviyesi en az {1} olmalı.', p.line, p.need), kind: () => _('"{0}" seçtiğin zırh türünde çıkmaz.', p.line), gone: () => _('Şablondaki {0} mod güncel veride yok.', p.n) })[p.code]();
  const ARMOUR = on => on.split('_').map(k => ({ str: 'Armour', dex: 'Evasion', int: 'Energy Shield' })[k]).join(' + ');
  const cls = key => el('span', { className: 'ga-cls c-' + key, textContent: CLS()[key], title: CLS_SAY()[key] });
  const trust = key => el('span', { className: 'dc-trust t-' + TRUST()[key][0], textContent: TRUST()[key][1] });
  const league = () => { try { return localStorage.getItem(LEAGUE) || DEFAULT_LEAGUE; } catch { return DEFAULT_LEAGUE; } };
  const gearOf = ctx => ctx.build().gear || {};
  // Tek yazma yolu: Atölye'nin change()'i (geri alınabilir). Takılı eşyaya dokunmaz.
  const write = (ctx, work) => ctx.change(b => { const next = JSON.parse(JSON.stringify(b.gear || {})); work(next); b.gear = next; }, { left: false, quiet: true });
  const writePlan = (ctx, key, work) => write(ctx, g => { const p = (g.plan ||= {})[key] ||= {}; work(p); });
  const cache = new Map();
  function ask(ctx, body) {
    const full = { ...ctx.payload(), gear: G.prefs(gearOf(ctx)), ...body }, key = JSON.stringify(full);
    if (!cache.has(key)) {
      if (cache.size > 40) cache.clear();
      cache.set(key, ctx.post(full).catch(error => { cache.delete(key); throw error; }));
    }
    return cache.get(key);
  }
  const select = (label, options, value, onpick) => { const s = el('select', { ariaLabel: label }, ...options.map(([v, t]) => el('option', { value: v, textContent: t, selected: v === value }))); s.onchange = () => onpick(s.value); return el('label', {}, el('span', { textContent: label }), s); };
  const number = (label, value, max, onpick, hint = '–') => { const i = el('input', { type: 'number', min: 1, max, inputMode: 'numeric', value: value ?? '', placeholder: hint, ariaLabel: label }); i.onchange = () => onpick(i.value === '' ? null : Math.min(max, Math.max(1, Math.round(Number(i.value)) || 1))); return el('label', {}, el('span', { textContent: label }), i); };
  const failed = again => el('div', { className: 'wb-row' }, K().note(_('Cevap alınamadı.')), K().button(_('Tekrar dene'), again));
  const paste = (text, node) => navigator.clipboard.writeText(text).then(() => { node.textContent = _('Kopyalandı'); }, () => { node.textContent = _('Kopyalanamadı'); });

  /* ---------- Rare rehberi ---------- */
  const guideAsk = (ctx, key) => { const p = gearOf(ctx).plan?.[key] || {}; return ask(ctx, { op: 'rare', slot: key, kind: p.kind || '', base: p.base || '', ilvl: p.ilvl || null }); };
  function modRow(guide, m, rows, add) {
    const { line, button } = K(), stop = m.locked ? { code: 'level', line: m.lines[0][0], need: m.from } : G.blocked(guide, rows, m.id), has = rows.some(r => r.id === m.id);
    const why = p => (p.code === 'cap' ? (p.affix === 'p' ? _('Ön ek yeri dolu ({0}); önce birini çıkar.', guide.cap) : _('Son ek yeri dolu ({0}); önce birini çıkar.', guide.cap)) : PROBLEM(p));
    const tiers = el('table', { className: 'ga-tiers' }, el('thead', {}, el('tr', {}, ...[_('Kademe'), _('Değer'), _('Eşya seviyesi')].map(t => el('th', { textContent: t })))),
      el('tbody', {}, ...m.tiers.map((x, i) => el('tr', { className: guide.ilvl && x.lvl > guide.ilvl ? 'off' : m.pick && i === m.pick.target ? 'pick' : '' }, el('td', { textContent: x.n }), el('td', { lang: 'en', textContent: x.text.map(l => l[0]).join(' / ') + (x.on.length ? ` (${x.on.map(ARMOUR).join(', ')})` : '') }), el('td', { textContent: x.lvl })))));
    return el('article', { className: 'ga-mod c-' + m.cls }, el('header', {}, cls(m.cls), el('span', { className: 'ga-meta', textContent: [m.affix === 'p' ? _('Ön ek') : _('Son ek'), m.local ? _('yerel (yalnız bu eşya)') : ''].filter(Boolean).join(' · ') }), trust(m.trust)),
      ...m.lines.map(line), el('p', {}, ...K().rich(m.why)), m.shift ? el('p', { className: 'ga-shift', textContent: m.shift.text }) : null, m.needs.length ? el('p', { className: 'ga-meta', textContent: _('Gereken: {0}', m.needs.join(', ')) }) : null, m.affects.length ? el('p', { className: 'ga-meta', textContent: _('Etkilediği: {0}', m.affects.join(', ')) }) : null,
      el('div', { className: 'wb-row' }, has ? el('span', { className: 'wb-state s-ok', textContent: _('Şablonda') }) : button('+ ' + _('Şablona ekle'), () => add(m.id), 'wb-btn small', { disabled: Boolean(stop), title: stop ? why(stop) : '' }), !has && stop ? el('small', { textContent: why(stop) }) : null),
      el('details', {}, el('summary', { textContent: _('Kademeler ve diğer eşyalar') }), tiers, m.also.length ? el('p', { className: 'ga-meta', textContent: _('Şu eşyalarda da çıkar: {0}', m.also.join(', ')) }) : null));
  }
  function rareTab(ctx, key, host, go) {
    const { note, button, fold, line, game } = K();
    let call = 0;
    const load = async () => {
      const mine = ++call;
      if (!host.children.length) host.replaceChildren(note(_('Modlar değerlendiriliyor…')));
      let g = null;
      try { g = await guideAsk(ctx, key); } catch { /* aşağıda söylenir */ }
      if (mine === call && host.isConnected) { if (g) paint(g); else host.replaceChildren(failed(load)); }
    };
    const save = work => { writePlan(ctx, key, work); load(); };
    const paint = g => {
      const plan = gearOf(ctx).plan?.[key], rows = G.rowsOf(g, plan), issues = G.problems(g, rows), top = host.scrollTop;
      const set = next => { writePlan(ctx, key, p => { p.rows = next; }); paint(g); };
      const row = r => {
        const m = G.modOf(g, r.id), tier = G.tierOf(g, r) || m.tiers.at(-1), now = G.clsOf(g, r);
        const step = el('select', { ariaLabel: _('Kademe') }, ...G.STEPS.map(s => el('option', { value: s, textContent: STEP()[s], selected: s === r.step }))), rank = el('select', { ariaLabel: _('Öncelik') }, ...G.CLASSES.slice(0, 4).map(c => el('option', { value: c, textContent: CLS()[c], selected: c === now })));
        step.onchange = () => set(rows.map(x => (x === r ? { ...x, step: step.value } : x)));
        rank.onchange = () => set(rows.map(x => (x === r ? { ...x, cls: rank.value } : x)));
        return el('div', { className: 'ga-row' }, el('p', { lang: 'en', textContent: tier.text.map(l => l[0]).join(' / ') }), button('✕', () => set(rows.filter(x => x !== r)), 'wb-x', { ariaLabel: _('Şablondan çıkar') }),
          el('div', {}, cls(now), rank, m.tiers.length > 1 ? step : null, el('small', { textContent: _('Eşya sv {0}+', tier.lvl) })), el('small', { textContent: m.why }));
      };
      const half = (affix, name) => { const list = rows.filter(r => G.modOf(g, r.id)?.affix === affix); return el('div', {}, el('h4', {}, el('span', { textContent: name }), el('small', { textContent: `${list.length} / ${g.cap}` })), ...list.map(row), list.length ? null : note(_('Boş'))); };
      const groups = G.CLASSES.map(c => [c, g.mods.filter(m => m.cls === c)]).filter(([, l]) => l.length);
      host.replaceChildren(el('div', { className: 'ga-grid' },
        el('div', {}, g.job ? el('p', { textContent: g.job }) : null, note(g.main ? _('{0} için, bu yuva boşmuş gibi hesaplandı. Son hasar: {1}.', g.main, g.types.join(', ') || _('bilinmiyor')) : _('Ana skill seçmedin: hasar modları değerlendirilemiyor, yalnız savunma ve şartlar okunuyor.')),
          el('div', { className: 'ga-form' }, g.kinds.length ? select(_('Eşya türü'), g.kinds.filter(k => k.ok || k.on).map(k => [k.key, k.name]), g.key, v => save(p => { p.kind = v; delete p.base; delete p.rows; })) : null,
            number(_('Eşya seviyesi'), plan?.ilvl, 100, v => save(p => { if (v) p.ilvl = v; else delete p.ilvl; }), _('sınır yok')),
            g.bases.length ? select(_('Taban'), [['', _('Seçilmedi')], ...(plan?.base && !g.bases.some(b => b.name === plan.base) ? [[plan.base, plan.base]] : []), ...g.bases.map(b => [b.name, b.name + (b.kind ? ` (${ARMOUR(b.kind)})` : '')])], plan?.base || '', v => save(p => { if (v) p.base = v; else delete p.base; })) : null),
          el('section', { className: 'ga-plan' }, el('h3', { textContent: _('Hedef eşya şablonu') }), note(_('Bir alışveriş listesidir: takılı eşyan değişmez, build hesabına girmez.')),
            issues.length ? el('div', { className: 'ga-bad hard' }, el('b', { textContent: _('Bu birleşim gerçek bir eşyada olamaz:') }), ...issues.map(p => el('span', { textContent: PROBLEM(p) }))) : null,
            half('p', _('Ön ekler')), half('s', _('Son ekler')),
            el('div', { className: 'wb-row' }, button(_('Trade\'de ara'), () => go('trade'), 'wb-btn gold', { disabled: !rows.length }), plan?.rows ? button(_('Önerilene dön'), () => { writePlan(ctx, key, p => { delete p.rows; }); paint(g); }) : null),
            note(_('"En az / Hedef / Yüksek kalite" bu modun gerçek kademelerinin sırasıdır; güç hesabı değildir.'))),
          g.loses.length ? el('section', { className: 'ga-bad' }, el('b', { textContent: _('Şu anki eşyanı çıkarırsan kaybedeceklerin') }), ...g.loses.map(x => el('div', {}, line(x.line), x.why ? el('small', { textContent: x.why }) : null))) : null,
          g.bases.length ? fold(_('Sana uyan tabanlar ({0})', g.bases.length), false, el('div', { className: 'ga-bases' }, ...g.bases.map(b => el('button', { type: 'button', className: 'ga-base' + (b.name === g.base ? ' on' : ''), onclick: () => save(p => { p.base = b.name; }) }, game(b.name), el('small', { textContent: [b.kind && ARMOUR(b.kind), ctx.needText(b.req)].filter(Boolean).join(' · ') }), ...b.lines.map(l => el('span', { lang: 'en', textContent: l[0] })))))) : null,
          g.only.length ? fold(_('Rastgele çıkmayan kaynaklar ({0})', g.only.length), false, note(_('Bunlar ön ek ya da son ek değildir: rünle takılır ya da Vaal Orb ile gelir. Şablona girmez.')), ...g.only.map(o => el('div', { className: 'wb-idea' }, K().icon(o.img), el('div', {}, game(o.name), ...o.lines.map(line), el('p', { textContent: o.why }))))) : null),
        el('div', {}, ...groups.map(([c, list]) => fold([cls(c), ' ', el('small', { textContent: `(${list.length}) ${CLS_SAY()[c]}` })], ['must', 'high', 'useful'].includes(c), ...list.map(m => modRow(g, m, rows, id => set([...rows, { id, step: 'target' }]))))),
          note(_('Mod listesi, eşya seviyeleri ve değer aralıkları Path of Building\'in oyun verisinden gelir ({0}).', g.source)))));
      host.scrollTop = top;
    };
    load();
  }

  /* ---------- Unique önerileri ---------- */
  function uniquesTab(ctx, key, host) {
    const { note, button, line, icon, game } = K();
    const list = (title, rows, c) => (rows.length ? el('div', {}, el('h4', { textContent: title }), el('ul', { className: 'ga-list' }, ...rows.map(r => el('li', { className: 'c-' + c }, line(r.line), r.why ? el('small', { textContent: r.why }) : null)))) : null);
    const JOB = { engine: _('Ana mekanizmaya özel bir satırı var'), gap: _('Bir eksiğini kapatıyor'), damage: _('Hasarına işliyor'), guard: _('Savunmana işliyor') };
    const load = async () => {
      host.replaceChildren(note(_('Unique eşyalar değerlendiriliyor…')));
      let got = null;
      try { got = await ask(ctx, { op: 'uniques', slot: key }); } catch { /* aşağıda söylenir */ }
      if (!host.isConnected) return;
      if (!got) return host.replaceChildren(failed(load));
      const ban = name => { write(ctx, g => { g.ban = [...(g.ban || []), name]; }); load(); };
      const lacks = u => (u.wear ? null : el('div', { className: 'ga-lack', role: 'note' }, el('b', { textContent: _('Şimdi takamazsın') }), el('ul', {}, ...u.wearSay.map(x => el('li', { textContent: x })))));
      const card = (u, later) => el('article', { className: 'ga-unique' + (later ? ' later' : '') }, el('div', { className: 'wb-itemhead' }, icon(u.img, 'wb-art'), el('div', {}, game(u.name), el('small', { textContent: [u.base, ctx.needText({ ...u.req, level: u.level })].filter(Boolean).join(' · ') }), el('small', { textContent: JOB[u.job] }), el('span', { className: 'wb-state s-' + { yes: 'ok', no: 'conditional', unknown: 'unknown' }[u.fit], textContent: { yes: _('Takılabilir'), no: _('Gelecekte kullanılabilir'), unknown: _('Takılabilir mi belli değil') }[u.fit] }))), lacks(u), trust(u.trust),
        u.gate && !['ok', 'cond'].includes(u.gate.status) ? K().gate(u.gate) : null,
        u.wear && u.wearSay.length ? el('div', { className: 'ga-bad' }, ...u.wearSay.map(x => el('span', { textContent: x }))) : null,
        u.shifts?.length ? el('div', {}, el('h4', { textContent: _('Keystone\'ların bunu nasıl değiştirdi?') }), el('ul', { className: 'ga-list' }, ...u.shifts.map(x => el('li', { className: 'c-' + (x.up ? 'high' : 'none') }, line(x.line), el('small', { textContent: x.text }))))) : null,
        list(_('Çelişkisi'), u.clash, 'clash'), list(_('Artıları'), u.pros, 'high'), list(_('Eksileri'), u.cons, 'none'), list(_('Koşullu ya da kontrol etmen gereken'), u.conds, 'maybe'),
        el('div', {}, el('h4', { textContent: _('Neden Rare yerine?') }), el('p', { textContent: u.why }), ...u.own.slice(0, 2).map(line)), el('div', {}, el('h4', { textContent: _('Ne zaman Rare\'e geçmeli?') }), el('p', { textContent: u.rare })),
        el('div', { className: 'wb-row' }, u.on ? el('span', { className: 'wb-state s-ok', textContent: _('Şu an takılı') }) : button(_('İncele ve karşılaştır'), () => ctx.inspect({ name: u.name }), 'wb-btn gold small'), el('a', { className: 'wb-btn small', href: Items.uniqueUrl(u.name, u.base, league()), target: '_blank', rel: 'noopener', textContent: (later ? _('İleride kullanmak için Trade\'de ara') : _('Trade\'de ara')) + ' ↗' }), u.on ? null : button(_('Önerme'), () => ban(u.name), 'wb-btn small', { title: _('Bu eşyayı bir daha önerme') })));
      const head = (k, title, n, sub) => el('div', { className: 'ga-group g-' + k }, el('h3', { textContent: `${title} (${n})` }), note(sub));
      const more = (rows, n) => (n > rows.length ? note(_('{0} adaydan ilk {1} tanesi gösteriliyor.', n, rows.length)) : null);
      const jump = [['now', _('Kullanılabilir'), true], ['unsure', _('Belli değil'), got.unsure.length], ['later', _('Gelecekte kullanılabilir'), got.later.length], ['blocked', _('Uyumsuz'), got.blocked.length]].filter(([, , n]) => n)
        .map(([k, title]) => button(`${title} (${got.totals[k]})`, () => host.querySelector('.ga-group.g-' + k)?.scrollIntoView({ block: 'start' }), 'wb-btn small'));
      host.replaceChildren(...[!got.main ? note(_('Ana skill seçmedin: yalnız savunmana ve eksiklerine değen unique\'ler bulunabilir.')) : note(_('Yalnız build\'inin mekanizmasına ya da bir eksiğine gerçekten değen unique\'ler. Unique olmak daha iyi olmak demek değildir; sıra bir güç sırası değildir.')),
        got.banned.length ? el('div', { className: 'wb-row' }, el('small', { textContent: _('Önerme dediklerin: {0}', got.banned.join(', ')) }), button(_('Hepsini geri al'), () => { write(ctx, g => { g.ban = (g.ban || []).filter(x => !got.banned.includes(x)); }); load(); }, 'wb-btn small')) : null,
        jump.length > 1 ? el('div', { className: 'wb-row' }, ...jump) : null,
        head('now', _('Kullanılabilir'), got.totals.now, _('Karakterin şimdi takabilir ve ana skill\'inle uyumlu.')),
        got.rows.length ? el('div', { className: 'ga-uniques' }, ...got.rows.map(u => card(u))) : note(_('Bu yuvada şimdi takabileceğin ve build\'ine kanıtlanabilir bir katkısı olan unique bulamadık. Rare rehberine bak.')), more(got.rows, got.totals.now),
        ...(got.unsure.length ? [head('unsure', _('Belli değil'), got.totals.unsure, _('Uyuyor olabilir ama kesin söyleyemiyoruz; nedeni kartta yazıyor. Eksik karakter sayılarını sol panele yazarsan yerini bulur.')), el('div', { className: 'ga-uniques' }, ...got.unsure.map(u => card(u))), more(got.unsure, got.totals.unsure)] : []),
        ...(got.later.length ? [head('later', _('Gelecekte kullanılabilir'), got.totals.later, _('Build\'ine uyuyor ama seviyen, niteliğin ya da şu anki kuşanımın yetmiyor. Şimdi alırsan takamazsın.')), el('div', { className: 'ga-uniques' }, ...got.later.map(u => card(u, true))), more(got.later, got.totals.later)] : []),
        ...(got.blocked.length ? [head('blocked', _('Uyumsuz'), got.totals.blocked, _('Ana skill\'ini ya da build\'inin kullandığı bir mekaniği devre dışı bırakır; önerilmez.')), el('div', { className: 'ga-uniques' }, ...got.blocked.map(b => el('article', { className: 'ga-unique bad' }, el('div', { className: 'wb-itemhead' }, icon(b.img, 'wb-art'), el('div', {}, game(b.item), el('small', { textContent: b.base }))), K().gate(b), b.instead ? el('p', {}, el('b', { textContent: _('Başka mekanikle: ') }), b.instead) : null))), more(got.blocked, got.totals.blocked)] : [])].filter(Boolean));
    };
    load();
  }

  /* ---------- karşılaştır ---------- */
  const DRAFT = new Map();
  function versusTab(ctx, key, host) {
    const { note, button, line, icon, types } = K();
    const area = el('textarea', { rows: 8, spellcheck: false, placeholder: 'Item Class: Rings\nRarity: Rare\n…', ariaLabel: _('Eşya metni'), value: DRAFT.get(key) || '' }), said = el('p', { className: 'wb-note', role: 'status' }), out = el('div', { className: 'ga-out' });
    const rows = (title, list, c, sub = true) => (list.length ? el('div', {}, el('h4', { textContent: `${title} (${list.length})` }), el('ul', { className: 'ga-list' }, ...list.map(r => el('li', { className: 'c-' + c }, line(r.line), sub && r.why ? el('small', { textContent: r.why }) : null)))) : null);
    async function run() {
      DRAFT.set(key, area.value);
      const got = ctx.read(area.value);
      if (got.error) { said.textContent = got.error; out.replaceChildren(); return; }
      said.textContent = [got.raw.itemClass, got.raw.rarity, got.raw.ilvl && _('eşya seviyesi {0}', got.raw.ilvl), got.raw.quality && _('kalite %{0}', got.raw.quality), got.raw.sockets && _('{0} soket', got.raw.sockets), got.raw.corrupted && _('Corrupted'), _('{0} mod okundu', got.item.lines?.length || 0)].filter(Boolean).join(' · ');
      if (!got.item.lines?.length && ['RARE', 'UNIQUE', 'MAGIC'].includes(String(got.raw.rarity).toUpperCase()) && !got.raw.unidentified) return out.replaceChildren(el('p', { className: 'ga-bad', textContent: _('Bu metinden hiç mod okunamadı; karşılaştırma yanlış olurdu. Eşyanın metnini oyundan eksiksiz kopyala.') }));
      out.replaceChildren(note(_('Karşılaştırılıyor…')));
      let v = null;
      try { v = await ask(ctx, { op: 'versus', slot: key, item: got.item }); } catch { /* aşağıda söylenir */ }
      if (!host.isConnected) return;
      if (!v) return out.replaceChildren(failed(run));
      const sum = x => `${x > 0 ? '+' : ''}${x}`;
      out.replaceChildren(...[got.raw.unidentified ? el('p', { className: 'ga-bad', textContent: _('Bu eşya tanımlanmamış: modları metinde yok.') }) : null,
        el('div', { className: 'ga-verdict v-' + v.verdict, role: 'status' }, el('b', { textContent: v.say }), ...v.reasons.map(r => el('p', { textContent: r })), el('small', { textContent: v.was ? _('{0} ile karşılaştırıldı.', v.was) : _('Bu yuva boştu.') })),
        v.gate && ['blocked', 'partial', 'unknown'].includes(v.gate.status) ? K().gate(v.gate) : null, v.invalid ? el('p', { className: 'ga-bad hard', textContent: _('Hasar karşılaştırması geçersiz: ana skill\'in bu eşyayla çalışmıyor. Aşağıda yalnız hasar dışındaki farklar var.') }) : null,
        v.stops.length ? el('div', { className: 'ga-bad', role: 'alert' }, el('b', { textContent: _('Takarsan build\'inde bozulacaklar') }), ...v.stops.map(x => el('span', { textContent: x }))) : null,
        v.wear.ok === null ? el('div', { className: 'ga-bad' }, ...v.wear.say.map(x => el('span', { textContent: x }))) : null,
        el('div', { className: 'ga-cols' }, rows(_('Kazandıkların'), v.gained, 'high'), rows(_('Kaybettiklerin'), v.lost, 'clash'), rows(_('Kalkan bedeller'), v.relief, 'high'), rows(_('Gelen bedeller'), v.worse, 'clash'), rows(_('Giden özel mekanizmalar'), v.drops, 'clash'), rows(_('Oluşan çelişki'), v.clash, 'clash'), rows(_('Kalkan çelişki'), v.solved, 'high'),
          v.moved.length ? el('div', {}, el('h4', { textContent: _('İkisinde de olanlar') }), el('ul', { className: 'ga-list' }, ...v.moved.map(m => el('li', { className: m.dir === 'up' ? 'c-high' : 'c-none' }, el('span', { className: m.dir === 'up' ? 'ga-up' : 'ga-down', textContent: m.dir === 'up' ? _('Artıyor') : _('Azalıyor') }), el('span', { lang: 'en', textContent: `${m.old[0]} → ${m.line[0]}` }))))) : null),
        v.types.before.join() !== v.types.after.join() ? el('div', { className: 'wb-row' }, el('b', { textContent: _('Son hasar türü:') }), types(v.types.before), '→', types(v.types.after)) : null,
        v.gone.length ? el('p', { textContent: _('Artık oluşmayan etkiler: {0}', v.gone.join(', ')) }) : null, v.grants.length ? el('p', { textContent: _('Eşyayla giden skill: {0}', v.grants.join(', ')) }) : null,
        v.weapon ? el('p', { textContent: _('Silahın kendi yazan hasarı (vuruş × saniyedeki saldırı): {0} → {1}. Build\'in hasarı değildir.', v.weapon.from, v.weapon.to) }) : null,
        v.reqs.length ? el('div', {}, el('h4', { textContent: _('Gereksinimler') }), el('ul', { className: 'ga-list' }, ...v.reqs.map(q => el('li', { className: q.ok === false ? 'c-clash' : 'c-none' }, el('b', { textContent: q.name + ': ' }), `${q.from || '–'} → ${q.to || '–'}`, el('small', { textContent: q.have === null ? _('Sende kaç olduğu bilinmiyor.') : q.ok ? _('Sende {0}: karşılıyorsun.', q.have) : _('Sende {0}: yetmiyor.', q.have) }))))) : null,
        v.numbers.length ? el('div', {}, el('h4', { textContent: _('Sayılar') }), el('table', { className: 'ga-nums' }, el('thead', {}, el('tr', {}, ...['', _('Şu anki eşya'), _('Yeni eşya'), _('Fark'), _('Toplam')].map(t => el('th', { textContent: t })))), el('tbody', {}, ...v.numbers.map(n => el('tr', {}, el('td', { lang: 'en', textContent: n.name }), el('td', { textContent: n.from }), el('td', { textContent: n.to }), el('td', { className: n.to > n.from ? 'ga-up' : 'ga-down', textContent: sum(n.to - n.from) }), el('td', { textContent: n.total === undefined ? '' : `${n.total} / ${n.target}${n.sure ? '' : ' *'}` }))))),
          v.numbers.some(n => n.total !== undefined && !n.sure) ? note('* ' + _('Yalnız eşya ve pasif satırların toplamı; bölüm cezası dahil değil. Kesin sonuç için dirençlerini sol panele yaz.')) : null, v.ranged ? note(_('Değer aralığı olan eşyada aralığın ortası kullanıldı.')) : null) : null,
        v.open.length ? el('p', { className: 'ga-bad', textContent: _('Yeni açılan direnç eksiği: {0}', v.open.join(', ')) }) : null,
        v.unread.length ? el('div', { className: 'ga-bad' }, el('b', { textContent: _('Tanınmayan satırlar ({0})', v.unread.length) }), ...v.unread.map(x => el('span', { lang: 'en', textContent: x[0] })), el('small', { textContent: _('Verimizde eşi yok; karşılaştırmaya katılmadı.') })) : null,
        K().fold(_('Yeni eşyanın bütün satırları'), false, ...v.lines.map(r => el('article', { className: 'ga-mod c-' + r.cls }, el('header', {}, cls(r.cls), trust(r.trust)), line(r.line), el('p', { textContent: r.why })))),
        v.locked ? note(_('Bu yuva kilitli. Değiştirmek istersen önce kilidi aç.')) : el('div', { className: 'wb-row' }, button(v.was ? _('Bununla değiştir') : _('Tak'), () => ctx.wear(got.item), v.invalid ? 'wb-btn' : 'wb-btn gold'), note(_('Bu düğmeye basmadıkça build\'in değişmez.')))].filter(Boolean));
    }
    host.replaceChildren(el('div', { className: 'ga-grid' }, el('div', {}, el('h3', { textContent: _('Oyundaki eşyanı yapıştır') }), note(_('Oyunda eşyanın üstüne gel, Ctrl+C yap ve buraya yapıştır. Oyunun Türkçe istemcisi olmadığı için metin İngilizcedir. Metin yalnız bu tarayıcıda durur; karşılaştırma için sunucuya gider ama saklanmaz.')), area,
      el('div', { className: 'wb-row' }, button(_('Oku ve karşılaştır'), run, 'wb-btn gold'), button(_('Temizle'), () => { area.value = ''; DRAFT.delete(key); said.textContent = ''; out.replaceChildren(); })), said, ctx.worn(key) ? el('div', { className: 'wb-itemhead' }, icon(ctx.image(ctx.worn(key)), 'wb-art'), el('div', {}, el('small', { textContent: _('Şu an takılı') }), el('b', { lang: 'en', textContent: ctx.worn(key).name || ctx.worn(key).base }))) : null), out));
    if (area.value) run();
  }

  /* ---------- Trade ---------- */
  const REQ_OFF = new Set();        // kapatılan takma şartı süzgeçleri; sayfa açık kaldıkça bütün yuvalarda geçerli
  function tradeTab(ctx, key, host, go) {
    const { note, button } = K();
    const load = async () => {
      host.replaceChildren(note(_('Süzgeçler hazırlanıyor…')));
      let g = null;
      try { g = await guideAsk(ctx, key); } catch { /* aşağıda söylenir */ }
      if (!host.isConnected) return;
      if (!g) return host.replaceChildren(failed(load));
      const plan = gearOf(ctx).plan?.[key], picked = G.filters(g, G.rowsOf(g, plan)), price = gearOf(ctx).price || {};
      const opt = { base: plan?.base || '', rarity: 'nonunique', ilvl: plan?.ilvl || null, need: null, max: price.max ?? null, cur: price.cur || '' };
      const soft = () => picked.filter(f => f.on && f.stat && f.cls !== 'must').length;
      const link = el('a', { className: 'wb-btn gold ga-open', target: '_blank', rel: 'noopener' }), count = el('div', {}), done = el('span', { role: 'status', className: 'wb-note' });
      const refresh = () => {
        const n = soft(), need = Math.min(opt.need ?? Math.min(3, n), n), rec = G.search(g, picked, { base: opt.base, rarity: opt.rarity, ilvl: opt.ilvl, price: opt.max || opt.cur ? { max: opt.max ?? undefined, option: opt.cur } : undefined });
        link.href = Items.tradeUrl(rec, league(), need, G.caps(g, REQ_OFF));
        link.textContent = (picked.some(f => f.on) ? _('Resmi ticaret sitesinde ara') : _('Yalnız eşya türünü ara')) + ' ↗';
        const pick = el('select', { ariaLabel: _('En az kaç mod') }, ...Array.from({ length: n + 1 }, (_unused, i) => el('option', { value: i, textContent: i, selected: i === need })));
        pick.onchange = () => { opt.need = Number(pick.value); refresh(); };
        count.replaceChildren(...(n ? [el('label', {}, el('span', { textContent: _('Zorunlu olmayanlardan en az kaçı bulunsun') }), pick)] : []));
      };
      const row = f => {
        const on = el('input', { type: 'checkbox', checked: f.on, disabled: !f.stat, ariaLabel: f.line }), min = el('input', { type: 'number', step: 'any', value: f.min ?? '', placeholder: _('en az'), disabled: !f.stat || f.min === null, ariaLabel: _('En az değer: {0}', f.line) });
        const node = el('div', { className: 'ga-filter' + (f.on ? '' : ' off') }, on, el('div', {}, cls(f.cls), ' ', el('span', { lang: 'en', textContent: f.line }), f.stat ? null : el('small', { textContent: ' ' + _('Bu satırın doğrulanmış arama kodu yok; aramaya katılmaz, listede kalır.') })), min);
        on.onchange = () => { f.on = on.checked; node.classList.toggle('off', !f.on); refresh(); };
        min.onchange = () => { f.min = min.value === '' ? null : Number(min.value); refresh(); };
        return node;
      };
      const lig = el('input', { value: league(), maxLength: 60, ariaLabel: _('Lig') });
      lig.onchange = () => { try { localStorage.setItem(LEAGUE, lig.value.trim() || DEFAULT_LEAGUE); } catch { /* kayıt kapalı */ } refresh(); };
      /* Takma şartı: her sınır ayrı kapanır; yazılmamış sayı süzgeç olmaz (0 sayılmaz). */
      const limit = r => {
        const name = r.key === 'level' ? _('Seviye') : r.name, on = r.state === 'ok', box = el('input', { type: 'checkbox', checked: on && !REQ_OFF.has(r.key), disabled: !on });
        box.onchange = () => { REQ_OFF[box.checked ? 'delete' : 'add'](r.key); refresh(); };
        const why = r.state === 'free' ? _('Build\'indeki bir kural bu şartı kaldırıyor; süzgeç gerekmez.') : !on ? _('Sol panelde yazmadın; süzgeç eklenmez, 0 sayılmaz.') : r.times > 1 ? _('Sende {0}; build\'indeki bir kural silah şartını {1} katına çıkarıyor.', r.have, r.times) : r.about ? _('Yaklaşık: bu yuvadaki eşyanın verdiği nitelik kesin bilinmiyor.') : '';
        return el('label', { className: 'ga-check' + (on ? '' : ' off') }, box, el('span', {}, on ? _('{0}: en fazla {1}', name, r.max) : name + ':', why ? el('small', { textContent: ' ' + why }) : null));
      };
      const wearable = g.wearable?.length ? el('fieldset', { className: 'ga-req' }, el('legend', { textContent: _('Yalnız takabileceğim eşyalar') }), ...g.wearable.map(limit),
        el('small', { textContent: g.wearable.length > 1 ? _('Sınırlar sol paneldeki karakterinden gelir; onu değiştirince burası da değişir. Bu yuvadaki eşyanın verdiği nitelik düşülür. Yeni eşyanın kendi niteliği şartını karşılamaya sayılmaz.') : _('Bu eşya türünün nitelik şartı olmaz; yalnız seviyen süzülür.') })) : null;
      const keep = () => write(ctx, x => { if (opt.max) x.price = { max: opt.max, cur: opt.cur }; else delete x.price; });
      const copy = button(_('Süzgeçleri kopyala'), () => paste(G.asText(g, picked, [[opt.base || g.type || g.kinds.find(k => k.on)?.name || g.name, opt.ilvl && `ilvl ${opt.ilvl}+`].filter(Boolean).join(', ')]), done));
      const issues = G.problems(g, G.rowsOf(g, plan));
      host.replaceChildren(el('div', { className: 'ga-grid' }, el('div', {}, el('h3', { textContent: _('Arama süzgeçleri') }), note(_('Rare rehberindeki şablondan gelir. Aramadan önce istediğini kapat ya da değerini değiştir.')),
        issues.length ? el('div', { className: 'ga-bad hard' }, el('b', { textContent: _('Şablonda sorun var; hepsini birden taşıyan bir eşya bulunmaz.') }), ...issues.map(p => el('span', { textContent: PROBLEM(p) }))) : null,
        g.avoid?.length ? note(_('Aramadan çıkarılanlar (ana skill\'ini kapatır): {0}', g.avoid.map(x => x.line).join(', '))) : null,
        ...picked.map(row), picked.length ? null : note(_('Şablon boş. Rare rehberinden mod ekle ya da yalnız eşya türünü ara.')), button(_('Şablonu düzenle'), () => go('rare'))),
      el('div', {}, el('h3', { textContent: _('Eşya ve fiyat') }), el('div', { className: 'ga-form' }, el('label', {}, el('span', { textContent: _('Lig') }), lig),
        select(_('Taban'), [['', _('Fark etmez')], ...[...new Set([plan?.base, ...g.bases.map(b => b.name)])].filter(Boolean).map(b => [b, b])], opt.base, v => { opt.base = v; refresh(); }),
        select(_('Nadirlik'), [['nonunique', _('Unique olmayan')], ['rare', 'Rare'], ['magic', 'Magic'], ['normal', 'Normal'], ['', _('Hepsi')]], opt.rarity, v => { opt.rarity = v; refresh(); }), number(_('Eşya seviyesi (en az)'), opt.ilvl, 100, v => { opt.ilvl = v; refresh(); }),
        number(_('En yüksek fiyat'), opt.max, 999999, v => { opt.max = v; keep(); refresh(); }), select(_('Para birimi'), Items.CURRENCIES.map(([v, t]) => [v, t]), opt.cur, v => { opt.cur = v; keep(); refresh(); })),
        wearable, el('div', { className: 'ga-form' }, count), el('div', { className: 'wb-row' }, link, copy, done),
        note(_('Bağlantı, resmi Path of Exile ticaret sitesini senin tarayıcında açar. Biz siteye istek atmayız, eşya almayız, kimseye mesaj göndermeyiz; fiyat bilgisi göstermeyiz.')))));
      refresh();
    };
    load();
  }

  /* ---------- pencere: sekmeler ve kilit ---------- */
  /* ctx: { build(), change, payload(), post, wear(item), inspect(item), read(text), worn(slot), image(item), needText(req) }. pick = Atölye'nin kendi eşya listesi (düğüm). */
  function tabs(ctx, slot, pick, start) {
    const { button } = K(), bar = el('div', { className: 'wb-tabs ga-tabs', role: 'tablist' }), host = el('div', { className: 'ga-host', role: 'tabpanel' }), lock = el('div', { className: 'ga-lock' });
    K().more(bar);
    const names = TABS().filter(([k]) => pick || !['pick', 'uniques', 'versus'].includes(k));
    const go = key => {
      bar.replaceChildren(...names.map(([k, t]) => button(t, () => go(k), k === key ? 'on' : '', { role: 'tab', ariaSelected: String(k === key) })));
      host.replaceChildren(); host.scrollTop = 0;
      if (key === 'pick') host.append(pick); else ({ rare: rareTab, uniques: uniquesTab, versus: versusTab, trade: tradeTab })[key](ctx, slot, host, go);
    };
    const paintLock = () => {
      const item = ctx.worn(slot), on = (gearOf(ctx).locks || []).includes(slot);
      if (!item) return lock.replaceChildren();
      const box = el('input', { type: 'checkbox', checked: on });
      box.onchange = () => { write(ctx, g => { g.locks = box.checked ? [...(g.locks || []), slot] : (g.locks || []).filter(s => s !== slot); }); paintLock(); };
      lock.replaceChildren(el('label', {}, box, _('{0} kilitli kalsın', item.name || item.base)), on ? el('small', { textContent: _('Diğer yuvalar bu eşyaya göre değerlendirilir; geliştirme sırasında önerilmez.') }) : '');
    };
    paintLock();
    const want = gearOf(ctx).items;
    go(start || (pick && !ctx.worn(slot) && want === 'rare' ? 'rare' : pick && !ctx.worn(slot) && want === 'unique' ? 'uniques' : pick ? 'pick' : 'rare'));
    return { nodes: [lock, bar, host], go };
  }

  /* ---------- Ekipman sekmesinin özeti ---------- */
  let shown = null, turn = 0;
  function panel(ctx) {
    const { note, button, fold, line, types } = K(), node = el('section', { className: 'wb-box ga-sum' }), g = gearOf(ctx), mine = ++turn;
    const LEVEL = { block: ['missing', _('Önce bu')], need: ['missing', _('Şart eksik')], gap: ['conditional', _('Boşluk var')], weak: ['conditional', _('Geliştirilebilir')], core: ['ok', _('Build\'in temeli')], ok: ['ok', _('İyi')] };
    const DONE = new Set(['ok', 'core']), again = work => write(ctx, work);
    const note_ = el('input', { value: g.note || '', maxLength: 200, placeholder: _('Hedefini yaz') });
    note_.onchange = () => again(x => { x.note = note_.value; });
    const form = el('div', { className: 'ga-form' }, select(_('Hedefin'), Object.entries(GOAL()), g.goal || 'balanced', v => again(x => { x.goal = v; })), select(_('Savunma tarzı'), Object.entries(DEFENCE()), g.defence || '', v => again(x => { if (v) x.defence = v; else delete x.defence; })), select(_('Eşya tercihi'), Object.entries(WANT()), g.items || 'any', v => again(x => { x.items = v; })), g.goal === 'own' ? el('label', {}, el('span', { textContent: _('Hedefin (not)') }), note_) : null);
    const body = el('div', { className: 'wb-solved' });
    const paint = r => {
      const target = el => (g.res?.[el] ?? 75);
      const res = el('div', { className: 'ga-res' }, ...Object.entries(r.res).map(([key, x]) => {
        const input = el('input', { type: 'number', min: 0, max: 90, value: target(key), ariaLabel: _('{0} Resistance hedefi', x.name) });
        input.onchange = () => again(y => { (y.res ||= {})[key] = Math.min(90, Math.max(0, Math.round(Number(input.value)) || 0)); });
        return el('div', {}, el('b', { lang: 'en', textContent: x.name + ' Resistance' }), el('span', { className: x.short ? 'low' : 'fine', textContent: x.immune ? _('{0} (gerekmiyor: bağışıksın)', x.have) : x.short ? _('{0} (eksik {1})', x.have, x.short) : _('{0} (hedefte)', x.have) }), el('small', { textContent: x.from === 'char' ? _('yazdığın değer') : _('eşya ve pasif toplamı') }), el('label', { className: 'ga-check' }, _('Hedef'), input));
      }));
      const order = r.slots.filter(s => !DONE.has(s.level) && !s.locked), rest = r.slots.filter(s => DONE.has(s.level) || s.locked);
      const row = s => el('li', {}, el('div', {}, el('b', { textContent: s.name + ' ' }), s.item ? el('span', { lang: 'en', textContent: s.item + ' ' }) : null, el('span', { className: 'wb-state s-' + LEVEL[s.level][0], textContent: LEVEL[s.level][1] }), ...s.why.map(w => el('p', {}, ...K().rich(w)))),
        el('div', { className: 'wb-row' }, button(_('Rare rehberi'), () => ctx.open(s.slot, 'rare'), 'wb-btn small'), button('Unique', () => ctx.open(s.slot, 'uniques'), 'wb-btn small'), s.item ? button(_('Karşılaştır'), () => ctx.open(s.slot, 'versus'), 'wb-btn small') : null));
      const m = r.main;
      body.replaceChildren(...[el('p', {}, m ? _('Ana skill: {0}. Özellikleri: {1}.', m.name, m.nature.join(', ')) : _('Ana skill seçilmedi: hasar tarafı değerlendirilemiyor.')), m?.types.length ? types(m.types) : null, ...r.pools.map(p => el('div', {}, el('b', { textContent: _('{0} hasara dönüşüyor', p.pool) }), line(p.line))),
        ...r.needs.map(n => el('p', {}, el('b', { textContent: n.name + ': ' }), n.short === null ? _('{0} gerekiyor, sende kaç olduğu bilinmiyor.', n.need) : n.short ? _('{0} gerekiyor, sende {1}: {2} eksik.', n.need, n.have, n.short) : _('{0} gerekiyor, sende {1}.', n.need, n.have))),
        el('h4', { textContent: _('Hangi eşyadan başlamalı?') }), order.length ? el('ol', { className: 'ga-order' }, ...order.map(row)) : note(_('Metinden görünen belirgin bir eksik yok.')), note(_('Sıra: önce build\'i durduran sorunlar ve karşılanmayan şartlar, sonra boş yuvalar, en son satırları boşa giden eşyalar. Build\'in temeli olan ve kilitlediğin eşyalar sıraya girmez. Fiyat ya da güç hesabı değildir.')),
        rest.length ? fold(_('Şimdilik dokunma ({0})', rest.length), false, el('ol', { className: 'ga-order' }, ...rest.map(s => el('li', {}, el('div', {}, el('b', { textContent: s.name + ' ' }), s.item ? el('span', { lang: 'en', textContent: s.item + ' ' }) : '', s.level === 'core' ? el('span', { className: 'wb-state s-ok', textContent: LEVEL.core[1] }) : null, s.locked ? el('span', { className: 'wb-state', textContent: _('Kilitli') }) : null, ...(s.locked ? [] : s.why.map(w => el('p', { textContent: w })))))))) : null,
        el('h4', { textContent: _('Dirençlerin') }), res, r.spread.rows.length ? fold(_('Eksikleri yuvalara nasıl dağıtabilirsin?'), true, el('ul', { className: 'ga-list' }, ...r.spread.rows.map(s => el('li', {}, s.what === 'need' ? _('{0}: {1} puan {2}', s.name, s.points, s.label) : _('{0}: {1} puan {2} Resistance', s.name, s.points, s.label)))), Object.keys(r.spread.left).length ? note(_('Boş ya da geliştirilebilir yuvalar hepsini kapatmaya yetmiyor.')) : null, r.spread.sure ? null : note(_('Dirençlerini sol panele yazmadın: sayılar yalnız eşya ve pasif toplamıdır, bölüm cezası eklenmemiştir.')), note(_('Bir öneridir: o seviyede çıkabilen en iyi kademeye göre bölüştürüldü. Bir eşyayı takınca kalanlar yeniden hesaplanır.'))) : null,
        r.unknown.length ? note(_('Bilmediklerimiz: {0}. Sol panele yazarsan öneriler kesinleşir; boşu sıfır saymayız.', r.unknown.join(', '))) : null,
        fold(_('Flask, charm ve jewel rehberleri'), false, note(_('Bunların Atölye\'de yuvası yok; hangi modların build\'ine işlediğini görebilirsin.')), el('div', { className: 'wb-chips' }, ...r.loose.map(x => button(x.name, () => ctx.open(x.key, 'rare'), 'wb-chip'))))].filter(Boolean));
    };
    const load = async () => {
      if (shown) paint(shown); else body.replaceChildren(note(_('Eşyaların değerlendiriliyor…')));
      let got = null;
      try { got = await ask(ctx, { op: 'gear' }); } catch { /* aşağıda söylenir */ }
      if (mine !== turn) return;
      if (got) { shown = got; paint(got); } else { shown = null; body.replaceChildren(failed(load)); }
    };
    node.append(el('h3', { textContent: _('Eşya danışmanı') }), form, body);
    load();
    return node;
  }
  window.BenchGear = { tabs, panel, forget: () => { shown = null; } };
})();
