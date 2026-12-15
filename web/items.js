/* Eşya önerisi: seçilen skill'lere göre her slot için aranacak modları TAHMİN eder (DPS hesabı değildir).
   Kaynak: data/items.json (PoB'un mod listesi, kademeleriyle ve ticaret sitesi arama kodlarıyla; tools/build_items.py).
   Her mod grubunun, karakter seviyesinde çıkabilen en yüksek kademesi planner.js'in lineScore kural tablosuyla puanlanır;
   slot başına en iyi 3 ön ek (prefix) ve 3 son ek (suffix) seçilir. Ticaret bağlantısı yalnızca bir adrestir: site ticaret
   sitesine istek atmaz, bağlantı kullanıcının tarayıcısında açılır.
   Tarayıcıda window.Items, Node'da module.exports olarak kullanılır. */
(() => {
  const Planner = globalThis.Planner;
  const RANGE = /\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)/g;
  // "(29-34)% increased ..." -> "32% increased ..." (puanlama için aralığın ortası)
  const mid = text => text.replace(RANGE, (_, a, b) => String(Math.round((+a + +b) / 2)));
  // Ticaret filtresi için ilk aralığın alt ucu (aramada ayrıca %70'i alınır: en üst kademe çok nadirdir) ("(29-34)%" -> 29); aralık yoksa sayı olduğu gibi.
  const low = text => { const m = text.match(/\((\d+(?:\.\d+)?)-/) || text.match(/(\d+(?:\.\d+)?)/); return m ? +m[1] : null; };
  const first = s => { const m = s.match(/(\d+(?:\.\d+)?)/); return m ? +m[1] : 0; };
  const rangeCount = text => (text.match(RANGE) || []).length;

  const FLAT = { life: 30, 'energy shield': 30, mana: 40 };   // düz değerler yüzde satırlarıyla kıyaslansın diye bölenler
  function modScore(text, P, def) {
    const t = mid(text);
    let m;
    if ((m = t.match(/^\+?(\d+) to maximum (life|energy shield|mana)$/i))) {
      const w = m[2].toLowerCase() === 'life' ? 0.9 : 0.5;
      return [m[1] / FLAT[m[2].toLowerCase()] * w * Math.max(def, 0.2), 'savunma'];
    }
    if (/^\+?\d+ to (armour|evasion rating|stun threshold|ailment threshold|energy shield)\b/i.test(t) && !/%/.test(t)) {   // düz değerler yüzlerle gelir
      return [first(t) / 100 * 0.5 * def, 'savunma'];
    }
    if (/resistances?\b/i.test(t) && !/penetrat/i.test(t)) {          // direnç her build'de gerekir: savunma ağırlığı düşük olsa da tamamen silinmesin
      const [s] = Planner.lineScore(t, P, Math.max(def, 0.3));
      return [s, 'savunma'];
    }
    return Planner.lineScore(t, P, def);
  }

  /* opts: { items (data/items.json), profile, defense (0..1), level (karakter seviyesi), kind: 'str'|'dex'|'int' (zırh türü) }
     Döner: [{ slot, name, prefixes: [mod], suffixes: [mod] }]; mod = { group, text, lvl, score, rule, trade: [id], tierMin } */
  function recommend(opts) {
    const { items, profile: P, level, kind = 'int' } = opts;
    const def = opts.defense ?? 0.35;
    const out = [];
    for (const [slot, info] of Object.entries(items.slots)) {
      const picked = { p: [], s: [] };
      for (const group of info.mods) {
        const tiers = group.tiers.filter(t => t.lvl <= level && (!info.armour || t.on.includes(kind)));
        if (!tiers.length) continue;
        const best = tiers[tiers.length - 1];
        const [score, rule] = modScore(best.text, P, def);
        if (score <= 0.05) continue;
        picked[group.k].push({ group: group.g, text: best.text, lvl: best.lvl, score: +score.toFixed(2), rule, trade: best.trade,
          tierMin: rangeCount(best.text) === 1 ? Math.floor(low(best.text) * 0.7) : null });
      }
      // Aynı cümleyi veren iki grup (ör. yerel ve genel enerji kalkanı) tek satır olsun: en yüksek puanlı kalır.
      const top = list => {
        const seen = new Set();
        return list.sort((a, b) => b.score - a.score).filter(m => { const k = m.text.replace(/[\d().\-+%\s]/g, ''); return !seen.has(k) && seen.add(k); }).slice(0, 3);
      };
      out.push({ slot, name: info.name, prefixes: top(picked.p), suffixes: top(picked.s) });
    }
    return out;
  }

  const CATEGORY = { helmet: 'armour.helmet', body: 'armour.chest', gloves: 'armour.gloves', boots: 'armour.boots',
    belt: 'accessory.belt', ring: 'accessory.ring', amulet: 'accessory.amulet' };

  /* pathofexile.com/trade2 arama adresi: slot kategorisi + önerilen modlardan en az `need` tanesi (alt değerleriyle). */
  function tradeUrl(rec, league, need) {
    const filters = [...rec.prefixes, ...rec.suffixes].filter(m => m.trade.length).map(m => {
      const f = { id: m.trade[0], disabled: false };
      if (m.tierMin != null) f.value = { min: m.tierMin };
      return f;
    });
    const query = { status: { option: 'online' }, stats: [{ type: 'count', value: { min: Math.min(need ?? 3, filters.length) }, filters }] };
    if (CATEGORY[rec.slot]) query.filters = { type_filters: { filters: { category: { option: CATEGORY[rec.slot] } } } };
    const q = JSON.stringify({ query, sort: { price: 'asc' } });
    return `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(league || 'Standard')}?q=${encodeURIComponent(q)}`;
  }

  globalThis.Items = { recommend, tradeUrl, modScore };
  if (typeof module !== 'undefined') module.exports = globalThis.Items;
})();
