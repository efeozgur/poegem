"""Oyun yamasından sonra veriyi tek komutla yeniler ve ne değiştiğini raporlar.

  python -I tools/update_data.py --check
      Kullandığımız PoB ve pasif ağaç sürümleri GitHub'daki en yeniyle aynı mı? (hiçbir şey değişmez)
  python -I tools/update_data.py --pob <commit> --tree <etiket|commit>
      Sürümleri yükseltir, bütün verileri yeniden üretir, neyin değiştiğini söyler.
      PoB-PoE2 deposunun etiketleri PoE1 numaralarını taşır (v2.49.x); --pob için commit kullan,
      sürümü commit başlığından anlarsın (örn. "Release 0.26.0"). Ağaç deposunda etiketler gerçek (1.0.0).
  python -I tools/update_data.py
      Sürümleri değiştirmeden yeniden üretir (ör. bir derleme betiği değişince).

Seçenekler:
  --lineage-full   Lineage düşme bilgilerini baştan indirir (varsayılan: yalnız yeni gem'ler)
  --deploy         Başarılı olursa veriyi sunucuya gönderip sunucuda poegems-guncelle çalıştırır.
  --deploy-only    Yeniden üretmeden, mevcut veriyi sunucuya gönderir.
  -v               Derleme betiklerinin çıktısını da göster

--deploy için ortam değişkenleri:
  POEGEMS_DEPLOY=kullanici@sunucu        (zorunlu)
  POEGEMS_SSH_KEY=anahtar dosyasının yolu (isteğe bağlı)
  POEGEMS_REMOTE_DIR=/opt/poegems         (varsayılan)
  POEGEMS_REMOTE_UPDATE=poegems-guncelle  (sunucudaki git pull + yeniden başlatma komutu, varsayılan)

Her çalıştırmadan önce data/yedek/<zaman>/ altına yedek alınır; bir adım başarısız olursa dosyalar ve
sürüm sabitleri geri yüklenir. data/ai_translations.json sunucuya GÖNDERİLMEZ: git ile gider
(ikisi birden yazarsa sunucuda git pull çakışır).
"""
import argparse
import hashlib
import json
import locale
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
sys.path.insert(0, str(ROOT))
import slugs  # noqa: E402
sys.path.insert(0, str(ROOT / 'tools'))
import patchdiff  # noqa: E402

REPOS = {
    'pob': ('PathOfBuildingCommunity/PathOfBuilding-PoE2', ROOT / 'tools' / 'build_data.py'),
    'tree': ('grindinggear/poe2-skilltree-export', ROOT / 'tools' / 'build_tree.py'),
}
STEPS = ['build_data', 'build_tree', 'build_anoints', 'build_keywords', 'build_lineage', 'build_icons', 'build_items', 'build_uniques', 'build_catalog', 'build_craft', 'build_item_art', 'build_videos']
BACKUP_FILES = ['gems.json', 'opens.json', 'fitrules.json', 'damage.json', 'tree.json', 'anoints.json', 'keywords.json', 'lineage.json', 'icons.json', 'items.json', 'uniques.json', 'catalog.json', 'craft.json', 'item_art.json', 'videos.json', 'videoshd.json', 'changes.json']
KEEP_BACKUPS = 3
COMMIT_LINE = re.compile(r"^COMMIT = '[0-9a-f]{40}'[^\r\n]*", re.M)
SHA = re.compile(r'[0-9a-f]{40}')


class StepFailed(Exception):
    pass


# ---------------------------------------------------------------- GitHub

def github(path):
    request = urllib.request.Request('https://api.github.com' + path, headers={
        'Accept': 'application/vnd.github+json', 'User-Agent': 'poegems-update'})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise StepFailed('GitHub istek sınırına takıldı (saatte 60 istek). Biraz sonra tekrar dene.')
        if e.code == 404:
            raise StepFailed(f'GitHub\'da bulunamadı: {path}')
        raise


def current_commit(which):
    return SHA.search(COMMIT_LINE.search(REPOS[which][1].read_bytes().decode('utf-8')).group(0)).group(0)


