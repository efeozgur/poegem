/* Gem kuralları (arayüzsüz; tests/buildsummary.test.js): support kategorisi ve tekilliği, nitelik şartı, açılma seviyeleri, aşama adı.
   /build, ağaç planlayıcı, skill planlayıcı, sinerji, workshop ve tetikleme sayfaları kullanır. */
(() => {
  /* ---- support ---- */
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

  /* ---- skill'in alınabildiği seviye ---- */
  // Uncut Skill / Spirit Gem seviye T'nin düşmeye başladığı bölge seviyesi (repoe base_items.json drop_level; Spirit Gem en az 4'tür, 4'ten sonrası aynıdır).
  const SKILL_TIER_LEVEL = [1, 1, 4, 7, 11, 15, 19, 23, 27, 32, 37, 42, 47, 53, 59, 62];
  const unlockLevel = tier => SKILL_TIER_LEVEL[tier] || 1;
  // Uncut Spirit Gem ile kesilenler: kalıcı (Persistent) gem'lerden tier 4, 8, 14 olanlar. İskelet, companion gibi kalıcı skill'ler tek tier'lardadır (Skill Gem).
  const spiritGem = g => Boolean(g.tags?.includes('Persistent')) && [4, 8, 14].includes(g.tier);

  /* ---- aşamalı build (rehber kodları) ---- */
  // Aşama adındaki seviye aralığı: "Level 1–10", "Lv 40-70", "Sv 20–30" ya da yalnız "1-10". "Act 1-2" gibi adlar seviye sayılmaz.
  function stageRange(title) {
    const found = /(?:(?:level|lvl|lv|sv|seviye)\.?\s*|^\s*)(\d{1,3})\s*[-–—]\s*(\d{1,3})/i.exec(title || '');
    return found ? [+found[1], +found[2]] : null;
  }
  const api = { stageRange, unlockLevel, spiritGem, supportAt, family, once, categories, clash, supportNeed, needText };
  if (typeof module !== 'undefined') module.exports = api; else window.BuildSummary = api;
})();
