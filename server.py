"""Exilepedia yerel sunucusu (yalnızca standart kütüphane, yalnızca 127.0.0.1)."""
import datetime
import gzip
import hashlib
import html
import json
import os
import re
import socket
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import relevance  # noqa: E402
import fit  # noqa: E402
import glossary  # noqa: E402
import guide  # noqa: E402
import goals  # noqa: E402
import synergy  # noqa: E402
import slugs  # noqa: E402
import treecode  # noqa: E402
import textkey  # noqa: E402

PORT = 8765
# Sunucuda: POEGEMS_HOSTS=poe.ozgurapp.com (virgülle çoğaltılabilir). Başlıktaki alan adları
# bu listede olmalı; verilmezse yalnız yerel adresler kabul edilir.
EXTRA_HOSTS = {h.strip() for h in os.environ.get('POEGEMS_HOSTS', '').split(',') if h.strip()}
ALLOWED_HOSTS = {f'127.0.0.1:{PORT}', f'localhost:{PORT}'} | EXTRA_HOSTS
# POEGEMS_PUBLIC=1: herkese açık kullanım; Google Translate'e istek atılmaz, yalnız hazır çeviriler döner.
PUBLIC = os.environ.get('POEGEMS_PUBLIC') == '1'
GOOGLE = 'https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=tr&dt=t&q='
CACHE_FILE = ROOT / 'data' / 'translations.json'
# Makine çevirisinin bozduğu oyun terimleri ve elle düzeltmeler buraya eklenir.
GLOSSARY_FILE = ROOT / 'sozluk.json'
# tools/translate_all.py'nin ürettiği DeepSeek çevirileri.
AI_FILE = ROOT / 'data' / 'ai_translations.json'
ai = {'mtime': None, 'data': {}}
STATIC = {
    '/app.js': ('web/app.js', 'text/javascript'),
    '/style.css': ('web/style.css', 'text/css'),
    '/terimler.json': ('web/terimler.json', 'application/json'),
    '/tree.js': ('web/tree.js', 'text/javascript'),
    '/skilleditor.js': ('web/skilleditor.js', 'text/javascript'),
    '/kurulum.js': ('web/kurulum.js', 'text/javascript'),
    '/synergy.js': ('web/synergy.js', 'text/javascript'),
    '/build.js': ('web/build.js', 'text/javascript'),
    '/planner.js': ('web/planner.js', 'text/javascript'),
    '/keystones.js': ('web/keystones.js', 'text/javascript'),
    '/items.js': ('web/items.js', 'text/javascript'),
    '/guide.js': ('web/guide.js', 'text/javascript'),
    '/api/items': ('data/items.json', 'application/json'),
    '/favicon.svg': ('web/favicon.svg', 'image/svg+xml'),
    # Google Search Console sahiplik doğrulaması; içerik ve adres Google'ın verdiğiyle birebir kalmalı.
    '/google0e0623770177af76.html': ('web/google0e0623770177af76.html', 'text/html'),
    '/api/tree': ('data/tree.json', 'application/json'),
    '/tree/skills.webp': ('data/tree/skills.webp', 'image/webp'),
    '/tree/skills-disabled.webp': ('data/tree/skills-disabled.webp', 'image/webp'),
    '/tree/frame.webp': ('data/tree/frame.webp', 'image/webp'),
}


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


# Sınıf resimleri
for name in ('witch', 'ranger', 'duelist', 'shadow', 'warrior', 'sorceress', 'huntress', 'mercenary', 'monk', 'druid'):
    STATIC[f'/tree/background-{name}.webp'] = (f'data/tree/background-{name}.webp', 'image/webp')


# Ana sayfanın küçük sınıf resimleri
for path in (ROOT / 'web' / 'art').glob('*.webp'):
    STATIC[f'/art/{path.name}'] = (f'web/art/{path.name}', 'image/webp')


gems = {g['id']: g for g in read_json(ROOT / 'data' / 'gems.json', [])}
# Support gem'ler için ters liste: hangi skill'lere takılabilir (ada göre sıralı).
for gem in gems.values():
    if gem['support']:
        gem['skills'] = []
for gem in sorted(gems.values(), key=lambda g: g['name']):
    for support_id in gem.get('supports') or []:
        gems[support_id]['skills'].append(gem['id'])
# Oyun verisinde ikonu olmayan gem'ler (tools/build_icons.py).
for name, file in read_json(ROOT / 'data' / 'icons.json', {}).items():
    STATIC[f'/icons/{file}'] = (f'data/icons/{file}', 'image/webp')
    for gem in gems.values():
        if gem['name'] == name and not gem['icon']:
            gem['icon'] = f'/icons/{file}'
