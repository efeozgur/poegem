/* Gem'in sınıfa uygunluğu (saf kurallar; test: tests/classfit.test.js). Gem'ler PoE2'de sınıfa kilitli değildir: burada yalnızca
   nitelik şartının sınıfın ana niteliğiyle ne kadar kolay karşılandığı söylenir, oynanma oranı değil. */
(() => {
  const CLASSES = ['Witch', 'Ranger', 'Duelist', 'Shadow', 'Warrior', 'Sorceress', 'Huntress', 'Mercenary', 'Monk', 'Druid'];
  // Sınıfın başlangıç nitelikleri (GGG pasif ağaç dışa aktarımındaki base_str/dex/int; en yüksek olan/olanlar ana nitelik).
  const ATTRS = { Witch: ['Int'], Ranger: ['Dex'], Duelist: ['Str', 'Dex'], Shadow: ['Dex', 'Int'], Warrior: ['Str'], Sorceress: ['Int'],
    Huntress: ['Dex'], Mercenary: ['Str', 'Dex'], Monk: ['Dex', 'Int'], Druid: ['Str', 'Int'] };
  const FULL = { Str: 'Strength', Dex: 'Dexterity', Int: 'Intelligence' };

  // 0 = nitelik istemiyor, 1 = zor, 2 = kısmen, 3 = kolay. req: gem verisindeki { Strength, Dexterity, Intelligence } ağırlıkları.
  function fit(req, cls) {
    const need = Object.keys(FULL).filter(a => req?.[FULL[a]] > 0);
    if (!need.length) return 0;
    const hit = need.filter(a => ATTRS[cls].includes(a)).length;
    return hit === need.length ? 3 : hit ? 2 : 1;
  }

  // Tasarım ipucu: oyunun ikon dosyası adındaki sınıf öneki (BruteBoneshatter = Warrior). Resmi bilgi değildir.
  const PREFIX = { Brute: 'Warrior', Merc: 'Mercenary', ...Object.fromEntries(CLASSES.map(c => [c, c])) };
  function designed(icon) {
    const head = /^[A-Z][a-z]+/.exec(String(icon || '').split('/').pop())?.[0];
    return Object.hasOwn(PREFIX, head) ? PREFIX[head] : null;
  }

  // Süzgeç modu: 'easy' (kolay ya da şartsız), 'part' (kısmen olanlar da), 'made' (yalnız tasarım ipucu).
  function matches(gem, cls, mode) {
    if (mode === 'made') return designed(gem.icon) === cls;
    const f = fit(gem.req, cls);
    return f === 0 || f === 3 || (mode === 'part' && f === 2);
  }

  const api = { CLASSES, ATTRS, fit, designed, matches };
  if (typeof module !== 'undefined') module.exports = api; else window.ClassFit = api;
})();
