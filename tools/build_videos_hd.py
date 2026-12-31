"""Ana sayfanın skill videoları, oyundaki asıl boyutlarıyla: data/videos/net-<ad>.webm + .webp (kapak) ve data/videoshd.json.

  python -I tools/build_videos_hd.py --stage [--share 1/4 | --only comet,arc | --limit N]

Kaynak: bu bilgisayarda kurulu oyunun Content.ggpk dosyası (yalnız okunur). Videolar 640x360'tır (birkaçı 1920x1080,
o 1280x720'ye iner); poe2db'deki kopyalar (build_videos.py) bunların 480x270'e küçültülmüş hâlidir. Büyütme yapılmaz, ses alınmaz.
Yalnız Windows'ta, oyun + ffmpeg kuruluyken çalışır; kaldığı yerden sürer. --share ile bölünürse sonda bir kez de onsuz çalıştırılır
(kapaklar ve videoshd.json o zaman yazılır). Videolar Grinding Gear Games'e aittir.
"""
import argparse
import ctypes
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import slugs  # noqa: E402
from build_videos import DATA, OUT, repoe_file  # noqa: E402

GAME = Path(os.environ.get('POE2_DIR') or r'C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2 - poe2_production')
INDEX = DATA / 'videoshd.json'
FOLDER = ('Art', 'Videos', 'SkillTutorials')
LONGEST = 15          # saniye; sahne videosu döner, uzununu indirmeye gerek yok
CALM = getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)


class Pack:
    """Content.ggpk: PDIR (klasör) ve FILE kayıtlarından oluşan ağaç."""
    def __init__(self, path):
        self.f = path.open('rb')
        _, tag, version, *at = struct.unpack('<I4sIQQ', self.f.read(28))
        if tag != b'GGPK' or version not in (3, 4):
            sys.exit('Content.ggpk biçimi tanınmadı')
        self.wide, self.code = (4, 'utf-32-le') if version == 4 else (2, 'utf-16-le')
        self.root = next(x for x in at if self.head(x)[1] == b'PDIR')

    def head(self, at):
        self.f.seek(at)
        return struct.unpack('<I4s', self.f.read(8))

    def name(self, letters):
        self.f.read(32)
        return self.f.read(letters * self.wide)[:-self.wide].decode(self.code)

    def node(self, at):
        size, tag = self.head(at)
        letters, = struct.unpack('<I', self.f.read(4))
        if tag == b'PDIR':
            count, = struct.unpack('<I', self.f.read(4))
            name, raw = self.name(letters), self.f.read(12 * count)
            return name, [struct.unpack_from('<Q', raw, 12 * i + 4)[0] for i in range(count)]
        return self.name(letters) if tag == b'FILE' else '', (self.f.tell(), at + size - self.f.tell())

    def folder(self, *path):
        at = self.root
        for wanted in path:
            at = next(x for x in self.node(at)[1] if self.node(x)[0] == wanted)
        return dict(self.node(x) for x in self.node(at)[1])

    def read(self, spot, size=None):
        self.f.seek(spot[0])
        return self.f.read(size or spot[1])


def frames(path):
    """Bink 2 kareleri (BGRX): önce (en, boy, kare, fps), sonra ham kareler. Çözücü oyunun kendi bink2w64.dll'idir."""
    lib, V, U = ctypes.WinDLL(str(GAME / 'bink2w64.dll')), ctypes.c_void_p, ctypes.c_uint32
    lib.BinkOpen.restype, lib.BinkOpen.argtypes = V, [ctypes.c_char_p, U]
    lib.BinkSetSoundTrack.argtypes = [U, V]
    lib.BinkCopyToBuffer.argtypes = [V, V, ctypes.c_int32, U, U, U, U]
    for name in ('BinkDoFrame', 'BinkNextFrame', 'BinkClose'):
        getattr(lib, name).argtypes = [V]
    lib.BinkSetSoundTrack(0, None)
    film = lib.BinkOpen(str(path).encode('mbcs'), 0x4000)
    if not film:
        raise OSError('Bink açamadı')
    wide, high, count, _, _, rate, per = (U * 7).from_address(film)
    buffer = ctypes.create_string_buffer(wide * high * 4)
    try:
        yield wide, high, count, rate / per
        for _ in range(count):
            lib.BinkDoFrame(film)
            lib.BinkCopyToBuffer(film, buffer, wide * 4, high, 0, 0, 3)
            yield buffer.raw
            lib.BinkNextFrame(film)
    finally:
        lib.BinkClose(film)


