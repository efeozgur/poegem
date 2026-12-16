const $ = id => document.getElementById(id);
let index = [], byId = new Map(), matches = [], selected = 0, keywords = [];

// Veri metinleri dışarıdan geldiği için HTML olarak değil, textContent olarak eklenir.
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, attrs);
  node.append(...children.filter(c => c !== null && c !== undefined && c !== false));
  return node;
}
// replaceChildren() null/false değerlerini "null" yazısı olarak ekler; bu yardımcı el() gibi onları atlar.
const put = (node, ...children) => node.replaceChildren(...children.filter(c => c !== null && c !== undefined && c !== false));
// Oyun terimleri: metinde büyük harfle geçen ad -> açıklaması.
const termByName = new Map();
let termPattern = null, namePattern = null;

function setKeywords(list) {
  keywords = list;
  list.forEach(k => k.names.forEach(name => termByName.set(name, k)));
  // Uzun ad önce denenir: "Energy Shield", "Energy"den önce eşleşsin.
  const names = [...termByName.keys()].sort((a, b) => b.length - a.length)
    .map(name => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  if (!names.length) return;
  const one = `(?:${names.join('|')})(?![A-Za-z])`;
  // Yan yana gelen terimler ("Triggered Spells") tek ifade sayılır.
  termPattern = new RegExp(`(?<![A-Za-z])(${one}(?:[ -]${one})*)`);
  namePattern = new RegExp(`(?<![A-Za-z])${one}`, 'g');
}

// Bir ifadedeki terimlerin açıklamaları (aynısı bir kez).
const termsIn = phrase => [...new Set((phrase.match(namePattern) || []).map(name => termByName.get(name)))];

// Metni, terimleri ayrı span olacak şekilde böler. textContent değişmez.
function marked(text) {
  if (!termPattern) return [text];
  return text.split(termPattern).map((part, i) =>
    i % 2 ? el('span', { className: 'kw', textContent: part }) : part).filter(Boolean);
}
const t = text => el('span', { className: 't' }, ...marked(text));

// Kart dili: 'en' (oyundaki metin) ya da 'tr'. Seçim tarayıcıda hatırlanır; ilk açılışta İngilizce.
let lang = 'en';
try { lang = localStorage.getItem('poegems.lang') === 'tr' ? 'tr' : 'en'; } catch { /* localStorage kapalı olabilir */ }
function setLang(value) {
  lang = value;
  try { localStorage.setItem('poegems.lang', value); } catch { /* kalıcı olmasa da çalışır */ }
}

// textkey.py'nin karşılığı: sayılar {0}, {1} olunca kalıp seviyeden bağımsızdır; sunucu kalıbın
// Türkçesini (g.tr) verir, sayılar buradan geri doldurulur. Kalıp yoksa İngilizce satır olduğu gibi kalır.
function shown(g, text) {
  if (lang !== 'tr' || !g.tr) return text;
  const numbers = [];
  const template = text.replace(/\d+(?:\.\d+)?/g, m => '{' + (numbers.push(m) - 1) + '}');
  const found = g.tr[template];
  return found ? found.replace(/\{(\d+)\}/g, (m, i) => numbers[+i] ?? m) : text;
}
// Kart metni: oyun terimleri yine işaretlenir (tanım balonu), ama çeviri balonu açılmaz.
const tx = (g, text) => el('span', { className: 'tx' }, ...marked(shown(g, text)));

function langSwitch(redraw) {
  const button = (value, label, title) => el('button', {
    className: 'chip' + (lang === value ? ' on' : ''), textContent: label, title, ariaPressed: String(lang === value),
    onclick: () => { setLang(value); redraw(); },
  });
  return el('div', { className: 'langsw', role: 'group', ariaLabel: 'Metin dili' },
    button('en', 'EN', 'Oyundaki İngilizce metin'), button('tr', 'TR', 'Türkçe çeviri'));
}
const icon = url => url ? el('img', { src: url, alt: '', loading: 'lazy' }) : el('span', { className: 'noicon' });
const kind = g => g.support ? 'Support Gem' : 'Skill Gem';
const href = id => '/gem/' + byId.get(id).slug;
// Alt kenar rengi gem'in ana özelliğini gösterir (Str / Dex / Int).
const attribute = g => Object.keys(g.req).filter(k => g.req[k] > 0).sort((a, b) => g.req[b] - g.req[a])[0] || '';
const tile = g => {
  const node = el('a', { className: `tile ${attribute(g)}${g.drop ? ' lineage' : ''}`, href: href(g.id) },
    icon(g.icon), g.name, g.drop ? el('small', { textContent: '◆ Lineage' }) : null,
    g.video ? el('span', { className: 'vidbadge', textContent: '▶', title: 'Skill önizleme videosu var' }) : null);
  node.onmouseenter = () => schedulePreview(g.id, node);
  node.onmouseleave = scheduleClose;
  return node;
};

/* ---- Lineage gem'ler: Uncut Support Gem'den işlenmez, düşer ---- */
const sources = drop => drop.from.map(name => name === 'Global' ? 'Genel drop' : name).join(', ') || 'bilinmiyor';
const dropLine = g => g.drop && el('small', { className: 'drop',
  textContent: `◆ Lineage · ${g.drop.level ? `Sv ${g.drop.level} · ` : ''}${sources(g.drop)}` });
function dropSection(g) {
  if (!g.drop) return null;
  const url = g.drop.url?.startsWith('https://poe2db.tw/') ? g.drop.url : null;
  return el('section', { className: 'lineage' },
    el('h2', { textContent: '◆ Lineage gem: nasıl bulunur' }),
    field('Kimden düşer', g.drop.from.join() === 'Global' ? 'Genel drop (belirli bir boss yok)' : sources(g.drop)),
    field('Gereken seviye', g.drop.level || 'bilinmiyor'),
    el('div', { className: 'sub' }, 'Uncut Support Gem\'den işlenmez. ',
      url ? el('a', { href: url, target: '_blank', rel: 'noopener noreferrer', textContent: 'Kaynak: poe2db' }) : null));
}

/* ---- favoriler ve son bakılanlar (tarayıcıda saklanır) ---- */
function load(key) {
  try {
    const value = JSON.parse(localStorage.getItem('poegems.' + key));
    return Array.isArray(value) ? value : [];
  } catch { return []; }
}
const save = (key, ids) => localStorage.setItem('poegems.' + key, JSON.stringify(ids));

function drawShelf(node, title, ids) {
  const gems = ids.map(id => byId.get(id)).filter(Boolean);
  node.replaceChildren(...(gems.length
    ? [el('h2', { className: 'title', textContent: title }), el('div', { className: 'gallery' }, ...gems.map(tile))] : []));
}

/* ---- arama ---- */
function search() {
  const q = $('search').value.trim().toLowerCase();
  const rank = g => g.name.toLowerCase().startsWith(q) ? 0 : 1;
  matches = q ? index.filter(g => g.name.toLowerCase().includes(q))
    .sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name)).slice(0, 10) : [];
  selected = 0;
  drawSuggestions();
}

