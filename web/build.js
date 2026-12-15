/* Build planlayıcı (/build): karakter + seviye aralıklı adımlar. Her adımda skill/support düzenleyicisi (web/skilleditor.js).
   Pasif ağaç ve eşya adımları sonraki sürümlerde eklenir; veri modeli onlara yer ayırır (step.nodes, step.gear).
   Kayıt: localStorage['poegems.build'] (JSON). Oyun verisi sürümü değişirse silinen gem'ler düzenleyicide adıyla değil kimliğiyle görünür. */
(() => {
  const KEY = 'poegems.build', MAX_LEVEL = 100, MAX_STEPS = 12;
  let build = null, classes = [], loaded = false;
  const editors = [];

  const fresh = () => ({ v: 1, name: '', cls: '', asc: '', steps: [step(1, 10, 'Başlangıç')] });
  const step = (from, to, title) => ({ from, to, title, note: '', skills: [], nodes: [], gear: {} });
  const say = text => { $('build-msg').textContent = text; };
  const save = () => localStorage.setItem(KEY, JSON.stringify(build));

  function normalize(data) {
    const b = fresh();
    if (!data || data.v !== 1 || !Array.isArray(data.steps)) return b;
    b.name = String(data.name || '').slice(0, 80);
    b.cls = String(data.cls || '');
    b.asc = String(data.asc || '');
    b.steps = data.steps.slice(0, MAX_STEPS).map(s => ({
      from: clamp(+s.from || 1), to: clamp(+s.to || 1), title: String(s.title || '').slice(0, 80), note: String(s.note || '').slice(0, 2000),
      // Silinmiş gem kimlikleri ayıklanır; kalanlar düzenleyicinin beklediği biçime tamamlanır.
      skills: (Array.isArray(s.skills) ? s.skills : []).filter(k => byId.has(k.gem)).slice(0, SkillEditor.MAX_SKILLS).map(k => ({
        gem: k.gem, level: clamp(+k.level || 1, 1, 40),
        supports: [...new Set((k.supports || []).filter(id => byId.has(id)))].slice(0, SkillEditor.MAX_SUPPORTS),
        slots: clamp(+k.slots || SkillEditor.DEFAULT_SLOTS, 1, SkillEditor.MAX_SUPPORTS),
        goals: (k.goals || []).filter(g => SkillEditor.GOALS.some(([key]) => key === g)),
      })),
      nodes: Array.isArray(s.nodes) ? s.nodes : [], gear: s.gear && typeof s.gear === 'object' ? s.gear : {},
    }));
    if (!b.steps.length) b.steps = fresh().steps;
    for (const s of b.steps) if (s.to < s.from) s.to = s.from;
    return b;
  }
  const clamp = (n, lo = 1, hi = MAX_LEVEL) => Math.min(hi, Math.max(lo, Math.round(n)));

  /* ---- seviye aralığı denetimi ---- */
  function rangeProblems() {
    const sorted = [...build.steps].sort((a, b) => a.from - b.from);
    const out = [];
    sorted.forEach((s, i) => {
      const next = sorted[i + 1];
      if (next && next.from <= s.to) out.push(`"${label(s)}" ile "${label(next)}" seviye aralıkları çakışıyor.`);
      else if (next && next.from > s.to + 1) out.push(`Sv ${s.to + 1}-${next.from - 1} arası hiçbir adımda yok.`);
    });
    return out;
  }
  const label = s => s.title || `Sv ${s.from}-${s.to}`;

  /* ---- sayfa ---- */
  function drawHeader() {
    const classSelect = el('select', { title: 'Sınıf' }, el('option', { value: '', textContent: 'Sınıf seç…' }),
      ...classes.map(c => el('option', { value: c.name, textContent: c.name })));
    classSelect.value = build.cls;
    const ascSelect = el('select', { title: 'Ascendancy' }, el('option', { value: '', textContent: 'Ascendancy: yok / sonra' }));
    const fill = () => {
      const cls = classes.find(c => c.name === build.cls);
      ascSelect.replaceChildren(el('option', { value: '', textContent: 'Ascendancy: yok / sonra' }),
        ...(cls?.asc || []).map(a => el('option', { value: a.id, textContent: a.name })));
      ascSelect.value = (cls?.asc || []).some(a => a.id === build.asc) ? build.asc : '';
    };
    fill();
    classSelect.onchange = () => { build.cls = classSelect.value; build.asc = ''; fill(); save(); };
    ascSelect.onchange = () => { build.asc = ascSelect.value; save(); };
    const name = el('input', { className: 'box', value: build.name, placeholder: 'Build adı (örn. Shadow · Fire Trap)', maxLength: 80 });
    name.oninput = () => { build.name = name.value; save(); };
    put($('build-head'), name, el('div', { className: 'row' }, classSelect, ascSelect));
  }

  function stepCard(s, i) {
    const num = (value, min, onchange) => {
      const input = el('input', { type: 'number', className: 'lvl', min, max: MAX_LEVEL, value });
      input.onchange = () => onchange(clamp(+input.value || min));
      return input;
    };
    const title = el('input', { className: 'box', value: s.title, placeholder: 'Adım adı (örn. Başlangıç)', maxLength: 80 });
    title.oninput = () => { s.title = title.value; save(); };
    const note = el('textarea', { className: 'box', rows: 3, placeholder: 'Bu adım için notların (neyi neden alıyorsun, ne zaman geçersin…)', maxLength: 2000 });
    note.value = s.note;
    note.oninput = () => { s.note = note.value; save(); };
    const host = el('div', { className: 'build-skills' });
    const editor = SkillEditor.create(host, { skills: () => s.skills, onChange: save, say, charLevel: () => s.to });
    editors.push(editor);
    editor.draw();
    const previous = build.steps[i - 1];
    const copy = previous?.skills.length ? el('button', { className: 'chip', textContent: 'Önceki adımın skill\'lerini kopyala',
      title: 'Önceki adımdaki skill ve support\'ları bu adıma kopyalar (var olanların yerine geçer).',
      onclick: () => {
        if (s.skills.length && !confirm('Bu adımdaki skill\'ler önceki adımınkilerle değişsin mi?')) return;
        s.skills = JSON.parse(JSON.stringify(previous.skills));
        save();
        draw();
      } }) : null;
    return el('section', { className: 'buildstep' },
      el('div', { className: 'stephead' },
        el('span', { className: 'sub', textContent: `Adım ${i + 1}` }), el('label', { className: 'sub' }, 'Sv ',
          num(s.from, 1, v => { s.from = v; if (s.to < v) s.to = v; save(); draw(); }), ' – ',
          num(s.to, 1, v => { s.to = Math.max(v, s.from); save(); draw(); })),
        title,
        el('button', { className: 'mini', textContent: '✕', title: 'Adımı sil', disabled: build.steps.length < 2,
          onclick: () => { if (confirm('Bu adım silinsin mi?')) { build.steps.splice(i, 1); save(); draw(); } } })),
      host,
      copy,
      note,
      el('p', { className: 'sub', textContent: 'Pasif ağaç ve eşya adımları sonraki sürümlerde eklenecek.' }));
  }

  function draw() {
    editors.splice(0).forEach(e => e.destroy());
    drawHeader();
    const problems = rangeProblems();
    put($('build-steps'), ...build.steps.map(stepCard),
      el('button', { className: 'chip', textContent: '+ Adım ekle', disabled: build.steps.length >= MAX_STEPS,
        onclick: () => {
          const last = [...build.steps].sort((a, b) => b.to - a.to)[0];
          const from = Math.min(MAX_LEVEL, (last?.to || 0) + 1);
          build.steps.push(step(from, Math.min(MAX_LEVEL, from + 9), `Adım ${build.steps.length + 1}`));
          save();
          draw();
        } }),
      ...problems.map(text => el('div', { className: 'sub warn', textContent: '⚠ ' + text })));
  }

  $('build-reset').onclick = () => {
    if (!confirm('Tüm build silinsin mi?')) return;
    build = fresh();
    save();
    say('');
    draw();
  };

  /* app.js "/build" rotasında çağırır. */
  window.openBuild = async () => {
    if (!loaded) {
      loaded = true;
      try { classes = await (await fetch('/api/classes')).json(); } catch { classes = []; }
      try { build = normalize(JSON.parse(localStorage.getItem(KEY) || 'null')); } catch { build = fresh(); }
    }
    draw();
  };
})();