# Oyun ikonları data/icons/game/ altına indirildiyse (tools/build_icons.py) dış adres yerine yerelden sunulur.
REPOE_ICONS = 'https://repoe-fork.github.io/poe2/'
for gem in gems.values():
    if gem['icon'] and gem['icon'].startswith(REPOE_ICONS):
        rest = gem['icon'][len(REPOE_ICONS):]
        if (ROOT / 'data' / 'icons' / 'game' / rest).is_file():
            STATIC[f'/icons/game/{rest}'] = (f'data/icons/game/{rest}', 'image/webp')
            gem['icon'] = f'/icons/game/{rest}'
# Lineage gem'ler düşerek bulunur: kimden ve hangi seviyede (tools/build_lineage.py).
drops = read_json(ROOT / 'data' / 'lineage.json', {})
for gem in gems.values():
    if gem['support'] and 'Lineage' in gem['tags']:
        gem['drop'] = drops.get(gem['name']) or {'level': None, 'from': []}
# Takılabildiği halde işe yaramayabilecek eşleşmeler, iki yönde de gösterilir.
for gem in gems.values():
    gem['warn'] = {}
for (skill_id, support_id), needed in relevance.warnings(gems).items():
    gems[skill_id]['warn'][support_id] = needed
    gems[support_id]['warn'][skill_id] = needed


# Gem adresleri: /gem/<slug>. Aynı adlı gem'ler id sırasıyla -2, -3 alır (slugs.py).
SLUGS = {}  # slug -> gem id
for gem_id, slug in slugs.assign(gems.values()).items():
    SLUGS[slug] = gem_id
    gems[gem_id]['slug'] = slug
# Oyun içi skill önizleme videosu (tools/build_videos.py); yalnız dosyası gerçekten inmiş olanlar.
VIDEO_DIR = ROOT / 'data' / 'videos'
VIDEO_NAME = re.compile(r'[a-z0-9-]+\.webm')
for base_id, info in read_json(ROOT / 'data' / 'videos.json', {}).items():
    for gem in gems.values():
        if gem['id'].split(':')[0] == base_id and (VIDEO_DIR / info['file']).exists():
            gem['video'] = {'url': '/video/' + info['file'], 'size': info['size']}
# Support'ların hedefleri (goals.py): kurulum sayfasında "Yakma", "Dondurma" gibi hedefe göre öneri için.
for gem in gems.values():
    if gem['support']:
        gem['goals'] = goals.tag(gem)
        gem['kinds'] = goals.kinds(gem)
# Skill sinerjisi (synergy.py): kim hangi durumu yaratır, kim kullanır. Kanıt satırları /api/gem ile, özeti /api/index ile gider.
synergy.attach(gems)
index = [{**{k: g.get(k) for k in ('id', 'slug', 'name', 'type', 'support', 'icon', 'tags', 'tier', 'req', 'weapon', 'drop')},
          'video': 'video' in g,  # listede ▶ işareti ve "Videolu" süzgeci için
          **({'goals': g['goals']} if g.get('goals') else {}),
          **({'kinds': g['kinds']} if g.get('kinds') else {}),
          **({'gives': {k: v[0] for k, v in g['gives'].items()}} if g.get('gives') else {}),
          **({'uses': {k: v[0] for k, v in g['uses'].items()}} if g.get('uses') else {})}
         for g in gems.values()]
INDEX_BODY = json.dumps(index, ensure_ascii=False).encode('utf-8')
INDEX_ETAG = '"' + hashlib.md5(INDEX_BODY).hexdigest() + '"'
cache = read_json(CACHE_FILE, {})
lock = threading.Lock()


def ai_translations():
    """Dosya değiştiyse yeniden okur; çeviri sürerken sunucuyu kapatmak gerekmez."""
    try:
        mtime = AI_FILE.stat().st_mtime_ns
    except OSError:
        return {}
    if mtime != ai['mtime']:
        data = read_json(AI_FILE, None)
        if data is not None:
            ai.update(mtime=mtime, data=data)
    return ai['data']


def translate(text):
    """(çeviri, kaynak) döndürür. Sıra: elle sözlük, DeepSeek, Google."""
    glossary = read_json(GLOSSARY_FILE, {})
    if text in glossary:
        return glossary[text], 'sozluk'
    template, numbers = textkey.split(text)
    found = ai_translations().get(template)
    if found:
        return textkey.fill(found, numbers), 'ai'
    if text not in cache:
        if PUBLIC:
            raise LookupError('çeviri yok')
        with urllib.request.urlopen(GOOGLE + urllib.parse.quote(text), timeout=10) as r:
            result = ''.join(part[0] for part in json.load(r)[0])
        with lock:
            cache[text] = result
            CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding='utf-8')
    return cache[text], 'google'


