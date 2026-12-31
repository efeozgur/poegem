"""JS dosyalarındaki kullanıcıya görünen Türkçe metinleri bulur, _() ile sarar ve kontrol eder (yalnızca standart kütüphane).

    python -I tools/i18n_scan.py list [dosya...]     Sarılmamış Türkçe aday metinleri listeler
    python -I tools/i18n_scan.py wrap [dosya...]     Güvenli adayları _('...') ile sarar (şablonlar {0} yer tutucusuna çevrilir), güvensizleri raporlar
    python -I tools/i18n_scan.py keys                Sarılı _() anahtarlarının hepsini yazar (web/en.json ile karşılaştırma için)

Dil bilgisi kuralı: _() içindeki kaynak metin Türkçedir ve web/en.json'da aynı metin anahtardır. Karşılaştırma, replace/includes gibi metin işlemlerine
giren ya da hata kodu olarak kullanılan sabitler otomatik sarılmaz, "elle" diye raporlanır.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'
FILES = ['app.js', 'levelgear.js', 'asclabels.js', 'levelskill.js', 'damage.js', 'boss.js', 'combo.js', 'tree.js', 'skilleditor.js', 'kurulum.js', 'synergy.js', 'synergy-page.js', 'synergy-data.js', 'pob.js', 'geardata.js', 'gear.js', 'keystone.js', 'benchtree.js', 'treepick.js', 'decodedata.js', 'decoder.js', 'explore.js', 'minitree.js', 'buildsummary.js', 'buildsaves.js', 'items.js', 'compare.js', 'catalog.js', 'craft.js', 'catalogsearch.js', 'compare-page.js', 'antisyn.js', 'ninja.js', 'planner.js', 'build.js', 'instill.js', 'shared.js', 'guide.js', 'workshop.js', 'triggers.js', 'classfit.js', 'sitesearch.js', 'mechanics.js', 'home.js', 'calculator.js', 'lab.js', 'weapondps.js', 'mybuilds.js', 'bench.js', 'benchdata.js', 'termcard.js']
TURKISH = re.compile('[çğıöşüÇĞİÖŞÜ]')
# Aksansız ama Türkçe olduğu belli sözcükler (aday tespiti için; elle gözden geçirilir)
WORDS = re.compile(r'\b(ve|bir|için|ile|yok|var|seç|ekle|sil|kaydet|yükle|kopyala|temizle|geri|ileri|adım|skill\'ler|önce|sonra|hepsi|tümü|bu|şu|olan|daha|çok|az|yeni|eski|ağaç|puan|seviye|hata|uyarı|tarif|stok|fiyat|dil|sayfa|link|kod|ana|yan|sıra|ara|göster|gizle|aç|kapat|tamam|iptal|evet|hayır|neden|nasıl|kadar|veya|ya da|değil|gibi|ancak|yalnız|yalnızca|sadece|zaten|henüz|şimdi)\b', re.I)
# Başında bu bağlam varsa sabit metin işlemine girer: otomatik sarılmaz
UNSAFE_BEFORE = re.compile(r'(===?|!==?|\bcase|\.(replace|replaceAll|includes|startsWith|endsWith|indexOf|split|match|test|localeCompare)\(|new Error\(|\bthrow\s+)\s*$')
UNSAFE_AFTER = re.compile(r'^\s*(===?|!==?)')
SKIP_LINE = re.compile(r'^\s*(//|\*|/\*)')


def tokens(src):
    """(tür, başlangıç, bitiş, içerik) — str: '..' ".." ; tpl: `..` (iç ifadeleriyle); diğerleri atlanır."""
    out, i, n = [], 0, len(src)
    prev = ''           # son anlamlı simge (regex mi bölme mi ayırmak için)
    while i < n:
        c = src[i]
        if src.startswith('//', i):
            i = src.find('\n', i)
            i = n if i < 0 else i
            continue
        if src.startswith('/*', i):
            i = src.find('*/', i) + 2
            continue
        if c in '\'"':
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == '\\' else 1
            out.append(('str', i, j + 1, src[i + 1:j]))
            prev, i = 'str', j + 1
            continue
        if c == '`':
            j, parts, exprs, buf = i + 1, [], [], []
            start = j
            while j < n and src[j] != '`':
                if src[j] == '\\':
                    j += 2
                elif src.startswith('${', j):
                    parts.append(src[start:j])
                    depth, k = 1, j + 2
                    # iç ifade: iç içe tırnak, şablon ve süslü parantezleri atla
                    while k < n and depth:
                        ch = src[k]
                        if ch in '\'"':
                            k += 1
                            while k < n and src[k] != ch:
                                k += 2 if src[k] == '\\' else 1
                        elif ch == '`':
                            sub = tokens(src[k:])
                            k += sub[0][2] if sub and sub[0][0] == 'tpl' else 1
                            continue
                        elif ch == '{':
                            depth += 1
                        elif ch == '}':
                            depth -= 1
                        k += 1
                    exprs.append(src[j + 2:k - 1])
                    j = start = k
                else:
                    j += 1
            parts.append(src[start:j])
            out.append(('tpl', i, j + 1, (parts, exprs)))
            prev, i = 'tpl', j + 1
            continue
        if c == '/' and (prev in ('', '(', ',', '=', ':', '[', '!', '&', '|', '?', '{', '}', ';', 'return', 'typeof', '=>', '+', '-', '*', '<', '>')):
            j, cls = i + 1, False
            while j < n and (src[j] != '/' or cls):
                if src[j] == '\\':
                    j += 1
                elif src[j] == '[':
                    cls = True
                elif src[j] == ']':
                    cls = False
                j += 1
            j += 1
            while j < n and src[j].isalpha():
                j += 1
            prev, i = 'regex', j
            continue
        if c.isspace():
            i += 1
            continue
        m = re.match(r'[A-Za-z_$][\w$]*', src[i:])
        if m:
            prev = m.group(0) if m.group(0) in ('return', 'typeof') else 'id'
            i += len(m.group(0))
            continue
        m = re.match(r'=>|[-+*/<>=!&|?:,;(){}\[\]]', src[i:])
        prev = m.group(0) if m else 'op'
        i += len(m.group(0)) if m else 1
    return out


def is_candidate(text):
    plain = re.sub(r'\{\d+\}', '', text)
    if not plain.strip() or len(plain.strip()) < 2:
        return False
    if TURKISH.search(plain):
        return True
    return bool(WORDS.search(plain)) and ' ' in plain.strip() or bool(WORDS.fullmatch(plain.strip()))


def source_of(tok):
    """Simgeden (Türkçe kaynak metin, ifade listesi). Şablonda ${} -> {n}; kaçış dizileri korunur (JS dizgesi olarak yazılır)."""
    if tok[0] == 'str':
        return tok[3], []
    parts, exprs = tok[3]
    text = ''.join(p + ('{%d}' % i if i < len(exprs) else '') for i, p in enumerate(parts))
    return text.replace('\n', '\\n').replace("'", "\\'"), exprs


def find_candidates(src):
    out = []
    lines_start = [0]
    for m in re.finditer('\n', src):
        lines_start.append(m.end())
    for tok in tokens(src):
        if tok[0] not in ('str', 'tpl'):
            continue
        text, exprs = source_of(tok)
        if not is_candidate(text):
            continue
        before = src[max(0, tok[1] - 40):tok[1]]
        after = src[tok[2]:tok[2] + 12]
        line_no = src.count('\n', 0, tok[1]) + 1
        line = src[lines_start[line_no - 1]:src.find('\n', tok[1]) if '\n' in src[tok[1]:] else len(src)]
        wrapped = bool(re.search(r"\b_(?:p)?\(\s*(?:[^,'\"`()]+,\s*)?$", before))
        unsafe = bool(UNSAFE_BEFORE.search(before) or UNSAFE_AFTER.search(after))
        out.append({'tok': tok, 'text': text, 'exprs': exprs, 'line': line_no, 'wrapped': wrapped, 'unsafe': unsafe, 'src_line': line.strip()})
    return out


def wrap_source(src):
    cands = [c for c in find_candidates(src) if not c['wrapped'] and not c['unsafe']]
    done, manual = [], [c for c in find_candidates(src) if not c['wrapped'] and c['unsafe']]
    for c in sorted(cands, key=lambda c: -c['tok'][1]):
        kind, a, b, _ = c['tok']
        text, exprs = c['text'], c['exprs']
        if kind == 'str' and src[a] == '"':
            text = text.replace('\\"', '"').replace("'", "\\'")
        new = "_('" + text + "'" + ''.join(', ' + e.strip() for e in exprs) + ')'
        src = src[:a] + new + src[b:]
        done.append(c)
    return src, done, manual


def unescape(raw):
    out, i = [], 0
    while i < len(raw):
        c = raw[i]
        if c == '\\' and i + 1 < len(raw):
            n = raw[i + 1]
            if n == 'n':
                out.append('\n')
            elif n == 'u' and re.fullmatch(r'[0-9a-fA-F]{4}', raw[i + 2:i + 6]):
                out.append(chr(int(raw[i + 2:i + 6], 16)))
                i += 4
            else:
                out.append(n)
            i += 2
            continue
        out.append(c)
        i += 1
    return ''.join(out)


KEY_CALL = re.compile(r"\b_p?\(\s*(?:[^,'\"`()]+,\s*)?'((?:[^'\\]|\\.)*)'")


def all_keys(src):
    return [unescape(m.group(1)) for m in KEY_CALL.finditer(src)]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'list'
    names = [a for a in sys.argv[2:]] or FILES
    if cmd == 'keys':
        keys = {}
        for name in FILES:
            for k in all_keys((WEB / name).read_text(encoding='utf-8')):
                keys.setdefault(k, name)
        print(json.dumps(keys, ensure_ascii=False, indent=1))
        return
    for name in names:
        path = WEB / name
        src = path.read_text(encoding='utf-8')
        if cmd == 'list':
            for c in find_candidates(src):
                if not c['wrapped']:
                    print(f"{name}:{c['line']}{' [ELLE]' if c['unsafe'] else ''}: {c['text'][:140]}")
        elif cmd == 'wrap':
            new, done, manual = wrap_source(src)
            path.write_text(new, encoding='utf-8')
            print(f'{name}: {len(done)} metin sarıldı, {len(manual)} elle')
            for c in manual:
                print(f"   ELLE {name}:{c['line']}: {c['src_line'][:150]}")


if __name__ == '__main__':
    main()