function drawSuggestions() {
  $('suggest').replaceChildren(...matches.map((g, i) => el('li', {
    className: i === selected ? 'on' : '',
    onmousedown: e => { e.preventDefault(); open(g.id); },
  }, icon(g.icon), g.name, el('small', { textContent: kind(g) }))));
}

function closeSuggestions() {
  matches = [];
  drawSuggestions();
}

function open(id) {
  $('search').blur();
  closeSuggestions();
  navigate(href(id));
}

$('search').oninput = search;
$('search').onfocus = e => e.target.select();
$('search').onblur = closeSuggestions;
$('search').onkeydown = e => {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!matches.length) return;
    selected = (selected + (e.key === 'ArrowDown' ? 1 : matches.length - 1)) % matches.length;
    drawSuggestions();
  } else if (e.key === 'Enter' && matches[selected]) {
    open(matches[selected].id);
  } else if (e.key === 'Escape') {
    closeSuggestions();
  }
};

/* ---- galeri ve filtreler ---- */
const filter = { kind: '', attrs: new Set(), tags: new Set(), weapon: '', tier: '', sort: '', favs: false, video: false, text: '', textRank: null };
const PAGE_SIZE = 60;
let filtered = [], page = 1;

// Lineage gem'leri gizleme tercihi; Gemler sekmesinde ve support listesinde ortaktır.
let hideLineage = localStorage.getItem('poegems.hideLineage') === '1';
const hidden = g => hideLineage && Boolean(g.drop);
function lineageButton(onChange) {
  const button = el('button', { className: 'chip', title: 'Lineage gem\'leri göster / gizle' });
  const paint = () => {
    button.textContent = `◆ Lineage gem'ler: ${hideLineage ? 'gizli' : 'görünür'}`;
    button.classList.toggle('on', !hideLineage);
  };
  button.onclick = () => {
    hideLineage = !hideLineage;
    localStorage.setItem('poegems.hideLineage', hideLineage ? '1' : '0');
    paint();
    onChange();
  };
  paint();
  return button;
}

// Açıklama ve stat satırlarında arama: sunucu Türkçe/İngilizce metne bakar, sonuç sırası alaka sırasıdır.
let findCall = 0;
function findText(text) {
  const call = ++findCall;
  filter.text = text;
  if (!text.trim()) {
    filter.textRank = null;
    return applyFilters();
  }
  fetch('/api/find?q=' + encodeURIComponent(text))
    .then(r => r.json())
    .then(ids => {
      if (call !== findCall) return; // daha yeni bir sorgu başladı
      filter.textRank = new Map(ids.map((id, i) => [id, i]));
      applyFilters();
    })
    .catch(() => {});
}

function applyFilters() {
  const favs = new Set(load('fav'));
  filtered = index.filter(g =>
    (!filter.textRank || filter.textRank.has(g.id)) &&
    (!filter.favs || favs.has(g.id)) &&
    (!filter.video || g.video) &&
    // "Lineage" etiketi seçiliyse gizleme uygulanmaz.
    (!hidden(g) || filter.tags.has('Lineage')) &&
    (!filter.kind || (filter.kind === 'support') === g.support) &&
    (!filter.attrs.size || [...filter.attrs].some(a => g.req[a] > 0)) &&
    [...filter.tags].every(tag => g.tags.includes(tag)) &&
    (!filter.weapon || (g.weapon || '').split(', ').includes(filter.weapon)) &&
    (!filter.tier || g.tier === +filter.tier));
  // Metin aramasında alaka sırası, aksi halde seçilen sıralama; varsayılan ad sırası (index sırası).
  if (filter.textRank) filtered.sort((a, b) => filter.textRank.get(a.id) - filter.textRank.get(b.id));
  else if (filter.sort === 'tier') filtered.sort((a, b) => (a.tier || 99) - (b.tier || 99) || a.name.localeCompare(b.name));
  page = 1;
  $('count').textContent = `${filtered.length} gem`;
  showPage();
}

function showPage() {
  closePreview();
  $('gallery').replaceChildren(...filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map(tile));
  const pages = Math.ceil(filtered.length / PAGE_SIZE);
  const go = (label, target, disabled = false) => el('button', {
    textContent: label, disabled, className: label === String(page) ? 'on' : '',
    onclick: () => { page = target; showPage(); scrollTo(0, 0); },
  });
  // İlk, son ve bulunulan sayfanın iki komşusu; arası "…".
  const numbers = [...Array(pages)].map((_, i) => i + 1).filter(n => n === 1 || n === pages || Math.abs(n - page) <= 2);
  $('pager').replaceChildren(...(pages < 2 ? [] : [
    go('‹', page - 1, page === 1),
    ...numbers.flatMap((n, i) => [i && n - numbers[i - 1] > 1 ? el('span', { textContent: '…' }) : null, go(String(n), n)]),
    go('›', page + 1, page === pages),
  ].filter(Boolean)));
}

function chip(label, isOn, toggle, extraClass = '') {
  const button = el('button', { className: `chip ${extraClass}`, textContent: label });
  button.classList.toggle('on', isOn());
  button.onclick = () => { toggle(); drawFilters(); applyFilters(); };
  return button;
}
const flip = (set, value) => () => set.has(value) ? set.delete(value) : set.add(value);

// Etkiye göre hızlı arama: her düğme arama kutusuna bir Türkçe kök ya da İngilizce terim yazar (esanlamlilar.json bunları genişletir).
const EFFECTS = [
  ['Dondurma', 'donma'], ['Yakma', 'yanma'], ['Şok', 'sok'], ['Zehir', 'zehir'], ['Kanama', 'kanama'],
  ['Kritik', 'kritik'], ['Sersemletme', 'sersem'], ['İyileşme', 'iyiles'], ['Minyon', 'minyon'],
  ['Mermi', 'mermi'], ['Zincir', 'zincir'], ['Alan hasarı', 'area'], ['Lanet', 'lanet'], ['Totem', 'totem'],
  ['Zırh', 'zirh'], ['Kaçınma', 'kacinma'], ['Direnç', 'direnc'], ['Hız', 'hiz'], ['Menzil', 'menzil'],
];

