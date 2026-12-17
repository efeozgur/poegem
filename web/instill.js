/* Instilling hesaplayıcı (/instill): amulet için 3 duygulu (Liquid Emotion) tarifler. Veri: data/anoints.json (tools/build_anoints.py, GGG resmi ağaç verisi).
   Çekirdek (plan, ireEquivalent, effectivePrices, cost, permutations) saf fonksiyonlardır ve Node'da da çalışır (tests/instill.test.js).
   Kurallar: tarif SIRALI üçlüdür (permütasyon); kademe 1-10 zincirinde 3 duygu bir üst kademeye yükseltilir (bench); Potent duygular yükseltilemez.
   Bench ve Ancient/Potent istisnaları veriden okunmaz, oyun rehberlerine dayanır; arayüzde böyle yazılıdır. */
(() => {
  const TIERED = ['ire', 'guilt', 'greed', 'paranoia', 'envy', 'disgust', 'despair', 'fear', 'suffering', 'isolation'];   // dizin + 1 = kademe
  const POTENT = ['melancholy', 'ferocity', 'contempt'];
  const tierOf = id => TIERED.indexOf(id) + 1;                    // 0: Potent (kademesiz)
  const whole = n => Math.max(0, Math.floor(+n || 0));

  /* Stoktan tarif üretilebilir mi? Talep yukarıdan aşağı yayılır: en yüksek kademeden başlayıp her kademede önce eldeki stok kullanılır,
     eksik kalan d adet için bir alt kademeden 3d adet istenir. Kademeleri bağımsız "en çok kaç tane olur" dizisiyle karşılaştırmak, hem N hem N+1
     isteyen tariflerde (örn. Paranoia, Paranoia, Ire) aynı stoğu iki kez saymaya yol açar; burada her birim tek bir yerde harcanır.
     Dönüş: { ok, use: {duygu: stoktan harcanan}, lack: {duygu: eksik adet}, steps: [{from, to, make, spend}] (bench adımları, düşük kademeden yükseğe) } */
  function plan(stock, recipe, bench) {
    const need = {};
    for (const e of recipe) need[e] = (need[e] || 0) + 1;
    const have = e => whole(stock[e]);
    const use = {}, lack = {}, steps = [];
    for (const e of Object.keys(need)) {
      if (bench && tierOf(e) > 0) continue;                       // bench'teki kademeli duygular aşağıda
      use[e] = Math.min(have(e), need[e]);
      if (have(e) < need[e]) lack[e] = need[e] - have(e);
    }
    if (bench) {
      let carry = 0;
      for (let t = 10; t >= 1; t--) {
        const e = TIERED[t - 1], demand = (need[e] || 0) + carry, used = Math.min(have(e), demand), deficit = demand - used;
        if (used) use[e] = used;
        carry = 0;
        if (deficit > 0) {
          if (t === 1) lack[e] = deficit;                         // Ire'dan aşağısı yok
          else { steps.push({ from: TIERED[t - 2], to: e, make: deficit, spend: 3 * deficit }); carry = 3 * deficit; }
        }
      }
    }
    return { ok: !Object.keys(lack).length, use, lack, steps: steps.reverse() };
  }

  // Tarifin Ire eşdeğeri: kademe t, 3^(t-1) Ire eder. Potent duygular dönüştürülemediği için ayrı sayılır.
  function ireEquivalent(recipe) {
    let ire = 0, potent = 0;
    for (const e of recipe) { const t = tierOf(e); if (t) ire += 3 ** (t - 1); else potent++; }
    return { ire, potent };
  }

  // Duygu başına en ucuz edinme fiyatı: kademe t için min(piyasa fiyatı, 3 x kademe t-1'in en ucuz fiyatı). Fiyatı bilinmeyen kademe null.
  function effectivePrices(prices) {
    const p = id => { const v = +prices[id]; return Number.isFinite(v) && v > 0 ? v : null; };
    const eff = {};
    let prev = null;
    TIERED.forEach(id => {
      let best = p(id);
      if (prev !== null) best = best === null ? 3 * prev : Math.min(best, 3 * prev);
      eff[id] = best;
      prev = best;
    });
    POTENT.forEach(id => { eff[id] = p(id); });
    return eff;
  }

  // Tarifin maliyeti: direct = her duyguyu piyasadan almak, best = gerektiğinde alt kademeleri 3:1 yükselterek, saving = fark.
  function cost(recipe, prices) {
    const eff = effectivePrices(prices), p = id => { const v = +prices[id]; return Number.isFinite(v) && v > 0 ? v : null; };
    const direct = recipe.every(e => p(e) !== null) ? recipe.reduce((s, e) => s + p(e), 0) : null;
    const best = recipe.every(e => eff[e] !== null) ? recipe.reduce((s, e) => s + eff[e], 0) : null;
    return { direct, best, saving: direct !== null && best !== null ? direct - best : null,
      viaBench: recipe.map(e => eff[e] !== null && (p(e) === null || eff[e] < p(e))) };
  }

  const key = recipe => recipe.join('|');
  // Aynı üç duygunun farklı sıralamaları (tekrarlar elenir): sıranın önemini göstermek için.
  function permutations(recipe) {
    const [a, b, c] = recipe, all = [[a, b, c], [a, c, b], [b, a, c], [b, c, a], [c, a, b], [c, b, a]];
    return all.filter((r, i) => all.findIndex(x => key(x) === key(r)) === i);
  }

  const core = { TIERED, POTENT, tierOf, plan, ireEquivalent, effectivePrices, cost, permutations, key };
  globalThis.Instill = core;
  if (typeof module !== 'undefined') module.exports = core;
  if (typeof document === 'undefined') return;

  /* ================= arayüz ================= */
  const KEY = 'poegems.instill';
  const DEFAULTS = { inv: {}, prices: {}, unit: '', bench: true, only: false, instillOnly: true, noPotent: false, sort: 'name', banner: true };
  let st = { ...DEFAULTS }, data = null, loading = null, shown = 40, query = '', slots = ['', '', ''], usage = {};
  try { st = { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch { /* kayıt yoksa varsayılanlar */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch { /* kalıcı olmasa da çalışır */ } };
  const NOTE = _('Tarifler Grinding Gear Games\'in resmi pasif ağaç verisinden gelir. Bench (3:1), Potent ve Ancient kuralları veride yoktur, oyun rehberlerine dayanır; oyunda doğrula.');
  const name = id => id[0].toUpperCase() + id.slice(1);
  const emotionInfo = id => data.emotions.find(e => e.id === id);
  const fmt = n => n === null ? '-' : Number.isInteger(n) ? n.toLocaleString(SITE_LANG === 'en' ? 'en-US' : 'tr-TR') : n.toLocaleString(SITE_LANG === 'en' ? 'en-US' : 'tr-TR', { maximumFractionDigits: 2 });
  const anyStock = () => Object.values(st.inv).some(v => whole(v) > 0);
  const tierColor = id => { const t = tierOf(id); return t ? `hsl(${210 - t * 17} 60% ${46 + t * 1.5}%)` : 'hsl(42 75% 52%)'; };

  const load = () => loading ||= fetch('/api/anoints').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
    data = d;
    usage = {};
    for (const n of d.notables) {
      n.hay = foldTr([n.name, ...n.stats, ...n.tr.filter(Boolean)].join(' '));
      for (const e of new Set(n.recipe)) usage[e] = (usage[e] || 0) + 1;
    }
  }).catch(e => { loading = null; throw e; });

  // Duygu simgesi (üzerine gelince bilgi penceresi açılır). Simge dosyası yoksa renkli yazı rozeti gösterilir.
  const emotionIcon = (id, size = 40, index = 0) => {
    const info = data && emotionInfo(id), t = tierOf(id);
    const node = el('span', { className: 'in-ico', tabIndex: 0, ariaLabel: info?.name || name(id), style: `--c:${tierColor(id)};--s:${size}px` });
    node.dataset.emotion = id;
    node.append(info?.icon ? el('img', { src: info.icon, alt: '', loading: 'lazy' }) : el('span', { className: 'in-ico-text', textContent: name(id) + (t ? '' : ' ★') }));
    if (index) node.append(el('small', { className: 'in-ico-n', textContent: String(index) }));
    return node;
  };
  // Notable metni: EN'de hover çevirili t(), TR'de hazır Türkçe (yoksa İngilizce).
  const statLine = (n, i) => lang === 'tr' && n.tr[i] ? el('div', { className: 'line' }, el('span', { className: 'tx' }, ...marked(n.tr[i]))) : el('div', { className: 'line' }, t(n.stats[i]));

  /* ---- simge üzerine gelince bilgi penceresi ---- */
  const tip = el('div', { className: 'in-tip', hidden: true, role: 'tooltip' });
  let tipFor = null;
  function tipView(id) {
    const info = emotionInfo(id), t = tierOf(id);
    const lines = [el('b', { className: 'in-tip-name', textContent: info.name, style: `color:${tierColor(id)}` }),
      el('div', { className: 'sub', textContent: t ? _('Liquid Emotion · Kademe {0}', t) : _('Potent Liquid Emotion') }),
      el('p', { textContent: _('Amulete bir notable işlemek (instill) için kullanılır.') })];
    if (t) {
      lines.push(el('p', { textContent: _('Ire eşdeğeri: {0}', fmt(3 ** (t - 1))) }));
      if (t < 10) lines.push(el('p', { textContent: _('Bench: 3 tanesi 1 {0} eder.', name(TIERED[t])) }));
      if (t > 1) lines.push(el('p', { textContent: _('1 tanesi için bench\'te 3 {0} gerekir.', name(TIERED[t - 2])) }));
    } else {
      lines.push(el('p', { textContent: _('Yükseltilemez ve bench\'ten çıkmaz.') }));
    }
    lines.push(el('p', { className: 'sub', textContent: _p(usage[id] || 0, '{0} tarifte geçer') + ' · ' + _('Stokun: {0}', whole(st.inv[id])) }));
    return lines;
  }
  function showTip(target, x, y) {
    if (!data) return;
    const id = target.dataset.emotion;
    if (tipFor !== target) { tip.replaceChildren(...tipView(id)); tipFor = target; }
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight, rect = target.getBoundingClientRect();
    const left = Math.min(innerWidth - w - 8, Math.max(8, (x || rect.left) + 14));
    const top = (y || rect.bottom) + 16 + h > innerHeight ? Math.max(8, (y || rect.top) - h - 12) : (y || rect.bottom) + 16;
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  }
  const hideTip = () => { tip.hidden = true; tipFor = null; };
  if (!window.__instillTip) {
    window.__instillTip = true;
    document.body.append(tip);
    document.addEventListener('mouseover', e => { const t = e.target.closest?.('.in-ico'); if (t) showTip(t, e.clientX, e.clientY); else hideTip(); });
    document.addEventListener('mousemove', e => { if (!tip.hidden && tipFor && e.target.closest?.('.in-ico') === tipFor) showTip(tipFor, e.clientX, e.clientY); });
    document.addEventListener('focusin', e => { const t = e.target.closest?.('.in-ico'); if (t) showTip(t); });
    document.addEventListener('focusout', hideTip);
    document.addEventListener('click', e => { const t = e.target.closest?.('.in-ico'); if (t && matchMedia('(pointer: coarse)').matches) showTip(t); else if (!t) hideTip(); });
    document.addEventListener('scroll', hideTip, { passive: true, capture: true });
  }

  function stepsView(result) {
    if (!result.steps.length) return null;
    return el('details', { className: 'in-steps' }, el('summary', { textContent: _('Bench adımları (alttan üste sırayla)') }),
      el('ol', {}, ...result.steps.map(s => el('li', { textContent: `${s.spend}× ${name(s.from)} → ${s.make}× ${name(s.to)}` }))));
  }

  function card(n) {
    const eq = ireEquivalent(n.recipe), c = cost(n.recipe, st.prices), has = anyStock(), result = has ? plan(st.inv, n.recipe, st.bench) : null;
    const status = !has ? null : result.ok
      ? el('span', { className: 'in-badge ok', textContent: result.steps.length ? _('Bench ile üretilebilir') : _('Üretilebilir') })
      : el('span', { className: 'in-badge no', title: st.bench ? _('Bench ile bile karşılanamayan: eksik kısım en düşük kademe (Ire) cinsinden') : _('Stoğunda eksik olan'), textContent: _('Eksik: ') + Object.entries(result.lack).map(([e, k]) => `${k}× ${name(e)}${st.bench && e === 'ire' ? _(' eşdeğeri') : ''}`).join(', ') });
    const unit = st.unit ? ' ' + st.unit : '';
    const money = c.best === null ? null : el('span', { className: 'in-cost', textContent: _('Piyasa: {0}', fmt(c.best) + unit) },
      c.saving !== null && c.saving > 0.005 ? el('small', { className: 'in-save', title: _('Alt kademeleri bench\'te 3:1 yükseltmek doğrudan almaktan ucuz'), textContent: _(' (doğrudan {0}, bench ile {1} tasarruf)', fmt(c.direct), fmt(c.saving)) }) : null);
    return el('article', { className: 'in-card' },
      el('div', { className: 'in-main' },
        el('div', { className: 'in-head' }, el('strong', { textContent: n.name }),
          n.instillOnly ? el('span', { className: 'in-badge only', title: _('Ağaçta yok, yalnız instill ile alınır'), textContent: _('Yalnız instill') }) : null,
          n.requiresPotent ? el('span', { className: 'in-badge potent', title: _('Potent duygu ister: yükseltilemez, bench\'ten çıkmaz'), textContent: 'Potent' }) : null, status),
        ...n.stats.map((_s, i) => statLine(n, i)),
        el('div', { className: 'in-meta sub' }, eq.potent ? _('Ire eşdeğeri: {0} + {1} Potent', fmt(eq.ire), eq.potent) : _('Ire eşdeğeri: {0}', fmt(eq.ire)), money ? ' · ' : '', money),
        result?.ok ? stepsView(result) : null),
      el('div', { className: 'in-recipe', ariaLabel: _('Tarif (sırayla)') }, ...n.recipe.map((e, i) => emotionIcon(e, 38, i + 1))));
  }

  async function open() {
    const host = $('instill-body');
    host.replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
    try { await load(); } catch { return host.replaceChildren(el('p', { className: 'hint', textContent: _('Tarif verisi yüklenemedi (data/anoints.json yok olabilir: python -I tools/build_anoints.py).') })); }
    const byRecipe = new Map(data.notables.map(n => [key(n.recipe), n]));
    const list = el('div', { className: 'in-list' }), count = el('p', { className: 'sub' }), sim = el('div', { className: 'in-panel in-sim' });
    const invBox = el('div', { className: 'in-panel in-inv' }), banner = el('div');
    const ALL = [...TIERED, ...POTENT];

    const matches = () => {
      const words = foldTr(query.trim()).split(/\s+/).filter(Boolean);
      let rows = data.notables.filter(n => (st.instillOnly || !n.instillOnly) && (!st.noPotent || !n.requiresPotent) && words.every(w => n.hay.includes(w)));
      if (st.only) rows = rows.filter(n => plan(st.inv, n.recipe, st.bench).ok);
      const val = n => st.sort.startsWith('ire') ? ireEquivalent(n.recipe).ire + (ireEquivalent(n.recipe).potent ? 1e9 : 0) : cost(n.recipe, st.prices).best ?? Infinity;
      if (st.sort === 'name') return rows;                         // veri zaten adla sıralı
      const dir = st.sort.endsWith('desc') ? -1 : 1;
      return rows.map(n => [n, val(n)]).sort((a, b) => (a[1] === b[1] ? 0 : a[1] === Infinity ? 1 : b[1] === Infinity ? -1 : dir * (a[1] - b[1]))).map(x => x[0]);
    };
    const paintList = () => {
      const rows = matches();
      count.textContent = _('{0} tarif', rows.length) + (anyStock() ? '' : _(' (stok girersen hangilerinin üretilebildiği görünür)'));
      list.replaceChildren(...rows.slice(0, shown).map(n => card(n)),
        ...(rows.length > shown ? [el('button', { className: 'chip', textContent: _('Daha fazla göster ({0})', rows.length - shown), onclick: () => { shown += 40; paintList(); } })] : []));
    };
    // Stok: simge + oyundaki ad + −/adet/+ (ızgara). Aria etiketi kısa ad kullanır.
    const stepper = id => {
      const input = el('input', { type: 'number', min: 0, max: 99999, className: 'in-n', ariaLabel: `${name(id)} adedi`, value: whole(st.inv[id]) || '' });
      const set = v => { st.inv[id] = whole(v); input.value = st.inv[id] || ''; save(); shown = 40; paintList(); paintSim(); };
      input.oninput = () => { st.inv[id] = whole(input.value); save(); paintList(); paintSim(); };
      return el('div', { className: 'in-slot' }, emotionIcon(id, 44),
        el('div', { className: 'in-slot-body' }, el('span', { className: 'in-ename', textContent: emotionInfo(id).name }),
          el('div', { className: 'in-row' }, el('button', { className: 'mini', textContent: '−', ariaLabel: _('Azalt'), onclick: () => set(whole(st.inv[id]) - 1) }), input,
            el('button', { className: 'mini', textContent: '+', ariaLabel: _('Artır'), onclick: () => set(whole(st.inv[id]) + 1) }))));
    };
    const priceInput = id => {
      const input = el('input', { type: 'number', min: 0, step: 'any', className: 'in-n', ariaLabel: _('{0} fiyatı', name(id)), value: st.prices[id] || '' });
      input.oninput = () => { st.prices[id] = input.value === '' ? '' : +input.value; save(); paintList(); };
      return el('div', { className: 'in-row' }, emotionIcon(id, 28), el('span', { className: 'in-pname', textContent: name(id) }), input);
    };
    const paintInv = () => {
      const unit = el('input', { className: 'box in-unit', value: st.unit, placeholder: _('Birim (örn. Exalted, Divine)'), maxLength: 16, ariaLabel: _('Fiyat birimi') });
      unit.oninput = () => { st.unit = unit.value; save(); paintList(); };
      invBox.replaceChildren(
        el('h3', { className: 'syn-h', textContent: _('Stokun') }),
        el('div', { className: 'in-rows' }, ...ALL.map(stepper)),
        el('div', { className: 'in-invtools' },
          el('label', { className: 'in-check' }, el('input', { type: 'checkbox', checked: st.bench, onchange: e => { st.bench = e.target.checked; save(); paintList(); } }),
            _(' Bench kullan (3 duygu → 1 üst kademe)')),
          el('button', { className: 'chip', textContent: _('Stoğu temizle'), onclick: () => { st.inv = {}; save(); paintInv(); paintList(); paintSim(); } })),
        el('details', { className: 'in-prices' }, el('summary', { textContent: _('Fiyatlar (isteğe bağlı)') }),
          el('p', { className: 'sub', textContent: _('Duygu başına piyasa fiyatını gir; hesaplayıcı alt kademeleri 3:1 yükseltmenin daha ucuz olduğu yerleri bulur. Fiyat sitede kayıtlı değil, tarayıcında saklanır.') }),
          unit, el('div', { className: 'in-pricegrid' }, ...ALL.map(priceInput)),
          el('button', { className: 'chip', textContent: _('Fiyatları temizle'), onclick: () => { st.prices = {}; save(); paintInv(); paintList(); } })));
    };
    // Ters arama: üç yuvaya sırayla duygu koy, hangi notable çıkıyor.
    const paintSim = () => {
      const selects = slots.map((v, i) => {
        const s = el('select', { ariaLabel: _('{0}. yuva', i + 1), onchange: () => { slots[i] = s.value; paintSim(); } },
          el('option', { value: '', textContent: _('{0}. yuva', i + 1) }), ...ALL.map(id => el('option', { value: id, textContent: name(id) })));
        s.value = v;
        return el('div', { className: 'in-slotpick' }, v ? emotionIcon(v, 36, i + 1) : el('span', { className: 'in-ico empty', textContent: String(i + 1) }), s);
      });
      const full = slots.every(Boolean), hit = full ? byRecipe.get(key(slots)) : null;
      const others = full ? permutations(slots).filter(r => key(r) !== key(slots)) : [];
      put(sim, el('h3', { className: 'syn-h', textContent: _('Yuva simülatörü') }),
        el('div', { className: 'in-slots' }, ...selects.flatMap((s, i) => [i ? el('span', { className: 'in-arrow', textContent: '→' }) : null, s])),
        !full ? el('p', { className: 'sub', textContent: _('Üç yuvayı sırayla doldur.') })
          : hit ? card(hit) : el('p', { className: 'hint', textContent: _('Bu sıra için tarif yok.') }),
        others.length ? el('div', { className: 'sub' }, el('b', { textContent: _('Sırayı değiştirirsen: ') }),
          ...others.map(r => el('div', { className: 'in-other' }, ...r.map((e, i) => emotionIcon(e, 22, 0)), ' : ', el('em', { textContent: byRecipe.get(key(r))?.name || _('tarif yok') })))) : null);
    };
    const paintBanner = () => banner.replaceChildren(...(st.banner ? [el('div', { className: 'in-banner', role: 'note' },
      el('button', { className: 'mini', textContent: '✕', ariaLabel: _('Kapat'), title: _('Kapat'), onclick: () => { st.banner = false; save(); paintBanner(); } }),
      el('p', {}, el('b', { textContent: _('Sıra önemlidir. ') }), _('Corrupted, Mirrored ve Sanctified amuletler instill edilemez. Ağaçta zaten aldığın bir notable\'ı instill etmek ek etki vermez. Mevcut instill silinemez, yalnız yeni bir tarifle üzerine yazılır. Sınıf başlangıç notable\'ları tariflerde yoktur.')),
      el('p', { className: 'sub', textContent: _('Potent duygular yükseltilemez ve bench\'ten çıkmaz, Ancient duygular yalnız Time-Lost mücevherlerde çalışır (amulette değil). 1.0\'da duygular Waystone\'a uygulanmaz (0.5.4 mekaniğiydi).') }))] : []));

    const search = el('input', { className: 'box', value: query, autocomplete: 'off', ariaLabel: _('Notable ara'), placeholder: _('Notable adı ya da etki ara (örn. Critical, Movement Speed, kritik)') });
    search.oninput = () => { query = search.value; shown = 40; paintList(); };
    const check = (label, field) => el('label', { className: 'in-check' }, el('input', { type: 'checkbox', checked: st[field], onchange: e => { st[field] = e.target.checked; save(); shown = 40; paintList(); } }), ' ' + label);
    const sort = el('select', { ariaLabel: _('Sıralama'), onchange: () => { st.sort = sort.value; save(); shown = 40; paintList(); } },
      ...[['name', _('Sıra: ad (A-Z)')], ['ire', _('Sıra: Ire eşdeğeri (ucuzdan)')], ['ire-desc', _('Sıra: Ire eşdeğeri (pahalıdan)')], ['price', _('Sıra: piyasa maliyeti (ucuzdan)')], ['price-desc', _('Sıra: piyasa maliyeti (pahalıdan)')]]
        .map(([v, l]) => el('option', { value: v, textContent: l })));
    sort.value = st.sort;
    const tools = el('div', { className: 'in-tools' }, check(_('Yalnız üretilebilenler'), 'only'), check(_('Yalnız-instill notable\'ları göster'), 'instillOnly'), check(_('Potent tarifleri gizle'), 'noPotent'), sort);

    paintInv(); paintSim(); paintBanner(); paintList();
    host.replaceChildren(banner, el('div', { className: 'in-top' }, invBox, sim),
      el('p', { className: 'sub in-total', textContent: _('{0} tarif · {1} yalnız instill ile alınır', data.notables.length, data.notables.filter(n => n.instillOnly).length) }),
      el('div', { className: 'in-searchwrap' }, search), tools, count, list,
      el('p', { className: 'sub syn-note', textContent: NOTE }));
  }
  window.openInstill = open;
})();
