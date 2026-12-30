/* Build Çözümleyici (/cozumle): içe aktarılan build neden çalışıyor? Sol: karakter, eşyalar, skill'ler; orta: sekmeler; sağ: özet.
   Kod tarayıcıda okunur (web/pob.js), modele çevrilir (web/decodedata.js), açıklama sunucudan gelir (POST /api/decode, decoder.py). Burada kural, puan ya da DPS üretilmez.
   Üç ayrı hal vardır: `pack` (özgün, hiç değişmez), `changes` (What If denemeleri; kopyaya uygulanır), `other` (karşılaştırılan ikinci build).
   Görünüm parçaları Build Atölyesi'nindir (Bench.kit). Kayıt yalnız bu tarayıcıda: poegems.decode = {code, stage, changes, name}. */
(() => {
  const X = window.DecodeData, D = window.BenchData, K = window.Bench.kit, KEY = 'poegems.decode', MODE = 'poegems.benchmode';
  const { button, icon, note, rich, game, line, types, fold, box, dialog } = K;
  const root = () => document.getElementById('decode');
  const load = (key, back = '') => { try { return localStorage.getItem(key) || back; } catch { return back; } };
  const store = (key, value) => { try { localStorage.setItem(key, value); return true; } catch { return false; } };
  const TRUST = () => ({ text: _('Oyun metninde yazıyor'), rule: _('Veriyle desteklenen çıkarım'), conditional: _('Koşullu'), verify: _('Deneysel, doğrulanmadı'), unknown: _('Eksik veri'), conflict: _('Uyumsuz') });
  const CLASS = () => ({ blocker: [_('Build\'i durduruyor'), _('Ana skill\'in bu eşyayla çalışmaz.')], enabler: [_('Mümkün kılan'), _('Çıkarınca başka bir parça ya da skill çalışmaz.')], scaling: [_('Hasarın temeli'), _('Hasarın büyüme yolu buna dayanıyor.')], trigger: [_('Tetikleyici'), _('Kendiliğinden çalışan bir etkiyi başlatıyor.')], defence: [_('Savunma temeli'), _('Bir savunma katmanını yalnız o veriyor.')],
    stats: [_('Değer sağlayıcı'), _('Direnç, nitelik, Life gibi ihtiyaçları karşılıyor.')], resource: [_('Kaynak yönetimi'), _('Bir kaynağı dolduruyor ya da döndürüyor.')], utility: [_('Yardımcı'), _('Hareket, konfor ya da ek bir skill.')], flexible: [_('Değiştirilebilir'), _('Çıkınca hiçbir mekanik kaybolmuyor.')],
    luxury: [_('Lüks yükseltme'), _('Yalnız sayıları büyütüyor.')], redundant: [_('İşe yaramıyor'), _('Okuyabildiğimiz hiçbir satırı bu build\'de çalışmıyor.')], uncertain: [_('Belirsiz'), _('Satırları okunamadı ya da bağ ağı eksik.')] });
  const CONFIG = () => ({ supported: _('Build destekliyor'), conditional: _('Koşullu olarak mümkün'), none: _('Kaynağı bulunamadı'), unverified: _('Doğrulanamıyor'), conflict: _('Çelişkili'), setting: _('Hesap ayarı') });
  const LINE = () => ({ works: _('Çalışıyor'), conditional: _('Koşullu'), idle: _('Bu build\'de etkisiz'), cost: _('Bedel'), unread: _('Okunamadı') });
  const FIT = () => ({ works: _('Çalışıyor'), part: _('Bir bölümünde çalışıyor'), if: _('Koşullu'), wasted: _('Boşa gidiyor'), no: _('Takılamaz'), unsure: _('Belirsiz: takılıp takılmadığını kesin söyleyemiyoruz'), open: _('Takılabilir; işlediğini doğrulayamıyoruz'), off: _('Şu an aktif değil: skill\'i kapalı') });
  const TABS = () => [['over', _('Genel bakış')], ['dna', _('Build DNA')], ['mech', _('Mekanikler')], ['gear', _('Ekipman')], ['skills', _('Skill\'ler')], ['tree', _('Pasif ağaç')], ['damage', _('Hasar')], ['guard', _('Savunma')], ['config', _('Configuration')], ['loop', _('Oynanış')], ['if', _('Ya şöyle olsa?')]];
  // Başlangıç görünümü yalnız öğrenmeye yarayan sekmeleri gösterir; sayı, savunma ve Configuration ayrıntısı uzman işidir.
  const EXPERT = ['dna', 'damage', 'guard', 'config'];
  const tabsNow = () => TABS().filter(([key]) => mode === 'expert' || !EXPERT.includes(key) || key === tab);
  const MISS = () => ({ class: a => _('Sınıf tanınmadı: {0}', a[0]), asc: a => _('Ascendancy tanınmadı: {0}', a[0]), level: () => _('Karakter seviyesi yazmıyor.'), stats: () => _('PoB\'un hesap sonuçları yok (Life, DPS gibi sayılar gösterilemez).'), attributes: () => _('Strength, Dexterity, Intelligence toplamı yazmıyor.'),
    mana: () => _('Mana toplamı yazmıyor.'), spirit: () => _('Spirit toplamı yazmıyor.'), items: () => _('Eşya yok.'), skills: () => _('Skill yok.'), nodes: () => _('Pasif node yok.'), gems: a => _('Verimizde olmayan gem\'ler: {0}', a[0]), tree: a => _('{0} node bu ağaç sürümünde yok, atlandı.', a[0]),
    stagelevel: a => _('"{0}" aşamasının seviyesi kodda yazmıyor; adındaki aralıktan {1} aldık.', a[0], a[1]), stagestats: a => _('Kod yalnız "{1}" aşamasının hesap sonuçlarını taşıyor; "{0}" için Life, Mana, Spirit, nitelik ve DPS bilinmiyor.', a[0], a[1]), stageconfig: a => _('"{0}" aşamasına ait Configuration kodda yok.', a[0]),
    borrowed: a => _('"{0}" adlı aşamada şunlar yok, kodda aynı sıradaki set kullanıldı: {1}', a[0], a[1].map(k => ({ tree: _('Pasif ağaç'), items: _('Ekipman'), skills: _('Skill\'ler') })[k] || k).join(', ')) });
  const LEFT = () => ({ stages: a => _('Kodun öbür {0} aşaması: yalnız seçili aşama gider', a[0]), closed: a => _('Kodda kapalı {0} skill grubu: {1}', a[0], a[1].join(', ')), asleep: a => _('Kodda kapatılmış {0} gem: {1}', a[0], a[1].join(', ')), twice: a => _('İki kez yazılmış {0} skill\'in az dolu kopyası: {1}', a[0], a[1].map(K.gemName).join(', ')),
    gems: a => _('Verimizde olmayan {0} gem: {1}', a[0], a[1].join(', ')), oversupport: a => _('Beşten fazla olduğu için sığmayan {0} support: {1}', a[0], a[1].map(K.gemName).join(', ')), stats: () => _('Path of Building\'in hesap sonuçları (Life, DPS gibi): atölye hesap yapmaz'), notes: () => _('Build\'i yapanın notları') });
  const TALLY = () => ({ slots: _('Eşya (gerçek mod değerleriyle)'), extras: _('Jewel, flask, charm ve ek yuva'), skills: _('Skill'), granted: _('Eşya ya da ağacın verdiği skill'), inner: _('Meta gem\'in içindeki alt skill'), supports: _('Support bağlantısı'), levels: _('Gem seviyesi ve quality'), nodes: _('Pasif node'), sets: _('Silah setine bağlı node'), attrs: _('Nitelik seçimi'), config: _('Configuration ayarı'), char: _('Karakter bilgisi') });
  // PoB'un kendi sonuçları: yalnız kodda yazıyorsa, kaynağıyla.
  const STATS = { damage: [['CombinedDPS', 'Combined DPS'], ['TotalDPS', 'Hit DPS'], ['AverageDamage', 'Average Damage'], ['Speed', 'Attack / Cast Rate', 2], ['CritChance', 'Crit Chance', 2, '%'], ['CritMultiplier', 'Crit Multiplier', 2, '×'], ['FullDPS', 'Full DPS']],
    guard: [['Life', 'Life'], ['EnergyShield', 'Energy Shield'], ['Mana', 'Mana'], ['Armour', 'Armour'], ['Evasion', 'Evasion'], ['BlockChance', 'Block', 0, '%'], ['DeflectChance', 'Deflect', 0, '%'], ['FireResist', 'Fire Res', 0, '%'], ['ColdResist', 'Cold Res', 0, '%'], ['LightningResist', 'Lightning Res', 0, '%'], ['ChaosResist', 'Chaos Res', 0, '%'], ['TotalEHP', 'EHP']] };

  let pack = null, code = '', stage = null, changes = [], other = null, out = null, diff = null, tab = 'over', panel = 'mid', shell = null, busy = false, failed = '', mode = 'easy', turn = 0, tree = null, picked = '', group = '', nodePick = '', openItem = '', map = null, filter = 'main', learnAll = false, sel = null, showGone = false, showSupports = false;      // sel: sağ panelde açık parça {kind: item|skill|support|node|edge, id, on}
  const answers = new Map();                                // gövde -> sunucu cevabı: aynı hal ikinci kez hesaplanmaz

  /* ---------- veri ---------- */
  async function ask(body) {
    const text = JSON.stringify(body);
    if (!answers.has(text)) {
      if (answers.size > 40) answers.clear();
      answers.set(text, fetch('/api/decode', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: text }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).catch(error => { answers.delete(text); throw error; }));
    }
    return answers.get(text);
  }
  const edited = () => X.edit(pack, changes);
  const body = p => X.payload(p, p.build, SITE_LANG);
  // `about`: Build'lerim listesinde kodu açmadan gösterilecek kısa bilgi.
  const save = () => store(KEY, JSON.stringify({ code, stage, changes, name: pack?.build.name || '', about: pack && { cls: pack.build.char.cls || '', asc: ascOf(pack.build)?.name || '', level: pack.build.char.level || 0, main: out?.source?.main || '', weapon: pack.build.slots.main?.name || pack.build.slots.main?.base || '', date: Date.now() } }));

  const PROBLEM = () => ({ poe1: _('Bu bir Path of Exile 1 build\'i. Yalnız Path of Exile 2 (Path of Building 2) build\'leri çözümlenebilir.'), büyük: _('Kod çok büyük ya da açılınca olağandışı büyüyor; güvenlik için okunmadı.'), tarayıcı: _('Tarayıcın bu kodu açamıyor, güncel bir tarayıcı dene.'),
    link: _('Bu adresten build çekmiyoruz: o sitelerin kuralları izin vermiyor. Sayfadaki "Copy" / "Import code for Path of Building" düğmesiyle kodu kopyalayıp buraya yapıştır.'), boş: _('Önce bir kod yapıştır ya da dosya seç.'), pob: _('Kod okunamadı: eksik kopyalanmış ya da Path of Building 2 kodu değil.'),
    bench: _('Bu bağlantıdaki build okunamadı: bozuk ya da eksik kopyalanmış.') });
  // Metin (kod, XML ya da kendi atölye bağlantımız) -> pack. Hiçbir adres açılmaz.
  async function read(text, at = null) {
    const clean = text.trim();
    if (!clean) throw new Error('boş');
    const own = /#b=([\w-]+)$/.exec(clean);
    if (own) { const build = await D.decode(own[1]); if (!build) throw new Error('bench'); return X.fromBuild(build); }
    if (/^https?:/i.test(clean)) throw new Error('link');
    const xml = clean.startsWith('<') ? clean : Pob.isCode(clean.replace(/\s+/g, '')) ? await Pob.inflate(clean.replace(/\s+/g, '')) : null;
    if (!xml) throw new Error('pob');
    tree ||= await K.loadTree();
    const got = Pob.read(xml, tree, index, { maxSkills: 40, maxSupports: 6, stage: at, detail: true });
    return X.pack(got, id => byId.get(id), BuildSummary.stageRange);
  }
  // XML dosyası kod biçiminde saklanır (tarayıcı kaydı küçük kalsın).
  async function squeeze(xml) {
    const bytes = new Uint8Array(await new Response(new Blob([xml]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer());
    let s = '';
    for (const b of bytes) s += String.fromCharCode(b);
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_');
  }

  async function start(text, { at = null, name = '', keep = [], tell } = {}) {
    const mine = ++turn;
    tell?.(_('Kod okunuyor…'));
    let next;
    try { next = await read(text, at); } catch (error) { if (mine === turn) tell?.(PROBLEM()[error.message] || PROBLEM().pob, true); return false; }
    if (mine !== turn) return false;
    if (!Object.keys(next.build.slots).length && !next.build.skills.length && !next.granted.length && !next.build.nodes.length) { tell?.(_('Kod açıldı ama içinde eşya, skill ya da pasif yok; çözümlenecek bir şey bulamadık.'), true); return false; }
    pack = next; pack.build.name = name;
    code = text.trim().startsWith('<') ? await squeeze(text.trim()) : text.trim();
    stage = pack.stages?.length ? pack.stage : null; changes = keep; out = null; diff = null; other = null; picked = group = nodePick = openItem = ''; sel = null; showGone = false; map = null;
    if (!save()) tell?.(_('Tarayıcı kaydetmeye izin vermedi; sayfayı kapatırsan yeniden yapıştırman gerekir.'), true);
    makeShell();
    paintAll();
    await analyse();
    return true;
  }
  async function analyse() {
    const mine = ++turn;
    busy = true; failed = '';
    paintTab(); paintRight();
    let next = null;
    try { next = await ask(body(pack)); } catch { /* aşağıda söylenir */ }
    if (mine !== turn) return;
    busy = false;
    out = next ? withShut(next) : out;
    if (next) save();
    failed = next ? '' : _('Çözümleme yapılamadı. Bağlantını kontrol edip tekrar dene; kodun kayıtlı, kaybolmadı.');
    paintAll();
    if (changes.length && out) compute();
  }
  // Denemenin sonucu: yalnız değişen hal yeniden hesaplanır (cevaplar saklanır).
  async function compute() {
    const mine = ++turn;
    save();
    if (!changes.length) { diff = null; return paintAll(); }
    diff = 'wait';
    paintTabs(); paintTab(); paintRight();
    let next = null;
    const { lang: _unused, ...before } = body(pack), after = body(edited());
    try { next = await ask({ op: 'whatif', lang: SITE_LANG, before, after }); } catch { /* aşağıda söylenir */ }
    if (mine !== turn) return;
    diff = next || 'error';
    paintAll();
  }
  function attempt(change) {
    changes = X.join(changes, change);
    tab = 'if'; panel = 'mid';
    compute();
    if (shell) shell.body.scrollTop = 0;
  }

  /* ---------- küçük parçalar ---------- */
  const trust = key => el('span', { className: 'dc-trust t-' + key, textContent: TRUST()[key] || key });
  const chip = key => el('span', { className: 'dc-class c-' + key, textContent: CLASS()[key][0], title: CLASS()[key][1] });
  const proof = (row, conf) => (row?.[0] ? el('details', { className: 'dc-proof' }, el('summary', {}, trust(conf), el('small', { textContent: _('kanıtı göster') })), line(row), row[1] ? el('p', { className: 'wb-line easyonly' }, el('em', { lang: 'en', textContent: row[0] })) : null) : trust(conf));
  const list = (rows, make, limit = 6) => { const cut = rows.length > limit + 1; return [...rows.slice(0, cut ? limit : rows.length).map(make), cut ? fold(_('{0} tane daha', rows.length - limit), false, ...rows.slice(limit).map(make)) : null]; };
  const labelOf = change => ({ slot: () => (change.item ? _('{0} yerine {1}', change.was, change.item.name || change.item.base) : _('{0} çıkarıldı', change.was)), extra: () => _('{0} çıkarıldı', change.was), inner: () => _('{0} içinden {1} çıkarıldı', K.gemName(change.gem), K.gemName(change.sub)), skill: () => _('{0} kaldırıldı', K.gemName(change.gem)),
    support: () => (change.to ? _('{0}: {1} yerine {2}', K.gemName(change.gem), K.gemName(change.from), K.gemName(change.to)) : _('{0}: {1} çıkarıldı', K.gemName(change.gem), K.gemName(change.from))), node: () => (pack.build.nodes.includes(change.id) ? _('{0} bırakıldı', nodeName(change.id)) : _('{0} alındı', nodeName(change.id))),
    asc: () => _('Ascendancy: {0}', change.name), char: () => _('{0}: {1}', { str: 'Strength', dex: 'Dexterity', int: 'Intelligence', mana: 'Mana', spirit: 'Spirit', level: _('Seviye') }[change.key], change.value), swap: () => _('Silah seti değişti') })[change.type]();
  const nodeName = id => tree?.nodes[id]?.n || id;
  const ascOf = build => tree?.classes.find(c => c.name === build.char.cls)?.asc.find(a => a.id === build.char.asc);
  const titleOf = p => p.build.name || [ascOf(p.build)?.name || p.build.char.cls, p.build.slots.main?.name || p.build.slots.main?.base, p.build.skills[0] && K.gemName(p.build.skills[0].gem)].filter(Boolean).join(' · ') || _('Adsız build');
  const itemRow = key => out?.items.find(i => i.key === key);
  const raw = key => pack.build.slots[key] || pack.extras.find(e => e.key === key);
  const label = key => K.SLOT()[key] || ({ jewel: 'Jewel', flask: 'Flask', charm: 'Charm', ring: _('Yüzük 3'), other: _('Diğer') })[key.replace(/\d+$/, '')] || key;
  const number = (value, digits = 0, unit = '') => (unit === '×' ? '×' : '') + value.toLocaleString(SITE_LANG === 'tr' ? 'tr-TR' : 'en-US', { maximumFractionDigits: digits }) + (unit === '%' ? '%' : '');
  // Bütün skill satırları: atölyenin dokuz yuvası + sığmayanlar + eşya ve ağacın verdikleri. Meta gem'in içindekiler `inside` alanındadır.
  const allSkills = p => [...p.build.skills, ...(p.more || []), ...(p.granted || [])];
  // Kuralın kapattığı skill'in bir görevi yoktur, ama listede durur: kodda var, şu an çalışmıyor.
  const withShut = r => { for (const s of r.skills.filter(x => x.status === 'shut' && !r.roles.some(y => y.name === x.name))) r.roles.push({ name: s.name, gem: s.gemId, host: s.host || '', by: s.by || '', roles: [{ key: 'off', name: _('Kullanılamaz'), why: s.off.why }] }); return r; };
  const hostOf = r => allSkills(pack).find(s => s.inside?.some(i => i.gem === r.gem) && out.roles.some(x => !x.host && x.gem === s.gem && x.name === r.host));
  // Ana hasar sonucu tek yerden okunur (out.source): sol panel, DNA, grafik, genel bakış ve özet aynı cevabı gösterir.
  const mains = () => (out.source.state === 'open' ? out.source.candidates.filter(c => c.close) : out.source.candidates.filter(c => c.name === out.source.main));
  const jobs = r => (r ? r.roles.map(x => x.name).join(' · ') : '');
  const NOSTAGE = () => _('Bu aşama için hesap sonucu mevcut değil');
  function pobNumbers(kind) {
    if (pack.saved === false) return el('div', { className: 'dc-nostage' }, el('b', { textContent: NOSTAGE() }), note(_('Path of Building kodu yalnız "{0}" aşamasının sonucunu saklar. Bu aşamanın sayılarını görmek için Path of Building\'de aşamayı açıp kodu yeniden dışa aktar.', pack.stages[pack.savedStage] || '')));
    const rows = STATS[kind].filter(([key]) => Number.isFinite(pack.stats?.[key]) && (pack.stats[key] || /Resist/.test(key)));
    return rows.length ? box(_('Path of Building\'in kendi sonuçları'), el('div', { className: 'dc-stats' }, ...rows.map(([key, name, digits, unit]) => el('div', {}, el('small', { lang: 'en', textContent: name }), el('b', { textContent: number(pack.stats[key], digits, unit) })))),
      note(_('Kaynak: içe aktardığın kod. Bu sayıları biz hesaplamadık; koddaki Configuration ayarlarına göredir.'))) : note(_('Kodda Path of Building\'in hesap sonuçları yok; sayı uydurmuyoruz.'));
  }

  /* ---------- giriş ekranı ---------- */
  function paintStart(said = '', bad = false) {
    shell = null;
    const status = el('p', { className: 'wb-note' + (bad ? ' bad' : ''), role: 'status', textContent: said });
    const tell = (text, wrong) => { status.textContent = text; status.classList.toggle('bad', Boolean(wrong)); go.disabled = !wrong && Boolean(text); };
    const field = el('textarea', { rows: 5, spellcheck: false, placeholder: 'eNrtXV1z2ziW...', ariaLabel: _('Path of Building kodu') });
    const go = button(_('Build\'i Çözümle'), () => start(field.value, { tell }), 'wb-btn gold dc-go');
    const file = el('input', { type: 'file', accept: '.xml,.txt,.build', hidden: true });
    file.onchange = async () => { const f = file.files[0]; file.value = ''; if (!f) return; if (f.size > 6e6) return tell(PROBLEM().büyük, true); start(await f.text(), { name: f.name.replace(/\.\w+$/, '').slice(0, 60), tell }); };
    const mine = [], old = (() => { try { return JSON.parse(load(KEY, 'null')); } catch { return null; } })();
    const add = (name, sub, act) => mine.push(el('button', { type: 'button', className: 'wb-item', onclick: act }, el('span', {}, el('b', { textContent: name }), el('small', { textContent: sub }))));
    if (old?.code) add(old.name || _('Son çözümlediğin build'), _('Kaldığın yerden devam et'), () => start(old.code, { at: old.stage, name: old.name, keep: Array.isArray(old.changes) ? old.changes : [], tell }));
    for (const e of BuildSaves.parse(load('poegems.pobsaves'))) add(e.name, _('Build görüntüleyicide kayıtlı') + (e.level ? ' · ' + _('Sv {0}', e.level) : ''), () => start(e.code, { at: e.stage, name: e.name, tell }));
    const last = load('poegems.pobcode');
    if (last && !BuildSaves.parse(load('poegems.pobsaves')).some(e => e.code === last) && last !== old?.code) add(_('Build görüntüleyicideki son kod'), _('Kaydedilmemiş'), () => start(last, { tell }));
    for (const b of K.builds()) if (!D.isEmpty(b)) add(b.name || [b.char.cls, b.slots.main?.name, b.skills[0] && K.gemName(b.skills[0].gem)].filter(Boolean).join(' · ') || _('Adsız build'), _('Build Atölyesi\'nde kayıtlı'), async () => start('#b=' + await D.encode(b), { name: b.name, tell }));
    put(root(), el('div', { className: 'wb dc dc-start' + (mode === 'easy' ? ' easy' : '') }, el('div', { className: 'dc-hero' }, el('h1', { textContent: _('Build\'ini çözümle') }), el('p', { textContent: _('Path of Building kodunu buraya yapıştır. Exilepedia build\'in hangi mekaniklerle çalıştığını açıklasın.') }),
      field, el('div', { className: 'wb-row' }, go, button(_('Dosya seç (.xml, .txt)'), () => file.click()), file), status,
      note(_('Kod bu tarayıcıda açılır ve yalnız burada saklanır. Sunucuya yalnız eşya satırları, skill\'ler ve node\'lar gider, orada kaydedilmez. Kendi Build Atölyesi bağlantını da yapıştırabilirsin.')),
      mine.length ? el('section', { className: 'dc-mine' }, el('h3', { textContent: _('Kayıtlı bir build seç') }), el('div', { className: 'wb-items' }, ...mine)) : null)));
  }

  /* ---------- iskelet ---------- */
  function makeShell() { shell = K.frame(root(), 'poegems.decodelayout', [_('Build'), _('Kısaca')], 'dc'); shell.tabs.classList.add('dc-tabs'); }
  function paintAll() { if (!shell) return; paintHead(); paintTabs(); paintLeft(); paintTab(); paintRight(); }
  function show(key) { tab = key; panel = 'mid'; paintTabs(); paintTab(); shell.body.scrollTop = 0; }
  function paintHead() {
    shell.node.classList.toggle('easy', mode === 'easy');
    const name = el('input', { className: 'wb-name', value: pack.build.name, maxLength: 60, placeholder: titleOf(pack), ariaLabel: _('Build\'in adı') });
    name.onchange = () => { pack.build.name = name.value.trim(); save(); };
    const stages = pack.stages?.length > 1 ? el('select', { ariaLabel: _('Aşama'), onchange: e => start(code, { at: +e.target.value, name: pack.build.name }) }, ...pack.stages.map((s, i) => el('option', { value: i, textContent: s, selected: i === pack.stage }))) : null;
    const who = pack.build.char, asc = ascOf(pack.build)?.name;
    put(shell.head, el('h1', { textContent: _('Build Çözümleyici') }), name, el('span', { className: 'dc-who' }, who.cls ? el('img', { src: `/art/${who.cls.toLowerCase()}.webp`, alt: '', onerror: e => e.target.remove() }) : null, el('b', { lang: 'en', textContent: [who.cls, asc].filter(Boolean).join(' · ') || _('Sınıf bilinmiyor') }), who.level ? el('small', { textContent: _('Sv {0}', who.level) }) : null), stages ? el('label', { className: 'dc-stage' }, el('small', { textContent: _('Aşama') }), stages) : null, el('div', { className: 'wb-acts' },
      el('div', { className: 'wb-switch', role: 'group', ariaLabel: _('Görünüm') }, ...[['easy', _('Başlangıç')], ['expert', _('Uzman')]].map(([key, text]) => button(text, () => { mode = key; store(MODE, key); if (!tabsNow().some(([k]) => k === tab)) tab = 'over'; paintAll(); }, mode === key ? 'on' : '', { ariaPressed: String(mode === key) }))),
      button(_('Yeni PoB kodu'), () => paintStart()), button(_('Build\'i kopyala'), copyDialog), button(_('Karşılaştır'), compareDialog), button(_('Atölyeye aktar'), sendDialog, 'wb-btn gold')));
  }
  function paintTabs() {
    put(shell.tabs, ...tabsNow().map(([key, text]) => button(text + (key === 'if' && changes.length ? ` (${changes.length})` : ''), () => show(key), tab === key ? 'on' : '', { role: 'tab', ariaSelected: String(tab === key) })));
    put(shell.panels, ...[['left', _('Build')], ['mid', _('Açıklama')], ['right', _('Seçili parça')]].map(([key, text]) => button(text, () => { panel = key; paintTabs(); }, panel === key ? 'on' : '', { role: 'tab', ariaSelected: String(panel === key) })));
    shell.node.dataset.panel = panel;
  }

  /* ---------- sol ---------- */
  function paintLeft() {
    const c = pack.build.char, s = pack.stats || {}, cls = tree?.classes.find(x => x.name === c.cls);
    const fact = (name, value) => el('div', {}, el('small', { textContent: name }), el('b', { textContent: value === undefined || value === null || value === '' ? _('Bilinmiyor') : typeof value === 'number' ? number(value) : value }));
    const cell = key => { const item = raw(key), img = K.imageOf(item), unique = X.isUnique(item) || Boolean(K.uniqueOf(item.name)); return el('button', { type: 'button', className: `wb-slot full r-${unique ? 'unique' : (item.rarity || '').toLowerCase()}`, title: label(key), ariaPressed: String(sel?.kind === 'item' && sel.id === key), onclick: () => inspect({ kind: 'item', id: key }) }, el('small', { className: 'wb-where', textContent: label(key) }), icon(img, 'wb-art'), el('b', { lang: 'en', textContent: item.name || item.base }), itemRow(key) ? chip(itemRow(key).classes[0]) : null); };
    const hands = D.HANDS.filter(k => pack.build.slots[k]), rest = D.SLOTS.filter(k => pack.build.slots[k] && !hands.includes(k)), extras = pack.extras.filter(e => e.kind !== 'custom');
    const points = out?.passives;
    put(shell.left, el('div', { className: 'wb-who' }, c.cls ? el('img', { className: 'wb-face', src: `/art/${c.cls.toLowerCase()}.webp`, alt: '', onerror: e => e.target.remove() }) : null, el('div', {}, el('b', { lang: 'en', textContent: ascOf(pack.build)?.name || c.cls || _('Sınıf bilinmiyor') }), el('small', { textContent: [cls && ascOf(pack.build) ? c.cls : '', c.level ? _('Sv {0}', c.level) : ''].filter(Boolean).join(' · ') }))),
      pack.saved === false ? el('p', { className: 'dc-nostage', textContent: NOSTAGE() }) : null,
      el('div', { className: 'dc-stats small' }, ...(pack.saved === false ? [] : [fact('Life', s.Life), fact('Mana', s.Mana ?? c.mana), fact('Energy Shield', s.EnergyShield), fact('Spirit', s.Spirit ?? c.spirit)]), fact('Strength', c.str), fact('Dexterity', c.dex), fact('Intelligence', c.int), fact(_('Pasif'), points ? `${points.points} + ${points.ascPoints}` : pack.build.nodes.length)),
      hands.length ? el('div', { className: 'wb-hands' }, ...hands.map(cell)) : note(_('Kodda silah yok.')), el('div', { className: 'wb-doll' }, ...rest.map(cell)),
      extras.length ? fold(_('Jewel, flask ve charm ({0})', extras.length), false, el('div', { className: 'wb-doll' }, ...extras.map(e => cell(e.key)))) : null,
      el('h3', { textContent: _('Skill grupları') }), out ? el('div', { className: 'dc-lead' }, el('small', { textContent: out.source.state === 'open' ? _('Ana hasar adayları (kesin değil)') : _('Ana hasar') }), el('b', { lang: 'en', textContent: mains().map(c => c.name).join(', ') || _('Bilinmiyor') })) : null,
      el('div', { className: 'wb-minis' }, ...allSkills(pack).flatMap(k => { const r = out?.roles.find(x => x.gem === k.gem && !x.host), lead = r?.roles.some(x => ['main', 'candidate'].includes(x.key));
        const mini = (gem, title, sub, on, inner) => el('button', { type: 'button', className: 'wb-mini' + (on ? ' lead' : '') + (inner ? ' dc-inner' : ''), ariaPressed: String(sel?.kind === 'skill' && sel.id === (out?.roles.find(x => x.gem === gem && Boolean(x.host) === Boolean(inner))?.name || title)), onclick: () => inspect({ kind: 'skill', id: out?.roles.find(x => x.gem === gem && Boolean(x.host) === Boolean(inner))?.name || title }) }, icon(byId.get(gem)?.icon), el('span', {}, el('b', { lang: 'en', textContent: inner ? K.gemName(gem) : title }), el('small', { textContent: sub })));
        return [mini(k.gem, r?.name || K.gemName(k.gem), [jobs(r), r?.by ? _('Veren: {0}', r.by) : '', k.supports.length ? _('{0} support', k.supports.length) : ''].filter(Boolean).join(' · '), lead),
          ...(k.inside || []).map(i => { const x = out?.roles.find(y => y.gem === i.gem && y.host && y.host === r?.name); return mini(i.gem, x?.name || K.gemName(i.gem), _('{0} kullanır', K.gemName(k.gem)) + (x ? ' · ' + jobs(x) : ''), x?.roles.some(y => ['main', 'candidate'].includes(y.key)), true); })]; })),
      pack.unknown.length ? fold(_('Kodda bulunmayan ya da okunamayan ({0})', pack.unknown.length), false, el('ul', { className: 'dc-list' }, ...pack.unknown.map(u => el('li', { textContent: MISS()[u.code]?.(u.args) || u.code })))) : null);
  }

  /* ---------- orta: sekmeler ---------- */
  function paintTab() {
    if (!shell) return;
    if (!out) return put(shell.body, busy ? el('div', { className: 'dc-wait', role: 'status' }, el('b', { textContent: _('Build çözümleniyor…') }), note(_('Her eşya tek tek çıkarılıp build yeniden okunuyor: neyin neye bağlı olduğu böyle bulunuyor.'))) : el('div', { className: 'dc-wait' }, el('p', { className: 'bad', textContent: failed }), button(_('Tekrar dene'), analyse, 'wb-btn gold')));
    const draw = { over: overTab, dna: dnaTab, mech: mechTab, gear: gearTab, skills: skillsTab, tree: treeTab, damage: damageTab, guard: guardTab, config: configTab, loop: loopTab, if: ifTab }[tab];
    put(shell.body, failed ? el('p', { className: 'bad', textContent: failed }) : null, ...draw());
  }
  const VERSION = v => (v.code === 'tree' ? _('Bu build ağacın {0} sürümüyle yapılmış, bizdeki veri {1}. Bazı node ve satırlar değişmiş olabilir.', ...v.args) : _('{0}: koddaki şu satır güncel verimizde yok, eski sürümden kalmış olabilir: {1}', ...v.args));

  const candidate = c => el('div', { className: 'dc-cand' + (c.close ? ' close' : '') }, el('b', { lang: 'en', textContent: c.name }), el('small', { textContent: c.ownerName }), el('ul', { className: 'dc-list' }, ...c.reasons.map(x => el('li', { textContent: x })), ...c.against.map(x => el('li', { className: 'minus', textContent: x }))));
  function sourceBox() {
    const s = out.source, near = mains(), rest = s.candidates.filter(c => !near.includes(c));
    return el('section', { className: 'dc-learn' }, el('h2', { textContent: s.state === 'open' ? _('Ana hasar kaynağı: kesin değil') : _('Ana hasar kaynağı') }), el('p', { textContent: s.reason }), near.length ? el('div', { className: 'dc-cands' }, ...near.map(candidate)) : null, rest.length ? fold(_('Hasar veren öbür skill\'ler ({0})', rest.length), false, el('div', { className: 'dc-cands' }, ...rest.map(candidate))) : null);
  }
  function teachRow(x) {
    const lines = rows => rows.map(r => el('div', { className: 'dc-src' }, r.by === x.name ? null : el('small', { lang: 'en', textContent: r.by }), line(r.line), r.why ? el('p', { className: 'wb-note' }, ...rich(r.why)) : null));
    const ask2 = (q, ...a) => { const has = a.filter(Boolean); return has.length ? el('div', {}, el('dt', { textContent: q }), el('dd', {}, ...has)) : null; }, say = text => (text ? el('p', {}, ...rich(text)) : null), names = rows => (rows.length ? el('p', { textContent: rows.join(', ') }) : null);
    return el('details', { className: 'dc-q' }, el('summary', {}, el('b', { lang: 'en', textContent: x.name })), el('dl', { className: 'dc-teach' }, ask2(_('Neden kullanılıyor?'), say(x.why)), ask2(_('Yerine ne kullanılabilir?'), say(x.swap), x.kind === 'item' && pack.build.slots[x.key] ? button(_('Alternatif bul'), () => alternatives(x.key), 'wb-btn small') : null),
      ask2(_('Hangi özelliği vazgeçilmez?'), names(x.must) || (x.invest.length && x.kind === 'item' ? el('div', {}, note(_('Yalnız ondan gelen bir mekanik yok; bu build için en değerli satırı:')), line(x.invest[0].line)) : null)), ask2(_('Hangi mekaniklerle birleşiyor?'), names(x.with)), ask2(_('Hangi modlara yatırım yapılmalı?'), ...lines(x.invest)), ask2(_('Hangi yatırımlar boşa gidebilir?'), ...lines(x.waste))));
  }
  function overTab() {
    const learn = out.learn.slice(0, learnAll ? 99 : 4), easy = mode === 'easy', bad = [...out.notes, ...out.warnings].filter(n => ['block', 'risk'].includes(n.level)), steps = out.loop?.chain || [];
    // Başlangıç: zincir, öncelikli riskler ve sıradaki adım. Uzman: sayılar, Configuration ve kanıt dağılımı.
    const next = () => box(_('Şimdi ne yapabilirsin?'), el('div', { className: 'wb-row' }, button(_('Bir parçayı çıkarıp sonucunu gör'), () => show('if')), button(_('Eşyaları tek tek öğren'), () => show('gear')), button(_('Nasıl oynanıyor?'), () => show('loop')), button(_('Kendi kopyanı atölyede değiştir'), sendDialog, 'wb-btn gold')));
    const chainBox = steps.length > 1 ? el('section', { className: 'dc-mainchain' }, el('h2', { textContent: _('Ana zincir') }), el('p', {}, ...steps.flatMap((s, i) => [i ? el('i', { textContent: s.joined ? '→' : '·', ariaHidden: 'true' }) : null, el('b', { textContent: s.name })]).filter(Boolean)), button(_('Grafikte gör'), () => { filter = 'main'; show('mech'); }, 'wb-btn small')) : null;
    const deep = () => { const confs = {}; for (const m of out.mechanics) confs[m.conf] = (confs[m.conf] || 0) + 1; return box(_('Bu çözümlemenin dayanağı'), el('div', { className: 'ds-legend' }, ...Object.entries(confs).filter(([k]) => TRUST()[k]).map(([k, n]) => el('span', {}, trust(k), ` ${n}`))), el('div', { className: 'wb-row' }, button(_('Hasar bileşenleri'), () => show('damage'), 'wb-btn small'), button(_('Configuration ({0})', out.config.length), () => show('config'), 'wb-btn small'), button(_('Build DNA'), () => show('dna'), 'wb-btn small'))); };
    return [...(out.gates || []).map(g => K.gate(g, true)), chainBox, easy && bad.length ? box(_('Önce bunlara dikkat et'), el('ul', { className: 'wb-notes' }, ...bad.slice(0, 3).map(K.notice))) : null, easy ? null : pobNumbers('damage'), easy ? null : deep(), el('div', { className: 'dc-story' }, el('h2', { textContent: _('Bu build nasıl çalışıyor?') }), ...out.story.map(s => el('div', { className: 'dc-say t-' + s.conf }, el('p', {}, ...rich(s.text)), proof(s.line, s.conf)))),
      out.versions.length ? el('ul', { className: 'dc-list warn' }, ...out.versions.map(v => el('li', { textContent: VERSION(v) }))) : null,
      sourceBox(),
      easy ? next() : null,
      learn.length ? el('section', { className: 'dc-learn' }, el('h2', { textContent: _('Bu build\'den öğren') }), ...learn.map(q => el('details', { className: 'dc-q' }, el('summary', { textContent: q.q }), el('p', {}, ...rich(q.a)), proof(q.line, q.conf),
        q.event ? el('a', { href: L('/mekanik') + '?event=' + encodeURIComponent(q.event), textContent: _('Bu mekaniğin sayfası ve onu kullanan öbür parçalar') }) : null)), out.learn.length > 4 ? button(learnAll ? _('Daha az soru') : _('Bütün sorular ({0})', out.learn.length), () => { learnAll = !learnAll; paintTab(); }, 'wb-btn small') : null) : null,
      out.teach.length ? el('section', { className: 'dc-learn' }, el('h2', { textContent: _('Kendi build\'ini yaparken: parça parça') }), note(_('Cevaplar bu build\'in kendi satırlarından çıkar; bir parçayı değiştirmeden önce buna bak.')), ...list(out.teach, teachRow, 8)) : null,
      pack.notes ? fold(_('Build\'i yapanın notları'), false, el('p', { className: 'dc-notes', textContent: pack.notes })) : null,
      note(_('Açıklamalar oyun metinlerinden kurallarla çıkarılır; oyunda denenmedi. DPS, dayanıklılık puanı ya da "en iyi" iddiası yoktur.'))];
  }
  const dnaTab = () => [note(_('Build\'in kimliği. Bir build birden çok türe girebilir; bulamadığımız başlığı yazmayız.')), el('div', { className: 'dc-dna' }, ...out.dna.map(d => el('section', { className: 'dc-gene' }, el('h3', { textContent: d.name }), ...d.values.map(v => el('div', {}, el('p', {}, ...rich(v.text)), proof(v.line, v.conf))))))];

  /* mekanik grafiği: atölyenin çizimi; süzgeçler buradaki kanıtlı mekaniklerden bağ ekler */
  const FILTERS = () => [['main', _('Ana mekanizma')], ['damage', _('Hasar')], ['guard', _('Savunma')], ['resource', _('Kaynak')], ['trigger', _('Tetikleme')], ['equip', _('Eşya bağımlılıkları')], ['conditional', _('Koşullu bağlar')], ['all', _('Hepsi')]];
  const filterOf = () => filter;
  // Denemede çıkan parçalar ve onlarla birlikte giden mekanikler: grafikte kırmızı kesik çizilir.
  const lostNames = () => new Set(diff?.heads ? [...changes.flatMap(x => [x.was, x.type === 'skill' && K.gemName(x.gem), x.type === 'inner' && K.gemName(x.sub), x.type === 'support' && K.gemName(x.from)]), ...[...diff.heads.direct, ...diff.heads.chain].map(m => m.name)].filter(Boolean) : []);
  const KINDS = { damage: ['scale', 'convert', 'gain', 'ailment'], guard: ['guard', 'immune', 'law'], resource: ['sustain', 'resource'], trigger: ['trigger'], equip: ['equip', 'keystone', 'grant'] };
  function graphOf(filter = filterOf()) {
    const known = new Map(out.graph.nodes.map(n => [n.id, n])), edges = [], cls = { scale: 'direct', convert: 'direct', gain: 'direct', ailment: 'direct', guard: 'direct', sustain: 'resource', resource: 'resource', trigger: 'trigger', equip: 'direct', keystone: 'direct', grant: 'direct', immune: 'direct', law: 'direct' };
    const skillOf = id => out.skills.find(s => s.name === id), add = (id, kind) => { if (!known.has(id)) { const item = out.items.find(i => i.name === id), skill = !item && skillOf(id), node = !item && !skill && out.passives.nodes.find(n => n.name === id); known.set(id, { id, name: id, kind: node ? (tree?.nodes[node.id]?.a ? 'ascendancy' : 'passive') : item ? 'unique' : skill ? (skill.use === 'triggered' ? 'triggered' : 'skill') : kind, card: item?.card || (skill ? { id: skill.id, img: skill.img } : undefined), state: 'have' }); } return id; };
    if (filter !== 'guard') edges.push(...out.graph.edges.filter(e => filter === 'all' || (filter === 'main' ? !e.deep : filter === 'damage' ? e.cls === 'direct' : filter === 'equip' ? out.items.some(i => i.name === e.from) && out.items.some(i => i.name === e.to) : e.cls === filter)));
    const minions = out.mechanics.find(m => m.key === 'scale:minion'), army = mains().filter(c => c.owner === 'minion').map(c => c.name);
    const link = (from, to, m) => { if (from !== to && !edges.some(e => e.from === from && e.to === to)) edges.push({ tie: { convert: 'convert', ailment: 'make', sustain: 'make', resource: 'make', trigger: 'trigger', equip: 'need', scale: 'boost', gain: 'boost' }[m.kind] || 'give', from: add(from, 'unique'), to: add(to, 'event'), cls: m.conf === 'conditional' ? 'conditional' : cls[m.kind], why: m.text, line: m.line, when: [], conf: { conditional: 'possible', unknown: 'verify' }[m.conf] || m.conf, trust: m.conf, clash: '' }); };
    if (minions && army.length && ['main', 'damage', 'all'].includes(filter)) { for (const by of minions.by.filter(n => out.items.some(i => i.name === n)).slice(0, 6)) link(by, minions.name, minions); for (const name of army) link(minions.name, name, minions); }
    if (filter !== 'guard') for (const m of out.mechanics.filter(m => m.kind === 'trigger' && m.name.includes(' → ') && ['main', 'trigger', 'all'].includes(filter))) { const [from, to] = m.name.split(' → '), inner = `${to} (${from})`; link(from, skillOf(inner) ? inner : to, m); }
    if (KINDS[filter]) for (const m of out.mechanics.filter(m => KINDS[filter].includes(m.kind) && m !== minions && !m.name.includes(' → '))) for (const by of m.by) {
      const to = m.kind === 'equip' ? m.name.split(' + ')[1] : m.name;
      link(by, to, m);
    }
    const used = new Set(edges.flatMap(e => [e.from, e.to]));
    return { edges, nodes: [...used].map(id => known.get(id)) };
  }
  // Mekanik mekanik altı cevap: kim sağlıyor, kim kullanıyor, hangi koşulda, neyi güçlendiriyor, neye bağlı, kaldırılırsa ne gider.
  function facts() {
    const kinds = { main: ['scale', 'convert', 'gain', 'trigger', 'keystone', 'law', 'immune', 'equip', 'grant'], conditional: null, all: null }[filter] ?? KINDS[filter], seen = new Set();
    const rows = out.mechanics.filter(m => m.kind !== 'support' && (kinds ? kinds.includes(m.kind) : filter === 'all' || !m.steady)).filter(m => { const id = m.name + '|' + m.by.join(); return seen.has(id) ? false : seen.add(id); });
    const ask2 = (q, a) => (a ? el('div', {}, el('dt', { textContent: q }), el('dd', {}, ...rich(a))) : null);
    return rows.length ? el('section', { className: 'dc-learn' }, el('h2', { textContent: _('Mekanik mekanik') }), ...list(rows, m => el('details', { className: 'dc-q' }, el('summary', {}, el('b', { textContent: m.name }), m.ownerName ? el('small', { textContent: ' · ' + m.ownerName }) : null), el('dl', { className: 'dc-teach' }, ask2(_('Kim sağlıyor?'), m.by.join(', ')), ask2(_('Kim kullanıyor?'), m.users.join(', ')),
      ask2(_('Hangi koşulda?'), m.when || (m.steady ? _('Metninde koşul yok.') : _('Koşullu ya da kesinleşmiyor; satırını oku.'))), ask2(_('Neyi güçlendiriyor?'), m.boosts), ask2(_('Neye bağımlı?'), m.needs.join(', ')), ask2(_('Kaldırılırsa ne kaybolur?'), m.lost.length ? m.lost.join(', ') : m.spare ? _('Hiçbiri tek başına vazgeçilmez: biri çıksa öbürü vermeye devam eder.') : _('Yalnız kendisi; ona bağlı başka bir mekanik bulamadık.'))), proof(m.line, m.conf)), 8)) : null;
  }
  function mechTab() {
    if (filter === 'main' && !graphOf().edges.length) filter = 'all';
    const whole = graphOf(), gone = showGone ? lostNames() : new Set();
    // Okunabilirlik: denemede yalnız kaybolanın çevresi; kalabalık grafikte support bağları istenince açılır.
    const near = whole.edges.filter(e => gone.has(e.from) || gone.has(e.to)), ofSupport = e => out.supports.some(s => s.name === e.from) && e.cls !== 'conflict', many = whole.nodes.length > 26 ? whole.edges.filter(ofSupport).length : 0;
    const kept = near.length ? near : many && !showSupports ? whole.edges.filter(e => !ofSupport(e)) : whole.edges, used = new Set(kept.flatMap(e => [e.from, e.to]));
    const g = kept.length ? { edges: kept, nodes: whole.nodes.filter(n => used.has(n.id)) } : whole, side = el('div', { className: 'wb-proof', role: 'status' });
    const chips = el('div', { className: 'wb-chips' }, ...FILTERS().map(([key, text]) => button(text, () => { filter = key; picked = ''; paintTab(); }, 'wb-chip' + (filter === key ? ' on' : ''), { ariaPressed: String(filter === key) })));
    if (!g.edges.length) return [chips, note(_('Bu süzgeçte gösterilecek kanıtlı bir bağ yok.')), facts()];
    const wrap = el('dialog', { className: 'wb-mech', open: true, ariaLabel: _('Mekanik ilişki grafiği') });
    let fresh = false;
    const pick = id => {
      picked = id;
      art.mark(id);
      const link = g.edges.find(e => e.from + '>' + e.to === id), item0 = out.items.find(i => i.name === id), role0 = out.roles.find(r => r.name === id), sup0 = out.supports.find(s => s.name === id);
      if (fresh && id) inspect(link ? { kind: 'edge', id, edge: link } : item0 ? { kind: 'item', id: item0.key } : role0 ? { kind: 'skill', id } : sup0 ? { kind: 'support', id, on: sup0.skill } : { kind: 'mech', id }, false);
      const edge = g.edges.find(e => e.from + '>' + e.to === id), node = !edge && g.nodes.find(n => n.id === id);
      const from = node && g.edges.filter(e => e.from === id), into = node && g.edges.filter(e => e.to === id), go = e => button(e.from === id ? '→ ' + e.to : '← ' + e.from, () => pick(e.from + '>' + e.to), 'wb-link e-' + e.cls), item = node && out.items.find(i => i.name === id);
      put(side, ...(edge ? [trust(edge.trust || 'rule'), ...K.edgeProof(edge)] : node ? [el('div', { className: 'wb-itemhead' }, node.card ? icon(node.card.img) : null, el('div', {}, el('h3', { lang: 'en', textContent: node.name }))), item ? el('p', {}, ...rich(item.role)) : null, into.length ? el('div', {}, el('small', { textContent: _('Bunu besleyenler') }), ...into.map(go)) : null, from.length ? el('div', {}, el('small', { textContent: _('Bunun beslediği') }), ...from.map(go)) : null,
        item ? button(_('Bu eşya neden burada?'), () => { if (wrap.matches(':modal')) wrap.close(); openItem = item.key; show('gear'); }, 'wb-btn small') : null] : [note(_('Bir kutuya ya da okun ortasındaki yuvarlağa dokun: neden, hangi koşulda, hangi oyun metnine göre bağlı olduğunu görürsün.'))]));
    };
    const art = K.drawGraph(g.nodes, g.edges, (kind, value) => pick(kind === 'node' ? value.id : value.from + '>' + value.to), showGone ? lostNames() : undefined);
    pick(picked);
    fresh = true;
    const full = button('⛶ ' + _('Tam ekran'), () => { if (wrap.matches(':modal')) return wrap.close(); wrap.removeAttribute('open'); wrap.showModal(); full.textContent = '✕ ' + _('Tam ekrandan çık'); requestAnimationFrame(art.fit); }, 'wb-chip');
    wrap.addEventListener('close', () => { if (!wrap.isConnected) return; wrap.setAttribute('open', ''); full.textContent = '⛶ ' + _('Tam ekran'); requestAnimationFrame(art.fit); });
    wrap.append(el('div', { className: 'wb-row' }, chips, el('span', { className: 'grow' }), many && !near.length ? button(showSupports ? _('Support bağlarını gizle') : _('Support bağlarını göster ({0})', many), () => { showSupports = !showSupports; paintTab(); }, 'wb-chip' + (showSupports ? ' on' : ''), { ariaPressed: String(showSupports) }) : '', full), el('div', { className: 'wb-graphrow' }, art.node, side), art.legend,
      fold(_('Bağlantı listesi ({0})', g.edges.length), false, el('div', { className: 'wb-links' }, ...g.edges.map(e => button(`${e.from} → ${e.to}`, () => pick(e.from + '>' + e.to), 'wb-link e-' + e.cls)))));
    const cut = changes.length && diff?.heads ? el('label', { className: 'wb-tick' }, el('input', { type: 'checkbox', checked: showGone, onchange: e => { showGone = e.target.checked; paintTab(); } }), _('Denemede kaybolan bağları göster')) : null;
    return [cut, wrap, facts(), note(_('Ortak etiket bağ sayılmaz. Bağlar oyun metninden kurallarla çıkarılır; hiçbiri oyunda tek tek denenmedi.'))];
  }

  /* "Bu eşya neden burada?" */
  function gearTab() {
    const rows = out.items, one = itemRow(openItem) || rows[0];
    const belt = pack.extras.filter(e => ['flask', 'charm'].includes(e.kind));
    const extra = belt.find(e => e.key === openItem);
    if (!one) return [note(_('Kodda eşya yok.'))];
    const bar = el('div', { className: 'dc-pickbar' }, ...rows.map(i => el('button', { type: 'button', className: 'wb-mini' + (!extra && i === one ? ' on' : ''), onclick: () => { openItem = i.key; sel = { kind: 'item', id: i.key }; paintTab(); paintLeft(); paintRight(); } }, icon(K.imageOf(raw(i.key))), el('span', {}, el('b', { lang: 'en', textContent: i.name }), chip(i.classes[0])))), ...belt.map(e => el('button', { type: 'button', className: 'wb-mini' + (extra === e ? ' on' : ''), onclick: () => { openItem = e.key; paintTab(); } }, icon(K.imageOf(e)), el('span', {}, el('b', { lang: 'en', textContent: e.name || e.base }), el('small', { textContent: label(e.key) })))));
    return [bar, extra ? el('section', { className: 'dc-item' }, el('h2', { lang: 'en', textContent: extra.name || extra.base }), note(_('Flask ve charm sürekli açık değildir; bu yüzden zincirlere katılmaz. Satırları:')), ...extra.lines.map(x => K.nodeLine(x))) : itemCard(one), LevelGear.box({ post: K.post, payload: () => D.payload(X.full(edited()), SITE_LANG), image: K.imageOf })];
  }
  function itemCard(i) {
    const item = raw(i.key), meta = pack.meta?.[i.key] || {}, groups = [['works', _('Bu build\'de çalışan satırlar')], ['conditional', _('Koşula bağlı satırlar')], ['cost', _('Olumsuz satırlar')], ['idle', _('Bu build\'de etkisiz')], ['unread', _('Okuyamadıklarımız')]];
    const facts = [label(i.key), i.base !== i.name ? i.base : '', meta.quality ? _('Quality %{0}', meta.quality) : '', meta.corrupted ? 'Corrupted' : '', meta.mirrored ? 'Mirrored' : '', meta.runes?.length ? _('Rune: {0}', meta.runes.join(', ')) : ''].filter(Boolean);
    const lost = (title, rows, hint) => (rows.length ? el('div', { className: 'dc-side' }, el('h3', { textContent: title }), hint ? note(hint) : null, ...list(rows, m => el('div', { className: 'dc-mech' }, el('b', { textContent: m.name }), el('p', { className: 'wb-note' }, ...rich(m.text)), proof(m.line, m.conf)), 4)) : null);
    return el('section', { className: 'dc-item' }, el('header', {}, icon(K.imageOf(item), 'wb-art'), el('div', {}, el('small', { textContent: facts.join(' · ') }), el('h2', { lang: 'en', textContent: i.name }), el('div', { className: 'wb-chips' }, ...i.classes.map(chip)))),
      el('div', { className: 'dc-role' }, el('small', { textContent: _('Bu eşya neden burada?') }), el('p', {}, ...rich(i.role))),
      i.fell ? el('p', { className: 'wb-note warn', textContent: _('Çıkarırsan {0} da takılamaz olur.', i.fell) }) : null, i.supports.length ? el('p', { className: 'wb-note' }, el('b', { textContent: _('Buna dayananlar: ') }), i.supports.join(', ')) : null, i.needs.length ? el('p', { className: 'wb-note' }, el('b', { textContent: _('Kendisi şunlara dayanıyor: ') }), i.needs.join(', ')) : null,
      el('p', { className: 'wb-note' }, el('b', { textContent: _('Değiştirilebilir mi? ') }), i.replace),
      el('div', { className: 'wb-row' }, button(_('Çıkarırsam ne olur?'), () => attempt(pack.build.slots[i.key] ? { type: 'slot', slot: i.key, was: i.name } : { type: 'extra', key: i.key, was: i.name })), pack.build.slots[i.key] ? button(_('Alternatif bul'), () => alternatives(i.key), 'wb-btn gold') : null, i.card ? button(_('Eşya sayfası'), () => navigate('/esyalar?ara=' + encodeURIComponent(i.name)), 'wb-btn') : null),
      i.drift.length ? el('p', { className: 'wb-note warn', textContent: _('Şu satırlar güncel verimizde yok, eski sürümden kalmış olabilir: {0}', i.drift.join(' · ')) }) : null,
      el('div', { className: 'dc-itemgrid' }, el('div', {}, el('h3', { textContent: _('Satır satır: bu build açısından ne işe yarıyor?') }), ...groups.map(([key, title]) => { const rows = i.lines.filter(l => l.state === key); return rows.length ? el('div', { className: 'dc-lines l-' + key }, el('h4', { textContent: title }), ...rows.map(l => el('div', {}, line(l.line), el('p', { className: 'wb-note' }, el('b', { textContent: l.name + ': ' }), ...rich(l.why)), l.tags.length ? el('small', { className: 'expert', textContent: l.tags.join(', ') }) : null))) : null; })),
        el('div', {}, lost(_('Çıkarınca kaybolanlar'), i.lost, _('Eşyayı çıkarıp build\'i yeniden okuyarak bulundu.')), lost(_('Başkası da veriyor'), i.spare, _('Bu eşya çıksa da kalır.')), !i.lost.length ? note(_('Çıkarınca hiçbir mekanik kaybolmuyor; yalnız sayılar değişir.')) : null)));
  }
  async function alternatives(slot) {
    const host = el('div', { className: 'dc-alts' }, note(_('Aynı yuvaya giren unique\'ler tek tek denenip aynı işi görüp görmediğine bakılıyor…')));
    const win = dialog(_('Alternatifler: {0}', raw(slot).name || raw(slot).base), 'dc', host);
    let got = null;
    const { lang: _unused, ...build } = body(pack);
    try { got = await ask({ op: 'alternatives', slot, build, lang: SITE_LANG }); } catch { return put(host, note(_('Alternatifler alınamadı, tekrar dene.'))); }
    const names = rows => rows.map(r => r.name).join(', ');
    const cardOf = r => el('article', { className: 'dc-alt' }, el('header', {}, icon(r.card.img, 'wb-art'), el('div', {}, game(r.name), trust(r.state), el('small', { textContent: !got.jobs.length ? _('Aynı türden satırlar') : r.whole ? _('Aynı mekanikleri korur') : _('Kısmi alternatif') }))),
      r.gate && !['ok', 'cond'].includes(r.gate.status) ? K.gate(r.gate) : null, r.same.length ? el('p', {}, el('b', { textContent: _('Ortak satırları: ') }), r.same.join(', ')) : null,
      r.kept.length ? el('p', { className: 'wb-diff good' }, el('b', { textContent: _('Kalan: ') }), names(r.kept)) : null, r.lost.length ? el('p', { className: 'wb-diff bad' }, el('b', { textContent: _('Kaybolan: ') }), names(r.lost)) : null, r.gained.length ? el('p', { className: 'wb-diff need' }, el('b', { textContent: _('Yeni: ') }), names(r.gained)) : null,
      r.change ? el('p', { className: 'wb-note bad', textContent: r.change }) : null, el('p', { className: 'wb-note' + (r.tooHigh || r.short.length ? ' warn' : ''), textContent: [r.level ? _('Gereken seviye: {0}', r.level) : '', r.short.length ? _('Yetmeyen nitelik: {0}', r.short.join(', ')) : ''].filter(Boolean).join(' · ') }),
      r.cost.length ? fold(_('Dezavantajı'), false, ...r.cost.map(line)) : null, r.idle.length ? fold(_('Bu build\'de etkisiz satırları'), false, ...r.idle.map(line)) : null, button(_('Dene'), () => { win.close(); attempt({ type: 'slot', slot, item: { name: r.name }, was: raw(slot).name || raw(slot).base }); }, 'wb-btn small gold'));
    put(host, got.jobs.length ? el('p', {}, el('b', { textContent: _('Bu eşyanın işi: ') }), names(got.jobs)) : note(_('Bu eşya yalnız sayı veriyor; kaybolan bir mekanik yok. Aynı satırları taşıyan herhangi bir rare eşya yerine geçebilir.')), got.full ? null : el('p', { className: 'wb-note warn', textContent: _('Bütün işini tek başına gören başka bir unique bulamadık.') }),
      got.tree.length ? el('div', { className: 'dc-side' }, el('h3', { textContent: _('Pasif ağaçtan da alınabilir') }), ...got.tree.map(n => el('div', { className: 'wb-idea' }, K.nodeIcon(n.node), el('div', {}, game(n.name), line(n.line), note(n.cost ? _('Şu anki ağacından {0} puan uzakta.', n.cost) : _('Uzaklığı hesaplanamadı.')))))) : null,
      el('h3', { textContent: _('Mekanik alternatifler') }), got.rows.length ? el('div', { className: 'dc-altgrid' }, ...got.rows.map(cardOf)) : note(_('Aynı temel işi gören bir unique yok.')), got.base ? el('p', {}, ...rich(_('{0} veren satır eşyanın tabanından geliyor: başka bir {1} de aynı mekaniği verir.', got.base.gives.join(', '), got.base.name))) : null,
      el('h3', { textContent: _('Ekonomik alternatif') }), note(_('Fiyat kaynağımız yok; hangisinin ucuz olduğunu söyleyemeyiz. Ticaret sitesinden bakabilirsin.')));
  }

  /* skill'ler ve support'lar */
  function skillsTab() {
    const order = [...out.roles.filter(r => !r.host)].flatMap(r => [r, ...out.roles.filter(x => x.host === r.name)]);
    return [note(_('Uyumlu olmak verimli olmak değildir: önce takılabiliyor mu, sonra bu build\'in son hasarında gerçekten işliyor mu bakılır.')), el('div', { className: 'wb-row' }, LevelSkill.jump()), ...order.map(r => {
      const row = out.skills.find(s => s.name === r.name), parent = r.host ? hostOf(r) : null, mine = parent || allSkills(pack).find(k => k.gem === r.gem), self = parent ? parent.inside.find(i => i.gem === r.gem) : mine, sups = out.supports.filter(s => s.skill === r.name), hold = parent ? parent.gem : r.gem;
      const facts2 = [r.host ? _('{0} kullanır; sen basmazsın', r.host) : row?.type, r.by ? _('Veren: {0}', r.by) : '', self?.level ? _('Gem Sv {0}', self.level) : '', self?.quality ? _('Quality %{0}', self.quality) : '', mine?.hand ? _('Yalnız {0}. silah seti', mine.hand) : '', mine?.full ? 'Full DPS' : ''].filter(Boolean).join(' · ');
      return Object.assign(el('section', { className: 'dc-skill' + (r.host ? ' dc-inner' : '') }, el('header', {}, icon(row?.img || byId.get(r.gem)?.icon, 'wb-gem'), el('div', {}, game(r.name), el('small', { textContent: facts2 }), row?.types?.length ? types(row.types) : null), mine ? button(_('Bu skill olmasa?'), () => attempt(parent ? { type: 'inner', gem: parent.gem, sub: r.gem } : { type: 'skill', gem: r.gem }), 'wb-btn small') : null),
        el('div', { className: 'dc-jobs' }, ...r.roles.map(x => el('div', {}, el('b', { className: 'dc-job j-' + x.key, textContent: x.name }), el('span', {}, ...rich(x.why))))),
        ...sups.map(s => el('details', { className: 'dc-sup f-' + s.state }, el('summary', {}, icon(byId.get(s.gem)?.icon || s.img), el('span', {}, game(s.name), el('small', { textContent: FIT()[s.state] + (s.recommended ? ' · ' + _('oyun da öneriyor') : '') }))),
          el('dl', {}, el('dt', { textContent: _('Ne yapıyor') }), el('dd', {}, ...rich(s.gives)), s.why ? el('dt', { textContent: _('Bu skill\'de') }) : null, s.why ? el('dd', {}, ...rich(s.why)) : null, s.converted ? el('dt', { textContent: _('Dönüşümden sonra çalışıyor mu') }) : null, s.converted ? el('dd', { textContent: s.converted }) : null),
          s.cost.length ? el('div', { className: 'dc-lines l-cost' }, el('h4', { textContent: _('Bedeli') }), ...s.cost.map(line)) : null, s.text ? el('div', { className: 'wb-source' }, el('small', { textContent: _('Oyundaki açıklaması') }), line(s.text), ...s.lines.map(line)) : null, mine ? button(_('Bu support olmasa?'), () => attempt({ type: 'support', gem: hold, from: s.gem }), 'wb-btn small') : null)),
        mine && !sups.length ? note(parent ? _('Gruptaki support\'lardan hiçbiri buna işlemiyor.') : mine.inside?.length ? _('Support\'lar içindeki skill\'lere işliyor; aşağıda.') : _('Support takılı değil.')) : null), { key: r.name });
    }), LevelSkill.box({ post: K.post, payload: () => D.payload(X.full(edited()), SITE_LANG) })];
  }

  /* pasif ağaç */
  function treeTab() {
    const cls = tree.classes.find(c => c.name === pack.build.char.cls), rows = out.passives.nodes, by = new Map(rows.map(r => [r.id, r]));
    if (!cls) return [note(_('Sınıf bilinmediği için ağaç çizilemiyor.'))];
    if (!rows.length) return [note(_('Kodda pasif node yok.'))];
    if (!map) {
      const mineAsc = ascOf(pack.build) || null, stats = id => Planner.statsOf(tree, cls, mineAsc, id);
      map = MiniTree.create(tree, cls, mineAsc, { picks: () => ({ picks: pack.attrs, skills: new Set(allSkills(pack).map(s => byId.get(s.gem)?.name)) }), stats, insetPick: true, tooltip: id => [el('b', { textContent: tree.nodes[id].n }), ...stats(id).map(s => el('span', { textContent: s }))], onPick: id => { nodePick = id; map.mark(id); inspect({ kind: 'node', id }, false); shell.body.querySelector('.wb-nodeinfo')?.dispatchEvent(new Event('pick')); } });
      map.set(pack.build.nodes);
    }
    const shown = group ? rows.filter(r => r.group === group) : rows.filter(r => r.type === 'keystone' || r.type === 'notable'), info = el('div', { className: 'wb-nodeinfo' });
    map.highlight(group ? shown.map(r => r.id) : []);
    const second = new Set(pack.sets?.[1] || []), first = new Set(pack.sets?.[0] || []);
    const paintInfo = () => {
      const n = tree.nodes[nodePick], r = by.get(nodePick);
      if (!n) return put(info, note(_('Haritada ya da listede bir node\'a dokun: neden alınmış olabileceğini görürsün.')));
      put(info, el('div', { className: 'wb-idea' }, K.nodeIcon(nodePick, 40), el('div', {}, game(n.n), ...(r ? r.lines.map(line) : Planner.statsOf(tree, cls, ascOf(pack.build) || null, nodePick).map(K.nodeLine)), r ? el('p', {}, el('b', { textContent: _('Neden alınmış olabilir? ') }), ...rich(r.why)) : note(_('Bu build\'de alınmamış.')), second.has(nodePick) ? note(_('Yalnız 2. silah setinde açık.')) : first.has(nodePick) ? note(_('Yalnız 1. silah setinde açık.')) : null),
        ['classStart', 'ascStart'].includes(n.t) ? null : button(r ? _('Bu node olmasa?') : _('Bu node alınsa?'), () => attempt({ type: 'node', id: nodePick }), 'wb-btn small')));
    };
    info.addEventListener('pick', paintInfo);
    paintInfo();
    const p = out.passives, stones = el('div', {}), lost = pack.unknown.find(u => u.code === 'tree');
    BenchStones.report({ payload: () => D.payload(X.full(pack), SITE_LANG), build: () => ({}), post: K.post }, stones, { sets: pack.sets, lost: lost && lost.args });
    return [stones, el('p', {}, el('b', { textContent: _('{0} pasif, {1} ascendancy puanı', p.points, p.ascPoints) })), p.loose.length ? el('p', { className: 'wb-note warn', textContent: _('{0} node başlangıca bağlı görünmüyor: bir jewel ya da eşya sayesinde alınmış olabilir, ya da kod eksiktir.', p.loose.length) }) : null,
      el('div', { className: 'wb-chips' }, ...p.groups.map(g => button(`${g.name} (${g.count})`, () => { group = group === g.key ? '' : g.key; paintTab(); }, 'wb-chip' + (group === g.key ? ' on' : ''), { ariaPressed: String(group === g.key) }))),
      el('div', { className: 'wb-treegrid' }, el('div', {}, map.node, map.choices, info), el('div', { className: 'dc-nodes' }, el('h3', { textContent: group ? p.groups.find(g => g.key === group).name : _('Keystone ve notable\'lar') }), ...shown.map(r => el('button', { type: 'button', className: 'wb-mini', onclick: () => { nodePick = r.id; map.mark(r.id); paintInfo(); inspect({ kind: 'node', id: r.id }, false); } }, K.nodeIcon(r.id), el('span', {}, el('b', { lang: 'en', textContent: r.name }), el('small', { textContent: r.why })))))),
      note(_('Kod node\'ların hangi sırayla alındığını taşımaz; seviye atlama sırası söylemiyoruz.'))];
  }

  /* hasar, savunma, kaynak */
  const source = r => el('div', { className: 'dc-src' }, el('small', { lang: 'en', textContent: r.by }), line(r.line), r.needs?.length ? el('p', { className: 'wb-note warn', textContent: _('Şunu ister: {0}', r.needs.join(', ')) }) : null);
  function damageTab() {
    const army = out.mechanics.some(m => m.key === 'scale:minion') ? out.items.flatMap(i => i.lines.filter(l => l.aim === 'minion' && l.state !== 'idle').map(l => ({ by: i.name, line: l.line }))) : [];
    const parts = el('div', {});
    BenchDamage.report({ payload: () => D.payload(X.full(pack), SITE_LANG), post: K.post }, parts);
    return [pobNumbers('damage'), parts, army.length ? fold(_('Minion\'larını büyüten eşya satırları ({0})', army.length), true, note(_('Minion\'lar kendi hasarlarıyla vurur; aşağıdaki skill\'lerin artışları onlara işlemez.')), ...army.map(source)) : null, ...out.damages.map(d => fold([el('b', { lang: 'en', textContent: d.name + ' ' }), types(d.types), el('small', { textContent: ' ' + d.ownerName + (d.main && out.source.state !== 'open' ? ' · ' + _('ana hasar') : '') })], d.main,
      el('p', { className: 'wb-note', textContent: [d.type === 'Attack' ? _('Attack: Spell artışları işlemez.') : _('Spell: Attack artışları işlemez.'), d.owner === 'minion' ? _('Bunu minion kullanır: senin silahın, eşya hasar satırların ve Mana\'n ona işlemez.') : d.weapon ? _('Silahın hasarıyla vurur.') : _('Silahın hasarını kullanmaz; kendi değeriyle vurur.'), d.known ? '' : _('Silahın sayıları bilinmediği için oranlar gösterilmiyor.')].filter(Boolean).join(' ') }),
      d.parts.length ? el('div', {}, el('h4', { textContent: _('Alt parçaları') }), el('ul', { className: 'dc-list' }, ...d.parts.map(p => el('li', {}, el('b', { lang: 'en', textContent: p.label + ' ' }), types(p.types), ' ', el('small', { textContent: p.hits ? _('gerçek Hit') : _('Hit değil: "on Hit" etkileri çalışmaz') }))))) : null,
      Object.keys(d.moved).length ? el('p', {}, el('b', { textContent: _('Dönüşüm: ') }), Object.entries(d.moved).map(([a, b]) => `${a} → ${b.join(', ')}`).join(' · ')) : null,
      d.effects.length ? el('ul', { className: 'dc-list' }, ...d.effects.map(e => el('li', { className: e.ok ? '' : 'off' }, el('b', { textContent: e.name + ': ' }), ...rich(e.text)))) : null,
      ...d.components.map(c => fold(`${c.name} (${c.rows.length + c.more})`, false, ...c.rows.map(source), c.more ? note(_('{0} satır daha', c.more)) : null)))),
      out.damages.length ? null : note(_('Hasar türünü okuyabildiğimiz bir Attack ya da Spell yok.')), note(_('Satırlar yalnız hangi bileşene girdiğini gösterir. Toplam hasarı Path of Building hesaplar; burada DPS üretilmez.'))];
  }
  function sustainRows(r) { return [r.text ? el('p', {}, ...rich(r.text)) : null, ...r.fights.map(f => el('p', { className: 'wb-fight' }, el('b', { textContent: f.name }), K.state(f.state), el('span', { textContent: f.text }))), r.makers.length ? el('div', {}, el('small', { textContent: _('Dolduranlar') }), ...r.makers.map(m => el('div', { className: 'dc-src' }, el('small', { lang: 'en', textContent: `${m.by} · ${m.how}` }), line(m.line), m.say ? note(m.say) : null))) : null, r.users.length ? el('p', { className: 'wb-note' }, el('b', { textContent: _('Harcayan ya da ona bağlı olanlar: ') }), r.users.join(', ')) : null]; }
  function guardTab() {
    const d = out.defences;
    return [pobNumbers('guard'), d.laws.length ? box(_('Mutlak kurallar ve bağışıklıklar'), ...d.laws.map(source)) : null, ...d.layers.map(l => fold(`${l.name} (${l.rows.length + l.more})`, false, el('p', {}, el('b', { textContent: _('Durdurur: ') }), ...rich(l.stops)), el('p', {}, el('b', { textContent: _('Durdurmaz: ') }), ...rich(l.fails)), ...l.rows.map(r => el('div', { className: 'dc-src' }, el('small', {}, el('span', { lang: 'en', textContent: r.by + ' · ' }), r.always ? _('sürekli') : r.needs.length ? _('koşullu, kaynağı bulunamadı: {0}', r.needs.join(', ')) : _('koşullu')), line(r.line))), l.more ? note(_('{0} satır daha', l.more)) : null)),
      d.none.length ? el('p', { className: 'wb-note', textContent: _('Satırlarda bulamadıklarımız: {0}. Eşyaların taban değerleri burada sayılmaz.', d.none.join(', ')) }) : null, d.cost.length ? box(_('Savunmanın bedelleri'), ...d.cost.map(source)) : null,
      d.belt.length ? fold(_('Flask ve charm\'lar'), false, note(_('Yalnız kullandığında ya da koşulu olunca çalışır.')), ...d.belt.map(b => el('div', { className: 'dc-src' }, el('small', { lang: 'en', textContent: b.name }), ...b.lines.map(line)))) : null,
      box(_('Kaynakların sürdürülebilirliği'), note(_('Harita ile tek boss ayrı bakılır. Miktarı hesaplamıyoruz; kaynağı olması yettiği anlamına gelmez.')), ...out.resources.map(r => fold([el('b', { textContent: r.name + ' ' }), K.state(r.state)], false, ...sustainRows(r)))), note(_('Dayanıklılık puanı vermiyoruz: katmanların ne kadar tuttuğu sayılara ve düşmana bağlıdır.'))];
  }

  /* Configuration denetimi */
  let off = new Set();
  function configTab() {
    const groups = ['conflict', 'none', 'unverified', 'conditional', 'supported', 'setting'], rows = out.config;
    if (!rows.length) return [note(_('Kodda açık bir Configuration ayarı yok: PoB sayıları varsayılan ayarlarla hesaplanmış.'))];
    return [note(_('Path of Building\'de açık olan varsayımlar. Kaynağı bulunamayan bir ayar, PoB\'daki sayıları olduğundan yüksek gösterebilir.')), ...groups.filter(k => rows.some(r => r.state === k)).map(key => fold([el('span', { className: 'dc-cfg s-' + key, textContent: CONFIG()[key] }), ` ${rows.filter(r => r.state === key).length}`], ['conflict', 'none'].includes(key) || rows.length < 6, ...rows.filter(r => r.state === key).map(r => el('div', { className: 'dc-config' },
      el('div', {}, el('b', { textContent: r.name }), r.value === true ? null : el('small', { textContent: ' = ' + r.value }), el('small', { className: 'expert', textContent: ' ' + r.key })), el('p', { className: 'wb-note' }, ...rich(r.text)), line(r.line),
      r.uses?.length ? el('div', {}, button(off.has(r.key) ? _('Tekrar açık say') : _('Kapalı olsa hangi satırlar durur?'), () => { if (!off.delete(r.key)) off.add(r.key); paintTab(); }, 'wb-btn small'), off.has(r.key) ? el('div', { className: 'dc-lines l-idle' }, ...r.uses.map(line), note(_('Yalnız mekanik fark. Yeni DPS değerini Path of Building\'de ayarı kapatarak görürsün.'))) : null) : null))))];
  }

  function loopTab() {
    const l = out.loop;
    return [el('p', { className: 'wb-note', textContent: _('Önerilen oynanış döngüsü: oyun metinlerinden çıkarıldı, build\'i yapanın kendi sırası değildir.') }), l?.chain?.length > 1 ? box(_('Ana döngü'), el('ol', { className: 'wb-steps' }, ...l.chain.map((s, i) => el('li', { className: (s.role === 'state' ? 'state' : '') + D.arrow(l.chain[i + 1]) }, el('div', {}, el('b', { textContent: s.name }), s.text ? el('p', {}, ...rich(s.text)) : null))))) : note(_('Birbirini besleyen bir döngü bulamadık; ana skill tek başına kullanılıyor olabilir.')),
      ...(l?.missing || []).map(m => el('p', { className: 'wb-note bad' }, ...rich(m.text))), el('div', { className: 'wb-loops' }, ...out.rotations.filter(r => r.steps.length).map(r => box(r.name, el('ol', { className: 'wb-steps' }, ...r.steps.map((s, i) => el('li', { className: D.arrow(r.steps[i + 1]).trim() }, s.img ? icon(s.img) : null, el('div', {}, el('b', { textContent: s.name }), s.why ? el('p', {}, ...rich(s.why)) : null)))), r.note ? note(r.note) : null)))];
  }

  /* ---------- Ya şöyle olsa? ---------- */
  function ifTab() {
    const now = edited(), pick = (title, options, act) => { const box2 = el('select', { ariaLabel: title }, el('option', { value: '', textContent: title }), ...options.map(([value, text]) => el('option', { value, textContent: text }))); box2.onchange = () => { if (box2.value) act(box2.value); }; return box2; };
    const cls = tree.classes.find(c => c.name === pack.build.char.cls), slots = [...D.SLOTS.filter(s => now.build.slots[s]), ...now.extras.filter(e => e.kind === 'jewel').map(e => e.key)], nameAt = key => { const i = now.build.slots[key] || now.extras.find(e => e.key === key); return i.name || i.base; };
    const c = now.build.char, field = (key, name) => { const input = el('input', { type: 'number', min: 0, value: c[key] ?? '', placeholder: '?' }); input.onchange = () => { if (input.value !== '') attempt({ type: 'char', key, value: Math.max(0, Math.round(+input.value)) }); }; return el('label', {}, el('small', { textContent: name }), input); };
    const controls = el('div', { className: 'dc-controls' }, pick(_('Eşya çıkar…'), slots.map(k => [k, `${label(k)}: ${nameAt(k)}`]), k => attempt(now.build.slots[k] ? { type: 'slot', slot: k, was: nameAt(k) } : { type: 'extra', key: k, was: nameAt(k) })), pick(_('Eşya değiştir…'), slots.filter(k => now.build.slots[k]).map(k => [k, `${label(k)}: ${nameAt(k)}`]), swapDialog),
      pick(_('Skill kaldır…'), allSkills(now).flatMap(s => [[s.gem, K.gemName(s.gem)], ...(s.inside || []).map(i => [s.gem + '|' + i.gem, `${K.gemName(s.gem)} › ${K.gemName(i.gem)}`])]), v => { const [gem, sub] = v.split('|'); attempt(sub ? { type: 'inner', gem, sub } : { type: 'skill', gem }); }), pick(_('Support çıkar ya da değiştir…'), allSkills(now).flatMap(s => s.supports.map(i => [s.gem + '|' + i, `${K.gemName(s.gem)}: ${K.gemName(i)}`])), v => supportDialog(...v.split('|'))),
      pick(_('Keystone ya da notable bırak…'), now.build.nodes.filter(i => ['keystone', 'notable'].includes(tree.nodes[i]?.t)).map(i => [i, nodeName(i)]), id => attempt({ type: 'node', id })), cls ? pick(_('Ascendancy değiştir…'), cls.asc.filter(a => a.id !== c.asc).map(a => [a.id, a.name]), id => attempt({ type: 'asc', asc: id, name: cls.asc.find(a => a.id === id).name, drop: now.build.nodes.filter(i => tree.nodes[i]?.a && tree.nodes[i].a !== id) })) : null,
      now.build.slots.main2 || now.build.slots.off2 ? button(_('Silah setini değiştir'), () => attempt({ type: 'swap' })) : null);
    const top = [el('h2', { textContent: _('Ya şöyle olsa?') }), note(_('Denemeler build\'in bir kopyasında yapılır; içe aktardığın build değişmez.')), controls, fold(_('Strength, Mana, Spirit gibi değerleri değiştir'), false, el('div', { className: 'wb-nums three' }, field('str', 'Strength'), field('dex', 'Dexterity'), field('int', 'Intelligence'), field('mana', 'Mana'), field('spirit', 'Spirit'), field('level', _('Seviye')))),
      changes.length ? el('div', { className: 'wb-chips' }, ...changes.map((x, i) => button(labelOf(x) + ' ✕', () => { changes = changes.filter((_unused, k) => k !== i); compute(); }, 'wb-chip on', { title: _('Bu denemeyi geri al') })), button(_('Hepsini geri al'), () => { changes = []; compute(); }, 'wb-btn small'), button(_('Denemeyi atölyeye gönder'), sendDialog, 'wb-btn small')) : note(_('Yukarıdan bir değişiklik seç ya da bir eşyada "Çıkarırsam ne olur?" düğmesine bas.'))];
    if (!changes.length) return top;
    if (diff === 'wait' || !diff) return [...top, el('p', { role: 'status', textContent: _('Değişiklik hesaplanıyor…') })];
    if (diff === 'error') return [...top, el('p', { className: 'bad', textContent: _('Hesaplanamadı. Denemen kayıtlı.') }), button(_('Tekrar dene'), compute)];
    top.push(...(diff.gates || []).map(g => K.gate(g, true)));
    const mech = m => el('li', {}, el('b', { textContent: m.name }), m.text ? el('small', { textContent: m.text }) : null, m.conf ? proof(m.line, m.conf) : null);
    const notes = n => el('li', {}, ...rich(n.code ? MechanicText.warn(n) : n.text)), group2 = (cls2, title, rows, make) => (rows.length ? el('section', { className: 'wb-diff ' + cls2 }, el('h3', { textContent: `${title} (${rows.length})` }), el('ul', {}, ...list(rows, make, 8))) : null);
    const h = diff.heads, byLine = r => el('li', {}, el('small', { textContent: [r.by, r.name].filter(Boolean).join(' · ') }), line(r.line)), plain = r => el('li', {}, ...rich(typeof r === 'string' ? r : r.text)), tag = (text, make) => r => { const li = make(r); li.prepend(el('small', { textContent: text })); return li; };
    // Önce / Sonra yan yana. Sekiz başlık hep aynı sırada bakılır (kritik olan önce); boş çıkanlar altta tek satırda söylenir.
    const none = [], HAS = { yes: ['is-ok', _('Var')], no: ['is-bad', _('Kaybolur')], new: ['is-ok', _('Yeni')], none: ['is-none', _('Yok')], ask: ['is-warn', _('Yeni şart')], less: ['is-warn', _('Satır gider')], free: ['is-ok', _('Kalkar')], was: [''], now: ['is-warn'], easy: ['is-ok'] }, cell = (key, head, r) => { const td = el('td', { className: HAS[key][0], textContent: HAS[key][1] ?? String(key === 'was' ? r.was : r.now) }); td.dataset.head = head; return td; };
    const head = (title, empty, was, now2, ...sets) => {
      const rows = sets.flatMap(([list2, make, a, b]) => list2.map(r => [make(r), a || was, b || now2, r]));
      if (!rows.length) { none.push([title, empty]); return null; }
      const body2 = el('tbody', {}), draw = all => put(body2, el('tr', {}, el('th', { colSpan: 3, scope: 'colgroup' }, `${title} (${rows.length})`)), ...rows.slice(0, all ? rows.length : 6).map(([li, a, b, r]) => el('tr', {}, el('td', {}, ...li.childNodes), cell(a, _('Önce'), r), cell(b, _('Sonra'), r))), all || rows.length < 7 ? null : el('tr', {}, el('td', { colSpan: 3 }, button(_('{0} tane daha', rows.length - 6), () => draw(true), 'wb-btn small'))));
      draw(false);
      return body2;
    };
    const tied = new Set([...h.links, ...h.chain].map(m => m.name)), broken = diff.broken.filter(m => !tied.has(m.name));
    const kept = r => el('li', {}, el('b', { textContent: r.name }), el('small', { textContent: r.by.length > 3 ? _('{0} gitti ama {1} ve {2} parça daha hâlâ veriyor.', r.was.join(', '), r.by.slice(0, 3).join(', '), r.by.length - 3) : _('{0} gitti ama {1} hâlâ veriyor.', r.was.join(', '), r.by.join(', ')) }));
    const heads = [head(_('Doğrudan kayıplar'), _('Çıkan parçanın tek başına verdiği bir mekanik yok.'), 'yes', 'no', [h.direct, mech]), head(_('Zincirleme kayıplar'), _('Başka bir skill ya da eşya bu yüzden kullanılamaz hale gelmiyor.'), 'yes', 'no', [h.chain, mech], [broken, mech]), head(_('Bozulan skill ilişkileri'), _('Skill, support ve tetikleme bağları duruyor.'), 'yes', 'no', [h.links, mech]), head(_('Kaybolan bağışıklıklar'), _('Bağışıklık kaybı yok.'), 'yes', 'no', [h.immune, mech]),
      head(_('Yeni ve artan gereksinimler'), _('Yeni ya da artan bir gereksinim, uyumsuzluk yok.'), 'none', 'ask', [diff.conflicts, notes], [h.needs.filter(r => r.now === undefined), plain], [h.needs.filter(r => r.now !== undefined), tag(_('Artan gereksinim'), plain), 'was', 'now'], [h.toll, tag(_('Yeni parçanın bedeli'), byLine)], [diff.warned, notes]), head(_('Sayısal güçlendirme kayıpları'), _('Bu build\'de işleyen bir sayı satırı gitmiyor.'), 'yes', 'less', [h.numbers, byLine]),
      head(_('Kazanılan avantajlar'), _('Yeni bir mekanik ya da kalkan bir bedel yok.'), 'none', 'new', [h.gains, mech], [h.eased || [], tag(_('Hafifleyen gereksinim'), plain), 'was', 'easy'], [h.relief, tag(_('Şu olumsuz satır kalkıyor'), byLine), 'yes', 'free'], [h.awake, tag(_('Boşa giden şu satır yeniden işliyor'), byLine)], [diff.solved, notes, 'yes', 'free'])].filter(Boolean);
    const same2 = [...h.steady.map(plain), ...diff.kept.map(kept)];
    // Neyin yerine ne geldi: karşılaştırmanın başı.
    const swapOf = x => { const item = x.type === 'slot' || x.type === 'extra' ? raw(x.slot || x.key) : null, gem = byId.get(x.sub || x.from || x.gem), to = x.item ? K.uniqueOf(x.item.name) || x.item : x.to ? byId.get(x.to) : null, side = (img, name, sub) => el('div', {}, img !== null ? icon(img, 'wb-art') : null, el('span', {}, el('small', { textContent: sub }), el('b', { textContent: name }))); return ['slot', 'extra', 'skill', 'inner', 'support'].includes(x.type) ? el('div', { className: 'dc-swap' }, side(item ? K.imageOf(item) : gem?.icon || gem?.img || '', x.was || gem?.name || '', _('Önce')), el('i', { textContent: '→', ariaHidden: 'true' }), to ? side(to.img || to.icon || '', to.name || to.base, _('Sonra')) : side(null, _('Boş'), _('Sonra'))) : el('p', { className: 'dc-swap', textContent: labelOf(x) }); };
    return [...top, el('div', { className: 'dc-swaps' }, ...changes.map(swapOf)),
      heads.length ? el('table', { className: 'dc-ba' }, el('thead', {}, el('tr', {}, el('th', { textContent: _('Ne değişiyor?') }), el('th', { textContent: _('Önce') }), el('th', { textContent: _('Sonra') }))), ...heads) : note(_('Mekanik bir kayıp ya da kazanç bulamadık.')),
      none.length ? el('p', { className: 'wb-note' }, el('b', { textContent: _('Bakıldı, sorun çıkmadı: ') }), none.map(([, text]) => text).join(' ')) : null,
      diff.steps.length ? box(_('Zincirleme ne oluyor?'), el('ol', { className: 'dc-chain' }, ...diff.steps.map(s => el('li', {}, ...rich(s.text))))) : null,
      lostNames().size ? button(_('Kaybolan bağları grafikte göster'), () => { showGone = true; filter = 'all'; show('mech'); }, 'wb-btn') : null,
      group2('warn', _('Artık belirsiz olanlar'), diff.unsure, mech), same2.length ? fold(_('Değişmeden kalan mekanikler') + ` (${same2.length})`, false, el('ul', { className: 'dc-list' }, ...same2)) : null, diff.same.length ? fold(_('Zaten eksikti, değişmedi ({0})', diff.same.length), false, el('ul', { className: 'dc-list' }, ...diff.same.map(r => el('li', {}, el('b', { textContent: r.name + ': ' }), ...rich(r.text))))) : null, note(_('Bu yalnız mekanik farktır. DPS farkı hesaplanmaz.'))];
  }
  function swapDialog(slot) {
    const now = edited().build.slots[slot], kind = D.kindOf(slot), hand = { main: 'weapon', main2: 'weapon', off: 'offhand', off2: 'offhand' }[slot], host = el('div', { className: 'wb-items' }), field = el('input', { type: 'search', placeholder: _('Unique adı ara'), ariaLabel: _('Unique adı ara') });
    const all = K.all().filter(u => (hand ? u.slot === hand || slot.startsWith('off') && u.slot === 'weapon' : u.slot === kind) && u.name !== now?.name);
    const paint = () => { const q = field.value.trim().toLowerCase(), rows = all.filter(u => u.name.toLowerCase().includes(q)).slice(0, 80); put(host, ...rows.map(u => el('button', { type: 'button', className: 'wb-item r-unique', onclick: () => { win.close(); attempt({ type: 'slot', slot, item: { name: u.name }, was: now.name || now.base }); } }, icon(u.img), el('span', {}, el('b', { lang: 'en', textContent: u.name }), el('small', { textContent: u.base })))), rows.length ? null : note(_('Eşleşen unique yok.'))); };
    const win = dialog(_('{0} yerine ne takılsın?', now.name || now.base), '', note(_('Unique, katalogdaki mod aralıklarıyla denenir; senin eşyanın gerçek değerleri değişmez.')), field, host);
    field.oninput = paint; paint();
  }
  async function supportDialog(gem, from) {
    const host = el('div', { className: 'wb-items' }, note(_('Yükleniyor…'))), field = el('input', { type: 'search', placeholder: _('Support ara'), ariaLabel: _('Support ara') });
    const win = dialog(_('{0} yerine ne takılsın?', K.gemName(from)), '', button(_('Yalnız çıkar'), () => { win.close(); attempt({ type: 'support', gem, from }); }), field, host);
    let ids = [];
    try { const r = await fetch('/api/gem?id=' + encodeURIComponent(gem)); ids = (await r.json()).supports || []; } catch { return put(host, note(_('Support listesi alınamadı.'))); }
    const used = new Set(allSkills(edited()).find(s => s.gem === gem)?.supports || []), rows = ids.map(x => byId.get(x.id || x)).filter(g => g && !used.has(g.id));
    const paint = () => { const q = field.value.trim().toLowerCase(); put(host, ...rows.filter(g => g.name.toLowerCase().includes(q)).slice(0, 120).map(g => el('button', { type: 'button', className: 'wb-item', onclick: () => { win.close(); attempt({ type: 'support', gem, from, to: g.id }); } }, icon(g.img), el('b', { lang: 'en', textContent: g.name })))); };
    field.oninput = paint; paint();
  }

  /* ---------- sağ: seçili parça ---------- */
  // Her parça aynı beş soruyu cevaplar: önemi, bağımlılıkları, kanıtı, riskleri, alternatifi. Veri `out`tan gelir, burada yorum üretilmez.
  function inspect(next, repaint = true) {
    sel = next;
    if (next.kind === 'item') openItem = next.id;
    panel = innerWidth <= 1150 && repaint ? 'right' : panel;
    shell.openRight();
    if (repaint) { paintTabs(); if (tab === 'gear' && next.kind === 'item') paintTab(); }
    paintLeft(); paintRight();
    shell.right.scrollTop = 0;
  }
  const part = (title, ...inside) => { const rows = inside.filter(Boolean); return rows.length ? el('section', { className: 'dc-part' }, el('h3', { textContent: title }), ...rows) : null; };
  const says = (label2, names) => (names?.length ? el('p', {}, el('small', { textContent: label2 }), names.join(', ')) : null);
  const about = name => [...out.warnings, ...out.notes].filter(n => n.names?.includes(name) || n.text?.includes(name));
  const mechLine = m => el('div', { className: 'dc-mech' }, el('b', { textContent: m.name }), m.text ? el('p', { className: 'wb-note' }, ...rich(m.text)) : null, proof(m.line, m.conf));
  function selected() {
    const face = (img, name, sub, ...more) => el('header', { className: 'dc-face' }, icon(img, 'wb-art'), el('div', {}, el('h2', { lang: 'en', textContent: name }), el('small', { textContent: sub }), ...more)), goal = (id, text, act, cls = 'wb-btn small') => button(text, act, cls);
    if (sel.kind === 'item') {
      const i = itemRow(sel.id), item = raw(sel.id);
      if (!item) return null;
      if (!i) return el('div', { className: 'dc-inspect' }, face(K.imageOf(item), item.name || item.base, label(sel.id)), part(_('Satırları'), ...(item.lines || []).map(x => K.nodeLine(x))), note(_('Flask ve charm sürekli açık değildir; bu yüzden zincirlere katılmaz.')));
      const rows = key => i.lines.filter(l => l.state === key), risk = [...rows('cost').map(l => el('div', {}, line(l.line), el('p', { className: 'wb-note' }, ...rich(l.why)))), ...rows('conditional').slice(0, 3).map(l => el('div', {}, trust('conditional'), line(l.line), el('p', { className: 'wb-note' }, ...rich(l.why)))), i.drift.length ? el('p', { className: 'wb-note warn', textContent: _('Şu satırlar güncel verimizde yok, eski sürümden kalmış olabilir: {0}', i.drift.join(' · ')) }) : null, about(i.name).length ? el('ul', { className: 'wb-notes' }, ...about(i.name).slice(0, 3).map(K.notice)) : null].filter(Boolean);
      return el('div', { className: 'dc-inspect' }, face(K.imageOf(item), i.name, [label(i.key), i.base !== i.name && i.base].filter(Boolean).join(' · '), el('div', { className: 'wb-chips' }, ...i.classes.map(chip))),
        part(_('Önemi'), el('p', {}, ...rich(i.role)), el('p', { className: 'wb-note', textContent: CLASS()[i.classes[0]][1] })),
        part(_('Bağımlılıkları'), says(_('Kendisi şunlara dayanıyor'), i.needs), says(_('Buna dayananlar'), i.supports), i.fell ? el('p', { className: 'wb-note warn', textContent: _('Çıkarırsan {0} da takılamaz olur.', i.fell) }) : null, i.needs.length || i.supports.length || i.fell ? null : note(_('Başka bir parçayla zorunlu bağı bulunamadı.'))),
        part(_('Kanıt: yalnız bundan gelenler'), ...(i.lost.length ? list(i.lost, mechLine, 3) : [note(_('Çıkarınca hiçbir mekanik kaybolmuyor; yalnız sayılar değişir.'))])),
        part(_('Riskler'), ...(risk.length ? risk : [note(_('Satırlarında bir bedel ya da koşul bulamadık.'))])),
        part(_('Alternatif'), el('p', {}, ...rich(i.replace)), el('div', { className: 'wb-row' }, pack.build.slots[i.key] ? goal('', _('Alternatif bul'), () => alternatives(i.key)) : null, goal('', _('Çıkarırsam ne olur?'), () => attempt(pack.build.slots[i.key] ? { type: 'slot', slot: i.key, was: i.name } : { type: 'extra', key: i.key, was: i.name })), goal('', _('Satır satır incele'), () => { openItem = i.key; show('gear'); }, 'wb-btn small gold'))));
    }
    if (sel.kind === 'skill') {
      const r = out.roles.find(x => x.name === sel.id), row = out.skills.find(x => x.name === sel.id);
      if (!r) return null;
      const parent = r.host ? hostOf(r) : null, mine = parent || allSkills(pack).find(k => k.gem === r.gem), self = parent ? parent.inside.find(i => i.gem === r.gem) : mine, sups = out.supports.filter(s => s.skill === r.name), own = out.mechanics.filter(m => m.kind !== 'support' && m.name !== r.name), gives = own.filter(m => m.by.includes(r.name)), uses = own.filter(m => m.users.includes(r.name) && !m.by.includes(r.name)), weak = sups.filter(s => ['wasted', 'no', 'unsure', 'open'].includes(s.state));
      return el('div', { className: 'dc-inspect' }, face(row?.img || byId.get(r.gem)?.icon, r.name, [row?.type, self?.level ? _('Gem Sv {0}', self.level) : '', self?.quality ? _('Quality %{0}', self.quality) : '', byId.get(r.gem)?.weapon ? _('Silah: {0}', byId.get(r.gem).weapon) : ''].filter(Boolean).join(' · '), row?.types?.length ? types(row.types) : null),
        part(_('Önemi'), el('div', { className: 'dc-jobs' }, ...r.roles.map(x => el('div', {}, el('b', { className: 'dc-job j-' + x.key, textContent: x.name }), el('span', {}, ...rich(x.why)))))),
        part(_('Kaynağı ve bağımlılıkları'), el('p', {}, el('small', { textContent: _('Nereden geliyor') }), r.host ? _('{0} kullanır; sen basmazsın', r.host) : r.by ? _('Veren: {0}', r.by) : _('Taktığın gem')), says(_('Kullandıkları'), [...new Set(uses.map(m => m.name))].slice(0, 8)), says(_('Sağladıkları'), [...new Set(gives.map(m => m.name))].slice(0, 8))),
        sups.length ? part(_('Support\'ları ({0})', sups.length), el('div', { className: 'wb-minis' }, ...sups.map(s => el('button', { type: 'button', className: 'wb-mini f-' + s.state, onclick: () => inspect({ kind: 'support', id: s.name, on: s.skill }) }, icon(byId.get(s.gem)?.icon || s.img), el('span', {}, el('b', { lang: 'en', textContent: s.name }), el('small', { textContent: FIT()[s.state] })))))) : null,
        gives.length || uses.length ? part(_('Kanıt'), ...list([...gives, ...uses], mechLine, 3)) : null,
        part(_('Riskler'), ...(about(r.name).length || weak.length ? [about(r.name).length ? el('ul', { className: 'wb-notes' }, ...about(r.name).slice(0, 4).map(K.notice)) : null, says(_('İşlevi zayıf ya da kesin olmayan support\'lar'), weak.map(s => s.name))] : [note(_('Bu skill için bir uyarı bulamadık.'))])),
        part(_('Alternatif'), el('div', { className: 'wb-row' }, mine ? goal('', _('Bu skill olmasa?'), () => attempt(parent ? { type: 'inner', gem: parent.gem, sub: r.gem } : { type: 'skill', gem: r.gem })) : null, goal('', _('Skill sekmesinde aç'), () => { show('skills'); [...shell.body.children].find(n => n.key === r.name)?.scrollIntoView({ block: 'start' }); }, 'wb-btn small gold'))));
    }
    if (sel.kind === 'support') {
      const s = out.supports.find(x => x.name === sel.id && (!sel.on || x.skill === sel.on));
      if (!s) return null;
      const role = out.roles.find(r => r.name === s.skill), parent = role?.host ? hostOf(role) : null, hold = parent?.gem || role?.gem;
      return el('div', { className: 'dc-inspect' }, face(byId.get(s.gem)?.icon || s.img, s.name, _('{0} skill\'ine takılı', s.skill)),
        part(_('Önemi'), el('p', {}, ...rich(s.gives)), s.why ? el('p', { className: 'wb-note' }, ...rich(s.why)) : null, el('p', {}, el('b', { className: 'dc-fit f-' + s.state, textContent: FIT()[s.state] }))),
        part(_('Bağımlılıkları'), says(_('Takılı olduğu skill'), [s.skill]), s.converted ? el('p', { textContent: s.converted }) : null),
        s.text ? part(_('Kanıt'), trust('text'), line(s.text), ...s.lines.map(line)) : null,
        part(_('Riskler'), ...(s.cost.length ? s.cost.map(line) : [note(_('Metninde bir bedel yazmıyor.'))])),
        hold ? part(_('Alternatif'), el('div', { className: 'wb-row' }, goal('', _('Bu support olmasa?'), () => attempt({ type: 'support', gem: hold, from: s.gem })), goal('', _('Yerine başka support dene'), () => supportDialog(hold, s.gem)))) : null);
    }
    if (sel.kind === 'node') {
      const r = out.passives.nodes.find(x => x.id === sel.id), n = tree.nodes[sel.id];
      if (!n) return null;
      return el('div', { className: 'dc-inspect' }, el('header', { className: 'dc-face' }, K.nodeIcon(sel.id, 46), el('div', {}, el('h2', { lang: 'en', textContent: n.n }), el('small', { textContent: { keystone: 'Keystone', notable: 'Notable' }[n.t] || _('Pasif') }))),
        part(_('Önemi'), r ? el('p', {}, ...rich(r.why)) : note(_('Bu build\'de alınmamış.'))), r ? part(_('Kanıt'), trust('text'), ...r.lines.map(line)) : null, r ? part(_('Bağımlılıkları'), says(_('Sağladıkları'), [...new Set(out.mechanics.filter(m => m.by.includes(r.name)).map(m => m.name))].slice(0, 8)) || note(_('Başka bir parçayla zorunlu bağı bulunamadı.'))) : null,
        ['classStart', 'ascStart'].includes(n.t) ? null : part(_('Alternatif'), goal('', r ? _('Bu node olmasa?') : _('Bu node alınsa?'), () => attempt({ type: 'node', id: sel.id }))));
    }
    if (sel.kind === 'edge') return el('div', { className: 'dc-inspect' }, trust(sel.edge.trust || 'rule'), ...K.edgeProof(sel.edge));
    const rows = out.mechanics.filter(m => m.name === sel.id), m = rows[0], linked = [...new Set(graphOf(filter).edges.filter(e => e.from === sel.id || e.to === sel.id).flatMap(e => [e.from, e.to]))].filter(x => x !== sel.id);
    return el('div', { className: 'dc-inspect' }, el('header', { className: 'dc-face' }, el('div', {}, el('h2', { textContent: sel.id }), el('small', { textContent: _('Mekanik') }))),
      m ? part(_('Önemi'), el('p', {}, ...rich(m.text)), m.boosts ? el('p', { className: 'wb-note' }, ...rich(m.boosts)) : null) : null, part(_('Bağımlılıkları'), says(_('Kim sağlıyor?'), m?.by), says(_('Kim kullanıyor?'), m?.users), says(_('Neye bağımlı?'), m?.needs), m ? null : says(_('Bağlı olduğu parçalar'), linked)),
      m ? part(_('Kanıt'), proof(m.line, m.conf)) : null, m ? part(_('Riskler'), says(_('Hangi koşulda?'), m.when ? [m.when] : null), says(_('Kaldırılırsa ne kaybolur?'), m.lost) || note(_('Yalnız kendisi; ona bağlı başka bir mekanik bulamadık.'))) : null, button(_('Bu mekanik ne demek?'), () => TermCard.open(sel.id.replace(/^\d+ /, '')), 'wb-btn small'));
  }

  /* ---------- sağ: kısaca ---------- */
  function paintRight() {
    if (!shell) return;
    shell.rightName.textContent = sel && out ? _('Seçili parça') : _('Kısaca');
    if (out && sel) { const card = selected(); if (card) return put(shell.right, button('← ' + _('Özete dön'), () => { sel = null; paintLeft(); paintRight(); }, 'wb-btn small'), card); sel = null; }
    if (!out) return put(shell.right, note(busy ? _('Çözümleme bitince burada özet görünür.') : ''));
    const must = out.items.filter(i => i.classes[0] === 'enabler'), core = out.items.filter(i => ['scaling', 'trigger'].includes(i.classes[0])), loose = out.items.filter(i => pack.build.slots[i.key] && ['blocker', 'stats', 'utility', 'flexible', 'luxury', 'redundant'].includes(i.classes[0])).slice(0, 5);
    const bad = [...out.notes, ...out.warnings].filter(n => n.level === 'block' || n.level === 'risk'), none = out.config.filter(c => c.state === 'none' || c.state === 'conflict').length;
    const unread = out.items.flatMap(i => i.lines.filter(l => l.state === 'unread').map(l => [i.name, l.line])), item = i => el('button', { type: 'button', className: 'wb-mini', onclick: () => { openItem = i.key; show('gear'); } }, icon(K.imageOf(raw(i.key))), el('span', {}, el('b', { lang: 'en', textContent: i.name }), el('small', { textContent: i.role })));
    put(shell.right, diff && typeof diff === 'object' ? el('div', { className: 'dc-trying' }, el('b', { textContent: _('Deneme açık: {0} değişiklik', changes.length) }), note(_('Buradaki özet özgün build\'e aittir.')), button(_('Sonucu gör'), () => show('if'), 'wb-btn small')) : null,
      must.length ? box(_('Bunlar olmadan çalışmaz'), ...must.map(item)) : null, core.length ? box(_('Hasarın dayandığı eşyalar'), ...(new Set(core.map(i => i.role)).size === 1 && core.length > 1 ? [el('p', {}, ...rich(core[0].role)), el('div', { className: 'wb-chips' }, ...core.map(i => button(i.name, () => { openItem = i.key; show('gear'); }, 'wb-chip')))] : core.map(item))) : null,
      bad.length || none ? box(_('Uyarılar'), el('ul', { className: 'wb-notes' }, ...list(bad, K.notice, 4)), none ? button(_('Configuration: {0} varsayımın kaynağı yok ya da çelişkili', none), () => show('config'), 'wb-btn small') : null) : null,
      loose.length ? box(_('Alternatif aranabilecekler'), ...loose.map(i => el('div', { className: 'wb-idea' }, icon(K.imageOf(raw(i.key))), el('div', {}, game(i.name), el('br'), chip(i.classes[0])), button(_('Alternatif bul'), () => alternatives(i.key), 'wb-btn small')))) : null,
      unread.length || pack.unknown.length || out.versions.length || out.dropped.length ? box(_('Doğrulanamayanlar'), unread.length ? fold(_('Okuyamadığımız {0} satır', unread.length), false, ...unread.slice(0, 20).map(([name, l]) => el('div', { className: 'dc-src' }, el('small', { lang: 'en', textContent: name }), line(l)))) : null, ...pack.unknown.map(u => note(MISS()[u.code]?.(u.args) || u.code)),
        out.dropped.length ? note(_('Tabanını tanımadığımız eşya (çözümlemeye girmedi): {0}', out.dropped.join(', '))) : null) : null);
  }

  /* ---------- üst düğmeler ---------- */
  async function copyDialog() {
    const link = el('input', { readOnly: true, value: '…', ariaLabel: _('Atölye bağlantısı') }), said = el('p', { className: 'wb-note', role: 'status' }), copy = async text => { try { await navigator.clipboard.writeText(text); said.textContent = _('Kopyalandı.'); } catch { said.textContent = _('Tarayıcı kopyalamaya izin vermedi; metni seçip kendin kopyala.'); } };
    const pob = !/#b=/.test(code);
    dialog(_('Build\'i kopyala'), 'small', pob ? el('div', {}, el('h3', { textContent: _('Özgün Path of Building kodu') }), note(_('İçe aktardığın kodun aynısı; denemelerin içinde değildir.')), button(_('Kodu kopyala'), () => copy(code), 'wb-btn gold')) : null, el('h3', { textContent: _('Build Atölyesi bağlantısı') }), note(changes.length ? _('Denemelerin uygulanmış hali.') : _('Atölyede açılan bir kopya; jewel, flask, alt skill ve Configuration birlikte gider.')), link, button(_('Bağlantıyı kopyala'), () => copy(link.value)), said);
    link.value = `${location.origin}${L('/atolye')}#b=${await D.encode(X.full(edited()))}`;
  }
  function sendDialog() {
    let part = 'all', how = 'new', what = changes.length ? 'edited' : 'original';
    const said = el('div', { role: 'status', className: 'dc-sent' }), names = new Set([...out ? graphOf('main').edges.filter(e => e.cls !== 'conflict').flatMap(e => [e.from, e.to]).filter(n => out.items.some(i => i.name === n) || out.skills.some(s => s.name === n || s.supports.some(x => x.name === n))) : [], ...(out?.items.filter(i => i.classes[0] === 'enabler').map(i => i.name) || [])]);
    const radio = (group2, rows, get, set) => el('div', { className: 'dc-radios', role: 'radiogroup' }, ...rows.filter(Boolean).map(([key, text, hint]) => { const input = el('input', { type: 'radio', name: group2, checked: get() === key, onchange: () => set(key) }); return el('label', {}, input, el('span', {}, text, hint ? el('small', { textContent: hint }) : null)); }));
    const parcel = () => X.portion(X.full(what === 'edited' ? edited() : pack), part, [...names], K.gemName), before = el('div', { className: 'dc-sent' });
    const lost = () => [...pack.left.map(l => LEFT()[l.code]?.(l.args) || l.code), how === 'merge' ? _('Açık build\'de dolu olan yuvalar, aynı skill\'ler ve onun kendi jewel, flask ve Configuration bilgisi değişmez') : ''].filter(Boolean);
    // Aktarmadan önce: ne gidiyor, ne gitmiyor. Sayılar gerçek paketten sayılır.
    const preview = () => put(before, el('h3', { textContent: _('Gidecekler') }), el('ul', { className: 'dc-list dc-tally' }, ...X.audit(parcel(), parcel()).filter(r => r.from).map(r => el('li', { textContent: `${TALLY()[r.key]}: ${r.from}` }))), lost().length ? el('div', {}, el('h3', { textContent: _('Gitmeyecekler') }), el('ul', { className: 'dc-list minus' }, ...lost().map(text => el('li', { textContent: text })))) : null);
    const go = button(_('Atölyeye aktar'), async () => {
      go.disabled = true;
      const parts = parcel(), got = await Bench.receive(parts, { how, name: how === 'new' ? titleOf(pack).slice(0, 50) + (what === 'edited' ? ' ' + _('(deneme)') : '') : '' }).catch(() => null);
      go.disabled = false;
      if (!got) return put(said, note(_('Aktarılamadı, tekrar dene.')));
      if (got.full) return put(said, el('p', { className: 'bad', textContent: _('Atölyede en çok {0} build saklanabiliyor. Orada eskilerden birini sil.', D.MAX_BUILDS) }));
      const rows = X.audit(parts, got.build).filter(r => r.from), short = rows.filter(r => !r.ok);
      put(before);                       // sonuç gelince ön liste kalkar: aynı sayılar iki kez görünmesin
      put(said, el('h3', { textContent: short.length ? _('Aktarıldı, ama eksik kalanlar var:') : _('Aktarıldı. Listedeki her şey atölyede:') }), el('ul', { className: 'dc-list dc-tally' }, ...rows.map(r => el('li', { className: r.ok ? '' : 'bad', textContent: _('{0}: {1} / {2}', TALLY()[r.key], r.to, r.from) + (r.ok ? ' ✓' : '') }))), got.kept.length ? note(_('Atölyede yeri dolu olduğu için yazılmayanlar: {0}', got.kept.join(', '))) : null, el('a', { href: L('/atolye'), className: 'wb-btn gold', textContent: _('Atölyeyi aç') }));
      said.scrollIntoView({ block: 'nearest' });
    }, 'wb-btn gold');
    const win = dialog(_('Atölyeye aktar'), 'small', el('h3', { textContent: _('Ne gitsin?') }), radio('dcpart', [['all', _('Bütün build')], ['gear', _('Yalnız ekipman')], ['skills', _('Yalnız skill\'ler ve support\'lar')], ['tree', _('Yalnız pasif ağaç')], names.size ? ['chain', _('Yalnız ana zincirin parçaları'), [...names].slice(0, 6).join(', ') + (names.size > 6 ? '…' : '')] : null], () => part, v => { part = v; preview(); }),
      changes.length ? el('div', {}, el('h3', { textContent: _('Hangi hali?') }), radio('dcwhat', [['original', _('İçe aktardığım özgün hali')], ['edited', _('Denemelerim uygulanmış hali')]], () => what, v => { what = v; preview(); })) : null,
      el('h3', { textContent: _('Nereye?') }), radio('dchow', [['new', _('Yeni build oluştur'), _('Atölyede açık olan build\'e dokunulmaz.')], ['merge', _('Açık build\'e aktar'), _('Yalnız boş yerlere yazılır; dolu yuvalar korunur. Atölyede "Geri al" ile geri alınır.')]], () => how, v => { how = v; preview(); }), before, go, said);
    preview();
    win.addEventListener('click', e => { if (e.target.closest('a')) win.close(); });
  }
  function compareDialog() {
    const field = el('textarea', { rows: 3, spellcheck: false, placeholder: _('İkinci Path of Building kodu'), ariaLabel: _('İkinci Path of Building kodu') }), said = el('p', { className: 'wb-note', role: 'status' }), host = el('div', { className: 'dc-compare' });
    let goal = '', mine = { pack, out }, theirs = '', wait = 0;
    const solve = async (text, at, name) => { const p = await read(text, at); if (name) p.build.name = name; return { pack: p, out: await ask(body(p)) }; };
    const run = async (text, at = null, name = '', side = 'other') => {
      const turn2 = ++wait;
      said.className = 'wb-note'; said.textContent = side === 'mine' ? _('Aşama çözümleniyor…') : _('İkinci build çözümleniyor…');
      try { const got = await solve(text, at, name); if (turn2 !== wait) return; if (side === 'mine') mine = got; else { other = got; other.code = theirs = text; } said.textContent = ''; if (other) draw(); } catch (error) { if (turn2 !== wait) return; said.classList.add('bad'); said.textContent = PROBLEM()[error.message] || _('İkinci build çözümlenemedi; ilk build\'in duruyor.'); }
    };
    // Her build'in aşaması ayrı seçilir: final hal ile levelling hali farkında olmadan karşılaştırılmasın.
    const stager = (side, one, text) => { const s = one.pack.stages || []; return el('div', { className: 'dc-stager' }, el('b', { textContent: titleOf(one.pack) }), s.length > 1 ? el('select', { ariaLabel: _('{0}: aşama', titleOf(one.pack)), onchange: e => run(text, +e.target.value, one.pack.build.name, side) }, ...s.map((x, i) => el('option', { value: i, textContent: x, selected: i === one.pack.stage }))) : el('small', { textContent: _('Tek aşamalı kod') }), one.pack.saved === false ? note(NOSTAGE()) : null); };
    const saves = BuildSaves.parse(load('poegems.pobsaves'));
    const GOAL = [['', _('Hepsi')], ['damage', _('Hasar')], ['defence', _('Savunma')], ['resource', _('Kaynak')], ['trigger', _('Tetikleme')], ['gear', _('Eşya zinciri')]];
    const draw = () => {
      const stageOf = p => (p.stages?.length > 1 ? ` (${p.stages[p.stage]})` : ''), c = X.compare(mine, other, goal), A = titleOf(mine.pack) + stageOf(mine.pack), B = titleOf(other.pack) + stageOf(other.pack), nm = m => m.name + (m.by?.length ? ` · ${m.by.slice(0, 3).join(', ')}` : '');
      const itemName = i => [label(i.slot), i.name].join(': '), skillName = s => (s.in ? `${K.gemName(s.gem)} (${K.gemName(s.in)})` : K.gemName(s.gem)), linkName = s => `${K.gemName(s.gem)} → ${K.gemName(s.on)}`;
      const section = (title, s, name) => (s.both.length + s.a.length + s.b.length ? el('section', {}, el('h3', { textContent: title }), el('div', { className: 'dc-cols' }, ...[[_('Yalnız: {0}', A), s.a], [_('İkisinde de'), s.both], [_('Yalnız: {0}', B), s.b]].map(([head, all]) => [head, all.filter((r, i) => all.findIndex(x => name(x) === name(r)) === i)]).map(([head, rows]) => el('div', {}, el('h4', { textContent: `${head} (${rows.length})` }), el('ul', { className: 'dc-list' }, ...list(rows, r => el('li', { textContent: name(r) }), 10)))))) : null);
      const NEED = { level: _('Seviye'), str: 'Strength', dex: 'Dexterity', int: 'Intelligence', spirit: 'Spirit' };
      put(host, el('div', { className: 'dc-stagers' }, stager('mine', mine, code), stager('other', other, other.code || theirs)), el('div', { className: 'wb-chips' }, el('b', { textContent: _('Neye bakıyorsun?') }), ...GOAL.map(([key, text]) => button(text, () => { goal = key; draw(); }, 'wb-chip' + (goal === key ? ' on' : '')))), c.config.length ? el('p', { className: 'wb-note warn', textContent: _('İki kodun Configuration ayarları farklı ({0} ayar): PoB\'daki DPS sayıları doğrudan karşılaştırılamaz.', c.config.length) }) : null,
        section(_('Mekanikler'), c.mechanics, nm), goal ? null : section(_('Eşyalar'), c.items, itemName), !goal && c.items.differ.length ? el('section', {}, el('h3', { textContent: _('Adı aynı, satırları farklı eşyalar ({0})', c.items.differ.length) }), ...list(c.items.differ, i => fold(itemName(i), false, el('div', { className: 'dc-cols two' }, ...[[A, i.a], [B, i.b]].map(([who, rows]) => el('div', {}, el('h4', { textContent: who }), rows.length ? el('ul', { className: 'dc-list' }, ...rows.map(x => el('li', { lang: 'en', textContent: x }))) : note(_('Fazladan satırı yok.')))))), 6)) : null, goal ? null : section(_('Skill\'ler'), c.skills, skillName), goal ? null : section(_('Support\'lar (bağlı olduğu skill ile)'), c.supports, linkName), goal ? null : section(_('Keystone ve notable\'lar'), Object.fromEntries(Object.entries(c.nodes).map(([k, v]) => [k, v.filter(i => ['keystone', 'notable'].includes(tree.nodes[i]?.t))])), nodeName),
        !goal && c.needs.length ? el('section', {}, el('h3', { textContent: _('Gereksinimler') }), el('ul', { className: 'dc-list' }, ...c.needs.map(r => el('li', { textContent: `${NEED[r.key]}: ${r.a?.need ?? '–'} / ${r.b?.need ?? '–'}` })))) : null,
        !goal && c.config.length ? fold(_('Farklı Configuration ayarları'), false, el('ul', { className: 'dc-list' }, ...c.config.map(r => el('li', { textContent: `${r.key}: ${r.a ?? '–'} / ${r.b ?? '–'}` })))) : null, note(_('Hangisinin "daha iyi" olduğunu söylemiyoruz: bu, neyi istediğine ve sayılara bağlıdır.')));
    };
    dialog(_('İki build\'i karşılaştır'), 'dc', field, el('div', { className: 'wb-row' }, button(_('Karşılaştır'), () => run(field.value), 'wb-btn gold'), ...pack.stages.map((name, i) => (i === pack.stage ? null : button(_('Aynı kod: {0}', name), () => run(code, i, titleOf(pack)), 'wb-chip'))), ...saves.slice(0, 6).filter(e => e.code !== code).map(e => button(e.name, () => run(e.code, e.stage, e.name), 'wb-chip'))), said, host);
    if (!out) said.textContent = _('Önce ilk build\'in çözümlemesi bitmeli.'); else if (other) { theirs = other.code || ''; draw(); }
  }

  async function open() {
    if (!root()) return;
    mode = load(MODE) === 'expert' ? 'expert' : 'easy';
    const bar = document.querySelector('body>nav');
    if (bar && !open.seen) { open.seen = true; new ResizeObserver(() => root()?.style.setProperty('--navh', bar.offsetHeight + 'px')).observe(bar); }
    if (shell?.node.isConnected) return;
    put(root(), note(_('Çözümleyici hazırlanıyor…')));
    try { [tree] = await Promise.all([K.loadTree(), K.prepare(), MechanicText.ready()]); } catch { return put(root(), note(_('Çözümleyici açılamadı. Bağlantını kontrol edip sayfayı yenile.'))); }
    paintStart();
  }
  window.openDecode = open;
  // Build görüntüleyicinin düğmesi: açık kodu doğrudan çözümler.
  window.Decode = {
    // /build'in "Seviyeme göre eşya bul" düğmesi: aynı kodu açar, Ekipman sekmesindeki kutuya getirir.
    gear: async (text, at, name) => { const done = await window.Decode.from(text, at, name); if (shell?.node.isConnected) { show('gear'); shell.body.querySelector('.lg')?.scrollIntoView({ block: 'start' }); } return done; },
    // Build'lerim: son çözümlenen build, denemeleriyle birlikte.
    resume: async () => { navigate('/cozumle'); await open(); if (shell?.node.isConnected) return true; try { const old = JSON.parse(load(KEY, 'null')); return old?.code ? await start(old.code, { at: old.stage, name: old.name, keep: Array.isArray(old.changes) ? old.changes : [], tell: (said, bad) => { if (bad) paintStart(said, true); } }) : false; } catch { return false; } },
    from: async (text, at, name) => { navigate('/cozumle'); await open(); return start(text, { at, name, tell: (said, bad) => { if (bad) paintStart(said, true); } }); } };
})();
