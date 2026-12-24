"""Oyun güncellemesi var mı bakar, varsa sorarak veriyi yeniler (Guncelle.bat bunu çalıştırır).

Neye bakar: sitenin kullandığı iki kaynağın (PoB-PoE2 ve GGG pasif ağaç dışa aktarımı) en yeni
commit'i bizdekinden ileride mi. GGG her patch'te ağaç deposuna sürüm numarasını commit mesajı olarak
yazar ('1.0.1' gibi), bu yüzden asıl işaret odur. Patch notları sayfası (JavaScript ile çizilir)
makine tarafından okunamaz; adresi ekrana yazılır, istersen açılır.

Hiçbir şey sormadan değişmez: önce özet gösterilir, güncelleme ve (ücretli) çeviri ayrı ayrı onay ister.
Commit ve sunucuya gönderme bu araçta yok; sonunda komutları yazar.
"""
import json
import re
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_data as U  # noqa: E402

PATCH_NOTES = 'https://pathofexile2.com/community/patch-notes'
VERSION = re.compile(r'\d+(\.\d+)+\S*')


def ask(question, default=False):
    """E/H sorusu; boş cevap varsayılanı seçer. Girdi kapalıysa (pipe) hayır sayılır."""
    hint = 'E/h' if default else 'e/H'
    try:
        answer = input(f'{question} ({hint}): ').strip().lower()
    except EOFError:
        return False
    return default if not answer else answer in ('e', 'evet', 'y', 'yes')


def one_line(message):
    return message.splitlines()[0][:90] if message else ''


def inspect(which):
    """Bir kaynağın bizdeki ve en yeni durumu: {pinned, head, behind, commits, message}."""
    repo = U.REPOS[which][0]
    pinned = U.current_commit(which)
    head = U.github(f'/repos/{repo}/commits/HEAD')
    result = {'repo': repo, 'pinned': pinned, 'head': head['sha'], 'date': head['commit']['committer']['date'][:10],
              'message': one_line(head['commit']['message']), 'behind': 0, 'commits': []}
    if head['sha'] != pinned:
        cmp = U.github(f'/repos/{repo}/compare/{pinned}...{head["sha"]}')
        result['behind'] = cmp.get('ahead_by', 0)
        result['commits'] = [(c['commit']['committer']['date'][:10], one_line(c['commit']['message'])) for c in cmp.get('commits', [])][-8:]
    return result


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    changes = U.load('changes.json', {})
    print('=' * 60)
    print(f"Sitedeki veri: oyun sürümü {changes.get('game') or '?'}  (güncelleme tarihi {changes.get('date') or '?'})")
    if changes.get('pending'):
        print(f"PoB'da henüz olmayanlar: {', '.join(changes['pending'])}")
    print('=' * 60)
    try:
        states = {w: inspect(w) for w in U.REPOS}
    except (U.StepFailed, OSError) as e:
        print(f'\nHATA: kaynaklara ulaşılamadı: {e}')
        return 1

    news = False
    for which, s in states.items():
        label = 'Pasif ağaç (GGG)' if which == 'tree' else 'Path of Building (PoB)'
        print(f'\n{label}: {s["repo"]}')
        if s['behind'] == 0:
            print('  ✓ güncel')
            continue
        news = True
        print(f'  ⚠ {s["behind"]} yeni commit var (en yenisi {s["date"]}: {s["message"]})')
        for date, message in s['commits']:
            print(f'     {date}  {message}')

    tree_msg = states['tree']['message']
    if VERSION.fullmatch(tree_msg) and tree_msg != changes.get('game'):
        print(f"\n>>> Yeni oyun sürümü görünüyor: {tree_msg} (sitede {changes.get('game') or '?'})")
    print(f'\nPatch notları: {PATCH_NOTES}')
    if ask('Patch notları sayfasını tarayıcıda açayım mı?'):
        webbrowser.open(PATCH_NOTES)

    if not news:
        print('\nYapılacak bir şey yok, veri güncel.')
        return 0

    print()
    if not ask('Veriyi şimdi güncelleyeyim mi? (indirme + üretim, birkaç dakika sürer)'):
        print('Güncelleme yapılmadı.')
        return 0
    pending = input("Patch notunda olup PoB'da henüz bulunmayan gem adları (virgülle, boş bırakabilirsin): ").strip() \
        if sys.stdin.isatty() else ''
    command = [sys.executable, '-I', str(ROOT / 'tools' / 'update_data.py'),
               '--pob', states['pob']['head'], '--tree', states['tree']['head']]
    if pending:
        command += ['--bekleyen', pending]
    if subprocess.call(command, cwd=ROOT) != 0:
        print('\nGüncelleme başarısız oldu; veri yedekten geri yüklenmiş olmalı (yukarıdaki çıktıya bak).')
        return 1

    if ask('\nEksik çevirileri DeepSeek ile yaptırayım mı? (ücretli, küçük bir tutar)'):
        subprocess.call([sys.executable, '-I', str(ROOT / 'tools' / 'translate_all.py')], cwd=ROOT)
    print('\nBitti. Sunucuyu yeniden başlat ve sitede kontrol et. Sonra istersen:')
    print('  git add tools/build_data.py tools/build_tree.py data/ai_translations.json ; git commit ; git push')
    print('  python -I tools/update_data.py --deploy-only     (veriyi sunucuya gönderir)')
    return 0


if __name__ == '__main__':
    code = main()
    sys.exit(code)
