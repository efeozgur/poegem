/* Pasif skill ağacı. app.js'deki $, el, t, load, save, translate yardımcılarını kullanır. */
const Tree = {
  data: null, loading: null, graph: new Map(), sheets: {}, art: {},
  masteries: localStorage.getItem('poegems.masteries') === '1',
  cls: null, asc: '', nodes: new Set(), attrs: {}, skills: [], skillsDropped: false,
  cam: { x: 0, y: 0, z: 0.06 }, hover: null, preview: [], found: [], focus: null, pinned: false,
};
const SIZE = { small: 90, notable: 140, keystone: 200, jewel: 140, mastery: 200, classStart: 260, ascStart: 90 };
const FRAMES = {
  small: ['PSSkillFrame', 'PSSkillFrameHighlighted', 'PSSkillFrameActive'],
  notable: ['NotableFrameUnallocated', 'NotableFrameCanAllocate', 'NotableFrameAllocated'],
  keystone: ['KeystoneFrameUnallocated', 'KeystoneFrameCanAllocate', 'KeystoneFrameAllocated'],
  jewel: ['JewelFrameUnallocated', 'JewelFrameCanAllocate', 'JewelFrameAllocated'],
};
const ATTR_KEYS = ['s', 'd', 'i'];
const ART_RADIUS = 1900; // resmin kenarı koyulaşarak bittiği için bağlantıların altına taşabilir
const canvas = $('tree-canvas');
const ctx = canvas.getContext('2d');

const theClass = () => Tree.data.classes.find(c => c.index === Tree.cls);
const theAsc = () => theClass().asc.find(a => a.id === Tree.asc);

/* Sınıfa ve ascendancy'ye göre değişen ad, stat ve ikon. */
function info(id) {
  const node = Tree.data.nodes[id];
  let out = { ...node, ...(theClass().overrides[id] || {}), ...(theAsc()?.overrides[id] || {}) };
  if (node.attr && Tree.attrs[id]) out = { ...out, ...Tree.data.attributes[ATTR_KEYS.indexOf(Tree.attrs[id])] };
  return out;
}

const visible = node => !node.a || node.a === Tree.asc;
const starts = () => [theClass().start, ...(Tree.asc ? [theAsc().start] : [])];
const unlocked = (node, have) => !node.req || ((!node.req.a || node.req.a === Tree.asc) && node.req.nodes.every(n => have.has(n)));
const passable = (id, have) => {
  const node = Tree.data.nodes[id];
  return node.t !== 'mastery' && node.t !== 'classStart' && visible(node) && unlocked(node, have);
};

/* Alınmışlardan hedefe en kısa yol (yeni alınacak node'lar). */
function pathTo(target) {
  const have = new Set([...starts(), ...Tree.nodes]);
  if (have.has(target) || !passable(target, have)) return [];
  const previous = new Map([...have].map(id => [id, null]));
  const queue = [...have];
  for (let i = 0; i < queue.length; i++) {
    // Çoktan seçmeli seçenekler yaprak node'dur, içlerinden yol geçmez.
    if (Tree.data.nodes[queue[i]].parent && !have.has(queue[i])) continue;
    for (const next of Tree.graph.get(queue[i])) {
      if (previous.has(next) || !passable(next, have)) continue;
      previous.set(next, queue[i]);
      if (next === target) {
        const path = [];
        for (let id = target; id && !have.has(id); id = previous.get(id)) path.unshift(id);
        return path;
      }
      queue.push(next);
    }
  }
  return [];
}

/* Başlangıca bağlı kalmayan (ya da kilidi bozulan) node'ları bırakır. */
function prune() {
  let changedSomething = true;
  while (changedSomething) {
    const reached = new Set(starts()), todo = [...reached];
    while (todo.length) {
      for (const next of Tree.graph.get(todo.pop())) {
        if (!reached.has(next) && Tree.nodes.has(next)) { reached.add(next); todo.push(next); }
      }
    }
    const kept = new Set([...Tree.nodes].filter(id => reached.has(id) && passable(id, Tree.nodes)));
    changedSomething = kept.size !== Tree.nodes.size;
    Tree.nodes = kept;
  }
  Object.keys(Tree.attrs).forEach(id => { if (!Tree.nodes.has(id)) delete Tree.attrs[id]; });
}

function allocate(path) {
  path.forEach(id => {
    const parent = Tree.data.nodes[id].parent;
    // Aynı seçimin öteki seçeneği bırakılır.
    if (parent) Tree.nodes.forEach(other => { if (Tree.data.nodes[other].parent === parent) Tree.nodes.delete(other); });
    Tree.nodes.add(id);
  });
}

/* ---- durum: kayıt, paylaşım ---- */
/* Build kodu: bayt dizisi, base64url. Sunucudaki treecode.py aynı biçimi çözer (bağlantı önizlemesi için).
     0      sürüm: 2 (yalnız ağaç) ya da 3 (ağaç + skiller)
     1-2    ağaç imzası (uint16): düğüm ve bağlantı sayısından; başka bir ağaç sürümünün kodunu yakalar
     3      sınıf indeksi
     4      ascendancy: 0 yok, yoksa sınıfın ascendancy listesindeki sıra + 1
     5...   düğüm sayısı (varint), sonra artan sıradaki düğüm kimliklerinin farkları (varint)
     sonra  attribute seçilebilen düğümler için 2 bitlik seçim (0 yok, 1 s, 2 d, 3 i), baytta 4 tane
   v3 devamı: gem imzası (uint16), skill sayısı (1 bayt); her skill için gem sırası (uint16), seviye (1 bayt),
     support sayısı (1 bayt), support sıraları (uint16). "Sıra" sıralı gem kimlikleri listesindeki yerdir;
     gem listesi değişince imza tutmaz ve skiller yüklenmez (ağaç yine yüklenir).
   Eski kodlar (v1, base64 JSON, "eyJ" ile başlar) yüklenmeye devam eder. */
const MAX_SKILLS = 16, MAX_SUPPORTS = 5, SKILL_LIMIT = 9;
const signature = () => (Object.keys(Tree.data.nodes).length * 31 + Tree.data.edges.length) & 0xFFFF;
const toBase64Url = bytes => btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const fromBase64Url = text => {
  const clean = text.replace(/-/g, '+').replace(/_/g, '/');
  return Uint8Array.from(atob(clean + '='.repeat((4 - clean.length % 4) % 4)), c => c.charCodeAt(0));
};

// Gem sıraları: kimlikler sıralanır, yeri sıra olur. Aynı kural treecode.py'de.
let gemOrder = null, gemSlot = null;
function gems() {
  if (!gemOrder) {
    gemOrder = index.map(g => g.id).sort();
    gemSlot = new Map(gemOrder.map((id, i) => [id, i]));
  }
  return gemOrder;
}
function gemSignature() {
  let h = 5381;
  for (const ch of gems().join(',')) h = (Math.imul(h, 33) ^ ch.charCodeAt(0)) >>> 0;
  return h & 0xFFFF;
}

function encode() {
  const ids = [...Tree.nodes].map(Number).sort((a, b) => a - b);
  const sig = signature();
  const bytes = [2, sig >> 8, sig & 255, Tree.cls, Tree.asc ? 1 + theClass().asc.findIndex(a => a.id === Tree.asc) : 0];
  const varint = value => {
    for (; value >= 128; value >>= 7) bytes.push((value & 127) | 128);
    bytes.push(value);
  };
  varint(ids.length);
  let last = 0;
  for (const id of ids) { varint(id - last); last = id; }
  const choices = ids.filter(id => Tree.data.nodes[id].attr).map(id => 1 + ATTR_KEYS.indexOf(Tree.attrs[id]));
  for (let i = 0; i < choices.length; i += 4) {
    bytes.push(choices.slice(i, i + 4).reduce((byte, choice, j) => byte | (choice << (2 * j)), 0));
  }
  gems();
  const skills = Tree.skills.filter(s => gemSlot.has(s.gem)).slice(0, MAX_SKILLS);
  if (skills.length) {
    const gsig = gemSignature();
    bytes[0] = 3;
    bytes.push(gsig >> 8, gsig & 255, skills.length);
    const put16 = value => bytes.push(value >> 8, value & 255);
    for (const skill of skills) {
      const supports = skill.supports.filter(id => gemSlot.has(id)).slice(0, MAX_SUPPORTS);
      put16(gemSlot.get(skill.gem));
      bytes.push(Math.min(255, skill.level), supports.length);
      supports.forEach(id => put16(gemSlot.get(id)));
    }
  }
  return toBase64Url(bytes);
}

