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

  const api = { facts };
  if (typeof module !== 'undefined') module.exports = api; else window.BuildSummary = api;
})();
