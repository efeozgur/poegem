/* İçe aktarılan karakterin eşyasından ticaret araması. Bağlantı yalnızca bir adrestir: site ticaret sitesine istek atmaz,
   kullanıcının tarayıcısında açılır. Arama kodları data/items.json'dan gelir (tools/build_items.py).
   Tarayıcıda window.Items, Node'da module.exports olarak kullanılır. */
(() => {
  const BUYOUT = 'securable';   // ticaret sitesindeki "Instant Buyout": satıcının çevrimiçi olması gerekmez

  /* pathofexile.com/trade2 arama adresi: slot kategorisi + önerilen modlardan en az `need` tanesi (alt değerleriyle).
     need: aranan modlardan en az kaçı tutmalı; maxLevel: gereken seviyesi en fazla bu olan eşyalar (ara seviye araması). */
  function tradeUrl(rec, league, need, maxLevel) {
    const filters = [...rec.prefixes, ...rec.suffixes].filter(m => m.trade.length).map(m => {
      const f = { id: m.trade[0], disabled: false };
      if (m.min != null) f.value = { min: m.min };   // kullanıcının yazdığı alt değer her aramada geçerli
      else if (m.tierMin != null && !maxLevel) f.value = { min: m.tierMin };   // ara seviyede kendiliğinden alt sınır yok
      return f;
    });
    // Eşleşen mod yoksa yalnız kategori (ve seviye) ile aranır.
    const query = { status: { option: BUYOUT }, stats: [filters.length ? { type: 'count', value: { min: Math.min(need ?? 3, filters.length) }, filters } : { type: 'and', filters }] };
    const group = {};
    if (rec.cat) group.type_filters = { filters: { category: { option: rec.cat } } };
    if (maxLevel && rec.group !== 'jewel') group.req_filters = { filters: { lvl: { max: maxLevel } } };
    if (rec.type) query.type = rec.type;   // mücevher: taban adı (Ruby, Time-Lost Diamond…)
    if (Object.keys(group).length) query.filters = group;
    const q = JSON.stringify({ query, sort: { price: 'asc' } });
    return `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(league || 'Standard')}?q=${encodeURIComponent(q)}`;
  }

  /* Unique eşya için ticaret adresi: ad + taban. */
  function uniqueUrl(name, base, league) {
    const q = JSON.stringify({ query: { status: { option: BUYOUT }, name, type: base }, sort: { price: 'asc' } });
    return `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(league || 'Standard')}?q=${encodeURIComponent(q)}`;
  }

  /* İçe aktarılan karakterin eşyası (pob.js parseItem) -> tradeUrl() için { cat, group, prefixes, suffixes, unmatched }.
     Mod satırı, sayıları '#' yapılmış haliyle items.json'daki mod metinleriyle eşlenir; eşleşmeyenler sayılır. */
  const SLOT_IDS = { Helmet: 'helmet', 'Body Armour': 'body', Gloves: 'gloves', Boots: 'boots', Belt: 'belt', 'Ring 1': 'ring', 'Ring 2': 'ring', Amulet: 'amulet' };
  const HAND_WORDS = [[/quiver/i, 'o_quiver'], [/focus/i, 'o_focus'], [/shield|buckler|targe/i, 'o_shield'], [/crossbow/i, 'w_crossbow'], [/bow\b/i, 'w_bow'],
    [/quarterstaff/i, 'w_warstaff'], [/spear/i, 'w_spear'], [/wand/i, 'w_wand'], [/sceptre/i, 'w_sceptre'], [/staff/i, 'w_staff'], [/talisman/i, 'w_talisman']];
  // Silah ve yan el: oyunun eşya sınıfı -> items.json slotu (sınıf bilinmiyorsa HAND_WORDS ada bakar).
  const CLASS_IDS = { Bow: 'w_bow', Crossbow: 'w_crossbow', Wand: 'w_wand', Sceptre: 'w_sceptre', Staff: 'w_staff', Warstaff: 'w_warstaff', Spear: 'w_spear',
    'One Hand Sword': 'w_sword1', 'Two Hand Sword': 'w_sword2', 'One Hand Axe': 'w_axe1', 'Two Hand Axe': 'w_axe2', 'One Hand Mace': 'w_mace1', 'Two Hand Mace': 'w_mace2',
    Dagger: 'w_dagger', Claw: 'w_claw', Flail: 'w_flail', Talisman: 'w_talisman', TrapTool: 'w_trap', Focus: 'o_focus', Quiver: 'o_quiver',
    Buckler: 'o_shield', CrestShield: 'o_shield', TowerShield: 'o_shield', Targe: 'o_shield' };
  const template = text => text.replace(/\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)|\d+(?:\.\d+)?/g, '#').toLowerCase();
  function matchItem(data, item, itemClass) {
    let id = SLOT_IDS[item.slot] || (/^Weapon/.test(item.slot) ? CLASS_IDS[itemClass] : undefined);
    if (!id && /^Weapon/.test(item.slot)) id = HAND_WORDS.find(([re]) => re.test(item.base))?.[1];
    if (item.slot === 'Jewel') id = 'j_' + (/time-lost/i.test(item.base) ? 'tl_' : '') + item.base.split(' ').pop().toLowerCase();
    const info = data.slots[id];
    const known = new Map();
    for (const group of info?.mods || []) for (const tier of group.tiers) {
      const key = template(tier.st || tier.text);
      if (tier.trade?.length && !known.has(key)) known.set(key, tier.trade);
    }
    const matched = [];
    let unmatched = 0;
    for (const mod of item.mods) {
      const trade = known.get(template(mod.text));
      if (!trade) { unmatched++; continue; }
      const numbers = mod.text.match(/\d+(?:\.\d+)?/g) || [];
      matched.push({ trade, text: mod.text, tierMin: numbers.length === 1 ? Math.floor(+numbers[0] * 0.8) : null });
    }
    return { cat: info?.cat, group: info?.group, type: info?.group === 'jewel' ? info.type : undefined, prefixes: matched, suffixes: [], unmatched };
  }

  globalThis.Items = { matchItem, tradeUrl, uniqueUrl };
  if (typeof module !== 'undefined') module.exports = globalThis.Items;
})();
