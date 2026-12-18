/* Build görüntüleyicinin tarayıcıdaki kayıtları (arayüzsüz; tests/buildsaves.test.js). Sunucuya bir şey gitmez.
   Kayıt: { id, code, name, cls, asc, level, skill, date, at, points }
   (at: kullanıcının kaldığı seviye, points: görevlerden aldığı pasif puan; 0 = yok). Aynı kod bir kez kaydedilir; en yeni üstte. */
(() => {
  const MAX = 30, NAME = 60;
  const text = (value, limit) => String(value ?? '').trim().slice(0, limit);
  const count = (value, max) => Math.max(0, Math.min(max, Math.floor(Number(value)) || 0));
  const clean = e => (e && typeof e.code === 'string' && e.code && typeof e.id === 'string'
    ? { id: e.id, code: e.code, name: text(e.name, NAME) || 'Build', cls: text(e.cls, 30), asc: text(e.asc, 30), level: Number(e.level) || 0, skill: text(e.skill, 60), date: Number(e.date) || 0,
      at: count(e.at, 100), points: count(e.points, 24) }
    : null);

  // Depodaki metin -> liste; bozuk metin ya da kayıt atlanır.
  function parse(stored) {
    try {
      const list = JSON.parse(stored || '[]');
      return Array.isArray(list) ? list.map(clean).filter(Boolean).slice(0, MAX) : [];
    } catch { return []; }
  }

  // Döner: { list, entry } ya da sınır doluysa { list, full: true }. Aynı kod varsa adı ve bilgileri güncellenir.
  function add(list, data, now = Date.now()) {
    const old = list.find(e => e.code === data.code);
    if (!old && list.length >= MAX) return { list, full: true };
    const entry = clean({ at: old?.at, points: old?.points, ...data, id: old?.id || now.toString(36) + Math.random().toString(36).slice(2, 6), date: now });
    return { list: [entry, ...list.filter(e => e !== old)], entry };
  }
  const rename = (list, id, name) => list.map(e => (e.id === id && text(name, NAME) ? { ...e, name: text(name, NAME) } : e));
  // Kalınan seviye / puan: sırayı ve tarihi değiştirmeden yazar.
  const progress = (list, code, at, points) => list.map(e => (e.code === code ? clean({ ...e, at, points }) : e));
  const remove = (list, id) => list.filter(e => e.id !== id);
  const find = (list, code) => list.find(e => e.code === code) || null;

  const api = { MAX, parse, add, rename, progress, remove, find };
  if (typeof module !== 'undefined') module.exports = api; else window.BuildSaves = api;
})();
