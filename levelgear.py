"""Seviyeye göre eşya (Atölye ve Build Çözümleyici, op: levelgear): yüksek seviyeli bir build'in eşyalarına, senin seviyende en çok benzeyenler.

Her yuva için asıl eşyanın satırları tek tek okunur: satır Rare eşyada çıkabiliyor mu, senin seviyende en yüksek hangi kademesi var, build'de ne işe yarıyor (gearadvisor.judge).
Kademe verisi data/items.json'dan (mod seviyesi), taban ve unique seviyesi katalogdan gelir. Mekanik kuralı burada YOKTUR. Fiyat ve güç söylenmez; verisi olmayan seviye tahmin edilmez.
"""
import re

from gearadvisor import ELEMENTS, HANDS, SEQUENCE, SLOT_NAME, TYPE_SLOT, WORN, amount, resists, shape

WEIGHT = {'must': 5, 'high': 4, 'useful': 3, 'maybe': 1}       # benzerlik sırası için: build'e en çok işleyen satır önce korunur
ATTRIBUTES = ('Strength', 'Dexterity', 'Intelligence')
ENOUGH = 3                                                     # bundan azını paylaşan unique "benzer" sayılmaz


def minus(line):
    """Satır bir şey eksiltiyor mu ("-20% to ..."): benzerlik ve arama için sayılmaz. "reduced" ayrıdır: "Hits against you have reduced ..." yarar."""
    return line.startswith('-')


def split(line):
    """Birkaç direnci ya da niteliği birden veren satırın tek tek karşılıkları: Rare eşyada birleşiği çıkmıyorsa onlar aranır."""
    found = [el for el in ELEMENTS if resists([line])[el] > 0]
    names = [f'+1% to {el.title()} Resistance' for el in found]
    if re.match(r'^\+\S+ to ', line) and '%' not in line:
        names += [f'+1 to {name}' for name in ATTRIBUTES if name in line or 'all Attributes' in line]
    return names if len(names) > 1 else []


