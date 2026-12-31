/* İçe aktarılan karakterin eşyasından ticaret araması. Bağlantı yalnızca bir adrestir: site ticaret sitesine istek atmaz,
   kullanıcının tarayıcısında açılır. Arama kodları data/items.json'dan gelir (tools/build_items.py).
   Tarayıcıda window.Items, Node'da module.exports olarak kullanılır. */
(() => {
  const BUYOUT = 'securable';   // ticaret sitesindeki "Instant Buyout": satıcının çevrimiçi olması gerekmez

  /* Ticaret sitesinin "Buyout Price" seçenekleri, sitedeki sırayla: [seçenek kimliği, ad, simgeler]. Boş kimlik = Exalted karşılığı (hepsi).
     Simgeler web/art/cur-<kimlik>.webp. */
  const CURRENCIES = [['', 'Exalted Orb Equivalent', ['exalted']], ['exalted_divine', 'Exalted or Divine Orbs', ['exalted', 'divine']],
    ['aug', 'Orb of Augmentation', ['aug']], ['transmute', 'Orb of Transmutation', ['transmute']], ['exalted', 'Exalted Orb', ['exalted']],
    ['regal', 'Regal Orb', ['regal']], ['chaos', 'Chaos Orb', ['chaos']], ['vaal', 'Vaal Orb', ['vaal']], ['alch', 'Orb of Alchemy', ['alch']],
    ['divine', 'Divine Orb', ['divine']], ['annul', 'Orb of Annulment', ['annul']], ['mirror', 'Mirror of Kalandra', ['mirror']]];

  /* pathofexile.com/trade2 arama adresi: slot kategorisi + önerilen modlardan en az `need` tanesi (alt değerleriyle).
     need: aranan modlardan en az kaçı tutmalı; maxLevel: gereken seviyesi en fazla bu olan eşyalar (ara seviye araması). */
  // maxReq: sayı (yalnız seviye) ya da { level, str, dex, int }; sitenin "Requirements" süzgeçlerinin üst sınırı. Verilmeyen ya da sayı olmayan alan adrese hiç yazılmaz: bilinmeyen nitelik 0 değildir.
  const REQ = [['level', 'lvl'], ['str', 'str'], ['dex', 'dex'], ['int', 'int']];
  function tradeUrl(rec, league, need, maxReq) {
    const top = maxReq && typeof maxReq === 'object' ? maxReq : { level: maxReq }, maxLevel = Number.isFinite(top.level) && top.level > 0 ? top.level : undefined;
    const filters = [...rec.prefixes, ...rec.suffixes].filter(m => m.trade.length).map(m => {
      const f = { id: m.trade[0], disabled: false };
      if (m.min != null) f.value = { min: m.min };   // kullanıcının yazdığı alt değer her aramada geçerli
      else if (m.tierMin != null && !maxLevel) f.value = { min: m.tierMin };   // ara seviyede kendiliğinden alt sınır yok
      return f;
    });
    // Kullanıcının eklediği özellikler (rec.must) her sonuçta bulunmalı; eşyanın kendi modlarından en az `need` tanesi yeter.
    const must = (rec.must || []).map(m => (m.min != null ? { id: m.id, disabled: false, value: { min: m.min } } : { id: m.id, disabled: false }));
    const stats = [];
    if (filters.length) stats.push({ type: 'count', value: { min: Math.min(need ?? 3, filters.length) }, filters });
    if (must.length || !filters.length) stats.push({ type: 'and', filters: must });   // hiç mod yoksa yalnız kategori (ve seviye)
    if (rec.avoid?.length) stats.push({ type: 'not', filters: rec.avoid.map(id => ({ id, disabled: false })) });   // ana skill'i kapatan satırı taşıyanlar çıkmasın
    const query = { status: { option: BUYOUT }, stats };
    const group = {};
    if (rec.cat) group.type_filters = { filters: { category: { option: rec.cat }, ...(rec.rarity && { rarity: { option: rec.rarity } }), ...(rec.ilvl && { ilvl: { min: rec.ilvl } }) } };
    const req = Object.fromEntries(REQ.filter(([k]) => (k === 'level' ? maxLevel : Number.isFinite(top[k]) && top[k] >= 0)).map(([k, id]) => [id, { max: Math.floor(top[k]) }]));
    if (Number.isFinite(top.from) && top.from > 1) req.lvl = { min: Math.floor(top.from), ...req.lvl };        // seviyenin çok altındaki ucuz parçalar çıkmasın
    if (Object.keys(req).length && rec.group !== 'jewel') group.req_filters = { filters: req };
    if (rec.guards?.length) group.equipment_filters = { filters: Object.fromEntries(rec.guards.map(k => [k, { min: 1 }])) };        // taban türü: ar / ev / es
    const price = {};   // rec.price = { option, max }: para birimi ve en yüksek fiyat
    if (rec.price?.option) price.option = rec.price.option;
    if (rec.price?.max != null) price.max = rec.price.max;
    if (Object.keys(price).length) group.trade_filters = { filters: { price } };
    if (rec.type) query.type = rec.type;   // mücevher: taban adı (Ruby, Time-Lost Diamond…)
    if (Object.keys(group).length) query.filters = group;
    const q = JSON.stringify({ query, sort: { price: 'asc' } });
    return `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(league || 'Standard')}?q=${encodeURIComponent(q)}`;
  }

  /* Unique eşya için ticaret adresi: ad + taban. Ad yoksa taban eşya aranıyor demektir: yalnız Normal (beyaz) olanlar. */
  function uniqueUrl(name, base, league) {
    const filters = name ? undefined : { type_filters: { filters: { rarity: { option: 'normal' } } } };
    const q = JSON.stringify({ query: { status: { option: BUYOUT }, name, type: base, filters }, sort: { price: 'asc' } });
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
  // Aynı özellik eşyada iki satır olabilir (ör. saf + karma mod); ticaret sitesi bunları tek toplam sayar, biz de sayıları toplarız.
  const NUMBER = /\d+(?:\.\d+)?/g;
  function combine(mods) {
    const rows = new Map();
    for (const { trade, text } of mods) {
      const key = trade[0] + '|' + template(text), row = rows.get(key);
      if (!row) { rows.set(key, { trade, text }); continue; }
      const add = text.match(NUMBER) || [];
      let i = 0;
      row.text = row.text.replace(NUMBER, n => String(Math.round((+n + +add[i++]) * 100) / 100));
    }
    return [...rows.values()].map(({ trade, text }) => {
      const numbers = text.match(NUMBER) || [];
      return { trade, text, tierMin: numbers.length === 1 ? Math.floor(+numbers[0] * 0.8) : null };
    });
  }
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
      matched.push({ trade, text: mod.text });
    }
    return { slot: id, cat: info?.cat, group: info?.group, type: info?.group === 'jewel' ? info.type : undefined, prefixes: combine(matched), suffixes: [], unmatched };
  }

  /* "+ Özellik ekle" listesi: o eşya yuvasında çıkabilen modlar (arama kodu başına bir satır) ve ticaret sitesinin toplam
     aramaları. Toplamlar yalnız yuvada ilgili özellik çıkabiliyorsa listelenir. */
  const TOTALS = [
    ['pseudo.pseudo_total_resistance', '+#% total Resistance', /to (fire|cold|lightning|chaos) resistance|all elemental resistances/i],
    ['pseudo.pseudo_total_elemental_resistance', '+#% total Elemental Resistance', /to (fire|cold|lightning) resistance|all elemental resistances/i],
    ['pseudo.pseudo_total_life', '+# total maximum Life', /to maximum life/i],
    ['pseudo.pseudo_total_energy_shield', '+# total maximum Energy Shield', /to maximum energy shield/i],
    ['pseudo.pseudo_total_mana', '+# total maximum Mana', /to maximum mana/i],
  ];
  function addable(data, slot) {
    const seen = new Map();
    for (const group of data.slots[slot]?.mods || []) for (const tier of group.tiers) {
      if (tier.trade?.length && !seen.has(tier.trade[0])) seen.set(tier.trade[0], tier.text);
    }
    const mods = [...seen].map(([id, text]) => ({ id, text }));
    const own = mods.filter(m => !/allies/i.test(m.text));   // müttefiklere verilen özellik karakterin toplamına girmez
    const totals = TOTALS.filter(([, , needs]) => own.some(m => needs.test(m.text))).map(([id, text]) => ({ id, text }));
    return { totals, mods };
  }

  /* Arama kutusu: her sözcük satırda geçmeli. Oyun terimleri çeviride İngilizce kaldığı için Türkçe sözcük İngilizce karşılığıyla da
     aranır ("direnç" -> Resistance). Metinler çağıranın fold işlevinden geçmiş (küçük harf, aksansız) gelir. */
  const ALIASES = { direnc: 'resist', hiz: 'speed', can: 'life', zirh: 'armour', kalkan: 'energy shield', kacinma: 'evasion', nadir: 'rarity',
    hareket: 'movement', kritik: 'critical', buyu: 'spell', saldiri: 'attack', ates: 'fire', soguk: 'cold', buz: 'cold', yildirim: 'lightning', kaos: 'chaos',
    guc: 'strength', ceviklik: 'dexterity', zeka: 'intelligence', isabet: 'accuracy', hasar: 'damage', seviye: 'level' };
  const matches = (query, haystack) => query.split(/\s+/).filter(Boolean).every(word => haystack.includes(word)
    || (word.length > 2 && Object.entries(ALIASES).some(([tr, en]) => (word.startsWith(tr) || tr.startsWith(word)) && haystack.includes(en))));   // yarım yazılan sözcük de

  globalThis.Items = { matchItem, tradeUrl, uniqueUrl, addable, matches, CURRENCIES };
  if (typeof module !== 'undefined') module.exports = globalThis.Items;
})();