function decodeCode(bytes) {
  let pos = 0;
  const next = () => {
    if (pos >= bytes.length) throw new Error('geçersiz kod');
    return bytes[pos++];
  };
  const varint = () => {
    let value = 0, shift = 0, byte;
    do { byte = next(); value |= (byte & 127) << shift; shift += 7; } while (byte & 128 && shift < 35);
    return value;
  };
  const uint16 = () => (next() << 8) | next();
  const version = next();
  if (version !== 2 && version !== 3) throw new Error('geçersiz kod');
  if (uint16() !== signature()) throw new Error('sürüm');
  const clsIndex = next(), ascPos = next();
  const cls = Tree.data.classes.find(c => c.index === clsIndex);
  if (!cls) throw new Error('geçersiz kod');
  const count = varint();
  if (count > 2000) throw new Error('geçersiz kod');
  const nodes = [];
  let last = 0;
  for (let i = 0; i < count; i++) { last += varint(); nodes.push(String(last)); }
  const attrs = {};
  const picks = nodes.filter(id => Tree.data.nodes[id]?.attr);
  for (let i = 0; i < picks.length; i += 4) {
    const byte = next();
    picks.slice(i, i + 4).forEach((id, j) => { const choice = (byte >> (2 * j)) & 3; if (choice) attrs[id] = ATTR_KEYS[choice - 1]; });
  }
  const skills = [];
  let skillsDropped = false;
  if (version === 3) {
    const sameGems = uint16() === gemSignature();
    const total = next();
    for (let i = 0; i < total; i++) {
      const gem = uint16(), level = next(), supportCount = next();
      const supports = Array.from({ length: supportCount }, uint16);
      if (!sameGems || !gems()[gem] || skills.length >= MAX_SKILLS) continue;
      skills.push({
        gem: gems()[gem], level: Math.min(40, Math.max(1, level)),
        supports: [...new Set(supports.map(s => gems()[s]).filter(Boolean))].slice(0, MAX_SUPPORTS),
      });
    }
    skillsDropped = !sameGems && total > 0;
  }
  return { cls, asc: ascPos ? cls.asc[ascPos - 1]?.id || '' : '', nodes, attrs, skills, skillsDropped };
}

function decodeLegacy(text) {
  const data = JSON.parse(atob(text));
  const cls = Tree.data.classes.find(c => c.index === data.c);
  if (data.v !== 1 || !cls || !Array.isArray(data.n)) throw new Error('geçersiz kod');
  return { cls, asc: cls.asc.some(a => a.id === data.a) ? data.a : '', nodes: data.n, attrs: data.t || {}, skills: [], skillsDropped: false };
}

function applyData(data) {
  Tree.cls = data.cls.index;
  Tree.asc = data.asc;
  Tree.nodes = new Set(data.nodes.filter(id => Object.hasOwn(Tree.data.nodes, id)));
  Tree.attrs = Object.fromEntries(Object.entries(data.attrs).filter(([, v]) => ATTR_KEYS.includes(v)));
  Tree.skills = data.skills;
  Tree.skillsDropped = data.skillsDropped;
  prune();
}

function apply(code) {
  const text = code.trim();
  applyData(text.startsWith('eyJ') ? decodeLegacy(text) : decodeCode(fromBase64Url(text)));
}

/* ---- Path of Building 2 içe aktarma (okuma: web/pob.js) ---- */
const decodePob = xml => Pob.read(xml, Tree.data, index, { maxSkills: MAX_SKILLS, maxSupports: MAX_SUPPORTS });

function pobMessage(report) {
  const parts = [_('Path of Building build\'i yüklendi: {0}{1}, {2} node, {3} skill.', theClass().name, Tree.asc ? ' · ' + theAsc().name : '', Tree.nodes.size, Tree.skills.length)];
  if (report.missing) parts.push(_('{0} node bu ağaç sürümünde yok, atlandı.', report.missing));
  if (report.unknownGems) parts.push(_('{0} gem bulunamadı.', report.unknownGems));
  if (report.cut) parts.push(_('{0} skill sığmadı (en fazla {1}).', report.cut, MAX_SKILLS));
  return parts.join(' ');
}

// "Kod yükle": Exilepedia kodu, kendi paylaşım linkimiz ya da Path of Building 2 kodu. Döner: ekranda gösterilecek not.
async function importCode(code) {
  let text = code.trim();
  if (/^https?:\/\//i.test(text)) {
    let shared = null;
    try { shared = new URL(text).searchParams.get('b'); } catch { /* geçersiz adres */ }
    if (!shared) throw new Error('link');
    text = shared;
  }
  text = text.replace(/\s+/g, '');
  if (Pob.isCode(text)) {
    const data = decodePob(await Pob.inflate(text));
    applyData(data);
    return pobMessage(data.report);
  }
  apply(text);
  return '';
}

const builds = () => load('builds').filter(b => b && typeof b.name === 'string' && typeof b.code === 'string');
const say = text => { $('tree-msg').textContent = text; };

/* Her değişiklikten sonra: otomatik kayıt ve ekran. */
function changed() {
  unpin();
  localStorage.setItem('poegems.tree', encode());
  Tree.preview = [];
  drawControls();
  drawSummary();
  drawOverview();
  drawList();
  drawSkills();
  draw();
}

function drawControls() {
  const option = (value, text) => el('option', { value, textContent: text });
  $('tree-class').replaceChildren(...Tree.data.classes.map(c => option(c.index, c.name)));
  $('tree-class').value = Tree.cls;
  $('tree-asc').replaceChildren(option('', _('Ascendancy: yok')), ...theClass().asc.map(a => option(a.id, a.name)));
  $('tree-asc').value = Tree.asc;
  $('tree-ascgo').hidden = !Tree.asc;
  const names = builds().map(b => b.name);
  $('tree-builds').replaceChildren(option('', _('Kayıtlı build\'ler ({0})', names.length)), ...names.map(n => option(n, n)));
  let main = 0, asc = 0, extra = 0;
  Tree.nodes.forEach(id => {
    const node = Tree.data.nodes[id];
    extra += node.pts || 0;
    if (node.free || node.parent || node.t === 'ascStart') return;
    if (node.a) asc++; else main++;
  });
  $('tree-points').textContent = _('Puan: {0}', main) + (extra ? _(' (+{0} ek hak)', extra) : '') + (Tree.asc ? `  ·  Ascendancy: ${asc}` : '');
}

/* ---- çizim ---- */
let frameRequest = 0;
const draw = () => { frameRequest ||= requestAnimationFrame(paint); };
const toScreen = (x, y) => [(x - Tree.cam.x) * Tree.cam.z + canvas.clientWidth / 2, (y - Tree.cam.y) * Tree.cam.z + canvas.clientHeight / 2];

function sprite(sheet, name, x, y, size, circle) {
  const image = Tree.sheets[sheet], rect = Tree.data.sprites[sheet][name];
  if (!rect || !image.complete || !image.naturalWidth) return false;
  if (circle) { ctx.save(); ctx.beginPath(); ctx.arc(x, y, size / 2, 0, 7); ctx.clip(); }
  ctx.drawImage(image, ...rect, x - size / 2, y - size / 2, size, size);
  if (circle) ctx.restore();
  return true;
}

function drawEdge(edge, colour, width) {
  const [a, b, cx, cy] = edge;
  const p = Tree.data.nodes[a], q = Tree.data.nodes[b];
  ctx.strokeStyle = colour;
  ctx.lineWidth = width;
  ctx.beginPath();
  if (cx === undefined) {
    ctx.moveTo(...toScreen(p.x, p.y));
    ctx.lineTo(...toScreen(q.x, q.y));
  } else {
    const from = Math.atan2(p.y - cy, p.x - cx), to = Math.atan2(q.y - cy, q.x - cx);
    const sweep = ((to - from) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;
    ctx.arc(...toScreen(cx, cy), Math.hypot(p.x - cx, p.y - cy) * Tree.cam.z, from, from + sweep, sweep < 0);
  }
  ctx.stroke();
}

/* Seçili sınıfın resmi, ağacın boş ortasında (yalnızca seçilince yüklenir). */
function drawClassArt() {
  const art = theClass().art;
  if (!art) return;
  const image = Tree.art[art.file] ||= Object.assign(new Image(), { onload: draw, src: `/tree/${art.file}` });
  if (!image.complete || !image.naturalWidth) return;
  const [x, y] = toScreen(0, 0), radius = ART_RADIUS * Tree.cam.z;
  ctx.save();
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, 2 * Math.PI);
  ctx.clip();
  ctx.globalAlpha = 0.85;
  ctx.drawImage(image, ...art.rect, x - radius, y - radius, radius * 2, radius * 2);
  ctx.restore();
}

