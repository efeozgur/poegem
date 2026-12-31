/* /hesaplayici sayfası: Silah DPS Hesaplayıcı (hesap weapondps.js'te). İki silah, oyundaki eşya kartı düzeninde: her hasar satırının DPS'i
   satırın yanında, sonuç kartın tepesinde büyük yazar. Tooltip'teki son değerlerle çalışır; tam build DPS'i değildir. */
const openCalculator = (() => {
  const W = WeaponDps, SIDES = ['a', 'b'], sideName = side => side === 'a' ? _('Silah A') : _('Silah B');
  // Alan adları oyundaki İngilizce adlardır; iki dilde aynı.
  const DAMAGE = [['physical', 'Physical Damage'], ['cold', 'Cold Damage'], ['fire', 'Fire Damage'], ['lightning', 'Lightning Damage']];
  const OTHER = [['attacksPerSecond', 'Attacks per Second'], ['skillDamageEffectiveness', 'Skill Damage Effectiveness %'], ['criticalChance', 'Critical Chance %'], ['criticalHitMultiplier', 'Critical Hit Multiplier']];
  const STEPS = [['averagePhysical', _('Ortalama Fiziksel Vuruş')], ['rawHit', _('Toplam Ham Vuruş')], ['rawDps', _('Toplam Ham DPS')], ['skillAdjustedDps', _('Skill Sonrası DPS')]];
  const VERSUS = [['criticalAdjustedDps', _('Crit Hesaplı DPS'), _('crit hesaplı DPS')], ['physicalDps', _('Fiziksel DPS'), _('fiziksel DPS')],
    ['rawDps', _('Toplam Ham DPS'), _('toplam ham DPS')], ['skillAdjustedDps', _('Skill Sonrası DPS'), _('skill sonrası DPS')]];
  const DEFAULT_ART = { a: 'Viper\'s Pledge', b: 'Winter\'s Bite' };
  const two = n => (Math.round((n + 1e-9) * 100) / 100).toFixed(2), one = n => (Math.round((n + 1e-9) * 10) / 10).toFixed(1);
  const fieldText = (field, value) => field === 'attacksPerSecond' || field === 'criticalHitMultiplier' ? Number(value).toFixed(2) : String(value);
  const panels = {};
  let brutality, note, versus, status, screen, comparing = false, timer = 0, art = new Map(), active = null, fresh = true, gems, root, limits;   // gems: seçilen skill ve support'lar (weapongems.py); active: tuş takımının yazdığı kutu

  // Resim: yazılan ad bir unique ya da taban silahın adıysa onunki, değilse kartın kendi hançeri.
  function picture(side) {
    const p = panels[side], src = art.get(p.name.value.trim().toLowerCase()) || art.get((p.base || '').toLowerCase()) || art.get(DEFAULT_ART[side].toLowerCase()) || '';
    p.img.hidden = !src;
    if (src && p.img.getAttribute('src') !== src) p.img.src = src;
  }

  function panel(side) {
    const inputs = {}, errors = {}, values = {}, id = key => `wc-${side}-${key}`;
    const label = el('label', { htmlFor: id('name'), textContent: _('Silah adı') }), name = el('input', { id: id('name'), maxLength: 60, autocomplete: 'off', spellcheck: false });
    const head = el('h2', { id: id('title'), textContent: sideName(side) }), img = el('img', { alt: '', hidden: true });
    const number = (key, labelled) => {
      const input = inputs[key] = el('input', { id: id(key), className: 'wc-num', inputMode: 'decimal', autocomplete: 'off', maxLength: 12, value: fieldText(key, W.DEFAULTS[key]) });
      errors[key] = el('small', { id: id(key) + '-err', className: 'wc-err', hidden: true });
      if (labelled) input.setAttribute('aria-labelledby', labelled);
      input.setAttribute('aria-describedby', errors[key].id);
      input.dataset.side = side;
      input.dataset.key = key;
      input.addEventListener('input', () => { fresh = false; update(); });
      input.addEventListener('focus', () => { active = input; fresh = true; input.select(); mark(); });
      input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); equals(); } });
      return input;
    };
    const rows = DAMAGE.map(([type, text]) => {
      const row = el('div', { className: 'wc-line k-' + type }, el('span', { id: id(type), className: 'wc-name', textContent: text }),
        number(type + 'Min', `${id(type)} ${id('min')}`), number(type + 'Max', `${id(type)} ${id('max')}`), values[type + 'Dps'] = el('b'));
      return [row, errors[type + 'Min'], errors[type + 'Max']];
    }).flat();
    const paste = el('textarea', { id: id('paste'), rows: 1, spellcheck: false, autocomplete: 'off' }), said = el('p', { className: 'wc-read', hidden: true });
    said.setAttribute('role', 'status');
    paste.addEventListener('input', () => { if (receive(side, paste.value) || /\n/.test(paste.value)) paste.value = ''; });
    const sum = el('p', { className: 'wc-expr' });
    const total = values.criticalAdjustedDps = el('b', { className: 'wc-total' }), lead = el('span', { className: 'wc-lead', textContent: _('▲ daha yüksek'), hidden: true });
    const unit = el('span', { className: 'wc-unit' }), parts = el('div', { className: 'wc-parts', hidden: true });
    const bar = el('div', { className: 'wc-mix', ariaHidden: 'true' }, ...DAMAGE.map(([type]) => el('i', { className: 'k-' + type })));
    const box = el('section', { className: 'wc-card' },
      el('header', {}, el('div', { className: 'wc-art' }, img),
        el('div', { className: 'wc-sum' }, el('div', { className: 'wc-side' }, head, lead), sum, total, unit, bar)),
      el('div', { className: 'wc-paste' }, el('label', { htmlFor: paste.id, textContent: _('Silahı yapıştır') }), paste, el('small', { textContent: _('Oyunda silahın üstüne gel, Ctrl+C. Sonra burada Ctrl+V.') }), said),
      el('div', { className: 'wc-title' }, label, name),
      el('div', { className: 'wc-lines' },
        el('div', { className: 'wc-line cap' }, el('span', { textContent: _('Hasar') }), el('span', { id: id('min'), textContent: 'Min' }), el('span', { id: id('max'), textContent: 'Max' }), el('span', { textContent: 'DPS' })),
        ...rows),
      el('div', { className: 'wc-more' }, ...OTHER.map(([key, text]) => el('div', { className: key === 'skillDamageEffectiveness' ? 'wc-byhand' : '' }, el('label', { htmlFor: id(key), textContent: text }), number(key), errors[key]))),
      parts,
      el('dl', { className: 'wc-steps wc-byhand' }, ...STEPS.map(([key, text]) => el('div', {}, el('dt', { textContent: text }), values[key] = el('dd')))));
    box.setAttribute('aria-labelledby', head.id);
    panels[side] = { inputs, errors, values, name, img, bar, lead, box, sum, said, unit, parts };
    name.addEventListener('input', () => { picture(side); update(); });
    return box;
  }

  /* ---- yapıştırılan silah ---- */
  function receive(side, text) {
    const got = W.fromText(text), p = panels[side];
    p.said.hidden = !text.trim();
    p.said.className = 'wc-read' + (got ? '' : ' bad');
    if (!got) { p.said.textContent = _('Bu metinde silah hasarı bulunamadı. Oyunda silahın üstündeyken Ctrl+C ile kopyala.'); return false; }
    const keep = p.inputs.skillDamageEffectiveness.value;
    fill(side, got.values, got.name, got.base);
    p.inputs.skillDamageEffectiveness.value = keep;
    p.said.textContent = [_('✓ Okundu: {0}', got.name || sideName(side)), got.chaos && _('Chaos hasarı bu hesapta yok.'), got.untyped && _('Elemental hasarın türü yazmıyor, elle gir.')].filter(Boolean).join(' ');
    update();
    return true;
  }
  // Sayfanın herhangi bir yerinde Ctrl+V: imlecin olduğu silaha, imleç kartlarda değilse boş olana (ikisi de doluysa son kullanılana) yazılır.
  document.addEventListener('paste', e => {
    if (view !== 'calc' || !panels.b || e.target.tagName === 'TEXTAREA' || document.querySelector('dialog[open]')) return;
    const text = e.clipboardData?.getData('text') || '';
    if (!/\n/.test(text)) return;                    // tek sayı ya da ad: kutuya normal yapışır
    e.preventDefault();
    const empty = side => ['physical', 'cold', 'fire', 'lightning'].every(t => !W.parse(panels[side].inputs[t + 'Max'].value));
    receive(SIDES.find(s => panels[s].box.contains(e.target)) || SIDES.find(empty) || active?.dataset.side || 'b', text);
  });

  /* ---- tuş takımı ---- */
  const order = () => SIDES.flatMap(s => [...panels[s].box.querySelectorAll('.wc-num')]).filter(i => !gems.on() || i.dataset.key !== 'skillDamageEffectiveness');
  const nameOf = key => ([...DAMAGE.flatMap(([t, text]) => [[t + 'Min', text + ' Min'], [t + 'Max', text + ' Max']]), ...OTHER].find(([k]) => k === key) || [])[1];
  function mark() {
    for (const input of order()) input.classList.toggle('now', input === active);
    put(screen, el('small', { textContent: `${sideName(active.dataset.side)} · ${nameOf(active.dataset.key)}` }), el('b', { textContent: active.value || '0' }));
  }
  function press(key) {
    if (key === 'next' || key === 'prev') { const all = order(); active = all[(all.indexOf(active) + (key === 'next' ? 1 : all.length - 1)) % all.length]; fresh = true; mark(); return; }
    let text = fresh && key !== 'back' ? '' : active.value;
    if (key === 'clear') text = '';
    else if (key === 'back') text = text.slice(0, -1);
    else if (key === '.') { if (!/[.,]/.test(text)) text = (text || '0') + '.'; }
    else if (text.length < 12) text = text === '0' ? key : text + key;
    active.value = text;
    fresh = false;
    update();
  }
  function equals() { comparing = true; update(); versus.focus({ preventScroll: true }); versus.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
  function pad() {
    const key = (text, code, label, kind = '') => { const b = el('button', { type: 'button', className: 'wc-key ' + kind, textContent: text, onclick: () => press(code) }); if (label) b.setAttribute('aria-label', label); return b; };
    const same = el('button', { type: 'button', className: 'wc-key eq', onclick: equals }, el('b', { textContent: '=', ariaHidden: 'true' }), el('span', { textContent: _('Silahları karşılaştır') }));
    same.setAttribute('aria-label', _('Silahları karşılaştır: Silah A ve Silah B'));
    screen = el('div', { className: 'wc-screen' });
    const box = el('div', { className: 'wc-pad' }, screen, el('div', { className: 'wc-keys' },
      key('C', 'clear', _('Kutuyu temizle'), 'fn'), key('⌫', 'back', _('Son rakamı sil'), 'fn'), key('◀', 'prev', _('Önceki kutu'), 'fn'),
      ...['7', '8', '9', '4', '5', '6', '1', '2', '3', '0', '.'].map(k => key(k, k)), key('▶', 'next', _('Sonraki kutu'), 'fn')), same);
    box.setAttribute('role', 'group');
    box.setAttribute('aria-label', _('Tuş takımı'));
    return box;
  }
  /* ---- skill ve support'lar: hasarı sitenin hasar motoru hesaplar ---- */
  function gemBox() {
    const pick = { id: '', level: 20, supports: [] }, box = el('section', { className: 'wc-gems' });
    let skills = null, options = null, answer = null, asked = '', wait = 0, turn = 0, failed = false;
    const ask = body => fetch('/api/bench', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ lang: SITE_LANG, ...body }) }).then(r => { if (!r.ok) throw new Error('http'); return r.json(); });
    const of = id => options?.supports.find(s => s.id === id);
    const group = (label, list) => list.length ? el('optgroup', { label }, ...list.map(g => el('option', { value: g.id, textContent: g.name }))) : null;
    box.setAttribute('aria-label', _('Skill ve support\'lar'));

    function choose(id) {
      Object.assign(pick, { id, supports: [] });
      options = answer = null;
      paint();
      update();
      if (id) ask({ op: 'weaponsupports', id }).then(d => { if (pick.id === id) { options = d; pick.level = Math.min(pick.level, d.max); paint(); } }, fail);
      box.querySelector('select')?.focus({ preventScroll: true });
    }
    function change(supports) { pick.supports = supports; paint(); update(); }
    function fail() { failed = true; paint(); update(); }

    function paint() {
      const skill = skills?.find(s => s.id === pick.id), main = el('select', { id: 'wc-skill', onchange: () => choose(main.value) });
      put(main, el('option', { value: '', textContent: _('Seçme, elle hesapla') }), ...(skills || []).map(s => el('option', { value: s.id, textContent: s.name })));
      main.value = pick.id;
      const level = el('input', { id: 'wc-level', type: 'number', min: 1, max: options?.max || 40, value: pick.level, oninput: () => { const v = Math.round(Number(level.value)); if (v >= 1 && v <= 40) { pick.level = v; update(); } } });
      const used = new Set(pick.supports.flatMap(id => of(id)?.family || [id])), free = (options?.supports || []).filter(s => !s.family.some(f => used.has(f)));
      const add = el('select', { id: 'wc-support', onchange: () => change([...pick.supports, add.value]) });
      put(add, el('option', { value: '', textContent: _('Support ekle'), disabled: true, selected: true }), group(_('Oyunun önerdikleri'), free.filter(s => s.rec)), group(_('Öteki uyanlar'), free.filter(s => !s.rec && !s.weak)), group(_('Bu skill\'e pek yaramayanlar'), free.filter(s => !s.rec && s.weak)));
      const image = src => src ? el('img', { src, alt: '', width: 44, height: 44 }) : null;
      put(box,
        el('div', { className: 'wc-gem main' }, image(skill?.img), el('div', { className: 'wc-field' }, el('label', { htmlFor: main.id, textContent: 'Skill' }), main), pick.id ? el('div', { className: 'wc-field lv' }, el('label', { htmlFor: level.id, textContent: _('Seviye') }), level) : null),
        pick.id ? el('div', { className: 'wc-sups' }, ...pick.supports.map(id => {
          const s = of(id), off = el('button', { type: 'button', className: 'wc-off', textContent: '✕', onclick: () => change(pick.supports.filter(x => x !== id)) });
          off.setAttribute('aria-label', _('{0} çıkar', s.name));
          return el('div', { className: 'wc-gem', title: s.text }, image(s.img), el('div', {}, el('b', { lang: 'en', textContent: s.name }), el('small', { className: 'wc-gain' })), off);
        }), pick.supports.length < 5 && options ? el('div', { className: 'wc-gem add' }, el('div', { className: 'wc-field' }, el('label', { htmlFor: add.id, textContent: _('{0} boş soket', 5 - pick.supports.length) }), add)) : null) : null,
        el('p', { className: 'wc-cost' }));
      gains();
    }
    // Her support'un payı ve skill'in bedeli; hesap gelince yerinde yazılır, seçim kutuları yeniden kurulmaz.
    function gains() {
      box.querySelectorAll('.wc-gain').forEach((node, i) => {
        const g = answer?.worth.find(w => w.id === pick.supports[i])?.gain;
        node.className = 'wc-gain' + (g > 0 ? ' up' : g < 0 ? ' down' : '');
        node.textContent = g === undefined || g === null ? '–' : g ? _('hasar {0}%', (g > 0 ? '▲ +' : '▼ ') + one(g).replace(/\.0$/, '')) : _('bu sayıyı değiştirmiyor');
      });
      const cost = answer?.weapons.find(w => w.cost)?.cost, line = box.querySelector('.wc-cost');
      line.textContent = failed ? _('Hesap alınamadı. Sayfayı yenileyip tekrar dene.') : cost ? _('Her kullanım: {0} {1}', cost.value, cost.unit) : '';
      line.hidden = !line.textContent;
    }
    const weapon = side => {
      const v = f => W.parse(panels[side].inputs[f].value) || 0, mean = t => (v(t + 'Min') + v(t + 'Max')) / 2;
      return { name: panels[side].name.value.trim(), base: panels[side].base || '', damage: { Physical: mean('physical'), Cold: mean('cold'), Fire: mean('fire'), Lightning: mean('lightning') }, aps: v('attacksPerSecond'), crit: v('criticalChance'), crit_multiplier: v('criticalHitMultiplier') };
    };
    paint();
    ask({ op: 'weaponskills' }).then(d => { skills = d.skills; paint(); }, fail);
    return {
      box, on: () => !!pick.id, name: () => skills?.find(s => s.id === pick.id)?.name || '',
      reset() { Object.assign(pick, { id: '', supports: [] }); options = answer = null; failed = false; paint(); },
      // Güncel cevap ya da null (hesap yolda); aynı girdiler iki kez sorulmaz.
      result(good) {
        if (!pick.id || !good) return null;
        const body = { op: 'weaponhit', id: pick.id, level: pick.level, supports: pick.supports, weapons: SIDES.map(weapon) }, key = JSON.stringify(body);
        if (key === asked && (answer || failed)) return answer;
        if (key !== asked) {
          asked = key; answer = null; failed = false;
          const mine = ++turn;
          clearTimeout(wait);
          wait = setTimeout(() => ask(body).then(d => { if (mine === turn) { answer = d; gains(); update(); } }, () => { if (mine === turn) { fail(); } }), 300);
        }
        return null;
      },
    };
  }
  // Seçilen skill'in kartı: büyük sayı saniyelik hasar, saniyelik söylenemiyorsa ortalama vuruş.
  function paintGem(p, row) {
    const lead = row?.parts?.[0], per = lead && lead.dps !== null, total = p.values.criticalAdjustedDps, value = lead ? (per ? lead.dps : lead.mean) : null;
    p.box.classList.toggle('busy', !row);
    if (!row) { p.unit.textContent = _('Hesaplanıyor…'); return null; }
    total.textContent = value ? two(value) : '–';
    total.classList.toggle('zero', !value);
    p.unit.textContent = !lead ? gems.name() : per ? _('{0} ile DPS', gems.name()) : _('{0}: ortalama vuruş', gems.name());
    p.sum.textContent = value ? [n(lead.hit), lead.more !== 1 && n(lead.more), per && n(lead.rate)].filter(Boolean).join(' × ') + ' =' : '';
    const all = Object.values(lead?.types || {}).reduce((a, b) => a + b, 0);
    DAMAGE.forEach(([type], i) => { p.bar.children[i].style.width = (all ? (lead.types[type[0].toUpperCase() + type.slice(1)] || 0) / all * 100 : 0) + '%'; });
    const cond = [...new Set((row.parts || []).flatMap(x => x.cond))];
    put(p.parts, ...(lead ? [
      el('h3', { textContent: _('Skill\'in vuruşları') }),
      ...row.parts.map(x => el('div', { className: 'wc-part' }, el('span', { lang: 'en', textContent: x.name }), el('b', { textContent: x.mean ? two(x.mean) : '–' }))),
      el('small', { textContent: _('Kritik dahil ortalama vuruş. Bunlar toplanmaz: kaçının aynı hedefe geleceği bilinmiyor.') }),
      !per && lead.missing.length ? el('p', { className: 'wc-why', textContent: _('Saniyelik hasar yazılmadı: {0}.', lead.missing[0]) }) : null,
      cond.length ? el('details', {}, el('summary', { textContent: _('Koşullu, sayıya katılmayan satırlar ({0})', cond.length) }), el('ul', {}, ...cond.map(textContent => el('li', { textContent })))) : null,
      el('details', {}, el('summary', { textContent: _('Adım adım') }), el('ul', {}, ...lead.steps.map(([what, how, why]) => el('li', {}, el('b', { textContent: `${what}: ${how}` }), why ? ` · ${why}` : ''))))]
      : [el('p', { className: 'wc-why', textContent: row.stop })]));
    return value ? { value, per } : null;
  }

  // Ekrandaki işlem: (134.50 + 43.50) × 1.90 × 1.15; 1 olan çarpanlar yazılmaz.
  const n = x => String(Math.round(x * 1e4) / 1e4);
  function expression(r, raw) {
    const parts = [r.averagePhysical, r.averageCold, r.averageFire, r.averageLightning].filter(Boolean), sum = parts.map(n).join(' + ') || '0';
    const skill = W.parse(raw.skillDamageEffectiveness) / 100;
    return [parts.length > 1 ? `(${sum})` : sum, n(W.parse(raw.attacksPerSecond)), skill !== 1 && n(skill), r.expectedCritMultiplier !== 1 && n(r.expectedCritMultiplier)].filter(Boolean).join(' × ') + ' =';
  }

  function sentence(key, metric, a, b) {
    const { winner, percent } = W.compare(a[key], b[key]);
    if (!winner) return _('İki silah {0} açısından eşit.', metric);
    if (percent === null) return winner === 'a' ? _('Silah A, {0} açısından önde; Silah B\'de bu değer 0.', metric) : _('Silah B, {0} açısından önde; Silah A\'da bu değer 0.', metric);
    return winner === 'a' ? _('Silah A, {0} açısından Silah B\'den %{1} daha güçlü.', metric, one(percent)) : _('Silah B, {0} açısından Silah A\'dan %{1} daha güçlü.', metric, one(percent));
  }

  // Ortadan iki yana açılan çubuklar; uzun olan önde, yanında cümlesi yazar.
  function duel(a, b, rows = VERSUS) {
    return rows.map(([key, title, metric], i) => {
      const { winner } = W.compare(a[key], b[key]), top = Math.max(a[key], b[key]) || 1;
      const half = (side, value) => el('div', { className: `wc-half ${side}${winner === side ? ' win' : ''}` }, el('b', { textContent: (winner === side ? '▲ ' : '') + two(value) }),
        el('span', { className: 'wc-track', ariaHidden: 'true' }, el('i', { style: `width:${value / top * 100}%` })));
      return el('div', { className: 'wc-row' + (i ? '' : ' first') }, el('h3', { textContent: title }), half('a', a[key]), half('b', b[key]), el('p', { textContent: sentence(key, metric, a, b) }));
    });
  }

  function update() {
    const got = {};
    for (const side of SIDES) {
      const p = panels[side], raw = Object.fromEntries(W.FIELDS.map(f => [f, p.inputs[f].value])), { bad } = W.read(raw);
      for (const f of W.FIELDS) {
        const wrong = bad.includes(f), text = wrong ? (f === 'criticalChance' ? _('0 ile 100 arasında bir sayı yaz.') : _('0 ya da daha büyük bir sayı yaz.')) : '';
        p.inputs[f].setAttribute('aria-invalid', String(wrong));
        p.errors[f].hidden = !wrong;
        if (p.errors[f].textContent !== text) p.errors[f].textContent = text;
      }
      const r = got[side] = bad.length ? null : W.calculate(raw, { brutality: brutality.checked });
      for (const [key, node] of Object.entries(p.values)) { node.textContent = r ? two(r[key]) : '–'; node.classList.toggle('zero', !r?.[key]); }
      p.sum.textContent = r ? expression(r, raw) : _('Hatalı sayı');
      DAMAGE.forEach(([type], i) => { p.bar.children[i].style.width = (r?.rawDps ? r[type + 'Dps'] / r.rawDps * 100 : 0) + '%'; });
    }
    const on = gems.on(), answer = on ? gems.result(got.a && got.b) : null, gem = {};
    root.classList.toggle('bygem', on);
    for (const side of SIDES) {
      const p = panels[side];
      p.parts.hidden = !on;
      if (on && got[side]) gem[side] = paintGem(p, got.a && got.b ? answer?.weapons[side === 'a' ? 0 : 1] : null);
      else { p.box.classList.remove('busy'); p.unit.textContent = _('Crit Hesaplı DPS'); }
    }
    if (on) return finish(got, gem, !answer);
    const { a, b } = got, ready = comparing && a && b && a.rawHit > 0 && b.rawHit > 0, winner = ready ? W.compare(a.criticalAdjustedDps, b.criticalAdjustedDps).winner : null;
    for (const side of SIDES) { panels[side].lead.hidden = winner !== side; panels[side].box.classList.toggle('win', winner === side); }
    note.hidden = !brutality.checked;
    limits.textContent = _('Bu araç ana Blade of Night vuruşunu hesaplar. Grasp of Darkness patlaması, Remnant, Ambush, dual wield ve tam PoB konfigürasyonu dahil değildir.');
    mark();
    versus.hidden = !comparing;
    if (comparing) put(versus, ...(ready ? [el('div', { className: 'wc-names' }, el('b', { textContent: panels.a.name.value.trim() || sideName('a') }), el('b', { textContent: panels.b.name.value.trim() || sideName('b') })), ...duel(a, b)]
      : [el('p', { className: 'wc-wait', textContent: !a || !b ? _('Önce kırmızı yazıyla işaretlenen alanları düzelt.') : _('Karşılaştırmak için iki silahın da hasarını yaz.') })]));
    // Ekran okuyucu: her tuşta değil, yazma durunca kısa özet.
    clearTimeout(timer);
    timer = setTimeout(() => {
      status.textContent = SIDES.map(s => got[s] ? _('{0}: crit hesaplı DPS {1}.', sideName(s), two(got[s].criticalAdjustedDps)) : _('{0}: geçersiz değer var.', sideName(s))).join(' ');
    }, 800);
  }

  // Gem'li sonuç: kazanan ve karşılaştırma seçilen skill'in sayısıyla; elle girilen skill yüzdesi ve Brutality kutusu işin dışında.
  function finish(got, gem, busy) {
    const both = gem.a && gem.b && gem.a.per === gem.b.per, winner = comparing && both ? W.compare(gem.a.value, gem.b.value).winner : null;
    for (const side of SIDES) { panels[side].lead.hidden = winner !== side; panels[side].box.classList.toggle('win', winner === side); }
    note.hidden = true;
    limits.textContent = _('Bu, build\'inin tam DPS\'i değildir: ağaç, öteki eşyalar, düşmanın direnci ve iki silahla vurmak dahil değildir. Quality ve rune silahın sayısının içindedir.');
    mark();
    versus.hidden = !comparing;
    if (comparing) {
      const per = gem.a?.per, rows = [['gem', per ? _('{0} ile DPS', gems.name()) : _('{0}: ortalama vuruş', gems.name()), per ? _('{0} DPS\'i', gems.name()) : _('{0} vuruşu', gems.name())], VERSUS[1], VERSUS[2]];
      put(versus, ...(both ? [el('div', { className: 'wc-names' }, el('b', { textContent: panels.a.name.value.trim() || sideName('a') }), el('b', { textContent: panels.b.name.value.trim() || sideName('b') })), ...duel({ ...got.a, gem: gem.a.value }, { ...got.b, gem: gem.b.value }, rows)]
        : [el('p', { className: 'wc-wait', textContent: !got.a || !got.b ? _('Önce kırmızı yazıyla işaretlenen alanları düzelt.') : busy ? _('Hesaplanıyor…') : _('Karşılaştırmak için iki silahın da bu skill\'le vurabilmesi ve hasarının yazılı olması gerekir.') })]));
    }
    clearTimeout(timer);
    if (!busy) timer = setTimeout(() => { status.textContent = SIDES.map(s => `${sideName(s)}: ${panels[s].values.criticalAdjustedDps.textContent}, ${panels[s].unit.textContent}.`).join(' '); }, 800);
  }

  function fill(side, values, name = '', base = '') {
    for (const f of W.FIELDS) panels[side].inputs[f].value = fieldText(f, values[f]);
    panels[side].name.value = name;
    panels[side].base = base;
    fresh = true;
    picture(side);
  }

  function build(host) {
    root = host;
    const button = (text, label, onclick, kind) => { const b = el('button', { type: 'button', className: 'ds-btn ' + kind, textContent: text, onclick }); b.setAttribute('aria-label', label); return b; };
    brutality = el('input', { type: 'checkbox', id: 'wc-brutality', onchange: () => update() });
    brutality.setAttribute('aria-describedby', 'wc-brutality-note');
    note = el('p', { id: 'wc-brutality-note', className: 'wc-note', hidden: true, textContent: _('Bu yaklaşık hesap yalnızca elemental hasar azaltımını gösterir. Brutality\'nin ekstra fiziksel hasarı, skill trigger\'ları ve diğer PoB mekanikleri bu sürümde hesaplanmaz.') });
    gems = gemBox();
    versus = el('section', { className: 'wc-versus', hidden: true, tabIndex: -1 });
    versus.setAttribute('aria-live', 'polite');
    versus.setAttribute('aria-label', _('Karşılaştırma'));
    status = el('p', { className: 'wc-said' });
    status.setAttribute('role', 'status');
    put(root,
      el('div', { className: 'wc-tools' }, el('label', { className: 'wc-check wc-byhand' }, brutality, _('Brutality II aktif')),
        button(_('Örnek veriyi yükle'), _('Örnek veriyi yükle: Silah A\'ya yazılır'), () => { fill('a', W.EXAMPLE); update(); }, 'small'),
        button(_('Sıfırla'), _('Sıfırla: iki silahın bütün alanları'), () => { SIDES.forEach(s => { fill(s, W.DEFAULTS); panels[s].said.hidden = true; }); brutality.checked = false; gems.reset(); comparing = false; update(); }, 'small ghost')),
      note, gems.box,
      el('div', { className: 'wc-pair' }, ...SIDES.map(panel), pad()),
      versus, status,
      limits = el('p', { className: 'wc-note' }),
      el('details', { className: 'wc-how' }, el('summary', { textContent: _('Nasıl hesaplanır?') }),
        el('p', { textContent: _('Oyunda silahın üstüne gelince gördüğün sayıları olduğu gibi yaz. Ortalama vuruş × saniyedeki saldırı = DPS; sonra skill yüzdesi ve kritik beklentisi eklenir.') }),
        el('ul', {},
          el('li', {}, el('b', { textContent: 'Flat Physical Damage: ' }), _('Silahın hasar aralığına doğrudan eklenen hasar.')),
          el('li', {}, el('b', { textContent: 'Increased Physical Damage: ' }), _('Mevcut fiziksel hasarı yüzdesel olarak artıran mod.')),
          el('li', { textContent: _('Bu ilk sürümde tooltip\'teki son değerler kullanıldığı için bu modifier\'lar ayrıca uygulanmaz. Quality ve rune da sayının içindedir.') }),
          el('li', {}, el('b', { textContent: 'Critical Hit Multiplier: ' }), _('Toplam çarpan olarak yazılır: 2.00, kritik vuruşun iki kat vurması demektir. %15 kritik şansı ile ortalama hasar 1.15 katına çıkar.')))));
    active = panels.a.inputs.physicalMin;
    update();
    fetch('/api/item-art').then(r => r.json()).then(d => {
      art = new Map([...Object.entries(d.bases), ...Object.entries(d.uniques)].filter(([, src]) => /\/Weapons\//.test(src)).map(([k, src]) => [k.toLowerCase(), src]));
      SIDES.forEach(picture);
    }, () => {});
  }

  return () => { const root = $('calc-body'); if (!root.firstChild) build(root); };
})();
