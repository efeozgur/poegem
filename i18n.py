"""Site dili (TR / EN): adres eşleme, çeviri sözlüğü ve sayfa şablonu çevirisi (yalnızca standart kütüphane).

Dil adrestir: /en ile başlayan yollar İngilizce, diğerleri Türkçe. İç rota anahtarları Türkçe kalır (/gemler, /agac…); İngilizce adresleri
ROUTE_EN tablosuyla eşlenir (/en/gems, /en/tree…). Metin sözlüğü web/en.json: anahtar = Türkçe kaynak metin, değer = İngilizcesi.
Aynı sözlük tarayıcıya /en.js olarak gider (JS tarafında _() kullanır), sunucu da index.html'in sabit metinlerini bununla çevirir.
Çoğul: değer 'tek|çoğul' biçiminde olabilir (JS _p()).
"""
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EN_FILE = ROOT / 'web' / 'en.json'

ROUTE_EN = {'gemler': 'gems', 'agac': 'tree', 'kurulum': 'setup', 'sinerji': 'synergy', 'sozluk': 'glossary', 'rehber': 'guide', 'karsilastir': 'compare', 'esyalar': 'items', 'tetikleme': 'triggers', 'mekanik': 'mechanics', 'kombo': 'combos', 'cozumle': 'build-decoder', 'atolye': 'build-workshop', 'yenilikler': 'news', 'buildlerim': 'my-builds', 'hesaplayici': 'calculator', 'deneme': 'test-arena'}
ROUTE_TR = {v: k for k, v in ROUTE_EN.items()}
SAME = {'build', 'instill', 'workshop', 'craft', 'gem', 'b'}          # iki dilde aynı adı taşıyan rotalar
TURKISH = re.compile('[çğıöşüÇĞİÖŞÜ]')
PLAIN = re.compile(r"^'[a-z]|'l[ea]r|\bve\b")          # Türkçe harfi olmayan Türkçe: "'lerim", "Skill gem'ler", "Gem ve skill"


def split_path(path):
    """('en', '/gemler/x') ya da ('tr', yol). /en altında bilinmeyen ilk parça: ('en', None)."""
    if path != '/en' and not path.startswith('/en/'):
        return 'tr', path
    rest = path[3:].strip('/')
    if not rest:
        return 'en', '/'
    head, _, tail = rest.partition('/')
    head_tr = ROUTE_TR.get(head) or (head if head in SAME else None)
    if head_tr is None:
        return 'en', None
    return 'en', '/' + head_tr + ('/' + tail if tail else '')


def to_lang_path(path, lang):
    """Türkçe anahtarlı yolu dilin adresine çevirir (sorgu ve # korunmaz, yalnız yol verilir)."""
    if lang != 'en':
        return path
    if path == '/':
        return '/en/'
    head, _, tail = path[1:].partition('/')
    return '/en/' + ROUTE_EN.get(head, head) + ('/' + tail if tail else '')


_cache = {'mtime': None, 'data': {}, 'js': b'', 'etag': ''}


def en():
    """web/en.json (dosya değişince yeniden okunur)."""
    try:
        mtime = EN_FILE.stat().st_mtime_ns
    except OSError:
        return {}
    if mtime != _cache['mtime']:
        data = json.loads(EN_FILE.read_text(encoding='utf-8'))
        body = ('globalThis.EN=' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';').encode('utf-8')
        import hashlib
        _cache.update(mtime=mtime, data=data, js=body, etag='"' + hashlib.md5(body).hexdigest() + '"')
    return _cache['data']


def en_js():
    en()
    return _cache['js'], _cache['etag']


def tr(text, lang, *args):
    """Python tarafı metinler için: İngilizcede sözlükten, Türkçede kaynağı döndürür; {0} yer tutucuları doldurur."""
    out = en().get(text, text) if lang == 'en' else text
    if '|' in out and lang == 'en' and args:
        one, _, other = out.partition('|')
        out = one if args[0] == 1 else other
    for i, a in enumerate(args):
        out = out.replace('{%d}' % i, str(a))
    return out


_TEXT = re.compile(r'>([^<>]*[^<>\s][^<>]*)<')
_ATTR = re.compile(r'\b(placeholder|title|aria-label|alt)="([^"]*)"')
_HREF = re.compile(r'(?<=href=")(/[^"#?]*)')
_template = {}


def _text(match, table, missing):
    raw = match.group(1)
    key = ' '.join(raw.split())
    if not key or not TURKISH.search(key) and key not in table and not PLAIN.search(key):
        return match.group(0)
    hit = table.get(key)
    if hit is None:
        missing.add(key)
        return match.group(0)
    lead = raw[:len(raw) - len(raw.lstrip())]
    trail = raw[len(raw.rstrip()):]
    return '>' + lead + html.escape(hit, quote=False) + trail + '<'


def _attr(match, table, missing):
    key = html.unescape(match.group(2))
    hit = table.get(key)
    if hit is None:
        if TURKISH.search(key):
            missing.add(key)
        return match.group(0)
    return f'{match.group(1)}="{html.escape(hit)}"'


def _link(match):
    head = match.group(1)
    if head == '/':
        return '/en/'
    first = head[1:].split('/', 1)[0]
    return to_lang_path(head, 'en') if first in ROUTE_EN or first in SAME else head


def template_for(lang, text):
    """index.html'in sabit metinlerini ve iç bağlantılarını dile çevirir (şablon değişince/sözlük değişince yenilenir)."""
    if lang != 'en':
        return text
    table = en()
    stamp = (_cache['mtime'], hash(text))
    if _template.get('stamp') != stamp:
        missing = set()
        out = _TEXT.sub(lambda m: _text(m, table, missing), text)
        out = _ATTR.sub(lambda m: _attr(m, table, missing), out)
        out = _HREF.sub(_link, out)
        out = out.replace('<html lang="tr">', '<html lang="en">')
        _template.update(stamp=stamp, text=out, missing=sorted(missing))
    return _template['text']


def missing_static():
    """Çevirisi eksik sabit HTML metinleri (denetim araçları için)."""
    return _template.get('missing', [])


def langnav(path, lang, alt=None):
    """Menüdeki TR | EN bağlantıları. alt: {'tr': yol, 'en': yol} (rehber sayfalarında öteki dilin eşdeğeri), yoksa aynı yolun çevirisi."""
    links = []
    for code in ('en', 'tr'):      # İngilizce varsayılan dildir: düğmelerde önce EN
        target = (alt or {}).get(code) or to_lang_path(path, code)
        links.append(f'<a id="lang-{code}" class="{"on" if code == lang else ""}" href="{html.escape(target)}" hreflang="{code}" lang="{code}" '
                     f'title="{"Türkçe" if code == "tr" else "English"}">{code.upper()}</a>')
    return ''.join(links)


def alternates(base, path, alt=None):
    """<head> için hreflang bağlantıları (tr, en, x-default = tr)."""
    urls = {code: base + ((alt or {}).get(code) or to_lang_path(path, code)) for code in ('tr', 'en')}
    return [f'<link rel="alternate" hreflang="tr" href="{html.escape(urls["tr"])}">',
            f'<link rel="alternate" hreflang="en" href="{html.escape(urls["en"])}">',
            f'<link rel="alternate" hreflang="x-default" href="{html.escape(urls["en"])}">']