def keywords():
    """Oyun terimleri ve açıklamaları; Türkçesi yoksa 'tr' boş kalır."""
    glossary = read_json(GLOSSARY_FILE, {})
    done = ai_translations()
    result = []
    for k in read_json(ROOT / 'data' / 'keywords.json', []):
        template, numbers = textkey.split(k['text'])
        turkish = glossary.get(k['text']) or (textkey.fill(done[template], numbers) if template in done else None)
        result.append({**k, 'tr': turkish})
    return result


KEYWORDS_FILES = (ROOT / 'data' / 'keywords.json', GLOSSARY_FILE, AI_FILE)
keywords_cache = {'stamp': None, 'body': b'', 'etag': ''}


def keywords_body():
    """/api/keywords gövdesi ve ETag'i. Üç kaynak dosya değişmedikçe yeniden hazırlanmaz."""
    stamp = []
    for f in KEYWORDS_FILES:
        try:
            stamp.append(f.stat().st_mtime_ns)
        except OSError:
            stamp.append(0)
    stamp = tuple(stamp)
    if stamp != keywords_cache['stamp']:
        body = json.dumps(keywords(), ensure_ascii=False).encode('utf-8')
        keywords_cache.update(stamp=stamp, body=body, etag='"' + hashlib.md5(body).hexdigest() + '"')
    return keywords_cache['body'], keywords_cache['etag']


FOLD = str.maketrans('çğıöşüâîû', 'cgiosuaiu')


def fold(text):
    """Büyük/küçük harf ve Türkçe karakter farkını yok sayar: 'Dondurma' -> 'dondurma', 'Işık' -> 'isik'."""
    return text.replace('İ', 'i').replace('I', 'i').lower().translate(FOLD)


def attach_turkish():
    """Her gem'e {cümle kalıbı: Türkçesi} ekler. Kart üzerindeki EN/TR anahtarı ve arama bunu kullanır.

    Kalıptaki sayılar {0}, {1} yer tutucusudur (textkey.py); istemci seviyeye göre kendi doldurur.
    Sıra translate() ile aynı: elle sözlük (yalnız sayısız satırlar), sonra DeepSeek. Google'a gidilmez.
    """
    glossary = read_json(GLOSSARY_FILE, {})
    done = ai_translations()
    for g in gems.values():
        found = {}
        for effect in g['effects']:
            texts = [effect['description']] if effect['description'] else []
            for part in effect['sets']:
                texts += [line for rows in part['lines'].values() for line in rows]
            texts += effect['quality']
            for text in texts:
                template = textkey.split(text)[0]
                turkish = (glossary.get(text) if template == text else None) or done.get(template)
                if turkish:
                    found[template] = turkish
        g['tr'] = found


attach_turkish()


def build_corpus():
    """Gem başına (ad, etiketler, bütün metin) — hepsi katlanmış; Türkçe çeviriler hazırsa onlar da dahil."""
    done = ai_translations()
    corpus = {}
    for g in gems.values():
        tags = ' '.join(g['tags'] + [done.get(tag, '') for tag in g['tags']])
        parts = [g['name'], tags, *g['tr'].values()]
        for effect in g['effects']:
            if effect['description']:
                parts.append(effect['description'])
            for part in effect['sets']:
                # Satır kalıpları seviyeye göre değişmez, ilk seviye yeter.
                parts += next(iter(part['lines'].values()), [])
            parts += effect['quality']
        corpus[g['id']] = (fold(g['name']), fold(tags), fold(' '.join(parts)))
    return corpus


corpus = build_corpus()
# Türkçe sözcük kökü -> metinde geçen İngilizce oyun terimleri (esanlamlilar.json).
SYNONYMS = {fold(k): [fold(v) for v in values]
            for k, values in read_json(ROOT / 'esanlamlilar.json', {}).items() if not k.startswith('_')}


def alternatives(term):
    """Sorgu sözcüğü ve ona karşılık gelen oyun terimleri."""
    found = [term]
    for stem, values in SYNONYMS.items():
        if term.startswith(stem):
            found += values
    return found


def find(query):
    """Sorguyu (boşlukla ayrılmış her sözcük) ad, etiket, açıklama ve stat satırlarında arar; en alakalı önce."""
    terms = fold(query).split()
    if not terms:
        return []
    options = [alternatives(term) for term in terms]
    ranked = []
    for gem_id, (name, tags, text) in corpus.items():
        if not all(any(alt in text for alt in alts) for alts in options):
            continue
        rank = 0 if name.startswith(terms[0]) else 1 if all(term in name for term in terms) \
            else 2 if all(term in tags for term in terms) else 3
        ranked.append((rank, name, gem_id))
    return [gem_id for _, _, gem_id in sorted(ranked)]


