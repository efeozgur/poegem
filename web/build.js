/* Build planlayıcı (/build): karakter + seviye aralıklı adımlar. Her adımda skill/support düzenleyicisi (web/skilleditor.js).
   "Yol çiz": seçilen skill'lere göre pasif ağaç yolu (web/planner.js) seviye adımlarına bölünür (step.nodes = o adıma kadar alınan
   node'lar, birikimli). Her adımda "Eşya öner": o adımın seviyesine göre silah, yan el, zırh ve takılarda aranacak modlar ve
   adımın seviye aralığıyla "Ticarette ara" bağlantıları (web/items.js); sonuç kaydedilmez, tercihler poegems.itemprefs'te.
   Kayıt: localStorage['poegems.build'] (JSON). Oyun verisi sürümü değişirse silinen gem'ler düzenleyicide adıyla değil kimliğiyle görünür. */
(() => {
  const KEY = 'poegems.build', MAX_LEVEL = 100, MAX_STEPS = 12;
  let build = null, classes = [], loaded = false;
  const editors = [];

  const CHECKPOINTS = [10, 20, 30, 50, 70, 90];          // "Yol çiz" bu seviyelerde adım keser
  const DEFENSE = [['Hasar ağırlıklı', 0.1], ['Dengeli', 0.35], ['Dayanıklı', 0.8]];
  let plan = null;                                        // { data, graph }: ağaç verisi, ilk "Yol çiz"de yüklenir
  const fresh = () => ({ v: 1, name: '', cls: '', asc: '', ascAuto: false, skills: [], defense: 0.35, excluded: [], keys: [], steps: [step(1, 10, 'Başlangıç')] });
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
  function normalize(data) {
    const b = fresh();
    if (!data || data.v !== 1 || !Array.isArray(data.steps)) return b;
    b.name = String(data.name || '').slice(0, 80);
    b.cls = String(data.cls || '');
    b.asc = String(data.asc || '');
    b.ascAuto = !!data.ascAuto;
    b.skills = cleanSkills(data.skills);
    b.defense = DEFENSE.some(([, v]) => v === data.defense) ? data.defense : 0.35;
    if (data.reasons && typeof data.reasons === 'object') b.reasons = Object.fromEntries(Object.entries(data.reasons).slice(0, 400).map(([k, v]) => [k, String(v).slice(0, 200)]));
    if (Array.isArray(data.ranking)) b.ranking = data.ranking.slice(0, 6).map(r => ({ id: String(r.id), name: String(r.name), total: +r.total || 0 }));
    b.excluded = (Array.isArray(data.excluded) ? data.excluded : []).map(String).slice(0, 200);
    b.keys = (Array.isArray(data.keys) ? data.keys : []).map(String).slice(0, 6);   // yola eklenmesi istenen keystone'lar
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
      if (next && next.from <= s.to) out.push(`"${label(s)}" ile "${label(next)}" seviye aralıkları çakışıyor.`);
      else if (next && next.from > s.to + 1) out.push(`Sv ${s.to + 1}-${next.from - 1} arası hiçbir adımda yok.`);
    });
    return out;
  }
  const label = s => s.title || `Sv ${s.from}-${s.to}`;

  /* ---- sayfa ---- */
  function drawHeader() {
    const classSelect = el('select', { title: 'Sınıf' }, el('option', { value: '', textContent: 'Sınıf seç…' }),
      ...classes.map(c => el('option', { value: c.name, textContent: c.name })));
    classSelect.value = build.cls;
    const ascSelect = el('select', { title: 'Ascendancy' }, el('option', { value: '', textContent: 'Ascendancy: yok / sonra' }));
    const fill = () => {
      const cls = classes.find(c => c.name === build.cls);
      ascSelect.replaceChildren(el('option', { value: '', textContent: 'Ascendancy: yok / sonra' }),
        ...(cls?.asc || []).map(a => el('option', { value: a.id, textContent: a.name })));
      ascSelect.value = (cls?.asc || []).some(a => a.id === build.asc) ? build.asc : '';
    };
    fill();
    classSelect.onchange = () => { build.cls = classSelect.value; build.asc = ''; build.ascAuto = true; fill(); save(); };
    ascSelect.onchange = () => { build.asc = ascSelect.value; build.ascAuto = !ascSelect.value; save(); };
    const name = el('input', { className: 'box', value: build.name, placeholder: 'Build adı (örn. Shadow · Fire Trap)', maxLength: 80 });
    name.oninput = () => { build.name = name.value; save(); };
    put($('build-head'), name, el('div', { className: 'row' }, classSelect, ascSelect));
  }

  function stepCard(s, i) {
    const num = (value, min, onchange) => {
      const input = el('input', { type: 'number', className: 'lvl', min, max: MAX_LEVEL, value });
      input.onchange = () => onchange(clamp(+input.value || min));
      return input;
    };
    const title = el('input', { className: 'box', value: s.title, placeholder: 'Adım adı (örn. Başlangıç)', maxLength: 80 });
    title.oninput = () => { s.title = title.value; save(); };
    const note = el('textarea', { className: 'box', rows: 3, placeholder: 'Bu adım için notların (neyi neden alıyorsun, ne zaman geçersin…)', maxLength: 2000 });
    note.value = s.note;
    note.oninput = () => { s.note = note.value; save(); };
    const host = el('div', { className: 'build-skills' });
    // Bu düzenleyicideki her değişiklik adımı "elle düzenlendi" yapar: Yol çiz / Yola ekle bu adımın skill'lerine dokunmaz.
    const editor = SkillEditor.create(host, { skills: () => s.skills, onChange: () => { s.auto = false; edited.hidden = false; save(); }, say, charLevel: () => s.to });
    editors.push(editor);
    editor.draw();
    const previous = build.steps[i - 1];
    const copy = previous?.skills.length ? el('button', { className: 'chip', textContent: 'Önceki adımın skill\'lerini kopyala',
      title: 'Önceki adımdaki skill ve support\'ları bu adıma kopyalar (var olanların yerine geçer).',
      onclick: () => {
        if (s.skills.length && !confirm('Bu adımdaki skill\'ler önceki adımınkilerle değişsin mi?')) return;
        s.skills = JSON.parse(JSON.stringify(previous.skills));
        s.auto = false;
        save();
        draw();
      } }) : null;
    // Elle düzenlenmiş adımda: korunduğunu söyler, planın skill'lerine dönme yolu verir.
    const edited = el('div', { className: 'sub stepauto', hidden: !isEdited(s) }, 'Bu adımın skill\'leri elle düzenlendi: yol yeniden çizilince korunur, plana sonradan eklenen skill\'leri almaz. ',
      el('button', { className: 'chip', textContent: 'Plan skill\'lerine dön', title: 'Bu adımın skill ve support\'larını yukarıdaki plan skill\'leriyle yeniden doldurur',
        onclick: async () => {
          if (!confirm('Bu adımın skill\'leri plandakilerle değişsin mi?')) return;
          s.skills = planSkills(s.to, await gemDetails());
          s.auto = true;
          save();
          draw();
        } }));
    return el('section', { className: 'buildstep' },
      el('div', { className: 'stephead' },
        el('span', { className: 'sub', textContent: `Adım ${i + 1}` }), el('label', { className: 'sub' }, 'Sv ',
          num(s.from, 1, v => { s.from = v; if (s.to < v) s.to = v; gear.delete(s); save(); draw(); }), ' – ',
          num(s.to, 1, v => { s.to = Math.max(v, s.from); gear.delete(s); save(); draw(); })),
        title,
        el('button', { className: 'mini', textContent: '✕', title: 'Adımı sil', disabled: build.steps.length < 2,
          onclick: () => { if (confirm('Bu adım silinsin mi?')) { build.steps.splice(i, 1); save(); draw(); } } })),
      treeBlock(s),
      stepActions(s),
      gearBlock(s),
      el('details', { className: 'stepmore', open: !s.nodes.length },
        el('summary', { textContent: `Bu adımın skill ve support'ları (${s.skills.length}) ve notların` }), edited, host, copy, note));
  }


  /* ---- pasif ağaç yolu (web/planner.js) ---- */
  async function ensurePlan() {
    if (plan) return plan;
    const response = await fetch('/api/tree');
    if (!response.ok) throw new Error('Ağaç verisi yok.');
    const data = await response.json();
    plan = { data, graph: Planner.makeGraph(data) };
    return plan;
  }
  // Gem açıklaması + seviye-1 stat satırları (goals.py ile aynı kaynak), planlayıcının skill profili için.
  const gemText = gem => {
    const effect = gem?.effects?.[0], set = effect?.sets?.[0];
    return ((effect?.description || '') + ' ' + (set ? (Object.values(set.lines)[0] || []).join(' ') : '')).trim();
  };
  // Planlayıcının ve keystone önerisinin kullandığı skill listesi (etiket, metin, rol, hedefler, silah).
  async function skillList(skills) {
    const list = [];
    for (const skill of skills) {
      const meta = byId.get(skill.gem);
      let gem = null;
      try { gem = await getGem(skill.gem); } catch { /* metin olmadan etiketlerle devam */ }
      const goals = new Set(skill.goals);
      skill.supports.forEach(id => (byId.get(id)?.goals || []).forEach(g => goals.add(g)));
      list.push({ name: meta?.name, type: meta?.type, tags: meta?.tags || [], text: gemText(gem), role: skill.role, goals: [...goals], weapon: meta?.weapon || '' });
    }
    return list;
  }
  async function profileOf(skills) { return Planner.profile(await skillList(skills)); }

  async function drawPath() {
    if (!build.cls) return say('Önce sınıf seç.');
    const skills = build.skills.filter(k => k.role !== 'utility');
    if (!skills.length) return say('En az bir hasar veren skill ekle (rolü "Hasarsız" olmasın).');
    say('Yol hesaplanıyor…');
    let tree;
    try { tree = await ensurePlan(); } catch (error) { return say(error.message); }
    const { data, graph } = tree;
    const cls = data.classes.find(c => c.name === build.cls);
    if (!cls) return say('Bu sınıf ağaç verisinde yok.');
    // Support'u olmayan skill'lere oyunun önerdiklerinden (ve hedeflerinden) takılır; kullanıcının seçtiği support'lara dokunulmaz.
    // Hangi eski adımların skill'leri elle düzenlenmiş: plan skill'lerine support doldurulmadan ÖNCE sınıflanır (eski kayıtlar planla karşılaştırılır).
    const wasEdited = new Map(build.steps.map(o => [o, isEdited(o)]));
    let filled = 0;
    for (const skill of build.skills) {
      if (skill.supports.length) continue;
      let gem = null;
      try { gem = await getGem(skill.gem); } catch { continue; }
      const { picks } = SkillEditor.pickSupports(skill, gem);
      skill.supports.push(...picks);
      filled += picks.length;
    }
    const profile = await profileOf(build.skills);
    const base = { data, graph, cls, profile, defense: build.defense, exclude: new Set(build.excluded) };
    const ranked = Planner.rankAscendancies(base);
    if ((build.ascAuto || !build.asc) && ranked.length) build.asc = ranked[0].asc.id;
    const asc = cls.asc.find(a => a.id === build.asc) || null;
    const last = CHECKPOINTS[CHECKPOINTS.length - 1];
    const result = Planner.plan({ ...base, asc, budget: Planner.pointsAt(last), ascBudget: asc ? Planner.ascPointsAt(last) : 0, force: build.keys, checkpoints: CHECKPOINTS });
    const details = await gemDetails();
    // Yazdığın adım adları, notlar ve elle düzenlediğin adım skill'leri kaybolmasın: önce aynı bitiş seviyeli eski adımla eşleşir (iç içe kalır), eşleşmeyenler aşağıda taşınır.
    const oldSteps = build.steps, usedOld = new Set(), carried = new Set();
    const customTitle = t => t && t !== 'Başlangıç' && !/^Sv \d+-\d+$/.test(t) && !/^Adım \d+$/.test(t);
    let from = 1;
    build.steps = CHECKPOINTS.map(level => {
      const nodes = [...result.order.slice(0, Planner.pointsAt(level)), ...result.ascOrder.slice(0, Planner.ascPointsAt(level))];
      const made = step(from, level, `Sv ${from}-${level}`);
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
      const text = (o.note.trim() ? `[Önceki adım Sv ${o.from}-${o.to}] ${o.note}` : '');
      const names = o.skills.map(k => byId.get(k.gem)?.name).filter(Boolean).join(', ');
      const spot = build.steps.find(n => !carried.has(n));
      const target = spot || build.steps[build.steps.length - 1];
      if (spot) {
        carried.add(spot); spot.note = text; if (customTitle(o.title)) spot.title = o.title;
        if (wasEdited.get(o)) { spot.skills = JSON.parse(JSON.stringify(o.skills)); spot.auto = false; }   // elle düzenlenen skill'ler notla birlikte taşınır
      } else {
        // Yer yok: not son adıma eklenir; skill'ler oraya sığmaz, adları nota yazılır.
        const extra = wasEdited.get(o) && names ? `[Önceki adım Sv ${o.from}-${o.to} skill'leri: ${names}]` : '';
        target.note = [target.note, text || `[Önceki adım Sv ${o.from}-${o.to}: ${o.title}]`, extra].filter(Boolean).join('\n\n');
      }
      moved++;
    }
    build.reasons = {};
    for (const id of [...result.order, ...result.ascOrder]) if (data.nodes[id].t === 'notable') build.reasons[id] = reasonOf(result.why[id] || []);
    for (const f of result.forced) if (f.ok) build.reasons[f.id] = 'Yola eklemeyi seçtiğin keystone: ağaçta ' + f.cost + ' ek puanlık bir yol gerektirir.';
    const lost = result.forced.filter(f => !f.ok).map(f => data.nodes[f.id].n);
    build.ranking = ranked.map(r => ({ id: r.asc.id, name: r.asc.name, total: Math.round(r.total * 10) / 10 }));
    save();
    draw();
    say(`Yol çizildi: ${CHECKPOINTS.length} adım, ${result.order.length} pasif puanı` + (asc ? ` + ${result.ascOrder.length} ascendancy puanı (${asc.name})` : '') +
      (filled ? `; ${filled} support oyunun önerilerinden takıldı.` : '.') +
      (lost.length ? ` Keystone eklenemedi (bütçeye sığmadı): ${lost.join(', ')}.` : '') +
      (moved ? ` ${moved} adımın notu/adı seviye aralığı eşleşmediği için başka adıma taşındı.` : ''));
  }

  /* ---- Keystone önerisi (web/keystones.js): skill'lerine uyan/çelişen keystone'lar, ağaçta kaç puan uzakta; "Yola ekle" ile yola girer ---- */
  const KS_NOTE = 'Keystone\'lar çift kenarlıdır (bir şey verir, bir şeyi kapatır). Bu liste skill etiketlerine ve oyundaki metne göre elle yazılmış kurallarla hazırlanır; '
    + 'DPS hesabı değildir ve Path of Building ile doğrulanmamıştır. Puan, ağaçtaki en kısa yoldur; yoldaki node\'lar skill\'ine uymayabilir ve yola eklenince planın en düşük puanlı node\'ları yerine gider.';
  const KS_GROUPS = { fit: 'Skill\'lerine uyanlar', depends: 'Duruma bağlı', clash: 'Dikkat: skill\'lerinle çelişenler' };
  function keystoneRow(k, node, data, cls, graph) {
    const chosen = build.keys.includes(k.id);
    const taken = build.steps.find(st => st.nodes.includes(k.id));
    const cost = k.cost === null ? 'ulaşılamıyor' : taken ? `yolunda (${label(taken)})` : `${k.cost} ek pasif puan` + (k.level ? ` · Sv ${k.level}'de karşılanır` : '');
    const add = el('button', { className: 'chip' + (chosen ? ' on' : ''), textContent: chosen ? 'Yoldan çıkar' : 'Yola ekle', disabled: k.cost === null,
      title: chosen ? 'Bu keystone\'u yoldan çıkarır ve yolu yeniden çizer' : 'Keystone\'a giden yolu plana ekler ve yolu yeniden çizer (adım adlarını/notlarını yeniden oluşturur)',
      onclick: () => { build.keys = chosen ? build.keys.filter(x => x !== k.id) : [...build.keys, k.id]; save(); drawPath(); } });
    const show = el('button', { className: 'chip', textContent: 'Ağaçta göster', disabled: k.cost === null, title: 'Sınıf başlangıcından bu keystone\'a giden en kısa yolu pasif ağaç sayfasında açar',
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
    const note = el('p', { className: 'sub', textContent: KS_NOTE });
    if (!build.cls) return put(host, el('h2', { className: 'sub', textContent: 'Keystone önerisi' }), el('p', { className: 'sub', textContent: 'Önce sınıfını seç.' }));
    if (!build.skills.some(k => k.role !== 'utility')) return put(host, el('h2', { className: 'sub', textContent: 'Keystone önerisi' }), el('p', { className: 'sub', textContent: 'Önce en az bir hasar veren skill ekle: öneri skill\'lerine göre yapılır.' }));
    let tree, list;
    try { tree = await ensurePlan(); list = await skillList(build.skills); } catch { return put(host, el('p', { className: 'sub', textContent: 'Keystone önerisi için ağaç verisi yüklenemedi.' })); }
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
    put(host, el('h2', { className: 'sub', textContent: 'Keystone önerisi' }), note,
      el('p', { className: 'sub', textContent: have.length ? 'Puan, çizilmiş yolunun üstüne eklenecek ek puandır.' : 'Puan, sınıf başlangıcından hesaplanır (Yol çiz\'den sonra yolunun üstüne eklenecek ek puana döner).' }),
      ...(sections.length ? sections : [el('p', { className: 'sub', textContent: 'Keystone verisi bulunamadı.' })]));
  }
  function planControls() {
    const host = el('div', { className: 'planbox' });
    const skillHost = el('div', { className: 'build-skills' });
    const editor = SkillEditor.create(skillHost, { skills: () => build.skills, onChange: save, say, roles: true });
    editors.push(editor);
    editor.draw();
    const defense = el('div', { className: 'goalbar' }, el('span', { className: 'sub', textContent: 'Öncelik:' }),
      ...DEFENSE.map(([label, value]) => el('button', { className: 'chip' + (build.defense === value ? ' on' : ''), textContent: label,
        title: 'Savunma node\'larına verilen ağırlık: hasar ağırlıklı seçince yol çoğunlukla hasar node\'larından geçer.',
        onclick: () => { build.defense = value; save(); draw(); } })));
    const excluded = build.excluded.length ? el('div', { className: 'supchips' }, el('span', { className: 'sub', textContent: 'Dışlanan:' }),
      ...build.excluded.map(id => el('span', { className: 'supchip' }, plan?.data.nodes[id]?.n || id,
        el('button', { textContent: '×', title: 'Dışlamayı kaldır', onclick: () => { build.excluded = build.excluded.filter(x => x !== id); save(); drawPath(); } })))) : null;
    const keyChips = build.keys.length ? el('div', { className: 'supchips' }, el('span', { className: 'sub', textContent: 'Yola eklenen keystone\'lar:' }),
      ...build.keys.map(id => el('span', { className: 'supchip' }, plan?.data.nodes[id]?.n || 'Keystone',
        el('button', { textContent: '×', title: 'Yoldan çıkar', onclick: () => { build.keys = build.keys.filter(x => x !== id); save(); drawPath(); } })))) : null;
    const ranking = build.ranking?.length ? el('p', { className: 'sub', textContent: 'Ascendancy uyumu (skill\'lerinle eşleşen notable puanı): ' +
      build.ranking.map(r => `${r.name} ${r.total}`).join(' · ') + (build.ascAuto ? ' — en yükseği seçildi; üstten değiştirebilirsin.' : '') }) : null;
    const ksHost = el('div', { className: 'keystones' });
    paintKeystones(ksHost);
    put(host, el('h2', { className: 'sub', textContent: 'Skill\'lerin' }), skillHost, defense,
      el('div', { className: 'setup-bar' }, el('button', { className: 'chip primary', textContent: 'Yol çiz', onclick: drawPath,
        title: 'Seçtiğin skill\'lere göre her seviye adımı için pasif ağaçta alınacak node\'ları önerir' }),
        el('span', { className: 'sub', textContent: 'Tahmini öneridir: skill etiketleri ve node metinlerine göre puanlanır, DPS hesaplamaz.' })),
      excluded, keyChips, ranking, ksHost, gearSettings());
    return host;
  }

  // Kural adı -> Türkçe kısa neden (planner.js lineScore kural adları).
  const WHY = { 'hasar': 'hasarını artırır', 'skill seviyesi': 'skill seviyesini yükseltir', 'trap limiti / cooldown': 'daha çok trap kullandırır',
    'ekstra hasar': 'ekstra hasar ekler', 'direnç delme': 'düşman direncini deler (daha çok hasar)', 'maruz bırakma': 'düşman direncini düşürür',
    'kritik': 'kritik vuruşu güçlendirir', 'eklenen hasar': 'sabit hasar ekler', 'cooldown': 'cooldown\'ı hızlandırır', 'saldırı hızı': 'saldırı hızı verir',
    'büyü hızı': 'büyü hızı verir', 'skill hızı': 'skill hızı verir', 'alan': 'alanı büyütür', 'mermi': 'mermi hasarı/hızı verir',
    'ailment': 'ilgili ailment\'i (yakma, dondurma…) güçlendirir', 'trap': 'trap/hazard skill\'lerini güçlendirir', 'zamanla hasar': 'zamanla hasarı artırır',
    'süre': 'süreyi uzatır', 'savunma': 'seni daha dayanıklı yapar', 'nitelik': 'nitelik (Str/Dex/Int) verir' };
  // Bir node'un en çok puan getiren iki kuralından "Neden:" cümlesi.
  function reasonOf(lines) {
    const byRule = new Map();
    for (const [, score, rule] of lines) if (score > 0.2 && WHY[rule]) byRule.set(rule, (byRule.get(rule) || 0) + score);
    const top = [...byRule].sort((a, b) => b[1] - a[1]).slice(0, 2).map(([rule]) => WHY[rule]);
    return top.length ? 'Skill\'lerin için ' + top.join(' ve ') + '.' : '';
  }
  // Oyun metnini Türkçeye çevirir (sitenin çeviri servisi: sözlük, yapay zekâ çevirisi); olmazsa İngilizcesi kalır.
  function turkish(span, text) {
    span.textContent = text;
    translate(text).then(r => { if (r?.tr) span.textContent = r.tr; }, () => {});
    return span;
  }

  // Bu adımda önceki adıma göre yeni alınanlar + "Ağaçta göster".
  function treeBlock(s) {
    if (!s.nodes.length) return el('p', { className: 'sub', textContent: 'Pasif ağaç yolu yok: yukarıdan "Yol çiz"e bas.' });
    const sorted = [...build.steps].sort((a, b) => a.from - b.from);
    const before = new Set(sorted[sorted.indexOf(s) - 1]?.nodes || []);
    const fresh = s.nodes.filter(id => !before.has(id));
    const data = plan?.data;
    if (!data) return el('p', { className: 'sub', textContent: `${s.nodes.length} node (ağaç verisi yükleniyor…)` });
    const cls = data.classes.find(c => c.name === build.cls), asc = cls?.asc.find(a => a.id === build.asc);
    const notables = fresh.filter(id => data.nodes[id].t === 'notable' || data.nodes[id].t === 'keystone');
    const small = fresh.length - notables.length;
    const row = id => {
      const lines = Planner.statsOf(data, cls, asc, id);
      const why = build.reasons?.[id];
      // Yola eklemeyi seçtiğin keystone "dışlanmaz", yoldan çıkarılır (build.keys); diğer node'lar eskisi gibi dışlanır.
      const picked = build.keys.includes(id);
      return el('li', {}, el('div', {}, el('b', { textContent: data.nodes[id].n }), data.nodes[id].a ? el('span', { className: 'sub', textContent: ' (ascendancy)' }) : null,
        picked
          ? el('button', { className: 'mini', textContent: 'Yoldan çıkar', title: 'Bu keystone\'u yoldan çıkarır ve yolu yeniden çizer',
            onclick: () => { build.keys = build.keys.filter(x => x !== id); save(); drawPath(); } })
          : el('button', { className: 'mini', textContent: '✕', title: 'Bu node\'u istemiyorum: yol onsuz yeniden çizilir',
            onclick: () => { build.excluded = [...new Set([...build.excluded, id])]; save(); drawPath(); } })),
        ...lines.map(line => turkish(el('div', { className: 'nodeline' }), line)),
        why ? el('div', { className: 'nodewhy', textContent: '💡 ' + why }) : null);
    };
    return el('div', { className: 'treeblock' },
      el('div', { className: 'sub', textContent: `Bu adıma kadar ${s.nodes.length} pasif puan harcanmış olur; bu adımda ${fresh.length} yeni (${notables.length} büyük node/keystone, ${small} yol/küçük node). Büyük node'lar:` }),
      notables.length ? el('ul', { className: 'newnodes' }, ...notables.map(row)) : null);
  }
  // Adım kartındaki eylem satırı: "Ağaçta göster" (yalnız yol çizilmişse) ve "Eşya öner" (her adımda).
  function stepActions(s) {
    return el('div', { className: 'stepactions' },
      s.nodes.length ? el('button', { className: 'chip', textContent: 'Ağaçta göster',
        title: 'Bu adıma kadar alınan node\'ları pasif ağaç sayfasında açar',
        onclick: () => { Tree.pending = { cls: build.cls, asc: build.asc, nodes: s.nodes, skills: s.skills.map(k => ({ gem: k.gem, level: k.level, supports: [...k.supports] })) }; navigate('/agac'); } }) : null,
      el('button', { className: 'chip primary', textContent: 'Eşya öner', onclick: () => suggestItems(s),
        title: `Sv ${s.from}-${s.to} için silah, yan el, zırh ve takılarda aranacak modları ve Ticaret bağlantılarını gösterir` }));
  }

  /* ---- Eşya önerisi (adım başına): adımın seviyesine göre slot başına modlar + seviye aralıklı "Ticarette ara" (items.js) ---- */
  const PREFS_KEY = 'poegems.itemprefs';
  const ARMOUR = [['int', 'Enerji kalkanı (Int)'], ['dex', 'Evasion (Dex)'], ['str', 'Zırh (Str)']];
  const OFFHAND_AUTO = [['auto', 'Yan el: otomatik'], ['none', 'Yan el: yok']];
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
    const auto = Items.weaponFor(byId.get(main?.gem)?.weapon);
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
    if (!skills.some(k => k.role !== 'utility')) { state.msg = 'Önce en az bir hasar veren skill ekle (bu adıma ya da yukarıdaki "Skill\'lerin" bölümüne).'; return paintGear(s); }
    state.msg = 'Hesaplanıyor…';
    paintGear(s);
    try {
      if (!itemData) itemData = await (await fetch('/api/items')).json();
      const profile = await profileOf(skills);
      const { weapon, offhand } = weaponsFor(skills);
      const slots = [weapon, offhand, ...slotsOf('armour')].filter(Boolean);
      state.result = Items.recommend({ items: itemData, profile, defense: build.defense, level: s.to, kind: prefs.kind, slots });
      state.msg = '';
    } catch { state.msg = 'Eşya verisi yüklenemedi.'; }
    paintGear(s);
  }
  const rerunOpen = () => build.steps.forEach(s => { if (gear.get(s)?.open && gear.get(s).result) suggestItems(s); });

  function modRow(m) {
    const span = turkish(el('span', { className: 'nodeline' }), m.text.replace(/\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)/g, (_, a, b) => Math.round((+a + +b) / 2)));
    return el('li', {}, span, el('span', { className: 'sub', textContent: `  [${rangesOf(m.text) || '-'}] · eşya seviyesi ${m.lvl}+`, title: m.text }));
  }
  const slotTitle = rec => rec.group === 'weapon' ? `Silah · ${rec.name}` : rec.group === 'offhand' ? `Yan el · ${rec.name}` : rec.name;
  function fillGear(s, state, host) {
    host.hidden = !state.open;
    if (!state.open) return;
    const range = state.range || { from: s.from, to: s.to };
    const cards = (state.result || []).map(rec => {
      const rows = [...rec.prefixes, ...rec.suffixes];
      return el('div', { className: 'itemcard' },
        el('div', {}, el('b', { textContent: slotTitle(rec) }), ' ',
          rows.length ? el('a', { className: 'chip', textContent: 'Ticarette ara', target: '_blank', rel: 'noopener',
            href: Items.tradeUrl(rec, prefs.league, 3, range),
            title: `pathofexile.com ticaret sayfasını yeni sekmede açar: bu modlardan en az 3 tanesi olan, gereken seviyesi ${range.from}-${range.to} arası eşyalar` }) : null),
        rows.length ? el('ul', { className: 'newnodes' },
          el('li', { className: 'sub', textContent: 'Ön ek (prefix)' }), ...rec.prefixes.map(modRow),
          el('li', { className: 'sub', textContent: 'Son ek (suffix)' }), ...rec.suffixes.map(modRow)) : el('p', { className: 'sub', textContent: 'Bu slot için uygun mod bulunamadı.' }));
    });
    put(host,
      el('div', { className: 'gearhead' }, el('b', { textContent: `Eşya önerisi · Sv ${range.from}-${range.to}` }),
        el('button', { className: 'mini', textContent: '✕', title: 'Kapat', onclick: () => { state.open = false; host.hidden = true; } })),
      el('p', { className: 'sub', textContent: `Her slotta bu seviyede çıkabilen en yüksek kademeler. "Ticarette ara" gereken seviyesi ${range.from}-${range.to} olan eşyaları arar `
        + '(eşya seviyesi ile gereken seviye her zaman örtüşmez; az sonuç çıkarsa bağlantıdaki aralığı ticaret sitesinde genişlet). '
        + 'Tahmini öneridir: modlar metinlerine göre puanlanır, DPS hesaplamaz. Dirençlerini 75\'e tamamlamayı unutma.' }),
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

  // Ortak eşya ayarları (plan bölümünde): zırh türü, silah, yan el, lig.
  function gearSettings() {
    const select = (value, options, title, onchange) => {
      const node = el('select', { title }, ...options.map(([id, label]) => el('option', { value: id, textContent: label, selected: id === value })));
      node.onchange = () => { onchange(node.value); savePrefs(); rerunOpen(); };
      return node;
    };
    const weapons = [['auto', 'Silah: ana skill\'e göre'], ...slotsOf('weapon').map(id => [id, itemData.slots[id].name])];
    const offhands = [...OFFHAND_AUTO, ...slotsOf('offhand').map(id => [id, itemData.slots[id].name])];
    const league = el('input', { className: 'box', value: prefs.league, size: 22, title: 'Ticaret sitesindeki lig adı: lig değişince buradan güncelle' });
    league.setAttribute('list', 'league-list');
    league.onchange = () => { prefs.league = league.value.trim() || 'Standard'; savePrefs(); rerunOpen(); };
    return el('div', { className: 'goalbar' }, el('span', { className: 'sub', textContent: 'Eşya:' }),
      select(prefs.kind, ARMOUR, 'Kask/gövde/eldiven/bot için taban türü: bazı modlar yalnız belli türe çıkar', v => { prefs.kind = v; }),
      itemData ? select(prefs.weapon, weapons, 'Aranacak silah türü: otomatikte ana skill\'in gem\'indeki silah kısıtına göre seçilir (büyülerde asa)', v => { prefs.weapon = v; }) : null,
      itemData ? select(prefs.offhand, offhands, 'Yan el: otomatikte silaha göre (yay: ok kılıfı, asa/sceptre: odak, tek el: kalkan, çift el: yok)', v => { prefs.offhand = v; }) : null,
      el('span', { className: 'sub', textContent: 'Lig:' }), league,
      el('datalist', { id: 'league-list' }, ...['Conquerors of Wraeclast', 'HC Conquerors of Wraeclast', 'Standard', 'Hardcore'].map(v => el('option', { value: v }))));
  }

  function draw() {
    editors.splice(0).forEach(e => e.destroy());
    drawHeader();
    put($('build-plan'), planControls());
    const problems = rangeProblems();
    put($('build-steps'), ...build.steps.map(stepCard),
      el('button', { className: 'chip', textContent: '+ Adım ekle', disabled: build.steps.length >= MAX_STEPS,
        onclick: () => {
          const last = [...build.steps].sort((a, b) => b.to - a.to)[0];
          const from = Math.min(MAX_LEVEL, (last?.to || 0) + 1);
          build.steps.push(step(from, Math.min(MAX_LEVEL, from + 9), `Adım ${build.steps.length + 1}`));
          save();
          draw();
        } }),
      ...problems.map(text => el('div', { className: 'sub warn', textContent: '⚠ ' + text })));
  }

  $('build-reset').onclick = () => {
    if (!confirm('Build tamamen temizlensin mi? Sınıf, ascendancy, skill\'ler, adımlar, pasif ağaç yolu ve eşya önerileri silinir. Geri alınamaz.')) return;
    build = fresh();
    gear.clear();          // açık eşya önerileri de gitsin (eşya ayarları: zırh türü, silah, lig korunur)
    save();
    say('');
    draw();
    window.scrollTo(0, 0);
  };

  /* app.js "/build" rotasında çağırır. */
  window.openBuild = async () => {
    if (!loaded) {
      loaded = true;
      try { classes = await (await fetch('/api/classes')).json(); } catch { classes = []; }
      try { itemData = await (await fetch('/api/items')).json(); } catch { itemData = null; }   // silah/yan el seçenekleri için
      try { build = normalize(JSON.parse(localStorage.getItem(KEY) || 'null')); } catch { build = fresh(); }
    }
    draw();
    if (build.steps.some(st => st.nodes.length) && !plan) ensurePlan().then(draw, () => {});   // kayıtlı yolun node adları için
  };
})();
