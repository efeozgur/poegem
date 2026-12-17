"""Rehberdeki ekran görüntülerini üretir: guide/img/*.webp.

Siteyi bu bilgisayardaki Chrome ile (yerel, geçici bir sunucu üzerinden) gerçek kullanıcı gibi sürer ve her ekranı bir PNG'ye çeker.
Chrome PNG verir; ağır olduğu için Chrome'un canvas'ıyla WebP'ye çevrilir (ek paket gerekmez, ~5 kat küçük). Rehber metni bu dosya adlarına (ör. build-plan.webp) bağlıdır; yeni sürümde bir ekran değişirse yeniden çalıştırın:

    python -I tools/make_guide_shots.py            (hepsi)
    python -I tools/make_guide_shots.py build-plan  (yalnız bu görüntü)

Chrome yolu bulunamazsa CHROME ortam değişkenine verin. Üretilenler `git add guide/img` ile eklenir.
"""
import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'guide' / 'img'

# ad: (genişlik, yükseklik, açıklama)
SHOTS = {
    'ana-sayfa': (1100, 800),
    'gemler-liste': (1100, 880),
    'gem-karti': (1100, 960),
    'agac': (1100, 740),
    'agac-ozet-tr': (1100, 740),
    'kurulum': (1100, 900),
    'build-karakter': (1100, 980),
    'build-skill': (1100, 1000),
    'build-agac': (1100, 900),
    'build-keystone': (1100, 1000),
    'build-ekipman': (1100, 820),
    'build-plan': (1100, 1000),
    'build-esya': (1100, 1060),
    'build-mucevher': (1100, 1100),
    'sozluk': (1100, 880),
    'sinerji-harita': (1100, 900),
    'sinerji-ag': (1100, 820),
}


def find_chrome():
    for candidate in (os.environ.get('CHROME'), r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                      r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
                      shutil.which('google-chrome'), shutil.which('chromium'), shutil.which('chrome'),
                      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'):
        if candidate and Path(candidate).exists():
            return candidate
    sys.exit('Chrome bulunamadı: CHROME ortam değişkenine yolunu yazın.')


def recode(server, chrome, png, webp, port):
    """PNG -> WebP: Chrome PNG'yi bir canvas'a çizip WebP veri adresi üretir; sayfa gövdesinden okunur."""
    server.STATIC['/_shot_in.png'] = (str(png), 'image/png')       # mutlak yol: ROOT / mutlak = mutlak
    server.STATIC['/_recode.html'] = ('tools/guide_recode.html', 'text/html')
    out = subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--dump-dom', '--virtual-time-budget=15000',
                          f'--user-data-dir={tempfile.mkdtemp()}', f'http://127.0.0.1:{port}/_recode.html'],
                         capture_output=True, text=True, timeout=120).stdout
    m = re.search(r'DATA:data:image/webp;base64,([A-Za-z0-9+/=]+)', out)
    if not m:
        raise RuntimeError('WebP üretilemedi (Chrome canvas WebP desteklemiyor olabilir)')
    webp.write_bytes(base64.b64decode(m.group(1)))


def main():
    import server    # veriyi yükler; sunucu bu işlem içinde çalışır
    names = sys.argv[1:] or list(SHOTS)
    unknown = [n for n in names if n not in SHOTS]
    if unknown:
        sys.exit('Bilinmeyen görüntü: ' + ', '.join(unknown) + '. Geçerliler: ' + ', '.join(SHOTS))
    port = 9140
    server.ALLOWED_HOSTS |= {f'127.0.0.1:{port}'}
    server.STATIC['/guide_shots.html'] = ('tools/guide_shots.html', 'text/html')
    srv = server.Server(('127.0.0.1', port), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    chrome = find_chrome()
    OUT.mkdir(parents=True, exist_ok=True)
    for name in names:
        w, h = SHOTS[name]
        png = Path(tempfile.mkdtemp()) / f'{name}.png'
        target = OUT / f'{name}.webp'
        subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars', f'--window-size={w},{h}',
                        '--virtual-time-budget=60000', f'--screenshot={png}', f'--user-data-dir={tempfile.mkdtemp()}',
                        f'http://127.0.0.1:{port}/guide_shots.html?shot={name}&w={w}&h={h}'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240)
        if not png.exists():
            print(f'{name}: ÜRETİLEMEDİ')
            continue
        recode(server, chrome, png, target, port)
        print(f'{name}: {target.stat().st_size // 1024} KB (PNG {png.stat().st_size // 1024} KB)')
    srv.shutdown()


if __name__ == '__main__':
    main()
