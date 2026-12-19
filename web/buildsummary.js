/* Build görüntüleyicideki "Bu build nasıl çalışıyor" kartının olguları (arayüzsüz; tests/buildsummary.test.js).
   Yalnız veriden okunanlar: gem etiketleri, metinde açıkça yaratılan durum bağları (synergy-data.js), Life / Energy Shield.
   Yorum, puan ya da tahmin üretilmez. */
(() => {
  const Data = typeof module !== 'undefined' ? require('./synergy-data.js') : window.SynergyData;
  const ELEMENTS = ['Fire', 'Cold', 'Lightning', 'Physical', 'Chaos'];
  const SHAPES = ['Projectile', 'AoE', 'Chaining', 'Strike', 'Slam', 'Nova'];
  const HELPERS = ['Herald', 'Aura', 'Mark', 'Curse', 'Warcry', 'Buff', 'Banner'];
  const tagged = (g, list) => list.filter(t => g.tags?.includes(t));

  const kindOf = g => ['Minion', 'Totem', 'Trap'].find(t => g.tags?.includes(t)) || (['Attack', 'Spell'].includes(g.type) ? g.type : '');
  const isHelper = g => HELPERS.includes(g.type) || tagged(g, HELPERS).length > 0;

  // skills: [{ gem, supports }], main: ana skill kimliği, all: /api/index, pool: { life, es } | null
  function facts({ skills, main, byId, all, pool }) {
    const g = byId.get(main);
    const attack = g ? { id: g.id, kind: kindOf(g), elements: tagged(g, ELEMENTS), shapes: tagged(g, SHAPES) } : null;

    // Durum zinciri: aynı kaynak + durum + kullanım türü tek satır; ana skill'i içerenler önce; en çok 4.
    const sel = { skills: skills.filter(s => byId.has(s.gem)).map(s => ({ id: s.gem, supports: s.supports })), loose: [] };
    const rows = new Map();
    for (const l of Data.combo(sel, byId, all).links) {
      if (l.strength !== 2 || l.blocked || l.a.id === l.b.id) continue;
      const key = [l.a.id, l.state, l.type].join('|');
      if (!rows.has(key)) rows.set(key, { from: l.a.id, state: l.state, type: l.type, to: [] });
      if (!rows.get(key).to.includes(l.b.id)) rows.get(key).to.push(l.b.id);
    }
    const involves = r => (r.from === main || r.to.includes(main) ? 1 : 0);
    const chains = [...rows.values()].sort((a, b) => involves(b) - involves(a) || (b.type === 'consume') - (a.type === 'consume')).slice(0, 4);

    const helpers = skills.map(s => byId.get(s.gem)).filter(x => x && x.id !== main && isHelper(x)).map(x => x.id);

    let defense = '';
    if (pool?.life) defense = pool.es > pool.life * 1.25 ? 'es' : pool.life > (pool.es || 0) * 1.5 ? 'life' : 'hybrid';
    return { attack, chains, helpers, defense };
  }

  /* ---- seviyeye göre support ---- */
  // Uncut Support Gem'in Tier 1-5 için düşmeye başladığı bölge seviyesi (repoe base_items.json drop_level).
  const SUPPORT_TIER_LEVEL = [0, 1, 16, 33, 45, 55];
  // Support'un alınabildiği seviye: Lineage düşme seviyesiyle, diğerleri tier'ıyla. Bilinmiyorsa 1.
  const supportAt = s => s.drop?.level || SUPPORT_TIER_LEVEL[s.tier] || 1;
  const family = s => s.name.replace(/ (?:I{1,3}|IV|V)$/, '');
  // Oyunun support kategorileri (server.py `family`); bir skill'e her kategoriden tek support girer.
  const categories = s => s.family?.length ? s.family : [family(s)];
  const clash = (a, b) => categories(a).some(c => categories(b).includes(c));
  // Takılı support'ların istediği nitelik: her biri rengindeki nitelikten 5 puan (tüm skill'lerin toplamı; PoB CalcSetup).
  const COLOURS = { 1: 'Strength', 2: 'Dexterity', 3: 'Intelligence' };
  const supportNeed = list => list.reduce((need, s) => { if (COLOURS[s?.color]) need[COLOURS[s.color]] += 5; return need; },
    { Strength: 0, Dexterity: 0, Intelligence: 0 });
  const needText = need => Object.entries(need).filter(([, v]) => v).map(([k, v]) => `${v} ${k}`).join(' · ');
  const lineage = s => Boolean(s.drop) || s.tags?.includes('Lineage');

  // Karakterde tek skill'e takılan support (Lineage ya da Spirit rezerve eden; server.py `once`).
  const once = s => Boolean(s.once) || lineage(s);

  /* Bir skill'in support'ları karakter seviyesi L'de:
     shown: şimdi takılabilenler [{ id, from? (son build'deki üst sürüm), instead? (yerine önerildiği support) }]; later: henüz alınamayan son build support'ları.
     suits: support sınıfın niteliğine uyuyor mu. Uymayan support (build'inki ya da alt sürümü) hiç gösterilmez; yerine uyan bir yedek (instead) gelir.
     Yedek öneri: oyunun o skill için önerdikleri (recommended, sırasıyla), sonra sitenin uyum yüzdesi (fit); güç hesabı değildir.
     used: başka skill'lerde kullanılan support aileleri (mümkünse tekrar önerilmez; `once` olanlar hiç), çağrıda büyür.
     claimed: başka skill'lerin kullandığı `once` support kimlikleri (alt sürüm olarak da ikinci kez gösterilmez), çağrıda büyür. */
  function supportsAt({ ids, level, byId, all, compatible = [], recommended = [], fit = {}, used = new Set(), claimed = new Set(), suits = () => true }) {
    const list = ids.map(id => byId.get(id)).filter(Boolean), taken = new Set(list.flatMap(categories));
    const shown = [], later = [], missing = [];
    for (const want of list) {
      if (supportAt(want) <= level) { shown.push({ id: want.id }); continue; }
      later.push(want.id);
      const lower = all.filter(o => o.support && o.tier > 0 && o.tier < want.tier && family(o) === family(want) && supportAt(o) <= level && !(once(o) && claimed.has(o.id)))
        .sort((a, b) => b.tier - a.tier)[0];
      if (lower) { claimed.add(lower.id); shown.push({ id: lower.id, from: want.id }); }
      else missing.push(want);
    }
    const standIn = () => {
      const fits = o => o && o.support && o.tier > 0 && !lineage(o) && supportAt(o) <= level && !categories(o).some(c => taken.has(c)) && suits(o) && !(once(o) && used.has(family(o)));
      const ranked = [...recommended, ...Object.keys(fit).filter(id => fit[id] > 0 && !recommended.includes(id)).sort((a, b) => fit[b] - fit[a])]
        .filter(id => compatible.includes(id)).map(id => byId.get(id)).filter(fits);
      const pick = ranked.find(o => !used.has(family(o))) || ranked[0];
      if (!pick) return null;
      categories(pick).forEach(c => taken.add(c));
      used.add(family(pick));
      return pick.id;
    };
    const out = [];
    for (const entry of shown) {
      if (suits(byId.get(entry.id))) { out.push(entry); continue; }
      const pick = standIn();
      if (pick) out.push({ id: pick, instead: entry.from || entry.id });
    }
    for (const want of missing) {
      const pick = standIn();
      if (pick) out.push({ id: pick, instead: want.id });
    }
    return { shown: out, later };
  }

  /* ---- skill'in alınabildiği seviye ---- */
  // Uncut Skill / Spirit Gem seviye T'nin düşmeye başladığı bölge seviyesi (repoe base_items.json drop_level; Spirit Gem en az 4'tür, 4'ten sonrası aynıdır).
  const SKILL_TIER_LEVEL = [1, 1, 4, 7, 11, 15, 19, 23, 27, 32, 37, 42, 47, 53, 59, 62];
  const unlockLevel = tier => SKILL_TIER_LEVEL[tier] || 1;
  // Uncut Spirit Gem ile kesilenler: kalıcı (Persistent) gem'lerden tier 4, 8, 14 olanlar. İskelet, companion gibi kalıcı skill'ler tek tier'lardadır (Skill Gem).
  const spiritGem = g => Boolean(g.tags?.includes('Persistent')) && [4, 8, 14].includes(g.tier);

  /* ---- support soketi ---- */
  // Yeni kesilen gem 2 soketle gelir (rehber bilgisi); 3., 4., 5. soket Jeweller's Orb ister. Seviyeler orb'ların düşme seviyesidir (repoe base_items);
  // orb daha erken bulunabilir ya da satın alınabilir, bu yüzden fazlası gizlenmez, yalnız ayrılır.
  const SOCKET_ORBS = { 3: ['Lesser Jeweller\'s Orb', 25], 4: ['Greater Jeweller\'s Orb', 45], 5: ['Perfect Jeweller\'s Orb', 65] };
  const socketsAt = level => 2 + Object.values(SOCKET_ORBS).filter(([, at]) => level >= at).length;

  /* ---- aşamalı build (rehber kodları) ---- */
  // Aşama adındaki seviye aralığı: "Level 1–10", "Lv 40-70", "Sv 20–30" ya da yalnız "1-10". "Act 1-2" gibi adlar seviye sayılmaz.
  function stageRange(title) {
    const found = /(?:(?:level|lvl|lv|sv|seviye)\.?\s*|^\s*)(\d{1,3})\s*[-–—]\s*(\d{1,3})/i.exec(title || '');
    return found ? [+found[1], +found[2]] : null;
  }
  // O karakter seviyesinin aşaması; adlarda aralık yoksa null. En yüksek seviyede aralıksız son aşama ("Lategame") seçilir.
  function stageFor(names, level, max) {
    const ranges = names.map(stageRange);
    if (!ranges.some(Boolean)) return null;
    if (level >= max && !ranges[ranges.length - 1]) return ranges.length - 1;
    const inside = ranges.findIndex(r => r && r[0] <= level && level <= r[1]);
    if (inside >= 0) return inside;
    const before = ranges.reduce((best, r, i) => (r && r[0] <= level ? i : best), -1);
    return before >= 0 ? before : ranges.findIndex(Boolean);
  }

  const api = { stageRange, stageFor, SOCKET_ORBS, socketsAt, unlockLevel, spiritGem, facts, supportsAt, supportAt, family, once, categories, clash, supportNeed, needText };
  if (typeof module !== 'undefined') module.exports = api; else window.BuildSummary = api;
})();
