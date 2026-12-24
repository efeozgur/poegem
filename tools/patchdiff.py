"""Güncelleme farkını sitede göstermek için data/changes.json üretir.

update_data.py her veri güncellemesinde çağırır. Elle, yedekten kıyaslayarak da çalışır:
    python -I tools/patchdiff.py --old data/yedek/20261224-101624 --game 1.0.1

Yalnız oyuncunun görebileceği değişiklikler yazılır (stat satırı, açıklama, maliyet, etiket,
kalite, gereksinim). PoB'un iç alanlarındaki gürültü ("diğer") ve uyumlu support listesi
kaymaları yazılmaz. Metinler İngilizce kalır; sunucu/arayüz oyun metni gibi çevirir.
"""
import argparse
import json
import re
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


NUM = re.compile(r'\d+(?:\.\d+)?')
# Sayısı artınca oyuncunun aleyhine olan satırlar ("20% less Damage", maliyet, bekleme süresi)
WORSE_WHEN_UP = re.compile(r'\b(less|reduced|reduction|cost|costs|cooldown|penalty|delay)\b', re.I)
# info alanları: sayı artınca iyi / kötü olanlar. Listede olmayan alan renklenmez.
INFO_UP_GOOD = {'baseMultiplier', 'critChance', 'damageEffectiveness', 'storedUses'}
INFO_UP_BAD = {'costMana', 'costLife', 'costES', 'costWard', 'cooldown', 'manaMultiplier', 'attackTime'}


def line_direction(old_lines, new_lines):
    """Değişen satırların yönü: 'buff', 'nerf', 'mixed' ya da None (emin değilsek renk verilmez).

    Yalnız sayısı değişen eşleşen satırlar (aynı cümle, farklı sayı) yorumlanır; eklenen ya da silinen
    cümleler belirsiz sayılır. Cümledeki "less/reduced/cost..." gibi sözcükler artışı olumsuz yapar."""
    if not old_lines or not new_lines or len(old_lines) != len(new_lines):
        return None
    came = {}
    for line in new_lines:
        came.setdefault(NUM.sub('#', line), []).append(line)
    found = set()
    for line in old_lines:
        bucket = came.get(NUM.sub('#', line))
        if not bucket:
            return None
        other = bucket.pop(0)
        diff = [float(b) - float(a) for a, b in zip(NUM.findall(line), NUM.findall(other)) if float(a) != float(b)]
        if not diff or len({d > 0 for d in diff}) > 1:
            return None
        found.add('nerf' if (diff[0] > 0) == bool(WORSE_WHEN_UP.search(line)) else 'buff')
    return found.pop() if len(found) == 1 else 'mixed'


def info_direction(stat, old, new):
    if not isinstance(old, (int, float)) or not isinstance(new, (int, float)) or old == new:
        return None
    if stat in INFO_UP_GOOD:
        return 'buff' if new > old else 'nerf'
    if stat in INFO_UP_BAD:
        return 'nerf' if new > old else 'buff'
    return None


def overall(changes):
    """Gem'in genel yönü. Belirsiz bir stat/değer değişikliği varsa genel renk verilmez."""
    decided, unsure = set(), False
    for c in changes:
        if c['k'] not in ('stat', 'info', 'quality'):
            continue
        if c.get('dir'):
            decided.add(c['dir'])
        else:
            unsure = True
    if unsure or not decided:
        return None
    return decided.pop() if len(decided) == 1 else 'mixed'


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
            out.append({'k': 'quality', 'old': clip(a['quality']), 'new': clip(b['quality']), 'dir': line_direction(a['quality'], b['quality'])})
        if len(a['sets']) == len(b['sets']):
            for sa, sb in zip(a['sets'], b['sets']):
                for lvl in level_pick(None, top):
                    la, lb = sa['lines'].get(lvl, []), sb['lines'].get(lvl, [])
                    if la != lb:
                        gone, came = [x for x in la if x not in lb], [x for x in lb if x not in la]
                        out.append({'k': 'stat', 'lvl': int(lvl), 'label': sb.get('label', ''), 'old': clip(gone), 'new': clip(came), 'dir': line_direction(gone, came)})
                        break
        for lvl in level_pick(None, top):
            ia, ib = a['info'].get(lvl, {}), b['info'].get(lvl, {})
            for key in sorted(set(ia) | set(ib)):
                if ia.get(key) != ib.get(key) and key != 'levelRequirement':
                    out.append({'k': 'info', 'lvl': int(lvl), 'stat': key, 'old': ia.get(key), 'new': ib.get(key), 'dir': info_direction(key, ia.get(key), ib.get(key))})
    return out


def node_diff(old, new):
    if old.get('s') != new.get('s') or old.get('n') != new.get('n'):
        before, after = old.get('s') or [], new.get('s') or []
        # Yalnız değişen satırlar gösterilir ve yorumlanır; değişmeyen satır "Önce / Şimdi" kutularını şişirirdi.
        gone, came = [x for x in before if x not in after], [x for x in after if x not in before]
        if not gone and not came:
            gone, came = before, after
        return {'old': clip(gone), 'new': clip(came), 'dir': line_direction(gone, came)}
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
            gems[i] = {'fresh': True, 'name': g['name']}
        else:
            changes = gem_diff(og[i], g)
            if changes:
                gems[i] = {'c': changes, 'dir': overall(changes), 'name': g['name']}
    nodes = {}
    for i, n in new_nodes.items():
        if i not in old_nodes:
            nodes[i] = {'fresh': True, 'name': n.get('n', ''), 'type': n.get('t', '')}
        else:
            d = node_diff(old_nodes[i], n)
            if d:
                nodes[i] = {**d, 'name': n.get('n', ''), 'type': n.get('t', '')}
    items = item_diff(old_catalog or {}, new_catalog or {}) if old_catalog and new_catalog else {'new': [], 'changed': []}
    return {'game': game, 'date': date.today().isoformat(), **(extra or {}), 'gems': gems, 'nodes': nodes, 'items': items}


def merge(existing, new):
    """Aynı oyun sürümünde ikinci bir güncelleme (ör. hotfix): önceki fark silinmez, yenisi üstüne eklenir.

    Örtüşen gem/node'da yeni değerler geçerli olur; ilk güncellemede 'yeni' olan, sonra değişse bile 'yeni' kalır."""
    out = dict(new)
    out['date'] = existing.get('date', new['date'])
    for key in ('gems', 'nodes'):
        merged = dict(existing.get(key) or {})
        for i, value in (new.get(key) or {}).items():
            merged[i] = {**value, 'fresh': True} if merged.get(i, {}).get('fresh') else value
        out[key] = merged
    items = {'new': [], 'changed': []}
    for kind in items:
        seen = set()
        for item in (existing.get('items') or {}).get(kind, []) + (new.get('items') or {}).get(kind, []):
            if item['name'] not in seen:
                seen.add(item['name'])
                items[kind].append(item)
    out['items'] = items
    return out


def write(result, merge_same_version=False):
    """data/changes.json (en yeni) ve data/changes/<sürüm>.json (arşiv, sürüm başına bir dosya)."""
    archive = DATA / 'changes' / f"{result['game']}.json" if result.get('game') else None
    if merge_same_version and archive and archive.exists():
        result = merge(read(archive, {}), result)
    body = json.dumps(result, ensure_ascii=False, separators=(',', ':'))
    (DATA / 'changes.json').write_text(body, encoding='utf-8')
    if archive:
        archive.parent.mkdir(exist_ok=True)
        archive.write_text(body, encoding='utf-8')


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
