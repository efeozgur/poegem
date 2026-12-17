/* Pasif ağaç yolu planlayıcı: seçilen skill'lere göre ağaçta hangi node'ların alınacağını TAHMİN eder.
   Bu bir DPS hesabı değildir. Her node'un stat satırları, skill'in etiketlerinden çıkarılan bir profile göre kurallarla
   puanlanır; sonra ağaçta puan/maliyet oranı en yüksek yollar sırayla eklenir. Sonuç sıralı bir node listesidir, her
   önek bağlantılıdır, bu yüzden seviye adımları listenin başından kesilerek (iç içe) elde edilir.
   Yanlış puanlanan satırlar için tek yer aşağıdaki lineScore kural tablosudur.
   Tarayıcıda window.Planner, Node'da module.exports olarak kullanılır (testler için). */
(() => {
  const ELEMENTS = ['fire', 'cold', 'lightning', 'chaos', 'physical'];
  const KINDS = ['trap', 'spell', 'attack', 'minion', 'projectile', 'aoe', 'melee', 'hazard', 'duration', 'totem', 'mine'];
  const KIND_TAG = { aoe: 'aoe' };
  // Ailment anahtarı -> satırda aranacak sözcük
  const AIL_WORDS = { ignite: /\bignit\w*|\bburn\w*/, freeze: /\bfreez\w*|\bfrozen\b|\bshatter\w*/, chill: /\bchill\w*/,
    shock: /\bshock\w*|\belectrocut\w*/, bleed: /\bbleed\w*/, poison: /\bpoison\w*/ };
  const SKILL_AIL_TEXT = { ignite: /\bignit\w*/, freeze: /\bfreez\w*|\bfrozen\b/, shock: /\bshock\w*/, bleed: /\bbleed\w*/, poison: /\bpoison\w*/ };

  /* ---- silah şartı ----
     Ağaç satırları "with Quarterstaves", "Bow Attacks", "while wielding a Staff" gibi bir silah ailesi adlandırır. O silahı kullanan bir skill yoksa
     satır puan almaz. Skill'in gem'indeki silah metni ("Bow", "Two Hand Mace", "Spear, Bow") doğrudan aile verir; "Any … Martial Weapon" karakterde
     seçilen silaha (hand) bakar. Silah istemeyen skill (tuzak, büyü) hiçbir aile eklemez. */
  const FAMILIES = [['quarterstaff', /\bquarterstaff|\bquarterstaves/], ['crossbow', /\bcrossbows?\b/], ['bow', /\bbows?\b/], ['spear', /\bspears?\b/],
    ['mace', /\bmaces?\b/], ['sword', /\bswords?\b/], ['axe', /\baxes?\b/], ['flail', /\bflails?\b/], ['dagger', /\bdaggers?\b/], ['claw', /\bclaws?\b/],
    ['staff', /\bstaff\b|\bstaves\b/], ['wand', /\bwands?\b/], ['talisman', /\btalismans?\b/], ['unarmed', /\bunarmed\b/]];
  const familiesIn = text => FAMILIES.filter(([, re]) => re.test(text)).map(([name]) => name);
  const weaponsOf = skill => {
    const need = (skill.weapon || '').toLowerCase();
    const found = familiesIn(need);
    if (/\bany\b.*martial/.test(need) && skill.hand && skill.hand !== 'caster') found.push(skill.hand);
    return found;
  };

  /* ---- karşılanamayan şartlar ----
     "if a Minion has been killed Recently" minion'suz build'de, "Spells that cost Life" Life harcamayan build'de puan almaz. */
  const NEEDS_MINION = /\b(if|while|when|per|for each|after)\b.*\bminions?\b/;
  const NEEDS_LIFE_COST = /\bthat costs? life\b/;
  // Kritik vuramayan build'de "if you've dealt a Critical Hit Recently" gibi şartlar da karşılanamaz.
  const NEEDS_CRIT = /\b(if|when|while|after)\b.*\bcritical(ly)? hit|\bcritical hits? recently\b/;
  const LIFE_COST_SOURCE = /mana costs? converted to life cost|base life cost/i;   // Blood Magic keystone, Sanguimancy (Blood Mage)

  /* ---- skill profili ----
     skills: [{ tags: [..], text: '...', role: 'main'|'side'|'utility', goals: [..] (kullanıcı hedefleri + support'ların hedefleri), weapon, hand }]
     Her değer 0..1: ilgili skill'lerin (rol ağırlıklı) oranı. weapons: hasar skill'lerinin kullandığı silah aileleri. */
  function profile(skills) {
    const P = { elem: {}, kind: {}, ail: { ignite: 0, freeze: 0, chill: 0, shock: 0, bleed: 0, poison: 0 }, crit: 0, total: 0, names: [], weapons: new Set(), lifeCost: false, canCrit: 1 };
    ELEMENTS.forEach(e => { P.elem[e] = 0; });
    KINDS.forEach(k => { P.kind[k] = 0; });
    const weights = skills.map(s => s.role === 'utility' ? 0 : s.role === 'side' ? 0.5 : 1);
    P.total = weights.reduce((a, b) => a + b, 0);
    if (!P.total) return P;
    const payoff = [];
    skills.forEach((s, i) => {
      const w = weights[i] / P.total;
      if (!w) return;
      weaponsOf(s).forEach(f => P.weapons.add(f));
      if (s.lifeCost) P.lifeCost = true;
      const tags = new Set((s.tags || []).map(t => t.toLowerCase()));
      const text = (s.text || '').toLowerCase();
      let elems = ELEMENTS.filter(e => tags.has(e));
      // Etikette olmayan hasar türü: "Converts N% of Physical damage to X" satırları (Concussive Trap'in ikincil patlamaları). %100 dönüşen Physical sayılmaz.
      const converted = [...(s.converts || []).join(' | ').matchAll(/converts (\d+)% of physical damage to (fire|cold|lightning|chaos)/gi)];
      if (converted.length) {
        elems = [...new Set([...elems, ...converted.map(m => m[2].toLowerCase())])];
        if (converted.some(m => m[1] === '100')) elems = elems.filter(e => e !== 'physical');
      }
      if (!elems.length) elems = ELEMENTS.filter(e => new RegExp('\\b' + e + ' damage').test(text)).slice(0, 1);
      elems.forEach(e => { P.elem[e] += w / elems.length; });
      for (const kind of KINDS) if (tags.has(KIND_TAG[kind] || kind)) P.kind[kind] += w;
      // Oyunun skill türü (gemType): Fire Trap gibi tuzaklar "Attack"tır, yani "Attack Damage" ve saldırı hızı onlara da işler (PoB hesabıyla doğrulandı).
      const type = (s.type || '').toLowerCase();
      if (type === 'attack' || type === 'spell') P.kind[type] = Math.min(1, P.kind[type] + (tags.has(type) ? 0 : w));
      const goals = new Set(s.goals || []);
      for (const key of Object.keys(P.ail)) {
        const fromText = SKILL_AIL_TEXT[key]?.test(text);
        if (goals.has(key)) P.ail[key] += w; else if (fromText) P.ail[key] += w * 0.6;
      }
      if (tags.has('cold') && !goals.has('freeze')) P.ail.chill += w * 0.5;
      if (goals.has('freeze')) P.ail.chill += w * 0.5;
      if (goals.has('crit')) P.crit += w;
      if (tags.has('payoff')) payoff.push([w, elems]);
      P.names.push(s.name || '');
    });
    // Kritik puanı ana skill'lerin ne kadarının kritik vurabildiğiyle çarpılır (Controlled Destruction kritiği kapatır); ana skill yoksa hepsine bakılır.
    const mains = skills.filter((s, i) => weights[i] === 1), judged = mains.length ? mains : skills.filter((s, i) => weights[i]);
    P.canCrit = judged.filter(s => !s.noCrit).length / judged.length;
    // "Payoff" skill'ler ilgili ailment'i bekler: öteki skill'lerin elementine göre ailment ağırlığı eklenir.
    const ailOf = { fire: 'ignite', cold: 'freeze', lightning: 'shock' };
    for (const [w] of payoff) for (const e of Object.keys(ailOf)) P.ail[ailOf[e]] += w * Math.min(1, P.elem[e] * 2);
    for (const k of Object.keys(P.ail)) P.ail[k] = Math.min(1, P.ail[k]);
    return P;
  }

  /* ---- satır puanı ---- */
  const clean = s => String(s).replace(/[^\x20-\x7e]/g, ' ').replace(/\s+/g, ' ').trim().toLowerCase();
  const first = s => { const m = s.match(/(\d+(?:\.\d+)?)/); return m ? +m[1] : 0; };
  const cap = (x, hi = 1) => Math.min(hi, x);

  // Bir niteleyici sözcüğün (fire, trap, spell…) skill profiline göre ilgisi: 0..1; bilinmeyen sözcük null.
  function relevance(word, P) {
    const e = P.elem, k = P.kind;
    switch (word) {
      case 'fire': case 'cold': case 'lightning': case 'chaos': case 'physical': return e[word];
      case 'elemental': return cap(e.fire + e.cold + e.lightning);
      case 'trap': case 'traps': return k.trap;
      case 'spell': case 'spells': return k.spell;
      case 'attack': case 'attacks': return k.attack;
      case 'melee': return k.melee;
      case 'projectile': case 'projectiles': return k.projectile;
      case 'area': return k.aoe;
      case 'minion': case 'minions': return k.minion;
      case 'hazard': case 'hazards': return k.hazard;
      case 'totem': case 'totems': return k.totem;
      case 'mine': case 'mines': return k.mine;
      case 'bow': case 'crossbow': case 'spear': case 'sword': case 'axe': case 'mace': case 'dagger': case 'staff': case 'quarterstaff': case 'flail': case 'wand': case 'sceptre': case 'unarmed':
        return k.attack * 0.6;
      case 'hits': case 'skills': case 'skill': case 'damage': return 1;
      default: return null;
    }
  }
  // "fire", "fire and cold", "trap", "projectile attack" gibi niteleyici: "ve/virgül" ayrı seçenek (en yüksek), boşlukla ayrılanlar hepsi gerekir (en düşük).
  function qualifier(text, P) {
    const groups = text.split(/\s*(?:,| and | or )\s*/).map(g => g.trim()).filter(Boolean);
    if (!groups.length) return 1;
    let best = 0, known = false;
    for (const g of groups) {
      let low = 1, any = false;
      for (const word of g.split(' ')) {
        const r = relevance(word, P);
        if (r === null) continue;
        any = true;
        low = Math.min(low, r);
      }
      if (any) { known = true; best = Math.max(best, low); }
    }
    return known ? best : 0.35;
  }
  const ailRelevance = (text, P) => {
    if (/non-damaging/.test(text)) return Math.max(P.ail.freeze, P.ail.chill, P.ail.shock);
    if (/damaging ailment|damaging condition/.test(text)) return Math.max(P.ail.ignite, P.ail.bleed, P.ail.poison);
    if (/elemental ailment/.test(text)) return Math.max(P.ail.ignite, P.ail.freeze, P.ail.chill, P.ail.shock);
    if (/\bailments?\b/.test(text)) return Math.max(...Object.values(P.ail)) * 0.8;
    let best = 0;
    for (const [key, re] of Object.entries(AIL_WORDS)) if (re.test(text)) best = Math.max(best, P.ail[key]);
    return best;
  };

  /* Tek stat satırının puanı ve hangi kuralla geldiği. 10% = 1 birim (bir "uygun" küçük node ~1). */
  function lineScore(raw, P, def) {
    const text = clean(raw);
    if (!text) return [0, ''];
    const needs = familiesIn(text);
    if (needs.length && !needs.some(f => P.weapons?.has(f))) return [0, ''];   // kullanılmayan silahın bonusu (bütün kurallardan önce)
    if (!P.kind?.minion && NEEDS_MINION.test(text)) return [0, ''];
    if (!P.lifeCost && NEEDS_LIFE_COST.test(text)) return [0, ''];
    const canCrit = P.canCrit ?? 1;
    if (!canCrit && NEEDS_CRIT.test(text)) return [0, ''];
    const n = first(text);
    const sign = /\b(reduced|less)\b/.test(text) || /^-\d/.test(text) ? -1 : 1;
    const unit = n / 10 * sign;
    let m;

    if ((m = text.match(/\+(\d+) to level of all (.+?) skills?/))) {
      const r = qualifier(m[2], P);
      return [+m[1] * 3 * r, 'skill seviyesi'];
    }
    if (/\btraps?\b.*\b(limit|cooldown use)/.test(text) || /\bcooldown use\b/.test(text) && /\btraps?\b/.test(text)) return [3 * P.kind.trap, 'trap limiti / cooldown'];
    if ((m = text.match(/gain (\d+)% of ([a-z ]*?)damage as extra (\w+) damage/))) {
      // Kaynak türü belirtilmemişse ("Damage") her skill'e ek hasar verir; hedef tür skill'in türüyse daha da iyi.
      const source = m[2].trim() ? (relevance(m[2].trim(), P) || 0) : 1;
      return [+m[1] / 10 * 1.0 * Math.min(source, Math.max(relevance(m[3], P) || 0, 0.7)), 'ekstra hasar'];
    }
    if ((m = text.match(/penetrates? (\d+)% (?:of )?(\w+) resistances?/))) return [+m[1] / 10 * 1.1 * (relevance(m[2], P) || 0), _('direnç delme')];
    if (/\bexposure\b/.test(text) && /\b(fire|cold|lightning)\b/.test(text)) return [1.0 * Math.max(...['fire', 'cold', 'lightning'].filter(e => text.includes(e)).map(e => P.elem[e])), _('maruz bırakma')];
    if ((m = text.match(/^adds (\d+) to (\d+) (\w+) damage(?: to (attacks|spells))?/))) {
      // Sabit eklenen hasar: yalnız belirtilen skill türüne işler; element skill'inkiyle aynıysa daha değerli (çarpanlarından yararlanır).
      const kind = m[4] ? (relevance(m[4], P) || 0) : 1;
      const avg = (+m[1] + +m[2]) / 2;
      return [Math.min(6, avg / 6) * kind * (0.6 + 0.4 * (relevance(m[3], P) || 0)), 'eklenen hasar'];
    }
    if (/critical (hit |spell )?(chance|damage bonus)|critical strike|critical hit damage|critical damage/.test(text)) return [unit * 0.75 * (0.25 + 0.75 * P.crit) * canCrit, 'kritik'];

    // "N% increased/more X Damage ...": niteleyici (X) ve sonraki koşul (tail) ilgiye çarpılır.
    if ((m = text.match(/^(?:(.*?) (?:deal|deals|have|has|gain|gains) )?(\d+(?:\.\d+)?)% (increased|reduced|more|less) (.*?)\bdamage\b(.*)$/))
        && !/^\s*(taken|from|as|to|recovered|dealt to|reflected|over time)\b/.test(m[5] || '')) {
      let rel = qualifier(m[4].trim(), P);
      if (m[1]) {                                                                   // "Minions deal …", "Herald Skills deal …"
        const words = m[1].split(' ').filter(w => !['you', 'your', 'the', 'and'].includes(w));
        const subject = words.map(w => relevance(w, P) ?? 0.25);                     // bilinmeyen sözcük ("empowered", "channelling") dar bir durumdur
        rel *= /\b(minions?|companions?)\b/.test(m[1]) ? (P.kind.minion || 0) : subject.length ? Math.min(...subject) : 1;
      }
      const tail = (m[5] || '').trim();
      if (/^with (spells?|attacks?)/.test(tail)) rel = Math.min(rel, relevance(tail.match(/spell|attack/)[0], P) || 0);
      else if (/^with (?!hits)/.test(tail)) rel *= 0.25;                                // "…ile": belirli skill/silah türü
      if (/\b(against|on|from) .*(frozen|chilled|shocked|ignited|burning|bleeding|poisoned)/.test(tail)) {
        const key = Object.keys(AIL_WORDS).find(k => AIL_WORDS[k].test(tail));
        rel *= 0.4 + 0.6 * (key ? P.ail[key] : 0);
      } else if (/\b(against|on|from)\b/.test(tail)) rel *= 0.15;                       // "…karşı": belirli düşman türü
      if (/\b(while|if|when|per|for each|recently|after|during)\b/.test(tail)) rel *= 0.3;   // koşullu
      return [sign * m[2] / 10 * rel * (m[3] === 'more' || m[3] === 'less' ? 1.6 : 1), 'hasar'];
    }
    if (/\bdamage over time\b/.test(text)) return [unit * 0.9 * Math.max(P.ail.ignite, P.ail.bleed, P.ail.poison), 'zamanla hasar'];
    if (/cooldown recovery/.test(text)) return [unit * 0.9 * P.kind.trap + unit * 0.15, 'cooldown'];
    if (/\b(attack speed)\b/.test(text)) return [unit * 0.8 * P.kind.attack, _('saldırı hızı')];
    if (/\bcast speed\b/.test(text)) return [unit * 0.8 * P.kind.spell, _('büyü hızı')];
    if (/\bskill speed\b/.test(text)) return [unit * 0.8 * cap(P.kind.trap + P.kind.spell + P.kind.attack), _('skill hızı')];
    if (/\bpresence\b|\bcompanions?\b|\bminions?\b.*area/.test(text)) return [0, ''];
    if (/area of effect|\barea\b.*\b(increased|more)\b/.test(text)) return [unit * 0.55 * P.kind.aoe, 'alan'];
    if (/\bduration\b/.test(text) && !/ailment/.test(text)) return [unit * 0.25 * P.kind.duration, 'süre'];
    if (/\bprojectile (speed|damage)\b/.test(text)) return [unit * 0.4 * P.kind.projectile, 'mermi'];
    if (/\b(ignit|freez|chill|shock|bleed|poison|ailment|electrocut|shatter|burn)\w*/.test(text)) {
      const r = ailRelevance(text, P);
      const situational = /\b(against|on|while|if|when|per|after|recently|for each)\b/.test(text) ? 0.4 : 1;
      return [(n ? unit : sign) * 0.9 * r * situational, 'ailment'];
    }
    if (/\btraps?\b|\bhazards?\b/.test(text)) {
      const bullet = /^(first|second|third) trap/.test(text) ? 0.5 : 1;   // sıraya bağlı madde işaretli bonuslar
      const core = /damage|cooldown|rearm|surpassing|lucky|trigger|detonat|throw/.test(text) ? 1 : 0.25;   // hız/yavaşlatma gibi yan etkiler az değerli
      const cond = /\b(per|while|when|if)\b/.test(text) ? 0.4 : 1;
      return [(n ? Math.min(unit, 2) || 1 : 1) * 0.9 * bullet * core * cond * Math.max(P.kind.trap, P.kind.hazard), 'trap'];
    }
    if (/\bminions?\b|\bcompanions?\b|\btotems?\b|\bmarks?\b|\bcurse\b|\bwarcry\b|\bshield\b|\bflasks?\b|\bcharm\b/.test(text)) return [0, ''];

    if (/\b(maximum life|maximum energy shield|maximum mana|energy shield|life regeneration|armour|evasion|resistances?|block|deflection|stun threshold|ailment threshold|elemental ailment|life recovery|recovery rate|recoup|leech)\b/.test(text)) {
      const w = /maximum life/.test(text) ? 0.9 : /resistances?/.test(text) ? 0.8 : /maximum mana/.test(text) ? 0.4 : 0.55;
      return [unit * w * def, 'savunma'];
    }
    if (/\+\d+ to (strength|dexterity|intelligence|all attributes|any attribute)/.test(text)) return [unit * 0.25, 'nitelik'];
    return [0, ''];
  }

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

  /* sources'tan (kümedeki ya da dizideki node'lar) target'a en kısa yol: [kaynaktan sonraki ilk node, …, target]; yoksa null.
     allowed(id) ara node'lar için; target'a her zaman girilebilir ama ondan öteye geçilmez. */
  function shortestPath(graph, sources, target, allowed) {
    const from = new Set(sources);
    if (from.has(target)) return [];
    const prev = new Map(), queue = [...from];
    for (let i = 0; i < queue.length; i++) {
      const id = queue[i];
      for (const next of graph.get(id) || []) {
        if (from.has(next) || prev.has(next)) continue;
        if (next !== target && !allowed(next)) continue;
        prev.set(next, id);
        if (next === target) {
          const path = [];
          for (let at = target; !from.has(at); at = prev.get(at)) path.unshift(at);
          return path;
        }
        queue.push(next);
      }
    }
    return null;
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

  /* Zorunlu keystone'un yolunu sıraya bir kontrol noktasında biteceği yere ekler: m = o kontrol noktasındaki toplam puan - yol uzunluğu.
     Önek bağlantılı kalır (yol sınıf başlangıcına ya da önceki node'lara bağlıdır; sonrakiler yalnızca daha geç gelir). */
  function insertKeystone(order, key, ctx) {
    const { graph, start, allowed, budget, checkpoints } = ctx;
    if (order.includes(key)) return { order, ok: true, at: order.indexOf(key) + 1, cost: 0 };
    const full = shortestPath(graph, [start], key, allowed);
    if (!full) return { order, ok: false };
    // Yolu sığdırıp ~8 puan pay bırakan ilk kontrol noktası; sığmıyorsa bütçe sonu.
    let end = budget;
    for (const level of checkpoints) { const p = pointsAt(level); if (p >= full.length + 8 && p <= budget) { end = p; break; } }
    const m = Math.max(0, Math.min(order.length, end - full.length));
    const path = shortestPath(graph, [start, ...order.slice(0, m)], key, allowed);
    if (!path || m + path.length > budget) return { order, ok: false };
    const onPath = new Set(path);
    const next = [...order.slice(0, m), ...path, ...order.slice(m).filter(id => !onPath.has(id))].slice(0, budget);
    return { order: next, ok: next.includes(key), at: m + path.length, cost: path.length };
  }

  /* Mücevher soketini yola ekler: soketin yolu, sıradaki node'lardan ona en erken bağlanan node'un hemen arkasına girer. Böylece her önek bağlantılı
     kalır ve soket yola en yakın olduğu yerde (genellikle 1-5 ek puana) alınır. Ek puan bütçeden düşer (sıranın sonundaki node'lar gider). */
  function insertSocket(order, id, ctx) {
    const { graph, start, allowed, budget } = ctx;
    if (order.includes(id)) return { order, ok: true, at: order.indexOf(id) + 1, cost: 0 };
    // Önce tüm sırayı kaynak alıp en kısa yolu dener; bağlantı sıranın sonlarında kalır ve yol bütçeye sığmazsa sırayı kısaltıp (daha erken bir noktadan, daha uzun ama
    // sığan bir yolla) yeniden dener.
    for (let m = order.length; m >= 0; m = m > 12 ? m - 4 : m - 1) {
      const path = shortestPath(graph, [start, ...order.slice(0, m)], id, allowed);
      if (!path || !path.length) continue;
      let pos = Infinity;                                      // yolun ilk node'una komşu kaynaklardan en erkeni
      for (const n of graph.get(path[0]) || []) {
        const at = n === start ? 0 : order.slice(0, m).includes(n) ? order.indexOf(n) + 1 : Infinity;
        if (at < pos) pos = at;
      }
      if (pos === Infinity || pos + path.length > budget) continue;
      const onPath = new Set(path);
      const next = [...order.slice(0, pos), ...path, ...order.slice(pos).filter(x => !onPath.has(x))].slice(0, budget);
      return { order: next, ok: next.includes(id), at: pos + path.length, cost: path.length };
    }
    return { order, ok: false };
  }

  /* Ana giriş. opts: { data, graph, cls (sınıf nesnesi), asc (ascendancy nesnesi ya da null), profile, defense (0..1),
       budget (ana ağaç puanı), ascBudget, exclude: Set<id>, force: [keystone ya da mücevher soketi kimliği] (yola zorla eklenir), checkpoints: [seviye] }
     Döner: { order, ascOrder, score: id -> puan, why: id -> [[satır, puan]], forced: [{ id, ok, at, cost }] } */
  function plan(opts) {
    const { data, cls, asc, graph, exclude = new Set() } = opts;
    // Life maliyeti ağaçtan da gelebilir: seçilen keystone (Blood Magic) ya da ascendancy'nin bunu veren node'u.
    const givesLifeCost = id => statsOf(data, cls, asc, id).some(line => LIFE_COST_SOURCE.test(line));
    const fromTree = (opts.force || []).some(id => data.nodes[id]?.t === 'keystone' && givesLifeCost(id))
      || (!!asc && Object.keys(data.nodes).some(id => data.nodes[id].a === asc.id && data.nodes[id].t === 'notable' && givesLifeCost(id)));
    const noCrit = (opts.force || []).some(id => data.nodes[id]?.t === 'keystone' && statsOf(data, cls, asc, id).some(line => /never deal critical/i.test(line)));   // Resolute Technique
    const P = { ...opts.profile, ...(fromTree ? { lifeCost: true } : {}), ...(noCrit ? { canCrit: 0 } : {}) };
    const def = opts.defense ?? 0.35, cache = new Map();
    const scoreOf = id => {
      if (cache.has(id)) return cache.get(id).total;
      const node = data.nodes[id], lines = [];
      let total = 0;
      for (const line of statsOf(data, cls, asc, id)) {
        const [s, rule] = lineScore(line, P, def);
        if (Math.abs(s) > 0.001) { total += s; lines.push([line, +s.toFixed(2), rule]); }
      }
      if (node.t === 'notable' && node.a && total > 0.5) total += 1.2;   // ascendancy notable'ları güçlüdür
      if (exclude.has(id)) total = -1;
      cache.set(id, { total, lines });
      return total;
    };
    const mainAllowed = id => { const n = data.nodes[id]; return !n.a && n.t !== 'keystone' && n.t !== 'mastery' && n.t !== 'classStart' && !n.parent && !exclude.has(id); };
    let order = grow(graph, data, [cls.start], mainAllowed, scoreOf, opts.budget || 0);
    const forced = [];
    for (const key of opts.force || []) {
      const kind = data.nodes[key]?.t;
      if ((kind !== 'keystone' && kind !== 'jewel') || exclude.has(key)) continue;
      const ctx = { graph, start: cls.start, budget: opts.budget || 0, checkpoints: opts.checkpoints || [10, 20, 30, 50, 70, 90], allowed: id => mainAllowed(id) };
      const done = kind === 'jewel' ? insertSocket(order, key, ctx) : insertKeystone(order, key, ctx);
      order = done.order;
      forced.push({ id: key, ok: done.ok, at: done.at, cost: done.cost });
    }
    let ascOrder = [];
    if (asc && opts.ascBudget) {
      const ascAllowed = id => { const n = data.nodes[id]; return n.a === asc.id && n.t !== 'mastery' && !n.parent && !exclude.has(id); };
      ascOrder = grow(graph, data, [asc.start], ascAllowed, scoreOf, opts.ascBudget);
    }
    const why = {};
    for (const id of [...order, ...ascOrder]) why[id] = cache.get(id)?.lines || (scoreOf(id), cache.get(id).lines);
    return { order, ascOrder, score: id => cache.get(id)?.total ?? scoreOf(id), why, forced };
  }

  /* Ascendancy önerisi: sınıfın her ascendancy'si için 8 puanlık planın toplam puanı; en yüksek öne. */
  function rankAscendancies(opts) {
    const out = [];
    for (const asc of opts.cls.asc || []) {
      const result = plan({ ...opts, asc, budget: 0, ascBudget: 8 });
      const total = result.ascOrder.reduce((sum, id) => sum + Math.max(0, result.score(id)), 0);
      out.push({ asc, total, notables: result.ascOrder.filter(id => opts.data.nodes[id].t === 'notable') });
    }
    return out.sort((a, b) => b.total - a.total);
  }

  /* Seviyeye göre toplam pasif puan (seviye-1 + görev puanları) ve ascendancy puanı: YAKLAŞIK değerler. */
  const QUEST = [[1, 0], [10, 0], [20, 2], [30, 4], [40, 8], [50, 12], [60, 17], [70, 23], [80, 24]];
  function pointsAt(level) {
    let quest = 0;
    for (const [lv, q] of QUEST) if (level >= lv) quest = q;
    return Math.max(0, level - 1 + quest);
  }
  const ASC_STEPS = [[30, 2], [45, 4], [65, 6], [80, 8]];
  function ascPointsAt(level) {
    let p = 0;
    for (const [lv, q] of ASC_STEPS) if (level >= lv) p = q;
    return p;
  }

  globalThis.Planner = { profile, plan, makeGraph, lineScore, rankAscendancies, pointsAt, ascPointsAt, statsOf, shortestPath, orderNodes };
  if (typeof module !== 'undefined') module.exports = globalThis.Planner;
})();
