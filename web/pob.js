/* Path of Building 2 kodu okuma (ağaç sayfasındaki "Kod yükle" ve /build'deki "Hazır bir karakterden başla").
   PoB2'nin "Generate" kodu: zlib ile sıkıştırılmış XML'in base64'ü (+ ve / yerine - ve _). İçinden kullandıklarımız:
     <Build className ascendClassName level mainSocketGroup>, <Tree activeSpec><Spec nodes><WeaponSet2 nodes><Sockets><Overrides>,
     <Skills activeSkillSet><SkillSet id><Skill enabled source><Gem nameSpec gemId variantId level enabled>,
     <Items activeItemSet><Item id>metin</Item><ItemSet id><Slot name itemId>.
   Bir <Skill> grubu bir aktif gem ve support'larıdır; ilk aktif gem support'ları alır.
   parseItem() tarayıcısız çalışır (tests/pob.test.js). Kod yalnız tarayıcıda açılır, hiçbir yere gönderilmez.
   Kod güvenilmeyen girdidir: uzunluk ve açılmış boyut sınırlıdır (sıkıştırma bombası), DOCTYPE / ENTITY reddedilir.
   read(..., { detail: true }) Build Çözümleyici için ek alanları (`detail`) da verir; diğer sayfalar onu istemez. */