function drawFilters() {
  const counts = new Map();
  index.forEach(g => g.tags.forEach(tag => counts.set(tag, (counts.get(tag) || 0) + 1)));
  const tags = [...counts.keys()].sort((a, b) => counts.get(b) - counts.get(a));
  const tagChip = tag => chip(tag, () => filter.tags.has(tag), flip(filter.tags, tag));
  const kindChip = (value, label) => chip(label, () => filter.kind === value, () => { filter.kind = value; });

  const select = (key, placeholder, values, label = v => v) => {
    const node = el('select', {}, el('option', { value: '', textContent: placeholder }),
      ...values.map(v => el('option', { value: v, textContent: label(v) })));
    node.value = filter[key];
    node.onchange = () => { filter[key] = node.value; applyFilters(); };
    return node;
  };
  const weapons = [...new Set(index.flatMap(g => g.weapon ? g.weapon.split(', ') : []))].sort();
  const tiers = [...new Set(index.map(g => g.tier).filter(Boolean))].sort((a, b) => a - b);

  const wasOpen = $('filters').querySelector('details')?.open;
  const clear = el('button', { className: 'chip', textContent: 'Temizle' });
  clear.onclick = () => {
    Object.assign(filter, { kind: '', weapon: '', tier: '', sort: '', favs: false, video: false, text: '', textRank: null });
    findCall++;
    filter.attrs.clear();
    filter.tags.clear();
    drawFilters();
    applyFilters();
  };
  const box = el('input', {
    className: 'box', value: filter.text, autocomplete: 'off',
    placeholder: 'Açıklama ya da stat içinde ara… (Türkçe: donma, kritik, zehir; İngilizce de olur)',
  });
  let typing;
  box.oninput = () => { clearTimeout(typing); typing = setTimeout(() => findText(box.value), 250); };
  $('filters').replaceChildren(
    box,
    el('div', { className: 'row' },
      kindChip('', 'Hepsi'), kindChip('skill', 'Skill'), kindChip('support', 'Support'),
      ...['Strength', 'Dexterity', 'Intelligence'].map(a =>
        chip(a.slice(0, 3), () => filter.attrs.has(a), flip(filter.attrs, a), a)),
      select('weapon', 'Silah: hepsi', weapons),
      select('tier', 'Tier: hepsi', tiers, v => 'Tier ' + v),
      select('sort', 'Sırala: ada göre', ['tier'], () => 'Sırala: tier\'a göre'),
      chip('★ Favoriler', () => filter.favs, () => { filter.favs = !filter.favs; }),
      chip(`▶ Videolu (${index.filter(g => g.video).length})`, () => filter.video, () => { filter.video = !filter.video; }),
      lineageButton(applyFilters),
      clear),
    el('div', { className: 'row' }, el('small', { textContent: 'Etkiye göre:' }),
      ...EFFECTS.map(([label, query]) => chip(label, () => filter.text === query,
        () => findText(filter.text === query ? '' : query)))),
    el('div', { className: 'row' }, ...tags.slice(0, 16).map(tagChip)),
    el('details', { open: wasOpen || tags.slice(16).some(tag => filter.tags.has(tag)) },
      el('summary', { textContent: 'Diğer etiketler' }),
      el('div', { className: 'row' }, ...tags.slice(16).map(tagChip))));
}

/* ---- kart ---- */
const num = n => Math.round(n * 100) / 100;
// PoB alan adı -> [etiket, biçim]
const INFO = {
  costMana: ['Mana', v => v],
  costLife: ['Can maliyeti', v => v],
  costES: ['Energy Shield maliyeti', v => v],
  costWard: ['Ward maliyeti', v => v],
  costManaPercent: ['Mana', v => '%' + v],
  costLifePercent: ['Can maliyeti', v => '%' + v],
  costManaPerMinute: ['Mana / sn', v => num(v / 60)],
  costManaPercentPerMinute: ['Mana / sn', v => '%' + num(v / 60)],
  costLifePerMinute: ['Can / sn', v => num(v / 60)],
  costLifePercentPerMinute: ['Can / sn', v => '%' + num(v / 60)],
  costESPercentPerMinute: ['Energy Shield / sn', v => '%' + num(v / 60)],
  costRagePerMinute: ['Rage / sn', v => num(v / 60)],
  costWardPerMinute: ['Ward / sn', v => num(v / 60)],
  spiritReservationFlat: ['Spirit', v => v],
  reservationMultiplier: ['Rezervasyon çarpanı', v => (v > 0 ? '+' : '') + v + '%'],
  manaMultiplier: ['Maliyet çarpanı', v => (100 + v) + '%'],
  levelRequirement: ['Gereken seviye', v => v],
  baseMultiplier: ['Saldırı hasarı', v => '%' + Math.round(v * 100)],
  attackSpeedMultiplier: ['Saldırı hızı', v => (v > 0 ? '+' : '') + v + '%'],
  attackTime: ['Saldırı süresi', v => num(v / 1000) + ' sn'],
  additionalAttackTime: ['Ek saldırı süresi', v => v + ' sn'],
  critChance: ['Kritik şansı', v => '%' + v],
  cooldown: ['Bekleme süresi', v => v + ' sn'],
  storedUses: ['Kullanım hakkı', v => v],
};

// Değeri 0 olunca anlamsız olan satırlar gösterilmez.
const HIDE_ZERO = new Set(['levelRequirement', 'costWard']);

function field(label, value) {
  return el('div', {}, label + ': ', el('b', { textContent: String(value) }));
}

function effectBody(g, effect, level) {
  // Seviyesi olmayan yetenekler (ör. ek etkiler) en yakın alt seviyeyi gösterir.
  const lv = [...effect.levels].reverse().find(l => l <= level) ?? effect.levels[0];
  const info = effect.info[lv] || {};
  const fields = Object.entries(INFO)
    .filter(([key]) => info[key] !== undefined && !(HIDE_ZERO.has(key) && !info[key]))
    .map(([key, [label, format]]) => field(label, format(info[key])));
  if (effect.castTime && !g.support && g.type !== 'Attack') {
    fields.push(field('Cast süresi', num(effect.castTime) + ' sn'));
  }
  const stats = effect.sets.flatMap(set => [
    effect.sets.length > 1 ? el('h2', { textContent: set.label }) : null,
    ...set.lines[lv].map(line => el('div', { className: 'stat' }, tx(g, line))),
  ]).filter(Boolean);
  return [
    fields.length ? el('section', { className: 'grid' }, ...fields) : null,
    stats.length ? el('section', {}, ...stats) : null,
    effect.quality.length ? el('section', {}, el('h2', { textContent: 'Kalite %20 ile ek olarak' }),
      ...effect.quality.map(line => el('div', { className: 'stat' }, tx(g, line)))) : null,
  ].filter(Boolean);
}

// redraw verilirse (kart gövdesi) ilk açıklamanın altına EN/TR anahtarı konur; önizlemede verilmez.
const effects = (g, level, redraw = null) => g.effects.flatMap((effect, i) => [
  el('section', {},
    i ? el('h2', { textContent: effect.name }) : null,
    effect.description ? tx(g, effect.description) : el('em', { textContent: 'Açıklama yok.' }),
    i === 0 && redraw && Object.keys(g.tr || {}).length ? langSwitch(redraw) : null),
  ...effectBody(g, effect, level),
]);

