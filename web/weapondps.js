/* Silah DPS hesabı (arayüzsüz; testi tests/weapondps.test.js). Girilen sayılar oyundaki tooltip'in SON değerleridir: quality, rune, flat ve
   increased damage zaten içindedir, burada yeniden uygulanmaz; bilinmeyen alanlar yok sayılır. Tarayıcıda window.WeaponDps, Node'da module.exports. */
(() => {
  const TYPES = ['physical', 'cold', 'fire', 'lightning'];
  const DEFAULTS = { physicalMin: 0, physicalMax: 0, coldMin: 0, coldMax: 0, fireMin: 0, fireMax: 0, lightningMin: 0, lightningMax: 0,
    attacksPerSecond: 1, skillDamageEffectiveness: 100, criticalChance: 0, criticalHitMultiplier: 2 };
  const FIELDS = Object.keys(DEFAULTS);
  const BRUTALITY_ELEMENTAL = 0.5;          // yalnız elemental azalma; ekstra fiziksel hasar bilerek hesaplanmaz

  // Boş = 0, virgül de nokta da ondalık ayırıcıdır. Sayı değilse, negatifse ya da kritik şansı 100'ü aşıyorsa null.
  function parse(raw, field) {
    const text = String(raw ?? '').trim().replace(',', '.');
    if (!text) return 0;
    if (!/^\+?(\d+\.?\d*|\.\d+)$/.test(text)) return null;
    const value = Number(text);
    return field === 'criticalChance' && value > 100 ? null : value;
  }

  // { values, bad }: bad = geçersiz alan adları
  function read(raw) {
    const values = {}, bad = [];
    for (const field of FIELDS) {
      const value = parse(raw?.[field], field);
      if (value === null) bad.push(field); else values[field] = value;
    }
    return { values, bad };
  }

  function calculate(raw, { brutality = false } = {}) {
    const { values: v, bad } = read(raw);
    if (bad.length) throw new RangeError('invalid: ' + bad.join(', '));
    const average = {}, dps = {};
    for (const type of TYPES) {
      average[type] = (v[type + 'Min'] + v[type + 'Max']) / 2 * (brutality && type !== 'physical' ? BRUTALITY_ELEMENTAL : 1);
      dps[type] = average[type] * v.attacksPerSecond;
    }
    const averageElemental = average.cold + average.fire + average.lightning;
    const rawHit = average.physical + averageElemental, rawDps = rawHit * v.attacksPerSecond;
    const skillMultiplier = v.skillDamageEffectiveness / 100, critChance = v.criticalChance / 100;
    const expectedCritMultiplier = (1 - critChance) * 1 + critChance * v.criticalHitMultiplier;
    const skillAdjustedDps = rawDps * skillMultiplier;
    return { averagePhysical: average.physical, averageCold: average.cold, averageFire: average.fire, averageLightning: average.lightning, averageElemental,
      physicalDps: dps.physical, coldDps: dps.cold, fireDps: dps.fire, lightningDps: dps.lightning, rawHit, rawDps,
      skillAdjustedHit: rawHit * skillMultiplier, skillAdjustedDps, expectedCritMultiplier, criticalAdjustedDps: skillAdjustedDps * expectedCritMultiplier };
  }

  // { winner: 'a' | 'b' | null, percent }: percent zayıf olana göre fark; zayıf olan 0 ise yüzde yoktur (null).
  function compare(a, b) {
    if (Math.abs(a - b) <= 1e-9 * Math.max(a, b)) return { winner: null, percent: 0 };
    const low = Math.min(a, b);
    return { winner: a > b ? 'a' : 'b', percent: low > 0 ? (Math.max(a, b) / low - 1) * 100 : null };
  }

  /* Oyunda Ctrl+C ile kopyalanan silah metni -> { name, base, values, chaos, untyped } ya da null (silah hasarı yoksa).
     Yalnız özellik satırlarındaki son sayılar okunur; "Adds ..." ve "increased Physical" satırları yeniden eklenmez.
     Kritik çarpanı: taban 2.00 + silahın kendi "Critical Damage Bonus" satırları (compare.js ile aynı kural). */
  function fromText(text) {
    const lines = String(text ?? '').split(/\r?\n/).map(l => l.trim().replace(/[–—]/g, '-').replace(/(\d),(?=\d{3}(?!\d))/g, '$1')).filter(Boolean);
    const values = { ...DEFAULTS }, out = { name: '', base: '', values, chaos: false, untyped: false };
    const at = lines.findIndex(l => l.startsWith('Rarity:')), cut = lines.findIndex(l => l.startsWith('Item Level:'));
    if (at >= 0) {
      const named = /Rare|Unique/i.test(lines[at]), next = lines[at + 2] || '';
      out.name = lines[at + 1] || '';
      if (named && next && !/^-+$/.test(next)) out.base = next;
    }
    const ranges = value => [...value.matchAll(/(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)([^\d]*)/g)].map(m => ({ min: Number(m[1]), max: Number(m[2]), type: (m[3].match(/fire|cold|lightning|chaos/i) || [''])[0].toLowerCase() }));
    const add = (type, r) => { values[type + 'Min'] += r.min; values[type + 'Max'] += r.max; };
    const adds = [...new Set(lines.map(l => (l.match(/^Adds .+ to .+ (Fire|Cold|Lightning) Damage/i) || [])[1]?.toLowerCase()).filter(Boolean))];
    let found = false;
    for (const line of lines.slice(0, cut < 0 ? lines.length : cut)) {
      const m = line.match(/^([A-Za-z ]+):\s*(.+)$/);
      if (!m) continue;
      const [, key, value] = m, first = Number((value.match(/\d+(?:\.\d+)?/) || [0])[0]), kind = (key.match(/^(Physical|Elemental|Fire|Cold|Lightning|Chaos) Damage$/i) || [])[1]?.toLowerCase();
      if (kind) for (const r of ranges(value)) {
        const type = kind === 'elemental' ? r.type || (adds.length === 1 ? adds[0] : '') : kind;
        if (type === 'chaos') out.chaos = true; else if (type) { add(type, r); found = true; } else out.untyped = true;
      }
      else if (/^Attacks per Second$/i.test(key)) values.attacksPerSecond = first;
      else if (/^Critical (Hit|Strike) Chance$/i.test(key)) values.criticalChance = Math.min(first, 100);
    }
    if (!found) return null;
    let flat = 0, inc = 0;
    for (const line of cut < 0 ? lines : lines.slice(cut + 1)) {
      const m = line.replace(/(\d)\(-?[\d.]+(?:-[\d.]+)?\)/g, '$1').match(/^(\+)?(\d+(?:\.\d+)?)% (to|increased|reduced) Critical Damage Bonus/i);
      if (m) m[3].toLowerCase() === 'to' ? flat += Number(m[2]) : inc += Number(m[2]) * (/reduced/i.test(m[3]) ? -1 : 1);
    }
    values.criticalHitMultiplier = 1 + Math.max((1 + flat / 100) * (1 + inc / 100), 0);
    return out;
  }

  const EXAMPLE = { ...DEFAULTS, physicalMin: 92, physicalMax: 177, coldMin: 31, coldMax: 56, attacksPerSecond: 1.9, criticalChance: 15 };
  const api = { FIELDS, DEFAULTS, EXAMPLE, parse, read, calculate, compare, fromText };
  if (typeof module !== 'undefined') module.exports = api; else window.WeaponDps = api;
})();
