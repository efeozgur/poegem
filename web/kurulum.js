/* Gem kurulumu planlayıcı (/kurulum): pasif ağaç olmadan skill + seviye + support seç, Spirit toplamını ve uyarıları gör, link ile paylaş.
   Düzenleyici web/skilleditor.js'te (ortak, /build da kullanır). Burada yalnız sayfaya özgü kısımlar var: kendi kısa paylaşım kodu
   (ağaç verisine bağlı değildir), kayıt, düğmeler ve ?k= bağlantısı.
   Kod: bayt 1 = sürüm (2; 1 de okunur), 16 bit gem imzası, skill sayısı, her skill için [gem sırası 16 bit, seviye, slot sayısı, hedef maskesi,
   support sayısı, support sıraları 16 bit]. Sürüm 1'de slot sayısı ve hedef maskesi yoktur (5 slot, hedefsiz sayılır). */
(() => {
  const { GOALS, MAX_SKILLS, MAX_SUPPORTS, DEFAULT_SLOTS } = SkillEditor;
  const KEY = 'poegems.setup';
  const state = { skills: [], loaded: false };
  let order = null, slotOf = null;

  /* ---- paylaşım kodu ---- */
  // Gem sıraları ağaç kodundakiyle aynı kuralla (sıralı kimlikler) üretilir; imza gem listesi değişince tutmaz.
  function gemOrder() {
    if (!order) {
      order = index.map(g => g.id).sort();
      slotOf = new Map(order.map((id, i) => [id, i]));
    }
    return order;
  }
  function signature() {
    let h = 5381;
    for (const ch of gemOrder().join(',')) h = (Math.imul(h, 33) ^ ch.charCodeAt(0)) >>> 0;
    return h & 0xFFFF;
  }
  const toBase64Url = bytes => btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const fromBase64Url = text => {
    const clean = text.replace(/-/g, '+').replace(/_/g, '/');
    return Uint8Array.from(atob(clean + '='.repeat((4 - clean.length % 4) % 4)), c => c.charCodeAt(0));
  };

  function encode() {
    gemOrder();
    const skills = state.skills.filter(s => slotOf.has(s.gem)).slice(0, MAX_SKILLS);
    const sig = signature();
    const bytes = [2, sig >> 8, sig & 255, skills.length];
    const put16 = value => bytes.push(value >> 8, value & 255);
    for (const skill of skills) {
      const supports = skill.supports.filter(id => slotOf.has(id)).slice(0, MAX_SUPPORTS);
      put16(slotOf.get(skill.gem));
      const mask = GOALS.reduce((m, [key], bit) => m | (skill.goals.includes(key) ? 1 << bit : 0), 0);
      bytes.push(Math.min(255, skill.level), skill.slots, mask, supports.length);
      supports.forEach(id => put16(slotOf.get(id)));
    }
    return toBase64Url(bytes);
  }

  function decode(text) {
    const bytes = fromBase64Url(text.trim());
    let pos = 0;
    const next = () => {
      if (pos >= bytes.length) throw new Error('geçersiz kod');
      return bytes[pos++];
    };
    const uint16 = () => (next() << 8) | next();
    const version = next();
    if (version !== 1 && version !== 2) throw new Error('geçersiz kod');
    gemOrder();
    if (uint16() !== signature()) throw new Error('sürüm');
    const total = next();
    if (total > MAX_SKILLS) throw new Error('geçersiz kod');
    const skills = [];
    for (let i = 0; i < total; i++) {
      const gem = order[uint16()], level = next();
      const slots = version === 2 ? next() : DEFAULT_SLOTS, mask = version === 2 ? next() : 0, count = next();
      const supports = Array.from({ length: count }, () => order[uint16()]);
      if (!gem || !byId.has(gem)) throw new Error('geçersiz kod');
      const list = [...new Set(supports.filter(id => id && byId.has(id)))].slice(0, MAX_SUPPORTS);
      skills.push({
        gem, level: Math.min(40, Math.max(1, level)), supports: list,
        slots: Math.min(MAX_SUPPORTS, Math.max(1, list.length, slots)),
        goals: GOALS.filter((_unused, bit) => mask & (1 << bit)).map(([key]) => key),
      });
    }
    return skills;
  }

  const save = () => localStorage.setItem(KEY, encode());
  const say = text => { $('setup-msg').textContent = text; };               // skill listesi ile ilgili durum satırı (üstte)
  const barSay = text => { $('setup-barmsg').textContent = text; };        // kaydet / paylaş düğmelerinin mesajı (altta)
  const editor = SkillEditor.create($('setup-list'), {
    skills: () => state.skills, onChange: () => { save(); paintSynergy(); paintStarters(); $('setup-result-h').hidden = !state.skills.length; }, say,
    onDraw: ({ skills, supports }) => { $('setup-count').textContent = skills ? _('{0} skill, {1} support', skills, supports) : ''; },
  });
  const paintSynergy = () => Synergy.panel($('setup-synergy'), () => state.skills, {
    add: id => { state.skills.push({ gem: id, level: 20, supports: [], slots: SkillEditor.DEFAULT_SLOTS, goals: [] }); save(); draw(); },
  });
  const draw = () => { editor.draw(); paintSynergy(); paintStarters(); paintSaves(); $('setup-result-h').hidden = !state.skills.length; };

  /* ---- ortak: kayıtlı plan yükleme (openSetup ve skill ekleme kullanır) ---- */
  function ensureLoaded() {
    if (state.loaded) return;
    state.loaded = true;
    try {
      const saved = localStorage.getItem(KEY);
      if (saved) state.skills = decode(saved);
    } catch { localStorage.removeItem(KEY); /* gem listesi değişmiş olabilir */ }
  }
  // Bir skill'i plana ekler ve oyunun önerdiği support'larla doldurur. Gem kartındaki düğme ve "Hızlı başla" kullanır.
  async function addSkill(id, supports) {
    ensureLoaded();
    if (state.skills.length >= MAX_SKILLS) return 'full';
    if (state.skills.some(s => s.gem === id)) return 'have';
    const skill = { gem: id, level: 20, supports: [], slots: DEFAULT_SLOTS, goals: [] };
    // supports verildiyse (Workshop) onlar takılır; karakterde tek olabilenler (once) ikinci kez alınmaz.
    if (supports) skill.supports.push(...supports.filter(sup => !(byId.get(sup)?.once && state.skills.some(s => s.supports.includes(sup)))));
    else try {
      const gem = await getGem(id);
      skill.supports.push(...SkillEditor.pickSupports(skill, gem, { others: state.skills }).picks);
    } catch { /* ayrıntı gelmezse boş skill eklenir */ }
    state.skills.push(skill);
    save();
    return 'ok';
  }
  window.Setup = { add: addSkill };

  /* ---- "Bu sayfa ne işe yarar?" paneli: her açılışta kapalı gelir, istenince açılır ---- */
  // Başlığın iki yanında gerçek skill simgeleri (süs): dışa doğru küçülür ve solar.
  const gemIcon = name => index.find(g => g.name === name)?.icon;
  const medal = (name, size) => { const url = gemIcon(name); return url ? el('span', { className: 'pl-hmedal', style: `--s:${size}px` }, el('img', { src: url, alt: '' })) : null; };
  function paintHero() {
    const left = [['Ice Shot', 44], ['Arc', 56], ['Fireball', 70]], right = [['Spark', 70], ['Ice Nova', 56], ['Flameblast', 44]];
    put($('setup-gems-l'), ...left.map(([n, s]) => medal(n, s)).filter(Boolean));
    put($('setup-gems-r'), ...right.map(([n, s]) => medal(n, s)).filter(Boolean));
  }
  function paintGuide() {
    const box = $('setup-guide');
    if (box.dataset.ready) return;
    box.dataset.ready = '1';
    paintHero();
    // Adım kartı: gerçek gem simgesi madalyonda (3. adımda Spirit küresi).
    const step = (n, gem, title, text) => el('div', { className: 'pl-step' }, el('span', { className: 'pl-num', textContent: n }),
      gem ? el('span', { className: 'pl-medal' }, el('img', { src: gemIcon(gem) || '', alt: '' })) : el('span', { className: 'pl-medal orbmini' }),
      el('b', { textContent: title }), el('p', { textContent: text }));
    const feat = (emoji, title, text) => el('div', { className: 'pl-feat' }, el('span', { className: 'pl-emoji', textContent: emoji }),
      el('div', {}, el('b', { textContent: title }), el('p', { textContent: text })));
    const details = el('details', { className: 'pl-guide' },
      el('summary', { textContent: _('Bu sayfa ne işe yarar?') }),
      el('p', { className: 'pl-lead', textContent: _('Skill planlayıcı, oyuna girmeden skill ve support kurulumunu denemen içindir: hangi skill\'e hangi support\'u takacağını seç; Spirit\'inin yetip yetmediğini, boşa giden support\'ları ve skill\'lerinin birbirini nasıl tamamladığını gör. Pasif ağaç ya da Path of Building kodu gerekmez.') }),
      el('div', { className: 'pl-steps' },
        step('1', 'Fireball', _('Skill ekle'), _('Aşağıdaki "Hızlı başla"dan bir skill\'e bas ya da "+ Skill ekle" ile istediğini ara.')),
        step('2', 'Wildshards II', _('Support tak'), _('Her skill\'in en çok 5 support soketi var. ⭐ "En iyileri ekle" oyunun önerdiklerini kendisi takar.')),
        step('3', '', _('Sonucu oku'), _('Altta toplam Spirit, uyarılar ve sinerji önerileri çıkar. Beğendiysen kaydet ya da paylaş.'))),
      el('h3', { textContent: _('Neler yapabilirsin?') }),
      el('div', { className: 'pl-feats' },
        feat('⚡', _('Spirit hesabı'), _('Aura ve meta gem\'lerin Spirit maliyetini toplar; havuzunu girersen aşımı gösterir.')),
        feat('⚠️', _('Uyarılar'), _('Birbirini engelleyen ya da boşa giden support\'ları işaretler.')),
        feat('🔗', _('Sinerji'), _('Skill\'lerin birbirini tamamlayıp tamamlamadığını ve eksik parçaları söyler.')),
        feat('💾', _('Kaydet ve paylaş'), _('Planı adlandırıp sakla; link, kod ya da metin olarak paylaş.'))),
      el('p', { className: 'sub pl-note', textContent: _('Bu araç hasar (DPS) hesaplamaz. Hazır bir build\'i incelemek için Path of Building kodunu Build sayfasında aç.') }));
    box.append(details);
    $('setup-info').onclick = () => { details.open = true; details.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
  }

  /* ---- Hızlı başla: plan boşken sık kullanılan skill'ler ---- */
  const STARTERS = ['Fireball', 'Arc', 'Spark', 'Ice Nova', 'Lightning Arrow', 'Ice Shot', 'Boneshatter', 'Falling Thunder', 'Tornado Shot', 'Flameblast', 'Contagion', 'Rolling Slam'];
  function paintStarters() {
    const box = $('setup-starters');
    if (state.skills.length) return put(box);
    const list = STARTERS.map(name => index.find(g => g.name === name && !g.support && g.tier !== 0)).filter(Boolean);
    put(box, el('h3', { textContent: _('Hızlı başla') }),
      el('p', { className: 'sub', textContent: _('Bir skill seç; oyunun önerdiği support\'larla birlikte plana eklenir.') }),
      el('div', { className: 'setup-starters' }, ...list.map(g => el('button', { type: 'button', className: 'chip starter', title: g.tags.slice(0, 4).join(' · '),
        onclick: async () => { await addSkill(g.id); draw(); } }, icon(g.icon), g.name))));
  }

  /* ---- Kayıtlı planlar (adlandırılmış, en çok 30; yalnız bu tarayıcıda) ---- */
  const SAVES = 'poegems.setupsaves', MAX_SAVES = 30;
  const readSaves = () => { try { const list = JSON.parse(localStorage.getItem(SAVES)); return Array.isArray(list) ? list.filter(e => e && typeof e.code === 'string') : []; } catch { return []; } };
  const writeSaves = list => { try { localStorage.setItem(SAVES, JSON.stringify(list.slice(0, MAX_SAVES))); } catch { /* kalıcı olmasa da çalışır */ } };
  function paintSaves() {
    const box = $('setup-saves'), list = readSaves();
    if (!list.length) return put(box);
    const date = ms => new Date(ms).toLocaleDateString(SITE_LANG === 'en' ? 'en-GB' : 'tr-TR');
    put(box, el('h3', { textContent: _('Kayıtlı planlar') }), el('ul', { className: 'setup-saves' }, ...list.map(e => el('li', {},
      el('div', { className: 'setup-savedname' }, el('b', { textContent: e.name }), el('small', { className: 'sub', textContent: `${_p(e.count || 0, '{0} skill')} · ${date(e.date)}` })),
      el('div', { className: 'setup-savedacts' },
        el('button', { type: 'button', className: 'chip primary', textContent: _('Aç'), onclick: () => openSave(e) }),
        el('button', { type: 'button', className: 'chip', textContent: _('Adını değiştir'), onclick: () => {
          const name = (prompt(_('Yeni ad:'), e.name) || '').trim().slice(0, 40);
          if (name) { writeSaves(readSaves().map(x => x.id === e.id ? { ...x, name } : x)); paintSaves(); }
        } }),
        el('button', { type: 'button', className: 'chip', textContent: _('Sil'), onclick: () => {
          if (confirm(_('"{0}" kaydı silinsin mi?', e.name))) { writeSaves(readSaves().filter(x => x.id !== e.id)); paintSaves(); }
        } }))))),
      el('p', { className: 'sub', textContent: _('Kayıtlar yalnız bu tarayıcıda; tarayıcı verisini silersen gider.') }));
  }
  function openSave(e) {
    const current = state.skills.length ? encode() : '';
    if (current && current !== e.code && !readSaves().some(x => x.code === current) && !confirm(_('Mevcut planın kayıtlı değil; açılırsa değişir. Devam edilsin mi?'))) return;
    try {
      state.skills = decode(e.code);
      editor.ui.slot = null;
      save(); draw();
      barSay(_('"{0}" açıldı.', e.name));
    } catch (error) {
      barSay(error.message === 'sürüm' ? _('Bu kayıt başka bir gem sürümüne ait, yüklenemedi.') : _('Geçersiz kurulum kodu.'));
    }
  }

  /* ---- paylaşım ve sıfırlama ---- */
  async function copy(text, done) {
    try {
      await navigator.clipboard.writeText(text);
      barSay(done);
    } catch {
      barSay(_('Panoya kopyalanamadı; adres çubuğundaki bağlantıyı elle kopyala.'));
    }
  }
  async function shareLink() {
    if (!state.skills.length) return barSay(_('Paylaşmak için önce skill ekle.'));
    const url = `${location.origin}${L('/kurulum')}?k=${encode()}`;
    if (navigator.share && matchMedia('(pointer: coarse)').matches) {
      try { return await navigator.share({ title: _('Exilepedia gem kurulumu'), url }); } catch { /* vazgeçildi */ }
    }
    copy(url, _('Bağlantı kopyalandı.'));
  }
  $('setup-link').onclick = shareLink;
  $('setup-copy').onclick = () => {
    if (!state.skills.length) return barSay(_('Kopyalanacak skill yok.'));
    copy(encode(), _('Kod kopyalandı.'));
  };
  $('setup-paste').onclick = () => {
    const text = prompt(_('Kurulum kodunu ya da /kurulum?k= bağlantısını yapıştır:'));
    if (!text) return;
    try {
      const code = text.includes('k=') ? new URLSearchParams(text.slice(text.indexOf('?') + 1)).get('k') || '' : text;
      state.skills = decode(code);
      editor.ui.slot = null;
      save(); draw();
      barSay(_('{0} skill yüklendi.', state.skills.length));
    } catch (e) {
      barSay(e.message === 'sürüm' ? _('Bu kod başka bir gem sürümüne ait, yüklenemedi.') : _('Geçersiz kurulum kodu.'));
    }
  };
  $('setup-save').onclick = () => {
    if (!state.skills.length) return barSay(_('Kaydetmek için önce skill ekle.'));
    const list = readSaves();
    if (list.length >= MAX_SAVES) return barSay(_('En fazla {0} plan kaydedilebilir; birini sil.', MAX_SAVES));
    const name = (prompt(_('Plan adı:'), _('Plan {0}', list.length + 1)) || '').trim().slice(0, 40);
    if (!name) return;
    writeSaves([{ id: Date.now().toString(36), name, code: encode(), date: Date.now(), count: state.skills.length }, ...list]);
    paintSaves();
    barSay(_('"{0}" kaydedildi.', name));
  };
  // Discord ya da foruma yapıştırılabilir özet.
  $('setup-text').onclick = () => {
    if (!state.skills.length) return barSay(_('Kopyalanacak skill yok.'));
    const name = id => byId.get(id)?.name || id;
    const lines = state.skills.map(s => `${name(s.gem)} (${_('Sv')} ${s.level}): ${s.supports.map(name).join(', ') || '—'}`);
    const spirit = SkillEditor.totalSpirit(state.skills);
    if (spirit) lines.push(`Spirit: ${spirit}`);
    lines.push(location.origin + L('/kurulum'));
    copy(lines.join('\n'), _('Metin kopyalandı.'));
  };
  $('setup-reset').onclick = () => {
    if (state.skills.length && !confirm(_('Tüm skill\'ler silinsin mi?'))) return;
    state.skills = [];
    editor.ui.slot = null;
    save(); draw();
    barSay(''); say('');
  };

  /* app.js "/kurulum" rotasında çağırır; kayıtlı kurulum ya da ?k= bağlantısı ilk açılışta yüklenir. */
  window.openSetup = () => {
    paintGuide();
    ensureLoaded();
    const shared = new URLSearchParams(location.search).get('k');
    if (shared) {
      try {
        const skills = decode(shared);
        if (!state.skills.length || confirm(_('Paylaşılan kurulum yüklensin mi? Mevcut kurulumun değişir.'))) {
          state.skills = skills;
          save();
          say(_('Paylaşılan kurulum yüklendi ({0} skill).', skills.length));
        }
      } catch (e) {
        say(e.message === 'sürüm' ? _('Bu bağlantı başka bir gem sürümüne ait, yüklenemedi.') : _('Geçersiz kurulum bağlantısı.'));
      }
      history.replaceState({}, '', L('/kurulum'));
    }
    draw();
  };
})();