class LevelGear:
    def __init__(self, advisor):
        self.a, self.d = advisor, advisor.d
        self.index = {}                                        # yuva -> {satır kalıbı: [(mod, satırın sırası)]}
        for key, info in advisor.slots.items():
            into = self.index[key] = {}
            for mod in info['mods']:
                for i, part in enumerate(self.parts(mod['tiers'][-1])):
                    into.setdefault(shape(part), []).append((mod, i))
            for rows in into.values():
                rows.sort(key=lambda r: len(self.parts(r[0]['tiers'][-1])))      # tek satırlı mod, iki satırı birden veren moddan önce

    @staticmethod
    def parts(tier):
        return [part for text in (tier['text'], *tier.get('more', ())) for part in text.split('\n')]

    def handle(self, request):
        """{op: 'levelgear', level}: {level, rows: [yuva]}. Seviye 1-100 değilse ValueError (400)."""
        level = request.get('level')
        if not isinstance(level, int) or isinstance(level, bool) or not 1 <= level <= 100:
            raise ValueError('seviye')
        body = {k: v for k, v in request.items() if k != 'level'}
        c = self.a.look(body)
        load = self.a.ready({k: v for k, v in body.items() if k not in ('op', 'gear')}).get('loadout') or {}
        worn = {slot: load.get(slot) for slot in HANDS} | {i.get('part'): i for i in load.get('items') or [] if isinstance(i, dict)}
        rows = [self.slot(slot, worn[slot], level, c) for slot in SEQUENCE[''] if worn.get(slot)]
        return {'level': level, 'main': c['main'] and c['main']['name'], 'rows': [r for r in rows if r]}

    def slot(self, slot, raw, level, c):
        item, a, lang = self.d.item(raw), self.a, c['lang']
        if not item:
            return None
        base = self.d.bases.get(item['base'])
        key = WORN.get(slot) or TYPE_SLOT.get(item['type'], '') or (a.base_key(base) if base else '')
        if key not in a.slots:
            return None
        info, on, unique = a.slots[key], a.armour_kind(base) if base else '', item['name'] in self.d.uniques
        lines, seen = [], set()
        for line in item['lines']:
            row = self.line(line, key, on, unique, level, c)
            pieces = [self.line(x, key, on, unique, level, c, amount(line)) for x in split(line)] if row['state'] == 'special' else []
            for r in [{**x, 'cls': row['cls'] if row['cls'] in WEIGHT else x['cls'], 'of': row['line']} for x in pieces if x['state'] in ('ok', 'late')] or [row]:
                if (mark := (shape(r['raw']), r['state'])) not in seen:                # aynı satır iki kez (rün + mod) bir kez aranır
                    seen.add(mark)
                    lines.append(r)
        need = item['level'] or 0
        return {'slot': slot, 'name': SLOT_NAME[slot][1 if lang == 'en' else 0], 'item': item['name'], 'base': item['base'], 'unique': unique, 'need': need,
                'now': 0 < need <= level and not any(r['high'] for r in lines), 'lines': sorted(lines, key=lambda r: (r['state'] != 'ok', -WEIGHT.get(r['cls'], 0))),
                'bases': self.bases(slot, key, item, base, on, level, c), 'uniques': self.uniques(slot, key, item, lines, level, c), 'cat': info['cat'], 'group': info['group'], 'avoid': [x for row in a.avoid(c, slot) for x in row['ids']]}

    def line(self, line, key, on, unique, level, c, have=None):
        """Asıl eşyanın bir satırı senin seviyende: ok (kademesi var) · late (ilk kademesi daha yüksek) · base (tabandan gelir) · special (Rare'de çıkmaz) · cost (eksiltir). have: bölünmüş satırın değeri."""
        a, judged = self.a, self.a.judge(line, c, key, self.a.is_local(line, key))
        grant = line.startswith('Grants Skill') or line in a.ix.keystones
        out = {'line': a.text(line, c['lang']), 'raw': line, 'cls': 'high' if grant and judged['cls'] == 'none' else judged['cls'], 'why': '' if grant else judged['why'], 'tier': None, 'from': None, 'high': False}
        if minus(line):
            return {**out, 'state': 'cost'}
        found = None
        for mod, i in self.index[key].get(shape(line), ()):
            tiers = [t for t in mod['tiers'] if not on or not t['on'] or on in t['on']]
            if tiers and (found is None or tiers[0]['lvl'] < found[1][0]['lvl'] and len(self.parts(tiers[0])) == len(self.parts(found[1][0]))):
                found = mod, sorted(tiers, key=lambda t: t['lvl']), i
        if not found:
            return {**out, 'state': 'base' if line.startswith('Grants Skill') and not unique or a.known.get(shape(line)) == 'implicit' else 'special'}
        _, tiers, i = found
        part = lambda t: self.parts(t)[i]
        have = abs(amount(line) if have is None else have)
        held = [t for t in tiers if (a.low(part(t)) or 0) <= have + .01]
        out['high'] = not unique and bool(held) and held[-1]['lvl'] > level          # elindeki değer senin seviyende çıkmayan bir kademeden
        open_ = [t for t in tiers if t['lvl'] <= level]
        if not open_:
            return {**out, 'state': 'late', 'from': tiers[0]['lvl']}
        top, floor = open_[-1], open_[max(0, len(open_) - 2)]                         # arama alt değeri bir alt kademeden: en iyi kademe düşük seviyede çok seyrek satılır
        ids, low = top['trade'], a.low(part(floor))
        return {**out, 'state': 'ok', 'tier': {'line': a.text(part(top), c['lang']), 'lvl': top['lvl'], 'min': None if low is None else min(low, have) if have else low, 'stat': ids[i] if len(ids) == len(self.parts(top)) else ids[0] if ids and not i else None}}

    def bases(self, slot, key, item, base, on, level, c):
        """Aynı türden, seviyene uyan en iyi üç taban: önce asıl tabanın kendi satırını taşıyan, sonra en yüksek seviyeli."""
        a, own = self.a, {shape(x) for x in (base or {}).get('lines') or ()}
        out = []
        for row in self.d.bases.values():
            need = (row['req'] or {}).get('level') or 0
            if a.base_key(row) != key or need > level or not need and key in ('ring', 'amulet', 'belt') or a.armour_kind(row) != on or row['name'].startswith('Runeforged'):
                continue
            same = len(own & {shape(x) for x in row['lines']})
            if key in ('ring', 'amulet', 'belt', 'o_quiver') and own and not same:          # takıda tabanın değeri kendi satırıdır
                continue
            out.append(((-same, -need, row['name']), row, need))
        rows = []
        for _, row, need in sorted(out, key=lambda r: r[0])[:12]:
            if not a.b.gate.light(c, self.d.item({'base': row['name']}), slot):
                rows.append({'name': row['name'], 'level': need, 'req': {k: v for k, v in (row['req'] or {}).items() if k != 'level' and v}, 'lines': [a.text(x, c['lang']) for x in row['lines']], 'same': row is base})
            if len(rows) == 3:
                break
        return rows

    def uniques(self, slot, key, item, lines, level, c):
        """Seviyende takılabilen ve asıl eşyanın işe yarayan satırlarından en az birini taşıyan unique'ler, en çok benzeyen önce."""
        a, out = self.a, []
        want = {}
        for r in lines:
            points = r['state'] != 'cost' and WEIGHT.get(r['cls'], 0) * (2 if r['state'] == 'special' else 1)
            if points:
                for text in (r['raw'], *([r['of'][0]] if r.get('of') else ())):
                    want[shape(text)] = max(points, want.get(shape(text), 0))
        for u in self.d.uniques.values():
            got = self.d.item({'name': u['name']}) if u['name'] != item['name'] and u['name'] not in c['ban'] else None
            if not got or (got['level'] or 0) > level or (TYPE_SLOT.get(got['type'], '') if slot in HANDS else u['slot']) != key:
                continue
            shared = [line for line in u['lines'] if shape(line) in want and not minus(line)]
            score = sum(want[s] for s in {shape(x) for x in shared})
            if score >= ENOUGH:
                out.append((-score, not got['level'], -(got['level'] or 0), u['name'], u, got, shared))
        rows = []
        for _, _, _, _, u, got, shared in sorted(out, key=lambda r: r[:4])[:9]:
            if not a.b.gate.light(c, got, slot):
                rows.append({'name': u['name'], 'base': u['base'], 'level': got['level'] or None, 'shared': [a.text(x, c['lang']) for x in shared]})
            if len(rows) == 3:
                break
        return rows
