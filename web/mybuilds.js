/* Build'lerim (/buildlerim) ve ana sayfadaki "Kaldığın yerden devam et": tarayıcıda zaten duran üç kaydı tek listede okur.
   poegems.bench (Build Atölyesi), poegems.pobsaves (Build görüntüleyici), poegems.decode (son çözümlenen kod). Kendi deposu yoktur; açmak ve silmek kaydın sahibi olan sayfaya bırakılır. */
(() => {
  const D = window.BenchData, load = key => { try { return localStorage.getItem(key) || ''; } catch { return ''; } };
  const { button } = Bench.kit;
  let names = {};                                            // Ascendancy id -> ad (atölye id saklar)
  const ready = () => (ready.wait ||= fetch('/api/home?lang=' + SITE_LANG).then(r => (r.ok ? r.json() : Promise.reject())).then(data => { names = data.ascendancies; return data; }).catch(() => { ready.wait = null; return null; }));
  const gem = id => byId.get(id)?.name || '';

  function list() {
    const out = [], old = (() => { try { return JSON.parse(load('poegems.decode') || 'null'); } catch { return null; } })();
    for (const b of D.parse(load('poegems.bench'))) {
      if (D.isEmpty(b)) continue;
      const main = b.skills.find(s => s.role === 'main') || (b.skills.length === 1 ? b.skills[0] : null), arm = b.slots.main;      // ana skill'i kullanıcı seçmediyse uydurmayız
      if (!b.name && !b.char.cls && !b.skills.length && !Object.keys(b.slots).length) continue;
      out.push({ kind: 'bench', id: b.id, name: b.name, cls: b.char.cls || '', asc: names[b.char.asc] || '', level: b.char.level || 0, main: main ? gem(main.gem) : '', weapon: arm?.name || arm?.base || '', date: b.updated || 0,
        go: () => Bench.openBuild(b.id), decode: async () => Decode.from('#b=' + await D.encode(b), null, b.name), drop: () => Bench.drop(b.id) });
    }
    const saves = BuildSaves.parse(load('poegems.pobsaves'));
    for (const e of saves) out.push({ kind: 'pob', id: e.id, name: e.name, cls: e.cls, asc: e.asc, level: e.level, main: e.skill, weapon: '', date: e.date,
      go: () => BuildView.open(e.code), decode: () => Decode.from(e.code, e.stage, e.name),
      drop: () => { try { localStorage.setItem('poegems.pobsaves', JSON.stringify(BuildSaves.remove(BuildSaves.parse(load('poegems.pobsaves')), e.id))); } catch { /* kayıt kapalı */ } } });
    if (old?.code && !saves.some(e => e.code === old.code)) out.push({ kind: 'decode', id: 'decode', name: old.name || '', cls: old.about?.cls || '', asc: old.about?.asc || '', level: old.about?.level || 0, main: old.about?.main || '', weapon: old.about?.weapon || '', date: old.about?.date || 0,
      go: () => Decode.resume(), decode: null, drop: null });
    return out.sort((a, b) => b.date - a.date);
  }
  const KIND = () => ({ bench: _('Atölye'), pob: _('Kayıtlı PoB kodu'), decode: _('Son çözümlenen') });
  const when = date => (date ? _('Son düzenleme: {0}', new Date(date).toLocaleDateString(SITE_LANG === 'tr' ? 'tr-TR' : 'en-GB', { day: 'numeric', month: 'long', year: 'numeric' })) : '');
  const titleOf = e => e.name || [e.asc || e.cls, e.weapon, e.main].filter(Boolean).join(' · ') || _('Adsız build');

  function card(e, repaint) {
    const erase = e.drop && repaint ? button(_('Sil'), ev => { if (ev.target.dataset.sure) { e.drop(); repaint(); } else { ev.target.dataset.sure = '1'; ev.target.textContent = _('Emin misin?'); } }, 'ds-btn ghost small') : null;
    return el('article', { className: 'bl-card' }, e.cls ? el('img', { src: `/art/${e.cls.toLowerCase()}.webp`, alt: '', loading: 'lazy', onerror: ev => ev.target.remove() }) : null,
      el('div', { className: 'bl-info' }, el('small', { className: 'bl-kind k-' + e.kind, textContent: KIND()[e.kind] }), el('b', { textContent: titleOf(e) }),
        el('span', { lang: 'en', textContent: [e.asc && e.cls ? `${e.cls} · ${e.asc}` : e.cls].filter(Boolean).join('') || '' }), el('span', {}, [e.main && _('Ana skill: {0}', e.main), !e.main && e.weapon && _('Silah: {0}', e.weapon), e.level && _('Sv {0}', e.level)].filter(Boolean).join(' · ')), el('small', { textContent: when(e.date) })),
      el('div', { className: 'bl-acts' }, button(_('Devam et'), e.go, 'ds-btn small primary'), e.decode ? button(_('Çözümle'), e.decode, 'ds-btn small') : null, erase));
  }

  async function open() {
    const host = document.getElementById('mybuilds-body');
    await ready();
    let only = '';
    const paint = () => {
      const all = list(), kinds = KIND(), shown = all.filter(e => !only || e.kind === only);
      host.replaceChildren(...[el('p', { className: 'ds-lead', textContent: _('Build\'lerin yalnız bu tarayıcıda durur; sunucuya gönderilmez. Tarayıcı verilerini silersen gelmezler.') }),
        el('div', { className: 'ds-row' }, el('a', { className: 'ds-btn', href: L('/atolye'), textContent: _('Atölyeyi aç') }), el('a', { className: 'ds-btn', href: L('/cozumle'), textContent: _('PoB kodu çözümle') })),
        all.length > 1 ? el('div', { className: 'ds-row', role: 'group', ariaLabel: _('Türe göre süz') }, ...[['', _('Hepsi ({0})', all.length)], ...Object.keys(kinds).filter(k => all.some(e => e.kind === k)).map(k => [k, `${kinds[k]} (${all.filter(e => e.kind === k).length})`])].map(([k, text]) => button(text, () => { only = k; paint(); }, 'chip' + (only === k ? ' on' : ''), { ariaPressed: String(only === k) }))) : null,
        shown.length ? el('div', { className: 'bl-list' }, ...shown.map(e => card(e, paint))) : el('div', { className: 'ds-empty' }, el('b', { textContent: _('Henüz kayıtlı build yok') }), el('p', { textContent: _('Atölyede ilk seçimini yaptığında ya da bir PoB kodu kaydettiğinde burada görünür.') }))].filter(Boolean));
    };
    paint();
  }
  window.openMyBuilds = open;
  window.MyBuilds = { list, card, ready };
})();
