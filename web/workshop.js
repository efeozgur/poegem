/* Workshop (/workshop): sınıf ve ascendancy seçilir, birbirine bağlanan tek bir fikir verilir: nasıl oynanır (hazırla → vur → kazan,
   sinerji verisinden), support'lar, unique eşya, ascendancy özelliği ve dikkat notları. Her parça "Değiştir" ile değiştirilebilir.
   Veri: /api/workshop (workshop.py) + synergy (web/synergy.js) + antisyn.js. Metin eşleşmesidir, güç hesabı değildir. */
(() => {
  const CLASS_KEY = 'poegems.class';   // gem sayfasındaki sınıf seçimiyle ortak
  const ASC_KEY = 'poegems.workshopasc';
  let asc = '';
  const START_KEY = 'poegems.workshopstart';   // fikir nereden başlasın: skill | item | mix
  let start = 'mix';
  try { const s = localStorage.getItem(START_KEY); if (['skill', 'item', 'mix'].includes(s)) start = s; } catch { /* seçim yalnız bu sayfada kalır */ }
  let cls = '', idea = null, openSlot = '';   // idea: {skill, item, asc, prep, pay, start}
  let data = null, loading = null;

  const load = () => loading ||= Promise.all([fetch('/api/workshop').then(r => r.json()), Synergy.load()])
    .then(([d]) => { data = d; }).catch(e => { loading = null; throw e; });
  const weapons = g => (g.weapon ? g.weapon.split(', ') : []);
  const put = (box, ...children) => box.replaceChildren(...children.filter(Boolean));
  const gemLink = id => el('a', { className: 'syn-gem', href: href(id) }, icon(byId.get(id).icon), el('span', { textContent: byId.get(id).name }));

  /* ---- eşya satırı ---- */
  // Aralıklı satırlar ("(20-30)%") çeviri kalıbına uysun diye tek işaret sayıya iner, sonra '#' olur.
  const RANGE = /\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)/g, MARK = '987654';
  function itemLine(text, cls) {
    const node = el('li', { className: cls, textContent: text });
    if (SITE_LANG === 'tr') {
      const ranges = text.match(RANGE) || [];
      translate(text.replace(RANGE, MARK)).then(r => { let i = 0; if (r.tr) node.textContent = r.tr.replaceAll(MARK, () => ranges[i++] ?? '#'); }, () => {});
    }
    return node;
  }

  /* ---- fikir ver: tek fikir = skill + eşya + ascendancy, birbirine bağlı ---- */
  const fits = g => !cls || ClassFit.matches(g, cls, 'easy');
  const shuffle = list => list.map(x => [Math.random(), x]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
  const keysOf = (value, strong) => (Array.isArray(value) ? value : Object.keys(value || {}).filter(k => !strong || value[k] === 2));
  // Sınıfın tipik silahı (poe2db sınıf sayfalarındaki "Weapon:" alanı; Witch/Sorceress/Druid'de alan silah değil tema yazıyor, onlara tercih koymayız).
  // Sınıf silaha kilitli DEĞİL; yalnız fikir seçerken tipik silaha uyanlar öne alınır.
  const TYPICAL = { Ranger: 'Bow', Duelist: 'Sword', Shadow: 'Dagger', Warrior: 'Mace', Huntress: 'Spear', Mercenary: 'Crossbow', Monk: 'Quarterstaff' };
  const usual = g => { const t = TYPICAL[cls], need = weapons(g); return !t || !need.length || need.some(n => /^Any/.test(n) || n.includes(t)); };
  const activeSkills = () => index.filter(g => !g.support && g.tier > 0 && !data.triggers.includes(g.id) && fits(g));

  // Eşyanın silahı / yan eli skill'in silahıyla kullanılabiliyor mu?
  const MELEE = ['Spear', 'Warstaff', 'Dagger', 'One Hand Sword', 'Two Hand Sword', 'One Hand Mace', 'Two Hand Mace', 'One Hand Axe', 'Two Hand Axe', 'Flail', 'Claw'];
  const SHIELDS = ['TowerShield', 'CrestShield', 'Targe', 'Buckler'];
  function weaponFits(g, item) {
    if (item.slot !== 'weapon' && item.slot !== 'offhand') return true;
    const need = weapons(g);
    if (!need.length) return true;
    const twoHanded = need.every(n => /^(Bow|Crossbow|Quarterstaff|Talisman|Two Hand)/.test(n));
    if (item.slot === 'offhand') {
      if (item.kind === 'Quiver') return need.includes('Bow');
      if (need.some(n => /Shield/.test(n))) return SHIELDS.includes(item.kind);
      return !twoHanded;
    }
    return need.some(n => (n === 'Quarterstaff' ? item.kind === 'Warstaff' : /Shield/.test(n) ? /One Hand|Spear/.test(item.kind)
      : /Melee/.test(n) ? MELEE.includes(item.kind) : /Martial/.test(n) ? [...MELEE, 'Bow', 'Crossbow'].includes(item.kind) : item.kind === n));
  }

  // Güçlü bağ: biri diğerinin istediği durumu veriyor. needs: parça verir, skill ister; feeds: skill verir, parça yararlanır.
  function link(g, part) {
    if ((part.grants || []).includes(g.id)) return { needs: [], feeds: [], grant: true, score: 5 };   // eşya bu skill'in kendisini veriyor
    const uses = keysOf(g.uses), gives = keysOf(g.gives, true);
    if ((part.blocks || []).some(k => uses.includes(k) || gives.includes(k))) return null;
    const needs = uses.filter(k => part.gives.includes(k)), feeds = gives.filter(k => part.uses.includes(k));
    return needs.length || feeds.length ? { needs, feeds, score: needs.length * 2 + feeds.length } : null;
  }
  // Zayıf bağ: yalnız aynı konu. Her yerde geçen sözcükler (Attack, Spell, Life, Mana) sayılmaz.
  const THEMES = [['Minion', /\b(minion|companion)s?\b/i], ['Totem', /\btotems?\b/i], ['Melee', /\bmelee\b/i], ['Projectile', /\bprojectiles?\b/i],
    ['Fire', /\b(fire|ignit\w+)\b/i], ['Cold', /\b(cold|freez\w+|chill\w*)\b/i], ['Lightning', /\b(lightning|shock\w*|electrocut\w+)\b/i], ['Chaos', /\bchaos\b/i],
    ['Physical', /\bphysical\b/i], ['Curse', /\bcurses?\b/i], ['Mark', /\bmarks?\b/i], ['Warcry', /\bwarcr(y|ies)\b/i], ['Flask', /\bflasks?\b/i],
    ['Critical', /\bcritical\b/i], ['Block', /\b(block|parry|parried)\b/i], ['Spirit', /\bspirit\b/i], ['Energy Shield', /\benergy shield\b/i],
    ['Slam', /\bslams?\b/i], ['Trap', /\b(trap|grenade)s?\b/i], ['Shapeshift', /\bshapeshift\w*\b/i], ['Slow', /\bslow\w*\b/i], ['Corpse', /\bcorpses?\b/i],
    ['Charm', /\bcharms?\b/i], ['Presence', /\bpresence\b/i], ['Thorns', /\bthorns\b/i]];
  const themesOf = lines => THEMES.filter(([, re]) => lines.some(t => re.test(t) && !/\bcannot\b/i.test(t))).map(([name]) => name);
  const skillThemes = g => [...new Set([...g.tags.filter(t => THEMES.some(([n]) => n === t)), ...themesOf([data.about[g.id] || ''])])];
  function weak(g, part) {
    const themes = skillThemes(g).filter(t => themesOf(part.special || part.lines).includes(t));
    return themes.length ? { needs: [], feeds: [], themes, score: themes.length } : null;
  }
  // list içinden bağlananlar, güçlüler önce; hiç güçlü yoksa ve istenirse zayıflar.
  function linked(list, how, loose) {
    let found = list.map(x => ({ x, bond: how(link, x) })).filter(m => m.bond);
    if (!found.length && loose) found = list.map(x => ({ x, bond: how(weak, x) })).filter(m => m.bond);
    return shuffle(found).sort((a, b) => b.bond.score - a.bond.score);
  }
  const itemsFor = (g, loose) => linked(data.items.filter(i => weaponFits(g, i)), (bond, i) => bond(g, i), loose);
  const suitsClass = (g, c) => !ClassFit.ATTRS[c] || [0, 3].includes(ClassFit.fit(g.req, c));
  // Seçili ascendancy'nin özellikleri, verdiği skill'ler ve bir skill'i veren özellik.
  const ascNodes = () => data.nodes.filter(n => n.cls === cls && n.asc === asc);
  const granted = () => data.asc.filter(a => a.cls === cls && a.asc === asc && byId.has(a.gem)).map(a => byId.get(a.gem));
  const granter = g => {
    const found = data.asc.find(a => a.cls === cls && a.asc === asc && a.gem === g.id);
    return found ? ascNodes().find(n => n.node === found.node) || null : null;
  };
  const ascFor = g => linked(ascNodes(), (bond, n) => bond(g, n), true);
  const nodeFor = g => granter(g) || pickFirst(ascFor(g));
  // Bu ascendancy'nin özellikleriyle güçlü (ya da zayıf) bağı olan sınıf skill'leri.
  const skillsNear = how => activeSkills().filter(g => ascNodes().some(n => how(g, n)));
  // Eşyaya ya da ascendancy özelliğine güçlü bağı olan skill'ler; ikisine birden uyanlar önce.
  function skillsFor(item, node) {
    return activeSkills().filter(g => !item || weaponFits(g, item)).map(g => {
      const bonds = [item && link(g, item), node && link(g, node)].filter(Boolean);
      return bonds.length ? { x: g, score: bonds.length * 100 + bonds.reduce((sum, b) => sum + b.score, 0) } : null;
    }).filter(Boolean).sort((a, b) => b.score - a.score);
  }

  const pickFirst = list => (list.length ? list[Math.floor(Math.random() * Math.min(list.length, list.filter(m => m.bond.score === list[0].bond.score).length))].x : null);

  /* ---- döngü: skill'i hazırlayan (ona istediği durumu veren) ve hazırladığından yararlanan skill'ler ---- */
  // Gem'in silah metni -> kullanılabildiği silah türleri; boş liste "silah istemiyor" demektir.
  const kindsOf = g => weapons(g).flatMap(n => (/Shield/.test(n) ? ['One Hand Mace', 'One Hand Sword', 'Spear'] : /Melee/.test(n) ? MELEE
    : /Martial/.test(n) ? [...MELEE, 'Bow', 'Crossbow'] : [n === 'Quarterstaff' ? 'Warstaff' : n]));
  const together = (a, b) => { const x = kindsOf(a), y = kindsOf(b); return !x.length || !y.length || x.some(k => y.includes(k)); };
  // Ana skill silah istemiyorsa (ör. kaskın verdiği Radiance) silah isteyen skill'ler ortak olamaz: o silahı fikre kimse koymadı.
  const partners = g => activeSkills().filter(o => o.id !== g.id && together(g, o) && (kindsOf(g).length || !kindsOf(o).length));
  // Ana skill'in istediği durumu verenler; verdiği durumu kullananlar (döngüyü kapatanlar) bir puan öne geçer.
  function preps(g) {
    const need = Object.keys(g.uses || {}), back = keysOf(g.gives);
    const rank = o => need.reduce((sum, k) => sum + (o.gives?.[k] === 2 ? (g.uses[k] === 'consume' ? 4 : 2) : 0), 0);
    return partners(g).map(o => ({ o, score: rank(o) })).filter(m => m.score)
      .map(m => ({ o: m.o, score: m.score + (back.some(k => m.o.uses?.[k]) ? 1 : 0) }))
      .sort((a, b) => b.score - a.score || a.o.name.localeCompare(b.o.name)).map(m => m.o);
  }
  // Ana skill'in verdiği durumu kullananlar; açıkça yaratılanlar (2) hasar türünden olanlardan (1) önce.
  function pays(g, prep) {
    const gives = g.gives || {};
    const rank = o => Object.keys(o.uses || {}).reduce((sum, k) => sum + (gives[k] ? gives[k] * 2 : 0), 0);
    return partners(g).filter(o => o !== prep).map(o => ({ o, score: rank(o) })).filter(m => m.score)
      .sort((a, b) => b.score - a.score || a.o.name.localeCompare(b.o.name)).map(m => m.o);
  }
  const anyOf = list => (list.length ? list[Math.floor(Math.random() * list.length)] : null);
  const openly = (g, o) => Object.keys(o.uses || {}).some(k => g.gives?.[k] === 2);
  function stepsFor(g) {
    const prep = anyOf(preps(g).slice(0, 3)), after = pays(g, prep);
    const strong = after.filter(o => openly(g, o));
    return { prep, pay: anyOf(strong.length ? strong : after.slice(0, 8)) };
  }
  const hasSteps = g => preps(g).length > 0 || pays(g, null).some(o => openly(g, o));

  // Rastgele fikir: önce ascendancy'nin verdiği ya da güçlü bağlı skill'ler, yoksa ortak konulu, o da yoksa herhangi bir sınıf skill'i.
  // Aralarında eşyası ve döngüsü olanlar öne alınır; güçlü bağ yoksa eşya ve özellik "zayıf bağ" diye işaretlenir.
  // Eşya-önce: sınıfa/silaha uyan ve bir skill'le güçlü bağı olan unique seçilir; skill ona göre gelir (verdiği skill önce).
  function rollFromItem() {
    const skills = activeSkills();
    const items = data.items.filter(i => i.slot && skills.some(g => weaponFits(g, i) && link(g, i)) || (i.grants || []).some(id => byId.has(id)));
    const fresh = items.filter(i => i.name !== idea?.item?.name);
    const item = anyOf(fresh.length ? fresh : items);
    if (!item) return false;
    const given = (item.grants || []).filter(id => byId.has(id) && !byId.get(id).support).map(id => byId.get(id));
    const near = skillsFor(item, null).map(m => m.x);
    const order = [...new Set([...shuffle(given), ...near.filter(usual).slice(0, 6), ...near.slice(0, 6)])];   // eşyanın verdiği skill önce, sonra sınıfın tipik silahına uyanlar
    const skill = order.find(g => hasSteps(g)) || order[0];
    if (!skill) return false;
    idea = { skill, item, asc: nodeFor(skill), ...stepsFor(skill), start: 'item' };
    return true;
  }
  function roll() {
    openSlot = '';
    if (start === 'item' || (start === 'mix' && Math.random() < 0.5)) { if (rollFromItem()) return; }
    let pool = [...new Set([...granted(), ...skillsNear(link)])];
    if (!pool.length) pool = skillsNear(weak);
    if (!pool.length) pool = activeSkills();
    const others = pool.filter(g => g.id !== idea?.skill?.id);
    let order = shuffle(others.length ? others : pool);
    if (Math.random() > 0.15) order = [...order.filter(usual), ...order.filter(g => !usual(g))];   // çoğu fikir sınıfın tipik silahına uyar
    const skill = order.find(g => hasSteps(g) && itemsFor(g, true).length) || order.find(g => itemsFor(g, true).length) || order[0] || null;
    idea = skill ? { skill, item: pickFirst(itemsFor(skill, true)), asc: nodeFor(skill), ...stepsFor(skill) } : { skill: null };
    openSlot = '';
  }

  // Bağın cümlesi: neden bu parça?
  function reason(g, part) {
    if (!g || !part) return [];
    if (part === granter(g)) return [el('p', { className: 'ws-because', textContent: _('Neden: bu skill\'i bu özellik veriyor.') })];
    const states = Synergy.states(), bond = link(g, part);
    if (bond?.grant) return [el('p', { className: 'ws-because', textContent: _('Neden: bu eşya bu skill\'i veriyor.') })];
    if (bond) return [...bond.needs.filter(k => states[k]).map(k => el('p', { className: 'ws-because', textContent: _('Neden: skill {0} istiyor; bu parça bunu sağlıyor.', states[k][2]) })),
      ...bond.feeds.filter(k => states[k]).map(k => el('p', { className: 'ws-because', textContent: _('Neden: skill {0}; bu parça bundan yararlanıyor.', states[k][1]) }))];
    const near = weak(g, part);
    return [el('p', { className: 'ws-warn', textContent: near ? _('⚠ Zayıf bağ: ikisi de {0} ile ilgili. Birbirini beslediğine dair bir metin yok.', near.themes.join(', ')) : _('⚠ Skill ile bu parça arasında metinde bir bağ yok.') })];
  }

  const isSkill = kind => ['skill', 'prep', 'pay'].includes(kind);
  const thumb = (kind, x) => (!x ? null : isSkill(kind) ? icon(x.icon) : kind === 'item' && x.icon ? el('img', { src: x.icon, alt: '' }) : null);
  const nameOf = (kind, x) => (kind === 'asc' ? x.node : x.name);
  const subOf = (kind, x) => (kind === 'asc' ? `${x.cls} · ${x.asc}` : kind === 'item' ? x.base + (x.level > 1 ? ' · ' + _('Sv {0}', x.level) : '') : weapons(x).join(', '));

  // Değiştir listesi: diğer parçalara uyanlar. Skill listesinde uyanlardan sonra bütün skill'ler de gelir (kullanıcı okuyup seçebilsin).
  function options(kind) {
    const { skill, item, asc: node } = idea;
    if (kind === 'skill') {
      const first = [...new Set([...granted(), ...(item || node ? skillsFor(item, node).map(m => m.x) : [])])];
      return [...first, ...activeSkills().filter(g => !first.includes(g)).sort((a, b) => a.name.localeCompare(b.name))];
    }
    if (kind === 'asc') {
      const near = skill ? [...new Set([granter(skill), ...ascFor(skill).map(m => m.x)].filter(Boolean))] : [];
      return [...near, ...ascNodes().filter(n => !near.includes(n))];
    }
    if (kind === 'prep') return preps(skill);
    if (kind === 'pay') return pays(skill, idea.prep);
    return skill ? itemsFor(skill, true).map(m => m.x) : [];
  }
  function choose(kind, x) {
    if (kind !== 'skill') idea = { ...idea, [kind]: x, ...(kind === 'item' ? { start: '' } : {}) };
    else idea = { skill: x, item: idea.item && weaponFits(x, idea.item) && (link(x, idea.item) || weak(x, idea.item)) ? idea.item : pickFirst(itemsFor(x, true)),
      asc: nodeFor(x), ...stepsFor(x) };
    openSlot = '';
    draw();
  }
  function row(kind, x) {
    const about = isSkill(kind) ? el('span', { className: 'ws-about' }) : null;
    if (about) getGem(x.id).then(full => { const line = full.effects[0]?.description; if (line) about.replaceChildren(tx(full, line)); }, () => {});
    // Ascendancy'nin verdiği ve güçlü bağı olanlar listenin başında işaretlenir.
    const fitsOthers = kind === 'skill' ? [idea.item, idea.asc].some(part => part && link(x, part)) : kind === 'asc' && idea.skill && link(idea.skill, x);
    const gives = kind === 'skill' ? granter(x) : kind === 'asc' && idea.skill && x === granter(idea.skill);
    const mark = gives ? '★ ' + _('Ascendancy verir') : fitsOthers ? '✔ ' + _('Uyuyor') : '';
    const near = Boolean(mark);
    return el('button', { type: 'button', className: 'ws-row' + (near ? ' near' : ''), onclick: () => choose(kind, x) }, thumb(kind, x),
      el('span', {}, el('b', { textContent: nameOf(kind, x) }), el('small', { textContent: [mark, subOf(kind, x)].filter(Boolean).join(' · ') }), about));
  }
  function changeList(kind) {
    const all = options(kind).filter(x => x !== idea[kind]), box = el('div', { className: 'ws-options' });
    const title = !all.length ? _('Uyan başka parça yok.') : kind === 'skill' ? _('Skill seç (uyanlar en başta):') : kind === 'asc' ? _('Özellik seç (uyanlar en başta):')
      : isSkill(kind) ? _('Uyan skill\'ler ({0}):', all.length) : _('Diğer parçalara uyanlar ({0}):', all.length);
    const paint = count => put(box, el('p', { className: 'sub', textContent: title }), ...all.slice(0, count).map(x => row(kind, x)),
      all.length > count ? el('button', { type: 'button', className: 'chip', textContent: _('+{0} tane daha', all.length - count), onclick: () => paint(count + 16) }) : null);
    paint(8);
    return box;
  }

  /* ---- çizim ---- */
  const stateName = k => Synergy.states()[k]?.[2] || k;
  const stateVerb = k => Synergy.states()[k]?.[1] || k;
  const toggle = (kind, label) => el('button', { type: 'button', className: 'ws-btn small', ariaExpanded: String(openSlot === kind),
    textContent: openSlot === kind ? _('Kapat') : label, onclick: () => { openSlot = openSlot === kind ? '' : kind; draw(); } });
  function describe(g) {
    const box = el('p', { className: 'ws-desc' });
    getGem(g.id).then(full => { const line = full.effects[0]?.description; if (line) box.replaceChildren(tx(full, line)); }, () => {});
    return box;
  }
  const because = text => el('p', { className: 'ws-because', textContent: text });

  // Döngünün bir adımı: hazırla (prep), vur (skill), kazan (pay).
  function stepCard(kind, label) {
    const g = idea[kind], main = idea.skill;
    const card = el('div', { className: 'ws-node' + (kind === 'skill' ? ' main' : '') }, el('span', { className: 'ws-num', textContent: label }),
      icon(g.icon), el('a', { className: 'ws-name', href: href(g.id), textContent: g.name }), describe(g));
    if (kind === 'prep') card.append(...Object.keys(main.uses || {}).filter(k => g.gives?.[k] === 2)
      .map(k => because(_('{0} sağlar; {1} bunu istiyor.', stateName(k), main.name))));
    if (kind === 'pay') card.append(...Object.keys(g.uses || {}).filter(k => main.gives?.[k])
      .map(k => because(_('{0} {1}; bu skill bundan yararlanıyor.', main.name, stateVerb(k)) + (main.gives[k] < 2 ? ' ' + _('(yalnız hasar türünden)') : ''))));
    if (kind === 'skill') {
      if (!granter(g) && !suitsClass(g, cls)) card.append(el('p', { className: 'ws-warn', textContent: _('⚠ Bu skill\'in nitelikleri seçtiğin sınıfa uzak; puan ayırman gerekir.') }));
      const triggers = g.tags.includes('Spell') ? data.triggers.filter(t => byId.has(t)) : [];
      if (triggers.length) card.append(el('details', {}, el('summary', { textContent: _('Kendiliğinden patlatma') }),
        el('p', { className: 'sub', textContent: _('Bu bir büyü. Şu gem\'lerin içine takılarak denenebilir:') }),
        el('div', { className: 'syn-list' }, ...triggers.map(t => el('span', { className: 'syn-chip' }, gemLink(t))))));
    }
    // Silah şartı açıkça yazılır; sınıfın silahı kilitli değildir (niteliğe bağlı), oynanacak silahı kullanıcı seçer.
    const need = weapons(g);
    if (need.length) card.append(el('p', { className: 'ws-because', textContent: _('Silah: {0}', need.join(', ')) }));
    card.append(el('div', { className: 'ws-foot' }, toggle(kind, kind === 'skill' ? _('Ana skill\'i değiştir') : _('Değiştir'))));
    return card;
  }
  // Ana skill'in verdiği durumu hazırlık skill'i kullanıyorsa döngü kapanır.
  const loopStates = () => (idea.prep ? keysOf(idea.skill.gives).filter(k => idea.prep.uses?.[k]) : []);
  function flow() {
    const { skill, prep, pay } = idea;
    const steps = [prep && 'prep', 'skill', pay && 'pay'].filter(Boolean);
    const labels = { prep: _('Hazırla'), skill: _('Vur'), pay: _('Kazan') };
    const box = el('section', { className: 'ws-box' }, el('p', { className: 'ws-label', textContent: _('Nasıl oynanır · sinerji verisinden') }),
      el('div', { className: 'ws-flow n' + steps.length }, ...steps.flatMap((kind, i) => [i ? el('i', { textContent: '➜', ariaHidden: 'true' }) : null,
        stepCard(kind, steps.length > 1 ? `${i + 1} · ${labels[kind]}` : _('Ana skill'))]).filter(Boolean)));
    for (const k of loopStates()) box.append(el('p', { className: 'ws-loop' }, '↺ ' + _('{0} {1}; {2} bunu kullanır: 1. adım tekrar hazır.', skill.name, stateVerb(k), prep.name),
      skill.gives[k] < 2 ? el('small', { textContent: ' ' + _('(Hasar türünden çıkarıldı; skill metninde ayrıca yazmıyor.)') }) : null));
    if (steps.length === 1) box.append(el('p', { className: 'sub ws-center', textContent: _('Bu skill\'in metinlerinde başka skill\'lerle bir sinerji bağı bulunamadı.') }));
    if (isSkill(openSlot)) box.append(changeList(openSlot));
    return box;
  }

  function partCard(kind, label) {
    const x = idea[kind];
    const card = el('section', { className: 'ws-box' + (x ? '' : ' empty') }, el('p', { className: 'ws-label', textContent: label }),
      el('div', { className: 'ws-gear' }, thumb(kind, x), el('span', {}, el('b', { textContent: x ? nameOf(kind, x) : _('Uyan bulunamadı') }),
        x ? el('small', { textContent: subOf(kind, x) }) : null)));
    if (x) card.append(el('ul', { className: 'ws-lines' }, ...(kind === 'item' ? x.special : x.lines).map(t => itemLine(t, ''))), ...reason(idea.skill, x));
    let league = '';
    try { league = localStorage.getItem('poegems.league') || ''; } catch { league = ''; }
    card.append(el('div', { className: 'ws-foot' }, toggle(kind, _('Değiştir')), kind === 'item' && x
      ? el('a', { className: 'ws-btn small', href: Items.uniqueUrl(x.name, x.base, league || 'Conquerors of Wraeclast'), target: '_blank', rel: 'noopener', textContent: _('Ticarette ara') + ' ↗' }) : null));
    if (openSlot === kind) card.append(changeList(kind));
    return card;
  }

  // Ana skill'in support'ları: Skill planı ile aynı seçim; skill'in istediğini engelleyen support'lar çıkarılır.
  async function supportsFor(g) {
    const full = await getGem(g.id);
    const base = { gem: g.id, level: 20, supports: [], slots: 5, goals: [] };
    const family = id => byId.get(id).name.replace(/ (?:I{1,3}|IV|V)$/, '');
    const banned = new Set();
    for (;;) {
      const { picks } = SkillEditor.pickSupports(base, full, { banned });
      const bad = Anti.check(g, picks, byId).filter(c => c.level === 'block').flatMap(c => c.ids).filter(id => !banned.has(family(id)));
      if (!bad.length) return picks;
      bad.forEach(id => banned.add(family(id)));
    }
  }
  function supportCard(ready) {
    const list = el('ul', { className: 'ws-sups' }, el('li', { className: 'sub', textContent: _('Yükleniyor…') }));
    const none = () => put(list, el('li', { className: 'sub', textContent: _('Bu skill için önerilecek support bulunamadı.') }));
    ready.then(ids => (ids.length ? put(list, ...ids.map(id => {
      const g = byId.get(id), text = el('small', {});
      getGem(id).then(full => { const line = full.effects[0]?.description; if (line) text.replaceChildren(tx(full, line)); }, () => {});
      return el('li', {}, el('span', { className: 'ws-socket' }, icon(g.icon)), el('span', {}, el('a', { href: href(id), textContent: g.name }), text));
    })) : none()), none);
    return el('section', { className: 'ws-box' }, el('p', { className: 'ws-label', textContent: _('Ana skill\'in support\'ları') }), list);
  }

  // Dikkat notları: parçalar aynı durumu harcıyorsa ve support'lar bir şeyi engelliyorsa.
  function warnings(supportIds) {
    const { skill, prep, pay } = idea, out = [];
    const eats = (g, k) => g?.uses?.[k] === 'consume';
    const share = (a, b, k) => out.push(_('⚠ {0} ve {1} ikisi de {2} tüketiyor: aynı şeyi paylaşırlar.', a.name, b.name, stateName(k)));
    for (const k of Object.keys(skill.uses || {})) if (eats(skill, k) && eats(pay, k)) share(skill, pay, k);
    for (const k of Object.keys(prep?.uses || {})) {
      if (!eats(prep, k)) continue;
      if (pay?.uses?.[k]) out.push(_('⚠ {0} {2} tüketiyor, {1} de onu istiyor: aynı şeyi paylaşırlar.', prep.name, pay.name, stateName(k)));
      if (eats(skill, k)) share(prep, skill, k);
    }
    return [...out, ...Anti.check(skill, supportIds, byId).map(c => c.text)];
  }
  function warnBox(ready) {
    const box = el('section', { className: 'ws-box ws-alerts', hidden: true });
    ready.catch(() => []).then(ids => {
      const list = warnings(ids);
      box.hidden = !list.length;
      put(box, el('p', { className: 'ws-label', textContent: _('Dikkat') }), ...list.map(t => el('p', { textContent: t })));
    });
    return box;
  }

  // Uygulama içi genel bağlantı yakalayıcı sorguyu (?gem=) düşürdüğü için bu bağlantı kendisi geçiş yapar.
  function synergyLink(g) {
    const path = L('/sinerji?gem=' + byId.get(g.id).slug);
    return el('a', { className: 'ws-btn', href: path, textContent: _('Sinerji haritasında aç'), onclick: e => {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      history.pushState({}, '', path);
      render();
    } });
  }
  function actions(ready) {
    const said = el('p', { className: 'sub ws-center', role: 'status' });
    const picked = () => [idea.prep, idea.skill, idea.pay].filter(Boolean);
    const add = async () => {
      const main = idea.skill, chosen = picked(), supports = await ready.catch(() => undefined);
      const results = [];
      for (const g of chosen) results.push(await Setup.add(g.id, g === main ? supports : undefined));
      said.textContent = results.includes('full') ? _('Skill planı dolu; bir kısmı eklenemedi.') : results.includes('ok') ? _('Skill planına eklendi.') : _('Bu skill\'ler zaten planda.');
    };
    const copy = async () => {
      const supports = await ready.catch(() => []);
      const lines = [`${cls} · ${asc}`, ...picked().map(g => (g === idea.skill && supports.length ? `${g.name}: ${supports.map(id => byId.get(id).name).join(', ')}` : g.name)),
        idea.item ? `${idea.item.name} (${idea.item.base})` : '', idea.asc ? idea.asc.node : ''].filter(Boolean);
      try { await navigator.clipboard.writeText(lines.join('\n')); said.textContent = _('Kopyalandı.'); } catch { said.textContent = _('Kopyalanamadı.'); }
    };
    return el('div', {}, el('div', { className: 'ws-actions' },
      el('button', { type: 'button', className: 'ws-btn gold', textContent: '➕ ' + _('Skill planına ekle'), onclick: add }),
      synergyLink(idea.skill),
      el('button', { type: 'button', className: 'ws-btn', textContent: _('Metin olarak kopyala'), onclick: copy })), said);
  }

  // Fikrin adı ve kısa durum etiketleri.
  function headline() {
    const { skill, prep, pay, item, asc: node } = idea;
    const title = loopStates().length ? _('Döngülü fikir · {0}', skill.name) : prep || pay ? _('Bağlantılı fikir · {0}', skill.name) : _('Fikir · {0}', skill.name);
    const strong = [item && link(skill, item) && _('Eşya: güçlü bağ ✓'), node && (node === granter(skill) || link(skill, node)) && _('Ascendancy: güçlü bağ ✓')];
    const tags = [`${cls} · ${asc}`, ...weapons(skill), ...strong, usual(skill) ? '' : _('Silah sınıfın tipik silahı değil')].filter(Boolean);
    return el('div', { className: 'ws-bar' }, el('div', {}, el('h2', { textContent: title }),
      el('div', { className: 'ws-tags' }, ...tags.map(t => el('span', { textContent: t })))),
      el('button', { type: 'button', className: 'ws-btn gold', textContent: '💡 ' + _('Başka fikir ver'), onclick: () => { roll(); draw(); } }));
  }

  function draw() {
    const body = $('workshop-body');
    const chooseClass = name => {
      if (name !== cls) { cls = name; asc = ''; idea = null; }
      try { localStorage.setItem(CLASS_KEY, name); } catch { /* seçim yalnız bu sayfada kalır */ }
      draw();
    };
    const chooseAsc = name => {
      asc = name;
      try { localStorage.setItem(ASC_KEY, name); } catch { /* seçim yalnız bu sayfada kalır */ }
      idea = null;
      draw();
    };
    const classes = el('div', { className: 'ws-classes', role: 'group', ariaLabel: _('Sınıf') }, ...ClassFit.CLASSES.filter(c => data.nodes.some(n => n.cls === c)).map(c => el('button', {
      type: 'button', className: cls === c ? 'on' : '', ariaPressed: String(cls === c), onclick: () => chooseClass(c) },
      el('img', { src: `/art/${c.toLowerCase()}.webp`, alt: '' }), el('span', { textContent: c }))));
    const names = [...new Set(data.nodes.filter(n => n.cls === cls).map(n => n.asc))].sort();
    const ascendancies = names.length ? el('div', { className: 'ws-seg', role: 'group', ariaLabel: 'Ascendancy' }, ...names.map(name => el('button', {
      type: 'button', className: asc === name ? 'on' : '', textContent: name, ariaPressed: String(asc === name), onclick: () => chooseAsc(name) }))) : null;
    const chooseStart = value => {
      start = value;
      try { localStorage.setItem(START_KEY, value); } catch { /* seçim yalnız bu sayfada kalır */ }
      if (cls && asc) { idea = null; }
      draw();
    };
    const starts = el('div', { className: 'ws-seg', role: 'group', ariaLabel: _('Fikir nereden başlasın?') }, ...[['mix', _('Karışık')], ['skill', _('Skill\'den')], ['item', _('Unique eşyadan')]]
      .map(([value, label]) => el('button', { type: 'button', className: start === value ? 'on' : '', textContent: label, ariaPressed: String(start === value), onclick: () => chooseStart(value) })));
    const picker = el('div', { className: 'ws-pick' }, classes, ascendancies, cls && asc ? el('p', { className: 'sub ws-center', textContent: _('Fikir nereden başlasın?') }) : null, cls && asc ? starts : null);
    if (!cls || !names.includes(asc)) return put(body, picker, el('h2', { className: 'ws-step ws-center', textContent: cls ? _('Şimdi ascendancy seç') : _('Önce sınıfını seç') }));
    if (!idea) roll();
    if (!idea.skill) return put(body, picker, el('p', { className: 'hint', textContent: _('Uyan bulunamadı') }));
    const ready = supportsFor(idea.skill);
    put(body, picker, headline(), flow(),
      el('div', { className: 'ws-cols' }, supportCard(ready), partCard('item', idea.start === 'item' ? _('Unique eşya · fikri bu kuruyor') : _('Unique eşya')), partCard('asc', _('Ascendancy özelliği'))),
      warnBox(ready), actions(ready),
      el('p', { className: 'sub ws-center', textContent: _('Oyunun metinlerinden çıkarılmıştır; güç ya da DPS hesabı değildir. Oyunda veya PoB\'da dene.') }));
  }

  window.openWorkshop = () => {
    let saved = '';
    try { saved = localStorage.getItem(CLASS_KEY) || ''; } catch { saved = ''; }
    if (ClassFit.CLASSES.includes(saved) && saved !== cls) { cls = saved; idea = null; }
    try { asc ||= localStorage.getItem(ASC_KEY) || ''; } catch { /* kayıt okunamıyor */ }
    if (data) return draw();
    $('workshop-body').replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
    load().then(draw, () => $('workshop-body').replaceChildren(el('p', { className: 'hint', textContent: _('Veri yüklenemedi; sayfayı yenile.') })));
  };
})();