function paint() {
  frameRequest = 0;
  if (!Tree.data || $('tree').hidden) return;
  const ratio = devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
  }
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const z = Tree.cam.z, have = new Set([...starts(), ...Tree.nodes]), preview = new Set(Tree.preview);
  const margin = 2500 * z;
  const inView = ([x, y]) => x > -margin && x < w + margin && y > -margin && y < h + margin;

  drawClassArt();

  for (const edge of Tree.data.edges) {
    const [a, b] = edge, p = Tree.data.nodes[a], q = Tree.data.nodes[b];
    // Sınıf başlangıcından ascendancy'ye giden bağ çizilmez: çok uzakta durur.
    if (!visible(p) || !visible(q) || !p.a !== !q.a || p.t === 'mastery' || q.t === 'mastery') continue;
    if (!inView(toScreen(p.x, p.y)) && !inView(toScreen(q.x, q.y))) continue;
    const taken = have.has(a) && have.has(b);
    const next = !taken && (preview.has(a) || have.has(a)) && (preview.has(b) || have.has(b)) && (preview.has(a) || preview.has(b));
    drawEdge(edge, taken ? '#e8c15a' : next ? '#7fb4ff' : p.a ? '#75664a' : '#39415a', Math.max(1, (taken || next ? 26 : 14) * z));
  }

  const marks = new Set(Tree.found), names = [];
  // Ascendancy'de üst üste duran seçeneklerden biri çizilir (alınan varsa o).
  const own = AscLabels.stack(Object.entries(Tree.data.nodes).filter(([, n]) => n.a && n.a === Tree.asc).map(([id, n]) => ({ id, x: n.x, y: n.y, on: have.has(id) || id === Tree.hover, lock: Boolean(n.req) })));
  const count = new Map(own.map(row => [row.id, row.count]));
  for (const [id, node] of Object.entries(Tree.data.nodes)) {
    if (!visible(node) || node.a && !count.has(id)) continue;
    const [x, y] = toScreen(node.x, node.y);
    if (!inView([x, y])) continue;
    const size = SIZE[node.t] * z;
    const state = have.has(id) ? 2 : preview.has(id) || id === Tree.hover ? 1 : 0;
    if (node.a && z > .1) names.push({ x, y, r: size * .6, big: node.t !== 'small', on: state === 2, text: node.t === 'ascStart' ? theAsc().name : count.get(id) > 1 && !state ? _('{0} seçenek', count.get(id)) : info(id).n });
    if (node.t === 'mastery') {
      if (Tree.masteries && z > 0.06) {
        ctx.fillStyle = '#4a516b';
        ctx.textAlign = 'center';
        ctx.font = `${Math.min(15, 130 * z)}px Segoe UI`;
        ctx.fillText(node.n, x, y);
      }
    } else if (size < 7 || node.t === 'classStart' || node.t === 'ascStart') {
      ctx.fillStyle = ['#5a637f', '#7fb4ff', '#e8c15a'][state];
      ctx.beginPath();
      ctx.arc(x, y, Math.max(size / 2, 1.5), 0, 7);
      ctx.fill();
      if (id === theClass().start && z > 0.03) {
        ctx.fillStyle = '#cfd2da';
        ctx.textAlign = 'center';
        ctx.font = '12px Segoe UI';
        ctx.fillText(theClass().name, x, y - size);
      }
    } else {
      const picture = info(id).i;
      const group = node.t === 'keystone' ? 'keystone' : node.t === 'notable' ? 'notable' : 'normal';
      const bright = state || node.a, sheet = bright ? 'skills' : 'skills-disabled';   // ascendancy'de alınmayan da renkli, yalnız soluk
      if (node.a && !state) ctx.globalAlpha = .62;
      const drawn = sprite(sheet, `${group}${bright ? 'Active' : 'Inactive'}:${picture}`, x, y, size * 0.82, true);
      ctx.globalAlpha = 1;
      if (!drawn) {
        ctx.fillStyle = state ? '#8a7536' : '#232a3a';
        ctx.beginPath();
        ctx.arc(x, y, size * 0.4, 0, 7);
        ctx.fill();
      }
      const frame = FRAMES[node.t] || FRAMES.small;
      if (node.a && state === 2) AscLabels.ring(ctx, x, y, size * .56);
      sprite('frame', 'frame:' + frame[state], x, y, node.t === 'small' ? size : size * 1.15);
    }
    if (marks.has(id) || id === Tree.focus) {
      ctx.strokeStyle = id === Tree.focus ? '#ff5fa2' : '#4fe0c0';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(x, y, Math.max(size * 0.7, 6), 0, 7);
      ctx.stroke();
    }
  }
  if (names.length) AscLabels.write(ctx, names, w, h, w < 480 ? 11 : 14);
}