# Skill için support uygunluğu (fit.py): oyunun önerisi ve benzer skill'lerin önerileri. Yüzdeler /api/gem'de tembel hesaplanır.
FIT = fit.Fit(gems)

# Paylaşılan ağaç linklerinin önizlemesi için (treecode.py).
TREE = read_json(ROOT / 'data' / 'tree.json', {})
GEM_IDS = sorted(gems)  # build kodundaki skill/support sırası; imzası kodda taşınır
GEM_NAMES = {i: g['name'] for i, g in gems.items()}

# Sözlük: oyun terimleri + temel kavramlar + hangi gem'lerde geçtikleri (glossary.py).
GLOSSARY = glossary.build(keywords(), read_json(ROOT / 'web' / 'terimler.json', []), gems)
TERMS = GLOSSARY['terms']
TERM_BY_SLUG = {t['slug']: t for t in TERMS}

# Rehber (/rehber): guide/*.md sayfaları ve sürüm notları (guide.py). Görselleri guide/img/ altından sunulur.
GUIDE = guide.Guide()
for _png in sorted((ROOT / 'guide' / 'img').glob('*.webp')) if (ROOT / 'guide' / 'img').is_dir() else []:
    if guide.IMAGE_NAME.fullmatch(_png.name):
        STATIC[f'/rehber/img/{_png.name}'] = (f'guide/img/{_png.name}', 'image/webp')
# Listeye İngilizce ham metin konmaz (yük küçük kalsın); terim açılınca /api/term ile gelir.
TERMS_BODY = json.dumps([{k: v for k, v in t.items() if k != 'text'} for t in TERMS],
                        ensure_ascii=False, separators=(',', ':')).encode('utf-8')
TERMS_ETAG = '"' + hashlib.md5(TERMS_BODY).hexdigest() + '"'

HOME_TITLE = 'Exilepedia · Path of Exile 2 Türkçe Gem, Ağaç ve Build Rehberi'
PAGES = {
    '/': (HOME_TITLE, "Path of Exile 2 için Türkçe rehber: gem ve support'lar, skill videoları, pasif ağaç, "
                      f"skiller ve Path of Building içe aktarmalı build planlama, {len(TERMS)} terimlik sözlük."),
    '/gemler': ('Gemler · Exilepedia', "Path of Exile 2 skill ve support gem'lerin tamamı: filtrele, ara, seviye değerlerine bak."),
    '/agac': ('Pasif Ağaç · Exilepedia', 'Path of Exile 2 pasif ağacı: build planla, stat toplamını gör, kaydet ve paylaş.'),
    '/sinerji': ('Skill Sinerjisi · Exilepedia', "Path of Exile 2 skill sinerjisi: hangi skill dondurur, yakar ya da charge kazandırır, hangisi bunu kullanır. Birbirini tamamlayan skill'ler."),
    '/kurulum': ('Gem Kurulumu · Exilepedia', "Path of Exile 2 gem kurulumu planlayıcı: skill ve support seç, Spirit toplamını ve boşa giden support uyarılarını gör, bağlantıyla paylaş."),
    '/build': ('Build Planı · Exilepedia', "Path of Exile 2 build planlayıcı: sınıfını seç, seviye aralıklarına böl, her adımda skill ve support'larını planla."),
    '/sozluk': ('Sözlük · Exilepedia', f'Path of Exile 2 sözlüğü: {len(TERMS)} oyun teriminin Türkçe anlatımı, '
                                    'hangi gem\'lerde geçtikleri ve ilişkili terimler.'),
}
NAV_LINKS = ('<p><a href="/">Ana sayfa</a> · <a href="/gemler">Gemler</a> · <a href="/agac">Pasif ağaç</a> · <a href="/kurulum">Gem kurulumu</a> · <a href="/build">Build planı</a> · <a href="/sinerji">Skill sinerjisi</a> · '
             '<a href="/sozluk">Sözlük</a> · <a href="/rehber">Rehber</a></p>')
template = {'mtime': None, 'text': ''}


def page_template():
    """web/index.html; <!--head--> ve <!--seo--> yerleri sayfaya göre doldurulur."""
    path = ROOT / 'web' / 'index.html'
    mtime = path.stat().st_mtime_ns
    if mtime != template['mtime']:
        template.update(mtime=mtime, text=path.read_text(encoding='utf-8'))
    return template['text']


