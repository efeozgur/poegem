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
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import buildstore  # noqa: E402
import i18n  # noqa: E402
import relevance  # noqa: E402
import fit  # noqa: E402
import gearadvisor  # noqa: E402
import glossary  # noqa: E402
import guide  # noqa: E402
import goals  # noqa: E402
import pobclean  # noqa: E402
import synergy  # noqa: E402
import linerules  # noqa: E402
import slugs  # noqa: E402
import treecode  # noqa: E402
import triggers  # noqa: E402
import bench  # noqa: E402
import decoder  # noqa: E402
import explore  # noqa: E402
import keystones
import lab
import levelgear
import levelskill
import boss
import simple
import combo
import scaling
import mechanics  # noqa: E402
import discovery  # noqa: E402
import weapongems  # noqa: E402
import workshop  # noqa: E402
import catalogfx  # noqa: E402
import sitesearch  # noqa: E402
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
    '/theme.css': ('web/theme.css', 'text/css'),
    '/ds.css': ('web/ds.css', 'text/css'),
    '/home.js': ('web/home.js', 'text/javascript'),
    '/simple.css': ('web/simple.css', 'text/css'),
    '/mybuilds.js': ('web/mybuilds.js', 'text/javascript'),
    '/terimler.json': ('web/terimler.json', 'application/json'),
    '/tree.js': ('web/tree.js', 'text/javascript'),
    '/skilleditor.js': ('web/skilleditor.js', 'text/javascript'),
    '/kurulum.js': ('web/kurulum.js', 'text/javascript'),
    '/synergy-data.js': ('web/synergy-data.js', 'text/javascript'),
    '/pob.js': ('web/pob.js', 'text/javascript'),
    '/minitree.js': ('web/minitree.js', 'text/javascript'),
    '/treesearch.js': ('web/treesearch.js', 'text/javascript'),
    '/buildsummary.js': ('web/buildsummary.js', 'text/javascript'),
    '/buildsaves.js': ('web/buildsaves.js', 'text/javascript'),
    '/synergy.js': ('web/synergy.js', 'text/javascript'),
    '/synergy-page.js': ('web/synergy-page.js', 'text/javascript'),
    '/build.js': ('web/build.js', 'text/javascript'),
    '/compare.js': ('web/compare.js', 'text/javascript'),
    '/catalog.js': ('web/catalog.js', 'text/javascript'),
    '/craft.js': ('web/craft.js', 'text/javascript'),
    '/news.js': ('web/news.js', 'text/javascript'),
    '/sitesearch.js': ('web/sitesearch.js', 'text/javascript'),
    '/crafttext.json': ('web/crafttext.json', 'application/json'),
    '/catalogsearch.js': ('web/catalogsearch.js', 'text/javascript'),
    '/compare-page.js': ('web/compare-page.js', 'text/javascript'),
    '/planner.js': ('web/planner.js', 'text/javascript'),
    '/antisyn.js': ('web/antisyn.js', 'text/javascript'),
    '/ninja.js': ('web/ninja.js', 'text/javascript'),
    '/classfit.js': ('web/classfit.js', 'text/javascript'),
    '/items.js': ('web/items.js', 'text/javascript'),
    '/guide.js': ('web/guide.js', 'text/javascript'),
    '/shared.js': ('web/shared.js', 'text/javascript'),
    '/i18n.js': ('web/i18n.js', 'text/javascript'),
    '/instill.js': ('web/instill.js', 'text/javascript'),
    '/workshop.js': ('web/workshop.js', 'text/javascript'),
    '/triggers.js': ('web/triggers.js', 'text/javascript'),
    '/combo.js': ('web/combo.js', 'text/javascript'),
    '/combo.css': ('web/combo.css', 'text/css'),
    '/explore.js': ('web/explore.js', 'text/javascript'),
    '/explore.css': ('web/explore.css', 'text/css'),
    '/mechanics.js': ('web/mechanics.js', 'text/javascript'),
    '/benchdata.js': ('web/benchdata.js', 'text/javascript'),
    '/termcard.js': ('web/termcard.js', 'text/javascript'),
    '/geardata.js': ('web/geardata.js', 'text/javascript'),
    '/gear.js': ('web/gear.js', 'text/javascript'),
    '/gear.css': ('web/gear.css', 'text/css'),
    '/levelgear.js': ('web/levelgear.js', 'text/javascript'),
    '/asclabels.js': ('web/asclabels.js', 'text/javascript'),
    '/levelskill.js': ('web/levelskill.js', 'text/javascript'),
    '/keystone.js': ('web/keystone.js', 'text/javascript'),
    '/keystone.css': ('web/keystone.css', 'text/css'),
    '/damage.js': ('web/damage.js', 'text/javascript'),
    '/damage.css': ('web/damage.css', 'text/css'),
    '/boss.js': ('web/boss.js', 'text/javascript'),
    '/boss.css': ('web/boss.css', 'text/css'),
    '/treepick.js': ('web/treepick.js', 'text/javascript'),
    '/benchtree.js': ('web/benchtree.js', 'text/javascript'),
    '/bench.js': ('web/bench.js', 'text/javascript'),
    '/decodedata.js': ('web/decodedata.js', 'text/javascript'),
    '/decoder.js': ('web/decoder.js', 'text/javascript'),
    '/decoder.css': ('web/decoder.css', 'text/css'),
    '/bench.css': ('web/bench.css', 'text/css'),
    '/weapondps.js': ('web/weapondps.js', 'text/javascript'),
    '/calculator.js': ('web/calculator.js', 'text/javascript'),
    '/calculator.css': ('web/calculator.css', 'text/css'),
    '/lab.js': ('web/lab.js', 'text/javascript'),
    '/lab.css': ('web/lab.css', 'text/css'),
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


# Tema: yazı tipleri (SIL OFL) ve kabartmalı süsler (tools/make_ornaments.py)
for path in (ROOT / 'web' / 'fonts').glob('*.woff2'):
    STATIC[f'/fonts/{path.name}'] = (f'web/fonts/{path.name}', 'font/woff2')
for path in (ROOT / 'web' / 'orn').glob('*.svg'):
    STATIC[f'/orn/{path.name}'] = (f'web/orn/{path.name}', 'image/svg+xml')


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
# Instilling duygu simgeleri (tools/build_anoints.py).
for _icon in sorted((ROOT / 'data' / 'icons' / 'emotions').glob('*.webp')) if (ROOT / 'data' / 'icons' / 'emotions').is_dir() else []:
    STATIC[f'/icons/emotions/{_icon.name}'] = (f'data/icons/emotions/{_icon.name}', 'image/webp')
# Ekipman resimleri (tools/build_item_art.py): yalnız eşlemede olup diskte bulunan dosyalar sunulur.
ITEM_ART = {'bases': {}, 'uniques': {}, 'levels': {}, 'classes': {}}
_art = read_json(ROOT / 'data' / 'item_art.json', {})
ITEM_ART['levels'] = _art.pop('levels', {})   # taban adı -> takmak için gereken seviye
ITEM_ART['classes'] = _art.pop('classes', {})  # taban adı -> eşya sınıfı
for _kind, _names in _art.items():
    for _name, _path in _names.items():
        if _kind in ITEM_ART and (ROOT / 'data' / 'icons' / 'items' / _path).is_file():
            _url = '/icons/items/' + urllib.parse.quote(_path)
            STATIC[_url] = (f'data/icons/items/{_path}', 'image/webp')
            ITEM_ART[_kind][_name] = _url
# Lineage gem'ler düşerek bulunur: kimden ve hangi seviyede (tools/build_lineage.py).
drops = read_json(ROOT / 'data' / 'lineage.json', {})
for gem in gems.values():
    if gem['support'] and 'Lineage' in gem['tags']:
        gem['drop'] = drops.get(gem['name']) or {'level': None, 'from': []}
# Son güncellemenin farkı (tools/patchdiff.py): oyun sürümü, yeni/değişen gem ve node'lar, PoB'da henüz olmayanlar.
CHANGES = read_json(ROOT / 'data' / 'changes.json', {})
for _id, _change in (CHANGES.get('gems') or {}).items():
    if _id in gems:
        gems[_id]['change'] = _change
# Karakterde yalnız bir skill'e takılabilen support'lar: Lineage olanlar ve kendisi Spirit rezerve edenler
# (Clarity, Vitality, Precision ...). Diğer support'lar birden çok skill'e takılabilir (0.3'ten beri).
for gem in gems.values():
    if gem['support'] and ('Lineage' in gem['tags'] or any(
            info.get('spiritReservationFlat') for effect in gem['effects'] for info in effect['info'].values())):
        gem['once'] = True
    # Eski veri ya da kategorisi olmayan support: addaki sürüm numarası atılınca kalan ad.
    if gem['support'] and not gem.get('family'):
        gem['family'] = [re.sub(r' (?:I{1,3}|IV|V)$', '', gem['name'])]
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
VIDEO_NAME = re.compile(r'[a-z0-9-]+\.webm|net-[a-z0-9-]+\.webp')
for base_id, info in read_json(ROOT / 'data' / 'videos.json', {}).items():
    for gem in gems.values():
        if gem['id'].split(':')[0] == base_id and (VIDEO_DIR / info['file']).exists():
            gem['video'] = {'url': '/video/' + info['file'], 'size': info['size']}