(() => {
  const MAX_CODE = 600000, MAX_XML = 6000000;
  const isCode = text => {
    try { return atob(text.slice(0, 4).replace(/-/g, '+').replace(/_/g, '/')).charCodeAt(0) === 0x78; } catch { return false; }
  };

  async function inflate(text) {
    if (typeof DecompressionStream === 'undefined') throw new Error('tarayıcı');
    if (text.length > MAX_CODE) throw new Error('büyük');
    const bytes = Uint8Array.from(atob(text.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
    const reader = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate')).getReader(), parts = [];
    let size = 0;
    for (let row = await reader.read(); !row.done; row = await reader.read()) {
      size += row.value.length;
      if (size > MAX_XML) { reader.cancel().catch(() => {}); throw new Error('büyük'); }
      parts.push(row.value);
    }
    return new Blob(parts).text();
  }

  /* Eşya metnindeki "(10-20)% ... {range:0.5}" değerini PoB'un sakladığı orana göre tek sayıya indirir (itemLib.applyRange'in yuvarlaması dahil:
     satırdaki sayılar kaç basamaklıysa sonuç da o kadar). Oran yoksa aralık olduğu gibi kalır: bilinmeyen değer uydurulmaz. */
  function rolled(body, range) {
    if (range === undefined) return body;
    const ranges = String(range).split(',').map(Number);
    let at = 0;
    return body.replace(/([+-]?)\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)/g, (all, sign, low, high) => {
      const part = ranges.length > 1 ? ranges[at++] : ranges[0];
      if (!Number.isFinite(part)) return all;
      const digits = Math.max(...[low, high].map(n => (n.split('.')[1] || '').length)), value = +low + part * (high - low);
      const shown = +((Math.floor(value * 10 ** digits + 0.5)) / 10 ** digits).toFixed(digits) * (sign === '-' ? -1 : 1);
      return (sign === '+' && shown > 0 ? '+' : '') + shown;
    });
  }

  // Eşya metni -> { rarity, name, base, ilvl, req, quality, runes, implicits: [{ text, tags }], mods: [...], corrupted }
  function parseItem(text) {
    const lines = String(text).split('\n').map(l => l.trim()).filter(Boolean);
    const rarity = (lines[0]?.match(/^Rarity:\s*(\w+)/i) || [])[1]?.toUpperCase();
    if (!rarity) return null;
    const named = rarity === 'RARE' || rarity === 'UNIQUE';
    const item = { rarity, name: lines[1] || '', base: named ? lines[2] || '' : '', ilvl: 0, req: 0, quality: 0, runes: [], implicits: [], mods: [], bonded: [], corrupted: false };
    let implicits = -1;
    const versions = [];
    let version = '';
    const chosen = new Set();                     // unique'lerde birden çok sürüm olur: yalnız seçili sürümün satırları okunur
    for (const line of lines.slice(named ? 3 : 2)) {
      if (implicits < 0) {
        const head = line.match(/^([A-Za-z ]+):\s*(.*)$/);
        if (!head) continue;
        const [, key, value] = head;
        if (key === 'Implicits') implicits = +value || 0;
        else if (key === 'Item Level') item.ilvl = +value || 0;
        else if (key === 'LevelReq') item.req = +value || 0;
        else if (key === 'Quality') item.quality = parseInt(value, 10) || 0;
        else if (key === 'Rune') item.runes.push(value);
        else if (/^Selected (?:Alt )?Variant(?: \w+)?$/.test(key)) chosen.add(value.split('=').pop().trim());
        else if (key === 'Version') versions.push(value.trim());
        else if (key === 'Selected Version') version = String(versions.indexOf(value.trim()) + 1);
        continue;
      }
      if (/^(?:Twice )?Corrupted$/.test(line)) { item.corrupted = true; continue; }
      if (line === 'Mirrored' || line === 'Sanctified') { item[line.toLowerCase()] = true; continue; }
      const tags = [], values = {};
      const raw = line.replace(/\{([^}]*)\}/g, (_unused, tag) => { const [name, value] = tag.split(':'); tags.push(name); values[name] = value; return ''; }).trim();
      const skip = tags.includes('disabled') || chosen.size && values.variant && !values.variant.split(',').some(v => chosen.has(v)) || version && values.version && !values.version.split(',').includes(version);
      const body = rolled(raw, values.range);
      if (body.startsWith('Bonded:')) item.bonded.push(body.slice(7).trim());
      if (!body || skip || body.startsWith('Bonded:')) { if (implicits > 0) implicits--; continue; }
      const entry = { text: body, tags };
      if (implicits > 0) { item.implicits.push(entry); implicits--; }
      else item.mods.push(entry);
    }
    return item;
  }

  // PoB'un gem'i bizim gem'imize eşlemesi: önce gemId (+ variantId), olmazsa ada göre.
  function gemFinder(gems) {
    const byBase = new Map(), byName = new Map();
    const add = (map, key, gem) => { if (!map.has(key)) map.set(key, []); map.get(key).push(gem); };
    for (const g of gems) { add(byBase, g.id.split(':')[0], g); add(byName, g.name.toLowerCase(), g); }
    return element => {
      const base = (element.getAttribute('gemId') || '').split('/').pop();
      const variant = element.getAttribute('variantId') || '';
      let list = byBase.get(base);
      if (list && list.length > 1) {
        const exact = list.filter(g => g.id.endsWith(':' + variant));
        if (exact.length) list = exact;
      }
      if (!list?.length) list = byName.get((element.getAttribute('nameSpec') || '').trim().toLowerCase());
      return list?.[0] || null;
    };
  }

  const ids = text => (text || '').split(',').map(id => id.trim()).filter(Boolean);

  /* Aşamalar (rehber kodlarında birden çok ağaç / eşya / skill seti olur). lists: [ağaç, eşya, skill] başlıkları; active: PoB'un etkin sıraları.
     En uzun liste aşamaları belirler; diğerlerinde aynı başlık, yoksa aynı sıra seçilir. pobclean.py stage_picks() ile AYNI olmalı. */
  function stagePicks(lists, active, stage) {
    const count = Math.max(...lists.map(l => l.length));
    const primary = lists.findIndex(l => l.length === count);
    if (count <= 1) return { names: [], current: 0, picks: active };
    const names = lists[primary].map((title, i) => title || `#${i + 1}`);
    if (!Number.isInteger(stage) || stage < 0 || stage >= count) return { names, current: active[primary], picks: active };
    const title = lists[primary][stage].toLowerCase();
    const picks = lists.map((list, j) => {
      const same = j === primary ? stage : title ? list.findIndex(t => t.toLowerCase() === title) : -1;
      return same >= 0 ? same : Math.max(0, Math.min(stage, list.length - 1));
    });
    return { names, current: stage, picks };
  }

  // tree: /api/tree verisi, gems: /api/index. Hata iletileri: 'pob' (okunamadı), 'poe1'.
  function read(xmlText, tree, gems, { maxSkills = 16, maxSupports = 5, stage = null, detail = false } = {}) {
    if (xmlText.length > MAX_XML) throw new Error('büyük');
    if (/<!(?:DOCTYPE|ENTITY)/i.test(xmlText)) throw new Error('pob');       // PoB ikisini de hiç yazmaz
    const doc = new DOMParser().parseFromString(xmlText, 'text/xml');
    const root = doc.documentElement;
    if (doc.querySelector('parsererror') || !root?.nodeName.startsWith('PathOfBuilding')) throw new Error('pob');
    if (root.nodeName !== 'PathOfBuilding2') throw new Error('poe1');
    const build = doc.querySelector('Build');
    const cls = tree.classes.find(c => c.name === build?.getAttribute('className'));
    if (!cls && !(detail && build)) throw new Error('pob');       // Çözümleyici sınıfı tanınmayan kodu da eksik diye gösterir
    const asc = cls?.asc.find(a => a.name === build.getAttribute('ascendClassName'))?.id || '';

    const specs = [...doc.querySelectorAll('Tree > Spec')];
    const sets = [...doc.querySelectorAll('Skills > SkillSet')];
    const itemSets = [...doc.querySelectorAll('Items > ItemSet')];
    const titles = list => list.map(n => (n.getAttribute('title') || '').trim().slice(0, 60));
    const byIdOf = (list, holder, attribute) => Math.max(0, list.findIndex(n => n.getAttribute('id') === (doc.querySelector(holder)?.getAttribute(attribute) || '1')));
    const activeSpec = Math.max(0, Math.min(specs.length - 1, (+doc.querySelector('Tree')?.getAttribute('activeSpec') || 1) - 1));
    const lists = [titles(specs), titles(itemSets), titles(sets)], opened = [activeSpec, byIdOf(itemSets, 'Items', 'activeItemSet'), byIdOf(sets, 'Skills', 'activeSkillSet')];
    const stages = stagePicks(lists, opened, stage);
    const [specAt, itemsAt, skillsAt] = stages.picks;
    const spec = specs[specAt] || specs[0] || (detail ? doc.createElement('Spec') : null);       // Çözümleyici ağacı olmayan kodun okunabilen kısmını yine gösterir
    if (!spec) throw new Error('pob');
    const listed = ids(spec.getAttribute('nodes'));
    const exists = id => Object.hasOwn(tree.nodes, id);
    // Başlangıç node'larını bu ağaç ayrıca sayar; PoB'da listede olabilir.
    const nodes = listed.filter(id => exists(id) && !['classStart', 'ascStart'].includes(tree.nodes[id].t));
    const weaponSet2 = ids(spec.querySelector('WeaponSet2')?.getAttribute('nodes'));
    const attrs = {};
    const override = spec.querySelector('AttributeOverride');
    for (const [attribute, key] of [['strNodes', 's'], ['dexNodes', 'd'], ['intNodes', 'i']]) {
      ids(override?.getAttribute(attribute)).forEach(id => { attrs[id] = key; });
    }
    // Seçmeli Ascendancy düğümünde ("Select One") yapılan seçim: attrs[düğüm] = seçilen etkinin kimliği (tree.json variants[].node).
    for (const n of spec.querySelectorAll('VariantOverride')) {
      const id = n.getAttribute('nodeId'), effect = n.getAttribute('effectId');
      if (exists(id) && tree.nodes[id].variants?.some(v => v.node === effect)) attrs[id] = effect;
    }

    const container = sets[skillsAt] || sets[0] || doc.querySelector('Skills');
    const find = gemFinder(gems);
    const skills = [];
    const mainGroup = +build.getAttribute('mainSocketGroup') || 1;
    let unknownGems = 0, cut = 0, mainGem = '';
    const groups = container ? [...container.children].filter(c => c.nodeName === 'Skill') : [];
    groups.forEach((group, index) => {
      // Kapalı gruplar ve eşyadan gelen skill'ler (source) build'e alınmaz.
      if (group.getAttribute('enabled') === 'false' || group.getAttribute('source')) return;
      const found = [...group.children].filter(c => c.nodeName === 'Gem' && c.getAttribute('enabled') !== 'false')
        .map(element => ({ element, gem: find(element) }));
      unknownGems += found.filter(f => !f.gem).length;
      const supports = [...new Set(found.filter(f => f.gem?.support).map(f => f.gem.id))];
      found.filter(f => f.gem && !f.gem.support).forEach((f, i) => {
        if (i === 0 && index === mainGroup - 1) mainGem = f.gem.id;
        if (skills.length >= maxSkills) { cut++; return; }
        skills.push({
          gem: f.gem.id, level: Math.min(40, Math.max(1, +f.element.getAttribute('level') || 20)),
          supports: i === 0 ? supports.slice(0, maxSupports) : [],
        });
      });
    });

    const itemText = new Map([...doc.querySelectorAll('Items > Item')].map(i => [i.getAttribute('id'), i.textContent]));
    const slots = [...(itemSets[itemsAt] || itemSets[0])?.querySelectorAll('Slot') || []];
    const items = [];
    const take = (slot, itemId) => { const item = itemText.has(itemId) && parseItem(itemText.get(itemId)); if (item) items.push({ slot, ...item, ...(detail && { itemId }) }); };
    for (const s of slots) take(s.getAttribute('name'), s.getAttribute('itemId'));
    for (const s of spec.querySelectorAll('Sockets > Socket')) if (exists(s.getAttribute('nodeId'))) { const n = items.length; take('Jewel', s.getAttribute('itemId')); if (detail && items.length > n) items.at(-1).node = s.getAttribute('nodeId'); }

    return { cls, asc, nodes, attrs, skills, skillsDropped: false, level: +build.getAttribute('level') || 0, mainGem, weaponSet2, items,
      stages: stages.names, stage: stages.current,
      notes: (doc.querySelector('Notes')?.textContent || '').replace(/\^x[0-9a-fA-F]{6}|\^\d/g, '').trim().slice(0, 3000), report: { missing: listed.filter(id => !exists(id)).length, missingIds: listed.filter(id => !exists(id)).slice(0, 60), unknownGems, cut },
      ...(detail && { detail: details(doc, build, spec, groups, find, itemSets[itemsAt] || itemSets[0], stages, stagePicks(lists, opened, null), lists) }) };
  }

  /* Build Çözümleyici'nin ham alanları: kodda ne yazıyorsa o. Kodda olmayan alan boş kalır, tahmin edilmez.
     Kod PoB'da açık olan TEK halin hesabını taşır: karakter seviyesi, sonuçlar, seçili skill grubu ve seçili Configuration yalnız o hale aittir. Başka aşama seçilince (saved false)
     sonuçlar boş kalır, Configuration aynı başlıklı setten okunur (yoksa configFrom 'none'), seviye söylenmez; hiçbiri final build'den ödünç alınmaz.
     stats: PoB'un kaydettiği hesap sonuçları · config: Configuration sekmesinin varsayılandan farklı girdileri · groups: kapalı ve eşyadan gelenler dahil bütün skill grupları. */
  const plain = title => (title || '').toLowerCase().replace(/[–—]/g, '-').replace(/\s+/g, ' ').trim();
  function stageConfig(titles, active, stageName, saved) {
    if (saved || !titles.length) return { at: active, from: saved ? 'saved' : 'none' };
    const same = stageName ? titles.findIndex(t => plain(t) === plain(stageName)) : -1;
    return same >= 0 ? { at: same, from: 'stage' } : { at: -1, from: 'none' };
  }
  function details(doc, build, spec, groups, find, itemSet, stages, own, lists) {
    const saved = stages.picks.every((at, i) => at === own.picks[i]), stageName = stages.names[stages.current] || '';
    // Bu aşamanın kendi seti olmayan listeler: gösterilen set başka bir başlıktan geliyor, söylenir.
    const borrowed = ['tree', 'items', 'skills'].filter((_unused, i) => stages.names.length && lists[i].length && !stageName.startsWith('#') && plain(lists[i][stages.picks[i]]) !== plain(stageName));
    const attr = (n, key, limit = 120) => (n?.getAttribute(key) || '').slice(0, limit), off = (n, key) => attr(n, key) === 'false';
    const numbers = name => Object.fromEntries([...doc.querySelectorAll('Build > ' + name)].slice(0, 400).map(n => [attr(n, 'stat', 60), Number(attr(n, 'value', 40))]).filter(([key, v]) => key && Number.isFinite(v)));
    const holder = doc.querySelector('Config'), configs = [...doc.querySelectorAll('Config > ConfigSet')];
    const chosen = stageConfig(configs.map(n => attr(n, 'title', 60)), Math.max(0, configs.findIndex(n => attr(n, 'id') === (attr(holder, 'activeConfigSet') || '1'))), stageName, saved);
    const active = configs[chosen.at] || (chosen.from === 'saved' ? holder : null), mainAt = saved ? (+attr(build, 'mainSocketGroup') || 1) - 1 : -1;
    const config = {};
    for (const n of [...active?.children || []].filter(c => c.nodeName === 'Input').slice(0, 300)) {
      const name = attr(n, 'name', 80), number = n.getAttribute('number'), flag = n.getAttribute('boolean');
      if (name) config[name] = flag !== null ? flag === 'true' : number !== null ? Number(number) : attr(n, 'string', 2000);
    }
    const custom = [...active?.children || []].filter(c => c.nodeName === 'CustomModifierBlock' && !off(c, 'enabled')).flatMap(c => c.textContent.split('\n'));
    return { treeVersion: attr(spec, 'treeVersion', 20), title: attr(spec, 'title', 60), cls: attr(build, 'className', 40), asc: attr(build, 'ascendClassName', 40),
      saved, savedStage: own.current, borrowed, configFrom: chosen.from, configTitle: attr(active, 'title', 60),
      stats: saved ? numbers('PlayerStat') : {}, minion: saved ? numbers('MinionStat') : {}, config, custom: [...custom, ...String(config.customMods || '').split('\n')].map(l => l.trim().slice(0, 300)).filter(Boolean).slice(0, 40),
      set1: ids(spec.querySelector('WeaponSet1')?.getAttribute('nodes')), set2: ids(spec.querySelector('WeaponSet2')?.getAttribute('nodes')),
      swapped: attr(itemSet, 'weaponSet') === '2' || attr(itemSet, 'useSecondWeaponSet') === 'true',
      groups: groups.slice(0, 60).map((g, i) => ({ main: i === mainAt, full: attr(g, 'includeInFullDPS') === 'true', active: +attr(g, 'mainActiveSkill') || 1, on: !off(g, 'enabled'), item: attr(g, 'source'), slot: attr(g, 'slot'), label: attr(g, 'label', 80), set1: !off(g, 'set1'), set2: !off(g, 'set2'),
        gems: [...g.children].filter(c => c.nodeName === 'Gem').slice(0, 12).map(n => { const gem = find(n); return { id: gem?.id || '', name: gem?.name || attr(n, 'nameSpec', 80), support: Boolean(gem?.support), level: +attr(n, 'level') || 0, quality: +attr(n, 'quality') || 0, count: +attr(n, 'count') || 1, on: !off(n, 'enabled') }; }) })) };
  }

  const api = { isCode, inflate, read, parseItem, stagePicks, stageConfig, rolled };
  if (typeof module !== 'undefined') module.exports = api; else window.Pob = api;
})();
