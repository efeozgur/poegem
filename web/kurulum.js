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
  const say = text => { $('setup-msg').textContent = text; };
  const editor = SkillEditor.create($('setup-list'), {
    skills: () => state.skills, onChange: () => { save(); paintSynergy(); }, say,
    onDraw: ({ skills, supports }) => { $('setup-count').textContent = skills ? _('{0} skill, {1} support', skills, supports) : ''; },
  });
  const paintSynergy = () => Synergy.panel($('setup-synergy'), () => state.skills, {
    add: id => { state.skills.push({ gem: id, level: 20, supports: [], slots: SkillEditor.DEFAULT_SLOTS, goals: [] }); save(); draw(); },
  });
  const draw = () => { editor.draw(); paintSynergy(); };

  /* ---- paylaşım ve sıfırlama ---- */
  async function copy(text, done) {
    try {
      await navigator.clipboard.writeText(text);
      say(done);
    } catch {
      say(_('Panoya kopyalanamadı; adres çubuğundaki bağlantıyı elle kopyala.'));
    }
  }
  async function shareLink() {
    if (!state.skills.length) return say(_('Paylaşmak için önce skill ekle.'));
    const url = `${location.origin}${L('/kurulum')}?k=${encode()}`;
    if (navigator.share && matchMedia('(pointer: coarse)').matches) {
      try { return await navigator.share({ title: _('Exilepedia gem kurulumu'), url }); } catch { /* vazgeçildi */ }
    }
    copy(url, _('Bağlantı kopyalandı.'));
  }
  $('setup-link').onclick = shareLink;
  $('setup-copy').onclick = () => {
    if (!state.skills.length) return say(_('Kopyalanacak skill yok.'));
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
      say(_('{0} skill yüklendi.', state.skills.length));
    } catch (e) {
      say(e.message === 'sürüm' ? _('Bu kod başka bir gem sürümüne ait, yüklenemedi.') : _('Geçersiz kurulum kodu.'));
    }
  };
  $('setup-reset').onclick = () => {
    if (state.skills.length && !confirm(_('Tüm skill\'ler silinsin mi?'))) return;
    state.skills = [];
    editor.ui.slot = null;
    save(); draw();
    say('');
  };

  /* app.js "/kurulum" rotasında çağırır; kayıtlı kurulum ya da ?k= bağlantısı ilk açılışta yüklenir. */
  window.openSetup = () => {
    if (!state.loaded) {
      state.loaded = true;
      try {
        const saved = localStorage.getItem(KEY);
        if (saved) state.skills = decode(saved);
      } catch { localStorage.removeItem(KEY); /* gem listesi değişmiş olabilir */ }
    }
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
