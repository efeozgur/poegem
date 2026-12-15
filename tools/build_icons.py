"""Oyun verisinde ikon yolu boş olan gem'lerin ikonlarını poe2db'den indirir.

  python -I tools/build_icons.py        # yalnız eksikleri indirir
Dosyalar data/icons/ altına, eşleşme data/icons.json'a yazılır.
"""
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from_here = Path(__file__).resolve().parent
ROOT = from_here.parent
OUT = ROOT / 'data' / 'icons.json'
FOLDER = ROOT / 'data' / 'icons'
# Yalnız poe2db'nin oyun görselleri kabul edilir.
IMAGE = re.compile(r'<meta property="og:image" content="(https://cdn\.poe2db\.tw/image/Art/[\w./-]+\.webp)"')


def download(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'Exilepedia'})
    with urllib.request.urlopen(request, timeout=30) as r:
        return r.read(2_000_000)


def filename(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') + '.webp'


REPOE = 'https://repoe-fork.github.io/poe2/'
MIRROR = FOLDER / 'game'


def mirror(gems):
    """Gem verisindeki repoe-fork ikonlarını data/icons/game/ altına indirir (site dış adrese bağlı kalmasın).
    Yol aynen korunur: .../poe2/Art/2DArt/X.webp -> data/icons/game/Art/2DArt/X.webp. Yalnız eksikler indirilir."""
    urls = sorted({g['icon'] for g in gems if str(g.get('icon') or '').startswith(REPOE)})
    todo = [u for u in urls if not (MIRROR / u[len(REPOE):]).exists()]
    print(f'{len(urls)} dış ikondan {len(todo)} tanesi indirilecek…')
    failed = []
    for url in todo:
        try:
            data = download(url)
        except (urllib.error.URLError, OSError) as e:
            failed.append(f'{url} ({e})')
            continue
        if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
            failed.append(f'{url} (webp değil)')
            continue
        target = MIRROR / url[len(REPOE):]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f'Yerel ikon: {len(urls) - len(failed)}/{len(urls)}; alınamayan {len(failed)}: {"; ".join(failed[:5])}')


def main():
    import sys
    sys.path.insert(0, str(from_here))
    from build_lineage import BASE, slug

    gems = json.loads((ROOT / 'data' / 'gems.json').read_text(encoding='utf-8'))
    try:
        done = json.loads(OUT.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        done = {}
    todo = [g['name'] for g in gems if not g['icon'] and g['name'] not in done]
    print(f'{len(todo)} eksik ikon indirilecek…')
    FOLDER.mkdir(parents=True, exist_ok=True)
    failed, offline = [], 0
    for name in todo:
        try:
            found = IMAGE.search(download(BASE + slug(name)).decode('utf-8', 'replace'))
            data = download(found.group(1)) if found else b''
            offline = 0
            if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
                failed.append(f'{name} (görsel yok)')
            else:
                (FOLDER / filename(name)).write_bytes(data)
                done[name] = filename(name)
                OUT.write_text(json.dumps(done, ensure_ascii=False, indent=0), encoding='utf-8')
        except (urllib.error.URLError, OSError) as e:
            failed.append(f'{name} ({e})')
            offline = 0 if isinstance(e, urllib.error.HTTPError) else offline + 1
            if offline == 3:  # bağlantı yok: açılışı bekletme
                print('poe2db\'ye ulaşılamıyor, sonra yeniden denenecek.')
                break
        time.sleep(1)
    print(f'Bitti. {len(done)} ikon hazır; alınamayan {len(failed)}: {"; ".join(failed)}')
    mirror(gems)


if __name__ == '__main__':
    main()