const metaLine = g => [kind(g), !g.support && g.type, g.tier ? 'Tier ' + g.tier : null].filter(Boolean).join(' · ');
const gemHeader = (g, ...extra) => el('header', {}, icon(g.icon),
  el('div', {}, el('h1', { textContent: g.name }), el('div', { className: 'sub', textContent: metaLine(g) })), ...extra);
const tagSection = g => g.tags.length
  ? el('section', {}, ...g.tags.map(tag => el('span', { className: 'tag t', textContent: tag }))) : null;

// state.level: seçili seviye. Dil değişince de aynı seviyeyle yeniden çizilsin diye paint ortaktır.
// Oyun içi skill önizlemesi (yalnız videosu olan skill'lerde). ~1 MB olduğu için kendiliğinden inmez:
// oynat düğmesine basılınca yüklenir. Sessiz başlar, döngüde oynar, kontroller açıktır.
function videoSection(g) {
  if (!g.video) return null;
  const mb = (g.video.size / 1048576).toFixed(1).replace('.', ',');
  const frame = el('div', { className: 'vidframe' });
  const play = el('button', { className: 'playbtn', title: 'Skill önizlemesini oynat' },
    el('span', { textContent: '▶' }), el('small', { textContent: `Skill önizlemesi · ${mb} MB` }));
  play.onclick = () => {
    const video = el('video', { src: g.video.url, loop: true, muted: true, controls: true, playsInline: true });
    video.onerror = () => frame.replaceChildren(el('p', { className: 'hint', textContent: 'Video yüklenemedi.' }));
    frame.replaceChildren(video);
    video.play().catch(() => {}); // oynatma engellenirse kontroller yine de açık
  };
  frame.append(play);
  return el('section', { className: 'skillvideo' }, frame,
    el('div', { className: 'sub vidcap', textContent: 'Oyun içi önizleme · © Grinding Gear Games' }));
}

function levelSlider(g, state, paint) {
  const max = Math.max(...g.effects[0].levels);
  if (max <= 1) return null;
  const output = el('b', { textContent: '1' });
  const range = el('input', { type: 'range', min: 1, max, value: 1 });
  range.oninput = () => { output.textContent = range.value; state.level = +range.value; hideTip(); paint(); };
  return el('section', {}, el('label', {}, 'Gem seviyesi ', output,
    max > g.maxLevel ? el('span', { className: 'sub', textContent: `  (normalde en fazla ${g.maxLevel})` }) : null), range);
}

// Bir skill'in support'larını sıralar: önce oyunun önerdikleri, sonra benzer skill'lerde önerilme yüzdesine göre;
// uyarılı (soluk) olanlar kendi grubunun sonunda. detail: skill'in /api/gem yanıtı (fit, recommended, warn).
function rankSupports(list, detail) {
  const rec = new Set(detail?.recommended || []), fit = detail?.fit || {}, warn = detail?.warn || {};
  return [...list].sort((a, b) => (rec.has(b.id) - rec.has(a.id)) || (!!warn[a.id] - !!warn[b.id])
    || ((fit[b.id] ?? 0) - (fit[a.id] ?? 0)) || a.name.localeCompare(b.name));
}

// Satır sonundaki etiket: oyunun önerdiği support'a ⭐, diğerlerine "%72 önerilir" (benzer skill'lerde oyunun önerme oranı).
function fitChip(id, detail) {
  const pct = detail?.fit?.[id];
  if (pct === undefined) return null;
  return detail.recommended?.includes(id)
    ? el('span', { className: 'fitchip rec', textContent: '⭐ Önerilen',
      title: `Oyunun bu skill için önerdiği support. Benzer skill'lerin %${pct}'sinde de önerilir.` })
    : el('span', { className: 'fitchip', textContent: `%${pct} önerilir`, title: `Benzer skill'lerin %${pct}'sinde oyun bu support'u önerir.` });
}
const FIT_NOTE = 'Sıra: oyunun önerdikleri, sonra benzer skill\'lerin önerilerine göre. DPS hesabı değildir.';

// Sağdaki uyumlu gem listesi: skill için support'lar, support için skill'ler.
// detail verilirse (skill kartı) support'lar önerilir sırasında ve yüzdeleriyle gelir; "A-Z" ile eski sıraya dönülür.
function gemPanel(gems, kindName, warn = {}, detail = null) {
  const ranked = Boolean(detail?.fit && Object.keys(detail.fit).length);
  const recIds = new Set(detail?.recommended || []);
  let sortMode = 'fit';
  try { if (localStorage.getItem('poegems.supsort') === 'az') sortMode = 'az'; } catch { /* localStorage kapalı olabilir */ }

  const rows = gems.map(g => {
    const note = warn[g.id] && `⚠ ${warn[g.id]} hasarı ${kindName === 'skill' ? 'vermeyen skill' : 'gerekir'}`;
    const row = el('a', { className: note ? 'support weak' : 'support', href: href(g.id) }, icon(g.icon),
      el('span', {}, g.name, dropLine(g), note ? el('small', { textContent: note }) : null),
      g.video ? el('span', { className: 'vidbadge', textContent: '▶', title: 'Skill önizleme videosu var' }) : null,
      fitChip(g.id, detail));
    row.onmouseenter = () => schedulePreview(g.id, row);
    row.onmouseleave = scheduleClose;
    row.onclick = closePreview;
    return row;
  });
  const rowOf = new Map(gems.map((g, i) => [g, rows[i]]));
  const recGems = gems.filter(g => recIds.has(g.id)), otherGems = gems.filter(g => !recIds.has(g.id));
  const sepRec = el('div', { className: 'sep' }), sepOther = el('div', { className: 'sep', textContent: 'Diğer uyumlu support\'lar' });
  const list = el('div', { className: 'supports' });
  list.onscroll = closePreview;

  // Satırlar bir kez kurulur; sıralama yalnızca DOM sırasını değiştirir, arama süzgeci olduğu gibi çalışır.
  const arrange = () => {
    const byFit = ranked && sortMode === 'fit';
    const ordered = byFit ? rankSupports(gems, detail) : gems;
    if (byFit && recGems.length) {
      list.replaceChildren(sepRec, ...ordered.filter(g => recIds.has(g.id)).map(g => rowOf.get(g)),
        sepOther, ...ordered.filter(g => !recIds.has(g.id)).map(g => rowOf.get(g)));
    } else {
      list.replaceChildren(...ordered.map(g => rowOf.get(g)));
    }
  };

  const input = el('input', { className: 'box', placeholder: `${kindName[0].toUpperCase() + kindName.slice(1)} ara…`, autocomplete: 'off' });
  const title = el('h2');
  const show = () => {
    const q = input.value.trim().toLowerCase();
    rows.forEach((row, i) => { row.hidden = hidden(gems[i]) || !gems[i].name.toLowerCase().includes(q); });
    title.textContent = `Uyumlu ${kindName} gem'ler (${gems.filter(g => !hidden(g)).length})`;
    const visible = group => group.filter(g => !rowOf.get(g).hidden).length;
    sepRec.textContent = `Oyunun önerdikleri (${visible(recGems)})`;
    sepRec.hidden = !visible(recGems);
    sepOther.hidden = !visible(otherGems);
    closePreview();
  };
  input.oninput = show;
  // Listedeki tercih değişince arkadaki Gemler sekmesi de güncellensin.
  const toggle = gems.some(g => g.drop) ? lineageButton(() => { show(); drawFilters(); applyFilters(); }) : null;

  const modes = [['fit', 'Önerilen sıra'], ['az', 'A-Z']];
  const buttons = modes.map(([mode, label]) => {
    const button = el('button', { className: 'chip', textContent: label });
    button.onclick = () => {
      sortMode = mode;
      try { localStorage.setItem('poegems.supsort', mode); } catch { /* kalıcı olmasa da çalışır */ }
      paintModes();
      arrange();
      show();
      list.scrollTop = 0;
    };
    return button;
  });
  const paintModes = () => buttons.forEach((b, i) => b.classList.toggle('on', modes[i][0] === sortMode));
  paintModes();
  arrange();
  show();
  return el('aside', { className: 'side' },
    title,
    el('p', { className: 'hint', textContent: 'Üzerine gel: bilgisi açılır. Liste etiket kurallarına göredir; silah kısıtı hesaba katılmaz.' }),
    ranked ? el('p', { className: 'hint', textContent: FIT_NOTE }) : null,
    ranked && !recGems.length ? el('p', { className: 'hint', textContent: 'Bu skill için oyun öneri listesi yok; yüzdeler benzer skill\'lerden tahmindir.' }) : null,
    gems.some(g => g.video) ? el('p', { className: 'hint', textContent: '▶ işaretli skill\'lerin önizleme videosu var.' }) : null,
    Object.keys(warn).length ? el('p', { className: 'hint', textContent: '⚠ Soluk olanlar: skill kendi başına gereken hasarı vermiyor, bu yüzden support boşa gidebilir. Eşya ya da başka bir support ile çalışabilir. Tahmindir.' }) : null,
    toggle, ranked ? el('div', { className: 'row sortbar' }, ...buttons) : null, input, list);
}

