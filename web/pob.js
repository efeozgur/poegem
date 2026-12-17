/* Path of Building 2 kodu okuma (ağaç sayfasındaki "Kod yükle" ve /build'deki "Hazır bir karakterden başla").
   PoB2'nin "Generate" kodu: zlib ile sıkıştırılmış XML'in base64'ü (+ ve / yerine - ve _). İçinden kullandıklarımız:
     <Build className ascendClassName level mainSocketGroup>, <Tree activeSpec><Spec nodes><WeaponSet2 nodes><Sockets><Overrides>,
     <Skills activeSkillSet><SkillSet id><Skill enabled source><Gem nameSpec gemId variantId level enabled>,
     <Items activeItemSet><Item id>metin</Item><ItemSet id><Slot name itemId>.
   Bir <Skill> grubu bir aktif gem ve support'larıdır; ilk aktif gem support'ları alır.
   parseItem() tarayıcısız çalışır (tests/pob.test.js). Kod yalnız tarayıcıda açılır, hiçbir yere gönderilmez. */
(() => {
  const isCode = text => {
    try { return atob(text.slice(0, 4).replace(/-/g, '+').replace(/_/g, '/')).charCodeAt(0) === 0x78; } catch { return false; }
  };

  async function inflate(text) {
    if (typeof DecompressionStream === 'undefined') throw new Error('tarayıcı');
    const bytes = Uint8Array.from(atob(text.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'))).text();
  }

  // Eşya metni -> { rarity, name, base, ilvl, req, quality, runes, implicits: [{ text, tags }], mods: [...], corrupted }
  function parseItem(text) {
    const lines = String(text).split('\n').map(l => l.trim()).filter(Boolean);
    const rarity = (lines[0]?.match(/^Rarity:\s*(\w+)/i) || [])[1]?.toUpperCase();
    if (!rarity) return null;
    const named = rarity === 'RARE' || rarity === 'UNIQUE';
    const item = { rarity, name: lines[1] || '', base: named ? lines[2] || '' : '', ilvl: 0, req: 0, quality: 0, runes: [], implicits: [], mods: [], corrupted: false };
    let implicits = -1;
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
        continue;
      }
      if (line === 'Corrupted') { item.corrupted = true; continue; }
      const tags = [];
      const body = line.replace(/\{([^}]*)\}/g, (_unused, tag) => { tags.push(tag.split(':')[0]); return ''; }).trim();
      if (!body || body.startsWith('Bonded:')) { if (implicits > 0) implicits--; continue; }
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
  function read(xmlText, tree, gems, { maxSkills = 16, maxSupports = 5, stage = null } = {}) {
    const doc = new DOMParser().parseFromString(xmlText, 'text/xml');
    const root = doc.documentElement;
    if (doc.querySelector('parsererror') || !root?.nodeName.startsWith('PathOfBuilding')) throw new Error('pob');
    if (root.nodeName !== 'PathOfBuilding2') throw new Error('poe1');
    const build = doc.querySelector('Build');
    const cls = tree.classes.find(c => c.name === build?.getAttribute('className'));
    if (!cls) throw new Error('pob');
    const asc = cls.asc.find(a => a.name === build.getAttribute('ascendClassName'))?.id || '';

    const specs = [...doc.querySelectorAll('Tree > Spec')];
    const sets = [...doc.querySelectorAll('Skills > SkillSet')];
    const itemSets = [...doc.querySelectorAll('Items > ItemSet')];
    const titles = list => list.map(n => (n.getAttribute('title') || '').trim().slice(0, 60));
    const byIdOf = (list, holder, attribute) => Math.max(0, list.findIndex(n => n.getAttribute('id') === (doc.querySelector(holder)?.getAttribute(attribute) || '1')));
    const activeSpec = Math.max(0, Math.min(specs.length - 1, (+doc.querySelector('Tree')?.getAttribute('activeSpec') || 1) - 1));
    const stages = stagePicks([titles(specs), titles(itemSets), titles(sets)],
      [activeSpec, byIdOf(itemSets, 'Items', 'activeItemSet'), byIdOf(sets, 'Skills', 'activeSkillSet')], stage);
    const [specAt, itemsAt, skillsAt] = stages.picks;
    const spec = specs[specAt] || specs[0];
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
    const take = (slot, itemId) => { const item = itemText.has(itemId) && parseItem(itemText.get(itemId)); if (item) items.push({ slot, ...item }); };
    for (const s of slots) take(s.getAttribute('name'), s.getAttribute('itemId'));
    for (const s of spec.querySelectorAll('Sockets > Socket')) if (exists(s.getAttribute('nodeId'))) take('Jewel', s.getAttribute('itemId'));

    return { cls, asc, nodes, attrs, skills, skillsDropped: false, level: +build.getAttribute('level') || 0, mainGem, weaponSet2, items,
      stages: stages.names, stage: stages.current,
      notes: (doc.querySelector('Notes')?.textContent || '').replace(/\^x[0-9a-fA-F]{6}|\^\d/g, '').trim().slice(0, 3000), report: { missing: listed.filter(id => !exists(id)).length, unknownGems, cut } };
  }

  const api = { isCode, inflate, read, parseItem, stagePicks };
  if (typeof module !== 'undefined') module.exports = api; else window.Pob = api;
})();