for base_id, name in read_json(ROOT / 'data' / 'videoshd.json', {}).items():      # sahne için net hâli (tools/build_videos_hd.py)
    if (VIDEO_DIR / name).exists():
        for gem in gems.values():
            if gem['id'].split(':')[0] == base_id:
                gem['hd'] = '/video/' + name
                if (VIDEO_DIR / name.replace('.webm', '.webp')).exists():
                    gem['hdPoster'] = '/video/' + name.replace('.webm', '.webp')
# Support'ların hedefleri (goals.py): kurulum sayfasında "Yakma", "Dondurma" gibi hedefe göre öneri için.
for gem in gems.values():
    if gem['support']:
        gem['goals'] = goals.tag(gem)
        gem['kinds'] = goals.kinds(gem)
# Skill sinerjisi (synergy.py): kim hangi durumu yaratır, kim kullanır. Kanıt satırları /api/gem ile, özeti /api/index ile gider.
synergy.attach(gems)
WORKSHOP = {**workshop.build(gems), 'items': workshop.items(read_json(ROOT / 'data' / 'uniques.json', []), ITEM_ART, gems,
                                                        read_json(ROOT / 'data' / 'catalog.json', {}).get('bases', []))}
index = [{**{k: g.get(k) for k in ('id', 'slug', 'name', 'type', 'support', 'icon', 'tags', 'tier', 'req', 'weapon', 'drop', 'once', 'family', 'color')},
          'video': 'video' in g,  # listede ▶ işareti ve "Videolu" süzgeci için
          **({'goals': g['goals']} if g.get('goals') else {}),
          **({'kinds': g['kinds']} if g.get('kinds') else {}),
          **({'gives': {k: v[0] for k, v in g['gives'].items()}} if g.get('gives') else {}),
          **({'uses': {k: v[0] for k, v in g['uses'].items()}} if g.get('uses') else {}),
          **({'spare': g['spare']} if g.get('spare') else {}),
          **({'blocks': list(g['blocks'])} if g.get('blocks') else {}),
          **({'patch': 'new' if g['change'].get('fresh') else (g['change'].get('dir') or 'changed')} if g.get('change') else {}),
          **({'critUse': True} if g.get('critUse') else {}),
          **({'trigger': g['trigger']} if g.get('trigger') else {})}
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


ANOINT_FILE = ROOT / 'data' / 'anoints.json'
anoint_cache = {'stamp': None, 'body': b'', 'etag': ''}


trigger_cache = {}  # dil -> (damga, gövde, etag)


def triggers_body(lang, tag=None):
    """/api/triggers: kendiliğinden çalışanlar ve adı geçenlerin açıklaması (triggers.py). Çeviri dosyaları değişince yeniden hazırlanır."""
    stamp = []
    for f in (CATALOG_FILE, GLOSSARY_FILE, AI_FILE):
        try:
            stamp.append(f.stat().st_mtime_ns)
        except OSError:
            stamp.append(0)
    cached = trigger_cache.get((lang, tag))
    if not cached or cached[0] != stamp:
        glossary, done = read_json(GLOSSARY_FILE, {}), ai_translations()

        def turkish(text):
            template, numbers = textkey.split(text)
            return glossary.get(text) or (textkey.fill(done[template], numbers) if template in done else text)

        english = lang == 'en'
        terms = [{**k, 'tr': None} for k in keywords()] if english else keywords()
        catalog = read_json(CATALOG_FILE, {})
        needs = {b['name']: b['req'].get('level', 0) for b in catalog.get('bases', [])}    # seviye: Eşyalar sayfasındaki gibi tabandan
        uniques = [{**u, 'level': u['level'] or needs.get(u['base'], 0)} for u in catalog.get('uniques', [])]
        data = triggers.data(gems, uniques, TREE, terms, ITEM_ART,
                             (lambda text: text) if english else turkish, read_json(ROOT / 'web' / 'terimler.json', []), lang, tag, catalog.get('bases', []))
        body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        cached = trigger_cache[(lang, tag)] = (stamp, body, '"' + hashlib.sha1(body).hexdigest()[:16] + '"')
    return cached[1], cached[2]


def anoints_body():
    """/api/anoints: tarifler + her stat satırının hazır Türkçesi ('tr' dizisi, yoksa boş metin). Kaynak dosyalar değişince yeniden hazırlanır."""
    stamp = []
    for f in (ANOINT_FILE, GLOSSARY_FILE, AI_FILE):
        try:
            stamp.append(f.stat().st_mtime_ns)
        except OSError:
            stamp.append(0)
    stamp = tuple(stamp)
    if stamp != anoint_cache['stamp']:
        data = read_json(ANOINT_FILE, None)
        if data is None:
            return None, None
        glossary, done = read_json(GLOSSARY_FILE, {}), ai_translations()
        for n in data['notables']:
            rows = []
            for line in n['stats']:
                template, numbers = textkey.split(line)
                rows.append((glossary.get(line) if template == line else None) or (textkey.fill(done[template], numbers) if template in done else ''))
            n['tr'] = rows
        body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        anoint_cache.update(stamp=stamp, body=body, etag='"' + hashlib.md5(body).hexdigest() + '"')
    return anoint_cache['body'], anoint_cache['etag']


support_cache = {}


def supports_body(lang):
    """/api/supports?lang=: her support'un oyundaki metni, sayfanın dilinde: {id: [açıklama, satırlar]}. Çevirisi olmayan cümle İngilizce kalır."""
    if lang not in support_cache:
        def say(text, ready):
            template, numbers = textkey.split(text)
            return textkey.fill(ready[template], numbers) if lang == 'tr' and template in ready else text
        out = {}
        for g in gems.values():
            if g['support']:
                lines = [line for e in g['effects'] for part in e['sets'] for line in next(iter(part['lines'].values()), [])]
                text = next((e['description'] for e in g['effects'] if e['description']), '')
                out[g['id']] = [say(text, g['tr']) if text else '', [say(line, g['tr']) for line in dict.fromkeys(lines)]]
        body = json.dumps(out, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        support_cache[lang] = body, '"' + hashlib.md5(body).hexdigest() + '"'
    return support_cache[lang]


tree_search_cache = {'stamp': None, 'body': b'', 'etag': ''}


def tree_search_body():
    """/api/tree-search: pasif ağaç araması için {stat satırı: hazır Türkçesi} ve Türkçe kök -> oyun terimi tablosu."""
    tree_file = ROOT / 'data' / 'tree.json'
    stamp = []
    for f in (tree_file, GLOSSARY_FILE, AI_FILE):
        try:
            stamp.append(f.stat().st_mtime_ns)
        except OSError:
            stamp.append(0)
    stamp = tuple(stamp)
    if stamp != tree_search_cache['stamp']:
        data = read_json(tree_file, None)
        if data is None:
            return None, None
        glossary, done = read_json(GLOSSARY_FILE, {}), ai_translations()
        lines = {}

        def walk(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    if key == 's' and isinstance(child, list):
                        for line in child:
                            template, numbers = textkey.split(line)
                            turkish = glossary.get(line) or (textkey.fill(done[template], numbers) if template in done else '')
                            if turkish:
                                lines[line] = turkish
                    else:
                        walk(child)
            elif isinstance(value, list):
                for child in value:
                    walk(child)

        walk(data)
        synonyms = {k: v for k, v in read_json(ROOT / 'esanlamlilar.json', {}).items() if not k.startswith('_')}
        body = json.dumps({'lines': lines, 'synonyms': synonyms}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        tree_search_cache.update(stamp=stamp, body=body, etag='"' + hashlib.md5(body).hexdigest() + '"')
    return tree_search_cache['body'], tree_search_cache['etag']


CATALOG_FILE = ROOT / 'data' / 'catalog.json'
catalog_cache = {'stamp': None, 'body': b'', 'etag': ''}


def catalog_body():
    """/api/catalog: unique ve taban eşyalar + her mod satırının hazır Türkçesi ('tr', yoksa boş) ve resim adresi."""
    stamp = []
    for f in (CATALOG_FILE, GLOSSARY_FILE, AI_FILE, ROOT / 'data' / 'item_art.json'):
        try:
            stamp.append(f.stat().st_mtime_ns)
        except OSError:
            stamp.append(0)
    stamp = tuple(stamp)
    if stamp != catalog_cache['stamp']:
        data = read_json(CATALOG_FILE, None)
        if data is None:
            return None, None
        glossary, done = read_json(GLOSSARY_FILE, {}), ai_translations()
        art = read_json(ROOT / 'data' / 'item_art.json', {})
        by_name = {}
        for g in gems.values():
            by_name.setdefault(g['name'], g)
        tags_of = {name: g['tags'] for name, g in by_name.items()}

        def turkish(text):
            template, numbers = textkey.split(text)
            return glossary.get(text) or (textkey.fill(done[template], numbers) if template in done else '')

        def granted(name):      # eşyanın verdiği skill: ne yaptığı karta yazılır
            g = by_name.get(name)
            text = g['effects'][0]['description'] if g and g['effects'] else ''
            return {'name': name, 'slug': g['slug'], 'en': text, 'tr': turkish(text)} if text else None

        needs = {b['name']: b['req'] for b in data['bases']}      # unique'in seviye ve nitelik şartı tabanından gelir
        for kind in ('uniques', 'bases'):
            for item in data[kind]:
                if kind == 'uniques':
                    item['req'] = linerules.required(needs.get(item['base'], {}), item['lines'])
                    item['level'] = item['level'] or item['req'].get('level', 0)
                picture = art.get(kind, {}).get(item['name']) or (art.get('bases', {}).get(item['base']) if kind == 'uniques' else None)
                item['img'] = '/icons/items/' + picture if picture else ''
                item.setdefault('level', item.get('req', {}).get('level') or art.get('levels', {}).get(item['name'], 0))
                if kind == 'uniques' and not item['level']:
                    item['level'] = art.get('levels', {}).get(item['base'], 0)
                rows = []
                for line in item['lines']:
                    template, numbers = textkey.split(line)
                    rows.append(glossary.get(line) or (textkey.fill(done[template], numbers) if template in done else ''))
                item['tr'] = rows
                item['fx'] = catalogfx.classify(item['lines'], tags_of)
                item['skills'] = [s for s in map(granted, catalogfx.skill_names(item['lines'])) if s]
                item['notes'] = [catalogfx.NOTES[line] for line in item['lines'] if line in catalogfx.NOTES]
        body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        catalog_cache.update(stamp=stamp, body=body, etag='"' + hashlib.md5(body).hexdigest() + '"')
    return catalog_cache['body'], catalog_cache['etag']


CRAFT_FILE = ROOT / 'data' / 'craft.json'
craft_cache = {'stamp': None, 'body': b'', 'etag': ''}
for _icon in (ROOT / 'data' / 'icons' / 'craft').glob('*.webp'):
    STATIC[f'/icons/craft/{_icon.name}'] = (f'data/icons/craft/{_icon.name}', 'image/webp')


def craft_body():
    """/api/craft: craft eşyaları ve desecrated mod'lar; her satırın hazır Türkçesi ('tr', yoksa boş)."""
    stamp = []
    for f in (CRAFT_FILE, GLOSSARY_FILE, AI_FILE):
        try:
            stamp.append(f.stat().st_mtime_ns)
        except OSError:
            stamp.append(0)
    stamp = tuple(stamp)
    if stamp != craft_cache['stamp']:
        data = read_json(CRAFT_FILE, None)
        if data is None:
            return None, None
        glossary, done = read_json(GLOSSARY_FILE, {}), ai_translations()

        def turkish(lines):
            rows = []
            for line in lines:
                template, numbers = textkey.split(line)
                rows.append(glossary.get(line) or (textkey.fill(done[template], numbers) if template in done else ''))
            return rows

        for item in data['items']:
            item['tr'] = turkish(item['text'])
            for detail in item['details']:
                detail['tr'] = turkish(detail['lines'])
        for mod in data['desecrated']:
            mod['tr'] = turkish(mod['lines'])
        body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        craft_cache.update(stamp=stamp, body=body, etag='"' + hashlib.md5(body).hexdigest() + '"')
    return craft_cache['body'], craft_cache['etag']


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
            # Patch farkındaki eski/yeni satırlar da çevrilsin ("Önce / Şimdi" bölümü).
            for change in (g.get('change') or {}).get('c', []):
                for side in ('old', 'new'):
                    value = change.get(side)
                    if isinstance(value, str):
                        texts.append(value)
                    elif isinstance(value, list):
                        texts += [x for x in value if isinstance(x, str)]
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
WORKSHOP['asc'] = workshop.ascendancy_skills(TREE, gems)
WORKSHOP['nodes'] = workshop.ascendancy_nodes(TREE)
GEM_IDS = sorted(gems)  # build kodundaki skill/support sırası; imzası kodda taşınır
GEM_NAMES = {i: g['name'] for i, g in gems.items()}
ASC_NAMES = {a['id']: a['name'] for c in TREE.get('classes', []) for a in c.get('asc', [])}

# Sözlük: oyun terimleri + temel kavramlar + hangi gem'lerde geçtikleri (glossary.py).
GLOSSARY = glossary.build(keywords(), read_json(ROOT / 'web' / 'terimler.json', []), gems)
TERMS = GLOSSARY['terms']
TERM_BY_SLUG = {t['slug']: t for t in TERMS}

# Rehber (/rehber): guide/*.md sayfaları ve sürüm notları (guide.py). Görselleri guide/img/ altından sunulur.
GUIDE = guide.Guide()
_EN_GUIDE = ROOT / 'guide' / 'en'
GUIDE_BY_LANG = {'tr': GUIDE, 'en': guide.Guide(_EN_GUIDE, 'en') if (_EN_GUIDE / 'surumler.json').exists() else GUIDE}   # guide/en: İngilizce rehber
# Ana sayfadaki site geneli arama (sitesearch.py, /api/search): kayıtlar açılışta bir kez kurulur.
SEARCH = sitesearch.build(gems, read_json(ROOT / 'data' / 'catalog.json', {}), read_json(ROOT / 'data' / 'items.json', {}).get('slots', {}),
                          TREE.get('nodes', {}), ASC_NAMES, TERMS, read_json(ROOT / 'data' / 'craft.json', {}), GUIDE_BY_LANG,
                          ai_translations(), read_json(GLOSSARY_FILE, {}), fold, ITEM_ART)
# Mekanik Keşfi (/mekanik, mechanics.py): indeks açılışta bir kez kurulur.
_AI, _GLOSSARY = ai_translations(), read_json(GLOSSARY_FILE, {})


def mechanic_tr(line):
    template, numbers = textkey.split(line)
    return _GLOSSARY.get(line) or (textkey.fill(_AI[template], numbers) if template in _AI else '')


_CATALOG = read_json(ROOT / 'data' / 'catalog.json', {})
MECHANICS = mechanics.Index(gems, _CATALOG.get('uniques', []), TREE, read_json(ROOT / 'data' / 'changes.json', {}).get('game', ''), fold, ITEM_ART,
                            mechanic_tr, discovery.kinds(ITEM_ART['classes'], _CATALOG.get('bases', [])))
DISCOVERY = discovery.Discovery(MECHANICS, gems, _CATALOG, TREE, FIT, ITEM_ART)   # silahtan / tarzdan başlayan akış (POST /api/discover)
BENCH = bench.Bench(DISCOVERY, read_json(ROOT / 'data' / 'opens.json', {}), read_json(ROOT / 'data' / 'fitrules.json', {}))                                                     # Build Atölyesi (POST /api/bench)
EXPLORER = explore.Explorer(DISCOVERY, BENCH, fold, read_json(ROOT / 'data' / 'keywords.json', []), read_json(ROOT / 'data' / 'items.json', {}).get('slots', {}), read_json(ROOT / 'keystoneadlari.json', {}))      # Keşfet (/mekanik)
DECODER = decoder.Decoder(BENCH, decoder.TREE_VERSION)                              # Build Çözümleyici (POST /api/decode)


def mod_tr(line):
    """Aralıklı eşya satırının Türkçesi: "(41-45)%" aralığı tek sayı gibi çevrilir, sonra yerine konur (translate_all.py aynı kalıbı üretir)."""
    ready = mechanic_tr(line)
    if ready:
        return ready
    parts = re.findall(r'\(-?[\d.]+--?[\d.]+\)|\d+(?:\.\d+)?', line)
    template, numbers = textkey.split(re.sub(r'\(-?[\d.]+--?[\d.]+\)', '1', line))
    return textkey.fill(_AI[template], parts) if template in _AI and len(parts) == len(numbers) else ''


GEAR = gearadvisor.Advisor(BENCH, EXPLORER, read_json(ROOT / 'data' / 'items.json', {}), read_json(ROOT / 'data' / 'craft.json', {}), mod_tr,
                           lambda request: bench_body(json.dumps(request)), lambda request: DECODER.clean(request, mine=True))      # Atölyenin eşya danışmanı
LEVELS = levelgear.LevelGear(GEAR)          # yüksek seviyeli build'in eşyalarına senin seviyende benzeyenler
LEVELSKILL = levelskill.LevelSkill(GEAR)
STONES = keystones.Keystones(BENCH, GEAR, DECODER)          # Atölyenin Keystone danışmanı
DAMAGE = scaling.Scaling(BENCH, GEAR, STONES, DECODER, read_json(ROOT / 'data' / 'damage.json', {}))      # Atölyenin hasar danışmanı
BOSS = boss.Boss(DAMAGE, read_json(ROOT / 'data' / 'damage.json', {}).get('foes'))      # tek hedef (Rare / Boss) analizi: DAMAGE'ın üstünde bir okuyucu
SIMPLE = simple.Simple(BENCH, BOSS, gems, BENCH.d.tree, _CATALOG, ITEM_ART, GEAR)      # ana sayfanın iki sade cevabı: önce ne değişsin, nereden başlanır
LAB = lab.Lab(SIMPLE, LEVELSKILL)      # Deneme Alanı (/deneme): tek tek dene, ne değiştiğini gör
WEAPONGEMS = weapongems.WeaponGems(BOSS, gems, SIMPLE.text, read_json(ROOT / 'data' / 'damage.json', {}))      # Silah DPS Hesaplayıcı: seçilen skill ve support'larla
COMBO = combo.Finder(DISCOVERY, BENCH, TREE, read_json(ROOT / 'data' / 'items.json', {}).get('slots', {}), read_json(ROOT / 'data' / 'craft.json', {}), [{**b, 'img': ITEM_ART['bases'].get(b['name'], '')} for b in _CATALOG.get('bases', [])],
                     read_json(ROOT / 'data' / 'fitrules.json', {}), read_json(ROOT / 'data' / 'keywords.json', []))      # Kombo Keşfi (/kombo): aynı mekanik dizinin üstünde zincir araması
COMBO.ready.gear, COMBO.ready.damage = GEAR, DAMAGE            # hazırlık özeti atölyenin kendi danışmanlarına sorar
EXPLORER.stones = STONES                                    # Keşfet, Keystone ilişkilerini aynı yerden okur
discover_cache, bench_cache, decode_cache, explore_cache, combo_cache = {}, {}, {}, {}, {}
MAX_DISCOVER, MAX_BENCH, DISCOVER_KEEP, MAX_DECODE = 16 * 1024, 128 * 1024, 200, 256 * 1024

bench_lock, bench_turn = threading.Lock(), {}


def bench_body(raw):
    """POST /api/bench: build'in değerlendirmesi ya da ({op: 'item'}) tek eşyanın açıklaması. Hiçbir şey saklanmaz (yalnız bellekte önbellek)."""
    request = json.loads(raw)
    if not isinstance(request, dict):
        raise ValueError
    request = bench.nested(request)
    key = json.dumps(request, sort_keys=True)
    with bench_lock:
        turn = bench_turn.setdefault(key, [threading.Lock(), 0])      # aynı istek o an hesaplanıyorsa ikincisi onu bekler, yeniden hesaplamaz
        turn[1] += 1
    try:
        with turn[0]:
            return bench_answer(key, request)
    finally:
        with bench_lock:
            turn[1] -= 1
            if not turn[1]:
                bench_turn.pop(key, None)


def bench_answer(key, request):
    if key not in bench_cache:
        if len(bench_cache) >= DISCOVER_KEEP:
            bench_cache.clear()
        whole = DECODER.workshop if request.get('full') else BENCH.analyse          # içe aktarılmış build: alt skill'ler, verilen skill'ler ve jewel'lar çözümleyiciyle aynı biçimde okunur
        answer = {'item': BENCH.item, 'solve': BENCH.solve, **dict.fromkeys(('gear', 'rare', 'uniques', 'versus', 'gate', 'gates'), GEAR.handle), 'levelgear': LEVELS.handle, 'levelskill': LEVELSKILL.handle, **dict.fromkeys(keystones.OPS, STONES.handle), **dict.fromkeys(scaling.OPS, DAMAGE.handle), **dict.fromkeys(boss.OPS, BOSS.handle), **dict.fromkeys(simple.OPS, SIMPLE.handle), **dict.fromkeys(weapongems.OPS, WEAPONGEMS.handle), **dict.fromkeys(lab.OPS, LAB.handle)}.get(str(request.get('op')), whole)(request)
        bench_cache[key] = answer
        return answer
    return bench_cache[key]


def warm():
    """Açılışta arka planda: satır okuyucularının hafızası (linerules, Index.reads ...) örnek iki build'le doldurulur; yoksa yeniden başlatmadan sonra ilk sorular birkaç kat yavaştır.
    Aralardaki uyku, o sırada gelen gerçek istekler beklemesin diyedir."""
    for name, cls, gear in (('Molten Blast', 'Huntress', {'main': {'name': 'Twisted Empyrean'}}), ('Ice Nova', 'Witch', {'main': {'base': 'Attuned Wand'}})):
        skills = [{'gem': i, 'supports': (g.get('recommended') or [])[:3], 'role': 'main'} for i, g in gems.items() if g['name'] == name][:1]
        build = {'lang': 'tr', 'char': {'cls': cls, 'level': 80}, 'nodes': [], 'style': '', 'loadout': {**gear, 'items': []}, 'skills': skills}
        for ask in ({}, *({'op': op, 'slot': slot} for op in ('uniques', 'rare') for slot in ('main', 'helmet', 'body', 'gloves', 'boots', 'belt', 'amulet', 'ring1')), {'op': 'boss'}, {'op': 'bossgear', 'scene': 'boss', 'slot': 'gloves'}, {'op': 'stones'}):
            start = time.monotonic()
            try:
                bench_body(json.dumps({**build, **ask}))
            except Exception as error:  # ısıtma siteyi durdurmaz
                print('ısıtma:', ask, repr(error))
            time.sleep(min(1, time.monotonic() - start))
    for work in (lambda: triggers_body('tr'), lambda: triggers_body('en'), lambda: combo_body(json.dumps({'op': 'search', 'lang': 'tr'})), lambda: explore_body(json.dumps({'op': 'ideas', 'lang': 'tr', 'filters': {}, 'q': ''}))):
        try:
            work()
        except Exception as error:
            print('ısıtma:', repr(error))
        time.sleep(.5)


def explore_body(raw):
    """POST /api/explore: Keşfet'in bütün istekleri (explore.Explorer.handle). Bilinmeyen kimlik None (404), bozuk istek 400."""
    request = json.loads(raw)
    if not isinstance(request, dict):
        raise ValueError
    key = hashlib.md5(json.dumps(request, sort_keys=True).encode('utf-8')).hexdigest()
    if key not in explore_cache:
        if len(explore_cache) >= DISCOVER_KEEP:
            explore_cache.clear()
        explore_cache[key] = EXPLORER.handle(request)
        return explore_cache.get(key)
    return explore_cache[key]


def combo_body(raw):
    """POST /api/combo: Kombo Keşfi'nin bütün istekleri (combo.Finder.handle). Bilinmeyen kimlik None (404), bozuk istek 400."""
    request = json.loads(raw)
    if not isinstance(request, dict):
        raise ValueError
    key = hashlib.md5(json.dumps(request, sort_keys=True).encode('utf-8')).hexdigest()
    if key not in combo_cache:
        answer = COMBO.handle(request, EXPLORER, fold)
        if len(combo_cache) >= DISCOVER_KEEP:
            combo_cache.clear()
        combo_cache[key] = answer
        return answer
    return combo_cache[key]


def decode_body(raw):
    """POST /api/decode: içe aktarılan build'in açıklaması, ({op: 'whatif'}) iki halin farkı ya da ({op: 'alternatives'}) aynı işi gören eşyalar. Hiçbir şey saklanmaz."""
    request = json.loads(raw)
    if not isinstance(request, dict):
        raise ValueError
    key = hashlib.md5(json.dumps(request, sort_keys=True).encode('utf-8')).hexdigest()
    if key not in decode_cache:
        if len(decode_cache) >= DISCOVER_KEEP // 2:
            decode_cache.clear()
        decode_cache[key] = {'whatif': DECODER.whatif, 'alternatives': DECODER.alternatives}.get(str(request.get('op')), DECODER.analyse)(request)
    return decode_cache[key]


def home_body(lang):
    """/api/home: ana sayfadaki üç ürün kartının önizlemesi. Örnekler elle yazılmaz: keşif, atölye ve çözümleyici motorları aynı örnek build'e sorulur (dil başına bir kez)."""
    if lang not in home_cache:
        sample = {'char': {'cls': 'Huntress', 'asc': 'Huntress3', 'level': 80}, 'nodes': [], 'skills': [{'gem': i, 'supports': [], 'role': 'main'} for i, g in gems.items() if g['name'] == 'Molten Blast'][:1],
                  'loadout': {'main': {'name': 'Twisted Empyrean'}, 'off': {'name': 'Sacred Flame'}, 'items': [{'name': 'Treefingers', 'slot': 'gloves'}]}}
        without = {**sample, 'loadout': {**sample['loadout'], 'items': []}}
        seen, built = mechanics_body({'event': ['freeze'], 'lang': [lang]}), BENCH.analyse({'lang': lang, **sample})
        diff = DECODER.whatif({'lang': lang, 'before': sample, 'after': without})['heads']
        art = lambda name: {'name': name, 'img': ITEM_ART['uniques'].get(name) or ITEM_ART['bases'].get(next((u['base'] for u in _CATALOG.get('uniques', []) if u['name'] == name), ''), '')}
        checks = [{k: c[k] for k in ('name', 'state')} for c in built['checks']]
        home_cache[lang] = {
            'ascendancies': dict(ASC_NAMES),
            'explore': {'key': 'freeze', 'name': seen['name'], 'groups': [{'rel': job, 'total': sum(f['total'] for f in facts), 'cards': [{k: seen['cards'][x['id']].get(k, '') for k in ('name', 'img')} for x in facts[0]['list'][:4]]}
                                                                                    for job in ('makes', 'uses', 'boosts') for facts in [[f for f in seen['facts'] if f['job'] == job]] if facts]},
            'decode': {'item': art('Treefingers'), 'lost': [{'name': x['name'], 'text': x['text']} for x in (diff['direct'][:2] + diff['chain'][:1])], 'total': len(diff['direct']) + len(diff['chain'])},
            'bench': {'items': [art(n) for n in ('Twisted Empyrean', 'Sacred Flame', 'Treefingers')], 'chain': [c['name'] for c in built['loop']['chain']], 'checks': [c for c in checks if c['state'] == 'ok'][:2] + [c for c in checks if c['state'] == 'missing'][:2]}}
    return home_cache[lang]


def discover_body(raw):
    """POST /api/discover: aynı istek önbellekten. None: silah tanınmadı. Hatalı istek ValueError."""
    request = json.loads(raw)
    if not isinstance(request, dict):
        raise ValueError
    key = json.dumps(request, sort_keys=True)
    if key not in discover_cache:
        if len(discover_cache) >= DISCOVER_KEEP:
            discover_cache.clear()
        discover_cache[key] = DISCOVERY.discover(request)
    return discover_cache[key]


def mechanics_body(query):
    """/api/mechanics: genel liste, olay, kaynak, ascendancy, metin araması ya da seçim denetimi. None: bulunamadı."""
    one = lambda key: query.get(key, [''])[0][:120]
    lang = 'en' if one('lang') == 'en' else 'tr'
    # Karakter bilgisi (isteğe bağlı): uyarılar buna göre çıkar.
    me = {key: int(one(key)) for key in ('spirit', 'level') if one(key).isdigit()}
    if one('myasc') in MECHANICS.asc_names:
        me['asc'] = one('myasc')
    if query.get('check'):
        return {'warnings': MECHANICS.localize(MECHANICS.check([x[:120] for x in query['check'][:12]], me), lang == 'en')}
    if one('weapon'):
        return {'uniques': DISCOVERY.list_uniques(one('weapon'), lang)} if one('weapon') in discovery.WEAPONS or one('weapon') in discovery.OFFHANDS else None
    if one('style'):
        return DISCOVERY.explore_style(one('style'), lang, me) if one('style') in discovery.STYLES else None
    if one('term'):
        found = BENCH.term(one('term'), lang)
        return found and {**found, 'slug': next((t['slug'] for t in TERMS if t['term'].lower() == one('term').lower()), '')}
    if one('list') in ('unique', 'skill'):
        found = [s for s in MECHANICS.sources.values() if s['kind'] == one('list') and (s['kind'] == 'unique' or s['tier'])]
        return {'list': [{key: s[key] for key in ('id', 'name', 'img', 'slot', 'level', 'type', 'weapon') if s.get(key)} for s in sorted(found, key=lambda s: s['name'])]}
    if one('event'):
        return MECHANICS.payload(MECHANICS.explore_event(one('event')), lang, me) if one('event') in MECHANICS.by_event else None
    if one('id'):
        return MECHANICS.payload(MECHANICS.explore_source(one('id')), lang, me) if one('id') in MECHANICS.sources else None
    if one('asc'):
        return MECHANICS.payload(MECHANICS.ascendancy(one('asc')), lang, me) if one('asc') in MECHANICS.asc_names else None
    if one('live'):
        return MECHANICS.live(one('live'), lang)
    if one('q'):
        return MECHANICS.payload(MECHANICS.search(one('q')), lang, me)
    return {**MECHANICS.overview(lang), 'weapons': DISCOVERY.available(lang), 'styles': DISCOVERY.styles(lang)}


for _png in sorted((ROOT / 'guide' / 'img').glob('*.webp')) if (ROOT / 'guide' / 'img').is_dir() else []:
    if guide.IMAGE_NAME.fullmatch(_png.name):
        STATIC[f'/rehber/img/{_png.name}'] = (f'guide/img/{_png.name}', 'image/webp')
# Listeye İngilizce ham metin konmaz (yük küçük kalsın); terim açılınca /api/term ile gelir. İngilizcede kısa açıklama İngilizcesidir, Türkçe alan boş.
TERMS_BODIES = {}
for _lang in ('tr', 'en'):
    _rows = [{k: v for k, v in (({**t, 'short': t['short_en'], 'tr': ''} if _lang == 'en' else t)).items() if k not in ('text', 'en', 'short_en')} for t in TERMS]
    _body = json.dumps(_rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    TERMS_BODIES[_lang] = (_body, '"' + hashlib.md5(_body).hexdigest() + '"')

HOME_TITLE = 'Exilepedia · Path of Exile 2 Türkçe Gem, Ağaç ve Build Rehberi'
home_cache = {}

PAGES = {   # Türkçe kaynak metinler (İngilizcesi web/en.json); {0} = sözlükteki terim sayısı
    '/': (HOME_TITLE, "Path of Exile 2 için Türkçe rehber: gem ve support'lar, skill videoları, pasif ağaç, "
                      "skiller, Path of Building build görüntüleyici, {0} terimlik sözlük."),
    '/gemler': ('Gemler · Exilepedia', "Path of Exile 2 skill ve support gem'lerin tamamı: filtrele, ara, seviye değerlerine bak."),
    '/agac': ('Pasif Ağaç · Exilepedia', 'Path of Exile 2 pasif ağacı: build planla, stat toplamını gör, kaydet ve paylaş.'),
    '/sinerji': ('Skill Sinerjisi · Exilepedia', "Path of Exile 2 skill sinerjisi: hangi skill dondurur, yakar ya da charge kazandırır, hangisi bunu kullanır. Birbirini tamamlayan skill'ler."),
    '/kurulum': ('Skill Planlayıcı · Exilepedia', "Path of Exile 2 skill ve support planlayıcı: skill'lerini ve support'larını seç, Spirit toplamını ve boşa giden support uyarılarını gör, kayıtlı planlar tut, bağlantıyla paylaş."),
    '/build': ('Build Görüntüleyici · Exilepedia', "Path of Exile 2 build görüntüleyici: Path of Building kodunu yapıştır; skill'leri, eşyaları, pasif ağacı ve DPS'i tek sayfada gör."),
    '/yenilikler': ('Oyunun Son Sürümüyle Gelenler · Exilepedia', "Path of Exile 2'nin son sürümüyle gelen yeni ve değişen gem'ler, pasif ağaç notable'ları ve eşyalar."),
    '/craft': ('Craft Rehberi · Exilepedia', "Path of Exile 2 craft rehberi: orb, essence, omen, abyss, catalyst, rune ve diğerleri; adım adım craft yolları."),
    '/esyalar': ('Eşyalar · Exilepedia', "Path of Exile 2 eşyaları: tüm unique eşyalar ve taban eşyalar, mod'ları, gereken seviyeleri ve ticaret araması."),
    '/karsilastir': ('Eşya Karşılaştır · Exilepedia', "Path of Exile 2 eşya karşılaştırma: oyundan kopyaladığın iki eşyayı yan yana koy; silah DPS'ini, savunmayı ve mod farklarını gör."),
    '/instill': ('Instilling Hesaplayıcı · Exilepedia', "Path of Exile 2 instilling hesaplayıcı: stoktaki Liquid Emotion'larınla hangi notable'ı amulete "
                                                      "işleyebileceğini, 3:1 bench adımlarını ve maliyeti gör; üç duyguyu sırayla seçip sonucu ara."),
    '/deneme': ('Deneme Alanı · Exilepedia', "Path of Exile 2 deneme alanı: bir skill seç, support, silah ve pasif düğümleri tek tek bedava dene; hasarının ne kadar değiştiğini ve nedenini gör."),
    '/hesaplayici': ('Silah DPS Hesaplayıcı · Exilepedia', "Path of Exile 2 silah DPS hesaplayıcı: silahının üstünde yazan sayıları gir; fiziksel, elemental ve toplam DPS'ini gör, iki silahı karşılaştır."),
    '/workshop': ('Workshop · Exilepedia', "Path of Exile 2 build fikri atölyesi: ekranda ne görmek istediğini seç, uyan skill'leri ve onlarla çalışanları bul."),
    '/tetikleme': ('Tetikleme · Exilepedia', "Path of Exile 2'de kendiliğinden çalışan her şey: vurunca, kritik vurunca, öldürünce skill tetikleyen eşya, gem ve düğümler."),
    '/mekanik': ('Mekanik Keşfi · Exilepedia', "Path of Exile 2 build keşfi: silahından, unique'inden, skill'inden ya da oynayış tarzından başla; neyle birleştiğini ve neye dikkat edeceğini gör."),
    '/kombo': ('Kombo Keşfi · Exilepedia', "Path of Exile 2 kombo keşfi: nasıl oynamak istediğini seç; birbirini tetikleyen skill, eşya ve pasiflerden kurulan zincirleri, her halkanın oyun metniyle birlikte gör."),
    '/atolye': ('Build Atölyesi · Exilepedia', "Path of Exile 2 build atölyesi: eşya, skill, support ve pasif seç; neyin neyle çalıştığını, eksikleri ve önerileri aynı ekranda gör."),
    '/cozumle': ('Build Çözümleyici · Exilepedia', "Path of Exile 2 build çözümleyici: Path of Building kodunu yapıştır; hangi eşya neyi mümkün kılıyor, zincir nasıl işliyor, bir parça çıkarsa ne bozulur, öğren."),
    '/buildlerim': ("Build'lerim · Exilepedia", "Path of Exile 2 build'lerin: Build Atölyesi'nde kurdukların, kaydettiğin Path of Building kodları ve son çözümlediğin build tek listede. Hepsi yalnız senin tarayıcında durur."),
    '/sozluk': ('Sözlük · Exilepedia', "Path of Exile 2 sözlüğü: {0} oyun teriminin Türkçe anlatımı, hangi gem'lerde geçtikleri ve ilişkili terimler."),
}
NAV = [('/', 'Ana sayfa'), ('/gemler', 'Gemler'), ('/agac', 'Pasif ağaç'), ('/kurulum', 'Skill planı'), ('/build', 'Build görüntüleyici'), ('/esyalar', 'Eşyalar'), ('/craft', 'Craft rehberi'), ('/karsilastir', 'Eşya karşılaştır'),
       ('/sinerji', 'Skill sinerjisi'), ('/instill', 'Instilling'), ('/hesaplayici', 'Silah DPS hesaplayıcı'), ('/deneme', 'Deneme alanı'), ('/workshop', 'Workshop'), ('/tetikleme', 'Tetikleme'), ('/mekanik', 'Mekanik Keşfi'), ('/kombo', 'Kombo Keşfi'), ('/atolye', 'Build Atölyesi'), ('/cozumle', 'Build Çözümleyici'), ('/buildlerim', "Build'lerim"), ('/sozluk', 'Sözlük'), ('/rehber', 'Rehber')]


def page_meta(path, lang):
    """(başlık, açıklama) dilde."""
    title, description = PAGES[path]
    return i18n.tr(title, lang), i18n.tr(description, lang, len(TERMS))


def nav_links(lang='tr'):
    return '<p>' + ' · '.join(f'<a href="{i18n.to_lang_path(p, lang)}">{html.escape(i18n.tr(label, lang))}</a>' for p, label in NAV) + '</p>'


template = {'mtime': None, 'text': ''}


def page_template():
    """web/index.html; <!--head--> ve <!--seo--> yerleri sayfaya göre doldurulur."""
    path = ROOT / 'web' / 'index.html'
    mtime = path.stat().st_mtime_ns
    if mtime != template['mtime']:
        template.update(mtime=mtime, text=path.read_text(encoding='utf-8'))
    return template['text']


def render_page(base, path, title, description, seo, image=None, noindex=False, lang='tr', alt=None):
    """Arama motorlarının ve paylaşım önizlemelerinin okuduğu başlık, açıklama, canonical ve içerik.
    path: Türkçe anahtarlı yol; lang: sayfa dili; alt: {'tr': yol, 'en': yol} (rehberde öteki dilin eşdeğeri)."""
    e = html.escape
    own = (alt or {}).get(lang) or i18n.to_lang_path(path, lang)
    url = base + own
    tags = [
        f'<title>{e(title)}</title>',
        f'<meta name="description" content="{e(description)}">',
        f'<link rel="canonical" href="{e(url)}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Exilepedia">',
        f'<meta property="og:locale" content="{"en_US" if lang == "en" else "tr_TR"}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(description)}">',
        f'<meta property="og:url" content="{e(url)}">',
    ]
    if not noindex:
        tags += i18n.alternates(base, path, alt)
    if image:
        tags.append(f'<meta property="og:image" content="{e(image)}">')
    if noindex:
        tags.append('<meta name="robots" content="noindex">')
    guide = GUIDE_BY_LANG[lang] if 'GUIDE_BY_LANG' in globals() else None
    version = (f'<a href="{i18n.to_lang_path("/rehber/surumler", lang) if lang == "tr" else "/en/guide/release-notes"}">'
               f'{i18n.tr("Sürüm", lang)} {html.escape(guide.version)}</a>') if guide else ''
    if CHANGES.get('game'):
        news = i18n.to_lang_path('/yenilikler', lang)
        version += f' · <a href="{news}">' + html.escape(i18n.tr('Oyun sürümü {0}', lang, CHANGES['game'])) + '</a>'
    text = i18n.template_for(lang, page_template())          # tarayıcı metni ana sayfada en alta konur: uygulama onu silince sayfa kaymaz
    return (text.replace('<!--head-->', chr(10).join(tags)).replace('<!--seo-end-->' if path == '/' else '<!--seo-->', seo).replace('<!--surum-->', version)
            .replace('<!--i18n-->', '<script src="/en.js"></script>' if lang == 'en' else '')
            .replace('<!--langnav-->', i18n.langnav(path, lang, alt)))


def short(text, limit=155):
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rsplit(' ', 1)[0] + '…'


def turkish_of(gem, text):
    template_, numbers = textkey.split(text)
    found = gem['tr'].get(template_)
    return textkey.fill(found, numbers) if found else ''


def simple_seo(title, description, lang='tr'):
    e = html.escape
    return f'<article id="seo" class="seo"><h1>{e(title)}</h1><p>{e(description)}</p>{nav_links(lang)}</article>'


def gem_page(gem, base, lang='tr'):
    """(başlık, açıklama, içerik, görsel) — uygulama JS ile çizse de arama motoru bu metni okur."""
    e = html.escape
    kind = 'Support Gem' if gem['support'] else 'Skill Gem'
    effect = gem['effects'][0]
    description = effect['description'] or ''
    description_tr = turkish_of(gem, description) if description and lang == 'tr' else ''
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
        turkish = [turkish_of(gem, line) for line in lines] if lang == 'tr' else []
        if turkish and all(turkish):
            parts.append('<ul>' + ''.join(f'<li lang="tr">{e(line)}</li>' for line in turkish) + '</ul>')
    if related:
        heading = i18n.tr("Takılabildiği skill'ler" if gem['support'] else "Uyumlu support'lar", lang)
        links = ''.join('<li><a href="' + i18n.to_lang_path('/gem/' + r['slug'], lang) + '">' + e(r['name']) + '</a></li>' for r in related)
        parts.append('<h2>' + heading + '</h2><ul>' + links + '</ul>')
    parts += [nav_links(lang), '</article>']
    summary = short(gem['name'] + ' (' + kind + '). ' + (description_tr or description or ', '.join(gem['tags'])))
    icon = gem.get('icon') or ''
    image = base + icon if icon.startswith('/') else icon or None
    return gem['name'] + ' · Exilepedia', summary, ''.join(parts), image


def term_page(term, base, lang='tr'):
    """(başlık, açıklama, içerik) — sözlük girdisi için arama motorunun okuyacağı sayfa."""
    e = html.escape
    parts = ['<article id="seo" class="seo"><h1>' + e(term['term']) + '</h1>',
             '<p class="sub">' + e(i18n.tr(term['group'], lang)) + '</p>']
    if term['tr'] and lang == 'tr':
        parts.append('<p lang="tr">' + e(term['tr']).replace('\n', '<br>') + '</p>')
    english = term['text'] or term['en']
    if english:
        parts.append('<p lang="en">' + e(english).replace('\n', '<br>') + '</p>')
    related = [TERM_BY_SLUG[s] for s in term['related']]
    if related:
        parts.append('<h2>' + e(i18n.tr('İlişkili terimler', lang)) + '</h2><ul>' + ''.join(
            '<li><a href="' + i18n.to_lang_path('/sozluk/' + r['slug'], lang) + '">' + e(r['term']) + '</a></li>' for r in related) + '</ul>')
    used = GLOSSARY['usage'].get(term['slug'], [])[:20]
    if used:
        parts.append('<h2>' + e(i18n.tr("Bu terimi kullanan gem'ler", lang)) + '</h2><ul>' + ''.join(
            '<li><a href="' + i18n.to_lang_path('/gem/' + gems[i]['slug'], lang) + '">' + e(gems[i]['name']) + '</a></li>' for i in used) + '</ul>')
    parts += [nav_links(lang), '</article>']
    title = i18n.tr('{0} nedir? · Exilepedia Sözlük', lang, term['term'])
    blurb = (term['short_en'] if lang == 'en' else term['short']) or term['tr'] or term['text']
    return title, short(blurb), ''.join(parts)


def sitemap(base):
    try:
        day = datetime.date.fromtimestamp((ROOT / 'data' / 'gems.json').stat().st_mtime).isoformat()
    except OSError:
        day = datetime.date.today().isoformat()
    paths = (list(PAGES) + ['/gem/' + g['slug'] for g in sorted(gems.values(), key=lambda g: g['slug'])]
             + ['/sozluk/' + t['slug'] for t in sorted(TERMS, key=lambda t: t['slug'])])
    rows = []
    for p in paths:   # her adres iki dilde; birbirinin hreflang karşılığıdır
        urls = {code: html.escape(base + i18n.to_lang_path(p, code)) for code in ('tr', 'en')}
        links = ''.join(f'<xhtml:link rel="alternate" hreflang="{code}" href="{urls[code]}"/>' for code in ('tr', 'en'))
        for code in ('tr', 'en'):
            rows.append(f'<url><loc>{urls[code]}</loc><lastmod>{day}</lastmod>{links}</url>')
    en_guide = GUIDE_BY_LANG['en']
    for slug in ['index'] + [s for s in GUIDE.order if s != 'index']:      # rehber: her Türkçe sayfa ve İngilizce eşdeğeri
        tr_path = '/rehber' + ('' if slug == 'index' else '/' + slug)
        counterpart = GUIDE.pages[slug]['esdeger']
        if en_guide is GUIDE or counterpart not in en_guide.pages:
            rows.append(f'<url><loc>{html.escape(base + tr_path)}</loc><lastmod>{day}</lastmod></url>')
            continue
        urls = {'tr': html.escape(base + tr_path), 'en': html.escape(base + i18n.to_lang_path('/rehber' + ('' if counterpart == 'index' else '/' + counterpart), 'en'))}
        links = ''.join(f'<xhtml:link rel="alternate" hreflang="{code}" href="{urls[code]}"/>' for code in ('tr', 'en'))
        for code in ('tr', 'en'):
            rows.append(f'<url><loc>{urls[code]}</loc><lastmod>{day}</lastmod>{links}</url>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">'
            + ''.join(rows) + '</urlset>')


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
    # Önbellek anahtarı özettir: oyuncudan gelen XML bellekte tutulmaz.
    key = hashlib.sha256(line.encode('utf-8') if isinstance(line, str) else line).hexdigest()
    if key in DPS_CACHE:
        return 200, DPS_CACHE[key]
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
    DPS_CACHE[key] = reply['result']
    return 200, reply['result']


def _game_key(game):
    """'1.0.10' > '1.0.9': sürüm numarası sayı sayı karşılaştırılır."""
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r'[.\-]', game or ''))


# Her oyun sürümünün farkı data/changes/<sürüm>.json (tools/patchdiff.py); en yenisi aynı zamanda data/changes.json.
ARCHIVE = {}
for _file in (ROOT / 'data' / 'changes').glob('*.json'):
    _data = read_json(_file, {})
    if _data.get('game'):
        ARCHIVE[_data['game']] = _data
if CHANGES.get('game'):
    ARCHIVE.setdefault(CHANGES['game'], CHANGES)
VERSIONS = sorted(ARCHIVE, key=_game_key, reverse=True)


def patch_body(game=None):
    """/api/patch: bir oyun sürümünün (varsayılan en yenisi) farkı: PoB'da henüz olmayanlar, gem/node/eşya listeleri.

    Eski sürümde artık oyunda olmayan gem ya da node da adıyla listelenir ('exists': False)."""
    changes = ARCHIVE.get(game) if game else CHANGES
    if changes is None:
        return None
    latest = changes.get('game') == CHANGES.get('game')
    gem_changes = changes.get('gems') or {}
    tree_nodes = TREE.get('nodes', {})
    nodes = []
    for node_id, change in (changes.get('nodes') or {}).items():
        node = tree_nodes.get(node_id) or {}
        kind = node.get('t') or change.get('type')
        if kind not in ('notable', 'keystone'):
            continue      # küçük node'lar listeyi şişirir; yalnız notable/keystone gösterilir
        nodes.append({'id': node_id, 'name': node.get('n') or change.get('name') or node_id, 'type': kind, 'fresh': bool(change.get('fresh')),
                      'old': change.get('old') or [], 'new': change.get('new') or node.get('s') or [], 'dir': change.get('dir')})
    nodes.sort(key=lambda n: (not n['fresh'], n['name']))
    # Ağaç sayfasındaki bilgi kutusu için (yalnız en yeni sürüm): değişen her node'un (küçükler dahil) eski satırları ve yönü.
    changed_nodes = {i: {'fresh': bool(c.get('fresh')), 'old': c.get('old') or [], 'dir': c.get('dir')}
                     for i, c in (changes.get('nodes') or {}).items() if i in tree_nodes} if latest else {}
    listed = [{'id': i, 'name': gems[i]['name'] if i in gems else v.get('name') or i, 'exists': i in gems, 'fresh': bool(v.get('fresh')),
               'dir': v.get('dir'), 'kinds': sorted({c['k'] for c in v.get('c', [])})}
              for i, v in gem_changes.items()]
    listed.sort(key=lambda g: (not g['fresh'], g['name']))
    counts = lambda source: {'new': sum(1 for v in source.values() if v.get('fresh')), 'changed': sum(1 for v in source.values() if not v.get('fresh'))}  # noqa: E731
    return {'game': changes.get('game'), 'date': changes.get('date'), 'pending': (changes.get('pending') or []) if latest else [], 'latest': latest,
            'versions': [{'game': v, 'date': ARCHIVE[v].get('date'), **counts(ARCHIVE[v].get('gems') or {})} for v in VERSIONS],
            'gems': {**counts(gem_changes),
                     'buff': sum(1 for v in gem_changes.values() if v.get('dir') == 'buff'),
                     'nerf': sum(1 for v in gem_changes.values() if v.get('dir') == 'nerf'),
                     'mixed': sum(1 for v in gem_changes.values() if v.get('dir') == 'mixed')},
            'list': listed, 'nodes': nodes, 'changed': changed_nodes, 'items': changes.get('items') or {'new': [], 'changed': []}}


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
        self.send_header('Content-Type', kind if kind.startswith(('image/', 'font/')) else f'{kind}; charset=utf-8')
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
        self.send_header('Content-Type', 'image/webp' if name.endswith('.webp') else 'video/webm')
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
        except ConnectionError:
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

    def page(self, path, query=None, lang='tr'):
        """index.html'i sayfaya özel başlık, açıklama ve içerikle gönderir; gem yoksa 404."""
        base, status, image, noindex, alt = self.base_url(), 200, None, False, None
        if path == '/rehber' or path.startswith('/rehber/'):
            slug = path[len('/rehber/'):] if path != '/rehber' else ''
            data = GUIDE_BY_LANG[lang].page(slug) if slug != 'index' else None
            if data:
                title = i18n.tr('Rehber · Exilepedia', lang) if data['slug'] == 'index' else i18n.tr('{0} · Rehber · Exilepedia', lang, data['title'])
                description = data['summary']
                alt = {code: i18n.to_lang_path('/rehber' + ('' if data['alt'][code] == 'index' else '/' + data['alt'][code]), code) for code in ('tr', 'en')}
                seo = (f'<article id="seo" class="seo"><h1>{html.escape(data["title"])}</h1>' + data['html'] + nav_links(lang) + '</article>')
            else:
                status, noindex = 404, True
                title, description = i18n.tr('Rehber sayfası bulunamadı · Exilepedia', lang), i18n.tr('Bu adreste bir rehber sayfası yok.', lang)
                seo = simple_seo(title, description, lang)
        elif path in PAGES:
            title, description = page_meta(path, lang)
            shared = treecode.summary(query['b'][0][:3000], TREE, GEM_IDS, GEM_NAMES, lang) if path == '/agac' and query and query.get('b') and TREE else None
            if shared:
                # Paylaşılan build bir kullanıcı içeriğidir: önizleme başlığı olur, arama motoruna kapalıdır.
                title, description = shared
                noindex = True
            if path == '/kurulum' and query and query.get('k'):
                noindex = True  # paylaşılan kurulum kullanıcı içeriğidir
            seo = simple_seo(title, description, lang)
        elif path.startswith('/b/'):
            # Yayınlanan build bir kullanıcı içeriğidir: önizleme başlığı olur, arama motoruna kapalıdır, site haritasında yok.
            shared = buildstore.get(path[len('/b/'):])
            noindex = True
            if shared:
                title, description = buildstore.summary(shared, GEM_NAMES, ASC_NAMES, lang)
                title += ' · Exilepedia'
            else:
                status = 404
                title, description = i18n.tr('Build bulunamadı · Exilepedia', lang), i18n.tr('Bu adreste yayınlanmış bir build yok ya da silinmiş.', lang)
            seo = simple_seo(title, description, lang)
        elif path.startswith('/sozluk/'):
            term = TERM_BY_SLUG.get(path[len('/sozluk/'):])
            if term:
                title, description, seo = term_page(term, base, lang)
            else:
                status, noindex = 404, True
                title, description = i18n.tr('Terim bulunamadı · Exilepedia', lang), i18n.tr('Bu adreste bir sözlük terimi yok.', lang)
                seo = simple_seo(title, description, lang)
        else:
            gem = gems.get(SLUGS.get(path[len('/gem/'):]))
            if gem:
                title, description, seo, image = gem_page(gem, base, lang)
            else:
                status, noindex = 404, True
                title, description = i18n.tr('Gem bulunamadı · Exilepedia', lang), i18n.tr('Bu adreste bir gem yok.', lang)
                seo = simple_seo(title, description, lang)
        data = render_page(base, path, title, description, seo, image, noindex or status != 200, lang, alt).encode('utf-8')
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
        lang, inner = i18n.split_path(path)      # /en/gems -> ('en', '/gemler'); Türkçe yol aynen
        if lang == 'en':
            if inner is None or inner.startswith('/rehber/img/'):
                return self.page('/gem/__yok__', query, 'en')      # /en altında bilinmeyen adres: 404 sayfası
            path = inner
        if path in PAGES or path.startswith('/gem/') or path.startswith('/sozluk/') or path.startswith('/b/') or path == '/rehber' or (path.startswith('/rehber/') and not path.startswith('/rehber/img/')):
            return self.page(path, query, lang)
        if lang == 'en':
            return self.page('/gem/__yok__', query, 'en')
        if path.startswith('/video/'):
            return self.video(path[len('/video/'):])
        if path == '/api/rehber':
            glang = 'en' if query.get('lang', [''])[0] == 'en' else 'tr'
            slug = query.get('slug', [None])[0]
            if slug is None:
                recent = [{'version': v['version'], 'date': v['date'], 'title': v['title']} for v in GUIDE_BY_LANG[glang].versions[:3]]
                return self.send(200, {'version': GUIDE_BY_LANG[glang].version, 'nav': GUIDE_BY_LANG[glang].nav(), 'notes': GUIDE_BY_LANG[glang].notes_slug, 'recent': recent})
            data = GUIDE_BY_LANG[glang].page(slug)
            return self.send(200, data) if data else self.send(404, {'error': 'sayfa yok'})
        if path == '/api/terms':
            body, etag = TERMS_BODIES['en' if query.get('lang', [''])[0] == 'en' else 'tr']
            return self.send(200, body, 'application/json', etag)
        if path == '/api/term':
            term = TERM_BY_SLUG.get(query.get('slug', [''])[0])
            if not term:
                return self.send(404, {'error': 'terim yok'})
            return self.send(200, {'text': term['text'], 'en': term['en'], 'gems': GLOSSARY['usage'][term['slug']]})
        if path == '/robots.txt':
            rules = ['User-agent: *', 'Disallow: /api/', '', 'Sitemap: ' + self.base_url() + '/sitemap.xml', '']
            return self.text('\n'.join(rules), 'text/plain')
        if path == '/sitemap.xml':
            return self.text(sitemap(self.base_url()), 'application/xml')
        if url.path == '/en.js':
            body, etag = i18n.en_js()
            return self.send(200, body, 'text/javascript', etag)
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
        if url.path == '/api/home':
            return self.send(200, home_body('en' if query.get('lang', [''])[0] == 'en' else 'tr'))
        if url.path == '/api/mechanics':
            data = mechanics_body(query)
            if data is None:
                return self.send(404, {'error': 'kayıt yok'})
            return self.send(200, data)
        if url.path == '/api/triggers':
            tag = query.get('tag', [None])[0]
            if tag is not None and not any(tag in g['tags'] for g in gems.values()):   # önbellek yalnız gerçek etiketler için
                return self.send(404, {'error': 'etiket yok'})
            body, etag = triggers_body('en' if query.get('lang', [''])[0] == 'en' else 'tr', tag)
            return self.send(200, body, 'application/json', etag)
        if url.path == '/api/anoints':
            body, etag = anoints_body()
            if body is None:
                return self.send(404, {'error': 'data/anoints.json yok'})
            return self.send(200, body, 'application/json', etag)
        if url.path == '/api/tree-search':
            body, etag = tree_search_body()
            if body is None:
                return self.send(404, {'error': 'data/tree.json yok'})
            return self.send(200, body, 'application/json', etag)
        if url.path == '/api/catalog':
            body, etag = catalog_body()
            if body is None:
                return self.send(404, {'error': 'data/catalog.json yok'})
            return self.send(200, body, 'application/json', etag)
        if url.path == '/api/craft':
            body, etag = craft_body()
            if body is None:
                return self.send(404, {'error': 'data/craft.json yok'})
            return self.send(200, body, 'application/json', etag)
        if url.path == '/api/build':
            shared = buildstore.get(query.get('id', [''])[0])
            if not shared:
                return self.send(404, {'error': 'build yok'})
            return self.send(200, shared)
        if url.path == '/api/item-art':
            return self.send(200, ITEM_ART)
        if url.path == '/api/classes':
            return self.send(200, [{'name': c['name'], 'asc': [{'id': a['id'], 'name': a['name']} for a in c.get('asc', [])]}
                                   for c in TREE.get('classes', [])])
        if url.path == '/api/index':
            return self.send(200, INDEX_BODY, 'application/json', INDEX_ETAG)
        if url.path == '/api/supports':
            body, etag = supports_body('en' if query.get('lang', [''])[0] == 'en' else 'tr')
            return self.send(200, body, 'application/json', etag)
        if url.path == '/api/patch':
            body = patch_body(query.get('v', [''])[0] or None)
            return self.send(200, body) if body else self.send(404, {'error': 'bu sürümün farkı yok'})
        if url.path == '/api/search':
            text = query.get('q', [''])[0].strip()
            if len(text) > 100:
                return self.send(400, {'error': 'sorgu çok uzun'})
            code = 'en' if query.get('lang', [''])[0] == 'en' else 'tr'
            return self.send(200, sitesearch.find(SEARCH, text, code, alternatives, fold, query.get('cat', [''])[0] or None))
        if url.path == '/api/find':
            query = query.get('q', [''])[0].strip()
            if len(query) > 100:
                return self.send(400, {'error': 'sorgu çok uzun'})
            return self.send(200, find(query))
        if url.path == '/api/synergy':
            return self.send(200, {'states': synergy.STATES_EN if query.get('lang', [''])[0] == 'en' else synergy.STATES})
        if url.path == '/api/workshop':
            return self.send(200, WORKSHOP)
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
        post_path = urllib.parse.urlparse(self.path).path
        if post_path == '/api/build/delete':
            return self.build_delete()
        if post_path == '/api/discover':
            return self.discover()
        if post_path == '/api/bench':
            return self.discover(bench_body, MAX_BENCH)
        if post_path == '/api/explore':
            return self.discover(explore_body, MAX_DISCOVER)
        if post_path == '/api/combo':
            return self.discover(combo_body, MAX_BENCH)
        if post_path == '/api/decode':
            return self.discover(decode_body, MAX_DECODE)
        if post_path != '/api/dps-code':
            return self.send(404, {'error': 'yok'})
        return self.dps_code()

    def discover(self, work=discover_body, limit=MAX_DISCOVER):
        """Silahtan başlayan build keşfi (discovery.py). Yapıştırılan eşya saklanmaz."""
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= limit:
                raise ValueError
            result = work(self.rfile.read(length))
        except (ValueError, RecursionError, TypeError, AttributeError):
            return self.send(400, {'error': 'geçersiz istek'})
        return self.send(200, result) if result else self.send(404, {'error': 'silah tanınmadı'})

    def dps_code(self):
        """İçe aktarılan karakterin kendi DPS'i: {code}. Kod temizlenip motora verilir, saklanmaz."""
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= pobclean.MAX_CODE + 1024:
                raise ValueError
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict):
                raise ValueError
            xml, groups = pobclean.clean(request.get('code'), request.get('stage'))
        except (ValueError, RecursionError):
            return self.send(400, {'error': 'geçersiz kod'})
        status, reply = dps(json.dumps({'xml': xml, 'groups': groups}, separators=(',', ':')))
        return self.send(status, reply)

    def build_delete(self):
        """Eskiden yayınlanmış bir build'i silme anahtarıyla siler (yeni yayın yoktur)."""
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= 1024:
                raise ValueError
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.send(400, {'error': 'geçersiz istek'})
        ok = buildstore.delete(request.get('id'), request.get('secret'))
        return self.send(200, {'ok': True}) if ok else self.send(403, {'error': 'silme anahtarı yanlış ya da build yok'})

    do_HEAD = do_GET

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    # Windows'ta SO_REUSEADDR aynı porta ikinci sunucunun bağlanmasına izin verir; Linux'ta ise
    # kapalı olunca yeniden başlatma TIME_WAIT yüzünden bir dakika kadar 'port dolu' hatası verir.
    allow_reuse_address = os.name != 'nt'
    # Varsayılan bekleme kuyruğu 5'tir: sayfa 40'tan çok dosyayı birden isteyince taşar ve tarayıcı 1, 3, 7 saniye sonra yeniden dener.
    request_queue_size = 256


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
    # Ana sayfa önizlemesi birkaç saniye sürer: ilk ziyaretçi beklemesin diye açılışta hazırlanır.
    threading.Thread(target=lambda: ([home_body(lang) for lang in ('tr', 'en')], warm()), daemon=True).start()
    server.serve_forever()


if __name__ == '__main__':
    main()