def make(source, target):
    """Kareler oldukları gibi (büyütülmeden) VP9 olur. Renk aralığı "tv" olmak zorunda: "pc" (full range) VP9'u Chrome ekran kartıyla çözerken ilk karede hata verir."""
    film = frames(source)
    wide, high, _, fps = next(film)
    part = target.with_suffix('.part')
    run = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr0', '-s', f'{wide}x{high}', '-r', f'{fps:g}', '-i', '-',
                            '-vf', "scale='min(1280,iw)':-2:flags=lanczos:out_range=tv:out_color_matrix=bt709,format=yuv420p", '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                            '-an', '-c:v', 'libvpx-vp9', '-crf', '27', '-b:v', '3000k', '-maxrate', '5000k', '-bufsize', '8000k', '-deadline', 'good', '-cpu-used', '4', '-row-mt', '1', '-threads', '4', '-f', 'webm', str(part)], stdin=subprocess.PIPE, creationflags=CALM)
    for i, frame in enumerate(film):
        if i >= LONGEST * fps:
            break
        run.stdin.write(frame)
    run.stdin.close()
    if run.wait():
        raise OSError('ffmpeg')
    part.replace(target)


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument('--share', default='1/1', help='işi bölmek için: 1/4, 2/4 ... (aynı anda çalıştırılabilir)')
    ask.add_argument('--only', default='', help='virgülle dosya adları (comet,arc)')
    ask.add_argument('--limit', type=int, default=0)
    ask.add_argument('--stage', action='store_true', help='yalnız ana sayfa sahnesine çıkabilen skill\'ler')
    args = ask.parse_args()
    pack = Pack(GAME / 'Content.ggpk')
    have = {k.lower(): v for k, v in pack.folder(*FOLDER).items()}
    wanted = {k.rsplit('/', 1)[-1]: e['tutorial_video'].rsplit('/', 1)[-1] for k, e in json.loads(repoe_file().read_text(encoding='utf-8')).items() if e.get('tutorial_video')}
    name = {v: 'net-' + slugs.slugify(v.rsplit('.', 1)[0]) + '.webm' for v in wanted.values()}
    only = {'net-' + x + '.webm' for x in args.only.split(',') if x}
    stage = None
    if args.stage:
        import server
        stage = {g['id'].split(':')[0] for g in server.gems.values() if any(server.SIMPLE.suits(g, c, s) for c in server.simple.ATTRS for s in server.simple.STYLES)}
    OUT.mkdir(parents=True, exist_ok=True)
    todo = []
    part, parts = map(int, args.share.split('/'))
    for video in sorted({v for k, v in wanted.items() if stage is None or k in stage}):
        spot = have.get(video.lower())
        head = pack.read(spot, 4) if spot else b''
        if not head.startswith(b'KB2') or (OUT / name[video]).exists() or only and name[video] not in only:
            continue
        if zlib.crc32(video.encode()) % parts == part - 1:
            todo.append((video, spot))
    todo = todo[:args.limit or None]
    print(f'{len(todo)} video hazırlanacak', flush=True)
    with tempfile.TemporaryDirectory() as folder:
        for i, (video, spot) in enumerate(todo, 1):
            began, source = time.time(), Path(folder) / 'v.bk2'
            source.write_bytes(pack.read(spot))
            try:
                make(source, OUT / name[video])
                print(f'  {i}/{len(todo)} {name[video]} {(OUT / name[video]).stat().st_size / 1e6:.1f} MB, {time.time() - began:.0f} sn', flush=True)
            except (OSError, subprocess.CalledProcessError) as error:
                print(f'  {i}/{len(todo)} {video} olmadı: {error}', flush=True)
    if parts > 1:
        return
    for file in OUT.glob('net-*.webm'):          # kapak karesi: videonun ortası
        cover = file.with_suffix('.webp')
        if not cover.exists():
            length = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(file)], capture_output=True, text=True).stdout)
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{length * .4:.2f}', '-i', str(file), '-frames:v', '1', '-vf', 'scale=1280:-2', '-quality', '72', str(cover)], check=True, creationflags=CALM)
    index = {gem: name[v] for gem, v in wanted.items() if (OUT / name[v]).exists()}
    INDEX.write_text(json.dumps(index, indent=0), encoding='utf-8')
    print(f'Bitti: {len(index)} gem için net video hazır')


if __name__ == '__main__':
    main()