def render_page(base, path, title, description, seo, image=None, noindex=False):
    """Arama motorlarının ve paylaşım önizlemelerinin okuduğu başlık, açıklama, canonical ve içerik."""
    e = html.escape
    url = base + path
    tags = [
        f'<title>{e(title)}</title>',
        f'<meta name="description" content="{e(description)}">',
        f'<link rel="canonical" href="{e(url)}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Exilepedia">',
        '<meta property="og:locale" content="tr_TR">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(description)}">',
        f'<meta property="og:url" content="{e(url)}">',
    ]
    if image:
        tags.append(f'<meta property="og:image" content="{e(image)}">')
    if noindex:
        tags.append('<meta name="robots" content="noindex">')
    version = f'<a href="/rehber/surumler">Sürüm {html.escape(GUIDE.version)}</a>' if 'GUIDE' in globals() else ''
    return page_template().replace('<!--head-->', '\n'.join(tags)).replace('<!--seo-->', seo).replace('<!--surum-->', version)


def short(text, limit=155):
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rsplit(' ', 1)[0] + '…'


def turkish_of(gem, text):
    template_, numbers = textkey.split(text)
    found = gem['tr'].get(template_)
    return textkey.fill(found, numbers) if found else ''


def simple_seo(title, description):
    e = html.escape
    return f'<article id="seo" class="seo"><h1>{e(title)}</h1><p>{e(description)}</p>{NAV_LINKS}</article>'


def gem_page(gem, base):
    """(başlık, açıklama, içerik, görsel) — uygulama JS ile çizse de arama motoru bu metni okur."""
    e = html.escape
    kind = 'Support Gem' if gem['support'] else 'Skill Gem'
    effect = gem['effects'][0]
    description = effect['description'] or ''
    description_tr = turkish_of(gem, description) if description else ''
    lines = next(iter(effect['sets'][0]['lines'].values()), []) if effect['sets'] else []
    related_ids = (gem.get('skills') if gem['support'] else gem.get('supports')) or []
    related = [gems[i] for i in related_ids[:40]]
    tier = ' · Tier ' + str(gem['tier']) if gem.get('tier') else ''
    parts = ['<article id="seo" class="seo"><h1>' + e(gem['name']) + '</h1>', f'<p class="sub">{kind}{tier}</p>']
    if gem['tags']:
        parts.append(f'<p>{e(" · ".join(gem["tags"]))}</p>')
    if description:
        parts.append(f'<p lang="en">{e(description)}</p>')
    if description_tr:
        parts.append(f'<p lang="tr">{e(description_tr)}</p>')
    if lines:
        parts.append('<ul>' + ''.join(f'<li lang="en">{e(line)}</li>' for line in lines) + '</ul>')
        turkish = [turkish_of(gem, line) for line in lines]
        if all(turkish):
            parts.append('<ul>' + ''.join(f'<li lang="tr">{e(line)}</li>' for line in turkish) + '</ul>')
    if related:
        heading = "Takılabildiği skill'ler" if gem['support'] else "Uyumlu support'lar"
        links = ''.join('<li><a href="/gem/' + r['slug'] + '">' + e(r['name']) + '</a></li>' for r in related)
        parts.append('<h2>' + heading + '</h2><ul>' + links + '</ul>')
    parts += [NAV_LINKS, '</article>']
    summary = short(gem['name'] + ' (' + kind + '). ' + (description_tr or description or ', '.join(gem['tags'])))
    icon = gem.get('icon') or ''
    image = base + icon if icon.startswith('/') else icon or None
    return gem['name'] + ' · Exilepedia', summary, ''.join(parts), image


def term_page(term, base):
    """(başlık, açıklama, içerik) — sözlük girdisi için arama motorunun okuyacağı sayfa."""
    e = html.escape
    parts = ['<article id="seo" class="seo"><h1>' + e(term['term']) + '</h1>',
             '<p class="sub">' + e(term['group']) + '</p>']
    if term['tr']:
        parts.append('<p lang="tr">' + e(term['tr']).replace('\n', '<br>') + '</p>')
    if term['text']:
        parts.append('<p lang="en">' + e(term['text']).replace('\n', '<br>') + '</p>')
    related = [TERM_BY_SLUG[s] for s in term['related']]
    if related:
        parts.append('<h2>İlişkili terimler</h2><ul>' + ''.join(
            '<li><a href="/sozluk/' + r['slug'] + '">' + e(r['term']) + '</a></li>' for r in related) + '</ul>')
    used = GLOSSARY['usage'].get(term['slug'], [])[:20]
    if used:
        parts.append('<h2>Bu terimi kullanan gem\'ler</h2><ul>' + ''.join(
            '<li><a href="/gem/' + gems[i]['slug'] + '">' + e(gems[i]['name']) + '</a></li>' for i in used) + '</ul>')
    parts += [NAV_LINKS, '</article>']
    title = term['term'] + ' nedir? · Exilepedia Sözlük'
    return title, short(term['short'] or term['tr'] or term['text']), ''.join(parts)


