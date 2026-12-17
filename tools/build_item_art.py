"""Ekipman resimlerini (taban eşyalar ve unique'ler) repoe-fork'tan indirir; gem ikonlarıyla aynı kaynak.

  python -I tools/build_item_art.py        # yalnız eksik resimler indirilir
Resimler data/icons/items/ altına, ad -> dosya eşlemesi data/item_art.json'a yazılır. Görseller Grinding Gear Games'e aittir.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'data' / 'icons' / 'items'
OUT = ROOT / 'data' / 'item_art.json'
REPOE = 'https://repoe-fork.github.io/poe2/'
CLASSES = {'Body Armour', 'Helmet', 'Gloves', 'Boots', 'Belt', 'Ring', 'Amulet', 'Jewel', 'LifeFlask', 'ManaFlask', 'UtilityFlask',
           'Quiver', 'Focus', 'Buckler', 'CrestShield', 'TowerShield', 'Targe', 'Bow', 'Crossbow', 'Wand', 'Sceptre', 'Staff', 'Warstaff', 'Spear',
           'Claw', 'Dagger', 'Flail', 'Talisman', 'TrapTool', 'One Hand Axe', 'One Hand Mace', 'One Hand Sword', 'Two Hand Axe', 'Two Hand Mace', 'Two Hand Sword'}


def download(url, limit):
    request = urllib.request.Request(url, headers={'User-Agent': 'Exilepedia'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read(limit)


def art_path(entry):
    """visual_identity.dds_file -> 'Art/....webp'; güvenli olmayan yol reddedilir."""
    dds = (entry.get('visual_identity') or {}).get('dds_file') or ''
    if not dds.startswith('Art/') or not dds.endswith('.dds') or '..' in dds or '\\' in dds or ':' in dds:
        return None
    return dds[:-4] + '.webp'


def fetch(path):
    target = FOLDER / path
    if target.exists():
        return True
    try:
        data = download(REPOE + urllib.parse.quote(path), 2_000_000)
    except (urllib.error.URLError, OSError):
        return False
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return True


def main():
    bases = json.loads(download(REPOE + 'base_items.min.json', 20_000_000))
    uniques = json.loads(download(REPOE + 'uniques.min.json', 5_000_000))
    names = {'bases': {}, 'uniques': {}}
    levels = {}
    classes = {}             # silah / yan el tabanı -> oyunun eşya sınıfı (ticaret kategorisi için)
    for entry in bases.values():
        path = art_path(entry)
        if path and entry.get('item_class') in CLASSES and entry.get('release_state') == 'released':
            names['bases'].setdefault(entry['name'], path)
        if entry.get('item_class') in CLASSES and entry.get('release_state') == 'released':
            # takmak için gereken seviye; gereksinimi yazmayanlarda (ör. takılar) düşme seviyesi
            level = (entry.get('requirements') or {}).get('level') or entry.get('drop_level') or 0
            if level > 1:
                levels.setdefault(entry['name'], level)
            classes.setdefault(entry['name'], entry['item_class'])
    # Alternatif çizimler yalnız asıl çizimi olmayan unique'lerde kullanılır.
    for entry in sorted(uniques.values(), key=lambda u: bool(u.get('is_alternate_art'))):
        path = art_path(entry)
        if path and entry.get('item_class') in CLASSES:
            names['uniques'].setdefault(entry['name'], path)
    paths = sorted({p for group in names.values() for p in group.values()})
    print(f'{len(names["bases"])} taban, {len(names["uniques"])} unique, {len(paths)} resim…')
    started = time.time()
    with ThreadPoolExecutor(max_workers=4) as pool:
        ok = dict(zip(paths, pool.map(fetch, paths)))
    names = {kind: {name: path for name, path in group.items() if ok[path]} for kind, group in names.items()}
    names['levels'] = levels
    names['classes'] = classes
    OUT.write_text(json.dumps(names, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    size = sum((FOLDER / p).stat().st_size for p in paths if ok[p]) / 1048576
    print(f'Bitti: {sum(ok.values())} resim ({size:.1f} MB), alınamayan {len(paths) - sum(ok.values())}. {time.time() - started:.0f} sn')


if __name__ == '__main__':
    main()
