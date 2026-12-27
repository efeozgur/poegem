/* /sinerji sayfasının hesapları (arayüzsüz; Node testleri de kullanır: tests/synergy.test.js).
   Girdi /api/index gem'leridir: gives {durum: 2 açık | 1 yalnız hasar türünden}, uses {durum: 'consume' | 'benefit'}, blocks [durum], tags.
   Puan ya da DPS üretilmez; yalnız metinlerden okunan bağlar sayılır. */
(() => {
  const byName = (a, b) => a.name.localeCompare(b.name);
  // Durum aileleri: grafikte renk bunlardan gelir (her düğümde adı da yazar, renk tek başına bilgi taşımaz).
  const FAMILY = {
    freeze: 'cold', cold_infusion: 'cold', ignite: 'fire', fire_infusion: 'fire', shock: 'light', electrocute: 'light', lightning_infusion: 'light',
    bleed: 'phys', stun: 'phys', armour_break: 'phys', pin: 'phys', parried: 'phys', poison: 'chaos', corpse: 'chaos',
    mark: 'mark', curse: 'mark', frenzy: 'charge', power: 'charge', endurance: 'charge', detonate: 'other',
  };
  const COLUMNS = ['Fire', 'Cold', 'Lightning', 'Physical', 'Chaos', 'Attack', 'Spell', 'Minion', 'Projectile', 'AoE', 'Melee'];

  const pool = gems => gems.filter(g => g.tier !== 0 && (Object.keys(g.gives || {}).length || Object.keys(g.uses || {}).length));

  // Her durum için: açıkça yaratanlar, yalnız hasar türünden yaratanlar, kullananlar.
  function stats(gems, keys) {
    const list = pool(gems);
    return keys.map(key => ({
      key,
      givers: list.filter(g => g.gives?.[key] === 2).sort(byName),
      weak: list.filter(g => g.gives?.[key] === 1).sort(byName),
      users: list.filter(g => g.uses?.[key]).sort(byName),
    }));
  }

  // Açık bağ sayısı: (yaratan, kullanan) gem çiftleri, durum başına.
  const linkCount = rows => rows.reduce((sum, r) => sum + r.givers.reduce((n, a) => n + r.users.filter(b => b.id !== a.id).length, 0), 0);

  // Isı haritası: satır durum, sütun etiket; mode 'gives' (açıkça yaratan) ya da 'uses' (kullanan).
  function matrix(rows, mode) {
    const cells = rows.map(r => ({ key: r.key, cols: COLUMNS.map(tag => (mode === 'uses' ? r.users : r.givers).filter(g => g.tags?.includes(tag))) }));
    return { columns: COLUMNS, rows: cells, max: Math.max(1, ...cells.flatMap(r => r.cols.map(c => c.length))) };
  }

  /* Gem ağı: hazırlayan gem'ler -> durum -> seçili gem -> durum -> yararlanan gem'ler.
     needs/feeds: Synergy.collect() çıktısı. Her tarafta en çok `side` gem; her durum en az bir gem gösterir, sığmayan `more` olur. */
  function flow(needs, feeds, blocks = [], side = 12) {
    const groups = (rows, dir) => {
      const shown = rows.map(() => 0);
      let left = side;
      for (let round = 0, any = true; any && left > 0; round++) {
        any = false;
        rows.forEach((r, i) => { if (left > 0 && round < r.list.length) { shown[i]++; left--; any = true; } });
      }
      return rows.map((r, i) => ({
        state: r.state, type: r.type, weak: r.strength === 1, blocked: dir === 'right' && blocks.includes(r.state),
        gems: r.list.slice(0, shown[i]), more: r.list.length - shown[i],
      }));
    };
    const right = groups(feeds, 'right');
    // Engellenip hiç ortağı olmayan durumlar da görünsün.
    for (const state of blocks) if (!right.some(g => g.state === state)) right.push({ state, blocked: true, gems: [], more: 0, weak: false });
    return { left: groups(needs, 'left'), right };
  }

  // flow() çıktısına SVG konumları: her grup kendi satır bloğunu alır, durum düğümü bloğun ortasında.
  const ROW = 40, GAP = 14;
  function layout({ left, right }) {
    const rowsOf = g => Math.max(1, g.gems.length + (g.more ? 1 : 0));
    const height = list => list.reduce((h, g) => h + rowsOf(g) * ROW, 0) + Math.max(0, list.length - 1) * GAP;
    const H = Math.max(height(left), height(right), 120) + 24;
    const place = list => {
      let y = (H - height(list)) / 2;
      return list.map(g => {
        const rows = rowsOf(g);
        const items = g.gems.map((gem, i) => ({ gem, y: y + i * ROW + ROW / 2 }));
        if (g.more) items.push({ more: g.more, y: y + g.gems.length * ROW + ROW / 2 });
        const out = { ...g, items, y: y + rows * ROW / 2 };
        y += rows * ROW + GAP;
        return out;
      });
    };
    return { height: H, cy: H / 2, left: place(left), right: place(right) };
  }

  /* Kombo: { skills: [{ id, supports: [id] }], loose: [support id] }.
     links: seçilenler arasında yaratan -> kullanan; needs: her seçilenin istediği durumlar ve karşılanıp karşılanmadığı.
     Bir skill'e takılı support'un engellediği durum o skill'den sayılmaz (blocked). 'external': hiçbir gem'in açıkça yaratmadığı durum. */
  function combo(sel, byId, all) {
    const picked = [];
    for (const s of sel.skills) {
      const skill = byId.get(s.id);
      if (!skill) continue;
      const supports = s.supports.map(id => byId.get(id)).filter(Boolean);
      picked.push({ g: skill, blocked: new Set(supports.flatMap(x => x.blocks || [])) });
      for (const g of supports) picked.push({ g, host: s.id, blocked: new Set(supports.filter(x => x !== g).flatMap(x => x.blocks || [])) });
    }
    for (const id of sel.loose) if (byId.get(id)) picked.push({ g: byId.get(id), blocked: new Set() });
    const links = [], needs = [];
    const makes = new Set(pool(all).flatMap(g => Object.entries(g.gives || {}).filter(([, v]) => v === 2).map(([k]) => k)));
    for (const b of picked) {
      for (const [state, type] of Object.entries(b.g.uses || {})) {
        const from = picked.filter(a => a.g.id !== b.g.id && a.g.gives?.[state]);
        for (const a of from) links.push({ a: a.g, b: b.g, state, type, strength: a.g.gives[state], blocked: a.blocked.has(state) });
        const live = from.filter(a => !a.blocked.has(state));
        const status = live.some(a => a.g.gives[state] === 2) ? 'ok' : b.g.spare?.[state] ? 'spare' : live.length ? 'weak' : makes.has(state) ? 'open' : 'external';
        needs.push({ id: b.g.id, state, type, status });
      }
    }
    const counted = needs.filter(n => n.status !== 'external' && n.status !== 'spare');        // zorunlu olmayan kaynak eksik sayılmaz
    return { gems: picked.map(p => p.g), links, needs, met: counted.filter(n => n.status === 'ok').length, total: counted.length };
  }

  // Öneriler: açık ihtiyaçları kapatan (2 puan) ve seçilenlerin yarattığını kullanan (1 puan) gem'ler. allow: uyumluluk süzgeci.
  function suggest(result, all, allow = () => true, limit = 8) {
    const have = new Set(result.gems.map(g => g.id));
    const open = new Set(result.needs.filter(n => n.status === 'open' || n.status === 'weak').map(n => n.state));
    const made = new Set(result.gems.flatMap(g => Object.entries(g.gives || {}).filter(([, v]) => v === 2).map(([k]) => k)));
    return pool(all).filter(g => !have.has(g.id) && allow(g)).map(g => {
      const fills = [...open].filter(k => g.gives?.[k] === 2);
      const uses = Object.keys(g.uses || {}).filter(k => made.has(k));
      return { gem: g, fills, uses, rank: fills.length * 2 + uses.length };
    }).filter(s => s.rank).sort((a, b) => b.rank - a.rank || byName(a.gem, b.gem)).slice(0, limit);
  }

  // Adres biçimi: skill~support~support,skill2  (skill'e bağlanmamış support: ~support). Parçalar gem slug'larıdır.
  const encode = (sel, slug) => [...sel.skills.map(s => [slug(s.id), ...s.supports.map(slug)].join('~')), ...sel.loose.map(id => '~' + slug(id))].join(',');
  function decode(text, id, isSupport) {
    const sel = { skills: [], loose: [] };
    for (const part of (text || '').split(',')) {
      const [first, ...rest] = part.split('~');
      const supports = [...new Set(rest.map(id).filter(x => x && isSupport(x)))];
      const skill = id(first);
      if (skill && !isSupport(skill)) {
        if (sel.skills.length < 6 && !sel.skills.some(s => s.id === skill)) sel.skills.push({ id: skill, supports: supports.slice(0, 5) });
      } else sel.loose.push(...supports.slice(0, 5));
    }
    return sel;
  }

  const api = { FAMILY, COLUMNS, pool, stats, linkCount, matrix, flow, layout, combo, suggest, encode, decode };
  if (typeof module !== 'undefined') module.exports = api; else window.SynergyData = api;
})();
