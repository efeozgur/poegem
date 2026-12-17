/* Build planlayıcı (/build): karakter + seviye aralıklı adımlar. Her adımda skill/support düzenleyicisi (web/skilleditor.js).
   "Yol çiz": seçilen skill'lere göre pasif ağaç yolu (web/planner.js) seviye adımlarına bölünür (step.nodes = o adıma kadar alınan
   node'lar, birikimli). Her adımda "Eşya öner": o adımın seviyesine göre silah, yan el, zırh ve takılarda aranacak modlar ve
   adımın seviye aralığıyla "Ticarette ara" bağlantıları (web/items.js); sonuç kaydedilmez, tercihler poegems.itemprefs'te.
   Kayıt: localStorage['poegems.build'] (JSON). Oyun verisi sürümü değişirse silinen gem'ler düzenleyicide adıyla değil kimliğiyle görünür. */
(() => {
  const KEY = 'poegems.build', MAX_LEVEL = 100, MAX_STEPS = 12;
  let build = null, classes = [], loaded = false;
  const editors = [];

  // Sınıfların ana nitelikleri (elle yazılmış, veri kaynağımızdan doğrulanmadı); yalnızca skill seçicisini süzmek için.
  const CLASS_ATTRS = { Warrior: ['Strength'], Monk: ['Dexterity', 'Intelligence'], Mercenary: ['Strength', 'Dexterity'], Ranger: ['Dexterity'], Huntress: ['Dexterity'],
    Sorceress: ['Intelligence'], Witch: ['Intelligence'], Druid: ['Strength', 'Intelligence'], Duelist: ['Strength', 'Dexterity'], Shadow: ['Dexterity', 'Intelligence'] };
  const classAttrs = () => CLASS_ATTRS[build.cls] || null;
  // Oynanacak silah (skill listesini süzer, eşya önerisinin "otomatik" silahı olur). Anahtarlar skilleditor.js'teki weaponOk ile aynı.
  const BUILD_WEAPONS = [['', _('Fark etmez')], ['bow', _('Bow (yay)')], ['crossbow', _('Crossbow (arbalet)')], ['spear', _('Spear (mızrak)')],
    ['quarterstaff', 'Quarterstaff'], ['mace', 'Mace'], ['sword', _('Sword (kılıç)')], ['dagger', _('Dagger & Trap (hançer, tuzak)')], ['talisman', 'Talisman'], ['caster', _('Büyü (wand / staff)')]];
  const buildWeapon = () => build.weapon;

  // Eşya verisi (slot adları Türkçe yazılmış, data/items.json): adlar dile göre çevrilir.
  async function loadItems() {
    const data = await (await fetch('/api/items')).json();
    for (const slot of Object.values(data.slots || {})) slot.name = _(slot.name);
    return data;
  }
  const CHECKPOINTS = [10, 20, 30, 50, 70, 90];          // "Yol çiz" bu seviyelerde adım keser
  const DEFENSE = [[_('Hasar ağırlıklı'), 0.1], [_('Dengeli'), 0.35], [_('Dayanıklı'), 0.8]];
  let plan = null;                                        // { data, graph }: ağaç verisi, ilk "Yol çiz"de yüklenir
  const fresh = () => ({ v: 1, name: '', cls: '', weapon: '', asc: '', ascAuto: false, skills: [], defense: 0.35, excluded: [], keys: [], sockets: [], imported: null, steps: [step(1, 10, _('Başlangıç'))] });
  // auto: true = adımın skill'leri plandan türetildi ("Yol çiz" yeniden çizince plana uyar); false = kullanıcı elle düzenledi (yeniden çizilince korunur).
  const step = (from, to, title) => ({ from, to, title, note: '', skills: [], nodes: [], gear: {}, auto: true });
  const say = text => { $('build-msg').textContent = text; };
  const save = () => localStorage.setItem(KEY, JSON.stringify(build));

  // Silinmiş gem kimlikleri ayıklanır; kalanlar düzenleyicinin beklediği biçime tamamlanır.
  const cleanSkills = list => (Array.isArray(list) ? list : []).filter(k => byId.has(k.gem)).slice(0, SkillEditor.MAX_SKILLS).map(k => ({
    gem: k.gem, level: clamp(+k.level || 1, 1, 40),
    supports: [...new Set((k.supports || []).filter(id => byId.has(id)))].slice(0, SkillEditor.MAX_SUPPORTS),
    slots: clamp(+k.slots || SkillEditor.DEFAULT_SLOTS, 1, SkillEditor.MAX_SUPPORTS),
    goals: (k.goals || []).filter(g => SkillEditor.GOALS.some(([key]) => key === g)),
    role: ['main', 'side', 'utility'].includes(k.role) ? k.role : 'main',
  }));
  // Adımın skill'leri elle mi düzenlendi? Bayrak varsa ona bakılır; eski kayıtta (bayraksız) planın skill'lerinden (seviye hariç) farklıysa elle sayılır.
  const skillKey = k => [k.gem, [...k.supports].join('+'), k.slots, [...(k.goals || [])].join('+'), k.role].join('|');
  const sameAsPlan = list => list.length === build.skills.length && list.every((k, i) => skillKey(k) === skillKey(build.skills[i]));
  const isEdited = s => s.auto === false || (s.auto === undefined && s.skills.length > 0 && !sameAsPlan(s.skills));
  // Planın skill'lerinin kopyası; gem seviyesi o adımın karakter seviyesine kırpılır (details: gem kimliği -> /api/gem yanıtı).
  const planSkills = (level, details) => JSON.parse(JSON.stringify(build.skills)).map(k => {
    const gem = details.get(k.gem);
    if (gem) k.level = Math.min(k.level, SkillEditor.bestLevel(gem, level));
    return k;
  });
  async function gemDetails() {
    const details = new Map();
    for (const skill of build.skills) { try { details.set(skill.gem, await getGem(skill.gem)); } catch { /* seviye olduğu gibi kalır */ } }
    return details;
  }
  // İçe aktarılan karakterin seviyesi ve eşyaları (yalnız bu tarayıcıda; yayınlanan build'e gitmez).
  function cleanImported(data) {
    if (!data || !Array.isArray(data.items)) return null;
    const str = v => String(v || '').slice(0, 200);
    const mods = list => (Array.isArray(list) ? list : []).slice(0, 20).map(m => ({ text: str(m.text), tags: (Array.isArray(m.tags) ? m.tags : []).slice(0, 4).map(str) }));
    return { level: clamp(+data.level || 1), items: data.items.slice(0, 30).map(i => ({ slot: str(i.slot), rarity: str(i.rarity), name: str(i.name), base: str(i.base),
      req: +i.req || 0, corrupted: !!i.corrupted, runes: (Array.isArray(i.runes) ? i.runes : []).slice(0, 6).map(str), implicits: mods(i.implicits), mods: mods(i.mods) })) };
  }
  function normalize(data) {
    const b = fresh();
    if (!data || data.v !== 1 || !Array.isArray(data.steps)) return b;
    b.name = String(data.name || '').slice(0, 80);
    b.cls = String(data.cls || '');
    b.weapon = BUILD_WEAPONS.some(([id]) => id === data.weapon) ? data.weapon : '';
    b.asc = String(data.asc || '');
    b.ascAuto = !!data.ascAuto;
    b.skills = cleanSkills(data.skills);
    b.defense = DEFENSE.some(([, v]) => v === data.defense) ? data.defense : 0.35;
    if (data.reasons && typeof data.reasons === 'object') b.reasons = Object.fromEntries(Object.entries(data.reasons).slice(0, 400).map(([k, v]) => [k, String(v).slice(0, 200)]));
    if (Array.isArray(data.ranking)) b.ranking = data.ranking.slice(0, 6).map(r => ({ id: String(r.id), name: String(r.name), total: +r.total || 0 }));
    b.excluded = (Array.isArray(data.excluded) ? data.excluded : []).map(String).slice(0, 200);
    b.keys = (Array.isArray(data.keys) ? data.keys : []).map(String).slice(0, 6);   // yola eklenmesi istenen keystone'lar
    b.sockets = (Array.isArray(data.sockets) ? data.sockets : []).map(String).slice(0, 8);   // yola eklenmesi istenen mücevher soketleri
    b.imported = cleanImported(data.imported);
    b.steps = data.steps.slice(0, MAX_STEPS).map(s => ({
      from: clamp(+s.from || 1), to: clamp(+s.to || 1), title: String(s.title || '').slice(0, 80), note: String(s.note || '').slice(0, 2000),
      skills: cleanSkills(s.skills),
      nodes: Array.isArray(s.nodes) ? s.nodes.map(String).slice(0, 400) : [], gear: s.gear && typeof s.gear === 'object' ? s.gear : {},
      auto: s.auto === true || s.auto === false ? s.auto : undefined,   // eski kayıtlarda yok: isEdited() skill'lere bakıp karar verir
    }));
    if (!b.steps.length) b.steps = fresh().steps;
    for (const s of b.steps) if (s.to < s.from) s.to = s.from;
    return b;
  }
  const clamp = (n, lo = 1, hi = MAX_LEVEL) => Math.min(hi, Math.max(lo, Math.round(n)));

  /* ---- seviye aralığı denetimi ---- */
  function rangeProblems() {
    const sorted = [...build.steps].sort((a, b) => a.from - b.from);
    const out = [];
    sorted.forEach((s, i) => {
      const next = sorted[i + 1];
      if (next && next.from <= s.to) out.push(_('"{0}" ile "{1}" seviye aralıkları çakışıyor.', label(s), label(next)));
      else if (next && next.from > s.to + 1) out.push(_('Sv {0}-{1} arası hiçbir adımda yok.', s.to + 1, next.from - 1));
    });
    return out;
  }
  const label = s => s.title || _('Sv {0}-{1}', s.from, s.to);

  /* ---- Plan ekranı: zaman çizelgesi (adım seçici) + seçili adımın tek kartı, alt sekmelerle ---- */
  let stepIdx = 0, subtab = 'agac';
  /* ---- DPS tahmini (server.py /api/dps -> Path of Building motoru) ----
     Eşya varsayımı: adımın seviyesi için sitenin önerdiği modlar (silah, yan el, zırh, takı), her biri aralığının ortasıyla. Motor yoksa blok görünmez. */
  let dpsReady = null;                                     // null: henüz sorulmadı
  const dpsState = new Map();                              // adım -> { result, msg, sig, enemy }
  const number = n => Math.round(n).toLocaleString('tr-TR');
  async function computeDps(s) {
    const state = dpsState.get(s);
    const skills = (s.skills.length ? s.skills : build.skills).slice(0, 12);
    if (!s.nodes.length) { state.msg = _('Önce "Yol çiz" ile pasif ağaç yolunu çıkar.'); state.result = null; return paintDps(s); }
    if (!skills.some(k => k.role !== 'utility')) { state.msg = _('Önce en az bir hasar veren skill ekle.'); state.result = null; return paintDps(s); }
    state.msg = _('Hesaplanıyor…');
    state.result = null;
    paintDps(s);
    try {
      await ensurePlan();
      if (!itemData) itemData = await loadItems();
      const profile = await profileOf(skills);
      const { weapon, offhand } = weaponsFor(skills);
      const slots = [weapon, offhand, ...slotsOf('armour')].filter(Boolean);
      const gear = Items.recommend({ items: itemData, profile, defense: build.defense, level: s.to, kind: prefs.kind, slots })
        .map(r => ({ slot: r.slot, mods: [...r.prefixes, ...r.suffixes].map(m => [m.group, m.lvl]) }));
      const response = await fetch('/api/dps', { method: 'POST', body: JSON.stringify({
        cls: build.cls, asc: build.asc, level: s.to, nodes: s.nodes, kind: prefs.kind, gear, conditions: state.enemy ? ['frozen', 'ignited'] : [],
        skills: skills.map(k => ({ gem: k.gem, level: k.level, supports: k.supports })) }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || _('hesaplanamadı'));
      state.result = { ...data, names: skills.map(k => byId.get(k.gem)?.name || k.gem), roles: skills.map(k => k.role) };
      state.sig = dpsSignature(s);
      state.msg = '';
    } catch (error) { state.msg = _('DPS hesaplanamadı: {0}', error.message); }
    paintDps(s);
  }
  const dpsSignature = s => JSON.stringify([build.cls, build.asc, s.to, s.nodes, s.skills.length ? s.skills : build.skills, prefs.kind, prefs.weapon, prefs.offhand, build.weapon]);
  function fillDps(s, host) {
    const state = dpsState.get(s), r = state.result;
    const stale = r && state.sig !== dpsSignature(s);
    const enemy = el('input', { type: 'checkbox', checked: !!state.enemy });
    enemy.onchange = () => { state.enemy = enemy.checked; if (state.result) computeDps(s); };
    const rows = r ? r.skills.map((k, i) => ({ ...k, name: r.names[i], role: r.roles[i] })).filter(k => k.role !== 'utility').map(k => el('li', {},
      el('b', { textContent: k.name }), ' · ',
      k.why ? el('span', { className: 'sub', textContent: _('hesaplanamadı (PoB: {0})', k.why) })
        : k.minion !== null ? el('span', { textContent: `minion DPS ${number(k.minion)}` })
          : el('span', { textContent: k.average ? _('vuruş başına ortalama hasar {0}', number(k.dps)) : `DPS ${number(k.dps)}` }),
      k.missing ? el('span', { className: 'sub', textContent: _(' · PoB tanımadı: {0}', k.missing) }) : null)) : [];
    put(host,
      el('div', { className: 'stepactions' }, el('button', { className: 'chip primary', textContent: _('DPS tahmini'), onclick: () => computeDps(s),
        title: _('Sv {0} için Path of Building ile hesaplar', s.to) }),
      el('label', { className: 'sub' }, enemy, _(' Düşman donmuş ve yanıyor'))),
      state.msg ? el('p', { className: 'sub', textContent: state.msg }) : null,
      r ? el('ul', { className: 'dpslist' }, ...rows) : null,
      r ? el('p', { className: 'sub', textContent: `Life ${number(r.life)}${r.energyShield ? ` · Energy Shield ${number(r.energyShield)}` : ''}` }) : null,
      stale ? el('p', { className: 'sub', textContent: _('⚠ Build değişti: yeniden hesapla.') }) : null,
      r ? el('p', { className: 'sub', textContent: _('Path of Building motoruyla, Sv {0}. Varsayım: bu seviyede önerilen modların hepsi silah, zırh ve takılarında var (orta değerlerle); mücevher yok. ', s.to)
        + _('Skill\'ler ayrı ayrı hesaplanır, toplanmaz. Vuruş başına gösterilenlerde (tuzak vb.) PoB saniyelik değer vermez. PoB her etkiyi hesaplamaz; oyunda doğrulanmadı.') }) : null);
  }
  function paintDps(s) { const host = dpsState.get(s)?.host; if (host?.isConnected) fillDps(s, host); }
  function dpsBlock(s) {
    const host = el('div', { className: 'gearbox', hidden: true });
    const state = dpsState.get(s) || {};
    dpsState.set(s, state);
    state.host = host;
    dpsReady ??= fetch('/api/dps').then(r => r.json()).then(d => !!d.ok).catch(() => false);
    dpsReady.then(ok => { if (ok) { host.hidden = false; fillDps(s, host); } });
    return host;
  }

  const SUBTABS = [['agac', _('Pasif ağaç')], ['esya', _('Eşyalar')], ['mucevher', _('Mücevher')], ['skill', _('Skill\'ler')], ['not', _('Notlar')]];

  function stepView(s, i) {
    const num = (value, min, onchange) => {
      const input = el('input', { type: 'number', className: 'lvl', min, max: MAX_LEVEL, value });
      input.onchange = () => onchange(clamp(+input.value || min));
      return input;
    };
    const title = el('input', { className: 'box', value: s.title, placeholder: _('Adım adı (örn. Başlangıç)'), maxLength: 80 });
    title.oninput = () => { s.title = title.value; save(); };
    const head = el('div', { className: 'stephead' },
      el('span', { className: 'sub', textContent: _('Adım {0}', i + 1) }), el('label', { className: 'sub' }, _('Sv '),
        num(s.from, 1, v => { s.from = v; if (s.to < v) s.to = v; gear.delete(s); save(); draw(); }), ' – ',
        num(s.to, 1, v => { s.to = Math.max(v, s.from); gear.delete(s); save(); draw(); })),
      title,
      el('button', { className: 'mini', textContent: '✕', title: _('Adımı sil'), disabled: build.steps.length < 2,
        onclick: () => { if (confirm(_('Bu adım silinsin mi?'))) { build.steps.splice(i, 1); stepIdx = Math.min(i, build.steps.length - 1); save(); draw(); } } }));
    const tabs = el('div', { className: 'wz-tabs', role: 'tablist' }, ...SUBTABS.map(([id, text]) => el('button', {
      className: 'wz-tab' + (subtab === id ? ' on' : ''), textContent: text, role: 'tab', ariaSelected: String(subtab === id),
      onclick: () => { subtab = id; draw(); } })));
    let body;
    if (subtab === 'agac') {
      body = el('div', {}, treeBlock(s), s.nodes.length ? el('div', { className: 'stepactions' }, el('button', { className: 'chip', textContent: _('Ağaçta göster'),
        title: _('Bu adıma kadar alınan node\'ları pasif ağaç sayfasında açar'),
        onclick: () => { Tree.pending = { cls: build.cls, asc: build.asc, nodes: s.nodes, skills: s.skills.map(k => ({ gem: k.gem, level: k.level, supports: [...k.supports] })) }; navigate('/agac'); } })) : null);
    } else if (subtab === 'esya') {
      body = el('div', {}, importedBlock(), el('p', { className: 'sub', textContent: _('Sv {0}-{1} için silah, yan el, zırh ve takılarda aranacak modları ve "Ticarette ara" bağlantılarını gösterir. Zırh türü, silah ve lig seçimleri Ekipman ekranında.', s.from, s.to) }),
        el('div', { className: 'stepactions' }, el('button', { className: 'chip primary', textContent: _('Eşya öner'), onclick: () => suggestItems(s),
          title: _('Sv {0}-{1} için eşya önerisi', s.from, s.to) }), el('button', { className: 'chip', textContent: _('Ekipman ayarları'), onclick: () => goTo('ekipman') })),
        gearBlock(s));
    } else if (subtab === 'mucevher') {
      const n = socketsIn(s), total = SOCKETS_TOTAL();
      body = el('div', {}, el('p', { className: 'sub', textContent: _('Pasif ağaçtaki mücevher soketlerine takılır; normal (Ruby, Emerald, Sapphire, Diamond, Time-Lost) ya da unique olabilir. ')
        + (n === null ? _('Yol çizilince yolundaki soket sayısı görünür.') : _('Bu adıma kadar yolunda {0} mücevher soketi var (ağaçta toplam {1}).', n, total)) }),
        socketTimeline(s),
        el('div', { className: 'stepactions' }, el('button', { className: 'chip primary', textContent: _('Mücevher öner'), onclick: () => suggestJewels(s),
          title: _('Skill\'lerine göre mücevher modlarını ve unique mücevherleri gösterir') })),
        jewelBlock(s));
    } else if (subtab === 'skill') {
      const host = el('div', { className: 'build-skills' });
      // Bu düzenleyicideki her değişiklik adımı "elle düzenlendi" yapar: Yol çiz / Yola ekle bu adımın skill'lerine dokunmaz.
      const editor = SkillEditor.create(host, { skills: () => s.skills, onChange: () => { s.auto = false; edited.hidden = false; save(); }, say, charLevel: () => s.to, attrs: classAttrs, weapon: buildWeapon });
      editors.push(editor);
      editor.draw();
      const previous = build.steps[i - 1];
      const copy = previous?.skills.length ? el('button', { className: 'chip', textContent: _('Önceki adımın skill\'lerini kopyala'),
        title: _('Önceki adımdaki skill ve support\'ları bu adıma kopyalar (var olanların yerine geçer).'),
        onclick: () => {
          if (s.skills.length && !confirm(_('Bu adımdaki skill\'ler önceki adımınkilerle değişsin mi?'))) return;
          s.skills = JSON.parse(JSON.stringify(previous.skills));
          s.auto = false;
          save();
          draw();
        } }) : null;
      // Elle düzenlenmiş adımda: korunduğunu söyler, planın skill'lerine dönme yolu verir.
      const edited = el('div', { className: 'sub stepauto', hidden: !isEdited(s) }, _('Bu adımın skill\'leri elle düzenlendi: yol yeniden çizilince korunur, plana sonradan eklenen skill\'leri almaz. '),
        el('button', { className: 'chip', textContent: _('Plan skill\'lerine dön'), title: _('Bu adımın skill ve support\'larını Skill\'ler ekranındaki plan skill\'leriyle yeniden doldurur'),
          onclick: async () => {
            if (!confirm(_('Bu adımın skill\'leri plandakilerle değişsin mi?'))) return;
            s.skills = planSkills(s.to, await gemDetails());
            s.auto = true;
            save();
            draw();
          } }));
      body = el('div', {}, edited, host, copy);
    } else {
      const note = el('textarea', { className: 'box', rows: 6, placeholder: _('Bu adım için notların (neyi neden alıyorsun, ne zaman geçersin…)'), maxLength: 2000 });
      note.value = s.note;
      note.oninput = () => { s.note = note.value; save(); };
      body = el('div', {}, note);
    }
    return el('section', { className: 'buildstep wz-stepcard' }, head, tabs, body, dpsBlock(s));
  }

  function renderPlan() {
    stepIdx = Math.max(0, Math.min(stepIdx, build.steps.length - 1));
    const problems = rangeProblems();
    const timeline = el('div', { className: 'wz-time', role: 'tablist', ariaLabel: _('Seviye adımları') },
      ...build.steps.map((s, i) => el('button', { className: 'wz-t' + (i === stepIdx ? ' on' : '') + (s.nodes.length ? ' has' : ''), role: 'tab', ariaSelected: String(i === stepIdx),
        textContent: _('Sv {0}-{1}', s.from, s.to), title: s.title || '', onclick: () => { stepIdx = i; draw(); } })),
      el('button', { className: 'wz-t add', textContent: _('+ Adım'), disabled: build.steps.length >= MAX_STEPS, title: _('Yeni bir seviye adımı ekler'),
        onclick: () => {
          const last = [...build.steps].sort((a, b) => b.to - a.to)[0];
          const from = Math.min(MAX_LEVEL, (last?.to || 0) + 1);
          build.steps.push(step(from, Math.min(MAX_LEVEL, from + 9), _('Adım {0}', build.steps.length + 1)));
          stepIdx = build.steps.length - 1;
          save();
          draw();
        } }));
    return el('div', {},
      el('h2', { className: 'wz-h', textContent: _('Seviye planın') }),
      el('p', { className: 'wz-lead', textContent: _('Her seviye aralığı için pasif ağaç, eşya, skill ve notların burada. Bir aralık seç, sekmelerden birini aç.') }),
      timeline, ...problems.map(text => el('div', { className: 'sub warn', textContent: '⚠ ' + text })),
      stepView(build.steps[stepIdx], stepIdx), publishBlock());
  }

  /* ---- Yayınlama: build sunucuya (/api/build) kaydedilir, kısa link (/b/<kod>) ve silme anahtarı döner ----
     Anahtar yalnızca bu tarayıcıda (localStorage['poegems.published']) durur; kaybolursa yayın silinemez. Adım eşya sonuçları (gear)
     ve "neden" satırları (reasons) gönderilmez; sunucu her alanı yeniden doğrular (buildstore.py). */
  const PUB_KEY = 'poegems.published';
  const pubList = () => {
    try {
      const v = JSON.parse(localStorage.getItem(PUB_KEY) || '[]');
      return Array.isArray(v) ? v.filter(p => p && typeof p.id === 'string' && typeof p.secret === 'string').slice(0, 20) : [];
    } catch { return []; }
  };
  const pubSave = list => { try { localStorage.setItem(PUB_KEY, JSON.stringify(list.slice(0, 20))); } catch { /* kalıcı olmasa da çalışır */ } };
  const pubUrl = id => location.origin + L('/b/' + id);
  function publishBlock() {
    const host = el('section', { className: 'wz-stepcard pub' });
    const drawPub = () => {
      const list = pubList();
      const button = el('button', { className: 'chip primary', textContent: _('Yayınla ve link al'), disabled: !build.cls,
        title: build.cls ? _('Build\'ini sunucuya kaydeder, herkesin açabileceği bir link verir') : _('Önce sınıf seç'),
        onclick: async () => {
          button.disabled = true;
          say(_('Yayınlanıyor…'));
          try {
            const body = JSON.stringify({ ...build, reasons: undefined, imported: undefined, steps: build.steps.map(s => ({ ...s, gear: {} })) });
            const r = await fetch('/api/build', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body });
            const reply = await r.json().catch(() => ({}));
            if (r.status === 429) throw new Error(_('Şu an çok fazla yayın var, biraz sonra tekrar dene.'));
            if (!r.ok || !reply.id) throw new Error(r.status === 400 ? _('Build yayınlanamadı (çok büyük ya da geçersiz).') : _('Build yayınlanamadı, biraz sonra tekrar dene.'));
            pubSave([{ id: reply.id, secret: reply.secret, name: build.name || `${build.cls} build'i`, at: Date.now() }, ...pubList()]);
            drawPub();
            await shareLink(pubUrl(reply.id), build.name || _('Exilepedia build'), say);
          } catch (error) {
            say(error.message);
            button.disabled = !build.cls;
          }
        } });
      put(host, el('h3', { className: 'wz-h', textContent: _('Yayınla ve paylaş') }),
        el('p', { className: 'sub', textContent: _('Build\'in (sınıf, skill\'ler, pasif ağaç yolu, adım notları) sunucuya kaydedilir ve kısa bir link alırsın. Linki bilen herkes açabilir, arama motorlarında çıkmaz. Notlarına kişisel bilgi yazma.') }),
        el('div', { className: 'stepactions' }, button),
        list.length ? el('div', { className: 'pub-list' }, el('div', { className: 'sub', textContent: _('Yayınladıkların (silme anahtarı bu tarayıcıda saklanır):') }), ...list.map(p => el('div', { className: 'pub-row' },
          el('a', { href: L('/b/' + p.id), textContent: p.name || p.id }),
          el('button', { className: 'chip', textContent: _('Linki kopyala'), onclick: () => shareLink(pubUrl(p.id), p.name, say) }),
          el('button', { className: 'chip', textContent: _('Yayından kaldır'), onclick: async () => {
            if (!confirm(_('Bu yayın silinsin mi? Link çalışmaz olur.'))) return;
            let note = _('Yayın kaldırıldı.');
            try {
              const r = await fetch('/api/build/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: p.id, secret: p.secret }) });
              if (!r.ok) note = _('Sunucuda bulunamadı ya da anahtar geçersiz; listeden çıkarıldı.');
            } catch { return say(_('Sunucuya ulaşılamadı, yayın kaldırılamadı.')); }
            pubSave(pubList().filter(q => q.id !== p.id));
            say(note);
            drawPub();
          } })))) : null);
    };
    drawPub();
    return host;
  }

  /* ---- pasif ağaç yolu (web/planner.js) ---- */
  async function ensurePlan() {
    if (plan) return plan;
    const response = await fetch('/api/tree');
    if (!response.ok) throw new Error(_('Ağaç verisi yok.'));
    const data = await response.json();
    plan = { data, graph: Planner.makeGraph(data) };
    return plan;
  }
  // Gem açıklaması + seviye-1 stat satırları (goals.py ile aynı kaynak), planlayıcının skill profili için.
  const gemText = gem => {
    const effect = gem?.effects?.[0], set = effect?.sets?.[0];
    return ((effect?.description || '') + ' ' + (set ? (Object.values(set.lines)[0] || []).join(' ') : '')).trim();
  };
  const LIFE_COST_SUPPORTS = ['Lifetap', 'Atalui\'s Bloodletting'];   // Mana maliyetini Life'a çeviren support'lar
  // Kritik vuramaz: skill'in kendi metni, Controlled Destruction support'u ya da Resolute Technique keystone'u.
  const cannotCrit = (gem, skill) => (gem?.effects || []).some(e => (e.sets || []).some(s => (Object.values(s.lines || {})[0] || []).some(l => /^Cannot deal Critical Hits/i.test(l))))
    || skill.supports.some(id => byId.get(id)?.name === 'Controlled Destruction')
    || build.keys.some(id => plan?.data.nodes[id]?.s?.some(l => /never deal critical/i.test(l)));
  // Hasar dönüştürme satırları ilk set'te olmayabilir: bütün efekt ve set'lerden toplanır.
  const conversions = gem => (gem?.effects || []).flatMap(e => (e.sets || []).flatMap(s => Object.values(s.lines || {})[0] || []))
    .filter(line => /Converts \d+% of Physical damage/i.test(line));
  // Planlayıcının ve keystone önerisinin kullandığı skill listesi (etiket, metin, rol, hedefler, silah).
  async function skillList(skills) {
    const list = [];
    for (const skill of skills) {
      const meta = byId.get(skill.gem);
      let gem = null;
      try { gem = await getGem(skill.gem); } catch { /* metin olmadan etiketlerle devam */ }
      const goals = new Set(skill.goals);
      skill.supports.forEach(id => (byId.get(id)?.goals || []).forEach(g => goals.add(g)));
      list.push({ name: meta?.name, type: meta?.type, tags: meta?.tags || [], text: gemText(gem), converts: conversions(gem), lifeCost: skill.supports.some(id => LIFE_COST_SUPPORTS.includes(byId.get(id)?.name)), noCrit: cannotCrit(gem, skill), role: skill.role, goals: [...goals], weapon: meta?.weapon || '', hand: build.weapon });
    }
    return list;
  }
  async function profileOf(skills) { return Planner.profile(await skillList(skills)); }

  /* ---- Hazır bir karakterden başla: kullanıcı poe.ninja'da (ya da PoB'da) kodu kendisi kopyalar; site oradan veri çekmez ---- */
  const slug = text => text.toLowerCase().replace(/[^a-z0-9]+/g, '');
  function ninjaUrl() {
    const cls = classes.find(c => c.name === build.cls);
    const who = cls?.asc.find(a => a.id === build.asc)?.name || build.cls;
    const main = byId.get((build.skills.find(k => k.role === 'main') || {}).gem)?.name;
    const query = new URLSearchParams();
    if (who) query.set('class', who);
    if (main) query.set('skills', main);
    const text = query.toString();
    return `https://poe.ninja/poe2/builds/${slug(prefs.league) || 'standard'}` + (text ? '?' + text : '');
  }

  async function importCharacter(code) {
    const text = code.replace(/\s+/g, '');
    if (/^https?:/i.test(text)) throw new Error('link');
    if (!Pob.isCode(text)) throw new Error('pob');
    const xml = await Pob.inflate(text);
    const { data, graph } = await ensurePlan();
    const got = Pob.read(xml, data, index, { maxSkills: SkillEditor.MAX_SKILLS, maxSupports: SkillEditor.MAX_SUPPORTS });
    if ((build.skills.length || hasPath()) && !confirm(_('Mevcut build\'in yerine içe aktarılan karakter gelsin mi?'))) return null;

    // Aynı skill iki grupta olabilir: en çok support'lu olan kalır. Ana grup "Ana", diğer vuran skill'ler "Yan", kalanı "Hasarsız".
    const best = new Map();
    for (const k of got.skills) if (!best.has(k.gem) || best.get(k.gem).supports.length < k.supports.length) best.set(k.gem, k);
    const role = id => id === got.mainGem ? 'main' : ['Attack', 'Spell'].includes(byId.get(id)?.type) ? 'side' : 'utility';
    const skills = cleanSkills([...best.values()].map(k => ({ ...k, slots: SkillEditor.MAX_SUPPORTS, goals: [], role: role(k.gem) })))
      .sort((a, b) => (b.role === 'main') - (a.role === 'main'));

    const made = fresh();
    const cls = got.cls, asc = cls.asc.find(a => a.id === got.asc) || null;
    made.cls = cls.name;
    made.asc = got.asc;
    made.skills = skills;
    made.defense = build.defense;
    made.name = [asc?.name || cls.name, byId.get(got.mainGem)?.name].filter(Boolean).join(' · ');
    made.imported = cleanImported({ level: got.level || 90, items: got.items });

    // Ağaç: ikinci silah setine özel node'lar ayrılır, kalanı bağlantılı bir sıraya konup seviye adımlarına bölünür.
    const second = new Set(got.weaponSet2);
    const taken = got.nodes.filter(id => !second.has(id));
    build = made;
    const profile = await profileOf(skills);
    const score = id => Planner.statsOf(data, cls, asc, id).reduce((sum, line) => sum + Planner.lineScore(line, profile, build.defense)[0], 0);
    const main = Planner.orderNodes(data, graph, cls.start, taken.filter(id => !data.nodes[id].a), score);
    const ascOrder = asc ? Planner.orderNodes(data, graph, asc.start, taken.filter(id => data.nodes[id].a === asc.id), score) : [];
    const level = made.imported.level;
    const levels = [...CHECKPOINTS.filter(l => l < level), level];
    const details = await gemDetails();
    let from = 1;
    made.steps = levels.map(to => {
      const s = step(from, to, _('Sv {0}-{1}', from, to));
      s.nodes = to === level ? [...main, ...ascOrder] : [...main.slice(0, Planner.pointsAt(to)), ...ascOrder.slice(0, Planner.ascPointsAt(to))];
      s.skills = planSkills(to, details);
      from = to + 1;
      return s;
    });
    jewels.clear(); gear.clear(); seen.clear(); dpsState.clear();
    stepIdx = made.steps.length - 1;
    subtab = 'agac';
    save();

    const notes = [_('Karakter aktarıldı: {0}, Sv {1}, {2} skill, {3} node, {4} eşya.', asc?.name || cls.name, level, skills.length, main.length + ascOrder.length, made.imported.items.length),
      _('Seviye adımlarındaki node sırası tahmindir; son adım karakterin kendisidir.')];
    if (second.size) notes.push(_('İkinci silah setine özel {0} node alınmadı.', got.nodes.length - taken.length));
    if (got.report.missing) notes.push(_('{0} node bu ağaç sürümünde yok, atlandı.', got.report.missing));
    if (got.report.unknownGems) notes.push(_('{0} gem bulunamadı.', got.report.unknownGems));
    return notes.join(' ');
  }

  const IMPORT_ERRORS = { poe1: _('Bu bir Path of Exile 1 build\'i. Yalnız Path of Exile 2 (Path of Building 2) build\'leri yüklenebilir.'),
    link: _('Bu bir bağlantı. Karakter sayfasındaki "Import code for Path of Building" kodunu yapıştır.'), tarayıcı: _('Tarayıcın bu kodu açamıyor, güncel bir tarayıcı dene.') };
  function importCard() {
    const box = el('textarea', { className: 'box', rows: 2, placeholder: _('Kopyaladığın Path of Building kodunu buraya yapıştır'), ariaLabel: _('Path of Building kodu') });
    const message = el('p', { className: 'sub', ariaLive: 'polite' });
    const run = el('button', { type: 'button', className: 'chip primary', textContent: _('İçe aktar') });
    run.onclick = async () => {
      if (!box.value.trim()) return;
      run.disabled = true;
      message.textContent = _('Okunuyor…');
      try {
        const note = await importCharacter(box.value);
        if (note === null) message.textContent = '';
        else { goTo('plan'); say(note); }
      } catch (error) { message.textContent = IMPORT_ERRORS[error.message] || _('Path of Building kodu okunamadı.'); }
      run.disabled = false;
    };
    const link = el('a', { className: 'chip', textContent: _('poe.ninja\'da ara ↗'), target: '_blank', rel: 'noopener', href: ninjaUrl() });
    return el('section', { className: 'wz-import' }, el('h3', { textContent: _('Hazır bir karakterden başla') }),
      el('p', { className: 'sub', textContent: _('1) poe.ninja\'da bir karakter seç. 2) Karakter sayfasındaki "Import code for Path of Building" kodunu kopyala. 3) Aşağıya yapıştır: sınıf, seviye, skill\'ler, pasif ağaç ve eşyalar gelir. Arama, seçtiğin sınıf, ascendancy ve ana skill ile açılır.') }),
      el('div', { className: 'stepactions' }, link), box, el('div', { className: 'stepactions' }, run), message);
  }

  // Karakterin taktığı eşyalar (Plan > Eşyalar).
  const SLOT_NAMES = { 'Weapon 1': _('Silah'), 'Weapon 2': _('Yan el'), Helmet: _('Kask'), 'Body Armour': _('Gövde zırhı'), Gloves: _('Eldiven'), Boots: _('Bot'),
    Amulet: _('Kolye'), 'Ring 1': _('Yüzük'), 'Ring 2': _('Yüzük'), Belt: _('Kemer'), Jewel: _('Mücevher') };
  function importedBlock() {
    if (!build.imported?.items.length) return null;
    const line = (mod, cls) => {
      const span = el('li', { className: cls, textContent: mod.text });
      if (SITE_LANG === 'tr') translate(mod.text).then(r => { if (r.tr) span.textContent = r.tr; }, () => {});
      return span;
    };
    const card = item => {
      const rec = itemData ? Items.matchItem(itemData, item) : null;
      const url = item.rarity === 'UNIQUE' ? Items.uniqueUrl(item.name, item.base, prefs.league)
        : rec && rec.prefixes.length ? Items.tradeUrl(rec, prefs.league, Math.max(1, rec.prefixes.length - 1)) : '';
      return el('div', { className: 'itemcard own r-' + item.rarity.toLowerCase() },
        el('small', { className: 'sub', textContent: SLOT_NAMES[item.slot] || (/^Charm/.test(item.slot) ? 'Charm' : /^Flask/.test(item.slot) ? 'Flask' : item.slot) }),
        el('b', { textContent: item.name }), item.base ? el('small', { textContent: item.base }) : null,
        el('ul', {}, ...item.implicits.map(m => line(m, 'implicit')), ...item.mods.map(m => line(m, m.tags.join(' ')))),
        url ? el('a', { className: 'chip', textContent: _('Ticarette ara'), target: '_blank', rel: 'noopener', href: url }) : null,
        url && item.rarity !== 'UNIQUE' && rec.unmatched ? el('small', { className: 'sub', textContent: _('{0} mod aramaya eklenemedi.', rec.unmatched) }) : null);
    };
    return el('div', {}, el('h4', { textContent: _('Karakterin eşyaları (Sv {0})', build.imported.level) }),
      el('div', { className: 'itemgrid' }, ...build.imported.items.map(card)));
  }

  async function drawPath() {
    if (!build.cls) return say(_('Önce sınıf seç.'));
    const skills = build.skills.filter(k => k.role !== 'utility');
    if (!skills.length) return say(_('En az bir hasar veren skill ekle (rolü "Hasarsız" olmasın).'));
    if (build.imported && hasPath() && !confirm(_('Bu yol içe aktarılan karakterin yolu. Üzerine yeni bir öneri yolu çizilsin mi?'))) return;
    say(_('Yol hesaplanıyor…'));
    let tree;
    try { tree = await ensurePlan(); } catch (error) { return say(error.message); }
    const { data, graph } = tree;
    const cls = data.classes.find(c => c.name === build.cls);
    if (!cls) return say(_('Bu sınıf ağaç verisinde yok.'));
    // Support'u olmayan skill'lere oyunun önerdiklerinden (ve hedeflerinden) takılır; kullanıcının seçtiği support'lara dokunulmaz.
    // Hangi eski adımların skill'leri elle düzenlenmiş: plan skill'lerine support doldurulmadan ÖNCE sınıflanır (eski kayıtlar planla karşılaştırılır).
    const wasEdited = new Map(build.steps.map(o => [o, isEdited(o)]));
    let filled = 0;
    for (const skill of build.skills) {
      if (skill.supports.length) continue;
      let gem = null;
      try { gem = await getGem(skill.gem); } catch { continue; }
      const { picks } = SkillEditor.pickSupports(skill, gem, { others: build.skills.filter(k => k !== skill) });
      skill.supports.push(...picks);
      filled += picks.length;
    }
    const profile = await profileOf(build.skills);
    const base = { data, graph, cls, profile, defense: build.defense, exclude: new Set(build.excluded) };
    const ranked = Planner.rankAscendancies(base);
    if ((build.ascAuto || !build.asc) && ranked.length) build.asc = ranked[0].asc.id;
    const asc = cls.asc.find(a => a.id === build.asc) || null;
    const last = CHECKPOINTS[CHECKPOINTS.length - 1];
    const result = Planner.plan({ ...base, asc, budget: Planner.pointsAt(last), ascBudget: asc ? Planner.ascPointsAt(last) : 0, force: [...build.keys, ...build.sockets], checkpoints: CHECKPOINTS });
    const details = await gemDetails();
    // Yazdığın adım adları, notlar ve elle düzenlediğin adım skill'leri kaybolmasın: önce aynı bitiş seviyeli eski adımla eşleşir (iç içe kalır), eşleşmeyenler aşağıda taşınır.
    const oldSteps = build.steps, usedOld = new Set(), carried = new Set();
    const customTitle = t => t && t !== 'Başlangıç' && t !== 'Start' && !/^(Sv|Lv) \d+-\d+$/.test(t) && !/^(Adım|Step) \d+$/.test(t);
    let from = 1;
    build.steps = CHECKPOINTS.map(level => {
      const nodes = [...result.order.slice(0, Planner.pointsAt(level)), ...result.ascOrder.slice(0, Planner.ascPointsAt(level))];
      const made = step(from, level, _('Sv {0}-{1}', from, level));
      made.nodes = nodes;
      const same = oldSteps.find(o => o.to === level && !usedOld.has(o));
      if (same) {
        usedOld.add(same); carried.add(made);
        made.note = same.note;
        if (customTitle(same.title)) made.title = same.title;
      }
      // Elle düzenlenmiş adımın skill'leri aynen kalır (auto:false); diğerleri plandan türetilir (auto:true).
      const keep = same && wasEdited.get(same);
      made.skills = keep ? JSON.parse(JSON.stringify(same.skills)) : planSkills(level, details);
      made.auto = !keep;
      from = level + 1;
      return made;
    });
    // Aralığı değiştirilmiş vb. eşleşmeyen eski adımların notu/adı kaybolmaz: eşleşmemiş yeni adımlara sırayla, yer yoksa son adımın notuna eklenir.
    let moved = 0;
    for (const o of oldSteps.filter(o => !usedOld.has(o) && (o.note.trim() || customTitle(o.title) || wasEdited.get(o)))) {
      const text = (o.note.trim() ? _('[Önceki adım Sv {0}-{1}] {2}', o.from, o.to, o.note) : '');
      const names = o.skills.map(k => byId.get(k.gem)?.name).filter(Boolean).join(', ');
      const spot = build.steps.find(n => !carried.has(n));
      const target = spot || build.steps[build.steps.length - 1];
      if (spot) {
        carried.add(spot); spot.note = text; if (customTitle(o.title)) spot.title = o.title;
        if (wasEdited.get(o)) { spot.skills = JSON.parse(JSON.stringify(o.skills)); spot.auto = false; }   // elle düzenlenen skill'ler notla birlikte taşınır
      } else {
        // Yer yok: not son adıma eklenir; skill'ler oraya sığmaz, adları nota yazılır.
        const extra = wasEdited.get(o) && names ? _('[Önceki adım Sv {0}-{1} skill\'leri: {2}]', o.from, o.to, names) : '';
        target.note = [target.note, text || _('[Önceki adım Sv {0}-{1}: {2}]', o.from, o.to, o.title), extra].filter(Boolean).join('\n\n');
      }
      moved++;
    }
    build.reasons = {};
    for (const id of [...result.order, ...result.ascOrder]) if (data.nodes[id].t === 'notable') build.reasons[id] = reasonOf(result.why[id] || []);
    for (const f of result.forced) if (f.ok) build.reasons[f.id] = (data.nodes[f.id].t === 'jewel' ? _('Yola eklemeyi seçtiğin mücevher soketi: ') : _('Yola eklemeyi seçtiğin keystone: ağaçta ')) + f.cost + _(' ek puanlık bir yol gerektirir.');
    const lost = result.forced.filter(f => !f.ok).map(f => data.nodes[f.id].t === 'jewel' ? _('mücevher soketi') : data.nodes[f.id].n);
    build.ranking = ranked.map(r => ({ id: r.asc.id, name: r.asc.name, total: Math.round(r.total * 10) / 10 }));
    save();
    draw();
    say(_('Yol çizildi: {0} adım, {1} pasif puanı', CHECKPOINTS.length, result.order.length) + (asc ? _(' + {0} ascendancy puanı ({1})', result.ascOrder.length, asc.name) : '') +
      (filled ? _('; {0} support oyunun önerilerinden takıldı.', filled) : '.') +
      (lost.length ? _(' Yola eklenemedi (bütçeye sığmadı): {0}.', lost.join(', ')) : '') +
      (moved ? _(' {0} adımın notu/adı seviye aralığı eşleşmediği için başka adıma taşındı.', moved) : ''));
  }

  /* ---- Keystone önerisi (web/keystones.js): skill'lerine uyan/çelişen keystone'lar, ağaçta kaç puan uzakta; "Yola ekle" ile yola girer ---- */
  const KS_NOTE = _('Keystone\'lar çift kenarlıdır (bir şey verir, bir şeyi kapatır). Bu liste skill etiketlerine ve oyundaki metne göre elle yazılmış kurallarla hazırlanır; ')
    + _('DPS hesabı değildir ve Path of Building ile doğrulanmamıştır. Puan, ağaçtaki en kısa yoldur; yoldaki node\'lar skill\'ine uymayabilir ve yola eklenince planın en düşük puanlı node\'ları yerine gider.');
  const KS_GROUPS = { fit: _('Skill\'lerine uyanlar'), depends: _('Duruma bağlı'), clash: _('Dikkat: skill\'lerinle çelişenler') };
  function keystoneRow(k, node, data, cls, graph) {
    const chosen = build.keys.includes(k.id);
    const taken = build.steps.find(st => st.nodes.includes(k.id));
    const cost = k.cost === null ? _('ulaşılamıyor') : taken ? _('yolunda ({0})', label(taken)) : _('{0} ek pasif puan', k.cost) + (k.level ? _(' · Sv {0}\'de karşılanır', k.level) : '');
    const add = el('button', { className: 'chip' + (chosen ? ' on' : ''), textContent: chosen ? _('Yoldan çıkar') : _('Yola ekle'), disabled: k.cost === null,
      title: chosen ? _('Bu keystone\'u yoldan çıkarır ve yolu yeniden çizer') : _('Keystone\'a giden yolu plana ekler ve yolu yeniden çizer (adım adlarını/notlarını yeniden oluşturur)'),
      onclick: () => { build.keys = chosen ? build.keys.filter(x => x !== k.id) : [...build.keys, k.id]; save(); drawPath(); } });
    const show = el('button', { className: 'chip', textContent: _('Ağaçta göster'), disabled: k.cost === null, title: _('Sınıf başlangıcından bu keystone\'a giden en kısa yolu pasif ağaç sayfasında açar'),
      onclick: () => {
        const ok = id => { const n = data.nodes[id]; return !n.a && n.t !== 'keystone' && n.t !== 'mastery' && n.t !== 'classStart' && !n.parent; };
        const path = Planner.shortestPath(graph, [cls.start], k.id, ok) || [];
        Tree.pending = { cls: build.cls, asc: build.asc, nodes: path, skills: [] };
        navigate('/agac');
      } });
    return el('div', { className: 'ksrow ks-' + k.verdict },
      el('div', { className: 'kshead' }, el('b', { textContent: k.name }), el('span', { className: 'sub', textContent: cost }), el('span', { className: 'ksbtns' }, add, show)),
      k.why ? el('div', { className: 'kswhy', textContent: k.why }) : null,
      k.hint ? el('div', { className: 'sub', textContent: k.hint }) : null,
      ...k.lines.map(line => turkish(el('div', { className: 'nodeline' }), line)));
  }
  async function paintKeystones(host) {
    const note = el('details', { className: 'ksnote' }, el('summary', { textContent: _('Nasıl hesaplanıyor?') }), el('p', { className: 'sub', textContent: KS_NOTE }));
    if (!build.cls) return put(host, el('p', { className: 'sub', textContent: _('Önce sınıfını seç.') }));
    if (!build.skills.some(k => k.role !== 'utility')) return put(host, el('p', { className: 'sub', textContent: _('Önce en az bir hasar veren skill ekle: öneri skill\'lerine göre yapılır.') }));
    let tree, list;
    try { tree = await ensurePlan(); list = await skillList(build.skills); } catch { return put(host, el('p', { className: 'sub', textContent: _('Keystone önerisi için ağaç verisi yüklenemedi.') })); }
    const { data, graph } = tree;
    const cls = data.classes.find(c => c.name === build.cls);
    if (!cls) return;
    const have = [...new Set(build.steps.flatMap(st => st.nodes))].filter(id => data.nodes[id] && !data.nodes[id].a);
    const advice = Keystones.advise({ data, graph, cls, profile: Planner.profile(list), list, have });
    const groups = ['fit', 'depends', 'clash'].map(v => [v, advice.filter(a => a.verdict === v)]).filter(([, rows]) => rows.length);
    const sections = groups.map(([v, rows]) => {
      const draw = () => rows.map(k => keystoneRow(k, data.nodes[k.id], data, cls, graph));
      if (v !== 'depends') return el('div', { className: 'ksgroup' }, el('h3', { className: 'sub', textContent: `${KS_GROUPS[v]} (${rows.length})` }), ...draw());
      // "Duruma bağlı" uzun: açılınca çizilir (her satırın metni çevrilir).
      const box = el('details', { className: 'ksgroup' }, el('summary', { textContent: `${KS_GROUPS[v]} (${rows.length})` }));
      box.addEventListener('toggle', () => { if (box.open && box.children.length === 1) box.append(...draw()); });
      return box;
    });
    put(host, note,
      el('p', { className: 'sub', textContent: have.length ? _('Puan, çizilmiş yolunun üstüne eklenecek ek puandır.') : _('Puan, sınıf başlangıcından hesaplanır (Yol çiz\'den sonra yolunun üstüne eklenecek ek puana döner).') }),
      ...(sections.length ? sections : [el('p', { className: 'sub', textContent: _('Keystone verisi bulunamadı.') })]));
  }
  // Kural adı -> Türkçe kısa neden (planner.js lineScore kural adları).
  const WHY = { 'hasar': _('hasarını artırır'), 'skill seviyesi': _('skill seviyesini yükseltir'), 'trap limiti / cooldown': _('daha çok trap kullandırır'),
    'ekstra hasar': _('ekstra hasar ekler'), 'direnç delme': _('düşman direncini deler (daha çok hasar)'), 'maruz bırakma': _('düşman direncini düşürür'),
    'kritik': _('kritik vuruşu güçlendirir'), 'eklenen hasar': _('sabit hasar ekler'), 'cooldown': _('cooldown\'ı hızlandırır'), 'saldırı hızı': _('saldırı hızı verir'),
    'büyü hızı': _('büyü hızı verir'), 'skill hızı': _('skill hızı verir'), 'alan': _('alanı büyütür'), 'mermi': _('mermi hasarı/hızı verir'),
    'ailment': _('ilgili ailment\'i (yakma, dondurma…) güçlendirir'), 'trap': _('trap/hazard skill\'lerini güçlendirir'), 'zamanla hasar': _('zamanla hasarı artırır'),
    'süre': _('süreyi uzatır'), 'savunma': _('seni daha dayanıklı yapar'), 'nitelik': _('nitelik (Str/Dex/Int) verir') };
  // Bir node'un en çok puan getiren iki kuralından "Neden:" cümlesi.
  function reasonOf(lines) {
    const byRule = new Map();
    for (const [, score, rule] of lines) if (score > 0.2 && WHY[rule]) byRule.set(rule, (byRule.get(rule) || 0) + score);
    const top = [...byRule].sort((a, b) => b[1] - a[1]).slice(0, 2).map(([rule]) => WHY[rule]);
    return top.length ? _('Skill\'lerin için ') + top.join(_(' ve ')) + '.' : '';
  }
  // Oyun metnini Türkçeye çevirir (sitenin çeviri servisi: sözlük, yapay zekâ çevirisi); olmazsa İngilizcesi kalır.
  function turkish(span, text) {
    span.textContent = text;
    if (SITE_LANG === 'en') return span;      // İngilizce sitede oyunun özgün metni olduğu gibi gösterilir
    translate(text).then(r => { if (r?.tr) span.textContent = r.tr; }, () => {});
    return span;
  }

  // Bu adımda önceki adıma göre yeni alınanlar + "Ağaçta göster".
  function treeBlock(s) {
    if (!s.nodes.length) return el('div', { className: 'wz-empty' }, el('p', { className: 'sub', textContent: _('Bu adım için pasif ağaç yolu yok. Pasif ağaç ekranında "Yol çiz"e basınca seviye adımlarına bölünmüş bir yol çıkar.') }),
      el('button', { className: 'chip primary', textContent: _('Pasif ağaç ekranına git'), onclick: () => goTo('agac') }));
    const sorted = [...build.steps].sort((a, b) => a.from - b.from);
    const before = new Set(sorted[sorted.indexOf(s) - 1]?.nodes || []);
    const fresh = s.nodes.filter(id => !before.has(id));
    const data = plan?.data;
    if (!data) return el('p', { className: 'sub', textContent: _('{0} node (ağaç verisi yükleniyor…)', s.nodes.length) });
    const cls = data.classes.find(c => c.name === build.cls), asc = cls?.asc.find(a => a.id === build.asc);
    const notables = fresh.filter(id => ['notable', 'keystone', 'jewel'].includes(data.nodes[id].t));
    const small = fresh.length - notables.length;
    const row = id => {
      const lines = Planner.statsOf(data, cls, asc, id);
      const why = build.reasons?.[id];
      // Yola eklemeyi seçtiğin keystone "dışlanmaz", yoldan çıkarılır (build.keys); diğer node'lar eskisi gibi dışlanır.
      const picked = build.keys.includes(id), pickedSocket = build.sockets.includes(id), isSocket = data.nodes[id].t === 'jewel';
      return el('li', {}, el('div', {}, el('b', { textContent: data.nodes[id].n }), data.nodes[id].a ? el('span', { className: 'sub', textContent: ' (ascendancy)' }) : null,
        pickedSocket
          ? el('button', { className: 'mini', textContent: _('Yoldan çıkar'), title: _('Bu mücevher soketini yoldan çıkarır ve yolu yeniden çizer'), onclick: () => removeSocket(id) })
        : isSocket ? null   // soket yola eklenmediyse dışlama anlamsız (yoldan yalnızca geçiyor)
        : picked
          ? el('button', { className: 'mini', textContent: _('Yoldan çıkar'), title: _('Bu keystone\'u yoldan çıkarır ve yolu yeniden çizer'),
            onclick: () => { build.keys = build.keys.filter(x => x !== id); save(); drawPath(); } })
          : el('button', { className: 'mini', textContent: '✕', title: _('Bu node\'u istemiyorum: yol onsuz yeniden çizilir'),
            onclick: () => { build.excluded = [...new Set([...build.excluded, id])]; save(); drawPath(); } })),
        ...lines.map(line => turkish(el('div', { className: 'nodeline' }), line)),
        why ? el('div', { className: 'nodewhy', textContent: '💡 ' + why }) : null);
    };
    return el('div', { className: 'treeblock' },
      el('div', { className: 'sub', textContent: _('Bu adıma kadar {0} pasif puan harcanmış olur; bu adımda {1} yeni ({2} büyük node/keystone, {3} yol/küçük node). Büyük node\'lar:', s.nodes.length, fresh.length, notables.length, small) }),
      notables.length ? el('ul', { className: 'newnodes' }, ...notables.map(row)) : null);
  }
  /* ---- Eşya önerisi (adım başına): adımın seviyesine göre slot başına modlar + seviye aralıklı "Ticarette ara" (items.js) ---- */
  const PREFS_KEY = 'poegems.itemprefs';
  const ARMOUR = [['int', _('Enerji kalkanı (Int)')], ['dex', 'Evasion (Dex)'], ['str', _('Zırh (Str)')]];
  const OFFHAND_AUTO = [['auto', _('Yan el: otomatik')], ['none', _('Yan el: yok')]];
  const prefs = { kind: 'int', weapon: 'auto', offhand: 'auto', league: 'Conquerors of Wraeclast' };
  try { Object.assign(prefs, JSON.parse(localStorage.getItem(PREFS_KEY) || '{}')); } catch { /* bozuk kayıt: varsayılanlar */ }
  try { prefs.league = localStorage.getItem('poegems.league') || prefs.league; } catch { /* localStorage kapalı */ }
  if (!ARMOUR.some(([id]) => id === prefs.kind)) prefs.kind = 'int';
  const savePrefs = () => {
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify({ kind: prefs.kind, weapon: prefs.weapon, offhand: prefs.offhand }));
      localStorage.setItem('poegems.league', prefs.league);
    } catch { /* kalıcı olmasa da çalışır */ }
  };
  let itemData = null;                 // /api/items (ilk kullanımda ya da sayfa açılırken yüklenir)
  const gear = new Map();              // adım -> { open, msg, result, range, host }
  const rangesOf = text => (text.match(/\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)/g) || []).map(r => r.slice(1, -1)).join(' / ');
  const slotsOf = group => Object.keys(itemData?.slots || {}).filter(id => itemData.slots[id].group === group);

  // Aranacak silah ve yan el: menüde seçilmediyse ana skill'in gem'inden (büyüler için asa + odak).
  function weaponsFor(skills) {
    const main = skills.find(k => k.role === 'main') || skills.find(k => k.role !== 'utility');
    // Tuzak skill'i silah istemez; yine de tuzağa özel modlar (Trap seviyesi, Trap limiti) Trap silahında çıkar.
    const gem = byId.get(main?.gem), trap = !gem?.weapon && gem?.tags?.includes('Trap') && ['', 'dagger'].includes(build.weapon);
    const auto = trap ? 'w_trap' : Items.weaponFor(build.weapon || gem?.weapon);
    const weapon = prefs.weapon !== 'auto' && itemData?.slots[prefs.weapon]?.group === 'weapon' ? prefs.weapon : auto;
    let offhand = prefs.offhand === 'auto' ? Items.offhandFor(weapon) : prefs.offhand === 'none' ? null : prefs.offhand;
    if (offhand && itemData?.slots[offhand]?.group !== 'offhand') offhand = null;
    return { weapon, offhand };
  }
  async function suggestItems(s) {
    const skills = s.skills.length ? s.skills : build.skills;
    const state = gear.get(s) || {};
    gear.set(s, state);
    state.open = true;
    state.result = null;
    state.range = { from: s.from, to: s.to };
    if (!skills.some(k => k.role !== 'utility')) { state.msg = _('Önce en az bir hasar veren skill ekle (bu adıma ya da yukarıdaki "Skill\'lerin" bölümüne).'); return paintGear(s); }
    state.msg = _('Hesaplanıyor…');
    paintGear(s);
    try {
      if (!itemData) itemData = await loadItems();
      const profile = await profileOf(skills);
      const { weapon, offhand } = weaponsFor(skills);
      const slots = [weapon, offhand, ...slotsOf('armour')].filter(Boolean);
      state.result = Items.recommend({ items: itemData, profile, defense: build.defense, level: s.to, kind: prefs.kind, slots });
      state.msg = '';
    } catch { state.msg = _('Eşya verisi yüklenemedi.'); }
    paintGear(s);
  }
  const rerunOpen = () => { build.steps.forEach(s => { if (gear.get(s)?.open && gear.get(s).result) suggestItems(s); }); rerunJewels(); };

  function modRow(m) {
    const span = turkish(el('span', { className: 'nodeline' }), m.text.replace(/\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)/g, (_, a, b) => Math.round((+a + +b) / 2)));
    return el('li', {}, span, el('span', { className: 'sub', textContent: _('  [{0}] · eşya seviyesi {1}+', rangesOf(m.text) || '-', m.lvl), title: m.text }));
  }
  const slotTitle = rec => rec.group === 'weapon' ? _('Silah · {0}', rec.name) : rec.group === 'offhand' ? _('Yan el · {0}', rec.name) : rec.name;
  function fillGear(s, state, host) {
    host.hidden = !state.open;
    if (!state.open) return;
    const range = state.range || { from: s.from, to: s.to };
    const cards = (state.result || []).map(rec => {
      const rows = [...rec.prefixes, ...rec.suffixes];
      return el('div', { className: 'itemcard' },
        el('div', {}, el('b', { textContent: slotTitle(rec) }), ' ',
          rows.length ? el('a', { className: 'chip', textContent: _('Ticarette ara'), target: '_blank', rel: 'noopener',
            href: Items.tradeUrl(rec, prefs.league, 3, range),
            title: _('pathofexile.com ticaret sayfasını yeni sekmede açar: bu modlardan en az 3 tanesi olan, gereken seviyesi {0}-{1} arası eşyalar', range.from, range.to) }) : null),
        rows.length ? el('ul', { className: 'newnodes' },
          el('li', { className: 'sub', textContent: _('Ön ek (prefix)') }), ...rec.prefixes.map(modRow),
          el('li', { className: 'sub', textContent: _('Son ek (suffix)') }), ...rec.suffixes.map(modRow)) : el('p', { className: 'sub', textContent: _('Bu slot için uygun mod bulunamadı.') }));
    });
    put(host,
      el('div', { className: 'gearhead' }, el('b', { textContent: _('Eşya önerisi · Sv {0}-{1}', range.from, range.to) }),
        el('button', { className: 'mini', textContent: '✕', title: _('Kapat'), onclick: () => { state.open = false; host.hidden = true; } })),
      el('p', { className: 'sub', textContent: _('Her slotta bu seviyede çıkabilen en yüksek kademeler. "Ticarette ara" gereken seviyesi {0}-{1} olan eşyaları arar ', range.from, range.to)
        + _('(eşya seviyesi ile gereken seviye her zaman örtüşmez; az sonuç çıkarsa bağlantıdaki aralığı ticaret sitesinde genişlet). ')
        + _('Tahmini öneridir: modlar metinlerine göre puanlanır, DPS hesaplamaz. Dirençlerini 75\'e tamamlamayı unutma.') }),
      state.msg ? el('p', { className: 'sub', textContent: state.msg }) : null,
      el('div', { className: 'itemgrid' }, ...cards));
  }
  function paintGear(s) { const state = gear.get(s); if (state?.host) fillGear(s, state, state.host); }
  function gearBlock(s) {
    const state = gear.get(s) || {};
    gear.set(s, state);
    state.host = el('div', { className: 'gearbox' });
    fillGear(s, state, state.host);
    return state.host;
  }

  /* ---- Mücevher (pasif ağaç soketleri): normal mücevher modları (items.js, nadirde 2 ön ek + 2 son ek) + unique listesi ----
     Normal mücevher önerisi eşya önerisiyle aynı yöntemdir (metin kurallarıyla puanlama, DPS değil). Unique'lerde yalnızca ölçülebilen bir durumda
     "uygun" denir (şu an: Prism of Belief, ana skill'in adıyla varyant); gerisi "duruma bağlı", gücü hesaplanmadı. */
  const jewels = new Map();            // adım -> { open, msg, result, uniques, host }
  const socketsIn = s => plan?.data ? s.nodes.filter(id => plan.data.nodes[id]?.t === 'jewel').length : null;
  const SOCKETS_TOTAL = () => plan?.data ? Object.values(plan.data.nodes).filter(n => n.t === 'jewel').length : 0;

  /* ---- Mücevher soketleri: yola ekleme (build.sockets) ve "en fazla N ek puan uzaktaki" öneri listesi ---- */
  const SOCKET_DIST_KEY = 'poegems.socketdist';
  let socketDist = 5;
  try { socketDist = Math.min(20, Math.max(1, +localStorage.getItem(SOCKET_DIST_KEY) || 5)); } catch { /* kalıcı olmasa da çalışır */ }
  const MAX_SOCKETS = 8;
  const socketPathOk = id => { const n = plan.data.nodes[id]; return !n.a && n.t !== 'keystone' && n.t !== 'mastery' && n.t !== 'classStart' && !n.parent; };
  // Soketin yanındaki en yakın notable'ın adı (en çok 4 node ötede): soketi ağaçta bulmak için insan okunur bir işaret.
  function socketLabel(id) {
    const { data, graph } = plan, seen = new Set([id]);
    let ring = [id];
    for (let depth = 0; depth < 4 && ring.length; depth++) {
      const next = [];
      for (const cur of ring) for (const n of graph.get(cur) || []) {
        if (seen.has(n) || !data.nodes[n]) continue;
        seen.add(n);
        if (data.nodes[n].t === 'notable' && !data.nodes[n].a) return _('{0} yanında', data.nodes[n].n);
        next.push(n);
      }
      ring = next;
    }
    return _('ağaçta');
  }
  // Soket adayları: yoldaki tüm node'lara (ya da yoksa sınıf başlangıcına) en kısa yolla ek puan uzaklığına göre; hangi adımdaki node'a bağlandığı da döner.
  function socketCandidates(maxDist) {
    if (!plan?.data || !build.cls) return null;
    const { data, graph } = plan, cls = data.classes.find(c => c.name === build.cls);
    if (!cls) return null;
    const sorted = [...build.steps].sort((a, b) => a.from - b.from);
    const have = [...new Set(sorted.flatMap(st => st.nodes))].filter(id => data.nodes[id] && !data.nodes[id].a);
    const haveSet = new Set(have), out = [];
    for (const [id, n] of Object.entries(data.nodes)) {
      if (n.t !== 'jewel' || haveSet.has(id)) continue;
      const path = Planner.shortestPath(graph, [cls.start, ...have], id, socketPathOk);
      if (!path || path.length > maxDist) continue;
      const anchor = (graph.get(path[0]) || []).find(x => x === cls.start || haveSet.has(x));
      const step = anchor === cls.start ? sorted[0] : sorted.find(st => st.nodes.includes(anchor));
      out.push({ id, cost: path.length, path, have, step: step || null });
    }
    return { rows: out.sort((a, b) => a.cost - b.cost || a.id.localeCompare(b.id)), hasPath: have.length > 0 };
  }
  const socketShow = (cand, graphPlan) => () => { Tree.pending = { cls: build.cls, asc: build.asc, nodes: [...cand.have, ...cand.path], skills: [] }; navigate('/agac'); };
  const removeSocket = id => { build.sockets = build.sockets.filter(x => x !== id); save(); drawPath(); };
  function socketChips() {
    if (!build.sockets.length) return null;
    return el('div', { className: 'supchips' }, el('span', { className: 'sub', textContent: _('Yola eklenen mücevher soketleri:') }),
      ...build.sockets.map(id => el('span', { className: 'supchip' }, plan?.data ? _('Soket · {0}', socketLabel(id)) : _('Soket'),
        el('button', { textContent: '×', title: _('Yoldan çıkar'), onclick: () => removeSocket(id) }))));
  }
  function socketSuggestions() {
    const select = el('select', { title: _('Soketin, çizilmiş yolundan en çok kaç ek pasif puan uzakta olabileceği'), ariaLabel: _('En fazla ek puan') },
      ...Array.from({ length: 20 }, (_unused, i) => el('option', { value: String(i + 1), textContent: String(i + 1), selected: i + 1 === socketDist })));
    select.onchange = () => { socketDist = +select.value; try { localStorage.setItem(SOCKET_DIST_KEY, String(socketDist)); } catch { /* kalıcı olmasa da çalışır */ } draw(); };
    const head = el('div', { className: 'goalbar' }, el('span', { className: 'sub', textContent: _('Yolunun en çok') }), select, el('span', { className: 'sub', textContent: _('ek pasif puan yakınındaki soketler önerilir') }));
    const found = socketCandidates(socketDist);
    if (!found) return el('div', { className: 'socketsug' }, head, el('p', { className: 'sub', textContent: _('Soket önerisi için sınıfını seç ve yolunu çiz.') }));
    const chosen = new Set(build.sockets);
    const rows = found.rows.filter(c => !chosen.has(c.id)).slice(0, 10).map(c => {
      const add = el('button', { className: 'chip', textContent: _('Yola ekle'), disabled: build.sockets.length >= MAX_SOCKETS,
        title: build.sockets.length >= MAX_SOCKETS ? _('En çok {0} soket eklenebilir', MAX_SOCKETS) : _('Soketi ve ona giden yolu plana ekler, yolu yeniden çizer (not ve düzenlemelerin korunur)'),
        onclick: () => { build.sockets = [...build.sockets, c.id]; save(); drawPath(); } });
      const show = el('button', { className: 'chip', textContent: _('Ağaçta göster'), title: _('Yolunu ve bu sokete giden en kısa yolu pasif ağaç sayfasında açar'), onclick: socketShow(c) });
      return el('div', { className: 'ksrow' }, el('div', { className: 'kshead' }, el('b', { textContent: _('Soket · {0}', socketLabel(c.id)) }),
        el('span', { className: 'sub', textContent: _('{0} ek puan', c.cost) + (c.step ? _(' · Sv {0}-{1} adımındaki node\'a bağlanır', c.step.from, c.step.to) : '') }), el('span', { className: 'ksbtns' }, add, show)));
    });
    const none = !rows.length ? el('p', { className: 'sub', textContent: found.hasPath
      ? _('Yolunun {0} ek puan yakınında (eklenmemiş) soket yok: mesafeyi artırabilirsin.', socketDist) : _('Henüz yol çizilmedi: sınıf başlangıcından {0} puan içinde soket yok. Yol çizince soketler yolundan 1-5 puan uzakta çıkar.', socketDist) }) : null;
    return el('div', { className: 'socketsug' }, head, ...rows, none,
      el('p', { className: 'sub', textContent: _('Öneri yalnızca maliyete (ek puan) göredir; soketin çevresindeki node\'lar ve yarıçapı hesaplanmaz. Soket yola eklenince bütçeden o kadar puan düşer ve planın son node\'larından biri çıkar.') }));
  }
  /* Soket alınan adımlar: hangi seviye adımında kaç yeni mücevher soketi alınıyor + soket önerileri. */
  function socketTimeline(s) {
    if (!plan?.data) return null;
    const sorted = [...build.steps].sort((a, b) => a.from - b.from), isSocket = id => plan.data.nodes[id]?.t === 'jewel';
    const rows = sorted.map((st, i) => {
      const before = new Set(sorted[i - 1]?.nodes || []);
      return { st, fresh: st.nodes.filter(id => !before.has(id) && isSocket(id)).length, total: st.nodes.filter(isSocket).length };
    });
    const mine = rows.find(r => r.st === s);
    const timeline = rows.some(r => r.total) ? [
      el('div', { className: 'sub', textContent: mine.fresh ? _('Bu adımda {0} yeni mücevher soketi alınıyor.', mine.fresh) : _('Bu adımda yeni mücevher soketi alınmıyor.') }),
      el('div', { className: 'wz-chips' }, ...rows.map(r => el('span', { className: 'wz-chip' + (r.st === s ? ' now' : ''), title: _('Bu adıma kadar toplam {0} soket', r.total),
        textContent: _('Sv {0}-{1}: {2}', r.st.from, r.st.to, r.fresh ? '+' + r.fresh : '–') })))]
      : [el('p', { className: 'sub', textContent: _('Çizilen yol hiçbir mücevher soketinden geçmiyor: yol planlayıcı soketleri kendiliğinden almaz. Aşağıdan yakın bir soketi yola ekleyebilirsin.') })];
    return el('div', { className: 'socketline' }, ...timeline, socketChips(), socketSuggestions());
  }

  function adviseUniques(uniques, list) {
    const main = list.find(k => k.role === 'main') || list.find(k => k.role !== 'utility');
    const out = uniques.map(u => (u.skillVariant && main?.name)
      ? { ...u, verdict: 'fit', why: _('Ana skill\'in {0}: bu unique "+1 ile +3 arası {1} skill seviyesi" varyantıyla gelir.', main.name, main.name) } : { ...u, verdict: 'depends', why: '' });
    return out.sort((a, b) => (a.verdict === 'fit' ? 0 : 1) - (b.verdict === 'fit' ? 0 : 1) || a.name.localeCompare(b.name) || a.base.localeCompare(b.base));
  }
  async function suggestJewels(s) {
    const skills = s.skills.length ? s.skills : build.skills;
    const state = jewels.get(s) || {};
    jewels.set(s, state);
    state.open = true;
    state.result = null;
    if (!skills.some(k => k.role !== 'utility')) { state.msg = _('Önce en az bir hasar veren skill ekle (bu adıma ya da Skill\'ler ekranına).'); return paintJewels(s); }
    state.msg = _('Hesaplanıyor…');
    paintJewels(s);
    try {
      if (!itemData) itemData = await loadItems();
      const list = await skillList(skills);
      state.result = Items.recommend({ items: itemData, profile: Planner.profile(list), defense: build.defense, level: 100, kind: 'int', slots: slotsOf('jewel') });
      state.uniques = adviseUniques(itemData.uniques || [], list);
      state.msg = '';
    } catch { state.msg = _('Mücevher verisi yüklenemedi.'); }
    paintJewels(s);
  }
  const jewelModRow = m => el('li', {}, turkish(el('span', { className: 'nodeline' }, ''), m.text.replace(/\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)/g, (_, a, b) => Math.round((+a + +b) / 2))),
    el('span', { className: 'sub', textContent: `  [${rangesOf(m.text) || '-'}]`, title: m.text }));
  function jewelCard(rec) {
    const rows = [...rec.prefixes, ...rec.suffixes];
    return el('div', { className: 'itemcard' },
      el('div', {}, el('b', { textContent: rec.name }), ' ',
        rows.length ? el('a', { className: 'chip', textContent: _('Ticarette ara'), target: '_blank', rel: 'noopener', href: Items.tradeUrl(rec, prefs.league, 2),
          title: _('pathofexile.com ticaret sayfasını yeni sekmede açar: bu modlardan en az 2 tanesi olan {0}', rec.type) }) : null),
      rows.length ? el('ul', { className: 'newnodes' },
        el('li', { className: 'sub', textContent: _('Ön ek (prefix)') }), ...rec.prefixes.map(m => jewelModRow(m)),
        el('li', { className: 'sub', textContent: _('Son ek (suffix)') }), ...rec.suffixes.map(m => jewelModRow(m))) : el('p', { className: 'sub', textContent: _('Bu mücevher için uygun mod bulunamadı.') }));
  }
  function uniqueCard(u) {
    return el('div', { className: 'itemcard unique-jewel' + (u.verdict === 'fit' ? ' fit' : '') },
      el('div', {}, el('b', { textContent: u.name }), el('span', { className: 'sub', textContent: ` · ${u.base}` }), ' ',
        u.verdict === 'fit' ? el('span', { className: 'fitchip rec', textContent: _('Uygun') }) : null, ' ',
        el('a', { className: 'chip', textContent: _('Ticarette ara'), target: '_blank', rel: 'noopener', href: Items.uniqueUrl(u.name, u.base, prefs.league),
          title: _('pathofexile.com ticaret sayfasını yeni sekmede açar: bu unique mücevher') })),
      u.why ? el('div', { className: 'kswhy', textContent: u.why }) : null,
      ...u.lines.map(line => turkish(el('div', { className: 'nodeline' }), line.replace(/\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)/g, (_, a, b) => Math.round((+a + +b) / 2)))),
      u.variants.length ? el('div', { className: 'sub', textContent: _('Seçenekler: ') + u.variants.join(' · ') }) : null,
      el('div', { className: 'sub', textContent: [u.limit ? _('Sınır: {0}', u.limit) : '', u.radius ? _('Yarıçap: {0}', u.radius) : '', u.corrupted ? _('Bozulmuş (corrupted)') : ''].filter(Boolean).join(' · ') }),
      u.source ? el('div', { className: 'sub', textContent: u.source }) : null);
  }
  function fillJewels(s, state, host) {
    host.hidden = !state.open;
    if (!state.open) return;
    const normal = (state.result || []).filter(r => !r.slot.startsWith('j_tl_')), lost = (state.result || []).filter(r => r.slot.startsWith('j_tl_'));
    const group = (title, hint, list) => list.length ? [el('h3', { className: 'sub', textContent: title }), el('p', { className: 'sub', textContent: hint }), el('div', { className: 'itemgrid' }, ...list)] : [];
    put(host,
      el('div', { className: 'gearhead' }, el('b', { textContent: _('Mücevher önerisi') }),
        el('button', { className: 'mini', textContent: '✕', title: _('Kapat'), onclick: () => { state.open = false; host.hidden = true; } })),
      el('p', { className: 'sub', textContent: _('Nadir bir mücevherde en çok 4 mod çıkar (2 ön ek + 2 son ek), bu yüzden her türde en iyi 2 + 2 mod gösterilir. Tahmini öneridir: modlar metinlerine göre puanlanır, ')
        + _('DPS hesaplamaz. Mücevherlerin gereken seviyesi olmadığından Ticaret bağlantısında seviye aralığı yoktur.') }),
      state.msg ? el('p', { className: 'sub', textContent: state.msg }) : null,
      ...group(_('Normal mücevherler'), _('Ruby = Güç, Emerald = Çeviklik, Sapphire = Zeka, Diamond = her türden mod çıkabilir.'), normal.map(jewelCard)),
      ...group(_('Time-Lost mücevherler (yarıçaplı)'), _('Soketin yarıçapındaki küçük ya da büyük (notable) node\'lara ek bonus verir; yarıçap büyütme ve node etkisi modları da çıkar.'), lost.map(jewelCard)),
      ...group(_('Unique mücevherler'), _('Unique\'lerin gücü hesaplanmadı; "Uygun" yalnızca skill\'inle doğrudan eşleşen durumda çıkar, gerisi duruma bağlıdır.'), (state.uniques || []).map(uniqueCard)));
  }
  function paintJewels(s) { const state = jewels.get(s); if (state?.host) fillJewels(s, state, state.host); }
  function jewelBlock(s) {
    const state = jewels.get(s) || {};
    jewels.set(s, state);
    state.host = el('div', { className: 'gearbox' });
    fillJewels(s, state, state.host);
    return state.host;
  }
  const rerunJewels = () => build.steps.forEach(s => { if (jewels.get(s)?.open && jewels.get(s).result) suggestJewels(s); });

  // Ortak eşya ayarları (Ekipman ekranı): zırh türü, silah, yan el, lig; etiketli alanlar.
  function gearSettings() {
    const field = (labelText, node, hint) => el('label', { className: 'wz-field' }, el('span', { className: 'sub', textContent: labelText }), node,
      hint ? el('small', { className: 'wz-hint', textContent: hint }) : null);
    const select = (value, options, title, onchange) => {
      const node = el('select', { title }, ...options.map(([id, label]) => el('option', { value: id, textContent: label, selected: id === value })));
      node.onchange = () => { onchange(node.value); savePrefs(); rerunOpen(); };
      return node;
    };
    const weapons = [['auto', _('Ana skill\'e göre (otomatik)')], ...slotsOf('weapon').map(id => [id, itemData.slots[id].name])];
    const offhands = [['auto', _('Silaha göre (otomatik)')], ['none', _('Yok')], ...slotsOf('offhand').map(id => [id, itemData.slots[id].name])];
    const league = el('input', { className: 'box', value: prefs.league, size: 22, title: _('Ticaret sitesindeki lig adı: lig değişince buradan güncelle') });
    league.setAttribute('list', 'league-list');
    league.onchange = () => { prefs.league = league.value.trim() || 'Standard'; savePrefs(); rerunOpen(); };
    return el('div', { className: 'wz-form goalbar' },
      field(_('Zırh türü'), select(prefs.kind, ARMOUR, _('Kask/gövde/eldiven/bot için taban türü: bazı modlar yalnız belli türe çıkar'), v => { prefs.kind = v; }),
        _('Bazı modlar yalnız belli zırh türüne çıkar.')),
      itemData ? field(_('Silah'), select(prefs.weapon, weapons, _('Aranacak silah türü: otomatikte ana skill\'in gem\'indeki silah kısıtına göre seçilir (büyülerde asa)'), v => { prefs.weapon = v; }),
        _('Otomatikte ana skill\'in silah kısıtına göre (büyülerde asa).')) : null,
      itemData ? field(_('Yan el'), select(prefs.offhand, offhands, _('Yan el: otomatikte silaha göre (yay: ok kılıfı, asa/sceptre: odak, tek el: kalkan, çift el: yok)'), v => { prefs.offhand = v; }),
        _('Yay: ok kılıfı · asa/sceptre: odak · tek el: kalkan · çift el: yok.')) : null,
      field(_('Lig'), league, _('Ticaret sitesindeki lig adı; yeni sezonda güncelle.')),
      el('datalist', { id: 'league-list' }, ...['Conquerors of Wraeclast', 'HC Conquerors of Wraeclast', 'Standard', 'Hardcore'].map(v => el('option', { value: v }))));
  }

  /* ---- Sihirbaz: 6 ekran (Karakter · Skill'ler · Pasif ağaç · Keystone · Ekipman · Plan), bir ekran bir karar ----
     Mantık (drawPath, keystone, eşya, notların korunması) yukarıdaki parçalarda; burası yalnızca onları ekranlara dizer. Son ekran
     localStorage['poegems.buildscreen']'de durur (build kaydına girmez). Gösterge tıklanarak her ekrana gidilebilir, İleri yalnız
     Karakter (sınıf) ve Skill'ler (en az bir skill) ekranlarında koşula bağlıdır. */
  const SCREEN_KEY = 'poegems.buildscreen';
  const SCREENS = [
    { id: 'karakter', label: _('Karakter'), gate: () => build.cls ? '' : _('Devam etmek için sınıfını seç.') },
    { id: 'skill', label: _('Skill\'ler'), gate: () => build.skills.length ? '' : _('Devam etmek için en az bir skill ekle.') },
    { id: 'agac', label: _('Pasif ağaç') },
    { id: 'keystone', label: 'Keystone' },
    { id: 'ekipman', label: _('Ekipman') },
    { id: 'plan', label: 'Plan' },
  ];
  let screen = 'karakter';
  const seen = new Set();
  const hasPath = () => build.steps.some(s => s.nodes.length);
  const isDone = id => id === 'karakter' ? !!build.cls : id === 'skill' ? build.skills.length > 0 : id === 'agac' ? hasPath()
    : id === 'keystone' ? build.keys.length > 0 || seen.has('keystone') : id === 'ekipman' ? seen.has('ekipman') : false;
  function startScreen() {
    let saved = '';
    try { saved = localStorage.getItem(SCREEN_KEY) || ''; } catch { /* kalıcı olmasa da çalışır */ }
    if (SCREENS.some(s => s.id === saved)) return saved;
    return !build.cls ? 'karakter' : !build.skills.length ? 'skill' : hasPath() ? 'plan' : 'agac';
  }
  function goTo(id) {
    screen = id;
    seen.add(id);
    try { localStorage.setItem(SCREEN_KEY, id); } catch { /* kalıcı olmasa da çalışır */ }
    draw();
    window.scrollTo(0, 0);
  }

  const heading = (title, lead) => [el('h2', { className: 'wz-h', textContent: title }), lead ? el('p', { className: 'wz-lead', textContent: lead }) : null];

  function renderCharacter() {
    const name = el('input', { className: 'box', value: build.name, placeholder: _('Build adı (isteğe bağlı, örn. Shadow · Fire Trap)'), maxLength: 80, ariaLabel: _('Build adı') });
    name.oninput = () => { build.name = name.value; save(); };
    const grid = el('div', { className: 'wz-classes', role: 'radiogroup', ariaLabel: _('Sınıf') }, ...classes.map(c => el('button', {
      className: 'wz-class' + (build.cls === c.name ? ' on' : ''), role: 'radio', ariaChecked: String(build.cls === c.name), title: c.name,
      onclick: () => { if (build.cls !== c.name) { build.cls = c.name; build.asc = ''; build.ascAuto = true; save(); } draw(); } },
      el('img', { src: `/art/${c.name.toLowerCase()}.webp`, alt: '' }), el('span', { textContent: c.name }))));
    const cls = classes.find(c => c.name === build.cls);
    const asc = cls ? el('div', { className: 'wz-asc' }, el('span', { className: 'sub', textContent: 'Ascendancy:' }),
      el('button', { className: 'chip' + (build.ascAuto || !build.asc ? ' on' : ''), textContent: _('Otomatik (skill\'lerine göre)'),
        title: _('Skill\'lerini seçtikten sonra "Yol çiz" en uygun ascendancy\'yi kendisi seçer'),
        onclick: () => { build.asc = ''; build.ascAuto = true; save(); draw(); } }),
      ...cls.asc.map(a => el('button', { className: 'chip' + (!build.ascAuto && build.asc === a.id ? ' on' : ''), textContent: a.name,
        onclick: () => { build.asc = a.id; build.ascAuto = false; save(); draw(); } }))) : null;
    const weapon = el('select', { title: _('Skill listesi bu silaha göre süzülür') },
      ...BUILD_WEAPONS.map(([id, text]) => el('option', { value: id, textContent: text, selected: id === build.weapon })));
    weapon.onchange = () => { build.weapon = weapon.value; gear.clear(); save(); draw(); };
    return el('div', {}, ...heading(_('Karakterin'), _('Oynayacağın sınıfı seç. Ascendancy\'yi şimdi seçmek zorunda değilsin; skill\'lerine göre önerilir.')),
      grid, asc, importCard(), el('label', { className: 'wz-field wz-namefield' }, el('span', { className: 'sub', textContent: _('Silah (isteğe bağlı)') }), weapon,
        el('small', { className: 'wz-hint', textContent: _('Seçersen skill listesi bu silahla kullanılabilenleri ve silah istemeyenleri gösterir.') })),
      el('label', { className: 'wz-field wz-namefield' }, el('span', { className: 'sub', textContent: _('Build adı') }), name));
  }

  function renderSkills() {
    const host = el('div', { className: 'build-skills' });
    const editor = SkillEditor.create(host, { skills: () => build.skills, onChange: () => { save(); drawStepper(); drawSummary(); drawNav(); paintSynergy(); }, say, roles: true, attrs: classAttrs, weapon: buildWeapon });   // düzenleyici kendini çizer; gösterge/özet/İleri de tazelenir
    editors.push(editor);
    editor.draw();
    const links = el('div');
    function paintSynergy() {
      Synergy.panel(links, () => build.skills, {
        filter: g => SkillEditor.usable(g, { attrs: classAttrs(), weapon: build.weapon }),
        add: id => { build.skills.push({ gem: id, level: 20, supports: [], slots: SkillEditor.DEFAULT_SLOTS, goals: [], role: SkillEditor.nextRole(build.skills) }); save(); draw(); },
      });
    }
    paintSynergy();
    return el('div', {}, ...heading(_('Skill\'lerin'), _('Ana skill\'ini seç, sonra support\'larını. "⭐ En iyileri ekle" oyunun önerdiklerini takar; Birden çok skill ekleyebilirsin: Ana skill asıl hasarını vurur (pasif ağaçta tam ağırlık), Yan skill onu hazırlar ya da destekler (yarım), Hasarsız aura/buff\'lar ağacı etkilemez.')), host, links);
  }

  const PRIORITIES = [[_('Hasar ağırlıklı'), 0.1, _('Yol çoğunlukla hasar node\'larından geçer.')], [_('Dengeli'), 0.35, _('Hasar ve dayanıklılık dengesi (önerilen).')], [_('Dayanıklı'), 0.8, _('Savunma node\'larına da öncelik verir.')]];
  function renderTree() {
    const missing = !build.cls ? _('Önce Karakter ekranında sınıfını seç.') : !build.skills.some(k => k.role !== 'utility') ? _('Önce Skill\'ler ekranında en az bir hasar veren skill ekle.') : '';
    const pri = el('div', { className: 'wz-pris', role: 'radiogroup', ariaLabel: _('Öncelik') }, ...PRIORITIES.map(([text, value, sentence]) => el('button', {
      className: 'wz-pri' + (build.defense === value ? ' on' : ''), role: 'radio', ariaChecked: String(build.defense === value),
      title: _('Savunma node\'larına verilen ağırlık: hasar ağırlıklı seçince yol çoğunlukla hasar node\'larından geçer.'),
      onclick: () => { build.defense = value; save(); draw(); } }, el('b', { textContent: text }), el('small', { textContent: sentence }))));
    const last = [...build.steps].sort((a, b) => b.to - a.to)[0];
    const ascName = classes.find(c => c.name === build.cls)?.asc.find(a => a.id === build.asc)?.name;
    const result = hasPath() ? el('div', { className: 'wz-result' }, el('b', { textContent: _('Yol çizildi') }),
      _(' · {0} adım · {1} pasif puan', build.steps.length, last.nodes.filter(id => !plan?.data.nodes[id]?.a).length || last.nodes.length) + (ascName ? ` · ${ascName}` : '')) : null;
    const excluded = build.excluded.length ? el('div', { className: 'supchips' }, el('span', { className: 'sub', textContent: _('Dışlanan:') }),
      ...build.excluded.map(id => el('span', { className: 'supchip' }, plan?.data.nodes[id]?.n || id,
        el('button', { textContent: '×', title: _('Dışlamayı kaldır'), onclick: () => { build.excluded = build.excluded.filter(x => x !== id); save(); drawPath(); } })))) : null;
    const ranking = build.ranking?.length ? el('p', { className: 'sub', textContent: _('Ascendancy uyumu (skill\'lerinle eşleşen notable puanı): ') +
      build.ranking.map(r => `${r.name} ${r.total}`).join(' · ') + (build.ascAuto ? _(' — en yükseği seçildi; Karakter ekranından değiştirebilirsin.') : '') }) : null;
    return el('div', {}, ...heading(_('Pasif ağaç yolu'), _('Önceliğini seç, sonra "Yol çiz"e bas: seviye adımlarına bölünmüş, Türkçe açıklamalı bir pasif ağaç yolu çıkar.')),
      pri,
      el('div', { className: 'wz-cta-row' }, el('button', { className: 'chip primary wz-cta', textContent: _('Yol çiz'), disabled: !!missing, onclick: drawPath,
        title: _('Seçtiğin skill\'lere göre her seviye adımı için pasif ağaçta alınacak node\'ları önerir') }),
        el('span', { className: 'sub', textContent: missing || _('Tahmini öneridir: skill etiketleri ve node metinlerine göre puanlanır, DPS hesaplamaz.') })),
      result, excluded, socketChips(), ranking);
  }

  function renderKeystones() {
    const keyChips = build.keys.length ? el('div', { className: 'supchips' }, el('span', { className: 'sub', textContent: _('Yola eklenen keystone\'lar:') }),
      ...build.keys.map(id => el('span', { className: 'supchip' }, plan?.data.nodes[id]?.n || 'Keystone',
        el('button', { textContent: '×', title: _('Yoldan çıkar'), onclick: () => { build.keys = build.keys.filter(x => x !== id); save(); drawPath(); } })))) : null;
    const ksHost = el('div', { className: 'keystones' });
    paintKeystones(ksHost);
    return el('div', {}, ...heading(_('Keystone (isteğe bağlı)'), _('Keystone\'lar güçlü ama çift kenarlı node\'lardır. Skill\'lerine uyanları ve çelişenleri, ağaçta kaç puan uzakta olduklarını gösteririz; atlayabilirsin.')),
      keyChips, ksHost);
  }

  function renderGear() {
    return el('div', {}, ...heading(_('Ekipman tercihleri (isteğe bağlı)'), _('Eşya önerisi her seviye adımında (Plan ekranı > Eşyalar) gelir; burada hangi zırh türü, silah ve lig için aranacağını seçersin.')),
      gearSettings());
  }

  const RENDER = { karakter: renderCharacter, skill: renderSkills, agac: renderTree, keystone: renderKeystones, ekipman: renderGear, plan: renderPlan };

  function drawStepper() {
    const idx = SCREENS.findIndex(s => s.id === screen);
    put($('wz-steps'), ...SCREENS.map((s, i) => el('li', {}, el('button', {
      className: 'wz-step' + (s.id === screen ? ' on' : '') + (s.id !== screen && isDone(s.id) ? ' done' : '') + (i < idx ? ' past' : ''),
      ariaCurrent: s.id === screen ? 'step' : null, title: s.label, onclick: () => goTo(s.id) },
      el('span', { className: 'wz-dot', textContent: s.id !== screen && isDone(s.id) ? '✓' : String(i + 1) }), el('span', { className: 'wz-lbl', textContent: s.label })))));
  }
  function drawSummary() {
    const asc = classes.find(c => c.name === build.cls)?.asc.find(a => a.id === build.asc)?.name;
    const chips = [build.cls, asc, BUILD_WEAPONS.find(([id]) => id && id === build.weapon)?.[1], build.skills.length ? `${build.skills.length} skill` : '', hasPath() ? _('yol çizildi ({0} adım)', build.steps.length) : '', build.keys.length ? `${build.keys.length} keystone` : '']
      .filter(Boolean).map(t => el('span', { className: 'wz-chip', textContent: t }));
    put($('wz-summary'), el('span', { className: 'wz-chips' }, ...chips), $('build-reset'));
  }
  function drawNav() {
    const idx = SCREENS.findIndex(s => s.id === screen), cur = SCREENS[idx], next = SCREENS[idx + 1], prev = SCREENS[idx - 1];
    const block = cur.gate?.() || '';
    put($('wz-nav'),
      prev ? el('button', { className: 'chip wz-back', textContent: _('← Geri'), onclick: () => goTo(prev.id), title: prev.label }) : el('span'),
      block ? el('span', { className: 'sub wz-gate', textContent: block }) : null,
      next ? el('button', { className: 'chip primary wz-next', textContent: _('İleri: {0} →', next.label), disabled: !!block, onclick: () => goTo(next.id) }) : el('span'));
  }

  function draw() {
    editors.splice(0).forEach(e => e.destroy());
    drawStepper();
    drawSummary();
    put($('wz-screen'), RENDER[screen]());
    drawNav();
  }

  $('build-reset').onclick = () => {
    if (!confirm(_('Build tamamen temizlensin mi? Sınıf, ascendancy, skill\'ler, adımlar, pasif ağaç yolu ve eşya önerileri silinir. Geri alınamaz.'))) return;
    build = fresh();
    jewels.clear();
    gear.clear();          // açık eşya önerileri de gitsin (eşya ayarları: zırh türü, silah, lig korunur)
    stepIdx = 0;
    subtab = 'agac';
    seen.clear();
    save();
    say('');
    goTo('karakter');
  };

  /* Yayınlanan build'i (web/shared.js) kendi build'i yapar: temizlenmiş kayıt yazılır, bellekteki durum sıfırlanır, /build Plan ekranında açılır. */
  window.BuildPlan = {
    importShared(data) {
      const clean = normalize(data);
      localStorage.setItem(KEY, JSON.stringify(clean));
      try { localStorage.setItem(SCREEN_KEY, 'plan'); } catch { /* kalıcı olmasa da çalışır */ }
      loaded = false;            // openBuild kaydı yeniden okur
      jewels.clear();
      gear.clear();
      seen.clear();
      stepIdx = 0;
      subtab = 'agac';
      say('');
    },
  };

  /* app.js "/build" rotasında çağırır. */
  window.openBuild = async () => {
    if (!loaded) {
      loaded = true;
      try { classes = await (await fetch('/api/classes')).json(); } catch { classes = []; }
      try { itemData = await loadItems(); } catch { itemData = null; }   // silah/yan el seçenekleri için
      try { build = normalize(JSON.parse(localStorage.getItem(KEY) || 'null')); } catch { build = fresh(); }
      screen = startScreen();
      seen.add(screen);
    }
    draw();
    if (build.steps.some(st => st.nodes.length) && !plan) ensurePlan().then(draw, () => {});   // kayıtlı yolun node adları için
  };
})();
