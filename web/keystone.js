/* Keystone Danışmanı'nın arayüzü: Atölye'nin Pasif ağaç sekmesinde "Keystone Danışmanı" görünümü, sağ paneldeki uyarılar ve Çözümleyici'deki Keystone listesi.
   Cevaplar sunucudan gelir (POST /api/bench, op: stones | stone | stoneplan; keystones.py). Build'i yalnız ctx.change / ctx.take değiştirir, o da düğmeye basınca.
   Planlanan Keystone build.stones'tadır: kaydedilir, paylaşılır, ama hiçbir hesaba girmez. */
(() => {
  const K = () => window.Bench.kit;
  // Grup: [anahtar, ad, açıklama, süzgeç]
  const GROUPS = () => [
    ['direct', _('Doğrudan uyumlu'), _('Önemli koşulları karşılanıyor ve build\'inin temel mekaniklerini koruyor.'), r => r.fit === 'direct'],
    ['cond', _('Koşullu seçenekler'), _('Yararlı olabilir; ama bir şartı eksik, doğrulanamıyor ya da etkisi genel.'), r => r.fit === 'cond'],
    ['turn', _('Alternatif build yönleri'), _('Basit bir güçlendirme değil: build\'ini bunun etrafında yeniden kurman gerekir.'), r => r.fit === 'turn'],
    ['clash', _('Çelişen Keystone\'lar'), _('Build\'inin dayandığı bir şeyi durdurur.'), r => r.fit === 'clash'],
    ['open', _('Yetersiz veri'), _('Karar için gereken bilgi build\'inde yok. Uyuyor ya da uymuyor demiyoruz; neyin eksik olduğunu yazıyoruz.'), r => r.fit === 'open'],
    ['mine', _('Seçtiklerim'), _('Aldıkların, eşyalarının verdikleri ve planladıkların.'), r => ['active', 'granted', 'planned'].includes(r.status)],
    ['all', _('Tüm Keystone\'lar'), _('Oyundaki bütün Keystone\'lar.'), () => true]];
  const TONE = { direct: 'high', cond: 'maybe', turn: 'useful', clash: 'clash', open: 'none' };
  const STATUS = () => ({ active: _('Aktif'), granted: _('Eşyadan geliyor'), planned: _('Planlandı'), far: _('Ulaşılamıyor') });
  const TRUST = () => ({ text: ['text', _('Oyun metniyle desteklenen')], rule: ['rule', _('Kurallarla çıkarılan')], cond: ['conditional', _('Koşullu')], unknown: ['verify', _('Doğrulanmamış')] });
  const NEED = () => ({ yes: ['ok', _('var')], no: ['missing', _('eksik')], blocked: ['missing', _('engelli')], unknown: ['unknown', _('bilinmiyor')], hit: ['missing', _('kullanıyorsun: çalışmaz')], free: ['ok', _('kullanmıyorsun')] });
  const open = r => r.needs.filter(n => ['must', 'invest'].includes(n.role) && n.state !== 'yes');      // yalnız zorunlu olan ve yetmesi gereken; olası destek eksik sayılmaz
  const CLS = () => ({ must: _('Zorunlu'), high: _('Yüksek öncelik'), useful: _('Faydalı'), maybe: _('Duruma bağlı'), none: _('Gereksiz'), clash: _('Çelişkili') });
  const tried = () => K().note(_('Oyun metninden ve kurallardan çıkarıldı; oyunda denenmedi. DPS ya da dayanıklılık sayısı hesaplamıyoruz.'));

  const cache = new Map();
  function ask(ctx, body) {
    const full = { ...ctx.payload(), stones: ctx.build().stones || [], ...body }, key = JSON.stringify(full);
    if (!cache.has(key)) {
      if (cache.size > 60) cache.clear();
      cache.set(key, ctx.post(full).catch(error => { cache.delete(key); throw error; }));
    }
    return cache.get(key);
  }
  const fitTag = r => el('span', { className: 'ga-cls c-' + TONE[r.fit], textContent: r.fitName });
  // İki ayrı hüküm: birlikte çalışır mı, build'e bir şey katar mı.
  const WORTH = { high: 'high', help: 'useful', cond: 'maybe', low: 'maybe', none: 'none', unknown: 'none' }, MATCH = { yes: 'high', cond: 'maybe', clash: 'clash', open: 'none' };
  const verdicts = r => el('dl', { className: 'ks-two' }, el('dt', { textContent: _('Mekanik uyumluluk') }), el('dd', {}, el('span', { className: 'ga-cls c-' + MATCH[r.match], textContent: r.matchName })), el('dt', { textContent: _('Build\'e katkısı') }), el('dd', {}, el('span', { className: 'ga-cls c-' + WORTH[r.worth], textContent: r.worthName }), small(r.worthWhy)));
  const offLine = r => (r.off?.length ? el('p', { className: 'ks-risk' }, el('b', { textContent: _('Şu an kapattıkları: ') }), el('span', { lang: 'en', textContent: r.off.join(', ') })) : null);
  const trustTag = key => el('span', { className: 'dc-trust t-' + TRUST()[key][0], textContent: TRUST()[key][1] });
  const cost = r => (r.status === 'active' ? _('Alınmış') : r.status === 'granted' ? _('{0} veriyor', r.by) : r.cost === null || r.cost === undefined ? (r.cls === '' ? _('Uzaklık için sınıfını seç') : _('Buradan ulaşılamıyor')) : _('{0} ek puan', r.cost));
  const list = (title, rows, tone, draw) => (rows.length ? el('div', {}, el('h4', { textContent: title }), el('ul', { className: 'ga-list' }, ...rows.map(r => el('li', { className: 'c-' + tone }, ...draw(r).filter(Boolean))))) : null);
  const small = text => (text ? el('small', { textContent: text }) : null);

  let shown = 'direct', opened = '', chosen = new Set(), query = '';
  /* ---------- ana görünüm ---------- */
  function panel(ctx) {
    const host = el('div', { className: 'ks' }), { note, button } = K();
    const load = async () => {
      if (!host.childNodes.length) put(host, note(_('Keystone\'lar build\'ine göre okunuyor…')));
      let got = null;
      try { [got] = await Promise.all([ask(ctx, { op: 'stones' }), ctx.loadTree()]); } catch { /* aşağıda söylenir */ }
      if (!got) return put(host, el('div', { className: 'wb-row' }, note(_('Keystone\'lar alınamadı.')), button(_('Tekrar dene'), load)));
      paint(got);
    };
    const paint = got => {
      const groups = GROUPS();
      const find = el('input', { type: 'search', value: query, placeholder: _('Keystone ara (ad ya da etki)'), ariaLabel: _('Keystone ara') }), body = el('div', { className: 'ks-list' }), about = el('p', { className: 'wb-note' });
      const tabs = el('div', { className: 'wb-chips', role: 'group', ariaLabel: _('Keystone grupları') });
      const fill = () => {
        const group = groups.find(g => g[0] === shown), q = foldTr(query.trim()), rows = got.rows.filter(r => (q ? foldTr([r.name, r.gain, r.price, ...r.needs.map(n => n.name)].join(' ')).includes(q) : group[3](r)));
        put(tabs, ...groups.map(([key, name, , test]) => button(`${name} (${got.rows.filter(test).length})`, () => { shown = key; query = find.value = ''; fill(); }, 'wb-chip' + (!q && key === shown ? ' on' : ''), { ariaPressed: String(!q && key === shown) })));
        about.textContent = q ? _('{0} sonuç', rows.length) : group[2];
        put(body, ...rows.map(r => card(ctx, { ...r, cls: got.cls }, load)), rows.length ? null : note(shown === 'mine' ? _('Henüz Keystone seçmedin. Bir kartta "Plana ekle" dersen burada görünür.') : _('Bu grupta Keystone yok.')));
      };
      find.oninput = () => { query = find.value; fill(); };
      put(host, note(got.main ? _('Bir Keystone, build\'inin bir kuralını değiştirir: bir şey verir, bedelini de ister. Aşağıda her birinin {0} ile ilişkisi yazılı.', got.main) : _('Ana skill seçmedin. Keystone\'ların ne yaptığını okuyabilirsin; build\'ine uyup uymadığını söylemek için bir ana skill gerekir.')),
        got.together.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Seçtiğin Keystone\'lar birlikte') }), pairs(got.together)) : null, got.alerts.length ? alertList(got.alerts) : null, find, tabs, about, body,
        got.left !== null && got.left !== undefined ? note(_('Harcayabileceğin {0} pasif puanın kaldı.', got.left)) : null, tried());
      fill();
    };
    load();
    return host;
  }
  const PAIR = () => ({ clash: ['clash', _('Çelişki')], help: ['high', _('Birbirini güçlendirir')], share: ['useful', _('Aynı şeye dayanır')] });
  const pairs = rows => el('ul', { className: 'ga-list' }, ...rows.map(x => el('li', { className: 'c-' + PAIR()[x.kind][0] }, el('span', {}, el('b', { textContent: PAIR()[x.kind][1] + ': ' }), x.text), small(x.fix), ...x.lines.map(l => el('div', { className: 'expert' }, K().line(l))))));
  const alertList = rows => el('ul', { className: 'ga-list ks-alerts' }, ...rows.map(a => el('li', { className: 'c-' + { high: 'clash', mid: 'maybe', low: 'useful' }[a.level] }, el('span', { textContent: a.text }))));

  /* ---------- kart ---------- */
  function card(ctx, r, reload) {
    const { button, game, note } = K(), more = el('div', { className: 'ks-more', hidden: opened !== r.id });
    const toggle = button(opened === r.id ? _('Kapat') : _('Ayrıntı'), () => {
      const open = more.hidden;
      more.hidden = !open; opened = open ? r.id : ''; toggle.textContent = open ? _('Kapat') : _('Ayrıntı'); toggle.ariaExpanded = String(open);
      if (open) fill();
    }, 'wb-btn small', { ariaExpanded: String(opened === r.id) });
    const fill = async () => {
      put(more, note(_('Okunuyor…')));
      try { put(more, ...detail(ctx, { ...await ask(ctx, { op: 'stone', stone: r.id }), cls: r.cls }, reload)); } catch { put(more, note(_('Ayrıntı alınamadı.')), button(_('Tekrar dene'), fill)); }
    };
    const node = el('article', { className: 'ks-card f-' + r.fit, id: 'ks-' + r.id }, el('header', {}, K().nodeIcon(r.id, 46), el('div', {}, el('h4', {}, game(r.name)), el('div', { className: 'ks-tags' }, r.status ? el('span', { className: 'ks-status s-' + r.status, textContent: STATUS()[r.status] }) : null, el('small', { textContent: cost(r) }), r.over ? el('small', { className: 'bad', textContent: _('puanın yetmiyor') }) : null))), verdicts(r), offLine(r),
      el('p', { className: 'ks-gain' }, el('b', { textContent: _('Kazancı: ') }), r.gain), r.price ? el('p', { className: 'ks-price' }, el('b', { textContent: _('Bedeli: ') }), r.price) : null,
      el('p', { className: 'ks-why' }, r.why[0]), open(r).length ? el('p', { className: 'ks-need' }, el('b', { textContent: _('Karşılanmayan ya da doğrulanamayan: ') }), open(r).map(n => `${n.name} (${NEED()[n.state][1]})`).join(', ')) : null,
      r.risks.length ? el('p', { className: 'ks-risk' }, el('b', { textContent: _('Risk: ') }), r.risks[0]) : null,
      el('div', { className: 'wb-row' }, toggle, planButton(ctx, r)), more);
    if (opened === r.id) fill();
    return node;
  }
  const planned = (ctx, id) => (ctx.build().stones || []).includes(id);
  const plan = (ctx, id, on) => ctx.change(b => { b.stones = on ? [...(b.stones || []), id] : (b.stones || []).filter(x => x !== id); }, { left: false, quiet: true });
  const planButton = (ctx, r, className = 'wb-btn small') => (['active', 'granted'].includes(r.status) ? null : planned(ctx, r.id) ? K().button(_('Plandan çıkar'), () => plan(ctx, r.id, false), className) : K().button(_('Plana ekle'), () => plan(ctx, r.id, true), className + ' gold'));

  /* ---------- ayrıntı ---------- */
  function detail(ctx, d, reload) {
    const { button, line, note, game } = K(), SIGN = { gain: 'high', perm: 'high', swap: 'useful', guard: 'useful', price: 'none' };
    const row = x => el('li', { className: 'c-' + (x.sign === 'price' ? (x.state === 'hit' ? 'clash' : 'none') : x.state === 'no' ? 'maybe' : SIGN[x.sign] || 'none') }, el('span', {}, el('b', { textContent: (x.signName || _('Okunamadı')) + ': ' }), x.say), small(x.note), el('div', { className: 'expert' }, line(x.line)));
    const compare = button(chosen.has(d.id) ? _('Karşılaştırmadan çıkar') : _('Karşılaştır'), () => { if (!chosen.delete(d.id)) chosen.add(d.id); compare.textContent = chosen.has(d.id) ? _('Karşılaştırmadan çıkar') : _('Karşılaştır'); if (chosen.size > 1) compareDialog(ctx); else said.textContent = chosen.size ? _('Karşılaştırmak için ikinci bir Keystone\'da da "Karşılaştır"a bas.') : ''; }, 'wb-btn small');
    const said = el('p', { className: 'wb-note', role: 'status' }), related = [...d.links.clash.map(x => ['clash', x]), ...d.links.help.map(x => ['high', x]), ...d.links.share.map(x => ['useful', x])];
    return [el('div', { className: 'wb-row' }, button(_('Build\'de dene'), () => tryDialog(ctx, d), 'wb-btn small gold'), button(_('Pasif ağaçta göster'), () => ctx.showNode(d.id, d.paths[0]?.nodes || []), 'wb-btn small'), button(_('Uyumlu eşyaları göster'), () => itemsDialog(ctx, d), 'wb-btn small'), button(_('Uyumlu skill\'leri göster'), () => skillsDialog(ctx, d), 'wb-btn small'), compare,
      button(_('Keystone merkezli build oluştur'), () => planDialog(ctx, d), 'wb-btn small')), said,
      el('h4', { textContent: _('Neden bu grupta?') }), ...d.why.map(x => el('p', { textContent: x })), trustTag(d.trust),
      d.risks.length ? el('div', {}, el('h4', { textContent: _('Riskleri') }), el('ul', { className: 'ga-list' }, ...d.risks.map(x => el('li', { className: 'c-maybe' }, el('span', { textContent: x }))))) : null,
      el('h4', { textContent: _('Satır satır ne yapar?') }), el('ul', { className: 'ga-list' }, ...d.rows.map(row)),
      ...needGroups(d),
      d.pairs.length ? el('div', {}, el('h4', { textContent: _('Seçtiğin Keystone\'larla') }), pairs(d.pairs)) : null,
      way(ctx, d), ascView(d),
      related.length ? K().fold(_('Öteki Keystone\'larla ilişkisi ({0})', related.length), false, el('ul', { className: 'ga-list' }, ...related.map(([c, x]) => el('li', { className: 'c-' + c }, game(x.name), small(x.text))))) : null,
      el('div', { className: 'expert' }, el('h4', { textContent: _('Oyun metni') }), ...d.original.map(x => el('p', { className: 'wb-line', lang: 'en', textContent: x })), small(_('Ağaçtaki yeri: {0}, {1} · node {2}', Math.round(d.x), Math.round(d.y), d.id))), note(d.sets), tried()].filter(Boolean);
  }
  // Koşullar önemine göre ayrı başlıklarda: metnin istediği, yetmesi gereken, olası destek, alternatif ve yasaklanan birbirine karışmaz.
  function needGroups(d) {
    const tone = n => (n.role === 'ban' ? { hit: 'clash', free: 'none' }[n.state] : ['support', 'other'].includes(n.role) ? (n.state === 'yes' ? 'high' : 'none') : { yes: 'high', no: 'maybe', blocked: 'clash', unknown: 'maybe' }[n.state]);
    return [...new Map(d.needs.map(n => [n.role, n.roleName]))].map(([role, name]) => el('div', {}, el('h4', { textContent: name }), role === 'support' ? small(_('Hiçbiri zorunlu değildir; biri bile işi görebilir.')) : null,
      el('ul', { className: 'ga-list' }, ...d.needs.filter(n => n.role === role).map(n => el('li', { className: 'c-' + tone(n) }, el('span', {}, el('b', { textContent: n.name + ': ' }), NEED()[n.state][1], n.who.length && ['yes', 'hit'].includes(n.state) ? ` (${n.who.join(', ')})` : ''), small(n.note), n.state === 'yes' || role === 'ban' ? null : small(n.how))))));
  }
  // Yol: en kısası ve (varsa) az fazlasıyla işe yarayan pasiflerden geçeni.
  function way(ctx, d) {
    if (['active', 'granted'].includes(d.status)) return null;
    const { button, note, line } = K();
    if (!d.paths.length) return el('div', {}, el('h4', { textContent: _('Pasif ağaçtaki yolu') }), note(ctx.build().char.cls ? _('Buradan ulaşılamıyor.') : _('Yolu ölçmek için sol panelden sınıfını seç; başlangıcın bilinmeden yol uydurmayız.')));
    const said = el('p', { className: 'wb-note', role: 'status' });
    return el('div', {}, el('h4', { textContent: _('Pasif ağaçtaki yolu') }), el('div', { className: 'ks-ways' }, ...d.paths.map(p => el('div', { className: 'ks-way' }, el('b', { textContent: p.kind === 'short' ? _('En kısa yol: {0} puan', p.points) : _('Build\'ine daha çok yarayan yol: {0} puan', p.points) }),
      p.useful.length ? el('ul', { className: 'ga-list' }, ...p.useful.map(u => el('li', { className: 'c-high' }, el('b', { lang: 'en', textContent: u.name }), line([u.line[0], u.line[1], ''])))) : note(_('Yolda build\'ine yarayan bir pasif görünmüyor.')), p.plain ? small(_('{0} düğüm yalnız geçiş için.', p.plain)) : null,
      d.left !== null && d.left !== undefined && p.points > d.left ? el('small', { className: 'bad', textContent: _('{0} puanın kaldı: yetmiyor.', d.left) }) : null,
      el('div', { className: 'wb-row' }, button(_('Haritada göster'), () => ctx.showNode(d.id, p.nodes), 'wb-btn small'), button(_('Bu yolu al ({0} puan)', p.points), e => sure(e.target, _('Emin misin? {0} puan harcanır', p.points), () => ctx.takeNodes(p.nodes)), 'wb-btn small'))))), said);
  }
  // Puan harcayan düğme iki kez basılmadan çalışmaz.
  function sure(node, text, act) { if (node.dataset.sure) return act(); node.dataset.sure = '1'; node.textContent = text; }
  function ascView(d) {
    const { game, line, note } = K(), row = r => el('li', { className: 'c-' + (r.kind === 'clash' ? 'clash' : 'high') }, game(r.name), r.for ? small(r.for) : null, line([r.line[0], r.line[1], '']));
    if (!d.asc.mine && !d.asc.others.length) return null;
    return el('div', {}, el('h4', { textContent: 'Ascendancy' }), d.asc.mine ? (d.asc.mine.rows.length ? el('div', {}, small(_('Seninki: {0}', d.asc.mine.name)), el('ul', { className: 'ga-list' }, ...d.asc.mine.rows.map(row))) : note(_('{0} ile metinden okunan özel bir bağı yok.', d.asc.mine.name))) : null,
      d.asc.others.length ? K().fold(_('Ayrı bir seçenek olarak başka Ascendancy\'ler'), false, note(_('Ascendancy\'ni değiştirmeni önermiyoruz; yalnız bu Keystone\'un istediğini veren başkaları.')), ...d.asc.others.map(o => el('div', {}, el('b', { lang: 'en', textContent: o.name }), el('ul', { className: 'ga-list' }, ...o.rows.map(row))))) : null);
  }

  /* ---------- pencereler ---------- */
  function simView(ctx, d) {
    const { line, types, note } = K(), s = d.sim, held = new Set((ctx.build().gear?.locks || []).map(slot => ctx.build().slots[slot]).filter(Boolean).map(i => i.name || i.base));
    const mech = r => [el('b', { textContent: r.name + ' ' }), r.by.length ? el('small', { textContent: r.by.join(', ') }) : null, small(r.text)], dead = r => [line(r.line), small(r.why), held.has(r.line[2]) ? el('small', { className: 'bad', textContent: _('Bu eşya kilitli: ona dokunmayız, çelişkiyi bil.') }) : null];
    const plain = x => [el('span', { textContent: x })], said = r => [el('span', { textContent: r.text }), small(r.note), el('div', { className: 'expert' }, line(r.line))], named = x => [el('b', { lang: 'en', textContent: x.name }), small(x.why)];
    const STATE = { ok: _('Tamam'), conditional: _('Koşullu'), missing: _('Eksik'), unknown: _('Bilinmiyor') };
    return [s.types.before.join() !== s.types.after.join() ? el('p', { className: 'ks-types' }, el('b', { textContent: _('Son hasar türün: ') }), types(s.types.before), ' → ', s.types.after.length ? types(s.types.after) : _('hiçbiri')) : null,
      list(_('Çözülmesi gereken sorunlar'), s.todo, 'clash', plain),
      el('div', { className: 'ga-cols' }, list(_('Kazanılan mekanikler'), s.gains, 'high', said), list(_('Build\'inde yeni çalışanlar'), s.gained.filter(r => r.kind !== 'law'), 'high', mech), list(_('Kaybedilen mekanikler'), s.lost, 'clash', mech), list(_('Zincirleme kopan bağlar'), s.chain, 'clash', mech),
        list(_('Devre dışı kalan skill\'ler'), s.disabled, 'clash', named), list(_('Kullanılamayan Support Gem\'ler'), s.unplugged, 'clash', x => [el('span', { lang: 'en', textContent: `${x.name} (${x.skill})` }), small(x.why)]),
        list(_('Çalışmayan eşya satırları'), s.dead.filter(x => x.kind === 'item'), 'clash', dead), list(_('Çalışmayan pasifler'), s.dead.filter(x => x.kind === 'passive'), 'clash', dead), list(_('Ascendancy çatışmaları'), s.asc, 'clash', dead), list(_('Değeri artan satırların'), s.awake, 'high', dead),
        list(_('Değişen kurallar'), s.rules, 'maybe', said), list(_('Kaynak maliyeti değişimleri'), s.costs, 'maybe', said), list(_('Savunma değişimleri'), s.guards, 'maybe', said), list(_('Yeni ekipman ihtiyaçları'), s.gear, 'useful', r => [line(r.line), small(r.why), small(slotsText(r))]),
        list(_('Yeni engeller'), s.blocks, 'clash', plain), list(_('Yeni gereksinimler'), s.needs, 'maybe', x => [el('span', { textContent: `${x.name}: ${x.before} → ${x.after}` }), small(x.have === null ? _('Sende ne kadar olduğunu bilmiyoruz.') : x.short ? _('Sende {0}: yetmiyor.', x.have) : _('Sende {0}.', x.have))]),
        list(_('Artık gerekmeyen'), s.free, 'high', x => [el('span', { textContent: x })]), list(_('Değişen kontroller'), s.checks, 'useful', x => [el('span', {}, el('b', { textContent: x.name + ': ' }), x.before === x.after ? STATE[x.after] || x.after : `${STATE[x.before] || x.before} → ${STATE[x.after] || x.after}`), small(x.text)]),
        list(_('Support\'ların'), s.supports, 'useful', x => [el('span', { textContent: `${x.name} (${x.skill})` }), small(x.why)])),
      s.empty ? note(_('Motorun okuyabildiği bir değişiklik yok. Etkisi yalnız sayısal olabilir ya da eksik bir şarta bağlıdır.')) : null].filter(Boolean);
  }
  function tryDialog(ctx, d) {
    const { dialog, button, note } = K(), here = ['active', 'granted'].includes(d.status), said = el('p', { className: 'wb-note', role: 'status' });
    const win = dialog(_('{0}: build\'inde ne değişir?', d.name), 'wide ks-win', el('div', { className: 'ks-body' }, note(here ? _('Bu Keystone zaten build\'inde. Aşağıda, o olmasaydı ile şimdiki halin farkı yazılı.') : _('Bu yalnız bir deneme: build\'in değişmedi ve kaydedilmedi.')), ...simView(ctx, d), d.price ? el('p', {}, el('b', { textContent: _('Bedeli: ') }), d.price) : null, tried(),
      el('div', { className: 'wb-row' }, planButton(ctx, { ...d }, 'wb-btn') && button(planned(ctx, d.id) ? _('Planında') : _('Plana ekle'), e => { if (!planned(ctx, d.id)) plan(ctx, d.id, true); e.target.disabled = true; said.textContent = _('Planına eklendi. Pasifi alana kadar hesaplara girmez.'); }, 'wb-btn gold', { disabled: planned(ctx, d.id) }),
        !here && d.cost ? button(_('Gerçekten al ({0} puan)', d.cost), e => sure(e.target, _('Emin misin? {0} puan harcanır', d.cost), () => { ctx.takeNodes(d.paths[0].nodes); win.close(); }), 'wb-btn') : null, button(_('Vazgeç'), () => win.close(), 'wb-btn')), said));
  }
  const slotsText = r => r.slots.map(s => _(s)).join(', ');
  function itemsDialog(ctx, d) {
    const { dialog, icon, game, line, note, button } = K();
    const item = u => el('div', { className: 'wb-idea' }, icon(u.img), el('div', {}, game(u.name), u.line ? line([u.line[0], u.line[1], '']) : null, u.for ? small(_('Karşıladığı: {0}', u.for)) : null, ...(u.lost || []).map(x => el('small', { className: 'bad', textContent: _('Bu satırı boşa gider: {0}', x[1] || x[0]) }))), button(_('İncele'), () => { win.close(); ctx.openItem(u); }, 'wb-btn small'));
    const mod = tone => r => [line(r.line), el('small', { textContent: `${CLS()[r.before]} → ${CLS()[r.after]} · ${slotsText(r)}` }), small(r.why)];
    const win = dialog(_('{0} ile uyumlu eşyalar', d.name), 'wide ks-win', el('div', { className: 'ks-body' }, d.granters.length ? el('div', {}, el('h4', { textContent: _('Bu Keystone\'u veren eşyalar') }), note(_('Bunlardan birini takarsan pasif puanı harcamadan alırsın.')), ...d.granters.map(item)) : null,
      el('h4', { textContent: _('İstediğini sağlayan unique\'ler') }), ...(d.uniques.length ? d.uniques.map(item) : [note(_('Metninden uyduğunu söyleyebileceğimiz bir unique bulamadık.'))]), d.uniques.length ? note(_('Sıra bir güç sırası değildir.')) : null,
      el('h4', { textContent: _('Rare eşyalarında ne değişir?') }), d.mods.up.length || d.mods.down.length ? el('div', { className: 'ga-cols' }, list(_('Önemi artan modlar'), d.mods.up, 'high', mod()), list(_('Önemi azalan ya da boşa giden modlar'), d.mods.down, 'none', mod())) : note(_('Mod önceliklerin değişmez.')),
      note(_('Keystone\'u aldığında Ekipman sekmesindeki Rare rehberi, yükseltme sırası ve Trade filtreleri de buna göre yenilenir. Kilitlediğin eşyalara dokunulmaz.')), tried()));
  }
  function skillsDialog(ctx, d) {
    const { dialog, icon, game, line, note, button } = K(), said = el('p', { className: 'wb-note', role: 'status' });
    dialog(_('{0} ile skill\'lerin', d.name), 'wide ks-win', el('div', { className: 'ks-body' }, said, list(_('Build\'indeki skill\'ler'), d.mySkills, 'useful', x => [game(x.name), small(x.why)]) || note(_('Build\'inde henüz skill yok.')),
      d.skills.length ? el('div', {}, el('h4', { textContent: _('İstediği türden skill\'ler') }), ...d.skills.map(x => el('div', { className: 'wb-idea' }, icon(x.img), el('div', {}, game(x.name), small(x.weapon)), button(_('Build\'e ekle'), () => { said.textContent = ctx.addSkill(x.gem) || _('{0} eklendi.', x.name); }, 'wb-btn small')))) : note(_('Belirli bir skill türü istemiyor.')),
      el('h4', { textContent: _('Ana skill\'ine takılabilecek support\'lar') }), ...(d.supports.length ? d.supports.map(x => el('div', { className: 'wb-idea' }, icon(x.img), el('div', {}, game(x.name), line([x.line[0], x.line[1], '']), small(_('Karşıladığı: {0}', x.for))), button(_('Ana skill\'e tak'), () => { said.textContent = ctx.addSupport(x.id.replace(/^gem:/, '')) || _('{0} takıldı.', x.name); }, 'wb-btn small'))) : [note(_('Bu Keystone için özellikle uyan bir support bulamadık.'))]), note(_('Hiçbir skill\'ini kendiliğinden silmeyiz ya da değiştirmeyiz.')), tried()));
  }
  async function compareDialog(ctx) {
    const { dialog, note, button } = K(), body = el('div', { className: 'ks-body' }, note(_('Karşılaştırılıyor…'))), win = dialog(_('Keystone karşılaştır'), 'wide ks-win', body);
    try {
      const rows = await Promise.all([...chosen].slice(-3).map(id => ask(ctx, { op: 'stone', stone: id }))), names = new Set(rows.map(r => r.id));
      const row = (label, f) => el('tr', {}, el('th', { textContent: label }), ...rows.map(r => el('td', {}, ...[f(r)].flat()))), ul = xs => (xs.length ? el('ul', {}, ...xs.map(x => el('li', { textContent: x }))) : '–');
      put(body, el('div', { className: 'wb-tablewrap' }, el('table', { className: 'wb-compare' }, el('thead', {}, el('tr', {}, el('th', {}), ...rows.map(r => el('th', { lang: 'en', textContent: r.name })))), el('tbody', {}, row(_('Mekanik uyumluluk'), r => [el('span', { className: 'ga-cls c-' + MATCH[r.match], textContent: r.matchName }), small(r.why[0])]), row(_('Build\'e katkısı'), r => [el('span', { className: 'ga-cls c-' + WORTH[r.worth], textContent: r.worthName }), small(r.worthWhy)]), row(_('Kazancı'), r => r.gain), row(_('Bedeli'), r => r.price || '–'), row(_('Eksik şartlar'), r => ul(open(r).map(n => `${n.name} (${NEED()[n.state][1]})`))), row(_('Riskleri'), r => ul(r.risks)),
        row(_('Ek puan'), r => cost(r)), row(_('Devre dışı kalan skill\'ler'), r => ul(r.sim.disabled.map(x => x.name))), row(_('Duran mekanikler'), r => ul(r.sim.lost.map(x => x.name))), row(_('Yeni mekanikler'), r => ul(r.sim.gained.map(x => x.name))), row(_('Boşa giden satırların'), r => ul(r.sim.dead.map(x => x.line[1] || x.line[0]))), row(_('Birlikte'), r => ul(['clash', 'help', 'share'].flatMap(k => r.links[k].filter(x => names.has(x.id)).map(x => x.text))))))),
        note(_('Hangisinin daha güçlü olduğunu söylemeyiz: DPS hesaplanmıyor.')), button(_('Seçimi temizle'), () => { chosen.clear(); win.close(); }, 'wb-btn small'));
    } catch { put(body, note(_('Karşılaştırma yapılamadı.'))); }
  }

  /* ---------- keystone merkezli build ---------- */
  function planDialog(ctx, d) {
    const { dialog, icon, game, line, note, button } = K(), body = el('div', { className: 'ks-body' }), pick = { skill: '', unique: '', asc: '' };
    let start = 'build', turn = 0;
    const choice = (kind, value, label, img) => { const b = button('', () => { pick[kind] = pick[kind] === value ? '' : value; for (const x of body.querySelectorAll(`[data-kind="${kind}"]`)) { const on = x.dataset.value === pick[kind]; x.classList.toggle('on', on); x.ariaPressed = String(on); } }, 'wb-chip' + (pick[kind] === value ? ' on' : ''), { ariaPressed: String(pick[kind] === value) }); b.dataset.kind = kind; b.dataset.value = value; b.lang = 'en'; b.append(...[img === undefined ? null : icon(img), label].filter(Boolean)); return b; };
    const draw = async () => {
      const mine = ++turn, char = ctx.build().char;
      put(body, note(_('On soru cevaplanıyor…')));
      let r = null;
      try { r = await ask(ctx, { op: 'stoneplan', stone: d.id, start }); } catch { /* aşağıda söylenir */ }
      if (mine !== turn) return;
      if (!r) return put(body, note(_('Plan alınamadı.')), button(_('Tekrar dene'), draw));
      const answer = q => el('li', {}, el('h4', { textContent: q.q }), q.text ? el('p', { textContent: q.text }) : null,
        q.weapons?.length ? el('p', { lang: 'en', textContent: q.weapons.join(', ') }) : null,
        q.skills?.length ? el('div', { className: 'wb-chips' }, ...q.skills.map(x => choice('skill', x.gem, x.name, x.img))) : null,
        q.granters?.length ? el('div', {}, small(_('Keystone\'u kendisi veren:')), el('div', { className: 'wb-chips' }, ...q.granters.map(x => choice('unique', x.name, x.name, x.img)))) : null,
        q.uniques?.length ? el('div', { className: 'wb-chips' }, ...q.uniques.map(x => choice('unique', x.name, x.name, x.img))) : null,
        q.mods?.length ? el('ul', { className: 'ga-list' }, ...q.mods.map(m => el('li', { className: 'c-high' }, line(m.line), small(`${m.for} · ${slotsText(m)}`)))) : null,
        q.asc ? el('div', { className: 'wb-chips' }, ...(q.asc.mine ? [el('span', { className: 'wb-note', textContent: q.asc.mine.rows.length ? _('Seninki {0}: bağlantısı var.', q.asc.mine.name) : _('Seninki {0}: metinden okunan bir bağı yok.', q.asc.mine.name) })] : []), ...q.asc.others.map(o => choice('asc', o.key, o.name))) : null, q.asc && !q.asc.mine && !q.asc.others.length ? note(_('Metninden uyan bir Ascendancy bulamadık.')) : null,
        q.notables?.length ? el('ul', { className: 'ga-list' }, ...q.notables.map(x => el('li', { className: 'c-high' }, game(x.name), line([x.line[0], x.line[1], '']), x.cost ? small(_('{0} puan uzakta', x.cost)) : null))) : null,
        q.clash?.length ? el('ul', { className: 'ga-list' }, ...q.clash.map(x => el('li', { className: 'c-clash' }, game(x.name), small(x.text)))) : null);
      const said = el('p', { className: 'wb-note', role: 'status' });
      put(body, note(_('Tek bir build dayatmıyoruz: her soruda seçenekler var. Beğendiklerine dokun, sonra yeni bir build olarak aç.')), el('div', { className: 'wb-chips' }, ...[['build', _('Şu anki build\'imden')], ['zero', _('Sıfırdan')]].map(([k, text]) => button(text, () => { start = k; draw(); }, 'wb-chip' + (start === k ? ' on' : ''), { ariaPressed: String(start === k) }))),
        el('p', {}, fitTag(r), ' ', r.why[0] || ''), el('ol', { className: 'ks-plan' }, ...r.questions.map(answer)),
        el('div', { className: 'wb-row' }, button(_('Seçtiklerimle yeni build aç'), async () => {
          const u = pick.unique && K().uniqueOf(pick.unique), asc = pick.asc || (start === 'build' ? char.asc : '') || '';
          const done = await ctx.start({ asc, char: start === 'build' ? { ...char } : { cls: char.cls, level: char.level }, stone: d.id, unique: u && { name: u.name, slot: u.slot, type: u.type }, skill: pick.skill, from: start }, d.name);
          if (done) said.textContent = done; else win.close();
        }, 'wb-btn gold'), button(_('Yalnız plana ekle'), () => { if (!planned(ctx, d.id)) plan(ctx, d.id, true); said.textContent = _('Planına eklendi. Pasifi alana kadar hesaplara girmez.'); }, 'wb-btn')), note(_('Yeni build ayrı bir kayıt olur; şu anki build\'ine dokunulmaz. Keystone orada "planlandı" olarak durur.')), said, tried());
    };
    const win = dialog(_('{0} üstüne kurulu bir build', d.name), 'wide ks-win', body);
    draw();
  }

  /* ---------- öteki ekranlar ---------- */
  // Sağ panel: alınmış ya da planlanmış Keystone varsa uyarıları. Kritik olan ayrı durur.
  async function side(ctx, host) {
    let got = null;
    try { got = await ask(ctx, { op: 'stones' }); } catch { return put(host, K().note(_('Keystone kontrolü yapılamadı.'))); }
    if (!host.isConnected) return;
    const real = got.alerts.filter(a => !a.plan), later = got.alerts.filter(a => a.plan), hard = real.filter(a => a.level === 'high'), clash = got.together.filter(x => x.kind === 'clash'), rest = real.filter(a => a.level !== 'high'), good = got.together.filter(x => x.kind !== 'clash'), on = got.rows.filter(r => ['active', 'granted'].includes(r.status)), has = got.rows.some(r => r.status && r.status !== 'far');
    put(host, ...(!has ? [] : [el('section', { className: hard.length + clash.length ? 'wb-urgent' : 'wb-box' }, el('h3', { textContent: hard.length + clash.length ? _('Keystone çelişkisi ({0})', hard.length + clash.length) : 'Keystone' }), ...on.map(r => el('div', { className: 'ks-on' }, el('b', { lang: 'en', textContent: r.name }), r.gain ? el('p', {}, el('small', { textContent: _('Kazandırdığı: ') }), r.gains.join(' ') || r.gain) : null, r.price ? el('p', {}, el('small', { textContent: _('Bedeli: ') }), r.price) : null, offLine(r))), hard.length ? alertList(hard) : null, clash.length ? pairs(clash) : null, rest.length ? alertList(rest) : null, good.length ? pairs(good) : null,
      later.length ? el('div', { className: 'ks-on' }, el('b', { textContent: _('Planladıkların') }), el('small', { textContent: _('Henüz almadın: aşağıdakiler şimdiki build\'ini değil, alırsan olacağı anlatır.') }), alertList(later)) : null,
      !later.length && !hard.length && !clash.length && !rest.length && !good.length ? K().note(_('Keystone\'larında bir sorun görünmüyor.')) : null, K().button(_('Keystone Danışmanı\'nı aç'), () => ctx.openAdvisor('mine'), 'wb-btn small'))]));
  }
  // Son değişikliğin özeti: her etkinleşen ya da kalkan Keystone için denemenin aynı cevabı; kalkanda yönler ters okunur.
  async function change(ctx, moves, host) {
    const { note, line, game } = K(), plain = x => [el('span', { textContent: x })], said = r => [el('span', { textContent: r.text })];
    put(host, note(_('Keystone\'un etkisi okunuyor…')));
    const parts = await Promise.all(moves.slice(0, 3).map(async m => {
      let d = null;
      try { d = await ctx.post({ ...m.body, stones: [], op: 'stone', stone: m.id }); } catch { return el('div', {}, note(_('{0} için etki okunamadı.', m.name))); }
      const s = d.sim, on = m.on, named = x => [el('b', { lang: 'en', textContent: x.name }), on ? small(x.why || x.text) : null], got = [...list1(s.gains, said), ...list1(s.gained.filter(r => r.kind !== 'law'), named), ...list1(s.awake, r => [line(r.line)])], gone = [...list1(s.lost, named), ...list1(s.chain, named)];
      const off = [...list1(s.disabled, named), ...list1(s.unplugged, x => [el('span', { lang: 'en', textContent: `${x.name} (${x.skill})` }), on ? small(x.why) : null])], cut = list1(s.dead, r => [line(r.line), on ? small(r.why) : null]);
      const mods = [...d.mods.up, ...d.mods.down], item = r => { const [a, b] = on ? [r.before, r.after] : [r.after, r.before]; return [line(r.line), small(`${CLS()[a]} → ${CLS()[b]}`)]; }, block = (title, rows, tone) => (rows.length ? el('div', {}, el('h4', { textContent: title }), el('ul', { className: 'ga-list' }, ...rows.slice(0, 5).map(x => el('li', { className: 'c-' + tone }, ...x.filter(Boolean))), rows.length > 5 ? el('li', { className: 'c-none' }, small(_('ve {0} tane daha', rows.length - 5))) : null)) : null);
      const out = on ? [block(_('Değişen kurallar'), list1([...s.rules, ...s.costs.filter(x => !s.rules.some(y => y.text === x.text))], said), 'maybe'), block(_('Kazanılan mekanikler'), got, 'high'), block(_('Kaybedilen mekanikler'), gone, 'clash'), block(_('Kullanılamaz hale gelenler'), off, 'clash'), block(_('Yeni gereksinimler'), [...list1(s.needs.filter(x => x.after > x.before), x => [el('span', { textContent: `${x.name}: ${x.before} → ${x.after}` })]), ...list1(open(d), n => [el('span', {}, el('b', { textContent: n.name + ': ' }), NEED()[n.state][1]), small(n.note || n.how)])], 'maybe'), block(_('Yeni çelişkiler'), [...list1(d.pairs.filter(x => x.kind === 'clash'), x => plain(x.text)), ...list1(s.blocks, plain), ...cut], 'clash'), block(_('Değişen eşya öncelikleri'), list1(mods, item), 'useful')]
        : [block(_('Geri gelen mekanikler'), gone, 'high'), block(_('Yeniden kullanılabilenler'), off, 'high'), block(_('Yeniden işleyen satırlar'), cut, 'high'), block(_('Kalkan mekanikler'), got, 'clash'), block(_('Değişen eşya öncelikleri'), list1(mods, item), 'useful')];
      return el('div', { className: 'ks-moved' }, el('p', {}, game(m.name), ' ', on ? _('etkinleşti.') : _('kaldırıldı; değiştirdiği her şey eski haline döndü.')), ...(out.some(Boolean) ? out : [note(on ? _('Bir kuralı değiştirdi, ama build\'indeki okunabilen hiçbir parçaya değmiyor.') : _('Build\'indeki okunabilen hiçbir parçaya değmiyordu.'))]));
    }));
    if (host.isConnected) put(host, ...parts, moves.length > 3 ? note(_('ve {0} tane daha', moves.length - 3)) : null);
  }
  const list1 = (rows, draw) => rows.map(draw);
  // Çözümleyici: koddaki Keystone'lar; ağaç sürümümüzde olmayan node numaraları da yazılır, sessizce atlanmaz.
  async function report(ctx, host, { sets, lost }) {
    const { note, game } = K();
    let got = null;
    put(host, note(_('Keystone\'lar okunuyor…')));
    try { [got] = await Promise.all([ask(ctx, { op: 'stones' }), K().loadTree()]); } catch { return put(host, note(_('Keystone\'lar okunamadı.'))); }
    const rows = got.rows.filter(r => ['active', 'granted'].includes(r.status)), bound = id => [0, 1].filter(i => sets?.[i]?.includes(id)).map(i => i + 1);
    put(host, el('section', { className: 'wb-box ks' }, el('h3', { textContent: _('Koddaki Keystone\'lar ({0})', rows.length) }),
      rows.length ? el('div', { className: 'ks-list' }, ...rows.map(r => el('article', { className: 'ks-card f-' + r.fit }, el('header', {}, K().nodeIcon(r.id, 40), el('div', {}, el('h4', {}, game(r.name)), el('div', { className: 'ks-tags' }, el('small', { textContent: r.status === 'granted' ? _('{0} veriyor', r.by) : _('Pasif ağaçtan') })))), verdicts(r), offLine(r),
        el('p', { className: 'ks-gain' }, el('b', { textContent: _('Kazancı: ') }), r.gain), r.price ? el('p', { className: 'ks-price' }, el('b', { textContent: _('Bedeli: ') }), r.price) : null, el('p', {}, el('b', { textContent: r.fit === 'direct' ? _('Neden alınmış olabilir? ') : _('Build\'le ilişkisi: ') }), r.why[0]),
        bound(r.id).length ? el('small', { textContent: _('Kodda {0}. silah setine yazılmış; oyunda Keystone iki sette de geçerlidir.', bound(r.id).join(', ')) }) : null))) : note(_('Bu kodda Keystone yok.')),
      got.together.length ? pairs(got.together) : null,
      lost ? el('p', { className: 'wb-note warn', textContent: _('{0} node bu ağaç sürümünde yok; aralarında bir Keystone olabilir, başka bir node ile değiştirmedik. Numaraları: {1}', lost[0], lost[1] || '–') }) : null));
  }
  // Keşfet: seçili Keystone'un ilişkileri, build'den bağımsız (şart → eşya, mod, notable, Ascendancy, skill; çelişenler).
  async function explain(id, host) {
    const { note, line, game } = K(), ctx = { payload: () => ({ lang: SITE_LANG, loadout: { items: [] }, char: {}, skills: [], nodes: [], style: '' }), build: () => ({}), post: K().post };
    let d = null;
    try { d = await ask(ctx, { op: 'stoneplan', stone: id, start: 'zero' }); } catch { return put(host, note(_('Keystone ilişkileri alınamadı.'))); }
    const q = Object.fromEntries(d.questions.map(x => [x.key, x])), row = tone => x => el('li', { className: 'c-' + tone }, game(x.name || ''), x.line ? line([x.line[0], x.line[1], '']) : null, small(x.text || (x.for ? _('Karşıladığı: {0}', x.for) : '')));
    const part = (title, rows, tone, draw = row(tone)) => (rows?.length ? K().fold(`${title} (${rows.length})`, false, el('ul', { className: 'ga-list' }, ...rows.map(draw))) : null);
    put(host, el('section', { className: 'ex-stone' }, el('h3', { textContent: _('Keystone ilişkileri') }), el('p', { textContent: q.mechanic.text }), el('p', {}, el('b', { textContent: _('Bedeli: ') }), q.block.text), q.resource.text ? el('p', { textContent: q.resource.text }) : null,
      part(_('Bu Keystone\'u veren eşyalar'), q.uniques.granters, 'high'), part(_('Şartını sağlayan unique\'ler'), q.uniques.uniques, 'high'), part(_('Şartını sağlayan Rare modları'), q.mods.mods, 'high', m => el('li', { className: 'c-high' }, line(m.line), small(`${m.for} · ${slotsText(m)}`))), part(_('Notable\'lar'), q.notables.notables, 'high'),
      part('Ascendancy', q.asc.asc.others, 'high', o => el('li', { className: 'c-high' }, game(o.name), ...o.rows.map(r => line([r.line[0], r.line[1], ''])))), part(_('İstediği türden skill\'ler'), q.skills.skills, 'high'), part(_('Çelişen Keystone\'lar'), q.block.clash, 'clash'), tried()));
  }
  window.BenchStones = { change, report, explain, panel, side, ask, fitTag, pairs, cost, STATUS, show: key => { shown = key; opened = ''; query = ''; }, open: id => { opened = id; }, forget: () => { opened = ''; chosen.clear(); } };
})();