function starButton(g) {
  const button = el('button', { className: 'star', title: 'Favorilere ekle / çıkar' });
  const paint = () => {
    const on = load('fav').includes(g.id);
    button.textContent = on ? '★' : '☆';
    button.classList.toggle('on', on);
  };
  button.onclick = () => {
    const favs = load('fav');
    save('fav', favs.includes(g.id) ? favs.filter(id => id !== g.id) : [g.id, ...favs]);
    paint();
  };
  paint();
  return button;
}

function drawCard(g) {
  const req = Object.entries(g.req).filter(([, v]) => v > 0).map(([k]) => k);
  const extra = [
    req.length ? field('Gereken özellik', req.join(', ')) : null,
    g.weapon ? field('Silah', g.weapon) : null,
  ].filter(Boolean);
  const state = { level: 1 };
  const body = el('div');
  const paint = () => body.replaceChildren(...effects(g, state.level, paint));
  paint();
  const info = el('div', { className: 'info' }, ...[
    gemHeader(g, starButton(g)),
    videoSection(g),
    tagSection(g),
    dropSection(g),
    extra.length ? el('section', { className: 'grid' }, ...extra) : null,
    levelSlider(g, state, paint),
    body,
    g.support ? null : Synergy.card(g),
  ].filter(Boolean));
  const related = ((g.support ? g.skills : g.supports) || []).map(id => byId.get(id)).filter(Boolean);
  $('modal').classList.toggle('wide', related.length > 0);
  $('card').replaceChildren(...[info, related.length ? gemPanel(related, g.support ? 'skill' : 'support', g.warn, g.support ? null : g) : null].filter(Boolean));
  $('card').scrollTop = 0;
  info.scrollTop = 0;
}

