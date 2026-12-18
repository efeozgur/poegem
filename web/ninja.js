/* poe.ninja'da build arama bağlantısı üretici (/build kod ekranı). poe.ninja'dan veri ÇEKİLMEZ: seçilen filtreler poe.ninja'nın kendi
   adres parametrelerine çevrilir ve bağlantı kullanıcının tarayıcısında yeni sekmede açılır.
   Parametre adları poe.ninja/poe2/builds sayfasında gerçek tıklamayla doğrulandı: class, name, skills (ana + spirit skill),
   traits, keypassives, anointed, items, squireitems, weaponmode, linkedgems-<skill>, itembasetypes-<slot>, itemmods-<slot>,
   min-level, max-level, min-life, min-energyshield, min-ehp. DOĞRULANMADI (aynı kalıpla tahmin): max-life, max-energyshield,
   max-ehp, min-dps, max-dps ve linkedgems içinde birden çok gem (virgülle). */
(() => {
  const slug = text => String(text).toLowerCase().replace(/[^a-z0-9]+/g, '');
  // Değerde boşluk "+" olur ("Rare+Bow"), anahtarda "%20" ("linkedgems-Herald%20of%20Ice"): poe.ninja'nın kendi adreslerindeki biçim.
  const value = text => encodeURIComponent(text).replace(/%20/g, '+');
  const key = text => encodeURIComponent(text);

  // "HC Conquerors of Wraeclast" -> conquerorsofwraeclasthc (poe.ninja'da ek sona gelir).
  function league(text) {
    let t = String(text || '').trim(), suffix = '';
    const m = /^((?:hc|ssf)(?:\s+(?:hc|ssf))?)\s+(.+)$/i.exec(t);
    if (m) { suffix = slug(m[1]); t = m[2]; }
    return (slug(t) + suffix) || 'standard';
  }

  // Aralık alanları: [filtre anahtarı, parametre adı]. Sıra adreste de böyledir.
  const RANGES = [['levelMin', 'min-level'], ['levelMax', 'max-level'], ['lifeMin', 'min-life'], ['lifeMax', 'max-life'],
    ['esMin', 'min-energyshield'], ['esMax', 'max-energyshield'], ['ehpMin', 'min-ehp'], ['ehpMax', 'max-ehp'], ['dpsMin', 'min-dps'], ['dpsMax', 'max-dps']];
  // Çok değerli alanlar: [filtre anahtarı, parametre adı]; değerler virgülle birleşir (poe.ninja `skills=A%2CB`).
  const LISTS = [['skills', 'skills'], ['traits', 'traits'], ['passives', 'keypassives'], ['anointed', 'anointed'], ['items', 'items'], ['squire', 'squireitems']];

  const clean = list => [...new Set((list || []).map(s => String(s).trim()).filter(Boolean))];

  // f: { league, cls, name, skills[], traits[], passives[], anointed[], items[], squire[], weaponmode, linked: {skill: [gem]},
  //      baseSlot, bases[], mods[], levelMin ... }
  function url(f = {}) {
    const q = [];
    const add = (k, v) => q.push(`${key(k)}=${value(v)}`);
    if (f.cls) add('class', f.cls);
    if (f.name && f.name.trim()) add('name', f.name.trim());
    for (const [field, param] of LISTS) { const v = clean(f[field]); if (v.length) add(param, v.join(',')); }
    if (f.weaponmode && f.weaponmode.trim()) add('weaponmode', f.weaponmode.trim());
    const skills = new Set(clean(f.skills));
    for (const [skill, gems] of Object.entries(f.linked || {})) {
      const v = clean(gems);
      if (v.length && skills.has(skill)) add(`linkedgems-${skill}`, v.join(','));
    }
    const slot = f.baseSlot || 'Weapon';
    if (clean(f.bases).length) add(`itembasetypes-${slot}`, clean(f.bases).join(','));
    if (clean(f.mods).length) add(`itemmods-${slot}`, clean(f.mods).join(','));
    for (const [field, param] of RANGES) {
      const n = Number(f[field]);
      if (f[field] !== '' && f[field] != null && Number.isFinite(n) && n >= 0) add(param, String(Math.round(n)));
    }
    return `https://poe.ninja/poe2/builds/${league(f.league)}` + (q.length ? '?' + q.join('&') : '');
  }

  // Hangi filtrelerin seçili olduğunu sayar (düğmede "(3)" göstermek için).
  function count(f = {}) {
    let n = (f.cls ? 1 : 0) + (f.name?.trim() ? 1 : 0) + (f.weaponmode?.trim() ? 1 : 0);
    for (const [field] of LISTS) n += clean(f[field]).length;
    n += clean(f.bases).length + clean(f.mods).length;
    for (const [field] of RANGES) if (f[field] !== '' && f[field] != null && Number.isFinite(Number(f[field]))) n++;
    for (const [skill, gems] of Object.entries(f.linked || {})) if (clean(f.skills).includes(skill)) n += clean(gems).length;
    return n;
  }

  const api = { url, count, league, slug, RANGES, LISTS };
  if (typeof module !== 'undefined') module.exports = api; else window.Ninja = api;
})();
