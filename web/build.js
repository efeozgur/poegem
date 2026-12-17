/* Build görüntüleyici (/build): bir Path of Building 2 kodunu okuyup (web/pob.js) tek sayfada gösterir: özet, skill'ler, ekipman, pasif ağaç.
   DPS, Path of Building motorundan gelir (server.py /api/dps-code; kod yalnız bunun için sunucuya gider, saklanmaz).
   Kayıt yalnız kodun kendisidir (localStorage['poegems.pobcode']). poe.ninja'dan veri çekilmez: yalnız süzülmüş listesine bağlantı verilir. */
(() => {
  const SAVES_KEY = 'poegems.pobsaves';
  const CODE_KEY = 'poegems.pobcode', LEAGUE_KEY = 'poegems.league', DEFAULT_LEAGUE = 'Conquerors of Wraeclast';
  let data = null, graph = null, items = null, art = { bases: {}, uniques: {}, levels: {}, classes: {} }, loading = null;
  let weaponSet = 0;                 // silah seti I / II
  let code = '', view = null, problem = '', entering = false, picked = 0, treeLevel = 0;
  let dps = null;                    // { result } | { msg } | null
  let run = 0;                       // eski DPS yanıtlarını ayırmak için
  let onLevel = [];                  // seviye kaydırıcısını izleyen bölümler
  let showSaves = false;             // üst şeritteki "Build'lerim" listesi açık mı
  let naming = false, renaming = '', saveNote = '';   // kayıt: ad kutusu açık mı, adı değiştirilen kayıt, uyarı
  let engine = null;                 // Promise<boolean>: DPS motoru var mı

  const load = (key, fallback = '') => { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } };
  const store = (key, value) => { try { localStorage.setItem(key, value); } catch { /* kalıcı olmasa da çalışır */ } };
  const host = () => $('build-body');
  const number = n => Math.round(n).toLocaleString(SITE_LANG === 'en' ? 'en-US' : 'tr-TR');
  const slug = text => text.toLowerCase().replace(/[^a-z0-9]+/g, '');

  function resources() {
    loading ||= Promise.all([
      fetch('/api/tree').then(r => r.json()),
      fetch('/api/items').then(r => r.json()).catch(() => null),
      fetch('/api/item-art').then(r => r.json()).catch(() => null),
      Synergy.load().catch(() => null),
    ]).then(([tree, itemData, itemArt]) => { data = tree; graph = Planner.makeGraph(tree); items = itemData; if (itemArt) art = itemArt; })
      .catch(error => { loading = null; throw error; });
    return loading;
  }

  // Metin İngilizce gelir; Türkçe sitede çeviri gelince yerine yazılır.
  function translated(node, text) {
    if (SITE_LANG === 'tr') translate(text).then(r => { if (r.tr) node.textContent = r.tr; }, () => {});
    return node;
  }

  /* ---------- kodu okuma ---------- */
  async function read(text, stage = null) {
    const clean = text.replace(/\s+/g, '');
    if (/^https?:/i.test(clean)) throw new Error('link');
    if (!Pob.isCode(clean)) throw new Error('pob');
    const xml = await Pob.inflate(clean);
    await resources();
    const got = Pob.read(xml, data, index, { maxSkills: 40, maxSupports: 6, stage });

    // Aynı skill iki grupta olabilir: en çok support'lu olan kalır; ana skill başa.
    const best = new Map();
    for (const k of got.skills) if (byId.has(k.gem) && (!best.has(k.gem) || best.get(k.gem).supports.length < k.supports.length)) best.set(k.gem, k);
    const skills = [...best.values()].sort((a, b) => (b.gem === got.mainGem) - (a.gem === got.mainGem) || b.supports.length - a.supports.length);

    // Ağaç: ikinci silah setine özel node'lar ayrılır; kalanı (seviye kaydırıcısı için) bağlantılı bir sıraya konur.
    const second = new Set(got.weaponSet2);
    const taken = got.nodes.filter(id => !second.has(id));
    const cls = got.cls, asc = cls.asc.find(a => a.id === got.asc) || null;
    const weight = id => ({ keystone: 3, notable: 2, jewel: 1.5 })[data.nodes[id].t] || 0.1;
    const main = Planner.orderNodes(data, graph, cls.start, taken.filter(id => !data.nodes[id].a), weight);
    const ascOrder = asc ? Planner.orderNodes(data, graph, asc.start, taken.filter(id => data.nodes[id].a === asc.id), weight) : [];
    // Gem seviyesi şartları (/api/gem): seviye kaydırıcısı skill'leri de buna göre gösterir.
    const details = new Map(await Promise.all(skills.map(k => getGem(k.gem).then(g => [k.gem, g], () => [k.gem, null]))));
    return { details, cls, asc, level: got.level || 90, mainGem: got.mainGem, skills, items: got.items, main, ascOrder,
      notes: got.notes, stages: got.stages, stage: got.stage, report: { ...got.report, second: got.nodes.length - taken.length } };
  }

  const ERRORS = {
    poe1: _('Bu bir Path of Exile 1 build\'i. Yalnız Path of Exile 2 (Path of Building 2) build\'leri yüklenebilir.'),
    link: _('Bu bir bağlantı. Sayfadaki kodu kopyalayıp onu yapıştır (poe.ninja\'da "Import code for Path of Building").'),
    tarayıcı: _('Tarayıcın bu kodu açamıyor, güncel bir tarayıcı dene.'),
  };
  async function open(text, stage = null) {
    problem = '';
    try {
      const next = await read(text, stage);
      code = text.replace(/\s+/g, '');
      view = next;
      entering = false;
      picked = 0;
      weaponSet = 0;
      naming = false;
      showSaves = false;
      saveNote = '';
      treeLevel = next.level;
      dps = null;
      store(CODE_KEY, code);
      draw();
      if (stage === null) scrollTo(0, 0);
      calculate();
    } catch (error) {
      problem = ERRORS[error.message] || _('Path of Building kodu okunamadı.');
      draw();
    }
  }

  /* ---------- DPS ---------- */
  async function calculate() {
    const mine = code, stage = view.stages.length ? view.stage : null, turn = ++run;
    engine ||= fetch('/api/dps').then(r => r.json()).then(d => !!d.ok).catch(() => false);
    if (!(await engine)) { engine = null; return; }
    if (turn !== run) return;
    dps = { msg: _('Hesaplanıyor…') };
    draw();
    try {
      const response = await fetch('/api/dps-code', { method: 'POST', body: JSON.stringify({ code: mine, stage }) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || _('hesaplanamadı'));
      if (turn === run) dps = { result };
    } catch { if (turn === run) dps = { msg: _('DPS hesaplanamadı.') }; }
    if (turn === run) draw();
  }
  const dpsText = k => k.minion !== null ? `minion DPS ${number(k.minion)}` : k.average ? _('vuruş başına {0}', number(k.dps)) : `DPS ${number(k.dps)}`;

  /* ---------- kayıtlar (yalnız bu tarayıcıda, buildsaves.js) ---------- */
  const saves = () => BuildSaves.parse(load(SAVES_KEY));
  function keep(list) {
    try { localStorage.setItem(SAVES_KEY, JSON.stringify(list)); return true; } catch { return false; }
  }
  const defaultName = () => [view.asc?.name || view.cls.name, byId.get(view.mainGem)?.name].filter(Boolean).join(' · ');
  // Ad kutusu (sayfa içinde): Enter kaydeder, Esc vazgeçer.
  function nameForm(value, submit, cancel) {
    const input = el('input', { className: 'box', value, maxLength: 60, ariaLabel: _('Build adı') });
    input.onkeydown = e => { if (e.key === 'Enter') submit(input.value); else if (e.key === 'Escape') cancel(); };
    setTimeout(() => { input.focus(); input.select(); });
    return el('span', { className: 'bv-name' }, input, el('button', { type: 'button', className: 'chip primary', textContent: _('Kaydet'), onclick: () => submit(input.value) }),
      el('button', { type: 'button', className: 'chip', textContent: _('Vazgeç'), onclick: cancel }));
  }
  function saveControl() {
    const saved = BuildSaves.find(saves(), code);
    if (!naming) return el('button', { type: 'button', className: 'chip bv-save' + (saved ? ' on' : ''), textContent: saved ? _('Kayıtlı ✓') : _('Kaydet'),
      title: saved ? saved.name : _('Bu build\'i tarayıcına kaydet'), onclick: () => { naming = true; saveNote = ''; draw(); } });
    return nameForm(saved?.name || defaultName(), name => {
      const made = BuildSaves.add(saves(), { code, name: name.trim() || defaultName(), cls: view.cls.name, asc: view.asc?.name || '', level: view.level, skill: byId.get(view.mainGem)?.name || '' });
      saveNote = made.full ? _('En çok {0} build kaydedilebilir; önce birini sil.', BuildSaves.MAX) : keep(made.list) ? '' : _('Kaydedilemedi: tarayıcıda yer yok ya da kayıt kapalı.');
      naming = false;
      draw();
    }, () => { naming = false; draw(); });
  }
  function savedList() {
    const list = saves();
    if (!list.length) return null;
    const date = t => new Date(t).toLocaleDateString(SITE_LANG === 'en' ? 'en-GB' : 'tr-TR');
    const row = e => el('li', { className: e.code === code ? 'on' : '' },
      renaming === e.id
        ? nameForm(e.name, name => { keep(BuildSaves.rename(saves(), e.id, name)); renaming = ''; draw(); }, () => { renaming = ''; draw(); })
        : el('div', { className: 'bv-savedname' }, el('b', { textContent: e.name }),
          el('small', { className: 'sub', textContent: [e.asc || e.cls, e.level ? _('Sv {0}', e.level) : '', e.skill, date(e.date)].filter(Boolean).join(' · ') })),
      el('div', { className: 'bv-savedacts' },
        el('button', { type: 'button', className: 'chip primary', textContent: _('Aç'), onclick: () => open(e.code) }),
        el('button', { type: 'button', className: 'chip', textContent: _('Adını değiştir'), onclick: () => { renaming = e.id; draw(); } }),
        el('button', { type: 'button', className: 'chip', textContent: _('Sil'), onclick: () => { if (confirm(_('"{0}" kaydı silinsin mi?', e.name))) { keep(BuildSaves.remove(saves(), e.id)); draw(); } } })));
    return el('div', {}, el('h3', { textContent: _('Kayıtlı build\'ler') }), el('ul', { className: 'bv-saved' }, ...list.map(row)),
      el('p', { className: 'sub', textContent: _('Kayıtlar yalnız bu tarayıcıda; tarayıcı verisini silersen gider.') }));
  }

  /* ---------- kod giriş ekranı ---------- */
  function ninjaRow() {
    const league = el('input', { className: 'box', value: load(LEAGUE_KEY, DEFAULT_LEAGUE), ariaLabel: _('Lig'), title: _('Ticaret sitesindeki lig adı: lig değişince buradan güncelle') });
    const who = el('select', { ariaLabel: _('Sınıf ya da ascendancy') }, el('option', { value: '', textContent: _('Tüm sınıflar') }),
      ...data.classes.flatMap(c => [el('option', { value: c.name, textContent: c.name }), ...c.asc.map(a => el('option', { value: a.name, textContent: `— ${a.name}` }))]));
    const names = [...new Set(index.filter(g => !g.support && g.tier !== 0).map(g => g.name))].sort();
    const skill = el('input', { className: 'box', ariaLabel: 'Skill', placeholder: _('Ana skill (isteğe bağlı)') });
    skill.setAttribute('list', 'ninja-skills');
    const link = el('a', { className: 'chip', textContent: _('poe.ninja\'da ara ↗'), target: '_blank', rel: 'noopener' });
    const update = () => {
      const query = new URLSearchParams();
      if (who.value) query.set('class', who.value);
      if (names.includes(skill.value.trim())) query.set('skills', skill.value.trim());
      const text = query.toString();
      link.href = `https://poe.ninja/poe2/builds/${slug(league.value) || 'standard'}` + (text ? '?' + text : '');
    };
    who.onchange = update;
    skill.oninput = update;
    league.oninput = () => { store(LEAGUE_KEY, league.value.trim()); update(); };
    update();
    return el('div', { className: 'bv-ninja' }, who, skill, league, link, el('datalist', { id: 'ninja-skills' }, ...names.map(n => el('option', { value: n }))));
  }

  function entry() {
    const box = el('textarea', { className: 'box', rows: 4, placeholder: _('Path of Building kodunu buraya yapıştır'), ariaLabel: _('Path of Building kodu') });
    const run = el('button', { type: 'button', className: 'chip primary bv-open', textContent: _('Aç'), onclick: () => { if (box.value.trim()) open(box.value); } });
    box.addEventListener('paste', () => setTimeout(() => { if (Pob.isCode(box.value.replace(/\s+/g, ''))) open(box.value); }, 0));
    return el('section', { className: 'bv-entry' }, box,
      el('div', { className: 'stepactions' }, run, view ? el('button', { type: 'button', className: 'chip', textContent: _('Vazgeç'), onclick: () => { entering = false; problem = ''; draw(); } }) : null),
      problem ? el('p', { className: 'sub warn', role: 'alert', textContent: problem }) : null,
      el('p', { className: 'sub', textContent: _('poe.ninja\'da bir karakter sayfasındaki "Import code for Path of Building" kodu ya da kendi Path of Building 2 kodun olur. Kod tarayıcında okunur; DPS hesabı için sunucumuza gönderilir, saklanmaz.') }),
      savedList(), el('h3', { textContent: _('Build mi arıyorsun?') }), data ? ninjaRow() : null);
  }

  /* ---------- özet ---------- */
  function header() {
    const main = byId.get(view.mainGem);
    const r = dps?.result;
    // Ana skill hesaplananlar arasında yoksa (ör. eşyadan gelen grup) en yüksek DPS'li skill adıyla gösterilir.
    const top = r?.skills.find(k => k.main && (k.dps > 0 || k.minion !== null)) || [...r?.skills || []].sort((a, b) => (b.minion ?? b.dps) - (a.minion ?? a.dps))[0];
    const stat = (value, label) => el('div', { className: 'bv-stat' }, el('strong', { textContent: value }), el('span', { textContent: label }));
    return el('header', { className: 'bv-head' },
      el('img', { src: `/art/${view.cls.name.toLowerCase()}.webp`, alt: '' }),
      el('div', { className: 'bv-who' }, el('h2', { textContent: view.asc?.name || view.cls.name }),
        el('span', { className: 'sub', textContent: [view.asc ? view.cls.name : '', _('Sv {0}', view.level), main?.name].filter(Boolean).join(' · ') })),
      el('div', { className: 'bv-stats' },
        top && (top.dps > 0 || top.minion !== null) ? stat(number(top.minion ?? top.dps),
          (top.minion !== null ? 'minion DPS' : top.average ? _('vuruş başına') : 'DPS') + (top.main ? '' : ` · ${top.name}`)) : null,
        r ? stat(number(r.life), 'Life') : null,
        r?.energyShield ? stat(number(r.energyShield), 'Energy Shield') : null,
        stat(view.ascOrder.length ? `${view.main.length} + ${view.ascOrder.length}` : String(view.main.length), _('pasif puan'))),
      saveControl(),
      saves().length ? el('button', { type: 'button', className: 'chip' + (showSaves ? ' on' : ''), textContent: _('Build\'lerim ({0})', saves().length), ariaExpanded: String(showSaves),
        title: _('Kayıtlı build\'ler'), onclick: () => { showSaves = !showSaves; renaming = ''; draw(); } }) : null,
      el('button', { type: 'button', className: 'chip bv-new', textContent: _('Başka build aç'), onclick: () => { entering = true; problem = ''; draw(); scrollTo(0, 0); } }),
      saveNote ? el('p', { className: 'sub warn bv-msg', role: 'alert', textContent: saveNote }) : null,
      dps?.msg ? el('p', { className: 'sub bv-msg', role: 'status', textContent: dps.msg }) : null, levelBar());
  }

  // Seviye kaydırıcısı: ekipman ve pasif ağaç birlikte izler (sayfa yeniden çizilmez, sürükleme kopmaz).
  function levelBar() {
    const value = el('b', { textContent: _('Sv {0}', treeLevel) });
    const slider = el('input', { type: 'range', min: 1, max: view.level, value: treeLevel, ariaLabel: _('Seviye') });
    slider.oninput = () => setLevel(+slider.value);
    const note = el('small', { className: 'bv-final', hidden: treeLevel >= view.level, textContent: _('DPS, Life ve Energy Shield son build (Sv {0}) değerleridir.', view.level) });
    onLevel.push(() => { value.textContent = _('Sv {0}', treeLevel); slider.value = treeLevel; note.hidden = treeLevel >= view.level; });
    return el('label', { className: 'bv-level' }, el('span', { className: 'sub', textContent: _('Seviye: skill, ekipman ve pasif ağaç buna göre gösterilir') }), slider, value, note);
  }
  function setLevel(level) {
    treeLevel = Math.max(1, Math.min(view.level, level));
    onLevel.forEach(update => update());
  }
  const stageTabs = () => view.stages.length ? el('div', { className: 'bv-stages', role: 'group', ariaLabel: _('Aşama') },
    el('span', { className: 'sub', textContent: _('Aşama') }), ...view.stages.map((name, i) => el('button', { type: 'button', className: 'chip' + (view.stage === i ? ' on' : ''),
      textContent: name, ariaPressed: String(view.stage === i), onclick: () => open(code, i) }))) : null;

  // Taban adı: sihirli/normal eşyada ayrı yazmaz, eşya adının içinden bulunur.
  const baseOf = item => item.base || Object.keys(art.classes).filter(b => item.name.includes(b)).sort((a, b) => b.length - a.length)[0] || item.name;
  const match = item => Items.matchItem(items, { ...item, base: baseOf(item) }, art.classes[baseOf(item)]);
  // Eşyayı takmak için gereken seviye: koddaki LevelReq, yoksa tabanınki.
  function required(item) {
    return Math.max(item.req || 0, art.levels[baseOf(item)] || 0);
  }

  /* ---------- bu build nasıl çalışıyor (olgular: buildsummary.js) ---------- */
  const gemLink = id => peek(el('a', { className: 'bv-ref', href: href(id) }, icon(byId.get(id).icon), byId.get(id).name), id, 1);
  // Çevrilmiş cümlede {0}, {1}… yerine düğüm (gem bağlantısı) koyar; sözcük sırası dile göre değişebilir.
  function sentence(template, ...parts) {
    return template.split(/(\{\d\})/).map(piece => (/^\{\d\}$/.test(piece) ? parts[+piece[1]] : piece));
  }
  const KINDS = { Attack: _('Saldırı'), Spell: _('Büyü'), Minion: 'Minion', Totem: 'Totem', Trap: _('Tuzak') };
  const DEFENSE = { es: _('Energy Shield ağırlıklı'), life: _('Life ağırlıklı'), hybrid: _('Life ve Energy Shield karışık') };

  function summary() {
    const states = Synergy.states();
    const r = dps?.result;
    const top = [...r?.skills || []].sort((a, b) => (b.minion ?? b.dps) - (a.minion ?? a.dps))[0];
    const main = view.mainGem || view.skills.find(k => byId.get(k.gem).name === top?.name)?.gem || '';
    const f = BuildSummary.facts({ skills: view.skills, main, byId, all: index, pool: r ? { life: r.life, es: r.energyShield } : null });
    const rows = [];
    const row = (label, ...content) => rows.push(el('dt', { textContent: label }), el('dd', {}, ...content));
    const tags = list => list.map(text => el('span', { className: 'bv-tag', textContent: text }));

    if (f.attack) row(_('Ana saldırı'), gemLink(f.attack.id), ...tags([KINDS[f.attack.kind], ...f.attack.elements, ...f.attack.shapes].filter(Boolean)));
    if (states && f.chains.length) row(_('Nasıl işliyor'), ...f.chains.map(chain => {
      const targets = el('span', {}, ...chain.to.slice(0, 4).flatMap((id, i) => [i ? ', ' : '', gemLink(id)]));
      return el('div', { className: 'bv-chain' }, ...sentence(chain.type === 'consume' ? _('{0} {1} → {2} bunu tüketir ya da ister.', '{0}', states[chain.state][1], '{1}')
        : _('{0} {1} → {2} o durumda güçlenir.', '{0}', states[chain.state][1], '{1}'), gemLink(chain.from), targets));
    }));
    if (f.helpers.length) row(_('Yardımcı skill\'ler'), ...f.helpers.map(gemLink));
    if (f.defense) row(_('Savunma'), el('b', { textContent: DEFENSE[f.defense] }),
      el('span', { className: 'sub', textContent: ` · Life ${number(r.life)} · Energy Shield ${number(r.energyShield)}` }));
    const keystones = [...view.main, ...view.ascOrder].filter(id => data.nodes[id].t === 'keystone');
    if (keystones.length) row('Keystone', ...keystones.map(id => el('div', { className: 'bv-chain' }, el('b', { textContent: data.nodes[id].n }), ': ',
      ...Planner.statsOf(data, view.cls, view.asc, id).flatMap((text, i) => [i ? ' · ' : '', translated(el('span', { textContent: text }), text)]))));
    const uniques = [...new Set(view.items.filter(i => i.rarity === 'UNIQUE').map(i => i.name))];
    if (uniques.length) row(_('Unique eşyalar'), ...uniques.map(name => el('span', { className: 'bv-tag unique', textContent: name })));

    if (!rows.length && !view.notes) return null;
    return el('section', { className: 'bv-summary' }, el('h3', { textContent: _('Bu build nasıl çalışıyor') }), el('dl', {}, ...rows),
      view.notes ? el('details', {}, el('summary', { textContent: _('Yazarın notu') }), el('p', { textContent: view.notes })) : null,
      el('p', { className: 'sub', textContent: _('Oyun verisinden otomatik çıkarılmıştır; eksik ya da yanlış olabilir.') }));
  }

  /* ---------- skill'ler ---------- */
  // Üzerine gelince (ya da klavyeyle odaklanınca) gem bilgi penceresi; tıklayınca gem kartı açılır.
  const peek = (node, id, level) => {
    node.onmouseenter = node.onfocus = () => schedulePreview(id, node, level);
    node.onmouseleave = node.onblur = scheduleClose;
    return node;
  };
  // Skill'in ilk alınabildiği karakter seviyesi: Tier T skill için Uncut Skill Gem seviye T gerekir (veride doğrudan yazmaz, "~" ile gösterilir).
  const unlockAt = id => Math.max(1, byId.get(id).tier > 0 ? SkillEditor.reqAt(view.details.get(id), byId.get(id).tier) : 0);
  // O karakter seviyesinde gem'in seviyesi: kaldırabildiği en yüksek, build'dekini aşmaz.
  const gemLevel = k => treeLevel >= view.level || !view.details.get(k.gem) ? k.level : Math.min(k.level, SkillEditor.bestLevel(view.details.get(k.gem), treeLevel));

  function skills() {
    const byName = new Map((dps?.result?.skills || []).map(k => [k.name, k]));
    const box = el('div', { className: 'bv-skills' });
    const card = (k, used) => {
      const g = byId.get(k.gem), final = treeLevel >= view.level, level = gemLevel(k);
      const unlock = final ? 1 : unlockAt(k.gem), locked = unlock > treeLevel;
      const r = final ? byName.get(g.name) : null;   // DPS yalnız son build için hesaplanır
      const detail = view.details.get(k.gem) || {};
      const at = id => BuildSummary.supportAt(byId.get(id));
      // Son seviyede build'in kendi support'ları; altında yalnız o seviyede takılabilenler ve yedek öneriler.
      const sup = final ? { shown: k.supports.filter(id => byId.has(id)).map(id => ({ id })), later: [] }
        : BuildSummary.supportsAt({ ids: k.supports, level: treeLevel, byId, all: index, compatible: detail.supports?.filter(id => !detail.warn?.[id]), recommended: detail.recommended, fit: detail.fit, used });
      const support = entry => {
        const s = byId.get(entry.id), other = byId.get(entry.from || entry.instead);
        const link = el('a', { href: href(s.id) }, icon(s.icon), s.name,
          entry.from ? el('small', { textContent: '↓', title: _('Son build\'de {0} (~Sv {1})', other.name, at(other.id)) }) : null,
          entry.instead ? el('small', { className: 'idea', textContent: _('öneri'), title: _('{0} yerine (~Sv {1})', other.name, at(other.id)) }) : null);
        return el('li', {}, peek(link, s.id, 1));
      };
      return el('article', { className: 'bv-skill' + (k.gem === view.mainGem ? ' main' : '') + (locked ? ' locked' : '') },
        peek(el('a', { className: 'bv-gem', href: href(k.gem) }, icon(g.icon), el('span', {}, el('b', { textContent: g.name }),
          el('small', { className: 'sub', textContent: (level < k.level ? _('Sv {0} (son: {1})', level, k.level) : _('Sv {0}', level)) + (k.gem === view.mainGem ? _(' · ana skill') : '') }))), k.gem, level),
        locked ? el('span', { className: 'bv-lock', textContent: _('🔒 ~Sv {0} ile açılır', unlock) }) : null,
        r && (r.dps > 0 || r.minion !== null) ? el('strong', { className: 'bv-dps', textContent: dpsText(r) }) : null,
        sup.shown.length ? el('ul', {}, ...sup.shown.map(support)) : null,
        sup.later.length ? el('p', { className: 'bv-later', textContent: _('Son build\'de: {0}', sup.later.map(id => `${byId.get(id).name} (~Sv ${at(id)})`).join(', ')) }) : null);
    };
    // Açık skill'ler build'deki sırayla önde; kilitliler açılma sırasıyla sonda.
    const paint = () => {
      const late = k => (treeLevel < view.level && unlockAt(k.gem) > treeLevel ? unlockAt(k.gem) : 0);
      // Öneriler başka skill'lerde zaten kullanılan support'lardan kaçınır.
      const used = new Set(view.skills.flatMap(k => k.supports.filter(id => byId.has(id)).map(id => BuildSummary.family(byId.get(id)))));
      put(box, ...[...view.skills].sort((a, b) => late(a) - late(b)).map(k => card(k, used)));
    };
    paint();
    onLevel.push(paint);
    const hint = el('p', { className: 'sub', textContent: _('↓ alt sürüm; "öneri" o seviyede takılabilen uyumlu bir yedektir, güç hesabı değildir. Support seviyeleri yaklaşıktır.') });
    const showHint = () => { hint.hidden = treeLevel >= view.level; };
    showHint();
    onLevel.push(showHint);
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Skill\'ler') }), box, hint);
  }

  /* ---------- ekipman ---------- */
  const SLOT_NAMES = { 'Weapon 1': _('Silah'), 'Weapon 2': _('Yan el'), Helmet: _('Kask'), 'Body Armour': _('Gövde zırhı'), Gloves: _('Eldiven'), Boots: _('Bot'),
    Amulet: _('Kolye'), 'Ring 1': _('Yüzük'), 'Ring 2': _('Yüzük'), Belt: _('Kemer'), Jewel: _('Mücevher') };
  // Oyundaki (poe.ninja benzeri) yerleşim: 479 x 479'luk alanda [x, y, genişlik, yükseklik].
  const PLACES = {
    'Weapon 1': [0, 0, 113, 235], Helmet: [182, 0, 115, 113], 'Weapon 2': [364, 0, 115, 235],
    'Body Armour': [182, 121, 115, 175], 'Ring 1': [121, 182, 54, 53], Amulet: [303, 121, 54, 53], 'Ring 2': [303, 182, 54, 53],
    Gloves: [60, 243, 115, 113], Belt: [182, 303, 115, 53], Boots: [303, 243, 115, 113],
    'Flask 1': [60, 364, 54, 115], 'Charm 1': [158, 395, 54, 53], 'Charm 2': [212, 395, 54, 53], 'Charm 3': [266, 395, 54, 53], 'Flask 2': [364, 364, 54, 115],
  };
  // Eşyanın resmi: unique ad ile, diğerleri taban adıyla; sihirli/normal eşyada taban adı eşya adının içinden bulunur.
  function picture(item) {
    if (item.rarity === 'UNIQUE' && art.uniques[item.name]) return art.uniques[item.name];
    if (art.bases[item.base]) return art.bases[item.base];
    const name = item.base || item.name;
    const found = Object.keys(art.bases).filter(base => name.includes(base)).sort((a, b) => b.length - a.length)[0];
    return found ? art.bases[found] : '';
  }
  const slotName = item => { const slot = item.slot.replace(' Swap', ''); return SLOT_NAMES[slot] || slot.replace(/ \d+$/, ''); };

  // Eşyanın ticaret araması: unique ad ile; diğerlerinde eşleşen modların yarısı tutsa yeter.
  function trade(item) {
    const league = load(LEAGUE_KEY, DEFAULT_LEAGUE);
    if (item.rarity === 'UNIQUE') return { url: Items.uniqueUrl(item.name, item.base, league), unmatched: 0 };
    const rec = items ? match(item) : null;
    if (!rec?.prefixes.length) return { url: '', unmatched: 0 };
    return { url: Items.tradeUrl(rec, league, Math.max(1, Math.ceil(rec.prefixes.length / 2))), unmatched: rec.unmatched };
  }

  function detail(item) {
    const line = (mod, cls) => translated(el('li', { className: cls, textContent: mod.text }), mod.text);
    const { url, unmatched } = trade(item);
    return el('div', { className: 'bv-detail r-' + item.rarity.toLowerCase() },
      picture(item) ? el('img', { src: picture(item), alt: '' }) : null,
      el('small', { className: 'sub', textContent: slotName(item) }), el('b', { textContent: item.name }), item.base ? el('span', { textContent: item.base }) : null,
      item.runes.length ? el('small', { className: 'sub', textContent: item.runes.join(' · ') }) : null,
      item.implicits.length ? el('ul', { className: 'implicit' }, ...item.implicits.map(m => line(m, ''))) : null,
      el('ul', {}, ...item.mods.map(m => line(m, m.tags.join(' ')))),
      item.corrupted ? el('small', { className: 'bv-corrupted', textContent: 'Corrupted' }) : null,
      url ? el('a', { className: 'chip', textContent: _('Ticarette ara'), target: '_blank', rel: 'noopener', href: url }) : null,
      url && unmatched ? el('small', { className: 'sub', textContent: _('{0} mod aramaya eklenemedi.', unmatched) }) : null,
      ...locked(item));
  }

  // Henüz takılamayan eşya: ne zaman takılacağı ve (unique değilse) bu seviyeye uyan benzerini arama.
  function locked(item) {
    const need = required(item);
    if (need <= treeLevel) return [need > 1 ? el('small', { className: 'sub', textContent: _('Sv {0} ile takılır.', need) }) : null];
    const rec = item.rarity !== 'UNIQUE' && items ? match(item) : null;
    return [el('p', { className: 'bv-lock', textContent: _('🔒 Sv {0} ile takılır; şu an Sv {1}.', need, treeLevel) }),
      rec?.cat && rec.group !== 'jewel' ? el('a', { className: 'chip', textContent: _('Sv {0} için benzerini ara', treeLevel), target: '_blank', rel: 'noopener',
        href: Items.tradeUrl(rec, load(LEAGUE_KEY, DEFAULT_LEAGUE), Math.max(1, Math.ceil(rec.prefixes.length / 2)), treeLevel) }) : null];
  }

  function gear() {
    if (!view.items.length) return null;
    const panel = el('div', { className: 'bv-panel' }), box = el('div', { className: 'bv-equip' }), order = el('div', { className: 'bv-order' });
    let choose = () => {};
    const paint = () => {
      const buttons = [];
      const select = (item, button) => {
        picked = view.items.indexOf(item);
        buttons.forEach(b => { b.classList.toggle('on', b === button); b.ariaPressed = String(b === button); });
        put(panel, detail(item));
      };
      const slot = item => {
        const url = picture(item);
        const button = el('button', { type: 'button', className: 'bv-slot r-' + item.rarity.toLowerCase(), title: item.name, ariaLabel: `${slotName(item)}: ${item.name}` },
          url ? el('img', { src: url, alt: '', loading: 'lazy' }) : el('span', { textContent: item.name }));
        const need = required(item);
        if (need > treeLevel) { button.classList.add('locked'); button.append(el('i', { textContent: _('Sv {0}', need) })); }
        // Seçim yalnız tıklamayla değişir: fare sağdaki bilgiye giderken başka yuvaların üstünden geçse de sabit kalır.
        button.onclick = () => { select(item, button); if (matchMedia('(max-width: 800px)').matches) panel.scrollIntoView({ block: 'nearest' }); };
        buttons.push(button);
        return button;
      };
      // Seçili silah setinin eşyaları "Weapon N" yuvasında gösterilir.
      const suffix = weaponSet ? ' Swap' : '';
      const doll = el('div', { className: 'bv-doll' }), extra = el('div', { className: 'bv-extra' });
      for (const [place, [x, y, w, h]] of Object.entries(PLACES)) {
        const item = view.items.find(i => i.slot === (/^Weapon/.test(place) ? place + suffix : place));
        const node = item ? slot(item) : el('div', { className: 'bv-slot empty', title: slotName({ slot: place }) });
        Object.assign(node.style, { left: x / 4.79 + '%', top: y / 4.79 + '%', width: w / 4.79 + '%', height: h / 4.79 + '%' });
        doll.append(node);
      }
      const rest = view.items.filter(i => !PLACES[i.slot.replace(' Swap', '')]);
      for (const item of rest) extra.append(slot(item));
      const sets = view.items.some(i => / Swap/.test(i.slot)) ? el('div', { className: 'bv-sets' }, ...['I', 'II'].map((text, n) =>
        el('button', { type: 'button', className: 'chip' + (weaponSet === n ? ' on' : ''), textContent: text, ariaPressed: String(weaponSet === n),
          title: _('{0}. silah seti', n + 1), onclick: () => { weaponSet = n; paint(); } }))) : null;
      put(box, sets, doll, rest.length ? el('h4', { textContent: _('Mücevherler') }) : null, rest.length ? extra : null);
      const current = view.items[picked];
      const shown = buttons.find(b => current && b.title === current.name) || buttons[0];
      if (shown) select(view.items.find(i => i.name === shown.title), shown);
      choose = item => {
        const button = buttons.find(b => b.title === item.name);
        if (button) select(item, button);
      };
    };
    // Takma sırası: eşyalar gereken seviyeye göre; tıklayınca kaydırıcı o seviyeye gider.
    const paintOrder = () => {
      const list = view.items.filter(i => required(i) > 1).sort((a, b) => required(a) - required(b));
      put(order, ...(list.length ? [el('h4', { textContent: _('Takma sırası') }),
        el('p', { className: 'sub', textContent: _('Son build\'in eşyalarının gereken seviyesine göre; ara seviyelerde takılan eşyalar kodda yoktur.') }),
        el('ol', {}, ...list.map(item => {
          const need = required(item), url = picture(item);
          return el('li', {}, el('button', { type: 'button', className: need <= treeLevel ? 'on' : '', onclick: () => {
            weaponSet = / Swap/.test(item.slot) ? 1 : 0;
            picked = view.items.indexOf(item);
            setLevel(need);
            choose(item);
          } }, el('b', { textContent: _('Sv {0}', need) }), url ? el('img', { src: url, alt: '', loading: 'lazy' }) : null,
          el('span', { textContent: `${slotName(item)}: ${item.name}` })));
        }))] : []));
    };
    paint();
    paintOrder();
    onLevel.push(() => { paint(); paintOrder(); });
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Ekipman') }), el('div', { className: 'bv-gear' }, box, panel), order);
  }

  /* ---------- pasif ağaç ---------- */
  function passives() {
    const list = el('div', { className: 'bv-nodes' }), count = el('span', { className: 'sub' });
    const upTo = level => level >= view.level ? [view.main, view.ascOrder]
      : [view.main.slice(0, Planner.pointsAt(level)), view.ascOrder.slice(0, Planner.ascPointsAt(level))];
    const stats = id => Planner.statsOf(data, view.cls, view.asc, id).map(text => translated(el('span', { textContent: text }), text));
    const rows = new Map();
    // Listede tıklanan ya da üzerine gelinen node haritada işaretlenir; haritada tıklanan node listede gösterilir.
    const map = MiniTree.create(data, view.cls, view.asc, {
      tooltip: id => [el('b', { textContent: data.nodes[id].n }), ...stats(id)],
      onPick: id => {
        const row = rows.get(id);
        if (row) list.scrollTop += row.getBoundingClientRect().top - list.getBoundingClientRect().top - 8;
        mark(id);
      },
    });
    const mark = id => { map.mark(id); for (const [key, row] of rows) row.classList.toggle('on', key === id); };
    const paint = () => {
      const [main, ascNodes] = upTo(treeLevel);
      count.textContent = _('Sv {0}: {1} pasif, {2} ascendancy puanı', treeLevel, main.length, ascNodes.length);
      map.set([...main, ...ascNodes]);
      const rank = id => data.nodes[id].t === 'keystone' ? 2 : data.nodes[id].a ? 1 : 0;
      const big = [...ascNodes, ...main].filter(id => ['keystone', 'notable'].includes(data.nodes[id].t)).sort((a, b) => rank(b) - rank(a));
      rows.clear();
      put(list, ...big.map(id => {
        const node = data.nodes[id];
        const row = el('div', { className: 'bv-node' + (node.t === 'keystone' ? ' key' : node.a ? ' asc' : ''), tabIndex: 0 },
          el('b', { textContent: node.n }), ...stats(id));
        row.onmouseenter = row.onfocus = row.onclick = () => mark(id);
        rows.set(id, row);
        return row;
      }));
    };
    const show = el('button', { type: 'button', className: 'chip primary', textContent: _('Ağaçta göster'), onclick: () => {
      const [main, ascNodes] = upTo(treeLevel);
      Tree.pending = { cls: view.cls.name, asc: view.asc?.id || '', nodes: [...main, ...ascNodes],
        skills: view.skills.slice(0, 16).map(k => ({ gem: k.gem, level: k.level, supports: k.supports.slice(0, 5) })) };
      navigate('/agac');
    } });
    paint();
    onLevel.push(paint);
    const notes = [view.report.second ? _('İkinci silah setine özel {0} node gösterilmiyor.', view.report.second) : '',
      view.report.missing ? _('{0} node bu ağaç sürümünde yok, atlandı.', view.report.missing) : ''].filter(Boolean).join(' ');
    return el('section', { className: 'bv-block' }, el('h3', { textContent: _('Pasif ağaç') }),
      el('div', { className: 'bv-treebar' }, show, count, el('span', { className: 'sub', textContent: _('Seviye üstteki kaydırıcıdan; node sırası tahmindir.') })),
      el('div', { className: 'bv-tree' }, map.node, list), notes ? el('p', { className: 'sub', textContent: notes }) : null);
  }

  function draw() {
    if (!host()) return;
    onLevel = [];
    if (!view || entering) return put(host(), view ? header() : null, entry());
    const mine = showSaves ? savedList() : null;
    put(host(), header(), mine ? el('section', { className: 'bv-mine' }, mine) : null, stageTabs(), summary(), skills(), gear(), passives(),
      view.report.unknownGems ? el('p', { className: 'sub', textContent: _('{0} gem bulunamadı.', view.report.unknownGems) }) : null,
      dps?.result ? el('p', { className: 'sub', textContent: _('DPS, Path of Building motoruyla, koddaki eşyalar, ağaç ve ayarlarla hesaplanır. PoB her etkiyi hesaplamaz.') }) : null);
  }

  /* app.js "/build" rotasında çağırır. */
  window.openBuild = async () => {
    try { await resources(); } catch { return put(host(), el('p', { className: 'hint', textContent: _('Veri yüklenemedi, sayfayı yenile.') })); }
    if (!view) {
      const saved = load(CODE_KEY);
      if (saved) return open(saved);
    }
    draw();
  };
})();
