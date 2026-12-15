"""Oyundaki skill önizleme videolarını indirir: data/videos/<ad>.webm ve data/videos.json.

  python -I tools/build_videos.py

Kaynak: repoe-fork skill_gems.json'daki `tutorial_video` yolu (oyunda Bink .bk2, tarayıcıda oynamaz).
poe2db bunların WebM karşılıklarını cdn.poe2db.tw'da sunuyor. Yalnız eksikler indirilir (kaldığı yerden
sürer); poe2db'de olmayanlar atlanır. Siteyi yormamamak için istekler arasında kısa bekleme vardır.
Videolar Grinding Gear Games'e aittir.
"""
import glob
import json
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import slugs  # noqa: E402

DATA = ROOT / 'data'
OUT = DATA / 'videos'
INDEX = DATA / 'videos.json'
CDN = 'https://cdn.poe2db.tw/image/'
EBML = b'\x1a\x45\xdf\xa3'  # WebM/Matroska dosya başlığı


def vint(buf, pos, keep_marker):
    """EBML değişken uzunluklu sayı: (değer, bayt sayısı, bilinmeyen_boyut_mu)."""
    first = buf[pos]
    n = 1
    while n <= 8 and not first & (0x80 >> (n - 1)):
        n += 1
    value = first if keep_marker else first & ((0x80 >> (n - 1)) - 1)
    for i in range(1, n):
        value = (value << 8) | buf[pos + i]
    return value, n, (not keep_marker and value == (1 << (7 * n)) - 1)


def children(buf, start, end):
    """Bir EBML öğesinin çocukları: (kimlik, gövde başı, gövde uzunluğu). Bilinmeyen boyutta durur."""
    pos = start
    while pos < end:
        eid, n, _ = vint(buf, pos, True)
        size, m, unknown = vint(buf, pos + n, False)
        if unknown:
            return
        yield eid, pos + n + m, size
        pos += n + m + size


def normalize(data):
    """Zaman damgalarını sıfırdan başlatır.

    poe2db'deki dönüştürülmüş dosyalar yaklaşık 102344. saniyeden başlıyor: tarayıcı süreyi "28 saat" sanar,
    kontrol çubuğu işe yaramaz, döngü her turda 0. saniyeye atlayıp takılır. Her küme zamanından ilk kümeninkini
    çıkarırız (CueTime ve Duration'a da aynısı). Sayılar aynı bayt uzunluğunda yeniden yazıldığı için hiçbir
    ofset ya da boyut değişmez. Zaten sıfırdan başlıyorsa dokunmaz.
    """
    buf = bytearray(data)
    top = list(children(buf, 0, len(buf)))
    segment = next(((body, size) for eid, body, size in top if eid == 0x18538067), None)
    if segment is None:
        return data
    spots, duration = [], None  # (konum, uzunluk) tamsayı yerleri; Duration ayrı
    for eid, body, size in children(buf, segment[0], segment[0] + segment[1]):
        if eid == 0x1549A966:  # Info
            for cid, cbody, csize in children(buf, body, body + size):
                if cid == 0x4489:
                    duration = (cbody, csize)
        elif eid == 0x1F43B675:  # Cluster: ilk çocuk Timecode (0xE7)
            for cid, cbody, csize in children(buf, body, body + size):
                if cid == 0xE7:
                    spots.append((cbody, csize))
                    break
        elif eid == 0x1C53BB6B:  # Cues
            for cid, cbody, csize in children(buf, body, body + size):
                if cid == 0xBB:  # CuePoint
                    for pid, pbody, psize in children(buf, cbody, cbody + csize):
                        if pid == 0xB3:  # CueTime
                            spots.append((pbody, psize))
    if not spots:
        return data
    first = int.from_bytes(buf[spots[0][0]:spots[0][0] + spots[0][1]], 'big')
    if first == 0:
        return data
    for pos, size in spots:
        value = max(0, int.from_bytes(buf[pos:pos + size], 'big') - first)
        buf[pos:pos + size] = value.to_bytes(size, 'big')
    if duration and duration[1] in (4, 8):
        pos, size = duration
        fmt = '>d' if size == 8 else '>f'
        buf[pos:pos + size] = struct.pack(fmt, max(0.0, struct.unpack(fmt, bytes(buf[pos:pos + size]))[0] - first))
    return bytes(buf)


def repoe_file():
    files = glob.glob(str(DATA / 'raw' / '*' / 'repoe_skill_gems.json'))
    if not files:
        sys.exit('repoe_skill_gems.json yok. Önce: python -I tools/build_data.py')
    return Path(max(files, key=lambda f: Path(f).stat().st_mtime))


def download(url):
    """Gövde ya da None (404). Geçici hatalarda iki kez daha dener."""
    request = urllib.request.Request(url, headers={'User-Agent': 'poegems-update'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except OSError:
            pass
        time.sleep(2 * (attempt + 1))
    raise OSError(f'indirilemedi: {url}')


def main():
    repoe = json.loads(repoe_file().read_text(encoding='utf-8'))
    # gem kimliği (ör. SkillGemArc) -> oyundaki video yolu
    wanted = {key.rsplit('/', 1)[-1]: entry['tutorial_video'] for key, entry in repoe.items() if entry.get('tutorial_video')}
    files = {}  # video yolu -> dosya adı
    for path in sorted(set(wanted.values())):
        files[path] = slugs.slugify(path.rsplit('/', 1)[-1].rsplit('.', 1)[0]) + '.webm'
    OUT.mkdir(parents=True, exist_ok=True)

    todo = [p for p in files if not (OUT / files[p]).exists()]
    print(f'{len(files)} video var, {len(todo)} tanesi indirilecek…', flush=True)
    missing = []
    for i, path in enumerate(todo, 1):
        body = download(CDN + urllib.parse.quote(path.rsplit('.', 1)[0]) + '.webm')
        if body is None:
            missing.append(path)
        elif not body.startswith(EBML) or len(body) < 20_000:
            print(f'  bozuk yanıt, atlandı: {path}')
            missing.append(path)
        else:
            temp = OUT / (files[path] + '.part')
            temp.write_bytes(normalize(body))
            temp.replace(OUT / files[path])
        if i % 25 == 0:
            print(f'  {i}/{len(todo)}', flush=True)
        time.sleep(0.15)

    fixed = 0
    for name in files.values():
        file = OUT / name
        if file.exists():
            data = file.read_bytes()
            better = normalize(data)
            if better != data:
                file.write_bytes(better)
                fixed += 1
    if fixed:
        print(f'{fixed} dosyanın zaman damgaları sıfırdan başlatıldı')

    index = {}
    for gem_id, path in wanted.items():
        file = OUT / files[path]
        if file.exists():
            index[gem_id] = {'file': files[path], 'size': file.stat().st_size}
    INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=0), encoding='utf-8')
    total = sum(f.stat().st_size for f in OUT.glob('*.webm'))
    print(f'Bitti: {len(index)} gem için video hazır ({total / 1048576:.0f} MB). '
          f'poe2db\'de olmayan: {len(missing)}' + (' (' + ', '.join(p.rsplit('/', 1)[-1][:-4] for p in missing[:8]) + ('…' if len(missing) > 8 else '') + ')' if missing else ''))


if __name__ == '__main__':
    main()