/* Ascendancy bölgesini bütünüyle kadraja alır (adların sığacağı payla). */
function goToAsc() {
  const own = Object.values(Tree.data.nodes).filter(n => n.a === Tree.asc && n.t !== 'mastery'), xs = own.map(n => n.x), ys = own.map(n => n.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  Object.assign(Tree.cam, { x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: Math.max(.08, Math.min((canvas.clientWidth - 130) / (x1 - x0), (canvas.clientHeight - 110) / (y1 - y0), .42)) });
  Tree.focus = null;
  draw();
}

function goTo(id, zoom = 0.16) {
  const node = Tree.data.nodes[id];
  Object.assign(Tree.cam, { x: node.x, y: node.y, z: zoom });
  Tree.focus = id;
  draw();
}

function nodeAt(event) {
  const box = canvas.getBoundingClientRect();
  const x = (event.clientX - box.left - box.width / 2) / Tree.cam.z + Tree.cam.x;
  const y = (event.clientY - box.top - box.height / 2) / Tree.cam.z + Tree.cam.y;
  let best = null, bestDistance = Infinity;
  for (const [id, node] of Object.entries(Tree.data.nodes)) {
    if (!visible(node) || node.t === 'mastery') continue;
    const distance = Math.hypot(node.x - x, node.y - y) - (Tree.nodes.has(id) ? 2 : 0);      // üst üste duran seçeneklerden alınan seçilir
    if (distance < Math.max(SIZE[node.t] * 0.6, 5 / Tree.cam.z) && distance < bestDistance) { best = id; bestDistance = distance; }
  }
  return best;
}

/* ---- node bilgisi ---- */
// Herkesin bildiği terimler bilgi kutusunda yer kaplamasın.
const BASIC_TERMS = /^(Hit Damage|(Fire|Cold|Lightning|Physical|Chaos) Damage|Attacks|Spells|Minions)$/;

// Bu oyun sürümünde yeni gelen ya da değişen node'da "Önce" satırlarını gösterir (data/changes.json, /api/patch).
function patchNote(id) {
  const change = typeof PATCH !== 'undefined' && PATCH.changed?.[id];
  if (!change) return null;
  const dir = change.fresh ? 'new' : (change.dir || 'changed');
  return el('div', { className: 'ptnode ' + dir },
    el('span', { className: 'pbadge inline ' + dir, textContent: PATCH_LABEL[dir]() }), ' ', PATCH_TITLE[dir](PATCH.game || ''),
    change.old.length ? el('div', { className: 'ptold' }, el('small', { textContent: _('Önce') }),
      el('ul', { className: 'ptlines old' }, ...change.old.map(x => el('li', { textContent: x })))) : null);
}

/* Seçmeli Ascendancy düğümünün seçenekleri (oyundaki sırayla). Bu sayfada seçim tutulmaz; yalnız başka alınan düğümden belli oluyorsa işaretlenir. */
function choiceList(id) {
  const c = AscLabels.choice(Tree.data.nodes, id, { have: Tree.nodes });
  return c && el('div', { className: 'sub' }, _('Şunlardan birini seçersin:'), el('ol', { className: 'mt-options' + (c.loose ? ' loose' : '') }, ...c.rows.map((row, i) => el('li', { className: i === c.picked ? 'on' : '', lang: 'en', textContent: [row.name, ...row.lines].filter(Boolean).join('\n') }))));
}

function showInfo(id, event) {
  const box = $('tree-info'), node = info(id), path = Tree.preview;
  const rows = node.s.flatMap(text => {
    if (SITE_LANG === 'en') return [el('div', { className: 'en' }, ...marked(text))];    // İngilizce sitede çeviri satırı yok
    const turkish = el('div', { className: 'tr', textContent: '…' });
    translate(text).then(r => { turkish.textContent = r.tr; }, () => { turkish.textContent = _('Çeviri alınamadı'); });
    return [el('div', { className: 'en' }, ...marked(text)), turkish];
  });
  // Sabitlemeden de anlaşılsın diye en fazla üç terimin kısa açıklaması kutuya yazılır.
  const found = [...new Set(node.s.flatMap(text => marked(text).filter(part => part.className === 'kw')
    .flatMap(part => termsIn(part.textContent))))].filter(k => !BASIC_TERMS.test(k.term)).slice(0, 3);
  box.classList.toggle('pinned', Tree.pinned);
  box.replaceChildren(...[
    Tree.pinned ? el('button', { className: 'close', textContent: '✕', title: _('Kapat (Esc)'), onclick: unpin }) : null,
    el('h4', { textContent: node.n }),
    patchNote(id),
    ...rows,
    choiceList(id),
    ...found.map(k => el('div', { className: 'def' }, el('b', { textContent: k.term }), ': ', termText(k).split('\n')[0])),
    !unlocked(Tree.data.nodes[id], Tree.nodes) ? el('div', { className: 'sub', textContent: _('Kilitli: önce gerekli node alınmalı.') }) : null,
    path.length && !Tree.pinned ? el('div', { className: 'sub', textContent: _('Almak için {0} node', path.length) }) : null,
    Tree.nodes.has(id) && !Tree.pinned ? el('div', { className: 'sub', textContent: _('Alındı. Bırakmak için tıkla.') }) : null,
    Tree.pinned ? actionButton(id, event) : el('div', { className: 'sub', textContent: _('Sabitlemek için sağ tıkla.') }),
  ].filter(Boolean));
  box.hidden = false;
  const view = $('tree-view').getBoundingClientRect();
  const x = event.clientX - view.left, y = event.clientY - view.top;
  box.style.left = Math.max(8, x + 340 < view.width ? x + 20 : x - 340) + 'px';
  // Çeviriler geldikçe kutu uzar; alt yarıdaysa yukarı doğru açılır.
  box.style.top = y < view.height / 2 ? y + 12 + 'px' : 'auto';
  box.style.bottom = y < view.height / 2 ? 'auto' : view.height - y + 12 + 'px';
  // Kutu görünümün dışına taşmasın, uzunsa içinde kaydırılsın.
  box.style.maxHeight = Math.max(y, view.height - y) - 20 + 'px';
  box.scrollTop = 0;
}

// Sabitlenmiş bilgi kutusundaki Al / Bırak düğmesi (dokunmatikte node'a dokunmak yalnız seçer).
function actionButton(id, event) {
  if (starts().includes(id)) return null;
  const have = Tree.nodes.has(id), path = Tree.preview;
  const point = { clientX: event.clientX, clientY: event.clientY };
  const label = have ? _('Bırak') : path.length ? `Al${path.length > 1 ? ` (${path.length} node)` : ''}` : _('Şu an alınamıyor');
  return el('button', {
    className: 'chip act', textContent: label, disabled: !have && !path.length,
    onclick: () => { unpin(); clickNode(id, point); },
  });
}

function unpin() {
  if (!Tree.pinned) return;
  Tree.pinned = false;
  Tree.hover = null;
  Tree.preview = [];
  $('tree-info').hidden = true;
  hideTip();
  draw();
}

function askAttribute(path, event) {
  const box = $('tree-choice'), view = $('tree-view').getBoundingClientRect();
  const attributes = path.filter(n => Tree.data.nodes[n].attr);
  box.replaceChildren(
    el('h4', { textContent: attributes.length > 1 ? _('{0} attribute node\'u için seç', attributes.length) : _('Attribute seç') }),
    ...Tree.data.attributes.map((a, i) => el('button', {
      textContent: `${a.n}: ${a.s.join(', ')}`,
      onclick: () => {
        allocate(path);
        attributes.forEach(n => { Tree.attrs[n] = ATTR_KEYS[i]; });
        box.hidden = true;
        changed();
      },
    })),
    el('button', { textContent: _('Vazgeç'), onclick: () => { box.hidden = true; } }));
  box.hidden = false;
  box.style.left = Math.max(8, Math.min(event.clientX - view.left, view.width - 328)) + 'px';
  box.style.top = Math.max(8, Math.min(event.clientY - view.top, view.height - 200)) + 'px';
}

function clickNode(id, event) {
  if (!id || starts().includes(id)) return;
  say('');
  if (Tree.nodes.has(id)) {
    Tree.nodes.delete(id);
    prune();
    return changed();
  }
  const path = pathTo(id);
  if (!path.length) return say(_('Bu node şu an alınamıyor.'));
  if (path.some(n => Tree.data.nodes[n].attr)) return askAttribute(path, event);
  allocate(path);
  changed();
}

/* ---- yan panel ---- */
/* Alınan node'ların satırları; aynı kalıptakiler toplanır. count: kaç bonustan oluştuğu. */
function totals() {
  const sums = new Map(), separate = [], plain = new Map();
  Tree.nodes.forEach(id => info(id).s.forEach(text => {
    const numbers = text.match(/\d+(\.\d+)?/g);
    if (!numbers) plain.set(text, (plain.get(text) || 0) + 1);
    else if (/\b(more|less)\b/i.test(text)) separate.push(text); // çarpanlar toplanmaz
    else {
      const key = text.replace(/\d+(\.\d+)?/g, '#');
      const sum = sums.get(key);
      sums.set(key, sum
        ? { values: sum.values.map((v, i) => v + Number(numbers[i])), count: sum.count + 1 }
        : { values: numbers.map(Number), count: 1 });
    }
  }));
  const rows = [...sums].map(([key, { values, count }]) => {
    let i = 0;
    return { text: key.replace(/#/g, () => Math.round(values[i++] * 100) / 100), count };
  });
  const sortKey = text => text.replace(/[^a-z ]/gi, '').trim();
  rows.sort((a, b) => sortKey(a.text).localeCompare(sortKey(b.text)));
  return [...rows, ...separate.map(text => ({ text, count: 1 })),
    ...[...plain].map(([text, n]) => ({ text: n > 1 ? `${text} (×${n})` : text, count: n }))];
}

const EMPTY_HINT = _('Sınıfını seç ve haritada bir node\'a tıkla. Alınan node\'ların toplamı burada görünür.');
/* Özet satırının metni: EN'de bugünkü t() (hover çevirisi), TR'de Türkçe. Hazırsa hemen, değilse İngilizce gelir ve çeviri gelince yerine geçer;
   çevrilemezse İngilizce kalır (bozuk metin gösterilmez). "(×2)" eki şablonu bozmasın diye çeviri taban metinle istenir. */
function lineText(text) {
  if (lang !== 'tr') return t(text);
  const m = text.match(/^(.*) \(×(\d+)\)$/), base = m ? m[1] : text, suffix = m ? ` (×${m[2]})` : '';
  const ready = cachedTr(base);
  const span = el('span', { className: 'tx' }, ...marked(ready ? ready + suffix : text));
  if (!ready) translate(base).then(r => { if (r?.tr) span.replaceChildren(...marked(r.tr + suffix)); else span.title = _('Çeviri yok: İngilizcesi gösteriliyor'); },
    () => { span.title = _('Çeviri yok: İngilizcesi gösteriliyor'); });
  return span;
}
const line = row => el('div', { className: 'line' }, lineText(row.text));

function drawSummary() {
  const rows = totals();
  $('tree-summary').replaceChildren(...(rows.length ? rows.map(line) : [el('p', { className: 'hint', textContent: EMPTY_HINT })]));
}

/* ---- genel özet ---- */
const ELEMENTS = ['Fire', 'Cold', 'Lightning'];
const MAIN_STATS = [
  ['Attribute', ['Strength', 'Dexterity', 'Intelligence']],
  [_('Can ve kaynak'), ['Life', 'Mana', 'Energy Shield', 'Spirit', 'Life Regeneration', 'Mana Regeneration', 'Saniyede yenilenen Life']],
  [_('Savunma'), ['Armour', 'Evasion', 'Deflection', ...[...ELEMENTS, 'Chaos'].flatMap(e => [`${e} Resistance`, `Maksimum ${e} Resistance`])]],
  [_('Hız ve isabet'), ['Movement Speed', 'Attack Speed', 'Cast Speed', 'Skill Speed', 'Accuracy', 'Critical Hit Chance', 'Critical Damage Bonus']],
];
// Satırdaki hedef -> eklendiği değerler. Yalnız birebir eşleşen (koşulsuz) satırlar sayılır.
const TARGETS = {
  Strength: ['Strength'], Dexterity: ['Dexterity'], Intelligence: ['Intelligence'],
  'Strength and Dexterity': ['Strength', 'Dexterity'], 'Strength and Intelligence': ['Strength', 'Intelligence'],
  'Dexterity and Intelligence': ['Dexterity', 'Intelligence'],
  'all Attributes': ['Strength', 'Dexterity', 'Intelligence'], Attributes: ['Strength', 'Dexterity', 'Intelligence'],
  'maximum Life': ['Life'], 'maximum Mana': ['Mana'], 'maximum Energy Shield': ['Energy Shield'],
  'maximum Life, Mana and Energy Shield': ['Life', 'Mana', 'Energy Shield'], Spirit: ['Spirit'],
  'Life Regeneration rate': ['Life Regeneration'], 'Mana Regeneration Rate': ['Mana Regeneration'],
  Armour: ['Armour'], 'Evasion Rating': ['Evasion'], 'Deflection Rating': ['Deflection'],
  'Armour and Evasion Rating': ['Armour', 'Evasion'],
  'Armour, Evasion and Energy Shield': ['Armour', 'Evasion', 'Energy Shield'],
  'all Elemental Resistances': ELEMENTS.map(e => `${e} Resistance`),
  ...Object.fromEntries([...ELEMENTS, 'Chaos'].flatMap(e => [
    [`${e} Resistance`, [`${e} Resistance`]], [`Maximum ${e} Resistance`, [`Maksimum ${e} Resistance`]]])),
  'Movement Speed': ['Movement Speed'], 'Attack Speed': ['Attack Speed'], 'Cast Speed': ['Cast Speed'],
  'Skill Speed': ['Skill Speed'], 'Accuracy Rating': ['Accuracy'],
  'Critical Hit Chance': ['Critical Hit Chance'], 'Critical Damage Bonus': ['Critical Damage Bonus'],
};

/* {değer adı: {flat, inc, percent}} */
function mainValues() {
  const values = {};
  const add = (name, field, amount, percent) => {
    const value = values[name] ||= { flat: 0, inc: 0, percent: false };
    value[field] += amount;
    value.percent ||= percent;
  };
  Tree.nodes.forEach(id => info(id).s.forEach(text => {
    let m;
    if ((m = text.match(/^([+-]\d+(?:\.\d+)?)(%?) to (.+)$/))) {
      (TARGETS[m[3]] || []).forEach(name => add(name, 'flat', Number(m[1]), m[2] === '%'));
    } else if ((m = text.match(/^(\d+(?:\.\d+)?)% (increased|reduced) (.+)$/))) {
      (TARGETS[m[3]] || []).forEach(name => add(name, 'inc', m[2] === 'reduced' ? -m[1] : Number(m[1]), false));
    } else if ((m = text.match(/^Regenerate (\d+(?:\.\d+)?)% of maximum Life per second$/))) {
      add('Saniyede yenilenen Life', 'flat', Number(m[1]), true);
    }
  }));
  return values;
}

// İlk uyan başlık alır; sıra önemli (ör. "Damage taken" savunmadır, hasar değil).
const CATEGORIES = [
  ['Minion, Companion, Totem', /^(Minions?|Companions?|Shades?|Totems?)\b|\b(Minion|Companion|Totem)s? (Damage|Life|Duration|Placement)/],
  ['Attribute', /^[+-]?[\d.]+%? (to|increased|reduced) ((all )?Attributes|Strength|Dexterity|Intelligence)( and (Dexterity|Intelligence))?$/],
  // Düşmanı zayıflatanlar savunma değil, hasar bonusudur.
  [_('Hasar'), /Penetrat|Break.*Armour|Armour Break|^Enemies .*Resistance/],
  [_('Savunma'), /Damage taken|Armour|Evasion|Deflect|Energy Shield|Resistance|Block|maximum Life|Life Regenerat|Regenerate|Recoup|Leech|Threshold|Ward|\bon [Yy]ou\b/],
  [_('Hasar'), /Damage|Critical|Magnitude of (Poison|Bleeding|Shock|Chill|Damaging)|Ignite|Flammability|Shock|Poison|Bleed|Freeze|Chill|Buildup|Accuracy|Exposure|Ailments|deal damage/],
  [_('Hız'), /Speed|Cooldown/],
  [_('Kaynak'), /Mana|Spirit|Rage|Charge|Glory|Cost|Infusion|Remnant|Flask|Life/],
  [_('Diğer'), /./],
];
const DAMAGE_TYPES = ['Fire', 'Cold', 'Lightning', 'Physical', 'Chaos', 'Attack', 'Spell', 'Projectile', 'Melee'];
const openCategories = new Set();

function drawOverview() {
  const rows = totals();
  if (!rows.length) return $('tree-overview').replaceChildren(el('p', { className: 'hint', textContent: EMPTY_HINT }));
  const values = mainValues(), round = n => Math.round(n * 100) / 100;
  const format = v => [
    v.flat ? `${v.flat > 0 ? '+' : ''}${round(v.flat)}${v.percent ? '%' : ''}` : null,
    v.inc ? `%${round(Math.abs(v.inc))} ${v.inc > 0 ? 'artırılmış' : 'azaltılmış'}` : null,
  ].filter(Boolean).join(' · ');
  const main = MAIN_STATS.flatMap(([title, names]) => {
    const shown = names.filter(name => values[name] && format(values[name]));
    return shown.length ? [el('h5', { textContent: title }), ...shown.map(name =>
      el('div', { className: 'stat-row' }, el('span', { textContent: name }), el('b', { textContent: format(values[name]) })))] : [];
  });

  const groups = new Map();
  rows.forEach(row => {
    const [title] = CATEGORIES.find(([, pattern]) => pattern.test(row.text));
    if (!groups.has(title)) groups.set(title, []);
    groups.get(title).push(row);
  });
  const count = list => list.reduce((sum, row) => sum + row.count, 0);
  const max = Math.max(...[...groups.values()].map(count));
  const weights = [...groups].sort((a, b) => count(b[1]) - count(a[1])).map(([title, list]) => {
    const types = title !== 'Hasar' ? [] : DAMAGE_TYPES
      .map(type => [type, count(list.filter(row => new RegExp(`\\b${type}s?\\b`).test(row.text)))])
      .filter(([, n]) => n).sort((a, b) => b[1] - a[1]);
    const bar = el('i');
    bar.style.width = `${count(list) / max * 100}%`;
    const node = el('details', { className: 'weight', open: openCategories.has(title) },
      el('summary', {}, el('span', { textContent: title }), el('b', { textContent: _p(count(list), '{0} bonus') }), el('span', { className: 'bar' }, bar)),
      types.length ? el('div', { className: 'types' }, ...types.map(([type, n]) => el('span', { textContent: `${type} ${n}` }))) : null,
      ...list.map(line));
    node.ontoggle = () => { openCategories[node.open ? 'add' : 'delete'](title); };
    return node;
  });

  $('tree-overview').replaceChildren(
    el('h4', { textContent: _('Ana değerler') }),
    ...(main.length ? main : [el('p', { className: 'hint', textContent: _('Henüz koşulsuz bir ana değer yok.') })]),
    el('h4', { textContent: _('Build ağırlığı') }),
    ...weights,
    el('p', { className: 'hint', textContent: _('Yalnız ağaçtan gelen bonuslar. Eşya, sınıfın temel değerleri ve koşullu bonuslar ana değerlere dahil değil.') }));
}

function drawList() {
  if ($('tree-listbox').hidden) return;
  const q = $('tree-filter').value.trim().toLowerCase();
  const types = ['keystone', 'notable'].filter(type => $('list-' + type).classList.contains('on'));
  const items = Object.keys(Tree.data.nodes)
    .filter(id => types.includes(Tree.data.nodes[id].t) && visible(Tree.data.nodes[id]))
    .map(id => [id, info(id)])
    .filter(([, n]) => !q || `${n.n} ${n.s.join(' ')}`.toLowerCase().includes(q))
    .sort((a, b) => a[1].n.localeCompare(b[1].n));
  $('tree-list').replaceChildren(
    el('div', { className: 'sub', textContent: _p(items.length, '{0} node') + (items.length > 200 ? _(' (ilk 200; aramayla daralt)') : '') }),
    ...items.slice(0, 200).map(([id, n]) => el('button', { className: `nodeitem${Tree.nodes.has(id) ? ' got' : ''}`, onclick: () => goTo(id) },
      el('b', { textContent: n.n }), ...n.s.map(text => lineText(text)))));
}

/* ---- olaylar ---- */
let drag = null, pinch = null;
const pointers = new Map(); // ekrana değen parmaklar (dokunmatik) ya da fare: pointerId -> konum

const pinchState = () => {
  const [a, b] = [...pointers.values()];
  return { dist: Math.hypot(a.x - b.x, a.y - b.y) || 1, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
};

// Verilen ekran noktasının altındaki yer sabit kalacak şekilde yakınlaştırır (tekerlek ve pinch ortak).
function zoomAt(clientX, clientY, factor) {
  const box = canvas.getBoundingClientRect(), cam = Tree.cam;
  const dx = clientX - box.left - box.width / 2, dy = clientY - box.top - box.height / 2;
  const z = Math.min(0.6, Math.max(0.012, cam.z * factor));
  cam.x += dx / cam.z - dx / z;
  cam.y += dy / cam.z - dy / z;
  cam.z = z;
}

canvas.onpointerdown = e => {
  if (e.button !== 0) return; // sağ tık yalnız bilgi kutusunu sabitler
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  try { canvas.setPointerCapture(e.pointerId); } catch { /* etkin olmayan işaretçi (yapay olay) */ }
  $('tree-choice').hidden = true;
  if (pointers.size === 2) { // ikinci parmak: dokunma/kaydırma iptal, yakınlaştırma başlar
    drag = null;
    pinch = pinchState();
    return;
  }
  // Parmak titremesi için dokunmatikte eşik fareden büyüktür.
  drag = { x: e.clientX, y: e.clientY, camX: Tree.cam.x, camY: Tree.cam.y, moved: false, slop: e.pointerType === 'mouse' ? 4 : 10 };
};
canvas.onpointermove = e => {
  if (pointers.has(e.pointerId)) pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (!Tree.data) return;
  if (pinch && pointers.size === 2) {
    const now = pinchState();
    // Orta noktanın kayması kaydırır, parmak aralığının değişmesi yakınlaştırır.
    Tree.cam.x -= (now.x - pinch.x) / Tree.cam.z;
    Tree.cam.y -= (now.y - pinch.y) / Tree.cam.z;
    zoomAt(now.x, now.y, now.dist / pinch.dist);
    pinch = now;
    if (!Tree.pinned) $('tree-info').hidden = true;
    draw();
    return;
  }
  if (drag) {
    drag.moved ||= Math.hypot(e.clientX - drag.x, e.clientY - drag.y) > drag.slop;
    if (drag.moved) {
      Tree.cam.x = drag.camX - (e.clientX - drag.x) / Tree.cam.z;
      Tree.cam.y = drag.camY - (e.clientY - drag.y) / Tree.cam.z;
      if (!Tree.pinned) $('tree-info').hidden = true;
      draw();
    }
    return;
  }
  if (Tree.pinned || e.pointerType !== 'mouse') return; // üzerine gelme yalnız fare için
  const id = nodeAt(e);
  if (id === Tree.hover) return;
  Tree.hover = id;
  Tree.preview = id ? pathTo(id) : [];
  if (id && Tree.data.nodes[id].t !== 'classStart') showInfo(id, e); else $('tree-info').hidden = true;
  draw();
};
canvas.onpointerup = e => {
  pointers.delete(e.pointerId);
  if (pointers.size < 2) pinch = null;
  if (e.button !== 0) return;
  const clicked = drag && !drag.moved;
  drag = null; // pinch sonrası kalan parmak tıklama sayılmaz
  if (!clicked) return;
  if (e.pointerType !== 'mouse') return tapNode(e);
  unpin();
  $('tree-info').hidden = true;
  Tree.hover = null;
  clickNode(nodeAt(e), e);
};
canvas.onpointercancel = e => {
  pointers.delete(e.pointerId);
  pinch = drag = null;
};

// Bilgi kutusunu node'a sabitler (sağ tık ve dokunma ortak).
function pin(id, e) {
  hideTip();
  Tree.pinned = true;
  Tree.hover = id;
  Tree.preview = pathTo(id);
  $('tree-choice').hidden = true;
  showInfo(id, e);
  draw();
}

// Dokunmada ilk dokunuş node'u seçip bilgisini gösterir; almak/bırakmak kutudaki düğmeyle yapılır.
function tapNode(e) {
  if (!Tree.data) return;
  const id = nodeAt(e);
  if (!id || Tree.data.nodes[id].t === 'classStart') return unpin();
  pin(id, e);
}

canvas.oncontextmenu = e => {
  e.preventDefault();
  if (!Tree.data) return;
  const id = nodeAt(e);
  if (!id || Tree.data.nodes[id].t === 'classStart') return;
  pin(id, e);
};
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('tree').hidden && !$('modal').open) unpin(); });
canvas.onpointerleave = () => {
  if (Tree.pinned) return;
  Tree.hover = null;
  Tree.preview = [];
  $('tree-info').hidden = true;
  draw();
};
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  if (!Tree.data) return;
  zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * 0.0012));
  if (!Tree.pinned) $('tree-info').hidden = true;
  draw();
}, { passive: false });
new ResizeObserver(() => draw()).observe($('tree-view'));

