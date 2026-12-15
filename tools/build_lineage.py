"""Lineage gem'lerin kimden düştüğünü ve gereken seviyesini poe2db'den alır.

  python -I tools/build_lineage.py        # yalnız eksikleri indirir
Oyun verisinde bu iki bilgi yok. Sayfalardan yalnız bu ikisi, düz metin olarak alınır.
"""
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://poe2db.tw/us/'
OUT = ROOT / 'data' / 'lineage.json'


def slug(name):
    return urllib.parse.quote(name.replace("'", '').replace(' ', '_'))


def text(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', fragment)).split())


def parse(page):
    """{'level': 65 ya da None, 'from': ['Olroth, Origin of the Fall', ...]}"""
    level = re.search(r'Requires:\s*<span[^>]*>\s*Level (\d+)', page)
    block = re.search(r'<div class="name">Dropped by\s*</div>\s*<div class="value">(.*?)</div>', page, re.S)
    sources = []
    if block:
        links = re.findall(r'<a\b[^>]*>(.*?)</a>', block.group(1), re.S)
        sources = [s for s in dict.fromkeys(text(x) for x in links or [block.group(1)]) if s]
    return {'level': int(level.group(1)) if level else None, 'from': sources}


def fetch(name):
    request = urllib.request.Request(BASE + slug(name), headers={'User-Agent': 'Exilepedia'})
    with urllib.request.urlopen(request, timeout=30) as r:
        return r.read().decode('utf-8', 'replace')


def main():
    gems = json.loads((ROOT / 'data' / 'gems.json').read_text(encoding='utf-8'))
    names = [g['name'] for g in gems if g['support'] and 'Lineage' in g['tags']]
    try:
        done = json.loads(OUT.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        done = {}
    todo = [n for n in names if n not in done]
    print(f'{len(names)} Lineage gem, {len(todo)} tanesi indirilecek…')
    failed, offline = [], 0
    for i, name in enumerate(todo, 1):
        try:
            done[name] = {**parse(fetch(name)), 'url': BASE + slug(name)}
            OUT.write_text(json.dumps(done, ensure_ascii=False, indent=0), encoding='utf-8')
            offline = 0
        except (urllib.error.URLError, OSError) as e:
            failed.append(f'{name} ({e})')
            offline = 0 if isinstance(e, urllib.error.HTTPError) else offline + 1
            if offline == 3:  # bağlantı yok: açılışı bekletme
                print('poe2db\'ye ulaşılamıyor, sonra yeniden denenecek.')
                break
        if i % 20 == 0:
            print(f'  {i}/{len(todo)}')
        time.sleep(1)  # siteyi yormamak için
    no_source = [n for n in names if n in done and not done[n]['from']]
    no_level = [n for n in names if n in done and done[n]['level'] is None]
    print(f'Bitti. Sayfası alınamayan: {len(failed)}; kimden düştüğü bilinmeyen: {len(no_source)}; '
          f'seviyesi bilinmeyen: {len(no_level)}')
    for label, items in (('alınamayan', failed), ('kaynaksız', no_source), ('seviyesiz', no_level)):
        if items:
            print(f'  {label}: {"; ".join(items[:30])}')


if __name__ == '__main__':
    main()