/* ---- gem verisi ---- */
const gemCache = new Map();
function getGem(id) {
  if (!gemCache.has(id)) {
    gemCache.set(id, fetch('/api/gem?id=' + encodeURIComponent(id)).then(r => {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).catch(error => { gemCache.delete(id); throw error; }));
  }
  return gemCache.get(id);
}

/* ---- support önizlemesi ---- */
const preview = $('preview');
let openTimer, closeTimer, previewId = null;

function closePreview() {
  clearTimeout(openTimer);
  clearTimeout(closeTimer);
  previewId = null;
  preview.hidden = true;
  hideTip();
}

// Fare satırdan pencereye geçerken kapanmasın diye kısa bir gecikme.
function scheduleClose() {
  clearTimeout(openTimer);
  clearTimeout(closeTimer);
  closeTimer = setTimeout(closePreview, 250);
}

function schedulePreview(id, row) {
  clearTimeout(openTimer);
  clearTimeout(closeTimer);
  if (previewId === id && !preview.hidden) return;
  openTimer = setTimeout(async () => {
    previewId = id;
    let g;
    try { g = await getGem(id); } catch { return; }
    if (previewId !== id || !row.isConnected) return;
    hideTip();
    // Modal açıkken pencere modalın içinde, değilken sayfada durmalı.
    (row.closest('dialog') || document.body).append(preview);
    preview.replaceChildren(...[gemHeader(g), tagSection(g), dropSection(g), ...effects(g, 1)].filter(Boolean));
    preview.hidden = false;
    preview.scrollTop = 0;
    const box = row.getBoundingClientRect(), width = preview.offsetWidth, height = preview.offsetHeight;
    const right = box.right + 8, left = box.left - width - 8;
    preview.style.left = Math.max(8, right + width <= innerWidth - 8 ? right : left) + 'px';
    preview.style.top = Math.max(8, Math.min(box.top - 20, innerHeight - height - 8)) + 'px';
  }, 300);
}

preview.onmouseenter = () => clearTimeout(closeTimer);
preview.onmouseleave = scheduleClose;
addEventListener('scroll', closePreview, { passive: true });

/* ---- sözlük ---- */
// Liste /api/terms'ten gelir (ilk açılışta bir kez); terim ayrıntısı /api/term ile.
const GROUP_DOT = {
  'Savunma ve kaynaklar': '#4f9f5a', 'Hasar': '#b4503f', 'Durum etkileri': '#d2a24a', 'Skill davranışları': '#4f7fc5',
  'Birikimler': '#9a6fc5', "Gem'ler": '#cfc8b8', 'Gem açıklamalarında': '#5f9fae', 'Oyun içeriği': '#7b6d52',
};
const CORE_GROUPS = ['Durum etkileri', 'Hasar', 'Savunma ve kaynaklar', 'Skill davranışları', 'Birikimler', "Gem'ler"];
const GLOSS_CHIPS = [['', 'Hepsi'], ['core', 'Temel kavramlar'], ...CORE_GROUPS.map(g => [g, g]),
  ['Gem açıklamalarında', 'Gem açıklamalarında'], ['Oyun içeriği', 'Oyun içeriği']];
const GLOSS_PAGE = 60;
const gloss = { list: null, bySlug: new Map(), loading: null, q: '', group: '', sort: 'rank', letter: '', shown: GLOSS_PAGE, scroll: 0 };

// Büyük/küçük harf ve Türkçe karakter farkını yok sayar (sunucudaki fold() ile aynı): "Işık" = "ısık" = "isik".
const foldTr = text => text.replace(/İ/g, 'i').replace(/I/g, 'i').toLowerCase()
  .replace(/[çğıöşüâîû]/g, c => 'cgiosuaiu'['çğıöşüâîû'.indexOf(c)]);

function loadGlossary() {
  gloss.loading ??= fetch('/api/terms').then(r => r.json()).then(list => {
    for (const t of list) {
      t.nameKey = foldTr(t.term);
      t.aliasKey = foldTr(t.aliases.join(' '));
      t.textKey = foldTr(`${t.short} ${t.tr}`);
      t.letter = /[a-z]/.test(t.nameKey[0]) ? t.nameKey[0].toUpperCase() : '#';
    }
    gloss.list = list;
    gloss.bySlug = new Map(list.map(t => [t.slug, t]));
  }).catch(error => { gloss.loading = null; throw error; });
  return gloss.loading;
}

const inGroup = (t, group) => !group || (group === 'core' ? t.core : t.group === group);
const dotOf = t => GROUP_DOT[t.group] || '#7b6d52';

// Aramaya uyanlar ve alaka puanı: ad ile başlıyor 0, ad içinde 1, takma ad 2, açıklama 3. Her sözcük bir yerde geçmeli.
function glossRows() {
  const words = foldTr(gloss.q.trim()).split(/\s+/).filter(Boolean), q = words.join(' ');
  const rows = [];
  for (const t of gloss.list) {
    if (words.length && !words.every(w => t.nameKey.includes(w) || t.aliasKey.includes(w) || t.textKey.includes(w))) continue;
    rows.push([!q ? 0 : t.nameKey.startsWith(q) ? 0 : t.nameKey.includes(q) ? 1 : t.aliasKey.includes(q) ? 2 : 3, t]);
  }
  return rows;
}

const termCard = t => el('a', { className: 'termcard', href: '/sozluk/' + t.slug, style: `--dot:${dotOf(t)}` },
  el('h3', { textContent: t.term }),
  el('small', { className: 'sub', textContent: t.group }),
  el('p', { textContent: t.short }),
  el('footer', {},
    el('span', { textContent: t.gems ? `${t.gems} gem'de geçer` : t.core ? 'Temel kavram' : '' }),
    t.aliases.length ? el('span', { textContent: t.aliases.slice(0, 2).join(', '), title: 'Diğer yazılışlar: ' + t.aliases.join(', ') }) : null));

function drawGlossary() {
  const base = glossRows();
  const chips = GLOSS_CHIPS.map(([value, label]) => {
    const n = base.filter(([, t]) => inGroup(t, value)).length;
    const chipNode = el('button', { className: 'chip' + (gloss.group === value ? ' on' : ''), disabled: !n && gloss.group !== value },
      label, el('small', { textContent: String(n) }));
    chipNode.onclick = () => { gloss.group = value; gloss.letter = ''; gloss.shown = GLOSS_PAGE; drawGlossary(); };
    return chipNode;
  });
  $('gloss-chips').replaceChildren(...chips);

  const grouped = base.filter(([, t]) => inGroup(t, gloss.group));
  const letters = new Map();
  grouped.forEach(([, t]) => letters.set(t.letter, (letters.get(t.letter) || 0) + 1));
  $('gloss-letters').replaceChildren(...[...'ABCDEFGHIJKLMNOPQRSTUVWXYZ#'].map(letter => {
    const button = el('button', { className: gloss.letter === letter ? 'on' : '', textContent: letter, disabled: !letters.has(letter) });
    button.onclick = () => { gloss.letter = gloss.letter === letter ? '' : letter; gloss.shown = GLOSS_PAGE; drawGlossary(); };
    return button;
  }));

  const rows = grouped.filter(([, t]) => !gloss.letter || t.letter === gloss.letter);
  const compare = {
    rank: (a, b) => a.rank - b.rank,
    az: (a, b) => a.nameKey.localeCompare(b.nameKey),
    used: (a, b) => b.gems - a.gems || a.rank - b.rank,
  }[gloss.sort];
  rows.sort((a, b) => a[0] - b[0] || compare(a[1], b[1]));

  const used = gloss.list.filter(t => t.gems).length;
  $('gloss-sub').textContent = `${gloss.list.length} terim · ${used} tanesi gem açıklamalarında geçiyor`;
  $('gloss-count').textContent = rows.length === gloss.list.length ? '' : `${rows.length} terim`;
  $('termgrid').className = rows.length ? 'termgrid' : '';
  $('termgrid').replaceChildren(...(rows.length
    ? rows.slice(0, gloss.shown).map(([, t]) => termCard(t))
    : [el('p', { className: 'hint', textContent: 'Sonuç yok. Başka bir sözcük dene ya da süzgeçleri temizle.' })]));
  const left = rows.length - gloss.shown;
  $('gloss-more').hidden = left <= 0;
  $('gloss-more').textContent = `Daha fazla göster (${left} terim daha)`;
}

$('termsearch').oninput = () => { gloss.q = $('termsearch').value; gloss.letter = ''; gloss.shown = GLOSS_PAGE; drawGlossary(); };
$('gloss-sort').onchange = () => { gloss.sort = $('gloss-sort').value; gloss.shown = GLOSS_PAGE; drawGlossary(); };
$('gloss-more').onclick = () => { gloss.shown += GLOSS_PAGE; drawGlossary(); };

// Tek terimin sayfası: Türkçe anlatım, İngilizce özgün metin, ilişkili terimler, kullanan gem'ler.
function drawTermPage(t) {
  document.title = `${t.term} nedir? · Exilepedia Sözlük`;
  const related = t.related.map(slug => gloss.bySlug.get(slug)).filter(Boolean);
  const english = el('div'), gemsBox = el('div');
  const badge = (text, extra = {}) => el('span', { className: 'badge', textContent: text, ...extra });
  put($('termpage'),
    el('div', { className: 'crumbs' }, el('a', { href: '/sozluk', textContent: 'Sözlük' }), ' › ', t.group, ' › ', t.term),
    el('h1', { textContent: t.term }),
    el('div', { className: 'badges' },
      badge(t.group, { style: `--dot:${dotOf(t)}` }),
      t.gems ? badge(`${t.gems} gem'de geçer`, { className: 'badge plain' }) : null,
      ...t.aliases.map(alias => badge(alias, { className: 'badge plain', title: 'Diğer yazılış' }))),
    el('div', { className: 'termdef' },
      t.short && t.short !== t.tr ? el('p', { className: 'lead', textContent: t.short }) : null,
      el('p', { textContent: t.tr || t.short }),
      english),
    related.length ? el('div', { className: 'termrel' }, el('h2', { textContent: 'İlişkili terimler' }),
      el('div', { className: 'row' }, ...related.map(r => el('a', { className: 'chip', href: '/sozluk/' + r.slug, textContent: r.term })))) : null,
    t.gems ? el('div', { className: 'termrel' }, el('h2', { textContent: `Bu terimi kullanan gem'ler (${t.gems})` }), gemsBox) : null);
  fetch('/api/term?slug=' + encodeURIComponent(t.slug)).then(r => r.json()).then(data => {
    if (currentRoute() !== 'sozluk/' + t.slug) return; // bu arada başka sayfaya geçildi
    if (data.text) {
      english.replaceChildren(el('details', { className: 'en' },
        el('summary', { textContent: 'Oyundaki İngilizce açıklama' }), el('p', { lang: 'en', textContent: data.text })));
    }
    const found = data.gems.map(id => byId.get(id)).filter(Boolean);
    if (!found.length) return;
    const all = el('button', { className: 'chip', textContent: `Gemler sayfasında "${t.term}" ara →` });
    all.onclick = () => { findText(t.term); drawFilters(); navigate('/gemler'); };
    gemsBox.replaceChildren(el('div', { className: 'gallery' }, ...found.slice(0, 48).map(tile)),
      el('div', { className: 'gloss-more' }, found.length > 48 ? el('p', { className: 'sub', textContent: `İlk 48 gem gösteriliyor.` }) : null, all));
  }).catch(() => {});
}

// /sozluk (liste) ya da /sozluk/<terim> (tek terim)
async function openGlossary(slug) {
  try {
    await loadGlossary();
  } catch {
    $('termgrid').replaceChildren(el('p', { className: 'hint', textContent: 'Sözlük yüklenemedi, sayfayı yenile.' }));
    return;
  }
  if (slug ? currentRoute() !== 'sozluk/' + slug : currentRoute() !== 'sozluk') return; // bu arada başka sayfaya geçildi
  const term = slug && gloss.bySlug.get(slug);
  const fromTerm = !$('termpage').hidden;
  if (!$('termlist-view').hidden && slug) gloss.scroll = scrollY; // listeye dönünce yerine gelinsin
  $('termlist-view').hidden = Boolean(slug);
  $('termpage').hidden = !slug;
  if (!slug) {
    document.title = TITLES.terms;
    drawGlossary();
    if (fromTerm) requestAnimationFrame(() => scrollTo(0, gloss.scroll));
  } else if (term) {
    drawTermPage(term);
    scrollTo(0, 0);
  } else {
    document.title = 'Terim bulunamadı · Exilepedia';
    $('termpage').replaceChildren(el('h1', { textContent: 'Terim bulunamadı' }),
      el('p', {}, 'Bu adreste bir sözlük terimi yok. ', el('a', { href: '/sozluk', textContent: 'Sözlüğe dön' }), '.'));
  }
}

/* ---- ana sayfa: sınıf kartları ---- */
const CLASSES = ['Witch', 'Ranger', 'Duelist', 'Shadow', 'Warrior', 'Sorceress', 'Huntress', 'Mercenary', 'Monk', 'Druid'];
$('classes').replaceChildren(...CLASSES.map(name => el('button', {
  className: 'frame class',
  onclick: () => { chooseClass(name); navigate('/agac'); },
}, el('img', { src: `/art/${name.toLowerCase()}.webp`, alt: '' }), name)));

/* ---- gezinme ---- */
// depth: modal açıldığından beri tarayıcı geçmişine eklenen adım sayısı.
let depth = 0, view = null;
const modal = $('modal');
let bySlug = new Map();
const PAGE_PATHS = new Set(['/', '/gemler', '/agac', '/kurulum', '/build', '/sinerji', '/sozluk', '/rehber']);

// Adresten rota: gem sayfasında gem id'si, diğerlerinde 'gemler' / 'agac' / 'sozluk', ana sayfada ''.
function currentRoute() {
  const path = decodeURIComponent(location.pathname).replace(/\/+$/, '');
  if (path.startsWith('/gem/')) return bySlug.get(path.slice(5))?.id ?? '';
  return path.slice(1);
}

// Yeni adrese sayfayı yeniden yüklemeden geçer; geri/ileri düğmeleri popstate ile çalışır.
function navigate(path) {
  if (path !== location.pathname) history.pushState({}, '', path);
  render();
}

// Uygulama içi bağlantılar sayfayı yenilemez. Yeni sekmede açma (Ctrl/orta tık) tarayıcıda olduğu gibi çalışır.
document.addEventListener('click', e => {
  const link = e.target.closest?.('a[href]');
  if (!link || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || link.target) return;
  const url = new URL(link.href, location.href);
  if (url.origin !== location.origin || !(PAGE_PATHS.has(url.pathname) || /^\/(gem|sozluk|rehber)\//.test(url.pathname)) || /^\/rehber\/img\//.test(url.pathname)) return;
  if (url.hash && url.pathname === location.pathname) return;   // sayfa içi bağlantı (içindekiler): tarayıcı kaydırsın
  e.preventDefault();
  navigate(url.pathname);
});

function drawShelves() {
  drawShelf($('favs'), 'FAVORİLER', load('fav'));
  drawShelf($('recents'), 'SON BAKILANLAR', load('recent'));
}

const VIEWS = { gemler: 'gems', agac: 'tree', kurulum: 'setup', build: 'build', sinerji: 'synergy', sozluk: 'terms', rehber: 'guide' };
const TITLES = {
  home: 'Exilepedia · Path of Exile 2 Türkçe Gem, Ağaç ve Build Rehberi',
  gems: 'Gemler · Exilepedia',
  tree: 'Pasif Ağaç · Exilepedia',
  setup: 'Gem Kurulumu · Exilepedia',
  build: 'Build Planı · Exilepedia',
  synergy: 'Skill Sinerjisi · Exilepedia',
  terms: 'Sözlük · Exilepedia',
  guide: 'Rehber · Exilepedia',
};

function showView(name) {
  if (view !== null && view !== name) scrollTo(0, 0);
  view = name;
  for (const id of ['home', 'gems', 'tree', 'setup', 'build', 'synergy', 'terms', 'guide']) {
    $(id).hidden = view !== id;
    $('nav-' + id).classList.toggle('on', view === id);
  }
  // Ana sayfada büyük başlık, gem listesinde yalnızca arama.
  $('hero').hidden = view !== 'home' && view !== 'gems';
  $('hero').classList.toggle('compact', view === 'gems');
  document.body.classList.toggle('treeview', view === 'tree');
}

async function render() {
  const route = currentRoute();
  closePreview();
  closeSuggestions();
  if (!byId.has(route)) {
    depth = 0;
    const wasOpen = modal.open;
    if (wasOpen) modal.close();
    document.body.classList.remove('modal');
    const [head, rest] = route.split('/');
    showView(VIEWS[head] || 'home');
    document.title = TITLES[view];
    if (view === 'tree') openTree();
    if (view === 'setup') openSetup();
    if (view === 'build') openBuild();
    if (view === 'synergy') Synergy.open();
    if (view === 'home') drawShelves();
    if (view === 'terms') openGlossary(rest);
    if (view === 'guide') openGuide(rest);
    return;
  }
  // Yeni geçmiş girişinde state boştur; geri/ileri ile dönüldüğünde kayıtlı gelir.
  if (history.state?.depth === undefined) {
    depth = view === null ? 0 : depth + 1;
    history.replaceState({ depth }, '');
  } else {
    depth = history.state.depth;
  }
  if (view === null) {
    showView('home');
    drawShelves();
  }
  let g;
  try { g = await getGem(route); } catch { return; }
  if (currentRoute() !== route) return;
  save('recent', [route, ...load('recent').filter(id => id !== route)].slice(0, 12));
  drawCard(g);
  document.title = `${g.name} · Exilepedia`;
  if (view === 'home') drawShelves();
  $('search').value = '';
  $('back').hidden = depth < 2;
  document.body.classList.add('modal');
  if (!modal.open) modal.showModal();
}

function closeModal() {
  if (depth > 0) {
    history.go(-depth);
  } else {
    history.replaceState(null, '', '/');
    render();
  }
}

$('close').onclick = closeModal;
$('back').onclick = () => history.back();
modal.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  e.preventDefault();
  if (preview.hidden) closeModal(); else closePreview();
});
modal.addEventListener('cancel', e => { e.preventDefault(); closeModal(); });
// Yalnızca hem basılıp hem bırakılan yer pencerenin dışıysa kapat (kaydırıcı sürüklerken kapanmasın).
let pressedOutside = false;
modal.addEventListener('mousedown', e => { pressedOutside = e.target === modal; });
modal.addEventListener('click', e => { if (pressedOutside && e.target === modal) closeModal(); });

/* ---- hover çevirisi ---- */
const cache = new Map();
const tip = $('tip');
let timer, current;

function hideTip() {
  clearTimeout(timer);
  current = null;
  tip.style.display = 'none';
  tip.classList.remove('term');
}

function place(x, y) {
  tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - tip.offsetWidth - 8)) + 'px';
  const top = y + 18 + tip.offsetHeight > innerHeight ? y - tip.offsetHeight - 12 : y + 18;
  tip.style.top = Math.max(8, Math.min(top, innerHeight - tip.offsetHeight - 8)) + 'px';
}