/* Sınıf değişince alınan node'lar bırakılır; önce sorulur. */
function switchClass(index) {
  if (index === Tree.cls) return;
  if (Tree.nodes.size && !confirm(_('Sınıf değişince alınan {0} node bırakılacak. Devam edilsin mi?', Tree.nodes.size))) {
    $('tree-class').value = Tree.cls;
    return;
  }
  Tree.cls = index;
  Tree.asc = '';
  Tree.nodes = new Set();
  Tree.attrs = {};
  changed();
  goTo(theClass().start, 0.07);
}
$('tree-class').onchange = () => switchClass(Number($('tree-class').value));

/* Ana sayfadaki sınıf kartı: ağaç henüz yüklenmediyse açılınca uygulanır. */
function chooseClass(name) {
  if (!Tree.data) {
    Tree.wanted = name;
    return;
  }
  switchClass(Tree.data.classes.find(c => c.name === name).index);
}
$('tree-asc').onchange = () => {
  Tree.asc = $('tree-asc').value;
  Tree.nodes.forEach(id => { if (Tree.data.nodes[id].a) Tree.nodes.delete(id); });
  prune();
  changed();
  if (Tree.asc) goToAsc(); else goTo(theClass().start, 0.07);
};
$('tree-ascgo').onclick = () => {
  const at = Tree.data.nodes[theAsc().start];
  if (Math.hypot(at.x - Tree.cam.x, at.y - Tree.cam.y) < 4000) goTo(theClass().start, 0.07); else goToAsc();
};
const treeSearch = TreeSearch.attach($('tree-search'), {
  rows: () => !Tree.data ? [] : Object.keys(Tree.data.nodes)
    .filter(id => visible(Tree.data.nodes[id]) && !['mastery', 'classStart', 'ascStart'].includes(Tree.data.nodes[id].t))
    .map(id => { const node = info(id); return { id, name: node.n, kind: node.t, lines: node.s }; }),
  taken: id => Tree.nodes.has(id),
  onPick: id => goTo(id, 0.16),
  onFound: ids => { Tree.found = ids; if (ids.length) goTo(ids[0], 0.1); else { Tree.focus = null; draw(); } },
});
$('tree-view').append(treeSearch.node);
$('tree-save').onclick = () => {
  const name = prompt(_('Build adı:'))?.trim();
  if (!name) return;
  save('builds', [...builds().filter(b => b.name !== name), { name, code: encode() }]);
  drawControls();
  say(_('"{0}" kaydedildi.', name));
};
$('tree-builds').onchange = () => {
  const found = builds().find(b => b.name === $('tree-builds').value);
  if (!found) return;
  try { apply(found.code); } catch { return say(_('Kayıt okunamadı.')); }
  changed();
  $('tree-builds').value = found.name;
  goTo(theClass().start, 0.05);
};
$('tree-delete').onclick = () => {
  const name = $('tree-builds').value;
  if (!name) return say(_('Önce listeden bir build seç.'));
  if (!confirm(_('"{0}" silinsin mi?', name))) return;
  save('builds', builds().filter(b => b.name !== name));
  drawControls();
  say(_('"{0}" silindi.', name));
};
$('tree-copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(encode());
    say(_('Build kodu kopyalandı.'));
  } catch {
    prompt(_('Build kodu:'), encode());
  }
};
const READ_ERRORS = {
  sürüm: _('Bu kod farklı bir ağaç sürümüne ait, yüklenemedi.'),
  poe1: _('Bu bir Path of Exile 1 build\'i. Yalnız Path of Exile 2 (Path of Building 2) build\'leri yüklenebilir.'),
  link: _('Bu bir bağlantı. Path of Building\'de Import/Export > Generate ile üretilen kodu yapıştır.'),
  tarayıcı: _('Tarayıcın bu kodu açamıyor, güncel bir tarayıcı dene.'),
  pob: _('Path of Building kodu okunamadı.'),
  büyük: _('Kod çok büyük ya da açılınca olağandışı büyüyor; güvenlik için okunmadı.'),
};
const readError = error => READ_ERRORS[error.message] || _('Kod okunamadı.');
$('tree-paste').onclick = async () => {
  const code = prompt(_('Build kodunu yapıştır (Exilepedia ya da Path of Building 2):'));
  if (!code) return;
  try {
    const note = await importCode(code);
    changed();
    say(note || _('Build yüklendi.'));
  } catch (error) { say(readError(error)); }
};

