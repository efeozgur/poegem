/* Rehberli keşif (/mekanik?s=...; çalışma alanı web/explore.js'tedir): altı başlangıç (silah, unique, skill, oynayış, Ascendancy, mekanik) ve silahtan adım adım plana giden akış.
   Veri: /api/mechanics (mechanics.py) ve POST /api/discover (discovery.py). Oyun metinlerinden kural tabanlı; DPS ya da güç sırası yoktur.
   Durum adres sorgusundadır: ?s= başlangıç, ?w= silah türü, ?u= unique, ?n=1 sıradan silah, ?y=1 yapıştırılan eşya, ?o= yan el, ?i= diğer eşyalar,
   ?w2= ?o2= ikinci setin elleri (tür ya da u:Unique adı), ?d= yön, ?k= ana skill; ?p= oynayış tarzı, ?e= olay, ?id= kaynak, ?asc= Ascendancy, ?q= arama. */
(() => {
  const CHAR_KEY = 'poegems.mkchar', PASTE_KEY = 'poegems.mkpaste';
  const KIND = () => ({ skill: _('Skill'), support: _('Support'), unique: _('Unique eşya'), ascendancy: _('Ascendancy'), passive: _('Pasif'), event: _('Olay'), condition: _('Koşul') });
  // Güven: ilişkinin dayanağı. 'verified' yalnız oyunda denenmiş kayıt içindir; şu an hiçbir kayıtta yok.
  const TRUST = () => ({ data: _('Oyun verisi'), text: _('Açık oyun metni'), rule: _('Kuralla çıkarım'), possible: _('Koşullu ya da belirsiz'), verify: _('Oyunda doğrulanmalı'),
    verified: _('Oyunda doğrulandı'), old: _('Eski sürüm') });
  const LEVEL = () => ({ block: _('Engelleyici hata'), conditional: _('Koşullu uyumluluk'), uncertain: _('Belirsiz ilişki'), risk: _('Sürdürülebilirlik riski'), info: _('Bilgi') });
  const EDGE = () => ({ produces: _('üretir'), grants: _('verir'), requires: _('gerektirir'), triggers_on: _('tetikler'), turns: _('dönüştürür'), diverts: _('başkasına çevirir'), lowers: _('azaltır'), consumes: _('şunun tarafından tüketilir'), scales: _('güçlendirir'), counts: _('şu da sayılır'), fills: _('doldurur') });
  // İlişkinin sınıfı (mechanics.py relation). Ortak etiket hiçbir zaman bir ilişki sayılmaz.
  const RELATION = () => ({ direct: _('Doğrudan sinerji'), indirect: _('Dolaylı sinerji'), conditional: _('Koşullu sinerji'), converter: _('Mekanik dönüştürücü'), producer: _('Kaynak üretici'), consumer: _('Kaynak tüketici'),
    supporting: _('Destekleyici mekanik'), conflict: _('Potansiyel çelişki'), unverified: _('Doğrulanmamış ilişki'), missing: _('Eksik mekanizma var'), incompatible: _('Uyumsuz') });
  const VERDICT = () => ({ meets: _('Gereksinimleri karşılıyor'), missing: _('Eksik mekanik var'), conditional: _('Koşullu olarak mümkün'), experimental: _('Deneysel'), incompatible: _('Uyumsuz') });
  const STATE = () => ({ ok: _('Tamam'), missing: _('Eksik'), conditional: _('Koşullu'), unknown: _('Bilinmiyor') });
  const LIVE = () => ({ mechanic: _('Mekanikler'), skill: _('Skill\'ler'), support: _('Support\'lar'), unique: _('Unique eşyalar'), ascendancy: _('Ascendancy özellikleri'), passive: _('Pasifler') });
  const TYPE_NAME = () => ({ Physical: 'Physical', Fire: 'Fire', Cold: 'Cold', Lightning: 'Lightning', Chaos: 'Chaos' });
  const NEED = () => ({ set2: _('2. silah setiyle'), Shield: _('kalkan ister'), Buckler: _('buckler ister'), dual: _('iki silah ister') });
  const STARTS = () => [['silah', _('Silahımdan başla'), _('Elindeki silahla ne oynanır, gör')], ['unique', _('Unique itemden başla'), _('Bir unique\'in gücünü ve eşlerini bul')],
    ['skill', _('Skill\'den başla'), _('Sevdiğin skill\'i build\'e çevir')], ['oynayis', _('Oynayış tarzından başla'), _('Dondur, patlat, zehirle, ordunla savaş')],
    ['asc', _('Ascendancy\'den başla'), _('Seçtiğin Ascendancy neyle iyi gider')], ['mekanik', _('Mekanikten başla'), _('Freeze, Glory, Mana: kim yaratır, kim kullanır')]];
  const names = w => w.names.join(', ');
  const events = w => w.events.map(eventName).join(' / ');
  const WARN = {
    slot: w => _('Aynı ekipman yuvasını istiyorlar: {0}', names(w)),
    prevented: w => _('{0}, {1} olayını engelliyor; {2} buna ihtiyaç duyuyor.', w.names[0], eventName(w.event), w.names[1]),
    diverted: w => _('{0}: {1} artık {2} oluşmaz ({3} yapar). Buna dayanan: {4}. {1} başka bir kaynaktan geliyorsa o etkilenmeyebilir.', w.names[0], eventName(w.event), w.kinds.length ? _('{0} Hit\'inden', w.kinds.join('/')) : _('bu yolla'), w.to.join(', ') || _('başkasına'), w.names.slice(1).join(', ')),
    lowers: w => _('{0}, {1} etkisini azaltıyor; {2} onu kullanıyor.', w.names[0], eventName(w.event), w.names.slice(1).join(', ')),
    ascendancy: w => _('Tek karakterde iki Ascendancy olmaz: {0}', names(w)),
    unreachable: w => _('{0} senin Ascendancy\'nde yok; {1} ister.', w.names[0], w.names[1]),
    hidden: w => w.text,
    level: w => _('{0} için {1}. seviye gerekiyor, sen {2}. seviyedesin.', w.names[0], w.need, w.have),
    locked: w => _('{0} için önce şu pasif alınmalı: {1}', w.names[0], w.needs.join(', ')),
    spirit: w => _('Spirit yetmiyor: {0} gerekiyor, {1} var.', w.total, w.have),
    spirit_total: w => _('Seçilen gem\'lerin toplam Spirit ihtiyacı: {0}', w.total),
    weapon: w => _('{0} ({1}) ve {2} ({3}) farklı silah istiyor; ikisini kullanmak için ikinci silah seti gerekir.', w.names[0], w.weapons[0], w.names[1], w.weapons[1]),
    conditions: w => _('{0} ve {1} aynı anda sağlanamayan koşullar istiyor: {2}', w.names[0], w.names[1], events(w)),
    damage_not_hit: w => _('{0} "hasar alırsın" diyor, "Hit alırsın" demiyor. {1} için Hit gerekir; oyunda dene.', w.names[0], w.names[1]),
    self_not_enemy: w => _('{0} düşmandan Hit almayı istiyor; kendine verdiğin hasar bunu karşılamaz.', w.names[0]),
    same_consume: w => _('{0} aynı şeyi tüketiyor ({1}); birbirinin payını yiyebilir.', names(w), eventName(w.event)),
    no_bonus: w => _('{0} {1} olmadan da çalışır; onu üreten bir parça eklersen ek kazancını alırsın.', names(w), events(w)),
    no_source: w => _('{0} için {1} gerekiyor ama seçimde onu üreten yok.', names(w), events(w)),
    no_doer: w => _('{0} şunu ister: {1}. Seçimde bunu yapan bir skill yok.', names(w), w.said),
    self_cost: w => (w.stun ? _('{0} sana hasar verir ve Heavy Stun biriktirir: Life ve Stun Threshold gerekir.', w.names[0]) : _('{0} sana hasar verir: buna dayanacak Life ya da yenilenme gerekir.', w.names[0])),
    cooldown: w => _('{0} için bekleme süresi {1} sn: olay daha sık olsa da daha sık çalışmaz.', w.names[0], w.cooldown),
    loop: w => _('{0} ve {1} birbirini tetikleyebilir. Bu sonsuz hasar demek değildir; cooldown ve tetikleme kurallarına bak.', w.names[0], w.names[1]),
  };
  const TOP = 3;

  let overview = null, lists = {}, call = 0;
  const root = () => document.getElementById('mechanics-body');
  const query = () => new URLSearchParams(location.search);
  const read = (store, key) => { try { return JSON.parse(store.getItem(key) || 'null'); } catch { return null; } };
  const write = (store, key, value) => { try { store.setItem(key, JSON.stringify(value)); } catch { /* yalnız bu sayfada kalır */ } };
  // Sınıf, Ascendancy ve Spirit öteki sayfalarla ortaktır: Workshop ve Gemler (poegems.class, poegems.workshopasc), Skill planı (poegems.spirit).
  const raw = key => { try { return localStorage.getItem(key) || ''; } catch { return ''; } };
  const put1 = (key, value) => { try { localStorage.setItem(key, value); } catch { /* yalnız bu sayfada kalır */ } };
  const me = () => {
    const mine = read(localStorage, CHAR_KEY) || {}, cls = raw('poegems.class');
    if (cls && window.ClassFit?.CLASSES.includes(cls)) {
      const asc = overview?.ascendancies.find(a => a.cls === cls && a.name === raw('poegems.workshopasc'));
      if (mine.cls !== cls) delete mine.asc;
      mine.cls = cls;
      if (asc) mine.asc = asc.id;
    }
    const pool = Number(read(localStorage, 'poegems.spirit')?.pool);
    if (!mine.spirit && pool > 0) mine.spirit = pool;
    return mine;
  };
  const check = async response => { if (!response.ok) throw new Error(response.status); return response.json(); };
  const api = async text => {
    const mine = me(), extra = new URLSearchParams({ lang: SITE_LANG });
    for (const [key, name] of [['spirit', 'spirit'], ['level', 'level'], ['asc', 'myasc']]) if (mine[key]) extra.set(name, mine[key]);
    return check(await fetch(`/api/mechanics?${extra}&${text}`));
  };
  const post = async body => check(await fetch('/api/discover', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...body, lang: SITE_LANG }) }));
  const list = kind => (lists[kind] ||= api('list=' + kind).then(r => r.list));
  const go = params => navigate('/mekanik?' + new URLSearchParams({ s: 'rehber', ...params }));      // ?s= rehberli keşifte kalmayı sağlar
  // Adresteki seçimi değiştirir; null olan anahtar silinir.
  function step(changes) {
    const params = query();
    for (const [key, value] of Object.entries(changes)) { params.delete(key); for (const one of [value].flat()) if (one) params.append(key, one); }
    navigate('/mekanik?' + params);
  }
  const eventName = key => overview.events.find(e => e.key === key)?.name || key;

  /* ---------- küçük parçalar ---------- */
  const button = (text, onclick, className = 'mk-btn') => el('button', { type: 'button', className, textContent: text, onclick });
  const link = (text, path, params) => el('a', { className: 'mk-btn', href: L(path) + (params ? '?' + new URLSearchParams(params) : ''), textContent: text });
  const title = (text, sub) => el('div', { className: 'mk-title' }, el('h2', { textContent: text }), sub ? el('p', { textContent: sub }) : null);
  const kindText = card => (card.ascName ? `${KIND()[card.kind]} · ${card.ascName}` : KIND()[card.kind]);
  const picture = card => (card.img ? el('img', { src: card.img, alt: '', loading: 'lazy' }) : el('i', { textContent: card.kind === 'ascendancy' ? '♛' : '✦', ariaHidden: 'true' }));
  const item = (card, small) => el('span', { className: 'mk-item' }, picture(card), el('b', { textContent: card.name, lang: 'en' }), el('small', { textContent: small ?? kindText(card) }));
  const line = ([en, tr, via]) => el('p', { className: 'mk-line' }, via ? el('small', { textContent: via + ': ' }) : null,
    el('span', { textContent: tr || en, lang: tr ? 'tr' : 'en' }), tr ? el('em', { textContent: en, lang: 'en' }) : null);
  const fold = (text, ...inside) => el('details', { className: 'mk-fold' }, el('summary', { textContent: text }), ...inside);
  const badge = conf => el('span', { className: 'mk-trust ' + conf, textContent: TRUST()[conf] });
  const relation = cls => el('span', { className: 'mk-trust r-' + cls, textContent: RELATION()[cls] });
  const state = (key, names = STATE()) => el('span', { className: 'mk-state s-' + key, textContent: names[key] });
  // Bir bağın kanıtı: neden geçerli, hangi koşulda, hangi oyun metninden, ne kadar kesin.
  const proof = p => [el('p', { textContent: p.why }), p.when?.length ? el('p', { className: 'mk-small', textContent: _('Koşul: {0}', p.when.join(' + ')) }) : null,
    p.clash ? el('p', { className: 'mk-risk', textContent: '⚠ ' + p.clash }) : null, p.line?.[0] ? line(p.line) : null, badge(p.conf)].filter(Boolean);
  const tile = (card, small, onclick, className = '') => el('button', { type: 'button', className: 'mk-tile ' + className, onclick }, item(card, small));
  // Uzun liste: ilk n görünür, gerisi düğmeyle.
  function some(nodes, n, className, label) {
    const box = el('div', { className }, ...nodes.slice(0, n));
    if (nodes.length <= n) return [box];
    const more = button(label(nodes.length - n), () => { box.append(...nodes.slice(n)); more.remove(); }, 'mk-btn mk-more');
    return [box, more];
  }
  const warnList = rows => el('ul', { className: 'mk-warns' }, ...rows.map(w => el('li', { className: 'mk-' + w.level }, el('b', { textContent: LEVEL()[w.level] }),
    el('span', { textContent: w.code ? WARN[w.code](w) : w.text }), w.url ? el('a', { href: w.url, target: '_blank', rel: 'noopener', textContent: _('Topluluk kaynağı') }) : null)));
  const byLevel = rows => [...rows].sort((a, b) => Object.keys(LEVEL()).indexOf(a.level) - Object.keys(LEVEL()).indexOf(b.level));
  // Önemli dördü açık, gerisi katlı.
  const notes = rows => [warnList(byLevel(rows).slice(0, 4)), rows.length > 4 ? fold(_('{0} not daha', rows.length - 4), warnList(byLevel(rows).slice(4))) : null];
  const PROOF = () => _('Çelişki görünmemesi çalıştığını kanıtlamaz; güvenmeden önce oyunda dene.');

  function actions(card, wide) {
    const out = [];
    if (!wide) out.push(button(_('Bununla neler olur?'), () => go({ id: card.id })));
    if (card.kind === 'unique' && card.type && overview.weapons.some(w => w.key === card.type)) out.push(button(_('Bu silahla build keşfet'), () => go({ s: 'silah', w: card.type, u: card.name }), 'mk-btn main'));
    if (card.slug) out.push(link(_('Gem kartı'), '/gem/' + card.slug));
    if (card.kind === 'skill' && card.tier && window.Setup) out.push(planButton([[card.id.slice(4)]], _('➕ Skill planına ekle')));
    if (window.Bench && (card.kind === 'unique' || card.kind === 'skill' && card.tier)) out.push(Bench.sendButton(card.kind === 'unique' ? { item: card.name } : { skills: [[card.id.slice(4)]] }, _('⚒ Atölyeye gönder'), 'mk-btn'));
    if (card.kind === 'unique') out.push(link(_('Eşya kartı'), '/esyalar', { ara: card.name }));
    if (card.node) out.push(link(_('Ağaçta göster'), '/agac', { n: card.node }));
    return out;
  }
  // [[gem kimliği, support kimlikleri?], ...] -> Skill planı
  function planButton(gems, text, className = 'mk-btn') {
    const go = button(text, async () => {
      go.disabled = true;
      const results = [];
      for (const [id, supports] of gems) results.push(await Setup.add(id, supports));
      go.textContent = results.includes('full') ? _('Skill planı dolu; bir kısmı eklenemedi.') : results.includes('ok') ? _('Skill planına eklendi ✓') : _('Zaten planında ✓');
      go.after(link(_('Planı aç'), '/kurulum'));
    }, className);
    return go;
  }

  /* ---------- fikir kartı ---------- */
  // İşlem sırası: tepeden aşağı okunan zincir; oklarda ilişkinin adı yazar, kanıtı olan ok açılır.
  function graph(flow) {
    const arrow = n => (n.proof ? el('details', { className: 'mk-edge' }, el('summary', { textContent: '↓ ' + EDGE()[n.edge] }), el('div', {}, ...proof(n.proof))) : el('i', { className: 'mk-edge', textContent: '↓ ' + EDGE()[n.edge] }));
    return el('ol', { className: 'mk-graph' }, ...flow.map(n => el('li', { className: 'k-' + n.kind }, n.edge ? arrow(n) : null,
      el('span', { className: 'mk-node' }, el('small', { textContent: KIND()[n.kind] + (n.by && n.by !== n.text ? ` · ${n.by}` : '') }), el('b', { textContent: n.text })))));
  }
  // Workshop favorisi olarak kaydeder (o sayfa tek skill + eşya + Ascendancy tutar).
  function toWorkshop(idea, cards) {
    const parts = idea.ids.map(id => cards[id]), skills = parts.filter(c => c.kind === 'skill' && c.tier), node = parts.find(c => c.kind === 'ascendancy'), unique = parts.find(c => c.kind === 'unique');
    if (!skills.length) return null;
    const mine = me(), asc = overview.ascendancies.find(a => a.id === mine.asc);
    const cls = node?.cls || asc?.cls, name = node?.ascName || asc?.name;
    if (!cls) return null;
    return workshopButton({ cls, asc: name, skill: skills[skills.length - 1].id.slice(4), prep: skills.length > 1 ? skills[0].id.slice(4) : '', item: unique?.name || '', node: node?.name || '' });
  }
  function workshopButton(fav) {
    const save = button(_('★ Workshop\'a kaydet'), () => {
      write(localStorage, 'poegems.workshopfavs', [fav, ...(read(localStorage, 'poegems.workshopfavs') || [])].slice(0, 30));
      save.disabled = true;
      save.after(link(_('Workshop\'u aç'), '/workshop'));
    });
    return save;
  }
  function ideaCard(idea, cards) {
    const parts = idea.ids.map(id => cards[id]), flow = [];
    parts.forEach((card, i) => { if (i) flow.push(el('span', { className: 'mk-arrow', textContent: '→', ariaHidden: 'true' })); flow.push(item(card)); });
    const bad = idea.warnings.filter(w => w.level !== 'info');
    const weapon = parts.map(c => c.type && c.slot === 'weapon' ? c.type : c.weapon).find(Boolean);
    const facts = [idea.when.length ? [_('Koşul'), idea.when.join(' + ')] : null, idea.damage.length ? [_('Hasar'), idea.damage.join(', ')] : null, weapon ? [_('Silah'), weapon] : null, idea.boss ? null : [_('Boss'), _('tek başına boss\'ta işlemez')]].filter(Boolean);
    const more = el('div', { className: 'mk-detail', hidden: true });
    const open = button(_('Ayrıntılar'), () => {
      more.hidden = !more.hidden;
      open.setAttribute('aria-expanded', String(!more.hidden));
      if (more.hidden || more.childElementCount) return;
      const chart = el('div', {});
      const show = button(_('Mekanik Grafiğini Gör'), () => { put(chart, chart.childElementCount ? null : graph(idea.flow)); });
      const skills = parts.filter(c => c.kind === 'skill' && c.tier);
      put(more, el('h4', { textContent: _('Bilmen gerekenler') }), idea.warnings.length ? warnList(idea.warnings) : null, el('p', { className: 'mk-small', textContent: PROOF() }),
        el('div', { className: 'mk-row' }, show, skills.length ? planButton(skills.map(c => [c.id.slice(4)]), _('➕ Skill planına ekle')) : null, toWorkshop(idea, cards)), chart,
        el('h4', { textContent: _('Oyun metni') }), ...idea.lines.map(line),
        idea.alt.length ? el('h4', { textContent: _('Yerine kullanabileceklerin') }) : null,
        idea.alt.length ? el('div', { className: 'mk-row' }, ...idea.alt.map(id => button(cards[id].name, () => go({ id }), 'mk-btn small'))) : null,
        ...parts.map(card => el('div', { className: 'mk-row mk-part' }, el('b', { textContent: card.name, lang: 'en' }), ...actions(card))));
    }, 'mk-btn');
    open.setAttribute('aria-expanded', 'false');
    return el('article', { className: 'mk-idea' },
      el('h3', { textContent: idea.title, lang: idea.status === 'experimental' ? SITE_LANG : 'en' }), el('div', { className: 'mk-flow' }, ...flow), el('p', { className: 'mk-say', textContent: idea.say }),
      facts.length ? el('dl', { className: 'mk-facts' }, ...facts.map(([k, v]) => el('div', {}, el('dt', { textContent: k }), el('dd', { textContent: v })))) : null,
      bad.length ? el('p', { className: 'mk-alert mk-' + bad[0].level }, el('b', { textContent: LEVEL()[bad[0].level] + ': ' }), WARN[bad[0].code](bad[0])) : null,
      el('footer', {}, relation(idea.cls), badge(idea.conf), open), more);
  }
  // İlk üç fikir farklı sonuçlardan gelsin.
  function ideaList(data) {
    if (!data.ideas?.length) return [];
    const seen = new Set(), first = [], rest = [], blocked = idea => idea.warnings.some(w => w.level === 'block');
    for (const idea of [...data.ideas].sort((a, b) => blocked(a) - blocked(b))) {       // ulaşılamayan fikirler sonda
      const end = idea.ids[idea.ids.length - 1], start = idea.ids[0];
      if (first.length < TOP && !(seen.has(end) && seen.has(start))) { seen.add(end); seen.add(start); first.push(idea); } else rest.push(idea);
    }
    const nodes = [...first, ...rest].map(idea => () => ideaCard(idea, data.cards));
    const box = el('div', { className: 'mk-ideas' }, ...nodes.slice(0, TOP).map(make => make()));
    let at = TOP;
    const more = button('', () => { box.append(...nodes.slice(at, at += 6).map(make => make())); paint(); }, 'mk-btn mk-more');
    const paint = () => { more.textContent = _('Daha fazla fikir ({0})', nodes.length - at); if (at >= nodes.length) more.remove(); };
    if (nodes.length <= TOP) return [box];
    paint();
    return [box, more];
  }

  /* ---------- açılış ---------- */
  const portrait = cls => `/art/${cls.toLowerCase()}.webp`;
  async function startView() {
    const [uniques, skills] = await Promise.all([list('unique'), list('skill')]);
    const weapon = overview.weapons.find(w => w.key === 'Two Hand Mace') || overview.weapons[0];
    const art = { silah: weapon?.img, unique: uniques.find(u => u.name === 'Treefingers')?.img || uniques.find(u => u.img)?.img, skill: skills.find(s => s.name === 'Fireball')?.img || skills.find(s => s.img)?.img,
      oynayis: overview.styles.find(s => s.key === 'chain')?.img, asc: portrait('Huntress'), mekanik: skills.find(s => s.name === 'Ice Nova')?.img || skills.find(s => s.img)?.img };
    return [title(_('Build oluşturmaya nereden başlamak istiyorsun?'), _('Birini seç; gerisini adım adım soralım.')),
      searchForm(''), el('div', { className: 'mk-starts' }, ...STARTS().map(([key, name, text]) => el('button', { type: 'button', className: 'mk-start s-' + key, onclick: () => go({ s: key }) },
        el('span', { className: 'mk-pic' }, el('img', { src: art[key], alt: '' })), el('b', { textContent: name }), el('span', { textContent: text })))),
      characterPanel()];
  }

  /* Karakter bilgisi isteğe bağlıdır; doldurulan alanlar uyarıları keskinleştirir. */
  function characterPanel() {
    const mine = me();
    const field = (key, label, max) => el('label', {}, label, el('input', { type: 'number', min: 0, max, value: mine[key] ?? '', name: key, inputMode: 'numeric' }));
    const asc = el('select', { name: 'asc' }, el('option', { value: '', textContent: _('Seçilmedi') }), ...overview.ascendancies.map(a => el('option', { value: a.id, textContent: `${a.cls} · ${a.name}`, selected: a.id === mine.asc })));
    const opened = el('input', { type: 'checkbox', name: 'devotion', checked: (mine.unlocked || []).includes('Devotion to the King') });
    const form = el('form', { className: 'mk-char' }, el('label', {}, _('Ascendancy'), asc), field('level', _('Seviye'), 100), field('str', 'Strength', 5000), field('dex', 'Dexterity', 5000), field('int', 'Intelligence', 5000),
      field('spirit', 'Spirit', 2000), field('mana', _('Maksimum Mana'), 50000), field('points', _('Harcayabileceğin pasif puanı'), 200),
      el('label', { className: 'mk-tick' }, opened, _('Devotion to the King\'i açtım')),
      el('div', { className: 'mk-row' }, el('button', { type: 'submit', className: 'mk-btn main', textContent: _('Kaydet') }), button(_('Temizle'), () => { write(localStorage, CHAR_KEY, {}); put1('poegems.class', ''); put1('poegems.workshopasc', ''); open(); })));
    form.onsubmit = event => {
      event.preventDefault();
      const data = {}, a = overview.ascendancies.find(x => x.id === asc.value);
      if (a) Object.assign(data, { asc: a.id, cls: a.cls });
      for (const input of form.querySelectorAll('input[type=number]')) if (input.value !== '') data[input.name] = Number(input.value);
      if (opened.checked) data.unlocked = ['Devotion to the King'];
      write(localStorage, CHAR_KEY, data);
      if (a) { put1('poegems.class', a.cls); put1('poegems.workshopasc', a.name); }
      open();
    };
    const known = [overview.ascendancies.find(a => a.id === mine.asc)?.name || mine.cls, mine.level && _('Sv {0}', mine.level), mine.spirit && `${mine.spirit} Spirit`].filter(Boolean);
    return fold(known.length ? _('Karakterin: {0}', known.join(' · ')) : _('Karakterini gir (isteğe bağlı): ulaşamayacağın şeyleri işaretleyelim'), form);
  }

  /* Yazdıkça açılan sonuçlar: mekanik, skill, support, eşya, Ascendancy, pasif. Açılışta kartlar yerini sonuçlara bırakır. */
  function searchForm(value) {
    const box = el('div', { className: 'mk-live' }), said = el('p', { className: 'mk-empty', role: 'status', ariaLive: 'polite' });
    const input = el('input', { type: 'search', value, maxLength: 100, autocomplete: 'off', ariaLabel: _('Mekanik ara'), placeholder: _('Ya da yaz: hit, donma, dondurduğum düşmanlar patlasın') });
    let timer = 0, turn = 0;
    const row = (g, x) => (g.key === 'mechanic' ? el('button', { type: 'button', className: 'mk-hit', onclick: () => go({ e: x.e }) }, el('i', { textContent: '⚙', ariaHidden: 'true' }), el('span', {}, el('b', { textContent: x.name }), el('small', { textContent: _('{0} parça yaratır · {1} parça kullanır', x.makes, x.uses) })))
      : el('button', { type: 'button', className: 'mk-hit', onclick: () => go({ id: x.id }) }, picture(x), el('span', {}, el('b', { textContent: x.name, lang: 'en' }), el('small', { textContent: x.by ? _('{0} ile ilgili', x.by) : kindText(x) }))));
    const search = async () => {
      const text = input.value.trim(), mine = ++turn, page = box.closest('.mk-page');
      page?.classList.toggle('searching', text.length > 1);
      if (text.length < 2) { put(box); said.textContent = ''; return; }
      let data;
      try { data = await api('live=' + encodeURIComponent(text)); } catch { data = null; }
      if (mine !== turn) return;
      said.textContent = !data ? _('Arama yapılamadı, tekrar dene.') : data.total ? _('{0} sonuç', data.total) : _('“{0}” için sonuç yok. Başka bir sözcük dene: hit, donma, patlama, mana, block.', text);
      put(box, ...(data?.groups || []).map(g => el('div', { className: 'mk-hits' }, el('h4', { textContent: `${LIVE()[g.key]} (${g.total})` }), el('div', {}, ...g.list.map(x => row(g, x))))),
        data?.total ? button(_('Bununla kurulabilecek fikirleri göster'), () => go({ q: text }), 'mk-btn main') : null);
    };
    input.oninput = () => { clearTimeout(timer); timer = setTimeout(search, 180); };
    return el('form', { className: 'mk-search', onsubmit: event => { event.preventDefault(); if (input.value.trim()) go({ q: input.value.trim() }); } }, input, said, box);
  }

  /* Resimli seçim listesi: ada göre süzülür, sayfa sayfa açılır. */
  function picker(rows, small, choose, placeholder) {
    const box = el('div', {}), input = el('input', { type: 'search', placeholder, ariaLabel: placeholder, autocomplete: 'off' });
    const paint = () => {
      const text = input.value.trim().toLowerCase(), found = rows.filter(r => !text || r.name.toLowerCase().includes(text) || (r.base || '').toLowerCase().includes(text));
      put(box, ...(found.length ? some(found.map(r => tile(r, small(r), () => choose(r))), 24, 'mk-tiles', n => _('{0} tane daha göster', n)) : [el('p', { className: 'mk-empty', textContent: _('Bu adla bir şey yok.') })]));
    };
    input.oninput = paint;
    paint();
    return [el('div', { className: 'mk-search' }, input), box];
  }

  /* ---------- silah akışı ---------- */
  const pasted = () => read(sessionStorage, PASTE_KEY);
  const slotItem = text => (text ? (text.startsWith('u:') ? { name: text.slice(2) } : { type: text }) : null);
  function loadout(params) {
    const main = params.get('y') ? pasted() : params.get('u') ? { name: params.get('u') } : params.get('n') ? { type: params.get('w') } : null;
    return { main, off: slotItem(params.get('o')), main2: slotItem(params.get('w2')), off2: slotItem(params.get('o2')), items: params.getAll('i') };
  }
  function steps(params, at) {
    const all = [[_('Silah'), { w: '', u: '', n: '', y: '', d: '', k: '', o: '', i: '', w2: '', o2: '' }], [_('Yön'), { d: '', k: '' }], [_('Ana skill'), { k: '' }], [_('Build'), {}]];
    return el('ol', { className: 'mk-steps' }, ...all.map(([name, back], i) => el('li', { className: i === at ? 'on' : i < at ? 'done' : '' },
      i < at ? button(`${i + 1}. ${name}`, () => step(back), '') : el('span', { textContent: `${i + 1}. ${name}`, ariaCurrent: i === at ? 'step' : null }))));
  }
  function weaponTypes() {
    const ready = overview.weapons.filter(w => w.ready), soon = overview.weapons.filter(w => !w.ready);
    const show = w => tile(w, w.uniques ? _('{0} unique', w.uniques) : _('Unique yok'), () => step({ w: w.key }));
    return [steps(query(), 0), title(_('Hangi silahla oynamak istiyorsun?'), _('Silahın hangi skill\'leri kullanabileceğini belirler; sınıfını kilitlemez.')),
      el('div', { className: 'mk-tiles' }, ...ready.map(show)), pasteBox(),
      soon.length ? el('p', { className: 'mk-small', textContent: _('Bu sürümde skill\'i ve unique\'i olmayan türler: {0}', soon.map(w => w.name).join(', ')) }) : null];
  }
  function pasteBox() {
    const area = el('textarea', { rows: 7, placeholder: 'Item Class: Two Hand Maces\nRarity: Rare\n…', ariaLabel: _('Eşya metni') }), said = el('p', { className: 'mk-empty', role: 'status' });
    const use = () => {
      const got = Compare.parse(area.value);
      if (!got) { said.textContent = _('Eşya metni okunamadı. Oyunda eşyanın üstüne gelip Ctrl+C yap, buraya yapıştır.'); return; }
      write(sessionStorage, PASTE_KEY, { name: got.name, base: got.rarity === 'UNIQUE' || got.rarity === 'RARE' ? got.base : got.name, type: got.itemClass, lines: [...got.grants, ...got.mods], damage: got.hit,
        shown: { rarity: got.rarity, aps: got.props.aps, crit: got.props.crit, dps: got.props.dps && Math.round(got.props.dps), level: got.level, str: got.str, dex: got.dex, int: got.int } });
      post({ loadout: { main: pasted() } }).then(() => go({ s: 'silah', y: 1 }), () => { said.textContent = _('Bu bir silah gibi görünmüyor: {0}', got.itemClass || got.name); });
    };
    return fold(_('Eşyanı yapıştır (oyunda Ctrl+C)'), el('div', { className: 'mk-paste' }, area, button(_('Bu eşyayla devam et'), use, 'mk-btn main'), said));
  }
  async function weaponUniques(params) {
    const w = overview.weapons.find(x => x.key === params.get('w'));
    if (!w) return weaponTypes();
    const { uniques } = await api('weapon=' + encodeURIComponent(w.key));
    return [steps(params, 0), title(w.name, _('Belli bir unique mi, sıradan bir silah mı?')),
      el('div', { className: 'mk-row' }, button(_('Sıradan (Rare / Normal) silahla devam et'), () => step({ n: 1 }), 'mk-btn main big')), pasteBox(),
      ...(uniques.length ? [el('h3', { textContent: _('Bu türün unique\'leri') }), ...picker(uniques, u => (u.level ? _('Sv {0}', u.level) : u.base || ''), u => step({ u: u.name }), _('Unique ara'))] : [])];
  }

  /* Silahın üst kartı ve yanında takılanlar. */
  function gear(data, params) {
    const w = data.weapon, shown = params.get('y') ? pasted()?.shown : null, type = overview.weapons.find(x => x.key === w.type);
    const base = shown ? [shown.dps ? `${shown.dps} DPS` : '', shown.aps ? _('{0} saldırı/sn', shown.aps) : '', shown.crit ? _('%{0} kritik', shown.crit) : '', shown.level ? _('Sv {0}', shown.level) : ''] : [w.level ? _('Sv {0}', w.level) : ''];
    return el('section', { className: 'mk-gear' }, el('img', { src: w.card?.img || type?.img || '', alt: '' }),
      el('div', {}, el('h2', { textContent: w.card || w.pasted ? w.name : w.typeName, lang: w.card || w.pasted ? 'en' : SITE_LANG }), el('p', { className: 'mk-small', textContent: [w.typeName, ...base].filter(Boolean).join(' · ') }), slots(data, params)));
  }
  /* Yuvalar: iki silah seti ayrı, diğer eşyalar ayrı. Boş yuvaya basınca altta o yuvaya uyan seçenekler açılır. */
  function slots(data, params) {
    const panel = el('div', { className: 'mk-pick', hidden: true }), worn = data.worn, weapons = overview.weapons.filter(w => w.ready), offs = [['Shield', _('Kalkan')], ['Buckler', 'Buckler'], ['Focus', 'Focus'], ['Quiver', _('Sadak')]];
    const hand = key => key === 'i' ? [] : key === 'w2' ? weapons.map(w => [w.key, w.name]) : [...offs, ...weapons.filter(w => w.hands === 1).map(w => [w.key, w.name])];
    const fits = (key, u) => (key === 'i' ? u.slot !== 'weapon' && u.slot !== 'offhand' : key === 'w2' ? u.slot === 'weapon' : u.slot === 'offhand' || u.slot === 'weapon');
    const choose = (key, name) => step(key === 'i' ? { i: [...params.getAll('i').filter(x => x !== name), name] } : { [key]: 'u:' + name });
    function openPanel(key, label) {
      const box = el('div', { className: 'mk-hints' }), input = el('input', { type: 'search', placeholder: _('Unique adı yaz'), ariaLabel: _('{0} için unique ara', label), autocomplete: 'off' });
      input.oninput = async () => {
        const text = input.value.trim().toLowerCase();
        if (text.length < 2) return put(box);
        const found = (await list('unique')).filter(u => fits(key, u) && u.name.toLowerCase().includes(text)).slice(0, 8);
        put(box, ...(found.length ? found.map(u => button(u.name, () => choose(key, u.name), 'mk-btn small')) : [el('small', { textContent: _('Bu yuvaya uyan böyle bir unique yok.') })]));
      };
      const kinds = hand(key);
      put(panel, el('b', { textContent: label }), el('div', { className: 'mk-search slim' }, input, box), kinds.length ? el('p', { className: 'mk-small', textContent: _('ya da sıradan bir eşya:') }) : null,
        kinds.length ? el('div', { className: 'mk-row left' }, ...kinds.map(([type, name]) => button(name, () => step({ [key]: type }), 'mk-btn small'))) : null);
      panel.hidden = false;
      input.focus();
    }
    const slot = (label, it, key, drop) => (it ? el('div', { className: 'mk-slot full' }, el('small', { textContent: label }), it.img || overview.weapons.find(w => w.key === it.type)?.img ? el('img', { src: it.img || overview.weapons.find(w => w.key === it.type).img, alt: '' }) : null,
      el('b', { textContent: it.name, lang: it.id ? 'en' : SITE_LANG }), drop ? el('button', { type: 'button', className: 'mk-drop', ariaLabel: _('{0} çıkar', it.name), textContent: '✕', onclick: drop }) : null)
      : el('button', { type: 'button', className: 'mk-slot', onclick: () => openPanel(key, label) }, el('small', { textContent: label }), el('b', { textContent: _('＋ Seç') })));
    const set = (n, ...parts) => { const got = data.sets.find(x => x.set === n); return el('div', { className: 'mk-set' }, el('h4', {}, _('Silah seti {0}', n) + ' ', got ? state(got.ok ? (got.state === 'conditional' ? 'unknown' : 'ok') : 'missing', { ok: _('Takılabilir'), unknown: _('Şartını oyunda doğrula'), missing: _('Birlikte takılamaz') }) : null), el('div', { className: 'mk-slots' }, ...parts)); };
    return el('div', { className: 'mk-sets' },
      set(1, slot(_('Ana el'), worn.main), slot(_('Diğer el'), worn.off, 'o', () => step({ o: '' }))),
      set(2, slot(_('Ana el'), worn.main2, 'w2', () => step({ w2: '' })), slot(_('Diğer el'), worn.off2, 'o2', () => step({ o2: '' }))),
      el('div', { className: 'mk-set wide' }, el('h4', { textContent: _('Diğer eşyalar') }), el('div', { className: 'mk-slots' }, ...worn.items.map(it => slot(_('Unique'), it, 'i', () => step({ i: params.getAll('i').filter(x => x !== it.name) }))), slot(_('Eldiven, zırh, yüzük…'), null, 'i'))), panel);
  }
  const damageNames = damage => damage.types.join(' + ');

  function weaponView(data, params) {
    const w = data.weapon, mods = data.mods.filter(m => m.text), plain = data.mods.filter(m => !m.text), key = mods.filter(m => !m.rank), rest = mods.filter(m => m.rank);
    const modCard = m => el('details', { className: `mk-mod c-${m.cls} m-${m.mech}` }, el('summary', {}, el('small', { textContent: m.name }), el('span', { textContent: m.line[1] || m.line[0] }), m.rank ? null : el('em', { textContent: m.text.what })),
      m.line[1] ? el('p', { className: 'mk-small', lang: 'en', textContent: m.line[0] }) : null,
      el('dl', {}, ...[m.rank ? [_('Ne yapar'), m.text.what] : ['', '—'], [_('Ne büyütür'), m.text.scales], [_('Ne zaman işlemez'), m.text.fails], [_('Neyi açar'), m.text.opens]].filter(([, v]) => v !== '—').flatMap(([k, v]) => [el('dt', { textContent: k }), el('dd', { textContent: v })]),
        ...(m.skills.length ? [el('dt', { textContent: _('Etkilediği skill\'ler') }), el('dd', { lang: 'en', textContent: m.skills.join(', ') + (m.count > m.skills.length ? ` +${m.count - m.skills.length}` : '') })] : [])));
    const direction = d => el('button', { type: 'button', className: 'mk-dir', onclick: () => step({ d: d.key }) }, d.img ? el('img', { src: d.img, alt: '', loading: 'lazy' }) : null,
      el('b', { textContent: d.name }), el('span', { textContent: d.say }), d.why.length ? el('small', { className: 'mk-why', textContent: _('Silahında: {0}', d.why[0][1] || d.why[0][0]) }) : null,
      d.needs.length ? el('small', { className: 'mk-need', textContent: _('Biri şart: {0}', d.needs.map(n => n.name).join(_(' ya da '))) }) : null,
      el('small', { lang: 'en', textContent: d.skills.slice(0, 3).join(', ') }), relation(d.cls));
    const skill = s => el('a', { className: 'mk-chip', href: s.slug ? L('/gem/' + s.slug) : L('/mekanik') + '?' + new URLSearchParams({ s: 'rehber', id: s.id }), lang: 'en' }, s.img ? el('img', { src: s.img, alt: '', loading: 'lazy' }) : null, s.name, s.need ? el('small', { lang: SITE_LANG, textContent: ` (${NEED()[s.need] || s.need})` }) : null);
    return [steps(params, 1), gear(data, params),
      mods.length ? el('section', {}, el('h3', { textContent: key.length ? _('Bu silahı özel yapan ne?') : _('Bu silahın satırları') }), el('div', { className: 'mk-mods' }, ...(key.length ? key : rest.slice(0, 4)).map(modCard)),
        key.length && rest.length ? fold(_('Diğer satırları ({0}): hasar, savunma, kaynak, bedel', rest.length), el('div', { className: 'mk-mods' }, ...rest.map(modCard))) : rest.length > 4 && !key.length ? fold(_('{0} satır daha', rest.length - 4), el('div', { className: 'mk-mods' }, ...rest.slice(4).map(modCard))) : null,
        plain.length ? fold(_('Hazır açıklaması olmayan satırlar ({0})', plain.length), ...plain.map(m => line(m.line))) : null) : null,
      !mods.length && plain.length ? fold(_('Hazır açıklaması olmayan satırlar ({0})', plain.length), ...plain.map(m => line(m.line))) : null,
      data.notes.length ? el('section', {}, el('h3', { textContent: _('Kuşandıkların birlikte ne yapıyor?') }), ...notes(data.notes)) : null,
      el('section', {}, el('h3', { textContent: _('Nasıl oynamak istersin?') }), data.directions.length ? el('div', { className: 'mk-dirs' }, ...data.directions.map(direction))
        : el('p', { className: 'mk-empty', textContent: _('Bu silah için oyun metinlerinden bir yön çıkaramadık.') })),
      fold(_('{0} ile kullanabildiğin bütün skill\'ler ({1})', w.typeName, data.skills.reduce((n, g) => n + g.list.length, 0)), ...data.skills.map(g => el('div', { className: 'mk-group' }, el('h4', { textContent: `${g.name} (${g.list.length})` }), el('div', { className: 'mk-chips' }, ...g.list.map(skill)))))];
  }

  function choiceView(data, params) {
    const card = c => el('button', { type: 'button', className: 'mk-choice', onclick: () => step({ k: c.card.gem }) }, picture(c.card),
      el('span', { className: 'mk-body' }, el('b', { lang: 'en', textContent: c.card.name }), el('small', { textContent: `${c.catName} · ${_('Hasar')}: ${damageNames(c.damage)}` }),
        c.roles.length ? el('span', { className: 'mk-roles' }, ...c.roles.slice(0, 3).map(x => el('i', { className: 'o-' + x.key, textContent: x.name }))) : null,
        c.versus ? el('strong', { textContent: c.versus }) : null, ...c.carries.filter(x => x.state !== 'no').map(x => el('small', { className: 'mk-carry s-' + x.state, textContent: (x.state === 'yes' ? _('Yararlandığı satır: {0}', x.line[1] || x.line[0]) : _('Belirsiz: {0}', x.line[1] || x.line[0])) })),
        c.carries.length && c.carries.every(x => x.state === 'no') ? el('small', { className: 'mk-carry s-no', textContent: _('Silahın özel satırlarından yararlanmaz.') }) : null, el('ul', {}, ...c.why.map(w => el('li', { textContent: w })), ...c.but.map(w => el('li', { className: 'mk-risk', textContent: '⚠ ' + w })))));
    return [steps(params, 2), title(_('Hangisini ana skill yapalım?'), _('Sıra güce göre değil; oyun metninde seçtiğin yöne yarayan kaç şey yaptığına göre.')),
      ...(data.choices.length ? some(data.choices.map(card), 6, 'mk-choices', n => _('{0} skill daha', n)) : [el('p', { className: 'mk-empty', textContent: _('Bu yön için uygun skill bulunamadı.') })])];
  }

  /* Hasar dönüşümü: silah -> skill'in kendi dönüşümü -> eşyalar. Oran yalnız silahın sayıları biliniyorsa yazılır. */
  function damageBox(d) {
    const stage = (name, split) => el('li', {}, el('small', { textContent: name }), el('span', { className: 'mk-split' }, ...Object.entries(split).map(([kind, n]) =>
      el('i', { className: 'd-' + kind, style: d.known ? `flex:${n}` : 'flex:1', textContent: TYPE_NAME()[kind] + (d.known ? ` %${n}`.replace(/%(\d+)/, SITE_LANG === 'en' ? '$1%' : '%$1') : '') }))));
    const note = { extra: _('"Ek hasar" eşya dönüşümüyle aynı adımda eklenir ve bir daha dönüşmez (oyunun terim açıklaması).'), unknown: _('Silahın sayıları bilinmediği için oran yazmadık; hangi türlerin çıktığını gösteriyoruz.'),
      conditional: _('Bir satır yalnız belli durumda işler; metnine bak.') };
    const works = [...d.types, ...(d.types.some(t => ['Fire', 'Cold', 'Lightning'].includes(t)) ? ['Elemental'] : [])], how = { default: _('kendiliğinden, zayıf vuruş hariç'), buildup: _('birikerek'), chance: _('şansla'), source: _('ayrı bir kaynak gerekir') };
    const stages = p => [Object.keys(d.weapon).length ? [_('Silahın tabanı'), d.weapon] : null, Object.keys(d.added).length ? [_('Eklenen hasar'), d.added] : null, [Object.keys(d.weapon).length ? _('Skill dönüştürür') : _('Skill\'in kendi hasarı'), p.first], [_('Eşyalar dönüştürür ve ekler: sonuç'), p.final]].filter(Boolean);
    return el('section', { className: 'mk-box' }, el('h3', { textContent: _('Gerçekte hangi hasarı vuruyorsun?') }),
      ...d.parts.map(p => el('div', { className: 'mk-part' }, d.parts.length > 1 ? el('h4', { textContent: p.label, lang: 'en' }) : null, el('ol', { className: 'mk-convert' }, ...stages(p).map(([name, split], i) => stage(`${i + 1}. ${name}`, split))))),
      d.lost.length ? el('p', { className: 'mk-alert mk-info', textContent: _('Skill\'in etiketi {0}, ama vurduğu hasar {1}. {0} hasarı artıran şeyler sana yaramaz.', d.lost.join(', '), damageNames(d)) }) : null,
      ...Object.entries(d.moved).filter(([kind]) => kind !== 'Physical' && d.types.includes(kind)).map(([kind, to]) => el('p', { className: 'mk-alert mk-info', textContent: _('Skill\'in kendi {0} hasarı {1} oluyor. Sonuçta kalan {0}, başka bir eşyanın eklediği hasardır.', kind, to.join(', ')) })),
      works.length ? el('p', {}, el('b', { textContent: _('Sana yarayan artışlar: ') }), _('{0} hasarı diyen satırlar.', works.join(', '))) : null,
      d.effects.length ? el('ul', { className: 'mk-ails' }, ...d.effects.filter(e => e.ok).map(e => el('li', {}, el('b', { textContent: e.name, lang: 'en' }), ` (${how[e.how]}): `, e.text[SITE_LANG === 'en' ? 1 : 0]))) : null,
      d.effects.some(e => !e.ok) ? el('p', { className: 'mk-small', textContent: _('{0}: hasar türün uygun, ama veren bir kaynak yok; saymadık.', d.effects.filter(e => !e.ok).map(e => e.name).join(', ')) }) : null,
      fold(_('Hangi satırlar bunu yapıyor?'), el('p', { className: 'mk-small', textContent: [...d.notes.map(n => note[n]), _('Dönüşüm yalnız Hit hasarına işler; Ignite gibi süreli hasarı çevirmez.')].join(' ') }), ...d.lines.map(([via, text]) => line([text, '', via]))));
  }

  /* Silahın özel satırları bu skill'e tek tek işliyor mu. */
  function carryBox(data) {
    if (!data.carries?.length) return null;
    const names = { yes: _('İşliyor'), no: _('İşlemiyor'), verify: _('Oyunda doğrula') }, look = { yes: 'ok', no: 'missing', verify: 'conditional' };
    return el('section', { className: 'mk-box' }, el('h3', { textContent: _('Silahının gücü bu skill\'e işliyor mu?') }),
      el('ul', { className: 'mk-needs' }, ...data.carries.map(c => el('li', {}, state(look[c.state], { [look[c.state]]: names[c.state] }), el('div', {}, line([c.line[0], c.line[1], '']), el('span', { textContent: c.why }))))));
  }

  /* Oynanış döngüsü: sırayla ne yapılır, kaynağı ne dolduruyor. Bağların kanıtı katlı durur. */
  function loopBox(data) {
    const loop = data.loop, ROLE = { main: _('Ana saldırı'), state: _('Oluşabilen durum'), resource: _('Dolan kaynak'), burst: _('Büyük vuruş') }, shown = loop.chain;
    const node = s => el('li', { className: 'o-' + s.role }, el('small', { textContent: ROLE[s.role] + (s.suggested ? ` · ${_('öneri')}` : '') }), el('b', { textContent: s.name }), el('span', { textContent: s.text }));
    const KIND_OF = { produces: 'producer', consumes: 'consumer', fills: 'producer', scales: 'direct' };
    return el('section', { className: 'mk-box' }, el('h3', {}, _('Nasıl oynanır?')),
      ...loop.missing.map(m => el('div', { className: 'mk-alert mk-block' }, el('b', { textContent: _('Döngü tamamlanmıyor: ') }), m.text)),
      loop.fillers.length && (loop.missing.length || loop.suggested) ? el('div', { className: 'mk-row left' }, el('span', { textContent: loop.missing.length ? _('Bunu yapabilen skill\'ler:') : _('Başka seçenekler:') }), ...loop.fillers.filter(f => f.id !== loop.main).map(f => el('a', { className: 'mk-btn small', href: L('/mekanik') + '?id=' + encodeURIComponent(f.id), textContent: f.name, lang: 'en', title: f.why }))) : null,
      el('ol', { className: 'mk-loop' }, ...shown.map(node), shown.length > 2 && !loop.missing.length ? el('li', { className: 'o-again' }, el('b', { textContent: '↻ ' + _('Başa dön') })) : null),
      ...loop.answers.map(a => el('details', { className: 'mk-ask' }, el('summary', {}, el('span', { textContent: a.q }), state(a.state)), el('p', { textContent: a.a }), a.line?.[0] ? line(a.line) : null)),
      loop.edges.length ? fold(_('Bu zincir neden çalışıyor? ({0} bağ)', loop.edges.length), ...loop.edges.map(e => el('details', { className: 'mk-ask' }, el('summary', {}, el('span', { textContent: `${e.from} → ${e.to}` }), el('small', { textContent: EDGE()[e.rel] })), relation(KIND_OF[e.rel] || 'direct'), ' ', ...proof(e)))) : null);
  }
  /* Build'in eksikleri: önce eksik olanlar, gerisi katlı. */
  function completeBox(data) {
    const rows = data.complete.rows, bad = rows.filter(x => x.state === 'missing'), rest = ['conditional', 'unknown', 'ok'].flatMap(k => rows.filter(x => x.state === k));
    const row = x => el('li', {}, state(x.state), el('div', {}, el('b', { textContent: x.name }), el('span', { textContent: x.text })));
    return el('section', { className: 'mk-box' }, el('h3', {}, _('Bu build tamam mı?') + ' ', state(data.complete.verdict, VERDICT())),
      bad.length ? el('ul', { className: 'mk-needs' }, ...bad.map(row)) : el('p', { textContent: _('Eksik bir parça bulamadık; koşullu ve bilinmeyenlere bak.') }),
      fold(_('Diğer kontroller ({0})', rest.length), el('ul', { className: 'mk-needs' }, ...rest.map(row))));
  }

  function planView(data, params) {
    if (data.blocked) return [steps(params, 2), el('p', { className: 'mk-empty', textContent: _('{0} bu silahla kullanılamıyor.', data.blocked) })];
    const s = data.skill, supports = data.supports.good, before = data.partners.filter(p => p.role === 'before'), after = data.partners.filter(p => p.role === 'after');
    const cards = data.cards || {}, other = p => { const id = p.idea.ids[p.role === 'before' ? 0 : 1]; return { id, name: p.idea.flow.find(n => n.id === id)?.text || id }; };
    const partner = p => { const o = other(p); return el('details', { className: 'mk-mod' }, el('summary', {}, el('small', { textContent: p.role === 'before' ? _('Önce') : _('Sonra') }), el('b', { textContent: o.name, lang: 'en' }), el('span', { textContent: p.idea.say })),
      graph(p.idea.flow), ...p.idea.lines.map(line), el('div', { className: 'mk-row left' }, button(_('Bununla neler olur?'), () => go({ id: o.id })), relation(p.idea.cls), badge(p.idea.conf))); };
    const node = n => el('li', {}, el('a', { href: L('/agac') + '?n=' + n.node, textContent: n.name, lang: 'en' }), n.cost ? el('small', { textContent: ' ' + _('{0} puan', n.cost) }) : null, line(n.line));
    const chosen = supports.slice(0, 5), main = [s.gem, chosen.map(x => x.card.gem)], prep = before.map(p => other(p).id).find(id => id.startsWith('gem:'));
    const blocks = [...data.notes, ...data.warnings];
    const mine = me(), asc = overview.ascendancies.find(a => a.id === mine.asc);
    const fav = asc && s.tier ? workshopButton({ cls: asc.cls, asc: asc.name, skill: s.gem, prep: prep ? prep.slice(4) : '', item: data.weapon.card?.name || '', node: '' }) : null;
    const text = () => [data.title, `${data.weapon.name} (${data.weapon.typeName})`, `${s.name}: ${chosen.map(x => x.card.name).join(', ')}`, ...data.items.slice(0, 3).map(i => i.card.name), location.href].join('\n');
    const copy = button(_('Metin olarak kopyala'), async () => { try { await navigator.clipboard.writeText(text()); copy.textContent = _('Kopyalandı ✓'); } catch { copy.textContent = _('Kopyalanamadı.'); } });
    return [steps(params, 3),
      el('section', { className: 'mk-hero' }, picture(s), el('div', {}, el('h2', { textContent: data.title, lang: data.complete.verdict === 'experimental' ? SITE_LANG : 'en' }), state(data.complete.verdict, VERDICT()), el('p', { textContent: s.text[0]?.[1] || s.text[0]?.[0] || '' }),
        el('p', { className: 'mk-small', textContent: [data.weapon.w || data.weapon.name, data.cat, damageNames(data.damage)].join(' · ') }),
        el('div', { className: 'mk-row left' }, s.tier && window.Setup ? planButton([...(prep ? [[prep.slice(4)]] : []), ...(data.loop.suggested && data.loop.main ? [[data.loop.main.slice(4)]] : []), main].filter((g, i, all) => all.findIndex(x => x[0] === g[0]) === i), _('➕ Skill planına aktar'), 'mk-btn main') : null, window.Bench ? Bench.sendButton(() => ({ fresh: true, char: { cls: mine.cls, asc: mine.asc }, main: query().get('y') ? pasted() : null, item: data.weapon.card?.name || '', items: [data.worn?.off?.name, ...(data.worn?.items || []).map(i => i.name)].filter(Boolean), style: data.style, skills: s.tier ? [[...main, 'main']] : [] }), _('⚒ Atölyede aç'), 'mk-btn') : null, fav, copy, s.slug ? link(_('Gem kartı'), '/gem/' + s.slug) : null))),
      loopBox(data), carryBox(data), completeBox(data),
      blocks.length ? el('section', { className: 'mk-box' }, el('h3', { textContent: _('Parçalar birlikte ne yapıyor?') }), ...notes(blocks), el('p', { className: 'mk-small', textContent: PROOF() })) : null,
      data.needs.length ? el('section', { className: 'mk-box' }, el('h3', { textContent: _('Bu yönün şartı: birini takmalısın') }), el('div', { className: 'mk-tiles' }, ...data.needs.map(c => tile(c, undefined, () => go({ id: c.id }))))) : null,
      damageBox(data.damage),
      el('section', { className: 'mk-box' }, el('h3', { textContent: _('Support önerileri') }), el('ul', { className: 'mk-list' }, ...supports.map((x, i) => el('li', {}, x.card.img ? el('img', { src: x.card.img, alt: '', loading: 'lazy' }) : null,
        el('div', {}, el('a', { href: L('/gem/' + x.card.slug), textContent: x.card.name, lang: 'en' }), i < 5 ? null : el('small', { textContent: ' ' + _('(yedek)') }), el('p', { textContent: x.why.join(' ') }), x.if ? el('p', { className: 'mk-small', textContent: _('Şartı: {0}', x.if[1] || x.if[0]) }) : null, ...x.risks.map(r => el('p', { className: 'mk-risk', textContent: '⚠ ' + r })))))),
        data.supports.bad.length ? fold(_('Neden bazıları önerilmedi?'), ...data.supports.bad.map(b => el('p', {}, el('b', { textContent: b.name + ': ', lang: 'en' }), b.why))) : null),
      data.partners.length ? el('section', { className: 'mk-box' }, el('h3', { textContent: _('Yanında ne kullanırsın?') }), ...some([...before, ...after].map(partner), 4, 'mk-mods one', n => _('{0} tane daha göster', n))) : null,
      data.extras.length ? fold(_('Curse, buff ve hareket'), el('ul', { className: 'mk-list' }, ...data.extras.map(x => el('li', {}, x.card.img ? el('img', { src: x.card.img, alt: '', loading: 'lazy' }) : null, el('div', {}, el('a', { href: L('/gem/' + x.card.slug), textContent: x.card.name, lang: 'en' }), el('p', { className: 'mk-clamp', textContent: x.line[1] || x.line[0] })))))) : null,
      data.ascendancies.length ? fold(_('Hangi Ascendancy uyar?'), el('div', { className: 'mk-ascs' }, ...data.ascendancies.map(a => el('article', {}, el('img', { src: portrait(a.cls), alt: '', loading: 'lazy' }), el('div', {}, el('b', { textContent: `${a.cls} · ${a.name}`, lang: 'en' }),
        ...a.nodes.map(n => el('div', {}, el('a', { href: L('/agac') + '?n=' + n.node, textContent: n.name, lang: 'en' }), line(n.line), n.lock ? el('p', { className: 'mk-risk', textContent: '⚠ ' + n.lock }) : null))))))) : null,
      data.passives.length ? fold(_('Bakılacak pasifler'), el('p', { className: 'mk-small', textContent: me().cls ? _('Puan: {0} başlangıcından en kısa uzaklık. Çizilmiş bir yol değildir.', me().cls) : _('Karakterini girersen sınıfına olan uzaklık da yazılır. Çizilmiş bir yol değildir.') }),
        el('div', { className: 'mk-passives' }, ...data.passives.map(g => el('div', {}, el('h4', { textContent: g.name }), el('ul', {}, ...g.nodes.map(node)))))) : null,
      data.items.length ? fold(_('Boş yuvalar için unique\'ler'), el('div', { className: 'mk-tiles' }, ...data.items.map(i => tile(i.card, i.line[1] || i.line[0], () => go({ id: i.card.id }), 'wide')))) : null,
      characterPanel()];
  }

  async function weaponFlow(params) {
    const load = loadout(params);
    if (!load.main) return params.get('w') ? weaponUniques(params) : weaponTypes();
    const skill = params.get('k');
    const data = await post({ loadout: load, char: me(), style: params.get('d') || '', skill: skill ? 'gem:' + skill : '' });
    if (data.skill || data.blocked) return planView(data, params);
    return data.choices ? choiceView(data, params) : weaponView(data, params);
  }

  /* ---------- diğer başlangıçlar ---------- */
  async function pickView(kind) {
    const rows = await list(kind);
    return kind === 'unique' ? [title(_('Hangi unique?'), _('Birini seç: gücünü, tetiklediklerini ve eşlerini gösterelim.')), ...picker(rows, r => (r.level ? _('Sv {0}', r.level) : ''), r => (overview.weapons.some(w => w.key === r.type) && r.slot === 'weapon' ? go({ s: 'silah', w: r.type, u: r.name }) : go({ id: r.id })), _('Unique ara'))]
      : [title(_('Hangi skill?'), _('Birini seç: neyle beslendiğini ve hangi silahla oynandığını gösterelim.')), ...picker(rows, r => r.weapon || _('Silah şartı yok'), r => go({ id: r.id }), _('Skill ara'))];
  }
  const styleGrid = () => [title(_('Nasıl oynamak istersin?'), _('Güçlü olacağının garantisi değil; oyun metinlerine göre bu işi yapan parçalar.')),
    el('div', { className: 'mk-dirs' }, ...overview.styles.map(s => el('button', { type: 'button', className: 'mk-dir', onclick: () => go({ s: 'oynayis', p: s.key }) }, s.img ? el('img', { src: s.img, alt: '', loading: 'lazy' }) : null,
      el('b', { textContent: s.name }), el('span', { textContent: s.say }), el('small', { textContent: s.core.join(' · ') }))))];
  /* Patlama ve kendiliğinden çalışan etkiler: "patlama" tek bir şey değildir. Her grupta ne başlatır, kendini tekrarlar mı, boss'ta işler mi. */
  function blastBox(data) {
    if (!data.blast?.length) return [];
    const say = { auto: _('Sen basmadan kendiliğinden tekrarlanır.'), presence_damage: _('Yanındaki (Presence) düşmanlara etki eder; basman gerekmez.'), kill_explosion: _('Düşman ölünce patlar. İlk ölümü başka bir şey yapmalı.'),
      chain_explosion: _('Metni patlamanın yenisini başlattığını söylüyor.'), corpse_explosion: _('Yerde ceset ister; önce öldürmelisin.') };
    const row = x => { const card = data.cards[x.id]; return el('button', { type: 'button', className: 'mk-hit', onclick: () => go({ id: x.id }) }, picture(card), el('span', {}, el('b', { textContent: card.name, lang: 'en' }), el('small', { textContent: [kindText(card), x.chance ? _('şansa bağlı') : '', x.owner === 'player' ? '' : _('hasarı senin değil, minion\'ın')].filter(Boolean).join(' · ') }))); };
    const group = g => el('div', { className: 'mk-hits' }, el('h4', {}, `${g.name} (${g.total}) `, state(g.list[0].boss ? 'ok' : 'conditional', { ok: _('Boss\'ta işler'), conditional: _('Boss\'ta ölen düşman gerekir') })), el('p', { className: 'mk-small', textContent: g.kind === 'kill_explosion' && g.tier === 'helper' ? _('Ölen düşman bir kez patlar; metni patlamanın yenisini başlatmasına izin vermiyor.') : say[g.kind] }), el('div', {}, ...g.list.map(row)));
    const TIER = { direct: [_('Zinciri kendisi kurar'), _('Metninde patlamanın yenisini başlattığı yazıyor.')], maybe: [_('Zincir kurabilir'), _('Ölen düşman patlar; patlama başka bir düşmanı öldürürse o da patlar. Metinden çıkarım, oyunda doğrula.')],
      helper: [_('Yalnız yardımcı olur'), _('Kendi başına zincir kurmaz: ilk ölümü, cesedi ya da ek hasarı sağlar.')] };
    const tier = key => { const rows = data.blast.filter(g => g.tier === key); return rows.length ? el('section', { className: 'mk-tier t-' + key }, el('h3', { textContent: TIER[key][0] }), el('p', { textContent: TIER[key][1] }), ...rows.map(group)) : null; };
    return [el('p', { className: 'mk-small', textContent: _('Alanın büyük olması ya da skill\'in patlaması zincir demek değildir. Zincir için patlamanın öldürmesi yeni patlama başlatmalı.') }), ...['direct', 'maybe', 'helper'].map(tier)];
  }
  async function styleView(key) {
    const data = await api('style=' + encodeURIComponent(key));
    const weapon = g => el('article', { className: 'mk-weapon' }, el('h4', { textContent: g.name }), el('div', { className: 'mk-chips' }, ...g.cards.map(c => el('button', { type: 'button', className: 'mk-chip', lang: 'en', onclick: () => (g.type ? go({ s: 'silah', w: g.type, n: 1, d: key, k: c.gem }) : go({ id: c.id })) }, c.img ? el('img', { src: c.img, alt: '', loading: 'lazy' }) : null, c.name))),
      g.type ? button(_('Bu silahla devam et'), () => go({ s: 'silah', w: g.type, n: 1, d: key })) : null);
    // Oynayış sayfası: nasıl çalışır, gereken mekanikler, mümkün kılan eşyalar, Ascendancy'ler, bedeli. Her parça atölyeye gider.
    const part = c => el('article', { className: 'mk-part' }, el('button', { type: 'button', className: 'mk-parthead', onclick: () => go({ id: c.id }) }, item(c)), line(c.line), window.Bench && c.kind === 'unique' ? Bench.sendButton({ item: c.name, style: key }, _('⚒ Atölyeye gönder'), 'mk-btn small') : null);
    const steps = data.core.length ? el('div', { className: 'mk-core' }, ...data.core.map(e => el('button', { type: 'button', className: 'mk-btn small', onclick: () => go({ e: e.key }) }, el('b', { textContent: e.name }), el('small', { textContent: ' ' + _('{0} parça yaratır · {1} parça kullanır', e.makes, e.uses) })))) : el('p', { className: 'mk-empty', textContent: _('Bu tarz tek bir olaya değil, aşağıdaki satırlara dayanır.') });
    return [title(data.name, data.say), el('div', { className: 'mk-row' }, window.Bench ? Bench.sendButton({ style: key }, _('⚒ Bu tarzla atölyede başla'), 'mk-btn main') : null),
      el('p', { className: 'mk-alert mk-conditional' }, el('b', { textContent: _('Bedeli ve şartı: ') }), data.price), el('h3', { textContent: _('Gereken temel mekanikler') }), steps, ...blastBox(data),
      data.items.length ? el('h3', { textContent: _('Mümkün kılan eşyalar') }) : null, ...some(data.items.map(part), 6, 'mk-parts', n => _('{0} eşya daha', n)),
      data.ascs.length ? el('h3', { textContent: _('Uyan Ascendancy düğümleri') }) : null, ...some(data.ascs.map(part), 6, 'mk-parts', n => _('{0} düğüm daha', n)),
      el('h3', { textContent: _('Hangi silah ve skill ile?') }), ...some(data.byWeapon.map(weapon), 6, 'mk-weapons', n => _('{0} silah daha', n)),
      data.ideas.length ? el('h3', { textContent: _('Alternatif mekanik zincirleri') }) : null, ...ideaList(data)];
  }
  const ascGrid = () => [title(_('Hangi Ascendancy?')), el('div', { className: 'mk-classes' }, ...[...new Set(overview.ascendancies.map(a => a.cls))].map(cls => el('article', {}, el('img', { src: portrait(cls), alt: '', loading: 'lazy' }), el('b', { textContent: cls, lang: 'en' }),
    ...overview.ascendancies.filter(a => a.cls === cls).map(a => button(a.name, () => go({ asc: a.id }))))))];

  /* Kaynağın metni parçalarıyla: ne başlatır, ne üretir, neye ihtiyaç duyar, sınırı ne. */
  function analysis(card) {
    if (!card.parts?.length) return null;
    const WHO = { player: _('sen'), minion: _('minion\'ların'), ally: _('müttefiklerin'), enemy: _('düşman') };
    const row = p => el('article', { className: 'mk-mod' }, line(p.line), el('dl', { className: 'mk-parts' }, ...[[_('Ne başlatır'), p.trigger], [_('Koşul'), p.when], [_('Ne üretir'), p.makes], [_('Ne tüketir'), p.eats], [_('Neye ihtiyacı var'), p.needs], [_('Neyle büyür'), p.grows], [_('Neyi engeller'), p.stops],
      [_('Kim yapar'), [WHO[p.owner] || p.owner]], [_('Kime'), p.target ? [WHO[p.target]] : []], [_('Vuruş türü'), [p.mode, p.dot ? _('zamana yayılı') : ''].filter(Boolean)], [_('Sınırı'), [p.chance ? _('şansa bağlı') : '', p.limit].filter(Boolean)]]
      .filter(([, v]) => v.length).map(([k, v]) => el('div', {}, el('dt', { textContent: k }), el('dd', { textContent: v.join(', ') })))), badge(p.conf));
    const specs = [card.cooldown ? _('{0} sn cooldown', card.cooldown) : '', card.spirit ? _('{0} Spirit ayırır', card.spirit) : '', card.weapon ? _('{0} ister', card.weapon) : ''].filter(Boolean);
    return fold(_('Mekanik çözümleme ({0} etki)', card.parts.length), specs.length ? el('p', { className: 'mk-small', textContent: specs.join(' · ') }) : null, el('div', { className: 'mk-mods one' }, ...card.parts.map(row)));
  }
  function sourceView(data) {
    const card = data.cards[data.id], givers = (card.givers || []).map(id => data.cards[id]);
    const weapons = card.kind === 'skill' ? overview.weapons.filter(w => w.ready && (card.weapon || '').split(/, | & | or /).includes(w.key)) : [];
    return [el('section', { className: 'mk-hero' }, picture(card), el('div', {}, el('h2', { textContent: card.name, lang: 'en' }), el('p', { className: 'mk-small', textContent: [kindText(card), card.base, card.weapon, card.level ? _('Sv {0}', card.level) : ''].filter(Boolean).join(' · ') }),
        card.lock ? el('p', { className: 'mk-alert mk-conditional', textContent: card.lock }) : null, givers.length ? el('p', {}, _('Bunu veren: '), ...givers.map(g => button(g.name, () => go({ id: g.id }), 'mk-btn small'))) : null,
        card.unlock ? el('p', { className: 'mk-alert mk-conditional', textContent: _('Önce alınacak pasif: {0}', card.unlock.join(', ')) }) : null, el('div', { className: 'mk-row left' }, ...actions(card, true)),
        fold(_('Oyun metni'), ...card.text.map(line)), analysis(card))),
      weapons.length ? el('section', {}, el('h3', { textContent: _('Bu skill hangi silahla oynanır?') }), el('div', { className: 'mk-tiles' }, ...weapons.map(w => tile(w, '', () => go({ s: 'silah', w: w.key }))))) : null,
      el('h3', { textContent: _('Bununla kurulabilecek fikirler') }), ...(data.ideas.length ? ideaList(data) : [el('p', { className: 'mk-empty', textContent: _('Oyun metinlerinden kurulabilen bir fikir bulunamadı.') })])];
  }
  function searchView(data) {
    const names = data.ids.map(id => tile(data.cards[id], undefined, () => go({ id })));
    return [data.events.length ? title(data.events.map(e => e.name).join(' + ')) : null,
      data.unknown.length ? el('p', { className: 'mk-empty', textContent: _('Anlaşılmayan sözcükler (aramaya katılmadı): {0}', data.unknown.join(', ')) }) : null,
      ...(names.length ? some(names, 12, 'mk-tiles', n => _('{0} tane daha göster', n)) : []), ...blastBox(data), ...ideaList(data),
      !names.length && !data.ideas.length ? el('p', { className: 'mk-empty', textContent: _('Sonuç bulunamadı. Başka sözcüklerle dene ya da baştan bir başlangıç seç.') }) : null];
  }
  /* Mekanik seçimi: olaylar kategorileriyle. */
  const eventGrid = () => [title(_('Hangi mekanik?'), _('Birini seç: nasıl çalıştığını, kimin yarattığını ve kimin kullandığını gösterelim.')),
    ...Object.entries(overview.categories).map(([cat, name]) => [name, overview.events.filter(e => e.cat === cat)]).filter(([, rows]) => rows.length).map(([name, rows]) => el('section', { className: 'mk-cat' }, el('h3', { textContent: name }), el('div', { className: 'mk-row left' }, ...rows.map(e => button(e.name, () => go({ e: e.key }), 'mk-btn small')))))];
  // Olayın sözlük karşılığı: adı birebir uyan terim (kısaltma ya da tahmin yok).
  const EVENT_TERM = { bleed: 'bleeding', frenzy: 'frenzy charges', power: 'power charges', endurance: 'endurance charges', culling: 'culling strike', pin: 'pinned', corpse: 'corpse', curse: 'curses', crit: 'critical hit', hit: 'hit', dodge: 'dodge roll' };
  const termOf = e => { const want = [e.key.replace(/_/g, ' '), EVENT_TERM[e.key]].filter(Boolean); return [...termByName].find(([name]) => want.includes(name.toLowerCase()))?.[1]; };
  /* Mekanik sayfası altı soruyu sırayla cevaplar. Her parça kendi oyun satırıyla durur; atölyeye buradan gider. */
  function eventView(data) {
    const term = termOf({ key: data.event }), JOB = { makes: _('Yaratır'), uses: _('Kullanır'), boosts: _('Güçlendirir'), stops: _('Engeller') };
    const send = c => (window.Bench && (c.kind === 'unique' || c.kind === 'skill' && c.tier) ? Bench.sendButton(c.kind === 'unique' ? { item: c.name } : { skills: [[c.id.slice(4)]] }, _('⚒ Atölyeye gönder'), 'mk-btn small') : null);
    const row = x => { const c = data.cards[x.id]; return el('article', { className: 'mk-src' }, picture(c), el('div', {}, el('button', { type: 'button', className: 'mk-name', lang: 'en', textContent: c.name, onclick: () => go({ id: c.id }) }), el('small', { textContent: ' ' + kindText(c) }), line(x.line), el('div', { className: 'mk-srcfoot' }, badge(x.conf), send(c)))); };
    const block = (head, empty, kinds, jobs = ['makes', 'uses', 'boosts']) => {
      const rows = data.facts.filter(f => kinds.includes(f.kind) && jobs.includes(f.job)).sort((a, b) => jobs.indexOf(a.job) - jobs.indexOf(b.job));
      return el('section', { className: 'mk-answer' }, el('h3', { textContent: head }), ...(rows.length ? rows.flatMap(f => [el('h4', { textContent: `${JOB[f.job]}${kinds.length > 1 ? ' · ' + KIND()[f.kind] : ''} (${f.total})` }), ...some(f.list.map(row), 4, 'mk-srcs', n => _('{0} tane daha göster', n)), f.total > f.list.length ? el('p', { className: 'mk-small', textContent: _('İlk {0} kayıt gösteriliyor; hepsi {1}.', f.list.length, f.total) }) : null].filter(Boolean)) : [el('p', { className: 'mk-empty', textContent: empty })]));
    };
    const near = new Map();
    for (const idea of data.ideas) for (const n of new Set(idea.flow.filter(n => n.kind === 'event' && n.text !== data.name).map(n => n.text))) near.set(n, (near.get(n) || 0) + 1);
    const partners = [...near].map(([name, n]) => [overview.events.find(e => e.name === name), n]).filter(([e]) => e).sort((a, b) => b[1] - a[1]).slice(0, 12), stops = data.facts.some(f => f.job === 'stops');
    return [title(data.name), el('section', { className: 'mk-answer' }, el('h3', { textContent: _('Nasıl çalışır?') }), term ? el('p', {}, ...marked(termText(term))) : el('p', { className: 'mk-empty', textContent: _('Oyunun sözlüğünde bunun ayrı bir açıklaması yok; aşağıdaki oyun satırlarına bak.') }), term ? link(_('Sözlükte aç'), '/sozluk/' + term.slug) : null),
      block(_('Hangi skill ve support\'lar?'), _('Bunu açıkça yazan bir gem bulamadık.'), ['skill', 'support']), block(_('Hangi eşyalar?'), _('Bunu açıkça yazan bir unique bulamadık.'), ['unique']), block(_('Hangi pasifler ve Ascendancy düğümleri?'), _('Bunu açıkça yazan bir düğüm bulamadık.'), ['passive', 'ascendancy']),
      stops ? block(_('Neler engeller?'), '', ['skill', 'support', 'unique', 'passive', 'ascendancy'], ['stops']) : null,
      el('section', { className: 'mk-answer' }, el('h3', { textContent: _('Hangi mekaniklerle birleşir?') }), partners.length ? el('div', { className: 'mk-row left' }, ...partners.map(([e, n]) => button(`${e.name} (${n})`, () => go({ e: e.key }), 'mk-btn small'))) : el('p', { className: 'mk-empty', textContent: _('Aşağıdaki fikirlerde başka bir mekanik geçmiyor.') }), partners.length ? el('p', { className: 'mk-small', textContent: _('Sayı, aşağıdaki fikirlerin kaçında geçtiğidir; güç sırası değildir.') }) : null),
      el('h3', { textContent: _('Hangi build fikirleri doğar?') }), ...(data.ideas.length ? ideaList(data) : [el('p', { className: 'mk-empty', textContent: _('Oyun metinlerinden kurulabilen bir fikir bulunamadı.') })])];
  }
  async function view(params) {
    const get = key => params.get(key);
    if (get('id')) return sourceView(await api('id=' + encodeURIComponent(get('id'))));
    if (get('e')) return eventView(await api('event=' + encodeURIComponent(get('e'))));
    if (get('asc')) {
      const data = await api('asc=' + encodeURIComponent(get('asc'))), asc = overview.ascendancies.find(a => a.id === get('asc'));
      return [title(`${asc.cls} · ${asc.name}`), ...ideaList(data), el('h3', { textContent: _('Bu Ascendancy\'nin özellikleri') }), el('div', { className: 'mk-tiles' }, ...data.ids.map(id => tile(data.cards[id], data.cards[id].lock ? _('Gizli: ayrıca açılması gerekir') : '', () => go({ id }))))];
    }
    if (get('q')) return [searchForm(get('q')), ...searchView(await api('q=' + encodeURIComponent(get('q'))))];
    if (get('p')) return styleView(get('p'));
    if (get('s') === 'silah') return weaponFlow(params);
    if (get('s') === 'unique' || get('s') === 'skill') return pickView(get('s'));
    if (get('s') === 'oynayis') return styleGrid();
    if (get('s') === 'asc') return ascGrid();
    if (get('s') === 'mekanik') return eventGrid();
    return null;
  }

  async function open() {
    const mine = ++call, params = query();
    try {
      overview ||= await api('');
      let shown;
      try { shown = await view(params); } catch (error) { if (error.message !== '404') throw error; shown = [el('p', { className: 'mk-empty', textContent: _('Bu kayıt bulunamadı. Baştan bir başlangıç seç.') })]; }
      const home = !shown;
      shown ||= await startView();
      if (mine !== call) return;
      put(root(), el('div', { className: 'mk-page' }, el('div', { className: 'mk-backs' }, el('a', { className: 'mk-back', href: L('/mekanik') + '?', textContent: _('← Keşif alanına dön') }), home ? null : el('a', { className: 'mk-back', href: L('/mekanik') + '?s=basla', textContent: _('Baştan başla') })), ...shown.filter(Boolean),
        el('p', { className: 'mk-note', textContent: _('İlişkiler oyun {0} metinlerinden kurallarla çıkarıldı; hiçbiri oyun içinde doğrulanmadı. Güç ya da DPS hesabı yapılmaz.', overview.version) })));
    } catch (error) {
      console.error('mekanik', error);
      if (mine === call) put(root(), el('p', { className: 'sub', textContent: _('Mekanik verisi yüklenemedi, sayfayı yenile.') }));
    }
  }
  window.MechanicsGuide = { open };
  // Build Atölyesi aynı sözleri kullanır.
  window.MechanicText = { ready: async () => (overview ||= await api('')), warn: w => (w.code ? WARN[w.code](w) : w.text), TRUST };
})();