def resolve(which, ref):
    """Etiket, dal ya da commit adını 40 haneli commit'e çevirir."""
    if SHA.fullmatch(ref):
        return ref
    return github(f'/repos/{REPOS[which][0]}/commits/{urllib.parse.quote(ref, safe="")}')['sha']


def set_commit(which, sha, note):
    # Bayt olarak okunur/yazılır: Windows'ta metin kipi LF satır sonlarını CRLF'ye çevirirdi.
    path = REPOS[which][1]
    text = path.read_bytes().decode('utf-8')
    path.write_bytes(COMMIT_LINE.sub(lambda _: f"COMMIT = '{sha}'  # {note}", text, count=1).encode('utf-8'))


def check():
    for which, (repo, _) in REPOS.items():
        pinned = current_commit(which)
        head = github(f'/repos/{repo}/commits/HEAD')
        tags = github(f'/repos/{repo}/tags?per_page=3')
        info = github(f'/repos/{repo}/commits/{pinned}')
        newest = {head['sha']}   # etiket beklenmez: GGG ağaç deposunda sürüm etiketi commit'ten sonra gelebiliyor
        print(f'\n{repo}')
        print(f'  kullandığımız: {pinned[:10]}  ({info["commit"]["committer"]["date"][:10]})')
        print(f'  en yeni commit: {head["sha"][:10]}  ({head["commit"]["committer"]["date"][:10]})  '
              f'{head["commit"]["message"].splitlines()[0][:70]}')
        print('  etiketler: ' + (', '.join(f'{t["name"]} ({t["commit"]["sha"][:10]})' for t in tags) or '(yok)'))
        print('  ' + ('GÜNCEL' if pinned in newest else 'YENİ SÜRÜM VAR'))
    print('\nYükseltmek için: python -I tools/update_data.py --pob <etiket|commit> --tree <etiket|commit>')


# ---------------------------------------------------------------- anlık görüntü ve fark