// Paylaşım bağlantısı: /agac?b=<kod>. Dokunmatik cihazda sistemin paylaş menüsü, yoksa panoya kopyalanır.
$('tree-link').onclick = async () => {
  if (!Tree.nodes.size) return say(_('Önce haritadan node al, sonra paylaş.'));
  const url = `${location.origin}${L('/agac')}?b=${encode()}`;
  if (navigator.share && matchMedia('(pointer: coarse)').matches) {
    try { await navigator.share({ title: _('Exilepedia pasif ağaç build\'i'), url }); return; } catch (error) { if (error.name === 'AbortError') return; }
  }
  try {
    await navigator.clipboard.writeText(url);
    say(_('Paylaşım linki kopyalandı.'));
  } catch {
    prompt(_('Paylaşım linki:'), url);
  }
};

// Açılışta ?b=<kod> varsa yüklenir. Kullanıcının kendi ağacı varsa önce sorulur; iptalde kendi ağacı kalır.
function importShared(code) {
  history.replaceState(history.state, '', location.pathname); // adres çubuğu temiz kalsın, yenilemede tekrar sorulmasın
  const before = encode(), hadNodes = Tree.nodes.size > 0;
  try { apply(code); } catch (error) { say(READ_ERRORS[error.message] || _('Paylaşılan link okunamadı.')); return; }
  if (hadNodes && encode() !== before && !confirm(_('Paylaşılan bir build açılıyor. Şu anki ağacın değişsin mi?\n(İptal edersen kendi ağacın kalır; kayıtlı build\'lerin etkilenmez.)'))) {
    apply(before);
    say(_('Paylaşılan build yüklenmedi.'));
    return;
  }
  say(_('Paylaşılan build yüklendi ({0} node{1}).', Tree.nodes.size, Tree.skills.length ? `, ${Tree.skills.length} skill` : '') +
    (Tree.skillsDropped ? _(' Skill listesi bu gem sürümüyle uyuşmadığı için atlandı.') : ''));
}
$('tree-reset').onclick = () => {
  if (Tree.nodes.size && !confirm(_('Alınan tüm node\'lar bırakılsın mı?'))) return;
  Tree.nodes = new Set();
  Tree.attrs = {};
  changed();
};
function paintMasteryButton() {
  $('tree-mastery').textContent = _('Mastery yazıları: {0}', Tree.masteries ? _('açık') : _('kapalı'));
  $('tree-mastery').classList.toggle('on', Tree.masteries);
}
$('tree-mastery').onclick = () => {
  Tree.masteries = !Tree.masteries;
  localStorage.setItem('poegems.masteries', Tree.masteries ? '1' : '0');
  paintMasteryButton();
  draw();
};
paintMasteryButton();
/* ---- skiller sekmesi ---- */
// Build'in skill listesi: her skill'e seviye ve support'lar. Kod ve paylaşım linkiyle birlikte taşınır.
const skillGems = new Map();   // gem kimliği -> /api/gem yanıtı (Spirit ve uyumlu support'lar için)
const picker = { slot: null, query: '' };  // açık seçici: slot -1 yeni skill, >= 0 o skill'e support

