"""Instilling (amulet anoint) tariflerini GGG'nin resmi pasif ağaç verisinden data/anoints.json'a çıkarır (yalnız standart kütüphane).

Kaynak: build_tree.py ile aynı sabitlenmiş commit'in data.json'u (data/raw altında önbellekli, yoksa indirilir). Her tarif tam 3 duygudur ve
SIRA önemlidir (permütasyon). Metin satırları data/tree.json ile aynı temizlikten geçer (describe.clean), böylece çeviri dosyasındaki karşılıkları bulunur.

    python -I tools/build_anoints.py
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_tree  # noqa: E402
from describe import clean  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'anoints.json'
ICON_DIR = ROOT / 'data' / 'icons' / 'emotions'
CDN = 'https://cdn.poe2db.tw/image/Art/2DItems/Currency/DistilledEmotions/'
# Duygu simgeleri (poe2db CDN, sitenin gem ikonlarıyla aynı kaynak): kısa kimlik -> dosya adı
ICON_FILES = {
    'ire': 'DilutedDistilledIre', 'guilt': 'DilutedDistilledGuilt', 'greed': 'DilutedDistilledGreed', 'paranoia': 'DistilledParanoia',
    'envy': 'DistilledEnvy', 'disgust': 'DistilledDisgust', 'despair': 'DistilledDespair', 'fear': 'ConcentratedDistilledFear',
    'suffering': 'ConcentratedDistilledSuffering', 'isolation': 'ConcentratedDistilledIsolation',
    'melancholy': 'UniqueHumansEmotion', 'ferocity': 'UniqueConstructsEmotion', 'contempt': 'UniqueBeastEmotion',
}

# Oyun kimliği -> (kısa kimlik, kademe, oyundaki adı). Kademe 1-10 3:1 yükseltme zinciridir; kademe 0 = Potent (yükseltilemez, bench'ten çıkmaz).
EMOTIONS = [
    ('DilutedLiquidIre', 'ire', 1, 'Diluted Liquid Ire'),
    ('DilutedLiquidGuilt', 'guilt', 2, 'Diluted Liquid Guilt'),
    ('DilutedLiquidGreed', 'greed', 3, 'Diluted Liquid Greed'),
    ('LiquidParanoia', 'paranoia', 4, 'Liquid Paranoia'),
    ('LiquidEnvy', 'envy', 5, 'Liquid Envy'),
    ('LiquidDisgust', 'disgust', 6, 'Liquid Disgust'),
    ('LiquidDespair', 'despair', 7, 'Liquid Despair'),
    ('ConcentratedLiquidFear', 'fear', 8, 'Concentrated Liquid Fear'),
    ('ConcentratedLiquidSuffering', 'suffering', 9, 'Concentrated Liquid Suffering'),
    ('ConcentratedLiquidIsolation', 'isolation', 10, 'Concentrated Liquid Isolation'),
    ('PotentLiquidMelancholy', 'melancholy', 0, 'Potent Liquid Melancholy'),
    ('PotentLiquidFerocity', 'ferocity', 0, 'Potent Liquid Ferocity'),
    ('PotentLiquidContempt', 'contempt', 0, 'Potent Liquid Contempt'),
]
BY_GAME_ID = {game: short for game, short, _, _ in EMOTIONS}
POTENT = {short for _, short, tier, _ in EMOTIONS if tier == 0}


def fetch_icons():
    """data/icons/emotions/<kimlik>.webp: yalnız eksikler indirilir (poe2db'ye az yük için araya bekleme konur). Başarısız olan atlanır."""
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    for short, file in ICON_FILES.items():
        target = ICON_DIR / f'{short}.webp'
        if target.exists():
            continue
        try:
            request = urllib.request.Request(CDN + file + '.webp', headers={'User-Agent': 'Mozilla/5.0 (Exilepedia build script)'})
            with urllib.request.urlopen(request, timeout=30) as r:
                target.write_bytes(r.read())
            time.sleep(1)
        except OSError as e:
            print(f'  UYARI: {short} simgesi indirilemedi: {e}')


def main():
    fetch_icons()
    data = json.loads(build_tree.fetch('data.json').read_text(encoding='utf-8'))
    notables, unknown, skipped = [], {}, []
    for key, node in data['nodes'].items():
        recipe = node.get('recipe')
        if key == 'root' or not recipe:
            continue
        if len(recipe) != 3:
            skipped.append(f"{node.get('name')} ({key}): tarif {len(recipe)} duygu")
            continue
        bad = [e for e in recipe if e not in BY_GAME_ID]
        if bad:
            unknown[node.get('name', key)] = bad
            continue
        # Yalnız instill ile alınan düğümler oyunda DeliriumAnoint_ ile başlar, ağaçta bağlantıları yoktur ve hep Potent ister.
        instill_only = str(node.get('id', '')).startswith('DeliriumAnoint') or not (node.get('in') or node.get('out'))
        if not node.get('isNotable') and not instill_only:
            skipped.append(f"{node.get('name')} ({key}, {node.get('id')}): notable değil, tarifi var")
            continue
        if node.get('classStartIndex') is not None:
            continue
        short = [BY_GAME_ID[e] for e in recipe]
        stats = build_tree.lines(node.get('stats'))
        notables.append({
            'id': key, 'name': clean(node.get('name', '')), 'recipe': short, 'stats': stats,
            'icon': node.get('icon') or None,
            'instillOnly': instill_only,
            'requiresPotent': any(e in POTENT for e in short),
            'socket': bool(node.get('isJewelSocket')),     # Zarokh's Gift: Sinister Jewel Socket veren tarif, notable değil
        })
    notables.sort(key=lambda n: (n['name'].casefold(), int(n['id'])))
    out = {
        'source': build_tree.COMMIT, 'notables': notables,
        'emotions': [{'id': short, 'game': game, 'tier': tier, 'name': name, 'icon': f'/icons/emotions/{short}.webp' if (ICON_DIR / f'{short}.webp').is_file() else None}
                     for game, short, tier, name in EMOTIONS],
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')

    # Doğrulama günlüğü
    seen, dup = {}, []
    for n in notables:
        seen.setdefault(tuple(n['recipe']), []).append(n['name'])
    dup = {k: v for k, v in seen.items() if len(v) > 1}
    print(f"{OUT.relative_to(ROOT)}: {len(notables)} tarif, kaynak {build_tree.COMMIT[:10]}")
    print(f"  ağaçta bulunan: {sum(1 for n in notables if not n['instillOnly'])}, yalnız instill: {sum(1 for n in notables if n['instillOnly'])}"
          f" (Potent isteyen: {sum(1 for n in notables if n['requiresPotent'])}, soket: {sum(1 for n in notables if n['socket'])})")
    print(f"  benzersiz tarif: {len(seen)} / 1000 olası sıralı üçlü")
    if dup:
        print(f'  UYARI: aynı tarifi paylaşan düğümler ({len(dup)}):', '; '.join(f"{'/'.join(k)} -> {', '.join(v)}" for k, v in list(dup.items())[:5]))
    for name, bad in unknown.items():
        print(f'  UYARI: bilinmeyen duygu kimliği, atlandı: {name}: {bad}')
    for line in skipped:
        print('  atlandı:', line)
    for e in EMOTIONS:
        count = sum(n['recipe'].count(e[1]) for n in notables)
        print(f'  {e[1]:<11} kademe {e[2]:>2}: {count} yerde geçiyor')


if __name__ == '__main__':
    main()