def load(name, default):
    try:
        return json.loads((DATA / name).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def digest(obj):
    return hashlib.md5(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def snapshot():
    gems = {g['id']: g for g in load('gems.json', [])}
    return {
        'gems': gems,
        'catalog': load('catalog.json', {}),
        'slugs': slugs.assign(gems.values()),
        'nodes': load('tree.json', {}).get('nodes', {}),
        'keywords': len(load('keywords.json', [])),
        'lineage': load('lineage.json', {}),
        'noicon': sum(1 for g in gems.values() if not g['icon']),
        'videos': len(load('videos.json', {})),
        'recommended': sum(1 for g in gems.values() if g.get('recommended')),
    }


def gem_changes(old, new):
    """Bir gem'in nelerinin değiştiği (okunur kısa başlıklar)."""
    found = []
    if old['tags'] != new['tags']:
        found.append('etiket')
    if (old['req'], old.get('weapon'), old.get('tier')) != (new['req'], new.get('weapon'), new.get('tier')):
        found.append('gereksinim/tier')
    if old.get('icon') != new.get('icon'):
        found.append('ikon')
    if old.get('supports') != new.get('supports'):
        found.append('uyumlu support listesi')
    if len(old['effects']) != len(new['effects']):
        found.append('etki sayısı')
    else:
        pairs = list(zip(old['effects'], new['effects']))
        if any(a['description'] != b['description'] for a, b in pairs):
            found.append('açıklama')
        if any(a['sets'] != b['sets'] or a['quality'] != b['quality'] for a, b in pairs):
            found.append('stat satırları')
        if any(a['info'] != b['info'] or a['levels'] != b['levels'] for a, b in pairs):
            found.append('seviye/maliyet değerleri')
    if not found and digest(old) != digest(new):
        found.append('diğer')
    return found


def names(gems, ids, limit=15):
    shown = sorted(gems[i]['name'] for i in ids)
    return ', '.join(shown[:limit]) + (f' … (+{len(shown) - limit})' if len(shown) > limit else '')


def report(before, after, old_commits, new_commits):
    print('\n' + '=' * 60 + '\nRAPOR\n' + '=' * 60)
    for which in REPOS:
        a, b = old_commits[which], new_commits[which]
        print(f'{which:5} sürümü: {a[:10]}' + (f' -> {b[:10]}' if a != b else ' (değişmedi)'))

    og, ng = before['gems'], after['gems']
    added, removed = set(ng) - set(og), set(og) - set(ng)
    changed = {i: gem_changes(og[i], ng[i]) for i in set(og) & set(ng) if digest(og[i]) != digest(ng[i])}
    changed = {i: c for i, c in changed.items() if c}
    print(f'\nGem: {len(og)} -> {len(ng)}   (+{len(added)} yeni, -{len(removed)} kalktı, {len(changed)} değişti)')
    if added:
        print('  yeni:    ' + names(ng, added))
    if removed:
        print('  kalkan:  ' + names(og, removed))
    if changed:
        kinds = {}
        for c in changed.values():
            for k in c:
                kinds[k] = kinds.get(k, 0) + 1
        print('  değişim türleri: ' + ', '.join(f'{k} {n}' for k, n in sorted(kinds.items(), key=lambda x: -x[1])))
        for i in sorted(changed, key=lambda i: ng[i]['name'])[:12]:
            print(f'    {ng[i]["name"]}: {", ".join(changed[i])}')
        if len(changed) > 12:
            print(f'    … (+{len(changed) - 12} gem daha)')

    moved = [(og[i]['name'], before['slugs'][i], after['slugs'][i]) for i in set(og) & set(ng)
             if before['slugs'][i] != after['slugs'][i]]
    if moved:
        print(f'\nUYARI: {len(moved)} gem adresi değişti, paylaşılmış linkler kırılır:')
        for name, a, b in sorted(moved)[:10]:
            print(f'  {name}: /gem/{a} -> /gem/{b}')
    else:
        print('Gem adresleri: mevcut gem\'lerin hiçbirinin adresi değişmedi.')

    on, nn = before['nodes'], after['nodes']
    nadded, nremoved = set(nn) - set(on), set(on) - set(nn)
    plain = lambda node: {k: v for k, v in node.items() if k not in ('x', 'y')}  # noqa: E731
    nchanged = [i for i in set(on) & set(nn) if digest(plain(on[i])) != digest(plain(nn[i]))]
    nmoved = [i for i in set(on) & set(nn) if (on[i].get('x'), on[i].get('y')) != (nn[i].get('x'), nn[i].get('y'))]
    print(f'\nPasif ağaç: {len(on)} -> {len(nn)} node   (+{len(nadded)} yeni, -{len(nremoved)} kalktı, '
          f'{len(nchanged)} içeriği değişti, {len(nmoved)} yer değiştirdi)')
    for label, ids, source in (('yeni', nadded, nn), ('kalkan', nremoved, on)):
        big = sorted(source[i]['n'] for i in ids if source[i].get('t') in ('notable', 'keystone'))
        if big:
            print(f'  {label} notable/keystone: ' + ', '.join(big[:15]) + (f' … (+{len(big) - 15})' if len(big) > 15 else ''))
    renamed = sorted(nn[i]['n'] for i in nchanged if nn[i].get('t') in ('notable', 'keystone'))
    if renamed:
        print('  içeriği değişen notable/keystone: ' + ', '.join(renamed[:15]) + (f' … (+{len(renamed) - 15})' if len(renamed) > 15 else ''))

    print(f'\nTerim açıklaması: {before["keywords"]} -> {after["keywords"]}')
    nosrc = lambda lin: sum(1 for v in lin.values() if not v.get('from'))  # noqa: E731
    print(f'Lineage: {len(before["lineage"])} -> {len(after["lineage"])} gem, kaynağı bilinmeyen {nosrc(before["lineage"])} -> {nosrc(after["lineage"])}')
    print(f'İkonsuz gem: {before["noicon"]} -> {after["noicon"]}')
    print(f'Skill önizleme videosu olan gem: {before["videos"]} -> {after["videos"]}')
    print(f'Oyunun önerdiği support listesi olan skill: {before["recommended"]} -> {after["recommended"]}')

    sys.path.insert(0, str(ROOT / 'tools'))
    import translate_all  # noqa: E402
    tags, texts = translate_all.collect()
    keywords = translate_all.collect_keywords()
    done = load('ai_translations.json', {})
    missing = [len([x for x in group if x not in done]) for group in (texts, tags, keywords)]
    print(f'\nÇeviri: eksik {missing[0]} cümle kalıbı, {missing[1]} etiket, {missing[2]} terim açıklaması')
    return sum(missing), bool(added or removed or changed or nadded or nremoved or nchanged or moved)


# ---------------------------------------------------------------- yedek, çalıştırma, geri alma

def game_version(sha, given):
    """Oyun sürümü: --oyun, yoksa ağaç deposunun commit mesajı ('1.0.1' gibi), o da yoksa eskisi."""
    if given:
        return given
    try:
        message = github(f'/repos/{REPOS["tree"][0]}/commits/{sha}')['commit']['message'].strip().splitlines()[0]
    except (StepFailed, urllib.error.URLError, KeyError, IndexError):
        message = ''
    return message if re.fullmatch(r'\d+(\.\d+)+\S*', message) else load('changes.json', {}).get('game', '')


def write_changes(before, after, new, args):
    """Sitede 'Yeni/Değişti' rozetleri ve oyun sürümü için data/changes.json (tools/patchdiff.py)."""
    pending = [x.strip() for x in args.bekleyen.split(',') if x.strip()]
    result = patchdiff.build(list(before['gems'].values()), list(after['gems'].values()), before['nodes'], after['nodes'],
                             game_version(new['tree'], args.oyun), {'pending': pending, 'pob': new['pob'][:10], 'tree': new['tree'][:10]},
                             before['catalog'], after['catalog'])
    patchdiff.write(result, merge_same_version=True)   # aynı oyun sürümünün ikinci güncellemesi (hotfix) öncekini silmez
    print(f"\nchanges.json yazıldı: oyun {result['game'] or '?'}, {len(result['gems'])} gem, {len(result['nodes'])} node"
          + f", {len(result['items']['new'])} yeni eşya" + (f", PoB'da henüz yok: {', '.join(pending)}" if pending else ''))


MECHANIC_TESTS = ['tests.test_conditions', 'tests.test_roles', 'tests.test_direction', 'tests.test_mechanics', 'tests.test_explore', 'tests.test_gear', 'tests.test_keystone', 'tests.test_scaling', 'tests.test_scaling_fixes', 'tests.test_gate', 'tests.test_treepick', 'tests.test_boss', 'tests.test_boss_fixes', 'tests.test_combo', 'tests.test_simple']


def relations(*args):
    """tools/relations.py: mekanik ilişkilerin eski / yeni karşılaştırması. Yalnız rapordur, olmazsa güncelleme durmaz."""
    if subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'relations.py'), *map(str, args)], cwd=ROOT).returncode:
        print('UYARI: mekanik ilişki karşılaştırması yapılamadı.')


