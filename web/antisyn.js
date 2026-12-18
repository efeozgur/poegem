/* Ters sinerji uyarıları: bir skill'e takılı support'ların birbirini ya da skill'i engellemesi.
   Kurallar oyunun kendi metninden gelir (synergy.py: support'un "Supported Skills cannot ..." satırları -> blocks;
   skill/support'un durum yaratma/kullanma bilgisi -> gives/uses). Elle yazılmış sayı yoktur; metin eşleşmesidir, oyunda doğrulanmadı.
   Kullanım: Anti.check(skillGem, supportIds, byId) ve Anti.build(skills, byId); ikisi de /api/index girdileriyle çalışır. */
(() => {
  // Oyun terimleri iki dilde de İngilizce kalır.
  const LABEL = {
    crit: 'Critical Hits', freeze: 'Freeze', shock: 'Shock', ignite: 'Ignite', bleed: 'Bleeding', stun: 'Stun', pin: 'Pin',
    armour_break: 'Armour Break', parried: 'Parried',
    'consume:fire_infusion': 'Fire Infusion', 'consume:cold_infusion': 'Cold Infusion', 'consume:lightning_infusion': 'Lightning Infusion',
    'consume:frenzy': 'Frenzy Charge', 'consume:power': 'Power Charge', 'consume:endurance': 'Endurance Charge',
  };
  const label = key => LABEL[key] || key;
  const name = g => g?.name || '?';
  // Skill'in kendi başına yapabildiği şeyler: { gives, uses } -> 2 = metinde açık, 1 = yalnız hasar türünden.
  const makes = (skill, key) => skill?.gives?.[key] || 0;
  const consumes = (skill, state) => skill?.uses?.[state] === 'consume';

  // Bir skill'in support'ları arasındaki sorunlar: [{ level: 'block' | 'warn', text, ids: [support kimlikleri] }]
  function check(skill, supportIds, byId) {
    const out = [];
    const supports = supportIds.map(id => byId.get(id)).filter(Boolean);
    for (const s of supports) {
      for (const key of s.blocks || []) {
        if (key.startsWith('consume:')) {
          const state = key.slice(8);
          if (consumes(skill, state)) out.push({ level: 'block', ids: [s.id],
            text: _('⛔ {0}: {1} tüketmeyi engelliyor, ama bu skill onu tüketiyor.', name(s), label(key)) });
          continue;
        }
        if (key !== 'crit') {
          const own = makes(skill, key);
          if (own === 2) out.push({ level: 'block', ids: [s.id], text: _('⛔ {0}: bu skill\'in {1} yeteneğini kapatıyor.', name(s), label(key)) });
          else if (own === 1) out.push({ level: 'warn', ids: [s.id], text: _('⚠ {0}: bu skill\'in {1} yaratma ihtimalini kapatıyor (hasar türünden).', name(s), label(key)) });
        }
        for (const o of supports) {
          if (o === s) continue;
          if (key === 'crit' ? o.critUse : o.uses?.[key])
            out.push({ level: 'warn', ids: [s.id, o.id],
              text: _('⚠ {0} {1} engelliyor, ama {2} buna ihtiyaç duyuyor.', name(s), label(key), name(o)) });
        }
      }
    }
    return out;
  }

  // Build düzeyi: meta gem'in enerji olayını, hasar veren bütün skill'ler engelliyorsa tetiklenmez.
  // skills: [{ gem, supports }]. Yalnız Attack / Spell türündeki skill'ler "olayı yaratabilen" sayılır.
  function build(skills, byId) {
    const out = [];
    // Karakterde tek olan support (Lineage, Spirit rezerve eden) birden çok skill'de.
    const holders = new Map();
    for (const s of skills) for (const id of s.supports || []) if (byId.get(id)?.once) holders.set(id, [...holders.get(id) || [], name(byId.get(s.gem))]);
    for (const [id, list] of holders) {
      if (list.length > 1) out.push({ level: 'block', ids: [id],
        text: _('⛔ {0}: karakterde yalnız bir skill\'e takılabilir, burada {1} üzerinde.', name(byId.get(id)), list.join(', ')) });
    }
    const damaging = skills.filter(s => ['Attack', 'Spell'].includes(byId.get(s.gem)?.type) && !byId.get(s.gem)?.tags?.includes('Meta'));
    if (!damaging.length) return out;
    for (const s of skills) {
      const meta = byId.get(s.gem);
      if (!meta?.trigger?.length) continue;
      const blockedAll = d => (d.supports || []).some(id => meta.trigger.every(key => (byId.get(id)?.blocks || []).includes(key)));
      if (damaging.every(blockedAll))
        out.push({ level: 'warn', ids: [meta.id], text: _('⚠ {0} enerjiyi şu olaylardan kazanır: {1}. Hasar veren bütün skill\'lerde bunu engelleyen bir support var; tetiklenmeyebilir.', name(meta), meta.trigger.map(label).join(', ')) });
    }
    return out;
  }

  const api = { check, build, label };
  if (typeof module !== 'undefined') module.exports = api; else window.Anti = api;
})();
