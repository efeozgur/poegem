/* Seviyene göre eşyalar: yüksek seviyeli bir build'in eşyalarına, kullanıcının şu anki seviyesinde en çok benzeyenler (POST /api/bench, op: levelgear; levelgear.py).
   Aynı kutu Atölye'nin Ekipman sekmesinde ve Build Çözümleyici'de durur. ctx: { payload(), post(istek), image(eşya) }. Build'i değiştirmez. */
(() => {
  const LEVEL = 'poegems.mylevel', LEAGUE = 'poegems.league', DEFAULT_LEAGUE = 'Conquerors of Wraeclast', K = () => window.Bench.kit, SEARCH = new Set(['must', 'high', 'useful', 'maybe']);
  const read = (key, other) => { try { return localStorage.getItem(key) || other; } catch { return other; } };
  const write = (key, value) => { try { localStorage.setItem(key, value); } catch { /* kayıt kapalı */ } };
  const mine = () => { const n = Number(read(LEVEL, '')); return Number.isInteger(n) && n >= 1 && n <= 100 ? n : null; };
  const answers = new Map();        // aynı soru sekme her çizildiğinde yeniden gitmesin
  const shown = new Set();          // açık bırakılan yuvalar

  /* Ticaret adresi. strict: her satır bir alt kademenin değeriyle ve yarısı zorunlu; değilse yalnız satırların varlığı ve en az biri. */
  function url(row, picked, level, strict) {
    const rec = { cat: row.cat, group: row.group, rarity: 'nonunique', avoid: row.avoid, suffixes: [], prefixes: picked.map(l => ({ trade: [l.tier.stat], min: strict && l.tier.min != null ? Math.floor(l.tier.min * 100) / 100 : null, tierMin: null })) };
    return Items.tradeUrl(rec, read(LEAGUE, DEFAULT_LEAGUE), strict ? Math.max(1, Math.ceil(picked.length / 2)) : 1, level);
  }

  function slotBox(ctx, row, level) {
    const { button, fold, game, icon, line, note } = K();
    const ok = row.lines.filter(l => l.state === 'ok'), on = new Set(ok.filter(l => l.tier.stat && SEARCH.has(l.cls))), count = ok.length;
    const strict = el('a', { className: 'wb-btn gold', target: '_blank', rel: 'noopener', textContent: _('Ticarette ara') + ' ↗' }), wide = el('a', { className: 'wb-btn', target: '_blank', rel: 'noopener', textContent: _('Daha geniş ara') + ' ↗', title: _('Değerlere bakmaz; satırlardan birinin bulunması yeter.') });
    const refresh = () => { const picked = ok.filter(l => on.has(l)); strict.href = url(row, picked, level, true); wide.href = url(row, picked, level, false); wide.hidden = !picked.length; };
    const item = l => {
      const box = el('input', { type: 'checkbox', checked: on.has(l), disabled: !l.tier.stat, ariaLabel: l.tier.line[0] });
      box.onchange = () => { on[box.checked ? 'add' : 'delete'](l); node.classList.toggle('off', !box.checked); refresh(); };
      const node = el('div', { className: 'lg-line' + (on.has(l) ? '' : ' off') }, box, el('div', {}, line(l.tier.line), el('small', {}, _('Asıl eşyada: {0}', (l.of || l.line)[0]), l.tier.min != null ? ' · ' + _('aramada en az {0}', l.tier.min) : ''), l.tier.stat ? null : el('small', { textContent: _('Bu satırın doğrulanmış arama kodu yok; aramaya katılmaz, listede kalır.') })));
      return node;
    };
    const late = row.lines.filter(l => l.state === 'late'), special = row.lines.filter(l => l.state === 'special' && ['must', 'high', 'useful'].includes(l.cls));
    const body = el('div', { className: 'lg-body' },
      row.now ? el('p', { className: 'wb-diff good', textContent: _('Bu eşyayı seviyende zaten takabilirsin.') }) : null,
      row.uniques.length ? el('div', {}, el('h4', { textContent: _('Takabileceğin benzer unique\'ler') }), el('div', { className: 'lg-uniques' }, ...row.uniques.map(u => el('article', { className: 'lg-unique' }, icon(ctx.image({ name: u.name }), 'wb-art'), el('div', {}, game(u.name), el('small', { textContent: [u.base, u.level ? _('Sv {0}', u.level) : _('seviye şartı verimizde yok')].join(' · ') }), ...u.shared.slice(0, 5).map(line)),
        el('a', { className: 'wb-btn small', target: '_blank', rel: 'noopener', href: Items.uniqueUrl(u.name, u.base, read(LEAGUE, DEFAULT_LEAGUE)), textContent: _('Ticarette bul') + ' ↗' }))))) : null,
      count ? el('div', {}, el('h4', { textContent: _('Bu seviyede arayacağın satırlar') }), ...ok.map(item)) : note(_('Asıl eşyanın hiçbir satırı bu seviyede Rare bir eşyada çıkmıyor; arama yalnız eşya türünü ve seviyeni süzer.')),
      el('div', { className: 'wb-row' }, strict, wide),
      row.bases.length ? el('p', { className: 'lg-bases' }, el('b', { textContent: _('Uygun tabanlar: ') }), ...row.bases.flatMap((b, i) => [i ? ', ' : '', el('span', { lang: 'en', textContent: b.name }), ' ' + (b.level ? `(${_('Sv {0}', b.level)})` : '')])) : null,
      late.length ? fold(_('Daha sonra çıkabilecek satırlar ({0})', late.length), false, ...late.map(l => el('div', {}, line(l.line), note(_('İlk kademesi {0}. seviye eşyada başlar.', l.from))))) : null,
      special.length ? fold(_('Rare eşyada bulamayacağın satırlar ({0})', special.length), false, ...special.map(l => el('div', {}, line(l.line), l.why ? note(l.why) : null))) : null);
    refresh();
    const head = el('summary', {}, icon(ctx.image(row.unique ? { name: row.item } : { name: row.item, base: row.base }), 'wb-art'), el('span', {}, el('small', { textContent: row.name }), el('b', { lang: 'en', textContent: row.item || row.base }), el('small', { textContent: row.need ? _('Sv {0} ister', row.need) : '' })),
      el('span', { className: 'wb-state s-' + (row.now ? 'ok' : count || row.uniques.length ? 'conditional' : 'missing'), textContent: row.now ? _('Takabilirsin') : count || row.uniques.length ? _('Benzeri var') : _('Benzeri yok') }));
    const node = el('details', { className: 'lg-slot', open: shown.has(row.slot) }, head, body);
    node.ontoggle = () => shown[node.open ? 'add' : 'delete'](row.slot);
    return node;
  }

  function box(ctx) {
    const { button, note } = K(), host = el('div', { className: 'lg-list' }), input = el('input', { type: 'number', min: 1, max: 100, inputMode: 'numeric', value: mine() ?? '', placeholder: '20', ariaLabel: _('Şu anki seviyen') });
    let turn = 0;
    const run = async () => {
      const level = Math.round(Number(input.value)), call = ++turn;
      if (!(level >= 1 && level <= 100)) return host.replaceChildren(note(_('1 ile 100 arasında bir seviye yaz.')));
      write(LEVEL, String(level));
      host.replaceChildren(note(_('Seviyene uygun eşyalar aranıyor…')));
      let got = null;
      const ask = { ...ctx.payload(), op: 'levelgear', level }, key = JSON.stringify(ask);
      try {
        if (!answers.has(key)) { if (answers.size > 10) answers.clear(); answers.set(key, await ctx.post(ask)); }
        got = answers.get(key);
      } catch { /* aşağıda söylenir */ }
      if (call !== turn) return;
      if (!got) return host.replaceChildren(el('div', { className: 'wb-row' }, note(_('Cevap alınamadı.')), button(_('Tekrar dene'), run)));
      if (!got.rows.length) return host.replaceChildren(note(_('Build\'de takılı eşya yok.')));
      host.replaceChildren(...got.rows.map(row => slotBox(ctx, row, level)), note(_('Satırlar, eşya seviyesi en fazla senin seviyen kadar olan en iyi kademeye göre seçildi; aramaya "gereken seviye en fazla {0}" süzgeci eklenir. Nitelik şartını (Strength, Dexterity, Intelligence) takmadan önce kontrol et. Fiyat bilgimiz yok.', level)));
    };
    const form = el('form', { className: 'wb-row lg-form' }, el('label', {}, el('span', { textContent: _('Şu anki seviyen') }), input), button(_('Eşyaları bul'), () => {}, 'wb-btn gold', { type: 'submit' }));
    form.onsubmit = e => { e.preventDefault(); run(); };
    if (mine()) run();
    return el('section', { className: 'wb-box lg' }, el('h3', { textContent: _('Seviyene göre eşyalar') }), note(_('Build\'in eşyaları yüksek seviyeli ama sen henüz oraya gelmedin mi? Seviyeni yaz: her yuva için asıl eşyaya en çok benzeyen, şimdi takabileceğin eşyaları ararız.')), form, host);
  }
  window.LevelGear = { box };
})();
