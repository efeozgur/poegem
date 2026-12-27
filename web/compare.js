/* Eşya karşılaştır'ın arayüzsüz mantığı (tests/compare.test.js): oyunda Ctrl+C ile kopyalanan eşya metnini okur ve iki eşyayı
   yalnız kendi değerleriyle kıyaslar (karaktere, build'e bakılmaz): silah hasarı, savunma ve mod satırları. */
(() => {
  const NUMBER = /[+-]?\d+(?:\.\d+)?/g;
  const average = list => (list.length ? list.reduce((a, b) => a + b, 0) / list.length : 0);
  const THRESHOLD = 0.03;      // silahta bundan küçük DPS farkı "aynı" sayılır

  // "24-43 (cold), 1-268 (lightning)" -> aralıkların ortalamalarının toplamı
  const damage = text => [...String(text).matchAll(/(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)/g)].reduce((sum, m) => sum + (Number(m[1]) + Number(m[2])) / 2, 0);

  function parse(text) {
    const lines = String(text).split(/\r?\n/).map(l => l.trim()).filter(Boolean);
    const itemClass = (lines.find(l => l.startsWith('Item Class:')) || '').slice(11).trim();
    const at = lines.findIndex(l => l.startsWith('Rarity:'));
    if (at < 0) return null;
    const rarity = lines[at].slice(7).trim().toUpperCase();
    const named = rarity === 'RARE' || rarity === 'UNIQUE';
    const name = lines[at + 1] || '', base = named && lines[at + 2] !== '--------' ? lines[at + 2] || '' : '';
    const needs = lines.find(l => /^Requires:? /.test(l)) || '';
    const need = pattern => Number((needs.match(pattern) || [])[1]) || 0;

    // Özellik satırları (hasar, zırh...): "Item Level"dan önce.
    const start = lines.findIndex(l => l.startsWith('Item Level:'));
    const props = {}, hit = {};      // hit: vuruş başına ortalama düz hasar, türe göre (Build keşfi kullanır)
    let phys = 0, other = 0;
    for (const line of lines.slice(at, start < 0 ? lines.length : start)) {
      const m = line.match(/^([A-Za-z ]+):\s*(.+?)(?: \(augmented\))?$/);
      if (!m) continue;
      const [, key, value] = m, first = Number((value.match(/\d+(?:\.\d+)?/) || [])[0]) || 0;
      if (key === 'Physical Damage') hit.Physical = phys = damage(value);
      else if (/^(Elemental|Fire|Cold|Lightning|Chaos) Damage$/.test(key)) {
        other += damage(value);
        if (key !== 'Elemental Damage') hit[key.split(' ')[0]] = damage(value);
        else for (const [, range, kind] of value.matchAll(/([\d.]+-[\d.]+)[^,]*?\((fire|cold|lightning)\)/g)) hit[kind[0].toUpperCase() + kind.slice(1)] = damage(range);
      }
      else if (key === 'Attacks per Second') props.aps = first;
      else if (key === 'Critical Hit Chance') props.crit = first;
      else if (key === 'Armour') props.armour = first;
      else if (key === 'Evasion Rating' || key === 'Evasion') props.evasion = first;
      else if (key === 'Energy Shield') props.es = first;
      else if (key === 'Block chance' || key === 'Block Chance') props.block = first;
      else if (key === 'Spirit') props.spirit = first;
    }
    if (props.aps && (phys || other)) {
      if (phys) props.pdps = phys * props.aps;
      if (other) props.edps = other * props.aps;
      props.dps = (phys + other) * props.aps;
    }

    const mods = (start < 0 ? [] : lines.slice(start + 1))
      .filter(l => l !== '--------' && !/^(\{|Grants Skill:|Note:|Corrupted$|Mirrored$|Unidentified$|Place into|Right click)/.test(l))
      .map(l => l.replace(/\((?:implicit|rune|enchant|crafted|desecrated|fractured)\)/g, '').replace(/\s+— Unscalable Value$/, '')
        .replace(/(\d)\(-?[\d.]+(?:--?[\d.]+)?\)/g, '$1').trim())
      .filter(Boolean);
    // Kritik dahil DPS: ortalama vuruş = 1 + kritik şansı x kritik hasar bonusu (PoE2'de taban %100).
    if (props.dps) {
      // Düz "+N% to Critical Damage Bonus" tabana (%100) eklenir, "increased/reduced" bunun toplamını çarpar.
      let flat = 0, inc = 0;
      for (const l of mods) {
        let m = l.match(/^\+(\d+(?:\.\d+)?)% to Critical Damage Bonus/i);
        if (m) { flat += Number(m[1]); continue; }
        m = l.match(/^(\d+(?:\.\d+)?)% (increased|reduced) Critical Damage Bonus/i);
        if (m) inc += (/reduced/i.test(m[2]) ? -1 : 1) * Number(m[1]);
      }
      props.cdps = props.dps * (1 + Math.min(props.crit || 0, 100) / 100 * Math.max((100 + flat) / 100 * (1 + inc / 100), 0));
    }
    const grants = lines.filter(l => l.startsWith('Grants Skill:')).map(l => l.replace(/\((?:implicit|rune|enchant)\)/g, '').trim());
    // Eşyanın kendi bilgileri (Eşya danışmanı kullanır): seviye, kalite, soket, bozulma, tanımlanmamış; yoksa 0 / false.
    const value1 = head => Number((lines.find(l => l.startsWith(head)) || '').match(/\d+/)?.[0]) || 0;
    const about = { ilvl: value1('Item Level:'), quality: value1('Quality:'), sockets: ((lines.find(l => l.startsWith('Sockets:')) || '').slice(8).match(/[A-Z]/g) || []).length, corrupted: lines.includes('Corrupted'), mirrored: lines.includes('Mirrored'), unidentified: lines.includes('Unidentified') };
    return { ...about, hit, grants, itemClass, rarity, name, base, level: need(/Level (\d+)/), str: need(/(\d+) Str/), dex: need(/(\d+) Dex/), int: need(/(\d+) Int/), props, mods };
  }

  // Sayıları dışında aynı satır aynı mod'dur; değeri satırdaki sayıların ortalaması ("Adds 1 to 268" = 134,5).
  // "reduced/less/slower" satırlarında sayı pozitif yazılır ama etkisi tersidir: anahtar "increased/more/faster" ile birleşir
  // (artı ve eksi birbirini götürür), değer eksi alınır. Yüksek olması kötü olan stat'larda (maliyet, gereksinim, alınan hasar) yön yine ters çevrilir.
  const LESS = /\b(reduced|less|slower)\b/i;
  const WORSE_WHEN_HIGHER = /\bcosts?\b(?! efficiency)|requirements?|\btaken\b|\bdelay|charges used|cooldown(?! recovery)/i;
  const key = line => String(line).replace(NUMBER, '#').replace(/\breduced\b/i, 'increased').replace(/\bless\b/i, 'more').replace(/\bslower\b/i, 'faster');
  const sign = line => (LESS.test(line) ? -1 : 1) * (WORSE_WHEN_HIGHER.test(line) ? -1 : 1);
  const value = line => average((String(line).match(NUMBER) || []).map(Number)) * sign(line);
  function totals(mods) {
    const out = new Map();
    for (const line of mods) out.set(key(line), (out.get(key(line)) || 0) + value(line));
    return out;
  }

  // Mod satırlarını öteki eşyayla karşılaştırır: her satır için { dir: 'up'|'down'|'same', only }.
  // Ötekinde olmayan satır artı sayılır (eksi değerliyse eksi).
  function marks(mine, other) {
    const there = totals(other);
    return mine.map(line => {
      const only = !there.has(key(line)), diff = only ? (value(line) < 0 ? -1 : 1) : value(line) - there.get(key(line));
      return { dir: diff > 0 ? 'up' : diff < 0 ? 'down' : 'same', only };
    });
  }

  // "+X% to Fire/Cold/Lightning (and ...) Resistance(s)" toplamı; "all Elemental Resistances" üç kez sayılır.
  function resistance(mods) {
    let sum = 0;
    for (const line of mods) {
      const m = line.match(/^\+?(-?\d+)% to (.+?) Resistances?$/i);
      if (!m) continue;
      sum += Number(m[1]) * (/all Elemental/i.test(m[2]) ? 3 : (m[2].match(/Fire|Cold|Lightning/gi) || []).length);
    }
    return sum;
  }

  const PROPS = ['dps', 'cdps', 'pdps', 'edps', 'aps', 'crit', 'armour', 'evasion', 'es', 'block', 'spirit'];

  // İki eşyanın satırları: props [{ key, values }], mods [{ text (etiket için örnek satır), values }] ve hüküm.
  function compare(a, b) {
    const props = PROPS.map(k => ({ key: k, values: [a.props[k] || 0, b.props[k] || 0] })).filter(r => r.values[0] || r.values[1]);
    const res = [resistance(a.mods), resistance(b.mods)];
    if (res[0] || res[1]) props.push({ key: 'res', values: res });
    const mine = totals(a.mods), theirs = totals(b.mods), sample = new Map();
    for (const line of [...a.mods, ...b.mods]) if (!sample.has(key(line)) && line.match(NUMBER)) sample.set(key(line), line);
    const mods = [...sample].map(([k, text]) => ({ text, values: [mine.get(k) || 0, theirs.get(k) || 0] }));
    const all = [...props, ...mods];
    const ahead = [0, 1].map(i => all.filter(r => r.values[i] > r.values[1 - i]).length);
    // Hüküm yalnız silahta, kritik dahil DPS'ten.
    const dps = a.props.cdps && b.props.cdps ? b.props.cdps / a.props.cdps - 1 : null;
    // Silah dışında hüküm verilmez: değerlerin ağırlığı build'e göre değişir, sayı saymak yanıltır (farklar ▲ ▼ ile gösterilir).
    const by = dps === null ? 'none' : 'dps';
    const lead = by === 'dps' && Math.abs(dps) > THRESHOLD ? Math.sign(dps) : 0;
    return { props, mods, ahead, by, dps, winner: lead > 0 ? 1 : lead < 0 ? 0 : -1 };
  }

  // Aynı türden mi: aynı "Item Class"; silahlar kendi aralarında kıyaslanabilir.
  const OTHER = ['Helmets', 'Body Armours', 'Gloves', 'Boots', 'Amulets', 'Rings', 'Belts', 'Shields', 'Bucklers', 'Foci', 'Quivers', 'Jewels', 'Charms', 'Life Flasks', 'Mana Flasks'];
  const comparable = (a, b) => a.itemClass === b.itemClass || (!!a.props.dps && !!b.props.dps && !OTHER.includes(a.itemClass) && !OTHER.includes(b.itemClass));

  const api = { parse, marks, compare, comparable, resistance };
  if (typeof module !== 'undefined') module.exports = api; else window.Compare = api;
})();
