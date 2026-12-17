/* Keystone önerisi: seçilen skill'lere göre hangi keystone'ların uyduğunu, hangilerinin çeliştiğini ve ağaçta kaç puan uzakta olduğunu söyler.
   Bu bir DPS hesabı DEĞİLDİR ve PoB ile doğrulanmamıştır: keystone'lar çift kenarlıdır, bu yüzden satır puanlaması yerine KEYSTONE ADINA göre
   elle yazılmış kurallar kullanılır (id'ler yamayla değişebilir, adlar kararlıdır). Kural yalnızca skill verisinden ÖLÇÜLEBİLEN bir durumda
   (ör. ateş payı, kritik hedefi, Totem etiketi) "uygun" ya da "çelişir" der; ölçülemeyen her şey "duruma bağlı"dır (hüküm yok, yalnız metin).
   Tablosuz yeni keystone (yama sonrası) otomatik "duruma bağlı" olur.
   Tarayıcıda window.Keystones, Node'da module.exports olarak kullanılır (testler için). */
(() => {
  const pct = x => Math.round(x * 100);
  const SPIRIT_TAGS = ['minion', 'aura', 'herald', 'companion', 'command'];

  /* Kurallar: ctx => null | { verdict: 'fit' | 'clash' | 'depends', why: 'Türkçe neden' }
     ctx: { P (Planner.profile), list (profile'a verilen skill listesi), W (hasarlı skill'ler), frac(pred) (rol ağırlıklı oran 0..1), has(tag) } */
  const RULES = {
    'Avatar of Fire': c => {
      const other = c.P.elem.cold + c.P.elem.lightning + c.P.elem.chaos + c.P.elem.physical;
      if (other >= 0.3) return { verdict: 'clash', why: _('Skill\'lerinin yaklaşık %{0}\'i ateş dışı hasar veriyor; bu keystone ateş dışı hasarı tamamen kapatır.', pct(other)) };
      if (c.P.elem.fire >= 0.8) return { verdict: 'fit', why: _('Skill\'lerinin yaklaşık %{0}\'i ateş hasarı: hasarın %75\'i ateşe çevrilir (ateş dışı hasar vermezsin).', pct(c.P.elem.fire)) };
      return null;
    },
    'Resolute Technique': c => {
      if (c.P.crit >= 0.3) return { verdict: 'clash', why: _('Kritik hedefin var; bu keystone kritik vuruşu tamamen kapatır.') };
      if (c.P.kind.attack >= 0.6 && c.P.kind.spell < 0.3 && c.P.crit < 0.2) return { verdict: 'fit', why: _('Skill\'lerin ağırlıkla attack ve kritik hedefin yok: İsabet Puanı iki katına çıkar, kritik zaten kullanmıyorsun.') };
      return null;
    },
    'Blackflame Covenant': c => (c.P.elem.fire >= 0.7 && c.P.kind.spell >= 0.6)
      ? { verdict: 'fit', why: _('Ateş spell ağırlıklı build\'ler için yazılmış keystone: ateş spell\'lerinin hasarı kaosa dönüşür ve yine yakar.') } : null,
    'Ancestral Bond': c => c.frac(c.has('totem')) >= 0.5
      ? { verdict: 'fit', why: _('Ana skill\'in Totem: totem limiti iki katına çıkar ve yerleştirmek için Charge gerekmez (her totem 75 Spirit ayırır).') } : null,
    'Necromantic Talisman': c => c.P.kind.minion >= 0.5
      ? { verdict: 'fit', why: _('Ana skill\'in minion tabanlı: kolyenin bonusları senin yerine minion\'larına uygulanır.') } : null,
    'Wildsurge Incantation': c => c.frac(s => c.has('storm')(s) || c.has('plant')(s)) >= 0.5
      ? { verdict: 'fit', why: _('Ana skill\'in Storm/Plant etiketli: bu spell\'ler %50 fazla hasar verir ve %50 az maliyetlidir (süreleri %75 kısalır).') } : null,
    'Crimson Assault': c => c.P.ail.bleed >= 0.5
      ? { verdict: 'fit', why: _('Kanama hedefin var: kanama etkisi %50 artar, kanama Aggravated olur (süresi 1 saniyeye iner).') } : null,
    'Withering Disintegration': c => {
      const dot = Math.max(c.P.ail.ignite, c.P.ail.bleed, c.P.ail.poison);
      if (dot >= 0.3) return { verdict: 'clash', why: _('Yakma/kanama/zehir gibi zamanla hasar hedefin var; bu keystone sana zamanla hasar vermeyi tamamen kapatır.') };
      if (c.P.elem.chaos >= 0.5) return { verdict: 'fit', why: _('Skill\'lerin ağırlıkla kaos hasarı vuruyor ve zamanla hasar hedefin yok: Withered, Chaos Hit hasarını da artırır.') };
      return null;
    },
    'Embrace the Night': c => c.list.some(s => (s.tags || []).some(t => SPIRIT_TAGS.includes(String(t).toLowerCase())))
      ? { verdict: 'clash', why: _('Skill\'lerinde minion/aura/herald/companion var; bu skill\'ler Spirit ister, bu keystone ise Spirit\'ini tamamen sıfırlar.') } : null,
    'Lord of the Wilds': c => c.list.some(s => (s.tags || []).some(t => SPIRIT_TAGS.includes(String(t).toLowerCase())))
      ? { verdict: 'clash', why: _('Skill\'lerinde Spirit isteyen skill var; bu keystone Spirit\'ini yarıya indirir ve minion olmayan skill\'lerin rezervasyon verimini %50 düşürür.') } : null,
    // Bilgi (hüküm yok): skill'lerinde ilgili bir şey var diye metne dikkat çeker.
    'Elemental Equilibrium': c => c.frac(s => /infusion/.test(s.text || '')) >= 0.5
      ? { verdict: 'depends', why: _('Skill\'lerin Infusion kullanıyor: bu keystone oluşan Infusion Remnant\'ın elementini bir sonrakine kaydırır (Lightning, Cold, Fire döngüsü).') } : null,
    'Trarthan Ingenuity': c => c.frac(c.has('grenade')) >= 0.5
      ? { verdict: 'depends', why: _('Grenade skill\'in var: silah kısıtını kaldırır, ama her kullanımda 10 Mana Flask Charge\'ı ister.') } : null,
    'Ritual Cadence': c => c.frac(c.has('invocation')) >= 0.5
      ? { verdict: 'depends', why: _('Invocation skill\'in var: bu keystone onların spell\'leri her 2 saniyede tetiklemesini sağlar.') } : null,
    'Whispers of Doom': c => c.list.some(s => (s.tags || []).some(t => String(t).toLowerCase() === 'curse'))
      ? { verdict: 'depends', why: _('Curse skill\'in var: bir lanet daha uygulayabilirsin ama lanetlerin etkinleşme gecikmesi iki katına çıkar.') } : null,
    'Trusted Kinship': c => c.list.some(s => (s.tags || []).some(t => String(t).toLowerCase() === 'companion'))
      ? { verdict: 'depends', why: _('Companion skill\'in var: iki farklı tür Companion taşıyabilirsin, Companion skill\'lerinin rezervasyon verimi %30 artar (diğerlerininki %20 düşer).') } : null,
    'Emergency Aid': c => c.list.some(s => (s.tags || []).some(t => String(t).toLowerCase() === 'companion'))
      ? { verdict: 'depends', why: _('Companion skill\'in var: Companion\'ların Low Life\'a düşünce Life Flask\'larını kullanır.') } : null,
    'Arcane Archery': c => c.W.some(s => /\bbow\b/i.test(s.weapon || ''))
      ? { verdict: 'depends', why: _('Yay skill\'in var: yayla birlikte asa kuşanabilirsin ama asanın bonusları %50 azalır.') } : null,
    'Hollow Palm Technique': c => c.W.some(s => /unarmed|quarterstaff/i.test(s.weapon || ''))
      ? { verdict: 'depends', why: _('Quarterstaff/Unarmed skill\'in var: iki el boşken Quarterstaff gibi saldırabilirsin.') } : null,
  };

  // Kural dışı ama bilinmesi gereken tek satırlık uyarılar (yalnız metindeki sonucu söyler).
  const HINTS = {
    'Chaos Inoculation': _('Maksimum Life 1 olur: yalnızca Energy Shield tabanlı kurulumlarda anlamlıdır.'),
    'Eldritch Battery': _('Maksimum Energy Shield Mana\'ya döner ve Mana maliyetleri ikiye katlanır: Energy Shield tabanlı kurulumlar için.'),
    "Zealot's Oath": _('Energy Shield yeniden dolmaz: Energy Shield tabanlı kurulumlar için.'),
    'Scarred Faith': _('Energy Shield yeniden dolmaz ve yenilenmez: Energy Shield tabanlı kurulumlar için.'),
    'Eternal Youth': _('Energy Shield yerine Life yenilenir: Life yenilenmesine dayanan kurulumlar için.'),
    'Mind Over Matter': _('Hasar önce Mana\'dan gider ama Mana yenilenmesi yarıya iner: büyük Mana havuzu olan kurulumlar için.'),
    'Blood Magic': _('Mana\'n olmaz, skill maliyetleri Life\'tan ödenir: Life harcamayı göze alan kurulumlar için.'),
    'Vaal Pact': _('Life\'ı yalnızca leech ile geri kazanırsın: yüksek Life Leech\'li kurulumlar için.'),
    'Iron Reflexes': _('Tüm Evasion Armour\'a döner: Evasion eşyası giyip Armour istiyorsan.'),
  };

  // 16 Aralık 2026 verisindeki 38 keystone'un hepsi; listede olmayan (yama sonrası gelen) keystone'a uyarı yazılır.
  const KNOWN = new Set(['Ancestral Bond', 'Arcane Archery', 'Avatar of Fire', 'Blackflame Covenant', 'Blood Magic', 'Bulwark', 'Chaos Inoculation', 'Conduit',
    'Crimson Assault', 'Eldritch Battery', 'Elemental Equilibrium', 'Embrace the Night', 'Emergency Aid', 'Eternal Youth', "Giant's Blood", 'Glancing Blows',
    'Heartstopper', 'Hollow Palm Technique', 'Indomitable Will', 'Iron Reflexes', 'Lord of the Wilds', 'Mind Over Matter', 'Necromantic Talisman', 'Oasis',
    'Pain Attunement', 'Primal Hunger', 'Resolute Technique', 'Resonance', 'Ritual Cadence', 'Scarred Faith', 'Trarthan Ingenuity', 'Trusted Kinship',
    'Unwavering Stance', 'Vaal Pact', 'Whispers of Doom', 'Wildsurge Incantation', 'Withering Disintegration', "Zealot's Oath"]);

  const NO_MASTERY = n => !n.a && n.t !== 'keystone' && n.t !== 'mastery' && n.t !== 'classStart' && !n.parent;

  /* opts: { data, graph, cls, profile (Planner.profile çıktısı), list (profile'a verilen skill listesi: { tags, text, role, weapon? }),
             have: Iterable<id> (yol çizildiyse planlanan node'lar) }
     Döner: [{ id, name, lines, verdict: 'fit'|'depends'|'clash', why, hint, cost (null = ulaşılamaz), level }] */
  function advise(opts) {
    const { data, graph, cls, profile: P, list = [], have = [] } = opts;
    const Planner = globalThis.Planner;
    const W = list.filter(s => s.role !== 'utility');
    const wt = s => s.role === 'side' ? 0.5 : 1;
    const total = W.reduce((a, s) => a + wt(s), 0);
    const ctx = {
      P, list, W,
      frac: pred => total ? W.filter(pred).reduce((a, s) => a + wt(s), 0) / total : 0,
      has: tag => s => (s.tags || []).some(t => String(t).toLowerCase() === tag),
    };
    const sources = [cls.start, ...have];
    const allowed = id => NO_MASTERY(data.nodes[id]);
    const out = [];
    for (const [id, node] of Object.entries(data.nodes)) {
      if (node.t !== 'keystone' || node.a) continue;
      const rule = RULES[node.n]?.(ctx) || null;
      const path = Planner.shortestPath(graph, sources, id, allowed);
      let level = null;
      if (path) for (let L = 1; L <= 100 && level === null; L++) if (Planner.pointsAt(L) >= path.length) level = L;
      out.push({
        id, name: node.n, lines: Planner.statsOf(data, cls, null, id),
        verdict: rule?.verdict || 'depends', why: rule?.why || '',
        hint: HINTS[node.n] || (KNOWN.has(node.n) ? '' : _('Bu keystone kural tablosunda yok (yeni olabilir): yalnızca metnine bak.')),
        cost: path ? path.length : null, level,
      });
    }
    const rank = { fit: 0, depends: 1, clash: 2 };
    const by = (a, b) => rank[a.verdict] - rank[b.verdict] || (a.cost ?? 999) - (b.cost ?? 999) || a.name.localeCompare(b.name);
    return out.sort(by);
  }

  globalThis.Keystones = { advise, RULES, HINTS, KNOWN };
  if (typeof module !== 'undefined') module.exports = globalThis.Keystones;
})();
