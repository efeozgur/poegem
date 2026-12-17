/* Yayınlanan build'ler (/b/<kod>): sunucudaki kaydı salt-okunur gösterir (/api/build?id=). Yeni yayın yoktur, eski linkler okunur. Metinler (build adı, adım adı, not) kullanıcı içeriğidir:
   yalnızca textContent ile eklenir.
   shareLink(): dokunmatik cihazda paylaş menüsü, yoksa panoya kopyalama. */
async function shareLink(url, title, say) {
  if (navigator.share && matchMedia('(pointer: coarse)').matches) {
    try { await navigator.share({ title, url }); return; } catch (error) { if (error.name === 'AbortError') return; }
  }
  try {
    await navigator.clipboard.writeText(url);
    say(_('Link kopyalandı.'));
  } catch {
    prompt(_('Link:'), url);
  }
}

(() => {
  let token = 0;
  const ROLE = { main: _('Ana'), side: _('Yan'), utility: _('Yardımcı') };
  const gemName = id => byId.get(id)?.name;

  // Bu tarayıcıda yayınlanmış build'lerin silme anahtarı (eski yayın kaydı).
  const published = () => { try { const v = JSON.parse(localStorage.getItem('poegems.published') || '[]'); return Array.isArray(v) ? v : []; } catch { return []; } };
  const secret = id => published().find(p => p.id === id)?.secret;
  async function remove(id, say) {
    if (!confirm(_('Bu build yayından kaldırılsın mı? Link artık açılmaz.'))) return;
    try {
      const r = await fetch('/api/build/delete', { method: 'POST', body: JSON.stringify({ id, secret: secret(id) }) });
      if (!r.ok) throw new Error(r.status);
      localStorage.setItem('poegems.published', JSON.stringify(published().filter(p => p.id !== id)));
      say(_('Build yayından kaldırıldı.'));
    } catch { say(_('Kaldırılamadı, biraz sonra tekrar dene.')); }
  }

  function skillLine(k) {
    const supports = k.supports.map(gemName).filter(Boolean);
    return el('li', {}, el('strong', { textContent: gemName(k.gem) }), el('span', { className: 'sub', textContent: ` · ${ROLE[k.role] || ''} · ${_('Sv {0}', k.level)}` }),
      supports.length ? el('div', { className: 'sub', textContent: supports.join(' · ') }) : null);
  }

  function stepCard(build, s, i) {
    const skills = s.skills.filter(k => byId.has(k.gem));
    const show = s.nodes.length ? el('button', { className: 'chip', textContent: _('Ağaçta göster'), title: _('Bu adıma kadar alınan node\'ları pasif ağaç sayfasında açar'),
      onclick: () => { Tree.pending = { cls: build.cls, asc: build.asc, nodes: s.nodes, skills: skills.map(k => ({ gem: k.gem, level: k.level, supports: [...k.supports] })) }; navigate('/agac'); } }) : null;
    return el('section', { className: 'buildstep wz-stepcard shared-step' },
      el('div', { className: 'stephead' }, el('span', { className: 'sub', textContent: _('Adım {0}', i + 1) }), el('strong', { textContent: _('Sv {0}-{1}', s.from, s.to) }),
        s.title ? el('span', { textContent: s.title }) : null, s.nodes.length ? el('span', { className: 'sub', textContent: _('{0} pasif puan', s.nodes.length) }) : null),
      skills.length ? el('ul', { className: 'shared-skills' }, ...skills.map(skillLine)) : null,
      s.note ? el('p', { className: 'shared-note', textContent: s.note }) : null,
      show ? el('div', { className: 'stepactions' }, show) : null);
  }

  async function open(id) {
    const mine = ++token, host = $('shared-body');
    put(host, el('p', { className: 'sub', textContent: _('Build yükleniyor…') }));
    document.title = _('Build · Exilepedia');
    let build = null, status = 0;
    try {
      const r = await fetch('/api/build?id=' + encodeURIComponent(id || ''));
      status = r.status;
      if (r.ok) build = await r.json();
    } catch { /* ağ hatası: aşağıda mesaj */ }
    if (mine !== token) return;
    if (!build) {
      put(host, el('p', { className: 'sub', textContent: status === 404 ? _('Bu adreste yayınlanmış bir build yok. Silinmiş olabilir.') : _('Build yüklenemedi, biraz sonra tekrar dene.') }),
        el('p', {}, el('a', { href: L('/build'), className: 'chip', textContent: _('Build görüntüleyiciyi aç') })));
      return;
    }
    const skills = build.skills.filter(k => byId.has(k.gem));
    const missing = build.skills.length - skills.length;
    const who = build.cls;
    const say = text => { $('shared-msg').textContent = text; };
    document.title = _('{0} · Build · Exilepedia', build.name || who);
    put(host,
      el('h2', { className: 'wz-h', textContent: build.name || `${build.cls} build'i` }),
      el('div', { className: 'wz-chips' }, ...[build.cls, skills.length ? `${skills.length} skill` : '', _('{0} adım', build.steps.length)].filter(Boolean).map(t => el('span', { className: 'wz-chip', textContent: t }))),
      el('p', { className: 'sub', textContent: _('Bu build bir ziyaretçi tarafından yayınlandı; içeriği Exilepedia ekibi denetlemez. Pasif puanlar ve skill seviyeleri bir tahmindir, DPS hesabı değildir.') }),
      el('div', { className: 'stepactions' },
        el('button', { className: 'chip', textContent: _('Linki kopyala'), onclick: () => shareLink(location.origin + L('/b/' + id), build.name || _('Exilepedia build'), say) }),
        secret(id) ? el('button', { className: 'chip', textContent: _('Yayından kaldır'), onclick: () => remove(id, say) }) : null,
        el('a', { className: 'chip', href: L('/build'), textContent: _('Build görüntüleyiciyi aç') })),
      el('div', { id: 'shared-msg', className: 'sub', role: 'status' }),
      missing ? el('p', { className: 'sub warn', textContent: _('⚠ {0} skill bu build\'i yayınlayandan sonra oyun verisinden kalktığı için gösterilmiyor.', missing) }) : null,
      skills.length ? el('section', { className: 'wz-stepcard' }, el('h3', { className: 'wz-h', textContent: _('Skill\'ler') }), el('ul', { className: 'shared-skills' }, ...skills.map(skillLine))) : null,
      ...build.steps.map((s, i) => stepCard(build, s, i)));
  }

  window.openShared = open;
})();
