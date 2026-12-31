"""Rehberin tutarlılığını denetler (guide/ klasörü). Her güncellemeden önce, dağıtımda otomatik çalışır.

HATA (çıkış kodu 1): sürüm listesi bozuk (sıra, tekrar, etiket), rehberdeki iç bağlantı bir sayfaya/başlığa/görsele çıkmıyor,
                    rehberin başvurduğu görsel yok, sayfa üst bilgisi eksik.
UYARI (çıkış kodu 0): rehber koddan geride görünüyor (kod, guide/'den sonra değişmiş ya da yeni değişiklik var) ya da kullanılmayan görsel var.
                    --strict ile uyarılar da hata sayılır.

Kural (CLAUDE.md): kullanıcının göreceği her değişiklikte guide/surumler.json'a yeni sürüm eklenir, etkilenen guide/*.md sayfaları güncellenir,
bir ekran değiştiyse `python -I tools/make_guide_shots.py` ile görüntüleri yenilenir.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import guide  # noqa: E402

ROUTES = {'/', '/gemler', '/agac', '/kurulum', '/sinerji', '/instill', '/workshop', '/tetikleme', '/mekanik', '/kombo', '/atolye', '/cozumle', '/buildlerim', '/hesaplayici', '/deneme', '/yenilikler', '/build', '/esyalar', '/craft', '/karsilastir', '/sozluk', '/rehber'}
ROUTES_EN = {'/en/', '/en/gems', '/en/tree', '/en/setup', '/en/synergy', '/en/instill', '/en/workshop', '/en/triggers', '/en/mechanics', '/en/combos', '/en/build-workshop', '/en/build-decoder', '/en/my-builds', '/en/calculator', '/en/test-arena', '/en/news', '/en/build', '/en/items', '/en/craft', '/en/compare', '/en/glossary', '/en/guide'}
CODE_PATHS = ['web', 'server.py', 'planner.js', 'tools/build_data.py', 'tools/build_items.py', 'tools/build_tree.py', 'guide.py',
              'fit.py', 'relevance.py', 'goals.py', 'glossary.py', 'treecode.py', 'i18n.py']
VERSION = re.compile(r'^\d+\.\d+(\.\d+)?$')


def vtuple(v):
    return tuple(int(x) for x in v.split('.'))


def git(*args):
    try:
        return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def check_versions(g, errors):
    seen = None
    label = 'guide/en/surumler.json' if g.lang == 'en' else 'surumler.json'
    for v in g.versions:
        ver = v.get('version', '')
        if not VERSION.match(ver):
            errors.append(f'{label}: geçersiz sürüm numarası "{ver}" (1.13 ya da 1.13.1 biçiminde olmalı)')
            continue
        if seen is not None and vtuple(ver) >= vtuple(seen):
            errors.append(f'{label}: {ver} sürümü {seen} sürümünden sonra gelmeli ve ondan küçük olmalı (en yeni sürüm en üstte, sıra azalan)')
        seen = ver
        for key in ('date', 'title', 'maddeler'):
            if not v.get(key):
                errors.append(f'{label} {ver}: "{key}" boş')
        for item in v.get('maddeler', []):
            if item.get('etiket') not in guide.TAGS:
                errors.append(f'{label} {ver}: bilinmeyen etiket "{item.get("etiket")}" (yeni, iyilestirme, duzeltme)')
            if not item.get('metin', '').strip():
                errors.append(f'{label} {ver}: boş madde')


def check_pages(g, errors, warnings, other=None):
    used_images = set()
    en = g.lang == 'en'
    prefix, routes, folder = ('/en/guide/', ROUTES_EN, guide.GUIDE_DIR / 'en') if en else ('/rehber/', ROUTES, guide.GUIDE_DIR)
    for slug, page in g.pages.items():
        ids = {t['id'] for t in page['toc']}
        for href in re.findall(r'<a href="([^"]+)"', page['html']):
            if href.startswith('https://'):
                continue
            path, _, anchor = href.partition('#')
            if not path:                                   # sayfa içi
                if anchor not in ids:
                    errors.append(f'{slug}: sayfa içi bağlantı #{anchor} bir başlığa çıkmıyor')
                continue
            if path.startswith(prefix):
                target = path[len(prefix):]
                if target not in g.pages or target == 'index':
                    errors.append(f'{slug}: {href} rehberde olmayan bir sayfaya gidiyor')
                elif anchor and anchor not in {t['id'] for t in g.pages[target]['toc']}:
                    errors.append(f'{slug}: {href} bir başlığa çıkmıyor')
            elif path not in routes:
                errors.append(f'{slug}: {href} sitede olmayan bir adrese gidiyor ({"İngilizce" if en else "Türkçe"} rehber)')
        for name in re.findall(r'src="/rehber/img/([^"]+)"', page['html']):
            used_images.add(name)
            if not (guide.IMG_DIR / name).is_file():
                errors.append(f'{slug}: görsel yok: guide/img/{name} (python -I tools/make_guide_shots.py)')
    if not en:
        for file in sorted(guide.IMG_DIR.glob('*.webp')) if guide.IMG_DIR.is_dir() else []:
            if file.name not in used_images:
                warnings.append(f'guide/img/{file.name} hiçbir sayfada kullanılmıyor')
    for file in sorted(folder.glob('*.md')):
        if file.stem.lower() == 'oku':
            continue
        meta, _ = guide.parse_page(file.read_text(encoding='utf-8'))
        for key in ('baslik', 'ozet', 'sira', 'esdeger'):
            if not meta.get(key):
                errors.append(f'{"en/" if en else ""}{file.name}: üst bilgide "{key}" yok')
        # eşdeğer sayfa öteki dilde var olmalı ve karşılıklı olmalı
        if other is not None and meta.get('esdeger'):
            counterpart = other.pages.get(meta['esdeger'])
            if counterpart is None:
                errors.append(f'{"en/" if en else ""}{file.name}: esdeger "{meta["esdeger"]}" öteki dilde yok')
            elif counterpart['esdeger'] != file.stem.lower():
                errors.append(f'{"en/" if en else ""}{file.name}: esdeger karşılıklı değil ({meta["esdeger"]} sayfası "{counterpart["esdeger"]}" diyor)')
        if meta.get('sira') and not meta['sira'].isdigit():
            errors.append(f'{file.name}: sira sayı olmalı')


def check_freshness(g, warnings):
    """Rehber koddan geride mi? Son commit zamanlarını ve çalışma ağacını karşılaştırır."""
    if not git('rev-parse', '--git-dir'):
        return
    guide_time = int(git('log', '-1', '--format=%ct', '--', 'guide') or 0)
    code_time = int(git('log', '-1', '--format=%ct', '--', *CODE_PATHS) or 0)
    if code_time > guide_time:
        warnings.append(f'rehber koddan geride: son kod değişikliği, guide/ klasöründeki son değişiklikten sonra yapılmış '
                        f'(sürüm {g.version}). Kullanıcıya görünen bir şey değiştiyse guide/surumler.json ve ilgili sayfayı güncelleyin.')
    dirty_code = [line[3:] for line in git('status', '--porcelain', '--', *CODE_PATHS).split('\n') if line.strip()]
    dirty_guide = [line for line in git('status', '--porcelain', '--', 'guide').split('\n') if line.strip()]
    if dirty_code and not dirty_guide:
        warnings.append(f'{len(dirty_code)} kod dosyası değişmiş ama guide/ altında değişiklik yok (ör. {dirty_code[0]}): sürüm notu eklenecek mi?')


def main():
    strict = '--strict' in sys.argv
    errors, warnings = [], []
    try:
        g = guide.Guide()
    except (OSError, ValueError, KeyError) as e:
        print('HATA: rehber yüklenemedi:', e)
        return 1
    check_versions(g, errors)
    english = None
    if (guide.GUIDE_DIR / 'en' / 'surumler.json').exists():
        try:
            english = guide.Guide(guide.GUIDE_DIR / 'en', 'en')
        except (OSError, ValueError, KeyError) as e:
            errors.append(f'İngilizce rehber yüklenemedi: {e}')
    else:
        warnings.append('guide/en yok: İngilizce rehber eksik')
    check_pages(g, errors, warnings, english)
    if english:
        check_versions(english, errors)
        check_pages(english, errors, warnings, g)
        if [v['version'] for v in g.versions] != [v['version'] for v in english.versions]:
            errors.append('guide/en/surumler.json sürüm listesi Türkçe ile aynı olmalı (aynı numaralar, aynı sırada)')
        for v_tr, v_en in zip(g.versions, english.versions):
            if len(v_tr['maddeler']) != len(v_en['maddeler']):
                errors.append(f'sürüm {v_tr["version"]}: madde sayısı iki dilde farklı ({len(v_tr["maddeler"])} / {len(v_en["maddeler"])})')
    check_freshness(g, warnings)
    print(f'Rehber: sürüm {g.version}, {len(g.pages)} sayfa (İngilizce: {len(english.pages) if english else 0}), {len(g.versions)} sürüm kaydı, '
          f'{len(list(guide.IMG_DIR.glob("*.webp"))) if guide.IMG_DIR.is_dir() else 0} görsel.')
    for e in errors:
        print('HATA:  ', e)
    for w in warnings:
        print('UYARI: ', w)
    if not errors and not warnings:
        print('Rehber tutarlı.')
    return 1 if errors or (strict and warnings) else 0


if __name__ == '__main__':
    sys.exit(main())