def mechanic_tests():
    """Mekanik motorunun kalıcı senaryoları güncel veriyle: True = hepsi geçti."""
    print('\nMekanik testleri çalışıyor…', flush=True)
    return subprocess.run([sys.executable, '-X', 'utf8', '-m', 'unittest', *MECHANIC_TESTS], cwd=ROOT).returncode == 0


def make_backup():
    folder = DATA / 'yedek' / datetime.now().strftime('%Y%m%d-%H%M%S')
    folder.mkdir(parents=True)
    for name in BACKUP_FILES:
        if (DATA / name).exists():
            shutil.copy2(DATA / name, folder / name)
    if (DATA / 'tree').exists():
        shutil.copytree(DATA / 'tree', folder / 'tree')
    return folder


def restore(folder, originals):
    for name in BACKUP_FILES:
        if (folder / name).exists():
            shutil.copy2(folder / name, DATA / name)
    if (folder / 'tree').exists():
        shutil.rmtree(DATA / 'tree', ignore_errors=True)
        shutil.copytree(folder / 'tree', DATA / 'tree')
    for path, content in originals.items():
        path.write_bytes(content)


def prune_backups():
    folders = sorted(p for p in (DATA / 'yedek').glob('*') if p.is_dir())
    for old in folders[:-KEEP_BACKUPS]:
        shutil.rmtree(old, ignore_errors=True)


