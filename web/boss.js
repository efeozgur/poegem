/* Boss Hasarı ve tek hedef analizi: Atölye > Hasar sekmesinin "Rare düşman" ve "Boss hasarı" senaryoları.
   Cevaplar sunucudan gelir (POST /api/bench, op: boss | bossgear | bosstry; boss.py). Burada sayı ya da kural üretilmez.
   Deneme ve uygulama Hasar Danışmanı'nın simülasyonudur (web/damage.js); gerçek build'i yalnız oradaki "Build'e uygula" değiştirir. */
(() => {
  const K = () => window.Bench.kit;
  let T = null;                                     // damage.js'in ortak araçları: ask, num, signed, small, list, tryIt, sim …
  const SCENES = () => [['clear', _('Harita temizleme')], ['rare', _('Rare düşman')], ['boss', _('Boss hasarı')]];
  const PARTS = () => [['why', _('Hasarını sınırlayanlar')], ['skills', _('Skill kombinasyonları')], ['supports', _('Support\'lar')], ['maps', _('Harita mı, boss mu?')], ['gear', _('Eşya')], ['tree', _('Pasif puanlar')], ['sim', _('Simülasyon')]];
  const WORTH = () => ({ good: ['high', _('Çalışır')], part: ['maybe', _('Sınırlı')], none: ['clash', _('Karşılığı yok')] });
  const CONF = () => ({ calc: ['high', _('Doğrulanmış hesap')], about: ['maybe', _('Varsayımlı tahmin')], cond: ['useful', _('Koşullu')], clash: ['clash', _('Uyumsuz')], open: ['none', _('Hesaplanamıyor')] });
  const mark = ([cls, text]) => el('span', { className: 'ga-cls c-' + cls, textContent: text });
  const foes = {};                                  // senaryo -> düşman profili; yalnız bellekte durur, build'e yazılmaz
  let part = 'why', owner = '', shownGear = '', gearRows = null;

  const profile = scene => foes[scene] || {};
  function panel(ctx, tools, scene) {
    T = tools;
    const host = el('div', { className: 'dm bo' }), { note, button } = K();
    if (owner !== ctx.build().id) { owner = ctx.build().id; shownGear = ''; gearRows = null; }
    const load = async () => {
      if (!host.childNodes.length) put(host, note(_('Boss\'a karşı hasarın okunuyor…')));
      let got = null;
      try { got = await T.ask(ctx, { ...ctx.payload(), op: 'boss', scene, foe: profile(scene) }); } catch { /* aşağıda söylenir */ }
      if (!got) return put(host, el('div', { className: 'wb-row' }, note(_('Boss analizi alınamadı.')), button(_('Tekrar dene'), load)));
      if (got.stop) return put(host, ...got.gates.map(g => K().gate(g, true)), el('p', { className: got.main ? 'wb-gatesay' : 'wb-note', textContent: got.stop }), el('div', { className: 'wb-row' }, button(_('Skill\'lere git'), () => ctx.go('skills'), 'wb-btn gold')));
      const body = el('div', { className: 'dm-body' }), bar = el('div', { className: 'wb-chips', role: 'group', ariaLabel: _('Boss analizi başlıkları') });
      const go = key => { part = key; fill(); };
      const fill = () => {
        put(bar, ...PARTS().map(([key, text]) => button(text, () => go(key), 'wb-chip' + (key === part ? ' on' : ''), { ariaPressed: String(key === part) })));
        put(body, ...[].concat({ why, skills, supports, maps, gear, tree, sim }[part](ctx, got, go, load)).filter(Boolean));
      };
      put(host, ...got.gates.map(g => K().gate(g, true)), head(ctx, got, scene, load), bar, body, el('div', { className: 'dm-foot' }, K().fold(_('Bu hesapta olmayanlar'), false, T.list(got.unknown, x => el('span', { textContent: x }), 'none'))));
      fill();
    };
    load();
    return host;
  }
  // "Simülasyonda dene": önerinin tarif ettiği değişiklik. Yeri olmayan ya da gereği kalmayan öneride düğme çıkmaz.
  function tryButton(ctx, act, text = _('Simülasyonda dene')) {
    const c = act && T.change(ctx, act);
    return c ? K().button(text, () => { part = 'sim'; T.tryIt(ctx, [c]); }, 'wb-btn small') : null;
  }

  /* ---------- üst: sayı ve düşman ---------- */
  function head(ctx, got, scene, load) {
    const { game, icon, types, note } = K(), p = got.parts[0], me = got.roles.find(r => r.main);
    const fact = (value, text, extra) => el('div', {}, el('b', { textContent: value }), el('span', { textContent: text }), T.small(extra));
    const numbers = p.after === null ? el('p', { className: 'dm-num none' }, el('b', { textContent: _('Hasar hesaplanamıyor.') }), ' ', _('Şu bilgiler eksik: {0}', p.missing.join(' · ')))
      : el('div', { className: 'bo-nums' }, ...(p.dot ? [] : [fact(T.num(p.hit), _('normal vuruş'), _('düşman korumasından önce')), p.crit ? fact(T.num(p.crit.hit), _('kritik vuruş'), _('şansı %{0}', T.num(p.crit.chance))) : null, fact(T.num(p.mean), _('ortalama vuruş'), p.crit ? _('kritik dahil, korumadan önce') : _('korumadan önce'))].filter(Boolean)), fact(T.num(p.after), p.dot ? _('saniyede, bu düşmana') : _('bu düşmana geçen vuruş'), p.keep === null ? '' : _('korumasından sonra %{0} kalıyor', p.keep)), p.rate && !p.dot ? fact(String(Math.round(p.rate * 100) / 100), _('saniyede kullanım'), p.cap === 'cooldown' ? _('cooldown sınırlıyor') : '') : null, p.dps && !p.dot ? fact(T.num(p.dps), _('kesintisiz vurursan saniyede'), _('Repeat ve koşullu satırlar hariç')) : null);
    return el('header', { className: 'bo-head' }, el('div', { className: 'bo-who' }, icon(me?.img, 'wb-art'), el('div', {}, el('h2', {}, game(p.name)), p.types.length ? types(p.types.map(x => x.type)) : null, p.conf === 'calc' && p.after !== null ? el('div', { className: 'bo-conf' }, el('span', {}, _('Ortalama vuruş'), ': ', mark(CONF().calc)), el('span', {}, _('Bu düşmana geçen'), ': ', mark(CONF().about))) : mark(CONF()[p.conf]))), numbers,
      p.after !== null && !p.dps && !p.dot ? el('p', { className: 'wb-note' }, el('b', { textContent: _('Kesin DPS hesaplanamıyor.') }), ' ', _('Şu bilgiler eksik: {0}', p.missing.join(' · '))) : null,
      p.assume.length ? note(_('Tahmin: {0}', p.assume.join(' '))) : null, fightBox(got.foe, p, scene, load), foeBox(got.foe, scene, load));
  }
  // Koşullar: yalnız build'inin sorduğu durumlar. Hepsi kapalı başlar; açılan her biri sayıyı "koşullu" yapar.
  function fightBox(f, p, scene, load) {
    if (!f.fight.length) return null;
    const { button, note, fold, line } = K(), set = change => { foes[scene] = { ...profile(scene), ...change }; load(); }, rows = f.fight.flatMap(g => g.rows), open = rows.filter(x => x.value);
    const flag = x => button(x.name, () => set({ on: x.value ? f.on.filter(k => k !== x.key) : [...f.on, x.key] }), 'wb-chip' + (x.value ? ' on' : ''), { ariaPressed: String(!!x.value), title: x.lines.map(l => l[1] || l[0]).join('\n') });
    const count = x => { const n = el('input', { type: 'number', min: 0, max: x.max, value: x.value, ariaLabel: x.name }); n.onchange = () => { const v = Math.max(0, Math.min(x.max, Math.round(Number(n.value) || 0))); set({ count: { ...f.count, [x.key]: v } }); }; return el('label', { className: 'bo-count' }, el('span', { textContent: x.name }), n, T.small(_('en çok {0}', x.max))); };
    const bad = open.filter(x => x.warn);
    const box = fold([el('span', { textContent: open.length ? _('Dövüş koşulları: {0} açık', open.length) : _('Dövüş koşulları: hepsi kapalı (temkinli hesap)') })], fightBox.open, note(_('Build\'inin satırlarının sorduğu durumlar. Açtığın koşul sürekli sağlanıyormuş gibi hesaplanır; sonuç "Koşullu" olur.')),
      ...f.fight.map(g => el('div', { className: 'bo-fight' }, el('b', { textContent: g.name }), el('div', { className: 'wb-chips', role: 'group', ariaLabel: g.name }, ...g.rows.map(x => (x.max ? count(x) : flag(x)))))),
      open.length ? button(_('Koşulları kapat'), () => set({ on: [], count: {} }), 'wb-btn small') : null);
    box.ontoggle = () => { fightBox.open = box.open; };
    return el('div', { className: 'bo-conds' }, box, bad.length ? el('p', { className: 'wb-gatesay', textContent: _('Build\'inde şunu sağlayan bir parça görünmüyor: {0}. Sayı, onu başka bir yolla sağladığını varsayar.', bad.map(x => x.name).join(', ')) }) : null,
      p.held?.length ? fold(_('Koşulla sayıya katılan satırlar ({0})', p.held.length), false, T.list(p.held, x => [line(x.line), T.small(_('Koşulu: {0}', x.by.join(', ')))], 'useful')) : null);
  }
  function foeBox(f, scene, load) {
    const { button, note } = K(), set = change => { foes[scene] = { ...profile(scene), ...change }; load(); };
    const field = (key, text, min, max) => { const n = el('input', { type: 'number', min, max, value: f[key], ariaLabel: text }); n.onchange = () => { const v = Number(n.value); if (n.value !== '' && v >= min && v <= max) set({ [key]: Math.round(v) }); else n.value = f[key]; }; return el('label', {}, el('span', { textContent: text }), n); };
    const kind = el('select', { ariaLabel: _('Düşman') }, ...f.kinds.map(k => el('option', { value: k.key, textContent: k.name, selected: k.key === f.kind })));
    kind.onchange = () => { foes[scene] = { kind: kind.value, on: f.on, count: f.count }; load(); };
    const open = foeBox.open, box = K().fold([el('span', { textContent: _('Varsayılan düşman: {0}', f.name) + (f.edited ? ' ' + _('(sen değiştirdin)') : '') }), el('small', { textContent: ' ' + _('Sv {0} · elemental direnç %{1} · Chaos %{2} · zırh {3}', f.level, f.res, f.chaos, f.armour) })], open, note(_('Bu sayılar bir varsayımdır; oyundaki her boss\'un gerçek değerini bilmiyoruz. {0}', f.from)),
      el('div', { className: 'bo-foe' }, el('label', {}, el('span', { textContent: _('Düşman') }), kind), field('level', _('Seviye'), 1, 100), field('res', _('Elemental direnç (%)'), -200, 90), field('chaos', _('Chaos direnci (%)'), -200, 90), field('armour', _('Zırh'), 0, 1000000)),
      f.edited ? button(_('Varsayılana dön'), () => { foes[scene] = { on: f.on, count: f.count }; load(); }, 'wb-btn small') : null);
    box.ontoggle = () => { foeBox.open = box.open; };
    return box;
  }

  /* ---------- 1: neden düşük, önce ne yapmalı ---------- */
  const TONE = { stop: 'clash', block: 'clash', need: 'maybe', info: 'none', idea: 'useful' };
  const GROUP = () => ({ base: _('Silah ve skill tabanı'), mult: _('Çarpanlar'), foe: _('Düşmanın koruması') });
  const LAYER = () => ({ ok: ['high'], low: ['maybe', _('düşük')], none: ['none'], open: ['none'] });
  function why(ctx, got, go) {
    const { button, note, fold, line } = K(), WHERE = { supports: ['supports', _('Support\'lara bak')], combos: ['skills', _('Kombinasyonlara bak')], mechs: ['maps', _('Nedenlerine bak')] };
    const jump = x => (WHERE[x.go] ? button(WHERE[x.go][1], () => go(WHERE[x.go][0]), 'wb-btn small') : ['gear', 'skills', 'tree'].includes(x.go) ? button({ gear: _('Ekipmana git'), skills: _('Skill\'lere git'), tree: _('Ağaca git') }[x.go], () => ctx.go(x.go), 'wb-btn small') : null);
    const shots = p => el('article', { className: 'dm-card' + (p.main ? '' : ' side') }, el('header', {}, el('h4', { lang: 'en', textContent: p.name }), mark(CONF()[p.conf === 'calc' ? 'about' : p.conf])),
      p.after === null ? el('p', { textContent: _('Şu bilgiler eksik: {0}', p.missing.join(' · ')) }) : el('p', {}, el('b', { textContent: T.num(p.after) }), ' ', p.dot ? _('saniyede, bu düşmana') : _('tek vuruş, bu düşmana')), p.clear ? T.small(_('Ölen düşman ister: tek boss\'ta oluşmaz.')) : null, ...p.hits.notes.map(x => el('p', { className: 'bo-say', textContent: x })),
      p.after !== null && p.missing.length ? T.small(_('Saniyelik sayı için eksik: {0}', p.missing.join(' · '))) : null, p.steps.length ? T.small(p.steps.map(s => s.join(': ')).join(' · ')) : null, p.mana ? T.small(_('Kesintisiz vuruşun bedeli: saniyede {0} {1}. Yetip yetmediğini bilmiyoruz.', T.num(p.mana.value), p.mana.unit)) : null,
      p.cond.length ? fold(_('Sayıya katılmayan koşullu satırlar ({0})', p.cond.length), false, T.list(p.cond, x => [line(x.line), T.small(x.why)], 'maybe')) : null);
    const groups = GROUP();
    return [el('section', { className: 'bo-first' }, el('h3', { textContent: _('İlk yapman gerekenler') }), got.first.length ? el('ol', { className: 'dm-steps' }, ...got.first.map(x => el('li', { className: 'c-' + (x.kind === 'fill' ? 'maybe' : 'high') }, el('div', { className: 'dm-line' }, el('h4', { textContent: x.title }), x.gain ? el('b', { textContent: T.signed(x.gain) }) : null), el('p', {}, ...K().rich(x.text)), x.cond ? T.small(_('Bu kazanç yalnız etki düşmanın üstündeyken geçerli.')) : null, el('div', { className: 'wb-row' }, x.kind === 'fill' ? jump(x) : tryButton(ctx, x.act)))))
      : note(_('Metinden okuyabildiğimiz belirgin bir eksik yok. Bu, hasarının yüksek olduğu anlamına gelmez.'))),
      got.scenes.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Duruma göre hasarın') }), note(_('Bazı satırların yerine ve araya giren düşmana bağlı. Her durum ayrı hesaplandı; biri ötekine eklenmez.')), el('div', { className: 'bo-scenes' }, ...got.scenes.map(scenario))) : null,
      el('h3', { textContent: _('Hasarını sınırlayanlar') }), got.limits.length ? el('div', { className: 'dm-rows' }, ...got.limits.map(x => el('article', { className: 'dm-row c-' + (TONE[x.level] || 'none') }, el('h4', { textContent: x.title }), el('p', { textContent: x.text }), x.fix ? el('p', {}, el('b', { textContent: _('Ne yapabilirsin? ') }), x.fix) : null, el('div', { className: 'wb-row' }, jump(x), tryButton(ctx, x.act, _('Çıkarınca ne olur?')))))) : note(_('Metinden okuyabildiğimiz bir sınır yok.')),
      fold(_('Hasarının bütün katmanları'), false, el('div', { className: 'bo-layers' }, ...Object.entries(groups).map(([key, title]) => el('section', {}, el('h4', { textContent: title }), el('ul', { className: 'ga-list' }, ...got.layers.filter(x => x.group === key).map(x => el('li', { className: 'c-' + LAYER()[x.state][0] }, el('span', {}, x.title + ': ', el('b', { textContent: x.value })), T.small([x.state === 'low' ? LAYER().low[1] : '', x.note].filter(Boolean).join('. ')))))))) ),
      fold(_('Her parça boss\'a kaç kez vuruyor?'), false, note(_('Mermi sayısı tek başına boss hasarını çarpmaz. Her parçanın aynı hedefe kaç kez vurabildiği ayrı yazılır.')), el('div', { className: 'dm-cards' }, ...got.parts.map(shots))),
      got.off.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Hesaba katılmayan skill\'lerin') }), T.list(got.off, x => [el('b', { lang: 'en', textContent: x.name }), T.small(x.why)], 'none')) : null];
  }

  const scenario = x => el('article', { className: 'dm-row' }, el('header', { className: 'dm-line' }, el('h4', { textContent: x.title }), mark(CONF()[x.conf])),
    x.after === null ? el('p', { textContent: _('Hasar hesaplanamıyor.') }) : el('p', {}, el('b', { textContent: T.num(x.after) }), ' ', _('tek vuruş, bu düşmana'), x.dps ? [' · ', x.high ? _('saniyede {0} ile {1} arası', T.num(x.dps), T.num(x.high)) : _('saniyede {0}', T.num(x.dps))].join('') : ''), x.note ? T.small(x.note) : null);

  /* ---------- 2: skill görevleri, sıra ve kombinasyonlar ---------- */
  const rotation = steps => el('ol', { className: 'bo-turn' }, ...steps.map(s => el('li', { className: 's-' + s.do }, el('b', { lang: 'en', textContent: s.name }), el('span', { textContent: s.text }))));
  const cost = c => (c && c.value ? _('Bedeli: {0} {1}', T.num(c.value), c.unit) + (c.per === 'second' ? ' ' + _('/ saniye') : '') : '');
  const kinds = rows => (rows?.length ? el('div', { className: 'bo-kinds' }, ...rows.map(x => el('span', { textContent: x.name }))) : null);
  // Skill'in hasar parçaları: her biri ayrı satır; hiçbiri toplanmaz.
  const hitsOf = x => el('div', { className: 'bo-parts' }, ...x.parts.map(p => el('div', {}, el('b', { lang: 'en', textContent: p.name }), p.when ? T.small(p.instead ? _('{0} ile; {1} yerine çıkar', p.when, p.instead) : _('{0} ile', p.when)) : null,
    p.after === null ? el('span', { textContent: _('Şu bilgiler eksik: {0}', p.missing.join(' · ')) }) : el('span', {}, _('normal {0} · kritik {1} · ortalama {2}', T.num(p.hit), p.crit ? T.num(p.crit) : '–', T.num(p.mean)), el('br'), el('b', { textContent: _('bu düşmana {0}', T.num(p.after)) }), p.times ? ' ' + _('(ana vuruşunun {0} katı)', T.num(p.times)) : ''))), x.together ? T.small(x.together) : null);
  const useOf = x => { const hold = x.parts.find(p => p.shot)?.shot, rows = [hold ? _('Tam basılı tutma: yaklaşık {0} saniye', T.num(hold)) : '', x.cooldown ? _('Cooldown: {0} saniye', T.num(x.cooldown)) : '', cost(x.cost)].filter(Boolean); return rows.length ? T.small(rows.join(' · ')) : null; };
  const linkOf = l => el('li', { className: 'c-' + (l.sure ? 'high' : 'maybe') }, el('span', {}, el('b', { textContent: l.kind + ': ' }), [l.from, l.event, l.to].filter((x, i, a) => x !== a[i - 1]).join(' → ')), T.small([l.sure ? _('metinde yazıyor') : _('garanti değil'), l.eats ? _('kullanınca biter') : '', l.made].filter(Boolean).join(' · ')), K().line(l.line));
  function skills(ctx, got) {
    const { note, icon, game, line, fold } = K(), c = got.combos;
    const role = r => el('div', { className: 'bo-role' }, icon(r.img, 'wb-ico'), el('div', {}, game(r.name), kinds(r.kinds), ...(r.roles.length ? r.roles.map(x => el('p', {}, el('b', { textContent: x.name + ': ' }), x.why)) : [T.small(_('Boss dövüşünde metninden okuyabildiğimiz bir görevi yok.'))])));
    const card = x => el('article', { className: 'dm-row c-useful' }, el('div', { className: 'dm-opp' }, icon(x.img, 'wb-ico'), el('div', {}, el('h4', {}, game(x.name)), mark(CONF()[x.conf]), x.weapon ? T.small(x.weapon) : null)), x.weak ? el('p', { textContent: x.weak }) : null, el('ul', { className: 'ga-list' }, ...x.links.map(linkOf)),
      x.gives ? el('p', {}, el('b', { textContent: _('Ana vuruşuna katkısı: {0}', T.signed(x.gives)) }), ' ', _('(etki düşmanın üstündeyken)')) : null,
      x.parts.length ? hitsOf(x) : null, useOf(x), x.share ? T.small(_('Aynı süreyi ana skill\'inle vurarak geçirmene göre: {0} katı. Koşulları tutarsa geçerli.', T.num(x.share))) : null, x.parts.some(p => p.missing.length) ? T.small(_('Kesin DPS hesaplanamıyor. Şu bilgiler eksik: {0}', [...new Set(x.parts.flatMap(p => p.missing))].join(' · '))) : null,
      x.needs.length ? T.list(x.needs, n => el('span', { textContent: n }), 'maybe') : null, x.steps.length ? el('div', {}, el('b', { textContent: _('Boss\'ta sıra') }), rotation(x.steps)) : null, el('div', { className: 'wb-row' }, c.room ? tryButton(ctx, { do: 'skill', gem: x.gem, level: x.level }) : T.small(_('Skill yuvaların dolu: önce birini çıkar.')), T.small(_('Gem seviyesi {0} ile hesaplandı.', x.level))));
    return [note(_('Bir skill, ancak metni build\'inin ürettiği bir durumu kullanıyorsa ya da ana skill\'ine metniyle yarıyorsa önerilir. Adı ya da etiketi benzediği için önerilmez.')), c.list.length ? el('div', { className: 'dm-rows' }, ...c.list.map(card)) : note(_('Şu anki silahın ve skill\'lerinle metinden kanıtlanan yeni bir kombinasyon bulamadık.')),
      c.weak.length ? fold(_('Bağı var ama tek hedefte güçlü değil ({0})', c.weak.length), false, el('div', { className: 'dm-rows' }, ...c.weak.map(card))) : null,
      c.other.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Başka silah isteyenler') }), note(_('Bunlar şu anki silahınla çalışmaz; ikinci silah setin ona ayrılmalı.')), T.list(c.other, x => [mark(CONF().clash), el('span', {}, game(x.name), ' · ' + x.weapon), T.small(`${x.from} → ${x.event} → ${x.name}`)], 'none')) : null,
      el('section', { className: 'wb-box' }, el('h3', { textContent: _('Skill\'lerinin boss dövüşündeki görevi') }), ...got.roles.map(role)), got.rotation.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Şu anki build\'inle boss\'ta sıra') }), rotation(got.rotation), note(_('Sıra, skill\'lerin metnindeki bağlardan çıkar; süreler oyunda ölçülmedi.'))) : null];
  }

  /* ---------- 3: support'lar ---------- */
  function supports(ctx, got) {
    const { note, icon, game, line } = K(), s = got.supports, shown = x => new Set(x.effects.flatMap(e => e.line)), share = g => (g ? [[_('Vuruşuna'), g.hit], [_('Vuruş sıklığına'), g.speed], [_('Düşman korumasına'), g.foe]].filter(([, v]) => v).map(([a, v]) => `${a} ${T.signed(v)}`).join(' · ') : '');
    const effects = rows => T.list(rows, e => [line(e.line), T.small([e.bad && e.layer === 'More' ? 'Less' : e.layer, e.why].filter(Boolean).join('. '))], e => (e.bad ? 'clash' : { good: 'high', part: 'maybe', none: 'none' }[e.lone] || 'none'));
    const mine = m => el('article', { className: 'dm-row c-' + (m.all < 0 ? 'clash' : m.all > 0 ? 'high' : 'none') }, el('header', { className: 'dm-line' }, el('h4', {}, game(m.name)), el('b', { textContent: m.all === null ? _('sayı verilemiyor') : m.all ? T.signed(m.all) : _('tek hedefte fark yok') })), share(m) ? el('p', { textContent: share(m) }) : null, effects(m.effects), el('div', { className: 'wb-row' }, m.inner ? null : tryButton(ctx, { do: 'unplug', gem: s.gem, out: m.id }, _('Çıkarınca ne olur?'))));
    const idea = x => el('article', { className: 'dm-row c-' + (x.gain ? 'high' : 'maybe') }, el('div', { className: 'dm-opp' }, icon(x.img, 'wb-ico'), el('div', {}, el('h4', {}, game(x.name)), T.small(x.outName ? _('{0} yerine', x.outName) : _('Boş yuvaya')))),
      x.gain ? el('p', {}, el('b', { textContent: x.outName ? _('Değiştirince toplam: {0}', T.signed(x.swap)) : _('Takınca: {0}', T.signed(x.gain.all)) }), share(x.gain) ? ' (' + share(x.gain) + ')' : '') : x.if ? el('p', { textContent: _('Koşulu sağlanırsa: {0}', T.signed(x.if.all ?? x.if)) }) : el('p', { textContent: _('Katkısı sayıya dökülemiyor.') }), effects(x.effects), x.needs ? el('p', { className: 'dm-need' }, el('b', { textContent: _('Koşulu: ') }), x.needs) : null, x.cost.some(c => !shown(x).has(c)) ? el('p', { className: 'dm-cost' }, el('b', { textContent: _('Bedeli: ') }), x.cost.filter(c => !shown(x).has(c)).join(' ')) : null,
      el('div', { className: 'wb-row' }, tryButton(ctx, { do: 'support', gem: s.gem, in: x.id, out: x.out })));
    return [note(_('Haritada iyi olan support boss\'ta da iyi demek değildir. Yüzdeler {0} skill\'inin tek hedefe hasarına göredir.', s.skill)), el('h3', { textContent: _('Takılı olanlar') }), s.mine.length ? el('div', { className: 'dm-rows' }, ...s.mine.map(mine)) : note(_('Bu skill\'de takılı support yok.')),
      el('h3', { textContent: _('Tek hedef için seçenekler') }), s.sure.length ? el('div', { className: 'dm-cards' }, ...s.sure.map(idea)) : note(_('Hesapla artı getiren bir support bulamadık.')), s.maybe.length ? K().fold(_('Katkısı koşula bağlı ya da sayısız olanlar ({0})', s.maybe.length), false, el('div', { className: 'dm-cards' }, ...s.maybe.map(idea))) : null];
  }

  /* ---------- 4: haritada ve boss'ta ---------- */
  function mechRows(rows) {
    const { line } = K();
    return el('div', { className: 'dm-rows' }, ...rows.map(m => el('article', { className: 'dm-row c-' + WORTH()[m.lone][0] }, el('h4', { textContent: `${m.title} · ${m.from}` }), line(m.line), el('div', { className: 'bo-two' }, el('span', {}, el('small', { textContent: _('Haritada') }), mark(WORTH()[m.clear])), el('span', {}, el('small', { textContent: _('Tek hedefte') }), mark(WORTH()[m.lone]))), el('p', { textContent: m.why }), m.ways ? T.list(m.ways, w => [el('span', { textContent: w.name + (w.random ? ' · ' + _('sonucu rastgele') : '') }), line(w.line)], w => (w.lone ? 'high' : 'none')) : null)));
  }
  function maps(ctx, got) {
    const { note } = K(), weak = got.mechs.filter(m => m.lone !== 'good'), rest = got.mechs.filter(m => m.lone === 'good');
    return [note(_('Build\'indeki satırların tek başına duran bir düşmanda ne işe yaradığı. Boss yanında düşman çağırırsa sınırlı olanlar kısa süre çalışabilir.')), weak.length ? mechRows(weak) : note(_('Tek hedefte boşa giden bir satır görünmüyor.')), rest.length ? K().fold(_('Boss\'ta da çalışanlar ({0})', rest.length), false, mechRows(rest)) : null,
      got.works.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Aynı eşyaların boss\'ta çalışan satırları') }), note(_('Bir satırın boss\'ta karşılıksız olması eşyayı boşa çıkarmaz.')), ...got.works.map(w => el('div', {}, el('b', { lang: 'en', textContent: w.from }), T.list(w.rows, r => [K().line(r.line), T.small(r.cond ? _('koşullu') : r.hit ? _('vuruşuna işler') : _('hasar dışı katkı'))], r => (r.cond ? 'maybe' : r.hit ? 'high' : 'none'))))) : null,
      got.guards.length ? el('section', { className: 'wb-box' }, el('h3', { textContent: _('Seni koruyan satırlar') }), T.list(got.guards, g => [K().line(g.line), T.small(g.text)], g => (g.always ? 'high' : 'maybe'))) : null];
  }

  /* ---------- 5: eşya ---------- */
  function gear(ctx, got, go, load) {
    const { note, button, line, icon, game, SLOT } = K(), names = SLOT();
    const text = g => (g.all === null ? _('sayı verilemiyor') : T.signed(g.all));
    const box = g => {
      const out = el('div', { className: 'dm-rows', role: 'status' }), item = ctx.build().slots[g.slot];
      const unique = async () => {
        shownGear = g.slot; put(out, note(_('Takılabilen Unique\'ler tek tek deneniyor…')));
        let r = null; try { r = await T.ask(ctx, { ...ctx.payload(), op: 'bossgear', slot: g.slot, scene: got.scene, foe: profile(got.scene) }); } catch { return put(out, note(_('Unique listesi alınamadı.'))); }
        put(out, ...(r.rows.length ? r.rows.map(u => el('article', { className: 'dm-row c-' + (u.gain.all > 0 ? 'high' : 'maybe') }, el('div', { className: 'dm-opp' }, icon(u.img, 'wb-ico'), el('div', {}, el('h4', {}, game(u.name)), T.small([u.base, u.level ? _('Sv {0}', u.level) : ''].filter(Boolean).join(' · ')))), el('p', {}, el('b', { textContent: _('Şimdikinin yerine takınca: {0}', text(u.gain)) }), u.assume ? ' ' + _('(aralıklı sayıların ortasıyla)') : ''),
          u.wear !== 'yes' ? T.small(_('Takıp takamayacağın bilinmiyor: niteliklerini yaz.')) : null, u.cond ? T.small(_('Koşullu satırları var; onlar bu sayıya katılmadı.')) : null, u.notes.length ? T.list(u.notes, n => [line(n.line), T.small(_('Tek hedefte: {0}. {1}', WORTH()[n.lone][1], n.why))], n => WORTH()[n.lone][0]) : null, el('div', { className: 'wb-row' }, tryButton(ctx, { do: 'item', slot: g.slot, name: u.name })))) : [note(_('Şu an takabileceğin ve tek hedef hasarına katkısı okunabilen bir Unique bulamadık.'))]), r.skipped || r.blocked ? note(_('{0} Unique daha bakıldı: katkısı yok, build\'inle çalışmıyor ya da ana skill\'ini durduruyor.', r.skipped + (r.blocked || 0))) : null);
      };
      const node = el('section', { className: 'wb-box' }, el('h3', { textContent: names[g.slot] || g.slot }), g.item ? note(_('Takılı: {0}', g.item) + (g.share !== null ? '. ' + _('Bunu çıkarırsan tek hedef hasarın {0} değişir.', T.signed(-Math.abs(g.share))) : '')) : note(_('Bu yuva boş.')),
        g.rows.length ? el('div', {}, el('b', { textContent: _('Rare eşyada arayacağın satırlar') }), T.list(g.rows, r => el('div', { className: 'bo-mod' }, el('div', {}, line(r.line), T.small(r.gain ? _('Üst sıradaki değeriyle {0}', T.signed(r.gain)) : r.note)), r.gain && !item?.damage ? tryButton(ctx, { do: 'mod', slot: g.slot, line: r.raw }, _('Dene')) : null), 'useful')) : null,
        g.limits.length ? T.small(_('Takabilmen için gereksinimi en çok: {0}', g.limits.map(x => `${x.name} ${x.max}`).join(' · '))) : null, el('div', { className: 'wb-row' }, button(_('Unique\'leri dene'), unique, 'wb-btn small'), button(_('Rare rehberi ve ticaret araması'), () => ctx.openSlot(g.slot), 'wb-btn small')), out);
      if (shownGear === g.slot) unique();
      return node;
    };
    return [note(_('Yüzde, satırın bugünkü tek hedef hasarına katkısıdır. Yeni eşya takınca eskisinin Life, direnç ve niteliklerini kaybedersin; denemede hepsi yazılır. Fiyat bilmiyoruz.')), ...got.gear.map(box)];
  }

  /* ---------- 6: pasifler ---------- */
  function tree(ctx, got) {
    const { note, line, button, fold } = K(), w = got.ways, gain = g => _('{0}, puan başına {1}', T.signed(g.gain.all), T.signed(g.each));
    if (!w.list.length) return [note(w.none || _('Kalan puanınla tek hedef hasarını artıran bir rota bulamadık.')), w.cls ? null : button(_('Skill\'lere git'), () => ctx.go('skills'), 'wb-btn small')];
    const acts = (nodes, row) => el('div', { className: 'wb-row' }, button(_('Ağaçta önizle'), () => ctx.showRoute(nodes), 'wb-btn small'), row);
    const route = x => el('article', { className: 'dm-row c-high' }, el('header', { className: 'dm-line' }, el('h4', { lang: 'en', textContent: x.name }), el('b', { textContent: _('{0} puan', x.points) })), el('p', { textContent: gain(x) }), fold(_('Yoldaki satırlar ({0})', x.road.length), false, T.list(x.road, r => [T.small(r.name), line(r.line)], 'useful')),
      x.cond.length ? el('div', {}, el('b', { textContent: _('Koşullu, sayıya katılmadı') }), T.list(x.cond, r => line(r), 'maybe')) : null, x.guard.length ? T.small(_('Yolda savunma da var: {0}', x.guard.map(r => r[1] || r[0]).join(', '))) : null, x.loss.length ? el('div', {}, el('b', { textContent: _('Kaybettirdikleri') }), T.list(x.loss, r => line(r), 'clash')) : null, acts(x.nodes, tryButton(ctx, { do: 'nodes', nodes: x.nodes })));
    return [note(w.left === null ? _('Kaç pasif puanın kaldığını yazmadın; rotalar bütçeye göre süzülmedi.') : _('{0} puanın kaldı. Rotalar bu bütçenin içinde.', w.left)), w.plan ? el('section', { className: 'bo-first' }, el('h3', { textContent: _('Birlikte alınabilecek en iyi parça') }), el('p', {}, el('b', { textContent: `${_('{0} puan', w.plan.points)} · ${T.signed(w.plan.gain.all)}` }), ' · ', w.plan.names.join(', ')), note(_('Ortak düğümler bir kez sayıldı; toplam, rotaların toplamı değildir.')), acts(w.plan.nodes, tryButton(ctx, { do: 'nodes', nodes: w.plan.nodes }))) : null,
      el('h3', { textContent: _('Tek tek rotalar') }), el('div', { className: 'dm-rows' }, ...w.list.map(route)), note(_('Pasiflerin sen onaylamadan değişmez.'))];
  }

  /* ---------- 7: simülasyon ---------- */
  function sim(ctx, got) {
    const host = el('div', { className: 'dm-body' }, K().note(_('Okunuyor…')));
    T.ask(ctx, { ...ctx.payload(), op: 'damage' }).then(d => put(host, ...T.sim(ctx, d, { scene: got.scene, foe: profile(got.scene), view: trialView }).filter(Boolean)), () => put(host, K().note(_('Hasar analizi alınamadı.'))));
    return [host];
  }
  // Eklenen skill'in kendi raporu: ana skill'in sayısına karıştırılmaz.
  function added(x) {
    const { icon, game } = K();
    return el('section', { className: 'wb-box bo-added' }, el('div', { className: 'dm-opp' }, icon(x.img, 'wb-ico'), el('div', {}, el('h3', {}, _('Eklenen skill: {0}', x.name)), kinds(x.kinds), mark(CONF()[x.conf]))), ...x.roles.map(r => el('p', {}, el('b', { textContent: r.name + ': ' }), r.why)),
      x.burst ? el('p', { className: 'bo-burst' }, el('b', { textContent: _('Koşulları tutarsa en büyük tek vuruşu: {0}', T.num(x.burst.after)) }), ' ', _('({0}{1}, bu düşmana)', x.burst.name, x.burst.when ? ' · ' + x.burst.when : '')) : null, x.parts.length ? hitsOf(x) : null, useOf(x),
      x.parts.some(p => p.missing.length) ? T.small(_('Birleşik DPS verilmiyor. Eksik olan: {0}', [...new Set(x.parts.flatMap(p => p.missing))].join(' · '))) : null, x.weak ? el('p', { textContent: x.weak }) : null,
      x.links.length ? el('ul', { className: 'ga-list' }, ...x.links.map(linkOf)) : T.small(_('Build\'indeki parçalarla metinden okunan bir bağı yok.')), x.needs.length ? el('div', {}, el('b', { textContent: _('Gerekenler') }), T.list(x.needs, n => el('span', { textContent: n }), 'maybe')) : null, x.steps.length ? el('div', {}, el('b', { textContent: _('Önerilen sıra') }), rotation(x.steps)) : null);
  }
  // Denemenin bu düşmana karşı sonucu; altında Hasar Danışmanı'nın ayrıntıları durur.
  function trialView(f) {
    const { note, line } = K(), a = f.before, b = f.after, row = (text, x, y, num = T.num) => (x === null && y === null ? [] : [el('dt', { textContent: text }), el('dd', { textContent: `${x === null ? '?' : num(x)} → ${y === null ? '?' : num(y)}` })]);
    const moved = (title, rows, tone) => (rows.length ? el('div', {}, el('b', { textContent: title }), T.list(rows, m => [el('span', { textContent: `${m.title} · ${m.from}` }), line(m.line), T.small(_('Haritada: {0}. Tek hedefte: {1}.', WORTH()[m.clear][1], WORTH()[m.lone][1]))], tone)) : null);
    if (!a || !b) return [];
    return [el('section', { className: 'bo-first' }, el('div', { className: 'dm-line c-' + (f.ratio?.all > 0 ? 'high' : f.ratio?.all < 0 ? 'clash' : 'none') }, el('h3', { textContent: _('Bu düşmana karşı: {0}', f.name) }), el('b', { textContent: f.ratio?.all == null ? _('sayı verilemiyor') : f.ratio.all ? T.signed(f.ratio.all) : _('Ana skill\'in vuruşu aynı') })), !f.ratio?.all && f.added?.length ? note(_('Eklediğin skill ana skill\'inin sayısını değiştirmez; ne getirdiği aşağıda ayrı yazıyor.')) : null, el('dl', { className: 'dm-table' }, ...row(_('Normal vuruş'), a.hit, b.hit), ...row(_('Kritik vuruş'), a.crit, b.crit), ...row(_('Ortalama vuruş (kritik dahil)'), a.mean, b.mean), ...row(_('Düşmana geçen vuruş'), a.after, b.after), ...row(_('Saniyede kullanım'), a.rate, b.rate, v => String(Math.round(v * 100) / 100)), ...row(_('Kesintisiz vurursan saniyede'), a.dps, b.dps)),
      b.missing.length ? note(_('Kesin DPS hesaplanamıyor. Şu bilgiler eksik: {0}', b.missing.join(' · '))) : null, ...f.states.map(s => el('p', {}, el('b', { textContent: T.signed(s.gain) }), ' ', _('daha: {0} ({1}) düşmanın üstündeyken', s.name, s.by))), moved(_('Kaybedilen mekanikler'), f.lost, 'clash'), moved(_('Kazanılan mekanikler'), f.gained, 'high')), ...(f.added || []).map(added)];
  }
  window.BenchBoss = { panel, SCENES, mechRows, profile, open: () => { part = 'why'; } };
})();