async function translate(text) {
  if (!cache.has(text)) {
    const r = await fetch('/api/translate?q=' + encodeURIComponent(text));
    if (!r.ok) throw new Error(r.status);
    cache.set(text, await r.json());
  }
  return cache.get(text);
}

// Önbellekte hazır çeviri (yoksa undefined): ağaç paneli TR modunda yeniden çizilirken beklemeden gösterir.
const cachedTr = text => cache.get(text)?.tr;

document.addEventListener('mouseover', e => {
  const target = e.target.closest?.('.kw, .t');
  if (target === current) return;
  hideTip();
  if (!target) return;
  current = target;
  // Modal açıkken balon modalın içinde, değilken sayfada durmalı.
  (target.closest('dialog') || document.body).append(tip);
  const { clientX: x, clientY: y } = e;
  timer = setTimeout(async () => {
    if (target.classList.contains('kw')) {
      const parts = termsIn(target.textContent);
      // Tek terimde açıklamanın tamamı, birleşik ifadede her terimin ilk paragrafı.
      tip.classList.add('term');
      tip.replaceChildren(...(parts.length === 1
        ? [el('b', { textContent: parts[0].term }), parts[0].tr || parts[0].text]
        : [el('b', { textContent: target.textContent }), ...parts.flatMap((k, i) =>
          [i ? '\n\n' : '', el('i', { textContent: k.term + ': ' }), (k.tr || k.text).split('\n')[0]])]));
      tip.style.display = 'block';
      place(x, y);
      return;
    }
    tip.textContent = 'Çevriliyor…';
    tip.style.display = 'block';
    place(x, y);
    let result;
    try { result = await translate(target.textContent); } catch { result = { tr: 'Çeviri alınamadı.' }; }
    if (current !== target) return;
    tip.replaceChildren(result.tr, ...(result.source === 'google' ? [el('small', { textContent: 'Google çevirisi' })] : []));
    place(x, y);
  }, 250);
});
document.addEventListener('scroll', hideTip, { passive: true, capture: true });

