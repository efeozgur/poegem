/* Seviyene göre skill'ler: yüksek seviyeli bir build'in skill'lerinden şimdi hangisini kullanabilirsin, açılmayanın yerine ne koyarsın, ne zaman geçersin (POST /api/bench, op: levelskill; levelskill.py).
   Aynı kutu Atölye'nin ve Build Çözümleyici'nin Skill'ler sekmesinde durur. ctx: { payload(), post(istek) }. Build'i değiştirmez. Seviye, eşya kutusuyla (levelgear.js) ortaktır. */
(() => {
  const LEVEL = 'poegems.mylevel', HOLD = 'poegems.myhold', K = () => window.Bench.kit;
  // discovery.WEAPONS ile aynı adlar (tests/test_levelskill.py karşılaştırır).
  const ARMS = ['Wand', 'Sceptre', 'Staff', 'Quarterstaff', 'Bow', 'Crossbow', 'Spear', 'Dagger', 'Claw', 'Flail', 'One Hand Mace', 'Two Hand Mace', 'One Hand Sword', 'Two Hand Sword', 'One Hand Axe', 'Two Hand Axe', 'Talisman', 'Trap'];
  const OFFS = ['Shield', 'Buckler', 'Focus', 'Quiver'], STATS = [['str', 'Strength'], ['dex', 'Dexterity'], ['int', 'Intelligence'], ['spirit', 'Spirit']];
  const read = key => { try { return localStorage.getItem(key) || ''; } catch { return ''; } };
  const write = (key, value) => { try { localStorage.setItem(key, value); } catch { /* kayıt kapalı */ } };
  const mine = () => { const n = Number(read(LEVEL)); return Number.isInteger(n) && n >= 1 && n <= 100 ? n : null; };
  const held = () => { try { const x = JSON.parse(read(HOLD) || '{}'); return x && typeof x === 'object' && !Array.isArray(x) ? x : {}; } catch { return {}; } };
  const answers = new Map(), shown = new Set();
  const STATE = () => ({ now: ['ok', _('Kullanabilirsin')], unknown: ['conditional', _('Şartı kontrol et')], later: ['missing', _('Henüz açılmadı')], weapon: ['missing', _('Silahın uymuyor')], lack: ['missing', _('Şartın eksik')], given: ['conditional', _('Eşyayla gelir')] });
  const gemLink = x => el('a', { href: toLang('/gem/' + x.slug), target: '_blank', rel: 'noopener', lang: 'en', textContent: x.name });
  const badge = state => { const [cls, text] = STATE()[state]; return el('span', { className: 'wb-state s-' + cls, textContent: text }); };

  /* Şart listesi: ✓ tutuyor, ✗ tutmuyor, ? bilmiyoruz. */
  const checks = list => el('ul', { className: 'ls-checks' }, ...list.map(c => el('li', { className: c.ok === true ? 'yes' : c.ok === false ? 'no' : 'ask' }, el('b', { textContent: c.ok === true ? '✓' : c.ok === false ? '✗' : '?', ariaLabel: c.ok === true ? _('Tutuyor') : c.ok === false ? _('Tutmuyor') : _('Bilmiyoruz, kontrol et') }), el('span', { textContent: c.text + (c.ok === null && c.key !== 'before' ? ' ' + _('Sendekini bilmiyoruz, kontrol et.') : '') }))));

  function alternative(x, first) {
    const { icon } = K();
    return el('article', { className: 'ls-alt' }, icon(x.img, 'wb-gem'), el('div', {}, el('div', { className: 'ls-name' }, gemLink(x), first ? el('small', { className: 'ls-first', textContent: _('En çok benzeyen') }) : null, badge(x.state)),
      el('small', { textContent: [_('Sv {0}', x.at) + '+', x.gemLevel ? _('şimdi en fazla {0}. seviye gem', x.gemLevel) : ''].filter(Boolean).join(' · ') }),
      ...x.why.map(t => el('p', { className: 'ls-why', textContent: '+ ' + t })), ...x.lacks.map(t => el('p', { className: 'ls-lack', textContent: '− ' + t })), checks(x.checks.filter(c => c.ok !== true || c.key === 'weapon' || c.key === 'before')),
      x.supports.length ? el('p', { className: 'ls-sup' }, el('b', { textContent: _('Takabileceğin support\'lar: ') }), ...x.supports.flatMap((g, i) => [i ? ', ' : '', el('span', { lang: 'en', className: g.own ? 'own' : '', textContent: g.name, title: g.own ? _('Build\'in kendi support\'u') : '' })])) : null));
  }

  function row(x, got) {
    const { fold, icon, note } = K(), ready = x.state === 'now' || x.state === 'unknown';
    const open = x.supports.filter(g => g.ok), late = x.supports.filter(g => !g.ok);
    const body = el('div', { className: 'lg-body' }, x.idle ? note(x.idle) : null, checks(x.checks),
      x.arm ? el('p', { className: 'wb-diff good', textContent: _('Seviyen yetiyor: {0} takarsan bu skill\'i şimdi kullanabilirsin.', x.arm) }) : null,
      ready && open.length ? el('p', { className: 'ls-sup' }, el('b', { textContent: _('Şimdi takabileceğin support\'lar: ') }), ...open.flatMap((g, i) => [i ? ', ' : '', el('span', { lang: 'en', textContent: g.name })])) : null,
      late.length ? fold(_('Sonra açılacak support\'lar ({0})', late.length), false, ...late.map(g => el('p', {}, el('span', { lang: 'en', textContent: g.name }), ' · ' + _('{0}. seviye', g.at), g.lower ? ' · ' + _('o zamana kadar {0}', g.lower.name) : ''))) : null,
      x.alts.length ? el('div', { className: 'ls-alts' }, el('h4', { textContent: _('Şimdilik yerine kullanabileceklerin') }), ...x.alts.map((a, i) => alternative(a, !i))) : !ready && !x.host && x.state !== 'given' ? note(_('Bu seviyede ve bu silahla aynı işi gören bir skill bulamadık; o açılana kadar boş bırakabilirsin.')) : null,
      x.swap.length ? fold(_('Silahını {0} yaparsan ({1})', got.hold.build, x.swap.length), false, ...x.swap.map(a => alternative(a, false))) : null);
    const small = [x.main ? _('Ana skill') : '', x.host ? _('{0} içinde', x.host) : '', x.at ? (x.checks.some(c => c.key === 'level' && c.ok === false) ? _('{0}. seviyede açılır', x.at) : _('Sv {0}', x.at) + '+') : '', x.gemLevel ? _('şimdi en fazla {0}. seviye gem', x.gemLevel) : ''].filter(Boolean).join(' · ');
    const node = el('details', { className: 'lg-slot', open: shown.has(x.name) || x.main && !shown.has('-' + x.name) }, el('summary', {}, icon(x.img, 'wb-art'), el('span', {}, el('b', { lang: 'en', textContent: x.name }), el('small', { textContent: small }), !ready && x.alts.length ? el('small', { className: 'ls-now', textContent: _('Şimdilik: {0}', x.alts[0].name) }) : null), badge(x.state)), body);
    node.ontoggle = () => { shown[node.open ? 'add' : 'delete'](x.name); shown[node.open ? 'delete' : 'add']('-' + x.name); };
    return node;
  }

  const STEP = {
    play: d => _('{0} kullan.', d.name), stand: d => _('{0} kullan ({1} yerine).', d.name, d.to), add: d => _('{0} açılır: ekle.', d.name),
    switch: d => _('{0} açılır: {1} yerine buna geç.', d.name, d.from), support: d => _('{0} skill\'ine {1} tak.', d.to, d.name),
  };
  const steps = got => el('ol', { className: 'ls-steps' }, ...got.steps.map((s, i) => el('li', {}, el('b', { textContent: i || s.at !== got.level ? _('Sv {0}', s.at) : _('Şimdi') }), el('div', {}, ...s.do.map(d => el('p', { className: d.main ? 'main' : '' }, STEP[d.kind](d), ...(d.needs || []).map(t => el('small', { textContent: ' ' + t }))))))));

  function show(got) {
    const { note } = K(), group = (title, say, list) => list.length ? el('div', { className: 'ls-group' }, el('h4', { textContent: `${title} (${list.length})` }), say ? note(say) : null, el('div', { className: 'lg-list' }, ...list.map(x => row(x, got)))) : null;
    const ready = x => x.state === 'now' || x.state === 'unknown', arm = [got.hold.main, got.hold.off].filter(Boolean).join(' + ') || _('boş el');
    return [note(!got.hold.asked && !got.hold.main ? _('Silahını seçmedin ve build\'de de silah yok. Elindeki silahı yukarıdan seç; seçene kadar yalnız silah istemeyen skill\'ler önerilir.') : got.hold.asked ? _('Elindeki silaha göre bakıldı: {0}.', arm) : _('Silahını seçmedin; build\'in silah türü sayıldı: {0}. Elindeki farklıysa yukarıdan seç.', arm)),
      group(_('Şimdi kullanabilirsin'), '', got.rows.filter(x => ready(x) && !x.idle)), group(_('Henüz kullanamazsın'), _('Her birinin altında, bu seviyede ve bu silahla kullanabileceğin en benzer skill\'ler yazar.'), got.rows.filter(x => ['later', 'weapon', 'lack'].includes(x.state))),
      group(_('Şimdilik gerekmez'), '', got.rows.filter(x => ready(x) && x.idle)), group(_('Bir eşya ya da pasifle gelir'), '', got.rows.filter(x => x.state === 'given')),
      got.steps.length ? el('div', { className: 'ls-group' }, el('h4', { textContent: _('Geçiş sırası') }), steps(got)) : null,
      note(_('Sıra "en çok benzeyen"e göredir; hangisinin daha çok hasar verdiğini söylemez. Açılma seviyesi, o gem\'i yapacak Uncut Gem\'in düşmeye başladığı seviyedir. Kaç support takabileceğin gem\'indeki yuva sayısına bağlıdır.'))].filter(Boolean);
  }

  function box(ctx) {
    const { button, fold, note } = K(), saved = held(), host = el('div', { className: 'ls-out' });
    const input = el('input', { type: 'number', min: 1, max: 100, inputMode: 'numeric', value: mine() ?? '', placeholder: '20' });
    const pick = (value, none, list) => { const s = el('select', {}, el('option', { value: '', textContent: none }), el('option', { value: 'none', textContent: _('Boş') }), ...list.map(x => el('option', { value: x, textContent: x }))); s.value = ['none', ...list].includes(value) ? value : ''; return s; };
    const main = pick(saved.main, _('Seçmedim (build\'inki)'), ARMS), off = pick(saved.off, _('Seçmedim'), OFFS);
    const stats = STATS.map(([key, name]) => [key, name, el('input', { type: 'number', min: 0, max: 9999, inputMode: 'numeric', value: saved[key] ?? '', placeholder: '–' })]);
    const label = (text, node) => el('label', {}, el('span', { textContent: text }), node);
    let turn = 0;
    const run = async () => {
      const level = Math.round(Number(input.value)), call = ++turn;
      if (!(level >= 1 && level <= 100)) return host.replaceChildren(note(_('1 ile 100 arasında bir seviye yaz.')));
      const known = Object.fromEntries(stats.filter(([, , i]) => i.value !== '' && Number(i.value) >= 0).map(([key, , i]) => [key, Math.round(Number(i.value))]));
      write(LEVEL, String(level)); write(HOLD, JSON.stringify({ main: main.value, off: off.value, ...known }));
      host.replaceChildren(note(_('Seviyene uygun skill\'ler aranıyor…')));
      const ask = { ...ctx.payload(), op: 'levelskill', level, hold: { main: main.value, off: off.value }, stats: known }, key = JSON.stringify(ask);
      let got = null;
      try {
        if (!answers.has(key)) { if (answers.size > 10) answers.clear(); answers.set(key, await ctx.post(ask)); }
        got = answers.get(key);
      } catch { /* aşağıda söylenir */ }
      if (call !== turn) return;
      if (!got) return host.replaceChildren(el('div', { className: 'wb-row' }, note(_('Cevap alınamadı.')), button(_('Tekrar dene'), run)));
      if (!got.rows.length) return host.replaceChildren(note(_('Build\'de skill yok.')));
      host.replaceChildren(...show(got));
    };
    const form = el('form', { className: 'lg-form ls-form' }, el('div', { className: 'wb-row' }, label(_('Şu anki seviyen'), input), label(_('Şu an elindeki silah'), main), label(_('Yan elin'), off), button(_('Skill\'leri bul'), () => {}, 'wb-btn gold', { type: 'submit' })),
      fold(_('Niteliklerini de yaz (isteğe bağlı)'), stats.some(([, , i]) => i.value !== ''), note(_('Yazarsan şartı tutup tutmadığını söyleriz; boş bıraktığını "bilmiyoruz" diye gösteririz.')), el('div', { className: 'wb-row' }, ...stats.map(([, name, i]) => label(name, i)))));
    form.onsubmit = e => { e.preventDefault(); run(); };
    if (mine()) run();
    return el('section', { className: 'wb-box lg ls' }, el('h3', { textContent: _('Seviyene göre skill\'ler') }), note(_('Build\'in skill\'leri senin seviyende henüz açılmadı mı? Seviyeni ve elindeki silahı yaz: hangisini şimdi kullanabileceğini, açılmayanın yerine ne koyabileceğini ve ne zaman geçeceğini gösteririz. Build\'in değişmez.')), form, host);
  }
  // Kutu sekmenin sonunda durur; üstteki düğme oraya indirir.
  const jump = () => K().button(_('Seviyene göre skill\'ler') + ' ↓', () => document.querySelector('.ls')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 'wb-btn');
  window.LevelSkill = { box, jump };
})();