function skillDetails(id) {
  if (!skillGems.has(id)) {
    skillGems.set(id, null);
    getGem(id).then(gem => { skillGems.set(id, gem); drawSkills(); }, () => skillGems.delete(id));
  }
  return skillGems.get(id);
}

// Taban Spirit rezervasyonu (oyun verisindeki değer). Support çarpanları hesaba katılmaz, kasıtlı olarak.
function spiritOf(gem, level) {
  const effect = gem?.effects[0];
  if (!effect) return 0;
  const lv = [...effect.levels].reverse().find(l => l <= level) ?? effect.levels[0];
  return effect.info[lv]?.spiritReservationFlat || 0;
}

function skillsChanged() {
  localStorage.setItem('poegems.tree', encode());
  drawSkills();
}

// Karakterde tek olan support'u (Lineage, Spirit rezerve eden) taşıyan başka skill; yoksa undefined.
const holderOf = (slot, id) => byId.get(id)?.once ? Tree.skills.find((s, i) => i !== slot && s.supports.includes(id)) : undefined;

function addGem(id, slot) {
  if (slot < 0) {
    if (Tree.skills.length >= SKILL_LIMIT) return say(_('En fazla {0} skill eklenebilir.', SKILL_LIMIT));
    if (!/^(Spectre|Companion):/.test(byId.get(id)?.name || '') && Tree.skills.some(s => s.gem === id)) return say(_('Aynı skill gem karakterde iki kez takılamaz.'));
    Tree.skills.push({ gem: id, level: 20, supports: [] });
  } else {
    const skill = Tree.skills[slot];
    if (skill.supports.length >= MAX_SUPPORTS) return say(_('Bir skill\'e en fazla {0} support eklenebilir.', MAX_SUPPORTS));
    if (skill.supports.some(other => BuildSummary.clash(byId.get(other), byId.get(id)))) return say(_('Bu skill\'de zaten aynı kategoriden bir support var; oyun ikincisine izin vermez.'));
    const holder = holderOf(slot, id);
    if (holder) return say(_('Bu support karakterde yalnız bir skill\'e takılabilir; şu anda {0} üzerinde.', byId.get(holder.gem)?.name || holder.gem));
    skill.supports.push(id);
  }
  picker.slot = null;
  skillsChanged();
}

// Gem seçici: skill için tüm skill gem'ler, support için o skill'le uyumlu olanlar (uyarılı olanlar işaretli).
function pickerBox(slot) {
  const skillGem = slot < 0 ? null : skillDetails(Tree.skills[slot].gem);
  const input = el('input', {
    className: 'box', autocomplete: 'off', value: picker.query,
    placeholder: slot < 0 ? _('Skill ara…') : _('Support ara…'),
  });
  const list = el('div', { className: 'pickres' });
  const paint = () => {
    picker.query = input.value;
    const q = foldTr(input.value.trim());
    let pool;
    if (slot < 0) pool = index.filter(g => !g.support);
    else if (!skillGem) { list.replaceChildren(el('p', { className: 'hint', textContent: _('Yükleniyor…') })); return; }
    else {
      const have = new Set(Tree.skills[slot].supports);
      // Önerilenler üstte (rankSupports, app.js); 40 satırlık kesim sıralamadan sonra yapılır, en uygunlar görünür.
      pool = rankSupports(skillGem.supports.map(id => byId.get(id)).filter(g => g && !have.has(g.id) && ![...have].some(other => BuildSummary.clash(byId.get(other), g))), skillGem);
    }
    const rows = pool.filter(g => !q || foldTr(g.name).includes(q)).slice(0, 40);
    list.replaceChildren(...(rows.length ? rows.map(g => {
      const warn = skillGem?.warn?.[g.id];
      const holder = slot >= 0 ? holderOf(slot, g.id) : undefined;
      const row = el('button', { className: 'pickrow' + (warn || holder ? ' weak' : '') }, icon(g.icon), el('span', { textContent: g.name }),
        holder ? el('small', { textContent: _('⚠ {0} üzerinde takılı', byId.get(holder.gem)?.name || holder.gem) }) : null,
        warn ? el('small', { textContent: _('⚠ {0} hasarı gerekir', warn), title: _('Bu skill kendi başına bu hasarı vermiyor; support boşa gidebilir.') }) : null,
        g.video ? el('span', { className: 'vidbadge', textContent: '▶', title: _('Skill önizleme videosu var') }) : null,
        fitChip(g.id, skillGem));
      row.onclick = () => addGem(g.id, slot);
      return row;
    }) : [el('p', { className: 'hint', textContent: _('Sonuç yok.') })]));
  };
  input.oninput = paint;
  paint();
  if (slot < 0 || skillGem) queueMicrotask(() => input.focus());
  return el('div', { className: 'pick' }, input,
    slot < 0 ? el('p', { className: 'sub', textContent: _('▶ işaretli skill\'lerin önizleme videosu var.') }) : null,
    slot >= 0 && skillGem?.fit && Object.keys(skillGem.fit).length ? el('p', { className: 'sub', textContent: FIT_NOTE }) : null, list);
}

