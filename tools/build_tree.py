"""GGG'nin resmi pasif ağaç verisinden data/tree.json üretir (yalnız standart kütüphane)."""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from describe import clean  # noqa: E402

COMMIT = '1a72b08b75823aae3110523a81f164a99511e7e7'  # 1a72b08b75
BASE = f'https://raw.githubusercontent.com/grindinggear/poe2-skilltree-export/{COMMIT}/'
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data' / 'raw' / ('tree-' + COMMIT[:10])
ASSETS = ROOT / 'data' / 'tree'
OUT = ROOT / 'data' / 'tree.json'


def fetch(rel, folder=RAW):
    path = folder / Path(rel).name
    if not path.exists():
        with urllib.request.urlopen(BASE + rel, timeout=90) as r:
            body = r.read()
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return path


def lines(stats):
    return [c for s in stats or [] for c in (clean(x) for x in s.split('\n')) if c]


def node_type(node):
    if 'classStartIndex' in node:
        return 'classStart'
    for key, name in (('isAscendancyStart', 'ascStart'), ('isKeystone', 'keystone'), ('isNotable', 'notable'),
                      ('isJewelSocket', 'jewel'), ('isMastery', 'mastery')):
        if node.get(key):
            return name
    return 'small'


def override(data):
    return {'n': clean(data.get('name', '')), 's': lines(data.get('stats')), 'i': data.get('icon')}


def main():
    data = json.loads(fetch('data.json').read_text(encoding='utf-8'))
    raw = {k: v for k, v in data['nodes'].items() if k != 'root'}
    nodes = {}
    for key, v in raw.items():
        node = {'n': clean(v.get('name', '')), 'x': v['x'], 'y': v['y'], 't': node_type(v),
                's': lines(v.get('stats')), 'i': v.get('icon')}
        extra = {
            'a': v.get('ascendancyId'), 'attr': v.get('isGenericAttribute'), 'free': v.get('isFree'),
            'pts': v.get('grantedPassivePoints'), 'starts': v.get('classStartIndex'),
            'parent': str(v['multipleChoiceParent']) if v.get('isMultipleChoiceOption') else None,
        }
        if 'unlockConstraint' in v:
            constraint = v['unlockConstraint']
            extra['req'] = {'nodes': [str(x) for x in constraint.get('nodes', [])], 'a': constraint.get('ascendancy')}
        granted = v.get('grantedSkill')
        if granted:   # gem listesinde olmayan skill'in metni yalnız burada (Mekanik Keşfi okur)
            text = [granted.get('secDescrText') or '']
            text += [x for tab in granted.get('gemTabs') or [] for page in tab.get('pages') or [] for x in page.get('stats') or []]
            extra['skill'] = {'n': clean(granted.get('typeLine', '')), 's': lines(text)}
        if 'variantEffects' in v:
            extra['variants'] = [{'node': str(e['effect']), 's': lines(e['stats'])} for e in v['variantEffects']]
        node.update({k: x for k, x in extra.items() if x is not None})
        nodes[key] = node

    edges, seen = [], set()
    for key, v in raw.items():
        arcs = {c['to']: c for c in v.get('connections', [])}
        for target in v.get('out', []):
            pair = frozenset((key, target))
            if target not in raw or pair in seen:
                continue
            seen.add(pair)
            w, arc = raw[target], arcs.get(target)
            edge = [key, target]
            if arc and 'orbitX' in arc:
                edge += [arc['orbitX'], arc['orbitY']]
            elif not arc and v['group'] == w['group'] and v['orbit'] == w['orbit'] and v['orbit']:
                group = data['groups'][str(v['group'])]
                edge += [group['x'], group['y']]
            edges.append(edge)

    # Bağlantısı olmayan node'lar ağaçtan alınamaz (jewel / anoint kaynaklı); haritaya konmaz.
    linked = {k for edge in edges for k in edge[:2]}
    nodes = {k: v for k, v in nodes.items() if k in linked or v['t'] in ('mastery', 'classStart')}

    overrides = data['skillOverrides']
    classes = []
    for index, c in enumerate(data['classes']):
        if not c.get('ascendancies'):
            continue  # henüz oyunda olmayan sınıflar
        start = next(k for k, v in raw.items() if index in v.get('classStartIndex', []))
        ascendancies = []
        for a in c['ascendancies']:
            asc_start = next((k for k, v in raw.items() if v.get('isAscendancyStart') and v.get('ascendancyId') == a['id']), None)
            if a.get('name') and asc_start:
                pairs = a.get('overridePairs') or {}
                ascendancies.append({'id': a['id'], 'name': a['name'], 'start': asc_start,
                                     'overrides': {k: override(overrides[str(x)]) for k, x in pairs.items()} if pairs else {}})
        # Sınıf resmi: sayfadaki Class0 karesi ana sınıfın, diğerleri ascendancy'lerin resmidir.
        sheet = 'background-' + c['name'].lower()
        meta = json.loads(fetch(f'assets/{sheet}.json').read_text(encoding='utf-8'))
        fetch(f'assets/{sheet}.webp', ASSETS)
        frame = meta['frames'][f"class{c['name']}:Class0"]['frame']
        classes.append({'art': {'file': f'{sheet}.webp', 'rect': [frame[k] for k in 'xywh']},
                        'index': index, 'name': c['name'], 'start': start, 'asc': ascendancies,
                        'overrides': {k: override(overrides[str(x)]) for k, x in (c.get('overridePairs') or {}).items()}})

    attributes = [override(overrides[k]) for k in ('26297', '14927', '57022')]

    sprites = {}
    for sheet in ('skills', 'skills-disabled', 'frame'):
        meta = json.loads(fetch(f'assets/{sheet}.json').read_text(encoding='utf-8'))
        fetch(f'assets/{sheet}.webp', ASSETS)
        sprites[sheet] = {name: [f['frame'][k] for k in 'xywh'] for name, f in meta['frames'].items()}

    OUT.write_text(json.dumps({'nodes': nodes, 'edges': edges, 'classes': classes, 'attributes': attributes,
                               'sprites': sprites}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')

    # Denetim: her sınıftan alınabilir tüm node'lara ulaşılabiliyor mu?
    graph = {k: set() for k in nodes}
    for a, b, *_ in edges:
        graph[a].add(b)
        graph[b].add(a)
    print(f'{len(nodes)} node, {len(edges)} bağlantı -> {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)')
    for c in classes:
        for a in c['asc']:
            reached, todo = {c['start']}, [c['start']]
            while todo:
                for n in graph[todo.pop()]:
                    node = nodes[n]
                    if n not in reached and node['t'] not in ('mastery', 'classStart') and node.get('a') in (None, a['id']):
                        reached.add(n)
                        todo.append(n)
            missing = [n for n, node in nodes.items() if n not in reached and node['t'] not in ('mastery', 'classStart')
                       and node.get('a') in (None, a['id'])]
            print(f'  {c["name"]:10} {a["name"]:22} ulaşılan {len(reached):5}  ulaşılamayan {len(missing):3}  '
                  + ', '.join(nodes[n]['n'] for n in missing[:4]))
    print('ikon sayfasında bulunamayan:', sum(
        1 for n in nodes.values() if n['t'] in ('small', 'notable', 'keystone')
        and not any(name.endswith(':' + (n['i'] or '')) for name in sprites['skills'])))
    print('sprite ön ekleri:', sorted({k.split(':')[0] for s in sprites.values() for k in s}))


if __name__ == '__main__':
    main()