history.scrollRestoration = 'manual';
// İlk çizimden önce sonraki betikler (tree.js) de yüklenmiş olmalı.
const scriptsReady = new Promise(resolve => document.addEventListener('DOMContentLoaded', resolve, { once: true }));
Promise.all([...['/api/index', '/api/keywords'].map(url => fetch(url).then(r => r.json())), scriptsReady]).then(([gems, words]) => {
  setKeywords(words);
  index = gems;
  byId = new Map(gems.map(g => [g.id, g]));
  bySlug = new Map(gems.map(g => [g.slug, g]));
  $('gem-total').textContent = `${gems.length} gem →`;
  drawFilters();
  applyFilters();
  // Eski "#..." bağlantıları (önceki sürümde paylaşılanlar) yeni adrese çevrilir.
  if (location.hash.length > 1 && location.pathname === '/') {   // eski #gemler / #agac bağlantıları; /rehber/..#başlık gibi sayfa içi hash'ler dokunulmaz
    const old = decodeURIComponent(location.hash.slice(1));
    history.replaceState(null, '', byId.has(old) ? href(old) : PAGE_PATHS.has('/' + old) ? '/' + old : '/');
  }
  addEventListener('popstate', render);
  // Sunucunun arama motorları için yazdığı içerik, uygulama çizmeye başlayınca gereksizdir.
  render().finally(() => $('seo')?.remove());
});
