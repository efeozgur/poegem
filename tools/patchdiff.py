"""Güncelleme farkını sitede göstermek için data/changes.json üretir.

update_data.py her veri güncellemesinde çağırır. Elle, yedekten kıyaslayarak da çalışır:
    python -I tools/patchdiff.py --old data/yedek/20261224-101624 --game 1.0.1

Yalnız oyuncunun görebileceği değişiklikler yazılır (stat satırı, açıklama, maliyet, etiket,
kalite, gereksinim). PoB'un iç alanlarındaki gürültü ("diğer") ve uyumlu support listesi
kaymaları yazılmaz. Metinler İngilizce kalır; sunucu/arayüz oyun metni gibi çevirir.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
MAX_LINES = 8          # bir değişiklikte gösterilecek en fazla satır
COST_KEYS = ('costMana', 'costLife', 'costES', 'cooldown', 'storedUses', 'reservationMana',
             'manaMultiplier', 'critChance', 'damageEffectiveness', 'attackSpeedMultiplier')


def read(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def clip(lines):
    lines = list(lines)
    return lines[:MAX_LINES] + ([f'… (+{len(lines) - MAX_LINES})'] if len(lines) > MAX_LINES else [])


def level_pick(levels, max_level):
    """Karşılaştırılacak seviyeler: en yüksek (oyuncunun baktığı) ve 1."""
    return [str(l) for l in sorted({max_level, 1}, reverse=True)]


def gem_diff(old, new):
    """Bir gem'in oyuncuya görünen değişikliklerinin listesi (boşsa değişmemiş sayılır)."""
    out = []
    added, removed = sorted(set(new['tags']) - set(old['tags'])), sorted(set(old['tags']) - set(new['tags']))
    if added or removed:
        out.append({'k': 'tags', 'add': added, 'del': removed})
    if (old['req'], old.get('weapon'), old.get('tier')) != (new['req'], new.get('weapon'), new.get('tier')):
        out.append({'k': 'req', 'old': {'req': old['req'], 'weapon': old.get('weapon'), 'tier': old.get('tier')},
                    'new': {'req': new['req'], 'weapon': new.get('weapon'), 'tier': new.get('tier')}})
    if len(old['effects']) != len(new['effects']):
        return out
    top = new.get('maxLevel') or 20
    for a, b in zip(old['effects'], new['effects']):
        if a['description'] != b['description']:
            out.append({'k': 'desc', 'old': a['description'], 'new': b['description']})
        if a['quality'] != b['quality']:
            out.append({'k': 'quality', 'old': clip(a['quality']), 'new': clip(b['quality'])})
        if len(a['sets']) == len(b['sets']):
            for sa, sb in zip(a['sets'], b['sets']):
                for lvl in level_pick(None, top):
                    la, lb = sa['lines'].get(lvl, []), sb['lines'].get(lvl, [])
                    if la != lb:
                        gone, came = [x for x in la if x not in lb], [x for x in lb if x not in la]
                        out.append({'k': 'stat', 'lvl': int(lvl), 'label': sb.get('label', ''), 'old': clip(gone), 'new': clip(came)})
                        break
        for lvl in level_pick(None, top):
            ia, ib = a['info'].get(lvl, {}), b['info'].get(lvl, {})
            for key in sorted(set(ia) | set(ib)):
                if ia.get(key) != ib.get(key) and key != 'levelRequirement':
                    out.append({'k': 'info', 'lvl': int(lvl), 'stat': key, 'old': ia.get(key), 'new': ib.get(key)})
    return out


def node_diff(old, new):
    if old.get('s') != new.get('s') or old.get('n') != new.get('n'):
        return {'old': clip(old.get('s') or []), 'new': clip(new.get('s') or [])}
    return None


def item_diff(old, new):
    """Katalogda yeni gelen taban eşyalar/unique'ler ve içeriği değişen unique'ler."""
    out = {'new': [], 'changed': []}
    for kind in ('uniques', 'bases'):
        before = {}
        for item in old.get(kind, []):
            before.setdefault(item['name'], item)
        seen = set()
        for item in new.get(kind, []):
            if item['name'] in seen:
                continue
            seen.add(item['name'])
            entry = {'name': item['name'], 'kind': kind, 'slot': item.get('slot', '')}
            if item['name'] not in before:
                out['new'].append(entry)
            elif kind == 'uniques' and before[item['name']].get('lines') != item.get('lines'):
                out['changed'].append(entry)
    return out


def build(old_gems, new_gems, old_nodes, new_nodes, game, extra=None, old_catalog=None, new_catalog=None):
    og = {g['id']: g for g in old_gems}
    ng = {g['id']: g for g in new_gems}
    gems = {}
    for i, g in ng.items():
        if i not in og:
            gems[i] = {'fresh': True}
        else:
            changes = gem_diff(og[i], g)
            if changes:
                gems[i] = {'c': changes}
    nodes = {}
    for i, n in new_nodes.items():
        if i not in old_nodes:
            nodes[i] = {'fresh': True}
        else:
            d = node_diff(old_nodes[i], n)
            if d:
                nodes[i] = d
    items = item_diff(old_catalog or {}, new_catalog or {}) if old_catalog and new_catalog else {'new': [], 'changed': []}
    return {'game': game, 'date': date.today().isoformat(), **(extra or {}), 'gems': gems, 'nodes': nodes, 'items': items}


def write(result):
    (DATA / 'changes.json').write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--old', required=True, help='eski verinin klasörü (ör. data/yedek/...)')
    ap.add_argument('--game', required=True, help='oyun sürümü, ör. 1.0.1')
    ap.add_argument('--pending', default='', help="PoB'da henüz olmayan gem adları, virgülle")
    args = ap.parse_args()
    old = Path(args.old)
    result = build(read(old / 'gems.json', []), read(DATA / 'gems.json', []),
                   read(old / 'tree.json', {}).get('nodes', {}), read(DATA / 'tree.json', {}).get('nodes', {}), args.game,
                   {'pending': [x.strip() for x in args.pending.split(',') if x.strip()]}, read(old / 'catalog.json', {}), read(DATA / 'catalog.json', {}))
    write(result)
    kinds = {}
    for v in result['gems'].values():
        for c in v.get('c', [{'k': 'yeni'}]):
            kinds[c['k']] = kinds.get(c['k'], 0) + 1
    print(f"changes.json: {len(result['gems'])} gem, {len(result['nodes'])} node  {kinds}")


if __name__ == '__main__':
    sys.exit(main())