def run_step(name, verbose):
    start = time.time()
    proc = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / f'{name}.py')], cwd=ROOT, capture_output=True)
    text = (proc.stdout + proc.stderr).decode(locale.getpreferredencoding(False), 'replace')
    if proc.returncode:
        raise StepFailed(f'{name} başarısız oldu (çıkış kodu {proc.returncode}). Son satırlar:\n' + '\n'.join(text.splitlines()[-12:]))
    print(f'  tamam: {name} ({time.time() - start:.0f} sn)')
    if verbose:
        print('\n'.join('    ' + line for line in text.splitlines()))


def update(args):
    old = {w: current_commit(w) for w in REPOS}
    new = dict(old)
    for which in REPOS:
        ref = getattr(args, which)
        if ref:
            new[which] = resolve(which, ref)
    before = snapshot()
    originals = {path: path.read_bytes() for _, path in REPOS.values()}
    backup = make_backup()
    print(f'Yedek: {backup.relative_to(ROOT)}')
    relations('--kaydet', backup / 'relations.json')
    try:
        for which in REPOS:
            if new[which] != old[which]:
                set_commit(which, new[which], getattr(args, which) if not SHA.fullmatch(getattr(args, which)) else f'güncellendi {datetime.now():%Y-%m-%d}')
                print(f'  {which} sürümü yükseltildi: {old[which][:10]} -> {new[which][:10]}')
        if new['tree'] != old['tree']:
            # build_tree.py sprite dosyalarını yalnız yoksa indirir; eskisi kalırsa simgeler yeni koordinatlarla bozulur.
            for sprite in (DATA / 'tree').glob('*.webp'):
                sprite.unlink()
            print('  eski ağaç sprite\'ları silindi (yeniden inecek)')
        if args.lineage_full:
            (DATA / 'lineage.json').unlink(missing_ok=True)
        print('Veri üretiliyor…')
        for step in STEPS + (['build_pob'] if (DATA / 'pob').is_dir() else []):     # DPS motoru kuruluysa PoB kodu da yenilenir
            run_step(step, args.verbose)
    except (StepFailed, OSError, urllib.error.URLError) as e:
        print(f'\nHATA: {e}\nYedekten geri yükleniyor…')
        restore(backup, originals)
        sys.exit('Geri yüklendi, hiçbir şey değişmedi.')
    after = snapshot()
    missing, any_change = report(before, after, old, new)
    if any(new[w] != old[w] for w in REPOS):
        write_changes(before, after, new, args)
    if (backup / 'relations.json').exists():
        relations('--karsilastir', backup / 'relations.json')
    if not mechanic_tests():
        print('UYARI: mekanik testleri geçmedi. Yeni metinlerde bir koşul kaçmış olabilir; düzeltmeden dağıtım yapılmaz.')
    prune_backups()

    print('\nSonraki adımlar:')
    step = 1
    if missing:
        print(f'  {step}. python -I tools/translate_all.py   # {missing} eksik çeviri (DeepSeek, ücretli). Yapılmazsa o satırlar İngilizce kalır.')
        step += 1
    if any(new[w] != old[w] for w in REPOS) or missing:
        print(f'  {step}. git add tools/build_data.py tools/build_tree.py data/ai_translations.json; git commit; git push')
        step += 1
    print(f'  {step}. python -I tools/update_data.py --deploy-only   # veriyi sunucuya gönder ve yeniden başlat')
    if args.deploy:
        deploy()


# ---------------------------------------------------------------- sunucuya gönder

