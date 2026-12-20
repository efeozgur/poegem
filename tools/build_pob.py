"""DPS motoru için Path of Building (PoE2) kodunu data/pob/ altına hazırlar.

PoB'un kendi LuaJIT'i standart olmayan yazımlar kabul eder (a += b, a?.b, a?.:f(), const a = b, continue, |a| -> x); burada standart
LuaJIT'e çevrilir ki `lupa` ile her işletim sisteminde çalışsın. Yalnız .lua dosyaları indirilir (~36 MB).
PoB MIT lisanslıdır; lisans dosyası kodla birlikte saklanır. Sürüm, build_data.py'deki COMMIT'tir.
Bu kod motor (tools/dps_engine.py) tarafından ÇALIŞTIRILIR; commit sabitlendiği için içerik değişmez.

Kullanım: python -I tools/build_pob.py [--force]   (sürüm değişmediyse bir şey yapmaz; lupa kuruluysa sonunda her dosyanın derlendiği de denetlenir)
"""
import json
import re
import shutil
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import COMMIT  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'pob'
REPO = 'PathOfBuildingCommunity/PathOfBuilding-PoE2'
SKIP = ('src/TreeData/0_', 'src/Builds', 'src/Export', 'runtime/lua/sha1/lua53_ops.lua')   # sonuncusu yalnız Lua 5.3'te yüklenir, LuaJIT derleyemez

INDEX = r'\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]'
NAME = rf'(?<![\w.\]])([A-Za-z_]\w*(?:\.\w+|{INDEX})*)'
COMPOUND = re.compile(NAME + r'[ \t]*(\+|-|\.\.|(?<=[ \t])[*/])=[ \t]*([^\n]+?)(?=[ \t]+(?:end|elseif|else)\b|[ \t]*--|[ \t]*;|[ \t]*\r?$)', re.M)
SAFE = NAME + r'\?\.'
LAMBDA = re.compile(r'\|([\w, ]*)\| *-> *(.+?)(?=[ \t]*\}|[ \t]*\r?$)', re.M)
CONTINUE = re.compile(r'(?<![\w.:])continue\b(?=[ \t]*(?:end\b|--|\r?$))')
CONST = re.compile(r'^([ \t]*)const(?=[ \t]+[A-Za-z_])', re.M)
# `x = (ifade)?.:f()` -> ifade nil ise nil, değilse ifade:f()
SAFE_CALL = re.compile(r'(=[ \t]*)\((.*)\)\?\.:(\w+)\(\)')


def add_labels(text):
    """`continue` -> `goto __cN`; etiket, girintiye bakılarak bulunan döngünün `end`'inden önceye konur."""
    lines, ends = text.split('\n'), {}

    def indent(line):
        return len(line) - len(line.lstrip('\t '))

    for i, line in enumerate(lines):
        code = line.split('--')[0]
        if not CONTINUE.search(code) or 'goto' in code:
            continue
        for j in range(i - 1, -1, -1):
            if lines[j].strip() and indent(lines[j]) < indent(line) and re.match(r'(for|while)\b', lines[j].strip()):
                break
        else:
            raise SystemExit(f'continue için döngü bulunamadı: {line!r}')
        for k in range(i + 1, len(lines)):
            if indent(lines[k]) == indent(lines[j]) and re.match(r'end\b', lines[k].strip()):
                break
        label = ends.setdefault(k, f'__c{len(ends) + 1}')
        lines[i] = CONTINUE.sub(f'goto {label}', line)
    for k in sorted(ends, reverse=True):
        lines.insert(k, f'::{ends[k]}::')
    return '\n'.join(lines)


def plain(text):
    text = COMPOUND.sub(lambda m: f'{m[1]} = {m[1]} {m[2]} ({m[3]})', text)
    text = re.sub(SAFE + r'(?=\[)', r'(\1 or {})', text)
    text = re.sub(SAFE + r'(?=[A-Za-z_])', r'(\1 or {}).', text)
    text = CONST.sub(r'\1local', text)
    text = SAFE_CALL.sub(r'\1(function(v) if v ~= nil then return v:\3() end end)(\2)', text)
    text = LAMBDA.sub(r'function(\1) return \2 end', text)
    return add_labels(text) if 'continue' in text else text


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'exilepedia-build'})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def check(folder):
    """Her .lua dosyasının derlendiğini denetler (çalıştırmadan)."""
    lib = OUT / 'lib'
    if lib.is_dir():
        sys.path.append(str(lib))
    try:
        from lupa import luajit21
    except ImportError:
        print('uyarı: lupa yok, derleme denetimi atlandı')
        return
    load = luajit21.LuaRuntime().eval('function(code, name) local f, err = loadstring(code, name) return err end')
    bad = []
    for path in folder.rglob('*.lua'):
        text = path.read_bytes().decode('utf-8', errors='replace')
        error = load('--' + text if text.startswith('#') else text, path.name)
        if error:
            bad.append(f'{path.name}: {error}')
    if bad:
        sys.exit('derlenemeyen dosyalar:\n' + '\n'.join(bad))


def main():
    marker = OUT / 'COMMIT'
    if '--force' not in sys.argv and marker.is_file() and marker.read_text(encoding='ascii') == COMMIT:
        print('PoB zaten güncel:', COMMIT[:10])
        return
    tree = json.loads(fetch(f'https://api.github.com/repos/{REPO}/git/trees/{COMMIT}?recursive=1'))
    if tree.get('truncated'):
        sys.exit('GitHub dosya listesi kesik geldi')
    paths = [e['path'] for e in tree['tree'] if e['type'] == 'blob' and e['path'].endswith('.lua')
             and e['path'].startswith(('src/', 'runtime/lua/')) and not e['path'].startswith(SKIP)]
    new = OUT.with_name('pob.yeni')
    shutil.rmtree(new, ignore_errors=True)

    def get(path):
        target = new / path
        target.parent.mkdir(parents=True, exist_ok=True)
        body = fetch(f'https://raw.githubusercontent.com/{REPO}/{COMMIT}/{urllib.parse.quote(path)}')
        target.write_bytes(plain(body.decode('latin-1')).encode('latin-1'))

    print(f'{len(paths)} dosya indiriliyor...')
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(get, paths))
    (new / 'LICENSE.md').write_bytes(fetch(f'https://raw.githubusercontent.com/{REPO}/{COMMIT}/LICENSE.md'))
    (new / 'COMMIT').write_text(COMMIT, encoding='ascii')
    check(new)
    old = OUT.with_name('pob.eski')
    shutil.rmtree(old, ignore_errors=True)
    if OUT.exists():
        try:
            OUT.rename(old)                    # tek adımda: kullanımdaysa hiçbir şeye dokunmadan durur
        except OSError:
            sys.exit('data/pob kullanımda (Windows): DPS motorunu kapatıp yeniden çalıştır. Yeni kopya data/pob.yeni içinde.')
    if (old / 'lib').is_dir():
        shutil.move(str(old / 'lib'), str(new / 'lib'))
    new.rename(OUT)
    shutil.rmtree(old, ignore_errors=True)
    print('hazır:', OUT)


if __name__ == '__main__':
    main()
