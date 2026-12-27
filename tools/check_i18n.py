"""İngilizce sürümün tutarlılık denetimi (yalnızca standart kütüphane). Hata varsa 1 ile çıkar.

    python -I tools/check_i18n.py

Denetler:
  1. web/*.js içindeki _() / _p() anahtarlarının hepsi web/en.json'da var (yoksa İngilizce sayfada Türkçe kalır).
  2. index.html sabit metinlerinin ve Python tarafı (i18n.tr) anahtarlarının çevirisi var.
  3. _() dışında kalmış, Türkçe olduğu belli metinler (aday listesi; izin listesi aşağıda).
  4. en.json'da hiçbir yerde kullanılmayan anahtarlar (uyarı).
Yeni kullanıcıya görünen Türkçe metin: JS'te _('Türkçe') ile yaz, anahtarı web/en.json'a İngilizcesiyle ekle.
"""
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT))
import i18n  # noqa: E402
import i18n_scan as scan  # noqa: E402

# _() dışında Türkçe kalabilen sabitler: kod olarak kullanılan kural adları, hata kodları, kimlikler, sözlük grup anahtarları.
ALLOW = {
    'geçersiz kod', 'sürüm', 'tarayıcı', 'link', 'direnç delme', 'maruz bırakma', 'saldırı hızı', 'büyü hızı', 'skill hızı', 'süre',
    'Savunma ve kaynaklar', 'Skill davranışları', 'Gem açıklamalarında', 'Oyun içeriği', 'Temel kavramlar', 'Temel kavram', 'Durum etkileri',
    'Hasar', 'Birikimler', 'açık', 'kapalı', 'az', 'Kod', 'çğıöşüâîû', 'Başlangıç', 'harita', 'kombo', 'keystone', 'Keystone', 'guide-ver',   # harita/kombo: /sinerji adres değerleri
}


WORD = re.compile(r"[A-Za-zçğıöşüÇĞİÖŞÜâîû]{3,}")
# Türkçe olmayan ama sözlükte çıkan, kod olarak kullanılan sabitler (kural adları, kimlikler, sorun kodları, yollar)
LEAK_ALLOW = {
    'kesilemez', 'silah', 'nitelik', 'savunma', 'hasar', 'ekipman', 'karakter', 'skill seviyesi', 'trap limiti / cooldown', 'ekstra hasar', 'eklenen hasar',
    'zamanla hasar', 'alan', 'Saniyede yenilenen Life', 'donma', 'zehir', 'kanama', 'kritik', 'minyon', 'mermi', 'zincir', 'lanet', 'menzil', "Gem'ler", 'Maksimum {0} Resistance', 'Critical Damage Bonus', 'Skill davranışları', 'Gem açıklamalarında',
}


def turkish_vocabulary(en, gem_words):
    """en.json anahtarlarındaki sözcüklerden, hiçbir İngilizce değerde ve gem adı/etiketinde geçmeyenler: Türkçe-özgü sayılır."""
    strip = lambda s: re.sub(r"\{\d+\}", ' ', s)   # noqa: E731
    tr_words, en_words = set(), set(gem_words)
    for key, value in en.items():
        tr_words |= {w.lower() for w in WORD.findall(strip(key))}
        en_words |= {w.lower() for w in WORD.findall(strip(value))}
    return {w for w in tr_words if w not in en_words}


def gem_vocabulary():
    words = set('skill support gem gems tier life mana spirit aura trap curse mark charge buff attack spell minion totem warcry channelling'.split())
    path = ROOT / 'data' / 'gems.json'
    if path.exists():
        data = json.loads(path.read_text(encoding='utf-8'))
        for g in (data if isinstance(data, list) else data.values()):
            words |= {w.lower() for w in WORD.findall(g.get('name', ''))}
            for tag in g.get('tags', []):
                words |= {w.lower() for w in WORD.findall(tag)}
    return words


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    en = json.loads((ROOT / 'web' / 'en.json').read_text(encoding='utf-8'))
    errors, warnings, used = [], [], set()
    for name in scan.FILES:
        src = (ROOT / 'web' / name).read_text(encoding='utf-8')
        for key in scan.all_keys(src):
            used.add(key)
            if key not in en:
                errors.append(f'{name}: çevirisi yok: {key[:90]}')
        for c in scan.find_candidates(src):
            if not c['wrapped'] and c['text'] not in ALLOW and c['text'].strip() not in ALLOW:
                warnings.append(f"{name}:{c['line']}: _() dışında Türkçe görünüyor: {c['text'][:80]}")
    # aksansız Türkçe etiketleri de yakalayan sözlük denetimi (örn. 'Dondurma', 'Zehir'): _() dışında kalmış sabitler
    vocab = turkish_vocabulary(en, gem_vocabulary())
    for name in scan.FILES:
        src = (ROOT / 'web' / name).read_text(encoding='utf-8')
        for tok in scan.tokens(src):
            if tok[0] not in ('str', 'tpl'):
                continue
            text, _ = scan.source_of(tok)
            before = src[max(0, tok[1] - 40):tok[1]]
            if re.search(r"_p?\(\s*(?:[^,'\"`()]+,\s*)?$", before) or text in ALLOW or text in LEAK_ALLOW or text.startswith(('/', '#', '.')) or '/api/' in text:
                continue
            hits = [w for w in WORD.findall(re.sub(r"\{\d+\}", ' ', text)) if w.lower() in vocab]
            if hits:
                warnings.append(f"{name}:{src.count(chr(10), 0, tok[1]) + 1}: _() dışında Türkçe sözcük ({', '.join(hits[:3])}): {text[:70]}")
    i18n.template_for('en', (ROOT / 'web' / 'index.html').read_text(encoding='utf-8'))
    for key in i18n.missing_static():
        errors.append(f'index.html: sabit metnin çevirisi yok: {key[:90]}')
    # Sayfa başlıkları, açıklamaları ve gezinme adları (server.py PAGES, NAV, HOME_TITLE): arama motoru ve paylaşım önizlemesi bunları okur
    for node in ast.parse((ROOT / 'server.py').read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') in ('PAGES', 'NAV', 'HOME_TITLE'):
            for part in ast.walk(node.value):
                if isinstance(part, ast.Constant) and isinstance(part.value, str) and not part.value.startswith('/') and part.value not in en and i18n.TURKISH.search(part.value):
                    errors.append(f'server.py: sayfa metninin çevirisi yok: {part.value[:90]}')
    # Python tarafı: i18n.tr('...') anahtarları
    for path in ROOT.glob('*.py'):
        for m in re.finditer(r"\bi18n\.tr\(\s*'((?:[^'\\]|\\.)*)'", path.read_text(encoding='utf-8')):
            key = scan.unescape(m.group(1))
            used.add(key)
            if key not in en:
                errors.append(f'{path.name}: çevirisi yok: {key[:90]}')
    for key in en:
        if key not in used and not key.startswith('#'):
            warnings.append(f'kullanılmıyor olabilir: {key[:80]}')
    for line in errors:
        print('HATA:', line)
    shown = [w for w in warnings if not w.startswith('kullanılmıyor')]
    for line in shown:
        print('UYARI:', line)
    unused = [w for w in warnings if w.startswith('kullanılmıyor')]
    print(f'{len(en)} çeviri, {len(used)} kullanılan anahtar, {len(errors)} hata, {len(shown)} uyarı, {len(unused)} kullanılmayan.')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