function skillSlot(skill, i) {
  const meta = byId.get(skill.gem), gem = skillDetails(skill.gem);
  const spirit = spiritOf(gem, skill.level);
  const level = el('input', { type: 'number', className: 'lvl', min: 1, max: gem?.maxLevel || 40, value: skill.level, title: _('Gem seviyesi') });
  level.onchange = () => { skill.level = Math.min(+level.max, Math.max(1, Math.round(+level.value) || 1)); skillsChanged(); };
  const mini = (text, title, onclick, disabled = false) => el('button', { className: 'mini', textContent: text, title, onclick, disabled });
  const swap = delta => () => { [Tree.skills[i], Tree.skills[i + delta]] = [Tree.skills[i + delta], Tree.skills[i]]; skillsChanged(); };
  const chips = skill.supports.map((id, j) => {
    const support = byId.get(id), warn = gem?.warn?.[id];
    return el('span', { className: 'supchip' + (warn ? ' weak' : ''), title: warn ? _('⚠ {0} hasarı gerekir', warn) : '' },
      el('a', { href: href(id), textContent: support?.name || id }),
      el('button', { textContent: '×', title: _('Kaldır'), onclick: () => { skill.supports.splice(j, 1); skillsChanged(); } }));
  });
  const adding = picker.slot === i;
  return el('div', { className: 'skillslot' },
    el('div', { className: 'skillhead' }, icon(meta?.icon), el('a', { href: href(skill.gem), textContent: meta?.name || skill.gem }),
      el('label', { className: 'sub' }, _('Sv '), level),
      mini('↑', _('Yukarı'), swap(-1), i === 0), mini('↓', _('Aşağı'), swap(1), i === Tree.skills.length - 1),
      mini('✕', _('Skill\'i kaldır'), () => { Tree.skills.splice(i, 1); picker.slot = null; skillsChanged(); })),
    spirit ? el('div', { className: 'spirit', textContent: _('Spirit: {0} (taban)', spirit) }) : null,
    el('div', { className: 'supchips' }, ...chips,
      el('button', { className: 'chip', textContent: adding ? _('Kapat') : '+ Support',
        onclick: () => { picker.slot = adding ? null : i; picker.query = ''; drawSkills(); } })),
    adding ? pickerBox(i) : null);
}

function drawSkills() {
  $('tab-skills').textContent = Tree.skills.length ? _('Skiller ({0})', Tree.skills.length) : _('Skiller');
  const total = Tree.skills.reduce((sum, s) => sum + spiritOf(skillGems.get(s.gem), s.level), 0);
  const warned = Tree.skills.reduce((sum, s) => sum + s.supports.filter(id => skillGems.get(s.gem)?.warn?.[id]).length, 0);
  const adding = picker.slot === -1;
  put($('tree-skills'),
    ...(Tree.skills.length ? [] : [el('p', { className: 'hint', textContent: _('Build\'ine skill ekle, her skill\'e seviye ve support seç. Paylaşım linki bunları da taşır.') })]),
    ...Tree.skills.map(skillSlot),
    el('button', { className: 'chip', textContent: adding ? _('Kapat') : _('+ Skill ekle'),
      onclick: () => { picker.slot = adding ? null : -1; picker.query = ''; drawSkills(); } }),
    adding ? pickerBox(-1) : null,
    total ? el('div', { className: 'spirit total', textContent: _('Toplam Spirit: {0}', total) }) : null,
    total ? el('div', { className: 'sub', textContent: _('Taban değerler; support çarpanları ve ekipman dahil değildir.') }) : null,
    supportNeedLine(),
    warned ? el('div', { className: 'sub warn', textContent: _('⚠ {0} support bu skill\'de boşa gidebilir (kırmızı çerçeveli).', warned) }) : null);
}

function supportNeedLine() {
  const text = BuildSummary.needText(BuildSummary.supportNeed(Tree.skills.flatMap(s => s.supports.map(id => byId.get(id)))));
  return text ? el('div', { className: 'sub', textContent: _('Support\'ların istediği nitelik: {0} (her support rengindeki nitelikten 5 ister).', text) }) : null;
}

let sideTab = 'sum';
function showTab(name) {
  sideTab = name;
  for (const [tab, panel] of [['sum', 'summary'], ['over', 'overview'], ['list', 'listbox'], ['skills', 'skills']]) {
    $('tree-' + panel).hidden = tab !== name;
    $('tab-' + tab).classList.toggle('on', tab === name);
  }
  drawList();
}
for (const tab of ['sum', 'over', 'list', 'skills']) $('tab-' + tab).onclick = () => showTab(tab);
$('tree-filter').oninput = drawList;
['keystone', 'notable'].forEach(type => {
  $('list-' + type).onclick = () => { $('list-' + type).classList.toggle('on'); drawList(); };
});

/* /build'in "Ağaçta göster"i: Tree.pending = { cls: sınıf adı, asc: ascendancy kimliği, nodes: [kimlik], skills: [] }.
   Ağaç hazırsa hemen, değilse açılışta uygulanır. Kullanıcının kendi ağacı doluysa önce sorulur. */
function showPending() {
  const plan = Tree.pending;
  if (!plan || !Tree.cls) return;
  Tree.pending = null;
  const cls = Tree.data.classes.find(c => c.name === plan.cls);
  if (!cls) return say(_('Plandaki sınıf bu ağaçta yok.'));
  if (Tree.nodes.size && !confirm(_('Build\'in ağacı açılıyor. Şu anki ağacın değişsin mi?\n(İptal edersen kendi ağacın kalır.)'))) return;
  applyData({ cls, asc: cls.asc.some(a => a.id === plan.asc) ? plan.asc : '', nodes: plan.nodes, attrs: {}, skills: plan.skills || [], skillsDropped: false });
  $('tree-class').value = Tree.cls;
  changed();
  goTo(cls.start, 0.07);
  say(_('Build\'in ağacı açıldı ({0} node). Düzenleyebilir, kendi build\'in gibi kaydedebilirsin.', Tree.nodes.size));
}

/* app.js "#agac" rotasında çağırır; veri yalnızca ilk açılışta yüklenir. */
async function openTree() {
  if (Tree.data) { showPending(); draw(); return showWantedNode(); }
  if (Tree.loading) return;
  Tree.loading = true;
  const response = await fetch('/api/tree');
  if (!response.ok) {
    Tree.loading = false;
    return say(_('Ağaç verisi yok. Proje klasöründe: python -I tools/build_tree.py'));
  }
  Tree.data = await response.json();
  Object.keys(Tree.data.nodes).forEach(id => Tree.graph.set(id, []));
  Tree.data.edges.forEach(([a, b]) => { Tree.graph.get(a).push(b); Tree.graph.get(b).push(a); });
  for (const sheet of ['skills', 'skills-disabled', 'frame']) {
    Tree.sheets[sheet] = Object.assign(new Image(), { onload: draw, src: `/tree/${sheet}.webp` });
  }
  Tree.cls = Tree.data.classes[0].index;
  try { apply(localStorage.getItem('poegems.tree') || ''); } catch { /* ilk açılış */ }
  const shared = new URLSearchParams(location.search).get('b');
  if (shared) importShared(shared);
  Object.assign(Tree.cam, { x: Tree.data.nodes[theClass().start].x, y: Tree.data.nodes[theClass().start].y, z: 0.07 });
  changed();
  showPending();
  if (Tree.wanted) {
    const name = Tree.wanted;
    Tree.wanted = null;
    chooseClass(name);
  }
  showWantedNode();
}

/* /agac?n=<node>: Yenilikler sayfasından gelen bağlantı. Node'u bulur ve bilgisini sabitler; build'e eklemez.
   Ascendancy node'uysa o ascendancy açılır (sınıf ya da başka ascendancy'deki alınmış node'lar için önce sorulur). */
function showWantedNode() {
  const id = new URLSearchParams(location.search).get('n');
  if (id === null) return;
  history.replaceState(history.state, '', location.pathname);   // adres temiz kalsın, yenilemede tekrar odaklanmasın
  const node = Tree.data?.nodes[id];
  if (!node) return say(_('Bu node bu ağaç sürümünde yok.'));
  if (node.a && node.a !== Tree.asc) {
    const owner = Tree.data.classes.find(c => c.asc.some(a => a.id === node.a));
    if (owner && owner.index !== Tree.cls) {
      switchClass(owner.index);
      if (Tree.cls !== owner.index) return;       // sınıf değişimi onaylanmadı
    }
    if ([...Tree.nodes].some(n => Tree.data.nodes[n].a) && !confirm(_('Ascendancy değişince o ascendancy\'nin node\'ları bırakılacak. Devam edilsin mi?'))) return;
    Tree.asc = node.a;
    Tree.nodes.forEach(n => { if (Tree.data.nodes[n].a) Tree.nodes.delete(n); });
    prune();
    changed();
  }
  goTo(id, 0.16);
  const view = $('tree-view').getBoundingClientRect();       // kamera node'a ortalandı: bilgi kutusu ortada açılır
  pin(id, { clientX: view.left + view.width / 2, clientY: view.top + view.height / 2 });
}