def deploy():
    target = os.environ.get('POEGEMS_DEPLOY')
    if not target:
        sys.exit('--deploy için POEGEMS_DEPLOY=kullanici@sunucu ortam değişkeni gerekli.')
    # Rehber (guide/) tutarlı olmalı: bozuk sürüm listesi, kırık bağlantı ya da eksik görsel varsa dağıtım durur; "rehber koddan geride" yalnız uyarıdır.
    check = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'check_guide.py')], cwd=ROOT)
    if check.returncode != 0:
        sys.exit('Rehber denetimi başarısız (yukarıdaki HATA satırları): düzeltmeden dağıtım yapılmaz.')
    # İngilizce sürüm: _() anahtarlarının hepsinin web/en.json'da çevirisi olmalı (yoksa İngilizce sayfada Türkçe kalır).
    check = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'check_i18n.py')], cwd=ROOT)
    if check.returncode != 0:
        sys.exit('Çeviri denetimi başarısız (tools/check_i18n.py): web/en.json eksik, düzeltmeden dağıtım yapılmaz.')
    if not mechanic_tests():
        sys.exit('Mekanik testleri başarısız: yanlış sinerji göstermemek için düzeltmeden dağıtım yapılmaz.')
    remote = os.environ.get('POEGEMS_REMOTE_DIR', '/opt/poegems')
    command = os.environ.get('POEGEMS_REMOTE_UPDATE', 'poegems-guncelle')
    key = os.environ.get('POEGEMS_SSH_KEY')
    # ai_translations.json bilerek yok: git ile gider.
    files = [f for f in [f'data/{n}' for n in BACKUP_FILES] + ['data/icons', 'data/tree', 'data/changes'] if (ROOT / f).exists()]
    ssh = ['ssh', '-o', 'BatchMode=yes'] + (['-i', key] if key else []) + [target]
    # Videolar büyük (yüzlerce MB) ve nadiren değişir: yalnız sunucuda olmayanlar gönderilir.
    local_videos = sorted(f.name for f in (DATA / 'videos').glob('*.web[mp]'))
    listing = subprocess.run(ssh + [f'ls {shlex.quote(remote)}/data/videos 2>/dev/null; true'], capture_output=True, text=True)
    present = set(listing.stdout.split())
    new_videos = [f'data/videos/{name}' for name in local_videos if name not in present]
    size = sum((ROOT / f).stat().st_size for f in new_videos) / 1048576
    script = (f'mkdir -p {shlex.quote(remote)}/data/videos && tar -xf - -C {shlex.quote(remote)}'
              f' && chown -R poegems:poegems {shlex.quote(remote)}/data && {command}'
              # DPS motoru kuruluysa: PoB sürümü değiştiyse yeniden hazırla, yeni veriyle yeniden başlat.
              f' && if [ -d {shlex.quote(remote)}/data/pob ]; then python3 -I {shlex.quote(remote)}/tools/build_pob.py && systemctl try-restart poegems-dps; fi')
    print(f'\nSunucuya gönderiliyor: {target}:{remote}  ({len(files)} öğe + {len(new_videos)} yeni video, {size:.0f} MB)')
    files += new_videos
    tar = subprocess.Popen(['tar', '-cf', '-', '-C', str(ROOT), *files], stdout=subprocess.PIPE)
    result = subprocess.run(ssh + [script], stdin=tar.stdout)
    tar.stdout.close()
    tar.wait()
    if result.returncode or tar.returncode:
        sys.exit(f'Gönderme başarısız (ssh {result.returncode}, tar {tar.returncode}).')
    print('Sunucu güncellendi.')


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--pob', help='PoB-PoE2 etiketi, dalı ya da commit\'i')
    parser.add_argument('--tree', help='poe2-skilltree-export etiketi, dalı ya da commit\'i')
    parser.add_argument('--lineage-full', action='store_true')
    parser.add_argument('--oyun', help='oyun sürümü (ör. 1.0.1); verilmezse ağaç deposunun commit mesajından okunur')
    parser.add_argument('--bekleyen', default='', help="patch notunda olup PoB'da henüz bulunmayan gem adları, virgülle (sitede uyarı olarak görünür)")
    parser.add_argument('--deploy', action='store_true')
    parser.add_argument('--deploy-only', action='store_true')
    parser.add_argument('-v', '--verbose', action='store_true')
    args = parser.parse_args()
    try:
        if args.check:
            return check()
        if args.deploy_only:
            return deploy()
        update(args)
    except StepFailed as e:
        sys.exit(f'HATA: {e}')


if __name__ == '__main__':
    main()