def sitemap(base):
    try:
        day = datetime.date.fromtimestamp((ROOT / 'data' / 'gems.json').stat().st_mtime).isoformat()
    except OSError:
        day = datetime.date.today().isoformat()
    paths = (list(PAGES) + ['/gem/' + g['slug'] for g in sorted(gems.values(), key=lambda g: g['slug'])]
             + ['/sozluk/' + t['slug'] for t in sorted(TERMS, key=lambda t: t['slug'])] + GUIDE.paths())
    rows = ''.join(f'<url><loc>{html.escape(base + p)}</loc><lastmod>{day}</lastmod></url>' for p in paths)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + rows + '</urlset>')


COMPRESSIBLE = ('text/', 'application/json', 'application/xml', 'image/svg')
zipped = {}  # etag -> gzip'lenmiş gövde (statik dosyalar her istekte yeniden sıkıştırılmasın)


def gzipped(body, etag):
    if etag and etag in zipped:
        return zipped[etag]
    packed = gzip.compress(body, 6)
    if etag:
        zipped[etag] = packed
    return packed


# ---- DPS tahmini: ayrı süreçteki Path of Building motoru (tools/dps_engine.py). Motor yoksa özellik sitede görünmez.
DPS_ADDRESS = os.environ.get('POEGEMS_DPS') or '127.0.0.1:8766'
DPS_MAX_REQUEST = 32 * 1024
DPS_SLOTS = threading.BoundedSemaphore(3)      # motor istekleri sırayla işler; bekleyen sayısı sınırlı
DPS_CACHE = {}                                 # istek metni -> sonuç (en çok 200)
DPS_SEEN = [False]                             # motor en az bir kez yanıt verdi mi (hesap sürerken ping bekler)


def dps_ask(line, timeout):
    if ':' in DPS_ADDRESS:
        host, port = DPS_ADDRESS.rsplit(':', 1)
        family, address = socket.AF_INET, (host, int(port))
    else:
        family, address = socket.AF_UNIX, DPS_ADDRESS
    with socket.socket(family, socket.SOCK_STREAM) as conn:
        conn.settimeout(5)                     # bağlanamamak (motor yok) yanıt beklemekten ayrı: Windows'ta kapalı port da bekletir
        try:
            conn.connect(address)
        except socket.timeout as error:
            raise ConnectionError('motor yok') from error
        conn.settimeout(timeout)
        conn.sendall(line.encode('utf-8') + b'\n')
        with conn.makefile('rb') as reply:
            return json.loads(reply.readline())


def dps_ready():
    try:
        DPS_SEEN[0] = bool(dps_ask('{"ping":1}', 2).get('ok'))
    except socket.timeout:
        pass                                   # motor meşgul: son bilinen durum
    except (OSError, ValueError):
        DPS_SEEN[0] = False
    return DPS_SEEN[0]


