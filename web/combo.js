/* Kombo Keşfi (/kombo): "Nasıl bir build oynamak istiyorsun?" Zincirler POST /api/combo'dan gelir (combo.py); burada kural, puan ya da oyun bilgisi üretilmez.
   Durum adres sorgusundadır: s oynanış, g sonuç, f / t parça, a Ascendancy, w silah, b tuş, boss, semi yarı otomatikler de, tr güven, mine şu anki build, n sürpriz sayısı, lv seviye sınırı (0 = tamamı), na Ascendancy'si yok, c seçili kombo, pick açık seçici, diag tanı. */
(() => {
  let info = null, S = null, call = 0, kit = null, box = null, rows = [], total = 0, more = null;
  const kept = new Map();
  async function ask(op, body = {}) {
    const key = JSON.stringify([op, body]);
    if (kept.has(key)) return kept.get(key);
    const r = await fetch('/api/combo', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ op, lang: SITE_LANG, ...body }) });
    if (!r.ok) throw new Error(r.status);
    const data = await r.json();
    if (kept.size > 90) kept.clear();
    kept.set(key, data);
    return data;
  }

  /* ---------- parçalar ---------- */
  const button = (text, onclick, className = 'wb-btn small', more_ = {}) => el('button', { type: 'button', className, onclick, textContent: text, ...more_ });
  const note = (text, className = '') => el('p', { className: 'cb-note ' + className, textContent: text });
  const picture = (card, size = 48) => (card.img ? el('img', { className: 'cb-ico', src: card.img, alt: '', loading: 'lazy', style: `width:${size}px;height:${size}px` }) : card.node ? kit.nodeIcon(card.node, size) : el('span', { className: 'cb-ico none', ariaHidden: 'true', textContent: { mod: '✎', rune: '◇', base: '▣' }[card.kind] || '✦', style: `width:${size}px;height:${size}px` }));
  const TRUST = { verified: ['ok', '✓'], conditional: ['warn', '◐'], experimental: ['trig', '?'], missing: ['warn', '!'], invalid: ['bad', '✕'] };
  const trust = (key, name) => el('span', { className: 'cb-trust ' + TRUST[key][0] }, el('i', { ariaHidden: 'true', textContent: TRUST[key][1] }), name);
  // Oyun satırı: [asıl, Türkçe]. Türkçesi yoksa asıl metin kalır.
  const text = line => el('p', { className: 'cb-line', lang: SITE_LANG === 'tr' && line[1] ? 'tr' : 'en', title: SITE_LANG === 'tr' && line[1] ? line[0] : '', textContent: SITE_LANG === 'tr' && line[1] ? line[1] : line[0] });
  const section = (title, ...inside) => { const all = inside.filter(Boolean); return all.length ? el('section', { className: 'cb-sec' }, el('h2', { textContent: title }), ...all) : null; };
  const bones = n => el('div', { className: 'cb-wait', role: 'status', ariaLabel: _('Yükleniyor') }, ...Array.from({ length: n }, () => el('span', { className: 'ds-bone b2' })));
  const broken = retry => el('div', { className: 'ds-empty', role: 'alert' }, el('b', { textContent: _('Sunucuya ulaşılamadı') }), el('p', { textContent: _('Seçimlerin duruyor. Bağlantını kontrol edip tekrar dene.') }), button(_('Tekrar dene'), retry, 'wb-btn gold'));
  // Yalnız "boss'ta kurulabiliyor mu"; güçlü olup olmadığını Atölye > Hasar > Boss söyler.
  const POTENTIAL = () => ({ yes: [_('Boss\'ta kurulabilir'), 'ok', '✓'], some: [_('Boss\'ta bazen kurulur'), 'warn', '◐'], no: [_('Boss\'ta kurulmaz'), 'bad', '✕'] });
  const named = card => (card.kind === 'mod' ? _('Rare eşya modu') : card.name);

  /* ---------- durum ---------- */
  const LEVEL = 'poegems.mylevel';      // seviye kutusu eşya ve skill önerileriyle (levelgear.js, levelskill.js) ortaktır
  const fit = n => (Number.isInteger(n) && n >= 1 && n <= 100 ? n : 0);
  const myLevel = () => { try { return fit(Number(localStorage.getItem(LEVEL))); } catch { return 0; } };
  function parse() {
    const p = new URLSearchParams(location.search), num = k => (/^\d{1,6}$/.test(p.get(k) || '') ? Number(p.get(k)) : 0);
    return { s: p.get('s') || '', g: p.get('g') || '', f: p.getAll('f').slice(0, 3), t: p.getAll('t').slice(0, 1), a: p.get('a') || '', w: p.getAll('w').slice(0, 3), b: num('b'), boss: p.has('boss'), semi: p.has('semi'), tr: p.get('tr') || '', mine: p.has('mine'), n: num('n'), lv: fit(num('lv')), na: p.has('na'), c: p.get('c') || '', pick: p.get('pick') || '', diag: p.has('diag') };
  }
  function query(s) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(s)) for (const one of [v].flat()) if (one) p.append(k, one === true ? '1' : one);
    return p.toString();
  }
  function go(change, { replace = false } = {}) {
    S = { ...S, c: '', pick: '', diag: false, ...change };
    const q = query(S), url = location.pathname + (q ? '?' + q : '');
    history[replace ? 'replaceState' : 'pushState'](null, '', url);
    window.updateLangLinks?.();
    paint();
  }
  const begun = s => Boolean(s.s || s.g || s.f.length || s.t.length || s.a || s.w.length || s.b || s.boss || s.mine || s.n);

  /* ---------- atölyedeki build (yalnız okunur) ---------- */
  function mine() {
    if (!kit?.current()) return null;
    const b = kit.build(), arms = ['main', 'main2'].map(k => b.slots[k]).filter(Boolean).map(kit.typeOf).filter(Boolean);
    let spirit = b.char.spirit;
    if (spirit === undefined) { try { spirit = JSON.parse(localStorage.getItem('poegems.spirit'))?.pool; } catch { /* bilinmiyor */ } }
    // held: Spirit ayırabilen her şey (gem'ler ve eşyalar); own bunlara pasifleri ekler ve kısaltılabilir.
    const held = [...new Set([...b.skills.flatMap(s => [s.gem, ...(s.supports || []), ...(s.inside || []).map(x => x.gem)]).map(g => 'gem:' + g), ...Object.values(b.slots).filter(x => x?.name).map(x => 'unique:' + x.name)])];
    return { held: held.slice(0, 60), ...(Number.isInteger(b.char.points) && { points: b.char.points }), ...(b.extra?.sets && { sets: b.extra.sets }), own: [...held, ...b.nodes.map(n => 'node:' + n)].slice(0, 118),
      cls: b.char.cls || '', asc: b.char.asc || '', nodes: b.nodes.slice(0, 200), weapon: arms, build: BenchData.payload(b, SITE_LANG), ...(Number.isInteger(b.char.level) && { level: b.char.level }), ...(Number.isInteger(Number(spirit)) && Number(spirit) > 0 && { spirit: Number(spirit) }) };
  }
  function wish(s = S) {
    const m = mine(), body = { style: s.s, goal: s.g, from: s.f, to: s.t, asc: s.a, weapon: s.w, boss: s.boss, semi: s.semi, trust: s.tr, seed: s.n };
    if (s.b) body.buttons = s.b;
    if (s.lv) { body.cap = s.lv; body.noasc = s.na; }
    if (s.a && !s.s && !s.g && !s.f.length && !s.t.length) body.mode = 'asc';
    if (s.w.length && !s.s && !s.g && !s.f.length && !s.t.length && !s.a) body.mode = 'weapon';
    if (s.mine && m) { body.own = m.own; body.mode = 'build'; if (m.asc) body.asc = s.a || m.asc; if (m.level) body.level = m.level; }
    return body;
  }

  /* ---------- ilk ekran ---------- */
  const PICKS = () => ({ skill: [_('Bir skill\'den'), _('Bu skill neleri başlatabilir?'), ['skill']], item: [_('Bir eşyadan'), _('Elindeki unique ne işe yarar?'), ['unique']], weapon: [_('Silahımdan'), _('Silahına uyan zincirler')], asc: [_('Ascendancy\'mden'), _('Sınıfının özel güçleri')],
    goal: [_('Sonuçtan geriye'), _('Ne olsun istediğini seç, yolu bulunsun')], two: [_('İki parçayı bağla'), _('Aralarında bir yol var mı?'), ['skill', 'unique', 'support', 'passive', 'ascendancy']] });
  function home() {
    const card = s => {
      const pic = el('span', { className: 'cb-pic', ariaHidden: 'true' });
      return [el('button', { type: 'button', className: 'cb-style', onclick: () => go({ ...blank(), s: s.key }) }, pic, el('b', { textContent: s.name }), el('span', { textContent: s.about })), pic, s.key];
    };
    const front = info.styles.filter(s => s.front).map(card), rest = info.styles.filter(s => !s.front);
    const others = el('div', { className: 'cb-styles', hidden: true });
    const open = button(_('Bütün oynanışlar ({0})', info.styles.length), () => { const cards = rest.map(card); put(others, ...cards.map(c => c[0])); others.hidden = false; open.remove(); art(cards); others.querySelector('button').focus(); }, 'wb-btn');
    const now = kit.current();
    put(box, el('header', { className: 'cb-hero' }, el('h1', { textContent: _('Nasıl bir build oynamak istiyorsun?') }), el('p', { textContent: _('Bir oynayış seç. Oyunun metinlerini tarayıp birbirini başlatan skill, eşya ve pasiflerden gerçek zincirler çıkaralım.') }), button(_('Beni şaşırt'), surprise, 'wb-btn gold cb-big')),
      el('div', { className: 'cb-center' }, levelSwitch()), el('div', { className: 'cb-styles' }, ...front.map(c => c[0])), others, el('div', { className: 'cb-center' }, open),
      el('h2', { className: 'cb-h', textContent: _('Ya da elindekinden başla') }),
      el('div', { className: 'cb-starts' }, ...Object.entries(PICKS()).map(([key, [name, say]]) => el('button', { type: 'button', className: 'cb-start', onclick: () => go({ ...blank(), pick: key }) }, el('b', { textContent: name }), el('span', { textContent: say }))),
        now ? el('button', { type: 'button', className: 'cb-start', onclick: () => go({ ...blank(), mine: true }) }, el('b', { textContent: _('Şu anki build\'imden') }), el('span', { textContent: now })) : null),
      el('p', { className: 'cb-foot' }, _('Zincirler oyun {0} metinlerinden kurallarla bulundu; hiçbiri elle yazılmadı ve oyunda denenmedi.', info.version), ' ', el('a', { href: L('/kombo') + '?diag=1', textContent: _('Neler tarandı?'), onclick: e => { e.preventDefault(); go({ ...blank(), diag: true }); } })));
    art(front);
  }
  // Resimler gerçekten bulunan bir zincirden gelir; sırayla istenir ki sunucu tek seferde yüklenmesin.
  async function art(cards) {
    for (const [, pic, key] of cards) {
      if (!pic.isConnected) return;
      try { const got = await ask('art', { style: key }); if (got.img) put(pic, el('img', { src: got.img, alt: '' })); } catch { return; }
    }
  }
  const blank = () => ({ s: '', g: '', f: [], t: [], a: '', w: [], b: 0, boss: false, semi: false, tr: '', mine: false, n: 0, lv: S?.lv || 0, na: S?.na || false });      // seviye seçimi başa dönünce de kalır
  const surprise = () => go({ ...blank(), n: 1 + Math.floor(Math.random() * 999999) });

  /* ---------- seçici: bir soru, bir cevap ---------- */
  function finder(kinds, onpick) {
    const input = el('input', { type: 'search', className: 'cb-input', placeholder: _('Adını yaz'), ariaLabel: _('Adını yaz'), autocomplete: 'off', maxLength: 60 }), out = el('div', { className: 'cb-found' });
    let turn = 0, wait = 0;
    const run = async () => {
      const now = ++turn;
      let got;
      try { got = await ask('find', { text: input.value.trim(), kinds }); } catch { if (now === turn) put(out, note(_('Arama yapılamadı, tekrar dene.'), 'bad')); return; }
      if (now !== turn) return;
      put(out, ...(got.list.length ? got.list.map(c => el('button', { type: 'button', className: 'cb-hit', onclick: () => onpick(c) }, picture(c, 40), el('span', {}, el('b', { lang: 'en', textContent: c.name }), el('small', { textContent: c.kindName })))) : [note(_('Zincire girebilen böyle bir parça yok.'))]));
    };
    input.oninput = () => { clearTimeout(wait); wait = setTimeout(run, 180); };
    run();
    return el('div', { className: 'cb-finder' }, input, out);
  }
  function picker() {
    const [name, say, kinds] = PICKS()[S.pick] || PICKS().skill, body = el('div', { className: 'cb-pickbody' });
    const chips = (list, act) => el('div', { className: 'cb-chips' }, ...list.map(x => button(x.name, () => act(x), 'cb-chip', { lang: x.lang || '' })));
    if (S.pick === 'weapon') put(body, chips(info.weapons.map(w => ({ name: w, lang: 'en' })), x => go({ ...blank(), w: [x.name] })));
    else if (S.pick === 'goal') put(body, chips(info.goals, x => go({ ...blank(), g: x.key })));
    else if (S.pick === 'asc') { const groups = Map.groupBy ? Map.groupBy(info.ascs, a => a.cls) : info.ascs.reduce((m, a) => m.set(a.cls, [...(m.get(a.cls) || []), a]), new Map()); put(body, ...[...groups].map(([cls, list]) => el('div', { className: 'cb-group' }, el('h3', { lang: 'en', textContent: cls }), chips(list.map(a => ({ ...a, lang: 'en' })), x => go({ ...blank(), a: x.id }))))); }
    else if (S.pick === 'two') {
      const first = c => put(body, el('p', { className: 'cb-first' }, picture(c, 36), el('b', { lang: 'en', textContent: c.name }), ' → ?'), finder(kinds, d => go({ ...blank(), f: [c.id], t: [d.id] })));
      put(body, finder(kinds, first));
    } else put(body, finder(kinds, c => go({ ...blank(), f: [c.id] })));
    put(box, el('div', { className: 'cb-bar' }, button('← ' + _('Başa dön'), () => go(blank()))), el('header', { className: 'cb-hero small' }, el('h1', { textContent: name }), el('p', { textContent: say })), body);
    body.querySelector('input')?.focus();
  }

  /* ---------- liste ---------- */
  /* Tamamı mı, yalnız yazılan seviyeye kadar açılan parçalarla kurulanlar mı. Sınır isteğe bağlıdır; varsayılan tamamı. */
  function levelSwitch() {
    const input = el('input', { type: 'number', min: 1, max: 100, inputMode: 'numeric', value: S.lv || myLevel() || '', placeholder: _('Seviye'), ariaLabel: _('Karakterinin seviyesi') });
    const use = () => {
      const n = fit(Number(input.value));
      if (!n) { input.setCustomValidity(_('1 ile 100 arasında bir seviye yaz.')); input.reportValidity(); input.focus(); return; }
      try { localStorage.setItem(LEVEL, n); } catch { /* kayıt kapalı */ }
      if (n !== S.lv) go({ lv: n });
    };
    input.oninput = () => input.setCustomValidity('');
    const choice = (label, on, onclick) => el('button', { type: 'button', className: on ? 'on' : '', ariaPressed: String(on), onclick, textContent: label });
    return el('form', { className: 'cb-lv', noValidate: true, onsubmit: e => { e.preventDefault(); use(); } }, el('div', { className: 'cb-lvs', role: 'group', ariaLabel: _('Hangi kombolar listelensin?') }, choice(_('Tamamını gör'), !S.lv, () => S.lv && go({ lv: 0, na: false })), choice(_('Seviyeme göre'), Boolean(S.lv), use)),
      input, S.lv ? el('button', { className: 'wb-btn small', textContent: _('Uygula') }) : null, S.lv ? el('label', { className: 'cb-check' }, el('input', { type: 'checkbox', checked: S.na, onchange: e => go({ na: e.target.checked }) }), _('Ascendancy\'m yok')) : null, S.lv ? note(_('Yalnız {0}. seviyeye kadar açılan skill, support ve eşyalarla kurulanlar. Pasif puanının yetip yetmediğine bakılmaz.', S.lv)) : null);
  }
  function filters(d) {
    const pill = (label, change) => el('button', { type: 'button', className: 'cb-pill', title: _('Kaldır: {0}', label), onclick: () => go(change) }, label, el('i', { ariaHidden: 'true', textContent: '✕' }));
    const nameOf = id => names.get(id) || id.split(':').pop();
    const on = [S.s && pill(info.styles.find(x => x.key === S.s)?.name || S.s, { s: '' }), S.g && pill(info.goals.find(x => x.key === S.g)?.name || S.g, { g: '' }), ...S.f.map(f => pill(nameOf(f), { f: S.f.filter(x => x !== f) })), ...S.t.map(t => pill('→ ' + nameOf(t), { t: [] })), S.a && pill(info.ascs.find(x => x.id === S.a)?.name || S.a, { a: '' }), ...S.w.map(w => pill(w, { w: [] })),
      S.mine && pill(_('Build\'im'), { mine: false }), S.n && pill(_('Sürpriz'), { n: 0 })].filter(Boolean);
    const pickOne = (label, key, options) => el('label', { className: 'cb-field' }, label, el('select', { onchange: e => go({ [key]: key === 'b' ? Number(e.target.value) : key === 'w' ? [e.target.value].filter(Boolean) : e.target.value }) }, ...options.map(([v, n]) => new Option(n, v, false, String([S[key]].flat()[0] || (key === 'b' ? 0 : '')) === String(v)))));
    const used = [S.b, S.boss, S.semi, S.tr].filter(Boolean).length;
    const deep = el('details', { className: 'cb-deep', open: used > 0 }, el('summary', { textContent: _('Daralt') + (used ? ` (${used})` : '') }), el('div', { className: 'cb-fields' }, ...[
      pickOne(_('Oynanış'), 's', [['', _('Farketmez')], ...info.styles.map(s => [s.key, s.name])]), pickOne('Ascendancy', 'a', [['', _('Farketmez')], ...info.ascs.map(a => [a.id, `${a.name} (${a.cls})`])]), pickOne(_('Silah'), 'w', [['', _('Farketmez')], ...info.weapons.map(w => [w, w])]),
      pickOne(_('En çok kaç tuş'), 'b', [[0, _('Farketmez')], [1, '1'], [2, '2'], [3, '3']]), pickOne(_('Güven'), 'tr', [['', _('Hepsi')], ['conditional', _('Deneysel olmasın')], ['verified', _('Yalnız metinle doğrulanmış')]]),
      el('label', { className: 'cb-check' }, el('input', { type: 'checkbox', checked: S.boss, onchange: e => go({ boss: e.target.checked }) }), _('Tek başına boss\'ta da çalışsın')),
      S.s === 'walk' ? el('label', { className: 'cb-check' }, el('input', { type: 'checkbox', checked: S.semi, onchange: e => go({ semi: e.target.checked }) }), _('Bir tuşla başlayanları da göster (yarı otomatik)')) : null].filter(Boolean)));
    return el('div', { className: 'cb-tools' }, el('div', { className: 'cb-bar' }, button('← ' + _('Başa dön'), () => go(blank())), ...on, button(S.n ? _('Yeniden şaşırt') : _('Beni şaşırt'), surprise, 'wb-btn small gold')), levelSwitch(), deep, d ? el('p', { className: 'cb-count', role: 'status', textContent: d.total ? _p(d.total, '{0} farklı kombo bulundu') : '' }) : null);
  }
  const names = new Map();
  const atLevel = x => el('span', { className: 'cb-at', title: x.unsaid.length ? _('Seviye şartı oyun verisinde yazmayan: {0}', x.unsaid.join(', ')) : _('Zincirdeki bütün parçaların açıldığı seviye') }, _('Sv {0}', x.at) + '+' + (x.unsaid.length ? ' ?' : '') + (x.asc ? ' · Ascendancy' : '') + (x.pas ? ' · ' + _('pasif') : ''));
  function comboCard(x) {
    for (const s of x.steps) names.set(s.card.id, named(s.card));
    const boss = POTENTIAL()[x.boss], flow = x.steps.flatMap((s, i) => [el('span', { className: 'cb-mini' + (s.press ? ' press' : ''), title: s.press ? _('{0}: tuşuna sen basarsın', named(s.card)) : named(s.card) }, picture(s.card, 46), s.press ? el('b', { textContent: s.press }) : null), i < x.steps.length - 1 ? el('i', { className: 'cb-to ' + s.trust, ariaHidden: 'true', textContent: '→' }) : null]).filter(Boolean);
    return el('a', { className: 'cb-card', href: L('/kombo') + '?' + query({ ...S, c: x.id }), onclick: e => { if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return; e.preventDefault(); e.stopPropagation(); go({ c: x.id }); } },
      el('div', { className: 'cb-flow' }, ...flow), el('h3', {}, x.title.first, ' → ', el('span', { lang: 'en', textContent: x.title.end })), x.title.pay ? el('p', { className: 'cb-pay', textContent: x.title.pay }) : null,
      el('dl', {}, ...[[_('Sen'), x.keys ? [x.start, ...x.press].filter(Boolean).join(' + ') : `${x.start} (${_('tuşa basmazsın')})`], [_('Önceden aç'), x.ready.join(', ')], [_('Kendiliğinden'), x.auto.join(', ')], [_('Yalnız takılı'), x.worn.join(', ')]].filter(r => r[1]).flatMap(([k, v]) => [el('dt', { textContent: k }), el('dd', { textContent: v })]), x.needs.length ? el('dt', { textContent: _('Eksik') }) : null, x.needs.length ? el('dd', { className: 'warn', textContent: x.needs.map(n => n.what).join(', ') }) : null),
      x.filled?.length ? el('p', { className: 'cb-held' }, _('Build\'indeki {0} ile tamamlandı', x.filled.join(', '))) : null,
      x.have.some(h => h.fresh.length) ? el('p', { className: 'cb-held' }, _('Build\'inde zaten var: {0}', x.have.filter(h => h.fresh.length).map(h => `${h.event} (${h.by.map(b => b.card.name).join(', ')})`).join(', '))) : null,
      el('div', { className: 'cb-marks' }, trust(x.trust, x.trustName), el('span', { className: 'cb-trust ' + boss[1] }, el('i', { ariaHidden: 'true', textContent: boss[2] }), boss[0]), atLevel(x), el('span', { className: 'cb-own', textContent: x.levelName }), x.state ? el('span', { className: 'cb-state ' + STATE[x.state.key][0] }, el('i', { ariaHidden: 'true', textContent: STATE[x.state.key][1] }), x.state.name) : null, x.mine ? el('span', { className: 'cb-own', textContent: _('{0} parçanın {1} tanesi sende', x.total, x.mine) }) : null, x.more ? el('span', { className: 'cb-own', textContent: _p(x.more, '+{0} benzeri') }) : null));
  }
  // Gezilen listeler: komboya girip dönünce yüklenmiş kartlar ve kaydırma yeri aynen geri gelir.
  const lists = new Map();
  let open = null, seen = '';
  async function results(turn, from = '') {
    if (S.mine && !kit.current()) { put(box, filters(null), el('div', { className: 'ds-empty' }, el('b', { textContent: _('Açık bir build yok') }), el('p', { textContent: _('Önce Atölye\'de bir build aç ya da başka bir yerden başla.') }), el('a', { className: 'wb-btn gold', href: L('/atolye'), textContent: _('Atölyeyi aç') }))); return; }
    const m = mine(), { own: _unused, ...me } = m || {}, body = { ...wish(), ...(m && { me }) }, key = JSON.stringify(body), kept = from && lists.get(key);
    if (!kept) put(box, filters(null), bones(4));
    const d = kept ? kept.d : await ask('search', body);
    if (turn !== call) return;
    rows = kept ? kept.rows : d.list; total = d.total;
    const list = el('div', { className: 'cb-list' }, ...rows.map(comboCard));
    more = button(_('Daha fazla göster'), async () => {
      more.disabled = true;
      try { const next = await ask('search', { ...body, page: Math.floor(rows.length / d.size) }); rows = [...rows, ...next.list]; list.append(...next.list.map(comboCard)); } catch { /* düğme durur, yeniden basılır */ }
      if (open?.key === key) open.rows = rows;
      more.disabled = false; more.hidden = rows.length >= total;
    }, 'wb-btn');
    more.hidden = rows.length >= total;
    const cut = d.cut.reduce((n, c) => n + c.n, 0);
    const why = cut ? el('details', { className: 'cb-deep' }, el('summary', { textContent: _p(cut, '{0} deneme elendi, neden?') }), el('ul', { className: 'cb-plain' }, ...d.cut.map(c => el('li', {}, el('b', { textContent: c.n + ' ' }), c.why)))) : null;
    const plain = d.plain ? note(_('Bu Ascendancy\'nin düğümlerinde bir olaya bağlanan satır yok. Aşağıdakiler onunla da kurulabilen genel zincirlerdir.')) : null;
    put(box, filters(d), plain, rows.length ? list : el('div', { className: 'ds-empty' }, el('b', { textContent: S.t.length ? _('Bu iki parça arasında metinle kanıtlanan bir yol bulunamadı') : _('Bu seçimle çalışan bir zincir bulunamadı') }), el('p', { textContent: _('Uydurma bir sonuç göstermiyoruz. Şunlardan birini kaldırırsan sonuç var:') }),
      ...(d.other?.length ? d.other.map(o => button(`${o.say} (${o.n})`, () => go({ [{ style: 's', goal: 'g', asc: 'a', weapon: 'w', buttons: 'b', boss: 'boss', trust: 'tr', to: 't', cap: 'lv', noasc: 'na' }[o.drop]]: { weapon: [], to: [], buttons: 0, boss: false, cap: 0, noasc: false }[o.drop] ?? '' }))) : [note(_('Tek bir seçimi kaldırmak da yetmiyor. Başka bir yerden başla.'))])),
      el('div', { className: 'cb-center' }, more), why);
    open = { key, d, rows, y: kept ? kept.y : 0, list };
    lists.delete(key); lists.set(key, open);
    if (lists.size > 8) lists.delete(lists.keys().next().value);
    if (!kept) return;
    scrollTo(0, kept.y);
    const card = list.children[rows.findIndex(x => x.id === from)];
    if (card) { card.classList.add('last'); card.focus({ preventScroll: true }); if (card.getBoundingClientRect().bottom < 60 || card.getBoundingClientRect().top > innerHeight) card.scrollIntoView({ block: 'center' }); }
  }

  /* ---------- tek kombo ---------- */
  function chain(d) {
    const proof = el('div', { className: 'cb-proof', role: 'region', ariaLabel: _('Bağın kanıtı') });
    const open = i => {
      const k = d.links[i];
      for (const [n, b] of [...flow.querySelectorAll('.cb-edge')].entries()) b.ariaExpanded = String(n === i);
      put(proof, el('div', { className: 'cb-proofhead' }, el('b', {}, el('span', { lang: 'en', textContent: k.by }), ` → ${k.event} → `, el('span', { lang: 'en', textContent: k.on })), trust(k.trust, k.trustName)), el('dl', { className: 'cb-why' }, ...k.proof.flatMap(r => [el('dt', { textContent: r.name }), el('dd', { className: r.ok === 'some' ? 'some' : '', textContent: (r.ok === 'some' ? '◐ ' : '') + r.say })])), el('div', { className: 'cb-two' }, el('div', {}, el('small', { textContent: _('{0} şunu yapar', k.by) }), text(k.made)), el('div', {}, el('small', { textContent: _('{0} bunu bekler', k.on) }), text(k.used))),
        k.when?.length ? el('ul', { className: 'cb-plain' }, ...(k.when || []).map(w => el('li', { textContent: _('Koşul: {0}', typeof w === 'string' ? w : w.name || w.text || '') }))) : null);
    };
    const flow = el('div', { className: 'cb-chain' }, ...(d.start ? [el('div', { className: 'cb-node begin' + (d.startPress ? '' : ' auto') }, el('b', { textContent: d.start }), el('small', { textContent: _('Başlangıç') }), d.startPress ? el('span', { className: 'cb-hand' }, el('i', { textContent: 1 }), _('Sen yaparsın')) : null), el('i', { className: 'cb-begin', ariaHidden: 'true', textContent: '→' })] : []), ...d.steps.flatMap((s, i) => [el('div', { className: 'cb-node' + (s.auto ? ' auto' : '') }, picture(s.card, 64), el('b', { lang: 'en', textContent: named(s.card) }), el('small', { textContent: s.role }), s.press ? el('span', { className: 'cb-hand' }, el('i', { textContent: s.press }), _('Sen basarsın')) : el('span', { className: 'cb-who', textContent: s.job })),
      d.links[i] ? el('button', { type: 'button', className: 'cb-edge ' + d.links[i].trust, ariaExpanded: 'false', title: _('Bu bağın kanıtını göster'), onclick: () => open(i) }, el('span', { textContent: d.links[i].event }), el('i', { ariaHidden: 'true' }), el('small', { textContent: TRUST[d.links[i].trust][1] + ' ' + d.links[i].trustName })) : null]).filter(Boolean));
    if (d.links.length) open(0);
    const loop = d.loopInfo && el('p', { className: 'cb-loop' }, el('b', { textContent: `↺ ${d.loopInfo.event}: ${d.loopInfo.name}. ` }), d.loopInfo.why, ' ', _('Son adım {0}. adımı yeniden başlatabilir.', d.loopInfo.to + 1));
    return el('div', { className: 'cb-chainbox' }, flow, loop, d.links.length ? proof : null, d.also.length ? el('details', { className: 'cb-deep' }, el('summary', { textContent: _p(d.also.length, 'Aynı parçalar arasında {0} yan bağ daha var') }), ...d.also.map(a => el('div', { className: 'cb-also' }, el('b', { lang: 'en', textContent: `${a.from} → ${a.to} ` }), el('small', { textContent: a.event }), text(a.line)))) : null);
  }
  async function swap(d, i, holder) {
    put(holder, bones(1));
    let got;
    try { got = await ask('swap', { ...wish(), id: d.id, at: i }); } catch { return put(holder, note(_('Yüklenemedi, tekrar dene.'), 'bad')); }
    put(holder, note(_('Hepsi aynı olayla başlar, aynı işi yapar ve zincirin geri kalanına uyar. Seçince kombo onunla yeniden kurulur.')), ...got.list.map(o => el('button', { type: 'button', className: 'cb-hit', onclick: () => go({ c: o.id }) }, picture(o.card, 40), el('span', {}, el('b', { lang: 'en', textContent: named(o.card) }), o.line ? text(o.line) : null), trust(o.trust, o.trustName))), got.lost?.length ? el('details', { className: 'cb-deep' }, el('summary', { textContent: _p(got.lost.reduce((n, r) => n + r.n, 0), '{0} parça elendi, neden?') }), el('ul', { className: 'cb-plain' }, ...got.lost.map(r => el('li', {}, r.why, ' ', el('span', { lang: 'en', textContent: `(${r.names.join(', ')}${r.n > r.names.length ? ' …' : ''})` }))))) : null);
  }
  async function fill(d, n, holder) {
    put(holder, bones(1));
    let got;
    try { got = await ask('fill', { ...wish(), id: d.id, events: n.events, own: mine()?.own || [] }); } catch { return put(holder, note(_('Yüklenemedi, tekrar dene.'), 'bad')); }
    put(holder, ...(got.list.length ? got.list.map(o => el('div', { className: 'cb-hit' }, picture(o.card, 36), el('span', {}, el('b', { lang: 'en', textContent: named(o.card) }), o.mine ? el('small', { className: 'cb-held', textContent: ' ' + _('Build\'inde var') }) : null, text(o.line)), o.id ? button(_('Zincire ekle'), () => go({ c: o.id })) : null)) : [note(_('Bu komboyla birlikte takılabilen bir kaynak bulunamadı.'))]));
  }
  async function detail(turn) {
    put(box, el('div', { className: 'cb-bar' }, back()), bones(5));
    const m = mine(), { own = [], ...me } = m || {}, d = await ask('combo', { ...wish(), id: S.c, own, ...(m && { me }) });
    if (turn !== call) return;
    if (d.old || d.bad) {
      const pieces = d.pieces || [], list = d.list || [];
      return put(box, el('div', { className: 'cb-bar' }, back()), el('div', { className: 'ds-empty' }, el('b', { textContent: d.bad === 'changed' || d.old ? _('Bu eski bağlantı artık geçerli değil') : _('Bu kombo kurulamıyor') }), el('p', { textContent: d.why }), ...(d.notes || []).map(n => el('p', { textContent: n })), pieces.length ? el('div', { className: 'cb-row cb-left' }, ...pieces.map(c => el('span', { className: 'cb-owned' }, picture(c, 32), named(c)))) : null,
          pieces.length ? button(_('Bu parçalarla yeniden ara'), () => go({ ...blank(), f: [pieces[0].id], t: pieces.length > 1 ? [pieces.at(-1).id] : [] }), 'wb-btn gold') : button(_('Başa dön'), () => go(blank()), 'wb-btn gold')),
        list.length ? section(_('Aynı parçalardan bugün çıkan kombolar'), el('div', { className: 'cb-list' }, ...list.map(comboCard))) : null);
    }
    if (d.link?.id && d.link.id !== S.c) { S.c = d.link.id; history.replaceState(null, '', location.pathname + '?' + query(S)); }      // eski biçimdeki bağlantı kalıcı kimliğe döner
    for (const s of d.steps) names.set(s.card.id, named(s.card));
    const how = el('ol', { className: 'cb-steps' }, ...d.steps.map((s, i) => {
      const holder = el('div', { className: 'cb-swaps' });
      return el('li', {}, picture(s.card, 44), el('div', {}, el('p', { className: 'cb-say' }, s.press ? el('span', { className: 'cb-hand' }, el('i', { textContent: s.press }), _('Sen basarsın')) : null, s.say), ...(s.calc || []).map(c => el('p', { className: 'cb-calc', textContent: c })), s.line ? text(s.line) : null, s.giver ? el('p', { className: 'cb-note' }, _('Veren: '), el('b', { lang: 'en', textContent: named(s.giver) }), ` (${s.giver.kindName}${s.giver.ascName ? ', ' + s.giver.ascName : ''})`) : null, [...s.flows, ...s.effects].length ? el('p', { className: 'cb-note', textContent: [...s.flows, ...s.effects].join(' · ') }) : null,
        s.facets.length ? el('details', { className: 'cb-deep' }, el('summary', { textContent: _('Hasarı ve etkileri') }), el('dl', { className: 'cb-why' }, ...s.facets.flatMap(f => [el('dt', { textContent: f.name }), el('dd', { textContent: f.list.join(', ') })]))) : null,
        el('div', { className: 'cb-row' }, s.must ? el('span', { className: 'cb-tag', textContent: _('Bu zincirde yerine geçen bulunamadı') }) : el('span', { className: 'cb-tag', textContent: _('Değiştirilebilir') }), s.swap ? button(_p(s.swap, s.swap >= 30 ? 'Yerine ne koyabilirim? ({0}+)' : 'Yerine ne koyabilirim? ({0})'), e => { e.target.remove(); swap(d, i, holder); }) : null), holder));
    }));
    const OK = { yes: ['ok', '✓', _('Tamam')], no: ['bad', '✕', _('Eksik')], unknown: ['unk', '?', _('Bilinmiyor')], some: ['warn', '◐', _('Bazen')] };
    const line = (state, title, say) => el('li', { className: OK[state][0] }, el('i', { textContent: OK[state][1], title: OK[state][2], ariaLabel: OK[state][2] }), el('span', {}, title ? el('b', { textContent: title + ': ' }) : null, say));
    const needs = d.needs.map(n => { const holder = el('div', {}); return el('div', { className: 'cb-need' }, el('p', {}, el('b', { textContent: n.what }), ' · ', _('isteyen: {0}', n.by)), n.say ? note(n.say) : null, n.line ? text(n.line) : null, button(_('Kim sağlayabilir?'), e => { e.target.remove(); fill(d, n, holder); }), holder); });
    const scenes = section(_('Haritada ve boss\'ta çalışır mı?'), el('ul', { className: 'cb-checks' }, ...d.scenes.map(s => line(s.level, s.name, s.say))), el('details', { className: 'cb-deep' }, el('summary', { textContent: _('Tek boss\'ta ayrıntı') }), el('ul', { className: 'cb-checks' }, ...d.bossRows.map(r => line(r.ok, '', r.say)))));
    put(box, el('div', { className: 'cb-bar' }, back(), button(_('Bağlantıyı kopyala'), async e => { try { await navigator.clipboard.writeText(location.href); e.target.textContent = _('Kopyalandı'); } catch { e.target.textContent = _('Kopyalanamadı'); } })),
      el('header', { className: 'cb-top' }, el('div', {}, el('h1', {}, d.title.first, ' → ', el('span', { lang: 'en', textContent: d.title.end })), el('p', {}, trust(d.trust, d.trustName), ' ', d.trustSay), el('p', {}, el('b', { textContent: d.levelName + ': ' }), d.levelSay), el('p', {}, el('b', { textContent: _('Kurabileceğin seviye') + ': ' }), _('Sv {0}', d.at) + '+' + (d.asc ? ' · Ascendancy' : '') + (d.pas ? ' · ' + _('pasif') : ''), d.unsaid.length ? ' · ' + _('Seviye şartı oyun verisinde yazmayan: {0}', d.unsaid.join(', ')) : '')), button(_('Atölyeye aktar'), () => move(d), 'wb-btn gold cb-big')),
      d.link?.say ? el('div', { className: 'cb-risk', role: 'status' }, el('p', { textContent: d.link.say }), ...d.link.notes.map(n => el('p', { textContent: n }))) : null,
      chain(d), prepared(d, m, needs, line),
      d.have.length ? section(_('Build\'inde bunu sağlayan var'), ...d.have.map(h => el('div', { className: 'cb-need' }, el('p', {}, el('b', { textContent: h.event }), ' · ', el('b', { lang: 'en', textContent: h.by.map(b => named(b.card)).join(', ') })), ...h.by.map(b => text(b.line)), h.fresh.length ? note(_('{0} için şunlar şart değil: {1}. Önce build\'indekinin koşulu sana yetiyor mu ona bak.', h.event, h.fresh.join(', '))) : null,
        button(_('Build\'indekiyle ara'), () => go({ ...blank(), f: [h.by[0].card.id], t: [h.to] }))))) : null,
      el('div', { className: 'cb-cols' }, el('div', {}, section(_('Nasıl çalışır?'), d.start ? el('p', { className: 'cb-say' }, d.startPress ? el('span', { className: 'cb-hand' }, el('i', { textContent: 1 }), _('Sen yaparsın')) : null, _('Başlangıç: {0}', d.start)) : null, how), d.energy.length ? section('Energy', ...d.energy.flatMap(e => e.say.map(s => note(s)))) : null),
        el('div', {}, scenes,
          section(_('Karakter kontrolleri'), d.me.length ? el('ul', { className: 'cb-checks' }, ...d.me.map(r => line(r.ok, '', r.say))) : note(_('Parçaların kendisi dışında bilinen bir şart yok.')),
            d.spirit ? el('div', { className: 'cb-budget' }, el('b', { textContent: 'Spirit' }), el('dl', {}, ...d.spirit.rows.map(r => el('div', { className: r.key === 'short' && r.value ? 'bad' : '' }, el('dt', { textContent: r.name }), el('dd', { textContent: r.value ?? '?' })))), ...d.spirit.notes.map(n => note(n))) : null),
          section(_('Ne zaman durur?'), d.stops.length ? el('ul', { className: 'cb-plain' }, ...d.stops.map(s => el('li', { textContent: s }))) : note(_('Metinde zinciri durduran bir şart yazmıyor.'))),
          el('details', { className: 'cb-deep' }, el('summary', { textContent: _('Değerlendirme') }), note(_('Ölçülmüş hasar değildir; zincirin yapısından okunan kaba düzeylerdir.')), el('dl', { className: 'cb-scores' }, ...d.scores.flatMap(s => [el('dt', { textContent: s.name }), el('dd', { className: 'l' + s.level, textContent: s.say })]))))));
  }
  /* ---------- kendi karakterinde kurmak: cevabı sunucu verir (comboready.py), burada yalnız gruplara dağıtılır ---------- */
  const STATE = { ready: ['ok', '✓'], fits: ['ok', '✓'], change: ['warn', '⇄'], missing: ['bad', '✕'], unknown: ['unk', '?'], theory: ['unk', '?'] };
  function prepared(d, m, needs, line) {
    const r = d.ready, [tone, sign] = STATE[r.state], short = named;
    const piece = (p, tags = true) => el('li', {}, picture(p.card, 36), el('div', {}, el('b', { lang: 'en', textContent: short(p.card) }), p.slotName ? el('small', { textContent: ' · ' + p.slotName }) : null, tags && p.tags.length ? el('small', { className: 'cb-tags', textContent: p.tags.map(t => t.name).join(' · ') }) : null, ...p.say.map(s => el('small', { className: 'cb-tags', textContent: s }))));
    const group = (title, kids) => (kids.length ? el('div', {}, el('h3', { textContent: title }), el('ul', { className: 'cb-pieces' }, ...kids)) : null);
    const said = (rows, cls, mark) => rows.map(s => el('li', { className: 'say ' + cls }, el('i', { ariaHidden: 'true', textContent: mark }), el('span', { textContent: s })));
    const of = (...keys) => r.pieces.filter(p => keys.includes(p.group));
    const have = [...of('have').map(p => piece(p)), ...d.filled.map(f => el('li', { className: 'say ok' }, el('i', { ariaHidden: 'true', textContent: '✓' }), el('span', { textContent: f.by ? `${f.by}: ${f.say}` : f.say }), f.line ? text(f.line) : null))];
    const effect = r.known && r.pieces.some(p => p.slot && p.group === 'get') ? impactBox(d) : null;
    return el('section', { className: 'cb-ready' }, el('header', {}, el('h2', { textContent: _('Karakterinde nasıl kurarsın?') }), el('p', {}, el('span', { className: 'cb-state ' + tone }, el('i', { ariaHidden: 'true', textContent: sign }), r.name), ' ', r.say), note(m ? _('Atölyedeki açık build\'ine göre: {0}', kit.current()) : _('Atölyede bir build açarsan elindekiler ve eksikler burada ayrılır.'))),
      el('div', { className: 'cb-groups' }, group(_('Zaten sahip oldukların'), have), group(r.known ? _('Alman gerekenler') : _('Gereken parçalar'), of('get', 'open').map(p => piece(p))),
        group(_('Değiştirmen gerekenler'), [...r.pieces.filter(p => p.group === 'have' && p.slotName && r.swaps.length).map(p => el('li', { className: 'say ok' }, el('i', { ariaHidden: 'true', textContent: '=' }), el('span', { textContent: _('{0}: {1} kalır', p.slotName, p.card.name) }))),
          ...r.swaps.map(s => el('li', { className: 'say warn' }, el('i', { ariaHidden: 'true', textContent: '⇄' }), el('span', { textContent: _('{0}: {1} çıkar, {2} takılır', s.slotName, s.out.join(' + '), s.in) })))].slice(r.swaps.length ? 0 : 99)),
        group(_('Eksik gereksinimler'), [...said(r.short.map(s => s.say), 'bad', '✕'), ...of('fix').filter(p => !p.told).map(p => el('li', { className: 'say bad' }, el('i', { ariaHidden: 'true', textContent: '✕' }), el('span', { textContent: p.say.join(' ') || p.card.name }))), ...needs.map(n => el('li', { className: 'wide' }, n))]),
        group(_('Doğrulayamadıklarımız'), said(r.open.map(s => s.say), 'unk', '?')), group(_('Senin yapacakların'), said([...(d.startPress ? [d.start] : []), ...r.hand], 'gold', '•'))), effect);
  }
  // Eşya değişince ne gider ne gelir: atölyenin Eşya ve Hasar danışmanları, ilk açılışta sorulur.
  function impactBox(d) {
    const holder = el('div', { className: 'cb-impact' });
    let asked = false;
    const load = async () => {
      if (asked) return;
      asked = true;
      put(holder, bones(2));
      try { put(holder, ...impactView(await ask('impact', { ...wish(), id: d.id, ...sender() }))); } catch { asked = false; put(holder, note(_('Yüklenemedi, tekrar dene.'), 'bad'), button(_('Tekrar dene'), load)); }
    };
    return el('details', { className: 'cb-deep', ontoggle: e => { if (e.target.open) load(); } }, el('summary', { textContent: _('Bu eşyaları takınca ne kazanır, ne kaybederim?') }), holder);
  }
  function impactView(got) {
    const lines = (title, rows) => (rows.length ? [el('b', { textContent: title }), ...rows] : []), say = s => note(s);
    const out = got.list.map(x => el('div', { className: 'cb-need' }, el('p', {}, el('b', { textContent: x.slotName + ': ' }), x.out.length ? _('{0} çıkar, {1} takılır', x.out.join(' + '), x.in) : _('{0} takılır, yuva boş', x.in)),
      x.numbers.length ? el('table', { className: 'cb-table' }, el('tbody', {}, ...x.numbers.map(n => el('tr', {}, el('th', { scope: 'row', textContent: n.name }), el('td', { textContent: `${n.from} → ${n.to}` }), el('td', { className: n.to < n.from ? 'bad' : 'ok', textContent: (n.to > n.from ? '+' : '') + (n.to - n.from) }))))) : null,
      x.numbers.length && x.ranged ? note(_('Aralıklı satırların ortası alındı; gerçek değer eşyanın kendi zarına bağlıdır.')) : null,
      ...lines(_('Kaybettiklerin'), x.lost.map(r => text(r.line))), ...lines(_('Azalanlar'), x.weaker.map(r => el('div', { className: 'cb-pair' }, text(r.old), text(r.line)))), ...lines(_('Kazandıkların'), [...x.fresh.map(g => note(_('Skill verir: {0}', g))), ...x.gained.map(r => text(r.line))]),
      ...lines(_('Etkilenen skill\'lerin'), [...x.skills.map(s => note(_('{0} bu eşyayla kullanılamaz.', s), 'bad')), ...x.grants.map(s => note(_('{0} çıkan eşyayla gider.', s), 'bad'))]), ...lines(_('Dikkat'), x.stops.map(say))));
    const D = got.damage, PART = { gone: _('kalkar'), new: _('yeni') };
    if (D) out.push(el('div', { className: 'cb-need' }, el('b', { textContent: _('Hasara etkisi') }), D.invalid ? note(_('Karşılaştırma yapılamaz: ana skill\'in bu haliyle çalışmıyor.'), 'bad') : null, ...D.parts.map(p => note(`${p.name}: ` + (PART[p.change] || [p.was.join('/') === p.types.join('/') ? p.types.join(' + ') : `${p.was.join(' + ')} → ${p.types.join(' + ')}`, p.ratio === null ? _('oran hesaplanamıyor') : !p.ratio ? _('Vuruş aynı') : `${p.ratio > 0 ? '+' : ''}${p.ratio}%`].join(' · ')) + (p.why ? '. ' + p.why : ''))),
      ...lines(_('Açılan bağlar'), D.chains.gained.map(say)), ...lines(_('Kopan bağlar'), [...new Set([...D.chains.lost, ...D.chains.broken.map(b => b.text || b.name || b)])].filter(b => typeof b === 'string').map(say))));
    return out.length ? out : [note(_('Eşyanın etkisi okunamadı.'))];
  }
  const back = () => button('← ' + (begun(S) ? _('Kombolara dön') : _('Başa dön')), () => go({}));

  /* ---------- atölyeye aktarma: pencere Keşfet'inkidir (ExploreMove) ---------- */
  const sender = () => { const m = mine(); if (!m) return {}; const { own, ...me } = m; return { own, me }; };
  function move(d) {
    ExploreMove(() => ask('transfer', { ...wish(), id: d.id, ...sender() }), async (t, current) => {
      const skeleton = note(_('Bu bir iskelettir, bitmiş build değildir: destek gem\'ler, savunma ve öteki eşyalar sana kalır.'));
      const risk = t.risk ? el('p', { className: 'cb-risk', role: 'alert' }, trust(t.trust, t.trustName), ' ', t.risk) : null, r = t.ready, plain = (title, rows) => (rows.length ? [el('b', { textContent: title }), el('ul', { className: 'cb-plain' }, ...rows.map(x => el('li', { textContent: x })))] : []);
      // Kombo sayfasıyla aynı hazırlık cevabı; burada ikinci bir denetim yapılmaz.
      return el('div', { className: 'cb-move' }, risk, el('p', {}, el('span', { className: 'cb-state ' + STATE[r.state][0] }, el('i', { ariaHidden: 'true', textContent: STATE[r.state][1] }), r.name), ' ', r.say), skeleton,
        current ? el('div', { className: 'cb-need' }, ...plain(_('Zaten sahip oldukların'), r.pieces.filter(p => p.group === 'have').map(p => p.card.name)), ...plain(_('Boş yere eklenecekler'), [...Object.entries(r.merge).map(([, name]) => name), ...t.skills.filter(s => !kit.build().skills.some(x => x.gem === s.gem)).map(kit.carrying), ...t.skills.flatMap(s => { const now = kit.build().skills.find(x => x.gem === s.gem); return now ? BenchData.seat(now, s).map(g => _('{0} ({1} içine)', kit.gemName(g), kit.gemName(s.gem))) : []; })]),
          ...plain(_('Değiştirmen gerekenler (kendiliğinden değişmez)'), r.swaps.map(s => _('{0}: {1} çıkar, {2} takılır', s.slotName, s.out.join(' + '), s.in)))) : null,
        ...plain(_('Eksik gereksinimler'), r.short.map(s => s.say)), ...plain(_('Doğrulayamadıklarımız'), r.open.map(s => s.say)));
    });
  }

  /* ---------- tanı ---------- */
  async function diagnostics(turn) {
    put(box, el('div', { className: 'cb-bar' }, button('← ' + _('Başa dön'), () => go(blank()))), bones(4));
    const d = await ask('diag');
    if (turn !== call) return;
    const table = (heads, list) => el('div', { className: 'cb-scroll' }, el('table', { className: 'cb-table' }, el('thead', {}, el('tr', {}, ...heads.map(h => el('th', { scope: 'col', textContent: h })))), el('tbody', {}, ...list.map(r => el('tr', {}, ...r.map(c => el('td', { textContent: c })))))));
    put(box, el('div', { className: 'cb-bar' }, button('← ' + _('Başa dön'), () => go(blank()))), el('header', { className: 'cb-hero small' }, el('h1', { textContent: _('Neler tarandı?') }), el('p', { textContent: _('Oyun {0}. Bir olaya bağlanmayan parça (yalnız sayı veren satırlar gibi) zincire girmez; burada açıkça sayılır.', d.version) })),
      section(_('Kaynaklar'), table([_('Tür'), _('Okunan parça'), _('Zincire girebilen'), _('Olay bağı bulunmayan'), _('Metin satırı'), _('Mekaniği okunan satır')], d.read.map(r => [r.name, r.read, r.pieces, r.silent, d.lines[r.kind]?.all ?? 0, d.lines[r.kind]?.read ?? 0]))),
      section(_('İlişki ağı'), note(_('{0} adım. Şimdiye kadar denenip kurulan bağ: {1} (doğrulanmış {2}, koşullu {3}, deneysel {4}). Bağlar arandıkça kurulur, bu yüzden sayı aramalarla artar.', d.steps, d.edges, d.trust.verified || 0, d.trust.conditional || 0, d.trust.experimental || 0)), table([_('Olay'), _('Kaç adımda geçiyor')], d.events.map(e => [e.name, e.n]))),
      section(_('Elenen denemeler'), d.cut.length ? table([_('Kaç kez'), _('Neden'), _('Örnek')], d.cut.map(c => [c.n, c.why, c.example ? `${c.example.from} → ${c.example.to}` + (c.example.line ? `: ${c.example.line}` : '') : '-'])) : note(_('Henüz arama yapılmadı.'))),
      section(_('Tetikleme sözü geçip de okunamayan satırlar'), note(_('Bunlar aramaya katılmaz. Her türden en çok 12 örnek.')), ...d.unread.map(u => el('details', { className: 'cb-deep' }, el('summary', { textContent: `${u.name} (${u.rows.length})` }), el('ul', { className: 'cb-plain' }, ...u.rows.map(r => el('li', { lang: 'en' }, el('b', { textContent: r.name + ': ' }), r.line)))))));
  }

  /* ---------- çizim ---------- */
  let was = '';
  async function paint() {
    if (S.c && open?.list.isConnected) open.y = scrollY;
    const from = seen;
    seen = S.c && begun(S) ? from && !open?.list.isConnected ? from : S.c : '';      // zincirden zincire geçince dönülecek kart listeden açılandır
    const turn = ++call, now = JSON.stringify([S.c, S.diag, S.pick, begun(S)]);
    if (was && was !== now) scrollTo(0, 0);
    was = now;
    try {
      if (S.diag) await diagnostics(turn);
      else if (S.c) await detail(turn);
      else if (S.pick) picker();
      else if (begun(S)) await results(turn, from);
      else home();
    } catch (error) { console.error('combo', error); if (turn === call) put(box, el('div', { className: 'cb-bar' }, button('← ' + _('Başa dön'), () => go(blank()))), broken(paint)); }
  }
  async function start() {
    kit = Bench.kit;
    box ||= document.getElementById('combos').appendChild(el('div', { className: 'cb' }));
    S = parse(); was = '';
    if (!info) {
      put(box, bones(6));
      try { [info] = await Promise.all([ask('start'), kit.prepare().catch(() => null)]); } catch { return put(box, broken(start)); }
    }
    paint();
  }
  window.openCombos = start;
})();
