"""PoeGems yerel sunucusu (yalnızca standart kütüphane, yalnızca 127.0.0.1)."""
import json
import os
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
    '/': ('web/index.html', 'text/html'),
    '/app.js': ('web/app.js', 'text/javascript'),
    '/style.css': ('web/style.css', 'text/css'),
    '/terimler.json': ('web/terimler.json', 'application/json'),
    '/tree.js': ('web/tree.js', 'text/javascript'),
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
index = [{k: g.get(k) for k in ('id', 'name', 'type', 'support', 'icon', 'tags', 'tier', 'req', 'weapon', 'drop')}
         for g in gems.values()]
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


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind='application/json'):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', kind if kind.startswith('image/') else f'{kind}; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        # Başka bir sitenin DNS hilesiyle bu sunucuya erişmesini engeller.
        if self.headers.get('Host') not in ALLOWED_HOSTS:
            return self.send(403, {'error': 'host'})
        url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url.query)
        if url.path in STATIC:
            file, kind = STATIC[url.path]
            try:
                body = (ROOT / file).read_bytes()
            except OSError:
                return self.send(404, {'error': 'dosya yok'})
            return self.send(200, body, kind)
        if url.path == '/api/index':
            return self.send(200, index)
        if url.path == '/api/keywords':
            return self.send(200, keywords())
        if url.path == '/api/gem':
            gem = gems.get(query.get('id', [''])[0])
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
        sys.exit(f'{PORT} portu dolu. PoeGems zaten açıksa tarayıcıda {address} adresine git.')
    print(f'PoeGems: {address}  ({len(gems)} gem). Kapatmak için bu pencereyi kapat.')
    if '--no-browser' not in sys.argv:
        webbrowser.open(address)
    server.serve_forever()


if __name__ == '__main__':
    main()
