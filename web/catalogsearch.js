/* Eşyalar sayfasının gelişmiş araması (arayüzsüz; tests/catalogsearch.test.js): mod satırlarından "özellik" listesi çıkarır
   ("+(40-60) to maximum Life" -> "# to maximum Life", değer 60) ve şartlara göre eşya eler. */
(() => {
  const NUMBER = /([+-])?(\(\s*-?\d+(?:\.\d+)?\s*-\s*-?\d+(?:\.\d+)?\s*\)|\d+(?:\.\d+)?)/g;

  const key = line => String(line).replace(NUMBER, '#');
  // Satırın değeri: her sayının (aralıkta) en yükseği, birden çok sayıda ortalaması; "-" ile başlayan eksidir. Sayısız satırda null.
  function value(line) {
    const found = [...String(line).matchAll(NUMBER)].map(m => {
      const numbers = m[2].match(/\d+(?:\.\d+)?/g).map(Number);
      return (m[1] === '-' ? -1 : 1) * Math.max(...numbers);
    });
    return found.length ? found.reduce((a, b) => a + b, 0) / found.length : null;
  }

  // "Tüm element dirençleri" satırı ateş, soğuk ve yıldırım direnci de sayılır.
  const ALL_RES = '#% to all Elemental Resistances';
  const ELEMENTS = ['Fire', 'Cold', 'Lightning'].map(e => `#% to ${e} Resistance`);
  const keys = line => (key(line) === ALL_RES ? [ALL_RES, ...ELEMENTS] : [key(line)]);

  // Eşyanın özellikleri: Map(özellik -> değer). Aynı özellik iki satırdaysa toplanır.
  function stats(lines) {
    const out = new Map();
    for (const line of lines) {
      const v = value(line);
      for (const k of keys(line)) out.set(k, v === null ? null : (out.get(k) || 0) + v);
    }
    return out;
  }

  // Listedeki bütün özellikler, en sık geçen başta: [{ key, line (örnek satır), tr, count, positive }]
  function catalog(items) {
    const all = new Map();
    for (const item of items) item.lines.forEach((line, i) => {
      const k = key(line), e = all.get(k) || { key: k, line, tr: item.tr?.[i] || '', count: 0, positive: false };
      e.count++;
      e.positive ||= (value(line) ?? 1) > 0;
      all.set(k, e);
    });
    return [...all.values()].sort((a, b) => b.count - a.count || a.key.localeCompare(b.key));
  }

  // Şart: { key, min (boş olabilir), not, positive }. min yoksa artı değer aranır (eksi direnç "direnç veriyor" sayılmaz).
  function has(owned, c) {
    if (!owned.has(c.key)) return false;
    const v = owned.get(c.key);
    if (v === null) return true;
    return c.min === null || c.min === undefined ? !c.positive || v > 0 : v >= c.min;
  }

  // any: istenen şartlardan biri yeter; "olmasın" şartları her zaman uygulanır.
  function matches(owned, conditions, any) {
    const wanted = conditions.filter(c => !c.not);
    if (conditions.some(c => c.not && has(owned, c))) return false;
    return !wanted.length || (any ? wanted.some(c => has(owned, c)) : wanted.every(c => has(owned, c)));
  }

  const api = { key, keys, value, stats, catalog, matches };
  if (typeof module !== 'undefined') module.exports = api; else window.CatalogSearch = api;
})();
