/* Build Atölyesi (/atolye): tek ekranda kendi build'ini kurma. Sol: karakter ve eşyalar, orta: sekmeler (genel, mekanikler, skill, ağaç, ekipman, oynanış), sağ: canlı analiz.
   Değerlendirme sunucudadır (POST /api/bench, bench.py); burada kural ya da puan üretilmez. Saf yarısı web/benchdata.js. Build'ler yalnız bu tarayıcıda durur;
   paylaşım bağlantısı build'i # kısmında taşır. window.Bench.add(parça) başka sayfalardan (Build keşfi, Eşyalar, gem kartı, Workshop) parça ekler. */
(() => {
  const D = window.BenchData, KEY = 'poegems.bench', CUR = 'poegems.benchcur', MODE = 'poegems.benchmode', LAYOUT = 'poegems.benchlayout', STYLE = 'poegems.benchstyle';
  const root = () => document.getElementById('bench');
  const load = key => { try { return localStorage.getItem(key) || ''; } catch { return ''; } };
  const store = (key, value) => { try { localStorage.setItem(key, value); return true; } catch { return false; } };
  const SLOT = () => ({ main: _('Ana el'), off: _('Yan el'), main2: _('2. set ana el'), off2: _('2. set yan el'), helmet: _('Miğfer'), body: _('Zırh'), gloves: _('Eldiven'), boots: _('Bot'), belt: _('Kemer'), amulet: _('Kolye'), ring1: _('Yüzük 1'), ring2: _('Yüzük 2') });
  const ROLE = () => ({ main: _('Ana hasar'), clear: _('Harita temizleme'), boss: _('Boss hasarı'), resource: _('Kaynak üretici'), burst: _('Büyük vuruş (burst)'), utility: _('Yardımcı'), defence: _('Savunma'), mobility: _('Hareket') });
  const VERDICT = () => ({ meets: _('Uyumlu'), missing: _('Eksik mekanik'), conditional: _('Koşullu'), experimental: _('Deneysel'), incompatible: _('Uyumsuz'), empty: _('Henüz boş') });
  const VERDICT_SAY = () => ({ meets: _('Seçtiklerin arasında çelişki ya da eksik bulamadık. Bu, build\'in güçlü olduğu anlamına gelmez.'), missing: _('Parçalar çelişmiyor ama build\'in çalışması için eksikler var.'),
    conditional: _('Çalışabilir; aşağıdaki şartların sağlanması gerekir.'), experimental: _('En az bir bağ oyun metniyle kanıtlanmıyor; oyunda denemelisin.'), incompatible: _('Seçtiklerinden bazıları birlikte olmaz. Nedenleri aşağıda.'), empty: _('Bir silah ya da skill seç; değerlendirme burada başlar.') });
  const STATE = () => ({ ok: _('Tamam'), missing: _('Eksik'), conditional: _('Koşullu'), unknown: _('Bilinmiyor') });
  const TABS = () => [['over', _('Genel bakış')], ['mech', _('Mekanikler')], ['dmg', _('Hasar')], ['skills', _('Skill\'ler')], ['tree', _('Pasif ağaç')], ['gear', _('Ekipman')], ['loop', _('Oynanış')]];
  const EDGE = () => ({ direct: _('Doğrudan sinerji'), resource: _('Kaynak üretimi'), trigger: _('Tetikleme'), conditional: _('Koşullu ilişki'), missing: _('Eksik halka'), conflict: _('Çelişki / uyumsuzluk'), unverified: _('Doğrulanmamış') });
  const ATTRS = [['str', 'Strength'], ['dex', 'Dexterity'], ['int', 'Intelligence']];
  // Ağaçta ve eşyalarda mekanik süzgeci: oyunun İngilizce satırında aranır.
  const FIND = [['mana', 'Maximum Mana', /maximum Mana/], ['cold', 'Cold Damage', /Cold Damage|as Extra Cold/], ['freeze', 'Freeze Buildup', /Freeze/], ['crit', 'Critical Hit', /Critical/], ['regen', 'Mana Regeneration', /Mana (?:Regeneration|Recover)|Regenerate.*Mana|Mana Leech|Mana per|Gain .* Mana/],
    ['stun', 'Stun Threshold', /Stun Threshold/], ['guard', 'Defences', /^(?!.*(?:Enem(?:y|ies)|Penetrat|Minion|Totem|Companion|Allies|reduced|Break|their maximum)).*(?:Armour|Evasion|Energy Shield|Block|maximum Life|Resistance)/], ['fire', 'Fire Damage', /Fire Damage|as Extra Fire/], ['light', 'Lightning Damage', /Lightning Damage|as Extra Lightning/], ['phys', 'Physical Damage', /Physical Damage/],
    ['chaos', 'Chaos Damage', /Chaos Damage/], ['speed', 'Attack / Cast Speed', /(?:Attack|Cast|Skill) Speed/], ['minion', 'Minion', /Minion/], ['spirit', 'Spirit', /Spirit/]];

  let list = [], build = null, mode = load(MODE) === 'expert' ? 'expert' : 'easy', tab = 'over', panel = 'mid', result = null, failed = false, call = 0, timer = 0, undo = [];
  let catalog = null, overview = null, tree = null, graph = null, treeWait = null, ready = null, shell = null, chosenSkill = '', nodeFind = new Set(), openEdges = new Set(), allEdges = null, picked = null, view = null;
  const itemInfo = new Map();
  let hush = false;

  /* ---------- veri ---------- */
  const getJson = async url => { const r = await fetch(url); if (!r.ok) throw new Error(r.status); return r.json(); };
  const post = async body => { const r = await fetch('/api/bench', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); if (!r.ok) throw new Error(r.status); return r.json(); };
  const analyse = b => post(D.payload(b, SITE_LANG));
  const loadTree = () => (treeWait ||= getJson('/api/tree').then(data => { tree = data; graph = Planner.makeGraph(data); return data; }, error => { treeWait = null; throw error; }));
  const typeOf = row => row?.type || catalog?.baseBy.get(row?.base)?.type || '';
  const uniqueOf = name => catalog?.uniqueBy.get(name);
  const known = item => (item?.lines ? null : uniqueOf(item?.name) || catalog?.baseBy.get(item?.base || item?.name));
  const imageOf = item => known(item)?.img || uniqueOf(item?.name)?.img || catalog?.baseBy.get(item?.base)?.img || '';
  const asc = b => overview?.ascendancies.find(a => a.id === (b || build).char.asc);

  // Atölye iki sekmede açık olabilir: liste her yazmadan önce yeniden okunur, yoksa öteki sekmede açılan build silinirdi.
  const sync = () => { list = D.latest(load(KEY), list); };
  function restore() {
    sync();
    build = list.find(b => b.id === load(CUR)) || list[0] || fresh();
  }
  // Yeni build boş başlar: sınıf ve Ascendancy'yi yalnız kullanıcı seçer (sitenin başka yerindeki seçim buraya taşınmaz).
  const fresh = () => D.clean({ name: '', char: {} });
  function persist() {
    sync();
    if (D.isEmpty(build) && !list.some(b => b.id === build.id)) return;
    const out = D.save(list, build);
    if (out.full) return say(_('En çok {0} build saklanabiliyor. Eskilerden birini sil.', D.MAX_BUILDS), true);
    ({ list, build } = out);
    if (!store(KEY, JSON.stringify(list))) return say(_('Tarayıcı kaydetmeye izin vermedi; sayfayı kapatırsan build kaybolur. Paylaşım bağlantısını sakla.'), true);
    store(CUR, build.id);
    say(_('Bu tarayıcıya kaydedildi'));
  }
  function say(text, bad) { const node = shell?.saved; if (node) { node.textContent = text; node.classList.toggle('bad', Boolean(bad)); } }

  /* Tek değişiklik yolu: geri alınabilir, kaydedilir, yeniden değerlendirilir. */
  function change(work, { left = true, quiet = false } = {}) {
    undo.push(JSON.stringify(build));
    if (undo.length > 40) undo.shift();
    work(build);
    build = D.clean(build);
    persist();
    if (left) paintLeft();
    paintHead();
    hush = quiet;            // tercih ve şablon build'in parçası değildir: "son değişikliğin sonucu" yazılmaz
    refresh();
  }
  function swap(next) {
    BenchGear.forget();
    BenchStones.forget();
    picks.forget();
    hush = false;
    build = next; undo = []; result = null; request = null; last = null; picked = null; view = null; openEdges = new Set(); chosenSkill = '';
    store(CUR, build.id);
    paintAll();
    refresh(0);
  }
  function refresh(wait = 120) {
    clearTimeout(timer);
    shell?.node.classList.add('busy');
    timer = setTimeout(async () => {
      const mine = ++call;
      let next = null;
      try { next = await analyse(build); } catch { /* aşağıda söylenir */ }
      if (mine !== call) return;
      failed = !next;
      if (next) {
        const sent = D.payload(build, SITE_LANG), moved = result ? D.stoneMoves(result, next) : [];
        last = hush ? null : result && next !== result ? { diff: D.diff(result, next), skills: D.touched(result, next), stones: moved.map(m => ({ ...m, body: m.on ? sent : request })) } : last;
        result = next; request = sent;
      }
      shell?.node.classList.remove('busy');
      paintTab();
      paintRight();
    }, wait);
  }

  /* ---------- küçük parçalar ---------- */
  const button = (text, onclick, className = 'wb-btn', extra = {}) => el('button', { type: 'button', className, textContent: text, onclick, ...extra });
  const icon = (img, className = 'wb-ico') => (img ? el('img', { className, src: img, alt: '', loading: 'lazy', draggable: false }) : el('span', { className: className + ' none', ariaHidden: 'true', textContent: '✦' }));
  const note = text => el('p', { className: 'wb-note', textContent: text });
  const rich = text => marked(String(text));
  const game = name => el('b', { textContent: name, lang: 'en' });
  // Oyun satırı: Türkçesi, uzman görünümde altında özgün metin.
  const line = row => (row?.[0] ? el('p', { className: 'wb-line' }, row[2] ? el('small', { textContent: row[2] + ': ' }) : null, el('span', {}, ...rich(row[1] || row[0])), row[1] ? el('em', { className: 'expert', lang: 'en', textContent: row[0] }) : null) : null);
  const types = kinds => el('span', { className: 'wb-types' }, ...kinds.map(k => el('i', { className: 'd-' + k, textContent: k })));
  const state = key => el('span', { className: 'wb-state s-' + key, textContent: STATE()[key] });
  const fold = (text, open, ...inside) => el('details', { className: 'wb-fold', open }, el('summary', {}, ...[text].flat()), ...inside);
  const box = (title, ...inside) => el('section', { className: 'wb-box' }, title ? el('h3', { textContent: title }) : null, ...inside);
  const levelText = level => ({ block: _('Engel'), conditional: _('Koşullu'), uncertain: _('Belirsiz'), risk: _('Risk'), info: _('Bilgi') })[level];
  const notice = n => el('li', { className: 'n-' + n.level }, el('b', { textContent: levelText(n.level) }), el('span', {}, ...rich(n.code ? MechanicText.warn(n) : n.text)));
  function dialog(title, className, ...inside) {
    const node = el('dialog', { className: 'wb-dialog ' + className }), close = () => node.close();
    node.append(el('header', {}, el('h2', { textContent: title }), button('✕', close, 'wb-x', { ariaLabel: _('Kapat') })), ...inside.filter(x => x !== null && x !== undefined && x !== false));
    node.addEventListener('close', () => node.remove());
    let down = false;
    node.addEventListener('mousedown', e => { down = e.target === node; });
    node.addEventListener('click', e => { if (down && e.target === node) close(); });
    document.body.append(node);
    node.showModal();
    return node;
  }
  // Ağaç node'unun simgesi, ağacın sprite sayfasından.
  let sheet = null;
  function nodeIcon(id, size = 30) {
    const canvas = el('canvas', { className: 'wb-nodeico', width: size * 2, height: size * 2, style: `width:${size}px;height:${size}px`, ariaHidden: 'true' });
    const draw = () => {
      const n = tree?.nodes[id], rect = n && ['notable', 'keystone', 'normal'].map(k => tree.sprites?.skills?.[`${k}Active:${n.i}`]).find(Boolean);
      if (rect && sheet.naturalWidth) canvas.getContext('2d').drawImage(sheet, ...rect, 0, 0, size * 2, size * 2);
    };
    sheet ||= Object.assign(new Image(), { src: '/tree/skills.webp' });
    loadTree().then(() => (sheet.complete ? draw() : sheet.addEventListener('load', draw, { once: true })), () => {});
    return canvas;
  }
  const gemName = id => (byId.get(id)?.name || id).replace(': {0}', '');
  const openGem = id => { const g = byId.get(id); if (g) navigate('/gem/' + g.slug); };

  /* ---------- iskelet: atölye ve çözümleyici aynı üç paneli kullanır ---------- */
  // key: genişliklerin kaydı; names: [sol başlık, sağ başlık]. Paneller sürüklenir (klavyede ok tuşları) ve kapanır.
  function frame(host, key, names, className = '') {
    const base = innerWidth >= 1800 ? { left: 330, right: 460 } : innerWidth >= 1500 ? { left: 300, right: 400 } : { left: 260, right: 330 }, clamp = { left: [220, 460], right: [260, 680] };
    const size = (() => { try { const v = JSON.parse(load(key)), fit = k => Math.min(clamp[k][1], Math.max(clamp[k][0], v[k] || base[k])); return { left: fit('left'), right: fit('right'), noLeft: !!v.noLeft, noRight: !!v.noRight }; } catch { return { ...base, noLeft: false, noRight: false }; } })();
    const node = el('div', { className: 'wb ' + className });
    let touched = false;                     // dokunulmadıkça genişlik ekrana göre seçilir
    const apply = () => { node.style.setProperty('--l', (size.noLeft ? 34 : size.left) + 'px'); node.style.setProperty('--r', (size.noRight ? 34 : size.right) + 'px'); node.classList.toggle('no-left', size.noLeft); node.classList.toggle('no-right', size.noRight); if (touched) store(key, JSON.stringify(size)); };
    const grip = (side, sign, label) => {
      const bar = el('div', { className: 'wb-grip g-' + side, role: 'separator', tabIndex: 0, ariaLabel: label, ariaOrientation: 'vertical' });
      const [low, high] = clamp[side], set = value => { size[side] = Math.min(high, Math.max(low, Math.round(value))); apply(); };
      bar.onpointerdown = e => { const x = e.clientX, from = size[side]; bar.setPointerCapture(e.pointerId); bar.onpointermove = m => set(from + (m.clientX - x) * sign); };
      bar.onpointerup = bar.onpointercancel = () => { bar.onpointermove = null; };
      bar.onkeydown = e => { const way = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (way) { e.preventDefault(); set(size[side] + way * sign * 20); } };
      return bar;
    };
    const aside = (side, title) => {
      const body = el('div', { className: 'wb-scroll' }), flag = side === 'left' ? 'noLeft' : 'noRight', name = el('h2', { textContent: title });
      const toggle = button('', () => { size[flag] = !size[flag]; apply(); paint(); }, 'wb-fold-btn');
      const paint = () => { const shut = size[flag]; toggle.textContent = (side === 'left') === shut ? '»' : '«'; toggle.title = toggle.ariaLabel = shut ? _('Paneli aç: {0}', title) : _('Paneli kapat: {0}', title); toggle.ariaExpanded = String(!shut); };
      paint();
      return { body, name, open: () => { if (size[flag]) toggle.click(); }, node: el('aside', { className: 'wb-panel p-' + side, ariaLabel: title }, el('header', {}, name, toggle), body) };
    };
    const left = aside('left', names[0]), right = aside('right', names[1]);
    const head = el('header', { className: 'wb-head' }), tabs = el('div', { className: 'wb-tabs', role: 'tablist' }), body = el('div', { className: 'wb-scroll wb-body', role: 'tabpanel' }), saved = el('span', { className: 'wb-saved', role: 'status' });
    const panels = el('div', { className: 'wb-panels', role: 'tablist' });
    // Sekmelerde ok tuşları gezer.
    for (const bar of [tabs, panels]) bar.addEventListener('keydown', e => { const way = { ArrowLeft: -1, ArrowRight: 1 }[e.key], all = [...bar.children], at = all.indexOf(document.activeElement); if (way && at >= 0) { e.preventDefault(); const next = (at + way + all.length) % all.length; all[next].click(); bar.children[next].focus(); } });
    node.append(head, panels, el('div', { className: 'wb-grid' }, left.node, grip('left', 1, _('Sol panelin genişliği')), el('section', { className: 'wb-panel p-mid' }, tabs, body), grip('right', -1, _('Sağ panelin genişliği')), right.node));
    apply();
    touched = true;
    put(host, node);
    more(tabs);
    more(panels);
    return { node, head, tabs, body, saved, panels, left: left.body, right: right.body, rightName: right.name, openRight: right.open };
  }
  // Yatay kayan şerit: devamı olan kenarda ok görünür, seçili sekme görüş alanına gelir.
  function more(bar) {
    const paint = () => { const left = bar.scrollLeft, rest = bar.scrollWidth - bar.clientWidth - left; bar.classList.toggle('more-l', left > 4); bar.classList.toggle('more-r', rest > 4); };
    const show2 = () => { const on = bar.querySelector('.on'); if (on && bar.scrollWidth > bar.clientWidth + 4) { const box = on.getBoundingClientRect(), a = box.left - bar.getBoundingClientRect().left + bar.scrollLeft, b = a + box.width; if (a < bar.scrollLeft + 34) bar.scrollLeft = a - 34; else if (b > bar.scrollLeft + bar.clientWidth - 34) bar.scrollLeft = b - bar.clientWidth + 34; } paint(); };
    bar.classList.add('ds-more');
    bar.addEventListener('scroll', paint, { passive: true });
    new MutationObserver(show2).observe(bar, { childList: true });
    new ResizeObserver(show2).observe(bar);
  }
  function makeShell() { shell = frame(root(), LAYOUT, [_('Karakter ve ekipman'), _('Canlı analiz')]); }
  function paintAll() { paintHead(); paintTabs(); paintLeft(); paintTab(); paintRight(); }

  function paintHead() {
    const name = el('input', { className: 'wb-name', value: build.name, maxLength: 60, placeholder: result?.title || _('Adsız build'), ariaLabel: _('Build\'in adı') });
    name.onchange = () => { build.name = name.value.trim(); persist(); };
    const say2 = el('span', { className: 'wb-saved', role: 'status' });
    const old = shell.saved.textContent, bad = shell.saved.classList.contains('bad');
    shell.saved = say2;
    say(old, bad);
    const modes = el('div', { className: 'wb-switch', role: 'group', ariaLabel: _('Görünüm') }, ...[['easy', _('Başlangıç'), _('Sade Türkçe, adım adım yönlendirme')], ['expert', _('Uzman'), _('Özgün metinler, dönüşüm aşamaları, ilişkilerin dayanağı')]].map(([key, text, title]) =>
      button(text, () => { mode = key; store(MODE, key); paintAll(); }, mode === key ? 'on' : '', { title, ariaPressed: String(mode === key) })));
    const back = button('↶ ' + _('Geri al'), () => { const last = undo.pop(); if (last) { build = D.clean(JSON.parse(last)); persist(); paintAll(); refresh(0); } }, 'wb-btn', { disabled: !undo.length, title: _('Son değişikliği geri al') });
    put(shell.head, el('h1', { textContent: _('Build Atölyesi') }), name, say2, el('div', { className: 'wb-acts' }, modes, back, button(_('Yeni'), () => swap(fresh())), button(_('Build\'lerim ({0})', list.length), buildsDialog), button(_('Karşılaştır'), () => compareDialog()), button(_('Paylaş'), share, 'wb-btn gold')));
    shell.node.classList.toggle('easy', mode === 'easy');
  }
  function paintTabs() {
    put(shell.tabs, ...TABS().map(([key, text]) => button(text, () => { tab = key; paintTabs(); paintTab(); shell.body.scrollTop = 0; }, tab === key ? 'on' : '', { role: 'tab', ariaSelected: String(tab === key) })));
    put(shell.panels, ...[['left', _('Karakter')], ['mid', _('Build')], ['right', _('Analiz')]].map(([key, text]) => button(text, () => { panel = key; paintTabs(); }, panel === key ? 'on' : '', { role: 'tab', ariaSelected: String(panel === key) })));
    shell.node.dataset.panel = panel;
  }
  const show = (key, where = 'mid') => { tab = key; panel = where; paintTabs(); paintTab(); shell.body.scrollTop = 0; };

  /* ---------- sol: karakter ve yuvalar ---------- */
  // Build Çözümleyici'den gelen, yuvası olmayan parçalar: burada görünür, analize girer, tek tek çıkarılabilir.
  function carried() {
    const x = build.extra;
    if (!x) return null;
    const count = [x.config && _('{0} Configuration ayarı', Object.keys(x.config).length), x.sets && _('{0} node silah setine bağlı', x.sets.flat().length), x.granted && _('{0} skill eşya ya da ağaçtan geliyor', x.granted.length)].filter(Boolean);
    return fold(_('Aktarılan ek parçalar'), true, el('div', { className: 'wb-minis' }, ...(x.extras || []).map(e => el('div', { className: 'wb-mini' }, icon(imageOf(e)), el('span', {}, el('b', { lang: 'en', textContent: e.name || e.base }), el('small', { textContent: ({ jewel: 'Jewel', flask: 'Flask', charm: 'Charm', ring: _('Yüzük 3') })[e.kind] || e.kind })), button('✕', () => change(b => { b.extra.extras = b.extra.extras.filter(i => i.key !== e.key); }), 'wb-x', { ariaLabel: _('Çıkar: {0}', e.name || e.base) })))), count.length ? note(count.join(' · ')) : null);
  }
  function paintLeft() {
    const c = build.char, classes = [...new Set(overview.ascendancies.map(a => a.cls))].sort();
    const setClass = cls => { change(b => { if (b.char.cls !== cls) { b.char.cls = cls; delete b.char.asc; b.nodes = []; } }); store('poegems.class', cls); };
    const clsPick = el('select', { ariaLabel: _('Sınıf') }, el('option', { value: '', textContent: _('Sınıf seç') }), ...classes.map(x => el('option', { value: x, textContent: x, selected: x === c.cls })));
    clsPick.onchange = () => {
      if (build.nodes.length && !confirm(_('Sınıfı değiştirince seçtiğin pasifler sıfırlanır. Devam edilsin mi?'))) { clsPick.value = c.cls || ''; return; }
      setClass(clsPick.value);
    };
    const ascPick = el('select', { ariaLabel: 'Ascendancy', disabled: !c.cls }, el('option', { value: '', textContent: _('Ascendancy seç') }), ...overview.ascendancies.filter(a => a.cls === c.cls).map(a => el('option', { value: a.id, textContent: a.name, selected: a.id === c.asc })));
    ascPick.onchange = () => { change(b => setAsc(b, ascPick.value)); store('poegems.workshopasc', asc()?.name || ''); };
    const field = (key, label, hint) => {
      const input = el('input', { type: 'number', min: D.RESISTS[key] ? -300 : 0, max: D.NUMBERS[key] || 90, inputMode: 'numeric', value: c[key] ?? '', placeholder: '–', title: hint || '' });
      input.onchange = () => change(b => { if (input.value === '') delete b.char[key]; else b.char[key] = Math.min(D.NUMBERS[key] || 90, Math.max(D.RESISTS[key] ? -300 : 0, Math.round(Number(input.value)) || 0)); }, { left: false });
      return el('label', { className: 'f-' + key }, el('span', { textContent: label }), input);
    };
    const names = SLOT();
    const slot = key => {
      const item = build.slots[key], worn = known(item), rarity = !item ? '' : item.rarity ? item.rarity.toLowerCase() : uniqueOf(item.name) ? 'unique' : 'normal';
      const node = el('button', { type: 'button', className: `wb-slot sl-${key} ${item ? 'full r-' + rarity : ''}`, onclick: () => itemDialog(key), ariaLabel: `${names[key]}: ${item ? item.name || item.base : _('boş')}`, title: item ? item.name || item.base : _('Eşya seç: {0}', names[key]) },
        el('small', { className: 'wb-where', textContent: names[key] }), item ? icon(imageOf(item), 'wb-art') : icon(catalog.sample[D.kindOf(key)], 'wb-art ghost'), item ? el('b', { lang: 'en', textContent: item.name || item.base }) : null);
      node.dataset.has = worn || item ? '1' : '';
      return node;
    };
    const pic = c.cls ? el('img', { className: 'wb-face', src: `/art/${c.cls.toLowerCase()}.webp`, alt: '' }) : null;
    const unlocked = el('input', { type: 'checkbox', checked: Boolean(c.unlocked?.length) });
    unlocked.onchange = () => change(b => { if (unlocked.checked) b.char.unlocked = ['Devotion to the King']; else delete b.char.unlocked; }, { left: false });
    put(shell.left, el('div', { className: 'wb-who' }, pic, el('div', {}, clsPick, ascPick)),
      el('div', { className: 'wb-nums' }, field('level', _('Seviye')), ...ATTRS.map(([key, name]) => field(key, name, _('Karakter ekranındaki toplam')))),
      el('div', { className: 'wb-nums three' }, field('mana', _('Maks. Mana')), field('spirit', 'Spirit'), field('points', _('Pasif puanı'))),
      fold(_('Can ve dirençler'), Boolean(['life', 'es', ...Object.keys(D.RESISTS)].some(k => c[k] !== undefined)), el('div', { className: 'wb-nums' }, field('life', 'Life'), field('es', 'Energy Shield'), ...Object.entries(D.RESISTS).map(([key, name]) => field(key, name + ' Res')))),
      mode === 'easy' ? note(_('Sayıları oyunda C tuşuyla açılan ekrandan yaz. Bilmediğini boş bırak: tahmin etmeyiz, "bilinmiyor" yazarız.')) : null,
      c.asc === 'Huntress3' ? el('label', { className: 'wb-tick' }, unlocked, _('Devotion to the King\'i açtım')) : null,
      el('h3', { textContent: _('1. silah seti') }), el('div', { className: 'wb-hands' }, slot('main'), slot('off')),
      fold(_('2. silah seti'), Boolean(build.slots.main2 || build.slots.off2), el('div', { className: 'wb-hands' }, slot('main2'), slot('off2'))),
      el('h3', { textContent: _('Giyilenler') }), el('div', { className: 'wb-doll' }, ...['helmet', 'amulet', 'body', 'gloves', 'belt', 'boots', 'ring1', 'ring2'].map(slot)), carried());
  }
  function setAsc(b, id) { b.char.asc = id; if (tree) b.nodes = b.nodes.filter(n => !tree.nodes[n]?.a || tree.nodes[n].a === id); }

  /* ---------- eşya seçici ---------- */
  // Yapıştırılan metnin yuvası; bilinmeyen sınıf null.
  const PASTE_SLOT = { Helmets: 'helmet', 'Body Armours': 'body', Gloves: 'gloves', Boots: 'boots', Belts: 'belt', Amulets: 'amulet', Rings: 'ring', Shields: 'offhand', Bucklers: 'offhand', Foci: 'offhand', Focuses: 'offhand', Quivers: 'offhand' };
  const lineOf = (row, i) => line([row.lines[i], SITE_LANG === 'en' ? '' : row.tr?.[i] || '', '']);
  const needText = req => [req?.level ? _('Sv {0}', req.level) : '', ...ATTRS.map(([k, name]) => (req?.[k] ? `${req[k]} ${name}` : ''))].filter(Boolean).join(' · ');
  // Oyundan kopyalanan metin -> { item, raw } ya da { error }. Hem "yapıştır" hem "karşılaştır" bunu kullanır.
  function readItem(text, slot) {
    const got = Compare.parse(text), kind = D.kindOf(slot), names = SLOT();
    if (!got) return { error: _('Eşya metni okunamadı. Oyunda eşyanın üstüne gelip Ctrl+C yap, buraya yapıştır.') };
    const slotOf = PASTE_SLOT[got.itemClass] || (uniqueOf(got.name)?.slot) || (/Jewel|Flask|Charm|Rune|Gem|Currency/.test(got.itemClass) ? '' : 'weapon');
    if (slotOf !== kind && !(kind === 'offhand' && slotOf === 'weapon')) return { error: _('Bu eşya ({0}) bu yuvaya takılmaz: {1}.', got.itemClass || got.name, names[slot]) };
    const plain = !['UNIQUE', 'RARE'].includes(got.rarity), base = plain ? catalog.baseNames.find(b => got.name.includes(b)) || got.name : got.base, lines = [...got.grants, ...got.mods];
    return { raw: got, item: D.cleanItem(lines.length ? { name: got.name, base, type: got.itemClass, lines, damage: got.hit, rarity: got.rarity, ilvl: got.ilvl, quality: got.quality, corrupted: got.corrupted, mirrored: got.mirrored, props: got.props, req: { level: got.level, str: got.str, dex: got.dex, int: got.int } } : { base }) };
  }
  // Eşya danışmanının (web/gear.js) Atölye'ye açılan tek kapısı.
  const gearCtx = more_ => ({ build: () => build, change, post, payload: () => D.payload(build, SITE_LANG), worn: slot => build.slots[slot], image: imageOf, needText, open: (slot, tab_) => (D.SLOTS.includes(slot) ? itemDialog(slot, null, tab_) : looseDialog(slot)), ...more_ });
  function looseDialog(key) {
    const made = BenchGear.tabs(gearCtx(), key, null, 'rare');
    dialog(_('Rare rehberi'), 'items', ...made.nodes);
  }
  function itemDialog(slot, start, startTab) {
    const kind = D.kindOf(slot), now = build.slots[slot], names = SLOT();
    const pool = [...catalog.uniques.map(u => ({ ...u, unique: true })), ...catalog.bases].filter(i => (kind === 'offhand' ? i.slot === 'offhand' || i.slot === 'weapon' : i.slot === kind) && !['flask', 'jewel'].includes(i.slot));
    let gates = {};
    const gateOf = i => gates[(i.unique ? 'unique:' : 'base:') + i.name] || '', only = { bad: false, unique: true, base: false, fit: Boolean(build.char.level), find: new Set() };
    let shown = 60, current = null, turn = 0;
    const search = el('input', { type: 'search', placeholder: _('Ad ya da özellik ara (TR / EN)'), ariaLabel: _('Eşya ara'), autocomplete: 'off' });
    const rows = el('div', { className: 'wb-items' }), side = el('div', { className: 'wb-side' }), count = el('small', {});
    const chip = (text, on, flip) => { const b = button(text, () => { flip(); b.classList.toggle('on', on()); b.ariaPressed = String(on()); shown = 60; paint(); }, 'wb-chip' + (on() ? ' on' : ''), { ariaPressed: String(on()) }); return b; };
    const filters = el('div', { className: 'wb-chips' }, chip('Unique', () => only.unique, () => { only.unique = !only.unique; }), chip(_('Taban eşya'), () => only.base, () => { only.base = !only.base; }),
      build.char.level ? chip(_('Seviyem yeter (Sv {0})', build.char.level), () => only.fit, () => { only.fit = !only.fit; }) : null, chip(_('Uymayanları da göster'), () => only.bad, () => { only.bad = !only.bad; }));
    const mods = fold(_('Özelliğe göre süz'), false, el('div', { className: 'wb-chips' }, ...FIND.map(([key, text]) => chip(text, () => only.find.has(key), () => { if (!only.find.delete(key)) only.find.add(key); }))));
    const paint = () => {
      const words = foldTr(search.value).split(/\s+/).filter(Boolean), finds = FIND.filter(([key]) => only.find.has(key));
      const found = pool.filter(i => (i.unique ? only.unique : only.base) && (!only.fit || (i.level || 0) <= build.char.level) && finds.every(([, , test]) => i.lines.some(l => test.test(l)))
        && (!words.length || words.every(w => (i.hay ||= foldTr([i.name, i.base, i.type, ...i.lines, ...(i.tr || [])].join(' '))).includes(w))));
      // Build'inle hiç çalışmayanlar listede durmaz; adını arayınca ya da istersen nedeniyle birlikte görünür.
      const all = found.length, keep = only.bad || words.length ? found : found.filter(i => gateOf(i) !== 'blocked');
      count.textContent = _('{0} eşya', keep.length) + (all > keep.length ? ' · ' + _('{0} tanesi build\'inle çalışmadığı için gizli', all - keep.length) : '');
      found.splice(0, all, ...keep);
      put(rows, ...found.slice(0, shown).map(i => el('button', { type: 'button', className: 'wb-item ' + (i.unique ? 'r-unique' : 'r-normal') + (current === i ? ' on' : ''), onclick: e => { current = i; rows.querySelector('.on')?.classList.remove('on'); e.currentTarget.classList.add('on'); detail(i.unique ? { name: i.name } : { base: i.name }, i); } },
        icon(i.img, 'wb-art'), el('span', {}, el('b', { lang: 'en', textContent: i.name }), el('small', { textContent: [i.unique ? i.base : i.type, i.level ? _('Sv {0}', i.level) : ''].filter(Boolean).join(' · ') }), gateOf(i) ? el('small', { className: 'wb-gatetag g-' + gateOf(i), textContent: gateOf(i) === 'blocked' ? _('Build\'inle çalışmaz') : _('Bir bölümünü bozar') }) : null))),
        found.length > shown ? button(_('{0} eşya daha', found.length - shown), () => { shown += 60; paint(); }) : null, found.length ? null : note(_('Bu süzgeçlere uyan eşya yok.')));
    };
    const wear = item => { window_.close(); change(b => { b.slots[slot] = item; }); };
    const made = BenchGear.tabs(gearCtx({ wear, read: text => readItem(text, slot), inspect: item => { made.go('pick'); detail(item, known(item)); } }), slot, el('div', { className: 'wb-pick' },
      el('div', { className: 'wb-list' }, search, filters, mods, count, rows), side), start ? 'pick' : startTab);
    const window_ = dialog(names[slot], 'items', ...made.nodes);
    post({ ...D.payload(build, SITE_LANG), op: 'gates', slot }).then(got => { gates = got?.rows || {}; paint(); }, () => { /* işaretler olmadan da liste çalışır; seçilen eşya yine tek tek denetlenir */ });

    // Sağ yarı: özellikler, şimdikiyle fark, eşyanın açıklaması.
    async function detail(item, row, asked) {
      const mine = ++turn, same = now && JSON.stringify(D.cleanItem(now)) === JSON.stringify(D.cleanItem(item));
      const change_ = el('div', { className: 'wb-trial' }, note(_('Değişiklik hesaplanıyor…'))), about = el('div', {}), gate = el('div', {}, note(_('Uyumluluk denetleniyor…'))), put_ = button(now ? _('Bununla değiştir') : _('Tak'), () => wear(item), 'wb-btn gold');
      const card = (title, it, r) => el('div', { className: 'wb-half' }, el('h4', { textContent: title }), el('div', { className: 'wb-itemhead' }, icon(r?.img || imageOf(it), 'wb-art'), el('div', {}, el('b', { lang: 'en', textContent: it.name || it.base }), el('small', { textContent: [r?.base || it.base || r?.type || it.type, needText(it.req || r && { ...r.req, level: r.level })].filter(Boolean).join(' · ') }))),
        ...(it.lines ? it.lines.map(l => line([l, '', ''])) : (r?.lines || []).map((_unused, i) => lineOf(r, i))), !it.lines && !r?.lines?.length ? note(_('Taban eşyanın kendi özelliği yok.')) : null);
      put(side, el('div', { className: 'wb-row' }, same ? el('span', { className: 'wb-state s-ok', textContent: _('Şu an takılı') }) : put_, same ? button(_('Çıkar'), () => { window_.close(); change(b => { delete b.slots[slot]; }); }) : null,
        now && !same ? button(_('Şu ankini çıkar'), () => { window_.close(); change(b => { delete b.slots[slot]; }); }, 'wb-btn') : null),
        gate, asked || null, el('div', { className: now && !same ? 'wb-two' : '' }, card(now && !same ? _('Yeni') : _('Özellikler'), item, row), now && !same ? card(_('Şu anki'), now, known(now)) : null), same ? null : change_, about);
      side.scrollTop = 0;
      itemAbout(item).then(info => { if (mine === turn) put(about, ...aboutItem(info)); }, () => {});
      const hold = askGate(slot, item).catch(() => null);
      hold.then(g => { if (mine !== turn) return; put(gate, g ? gateBox(g) : note(_('Uyumluluk denetlenemedi.'))); if (g?.status === 'blocked') { put_.textContent = _('Yine de tak'); put_.classList.remove('gold'); } });
      if (same) return;
      try {
        const next = D.clean(build);
        next.slots[slot] = D.cleanItem(item);
        const [before, after, g] = await Promise.all([analyse(build), analyse(next), hold]);
        if (mine === turn) put(change_, el('h4', { textContent: _('Takarsan ne değişir?') }), g?.invalid ? el('p', { className: 'wb-gatesay', textContent: _('Hasar karşılaştırması geçersiz: ana skill\'in bu eşyayla çalışmıyor.') }) : null, ...diffView({ ...D.diff(before, after), gates: [], ...(g?.invalid ? { better: [], gained: [] } : {}) }));
      } catch { if (mine === turn) put(change_, note(_('Değişiklik hesaplanamadı.'))); }
    }
    function pasteView() {
      const area = el('textarea', { rows: 9, spellcheck: false, placeholder: 'Item Class: Rings\nRarity: Rare\n…', ariaLabel: _('Eşya metni') }), said = el('p', { className: 'wb-note', role: 'status' });
      const use = () => {
        const got = readItem(area.value, slot);
        if (got.error) { said.textContent = got.error; return; }
        detail(got.item, null);
      };
      put(side, el('h4', { textContent: _('Kendi eşyanı yapıştır') }), note(_('Oyunda eşyanın üstüne gel, Ctrl+C yap ve buraya yapıştır. Metin yalnız build\'inin içinde, bu tarayıcıda durur.')), area, el('div', { className: 'wb-row' }, button(_('Oku'), use, 'wb-btn gold')), said);
      area.focus();
    }
    filters.append(button('📋 ' + _('Eşyanı yapıştır'), pasteView, 'wb-chip'));
    search.oninput = () => { shown = 60; paint(); };
    paint();
    if (start) detail(start, known(start)); else if (now) detail(now, known(now)); else put(side, note(_('Soldan bir eşya seç; özelliklerini ve build\'inde neyi değiştireceğini burada görürsün.')));
    if (search.isConnected && matchMedia('(min-width:900px)').matches) search.focus();
  }
  // Uyumluluk kapısının cevabı (gate.py). blocked: kırmızı uyarı; ok: tek satır. Cümleler sunucudan gelir.
  function gateBox(g, extra) {
    if (!g) return null;
    const main = g.reasons.filter(r => r.level !== 'note'), rest = g.reasons.filter(r => r.level === 'note');
    const row = r => el('li', {}, el('small', { textContent: r.scopeName }), el('p', { textContent: r.text }), r.line ? line(r.line) : null);
    return el('div', { className: 'wb-gate g-' + g.status, role: g.status === 'blocked' ? 'alert' : null }, el('span', { className: 'wb-gatetag', textContent: g.name }), el('b', { textContent: extra ? `${g.item}: ${g.head}` : g.head }),
      main.length ? el('ul', {}, ...main.map(row)) : null, g.idle.length ? fold(_('Boşa giden satırların ({0})', g.idle.length), false, ...g.idle.map(line)) : null, rest.length ? fold(_('Eşyanın öteki kısıtlamaları ({0})', rest.length), false, el('ul', {}, ...rest.map(row))) : null);
  }
  const askGate = (slot, item) => post({ ...D.payload(build, SITE_LANG), op: 'gate', slot, item: D.cleanItem(item) });
  function itemAbout(item) {
    const body = { op: 'item', lang: SITE_LANG, item: D.cleanItem(item), loadout: { main: build.slots.main } }, key = JSON.stringify(body);
    if (!itemInfo.has(key)) itemInfo.set(key, post(body).catch(error => { itemInfo.delete(key); throw error; }));
    return itemInfo.get(key);
  }
  /* Gelişmiş eşya kartı: ne yapar, neyi açar, neyle güçlenir, neyi değiştirir, hangi skill, ne zaman verimsiz, hangi eşyalar. */
  function aboutItem(info) {
    if (!info) return [];
    const useful = info.mods.filter(m => m.text), key = useful.filter(m => !m.rank), rest = useful.filter(m => m.rank);
    const say = m => [[_('Ne yapar'), m.text.what], [_('Ne güçlendirir'), m.text.scales], [_('Neyi açar'), m.text.opens], [_('Ne zaman verimsiz'), m.text.fails]].filter(([, v]) => v && v !== '—').flatMap(([k, v]) => [el('dt', { textContent: k }), el('dd', {}, ...rich(v))]);
    const mod = (m, open) => fold([el('small', { textContent: m.name }), el('span', {}, ...rich(m.line[1] || m.line[0]))], open, el('dl', {}, ...say(m)), m.line[1] ? el('p', { className: 'wb-line' }, el('em', { lang: 'en', textContent: m.line[0] })) : null,
      m.skills.length ? el('p', { className: 'wb-note', textContent: _('Bunu taşıyan skill\'ler: {0}', m.skills.join(', ') + (m.count > m.skills.length ? ' +' + (m.count - m.skills.length) : '')) }) : null);
    return [key.length ? el('h4', { textContent: _('Bu eşyayı özel yapan') }) : null, ...key.map((m, i) => mod(m, i === 0)), rest.length ? fold(_('Diğer satırların anlamı ({0})', rest.length), !key.length && rest.length < 4, ...rest.map(m => mod(m, false))) : null,
      info.opens.length ? el('p', { className: 'wb-note' }, el('b', { textContent: _('Kullanılabilir hale getirdiği mekanikler: ') }), info.opens.map(o => o.name).join(', ')) : null,
      info.friends.length ? fold(_('Birlikte çalıştığı eşyalar ({0})', info.friends.length), false, ...info.friends.map(f => el('div', { className: 'wb-idea' }, icon(f.card.img), el('div', {}, game(f.card.name), line(f.line))))) : null];
  }
  const VERDICT_OF = key => el('span', { className: 'wb-verdict v-' + key, textContent: VERDICT()[key] });
  function diffView(d) {
    const rows = (title, className, items, hint = '') => (items.length ? el('div', { className: 'wb-diff ' + className }, el('b', { textContent: title }), hint ? el('small', { textContent: ' ' + hint }) : null, el('ul', {}, ...items)) : null);
    const check = r => el('li', {}, el('strong', { textContent: r.name }), r.from && r.from !== r.to ? ` ${STATE()[r.from]} → ${STATE()[r.to]}` : '', r.text ? el('small', { textContent: r.text }) : null);
    const said = g => el('li', { textContent: g.text }), warn = n => el('li', {}, ...rich(n.code ? MechanicText.warn(n) : n.text));
    const NEED = { level: _('Seviye'), str: 'Strength', dex: 'Dexterity', int: 'Intelligence', spirit: 'Spirit' };
    const need = n => el('li', {}, el('strong', { textContent: NEED[n.key] }), ` ${n.from} → ${n.to}`, n.have === null || n.have === undefined ? null : el('small', { className: n.short ? 'bad' : '', textContent: n.short ? _('Sende {0}: yetmiyor.', n.have) : _('Sende {0}.', n.have) }));
    const out = [...(d.gates || []).map(g => gateBox(g, true)), d.verdict[0] === d.verdict[1] ? el('p', { className: 'wb-note' }, _('Durum aynı kalır: '), VERDICT_OF(d.verdict[1])) : el('p', {}, VERDICT_OF(d.verdict[0]), ' → ', VERDICT_OF(d.verdict[1])),
      rows(_('Yeni kazanılanlar'), 'good', [...d.better.map(check), ...d.gained.map(said)]),
      rows(_('Gerçekten kaybedilenler'), 'bad', [...d.worse.map(check), ...d.lost.map(said)], _('önceden vardı, artık yok')),
      rows(_('Yeni riskler'), 'warn', [...d.risks.map(check), ...d.warned.map(warn)]),
      rows(_('Artan gereksinimler'), 'warn', d.needs.filter(n => n.to > n.from).map(need)),
      rows(_('Hafifleyen gereksinimler'), 'good', d.needs.filter(n => n.to < n.from).map(need)),
      rows(_('Artık geçerli olmayan uyarılar'), 'gone', d.solved.map(warn)),
      d.same.length ? fold(_('Değişmeyen eksiklikler ({0})', d.same.length), false, note(_('Bunlar önceden de yoktu; bu değişiklik yüzünden kaybetmiyorsun.')), el('ul', { className: 'wb-diff gone' }, ...d.same.map(check))) : null].filter(Boolean);
    return out.length > (d.same.length ? 2 : 1) ? out : [...out, note(_('Kazanç, kayıp ya da yeni risk bulamadık. Etkisi yalnız sayısal olabilir; sayı hesaplamıyoruz.'))];
  }

  /* ---------- skill'ler ---------- */
  const usableWith = g => { const w = result?.worn?.main?.type || ''; return !g.weapon || /^Any/.test(g.weapon) || g.weapon.split(/, | & | or /).map(x => x.trim()).includes(w); };
  function addSkill(id, supports = []) {
    if (build.skills.some(s => s.gem === id)) return _('Bu skill zaten build\'inde. Aynı gem bir kez takılır.');
    if (build.skills.length >= D.MAX_SKILLS) return _('En çok {0} skill eklenebilir.', D.MAX_SKILLS);
    change(b => { b.skills.push({ gem: id, role: '', supports: supports.filter(x => !blocked(id, x)) }); });
    chosenSkill = id;
    return '';
  }
  // Support neden eklenemez (uyumluluk listesi dışında): kategori, karakterde teklik, yer.
  function blocked(gem, id, others = build.skills) {
    const g = byId.get(id), s = others.find(x => x.gem === gem), mine = s?.supports || [];
    if (!g) return _('Support bulunamadı.');
    if (mine.includes(id)) return _('Bu support zaten takılı.');
    const clash = BuildSummary.clash ? mine.map(x => byId.get(x)).find(x => x && BuildSummary.clash(g, x)) : null;
    if (clash) return _('{0} ile aynı kategoride; oyun ikisini birden kabul etmez.', clash.name);
    const owner = g.once && others.find(x => x.gem !== gem && x.supports.includes(id));
    if (owner) return _('Karakterde yalnız bir skill\'e takılabilir; şu an {0} üzerinde.', gemName(owner.gem));
    return mine.length >= D.MAX_SUPPORTS ? _('Beş yuva da dolu; önce birini çıkar.') : '';
  }
  function socket(gem, id, said) {
    const why = blocked(gem, id);
    if (why) { if (said) said.textContent = why; return false; }
    change(b => b.skills.find(s => s.gem === gem).supports.push(id));
    return true;
  }
  function skillDialog(start = '') {
    const search = el('input', { type: 'search', value: start, placeholder: _('Skill adı ya da etiket ara'), ariaLabel: _('Skill ara'), autocomplete: 'off' }), rows = el('div', { className: 'wb-items' }), said = el('p', { className: 'wb-note', role: 'status' });
    const armed = Boolean(build.slots.main);
    let fit = armed, shown = 80;
    const only = armed ? button(_('Silahımla kullanılabilenler'), () => { fit = !fit; only.classList.toggle('on', fit); paint(); }, 'wb-chip on') : null;
    const paint = () => {
      const words = foldTr(search.value).split(/\s+/).filter(Boolean);
      const found = index.filter(g => !g.support && g.tier && (!fit || usableWith(g)) && words.every(w => (foldTr([g.name, g.type, ...g.tags].join(' '))).includes(w))).sort((a, b) => a.name.localeCompare(b.name));
      put(rows, ...found.slice(0, shown).map(g => peek(el('button', { type: 'button', className: 'wb-item', onclick: () => { const why = addSkill(g.id); if (why) said.textContent = why; else { win.close(); show('skills'); } } }, icon(g.icon), el('span', {}, el('b', { lang: 'en', textContent: g.name }), el('small', { textContent: [g.type, g.weapon || ''].filter(Boolean).join(' · ') }))), g.id)),
        found.length > shown ? button(_('{0} skill daha', found.length - shown), () => { shown += 80; paint(); }) : null, found.length ? null : note(_('Bu aramaya uyan skill yok.')));
    };
    search.oninput = () => { shown = 80; paint(); };
    const hints = (result?.ideas.skills || []).slice(0, 6);
    const win = dialog(_('Skill ekle'), 'skills', el('div', { className: 'wb-pickskill' }, hints.length ? el('div', { className: 'wb-hints' }, el('h4', { textContent: _('Build\'ine uyanlar') }), ...hints.map(h => el('div', { className: 'wb-idea' }, icon(h.card.img), el('div', {}, game(h.card.name), el('p', {}, ...rich(h.why[0] || ''))), button(_('Ekle'), () => { const why = addSkill(h.card.id.slice(4)); if (why) said.textContent = why; else { win.close(); show('skills'); } })))) : null,
      el('div', { className: 'wb-list' }, search, only ? el('div', { className: 'wb-chips' }, only) : null, said, rows)));
    paint();
    search.focus();
  }
  function openTray(id) { chosenSkill = id; paintTab(); shell.body.querySelector('.wb-tray')?.scrollIntoView({ block: 'nearest' }); }
  function supportName(id) { return byId.get(id)?.name || id; }
  // Support'ların oyundaki metni (açıklama + satırlar), sayfanın dilinde; Skill'ler sekmesi ilk açılınca bir kez alınır.
  let supportText = null, supportLoad = null;
  const loadSupportText = () => (supportLoad ||= fetch('/api/supports?lang=' + SITE_LANG).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(x => { supportText = x; }, () => { supportLoad = null; }));
  // Fareyle üzerine gelince (ya da klavyeyle odaklanınca) gem bilgi penceresi. Dokunmatikte açılmaz: parmak seçim yapar, metin zaten satırdadır.
  function peek(node, id, level) {
    node.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') schedulePreview(id, node, level); });
    node.addEventListener('focus', () => { if (node.matches(':focus-visible')) schedulePreview(id, node, level); });
    for (const type of ['pointerleave', 'blur']) node.addEventListener(type, scheduleClose);
    for (const type of ['click', 'dragstart']) node.addEventListener(type, closePreview);
    return node;
  }
  function skillCard(row) {
    const mine = !row.host && build.skills.find(s => s.gem === row.gemId), more = !row.host && !mine && build.extra?.more?.some(s => s.gem === row.gemId), g = byId.get(row.gemId) || {}, said = el('p', { className: 'wb-note bad', role: 'status' });
    const roles = el('select', { ariaLabel: _('Görev: {0}', row.name), disabled: !mine }, row.role ? null : el('option', { value: '', textContent: _('Görev seçilmedi'), selected: true }), ...D.ROLES.map(r => el('option', { value: r, textContent: ROLE()[r], selected: row.role === r })));
    roles.onchange = () => change(b => { for (const s of b.skills) if (roles.value === 'main' && s.role === 'main') s.role = ''; b.skills.find(s => s.gem === row.gemId).role = roles.value; }, { left: false });
    const fact = (label, value, className = '') => (value ? el('span', { className }, el('small', { textContent: label }), value) : null);
    const STATUS = { no: _('Bu silahla kullanılamaz'), noweapon: _('Silah seçilmedi'), set2: _('2. silah setiyle'), Shield: _('Kalkan gerekir'), Buckler: _('Buckler gerekir'), dual: _('İki silah gerekir'), giver: _('Onu veren eşya gerekir') };
    const shut = row.status === 'shut', price = row.cost, amount = price && (price.value === null ? _('gem seviyesi gerekli') : `${price.state === 'about' ? '≈ ' : ''}${price.per === 'use' ? _('{0} / kullanım', price.value) : _('{0} / sn', price.value)}`);
    const level = mine ? el('input', { type: 'number', min: 1, max: 40, value: mine.level || '', placeholder: '–', ariaLabel: _('Gem seviyesi: {0}', row.name), onchange: e => { const n = Math.round(Number(e.target.value)); change(b => { const s = b.skills.find(x => x.gem === row.gemId); if (n >= 1 && n <= 40) s.level = n; else delete s.level; }, { left: false }); } }) : null;
    const sockets = mine ? el('div', { className: 'wb-sockets' }, ...Array.from({ length: D.MAX_SUPPORTS }, (_unused, i) => {
      const id = mine.supports[i], s = id && (row.supports.find(x => x.gem === id) || result.skills.filter(r => r.host === row.name).flatMap(r => r.supports).find(x => x.gem === id));          // meta gem'in support'u içindeki skill'e işleyebilir
      return s ? peek(el('div', { className: `wb-sock c-${s.colour}${s.bad ? ' bad' : s.weak ? ' weak' : ''}` }, icon(s.img), el('b', { lang: 'en', textContent: s.name }), button('✕', () => change(b => { const k = b.skills.find(x => x.gem === row.gemId); k.supports = k.supports.filter(x => x !== s.gem); }), 'wb-x', { ariaLabel: _('Çıkar: {0}', s.name) })), s.gem)
        : button('+', () => openTray(row.gemId), 'wb-sock empty', { ariaLabel: _('Support ekle') }); })) : null;
    // Meta gem'in içindeki skill: support değildir ve ayrı bir skill yuvası tutmaz. İlişki build kaydında `inside` olarak durur.
    const inner = mine?.inside?.length ? el('div', { className: 'wb-inside' }, ...mine.inside.map(x => {
      const r = result.skills.find(k => k.host === row.name && k.gemId === x.gem), label = !r || r.who === 'triggered' ? _('Tetiklenen skill') : r.who === 'totem' ? _('Totemin kullandığı skill') : _('Minion\'ın kullandığı skill');
      const depth = el('input', { type: 'number', min: 1, max: 40, value: x.level || '', placeholder: '–', ariaLabel: _('Gem seviyesi: {0}', gemName(x.gem)), onchange: e => { const n = Math.round(Number(e.target.value)); change(b => { const k = b.skills.find(s => s.gem === row.gemId)?.inside?.find(s => s.gem === x.gem); if (!k) return; if (n >= 1 && n <= 40) k.level = n; else delete k.level; }, { left: false }); } });
      return el('div', { className: 'wb-innergem' }, el('i', { ariaHidden: 'true', textContent: '↳' }), icon(r?.img || byId.get(x.gem)?.icon, 'wb-gem'), el('div', {}, el('small', { textContent: label }), peek(button(gemName(x.gem), () => openGem(x.gem), 'wb-supname', { lang: 'en', ariaLabel: _('Gem kartı: {0}', gemName(x.gem)) }), x.gem)), el('label', { className: 'wb-lvl' }, el('small', { textContent: _('Gem seviyesi') }), depth),
        button('✕', () => change(b => { const s = b.skills.find(k => k.gem === row.gemId); s.inside = s.inside.filter(k => k.gem !== x.gem); if (!s.inside.length) delete s.inside; }), 'wb-x', { ariaLabel: _('Çıkar: {0}', gemName(x.gem)) }));
    })) : null;
    const FIT = { no: _('Takılamaz'), wasted: _('Takılır, işe yaramaz'), if: _('Takılır, koşullu işler'), part: _('Takılır, bir bölüme işler'), works: _('Takılır, işler'), open: _('Takılır, etkisi okunamadı'), unsure: _('Belirsiz'), off: _('Takılı, şu an aktif değil') };
    const node = el('article', { className: 'wb-skill' + (row.host ? ' inner' : '') + (mine && chosenSkill === row.gemId ? ' on' : '') + (row.status === 'no' ? ' off' : shut ? ' off shut' : '') },
      el('header', {}, icon(row.img || g.icon, 'wb-gem'), el('div', {}, el('b', { lang: 'en', textContent: row.name }), row.host ? el('small', { textContent: (row.who === 'triggered' ? _('Tetiklenen skill') + ' · ' : '') + _('{0} kullanır; sen basmazsın', row.host) }) : row.by ? el('small', { textContent: _('Veren: {0}', row.by) }) : more ? el('small', { textContent: _('Aktarılan ek skill: atölyenin dokuz yuvasına sığmadı') }) : null, types(row.types)), row.host ? null : roles, mine ? button(mine.off ? _('Devreye al') : _('Devre dışı bırak'), () => change(b => { const s = b.skills.find(x => x.gem === row.gemId); if (s.off) delete s.off; else s.off = true; }, { left: false }), 'wb-btn small', { ariaPressed: String(!mine.off), title: _('Kapatınca build\'inde kalır ama hesaba girmez.') }) : null, mine ? button('✕', () => change(b => { b.skills = b.skills.filter(s => s.gem !== row.gemId); }), 'wb-x', { ariaLabel: _('Skill\'i çıkar: {0}', row.name) }) : null),
      el('div', { className: 'wb-facts' }, fact(_('Silah'), row.weapon || _('Şart yok'), STATUS[row.status] ? 'bad' : ''), fact(_('Nitelik'), row.attr), level ? el('label', { className: 'wb-lvl' }, el('small', { textContent: _('Gem seviyesi') }), level) : null, price ? fact(price.unit === 'both' ? _('Bedeli (Mana ve Life)') : price.unit === 'Life' ? _('Bedeli (Life)') : _('Bedeli (Mana)'), amount) : null,
        fact('Spirit', row.spirit ? String(row.spirit) : ''), fact(_('Bekleme'), row.cooldown ? _('{0} sn', row.cooldown) : ''), fact(_('Koşul'), row.when.join(', ')), fact(_('Hasar koşulu'), (row.hurts || []).join(', '))),
      ...(row.perks || []).filter(p => p.role === 'bypass' || p.role === 'open' || p.on || mode === 'expert').map(p => el('div', { className: 'wb-perk' + (p.on ? ' on' : '') }, el('b', { textContent: (p.on ? '✓ ' : 'ℹ ') + (p.role === 'open' ? _('Belirsiz: metin söylemiyor') : p.role === 'bypass' ? (p.on ? _('Sinerji: cooldown atlatma') : _('İsteğe bağlı: cooldown atlatma')) : p.on ? _('Sinerji: ek etki') : _('İsteğe bağlı: ek etki')) }), el('p', { textContent: p.text }), ...(p.notes || []).map(n => el('p', { className: 'wb-perknote', textContent: '• ' + n })), line(p.line))),
      STATUS[row.status] ? el('p', { className: 'wb-note bad', textContent: STATUS[row.status] + (row.weapon ? ': ' + row.weapon : '') }) : null,
      shut ? el('div', { className: 'wb-shut' }, el('b', { textContent: _('Şu an kullanılamaz') }), el('p', { textContent: row.off.why }), line(row.off.line), el('small', { textContent: row.off.by ? _('Seçimin duruyor: {0} kalkınca kendiliğinden geri gelir.', row.off.by) : row.off.kind === 'user' ? _('Seçimin duruyor; açınca yeniden hesaba girer.') : _('Seçimin duruyor; şart sağlanınca kendiliğinden geri gelir.') })) : null, row.status === 'no' && row.off ? el('p', { className: 'wb-note', textContent: _('Hasara, zincirlere ve önerilere katılmıyor. Seçimin duruyor.') }) : null,
      row.avail?.state === 'cond' && row.avail.why ? el('p', { className: 'wb-note', textContent: _('Koşullu: {0}', row.avail.why) }) : null, inner, sockets,
      price && !shut && price.state !== 'calc' ? el('p', { className: 'wb-note', textContent: price.say }) : null,
row.supports.length ? el('ul', { className: 'wb-fits' }, ...row.supports.filter(s => mode === 'expert' || s.fit !== 'open').map(s => el('li', { className: 'f-' + s.fit }, peek(button(s.name, () => openGem(s.gem), 'wb-supname', { lang: 'en', ariaLabel: _('Gem kartı: {0}', s.name) }), s.gem), el('span', { className: 'wb-tag', textContent: FIT[s.fit] }), el('small', { textContent: s.bad || s.fitWhy }), supportSays(s.gem)))) : null, said,
      row.carries.length ? fold(_('Silahın gücünü nasıl kullanıyor?'), mode === 'expert', ...row.carries.map(c => el('div', { className: 'wb-carry c-' + c.state }, el('p', {}, ...rich(c.why)), line(c.line)))) : null,
      row.text.length ? fold(_('Oyundaki metni'), false, ...row.text.map(line)) : null,
      el('div', { className: 'wb-row' }, mine ? button(_('Support seç'), () => openTray(row.gemId), 'wb-btn small') : null, button(_('Gem kartı'), () => openGem(row.gemId), 'wb-btn small')));
    if (mine) {
      node.ondragover = e => { if (e.dataTransfer.types.includes('text/x-support')) { e.preventDefault(); node.classList.add('drop'); } };
      node.ondragleave = () => node.classList.remove('drop');
      node.ondrop = async e => {
        e.preventDefault();
        node.classList.remove('drop');
        const id = e.dataTransfer.getData('text/x-support'), fits = (await getGem(row.gemId)).supports?.includes(id);
        if (fits) socket(row.gemId, id, said); else said.textContent = await misfit(row, id);
      };
    }
    return node;
  }
  // Uymayan support'un gerekçesi: oyunun kendi "Supports ..." cümlesi.
  async function misfit(row, id) {
    const g = await getGem(id), text = g.effects?.[0]?.description || '', first = text.split(/(?<=[.,;])\s/)[0].replace(/[.,;]$/, '');
    return _('{0} buraya uymaz. Metni: “{1}”. {2} ise: {3}.', g.name, first, row.name, [byId.get(row.gemId)?.type, ...(byId.get(row.gemId)?.tags || [])].filter(Boolean).join(', '));
  }
  function supportSays(id) {
    const [text, lines] = supportText?.[id] || ['', []];
    return text || lines.length ? el('div', { className: 'wb-supsays' }, text ? el('p', {}, ...rich(text)) : null, lines.length ? el('ul', {}, ...lines.map(x => el('li', {}, ...rich(x)))) : null) : null;
  }
  function supportTray(row) {
    const body = el('div', { className: 'wb-traylist' }, note(_('Yükleniyor…'))), said = el('p', { className: 'wb-note', role: 'status' }), search = el('input', { type: 'search', placeholder: _('Support ara'), ariaLabel: _('Support ara'), autocomplete: 'off' });
    let detail = null, others = false;
    const why = new Map((result.ideas.supports || []).map(s => [s.card.gem, s])), order = [...why.keys()], bad = result.ideas.badSupports || [];
    const paint = () => {
      const words = foldTr(search.value).split(/\s+/).filter(Boolean), match = g => words.every(w => foldTr([g.name, ...g.tags].join(' ')).includes(w)), ids = new Set(detail.supports);
      const good = rankSupports(detail.supports.map(id => byId.get(id)).filter(Boolean), detail).filter(match), main = result.main === 'gem:' + row.gemId;
      const place = g => (why.has(g.id) ? order.indexOf(g.id) : order.length);
      if (main) good.sort((a, b) => place(a) - place(b));            // motorun kendi önem sırası
      const chip = (g, fits) => {
        const stop = fits ? blocked(row.gemId, g.id) : _('Bu skill\'e uymaz; nedeni için dokun.');
        const [text, lines] = supportText?.[g.id] || ['', []], warn = stop || fits && detail.warn?.[g.id] && '⚠ ' + detail.warn[g.id];
        const node = el('button', { type: 'button', className: 'wb-support' + (stop ? ' stop' : ''), draggable: fits && !stop, onclick: async () => { if (fits) socket(row.gemId, g.id, said); else said.textContent = await misfit(row, g.id); } },
          icon(g.icon), el('span', {}, el('b', { lang: 'en', textContent: g.name }), warn ? el('small', { className: 'warn', textContent: warn }) : null, el('small', { textContent: text || lines.join(' ') || g.tags.join(', ') })), fits ? fitChip(g.id, detail) : null);
        node.ondragstart = e => { e.dataTransfer.setData('text/x-support', g.id); e.dataTransfer.effectAllowed = 'copy'; };
        return peek(node, g.id);
      };
      put(body, ...good.slice(0, words.length ? 60 : 24).map(g => chip(g, true)), good.length ? null : note(_('Uyan support bulunamadı.')),
        others ? el('h4', { textContent: _('Bu skill\'e uymayanlar') }) : null, ...(others ? index.filter(g => g.support && !ids.has(g.id) && match(g)).slice(0, 24).map(g => chip(g, false)) : []));
    };
    Promise.all([getGem(row.gemId), loadSupportText()]).then(([g]) => { detail = row.wasted ? { ...g, warn: row.wasted } : g; paint(); }, () => put(body, note(_('Support listesi alınamadı.'))));
    search.oninput = () => detail && paint();
    const flip = button(_('Uymayanları da göster'), () => { others = !others; flip.classList.toggle('on', others); if (detail) paint(); }, 'wb-chip');
    return el('aside', { className: 'wb-tray' }, el('h3', {}, _('Support\'lar: '), el('span', { lang: 'en', textContent: row.name })), note(_('Karta sürükle ya da dokun. Üzerine gelince ayrıntısı açılır. Yüzde, benzer skill\'lerde oyunun bu support\'u önerme oranıdır; güç değildir.')), search, el('div', { className: 'wb-chips' }, flip), said, body,
      result.main === 'gem:' + row.gemId && bad.length ? fold(_('Uyar ama bu build\'e ters ({0})', bad.length), false, ...bad.map(b => el('p', { className: 'wb-note warn', textContent: `${b.name}: ${b.why}` }))) : null);
  }
  function skillsTab() {
    // İçindeki skill, onu taşıyan meta gem'in hemen altında durur.
    const own = result.skills.filter(r => !r.host), hung = r => result.skills.filter(x => x.host === r.name), rows = [...own.flatMap(r => [r, ...hung(r)]), ...result.skills.filter(r => r.host && !own.some(x => x.name === r.host))], active = rows.find(r => !r.host && r.gemId === chosenSkill && build.skills.some(s => s.gem === r.gemId)) || rows.find(r => !r.host && build.skills.some(s => s.gem === r.gemId));
    if (active) chosenSkill = active.gemId;
    if (!supportText && rows.some(r => r.supports.length)) loadSupportText().then(() => { if (supportText && shell?.body.querySelector('.wb-skillgrid')) paintTab(); });
    return [el('div', { className: 'wb-row' }, button('+ ' + _('Skill ekle'), () => skillDialog(), 'wb-btn gold'), el('small', { textContent: _('{0} / {1} skill', build.skills.length, D.MAX_SKILLS) }), rows.length ? LevelSkill.jump() : null),
      rows.length ? el('div', { className: 'wb-skillgrid' }, el('div', { className: 'wb-cards' }, ...rows.map(skillCard)), active ? supportTray(active) : null) : note(_('Henüz skill yok. Silahını seçersen o silahla kullanılabilenleri öne alırız.')),
      rows.length ? LevelSkill.box({ post, payload: () => D.payload(build, SITE_LANG) }) : null].filter(Boolean);
  }

  /* ---------- pasif ağaç ---------- */
  const PASSIVE = () => [['now', _('Hemen fayda sağlar'), _('Satırının koşulu build\'inde karşılanıyor.')], ['needs', _('Başka bir mekanik gerektirir'), _('Önce yazan parçayı eklemelisin; o olmadan satır işlemez.')],
    ['other', _('Alternatif build yönü'), _('Başka bir tarza ait ya da oyunun bir kuralını değiştiriyor.')], ['unfit', _('Mevcut build\'e uygun değil'), _('Yakınında ama sana zarar verir ya da işlemez.')]];
  // Rota, çoklu seçim ve toplu kaldırma: web/benchtree.js (ekran) + web/treepick.js (yol, puan). Yolun tek kaynağı odur.
  const picks = BenchTree.create({ build: () => build, payload: (b = build) => D.payload(b, SITE_LANG), clean: D.clean, post, tree: () => tree, graph: () => graph, change: work => change(work, { left: false }), button, note, fold, MAX: D.MAX_NODES, road: () => road,
    nodeLine: text => nodeLine(text), nodeIcon: id => nodeIcon(id), game: name => game(name), repaint: () => { road = []; if (view?.host) paintTree(view.node.parentNode || view.host); }, focus: id => { view.pick = id; view.map.mark(id); view.paintNode(); } });
  function path(to) {   // alınanlardan (ya da başlangıçtan) hedefe en kısa yol; alınmışsa [], ulaşılamıyorsa null
    const r = picks.model()?.route(to);
    return !r ? null : r.ok ? r.ids : r.why === 'owned' ? [] : null;
  }
  // Hasar Danışmanı (web/damage.js): denemeler build'in kopyasında yapılır; build'i yalnız change değiştirir.
  const damageCtx = () => ({ build: () => build, change: work => change(work, { left: true }), post, payload: (b = build) => D.payload(b, SITE_LANG), clean: D.clean, loadTree, path, blocked, typeOf: item => typeOf(known(item) || item), go: key => show(key), repaint: paintTab, nodeName: id => tree.nodes[id].n,
    weapons: () => [...catalog.uniques.filter(u => u.slot === 'weapon').map(u => ({ name: u.name, type: typeOf(u), level: u.level || catalog.baseBy.get(u.base)?.req?.level, unique: true })), ...catalog.bases.filter(x => x.slot === 'weapon').map(x => ({ name: x.name, type: x.type, level: x.level || x.req?.level }))],
    offhands: () => [...catalog.uniques.filter(u => u.slot === 'offhand').map(u => ({ name: u.name, level: u.level || catalog.baseBy.get(u.base)?.req?.level, unique: true })), ...catalog.bases.filter(x => x.slot === 'offhand').map(x => ({ name: x.name, level: x.level || x.req?.level }))],
    openSlot: slot => itemDialog(slot, undefined, 'rare'), showRoute: async ids => { treeMode = 'map'; show('tree'); await loadTree(); picks.multi.area(ids.filter(id => !build.nodes.includes(id))); },
    skills: () => index.filter(g => !g.support && g.tier), nodes: () => Object.entries(tree.nodes).filter(([, n]) => ['notable', 'keystone'].includes(n.t)).map(([id, n]) => [n.n, id]),
    linesOf: item => { const row = known(item); return { lines: item.lines || row?.lines || [], base: item.base || row?.base || row?.name || '', type: typeOf(row || item) }; } });
  async function takeNode(id) {
    await loadTree();
    if (!build.char.cls) return _('Önce sol panelden sınıfını seç: ağaçta oradan başlarsın.');
    const node = tree.nodes[id], way = path(id);
    if (!way) return node?.a ? _('{0} için önce Ascendancy\'si seçilmeli.', node.n) : _('{0} düğümüne buradan ulaşılamıyor.', node?.n || id);
    return way.length ? picks.take(way) : '';
  }
  // Pasif ağaç sekmesinin iki görünümü: harita ve Keystone Danışmanı.
  let treeMode = 'map', road = [];
  const stoneCtx = () => ({ build: () => build, change, post, payload: () => D.payload(build, SITE_LANG), loadTree, openAdvisor: key => { treeMode = 'stones'; BenchStones.show(key); show('tree'); },
    showNode: async (id, way = []) => { treeMode = 'map'; road = way; show('tree'); await loadTree(); if (!view) return; view.pick = id; view.map.mark(id); paintTree(view.node.parentNode || view.host); view.node.scrollIntoView({ block: 'nearest' }); },
    takeNodes: nodes => { road = []; const next = picks.model()?.take(nodes); if (next) change(b => { b.nodes = next; }, { left: false }); },
    openItem: u => { const slot = freeSlot(u.slot, typeOf(uniqueOf(u.name))); if (slot) itemDialog(slot, { name: u.name }); else navigate('/esyalar?ara=' + encodeURIComponent(u.name)); },
    addSkill: id => addSkill(id), addSupport: id => { const at = build.skills.findIndex(s => s.gem === (result?.main || '').replace(/^gem:/, '')); if (at < 0) return _('Önce gem olarak takılı bir ana skill seç.'); const why = blocked(build.skills[at].gem, id); if (!why) change(b => { b.skills[at].supports.push(id); }); return why; },
    // Keystone merkezli yeni build: ayrı bir kayıt; açık build'e dokunulmaz.
    start: async (parts, name) => {
      const from = parts.from === 'build' ? JSON.parse(JSON.stringify(build)) : {}, owner = overview.ascendancies.find(a => a.id === parts.asc), slot = parts.unique && freeSlot(parts.unique.slot, parts.unique.type || '');
      const next = { ...from, char: { ...parts.char, ...(owner && { cls: owner.cls, asc: owner.id }) }, slots: { ...from.slots }, skills: [...(from.skills || [])], nodes: owner && owner.cls !== parts.char.cls ? [] : from.nodes || [], stones: [...new Set([...(from.stones || []), parts.stone])] };
      if (slot) next.slots[slot] = { name: parts.unique.name };
      if (parts.skill && !next.skills.some(s => s.gem === parts.skill)) next.skills = [{ gem: parts.skill, role: next.skills.some(s => s.role === 'main') ? '' : 'main', supports: [] }, ...next.skills].slice(0, D.MAX_SKILLS);
      if ((await receive(next, { how: 'new', name: _('{0} build\'i', name) })).full) return _('En çok {0} build saklanabiliyor. Eskilerden birini sil.', D.MAX_BUILDS);
      treeMode = 'stones'; BenchStones.show('mine'); tab = 'tree'; paintAll(); refresh(0);
      return '';
    } });
  const treeModes = () => el('div', { className: 'wb-chips ks-modes', role: 'group', ariaLabel: _('Pasif ağaç görünümü') }, ...[['map', _('Harita')], ['stones', _('Keystone Danışmanı')]].map(([key, text]) => button(text, () => { treeMode = key; paintTab(); }, 'wb-chip' + (treeMode === key ? ' on' : ''), { ariaPressed: String(treeMode === key) })));
  function treeTab() {
    return treeMode === 'stones' ? [treeModes(), BenchStones.panel(stoneCtx())] : [treeModes(), ...mapTab()];
  }
  function mapTab() {
    const host = el('div', {}, note(_('Ağaç yükleniyor…')));
    if (!build.char.cls) return [note(_('Pasif ağaç için önce sol panelden sınıfını seç: ağaçta oradan başlarsın, uzaklıklar oradan ölçülür.'))];
    loadTree().then(() => { if (tab === 'tree') paintTree(host); }, () => put(host, note(_('Ağaç verisi alınamadı.'))));
    return [host];
  }
  function paintTree(host) {
    const cls = tree.classes.find(c => c.name === build.char.cls), mineAsc = cls.asc.find(a => a.id === build.char.asc) || null, key = cls.name + '/' + (mineAsc?.id || '');
    const stats = id => Planner.statsOf(tree, cls, mineAsc, id);
    if (view?.key !== key) {
      const info = el('div', { className: 'wb-nodeinfo' }), near = el('div', {}), top = el('div', {});
      const map = MiniTree.create(tree, cls, mineAsc, { picks: () => ({ picks: build.extra?.attrs, skills: new Set([...build.skills, ...(build.extra?.more || []), ...(build.extra?.granted || [])].map(s => gemName(s.gem))) }), stats, insetPick: true, multi: picks.multi, tooltip: id => picks.tip(id) || [el('b', { textContent: tree.nodes[id].n }), ...stats(id).map(s => el('span', { textContent: s }))], onPick: id => { view.pick = id; map.mark(id); paintNode(); } });
      const parts = picks.attach(map, stats, build.id + '/' + key);
      view = { key, map, info, near, top, pick: '', node: el('div', { className: 'wb-treetab' }, top, el('div', { className: 'wb-treegrid' }, el('div', {}, parts.tools, map.node, map.choices, parts.panel, info), near)) };
    }
    const paintNode = () => {
      const id = view.pick, node = tree.nodes[id], said = el('p', { className: 'wb-note', role: 'status' });
      if (!node || ['classStart', 'ascStart'].includes(node.t)) return put(view.info, note(_('Haritada ya da listede bir düğüme dokun; özelliğini ve kaç puan uzakta olduğunu görürsün.')));
      const own = build.nodes.includes(id), way = own ? [] : path(id), losing = own ? picks.model().drop([id]).ids.length : 0, set = picks.model().bound.get(id);
      put(view.info, el('div', { className: 'wb-idea' }, nodeIcon(id, 40), el('div', {}, game(node.n), ...stats(id).map(s => nodeLine(s)), set ? note(_('Yalnız {0}. silah seti açıkken çalışır.', set)) : null),
        own ? button(losing > 1 ? _('Bırak ({0} düğüm)', losing) : _('Bırak'), () => picks.ask([id])) : way ? button(_('Al ({0} puan)', way.length), async () => { said.textContent = await takeNode(id); }, 'wb-btn gold') : el('small', { textContent: _('Buradan ulaşılamıyor') })), said);
    };
    view.paintNode = paintNode;
    const tests = FIND.filter(([k]) => nodeFind.has(k));
    const hits = tests.length ? Object.keys(tree.nodes).filter(id => { const n = tree.nodes[id]; return (!n.a || n.a === mineAsc?.id) && n.t !== 'mastery' && stats(id).some(s => tests.some(([, , test]) => test.test(s))); }) : [];
    view.map.set(build.nodes);
    view.map.highlight(road.length ? [] : hits);
    view.host = host;
    const plans = (build.stones || []).filter(id => tree.nodes[id]);
    put(view.top, road.length ? el('div', { className: 'wb-row' }, note(_('Haritada {0} yolu işaretli: {1} düğüm.', tree.nodes[road.at(-1)]?.n || '', road.length)), button(_('Yolu gizle'), () => { road = []; paintTree(host); }, 'wb-btn small')) : null, plans.length ? note(_('Planladığın Keystone: {0}. Alana kadar hesaba girmez.', plans.map(id => tree.nodes[id].n).join(', '))) : null, el('div', { className: 'wb-row' },
      build.nodes.length ? button(_('Ağaç sayfasında aç'), () => { Tree.pending = { cls: cls.name, asc: mineAsc?.id || '', nodes: [...build.nodes], skills: build.skills.map(s => ({ gem: s.gem, level: 20, supports: s.supports })) }; navigate('/agac'); }, 'wb-btn small') : null,
      build.nodes.length ? button(_('Pasifleri temizle'), () => picks.ask([...build.nodes]), 'wb-btn small') : null),
      el('div', { className: 'wb-chips' }, ...FIND.map(([k, text]) => button(text, () => { if (!nodeFind.delete(k)) nodeFind.add(k); paintTree(host); }, 'wb-chip' + (nodeFind.has(k) ? ' on' : ''), { ariaPressed: String(nodeFind.has(k)) }))));
    const row = (id, extra, cost, more = [], mute = false) => el('div', { className: 'wb-idea', onclick: e => { if (!e.target.closest('button')) { view.pick = id; view.map.mark(id); paintNode(); } } }, nodeIcon(id), el('div', {}, game(tree.nodes[id].n), ...(extra ? [line(extra)] : stats(id).map(nodeLine)), ...more),
      mute ? null : cost ? button(_('Al ({0} puan)', cost), async e => { const t = e.target, why = await takeNode(id); if (why) t.replaceWith(el('small', { textContent: why })); }) : el('small', { textContent: _('Ulaşılamıyor') }));
    if (tests.length) {
      const big = hits.filter(id => ['notable', 'keystone'].includes(tree.nodes[id].t) && !build.nodes.includes(id)).map(id => [id, path(id)?.length || 0]).sort((a, b) => (a[1] || 999) - (b[1] || 999)).slice(0, 12);
      put(view.near, el('h3', { textContent: _('En yakın eşleşenler ({0})', hits.length) }), ...big.map(([id, cost]) => row(id, null, cost)));
    } else {
      const rows = result?.ideas.passives, mine = p => !build.nodes.includes(p.node), any = rows && PASSIVE().some(([k]) => rows[k].some(mine));
      const say = p => [p.why, p.over ? _('Kalan pasif puanın yetmiyor.') : '', p.needs.length && p.line && !p.why.includes(p.needs[0]) ? _('Diğer satırı şunu ister: {0}.', p.needs.join(', ')) : ''].filter(Boolean).map(x => el('p', { className: 'wb-note', textContent: x }));
      put(view.near, el('h3', { textContent: _('Build\'ine göre pasifler') }), note(_('Sıra: işine yarayan satırlar / harcanacak puan. Uzaklık, şu an aldıklarından ölçülür.')), ...(rows ? PASSIVE() : []).filter(([k]) => rows[k].some(mine)).map(([k, title, hint]) =>
        fold([title + ' ', el('small', { textContent: String(rows[k].filter(mine).length) })], k === 'now', note(hint), ...rows[k].filter(mine).map(p => row(p.node, p.line, k === 'unfit' ? 0 : p.cost || path(p.node)?.length, say(p), k === 'unfit')))), any ? null : note(_('Öneri için bir ana skill gerekli.')));
    }
    paintNode();
    if (view.node.parentNode !== host) put(host, view.node);
    picks.paint();
  }
  const nodeLine = text => { const node = line([text, '', '']); if (SITE_LANG === 'tr') translate(text).then(r => { if (r.tr) put(node, el('span', {}, ...rich(r.tr)), el('em', { className: 'expert', lang: 'en', textContent: text })); }, () => {}); return node; };

  /* ---------- mekanik grafiği ---------- */
  let mechFull = false;
  // İlişkinin ne yaptığı: [simge, ad]. Renk ayrıca kesinliği ve türü söyler (EDGE).
  const TIE = () => ({ make: ['+', _('Üretir')], spend: ['−', _('Tüketir')], boost: ['↑', _('Güçlendirir')], scale: ['↗', _('Arttıkça büyütür')], stop: ['⊘', _('Engeller')], convert: ['⇄', _('Dönüştürür')], trigger: ['⚡\uFE0E', _('Tetikler')], need: ['◆', _('Mümkün kılar / gerektirir')], give: ['•', _('Sağlar')], fill: ['◔', _('Doldurur')], open: ['◇', _('Kullanıma açar')], press: ['▸', _('Sen kullanırsın')], lower: ['↓', _('Azaltır')], support: ['S', _('Support bağı')], conditional: ['◐', _('Koşullu')], conflict: ['✕', _('Uyumsuz')], unverified: ['?', _('Doğrulanmamış')] });
  const tieOf = e => (e.tie === 'stop' ? 'stop' : ['conflict', 'unverified'].includes(e.cls) ? e.cls : e.tie || { resource: 'make', trigger: 'trigger' }[e.cls] || 'boost');
  const KIND = () => ({ skill: _('Skill'), triggered: _('Tetiklenen skill'), support: _('Support'), unique: _('Eşya'), ascendancy: 'Ascendancy', passive: _('Pasif'), node: _('Pasif'), event: _('Mekanik'), resource: _('Kaynak') });
  const kindOf = n => (n.kind === 'event' && n.res ? 'resource' : KIND()[n.kind] ? n.kind : 'event');
  const NODE = () => ({ have: _('Seçili / sende var'), suggested: _('Öneri, sende yok'), conditional: _('Koşullu oluşur'), missing: _('Eksik') });
  const NODE_TAG = () => ({ suggested: _('öneri'), conditional: _('koşullu'), missing: _('eksik') });
  function mechTab() {
    const g = result.graph, all = allEdges ?? !g.edges.some(e => !e.deep);
    const edges = g.edges.filter(e => all || !e.deep || openEdges.has(e.from) || openEdges.has(e.to)), used = new Set(edges.flatMap(e => [e.from, e.to])), loose = g.nodes.filter(n => !g.edges.some(e => e.from === n.id || e.to === n.id));
    const nodes = [...used].map(id => g.nodes.find(n => n.id === id)), hidden = g.edges.length - edges.length;
    const side = el('div', { className: 'wb-proof', role: 'status' });
    const lonely = loose.length ? el('p', { className: 'wb-note' }, el('b', { textContent: _('Henüz bir bağa girmeyenler: ') }), loose.map(n => n.name).join(', ')) : null;
    if (!edges.length) { mechFull = false; return [note(_('Seçtiklerin arasında henüz bir bağ yok. Silah ve ana skill ekleyince zincir burada görünür.')), lonely]; }
    const pick = (kind, id, reveal = true) => { picked = { kind, id }; paintProof(); if (reveal) side.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); };
    const draw = drawGraph(nodes, edges, (kind, value) => pick(kind, kind === 'node' ? value.id : value.from + '>' + value.to));
    const paintProof = () => {
      const edge = picked?.kind === 'edge' && g.edges.find(e => e.from + '>' + e.to === picked.id), node = picked?.kind === 'node' && g.nodes.find(n => n.id === picked.id);
      draw.mark(picked?.id);
      put(side, ...(edge ? edgeProof(edge) : node ? nodeProof(node, g) : [note(_('Bir kutuya ya da okun ortasındaki yuvarlağa dokun: neden, hangi koşulda, hangi oyun metnine göre bağlı olduğunu görürsün.'))]));
    };
    paintProof();
    const states = [...new Set(nodes.map(n => n.state))];
    // Tam ekran: aynı kutu modal pencere olur (Esc kapatır); çizim ve seçim korunur.
    const wrap = el('dialog', { className: 'wb-mech', open: true, ariaLabel: _('Mekanik ilişki grafiği') });
    const full = button('', () => { if (mechFull) wrap.close(); else { mechFull = true; enter(); } }, 'wb-chip');
    const label = () => { full.textContent = mechFull ? '✕ ' + _('Tam ekrandan çık') : '⛶ ' + _('Tam ekran'); };
    const enter = () => { wrap.removeAttribute('open'); wrap.showModal(); label(); requestAnimationFrame(draw.fit); };
    wrap.addEventListener('close', () => { if (!wrap.isConnected) return; mechFull = false; wrap.setAttribute('open', ''); label(); requestAnimationFrame(draw.fit); });
    label();
    wrap.append(el('div', { className: 'wb-row' }, full, g.edges.some(e => e.deep) ? button(all ? _('Yalnız ana zincir') : _('Alt bağlantıları göster ({0})', hidden), () => { allEdges = !all; openEdges.clear(); paintTab(); }, 'wb-chip' + (all ? ' on' : '')) : '',
      el('span', { className: 'grow' }), el('div', { className: 'wb-legend states' }, ...Object.entries(NODE()).filter(([k]) => states.includes(k)).map(([k, text]) => el('span', { className: 'st-' + k, textContent: text })))),
      el('div', { className: 'wb-graphrow' }, draw.node, side),
      draw.legend, edges.some(e => e.maybe) ? note(_('Kesik çizgi: öneriyi eklersen oluşur')) : '',
      fold(_('Bağlantı listesi ({0})', edges.length), false, el('div', { className: 'wb-links' }, ...edges.map(e => button(`${e.from} → ${e.to}`, () => pick('edge', e.from + '>' + e.to), 'wb-link e-' + e.cls, { title: EDGE()[e.cls] })))));
    if (mechFull) queueMicrotask(() => { if (wrap.isConnected) enter(); else mechFull = false; });
    return [wrap, lonely, note(_('Ortak etiket bağ sayılmaz. Bağlar oyun metninden kurallarla çıkarılır; hiçbiri oyunda tek tek denenmedi.'))];
  }
  function edgeProof(e) {
    return [el('h3', { textContent: `${e.from} → ${e.to}` }), el('span', { className: 'wb-tag e-' + e.cls, textContent: TIE()[tieOf(e)].join(' ') + (e.cls === 'conditional' ? ' · ' + TIE().conditional[1] : '') }), e.maybe ? el('p', { className: 'wb-note warn', textContent: _('Bu bağ önerilen bir parçaya ait; o parça henüz build\'inde yok.') }) : null, e.why ? el('p', {}, ...rich(e.why)) : null, e.warn ? el('p', {}, ...rich(MechanicText.warn(e.warn))) : null,
      e.when.length ? el('p', { className: 'wb-note', textContent: _('Koşul: {0}', e.when.join(' + ')) }) : null, e.line?.[0] ? el('div', { className: 'wb-source' }, el('small', { textContent: _('Dayandığı oyun metni') }), line(e.line), e.line[1] ? el('p', { className: 'wb-line easyonly' }, el('em', { lang: 'en', textContent: e.line[0] })) : null) : null,
      e.clash ? el('p', { className: 'wb-note bad', textContent: '⚠ ' + e.clash }) : el('p', { className: 'wb-note', textContent: _('Bilinen bir çelişki yok.') }), el('p', { className: 'wb-note' }, el('b', { textContent: _('Doğrulama: ') }), MechanicText.TRUST()[e.conf === 'data' ? 'data' : e.conf] || e.conf)];
  }
  function nodeProof(n, g) {
    const into = g.edges.filter(e => e.to === n.id), out = g.edges.filter(e => e.from === n.id), card = n.card, all2 = allEdges ?? !g.edges.some(e => !e.deep), more = g.edges.some(e => e.deep && (e.from === n.id || e.to === n.id)) && !all2 && !openEdges.has(n.id);
    const go = e => button(e.from === n.id ? '→ ' + e.to : '← ' + e.from, () => { picked = { kind: 'edge', id: e.from + '>' + e.to }; if (e.deep) openEdges.add(n.id); paintTab(); }, 'wb-link e-' + e.cls);
    return [el('div', { className: 'wb-itemhead' }, card ? icon(card.img) : null, el('div', {}, el('h3', { textContent: n.name }), el('small', { textContent: KIND()[kindOf(n)] + ' · ' + NODE()[n.state] }))),
      n.suggested && card ? button(_('Build\'e ekle'), () => addSkill(card.id.slice(4)), 'wb-btn gold') : null, into.length ? el('div', {}, el('small', { textContent: _('Bunu besleyenler') }), ...into.map(go)) : null, out.length ? el('div', {}, el('small', { textContent: _('Bunun beslediği') }), ...out.map(go)) : null,
      more ? button(_('Alt bağlantılarını aç'), () => { openEdges.add(n.id); paintTab(); }, 'wb-btn small') : null,
      card?.gem ? button(_('Gem kartı'), () => openGem(card.gem), 'wb-btn small') : card?.kind === 'unique' ? button(_('Eşyayı incele'), () => { const slot = D.SLOTS.find(s => build.slots[s]?.name === n.name); if (slot) itemDialog(slot); }, 'wb-btn small') : card ? null : button(_('Bu mekanik ne demek?'), () => TermCard.open(n.name.replace(/^\d+ /, '')), 'wb-btn small')];
  }
  const SVG = 'http://www.w3.org/2000/svg';
  const svg = (tag, attrs = {}, ...children) => { const node = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v); node.append(...children); return node; };
  let cam = null, camKey = '';
  // gone: kaybedilen parçaların adları (What If); onlara değen bağlar kırmızı ve kesik çizilir.
  function drawGraph(nodes, edges, onPick, gone = new Set()) {
    const world = svg('g'), ties = TIE(), space = svg('svg', { class: 'wb-graph', role: 'group', 'aria-label': _('Mekanik ilişki grafiği') }), marks = new Map(), { W, H } = D.layout([], []);
    const defs = svg('defs');
    for (const key of Object.keys(EDGE())) defs.append(svg('marker', { id: 'wbm-' + key, viewBox: '0 0 8 8', refX: 7, refY: 4, markerWidth: 6, markerHeight: 6, orient: 'auto' }, svg('path', { d: 'M0 0 8 4 0 8z', class: 'm-' + key })));
    space.append(defs, world);
    const press = (node, label, act) => { node.setAttribute('tabindex', '0'); node.setAttribute('role', 'button'); node.setAttribute('aria-label', label); node.addEventListener('click', () => { if (!moved) act(); }); node.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); act(); } }); };
    let moved = false, down = null, marked = '', plan = null;
    const draw = () => {
      down = plan.down;
      marks.clear();
      world.replaceChildren();
      const dots = [];
      for (const { edge: e, d, mid } of plan.paths) {
        const [sign, does] = ties[tieOf(e)], cut = gone.has(e.from) || gone.has(e.to), label = `${e.from} → ${e.to}: ${does}` + (e.cls === 'conditional' ? ' · ' + ties.conditional[1] : '') + (cut ? ' · ' + _('kaybolur') : ''), node = svg('g', { class: `edge e-${e.cls}${e.maybe ? ' maybe' : ''}${cut ? ' cut' : ''}` }, svg('path', { d, class: 'hit' }), svg('path', { d, class: 'ln', 'marker-end': `url(#wbm-${e.cls})` }));
        // Okun ortasındaki yuvarlak: kutuların üstünde durur, her yakınlıkta aynı büyüklükte.
        const dot = svg('g', { class: `dot e-${cut ? 'conflict' : e.cls}`, transform: `translate(${mid[0]} ${mid[1]})` }, svg('title', {}, label), svg('circle', { r: 16, class: 'hit' }), svg('circle', { r: 9 }), svg('text', { 'text-anchor': 'middle', y: 4.5 }, cut ? '✕' : sign));
        node.addEventListener('click', () => { if (!moved) onPick('edge', e); });
        press(dot, label, () => onPick('edge', e));
        marks.set(e.from + '>' + e.to, [node, dot]);
        world.append(node);
        dots.push(dot);
      }
      for (const n of nodes) {
        const p = plan.at.get(n.id), img = n.card?.img, tag = NODE_TAG()[n.state], kind = kindOf(n), node = svg('g', { class: `node k-${kind} st-${n.state}${gone.has(n.id) ? ' cut' : ''}`, transform: `translate(${p.x} ${p.y})` }, svg('rect', { width: W, height: H, rx: kind === 'resource' ? 27 : kind === 'event' ? 14 : 3 }), kind === 'event' || kind === 'resource' ? '' : svg('path', { d: `M0 0H4V${H}H0z`, class: 'bar' }));
        if (img) node.append(svg('image', { href: img, x: 6, y: 9, width: 34, height: 34, preserveAspectRatio: 'xMidYMid meet' }));
        const x = img ? 44 : 10;
        node.append(svg('foreignObject', { x, y: 2, width: W - x - 6, height: H - 4 }, el('div', { className: 'wb-gtext' + (n.name.length > 19 ? ' long' : ''), title: n.name }, el('i', { textContent: [KIND()[kind], gone.has(n.id) ? _('kaybolur') : tag].filter(Boolean).join(' · ') }), el('span', { textContent: n.name }))));
        press(node, `${n.name} (${KIND()[kind]}): ${NODE()[n.state] || NODE().have}`, () => onPick('node', n));
        marks.set(n.id, [node]);
        world.append(node);
      }
      world.append(...dots);
      mark(marked);
    };
    // Seçim: bağlı olanlar parlak kalır, ilgisizler soluklaşır. Tür süzgeci de aynı yolu kullanır.
    let onlyTie = '';
    const mark = id => {
      marked = marks.has(id) ? id : '';
      const near = new Set();
      for (const e of edges) { const key = e.from + '>' + e.to; if (marked ? [e.from, e.to, key].includes(marked) : onlyTie && [tieOf(e), e.cls].includes(onlyTie)) { near.add(key); near.add(e.from); near.add(e.to); } }
      if (marked) near.add(marked);
      for (const [k, rows] of marks) rows.forEach(n => { n.classList.toggle('on', k === marked); n.classList.toggle('dim', near.size > 0 && !near.has(k)); });
    };
    const key = nodes.map(n => n.id).join('|'), size = () => [space.clientWidth || 700, space.clientHeight || 480];
    const apply = () => { world.setAttribute('transform', `translate(${cam.x} ${cam.y}) scale(${cam.z})`); world.style.setProperty('--k', Math.min(2.2, 1 / cam.z)); };
    // Bütün düğümler ve oklar görünür; yatay ve dikey dizilimden büyük görüneni seçilir.
    const fit = () => { plan = D.fit(nodes, edges, ...size()); if (down !== plan.down) draw(); cam = { z: plan.z, x: plan.x, y: plan.y, down: plan.down }; camKey = key; apply(); };
    const zoom = (f, x = space.clientWidth / 2, y = space.clientHeight / 2) => { const z = Math.min(2.4, Math.max(Math.min(.3, plan.z), cam.z * f)); cam = { ...cam, z, x: x - (x - cam.x) * z / cam.z, y: y - (y - cam.y) * z / cam.z }; apply(); };
    let seen = '';
    new ResizeObserver(() => { const now = size().join(); if (!space.clientWidth || seen === now) return; const first = !seen; seen = now; if (first && camKey === key && cam) { plan = D.fit(nodes, edges, ...size()); if (plan.down === cam.down) { draw(); apply(); return; } } fit(); }).observe(space);
    const points = new Map();
    space.onpointerdown = e => { points.set(e.pointerId, [e.clientX, e.clientY]); moved = false; };
    space.onpointermove = e => {
      const last = points.get(e.pointerId);
      if (!last) return;
      const [dx, dy] = [e.clientX - last[0], e.clientY - last[1]];
      if (!moved && Math.abs(dx) + Math.abs(dy) < 5) return;
      if (!moved) { moved = true; space.setPointerCapture(e.pointerId); }
      if (points.size === 2) {
        const other = [...points].find(([id]) => id !== e.pointerId)[1], box = space.getBoundingClientRect(), far = p => Math.hypot(p[0] - other[0], p[1] - other[1]);
        zoom(far([e.clientX, e.clientY]) / Math.max(1, far(last)), other[0] - box.left, other[1] - box.top);
      } else { cam.x += dx; cam.y += dy; apply(); }
      points.set(e.pointerId, [e.clientX, e.clientY]);
    };
    space.onpointerup = space.onpointercancel = e => { points.delete(e.pointerId); };
    space.addEventListener('wheel', e => { e.preventDefault(); const b = space.getBoundingClientRect(); zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - b.left, e.clientY - b.top); }, { passive: false });
    const node = el('div', { className: 'wb-graphbox' }, space, el('div', { className: 'wb-zoom' }, button('+', () => zoom(1.25), 'wb-btn small', { ariaLabel: _('Yakınlaştır') }), button('−', () => zoom(.8), 'wb-btn small', { ariaLabel: _('Uzaklaştır') }), button(_('Tümünü sığdır'), fit, 'wb-btn small')));
    const legend = el('div', { className: 'wb-legend ties', role: 'group', ariaLabel: _('İlişki türüne göre süz') }, ...Object.entries(ties).filter(([k]) => edges.some(e => tieOf(e) === k || k === 'conditional' && e.cls === k)).map(([k, [sign, text]]) => {
      const sample = edges.find(e => (k === 'conditional' ? e.cls === k : tieOf(e) === k && e.cls !== 'conditional')) || edges.find(e => tieOf(e) === k);
      const b = button('', () => { onlyTie = onlyTie === k ? '' : k; legend.querySelectorAll('button').forEach(x => { x.ariaPressed = String(x === b && Boolean(onlyTie)); }); mark(''); }, 'e-' + sample.cls, { ariaPressed: 'false' });
      b.append(el('i', { textContent: sign }), text);
      return b;
    }));
    return { node, fit, mark, legend };
  }

  /* ---------- genel bakış ---------- */
  function nextSteps() {
    const s = build.slots, own = result.skills.filter(r => !r.host && build.skills.some(x => x.gem === r.gemId)), main = result.skills.find(r => r.id === result.main), mainOwn = own.find(r => r.id === result.main), suggest = result.loop?.suggested && result.loop.main;
    return [[Boolean(build.char.cls), _('Sınıfını seç'), _('Pasif ağaçta nereden başlayacağını ve hangi Ascendancy\'leri alabileceğini belirler.'), _('Sol panelde seç'), () => { panel = 'left'; paintTabs(); shell.left.querySelector('select')?.focus(); }],
      [Boolean(s.main), _('Silahını seç'), _('Hangi skill\'leri kullanabileceğin ve hasarının nereden geleceği önce silaha bağlıdır.'), _('Silah seç'), () => itemDialog('main')],
      [Boolean(own.some(r => r.types.length)) && !suggest, suggest ? _('Büyük vuruşunu dolduracak bir saldırı ekle') : _('Ana skill\'ini seç'), suggest ? _('Eşyanın verdiği skill bir kaynak (ör. Glory) dolmadan kullanılamaz; onu dolduracak, sürekli kullandığın bir saldırı gerekir.') : _('Düşmana sürekli vurduğun skill. Geri kalan her şey bunu güçlendirmek içindir.'), _('Skill seç'), () => skillDialog()],
      [Boolean(mainOwn && mainOwn.supports.length > 1), _('Ana skill\'ine support tak'), _('Support\'lar skill\'i güçlendirir ya da davranışını değiştirir. İlk iki tanesi en büyük farkı yaratır.'), _('Support\'ları aç'), () => { if (main) chosenSkill = main.gemId; show('skills'); }],
      [own.some(r => r.role === 'mobility'), _('Bir hareket skill\'i ekle'), _('Tehlikeden kaçmak ve haritada hızlı ilerlemek için.'), _('Hareket skill\'i ara'), () => skillDialog('travel')],
      [Boolean(s.body || s.helmet || s.gloves && s.boots), _('Zırhlarını seç'), _('Savunman ve dirençlerin çoğunlukla buradan gelir. Boş yuva, eksik savunma demektir.'), _('Zırh seç'), () => itemDialog('body')],
      [build.nodes.length > 0, _('Pasif ağaçta ilk yolunu çiz'), _('Mekaniğine değen düğümler işaretli gelir; yalnız gerçekten ulaşabildiklerini "Al" ile alırsın.'), _('Ağacı aç'), () => show('tree')],
      [result.checks.length > 0 && !result.checks.some(c => c.state === 'unknown' && ['attribute', 'spirit'].includes(c.key)), _('Karakterinin sayılarını yaz'), _('Strength, Dexterity, Intelligence ve Spirit\'i yazarsan gereksinimlerini karşılayıp karşılamadığını söyleyebiliriz.'), _('Sol panele git'), () => { panel = 'left'; paintTabs(); shell.left.querySelector('.f-str input')?.focus(); }]];
  }
  function guide() {
    const steps = nextSteps(), done = steps.filter(s => s[0]).length, next = steps.find(s => !s[0]);
    return el('section', { className: 'wb-guide' }, el('div', { className: 'wb-dots', ariaHidden: 'true' }, ...steps.map(s => el('i', { className: s[0] ? 'ok' : s === next ? 'now' : '' }))), next ? el('div', {}, el('small', { textContent: _('Sıradaki adım · {0} / {1}', done + 1, steps.length) }), el('h3', { textContent: next[1] }), el('p', { textContent: next[2] })) : el('div', {}, el('h3', { textContent: _('Temel adımlar tamam') }), el('p', { textContent: _('Sağdaki eksiklere ve fırsatlara bakarak devam et. Uzman görünümde özgün metinleri ve ilişkilerin dayanağını görürsün.') })),
      next ? button(next[3], next[4], 'wb-btn gold') : null);
  }
  // Boş build: nereden başlanacağını kullanıcı seçer; sınıf ya da silah kendiliğinden atanmaz.
  function startView() {
    const card = (img, title, text, act, big) => el('button', { type: 'button', className: 'wb-startcard' + (big ? ' big' : ''), onclick: act }, img ? el('img', { src: img, alt: '' }) : null, el('b', { textContent: title }), el('span', { textContent: text }));
    const gem = index.find(g => g.name === 'Perfect Strike')?.icon || index.find(g => !g.support && g.icon)?.icon, style = overview.styles.find(s => s.img)?.img;
    return [el('div', { className: 'wb-start' }, el('h3', { textContent: _('Nereden başlamak istersin?') }),
      el('div', { className: 'wb-startbig' }, card(uniqueOf('Twisted Empyrean')?.img || catalog.sample.weapon, _('Silahımdan başla'), _('Elindeki ya da istediğin silahı seç; onunla ne yapılabileceğini görürsün.'), () => itemDialog('main'), true),
        card(gem, _('Skill\'imden başla'), _('Oynamak istediğin skill\'i seç; ona uyan silah ve support\'ları görürsün.'), () => skillDialog(), true),
        card(style, _('Oynanış tarzımdan başla'), _('Dondurmak, patlatmak, ordu yönetmek… Tarzını seç, parçaları birlikte bulalım.'), () => navigate('/mekanik?s=oynayis'), true)),
      el('div', { className: 'wb-startsmall' }, card(uniqueOf('Sacred Flame')?.img || catalog.sample.offhand, _('Unique eşyadan başla'), _('İlgini çeken herhangi bir unique\'i ara.'), uniqueDialog),
        card('/art/hero.webp', _('Ascendancy\'den başla'), _('Oynayacağın uzmanlığı seç; ağaçtaki yerin belli olur.'), ascDialog)),
      note(_('Hiçbir seçim zorunlu değil: yarım build de değerlendirilir. Sınıfını sen seçene kadar boş bırakırız.')))];
  }
  function uniqueDialog() {
    const search = el('input', { type: 'search', placeholder: _('Ad ya da özellik ara (TR / EN)'), ariaLabel: _('Eşya ara'), autocomplete: 'off' }), rows = el('div', { className: 'wb-items' });
    const pool = catalog.uniques.filter(u => freeSlot(u.slot, typeOf(u)));
    let shown = 60;
    const paint = () => {
      const words = foldTr(search.value).split(/\s+/).filter(Boolean), found = pool.filter(i => words.every(w => (i.hay ||= foldTr([i.name, i.base, i.type, ...i.lines, ...(i.tr || [])].join(' '))).includes(w)));
      put(rows, ...found.slice(0, shown).map(i => el('button', { type: 'button', className: 'wb-item r-unique', onclick: () => { win.close(); itemDialog(freeSlot(i.slot, typeOf(i)), { name: i.name }); } }, icon(i.img, 'wb-art'), el('span', {}, el('b', { lang: 'en', textContent: i.name }), el('small', { textContent: [i.base, i.level ? _('Sv {0}', i.level) : ''].filter(Boolean).join(' · ') })))),
        found.length > shown ? button(_('{0} eşya daha', found.length - shown), () => { shown += 60; paint(); }) : null, found.length ? null : note(_('Bu aramaya uyan eşya yok.')));
    };
    search.oninput = () => { shown = 60; paint(); };
    const win = dialog(_('Unique eşya seç'), 'skills', el('div', { className: 'wb-pickskill' }, search, rows));
    paint();
    search.focus();
  }
  function ascDialog() {
    const classes = [...new Set(overview.ascendancies.map(a => a.cls))].sort();
    const win = dialog(_('Ascendancy seç'), 'ascs', el('div', { className: 'wb-ascs' }, ...classes.map(cls => el('article', {}, el('img', { src: `/art/${cls.toLowerCase()}.webp`, alt: '', loading: 'lazy' }), el('b', { textContent: cls }),
      ...overview.ascendancies.filter(a => a.cls === cls).map(a => button(a.name, () => { win.close(); change(b => { if (b.char.cls !== a.cls) { b.char.cls = a.cls; b.nodes = []; } setAsc(b, a.id); }); }))))));
  }
  // Keşfet'ten gelen hedefler: seçtiğin parça değil, aradığın mekanikler. Değerlendirmeye girmez; istersen kaldırırsın.
  function goalBox() {
    const g = build.goal;
    if (!g) return null;
    const rows = [[_('Tarz'), g.styles], [_('Mekanik'), g.events], [_('Silah türü'), g.weapon && [g.weapon]], [_('Ağaçta almak istediklerin'), g.nodes], [_('Eksik kalanlar'), g.gaps]].filter(([, x]) => x?.length);
    return box(_('Keşiften gelen hedefler'), ...rows.map(([name, x]) => el('p', { className: 'wb-note' }, el('b', { textContent: name + ': ' }), x.join(' · '))), el('div', { className: 'wb-row' }, button(_('Keşfe dön'), () => navigate('/mekanik')), button(_('Hedefleri kaldır'), () => change(b => { delete b.goal; }))));
  }
  function overTab() {
    const o = result.overview, main = result.skills.find(r => r.id === result.main), others = result.skills.filter(r => r !== main), d = o.damage;
    const suggest = result.loop?.suggested && result.graph.nodes.find(n => n.suggested), out = [];
    const goal = goalBox();
    if (result.verdict === 'empty') return goal ? [goal, startView()].flat() : startView();
    if (mode === 'easy') out.push(guide());
    if (goal) out.push(goal);
    const chips = rows => el('div', { className: 'wb-minis' }, ...rows.map(r => el('button', { type: 'button', className: 'wb-mini', onclick: () => { chosenSkill = r.gemId; show('skills'); } }, icon(r.img), el('span', {}, el('b', { lang: 'en', textContent: r.name }), el('small', { textContent: r.job || ROLE()[r.role] })))));
    out.push(el('div', { className: 'wb-overgrid' },
      box(_('Ana skill'), main ? chips([main]) : note(_('Henüz seçilmedi.')), main ? types(main.types) : null, suggest ? el('div', { className: 'wb-idea' }, icon(suggest.card.img), el('div', {}, game(suggest.name), el('p', { textContent: _('Öneri: {0} için kaynağı bu doldurabilir. Sende henüz yok.', main?.name || '') })), button(_('Ekle'), () => addSkill(suggest.card.id.slice(4)))) : null),
      box(_('Hasarı ne yapıyor?'), d ? types(d.types) : note(main?.job ? _('Vuran sen değilsin: {0} kendi hasarını verir, türünü verimizden kesin okuyamıyoruz.', main.name) : _('Hasar veren bir skill seçince görünür.')), d?.weapon ? el('p', { className: 'wb-note', textContent: d.known ? _('Skill silahınla vuruyor; oranlar silahının ortalama değerlerinden.') : _('Skill silahınla vuruyor. Silahın gerçek sayılarını bilmediğimiz için pay yazmıyoruz.') }) : null,
        ...(d?.effects || []).filter(e => mode === 'expert' || e.ok).slice(0, 4).map(e => el('p', { className: 'wb-note' }, el('b', { textContent: e.name + ': ' }), ...rich(e.text))),
        d ? el('div', { className: 'expert' }, el('table', { className: 'wb-stages' }, el('thead', {}, el('tr', {}, ...['', _('Taban'), _('Skill dönüşümü'), _('Son')].map(t => el('th', { textContent: t })))), el('tbody', {}, ...d.parts.map(p => el('tr', {}, el('th', { textContent: p.label }), ...['base', 'first', 'final'].map(k => el('td', {}, stage(p[k], d.known))))))), ...d.lines.map(line)) : null),
      box(_('Ne büyütür?'), ...o.scale.map(s => el('div', { className: s.text ? 'wb-core' : '' }, s.text ? el('b', { textContent: s.text }) : null, line(s.line))), o.scale.length ? null : note(_('Eşyalarında ve pasiflerinde hasarını büyüten bir satır yok.'))),
      box(_('Seni ne koruyor?'), ...(o.void || []).map(v => el('div', { className: 'wb-void' }, el('b', { textContent: '! ' + _('{0} yüzünden işe yaramayan satırlar', v.by) }), line(v.rule), el('p', { className: 'wb-note', textContent: /Life/.test(v.rule[0]) ? _('Life\'ın sabit. Aşağıdaki maksimum Life satırları savunmana hiçbir şey katmaz:') : _('Bu kural varken aşağıdaki satırlar savunmana hiçbir şey katmaz:') }), ...v.lines.map(line))), ...o.defence.map(x => line(x.line)), o.defence.length ? null : note(_('Savunma satırı bulamadık.'))),
      box(_('Kaynak yönetimi'), ...o.mana.map(a => el('div', { className: 'wb-qa' }, el('p', {}, el('b', { textContent: a.q + ' ' }), state(a.state)), el('p', {}, ...rich(a.a)))), o.mana.length ? null : note(_('Ana skill seçince Mana bedeli burada görünür.'))),
      box(_('Diğer skill\'ler'), others.length ? chips(others) : note(_('Yardımcı skill seçmedin.')))));
    if (result.notes.length || result.warnings.length) out.push(box(_('Parçalar birlikte ne yapıyor?'), el('ul', { className: 'wb-notes' }, ...[...result.notes, ...result.warnings].filter(n => n.level !== 'block' && (mode === 'expert' || n.level !== 'info')).map(notice))));
    return out;
  }
  // Bir aşamadaki türler; pay yalnız silahın gerçek sayıları biliniyorsa yazılır.
  const stage = (shares, known) => el('span', { className: 'wb-types' }, ...Object.entries(shares || {}).map(([k, v]) => el('i', { className: 'd-' + k, textContent: known ? `${k} %${Math.round(v)}` : k })));
  const gapRow = row => el('div', { className: 'wb-gap g-' + row.state }, el('p', {}, el('b', { textContent: row.name + ' ' }), state(row.state)),
    ...(row.sources?.some(x => x.kind !== 'cost') ? [...row.fights.map(f => el('p', { className: 'wb-fight' }, el('b', { textContent: f.name }), state(f.state), el('span', { textContent: f.text }))), row.more ? el('p', { textContent: row.more }) : null,
      fold(_('Kaynaklar nasıl işliyor? ({0})', row.sources.length), false, ...row.sources.map(x => el('div', {}, el('b', { textContent: x.name + ': ' }), el('span', { textContent: x.say }), line(x.line))), note(_('Bir kaynağının olması, tüketimin tamamen karşılandığı anlamına gelmez; miktarı hesaplamıyoruz.')))] : [el('p', {}, ...rich(row.text))]), solveRow(row));
  // Eksiğin yanındaki çözüm düğmeleri.
  function solveRow(row) {
    const field = { attribute: 'str', spirit: 'spirit' }[row.key], KIND = SOLVE_KIND(), out = [];
    if (row.state === 'unknown' && field) out.push(button(_('Sayımı yaz'), () => { panel = 'left'; paintTabs(); shell.left.querySelector(`.f-${field} input`)?.focus(); }, 'wb-btn small gold'));
    if (row.solve?.length) out.push(...row.solve.map(kind => button(KIND[kind], () => solveDialog(row, kind), 'wb-btn small')));
    return out.length ? el('div', { className: 'wb-row wb-solve' }, ...out) : null;
  }
  const SOLVE_KIND = () => ({ items: _('Eşya bul'), passives: _('Pasif bul'), supports: _('Support bul'), skills: _('Skill bul') });
  async function solveDialog(row, kind) {
    const body = el('div', { className: 'wb-solved' }, note(_('Aranıyor…'))), KIND = SOLVE_KIND();
    dialog(_('Çözüm: {0}', row.name), 'small', body);
    let found = null;
    try { found = await post({ ...D.payload(build, SITE_LANG), op: 'solve', key: row.key }); } catch { /* aşağıda söylenir */ }
    if (!found) return put(body, note(_('Çözümler alınamadı, tekrar dene.')));
    const act = { items: x => itemAct(x.card), passives: x => nodeAct(x.node), supports: x => supportAct(x.card.gem), skills: x => skillAct(x.card.id.slice(4)) };
    const paint = now => {
      const group = found.groups.find(g => g.kind === now) || found.groups[0];
      put(body, el('div', { className: 'wb-chips' }, ...found.groups.map(g => button(`${KIND[g.kind]} (${g.rows.length})`, () => paint(g.kind), 'wb-chip' + (g === group ? ' on' : '')))),
        note(['mana', 'life'].includes(row.key) ? _('Sıra: tek boss\'ta da işleyenler önce. Miktarın yetip yetmediğini oyunda dene.') : _('Satırı bu eksiğe değen gerçek parçalar; güç sırası değildir.')),
        ...group.rows.map(x => ideaRow(x.card ? icon(x.card.img) : nodeIcon(x.node), x.card?.name || x.name, [x.tag ? `${x.tag}: ${x.say}` : x.why, x.needs.length && '⚠ ' + _('Şunu ister: {0}.', x.needs.join(', ')), x.over && _('Kalan pasif puanın yetmiyor.')], x.line, act[group.kind](x),
          x.node ? (x.cost ? _('{0} puan uzakta', x.cost) : _('sınıf seçince uzaklığı yazar')) : x.card.level ? _('Sv {0}', x.card.level) : '')), group.rows.length ? null : note(_('Bu türde, build\'ine uyan bir çözüm bulamadık.')));
    };
    paint(kind);
  }

  /* ---------- ekipman ---------- */
  function gearTab() {
    const worn = D.SLOTS.filter(s => build.slots[s]);
    const sets = result.sets.map(p => el('div', { className: 'wb-set s-' + p.state }, el('b', { textContent: _('{0}. silah seti', p.set) }), el('span', { textContent: [p.main, p.off].filter(Boolean).join(' + ') }), el('span', { className: 'wb-state s-' + ({ yes: 'ok', no: 'missing' }[p.wear] || 'conditional'), textContent: { yes: _('Kuşanılabilir'), no: _('Kuşanılamaz') }[p.wear] || _('Kuşanılabilirliği doğrulanamadı') }),
      ...p.needs.map(n => el('small', { className: n.ok === false ? 'bad' : '', textContent: _('{0}: {1} {2} gerekir', n.item, n.need, n.attr) + (n.have !== null && n.have !== undefined ? ' ' + _('(sende {0})', n.have) : ' ' + _('(seninkini yazmadın: doğrulanamadı)')) }))));
    const card = slot => {
      const item = build.slots[slot], row = known(item), about = el('div', {}, note(_('Yükleniyor…')));
      itemAbout(item).then(info => put(about, ...aboutItem(info)), () => put(about, note(_('Açıklama alınamadı.'))));
      return el('article', { className: 'wb-gearcard' }, el('div', { className: 'wb-itemhead' }, icon(imageOf(item), 'wb-art'), el('div', {}, el('small', { textContent: SLOT()[slot] }), el('b', { lang: 'en', textContent: item.name || item.base }), el('small', { textContent: [row?.base || item.base || row?.type, needText(item.req || row && { ...row.req, level: row.level })].filter(Boolean).join(' · ') })), button(_('Değiştir'), () => itemDialog(slot), 'wb-btn small')), ...(result.gates || []).filter(g => slot.startsWith(g.slot) && g.item === (item.name || item.base)).slice(0, 1).map(g => gateBox(g)),
        fold(_('Bütün özellikleri'), false, ...(item.lines ? item.lines.map(l => line([l, '', ''])) : (row?.lines || []).map((_unused, i) => lineOf(row, i)))), about);
    };
    return [worn.length ? LevelGear.box({ post, payload: () => D.payload(build, SITE_LANG), image: imageOf }) : '', BenchGear.panel(gearCtx()), ...sets, worn.length ? el('div', { className: 'wb-gears' }, ...worn.map(card)) : note(_('Henüz eşya yok. Sol paneldeki bir yuvaya dokun.')), note(_('Skill gem\'lerin seviyeye bağlı nitelik gereksinimi verimizde yok; onu oyunda kontrol et.'))];
  }

  /* ---------- oynanış ---------- */
  function loopTab() {
    if (!result.rotations.length) return [note(_('Oynanış döngüsü için bir ana skill gerekli.'))];
    return [el('div', { className: 'wb-loops' }, ...result.rotations.map(r => box(r.name, r.steps.length ? el('ol', { className: 'wb-steps' }, ...r.steps.map((s, i) => el('li', { className: (s.state ? 'state' : '') + D.arrow(r.steps[i + 1]) }, s.state ? null : icon(s.img), el('div', {}, el('b', { lang: s.state ? SITE_LANG : 'en', textContent: s.name }), s.suggested ? el('span', { className: 'wb-state s-unknown', textContent: _('öneri') }) : null, s.state && s.sure === false ? state('conditional') : null, el('p', {}, ...rich(s.why)))))) : null,
      ...r.missing.map(m => el('p', { className: 'wb-note bad', textContent: '⚠ ' + m })), r.note ? note(r.note) : null))), result.loop?.missing.length || result.loop?.suggested ? el('div', { className: 'wb-row' }, button(_('Kaynağı dolduracak skill ara'), () => skillDialog(), 'wb-btn gold')) : null];
  }

  function paintTab() {
    if (!shell) return;
    if (!result) return put(shell.body, note(failed ? _('Değerlendirme alınamadı. Bağlantını kontrol edip sayfayı yenile.') : _('Build okunuyor…')));
    if (tab === 'tree' && treeMode === 'map' && view?.node.isConnected && build.char.cls) return paintTree(view.node.parentNode);      // harita yerinde güncellenir: yakınlık ve konum korunur
    const made = { over: overTab, mech: mechTab, dmg: () => [BenchDamage.panel(damageCtx())], skills: skillsTab, tree: treeTab, gear: gearTab, loop: loopTab }[tab]();
    const top = shell.body.scrollTop;
    put(shell.body, failed ? el('p', { className: 'wb-note bad', textContent: _('Son değişiklik değerlendirilemedi; önceki sonuç gösteriliyor.') }) : null, ...made);
    shell.body.scrollTop = top;
    const name = shell.head.querySelector('.wb-name');
    if (name) name.placeholder = result.title || _('Adsız build');
  }

  /* ---------- sağ: canlı analiz ---------- */
  // Son değişikliğin sonucu: bütün analizden önce, yalnız neyin değiştiği.
  let last = null, request = null;          // request: result'ın istendiği gövde; kaldırılan Keystone'un etkisi oradan okunur
  const STATUS = () => ({ yes: _('kullanılabilir'), no: _('kullanılamaz'), verify: _('kesin değil'), shut: _('kapalı: şu an kullanılamaz') });
  function lastChange() {
    if (!last) return null;
    const d = last.diff, count = d.better.length + d.gained.length + d.worse.length + d.lost.length + d.risks.length + d.warned.length + d.needs.length + d.solved.length + last.skills.length, stones = last.stones || [], effects = stones.length ? el('div', { className: 'ks-change' }) : null;
    const whole = rows => (effects && rows.length ? [fold(_('Bütün farklar'), false, ...rows)] : rows);           // Keystone özeti varsa aynı kayıp iki kez açıkta yazılmaz
    if (effects) BenchStones.change(stoneCtx(), stones, effects);
    const say = s => el('li', {}, el('strong', { textContent: s.name, lang: 'en' }), ' ', { new: () => _('kullanılabilir oldu'), gone: () => _('artık yok'), status: () => `${STATUS()[s.from] || s.from} → ${STATUS()[s.to] || s.to}`, types: () => _('hasar türü: {0} → {1}', s.from.join(', ') || '–', s.to.join(', ') || '–'), main: () => _('ana skill oldu'), cost: () => _('bedeli: {0} → {1}', s.from, s.to) }[s.kind]());
    return el('section', { className: 'wb-last', role: 'status' }, el('header', {}, el('h3', { textContent: _('Son değişikliğin sonucu') }), button('✕', () => { last = null; paintRight(); }, 'wb-x', { ariaLabel: _('Kapat') })),
      effects, ...whole(count ? [last.skills.length ? el('div', { className: 'wb-diff skill' }, el('b', { textContent: _('Etkilenen skill\'ler') }), el('ul', {}, ...last.skills.slice(0, 8).map(say))) : null, ...diffView({ ...d, same: [] })].filter(Boolean) : stones.length ? [] : [note(_('Bu değişiklik okuyabildiğimiz hiçbir mekaniği açmadı ya da kapatmadı. Etkisi yalnız sayısal olabilir.'))]));
  }
  function paintRight() {
    if (!shell || !result) return;
    const easy = mode === 'easy', of = key => result.checks.filter(c => c.state === key), all = [...result.notes, ...result.warnings], stops = all.filter(n => n.level === 'block');
    const said = new Set(stops.map(n => n.text)), gaps = of('missing').filter(c => !said.has(c.text)), unknown = of('unknown'), maybe = of('conditional'), empty = result.verdict === 'empty';
    const top = shell.right.scrollTop, open = new Set([...shell.right.querySelectorAll('details[data-k][open]')].map(d => d.dataset.k));
    const strong = result.strong.map(s => el('li', { className: 'e-' + ({ direct: 'direct', converter: 'direct', supporting: 'resource', indirect: 'direct', conditional: 'conditional' }[s.cls]) }, el('p', {}, ...rich(s.text)), s.when?.length ? el('small', { textContent: _('Koşul: {0}', s.when.join(' + ')) }) : null, easy ? null : line(s.line)));
    const part = (key, title, ...inside) => { const node = fold(title, open.has(key), ...inside); node.dataset.k = key; return node; };
    const stoneBox = el('div', {});
    // Önce acil olan: engeller, sonra eksikler ve çözümleri. Gerisi kapalı durur.
    put(shell.right, lastChange(), el('div', { className: 'wb-status' }, VERDICT_OF(result.verdict), el('p', { textContent: VERDICT_SAY()[result.verdict] })), ...(result.gates || []).map(g => gateBox(g, true)), directionBox(), fightBox(),
      empty ? null : el('section', { className: 'wb-urgent' }, el('h3', { textContent: stops.length + gaps.length ? _('Önce bunları çöz ({0})', stops.length + gaps.length) : _('Acil bir sorun yok') }), stops.length ? el('ul', { className: 'wb-notes' }, ...stops.map(notice)) : null, ...gaps.map(gapRow)),
      unknown.length ? part('unknown', _('Bilmediklerimiz ({0})', unknown.length), ...unknown.map(gapRow)) : null,
      maybe.length ? part('maybe', _('Şarta bağlı olanlar ({0})', maybe.length), ...maybe.map(gapRow)) : null,
      empty ? null : part('strong', _('Güçlü yönler ({0})', strong.length), strong.length ? el('ul', { className: 'wb-strong' }, ...strong.slice(0, easy ? 4 : 12)) : note(_('Seçtiklerin arasında metinle kanıtlanan bir bağ henüz yok.'))),
      stoneBox, ...ideasView(easy));
    if (!empty || build.stones) BenchStones.side(stoneCtx(), stoneBox);
    shell.right.scrollTop = last && last !== paintRight.seen ? 0 : top;
    paintRight.seen = last;
  }
  // Canlı analizden Hasar sekmesinin senaryolarına doğrudan geçiş.
  function fightBox() {
    if (result.verdict === 'empty') return null;
    return el('div', { className: 'wb-scene' }, el('span', { textContent: _('Hasarını hangi dövüş için inceleyelim?') }), el('div', { className: 'wb-chips' }, ...BenchBoss.SCENES().map(([key, text]) => button(text, () => { BenchDamage.look(key); show('dmg'); }, 'wb-chip'))));
  }
  function directionBox() {
    const options = overview.styles, select = el('select', { ariaLabel: _('Önerilerin yönü') }, el('option', { value: '', textContent: _('Kendiliğinden: {0}', options.find(s => s.key === result.style)?.name || '–') }), ...options.map(s => el('option', { value: s.key, textContent: s.name, selected: build.style === s.key })));
    select.onchange = () => change(b => { b.style = select.value; }, { left: false });
    return result.verdict === 'empty' ? null : el('label', { className: 'wb-dir' }, el('span', { textContent: _('Öneriler hangi tarza göre gelsin?') }), select);
  }
  // Deneme: değişikliği uygulamadan önce farkı gösterir. apply(true) yalnız değişikliği döndürür.
  const ideaRow = (img, name, why, proof, apply, extra) => {
    const said = el('small', { role: 'status' });
    return el('div', { className: 'wb-idea' }, img, el('div', {}, game(name), extra ? el('small', { textContent: ' ' + extra }) : null, ...why.filter(Boolean).slice(0, 3).map(w => el('p', {}, ...rich(w))), proof ? line(proof) : null, said),
      el('div', { className: 'wb-ideabtn' }, button(_('Ekle'), async () => { const text = await apply(false); if (text) said.textContent = text; }), button(_('Dene'), async () => trial(name, apply), 'wb-btn small', { title: _('Eklemeden önce neyin değişeceğini gör') })));
  };
  const skillAct = id => dry => (dry ? b => { b.skills.push({ gem: id, supports: [] }); } : addSkill(id));
  const supportAct = id => dry => { const main = result.main?.slice(4), own = build.skills.some(s => s.gem === main); if (!own) return dry ? null : _('Bu skill\'i eşya veriyor; support yuvası oyunda ayrıca bakılmalı.'); if (dry) return b => { b.skills.find(s => s.gem === main).supports.push(id); }; const why = blocked(main, id); if (!why) socket(main, id); return why; };
  const itemAct = card => dry => { const slot = freeSlot(card.slot, typeOf(uniqueOf(card.name))); if (!slot) return dry ? null : _('Bu eşyanın yuvası atölyede yok.'); if (dry) return b => { b.slots[slot] = { name: card.name }; }; if (build.slots[slot]) { itemDialog(slot, { name: card.name }); return ''; } change(b => { b.slots[slot] = { name: card.name }; }); return ''; };
  const nodeAct = id => async dry => { if (!dry) return takeNode(id); await loadTree(); const way = path(id); return way && (b => { b.nodes.push(...way); }); };
  function ideasView(easy) {
    const i = result.ideas, few = easy ? 3 : 8, out = [], ask = needs => (needs?.length ? '⚠ ' + _('Şunu ister: {0}.', needs.join(', ')) : '');
    const group = (title, rows, open) => { if (rows.length) out.push(fold(`${title} (${rows.length})`, open, ...rows.slice(0, few))); };
    group(_('Skill'), i.skills.map(s => ideaRow(icon(s.card.img), s.card.name, [...s.why, ...(s.but || []).map(b => '⚠ ' + b)], null, skillAct(s.card.id.slice(4)))), false);
    group(_('Support'), i.supports.map(s => ideaRow(icon(s.card.img), s.card.name, [s.why[1] || s.why[0], s.risks?.[0] && '⚠ ' + s.risks[0]], easy ? null : s.line, supportAct(s.card.gem))), false);
    group(_('Silah'), i.weapons.map(s => ideaRow(icon(s.card.img), s.card.name, [], s.line, itemAct(s.card), s.card.type)), !build.slots.main);
    group(_('Unique eşya'), i.items.map(s => ideaRow(icon(s.card.img), s.card.name, [ask(s.needs)], s.line, itemAct(s.card), SLOT()[freeSlot(s.card.slot)] || '')), false);
    const passive = p => ideaRow(nodeIcon(p.node), p.name, [p.why, p.over && _('Kalan pasif puanın yetmiyor.')], p.line, nodeAct(p.node), p.cost ? _('{0} puan uzakta', p.cost) : _('sınıf seçince uzaklığı yazar'));
    for (const [key, title] of PASSIVE().slice(0, easy ? 2 : 3)) group(_('Pasif') + ': ' + title, i.passives[key].filter(p => !build.nodes.includes(p.node)).map(passive), false);
    group('Ascendancy', i.ascendancies.flatMap(a => a.nodes.slice(0, build.char.asc ? 6 : 2).map(n => ideaRow(nodeIcon(n.node), n.name, [ask(n.needs)], n.line, build.char.asc === a.id ? nodeAct(n.node) : dry => { const pick = b => { if (b.char.cls !== a.cls) { b.char.cls = a.cls; b.nodes = []; } setAsc(b, a.id); }; if (dry) return pick; if (build.nodes.length && build.char.cls !== a.cls) return _('Sınıfın değişir ve pasiflerin sıfırlanır; istersen sol panelden değiştir.'); change(pick); return ''; }, build.char.asc === a.id ? '' : a.name))), false);
    return out.length ? [el('h3', { className: 'wb-ideatitle', textContent: _('Fırsatlar') }), ...out] : [];
  }
  async function trial(name, apply) {
    const body = el('div', { className: 'wb-trial' }, note(_('Değişiklik hesaplanıyor…'))), act = await apply(true);
    const win = dialog(_('Dene: {0}', name), 'small', body, el('div', { className: 'wb-row' }, act ? button(_('Build\'e ekle'), async () => { win.close(); await apply(false); }, 'wb-btn gold') : null));
    if (!act) return put(body, note(_('Bu parça şu an eklenemiyor: ulaşılamıyor ya da yuvası yok.')));
    const next = D.clean(build);
    act(next);
    try { const [before, after] = await Promise.all([analyse(build), analyse(D.clean(next))]); put(body, ...diffView(D.diff(before, after))); } catch { put(body, note(_('Değişiklik hesaplanamadı.'))); }
  }
  // Eşya türünün yuvası: boş olan, yoksa ilki.
  function freeSlot(kind, type = '') {
    // Ana el doluysa tek elli silah (ör. Sceptre) yan ele gider; birlikte olur mu, motor söyler.
    const slots = { weapon: /Two Hand|Bow|Staff|Talisman/i.test(type) ? ['main', 'main2'] : ['main', 'off', 'main2'], offhand: ['off', 'off2'], ring: ['ring1', 'ring2'] }[kind] || (D.SLOTS.includes(kind) ? [kind] : []);
    return slots.find(s => !build.slots[s] && !/2$/.test(s)) || (kind === 'ring' && slots.find(s => !build.slots[s])) || slots[0] || '';
  }

  /* ---------- build'lerim, karşılaştırma, paylaşım ---------- */
  const titleOf = b => b.name || [asc(b)?.name || b.char.cls, b.slots.main?.name || b.slots.main?.base, b.skills[0] && gemName(b.skills[0].gem)].filter(Boolean).join(' · ') || _('Adsız build');
  function buildsDialog() {
    sync();
    const body = el('div', {});
    const paint = () => put(body, note(_('Build\'lerin yalnız bu tarayıcıda durur (en çok {0}). Tarayıcı verilerini silersen ya da başka cihaza geçersen gelmezler; saklamak için paylaşım bağlantısını kullan.', D.MAX_BUILDS)),
      ...list.map(b => el('div', { className: 'wb-buildrow' + (b.id === build.id ? ' on' : '') }, el('div', {}, el('b', { textContent: titleOf(b) }), el('small', { textContent: [b.char.level ? _('Sv {0}', b.char.level) : '', _('{0} skill', b.skills.length), _('{0} eşya', Object.keys(b.slots).length), new Date(b.updated).toLocaleString(SITE_LANG)].filter(Boolean).join(' · ') })),
        button(_('Aç'), () => { win.close(); swap(D.clean(b)); }, 'wb-btn gold'), button(_('Çoğalt'), () => { sync(); const out = D.save(list, D.copy(b, _('{0} (kopya)', titleOf(b)))); if (out.full) return say(_('En çok {0} build saklanabiliyor. Eskilerden birini sil.', D.MAX_BUILDS), true); list = out.list; store(KEY, JSON.stringify(list)); paint(); paintHead(); }), button(_('Karşılaştır'), () => { win.close(); compareDialog(b.id); }, 'wb-btn', { disabled: b.id === build.id }),
        button(_('Sil'), e => { if (e.target.dataset.sure) { sync(); list = list.filter(x => x.id !== b.id); store(KEY, JSON.stringify(list)); if (b.id === build.id) swap(list[0] ? D.clean(list[0]) : fresh()); paint(); paintHead(); } else { e.target.dataset.sure = '1'; e.target.textContent = _('Emin misin?'); } }))), list.length ? null : note(_('Henüz kayıtlı build yok. İlk seçimini yapınca kendiliğinden kaydedilir.')));
    const win = dialog(_('Build\'lerim'), 'builds', body);
    paint();
  }
  function compareDialog(other = '') {
    const rest = list.filter(b => b.id !== build.id), body = el('div', { className: 'wb-trial' });
    const pick = el('select', { ariaLabel: _('Karşılaştırılacak build') }, ...rest.map(b => el('option', { value: b.id, textContent: titleOf(b), selected: b.id === other })));
    const run = async () => {
      const b = rest.find(x => x.id === pick.value);
      if (!b) return;
      put(body, note(_('Karşılaştırılıyor…')));
      try {
        const [one, two] = await Promise.all([analyse(build), analyse(b), loadTree()]);
        const name = (r, x) => r.skills.find(s => s.id === r.main)?.name || '–', items = x => D.SLOTS.filter(s => x.slots[s]).map(s => `${SLOT()[s]}: ${x.slots[s].name || x.slots[s].base}`);
        const listOf = rows => (rows.length ? el('ul', {}, ...rows.map(t => el('li', { textContent: t }))) : '–');
        const row = (label, f) => el('tr', {}, el('th', { textContent: label }), el('td', {}, f(one, build)), el('td', {}, f(two, b)));
        put(body, el('div', { className: 'wb-tablewrap' }, el('table', { className: 'wb-compare' }, el('thead', {}, el('tr', {}, el('th', {}), el('th', { textContent: titleOf(build) }), el('th', { textContent: titleOf(b) }))), el('tbody', {}, row(_('Durum'), r => VERDICT_OF(r.verdict)), row(_('Ana skill'), name), row(_('Hasar türleri'), r => (r.damage ? types(r.damage.types) : '–')),
          row(_('Eksikler'), r => listOf(r.checks.filter(c => c.state === 'missing').map(c => c.name))), row(_('Bilinmeyenler'), r => listOf(r.checks.filter(c => c.state === 'unknown').map(c => c.name))), row(_('Güçlü yönler'), r => listOf(r.strong.map(s => s.text))), row(_('Uyarılar'), r => listOf(r.notes.filter(n => n.level !== 'info').map(n => n.text))),
          row(_('Skill\'ler'), (r, x) => listOf(x.skills.map(s => `${gemName(s.gem)}${s.inside?.length ? ' → ' + s.inside.map(k => gemName(k.gem)).join(', ') : ''}${s.supports.length ? ': ' + s.supports.map(supportName).join(', ') : ''}`))), row(_('Eşyalar'), (r, x) => listOf(items(x))), row(_('Pasifler'), (r, x) => String(x.nodes.length)), row('Keystone', (r, x) => listOf([...x.nodes.filter(id => tree.nodes[id]?.t === 'keystone').map(id => tree.nodes[id].n), ...(x.stones || []).filter(id => tree.nodes[id]).map(id => _('{0} (planlandı)', tree.nodes[id].n))]))))), note(_('Hangisinin daha güçlü olduğunu söylemeyiz: DPS hesaplanmıyor.')));
      } catch { put(body, note(_('Karşılaştırma yapılamadı.'))); }
    };
    pick.onchange = run;
    dialog(_('Build karşılaştır'), 'wide', rest.length ? el('label', { className: 'wb-dir' }, el('span', { textContent: _('Şu anki build ile:') }), pick) : note(_('Karşılaştırmak için ikinci bir build gerekli. "Build\'lerim" penceresinde bunu çoğaltıp değiştirebilirsin.')), body);
    run();
  }
  async function share() {
    const field = el('input', { readOnly: true, ariaLabel: _('Paylaşım bağlantısı'), value: '…' }), said = el('p', { className: 'wb-note', role: 'status' });
    dialog(_('Build\'i paylaş'), 'small', note(_('Build bağlantının içinde taşınır; sunucuya kaydedilmez. Bağlantıyı açan kişi kendi kopyasını düzenler, seninki değişmez.')), field, said);
    try {
      field.value = `${location.origin}${L('/atolye')}#b=${await D.encode(build)}`;
      field.select();
      await navigator.clipboard.writeText(field.value);
      said.textContent = _('Bağlantı kopyalandı.');
    } catch { said.textContent = _('Bağlantıyı seçip kendin kopyala.'); }
  }
  async function importHash() {
    const code = /^#b=([\w-]+)$/.exec(location.hash)?.[1];
    if (!code) return;
    history.replaceState(history.state, '', location.pathname);
    const got = await D.decode(code);
    if (!got) return say(_('Bu bağlantıdaki build okunamadı: bozuk ya da eksik kopyalanmış.'), true);
    got.skills = got.skills.filter(s => byId.has(s.gem) && !byId.get(s.gem).support).map(s => ({ ...s, supports: s.supports.filter(id => byId.get(id)?.support) }));
    build = got; undo = []; result = null;
    persist();
  }

  /* ---------- başka sayfalardan ekleme ---------- */
  async function prepare() {
    return (ready ||= Promise.all([getJson('/api/catalog'), MechanicText.ready()]).then(([data, over]) => {
      const sample = {};
      for (const b of data.bases) if (b.img) sample[b.slot] ||= b.img;
      sample.weapon = data.bases.find(b => b.type === 'Two Hand Mace' && b.img)?.img || sample.weapon;
      sample.offhand = data.bases.find(b => b.type === 'Shield' && b.img)?.img || sample.offhand;
      catalog = { ...data, uniqueBy: new Map(data.uniques.map(u => [u.name, u])), baseBy: new Map(data.bases.map(b => [b.name, b])), baseNames: data.bases.map(b => b.name).sort((a, b) => b.length - a.length), sample };
      overview = over;
      restore();
    }).catch(error => { ready = null; throw error; }));
  }
  /* parts: { main: yapıştırılmış silah, item: unique adı, items: [ad], skills: [[gem, supports, görev]], char: {cls, asc | ascName}, style, fresh: yeni build aç }. Döner: söylenecek cümle. Dolu yuva değiştirilmez. */
  async function add(parts) {
    await prepare();
    if (parts.fresh) build = fresh();
    undo.push(JSON.stringify(build));
    const did = [], kept = [];
    if (parts.char?.cls && (!build.char.cls || !build.nodes.length)) { if (build.char.cls !== parts.char.cls) build.char = { ...build.char, cls: parts.char.cls, asc: '' }; const pick = parts.char.asc || overview.ascendancies.find(a => a.cls === parts.char.cls && a.name === parts.char.ascName)?.id; if (pick) build.char.asc = pick; }
    const own = parts.main && D.cleanItem(parts.main);           // yapıştırılmış silah, kendi satırlarıyla
    if (own && !build.slots.main) { build.slots.main = own; did.push(own.name || own.base); }
    for (const name of [own ? '' : parts.item, ...(parts.items || [])].filter(Boolean)) {
      const u = uniqueOf(name), slot = u && freeSlot(u.slot, typeOf(u));
      if (!slot || build.slots[slot]) { if (u && build.slots[slot]?.name !== name) kept.push(name); else if (u) did.push(name); continue; }
      build.slots[slot] = { name };
      did.push(name);
    }
    for (const [gem, supports = [], role = ''] of parts.skills || []) {
      if (!byId.has(gem) || !byId.get(gem).tier) continue;        // eşyanın verdiği skill eşyayla gelir
      if (build.skills.some(s => s.gem === gem)) { did.push(gemName(gem)); continue; }
      if (build.skills.length >= D.MAX_SKILLS) { kept.push(gemName(gem)); continue; }
      const s = { gem, role, supports: [] };
      build.skills.push(s);
      for (const id of supports) if (!blocked(gem, id)) s.supports.push(id);
      did.push(gemName(gem));
    }
    if (parts.style) build.style = parts.style;
    build = D.clean(build);
    persist();
    result = null;
    return [did.length ? _('Atölyeye eklendi: {0}.', did.join(', ')) : parts.style ? _('Tarz atölyeye gönderildi.') : '', kept.length ? _('Yuvası dolu ya da yer yok, atölyede değiştirebilirsin: {0}.', kept.join(', ')) : ''].filter(Boolean).join(' ');
  }
  // Hazır düğme: ekler, sonucu yazar, atölyeye bağlantı verir.
  function sendButton(parts, text = _('⚒ Atölyeye gönder'), className = 'chip') {
    const said = el('span', { className: 'wb-sent', role: 'status' });
    const node = button(text, async () => {
      node.disabled = true;
      try { put(said, await add(typeof parts === 'function' ? await parts() : parts), ' ', el('a', { href: L('/atolye'), textContent: _('Atölyeyi aç') })); } catch { put(said, _('Atölyeye gönderilemedi, tekrar dene.')); }
      node.disabled = false;
    }, className);
    return el('span', { className: 'wb-send' }, node, said);
  }

  async function open() {
    if (!root()) return;
    if (!ready || !shell) put(root(), note(_('Atölye hazırlanıyor…')));
    try { await prepare(); } catch { return put(root(), note(_('Atölye açılamadı. Bağlantını kontrol edip sayfayı yenile.'))); }
    if (!shell) makeShell(); else if (!shell.node.isConnected) put(root(), shell.node);
    const bar = document.querySelector('body>nav');
    if (bar) new ResizeObserver(() => root().style.setProperty('--navh', bar.offsetHeight + 'px')).observe(bar);      // üst menü sabit durur; araç çubukları onun altına yapışır
    await importHash();
    paintAll();
    if (!result) refresh(0);
  }
  addEventListener('hashchange', () => { if (!root()?.hidden && location.hash.startsWith('#b=')) open(); });
  /* Build Çözümleyici'den gelen build: 'new' = atölyede ayrı bir kayıt (açık olan build'e dokunulmaz), 'merge' = açık build'in yalnız BOŞ yerlerine. Döner: { build, kept: [yazılmayanlar] } ya da { full: true }. */
  const carrying = s => gemName(s.gem) + (s.inside?.length ? ` (${s.inside.map(x => gemName(x.gem)).join(', ')})` : '');      // meta gem, içindekiyle birlikte anılır
  async function receive(parts, { how = 'new', name = '' } = {}) {
    await prepare();
    const kept = [], added = [], had = [], swap = [], stuck = [];      // kept: yazılmayanların hepsi; swap / stuck: nedenine göre ayrılmış hali (Keşfet ve Kombo penceresi)
    if (how === 'new' && list.length >= D.MAX_BUILDS) return { full: true };
    let next;
    if (how === 'new') next = D.copy({ ...fresh(), ...parts }, name);
    else {
      next = JSON.parse(JSON.stringify(build));
      if (!next.char.cls && parts.char.cls) next.char = { ...next.char, cls: parts.char.cls, asc: parts.char.asc || '' };
      for (const [k, v] of Object.entries(parts.char)) if (next.char[k] === undefined) next.char[k] = v;
      for (const [slot, item] of Object.entries(parts.slots)) {
        const now = next.slots[slot], named = item.name || item.base;
        if (!now) { next.slots[slot] = item; added.push(named); }
        else { kept.push(named); if (now.name === item.name && now.base === item.base || now.name && now.name === item.name) had.push(named); else swap.push(_('{0}: {1} yerine {2}', SLOT()[slot], now.name || now.base || now.type, named)); }
      }
      for (const s of parts.skills) {
        const now = next.skills.find(x => x.gem === s.gem);
        if (now) {
          kept.push(gemName(s.gem)); had.push(gemName(s.gem));
          // Meta gem zaten sende ve içi boşsa skill onun yuvasına girer; içinde başka bir skill varsa dokunulmaz, sana söylenir.
          added.push(...D.seat(now, s).map(g => _('{0} ({1} içine)', gemName(g), gemName(s.gem))));
          for (const g of [...(s.supports || []).filter(g => !(now.supports || []).includes(g)), ...(s.inside || []).map(x => x.gem).filter(g => !(now.inside || []).some(x => x.gem === g))]) stuck.push(_('{0}: {1} skill\'ine takılmalı', gemName(g), gemName(s.gem)));
        } else if (next.skills.length >= D.MAX_SKILLS) { kept.push(gemName(s.gem)); stuck.push(_('{0}: skill yuvası kalmadı', gemName(s.gem))); }
        else { next.skills.push({ ...s, role: s.role === 'main' && next.skills.some(x => x.role === 'main') ? '' : s.role }); added.push(carrying(s)); }
      }
      if (parts.nodes.length) { if (!next.nodes.length && next.char.cls === parts.char.cls) next.nodes = parts.nodes; else kept.push(_('Pasif ağaç')); }
      // Yuvası olmayan parçalar: açık build'in kendisinde yoksa eklenir, varsa onunkiler kalır.
      if (parts.extra) { const had = next.extra || {}, fresh2 = Object.entries(parts.extra).filter(([k]) => !had[k] && (k !== 'config' && k !== 'custom' && k !== 'sets' && k !== 'attrs' || !Object.keys(build.slots).length && !build.nodes.length)); next.extra = { ...had, ...Object.fromEntries(fresh2) }; if (fresh2.length < Object.keys(parts.extra).length) kept.push(_('jewel, flask ve Configuration bilgisinin bir bölümü')); }
      if (parts.stones) next.stones = [...new Set([...(next.stones || []), ...parts.stones])];
      if (parts.goal) next.goal = D.mergeGoal(next.goal, parts.track ? { ...parts.goal, gaps: [...swap, ...stuck, ...(parts.goal.gaps || [])] } : parts.goal);      // yazılamayan zorunlu parça kaybolmaz, hedef olarak kalır
      if (parts.style && !next.style) next.style = parts.style;
      undo.push(JSON.stringify(build));
    }
    if (how === 'new') { undo = []; added.push(...Object.values(parts.slots).map(i => i.name || i.base), ...parts.skills.map(carrying)); }
    build = D.clean(next); result = null; picked = null; view = null; chosenSkill = ''; openEdges = new Set();
    persist();
    return { build: JSON.parse(JSON.stringify(build)), kept, added, had, swap, stuck };
  }
  // Build Çözümleyici (web/decoder.js) aynı parçaları kullanır; ikinci bir çizim kodu yoktur.
  const kit = { gate: gateBox, post, frame, more, TIE, tieOf, button, icon, note, rich, game, line, types, state, fold, box, dialog, nodeIcon, nodeLine, notice, drawGraph, edgeProof, imageOf, uniqueOf, loadTree, prepare, SLOT, EDGE, gemName, typeOf: item => typeOf(known(item) || item), carrying, tryItem: askGate, build: () => JSON.parse(JSON.stringify(build)), current: () => (build && !D.isEmpty(build) ? titleOf(build) : ''), builds: () => list, all: () => catalog.uniques };
  window.openBench = open;
  // Build'lerim sayfası: kayıtlı bir build'i açar ya da siler (kaydın sahibi atölyedir).
  async function openBuild(id) {
    navigate('/atolye');
    await open();
    const b = list.find(x => x.id === id);
    if (b && b.id !== build.id) swap(D.clean(b));
  }
  function drop(id) {
    sync();
    list = list.filter(b => b.id !== id);
    store(KEY, JSON.stringify(list));
    if (build?.id === id) { build = list[0] ? D.clean(list[0]) : fresh(); undo = []; result = null; last = null; if (shell) swap(build); }
  }
  window.Bench = { add, sendButton, receive, openBuild, drop, kit };
})();
