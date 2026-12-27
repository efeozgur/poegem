/* Tetikleme (/tetikleme, /en/triggers): kendiliğinden çalışan skill, eşya ve düğümler, "ne zaman çalışıyor"a göre.
   Metinde adı geçen her şey tıklanır ve pencerede açılır. Veri: /api/triggers (triggers.py). */
(() => {
  const PAGE = 12;
  let data = null, loading = null, names = null, group = -1, kind = '', query = '', page = 0;
  let body = null;

  const KINDS = { 'Eşya': _('Eşya'), Skill: 'Skill Gem', Support: 'Support Gem', Verilen: _('Verilen skill'), Ascendancy: 'Ascendancy', 'Pasif ağaç': _('Pasif ağaç'), Terim: _('Terim'), Etiket: _('Etiket') };
  const GROUPS = { 'Kritik vurunca': _('Kritik vurunca'), 'Öldürünce': _('Öldürünce'), 'Sersemletince veya kilitleyince': _('Sersemletince veya kilitleyince'),
    'Dondurma, yakma, şok gibi etki verince': _('Dondurma, yakma, şok gibi etki verince'), 'Blok yapınca': _('Blok yapınca'),
    'Kaçınca, zıplayınca veya yürürken': _('Kaçınca, zıplayınca veya yürürken'), 'Büyü yapınca': _('Büyü yapınca'),
    'Charge, flask, charm kullanınca': _('Charge, flask, charm kullanınca'), 'Vurunca': _('Vurunca'), 'Başka bir şartla': _('Başka bir şartla') };

  const escape = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  // Metni parçalara böler; adı geçen her şey düğme olur (kendisi hariç).
  const rich = (text, self) => text.split(names).map((part, i) => (i % 2 && part !== self && data.entries[part]
    ? el('button', { type: 'button', className: 'tg-ln' + (data.entries[part].kind === 'Terim' ? ' term' : ''), textContent: part,
      onclick: e => { e.stopPropagation(); push(part, data.entries[part]); } })
    : part));
  // Gem etiketi: tıklayınca aynı etiketi taşıyan skill, support ve eşyalar listelenir.
  const tag = t => el('button', { type: 'button', className: 'tg-ln term', textContent: t, onclick: () => openTag(t) });
  const lists = {};
  async function openTag(t) {
    try {
      lists[t] ||= await fetch(`/api/triggers?lang=${SITE_LANG}&tag=${encodeURIComponent(t)}`).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
    } catch { return; }
    Object.assign(data.entries, lists[t].entries);      // listedeki açıklamalarda geçen adlar da tıklanabilsin
    compile();
    push(t, { kind: 'Etiket', pic: '', sub: '', desc: lists[t].desc, lines: [], href: '', members: lists[t].members });
  }
  const compile = () => { names = new RegExp('(?<![\\p{L}\\p{N}_])(' + Object.keys(data.entries).sort((a, b) => b.length - a.length).map(escape).join('|') + ')(?![\\p{L}\\p{N}_])', 'gu'); };
  // Etiket penceresinin gövdesi: arama kutusu ve türlere ayrılmış liste.
  function members(all) {
    const box = el('div');
    const fill = q => {
      const words = foldTr(q).trim(), shown = all.filter(m => !words || foldTr(m.name).includes(words));
      box.replaceChildren(...['Skill', 'Support', 'Verilen', 'Eşya'].flatMap(k => {
        const part = shown.filter(m => kindOf(m.kind, m) === k);
        return part.length ? [el('h4', {}, badge(k), ` (${part.length})`), el('div', { className: 'tg-members' }, ...part.map(m => el('button',
          { type: 'button', onclick: () => push(m.name, m) }, m.pic ? el('img', { src: m.pic, alt: '', loading: 'lazy' }) : el('i'), el('span', {}, m.name, ...(levelText(m) ? [el('small', { textContent: levelText(m) })] : [])))))] : [];
      }), ...(shown.length ? [] : [el('p', { textContent: _('Bulunamadı.') })]));
    };
    fill('');
    return el('div', {}, el('input', { type: 'search', className: 'box', placeholder: _('Listede ara'), ariaLabel: _('Listede ara'), oninput: e => fill(e.target.value) }), box);
  }
  const rowText = r => (r.grant ? _('{0} skill\'ini verir: {1}', r.grant, r.text) : r.text);

  const league = () => { try { return localStorage.getItem('poegems.league') || 'Conquerors of Wraeclast'; } catch { return 'Conquerors of Wraeclast'; } };

  // Gereken karakter seviyesi. Eşyada Eşyalar sayfasıyla aynı; gem'de Skill planındaki yaklaşık kural (buildsummary.js), o yüzden "~".
  // Tier'i olmayan gem (eşyadan ya da ascendancy'den gelen) için seviye yazılmaz.
  function levelText(e) {
    if (e?.kind === 'Eşya') return e.level ? _('Sv {0}', e.level) : _('Her seviye');
    if (!e || !(e.tier || e.drop)) return '';
    return '~' + _('Sv {0}', e.kind === 'Support' ? BuildSummary.supportAt(e) : BuildSummary.unlockLevel(e.tier));
  }

  // Görünen tür: tier'i olmayan skill gem değildir (eşya ya da ascendancy verir), ayrı yazılır. Her tür kendi renginde.
  const kindOf = (kind, e) => (kind === 'Skill' && e && !e.tier ? 'Verilen' : kind);
  const TONE = { 'Eşya': 'item', Skill: 'skill', Support: 'support', Verilen: 'given' };
  const badge = (k, text = KINDS[k]) => el('span', { className: 'tg-kind ' + (TONE[k] || ''), textContent: text });
  // Verilen skill rozeti: veren biliniyorsa nereden geldiği yazılır.
  const FROM = { item: _('Eşyadan gelir'), base: _('Eşyadan gelir'), asc: _('Ascendancy\'den gelir'), tree: _('Pasif ağaçtan gelir') };
  const kindBadge = (kind, e) => { const k = kindOf(kind, e); return badge(k, k === 'Verilen' && e.from ? FROM[e.from[0].type] : KINDS[k]); };
  // "Veren: ..." satırı; eşya ve düğüm adları kendi penceresini açar.
  const giver = item => (item.from ? el('p', { className: 'tg-from' }, _('Veren') + ': ', ...item.from.flatMap((f, i) => [i ? ', ' : '',
    f.open ? el('button', { type: 'button', className: 'tg-ln', textContent: f.name, onclick: () => push(f.name, f.open) }) : f.name]),
    item.more ? ` +${item.more}` : '',
    item.both ? el('small', { textContent: _('İkisi birlikte gerekir. Topluluk wiki\'sine göre; oyunda doğrulanmadı.') }) : '') : null);

  /* ---------- pencereler ---------- */
  // Her ad kendi penceresinde açılır ve hepsi açık kalır. Pencereler modal değildir: başlığından sürüklenip yan yana dizilebilir,
  // tıklanan öne gelir. ✕ o pencereyi, Esc en öndekini kapatır.
  let front = 1000, opened = 0;
  const raise = d => { if (Number(d.style.zIndex) !== front) d.style.zIndex = ++front; };
  const windows = () => [...$('triggers-body').querySelectorAll('dialog')];
  // Başlık ekranda kalacak şekilde yerleştir.
  function place(d, x, y) {
    d.style.left = Math.min(Math.max(x, 80 - d.offsetWidth), innerWidth - 80) + 'px';
    d.style.top = Math.min(Math.max(y, 0), innerHeight - 45) + 'px';
  }
  function drag(dialog, bar) {
    bar.addEventListener('pointerdown', e => {
      if (e.button !== 0 || e.target.closest('button')) return;
      const dx = e.clientX - dialog.offsetLeft, dy = e.clientY - dialog.offsetTop;
      bar.setPointerCapture(e.pointerId);
      bar.onpointermove = m => place(dialog, m.clientX - dx, m.clientY - dy);
      bar.onlostpointercapture = () => { bar.onpointermove = null; };
      e.preventDefault();
    });
  }
  addEventListener('keydown', e => {
    if (e.key !== 'Escape' || !body || $('triggers').hidden) return;
    const top = windows().sort((a, b) => b.style.zIndex - a.style.zIndex)[0];
    if (top) { e.preventDefault(); top.remove(); }
  });

  function push(name, item, extra = '') {
    // Aynı pencere ikinci kez açılmaz: açık olan öne gelir ve bir an parlar.
    const key = (item.kind === 'Etiket' ? '#' : '') + name, same = windows().find(d => d.dataset.name === key);
    if (same) {
      raise(same);
      same.animate([{ boxShadow: '0 0 0 3px #f0d490' }, { boxShadow: '0 0 0 3px transparent' }], 600);
      return;
    }
    const bar = el('div', { className: 'tg-bar' }, el('b', { textContent: name }),
      el('button', { type: 'button', className: 'chip', textContent: _('✕ Kapat'), onclick: () => dialog.remove() }));
    const dialog = el('dialog', { className: 'tg-dialog' }, bar,
    el('div', { className: 'tg-item' }, ...[
      item.pic ? el('img', { src: item.pic, alt: '' }) : null,
      el('h3', { textContent: name }),
      el('div', { className: 'sub' }, kindBadge(item.kind, item), ...(item.tags?.length ? [' · ', ...item.tags.flatMap((t, i) => [i ? ', ' : '', tag(t)])] : []),
        item.sub ? ' · ' + item.sub : '', levelText(item) ? ' · ' + levelText(item) : ''),
      giver(item),
      item.desc ? el('p', {}, ...rich(item.desc, name)) : null,
      item.members ? members(item.members) : null,
      item.lines.length ? el('ul', {}, ...item.lines.map(t => el('li', {}, ...rich(t, name)))) : null,
      extra ? el('p', {}, ...rich(extra, name)) : null,
      el('div', { className: 'tg-go' }, ...[
        // Yalnız bir adres: site ticaret sitesine istek atmaz, kullanıcının tarayıcısında açılır.
        item.kind === 'Eşya' ? el('a', { className: 'chip', target: '_blank', rel: 'noopener', textContent: _('Ticarette ara'),
          href: Items.uniqueUrl(name, item.sub, league()) }) : null,
        item.kind === 'Eşya' && item.level !== undefined && item.pic ? el('a', { className: 'chip', href: L('/mekanik') + '?' + new URLSearchParams({ id: 'unique:' + name }), textContent: _('Bununla build keşfet') }) : null,
        item.href ? el('a', { className: 'chip', target: '_blank', rel: 'noopener', textContent: _('Sayfasını aç ↗'),
          href: L(item.href) + (item.kind === 'Eşya' ? '?ara=' + encodeURIComponent(name) : '') }) : null,
      ].filter(Boolean)),
    ].filter(Boolean)));
    dialog.dataset.name = key;
    dialog.addEventListener('pointerdown', () => raise(dialog));
    drag(dialog, bar);
    const step = windows().length ? opened++ % 6 : (opened = 0);
    $('triggers-body').append(dialog);
    dialog.show();
    raise(dialog);
    place(dialog, (innerWidth - dialog.offsetWidth) / 2 + step * 34, Math.max(20, (innerHeight - dialog.offsetHeight) / 2) + step * 28);
    dialog.scrollTop = 0;
  }
  function build() {
    body = el('div');
    const search = el('input', { type: 'search', className: 'box', placeholder: _('Ad veya kelime ara (tüm listede)'), ariaLabel: _('Ara'),
      oninput: e => { query = e.target.value; page = 0; kind = ''; paint(); } });
    $('triggers-body').replaceChildren(search, body);
  }

  /* ---------- sayfa ---------- */
  function card(r) {
    const open = r.open && (() => { push(r.name, r.open, r.kind === 'Eşya' ? rowText(r) : ''); });
    const box = el('div', { className: 'tg-card' + (open ? ' open' : '') },
      el('div', { className: 'tg-head' }, ...[r.pic ? el('img', { src: r.pic, alt: '' }) : null,
        el('div', {}, open ? el('button', { type: 'button', className: 'tg-name', textContent: r.name }) : el('b', { textContent: r.name }),
          el('i', {}, kindBadge(r.kind, r.open), levelText(r.open) ? ' ' + levelText(r.open) : '',
          r.open?.from ? ' ' + r.open.from[0].name : ''))].filter(Boolean)),
      el('p', {}, ...rich(rowText(r), r.name)));
    if (open) box.onclick = open;
    return box;
  }

  function home() {
    body.replaceChildren(el('h2', { textContent: _('Ne zaman çalışsın?') }), el('div', { className: 'tg-groups' }, ...data.groups.map((g, i) => {
      const list = data.rows.filter(r => r.when === i);
      return list.length ? el('a', { className: 'tg-group', href: '#' + i }, el('b', { textContent: GROUPS[g] }),
        el('span', { textContent: _('{0} tane', list.length) }),
        el('div', {}, ...list.filter(r => r.pic).slice(0, 4).map(r => el('img', { src: r.pic, alt: '' })))) : null;
    }).filter(Boolean)));
  }

  function paint() {
    const words = foldTr(query).trim();
    if (group < 0 && !words) return home();
    const base = data.rows.filter(r => (words ? foldTr(`${r.name} ${r.grant || ''} ${r.text}`).includes(words) : r.when === group));
    const shown = base.filter(r => !kind || kindOf(r.kind, r.open) === kind), pages = Math.max(1, Math.ceil(shown.length / PAGE));
    page = Math.min(page, pages - 1);
    const button = (text, on, click, off = false) => el('button', { type: 'button', className: 'chip' + (on ? ' on' : ''), textContent: text, disabled: off, onclick: click });
    const go = n => { page = n; paint(); body.scrollIntoView({ block: 'start' }); scrollBy(0, -70); };
    const kinds = ['', 'Eşya', 'Skill', 'Support', 'Verilen', 'Ascendancy', 'Pasif ağaç'].filter(k => !k || base.some(r => kindOf(r.kind, r.open) === k));
    body.replaceChildren(...[
      el('div', { className: 'tg-row' }, el('button', { type: 'button', className: 'chip', textContent: _('← Tüm gruplar'),
        onclick: () => { query = ''; $('triggers-body').querySelector('input').value = ''; history.pushState({}, '', location.pathname); open(); } })),
      el('h2', { textContent: words ? _('Arama sonucu') : GROUPS[data.groups[group]] }),
      el('div', { className: 'tg-row' }, ...kinds.map(k => button(`${k ? KINDS[k] : _('Hepsi')} (${k ? base.filter(r => kindOf(r.kind, r.open) === k).length : base.length})`,
        k === kind, () => { kind = k; page = 0; paint(); }))),
      shown.length ? el('div', { className: 'tg-cards' }, ...shown.slice(page * PAGE, (page + 1) * PAGE).map(card)) : el('p', { className: 'sub', textContent: _('Bulunamadı.') }),
      pages > 1 ? el('div', { className: 'tg-row' }, button(_('‹ Önceki'), false, () => go(page - 1), page === 0),
        el('span', { className: 'sub', textContent: _('Sayfa {0} / {1}', page + 1, pages) }),
        button(_('Sonraki ›'), false, () => go(page + 1), page === pages - 1)) : null,
    ].filter(Boolean));
  }

  // Seçili grup adresin '#' kısmındadır: tarayıcının geri tuşu gruplar arasında da çalışır.
  function open() {
    const n = location.hash ? Number(location.hash.slice(1)) : -1;
    const next = data.groups[n] ? n : -1;
    if (next !== group) { group = next; page = 0; kind = ''; }
    paint();
  }

  /* app.js "/tetikleme" rotasında çağırır. */
  window.openTriggers = async () => {
    if (!data) {
      $('triggers-body').replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') }));
      try {
        data = await (loading ||= fetch('/api/triggers?lang=' + SITE_LANG).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }));
      } catch {
        loading = null;
        return $('triggers-body').replaceChildren(el('p', { className: 'hint', textContent: _('Veri yüklenemedi, sayfayı yenile.') }));
      }
      compile();
    }
    if (!body) build();
    open();
  };
})();
