"""Ana sayfa için küçük sınıf resimleri üretir (web/art/). Pillow gerekir.

Resimler projede hazır durur; yalnızca ağaç verisi yeni bir sürüme geçince yeniden çalıştır.
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data' / 'tree'
OUT = ROOT / 'web' / 'art'
CLASSES = ('witch', 'ranger', 'duelist', 'shadow', 'warrior', 'sorceress', 'huntress', 'mercenary', 'monk', 'druid')

OUT.mkdir(parents=True, exist_ok=True)
for name in CLASSES:
    sheet = Image.open(SOURCE / f'background-{name}.webp')
    art = sheet.crop((0, 0, 1500, 1500))  # Class0 = sınıfın ana resmi
    art.resize((320, 320), Image.LANCZOS).save(OUT / f'{name}.webp', quality=82)
    if name == 'sorceress':
        art.resize((900, 900), Image.LANCZOS).save(OUT / 'hero.webp', quality=78)
print(sum(p.stat().st_size for p in OUT.glob('*.webp')) // 1024, 'KB ->', OUT)