def dps(line):
    if line in DPS_CACHE:
        return 200, DPS_CACHE[line]
    if not DPS_SLOTS.acquire(blocking=False):
        return 503, {'error': 'meşgul, birazdan yeniden dene'}
    try:
        reply = dps_ask(line, 40)
    except (OSError, ValueError):
        return 503, {'error': 'DPS motoru şu an yanıt vermiyor'}
    finally:
        DPS_SLOTS.release()
    if not reply.get('ok'):
        return 400, {'error': reply.get('error', 'hesaplanamadı')}
    if len(DPS_CACHE) >= 200:
        DPS_CACHE.pop(next(iter(DPS_CACHE)), None)
    DPS_CACHE[line] = reply['result']
    return 200, reply['result']


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind='application/json', etag=None):
        """etag verilirse tarayıcı dosyayı yeniden indirmeden 304 ile doğrulayabilir."""
        if etag and self.headers.get('If-None-Match') == etag:
            self.send_response(304)
            self.send_header('ETag', etag)
            self.send_header('Cache-Control', self.cache_policy(kind, etag))
            self.end_headers()
            return
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', kind if kind.startswith('image/') else f'{kind}; charset=utf-8')
        if len(body) > 1024 and kind.startswith(COMPRESSIBLE) and 'gzip' in self.headers.get('Accept-Encoding', ''):
            body = gzipped(body, etag)
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Vary', 'Accept-Encoding')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', self.cache_policy(kind, etag))
        if etag:
            self.send_header('ETag', etag)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def video(self, name):
        """data/videos altındaki WebM, parça parça (Range) sunulur: Safari/iPhone bunu şart koşar.
        Üretimde nginx bu işi yapar (/video/); bu yol yerel çalışma ve yedek içindir."""
        if not VIDEO_NAME.fullmatch(name):
            return self.send(404, {'error': 'yok'})
        file = VIDEO_DIR / name
        try:
            size = file.stat().st_size
        except OSError:
            return self.send(404, {'error': 'yok'})
        start, end, status = 0, size - 1, 200
        wanted = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
        if wanted and (wanted.group(1) or wanted.group(2)):
            if wanted.group(1):
                start = int(wanted.group(1))
                end = min(int(wanted.group(2)), size - 1) if wanted.group(2) else size - 1
            else:  # "son N bayt"
                start, end = max(0, size - int(wanted.group(2))), size - 1
            if start > end or start >= size:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header('Content-Type', 'video/webm')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Cache-Control', 'public, max-age=31536000, immutable')
        if status == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        if self.command == 'HEAD':
            return
        try:
            with file.open('rb') as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass  # oynatıcı aramak ya da kapatmak için bağlantıyı kesti

    def base_url(self):
        """Sayfa adreslerinin kökü; canonical ve sitemap için. POEGEMS_BASE_URL verilirse o kullanılır."""
        configured = os.environ.get('POEGEMS_BASE_URL', '').rstrip('/')
        if configured:
            return configured
        proto = self.headers.get('X-Forwarded-Proto', 'http')
        return f"{proto if proto in ('http', 'https') else 'http'}://{self.headers.get('Host')}"

    def text(self, body, kind):
        data = body.encode('utf-8')
        return self.send(200, data, kind, '"' + hashlib.md5(data).hexdigest() + '"')

    def page(self, path, query=None):
        """index.html'i sayfaya özel başlık, açıklama ve içerikle gönderir; gem yoksa 404."""
        base, status, image, noindex = self.base_url(), 200, None, False
        if path == '/rehber' or path.startswith('/rehber/'):
            slug = path[len('/rehber/'):] if path != '/rehber' else ''
            data = GUIDE.page(slug) if slug != 'index' else None
            if data:
                title = 'Rehber · Exilepedia' if data['slug'] == 'index' else f'{data["title"]} · Rehber · Exilepedia'
                description = data['summary']
                seo = (f'<article id="seo" class="seo"><h1>{html.escape(data["title"])}</h1>' + data['html'] + NAV_LINKS + '</article>')
            else:
                status, noindex = 404, True
                title, description = 'Rehber sayfası bulunamadı · Exilepedia', 'Bu adreste bir rehber sayfası yok.'
                seo = simple_seo(title, description)
        elif path in PAGES:
            title, description = PAGES[path]
            shared = treecode.summary(query['b'][0][:3000], TREE, GEM_IDS, GEM_NAMES) if path == '/agac' and query and query.get('b') and TREE else None
            if shared:
                # Paylaşılan build bir kullanıcı içeriğidir: önizleme başlığı olur, arama motoruna kapalıdır.
                title, description = shared
                noindex = True
            if path == '/kurulum' and query and query.get('k'):
                noindex = True  # paylaşılan kurulum kullanıcı içeriğidir
            seo = simple_seo(title, description)
        elif path.startswith('/sozluk/'):
            term = TERM_BY_SLUG.get(path[len('/sozluk/'):])
            if term:
                title, description, seo = term_page(term, base)
            else:
                status, noindex = 404, True
                title, description = 'Terim bulunamadı · Exilepedia', 'Bu adreste bir sözlük terimi yok.'
                seo = simple_seo(title, description)
        else:
            gem = gems.get(SLUGS.get(path[len('/gem/'):]))
            if gem:
                title, description, seo, image = gem_page(gem, base)
            else:
                status, noindex = 404, True
                title, description = 'Gem bulunamadı · Exilepedia', 'Bu adreste bir gem yok.'
                seo = simple_seo(title, description)
        data = render_page(base, path, title, description, seo, image, noindex).encode('utf-8')
        return self.send(status, data, 'text/html', '"' + hashlib.md5(data).hexdigest() + '"' if status == 200 else None)

    @staticmethod
    def cache_policy(kind, etag):
        if not etag:
            return 'no-store'
        # Oyun görselleri yalnızca veri güncellenince değişir; geri kalanı her seferinde doğrulanır.
        if PUBLIC and kind == 'image/webp':
            return 'public, max-age=86400'
        return 'no-cache'

    def do_GET(self):
        # Başka bir sitenin DNS hilesiyle bu sunucuya erişmesini engeller.
        if self.headers.get('Host') not in ALLOWED_HOSTS:
            return self.send(403, {'error': 'host'})
        url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url.query)
        path = url.path if url.path == '/' else url.path.rstrip('/')
        if path in PAGES or path.startswith('/gem/') or path.startswith('/sozluk/') or path == '/rehber' or (path.startswith('/rehber/') and not path.startswith('/rehber/img/')):
            return self.page(path, query)
        if path.startswith('/video/'):
            return self.video(path[len('/video/'):])
        if path == '/api/rehber':
            slug = query.get('slug', [None])[0]
            if slug is None:
                return self.send(200, {'version': GUIDE.version, 'nav': GUIDE.nav()})
            data = GUIDE.page(slug)
            return self.send(200, data) if data else self.send(404, {'error': 'sayfa yok'})
        if path == '/api/terms':
            return self.send(200, TERMS_BODY, 'application/json', TERMS_ETAG)
        if path == '/api/term':
            term = TERM_BY_SLUG.get(query.get('slug', [''])[0])
            if not term:
                return self.send(404, {'error': 'terim yok'})
            return self.send(200, {'text': term['text'], 'gems': GLOSSARY['usage'][term['slug']]})
        if path == '/robots.txt':
            rules = ['User-agent: *', 'Disallow: /api/', '', 'Sitemap: ' + self.base_url() + '/sitemap.xml', '']
            return self.text('\n'.join(rules), 'text/plain')
        if path == '/sitemap.xml':
            return self.text(sitemap(self.base_url()), 'application/xml')
        if url.path in STATIC:
            file, kind = STATIC[url.path]
            try:
                stat = (ROOT / file).stat()
                etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
                # Değişmemişse dosyayı hiç okumadan 304 döner.
                body = b'' if self.headers.get('If-None-Match') == etag else (ROOT / file).read_bytes()
            except OSError:
                return self.send(404, {'error': 'dosya yok'})
            return self.send(200, body, kind, etag)
        if url.path == '/api/dps':
            return self.send(200, {'ok': dps_ready()})
        if url.path == '/api/classes':
            return self.send(200, [{'name': c['name'], 'asc': [{'id': a['id'], 'name': a['name']} for a in c.get('asc', [])]}
                                   for c in TREE.get('classes', [])])
        if url.path == '/api/index':
            return self.send(200, INDEX_BODY, 'application/json', INDEX_ETAG)
        if url.path == '/api/find':
            query = query.get('q', [''])[0].strip()
            if len(query) > 100:
                return self.send(400, {'error': 'sorgu çok uzun'})
            return self.send(200, find(query))
        if url.path == '/api/synergy':
            return self.send(200, {'states': synergy.STATES})
        if url.path == '/api/keywords':
            body, etag = keywords_body()
            return self.send(200, body, 'application/json', etag)
        if url.path == '/api/gem':
            gem = gems.get(query.get('id', [''])[0])
            if gem and not gem['support'] and FIT.ready and 'fit' not in gem:
                gem['fit'] = FIT.percent(gem['id'])
            return self.send(200, gem) if gem else self.send(404, {'error': 'bulunamadı'})
        if url.path == '/api/translate':
            text = query.get('q', [''])[0].strip()
            if not text or len(text) > 1500:
                return self.send(400, {'error': 'metin boş ya da çok uzun'})
            try:
                result, source = translate(text)
                return self.send(200, {'tr': result, 'source': source})
            except LookupError as e:
                return self.send(404, {'error': str(e)})
            except Exception as e:
                return self.send(502, {'error': str(e)})
        return self.send(404, {'error': 'yok'})

    def do_POST(self):
        if self.headers.get('Host') not in ALLOWED_HOSTS:
            return self.send(403, {'error': 'host'})
        if urllib.parse.urlparse(self.path).path != '/api/dps':
            return self.send(404, {'error': 'yok'})
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= DPS_MAX_REQUEST:
                raise ValueError
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict) or 'ping' in request:
                raise ValueError
        except ValueError:
            return self.send(400, {'error': 'geçersiz istek'})
        status, reply = dps(json.dumps(request, sort_keys=True, separators=(',', ':')))
        return self.send(status, reply)

    do_HEAD = do_GET

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    # Windows'ta SO_REUSEADDR aynı porta ikinci sunucunun bağlanmasına izin verir; Linux'ta ise
    # kapalı olunca yeniden başlatma TIME_WAIT yüzünden bir dakika kadar 'port dolu' hatası verir.
    allow_reuse_address = os.name != 'nt'


def main():
    if not gems:
        sys.exit('data/gems.json yok. Önce: .venv\\Scripts\\python tools\\build_data.py')
    address = f'http://127.0.0.1:{PORT}'
    try:
        server = Server(('127.0.0.1', PORT), Handler)
    except OSError:
        sys.exit(f'{PORT} portu dolu. Exilepedia zaten açıksa tarayıcıda {address} adresine git.')
    print(f'Exilepedia: {address}  ({len(gems)} gem). Kapatmak için bu pencereyi kapat.')
    if '--no-browser' not in sys.argv:
        webbrowser.open(address)
    server.serve_forever()


if __name__ == '__main__':
    main()
