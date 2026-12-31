/* /deneme sayfası: Deneme Alanı (hesap lab.py'de). Bir skill, bir kukla; her seferinde tek kart denenir. Eski ve yeni hâl iki can çubuğunda yarışır,
   yanında ne değiştiği ve neden yazar. "Kalsın" denen kart sonraki denemelere de girer. */
const openLab = (() => {
  const KEEP = 'poegems.lab', LEVEL = 'poegems.mylevel', ROOM = 5, SHOW = 3, RACE = 4500;       // RACE: uzun süren çubuğun ekrandaki süresi (ms)
  const TABS = () => [['s', _('Support')], ['w', _('Silah')], ['n', _('Pasif ağaç')]];
  const ask = body => fetch('/api/bench', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...body, lang: SITE_LANG }) }).then(r => (r.ok ? r.json() : Promise.reject(new Error(r.status))));
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData;
  const say = n => { const text = n >= 100 ? String(Math.round(n)) : n.toFixed(1).replace(/\.0$/, ''); return SITE_LANG === 'en' ? text : text.replace('.', ','); };
  const percent = g => (g > 0 ? '+' : g < 0 ? '−' : '') + (SITE_LANG === 'en' ? say(Math.abs(g)) + '%' : '%' + say(Math.abs(g)));
  const saved = () => { try { return JSON.parse(localStorage.getItem(KEEP)) || {}; } catch { return {}; } };
  const store = (key, value) => { try { localStorage.setItem(key, value); } catch { /* kayıt kapalıysa yalnız bu sayfada geçer */ } };
  let root, skills, skill, level, kit, now, kept, log, tab, page, turn = 0, frame = 0, view = {};

  const cards = () => [...kit.cards.s, ...kit.cards.w, ...kit.cards.n], card = key => cards().find(c => c.key === key);
  const sockets = () => kept.filter(k => k.startsWith('s:')).length;
  /* Aynı aileden ikinci support takılmaz; takılı kart yeniden önerilmez. */
  const open = c => !kept.includes(c.key) && (c.kind !== 's' || !kept.some(k => k.startsWith('s:') && card(k).family.some(f => c.family.includes(f))));
  const remember = () => store(KEEP, JSON.stringify({ id: skill.id, kept }));

  /* ---- kukla ---- */
  const size = s => s[kit.now.unit];
  const need = s => 10 * size(kit.now) / size(s);                                     // kuklanın canı: yalın hâlin 10 saniyesi ya da 10 vuruşu
  const span = s => s.unit === 'dps' ? _('{0} sn', say(need(s))) : _p(Math.ceil(need(s) - 1e-6), '{0} vuruş');
  const mana = s => s.cost && !s.steady ? Math.ceil(need(kit.now) * size(kit.now) / s.hit - 1e-6) * s.cost : 0;
  function bar(name, s, kind) {
    const fill = el('i'), time = el('b', { textContent: span(s) }), spent = mana(s);
    const node = el('div', { className: 'lab-bar ' + kind }, el('span', { className: 'lab-who', textContent: name }), el('div', { className: 'lab-life', ariaHidden: 'true' }, fill), el('p', {}, time, spent ? el('small', { textContent: _('yaklaşık {0} {1}', say(spent), s.pool) }) : null));
    return { node, fill, s };
  }
  function fight(rows) {
    cancelAnimationFrame(frame);
    put(view.fight, ...rows.map(r => r.node));
    const longest = Math.max(...rows.map(r => need(r.s)));
    const paint = part => rows.forEach(r => {
      const all = need(r.s), at = part * longest, beat = r.s.unit === 'hit' ? 1 : r.s.rate && 1 / r.s.rate;       // vuruş vuruş iner; zamanla hasar düz akar
      const gone = Math.min(1, (beat ? Math.floor(at / beat + 1e-6) * beat : at) / all);
      r.fill.style.width = 100 * (part >= 1 || at >= all ? 0 : 1 - gone) + '%';
      r.node.classList.toggle('done', at >= all - 1e-6);
    });
    if (still) { paint(1); return; }
    let from = 0;
    paint(0);
    const step = t => { from ||= t; const part = Math.min(1, (t - from) / RACE); paint(part); if (part < 1 && view.fight.isConnected) frame = requestAnimationFrame(step); };
    frame = requestAnimationFrame(step);
  }

  /* ---- sol: video, çubuklar, takılı olanlar ---- */
  function wear() {
    put(view.worn, el('h2', { textContent: _('Üstünde') }), el('div', { className: 'lab-chips' },
      el('span', { className: 'lab-chip base' }, kit.weapon.img ? el('img', { src: kit.weapon.img, alt: '' }) : null, el('span', { lang: 'en', textContent: kit.weapon.name || _('Silahsız') })),
      ...kept.map(k => { const c = card(k); return el('button', { type: 'button', className: 'lab-chip', title: _('Çıkar'), ariaLabel: _('{0}: çıkar', c.name), onclick: () => drop(k) }, icon(c), el('span', { textContent: c.name }), el('i', { ariaHidden: 'true', textContent: '✕' })); })),
      kept.length ? el('button', { type: 'button', className: 'ds-btn ghost small', textContent: _('Hepsini çıkar'), onclick: () => { kept = []; now = kit.now; settle(); } }) : null);
  }
  const icon = c => c.img ? el('img', { src: c.img, alt: '' }) : el('i', { className: 'lab-node', ariaHidden: 'true' });
  async function drop(key) {
    const mine = ++turn, rest = kept.filter(k => k !== key);
    try {
      const s = rest.length ? await total(rest) : kit.now;
      if (mine !== turn) return;
      kept = rest; now = s; settle();
    } catch { if (mine === turn) oops(); }
  }
  /* Takılıların hep birlikte sayısı: sonuncusu eklenmiş hâl. */
  const total = keys => ask({ op: 'labtry', id: skill.id, level, kept: keys.slice(0, -1), add: keys.at(-1) }).then(r => r.after);
  function settle() { remember(); wear(); fight([bar(_('Şimdiki hâlin'), now, 'new')]); choose(); }

  /* ---- sağ: ne deneyelim ---- */
  function choose() {
    const list = kit.cards[tab].filter(open), full = tab === 's' && sockets() >= ROOM;
    if (page * SHOW >= list.length) page = 0;
    const shown = list.slice(page * SHOW, page * SHOW + SHOW);
    const tabs = el('div', { className: 'lab-tabs', role: 'group', ariaLabel: _('Ne deneyelim?') }, ...TABS().map(([key, name]) => el('button', { type: 'button', className: key === tab ? 'on' : '', ariaPressed: String(key === tab), textContent: name, onclick: () => { tab = key; page = 0; choose(); view.side.querySelector('.lab-tabs .on').focus(); } })));
    const all = tab === 's' && !full ? el('select', { className: 'st-pick', ariaLabel: _('Listeden support seç'), onchange: e => { const c = card(e.target.value); if (c) attempt(c); } }, el('option', { value: '', textContent: _('Ya da listeden seç ({0})', list.length) }), ...[...list].sort((a, b) => a.name.localeCompare(b.name)).map(c => el('option', { value: c.key, textContent: c.name }))) : null;
    put(view.side, el('h2', { textContent: _('Birini dene') }), tabs,
      full ? el('p', { className: 'lab-hint', textContent: _('Support yerlerin doldu. Denemek için üstündekilerden birini çıkar.') }) : tab === 'n' ? el('p', { className: 'lab-hint', textContent: _('Düğüm bedava takılır; ağaçta oraya giden yol sayılmaz.') }) : null,
      ...(full ? [] : shown.map(c => el('button', { type: 'button', className: 'lab-card', onclick: () => attempt(c) }, icon(c), el('span', {}, el('b', { lang: c.kind === 'w' ? SITE_LANG : 'en', textContent: c.name }), ...c.lines.slice(0, 3).map(x => el('span', { textContent: x })))))),
      full ? null : el('div', { className: 'lab-more' }, list.length > SHOW ? el('button', { type: 'button', className: 'ds-btn', textContent: _('Başka göster'), onclick: () => { page++; choose(); } }) : null, all));
  }
  async function attempt(c) {
    const mine = ++turn;
    view.side.classList.add('busy');
    let r;
    try { r = await ask({ op: 'labtry', id: skill.id, level, kept, add: c.key }); } catch { r = null; }
    if (mine !== turn) return;
    view.side.classList.remove('busy');
    if (!r) { oops(); return; }
    log = [{ c, gain: r.gain, verdict: r.verdict, ask: r.ask }, ...log.filter(x => x.c.key !== c.key)].slice(0, 12);
    const known = r.gain !== null, moved = known && Math.abs(r.gain) >= .05;
    if (known) fight([bar(_('Önce'), r.before, 'old'), bar(_('Şimdi'), r.after, 'new')]);
    const sign = !known ? '?' : r.gain > 0 ? '▲' : r.gain < 0 ? '▼' : '=';
    const head = !known ? _('Bilmiyoruz') : moved ? percent(r.gain) : _('Vuruşun aynı');
    put(view.side, el('p', { className: 'lab-tried' }, icon(c), el('b', { textContent: c.name })),
      el('p', { className: 'lab-gain ' + (!known ? 'open' : r.gain > 0 ? 'up' : r.gain < 0 ? 'down' : 'same'), role: 'status' }, el('i', { ariaHidden: 'true', textContent: sign }), head, moved ? el('small', { textContent: r.after.unit === 'dps' ? _('hasar') : _('vuruş gücü') }) : null),
      r.says.length ? el('ul', { className: 'lab-says' }, ...r.says.map(x => el('li', { textContent: x }))) : null,
      r.ask && !known ? el('p', { className: 'lab-hint', textContent: r.ask }) : null,
      el('div', { className: 'lab-why' }, el('h3', { textContent: r.term ? _('Neden? {0}', r.term) : _('Neden?') }), el('p', { textContent: r.because })),
      el('details', { className: 'lab-text', open: r.verdict === 'other' }, el('summary', { textContent: _('Kartta ne yazıyor?') }), ...c.lines.map(x => el('p', { textContent: x }))),
      el('div', { className: 'lab-acts' }, known ? el('button', { type: 'button', className: 'ds-btn primary', textContent: _('Kalsın'), onclick: () => { kept = r.kept; now = r.after; settle(); } }) : null, el('button', { type: 'button', className: 'ds-btn', textContent: _('Geri al, başka dene'), onclick: () => { page++; settle(); } })));
    if (matchMedia('(max-width:1180px)').matches) view.fight.scrollIntoView({ block: 'center', behavior: still ? 'auto' : 'smooth' });
    book();
  }
  const oops = () => { view.side.classList.remove('busy'); put(view.side, el('p', { className: 'lab-hint', role: 'alert', textContent: _('Şu an cevap alamadık') }), el('button', { type: 'button', className: 'ds-btn', textContent: _('Tekrar dene'), onclick: choose })); };

  /* ---- defter: denenenler, en çok katan üstte ---- */
  function book() {
    view.log.hidden = !log.length;
    put(view.log, el('h2', { textContent: _('Defterin') }), el('p', { className: 'lab-hint', textContent: _('Denediklerin, en çok katandan aza. Yüzdeler denediğin andaki hâline göredir.') }),
      el('ol', {}, ...[...log].sort((a, b) => (b.gain ?? -1e9) - (a.gain ?? -1e9)).map(x => el('li', {}, icon(x.c), el('span', { textContent: x.c.name }), el('b', { className: x.gain === null ? 'open' : x.gain > 0 ? 'up' : x.gain < 0 ? 'down' : 'same', textContent: x.gain === null ? _('? bilinmiyor') : Math.abs(x.gain) < .05 ? _('= aynı') : (x.gain > 0 ? '▲ ' : '▼ ') + percent(x.gain) })))));
  }

  /* ---- sayfa ---- */
  async function load(id, keep = []) {
    const mine = ++turn;
    skill = skills.find(s => s.id === id) || skills.find(s => s.name === 'Shadow Extraction') || skills[0];
    view.pick.value = skill.id;
    view.film.dataset.spare = skill.spare || '';
    view.film.poster = skill.poster || '';
    view.film.src = skill.video;
    if (!still) view.film.play().catch(() => {});
    view.text.textContent = skill.text;
    let got = null;
    try { got = await ask({ op: 'lab', id: skill.id, level }); } catch { /* aşağıda söylenir */ }
    if (mine !== turn) return;
    if (!got?.now.unit) { kit = null; cancelAnimationFrame(frame); view.log.hidden = true; for (const k of ['fight', 'worn']) put(view[k]); put(view.side, el('p', { className: 'lab-hint', role: 'alert', textContent: got ? _('Bu skill\'in hasarını hesaplayamıyoruz. Başka bir skill seç.') : _('Şu an cevap alamadık') }), got ? null : el('button', { type: 'button', className: 'ds-btn', textContent: _('Tekrar dene'), onclick: () => load(skill.id, keep) })); return; }
    kit = got; level = got.level; view.level.value = level;
    kept = keep.filter(k => card(k)); now = kit.now; log = []; tab = 's'; page = 0;
    if (kept.length) { try { now = await total(kept); } catch { kept = []; now = kit.now; } if (mine !== turn) return; if (!now.unit || now.unit !== kit.now.unit) { kept = []; now = kit.now; } }
    book(); settle();
  }
  async function build() {
    put(root, el('p', { className: 'lab-hint', role: 'status', textContent: _('Açılıyor…') }));
    try { skills = (await ask({ op: 'labskills' })).skills; } catch { skills = null; }
    if (!skills?.length) { put(root, el('p', { className: 'lab-hint', role: 'alert', textContent: _('Şu an cevap alamadık') }), el('button', { type: 'button', className: 'ds-btn', textContent: _('Tekrar dene'), onclick: build })); return; }
    let mine = 0;
    try { mine = Number(localStorage.getItem(LEVEL)); } catch { /* kayıt kapalı */ }
    level = mine >= 1 && mine <= 100 ? Math.round(mine) : 60;
    view = { fight: el('div', { className: 'lab-fight' }), worn: el('div', { className: 'lab-worn' }), side: el('div', { className: 'lab-side', ariaLive: 'polite' }), log: el('div', { className: 'lab-log', hidden: true }), text: el('p', { className: 'lab-hint' }) };
    view.pick = el('select', { id: 'lab-skill', className: 'st-pick', onchange: () => load(view.pick.value) }, ...skills.map(s => el('option', { value: s.id, textContent: s.name })));
    view.level = el('input', { id: 'lab-level', type: 'number', min: 1, max: 100, inputMode: 'numeric', value: level, onchange: () => { level = Math.min(100, Math.max(1, Math.round(Number(view.level.value)) || level)); store(LEVEL, level); load(skill.id, kept || []); } });
    view.film = el('video', { className: 'on', muted: true, loop: true, playsInline: true, ariaHidden: 'true', tabIndex: -1 });
    view.film.muted = true;
    view.film.addEventListener('error', () => { const spare = view.film.dataset.spare; if (spare) { view.film.dataset.spare = ''; view.film.src = spare; if (!still) view.film.play().catch(() => {}); } });
    put(root, el('div', { className: 'lab-top' }, el('label', { htmlFor: 'lab-skill', textContent: _('Skill') }), view.pick, el('label', { htmlFor: 'lab-level', textContent: _('Seviyen') }), view.level),
      el('div', { className: 'lab' }, el('div', { className: 'lab-stage' }, el('div', { className: 'st-film' }, view.film), view.text, view.fight, view.worn), el('div', { className: 'lab-right' }, view.side, view.log)),
      el('details', { className: 'lab-about' }, el('summary', { textContent: _('Bu sayılar ne kadar gerçek?') }), el('p', { textContent: _('Oyunun verisinden hesaplanır, oyunda ölçülmedi. Seviyene uyan sıradan bir silahla başlarsın. Kuklanın direnci ve zırhı yoktur, canı yalın hâlinin 10 saniyesi ya da 10 vuruşudur. Öteki eşyaların, ağaçta oraya giden yol ve düşmanın kaçması yoktur. Mana, her kullanım bir kez isabet eder sayılarak bulunur.') })));
    const old = saved();
    load(old.id, Array.isArray(old.kept) ? old.kept.filter(k => typeof k === 'string') : []);
  }
  return () => { root = document.getElementById('lab-body'); if (!skills) build(); else if (!still) view.film?.play().catch(() => {}); };
})();
