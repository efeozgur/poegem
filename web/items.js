/* Eşya önerisi: seçilen skill'lere göre her slot için aranacak modları TAHMİN eder (DPS hesabı değildir).
   Kaynak: data/items.json (PoB'un mod listesi, kademeleriyle ve ticaret sitesi arama kodlarıyla; tools/build_items.py).
   Her mod grubunun, karakter seviyesinde çıkabilen en yüksek kademesi planner.js'in lineScore kural tablosuyla puanlanır;
   slot başına en iyi 3 ön ek (prefix) ve 3 son ek (suffix) seçilir. Ticaret bağlantısı yalnızca bir adrestir: site ticaret
   sitesine istek atmaz, bağlantı kullanıcının tarayıcısında açılır. Bağlantıya adımın seviye aralığı "gereken seviye" filtresi
   olarak eklenir (req_filters.lvl). Silah ve yan el slotları (w_*, o_*) data/items.json'da zırhla aynı biçimde durur;
   hangi silahın aranacağı ana skill'in gem'inden tahmin edilir (weaponFor).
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
    // Skill profilinde karşılığı olmayan skill sınıfları (warcry, lanet, mark, banner, herald): bu satırlar skill'e uymaz, puan almasın.
    if (/\b(warcr(?:y|ies)|curses?|marks?|banners?|heralds?)\b/i.test(t)) return [0, ''];
    // Time-Lost mücevher: yarıçaptaki Small/Notable node'ların etkisini artırır (kaç node'a değdiği bilinmediği için ılımlı puan).
    if ((m = t.match(/^(\d+)% increased Effect of (Small|Notable) Passive Skills in Radius/i))) return [m[1] / 10 * 0.8, _('yarıçap etkisi')];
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

  /* opts: { items (data/items.json), profile, defense (0..1), level (karakter seviyesi), kind: 'str'|'dex'|'int' (zırh türü),
            slots: önerilecek slot kimlikleri (verilmezse yalnız zırh ve takılar; silah için 'w_bow', yan el için 'o_quiver' gibi) }
     Döner: [{ slot, name, cat, group, prefixes: [mod], suffixes: [mod] }]; mod = { group, text, lvl, score, rule, trade: [id], tierMin } */
  function recommend(opts) {
    const { items, profile: P, level, kind = 'int' } = opts;
    const def = opts.defense ?? 0.35;
    const wanted = opts.slots || Object.keys(items.slots).filter(id => items.slots[id].group === 'armour');
    const out = [];
    for (const slot of wanted) {
      const info = items.slots[slot];
      if (!info) continue;
      const picked = { p: [], s: [] };
      for (const group of info.mods) {
        const tiers = group.tiers.filter(t => t.lvl <= level && (!info.armour || t.on.includes(kind)));
        if (!tiers.length) continue;
        const best = tiers[tiers.length - 1];
        const [score, rule] = modScore(best.st || best.text, P, def);   // st: Time-Lost'ta 'Small/Notable ... also grant' önekinin yalın hali
        if (score <= (info.group === 'jewel' ? 0.3 : 0.05)) continue;   // mücevherde havuz geniş: ilgisiz (çok düşük puanlı) mod önermektense az öner
        picked[group.k].push({ group: group.g, text: best.text, lvl: best.lvl, score: +score.toFixed(2), rule, trade: best.trade,
          tierMin: rangeCount(best.text) === 1 ? Math.floor(low(best.text) * 0.7) : null });
      }
      // Aynı cümleyi veren iki grup (ör. yerel ve genel enerji kalkanı) tek satır olsun: en yüksek puanlı kalır.
      const top = list => {
        const seen = new Set();
        return list.sort((a, b) => b.score - a.score).filter(m => { const k = m.text.replace(/[\d().\-+%\s]/g, ''); return !seen.has(k) && seen.add(k); }).slice(0, info.cap || 3);   // cap: nadir mücevherde 2 ön ek + 2 son ek
      };
      out.push({ slot, name: info.name, cat: info.cat, group: info.group, type: info.type, prefixes: top(picked.p), suffixes: top(picked.s) });
    }
    return out;
  }

  /* Ana skill gem'inin silah alanından ("Bow", "One Hand Sword, Two Hand Sword"…) aranacak silah slotu.
     Büyülerde alan boştur: asa (wand). "Any Martial Weapon" gibi belirsiz alanlarda tek el kılıç varsayılır (menüden değiştirilir). */
  const WEAPON_WORDS = [[/crossbow/i, 'w_crossbow'], [/bow/i, 'w_bow'], [/spear/i, 'w_spear'], [/quarterstaff/i, 'w_warstaff'], [/dagger/i, 'w_dagger'],
    [/talisman/i, 'w_talisman'], [/flail/i, 'w_flail'], [/claw/i, 'w_claw'], [/mace/i, 'w_mace1'], [/axe/i, 'w_axe1'], [/sword/i, 'w_sword1']];
  function weaponFor(text) {
    const t = String(text || '');
    for (const [re, id] of WEAPON_WORDS) if (re.test(t)) return id;
    return /martial/i.test(t) ? 'w_sword1' : 'w_wand';
  }
  /* Yan el: yay -> ok kılıfı; wand ve sceptre -> odak; diğer tek el silahlar -> kalkan; çift el silahlarda yan el yok. */
  function offhandFor(weaponSlot) {
    if (weaponSlot === 'w_bow') return 'o_quiver';
    if (weaponSlot === 'w_wand' || weaponSlot === 'w_sceptre') return 'o_focus';
    return ['w_spear', 'w_sword1', 'w_axe1', 'w_mace1', 'w_dagger', 'w_claw', 'w_flail'].includes(weaponSlot) ? 'o_shield' : null;
  }

  /* pathofexile.com/trade2 arama adresi: slot kategorisi + önerilen modlardan en az `need` tanesi (alt değerleriyle).
     range = { from, to }: adımın seviye aralığı, "gereken seviye" filtresi olarak eklenir. */
  function tradeUrl(rec, league, need, range) {
    const filters = [...rec.prefixes, ...rec.suffixes].filter(m => m.trade.length).map(m => {
      const f = { id: m.trade[0], disabled: false };
      if (m.tierMin != null) f.value = { min: m.tierMin };
      return f;
    });
    const query = { status: { option: 'online' }, stats: [{ type: 'count', value: { min: Math.min(need ?? 3, filters.length) }, filters }] };
    const group = {};
    if (rec.cat) group.type_filters = { filters: { category: { option: rec.cat } } };
    if (rec.type) query.type = rec.type;   // mücevher: taban adı (Ruby, Time-Lost Diamond…)
    // mücevherlerde gereken seviye filtresi yok
    if (range && range.to >= range.from && rec.group !== 'jewel') group.req_filters = { filters: { lvl: { min: Math.max(1, range.from), max: range.to } } };
    if (Object.keys(group).length) query.filters = group;
    const q = JSON.stringify({ query, sort: { price: 'asc' } });
    return `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(league || 'Standard')}?q=${encodeURIComponent(q)}`;
  }

  /* Unique mücevher için ticaret adresi: ad + taban. */
  function uniqueUrl(name, base, league) {
    const q = JSON.stringify({ query: { status: { option: 'online' }, name, type: base }, sort: { price: 'asc' } });
    return `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(league || 'Standard')}?q=${encodeURIComponent(q)}`;
  }

  /* İçe aktarılan karakterin eşyası (pob.js parseItem) -> tradeUrl() için { cat, group, prefixes, suffixes, unmatched }.
     Mod satırı, sayıları '#' yapılmış haliyle items.json'daki mod metinleriyle eşlenir; eşleşmeyenler sayılır. */
  const SLOT_IDS = { Helmet: 'helmet', 'Body Armour': 'body', Gloves: 'gloves', Boots: 'boots', Belt: 'belt', 'Ring 1': 'ring', 'Ring 2': 'ring', Amulet: 'amulet' };
  const HAND_WORDS = [[/quiver/i, 'o_quiver'], [/focus/i, 'o_focus'], [/shield|buckler|targe/i, 'o_shield'], [/crossbow/i, 'w_crossbow'], [/bow\b/i, 'w_bow'],
    [/quarterstaff/i, 'w_warstaff'], [/spear/i, 'w_spear'], [/wand/i, 'w_wand'], [/sceptre/i, 'w_sceptre'], [/staff/i, 'w_staff'], [/talisman/i, 'w_talisman']];
  const template = text => text.replace(/\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)|\d+(?:\.\d+)?/g, '#').toLowerCase();
  function matchItem(data, item) {
    let id = SLOT_IDS[item.slot];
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
      matched.push({ trade, tierMin: numbers.length === 1 ? Math.floor(+numbers[0] * 0.8) : null });
    }
    return { cat: info?.cat, group: info?.group, type: info?.group === 'jewel' ? info.type : undefined, prefixes: matched, suffixes: [], unmatched };
  }

  globalThis.Items = { matchItem, recommend, tradeUrl, uniqueUrl, modScore, weaponFor, offhandFor };
  if (typeof module !== 'undefined') module.exports = globalThis.Items;
})();
