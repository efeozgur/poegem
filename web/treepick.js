/* Pasif ağaçta rota, toplu seçim ve toplu kaldırma (Build Atölyesi): saf mantık, ekran yok. Tarayıcıda window.TreePick, Node'da module.exports (test: tests/treepick.test.js).
   Hasar ya da mekanik kuralı BURADA YOKTUR; yalnız ağacın bağlantıları, puanı ve satırların toplanması. Etkiyi sunucu söyler (scaling.py, op: damagenodes). */
(() => {
  const WALLS = ['classStart', 'ascStart', 'mastery'];

  /* data: /api/tree, graph: Planner.makeGraph, cls/asc: sınıf ve Ascendancy kaydı, nodes: alınanlar, sets: [1. set, 2. set] silah setine bağlı node'lar. */
  function make({ data, graph, cls, asc = null, nodes = [], sets = null }) {
    const own = new Set(nodes), bound = new Map();
    (sets || []).forEach((list, i) => (list || []).forEach(id => { if (own.has(id)) bound.set(id, bound.has(id) ? 0 : i + 1); }));      // iki sette de olan node ortaktır (0)
    const starts = [cls.start, asc?.start].filter(Boolean);
    const of = id => data.nodes[id];
    const near = id => graph.get(id) || [];
    const price = id => (of(id).free || of(id).parent ? 0 : 1);
    const mine = n => !n.a || n.a === asc?.id;
    const lacking = (id, have) => (of(id).req?.nodes || []).filter(x => !have.has(x));
    const opened = (id, have) => { const r = of(id).req; return !r || (!r.a || r.a === asc?.id) && !lacking(id, have).length; };

    // Başlangıca bağlı olanlar. Silah setine bağlı node'dan yalnız aynı setin node'una geçilir: ortak bir pasif, tek sette açık olan bir yola dayanamaz.
    function reached(have, setOf = bound) {
      const seen = new Set(starts);
      for (const set of [0, 1, 2]) {
        const queue = [...seen].filter(id => !setOf.get(id));
        for (const at of queue) for (const next of near(at)) {
          if (!have.has(next) || seen.has(next) || (setOf.get(next) || 0) !== set && (setOf.get(next) || 0) !== 0 || !set && setOf.get(next)) continue;
          seen.add(next); queue.push(next);
        }
      }
      return seen;
    }
    const roots = have => [...reached(have)].filter(id => !bound.get(id));

    /* 0-1 genişlik araması: en az puanlı yol; eşitse en az node. goals verilirse ilk bulunan hedefte durur. */
    function spread(sources, have, domain, goals = null) {
      const dist = new Map(sources.map(id => [id, 0])), prev = new Map(sources.map(id => [id, null])), done = new Set();
      let level = [...sources], cost = 0;
      while (level.length) {
        const later = [];
        for (const at of level) {                       // level büyürken de gezilir (bedelsiz node aynı düzeye eklenir)
          if (done.has(at) || dist.get(at) !== cost) continue;
          done.add(at);
          if (goals?.has(at)) return { dist, prev, found: at };
          if (of(at).parent && !have.has(at)) continue;            // çoktan seçmeli seçenek yapraktır, içinden yol geçmez
          for (const next of near(at)) {
            const n = of(next);
            if (!n || have.has(next) || (n.a || '') !== domain || !mine(n) || WALLS.includes(n.t) || !opened(next, have)) continue;
            const c = cost + price(next);
            if (c >= (dist.get(next) ?? Infinity)) continue;
            dist.set(next, c); prev.set(next, at);
            (c === cost ? level : later).push(next);
          }
        }
        level = later; cost++;
      }
      return { dist, prev, found: null };
    }
    const walk = (field, to) => { const out = []; for (let id = to; id && field.prev.get(id); id = field.prev.get(id)) out.push(id); return out.reverse(); };

    const fields = new Map();                            // imleç gezerken yol yeniden aranmaz: alınanlar değişmedikçe alan bir kez hesaplanır
    const field = domain => { if (!fields.has(domain)) fields.set(domain, spread(roots(own), own, domain)); return fields.get(domain); };

    /* Neden alınamadığı: owned | start | asc (başka ya da seçilmemiş Ascendancy) | locked (needs: önce alınacaklar) | set (yolu yalnız silah setine bağlı node'lardan geçiyor) | far */
    function why(id) {
      const n = of(id);
      if (!n) return 'far';
      if (WALLS.includes(n.t)) return 'start';
      if (own.has(id)) return 'owned';
      if (!mine(n) || n.req?.a && n.req.a !== asc?.id) return 'asc';
      if (lacking(id, own).length) return 'locked';
      if (field(n.a || '').dist.has(id)) return '';
      return bound.size && spread([...reached(own)], own, n.a || '').dist.has(id) ? 'set' : 'far';
    }
    function route(id) {
      const code = why(id);
      if (code) return { ok: false, target: id, ids: [], why: code, needs: code === 'locked' ? lacking(id, own) : [] };
      const ids = walk(field(of(id).a || ''), id);
      return { ok: true, target: id, ids, extra: ids.slice(0, -1), why: '', needs: [], swaps: swaps(ids) };
    }
    // Aynı çoktan seçmeli seçimin bırakılacak öteki seçeneği.
    const swaps = ids => { const groups = new Set(ids.map(id => of(id).parent).filter(Boolean)); return groups.size ? [...own].filter(id => groups.has(of(id)?.parent) && !ids.includes(id)) : []; };

    /* Birkaç hedefi birlikte bağlar: her adımda ağaca en yakın hedef eklenir; az hedefte farklı başlangıç sıraları da denenip en ucuzu seçilir.
       extra: hedef olmayan bağlantı node'ları, bad: [{id, why, needs}] alınamayanlar. */
    function join(targets) {
      const bad = [], goals = [], groups = new Set();
      for (const id of new Set(targets)) {
        const code = why(id), group = of(id)?.parent;
        if (code === 'owned') continue;
        if (group && groups.has(group)) { bad.push({ id, why: 'choice', needs: [] }); continue; }
        if (group) groups.add(group);
        if (code && code !== 'locked' && code !== 'far') bad.push({ id, why: code, needs: [] }); else goals.push(id);
      }
      const attempt = first => {
        const have = new Set(own), left = new Set(goals), ids = [], base = roots(own);
        const grab = f => { for (const id of walk(f, f.found)) { have.add(id); left.delete(id); ids.push(id); } };
        if (first) { const f = spread(base, have, of(first).a || '', new Set([first])); if (f.found) grab(f); }
        for (const domain of [...new Set(goals.map(id => of(id).a || ''))].sort().reverse()) {        // önce Ascendancy: ana ağaçtaki bir yolu açabilir
          for (;;) {
            const want = new Set([...left].filter(id => (of(id).a || '') === domain));
            if (!want.size) break;
            const f = spread([...base, ...ids], have, domain, want);
            if (!f.found) break;
            grab(f);
          }
        }
        return { ids, left };
      };
      let best = attempt();
      if (goals.length > 1 && goals.length <= 8) for (const id of goals) { const other = attempt(id); if (other.left.size < best.left.size || other.left.size === best.left.size && spend(other.ids) < spend(best.ids)) best = other; }
      for (const id of best.left) bad.push({ id, why: why(id) || 'far', needs: lacking(id, new Set([...own, ...best.ids])) });
      const asked = new Set(goals);
      return { ok: best.ids.length > 0, ids: best.ids, extra: best.ids.filter(id => !asked.has(id)), bad, swaps: swaps(best.ids) };
    }
    const spend = ids => ids.reduce((n, id) => n + price(id), 0);

    /* Kaldırma: istenenlerle birlikte bağlantısı ya da kilidi kopanlar da gider. Zaten bağlı olmayanlara (mücevherle açılmış olabilir) dokunulmaz. */
    function drop(ids) {
      const asked = ids.filter(id => own.has(id)), have = new Set(own), was = reached(own);
      asked.forEach(id => have.delete(id));
      for (let again = true; again;) {
        const now = reached(have);
        again = false;
        for (const id of [...have]) if (was.has(id) && !now.has(id) || !opened(id, have) && opened(id, own)) { have.delete(id); again = true; }
      }
      const gone = [...own].filter(id => !have.has(id)), first = new Set(asked);
      return { ids: gone, cut: gone.filter(id => !first.has(id)), left: nodes.filter(id => have.has(id)) };
    }
    const loose = () => { const seen = reached(own); return [...own].filter(id => !seen.has(id)); };

    /* Harcanan puan, ayrı ayrı. Silah seti puanı çift gelir (bir puan iki sette birer pasif açar): normal havuzdan ortak + kalabalık olan set düşer. */
    function points(list = [...own]) {
      const out = { main: 0, asc: 0, set1: 0, set2: 0, extra: 0 };
      for (const id of list) {
        const n = of(id);
        if (!n) continue;
        out.extra += n.pts || 0;
        if (!price(id) || WALLS.includes(n.t)) continue;
        if (n.a) out.asc++; else if (bound.get(id)) out['set' + bound.get(id)]++; else out.main++;
      }
      out.common = out.main;
      out.main += Math.max(out.set1, out.set2);
      return out;
    }
    /* limit: kullanıcının yazdığı pasif puanı (yoksa undefined: kalan bilinmez). after: değişiklikten sonraki liste. */
    function budget(after, limit) {
      const now = points(), then = points(after), known = Number.isFinite(limit), room = known ? limit + then.extra : null;
      return { now, then, cost: then.main - now.main, asc: then.asc - now.asc, known, limit: room, left: known ? room - now.main : null, rest: known ? room - then.main : null, over: known && then.main > room && then.main > now.main ? then.main - room : 0 };
    }
    const take = ids => { const out = new Set(swaps(ids)); return [...nodes.filter(id => !out.has(id)), ...ids.filter(id => !own.has(id))]; };
    return { own, bound, why, route, join, drop, loose, points, budget, take, spend, price };
  }

  /* Aynı satırları toplar: tek sayılı ve toplanabilen satırlar ("10% increased X", "+5 to X") toplanır; "more/less" ve çok sayılı satırlar toplanmaz, kaç kez geldiği yazılır.
     Metindeki koşul ("if you've ...") anahtarın parçasıdır: koşullu ile koşulsuz karışmaz. */
  const ADD = /^([+-]?)(\d+(?:\.\d+)?)(%?)( (?:increased|reduced|faster|slower|to|chance|of)\b[^\d]*)$/;
  function sum(lines) {
    const rows = new Map();
    for (const text of lines) {
      const m = /\b(?:more|less)\b/.test(text) ? null : ADD.exec(text), key = m ? `${m[1]}#${m[3]}${m[4]}` : text, row = rows.get(key);
      if (row) { row.count++; if (m) row.total += +m[2]; } else rows.set(key, { m, text, total: m ? +m[2] : 0, count: 1 });
    }
    return [...rows.values()].map(r => ({ text: r.m ? `${r.m[1]}${Math.round(r.total * 100) / 100}${r.m[3]}${r.m[4]}` : r.text, count: r.count, times: r.m ? 1 : r.count, parts: r.m ? r.text : '' }));
  }

  globalThis.TreePick = { make, sum };
  if (typeof module !== 'undefined') module.exports = globalThis.TreePick;
})();
