/* Build planlayıcı (/build): karakter + seviye aralıklı adımlar. Her adımda skill/support düzenleyicisi (web/skilleditor.js).
   "Yol çiz": seçilen skill'lere göre pasif ağaç yolu (web/planner.js) seviye adımlarına bölünür (step.nodes = o adıma kadar alınan
   node'lar, birikimli). Eşya adımı sonraki sürümlerde eklenir (step.gear).
   Kayıt: localStorage['poegems.build'] (JSON). Oyun verisi sürümü değişirse silinen gem'ler düzenleyicide adıyla değil kimliğiyle görünür. */
(() => {
  const KEY = 'poegems.build', MAX_LEVEL = 100, MAX_STEPS = 12;
  let build = null, classes = [], loaded = false;
  const editors = [];

  const CHECKPOINTS = [10, 20, 30, 50, 70, 90];          // "Yol çiz" bu seviyelerde adım keser
  const DEFENSE = [['Hasar ağırlıklı', 0.1], ['Dengeli', 0.35], ['Dayanıklı', 0.8]];
  let plan = null;                                        // { data, graph }: ağaç verisi, ilk "Yol çiz"de yüklenir
  const fresh = () => ({ v: 1, name: '', cls: '', asc: '', ascAuto: false, skills: [], defense: 0.35, excluded: [], steps: [step(1, 10, 'Başlangıç')] });
  const step = (from, to, title) => ({ from, to, title, note: '', skills: [], nodes: [], gear: {} });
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
    b.steps = data.steps.slice(0, MAX_STEPS).map(s => ({
      from: clamp(+s.from || 1), to: clamp(+s.to || 1), title: String(s.title || '').slice(0, 80), note: String(s.note || '').slice(0, 2000),
      skills: cleanSkills(s.skills),
      nodes: Array.isArray(s.nodes) ? s.nodes.map(String).slice(0, 400) : [], gear: s.gear && typeof s.gear === 'object' ? s.gear : {},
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
    const editor = SkillEditor.create(host, { skills: () => s.skills, onChange: save, say, charLevel: () => s.to });
    editors.push(editor);
    editor.draw();
    const previous = build.steps[i - 1];
    const copy = previous?.skills.length ? el('button', { className: 'chip', textContent: 'Önceki adımın skill\'lerini kopyala',
      title: 'Önceki adımdaki skill ve support\'ları bu adıma kopyalar (var olanların yerine geçer).',
      onclick: () => {
        if (s.skills.length && !confirm('Bu adımdaki skill\'ler önceki adımınkilerle değişsin mi?')) return;
        s.skills = JSON.parse(JSON.stringify(previous.skills));
        save();
        draw();
      } }) : null;
    return el('section', { className: 'buildstep' },
      el('div', { className: 'stephead' },
        el('span', { className: 'sub', textContent: `Adım ${i + 1}` }), el('label', { className: 'sub' }, 'Sv ',
          num(s.from, 1, v => { s.from = v; if (s.to < v) s.to = v; save(); draw(); }), ' – ',
          num(s.to, 1, v => { s.to = Math.max(v, s.from); save(); draw(); })),
        title,
        el('button', { className: 'mini', textContent: '✕', title: 'Adımı sil', disabled: build.steps.length < 2,
          onclick: () => { if (confirm('Bu adım silinsin mi?')) { build.steps.splice(i, 1); save(); draw(); } } })),
      treeBlock(s),
      el('details', { className: 'stepmore', open: !s.nodes.length },
        el('summary', { textContent: `Bu adımın skill ve support'ları (${s.skills.length}) ve notların` }), host, copy, note));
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
  async function profileOf(skills) {
    const list = [];
    for (const skill of skills) {
      const meta = byId.get(skill.gem);
      let gem = null;
      try { gem = await getGem(skill.gem); } catch { /* metin olmadan etiketlerle devam */ }
      const goals = new Set(skill.goals);
      skill.supports.forEach(id => (byId.get(id)?.goals || []).forEach(g => goals.add(g)));
      list.push({ name: meta?.name, type: meta?.type, tags: meta?.tags || [], text: gemText(gem), role: skill.role, goals: [...goals] });
    }
    return Planner.profile(list);
  }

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
    const result = Planner.plan({ ...base, asc, budget: Planner.pointsAt(last), ascBudget: asc ? Planner.ascPointsAt(last) : 0 });
    const details = new Map();
    for (const skill of build.skills) { try { details.set(skill.gem, await getGem(skill.gem)); } catch { /* seviye olduğu gibi kalır */ } }
    let from = 1;
    build.steps = CHECKPOINTS.map(level => {
      const nodes = [...result.order.slice(0, Planner.pointsAt(level)), ...result.ascOrder.slice(0, Planner.ascPointsAt(level))];
      const made = step(from, level, `Sv ${from}-${level}`);
      made.nodes = nodes;
      made.skills = JSON.parse(JSON.stringify(build.skills)).map(k => {
        const gem = details.get(k.gem);
        if (gem) k.level = Math.min(k.level, SkillEditor.bestLevel(gem, level));
        return k;
      });
      from = level + 1;
      return made;
    });
    build.reasons = {};
    for (const id of [...result.order, ...result.ascOrder]) if (data.nodes[id].t === 'notable') build.reasons[id] = reasonOf(result.why[id] || []);
    build.ranking = ranked.map(r => ({ id: r.asc.id, name: r.asc.name, total: Math.round(r.total * 10) / 10 }));
    save();
    draw();
    say(`Yol çizildi: ${CHECKPOINTS.length} adım, ${result.order.length} pasif puanı` + (asc ? ` + ${result.ascOrder.length} ascendancy puanı (${asc.name})` : '') +
      (filled ? `; ${filled} support oyunun önerilerinden takıldı.` : '.'));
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
    const ranking = build.ranking?.length ? el('p', { className: 'sub', textContent: 'Ascendancy uyumu (skill\'lerinle eşleşen notable puanı): ' +
      build.ranking.map(r => `${r.name} ${r.total}`).join(' · ') + (build.ascAuto ? ' — en yükseği seçildi; üstten değiştirebilirsin.' : '') }) : null;
    put(host, el('h2', { className: 'sub', textContent: 'Skill\'lerin' }), skillHost, defense,
      el('div', { className: 'setup-bar' }, el('button', { className: 'chip primary', textContent: 'Yol çiz', onclick: drawPath,
        title: 'Seçtiğin skill\'lere göre her seviye adımı için pasif ağaçta alınacak node\'ları önerir' }),
        el('span', { className: 'sub', textContent: 'Tahmini öneridir: skill etiketleri ve node metinlerine göre puanlanır, DPS hesaplamaz.' })),
      excluded, ranking);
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
    const notables = fresh.filter(id => data.nodes[id].t === 'notable');
    const small = fresh.length - notables.length;
    const row = id => {
      const lines = Planner.statsOf(data, cls, asc, id);
      const why = build.reasons?.[id];
      return el('li', {}, el('div', {}, el('b', { textContent: data.nodes[id].n }), data.nodes[id].a ? el('span', { className: 'sub', textContent: ' (ascendancy)' }) : null,
        el('button', { className: 'mini', textContent: '✕', title: 'Bu node\'u istemiyorum: yol onsuz yeniden çizilir',
          onclick: () => { build.excluded = [...new Set([...build.excluded, id])]; save(); drawPath(); } })),
        ...lines.map(line => turkish(el('div', { className: 'nodeline' }), line)),
        why ? el('div', { className: 'nodewhy', textContent: '💡 ' + why }) : null);
    };
    return el('div', { className: 'treeblock' },
      el('div', { className: 'sub', textContent: `Bu adıma kadar ${s.nodes.length} pasif puan harcanmış olur; bu adımda ${fresh.length} yeni (${notables.length} büyük node, ${small} yol/küçük node). Büyük node'lar:` }),
      notables.length ? el('ul', { className: 'newnodes' }, ...notables.map(row)) : null,
      el('button', { className: 'chip', textContent: 'Ağaçta göster',
        title: 'Bu adıma kadar alınan node\'ları pasif ağaç sayfasında açar',
        onclick: () => { Tree.pending = { cls: build.cls, asc: build.asc, nodes: s.nodes, skills: s.skills.map(k => ({ gem: k.gem, level: k.level, supports: [...k.supports] })) }; navigate('/agac'); } }));
  }

  /* ---- Eşya önerisi: slot başına aranacak modlar + "Ticarette ara" bağlantısı (items.js) ---- */
  const ITEM_LEVELS = [20, 30, 50, 70, 90];
  const ARMOUR = [['int', 'Enerji kalkanı (Int)'], ['dex', 'Evasion (Dex)'], ['str', 'Zırh (Str)']];
  const itemUi = { level: 90, kind: 'int', league: localStorage.getItem('poegems.league') || 'Conquerors of Wraeclast', items: null, result: null, msg: '' };
  const rangesOf = text => (text.match(/\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)/g) || []).map(r => r.slice(1, -1)).join(' / ');
  async function suggestItems() {
    if (!build.skills.some(k => k.role !== 'utility')) { itemUi.msg = 'Önce en az bir hasar veren skill ekle.'; return drawItems(); }
    itemUi.msg = 'Hesaplanıyor…';
    drawItems();
    try {
      if (!itemUi.items) itemUi.items = await (await fetch('/api/items')).json();
      const profile = await profileOf(build.skills);
      itemUi.result = Items.recommend({ items: itemUi.items, profile, defense: build.defense, level: itemUi.level, kind: itemUi.kind });
      itemUi.msg = '';
    } catch { itemUi.msg = 'Eşya verisi yüklenemedi.'; }
    drawItems();
  }
  function modRow(m) {
    const span = turkish(el('span', { className: 'nodeline' }), m.text.replace(/\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)/g, (_, a, b) => Math.round((+a + +b) / 2)));
    return el('li', {}, span, el('span', { className: 'sub', textContent: `  [${rangesOf(m.text) || '-'}] · eşya seviyesi ${m.lvl}+`, title: m.text }));
  }
  function drawItems() {
    const host = $('build-items');
    if (!host) return;
    const levels = el('div', { className: 'goalbar' }, el('span', { className: 'sub', textContent: 'Karakter seviyesi:' }),
      ...ITEM_LEVELS.map(lv => el('button', { className: 'chip' + (itemUi.level === lv ? ' on' : ''), textContent: String(lv),
        onclick: () => { itemUi.level = lv; if (itemUi.result) suggestItems(); else drawItems(); } })));
    const kind = el('select', { title: 'Kask/gövde/eldiven/bot için taban türü: bazı modlar yalnız belli türe çıkar' },
      ...ARMOUR.map(([id, label]) => el('option', { value: id, textContent: label, selected: id === itemUi.kind })));
    kind.onchange = () => { itemUi.kind = kind.value; if (itemUi.result) suggestItems(); };
    const league = el('input', { className: 'box', value: itemUi.league, size: 22, title: 'Ticaret sitesindeki lig adı: lig değişince buradan güncelle' });
    league.setAttribute('list', 'league-list');
    league.onchange = () => { itemUi.league = league.value.trim() || 'Standard'; localStorage.setItem('poegems.league', itemUi.league); drawItems(); };
    const cards = (itemUi.result || []).map(rec => {
      const rows = [...rec.prefixes, ...rec.suffixes];
      return el('div', { className: 'itemcard' },
        el('div', {}, el('b', { textContent: rec.name }), ' ',
          rows.length ? el('a', { className: 'chip', textContent: 'Ticarette ara', target: '_blank', rel: 'noopener',
            href: Items.tradeUrl(rec, itemUi.league, 3), title: 'pathofexile.com ticaret sayfasını yeni sekmede açar: bu modlardan en az 3 tanesi olan eşyalar' }) : null),
        rows.length ? el('ul', { className: 'newnodes' },
          el('li', { className: 'sub', textContent: 'Ön ek (prefix)' }), ...rec.prefixes.map(modRow),
          el('li', { className: 'sub', textContent: 'Son ek (suffix)' }), ...rec.suffixes.map(modRow)) : el('p', { className: 'sub', textContent: 'Bu slot için uygun mod bulunamadı.' }));
    });
    put(host, el('h2', { className: 'sub', textContent: 'Eşya önerisi' }),
      el('p', { className: 'sub', textContent: 'Skill\'lerine göre her slotta aranacak modlar (seçtiğin seviyede çıkabilen en yüksek kademe). Tahmini öneridir: modlar metinlerine göre puanlanır, DPS hesaplamaz. Silahlar henüz yok. Dirençlerini 75\'e tamamlamayı unutma.' }),
      levels, el('div', { className: 'goalbar' }, el('span', { className: 'sub', textContent: 'Zırh türü:' }), kind, el('span', { className: 'sub', textContent: 'Lig:' }), league,
        el('button', { className: 'chip primary', textContent: 'Eşya öner', onclick: suggestItems })),
      el('datalist', { id: 'league-list' }, ...['Conquerors of Wraeclast', 'HC Conquerors of Wraeclast', 'Standard', 'Hardcore'].map(v => el('option', { value: v }))),
      itemUi.msg ? el('p', { className: 'sub', textContent: itemUi.msg }) : null,
      el('div', { className: 'itemgrid' }, ...cards));
  }

  function draw() {
    editors.splice(0).forEach(e => e.destroy());
    drawHeader();
    put($('build-plan'), planControls());
    drawItems();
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
    if (!confirm('Tüm build silinsin mi?')) return;
    build = fresh();
    save();
    say('');
    draw();
  };

  /* app.js "/build" rotasında çağırır. */
  window.openBuild = async () => {
    if (!loaded) {
      loaded = true;
      try { classes = await (await fetch('/api/classes')).json(); } catch { classes = []; }
      try { build = normalize(JSON.parse(localStorage.getItem(KEY) || 'null')); } catch { build = fresh(); }
    }
    draw();
    if (build.steps.some(st => st.nodes.length) && !plan) ensurePlan().then(draw, () => {});   // kayıtlı yolun node adları için
  };
})();
