/* Hasar Danışmanı'nın arayüzü: Atölye'nin "Hasar" sekmesi ve Çözümleyici'nin Hasar sekmesindeki özet.
   Cevaplar sunucudan gelir (POST /api/bench, op: damage | damagevs | damagetry; scaling.py). Burada sayı ya da kural üretilmez.
   Simülasyon build'in bir kopyasında çalışır; gerçek build'i yalnız "Build'e uygula" düğmesi, ctx.change ile (geri alınabilir) değiştirir. */
(() => {
  const K = () => window.Bench.kit;
  const PARTS = () => [['from', _('Hasarım nereden geliyor?')], ['limits', _('Hasarımı ne sınırlıyor?')], ['chains', _('Mekanik zincirlerim')], ['layers', _('Mevcut hasar çarpanlarım')], ['opps', _('Kullanmadığım hasar fırsatları')], ['steps', _('Öncelikli geliştirmeler')], ['maps', _('Harita mı, boss mu?')], ['sim', _('Simülasyon ve karşılaştırma')]];
  const STATE = () => ({ yes: ['high', _('İşliyor')], cond: ['maybe', _('Koşullu')], wait: ['maybe', _('Şartı yok')], no: ['none', _('İşlemiyor')], open: ['none', _('Doğrulanamadı')] });
  const LEVEL = { block: 'clash', need: 'maybe', info: 'none', idea: 'useful' };
  const WHERE = () => ({ boss: _('Farkı en çok boss\'ta'), clear: _('Harita temizlerken'), both: _('Boss\'ta da haritada da') });
  const tag = key => el('span', { className: 'ga-cls c-' + STATE()[key][0], textContent: STATE()[key][1] });
  const small = (text, className = '') => (text ? el('small', { className, textContent: text }) : null);
  const num = v => String(Math.round(v * 10) / 10);
  const span = v => (v[0] === v[2] ? num(v[1]) : `${num(v[0])} – ${num(v[2])}`);
  const signed = v => (SITE_LANG === 'en' ? `${v > 0 ? '+' : v < 0 ? '−' : ''}${num(Math.abs(v))}%` : `${v > 0 ? '+' : v < 0 ? '−' : ''}%${num(Math.abs(v))}`);
  const list = (rows, draw, tone) => el('ul', { className: 'ga-list' }, ...rows.map(r => el('li', { className: 'c-' + (typeof tone === 'function' ? tone(r) : tone || 'none') }, ...[draw(r)].flat().filter(Boolean))));

  const cache = new Map();
  function ask(ctx, body) {
    const key = JSON.stringify(body);
    if (!cache.has(key)) {
      if (cache.size > 60) cache.clear();
      cache.set(key, ctx.post(body).catch(error => { cache.delete(key); throw error; }));
    }
    return cache.get(key);
  }

  let scene = 'clear', target = null;           // hangi dövüş için bakılıyor (web/boss.js); target: denemenin düşmanı
  let shown = 'from', opened = '', versus = null, trial = [], owner = '';      // trial: denenen değişiklikler [{ text, work }]; yalnız bellekte durur
  function panel(ctx) {
    const { button } = K(), host = el('div', { className: 'dm' });
    const paint = () => put(host, el('div', { className: 'bo-scene' }, el('span', { textContent: _('Hangi dövüş için bakalım?') }), el('div', { className: 'wb-chips', role: 'group', ariaLabel: _('Dövüş') }, ...BenchBoss.SCENES().map(([key, text]) => button(text, () => { scene = key; paint(); }, 'wb-chip' + (key === scene ? ' on' : ''), { ariaPressed: String(key === scene) })))), scene === 'clear' ? general(ctx) : BenchBoss.panel(ctx, tools, scene));
    paint();
    return host;
  }
  const owned = ctx => { const id = ctx.build().id; if (owner !== id) { owner = id; trial = []; versus = null; opened = ''; } };
  function general(ctx) {
    const host = el('div', { className: 'dm' }), { note, button } = K();
    owned(ctx); target = null;
    const load = async () => {
      if (!host.childNodes.length) put(host, note(_('Hasar parçaları okunuyor…')));
      let got = null;
      try { got = await ask(ctx, { ...ctx.payload(), op: 'damage' }); } catch { /* aşağıda söylenir */ }
      if (!got) return put(host, el('div', { className: 'wb-row' }, note(_('Hasar analizi alınamadı.')), button(_('Tekrar dene'), load)));
      if (!got.main) return put(host, ...got.gates.map(g => K().gate(g, true)), note(_('Hasarı anlatabilmek için önce bir ana skill seç. Silah ve support ekledikçe burası kendiliğinden yenilenir.')), el('div', { className: 'wb-row' }, button(_('Skill\'lere git'), () => ctx.go('skills'), 'wb-btn gold')));
      paint(got);
    };
    const paint = got => {
      const body = el('div', { className: 'dm-body' }), bar = el('div', { className: 'wb-chips', role: 'group', ariaLabel: _('Hasar başlıkları') });
      const go = key => { shown = key; fill(); };
      const fill = () => {
        put(bar, ...PARTS().map(([key, text]) => button(text, () => go(key), 'wb-chip' + (key === shown ? ' on' : ''), { ariaPressed: String(key === shown) })));
        put(body, ...{ from, limits, chains, layers, opps, steps, maps, sim }[shown](ctx, got, go).filter(Boolean));
      };
      put(host, ...got.gates.map(g => K().gate(g, true)), head(ctx, got, go), bar, body, foot(got));
      fill();
    };
    load();
    return host;
  }

  /* ---------- üst özet ---------- */
  function head(ctx, got, go) {
    const { button, game, types, icon } = K(), lead = got.comps.find(c => c.id === got.main.lead) || got.comps[0], top = got.steps[0], all = new Set(got.comps.filter(c => c.main).flatMap(c => c.types));
    return el('header', { className: 'dm-head' }, icon(lead?.icon, 'wb-art'), el('div', {}, el('h2', {}, game(got.main.name)), all.size ? types([...all]) : null,
      top ? el('p', {}, el('b', { textContent: _('Önce buna bak: ') }), top.title) : el('p', { textContent: _('Metinden okuyabildiğimiz belirgin bir eksik yok. Bu, hasarının yüksek olduğu anlamına gelmez.') })), shown === 'steps' || !top ? null : button(_('Nedenini göster'), () => go('steps'), 'wb-btn small'));
  }
  // Neyin sayıya girmediği her zaman açıkta: burada DPS yoktur.
  function foot(got) {
    const { fold, note } = K();
    return el('div', { className: 'dm-foot' }, note(_('Buradaki sayılar vuruş başınadır; DPS değildir. Hiçbirine katılmayanlar: {0}.', got.never.join(', ').toLocaleLowerCase(SITE_LANG))), got.unknown.length ? note(_('Build\'inde eksik olan bilgi: {0}.', got.unknown.join(' · '))) : null,
      el('div', { className: 'expert' }, fold(_('Kullanılan kurallar ve kaynakları'), false, list(got.rules, r => [el('span', { textContent: r.text }), small(`${r.source} · ${r.state}`)], 'none'), note(_('Oyun verisi: Path of Building 2, {0}. Oyunda ölçülmedi.', got.version)))));
  }

  /* ---------- 1: parçalar ---------- */
  const KIND = c => (c.minion ? 'Minion' : c.kind === 'ailment' ? _('zamanla hasar') : c.totem ? 'Totem' : c.by ? _('support\'un tetiklediği') : c.use === 'triggered' ? _('tetiklenen') : c.kind === 'attack' ? 'Attack' : 'Spell');
  function result(c) {
    const r = c.calc, perSecond = c.dot && !c.hit;
    if (r.each !== undefined && r.each !== null) return el('p', { className: 'dm-num' }, el('b', { textContent: num(r.each) }), ' ', _('saniyede, bir tanesi (kaç tane birikeceği bilinmiyor)'));
    if (r.hit) return el('p', { className: 'dm-num' }, el('b', { textContent: span(r.hit) }), ' ', perSecond ? _('saniyede (düşman koruması hariç)') : _('normal vuruş (kritik ve düşman koruması hariç)'), r.crit ? small(_('Kritik vuruş {0}, kritik dahil ortalama {1}.', num(r.crit.hit), num(r.crit.mean))) : null, r.assume?.length ? small(_('Tahmin: {0}', r.assume.join(' '))) : null, r.top ? small(_('{0} koşullu satırın hepsi aynı anda işleseydi en çok {1}; bu garanti değil.', r.top.count, num(r.top.hit))) : null);
    return el('p', { className: 'dm-num none' }, el('b', { textContent: _('Sayı verilemiyor') }), ' ', _('Eksik bilgi: {0}', r.missing.join(' · ')));
  }
  // Dönüşüm sonrası hasar türlerinin payı: yazıyla birlikte çizgi.
  function shares(c) {
    const { types } = K(), rows = Object.entries(c.calc.types || {}), sum = rows.reduce((a, [, v]) => a + v, 0);
    if (rows.length < 2 || !sum) return c.types.length ? types(c.types) : null;
    return el('div', { className: 'dm-share', role: 'img', ariaLabel: rows.map(([k, v]) => `${k} ${Math.round(100 * v / sum)}%`).join(', ') }, el('div', { className: 'dm-bar' }, ...rows.map(([k, v]) => el('i', { className: 'd-' + k, style: `flex:${v / sum}` }))),
      el('div', { className: 'dm-keys' }, ...rows.map(([k, v]) => el('span', { className: 'd-' + k }, `${k} ${SITE_LANG === 'en' ? Math.round(100 * v / sum) + '%' : '%' + Math.round(100 * v / sum)}`))));
  }
  function from(ctx, got) {
    const { note, game, icon, line, fold } = K();
    const card = c => el('article', { className: 'dm-card' + (c.main ? '' : ' side') }, el('header', {}, icon(c.icon, 'wb-ico'), el('div', {}, el('h4', {}, game(c.name)), small(KIND(c) + (c.clear ? ' · ' + _('tek boss\'ta beklenmez') : '')))),
      shares(c), result(c), c.when ? el('div', { className: 'dm-when' }, el('p', {}, el('b', { textContent: c.when.how ? _('Nasıl vurulur? ') : _('Ne zaman? ') }), c.when.text), line(c.when.line)) : null, c.avail?.state === 'cond' && c.avail.why ? small(_('Koşullu: {0}', c.avail.why)) : null, c.lacks ? el('p', { className: 'bad', textContent: _('Şu silahı ister: {0}', c.lacks) }) : null,
      el('div', { className: 'expert' }, c.calc.steps.length ? fold(_('Hesabın adımları'), false, table(c.calc.steps)) : null, crits(c), fold(_('Parçanın kaydı'), false, table(c.facts))));
    const mine = got.comps.filter(c => c.main), rest = got.comps.filter(c => !c.main);
    return [note(_('Bir skill tek bir hasar vermez. Her kart ayrı bir hasar kaynağıdır; bir artış birine işleyip ötekine işlemeyebilir.')), el('div', { className: 'dm-cards' }, ...mine.map(card)), rest.length ? el('h3', { textContent: _('Öteki skill\'lerin') }) : null, rest.length ? el('div', { className: 'dm-cards' }, ...rest.map(card)) : null,
      got.off.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Hesaba katılmayan skill\'lerin') }), note(_('Build\'inde duruyorlar ama şu an kullanılamıyorlar: hasar vermez, zincir kurmaz, önerileri etkilemezler.')), list(got.off, x => [el('b', { lang: 'en', textContent: x.name }), small(x.why), line(x.line)], 'none')) : null,
      got.boss.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Boss hasarı neden farklı?') }), list(got.boss, x => el('span', { textContent: x }), 'useful')) : null];
  }
  const table = rows => el('dl', { className: 'dm-table' }, ...rows.flatMap(([a, b, c]) => [el('dt', { textContent: a }), el('dd', {}, String(b), c ? small(c) : null)]));
  const crits = c => (c.calc.crit ? el('p', { className: 'wb-note', textContent: _('Kritik: şans %{0}, bonus +%{1}. Kritik vuruş {2}; kritik dahil ortalama vuruş {3}.', num(c.calc.crit.chance), num(c.calc.crit.bonus), num(c.calc.crit.hit), num(c.calc.crit.mean)) }) : null);

  /* ---------- 2: sınırlar ---------- */
  const TAB = () => ({ gear: _('Ekipmana git'), skills: _('Skill\'lere git'), opps: _('Fırsatlara bak'), chains: _('Zincirlere bak'), layers: _('Çarpanlara bak'), versus: _('Karşılaştır'), sim: _('Simülasyonda dene'), tree: _('Ağaca git') });
  function goButton(ctx, go, x) {
    if (!x.go || !TAB()[x.go] || x.go === shown) return null;
    return K().button(TAB()[x.go], () => (['gear', 'skills', 'tree'].includes(x.go) ? ctx.go(x.go) : go(x.go === 'versus' ? 'sim' : x.go)), 'wb-btn small');
  }
  function limits(ctx, got, go) {
    const { note, line } = K(), have = got.limits.find(x => x.nums)?.nums;
    return [got.limits.length ? el('div', { className: 'dm-rows' }, ...got.limits.map(x => el('article', { className: 'dm-row c-' + LEVEL[x.level] }, el('h4', { textContent: x.title }), el('p', { textContent: x.text }), x.nums && x.nums === have ? weapon(have) : null, x.fix ? el('p', {}, el('b', { textContent: _('Ne yapabilirsin? ') }), x.fix) : null, el('div', { className: 'wb-row' }, goButton(ctx, go, x)))))
      : note(_('Metinden okuyabildiğimiz bir sınır yok.')),
      got.waste.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Ana skill\'ine işlemeyen hasar satırların') }), list(got.waste, r => [line(r.line), small(r.why)], 'none')) : null];
  }
  const weapon = n => { const most = Math.max(n.best, n.have[2]), bar = (text, v, cls) => el('div', { className: 'dm-meter ' + cls }, el('span', { textContent: text }), el('i', { style: `width:${Math.max(2, 100 * v / most)}%` }), el('b', { textContent: num(v) })); return el('div', { className: 'dm-meters' }, bar(_('Senin silahın'), n.have[1], 'mine'), bar(_('{0} tabanı', n.base), n.best, 'goal')); };

  /* ---------- 3: zincirler ---------- */
  function chains(ctx, got) {
    const { note, line, game, icon } = K(), c = got.chains;
    const flow = x => el('article', { className: 'dm-chain' }, el('ol', {}, ...x.steps.map(s => el('li', { className: s.kind === 'event' ? 'ev ' + (s.sure ? 'sure' : 'may') : 'pc' }, el('b', { lang: 'en', textContent: s.name }), s.kind === 'event' ? small(s.skips ? _('cooldown atlatır') : s.eats ? _('tüketilir') : s.sure ? _('metinde yazıyor') : _('garanti değil')) : null)), el('li', { className: 'out' }, el('b', { textContent: _('Hasar') }), small(x.deals.join(', ')))),
      el('div', { className: 'wb-row' }, tag(x.state), x.clear ? small(_('Ölen düşman ister')) : null), x.note ? el('p', { textContent: x.note }) : null, el('div', { className: 'expert' }, ...x.steps.filter(s => s.kind === 'event').map(s => el('div', {}, s.note ? small(`${s.name}: ${s.note}`) : null, line(s.line)))));
    const perks = (c.perks || []).filter(p => p.role === 'bypass' || p.role === 'open' || p.on);
    return [note(_('Bir parçanın yarattığı durumu başka bir parça kullanıyorsa zincir kurulur. Adı benzeyen değil, metni bağ kuran parçalar gösterilir.')), c.list.length ? el('div', { className: 'dm-rows' }, ...c.list.map(flow)) : note(_('Hasara giden bir zincir görünmüyor. Skill\'in kendi vuruşu dışında bir şey tetiklenmiyor.')),
      c.broken.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Kopuk zincirler') }), list(c.broken, x => [el('span', { textContent: x.text }), x.line ? line(x.line) : null], 'clash')) : null, perks.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Zorunlu olmayan kaynaklar') }), ...perks.map(p => el('div', { className: 'wb-perk' + (p.on ? ' on' : '') }, el('p', { textContent: (p.on ? '✓ ' : 'ℹ ') + p.text }), ...(p.notes || []).map(n => el('p', { className: 'wb-perknote', textContent: '• ' + n })), line(p.line)))) : null, c.contest.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Aynı durumu paylaşanlar') }), list(c.contest, x => el('span', { textContent: x }), 'maybe')) : null,
      c.spare.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Yaratıp kullanmadıkların') }), ...c.spare.map(x => el('div', { className: 'dm-spare' }, el('p', {}, game(x.from), ' → ', game(x.eventName), x.sure ? '' : ' ' + _('(garanti değil)')), ...x.use.map(u => el('div', { className: 'wb-idea' }, icon(u.card.img), el('div', {}, game(u.card.name), line([u.line[0], u.line[1], '']), u.eats ? small(_('Bu durumu tüketir.')) : null)))))) : null];
  }

  /* ---------- 4: çarpanlar ---------- */
  let part = '';
  function layers(ctx, got) {
    const { note, button, line, game } = K(), all = got.comps, box = el('div', { className: 'dm-rows' }), bar = el('div', { className: 'wb-chips', role: 'group', ariaLabel: _('Hasar parçası') });
    if (!all.some(c => c.id === part)) part = got.main.lead || all[0]?.id || '';
    const sum = l => (!l.sum ? null : el('p', { className: 'dm-sum' }, ...Object.entries(l.sum).map(([k, v]) => el('span', { className: 'd-' + k, textContent: `${k}: ${signed(v)}` })), l.more ? small(l.key === 'increased' ? _('koşullar sağlanırsa toplamına %{0} daha eklenir', num(l.more)) : '') : null));
    const row = r => el('li', { className: 'c-' + STATE()[r.state][0] }, line(r.line), el('small', {}, el('b', { textContent: STATE()[r.state][1] + ': ' }), r.why));
    const paint = () => {
      const c = all.find(x => x.id === part);
      put(bar, ...all.map(x => button(x.name, () => { part = x.id; paint(); }, 'wb-chip' + (x.id === part ? ' on' : ''), { ariaPressed: String(x.id === part), lang: 'en' })));
      put(box, ...(c ? c.layers : []).map(l => { const on = l.rows.filter(r => r.state !== 'no'), off = l.rows.filter(r => r.state === 'no'); return el('article', { className: 'dm-layer' }, el('header', {}, el('h4', { textContent: l.name }), sum(l)), el('p', { className: 'dm-say', textContent: l.say }), on.length ? el('ul', { className: 'ga-list' }, ...on.map(row)) : l.rows.length ? null : note(_('Bu katmanda satırın yok.')), off.length ? K().fold(_('Bu parçaya işlemeyenler ({0})', off.length), false, el('ul', { className: 'ga-list' }, ...off.map(row))) : null); }));
    };
    paint();
    return [note(_('Bir hasar parçası seç: hangi satırın ona işlediğini, hangi katmana girdiğini gör. Aynı katmandaki increased satırları toplanır; ayrı katmanlar birbirini çarpar.')), bar, box];
  }

  /* ---------- 5: fırsatlar ---------- */
  function opps(ctx, got) {
    const { note, icon, game, line, button } = K(), p = got.passives, NAME = K().SLOT();
    const card = o => el('article', { className: 'dm-row c-' + STATE()[o.state][0] }, el('div', { className: 'dm-opp' }, icon(o.card.img), el('div', {}, el('h4', {}, game(o.card.name)), el('div', { className: 'ks-tags' }, small(o.kind === 'support' ? 'Support' : _('Zincir halkası')), tag(o.state), small(WHERE()[o.where])))),
      ...o.how.map(x => el('p', { textContent: x })), line(o.line), o.gain ? el('p', {}, el('b', { textContent: _('Vuruşuna göreli katkısı: ') }), signed(o.gain)) : o.if ? el('p', {}, el('b', { textContent: _('Koşulu sağlanırsa: ') }), signed(o.if)) : null,
      o.on.length ? small(_('İşlediği parçalar: {0}', o.on.map(x => x.comp).join(', '))) : null, o.miss?.length ? small(_('İşlemediği parçalar: {0}', o.miss.join(', '))) : null, o.needs ? el('p', { className: 'dm-need' }, el('b', { textContent: _('Koşulu: ') }), o.needs) : null,
      o.cost.length ? el('p', { className: 'dm-cost' }, el('b', { textContent: _('Bedeli: ') }), o.cost.join(' ')) : null, small(o.over), el('div', { className: 'wb-row' }, button(_('Simülasyonda dene'), () => { trial = [o.kind === 'support' ? addSupport(ctx, got.main.gem, o.card.gem, '') : addSkill(ctx, o.card.gem)]; shown = 'sim'; ctx.repaint(); }, 'wb-btn small')));
    const say = rows => rows.map(g => g[1] || g[0]).join(', '), share = v => (v === null || v === undefined ? _('sayı verilemiyor') : v ? signed(v) : _('yok'));
    const parts = n => (n.points ? [[_('Hedefin kendi katkısı'), share(n.gain)], [_('Yoldaki pasiflerin katkısı'), share(n.road)], [_('Toplam'), n.whole ? _('{0}, puan başına {1}', signed(n.whole), signed(n.each)) : _('sayı verilemiyor')]] : [[_('Hedefin kendi katkısı'), share(n.gain)]]).flatMap(([a, b]) => [el('dt', { textContent: a }), el('dd', { textContent: b })]);
    const node = n => el('div', { className: 'wb-idea' }, K().nodeIcon(n.id, 34), el('div', {}, game(n.name), line([n.line[0], n.line[1], '']), small(n.points ? _('{0} puan (yoluyla) · {1}', n.points, n.layer) : n.layer), el('dl', { className: 'dm-table' }, ...parts(n)), n.state !== 'yes' ? small(n.why) : null,
      n.stop ? el('p', {}, el('b', { textContent: _('Daha verimli durak: ') }), _('{0}, {1} puanda {2} (puan başına {3}). Buradan sonraki puanlar daha az getiriyor.', n.stop.name, n.stop.points, signed(n.stop.whole), signed(n.stop.each))) : null, n.alt ? small(_('Başka yol: {0} puanla {1} (puan başına {2}).', n.alt.points, signed(n.alt.whole), signed(n.alt.each))) : null,
      n.idle.length ? el('div', {}, small(_('Bu skill\'e işlemeyen satırlar:')), ...n.idle.map(x => el('div', {}, line(x.line), small(x.why)))) : null, n.guard.length ? small(_('Savunma getirisi: {0}', say(n.guard))) : null, n.fuel.length ? small(_('Kaynak getirisi: {0}', say(n.fuel))) : null),
      button(_('Dene'), async () => { await ctx.loadTree(); const c = addNode(ctx, n.id); if (c) { trial = [c]; shown = 'sim'; ctx.repaint(); } }, 'wb-btn small'));
    return [note(_('Yalnız bu skill\'in gerçek parçalarına işleyen ya da metninde bağ kuran parçalar. Sıra bir güç sırası değildir; yüzde, yalnız o vuruşun ortalamasına göredir.')), got.opps.length ? el('div', { className: 'dm-cards' }, ...got.opps.map(card)) : note(_('Metinden uyduğunu söyleyebileceğimiz yeni bir fırsat bulamadık.')),
      el('section', { className: 'wb-box' }, el('h3', { textContent: _('Pasif puanlar') }), p.cls ? note(p.taken ? _('{0} pasif aldın; {1} tanesi bu hasarın bir parçasına işliyor.', p.taken, p.damage) : _('Henüz pasif almadın.')) : note(_('Yolu ölçmek için sol panelden sınıfını seç.')), p.idle.length ? el('p', {}, el('b', { textContent: _('Hasar yazıp bu skill\'e işlemeyenler: ') }), p.idle.map(x => x.name || x).join(', ')) : null, ...p.next.map(node)),
      got.gear.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Rare eşyada arayacağın satırlar') }), note(_('Örnek hedeftir, elindeki eşya değildir. Life ve dirençlerini de Ekipman sekmesindeki Rare rehberinden dengele.')), el('div', { className: 'dm-gear' }, ...got.gear.map(g => el('div', {}, el('h4', { textContent: NAME[g.slot] || NAME[g.slot + '1'] || g.slot }), list(g.rows, r => [el('span', { lang: 'en', textContent: r.line }), small(r.layer)], 'useful')))), button(_('Ekipmana git'), () => ctx.go('gear'), 'wb-btn small')) : null];
  }

  /* ---------- 6: öncelik ---------- */
  function steps(ctx, got, go) {
    const { note } = K();
    return [note(_('Sıra bir puan değildir: önce çalışmayan ya da tabanı tutan şey, sonra eksik halka, sonra yeni çarpan, en son pasifler. Fiyat bilmiyoruz.')), got.steps.length ? el('ol', { className: 'dm-steps' }, ...got.steps.map(x => el('li', { className: 'c-' + LEVEL[x.level] }, el('h4', { textContent: x.title }), el('p', { textContent: x.why }), el('div', { className: 'wb-row' }, goButton(ctx, go, x))))) : note(_('Şimdilik önerecek belirgin bir adım yok.')),
    ];
  }

  // Haritada ne çalışıyor: Boss analizinin aynı satır tablosu (tek kaynak boss.py).
  function maps(ctx) {
    const { note } = K(), host = el('div', { className: 'dm-body' }, note(_('Okunuyor…')));
    ask(ctx, { ...ctx.payload(), op: 'boss', scene: 'clear' }).then(r => put(host, note(_('Build\'indeki satırların haritada ve tek hedefte ne işe yaradığı. Boss için ayrıntılı bakmak istersen yukarıdan "Boss hasarı"nı seç.')), r.mechs?.length ? BenchBoss.mechRows(r.mechs) : note(_('Haritada ve boss\'ta farklı çalışan bir satır görünmüyor.'))), () => put(host, note(_('Boss analizi alınamadı.'))));
    return [host];
  }

  /* ---------- 7: simülasyon ---------- */
  // Her değişiklik build'in kopyasında çalışan tek bir işlevdir; aynısı "uygula" denince gerçek build'e uygulanır.
  const nameOf = id => K().gemName(id);
  const addSupport = (ctx, gem, id, out) => ({ text: out ? _('{0}: {1} yerine {2}', nameOf(gem), nameOf(out), nameOf(id)) : _('{0}: {1} tak', nameOf(gem), nameOf(id)), work: b => { const s = b.skills.find(x => x.gem === gem); if (!s) return; s.supports = s.supports.filter(x => x !== out && x !== id); if (s.supports.length < 5) s.supports.push(id); }, check: b => { const s = b.skills.find(x => x.gem === gem); return s ? ctx.blocked(gem, id, b.skills.map(x => (x.gem === gem ? { ...x, supports: x.supports.filter(y => y !== out) } : x))) : _('Bu skill\'i eşya veriyor; support yuvası oyunda ayrıca bakılmalı.'); } });
  const addSkill = (ctx, id, level) => ({ text: _('{0} ekle', nameOf(id)), work: b => { if (!b.skills.some(s => s.gem === id)) b.skills.push({ gem: id, role: '', supports: [], ...(level && { level }) }); }, check: b => (b.skills.some(s => s.gem === id) ? _('Bu skill zaten build\'inde. Aynı gem bir kez takılır.') : '') });
  function addNode(ctx, id) {
    const way = ctx.path(id);
    if (!way?.length) return null;
    return { text: _('{0} al ({1} puan)', ctx.nodeName(id), way.length), work: b => { b.nodes = [...new Set([...b.nodes, ...way])]; }, check: () => '' };
  }
  const addMod = (ctx, slot, text) => ({ text: `${K().SLOT()[slot]}: ${text}`, check: () => '', work: x => { const old = x.slots[slot], src = old ? ctx.linesOf(old) : null; x.slots[slot] = { ...(old || {}), name: old?.name || _('Örnek Rare'), base: src?.base || old?.base || '', type: src?.type || old?.type || '', rarity: old?.rarity || 'Rare', lines: [...(src?.lines || []), text] }; } });
  const wearItem = (slot, item) => ({ text: `${K().SLOT()[slot]}: ${item.name || item.base}`, work: x => { x.slots[slot] = item; }, check: () => '' });
  // Sunucunun önerisindeki değişiklik tarifi (act) -> deneme. Uygulanamayan tarif null döner, düğmesi çizilmez.
  function change(ctx, a) {
    const own = ctx.build().skills.find(s => s.gem === a.gem);
    if (a.do === 'support') return own ? addSupport(ctx, a.gem, a.in, a.out || '') : null;
    if (a.do === 'unplug') return own?.supports.includes(a.out) ? { text: _('{0}: {1} çıksın', nameOf(a.gem), nameOf(a.out)), check: () => '', work: b => { const s = b.skills.find(x => x.gem === a.gem); if (s) s.supports = s.supports.filter(x => x !== a.out); } } : null;
    if (a.do === 'skill') return addSkill(ctx, a.gem, a.level);
    if (a.do === 'nodes') return { text: _('{0} pasif puan', a.nodes.length), check: () => '', work: b => { b.nodes = [...new Set([...b.nodes, ...a.nodes])]; } };
    if (a.do === 'item') return wearItem(a.slot, { name: a.name });
    return a.do === 'mod' ? addMod(ctx, a.slot, a.line) : null;
  }
  const tryIt = (ctx, rows) => { owned(ctx); trial = rows; shown = 'sim'; ctx.repaint(); };
  const tools = { ask, num, signed, small, list, change, tryIt, sim: (ctx, got, foe) => { owned(ctx); target = foe; return sim(ctx, got); } };
  function draft(ctx) { const b = JSON.parse(JSON.stringify(ctx.build())); for (const x of trial) x.work(b); return ctx.clean(b); }

  function sim(ctx, got) {
    const { note, button, fold } = K(), out = el('div', { className: 'dm-out', role: 'status' }), said = el('p', { className: 'wb-note bad', role: 'status' }), queue = el('div', { className: 'dm-queue' });
    const add = c => { const why = c ? c.check(draft(ctx)) : _('Önce listeden bir şey seç.'); said.textContent = why || ''; if (why) return; trial.push(c); run(); };
    let turn = 0;
    const run = async () => {
      const mine = ++turn;
      put(queue, ...trial.map((x, i) => el('div', { className: 'dm-try' }, el('span', { textContent: x.text }), button('✕', () => { trial.splice(i, 1); run(); }, 'wb-x', { ariaLabel: _('Bu değişikliği çıkar') }))));
      if (!trial.length) return put(out, note(_('Yukarıdan bir değişiklik seç. Build\'in değişmez; yalnız ne olacağını görürsün.')));
      put(out, note(_('Hesaplanıyor…')));
      let r = null;
      try { r = await ask(ctx, { ...(target ? { op: 'bosstry', scene: target.scene, foe: target.foe } : { op: 'damagetry' }), lang: SITE_LANG, before: ctx.payload(ctx.clean(JSON.parse(JSON.stringify(ctx.build())))), after: ctx.payload(draft(ctx)) }); } catch { /* aşağıda söylenir */ }
      if (mine !== turn) return;
      if (!r) return put(out, el('div', { className: 'wb-row' }, note(_('Simülasyon alınamadı.')), button(_('Tekrar dene'), run)));
      put(out, ...(target && r.foe ? target.view(r.foe) : []), ...trialView(r), el('div', { className: 'wb-row dm-acts' }, button(_('Build\'e uygula'), () => { const works = trial.map(x => x.work); trial = []; ctx.change(b => works.forEach(w => w(b))); }, 'wb-btn gold'), button(_('Vazgeç'), () => { trial = []; run(); }, 'wb-btn'), small(_('Uyguladıktan sonra üstteki "Geri al" ile dönebilirsin.'))));
    };
    run();
    return [el('section', { className: 'wb-box' }, el('h3', { textContent: _('Ya şöyle olsa?') }), note(_('Değişiklikler build\'inin bir kopyasında denenir. Sen "Build\'e uygula" demeden hiçbir şey kaydedilmez.')), makers(ctx, got, add), said, queue, out), versusBox(ctx, got)];
  }
  const pick = (label, rows, value = '') => el('select', { ariaLabel: label }, el('option', { value: '', textContent: label }), ...rows.map(([v, text]) => el('option', { value: v, textContent: text, selected: v === value })));
  const typing = (list, extra) => { const box = el('input', { type: 'text', autocomplete: 'off', ...extra }); box.setAttribute('list', list); return box; };      // list özelliği salt okunurdur
  function makers(ctx, got, add) {
    const { button, SLOT, note } = K(), b = ctx.build(), own = b.skills, field = el('div', { className: 'dm-form' }), names = SLOT();
    const KINDS = [['support', _('Support değiştir')], ['weapon', _('Silah değiştir')], ['off', _('Yan el / ok kılıfı')], ['quality', _('Silah kalitesi')], ['level', _('Gem seviyesi')], ['mod', _('Rare mod ekle')], ['skill', _('Yeni skill')], ['node', _('Pasif ya da Keystone')]];
    let kind = '';
    const bar = el('div', { className: 'wb-chips', role: 'group', ariaLabel: _('Ne değişsin?') });
    const typed = (label, rows, id) => { const box = typing(id, { placeholder: label, ariaLabel: label }); return [box, el('datalist', { id }, ...rows.map(r => el('option', { value: r })))]; };
    const forms = {
      support: () => {
        if (!own.length) return [note(_('Önce gem olarak takılı bir skill gerekli.'))];
        const skill = pick(_('Hangi skill?'), own.map(s => [s.gem, nameOf(s.gem)]), own.some(s => s.gem === got.main.gem) ? got.main.gem : own[0].gem), rest = el('div', { className: 'dm-form' });
        const load = async () => {
          const s = own.find(x => x.gem === skill.value);
          if (!s) return put(rest);
          put(rest, note(_('Okunuyor…')));
          let g = null; try { g = await getGem(s.gem); } catch { return put(rest, note(_('Support listesi alınamadı.'))); }
          const ids = new Map(g.supports.map(x => x.id || x).filter(id => byId.get(id)).map(id => [byId.get(id).name, id])), out = pick(_('Hiçbirini çıkarma'), s.supports.map(id => [id, _('{0} çıksın', nameOf(id))])), [into, data] = typed(_('Takılacak support'), [...ids.keys()].sort(), 'dm-sup');
          put(rest, out, into, data, button(_('Dene'), () => add(ids.has(into.value) ? addSupport(ctx, s.gem, ids.get(into.value), out.value) : null), 'wb-btn small gold'));
        };
        skill.onchange = load; load();
        return [skill, rest];
      },
      weapon: () => {
        const now = ctx.typeOf(b.slots.main), rows = ctx.weapons().filter(w => (!now || w.type === now) && (!b.char.level || (w.level || 0) <= b.char.level)), ids = new Map(rows.map(w => [w.name, w])), [into, data] = typed(_('Silah ya da taban adı'), [], 'dm-weapon'), hidden = el('small', {});
        // Uymayan silahlar önerilmez; adı elle yazılırsa deneme nedenini kırmızı uyarıyla söyler.
        const list_ = bad => { const fit = rows.filter(w => bad[(w.unique ? 'unique:' : 'base:') + w.name] !== 'blocked'); put(data, ...fit.map(w => el('option', { value: w.name }))); hidden.textContent = rows.length > fit.length ? ' ' + _('{0} tanesi build\'inle çalışmadığı için gizli', rows.length - fit.length) + '.' : ''; };
        ask(ctx, { ...ctx.payload(), op: 'gates', slot: 'main' }).then(r => list_(r?.rows || {}), () => { hidden.textContent = ' ' + _('Uyumluluk denetlenemedi.'); });
        return [into, data, button(_('Dene'), () => { const w = ids.get(into.value); add(w ? { text: _('Ana el: {0}', w.name), work: x => { x.slots.main = w.unique ? { name: w.name } : { name: '', base: w.name }; }, check: () => '' } : null); }, 'wb-btn small gold'), small(now ? _('Yalnız {0} türü ve seviyenin yettikleri listelenir. Taban eşya modsuz hesaplanır.', now) : _('Taban eşya modsuz hesaplanır.')), hidden];
      },
      off: () => {
        const rows = ctx.offhands().filter(w => !b.char.level || (w.level || 0) <= b.char.level), ids = new Map(rows.map(w => [w.name, w])), [into, data] = typed(_('Yan el eşyası ya da taban adı'), [], 'dm-off');
        ask(ctx, { ...ctx.payload(), op: 'gates', slot: 'off' }).then(r => put(data, ...rows.filter(w => r?.rows?.[(w.unique ? 'unique:' : 'base:') + w.name] !== 'blocked').map(w => el('option', { value: w.name })))).catch(() => put(data, ...rows.map(w => el('option', { value: w.name }))));
        return [into, data, button(_('Dene'), () => { const w = ids.get(into.value); add(w ? wearItem('off', w.unique ? { name: w.name } : { name: '', base: w.name }) : null); }, 'wb-btn small gold')];
      },
      quality: () => {
        const item = b.slots.main;
        if (!item) return [note(_('Önce bir silah seç.'))];
        if (item.damage) return [note(_('Yapıştırdığın silahın sayıları oyundan gelir; kalitesi zaten içindedir.'))];
        const n = el('input', { type: 'number', min: 0, max: 40, placeholder: '%', value: item.quality || '', ariaLabel: _('Silahın kalitesi (%)') });
        return [n, button(_('Dene'), () => { const v = Math.round(Number(n.value)); add(n.value !== '' && v >= 0 && v <= 40 ? { text: _('Silah kalitesi: %{0}', v), check: () => '', work: x => { if (x.slots.main) x.slots.main = { ...x.slots.main, quality: v }; } } : { check: () => _('0 ile 40 arasında bir sayı yaz.') }); }, 'wb-btn small gold'), small(_('Kalite silahın yalnız Physical tabanını büyütür. Gem kalitesinin etkisi verimizde yok.'))];
      },
      level: () => {
        if (!own.length) return [note(_('Önce gem olarak takılı bir skill gerekli.'))];
        const skill = pick(_('Hangi skill?'), own.map(s => [s.gem, nameOf(s.gem)]), own.some(s => s.gem === got.main.gem) ? got.main.gem : own[0].gem), n = el('input', { type: 'number', min: 1, max: 40, ariaLabel: _('Yeni gem seviyesi'), placeholder: _('Seviye') });
        return [skill, n, button(_('Dene'), () => { const v = Math.round(Number(n.value)), id = skill.value; add(id && v >= 1 && v <= 40 ? { text: _('{0}: seviye {1}', nameOf(id), v), work: x => { const s = x.skills.find(y => y.gem === id); if (s) s.level = v; }, check: () => '' } : null); }, 'wb-btn small gold')];
      },
      mod: () => {
        const slots = got.gear.map(g => g.slot).flatMap(s => (s === 'ring' ? ['ring1', 'ring2'] : [s])), slot = pick(_('Hangi yuva?'), slots.map(s => [s, names[s]])), rest = el('div', { className: 'dm-form' });
        slot.onchange = () => {
          const s = slot.value, item = b.slots[s], rows = got.gear.find(g => g.slot === D2(s))?.rows || [];
          if (!s) return put(rest);
          if (s === 'main' && !item) return put(rest, note(_('Önce bir silah seç.')));
          if (s === 'main' && item.damage) return put(rest, note(_('Yapıştırdığın silahın sayıları oyundan geldiği için üstüne mod ekleyemiyoruz.')));
          const mod = pick(_('Hangi mod?'), rows.map((r, i) => [String(i), r.line])), values = el('span', { className: 'dm-values' });
          mod.onchange = () => put(values, ...(rows[mod.value]?.line.match(/#/g) || []).map(() => el('input', { type: 'number', min: 0, step: 'any', ariaLabel: _('Mod değeri'), placeholder: '#' })));
          put(rest, mod, values, button(_('Dene'), () => {
            const nums = [...values.querySelectorAll('input')].map(x => x.value), row = rows[mod.value];
            if (!row || !nums.length || nums.some(x => x === '' || !(Number(x) >= 0))) return add(null);
            let i = 0; const text = row.line.replace(/#/g, () => nums[i++]);
            add(addMod(ctx, s, text));
          }, 'wb-btn small gold'), small(_('Değeri sen yazıyorsun; oyunda çıkabilecek aralığı Ekipman sekmesindeki Rare rehberinde görürsün.')));
        };
        return slots.length ? [slot, rest] : [note(_('Bu skill için eşya modu listesi çıkaramadık.'))];
      },
      skill: () => { const ids = new Map(ctx.skills().map(g => [g.name, g.id])), [into, data] = typed(_('Skill adı'), [...ids.keys()].sort(), 'dm-skill'); return [into, data, button(_('Dene'), () => add(ids.has(into.value) ? addSkill(ctx, ids.get(into.value)) : null), 'wb-btn small gold')]; },
      node: () => {
        const rest = el('div', { className: 'dm-form' }, note(_('Okunuyor…')));
        if (!b.char.cls) return [note(_('Yolu ölçmek için sol panelden sınıfını seç.'))];
        ctx.loadTree().then(() => { const ids = new Map(ctx.nodes()), [into, data] = typed(_('Notable ya da Keystone adı'), [...ids.keys()].sort(), 'dm-node'); put(rest, into, data, button(_('Dene'), () => { const id = ids.get(into.value), c = id && addNode(ctx, id); add(id && !c ? { check: () => _('Buradan ulaşılamıyor.') } : c); }, 'wb-btn small gold')); }, () => put(rest, note(_('Ağaç verisi alınamadı.'))));
        return [rest];
      },
    };
    const paint = () => { put(bar, ...KINDS.map(([key, text]) => button(text, () => { kind = kind === key ? '' : key; paint(); }, 'wb-chip' + (kind === key ? ' on' : ''), { ariaPressed: String(kind === key) }))); put(field, ...(kind ? forms[kind]() : [])); };
    paint();
    return el('div', { className: 'dm-make' }, bar, field);
  }
  const D2 = slot => slot.replace(/^ring\d$/, 'ring');

  function trialView(r) {
    const moved = r.parts.filter(p => p.change !== 'same');
    const { note, types, line } = K(), WAY = () => ({ new: ['high', _('Yeni parça')], gone: ['clash', _('Artık yok')], idle: ['clash', _('Artık tetiklenmiyor')], same: ['none', _('Değişmedi')], changed: ['useful', _('Değişti')] });
    const row = p => {
      const still = p.change === 'changed' && !p.ratio && p.before && p.after && span(p.before) === span(p.after);
      const arrow = still || p.change === 'idle' ? '' : p.before && p.after ? `${span(p.before)} → ${span(p.after)}` : p.each?.[0] != null && p.each?.[1] != null ? _('saniyede {0} → {1}', num(p.each[0]), num(p.each[1])) : '';
      return el('article', { className: 'dm-row c-' + (p.ratio > 0 ? 'high' : p.ratio < 0 ? 'clash' : WAY()[p.change][0]) }, el('header', { className: 'dm-line' }, el('h4', { lang: 'en', textContent: p.name }), el('b', { textContent: p.ratio ? signed(p.ratio) : still ? _('Vuruş aynı') : WAY()[p.change][1] })), arrow ? el('p', { textContent: arrow }) : null,
        p.was && p.was.join() !== p.types.join() ? el('p', {}, el('b', { textContent: _('Hasar türü: ') }), types(p.was), ' → ', types(p.types)) : null, small(p.why),
        p.base?.[0] && p.base[1] && span(p.base[0]) !== span(p.base[1]) ? el('p', {}, el('b', { textContent: _('Taban: ') }), `${span(p.base[0])} → ${span(p.base[1])}`) : null,
        p.layers?.length ? K().fold(_('Değişen satırlar ({0})', p.layers.reduce((n, l) => n + l.in.length + l.out.length, 0)), moved.length === 1, ...p.layers.map(l => el('div', { className: 'dm-moved' }, el('h4', { textContent: l.layer }), list([...l.in.map(x => ['+', x]), ...l.out.map(x => ['−', x])], ([s, x]) => [el('span', {}, el('b', { textContent: s + ' ' }), ...K().rich(x.line[1] || x.line[0])), small(`${x.line[2]} · ${STATE()[x.state][1]}`)], ([s, x]) => (s === '+' ? (x.down ? 'clash' : STATE()[x.state][0]) : x.down ? 'high' : 'clash'))))) : null);
    };
    const still = r.parts.filter(p => p.change === 'same'), sec = (title, rows, draw, tone) => (rows?.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: title }), list(rows, draw, tone)) : null), said = x => [el('span', { textContent: x.text || x.name || x }), x.line ? line(x.line) : null, small(x.note)];
    const plain = x => el('span', { textContent: x }), h = r.heads, sure = r.parts.some(p => p.ratio);
    return [...r.gates.map(g => K().gate(g, true)), r.invalid ? el('p', { className: 'wb-gatesay', textContent: r.invalid }) : null, el('div', { className: 'dm-rows' }, ...moved.map(row)), moved.length || r.invalid ? null : note(_('Hasar parçalarının hiçbiri değişmiyor.')), still.length && moved.length ? note(_('Değişmeyen parçalar: {0}', still.map(p => p.name).join(', '))) : null, sure ? note(_('Yüzdeler, o parçanın tek isabetinin ortalamasına göredir. Vuruş sıklığı ve düşman koruması katılmaz.')) : null,
      ...r.arms.map(w => el('section', { className: 'wb-box' }, el('h3', { textContent: w.slot }), el('p', { lang: 'en', textContent: `${w.from || '–'} → ${w.to || '–'}` }), w.rows.length ? table(w.rows.map(([k, u, v]) => [k, `${u ?? '–'} → ${v ?? '–'}`])) : null)),
      sec(_('Kazanılan zincirler'), r.chains.gained, plain, 'high'), sec(_('Kopan zincirler'), [...r.chains.lost, ...r.chains.broken], plain, 'clash'), sec(_('Yeni etkiler (iyi ya da kötü)'), h.gains, said, 'useful'), sec(_('Kaybedilen mekanikler'), [...h.direct, ...h.chain], said, 'clash'), sec(_('Çelişkiler'), r.conflicts, said, 'clash'),
      sec(_('Bedel değişimi'), r.costs, c => el('span', { textContent: `${c.name}: ${c.from ?? '?'} → ${c.to ?? '?'} ${c.unit === 'both' ? 'Mana + Life' : c.unit}` }), 'maybe'), sec(_('Yeni bedeller'), h.toll, x => [small(x.by), line(x.line)], 'maybe'), sec(_('Kalkan bedeller'), h.relief, x => [small(x.by), line(x.line)], 'high'),
      sec(_('Yeni gereksinimler'), h.needs, said, 'maybe'), sec(_('Hafifleyen gereksinimler'), h.eased, said, 'high'), sec(_('Kesin olmayan etkiler'), r.unsure, plain, 'none'), sec(_('Hesap için eksik olanlar'), r.missing, plain, 'none')].filter(Boolean);
  }

  /* ---------- iki support yan yana ---------- */
  function versusBox(ctx, got) {
    const { note, button } = K(), own = ctx.build().skills.find(s => s.gem === got.main.gem);
    const host = el('section', { className: 'wb-box' }, el('h3', { textContent: _('İki support\'u karşılaştır') })), body = el('div', { className: 'dm-form' }), out = el('div', { className: 'dm-out', role: 'status' });
    host.append(note(_('Tooltip\'te yüksek görünen her zaman daha iyi değildir. Hangisinin hangi parçaya, ne biçimde işlediğine bak.')), body, out);
    if (!own) { put(body, note(_('Bu skill\'i eşya veriyor; support yuvası oyunda ayrıca bakılmalı.'))); return host; }
    put(body, note(_('Okunuyor…')));
    getGem(own.gem).then(g => {
      const ids = new Map(g.supports.map(x => x.id || x).filter(id => byId.get(id)).map(id => [byId.get(id).name, id])), data = el('datalist', { id: 'dm-vs' }, ...[...ids.keys()].sort().map(r => el('option', { value: r })));
      const box = (label, value) => typing('dm-vs', { placeholder: label, ariaLabel: label, value });
      const a = box(_('Birinci support'), versus?.[0] || got.supports[0]?.name || ''), b = box(_('İkinci support'), versus?.[1] || '');
      const run = async () => {
        if (!ids.has(a.value) || !ids.has(b.value) || a.value === b.value) return put(out, note(_('Listeden iki farklı support seç.')));
        versus = [a.value, b.value];
        put(out, note(_('Karşılaştırılıyor…')));
        try { put(out, ...versusView(await ask(ctx, { ...ctx.payload(), op: 'damagevs', pick: own.gem, supports: [ids.get(a.value), ids.get(b.value)] }))); } catch { put(out, note(_('Karşılaştırma alınamadı.'))); }
      };
      put(body, a, b, data, button(_('Karşılaştır'), run, 'wb-btn small gold'));
      if (versus) run();
    }, () => put(body, note(_('Support listesi alınamadı.'))));
    return host;
  }
  function versusView(r) {
    const { note, line, game, icon } = K();
    if (r.error) return [note(_('Karşılaştırma alınamadı.'))];
    const effect = p => { const on = p.rows.filter(x => x.state !== 'no'); return el('div', { className: 'dm-moved' }, el('h4', { lang: 'en', textContent: p.comp }), p.gain ? el('p', {}, el('b', { textContent: signed(p.gain) }), ' ', _('bu parçanın vuruşuna')) : null,
      p.area ? el('p', { textContent: _('Alan {0}, yarıçap {1}', signed(p.area.area), signed(p.area.radius)) + (p.area.from ? ' (' + _('{0} m → {1} m', p.area.from, p.area.to) + ')' : '') }) : null, on.length ? list(on, x => el('span', {}, x.layer + ' · ' + STATE()[x.state][1]), x => STATE()[x.state][0]) : small(p.rows[0]?.why || _('Bu parçaya işleyen bir satırı yok.')), el('div', { className: 'expert' }, ...p.rows.map(x => small(x.why)))); };
    const side = s => el('div', { className: 'dm-card' }, el('header', {}, icon(s.card?.img, 'wb-ico'), el('h4', {}, game(s.name))), s.fits ? null : el('p', { className: 'bad', textContent: _('Oyun verisinde bu skill\'e takılabilir görünmüyor.') }), ...s.lines.map(x => line([x[0], x[1], ''])), ...s.say.map(x => el('p', { textContent: x })), ...s.parts.map(effect),
      el('p', {}, el('b', { textContent: _('Bedeli: ') }), s.cost != null && r.costNow != null ? _('{0} → {1} {2}', r.costNow, s.cost, s.costBy === 'both' ? 'Mana + Life' : s.costBy) : s.times ? _('%{0} çarpan (gem seviyesi bilinmediği için sayı yok)', s.times) : _('bilinmiyor')), s.conds.length ? el('div', {}, small(_('Koşullu satırları:')), ...s.conds.map(x => line([x[0], x[1], '']))) : null);
    return [el('div', { className: 'dm-cards two' }, ...r.sides.map(side)), el('section', { className: 'wb-box' }, el('h3', { textContent: _('Sonuç') }), list(r.end, x => el('span', { textContent: x }), 'useful'))];
  }

  /* ---------- Çözümleyici: aynı motorun kısa özeti ---------- */
  function report(ctx, host) {
    const { note } = K();
    put(host, note(_('Hasar parçaları okunuyor…')));
    ask(ctx, { ...ctx.payload(), op: 'damage' }).then(got => {
      if (!got.main) return put(host);
      put(host, el('section', { className: 'wb-box dm' }, el('h3', { textContent: _('Hasar nereden geliyor, ne sınırlıyor?') }), ...from(ctx, got).slice(1, 2), got.limits.length ? el('h4', { textContent: _('Sınırlayanlar') }) : null, list(got.limits.slice(0, 4), x => [el('b', { textContent: x.title }), small(x.text)], x => LEVEL[x.level]),
        got.chains.list.length ? el('p', {}, el('b', { textContent: _('Zincirler: ') }), got.chains.list.map(x => x.steps.map(s => s.name).join(' → ')).join(' · ')) : null, note(_('Bu parçalar Exilepedia\'nın oyun verisinden okuduklarıdır; Path of Building sonucu değildir. Denemek için build\'i Atölye\'ye gönder.'))));
    }, () => put(host, note(_('Hasar analizi alınamadı.'))));
  }
  window.BenchDamage = { panel, report, scene: () => scene, look: key => { scene = key; BenchBoss.open(); } };
})();
