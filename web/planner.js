/* Pasif ağaç yardımcıları (/build görüntüleyici): grafik, stat satırları, sırasız node kümesini bağlantılı sıraya koyma, seviye -> puan.
   Tarayıcıda window.Planner, Node'da module.exports olarak kullanılır (testler için). */
(() => {
  /* ---- ağaç grafiği ---- */
  function makeGraph(data) {
    const adj = new Map(Object.keys(data.nodes).map(id => [id, []]));
    data.edges.forEach(([a, b]) => { adj.get(a)?.push(b); adj.get(b)?.push(a); });
    return adj;
  }
  // Sınıf ve ascendancy'ye göre değişen stat satırları (web/tree.js info() ile aynı kural).
  function statsOf(data, cls, asc, id) {
    const node = data.nodes[id];
    const over = { ...(cls.overrides?.[id] || {}), ...(asc?.overrides?.[id] || {}) };
    return over.s || node.s || [];
  }

  /* Min-heap (Dijkstra için). */
  class Heap {
    constructor() { this.a = []; }
    get size() { return this.a.length; }
    push(item) {
      const a = this.a; a.push(item);
      for (let i = a.length - 1; i > 0;) { const p = (i - 1) >> 1; if (a[p][0] <= a[i][0]) break; [a[p], a[i]] = [a[i], a[p]]; i = p; }
    }
    pop() {
      const a = this.a, top = a[0], last = a.pop();
      if (a.length) {
        a[0] = last;
        for (let i = 0; ;) {
          let l = 2 * i + 1, r = l + 1, s = i;
          if (l < a.length && a[l][0] < a[s][0]) s = l;
          if (r < a.length && a[r][0] < a[s][0]) s = r;
          if (s === i) break;
          [a[s], a[i]] = [a[i], a[s]]; i = s;
        }
      }
      return top;
    }
  }

  /* Kaynaklardan başlayarak bütçe dolana dek en iyi (toplam puan / maliyet) yolları ekler. */
  function grow(graph, data, sources, allowed, score, budget) {
    const have = new Set(sources), order = [];
    const open = id => { const req = data.nodes[id].req; return !req || req.nodes.every(n => have.has(n)); };
    while (order.length < budget) {
      const remaining = budget - order.length;
      const dist = new Map(), prev = new Map(), value = new Map(), heap = new Heap();
      for (const s of have) { dist.set(s, 0); value.set(s, 0); heap.push([0, s]); }
      while (heap.size) {
        const [d, id] = heap.pop();
        if (d > dist.get(id)) continue;
        for (const next of graph.get(id)) {
          if (have.has(next) || !allowed(next) || !open(next)) continue;
          const sc = score(next);
          const nd = d + 1 - 0.003 * Math.max(0, Math.min(5, sc));
          if (nd < (dist.get(next) ?? Infinity) && Math.floor(nd + 0.5) <= remaining + 1) {
            dist.set(next, nd); prev.set(next, id); value.set(next, value.get(id) + sc); heap.push([nd, next]);
          }
        }
      }
      let best = null, bestDensity = 0, bestValue = 0;
      for (const [id] of prev) {
        const cost = Math.round(dist.get(id));
        if (cost > remaining || cost < 1) continue;
        const v = value.get(id);
        if (score(id) <= 0.3 || v <= 0) continue;
        const density = v / cost;
        if (density > bestDensity + 1e-9 || (Math.abs(density - bestDensity) < 1e-9 && v > bestValue)) { best = id; bestDensity = density; bestValue = v; }
      }
      if (!best) break;
      const path = [];
      for (let id = best; !have.has(id); id = prev.get(id)) path.unshift(id);
      for (const id of path) { have.add(id); order.push(id); }
    }
    return order;
  }

  /* İçe aktarılan (sırasız) node kümesini başlangıçtan bağlantılı bir sıraya koyar: önce en değerli yollar (grow), sonra değersiz
     ama bağlı olanlar, en sonda başlangıca bağlanamayanlar (ör. mücevherle açılanlar). Sıra bir tahmindir. */
  function orderNodes(data, graph, start, ids, score) {
    const set = new Set(ids), order = grow(graph, data, [start], id => set.has(id), score, set.size);
    const have = new Set([start, ...order]);
    const queue = [...have];
    for (let i = 0; i < queue.length; i++) {
      for (const next of graph.get(queue[i]) || []) {
        if (!set.has(next) || have.has(next)) continue;
        have.add(next); queue.push(next); order.push(next);
      }
    }
    for (const id of set) if (!have.has(id)) order.push(id);
    return order;
  }

  /* Seviyeye göre toplam pasif puan (seviye-1 + görev puanları) ve ascendancy puanı: YAKLAŞIK değerler. */
  const QUEST = [[1, 0], [10, 0], [20, 2], [30, 4], [40, 8], [50, 12], [60, 17], [70, 23], [80, 24]];
  // own: kullanıcının görevlerden aldığını söylediği puan; tablodaki tahmin onu geçince büyük olan sayılır (iki kez eklenmez).
  function pointsAt(level, own = 0) {
    let quest = 0;
    for (const [lv, q] of QUEST) if (level >= lv) quest = q;
    quest = Math.max(quest, own);
    return Math.max(0, level - 1 + quest);
  }
  const ASC_STEPS = [[30, 2], [45, 4], [65, 6], [80, 8]];
  function ascPointsAt(level) {
    let p = 0;
    for (const [lv, q] of ASC_STEPS) if (level >= lv) p = q;
    return p;
  }

  globalThis.Planner = { makeGraph, statsOf, orderNodes, pointsAt, ascPointsAt };
  if (typeof module !== 'undefined') module.exports = globalThis.Planner;
})();
