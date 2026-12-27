"""Mekanik kayıtlarının sürüm karşılaştırması: python -I tools/relations.py --kaydet <dosya> | --karsilastir <eski dosya>

İlişkiler hiçbir yerde saklanmaz; sunucu her açılışta güncel oyun verisinden kurar, bu yüzden eski sürümün bağı kendiliğinden kalamaz.
Bu araç yama sonrasında hangi parçanın metni, olayı ya da zorunlu koşulu değişti, hangi parçalar bundan etkileniyor onu söyler (tools/update_data.py çağırır)."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def picture(ix):
    """{kimlik: {name, text, facts}}: facts = ilişki + olay + zorunlu eylem; satırdaki sayının değişmesi yalnız text'i değiştirir."""
    out = {}
    for sid, s in ix.sources.items():
        facts = sorted({' '.join(filter(None, (f['rel'], f['event'], f['conf'], (f.get('act') or {}).get('said', '')))) for f in s['facts']})
        out[sid] = {'name': s['name'], 'text': hashlib.md5('\n'.join(s.get('text') or []).encode()).hexdigest(), 'facts': facts}
    return {'version': ix.version, 'sources': out}


def compare(old, new):
    """Kalkan, yeni, yalnız metni değişen ve mekaniği değişen parçalar; mekaniği değişenler için etkilenen eşler."""
    a, b = old['sources'], new['sources']
    users = {}
    for sid, s in b.items():
        for fact in s['facts']:
            rel, event = fact.split(' ')[:2]
            users.setdefault((rel, event), set()).add(sid)
    changed = []
    for sid in sorted(set(a) & set(b), key=lambda i: b[i]['name']):
        lost, came = [sorted(set(x) - set(y)) for x, y in ((a[sid]['facts'], b[sid]['facts']), (b[sid]['facts'], a[sid]['facts']))]
        if lost or came:
            touched = set()
            for rel, event in {tuple(f.split(' ')[:2]) for f in lost + came}:
                sides = ('requires', 'consumes', 'triggers_on', 'scales') if rel == 'produces' else ('produces',)
                touched |= {i for side in sides for i in users.get((side, event), ()) if i != sid}
            changed.append({'name': b[sid]['name'], 'lost': lost, 'came': came, 'touched': len(touched)})
    return {'versions': (old['version'], new['version']), 'gone': sorted(a[i]['name'] for i in set(a) - set(b)), 'new': sorted(b[i]['name'] for i in set(b) - set(a)),
            'text': sum(1 for i in set(a) & set(b) if a[i]['text'] != b[i]['text'] and a[i]['facts'] == b[i]['facts']), 'changed': changed}


def tell(got):
    print(f'\nMekanik ilişkiler: oyun {got["versions"][0]} -> {got["versions"][1]}; {len(got["changed"])} parçanın mekaniği değişti, {got["text"]} parçanın yalnız metni ya da sayısı değişti, '
          f'{len(got["gone"])} parça kalktı (ilişkileri artık geçersiz, hiçbir ekranda çıkmaz), {len(got["new"])} yeni parça.')
    if got['gone']:
        print('  kalkan: ' + ', '.join(got['gone'][:15]) + (' …' if len(got['gone']) > 15 else ''))
    for row in got['changed'][:25]:
        print(f'  {row["name"]}: ' + '; '.join(filter(None, (row['lost'] and 'artık yok: ' + ', '.join(row['lost'][:4]), row['came'] and 'yeni: ' + ', '.join(row['came'][:4])))) + f'  ({row["touched"]} parçayla olası bağı yeniden değerlendirildi)')
    if len(got['changed']) > 25:
        print(f'  … (+{len(got["changed"]) - 25} parça daha)')


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--kaydet')
    parser.add_argument('--karsilastir')
    args = parser.parse_args()
    import server
    now = picture(server.EXPLORER.ix)
    if args.kaydet:
        Path(args.kaydet).write_text(json.dumps(now, ensure_ascii=False), encoding='utf-8')
    if args.karsilastir:
        tell(compare(json.loads(Path(args.karsilastir).read_text(encoding='utf-8')), now))


if __name__ == '__main__':
    main()
