"""Hasar Danışmanı (Build Atölyesi > Hasar): hasar nereden geliyor, ne sınırlıyor, bir sonraki doğru adım ne.

Ayrı bir mekanik motoru DEĞİLDİR. Build'i Bench.setup / Advisor.look okur, satırın kime işlediğini linerules söyler, dönüşümü discovery hesaplar, bağları mechanics.Index kurar.
Burada yalnız şunlar vardır: skill'i hasar BİLEŞENLERİNE ayırmak, her satırı bileşenin bir KATMANINA koymak (scalerules) ve yalnız bilinenlerle kısmi hesap.

Dürüstlük kuralları: gem seviyesi, düşman direnci, patlama sayısı, saniyedeki isabet yazılmadıysa varsayılmaz; DPS söylenmez; koşullu satır sayıya katılmaz, ayrı gösterilir.
Bir satırın GÖRELİ katkısı (gain) skill çarpanından bağımsızdır, bu yüzden gem seviyesi bilinmese de doğru söylenebilir.
"""
import json
import functools
import re

import conditions
import discovery
import gearadvisor
import linerules
import mechrules
import relevance
import scalerules as rules
from discovery import DAMAGE, ELEMENTAL

STATES = {'yes': ('İşliyor', 'Works'), 'cond': ('Koşullu', 'Conditional'), 'wait': ('Şartı yok', 'Requirement missing'), 'no': ('İşlemiyor', 'Does not apply'), 'open': ('Doğrulanamadı', 'Not confirmed')}
PICKS = ('low', 'value', 'high')
DOTS = {'ignite': (('Fire',), 20, 5, 'Ignite'), 'poison': (('Physical', 'Chaos'), 20, 4, 'Poison'), 'bleed': (('Physical',), 30, 8, 'Bleeding')}       # başlatan Hit'in saniyede %'si, süre (data/keywords.json; test eder)
WEAPON_WORD = {'Bow': ('Bow',), 'Crossbow': ('Crossbow',), 'Mace': ('One Hand Mace', 'Two Hand Mace'), 'Spear': ('Spear',), 'Sword': ('One Hand Sword', 'Two Hand Sword'), 'Axe': ('One Hand Axe', 'Two Hand Axe'), 'Flail': ('Flail',),
               'Dagger': ('Dagger',), 'Quarterstaff': ('Quarterstaff',), 'Quarterstaves': ('Quarterstaff',), 'Claw': ('Claw',), 'Wand': ('Wand',), 'Staff': ('Staff',), 'Talisman': ('Talisman',)}
_WITH = re.compile(r"\bwith (?:an? )?((?:One[- ]Hand(?:ed)? |Two[- ]Hand(?:ed)? )?(?:Melee )?(?:Weapons?|" + '|'.join(f'{w}s?' for w in WEAPON_WORD) + r")|Unarmed)\b|^(?:\S+ )*?(?:increased|more|to|for) (?:Damage for )?(Bow|Crossbow|Mace|Spear|Sword|Axe|Flail|Dagger|Quarterstaff) (?:Skills?|Attacks?|Damage)")
# Zincirde halka sayılan olaylar: hepsi ortak durum ya da ortada duran nesne. "hit", "attack", hasar türü gibi her skill'de olanlar bağ sayılmaz.
LINKS = (mechrules.LASTING | {'shatter', 'freeze', 'corpse'}) - {'spirit', 'max_mana', 'energy_shield', 'flask', 'charm', 'stun'}
CLEAR_ONLY = {'shatter', 'kill', 'enemy_dies', 'killing_blow', 'corpse', 'kill_explosion', 'culling'}          # ölen düşman isteyen olaylar: tek boss'ta beklenmez
GIVES = re.compile(r'\bgrants?\b|^You\b|^Empowered |^Non-Channelling |^(?:Your |All )?(?:Attacks|Spells) ')
MAX_OPPS, MAX_STEPS = 8, 5
OPS = ('damage', 'damagevs', 'damagetry', 'damagenodes')


def pct(n):
    return f'{round(n, 1):g}'


@functools.lru_cache(maxsize=30000)
def critless(line):
    return bool(re.search(r'(?:cannot deal|never deal|Cannot) Critical(?:ly)? Hit', line, re.I))


class Scaling:
    def __init__(self, bench, gear, stones, decoder, data):
        self.b, self.d, self.ix, self.gear, self.stones, self.dec = bench, bench.d, bench.ix, gear, stones, decoder
        self.gems, self.version = data.get('gems') or {}, data.get('version') or ''
        self.heads = {}                                            # maddeli satır -> başlığı
        for text in [n.get('s') or [] for n in (self.d.tree.get('nodes') or {}).values()]:
            head = ''
            for line in [x for block in text for x in str(block).split('\n')]:
                head = line if line.endswith(':') else head
                if head and re.match(r'[•·]', line):
                    self.heads[line] = head

    def handle(self, request):
        return {'damage': self.report, 'damagevs': self.versus, 'damagetry': self.trial, 'damagenodes': self.nodes}[request['op']](request)

    # ---------- build'in okunması ----------
    def look(self, request, report=None, only=None):
        """report: aynı build'in hazır değerlendirmesi (yalnız bir parça denenirken ana skill ve pasifler oradan okunur; öneri listeleri yeniden kurulmaz).
        only: yalnız ana skill'in ve bu kimliklerin hasar parçaları kurulur (tek sayıya bakılan denemeler)."""
        c = self.gear.look({k: v for k, v in request.items() if k not in ('supports', 'pick', 'before', 'after')}, report=report)
        held = request.get('_held')                               # açık sayılan dövüş koşulları (boss.py); yoksa hiçbir koşul karşılanmış sayılmaz
        c['verdicts'], c['assume'] = {}, {k: v for k, v in held.items() if isinstance(v, int) and 0 < v <= 99} if isinstance(held, dict) else {}
        c['rows'] = {False: self.lines(c, False), True: self.lines(c, True)}
        c['comps'] = [comp for p in c['picks'] + c['given'] if only is None or p['s']['id'] in only or c['main'] and p['s']['id'] == c['main']['id'] for comp in self.components(p, c)]
        return c

    def lines(self, c, second):
        """[(ad, satır, nerede, yerel mi)]. Pasifler node node okunur: aynı küçük pasiften üç tane almak üç kez sayılır (Bench onları tek satırda birleştirir)."""
        load, out = c['load'], []
        hand = load['main2' if second else 'main']
        wear = [i for i in self.d.worn(load, second) if i['slot'] != 'tree']
        seen = {(name, line) for name, line in self.d.lines(load, second)}
        for item in wear:
            for line in item['lines']:
                if (item['name'], line) in seen:
                    out.append((item['name'], line, 'gear', item is hand and self.gear.is_local(line, 'w_')))
        nodes, char = self.d.tree.get('nodes') or {}, c['char']
        for i in c['report'].get('nodes') or []:
            for block in self.b.node_lines(i, char):
                out += [(nodes[i]['n'], line, 'tree', False) for line in block.split('\n') if line]
        worn = {(name, line) for name, line, _, _ in out}
        return out + [(name, line, 'rule', False) for name, line in self.d.lines(load, second) if (name, line) not in worn and name in self.ix.keystones]        # eşyanın verdiği Keystone'un kuralları

    def weapon(self, s, load):
        """(silah, ikinci set mi, neden kullanılamaz)."""
        need = s['weapon']
        for key in ('main', 'main2'):
            w = load[key]
            if w and (not need or discovery.usable(need, w['type']) == 'yes') and not (load['main2'] and self.d.barred(s, load, key == 'main2')):
                return w, key == 'main2', ''
        return (load['main'] if not need else None), False, need or ''

    # ---------- bileşenler ----------
    def components(self, p, c):
        s = p['s']
        gem, t, out = self.d.gems[s['gem']], c['t'], []
        out += self.parts(gem, s, p, c, (p.get('lv') or {}).get('level'), '')
        for i in p['supports']:                                   # support'un içindeki ayrı skill: kendi çarpanı, kendi koşulu olan ayrı bir hasardır
            if i in s['supports'] and len(self.d.gems[i]['effects']) > 1:
                out += self.parts(self.d.gems[i], s, p, c, None, i)
        main = c['main'] and s['id'] == c['main']['id']
        hits = [x for x in out if x['hit'] and x['types']]
        out += self.ailments(hits, s, p, c)
        for x in out:
            x['main'] = bool(main)
        return out

    @staticmethod
    def minion(gem, s):
        return s['type'] == 'Minion' or s.get('who') == 'minion' or bool({'Minion', 'Companion'} & set(gem['tags']))

    def parts(self, gem, s, p, c, level, support):
        t, lang, out = c['t'], c['lang'], []
        weapon, second, lacks = self.weapon(s, c['load'])
        rows = self.gems.get(gem['id']) or []
        spellish = s['type'] == 'Spell'
        twins = [any('attack' in (d.get('flags') or ()) for d in (rows[n].get('sets') if n < len(rows) else ()) or ()) for n in range(len(gem['effects']))]
        for n, effect in enumerate(gem['effects']):
            data = rows[n] if n < len(rows) else {}
            if support and n == 0:
                continue
            info = {}
            if support:                                            # seviye bilgisi tek yerden: Bench.inner_level (takılı olduğu gem'in seviyesi ya da sabit)
                grown = self.b.inner_level(p, data.get('levels') or len(effect.get('levels') or ()))
                level = grown['level']
                info = (effect.get('info') or {}).get(str(level or 1)) or {}
            else:
                grown = p.get('lv') or {'level': level, 'src': 'gem' if level else 'unknown', 'by': ''}
            if support and True in twins[1:] and False in twins[1:] and twins[n] == spellish:       # iki eş parça: skill'in türüne uyan (Attack / Spell) tetiklenir
                continue
            texts = {x.get('label'): x for x in effect['sets']}
            for m, part in enumerate(data.get('sets') or []):
                flags, marks = set(part.get('flags') or ()), set(part.get('marks') or ())
                if part.get('dot') and not any(max(v[2] if isinstance(v[2], list) else [v[2]]) for v in (part.get('base') or {}).values()):       # yalnız zamanla hasar veren parça: vuruş sayısı 0'dır
                    part = {**part, 'hit': False, 'base': None}
                hit = bool(part.get('hit'))
                label = re.sub(r'\s*\(\)', '', part.get('label') or gem['name'])
                loader = 'attack' in flags and not part.get('mult') and not part.get('base') and not part.get('dot')
                if loader and (len(rows) > 1 or len(data['sets']) > 1) or not hit and not part.get('dot') and not part.get('base'):       # mermi doldurma, yalnız etki veren parça
                    continue
                if not flags & {'attack', 'spell'} and not part.get('base') and not part.get('dot') and not part.get('mult'):
                    continue
                kind = 'attack' if 'attack' in flags else 'spell'
                minion = self.minion(gem, s)
                lines = next(iter((texts.get(part.get('label')) or {}).get('lines', {}).values()), [])
                if level:
                    lines = (texts.get(part.get('label')) or {}).get('lines', {}).get(str(level), lines)
                scope = set((effect.get('scope') or ()))
                scope = scope - ({'Area'} if 'area' not in flags else set()) - ({'Projectile', 'ProjectileNumber', 'ProjectileSpeed'} if 'projectile' not in flags else set()) | ({'Area'} if 'area' in flags else set()) | ({'Projectile'} if 'projectile' in flags else set())
                comp = {'id': f'{s["id"]}|{p.get("host") or ""}|{support}|{n}.{m}', 'skill': s['name'], 'source': s['id'], 'by': gem['name'] if support else '', 'part': label if label != gem['name'] else '', 'kind': kind, 'minion': minion,
                        'totem': 'totem' in flags or 'Totem' in gem['tags'], 'hit': hit, 'dot': bool(part.get('dot')), 'ail': '', 'flags': sorted(flags), 'marks': sorted(marks), 'level': level, 'levels': data.get('levels') or 0,
                        'shots': self.at(part.get('shots'), level) if part.get('shots') else None, 'cooldown': s.get('cooldown') or 0 if not support else info.get('cooldown') or 0, 'stored': info.get('storedUses') or 0, 'lv': grown, 'use': 'triggered' if support else s['use'], 'born': 'caused' if n and not support and {'Hit', 'Triggered'} <= set(effect.get('kinds') or ()) else 'self', 'second': second, 'lacks': lacks if kind == 'attack' else '',
                        '_part': part, '_weapon': weapon if kind == 'attack' and not minion and 'own' not in {v[0] for v in (part.get('base') or {}).values()} else None, '_pick': p, '_support': support, '_lines': lines, '_gem': gem,
                        '_skill': {'name': gem['name'], 'type': 'Attack' if kind == 'attack' else 'Spell', 'tags': [x for x in gem['tags'] if not (x == 'AoE' and 'area' not in flags or x == 'Projectile' and 'projectile' not in flags)], 'text': s['text'], 'scope': [frozenset(scope)], 'who': 'minion' if minion else ''}}
                out.append(comp)
                self.flow(comp, c)
        if not out and not support and (self.minion(gem, s)):       # minion'un hasarı kendi verisindedir; bizde yok
            comp = {'id': f'{s["id"]}|{p.get("host") or ""}||minion', 'skill': s['name'], 'source': s['id'], 'by': '', 'part': '', 'kind': 'attack', 'minion': True, 'totem': False, 'hit': True, 'dot': False, 'ail': '', 'flags': [], 'marks': [], 'level': level, 'levels': 0, 'shots': None, 'cooldown': 0, 'stored': 0, 'lv': p.get('lv') or {}, 'use': s['use'],
                    'second': second, 'lacks': '', '_part': {}, '_weapon': None, '_pick': p, '_support': '', '_lines': [], '_gem': gem, '_skill': {'name': gem['name'], 'type': s['type'], 'tags': gem['tags'], 'text': s['text'], 'scope': s.get('scope'), 'who': 'minion'}}
            self.flow(comp, c)
            out.append(comp)
        solo = [x for x in out if not support]
        if len(solo) == 1:
            solo[0]['part'] = ''
        return out

    @staticmethod
    def at(row, level):
        """Seviyeye göre değer; sabitse seviye gerekmez, bilinmiyorsa None."""
        if not isinstance(row, list):
            return row
        if not level or level > len(row):
            return None
        return 1 if row[level - 1] is None else row[level - 1]

    def flow(self, comp, c):
        """Taban -> dönüşüm -> son hasar türleri. comp['base'] = {'source', 'pool': {tür: [en düşük, orta, en yüksek]}, 'known'}."""
        part, weapon, s = comp['_part'], comp['_weapon'], comp['_skill']
        pool, known, source = {k: [0.0, 0.0, 0.0] for k in DAMAGE}, False, 'unknown'
        if comp['minion']:
            source = 'minion'
        elif part.get('base'):
            source, known = 'gem', True
            for kind, (_, low, high) in part['base'].items():
                a, b = self.at(low, comp['level']), self.at(high, comp['level'])
                if a is None or b is None:
                    known = False
                    a, b = (low[0], high[0]) if isinstance(low, list) else (low, high)
                pool[kind] = [(a + b) / 2] * 3
        elif part.get('dot'):
            source, known = 'gem', True
            for kind, row in part['dot'].items():
                v = self.at(row, comp['level'])
                known, v = known and v is not None, v if v is not None else row[0]
                pool[kind] = [v] * 3
        elif comp['kind'] == 'attack':
            source = 'weapon'
            if weapon:
                for n, pick in enumerate(PICKS):
                    mine = {**weapon, 'lines': [re.sub(r'\((-?[\d.]+)-(-?[\d.]+)\)', lambda m: str(rules.number(m.group(0), {'value': 'mid'}.get(pick, pick))), line) for line in weapon['lines']]}
                    base, added, known = discovery.weapon_pool(mine, c['char'].get('mana', 0))
                    for kind in DAMAGE:
                        pool[kind][n] = base[kind] + added[kind]
            if not any(v[1] for v in pool.values()):
                pool['Physical'], known = [1.0] * 3, False
        else:                                                      # spell parçası ama taban hasarı oyun verisinde yok
            for kind in relevance.damage_types(comp['_gem']):
                pool[kind] = [1.0] * 3
        comp['base'] = {'source': source, 'known': known and source not in ('minion', 'unknown'), 'pool': pool}
        own = [m for line in [*comp['_lines'], *([] if comp['_support'] else [e.get('description') or '' for e in comp['_gem']['effects']])] for m in discovery.SKILL_CONVERT.finditer(line)]
        comp['own'] = list(dict.fromkeys(move for m in own for move in discovery.spread(m.group(2), m.group(3), float(m.group(1)))))
        rows = [] if comp['minion'] else [(name, line) for name, line, _, _ in c['rows'][comp['second']]] + self.plugged(comp)
        comp['moves'], comp['only'] = self.moves(comp, rows)
        comp['first'] = list(discovery.shares(discovery.shift(self.column(pool, 1), comp['own'])))
        comp['types'] = list(self.pour(comp, [], 1))
        if not comp['minion']:
            gained = [r for r in self.judged(comp, c) if r['layer'] == 'extra' and r['state'] == 'yes']
            comp['types'] = [k for k in DAMAGE if self.pour(comp, gained, 1).get(k)]

    def texts(self, i):
        """Support'un desteklediği skill'e yazdığı satırlar; içinde ayrı bir skill varsa onun kendi satırları bunlara karışmaz."""
        gem = self.d.gems[i]
        return relevance.lines(gem) if len(gem['effects']) < 2 else relevance.lines({**gem, 'effects': gem['effects'][:1]})

    def plugged(self, comp):
        """Takılı support'ların satırları (yalnız skill'in kendi parçalarına)."""
        p = comp['_pick']
        return [] if comp['_support'] else [(self.d.gems[i]['name'], line) for i in p['supports'] if i in p['s']['supports'] for line in self.texts(i)]

    @staticmethod
    def moves(comp, rows):
        """Eşya / pasif / support dönüşümleri: discovery.convert ile aynı desenler, bu bileşenin türüne göre."""
        moves, used, attack = [], [], comp['kind'] == 'attack'
        for name, line in rows:
            m = discovery.SPELL_CONVERT.search(line)
            if m:
                if not attack and m.group(1) in comp['_gem']['tags']:
                    moves += discovery.spread(m.group(3), m.group(4), float(m.group(2)))
                continue
            for pattern in discovery.ITEM_CONVERT:
                m = pattern.search(line)
                if m:
                    amount, kind, only, to = (*m.groups()[:2], '', m.groups()[2]) if len(m.groups()) == 3 else m.groups()
                    if not (re.search(r'Bleed|Life|Mana|Parry|Minions', line) or 'Spells' in line and attack or linerules.clause(line) or only and not re.search(rf'\b{only}\b', comp['_pick']['s']['weapon'] or '')):
                        moves += discovery.spread(kind and kind.title(), to.title(), discovery.numbers(amount)[0])
                        used.append((name, line))
                    break
        only = set(discovery.DAMAGE) - linerules.denied([line for _, line in rows])
        comp['turned'] = used
        return moves, only

    @staticmethod
    def column(pool, n):
        return {k: v[n] for k, v in pool.items()}

    def pour(self, comp, rows, n):
        """Tabandan son türlere miktar (increased/more yok): (taban + eklenen) -> skill'in dönüşümü -> diğer dönüşümler + ek olarak kazanılan. n: 0 en düşük, 1 orta, 2 en yüksek."""
        base = self.column(comp['base']['pool'], n)
        for r in rows:
            if r['layer'] == 'added' and r['value'] is not None and not r['local']:          # silahın kendi eki tabanın içindedir (weapon_pool)
                for kind in r['types']:
                    base[kind] += r[PICKS[n]]
        first = discovery.shift(base, comp['own'])
        final = discovery.shift(first, comp['moves'])
        for r in rows:
            if r['layer'] == 'extra' and r['value'] is not None and r['to']:
                final[r['to']] += sum(first[k] for k in (r['types'] or DAMAGE)) * r[PICKS[n]] / 100
        final = {k: v if k in comp['only'] else 0 for k, v in final.items()}
        return {k: v for k, v in final.items() if v > 0}

    def ailments(self, hits, s, p, c):
        """Hit'in bıraktığı zamanla hasar ayrı bir bileşendir. Şansı ve kaç tane biriktiği bilinmez; yalnız bir tanesinin tabanı Hit'ten söylenebilir."""
        out = []
        if s['type'] not in ('Attack', 'Spell') or not hits or hits[0]['minion']:
            return out
        effects = {e['event']: e for e in self.d.damage(s, c['load'], c['char'])['effects']}
        plugs = self.plugged(hits[0])
        for event, (kinds, share, secs, name) in DOTS.items():
            row = effects.get(event)
            extra = next(((who, line) for who, line in plugs for f in [linerules.inflicts(line, event)] if f and f['to'] == 'enemy'), None)
            feed = [x for x in hits if set(x['types']) & set(kinds) and not set(x['marks']) & {'no_ailment', {'ignite': 'no_ignite', 'poison': 'no_poison', 'bleed': 'no_bleed'}[event]}]
            sure = row and row['ok'] and (row['from'] != 'natural' or event == 'ignite')
            if not feed or not (sure or extra):
                continue
            by = extra or ((row['by'], row['line']) if row.get('line') else None)
            first = feed[0]
            out.append({**{k: first[k] for k in ('skill', 'source', 'second', 'lacks', 'level', 'lv', 'stored', '_weapon', '_pick', '_support', '_lines', '_gem', '_skill')}, 'id': f'{s["id"]}|{p.get("host") or ""}|ail|{event}', 'by': '', 'part': name, 'kind': 'ailment', 'minion': False, 'totem': first['totem'],
                        'hit': False, 'dot': True, 'ail': event, 'flags': [], 'marks': [], 'levels': 0, 'shots': None, 'cooldown': 0, 'use': 'hit', 'types': [{'ignite': 'Fire', 'poison': 'Chaos', 'bleed': 'Physical'}[event]], 'first': list(kinds), 'own': [], 'moves': [], 'only': set(), 'turned': [],
                        'base': {'source': 'hit', 'known': False, 'pool': {}}, '_feed': [x['id'] for x in feed], '_share': (kinds, share, secs), '_part': {}, 'giver': by, 'natural': not extra and row and row['from'] == 'natural'})
        return out

    # ---------- satır bir bileşene işliyor mu ----------
    def judged(self, comp, c, more=()):
        """Bileşene değen bütün satırlar, katmanıyla. more: [(ad, satır, nerede, yerel)] denenen satırlar."""
        rows = [*c['rows'][comp['second']]] if not comp['minion'] else [r for r in c['rows'][False]]
        rows += [(comp['by'] or comp['skill'], line, 'skill', False) for line in comp['_lines'] if comp['kind'] != 'ailment']
        rows += [(name, line, 'support', False) for name, line in self.supported(comp)] + [(name, line, 'buff', False) for name, line in self.buffs(comp, c)]
        return [r for name, line, where, local in [*rows, *more] for r in [self.verdict(comp, name, line, where, local, c)] if r]

    def buffs(self, comp, c):
        """Diğer skill'lerinin sana verdiği artışlar ("Buff grants ...", "Empowered Attacks ..."): yalnız o skill açıkken ya da kullanılınca."""
        if comp['minion']:
            return []
        if 'buffs' not in c:
            c['buffs'] = [(p['s']['id'], p['s']['name'], line) for p in c['picks'] + c['given'] for e in self.d.gems[p['s']['gem']]['effects'] for part in e['sets'] for lv in [part['lines']] for line in (lv.get(str(p.get('level'))) or next(iter(lv.values()), [])) if GIVES.search(line) and rules.read(line)]
        return [(name, line) for sid, name, line in c['buffs'] if sid != comp['source']]

    def supported(self, comp):
        p = comp['_pick']
        return [(self.d.gems[i]['name'], line) for i in p['supports'] if i in p['s']['supports'] and i != comp['_support'] for line in self.texts(i)]

    def verdict(self, comp, name, line, where, local, c):
        key = (comp['id'], line, where, local)
        if key not in c['verdicts']:
            r = rules.read(line)
            if r:
                state, why = self.applies(comp, line, r, where, local, c)
                r = {**r, 'state': state, 'why': why, 'line': line, 'where': where, 'local': local}
                if state in ('cond', 'wait'):
                    r = self.supposed(comp, line, r, where, local, c) or r
            c['verdicts'][key] = r
        r = c['verdicts'][key]
        return r and {**r, 'from': name}

    def supposed(self, comp, line, r, where, local, c):
        """Koşullu satır, kullanıcı koşulunu açık saydıysa (c['assume']) aynı motorla yeniden okunur: koşul sözü çıkar, "her ... için" sayıyla çarpılır. Perfect Timing'siz oluşmayan parçada o koşul zaten sağlanmıştır."""
        held = {**(c.get('assume') or {}), **({'perfect': 1} if 'perfect' in comp['marks'] else {})}
        got = held and linerules.suppose(line, held)
        q = got and rules.read(got[0])
        if not q:
            return None
        state, why = self.applies(comp, got[0], q, where, local, c)
        if state != 'yes':
            return None
        grown = {k: q[k] * got[1] for k in ('value', 'low', 'high') if isinstance(q.get(k), (int, float))}
        return {**q, **grown, 'state': 'yes', 'why': why, 'line': line, 'where': where, 'local': local, 'held': got[2]}

    def applies(self, comp, line, r, where, local, c):
        """(durum, neden). Sıra: kime -> tür -> kapsam -> silah -> hasar türü -> Hit mi -> koşul."""
        t, lang, layer = c['t'], c['lang'], r['layer']
        no = lambda tr, en: ('no', t(tr, en))
        name = self.title(comp)
        if layer == 'convert':
            on = any(line == x for _, x in comp['turned']) or where == 'skill'
            return ('yes', t('Hasarının türünü değiştirir.', 'It changes the type of your damage.')) if on else no('Bu parçanın hasarını dönüştürmüyor.', 'It does not convert the damage of this part.')
        if local:
            if comp['base']['source'] == 'weapon' if 'base' in comp else comp['_weapon']:
                return 'yes', t('Silahın kendi hasarına zaten dahil; ikinci kez sayılmaz.', 'Already part of the weapon itself; it is not counted a second time.')
            return no('Silahın kendi değerini değiştirir; bu parça silah hasarı kullanmıyor.', 'It changes the weapon itself; this part does not use weapon damage.')
        other = linerules.OTHERS.match(line) and where != 'support'
        if comp['minion']:
            if not re.search(r'\bMinions?\b|\bCompanions?\b|Allies in your Presence', line) and where != 'support':
                return no('Minion\'un hasarına senin satırların işlemez; "Minions ..." yazmalı.', 'Your own lines do not affect the damage of a Minion; the line has to say "Minions ...".')
        elif re.search(r'\bMinions?\b(?! in your)|\bCompanions?\b|^Allies|\bOfferings?\b', line) and not re.search(r'per |for each|if ', line.split('Minion')[0]) and (other or where == 'support' or re.search(r'^\S+ \w+ Minion|^Minions', line)):
            return no('Yalnız minion ya da müttefiklerine işler; bu hasarı sen veriyorsun.', 'It only affects minions or allies; you deal this damage yourself.')
        if re.search(r'\bTotems?\b', line) and not re.search(r'per |Summoned Totem in', line) and not comp['totem']:
            return no('Yalnız Totem\'lere işler.', 'It only affects Totems.')
        if other and not comp['minion'] and not (comp['totem'] and 'Totem' in line):
            return no('Sana değil, başka bir varlığa işler.', 'It affects another entity, not you.')
        if comp['_support'] and where == 'support':
            return 'open', t(f'Support\'un tetiklediği {name} parçasına diğer support\'ların işleyip işlemediği verimizde yazmıyor.', f'Our data does not say whether the other supports affect {name}, which a support triggers.')
        if comp['kind'] == 'ailment':
            return self.on_ailment(comp, line, r, c)
        if layer == 'level':
            return self.on_level(comp, line, c)
        kind = 'Attack' if comp['kind'] == 'attack' else 'Spell'
        if not comp['minion'] and not linerules.fits(line, kind):
            return no(f'Bu parça {kind}; satır ona işlemez.', f'This part is {"an Attack" if kind == "Attack" else "a Spell"}; the line does not apply to it.')
        if layer in ('extra', 'added') and comp['dot'] and not comp['hit']:
            return no('Zamanla hasar eklenen ya da ek olarak kazanılan hasardan yararlanmaz.', 'Damage over time does not benefit from added or gained damage.')
        if comp['dot'] and not comp['hit'] and (r['hits'] or layer in ('crit_chance', 'crit_bonus') or r['sub'] == 'pen'):
            return no('Hit ister; bu parça zamanla hasar veriyor.', 'It needs a Hit; this part deals damage over time.')
        if layer == 'dot' and not (comp['dot'] and not comp['hit']):
            return no('Yalnız zamanla hasara işler; bu parça Hit yapıyor.', 'Only for damage over time; this part Hits.')
        if layer in ('crit_chance', 'crit_bonus') and not self.can_crit(comp, c) and r['sub'] != 'never':
            return no('Bu parça kritik vuramaz.', 'This part cannot Critically Hit.')
        head = self.heads.get(line) if where == 'tree' else None
        lack = head and linerules.headed(head, comp['_skill'], kind)
        if lack:
            return no(f'Başlığı yalnız {lack} için geçerli: "{head}"', f'Its heading limits it to {lack}: "{head}"')
        plain = re.sub(r'^Supported ', '', line)
        state, say = linerules.outside(plain, comp['_skill'], lang) if not comp['minion'] else ('', '')
        if state:
            return state, say
        if layer in ('area',) and 'area' not in comp['flags']:
            return no('Bu parçanın alanı yok.', 'This part has no area.')
        if layer == 'delivery' and 'projectile' not in comp['flags']:
            return no('Bu parça Projectile değil.', 'This part is not a Projectile.')
        if r['sub'] == 'count' and 'fixed_count' in comp['marks']:
            return no('Bu parçanın mermi sayısı değiştirilemez.', 'The projectile count of this part cannot be modified.')
        if r['sub'] == 'reload' and 'Crossbow' not in (comp['_pick']['s']['weapon'] or ''):
            return no('Yalnız Crossbow doldurma hızına işler.', 'Only for Crossbow reload speed.')
        if layer == 'speed' and r['sub'] == '' and (comp['use'] in ('triggered', 'persistent') or comp.get('born') == 'caused' and comp['use'] == 'buff' or 'fixed_speed' in comp['marks']):
            return no('Bu parçayı sen kullanmıyorsun, tetikleniyor; hızından yararlanmaz.', 'You do not use this part yourself, it is triggered; speed does not help it.')
        if r['sub'] == 'cooldown' and not comp['cooldown']:
            return no('Bu parçanın verimizde bekleme süresi yok.', 'This part has no cooldown in our data.')
        if layer == 'ailment':
            return 'cond', t('Vuruşu büyütmez; bıraktığı durum etkisini güçlendirir.', 'It does not raise the hit; it strengthens the ailment it leaves.')
        wrong = self.on_weapon(comp, line, c)
        if wrong:
            return 'no', wrong
        have = comp.get('types')
        if layer == 'added':
            if ' to Spells' in line and kind == 'Attack' or ' to Attacks' in line and kind == 'Spell':
                return no(f'Bu parça {kind}.', f'This part is {kind}.')
        elif r['types'] and have:
            pool = comp['first'] if layer == 'extra' else have
            met = [k for k in r['types'] if k in pool]
            if not met:
                old = [k for k in r['types'] if k in ('Physical', *comp['first']) and layer != 'extra' and comp['base']['pool'].get(k, [0, 0])[1]]
                return no(f'{"/".join(r["types"])} ister; bu parçanın son hasarı {"/".join(have)}.' + (f' Tabanındaki {"/".join(old)} hasar dönüştüğü için eski türün artışı işlemez.' if old else ''),
                          f'It wants {"/".join(r["types"])}; the final damage of this part is {"/".join(have)}.' + (f' The {"/".join(old)} in its base is converted, so modifiers of the old type do not apply.' if old else ''))
            part = ' ' + t(f'Yalnız {", ".join(met)} kısmına işler.', f'It applies only to the {", ".join(met)} portion.') if len(have) > len(met) and layer != 'extra' else ''
        else:
            part = ''
        part = part if layer != 'added' else ''
        if layer == 'enemy' and r['sub'] in ('exposure', 'resist') and not set(have or ()) & set(r['types'] or ELEMENTAL):
            return no('Elemental direnci düşürür; bu parçada elemental hasar yok.', 'It lowers elemental resistance; this part has no elemental damage.')
        if r['sub'] == 'shock' and 'Lightning' not in (have or ()) and where != 'rule':
            return no('Shock\'u Lightning hasarı verir; bu parçada yok.', 'Shock comes from Lightning damage; this part has none.')
        if r['sub'] == 'edge':
            return 'cond', t('Yalnız vuruş aralığının bir ucunu değiştirir; ortalamaya etkisi yazandan azdır.', 'It changes only one end of the damage range; its effect on the average is smaller than the number.') + part
        if layer == 'enemy' and r['sub'] == 'armour' and 'Physical' not in (have or ()):
            return no('Zırh yalnız Physical Hit\'i azaltır; bu parçanın son hasarında Physical yok.', 'Armour only reduces Physical Hits; this part has no Physical in its final damage.')
        if where == 'buff':
            return 'cond', t('Onu veren skill açıkken ya da yeni kullanılmışken işler; sayıya katılmadı.', 'It works while the skill that gives it is active or was just used; it is not in the number.') + part
        if where != 'skill' and not comp['minion']:
            needs = linerules.unmet(line, c['own'])
            if needs:
                return 'wait', t(f'Şu gerekir, build\'inde görünmüyor: {", ".join(needs)}.', f'It needs this, which your build does not show: {", ".join(needs)}.')
        if head:
            return 'cond', t(f'Yalnız başlığındaki durumda işler: "{head}"', f'It works only in the case its heading names: "{head}"') + part
        if r['when'] or r['varies'] or rules.EMPOWER.search(line) or linerules.clause(line):
            return 'cond', t('Yalnız satırdaki koşul sağlanırken işler; sayıya katılmadı.', 'It works only while the condition in the line holds; it is not in the number.') + part
        if comp['minion'] and where == 'support' and not re.search('Minion', line):
            return 'open', t('Bu support\'un minion hasarına işleyip işlemediği satırında yazmıyor.', 'The line does not say whether it affects the damage of the minion.')
        return 'yes', t('Bu parçaya işliyor.', 'It applies to this part.') + part

    def on_ailment(self, comp, line, r, c):
        t, word = c['t'], comp['part']
        named = [w for w in ('Ignite', 'Poison', 'Bleed', 'Shock', 'Chill', 'Freeze', 'Electrocut', 'Stun', 'Pin', 'Daze', 'Wither') if re.search(rf'\b{w}', line)]
        if r['layer'] == 'dot' or r['layer'] == 'ailment' and (word[:5] in ' '.join(named)[:80] or not named):
            if r['types'] and not set(r['types']) & set(comp['types']):
                return 'no', t(f'{word} {comp["types"][0]} hasarıdır.', f'{word} is {comp["types"][0]} damage.')
            needs = linerules.unmet(line, c['own'])
            if needs:
                return 'wait', t(f'Şu gerekir: {", ".join(needs)}.', f'It needs: {", ".join(needs)}.')
            return ('cond' if r['when'] else 'yes'), t(f'{word} etkisine işler.', f'It applies to {word}.')
        if r['layer'] == 'enemy' and r['sub'] in ('exposure', 'resist', 'taken', 'shock') and (r['sub'] in ('taken', 'shock') or set(comp['types']) & set(ELEMENTAL)):
            return 'cond', t('Düşman bu etkinin altındayken işler.', 'Works while the enemy is affected by it.')
        return 'no', t(f'{word} gücünü başlatan Hit\'ten alır; bu satır varsa Hit üzerinden işler.', f'{word} takes its strength from the Hit that starts it; this line can only act through that Hit.')

    def on_level(self, comp, line, c):
        """"+2 to Level of all Cold Skills": skill'in etiketleri ve türü."""
        t = c['t']
        want = re.search(r'Level of (?:all )?(.*?)(?: Skills?| Gems?|$)', line)
        words = [w for w in re.split(r'[ ,/]+', want.group(1)) if w and w not in ('Supported', 'all', 'and', 'socketed', 'Skill', 'Gems')] if want else []
        tags = {*comp['_gem']['tags'], comp['_skill']['type'], *(['Area'] if 'AoE' in comp['_gem']['tags'] else [])}
        miss = [w for w in words if w not in tags]
        if miss:
            return 'no', t(f'Yalnız {" ".join(words)} skill\'lerine işler.', f'Only for {" ".join(words)} skills.')
        return 'cond', t('Skill\'in seviyesini yükseltir. Yazdığın gem seviyesine bunu dahil edip etmediğini bilmediğimiz için sayıya eklemedik.', 'It raises the skill level. We do not know whether the gem level you entered includes it, so it is not in the number.')

    @staticmethod
    def on_weapon(comp, line, c):
        found = _WITH.search(linerules._CLAUSE.sub('', line))
        if not found or comp['minion']:
            return ''
        t, word = c['t'], (found.group(1) or found.group(2))
        weapon = comp['_weapon']
        if word == 'Unarmed':
            ok = not weapon
        else:
            kind, two = weapon and weapon['type'] or '', bool(re.search('Two', word))
            names, row = next((v for k, v in WEAPON_WORD.items() if re.search(rf'\b{k}s?$', word)), None), discovery.WEAPONS.get(kind)
            ok = bool(row) and (kind in names if names else True)
            if ok and re.search('One|Two', word):
                ok = two == (row[2] == 2)
            if ok and 'Melee' in word:
                ok = row[3]
        return '' if ok else t(f'{word} ister; bu parça {weapon["type"] if weapon else "silah hasarı kullanmıyor"}{" ile vuruyor" if weapon else ""}.', f'It wants {word}; this part {"hits with a " + weapon["type"] if weapon else "does not use weapon damage"}.')

    def can_crit(self, comp, c):
        if comp['minion'] or 'no_crit' in comp['marks'] or not comp['hit']:
            return False
        rows = c['rows'][comp['second']]
        kept = c.setdefault('_critless', {}).get(comp['second'])          # her satır için yeniden sorulur; kuşanımın cevabı değişmez
        if not kept or kept[0] is not rows:
            kept = c['_critless'][comp['second']] = (rows, any(critless(line) or (linerules.limit(line) or {}).get('area') == 'crit' for _, line, _, _ in rows))
        return not kept[1] and not any(critless(line) for _, line in self.plugged(comp))

    @staticmethod
    def title(comp):
        return comp['by'] or f'{comp["skill"]}{" · " + comp["part"] if comp["part"] else ""}'

    # ---------- hesap ----------
    def factor(self, rows, kind, n):
        """Bir türün increased toplamı ve more çarpımı (yalnız kesin işleyen satırlar)."""
        inc, more = 0.0, 1.0
        for r in rows:
            if r['value'] is None or r['state'] != 'yes' or r['local'] or r['types'] and kind not in r['types']:
                continue
            if r['layer'] in ('increased', 'dot') and not r['mult']:
                inc += r[PICKS[n]]
            elif r['layer'] == 'more' or r['layer'] == 'dot':
                more *= 1 + r[PICKS[n]] / 100
        return inc, more

    def total(self, comp, rows, n):
        sure = [r for r in rows if r['state'] == 'yes']
        pool = self.pour(comp, sure, n)
        return {k: v * max(0, 1 + inc / 100) * more for k, v in pool.items() for inc, more in [self.factor(sure, k, n)]}

    def crit(self, comp, rows, c, n=1):
        """{'chance', 'bonus'} ya da None (taban kritik şansı bilinmiyor)."""
        if not self.can_crit(comp, c):
            return None
        base = self.at(comp['_part'].get('crit'), comp['level']) if comp['_part'].get('crit') else ((comp['_weapon'] or {}).get('values') or {}).get('CritChanceBase') if comp['base']['source'] == 'weapon' else None
        if not base:
            return None
        got = {'crit_chance': [0.0, 0.0, 1.0], 'crit_bonus': [0.0, 0.0, 1.0]}
        for local in (True, False):
            for r in rows:
                if r['layer'] in got and r['state'] == 'yes' and r['value'] is not None and r['local'] == local:
                    if local and r['layer'] == 'crit_chance':
                        base = base + r[PICKS[n]] if r['flat'] else base * (1 + r[PICKS[n]] / 100)
                    elif r['flat']:
                        got[r['layer']][0] += r[PICKS[n]]
                    elif r['mult']:
                        got[r['layer']][2] *= 1 + r[PICKS[n]] / 100
                    else:
                        got[r['layer']][1] += r[PICKS[n]]
        chance, bonus = got['crit_chance'], got['crit_bonus']
        for _, line, where, _ in c['rows'][comp['second']]:             # kritik yine olur (tetiklenen etkiler durur), yalnız fazladan vurmaz
            stop = linerules.limit(line)
            if stop and stop['area'] == 'critbonus' and (stop['scope'] == 'char' or comp['base']['source'] == 'weapon'):
                bonus = [-100, 0.0, 1.0]
        return {'chance': max(0, min(100, (base + chance[0]) * (1 + chance[1] / 100) * chance[2])), 'bonus': max(0, (100 + bonus[0]) * (1 + bonus[1] / 100) * bonus[2]), 'base': base}

    def solve(self, comp, c, rows=None):
        """Kısmi hesap. {'state': 'hit' (bir isabet hesaplandı) | 'part' | 'none', 'hit': [en düşük, orta, en yüksek], 'types', 'crit', 'steps', 'missing', 'left'}. Direnç, zırh, isabet sayısı hiçbir zaman içinde değildir."""
        t, base = c['t'], comp['base']
        if comp['kind'] == 'ailment':
            return self.solve_ailment(comp, c)
        rows = self.judged(comp, c) if rows is None else rows
        missing, steps = [], []
        mult = self.at(comp['_part'].get('mult'), comp['level']) if comp['_part'].get('mult') is not None else 1
        if base['source'] == 'minion':
            missing.append(t('Minion\'un kendi taban hasarı ve seviyesi (verimizde yok)', 'The base damage and level of the Minion itself (not in our data)'))
        elif base['source'] == 'weapon' and not base['known']:
            missing.append(t('Silahın hasar sayıları', 'The damage numbers of the weapon') if comp['_weapon'] else t('Uygun bir silah', 'A suitable weapon'))
        elif base['source'] == 'unknown':
            missing.append(t('Bu parçanın taban hasarı (oyun verimizde sayı yok)', 'The base damage of this part (our game data has no number)'))
        if mult is None or base['source'] == 'gem' and not base['known']:
            lv = comp.get('lv') or {}
            missing.append(t(f'{comp["skill"]} gem seviyesi ({comp["by"]} onu kopyalar)', f'The gem level of {comp["skill"]} ({comp["by"]} copies it)') if comp['by'] else
                           t(f'{comp["skill"]} seviyesi: {lv["by"]} onu 1-{lv["cap"]} aralığında veriyor; eşyandaki sayı yazılı değil', f'The level of {comp["skill"]}: {lv["by"]} grants it at 1-{lv["cap"]}; the number on your item is not entered') if lv.get('src') == 'range' else
                           t(f'{comp["skill"]} seviyesi: {lv["by"]} veriyor, karakter seviyeni yaz', f'The level of {comp["skill"]}: granted by {lv["by"]}, enter your character level') if lv.get('src') == 'char' else
                           t(f'{comp["skill"]} gem seviyesi', f'The gem level of {comp["skill"]}'))
        rows = [r for r in rows]
        sure = [r for r in rows if r['state'] == 'yes' and not r['local']]
        out = {'state': 'none', 'hit': None, 'types': None, 'crit': None, 'missing': missing, 'steps': steps, 'assume': self.assumed(comp, c), 'cond': sum(1 for r in rows if r['state'] in ('cond', 'wait') and r['layer'] in rules.HIT_LAYERS + ('enemy', 'dot'))}
        if base['known']:
            pool = base['pool']
            low, mid, high = (sum(v[n] for v in pool.values()) for n in range(3))
            out['base'] = [round(x, 1) for x in (low, mid, high)]
            steps.append([t('Taban', 'Base'), self.span(out['base']), t('silahın ortalama vuruşu, kendi modları dahil', 'average hit of the weapon with its own mods') if base['source'] == 'weapon' else self.level_say(comp, c)])
        for r in sure:
            if r['layer'] == 'added' and r['value'] is not None:
                steps.append([t('Eklenen', 'Added'), f'+{pct(r["value"])} {"/".join(r["types"])}', r['from']])
        if mult is not None and comp['_part'].get('mult') is not None:
            steps.append([t('Skill çarpanı', 'Skill multiplier'), f'× {round(mult * 100)}%', self.level_say(comp, c) if comp['level'] else ''])
        elif mult is None:
            steps.append([t('Skill çarpanı', 'Skill multiplier'), '× ?', t('gem seviyesi yazılmadı', 'gem level not entered')])
        shown = self.turns(comp, sure)
        if shown:
            steps.append([t('Dönüşüm', 'Conversion'), shown, ''])
        for r in sure:
            if r['layer'] == 'extra' and r['value'] is not None:
                steps.append([t('Ek olarak', 'As extra'), f'+{pct(r["value"])}% {r["to"]}', r['from']])
        for kind in comp['types'] if comp['base']['source'] != 'minion' else []:
            inc, more = self.factor(sure, kind, 1)
            if inc or more != 1:
                steps.append([kind, f'× {1 + inc / 100:.2f}' + (f' × {more:.2f}' if more != 1 else ''), t(f'increased toplamı %{pct(inc)}', f'sum of increased {pct(inc)}%') + (t(', more çarpımı ayrı', ', product of more separately') if more != 1 else '')])
        if not missing and base['known']:
            rows3 = [self.total(comp, rows, n) for n in range(3)]
            hit = [sum(x.values()) * mult for x in rows3]
            out.update(state='hit', hit=[round(x, 1) for x in hit], types={k: round(v * mult, 1) for k, v in rows3[1].items()})
            maybe = [r for r in rows if r['state'] == 'cond' and r['value'] is not None and r['value'] > 0 and not r['varies'] and not r['local'] and r['layer'] in ('added', 'extra', 'increased', 'more')]
            if maybe and comp['hit']:                              # aralığın üst ucu: bütün koşullar aynı anda sağlansaydı
                out['top'] = {'hit': round(sum(self.total(comp, [r if r not in maybe else {**r, 'state': 'yes'} for r in rows], 1).values()) * mult, 1), 'count': len(maybe)}
            crit = self.crit(comp, rows, c)
            out['raw'] = hit[1] * (1 + (crit['chance'] * crit['bonus'] / 1e4 if crit and comp['hit'] else 0))          # yuvarlanmamış ortalama: oranlar için
            if crit and comp['hit']:
                out['crit'] = {'chance': round(crit['chance'], 1), 'bonus': round(crit['bonus']), 'hit': round(hit[1] * (1 + crit['bonus'] / 100), 1), 'mean': round(hit[1] * (1 + crit['chance'] * crit['bonus'] / 1e4), 1)}
        elif base['known']:
            out['state'] = 'part'
        return out

    @staticmethod
    def level_say(comp, c):
        """Kullanılan seviye ve nereden geldiği."""
        t, lv, n = c['t'], comp.get('lv') or {}, comp['level']
        if not n:
            return ''
        return {'host': t(f'seviye {n}: {lv.get("by")} gem\'inin seviyesi', f'level {n}: the level of the {lv.get("by")} gem'), 'item': t(f'seviye {n}: {lv.get("by")} veriyor', f'level {n}: granted by {lv.get("by")}'),
                'char': t(f'seviye {n}: karakter seviyesinden ({lv.get("by")})', f'level {n}: from the character level ({lv.get("by")})'), 'fixed': t('sabit seviye', 'fixed level')}.get(lv.get('src'), t(f'gem seviyesi {n}', f'gem level {n}'))

    def assumed(self, comp, c):
        """Sayının dayandığı varsayımlar; boş değilse sayı tahmindir."""
        t, w, lv = c['t'], comp['_weapon'], comp.get('lv') or {}
        out = []
        if w and not w['pasted'] and any(re.search(r'\(-?[\d.]+-', line) and re.search(r'Damage|Critical', line) for line in w['lines']):
            out.append(t(f'{w["name"]} üstündeki aralıklı sayıların ortası alındı.', f'The middle of the rolled ranges on {w["name"]} is used.'))
        if (lv.get('of') or lv).get('src') == 'char':
            out.append(t('Seviye, karakter seviyenin yettiği en yüksek seviye olarak alındı.', 'The level is taken as the highest one your character level allows.'))
        return out

    def host_line(self, i, line, level):
        """Support satırının, takılı olduğu gem'in seviyesindeki hali ("for every 10 Life" -> "for every 1331 Life"). Seviye bilinmiyorsa sayısı belirsizdir: None. Seviyeyle değişmeyen satır aynen döner."""
        rows, bare = (next(iter(self.gems.get(i) or []), {}) or {}).get('host') or {}, lambda x: re.sub(r'\d[\d.,]*', '#', x)
        if not any(bare(x) == bare(line) for row in rows.values() for x in row):
            return line
        return next((x for x in rows.get(str(level)) or () if bare(x) == bare(line)), None) if level else None

    def solve_ailment(self, comp, c):
        t = c['t']
        kinds, share, secs = comp['_share']
        feed = next((x for x in c['comps'] if x['id'] in comp['_feed']), None) or next((x for x in self.components_of(c, comp) if x['id'] in comp['_feed']), None)
        base = self.solve(feed, c) if feed else {'state': 'none', 'missing': []}
        out = {'state': 'none', 'hit': None, 'types': None, 'crit': None, 'cond': 0, 'missing': [*base['missing'], t(f'{comp["part"]} şansı ve aynı anda kaç tane olduğu', f'The chance of {comp["part"]} and how many are active at once')],
               'steps': [[t('Başlatan Hit', 'The Hit that starts it'), self.title(feed) if feed else '', ''], [comp['part'], t(f'saniyede %{share}, {secs} saniye', f'{share}% per second for {secs} seconds'), t(f'{"/".join(kinds)} hasarının, düşman koruması hesaba katılmadan', f'of the {"/".join(kinds)} damage before enemy mitigation')]]}
        if base.get('types'):
            amount = sum(v for k, v in base['types'].items() if k in kinds) * share / 100
            inc = sum(r['value'] for r in self.judged(comp, c) if r['state'] == 'yes' and r['value'] is not None and not r['mult'] and r['layer'] == 'ailment' and 'Magnitude' in r['line'])
            out.update(state='part', each=round(amount * (1 + inc / 100), 1))
            if inc:
                out['steps'].append(['Magnitude', f'× {1 + inc / 100:.2f}', ''])
        return out

    def components_of(self, c, comp):
        return [x for x in self.components(comp['_pick'], c)]

    @staticmethod
    def span(row):
        a, b, d = (pct(x) for x in row)
        return b if a == d else f'{a} – {d}'

    def turns(self, comp, rows):
        first = discovery.shares(self.column(comp['base']['pool'], 1))
        last = discovery.shares(self.pour(comp, [r for r in rows if r['layer'] == 'added'], 1))
        text = lambda p: ' + '.join(f'{v}% {k}' if v < 100 else k for k, v in p.items())
        return f'{text(first)} → {text(last)}' if first and last and first != last else ''

    def gain(self, comp, extra, c, instead=None):
        """Denenen satırların bu bileşenin ortalama vuruşuna göreli katkısı (%). Çarpan sadeleştiği için gem seviyesi gerekmez.
        None: orandan söz edilemez (türlerin payı bilinmiyor ya da satır vuruşu değiştirmiyor)."""
        if comp['minion'] or comp['kind'] == 'ailment':
            return None
        rows = instead if instead is not None else self.judged(comp, c)
        new = [r for name, line, where in extra for r in [self.verdict(comp, name, line, where, False, c)] if r]
        turn = [r for r in new if r['layer'] == 'convert']
        sure = [r for r in new if r['state'] == 'yes' and r['value'] is not None and r['layer'] in (*rules.HIT_LAYERS, 'dot')]
        if not sure or turn:
            return None
        known = comp['base']['known'] or comp['base']['source'] in ('weapon', 'gem') and sum(1 for v in comp['base']['pool'].values() if v[1]) == 1 and not any(r['layer'] == 'added' for r in [*sure, *rows])
        if not known or comp['base']['source'] == 'gem' and not comp['base']['known'] and any(r['layer'] == 'added' for r in sure):
            return None
        before, after = (sum(self.total(comp, x, 1).values()) for x in (rows, [*rows, *sure]))
        if any(r['layer'] in ('crit_chance', 'crit_bonus') for r in sure):
            a, b = self.crit(comp, rows, c), self.crit(comp, [*rows, *sure], c)
            if not a or not b:
                return None
            before, after = before * (1 + a['chance'] * a['bonus'] / 1e4), after * (1 + b['chance'] * b['bonus'] / 1e4)
        return round(100 * (after / before - 1), 1) if before else None

    # ---------- dışarı verilen biçim ----------
    def show(self, comp, c, short=False):
        t, lang, rows = c['t'], c['lang'], self.judged(comp, c)
        out = {k: comp[k] for k in ('id', 'skill', 'source', 'by', 'part', 'kind', 'minion', 'totem', 'hit', 'dot', 'ail', 'types', 'level', 'shots', 'cooldown', 'stored', 'use', 'main', 'second', 'lacks')}
        out['avail'] = self.b.avail(comp['_pick'], c['load'], lang)
        out.update(name=self.title(comp), icon=self.icon(comp), calc=self.solve(comp, c, None if comp['kind'] == 'ailment' else rows), facts=self.about(comp, c), when=self.how(comp, c) or self.trigger(comp, c), clear=self.clear_only(comp))
        out['calc'].pop('raw', None)
        layers = []
        for key in rules.LAYERS:
            mine = [r for r in rows if r['layer'] == key]
            if key == 'base' and comp['base']['source'] == 'weapon' and comp['_weapon']:
                mine = [r for r in rows if r['local'] and r['layer'] in ('increased', 'added')] + mine
            elif key != 'base':
                mine = [r for r in mine if not (r['local'] and r['layer'] in ('increased', 'added'))]
            if not mine and key != 'base':
                continue
            row = {'key': key, 'name': rules.LAYERS[key][1 if lang == 'en' else 0], 'say': rules.LAYERS[key][3 if lang == 'en' else 2], 'rows': [self.brief(r, c) for r in sorted(mine, key=lambda r: list(STATES).index(r['state']))]}
            if key in ('increased', 'more') and not comp['minion']:
                row['sum'] = {k: round(v if key == 'increased' else (v - 1) * 100, 1) for k in comp['types'] for v in [self.factor(rows, k, 1)[0 if key == 'increased' else 1]]}
                spare = [r['value'] for r in mine if r['state'] == 'cond' and r['value'] is not None and not r['varies']]
                if spare and key == 'increased':
                    row['more'] = round(sum(spare), 1)
            layers.append(row)
        out['layers'] = layers
        return out

    def brief(self, r, c):
        return {'line': self.ix.row(r['line'], c['lang'], r['from']), 'from': r['from'], 'where': r['where'], 'state': r['state'], 'why': r['why'], 'types': list(r['types']), 'sub': r['sub'], 'down': (r['value'] or 0) < 0 and r['sub'] != 'resist', 'subName': rules.ENEMY[r['sub']][1 if c['lang'] == 'en' else 0] if r['layer'] == 'enemy' and r['sub'] in rules.ENEMY else '', 'local': r['local']}

    def icon(self, comp):
        source = 'gem:' + (comp['_support'] or comp['_pick']['s']['gem'])
        card = self.ix.card(source, 'en')
        return card.get('img') or card.get('icon') or ''

    def about(self, comp, c):
        """Uzman görünümünün satırları: [[ad, değer]]. Bilinmeyen alan 'bilinmiyor' yazar."""
        t, none = c['t'], c['t']('bilinmiyor', 'unknown')
        part, source = comp['_part'], comp['base']['source']
        out = [[t('Türü', 'Kind'), {'attack': 'Attack', 'spell': 'Spell', 'ailment': t('Durum etkisi', 'Ailment')}[comp['kind']] + (' · Minion' if comp['minion'] else '') + (' · Totem' if comp['totem'] else '')],
               [t('Verişi', 'Delivery'), t('Hit', 'Hit') if comp['hit'] else t('Zamanla hasar', 'Damage over time')],
               [t('Taban hasarın kaynağı', 'Source of base damage'), {'weapon': (comp['_weapon'] or {}).get('name') or t('silah (yok)', 'weapon (none)'), 'gem': t('gem seviyesi', 'gem level'), 'minion': t('minion\'un kendisi', 'the minion itself'), 'hit': t('başlatan Hit', 'the Hit that starts it'), 'unknown': none}[source]]]
        if comp['kind'] == 'ailment':
            giver = comp.get('giver')
            out.append([t('Nereden geliyor', 'Where it comes from'), f'{giver[0]}: "{giver[1]}"' if giver and giver[1] else t('Hit\'ten kendiliğinden, şansla', 'from the Hit by itself, by chance')])
            return out
        if comp['levels'] > 1 or comp.get('by'):
            lv = comp.get('lv') or {}
            out.append([t('Seviyesi', 'Level'), self.level_say(comp, c) or (t(f'{lv.get("by")} gem\'inden kopyalar; o seviye yazılmadı', f'copied from the {lv.get("by")} gem; that level is not entered') if lv.get('src') == 'host' else none)])
        mult = part.get('mult')
        if mult is not None:
            at = self.at(mult, comp['level'])
            out.append([t('Skill çarpanı', 'Skill multiplier'), f'{round(at * 100)}%' if at is not None else t('gem seviyesine bağlı, bilinmiyor', 'depends on the gem level, unknown')])
        out.append([t('Kritik', 'Critical'), t('vurabilir', 'can crit') if self.can_crit(comp, c) else t('bu parçaya işlemez', 'does not apply to this part')])
        if comp['hit']:
            blocked = [w for k, w in (('no_freeze', 'Freeze'), ('no_shock', 'Shock'), ('no_ignite', 'Ignite'), ('no_bleed', 'Bleeding'), ('no_poison', 'Poison')) if k in comp['marks'] or 'no_ailment' in comp['marks']]
            if blocked:
                out.append([t('Veremediği durumlar', 'Cannot inflict'), ', '.join(blocked)])
        if 'projectile' in comp['flags']:
            n = comp['shots']
            merge = 'shotgun' in comp['marks']
            out.append(['Projectile', (t(f'{pct(n)} mermi', f'{pct(n)} projectiles') + ' · ' if n and n > 1 else '') + (t('aynı hedefe birlikte isabet edebilir', 'can hit the same target together') if merge else t('bir atışta aynı hedefe yalnız biri isabet eder', 'only one per volley hits the same target'))])
        out.append([t('Alan', 'Area'), t('var; yakındaki düşmanlara da vurur', 'yes; it also hits enemies nearby') if 'area' in comp['flags'] else t('yok', 'none')])
        if comp['cooldown']:
            uses = comp.get('stored') or 0
            out.append(['Cooldown', t(f'{pct(comp["cooldown"])} saniye', f'{pct(comp["cooldown"])} seconds') + (t(f', en çok {uses} kullanım birikir', f', stores up to {uses} uses') if uses > 1 else '')])
        for line in comp['_lines']:                                # patlama süresi, yarıçap: metnin kendi sayısı
            found = re.match(r'^((?:Detonation Time|[A-Z][\w ]*[Rr]adius)) is (.+)$', line)
            if found:
                out.append([found.group(1), found.group(2)])
        out.append([t('Saniyede kaç kez', 'Times per second'), none + t(' (oyun döngüne bağlı)', ' (depends on how you play)')])
        out.append([t('Kaynak', 'Source'), f'PathOfBuilding-PoE2 {self.version[:10]}' + t(' · oyunda ölçülmedi', ' · not measured in game')])
        return out

    def how(self, comp, c):
        """Kendin kullandığın, çok parçalı bir skill'in bu parçası nasıl vurulur (Perfect Timing, harcanan durum ya da Charge, duruş, aşama). Metin söylemiyorsa None."""
        t, part, gem = c['t'], comp['part'], comp['_gem']
        if comp['_support'] or comp['minion'] or comp['kind'] == 'ailment' or not part or comp['use'] in ('triggered', 'persistent'):
            return None
        source = self.ix.sources['gem:' + gem['id']]
        text, name = source['text'][0] if source['text'] else '', comp['skill']      # yalnız açıklama: sayı satırları hangi parçanın olduğunu söylemez
        sets = next((e['sets'] for e in self.gems.get(gem['id']) or [] if comp['_part'].get('label') in [x.get('label') for x in e.get('sets') or []]), [])
        timed = [x.get('label') for x in sets if 'perfect' in (x.get('marks') or ())]
        state, got = linerules.enhanced(text), linerules.opened(text, part)
        if part in timed:
            say = t(f'{name} tuşunu basılı tut, tam Perfect Timing anında bırak. Erken ya da geç bırakırsan bu parça çıkmaz.', f'Hold the {name} key and release it exactly on Perfect Timing. Too early or too late and this part does not happen.')
            if state and part != timed[0]:
                say = t(f'Önce düşmana {state} uygula. Sonra {name} tuşunu basılı tut, tam Perfect Timing anında bırak. Vuruşun {state} durumunu harcar ve "{timed[0]}" yerine bu parça çıkar.', f'First apply {state} to the enemy. Then hold the {name} key and release it exactly on Perfect Timing. The hit consumes {state}, and this part happens instead of "{timed[0]}".')
        elif timed:
            say = t('Perfect Timing tutmasa da çıkar. Asıl hasar öteki parçalarda; onun için tuşu tam anında bırak.', 'Happens even without Perfect Timing. The big damage is in the other parts; release the key at the right moment for those.')
        elif got:
            kind, what, other = got
            say = {'spend': t(f'{name} kullanırken {what} harcarsan çıkar. Önce {what} kazanman gerekir.', f'Happens when {name} spends a {what}. You need to gain the {what} first.'),
                   'stance': t(f'{name} skill\'ini {what} durumundayken kullanırsan çıkar.', f'Happens when you use {name} from {what}.'),
                   'state': t(f'Düşman {what} durumundayken {name} ile vurursan çıkar.', f'Happens when you hit a {what} enemy with {name}.'),
                   'stages': t(f'{name} tuşunu en üst aşamaya kadar basılı tutarsan çıkar.', f'Happens when you hold {name} until maximum stages.')}[kind] + (t(' Başka bir yolu da var; aşağıdaki metinde yazıyor.', ' There is another way too; it is in the text below.') if other else '')
        else:
            return None
        return {'text': say, 'line': self.ix.row(source['text'][0], c['lang'], source['name']), 'how': True}

    def trigger(self, comp, c):
        """Bu parça ne zaman hasar verir: metnin kendi cümlesi."""
        t = c['t']
        source = self.ix.sources.get('gem:' + (comp['_support'] or comp['_pick']['s']['gem']))
        if comp['kind'] == 'ailment':
            return None
        fact = next((f for want in ('triggers_on', 'requires') for f in source['facts'] if f['rel'] == want and f['event'] in LINKS and f['conf'] == 'text'), None) if comp['_support'] or comp['use'] in ('triggered', 'persistent') else None
        if fact and comp['_support']:                              # şartın sayısı takılı olduğu gem'in seviyesiyle büyüyebilir
            grown = self.host_line(comp['_support'], fact['line'], comp['level'])
            name = self.ix.name(fact['event'], 'en' if c['lang'] == 'en' else 'tr')
            return {'text': t(f'Kendiliğinden vermez; {name} gerekir.', f'It does not deal damage by itself; it needs {name}.') + ('' if grown else t(f' Şarttaki sayı {comp["skill"]} seviyesiyle büyür; seviye yazılmadığı için söylenemiyor.', f' The number in the condition grows with the level of {comp["skill"]}, which is not entered.')),
                    'line': self.ix.row(grown, c['lang'], source['name']) if grown else None}
        if comp['_support']:
            grown = [x for line in self.texts(comp['_support']) for x in [self.host_line(comp['_support'], line, comp['level'])] if re.search(r'\bTriggers?\b', line)]
            if grown:
                return {'text': t('Sen basmazsın; satırındaki koşulla tetiklenir.', 'You do not press it; the condition in its line triggers it.') + ('' if grown[0] else t(f' Koşuldaki sayı {comp["skill"]} seviyesiyle büyür; seviye yazılmadığı için söylenemiyor.', f' The number in the condition grows with the level of {comp["skill"]}, which is not entered.')),
                        'line': self.ix.row(grown[0], c['lang'], source['name']) if grown[0] else None}
        if fact:
            return {'text': t(f'Kendiliğinden vermez; {self.ix.name(fact["event"], "tr")} gerekir.', f'It does not deal damage by itself; it needs {self.ix.name(fact["event"], "en")}.'), 'line': self.ix.row(fact['line'], c['lang'], source['name'])}
        wait = next((line for line in comp['_lines'] if re.search(r'\bif (?:destroyed|Shattered)|explod', line, re.I)), None)
        made = any(f['rel'] == 'produces' and f['event'] == 'ice_crystal' and f['conf'] == 'text' for f in source['facts']) and any('Ice Crystal' in line for line in comp['_lines'])
        if made or wait:
            return {'text': t('Bu parça ilk vuruşta değil, sonradan (kırılınca ya da patlayınca) hasar verir.', 'This part deals its damage later (when it breaks or explodes), not with the first hit.'), 'line': self.ix.row(wait, c['lang'], source['name']) if wait else None}
        if comp['use'] == 'triggered':
            return {'text': t('Sen basmazsın; bir koşulla tetiklenir.', 'You do not press it; something triggers it.'), 'line': None}
        return None

    def clear_only(self, comp):
        source = self.ix.sources.get('gem:' + (comp['_support'] or comp['_pick']['s']['gem']))
        return bool(source and (comp['_support'] or comp['use'] in ('persistent', 'triggered')) and any(f['rel'] == 'triggers_on' and f['event'] in CLEAR_ONLY for f in source['facts']))

    # ---------- zincirler ----------
    def pieces(self, c):
        """Build'in parçaları: {kimlik: {name, kind, host}}; host: support'un takılı olduğu skill."""
        out, live = {}, lambda p: c['load']['avail'][p['at']]['state'] not in ('blocked', 'user', 'planned')      # kullanılamayan ana skill listede durur ama halka değildir
        for p in filter(live, c['picks'] + c['given']):
            out[p['s']['id']] = {'name': p['s']['name'], 'kind': 'skill', 'host': '', 'pick': p}
        for p in filter(live, c['picks']):
            for i in p['supports']:
                if i in p['s']['supports']:
                    out.setdefault('gem:' + i, {'name': self.d.gems[i]['name'], 'kind': 'support', 'host': p['s']['id'], 'pick': p})
        for item in self.d.worn(c['load']):
            if item['source'] and item['source'] in self.ix.sources:
                out.setdefault(item['source'], {'name': item['name'], 'kind': 'passive' if item['slot'] == 'tree' else 'unique', 'host': '', 'pick': None})
        return out

    def makes(self, sid, piece, c):
        """{olay: (kesin mi, satır)}: parçanın yarattığı halkalar. Hit'in kendiliğinden verdiği durumlar (Cold -> Freeze) koşulludur; donan düşman ölünce Shatter olur."""
        out = {}
        for f in self.ix.sources[sid]['facts']:
            if f['rel'] == 'produces' and f['event'] in LINKS and f['conf'] in ('text', 'data'):
                sure = f['conf'] == 'text' and not f.get('need') and not f.get('when') and not (piece['pick'] and piece['kind'] == 'skill' and self.b.avail(piece['pick'], c['load'], 'en')['code'] in ('set2', 'giver', 'attr', 'spirit'))
                if f['event'] not in out or sure and not out[f['event']][0]:
                    out[f['event']] = (sure, f['line'])
        s = piece['pick'] and piece['kind'] == 'skill' and piece['pick']['s']
        if s and s['type'] in ('Attack', 'Spell') and s.get('who') != 'minion':
            for e in self.d.damage(s, c['load'], c['char'])['effects']:
                if e['ok'] and e['event'] in LINKS:
                    out.setdefault(e['event'], (False, e['text'][1 if c['lang'] == 'en' else 0] if isinstance(e['text'], (tuple, list)) else e['text']))
            hits = [set(x.get('marks') or ()) for row in self.gems.get(s['gem']) or [] for x in row.get('sets') or [] if x.get('hit')]
            for event in ('freeze', 'shock', 'ignite', 'bleed', 'poison'):          # hiçbir vuruşu bu durumu yaratamıyor (Payoff skill'ler kullandıkları durumu veremez)
                if hits and event in out and not out[event][0] and all({f'no_{event}', *(['no_ailment'] if event in ('freeze', 'shock', 'ignite') else [])} & marks for marks in hits):
                    del out[event]
            if 'freeze' in out:
                out.setdefault('shatter', (False, c['t']('Donmuş bir düşmanı öldürünce parçalanır (Shatter).', 'Killing a Frozen enemy Shatters it.')))
        return out

    def uses(self, sid, own=()):
        """{olay: (ilişki, satır, tüketir mi, yokluğu ne yapar (conditions.lost), rolü)}: parçanın andığı halkalar."""
        out = {}
        for f in self.ix.sources[sid]['facts']:
            if f.get('via') in own and self.ix.sources[sid]['kind'] == 'unique':          # eşyanın verdiği skill kendi satırında okunur, iki kez sayılmaz
                continue
            if f['rel'] in ('triggers_on', 'consumes', 'requires') and f['event'] in LINKS and f['conf'] == 'text' and not linerules.eases(f.get('said') or f['line'], f['event']):
                old = out.get(f['event'])
                state = conditions.lost(self.ix.sources[sid], f)
                out[f['event']] = (old[0] if old else f['rel'], old[1] if old else f['line'], f['rel'] == 'consumes' or bool(old and old[2]), state if not old or state == 'stop' else old[3], f.get('role') if not old else old[4])
        return out

    def chains(self, c):
        t, lang, pieces = c['t'], c['lang'], self.pieces(c)
        made, used = {i: self.makes(i, p, c) for i, p in pieces.items()}, {i: self.uses(i, {p['name'] for p in pieces.values() if p['kind'] == 'skill'}) for i in pieces}
        # Support'un isteği takılı olduğu skill'e yöneliktir ("created by Supported Skills"); yarattığı da o skill'in vuruşuyla olur.
        reach = lambda a, b, line: a != b and (pieces[b]['kind'] != 'support' or not re.search(r'Supported Skills?', line) or a == pieces[b]['host'] or pieces[a]['host'] == pieces[b]['host'] != '')
        edges, broken = [], []
        for b, wants in used.items():
            groups = {}
            for event, (rel, line, eats, _, role) in wants.items():
                if event == 'freeze' and 'shatter' in wants:            # "Shattering an enemy": Shatter zaten Freeze ister
                    continue
                feeders = [(a, *made[a][event]) for a in pieces if event in made[a] and reach(a, b, line)]
                groups[event] = feeders
                for a, sure, how in feeders:
                    if any(e['from'] == a and e['to'] == b and e['event'] == event for e in edges):
                        continue
                    edges.append({'from': a, 'to': b, 'event': event, 'sure': sure, 'made': how, 'used': line, 'eats': eats, 'role': role})
            empty = [e for e, rows in groups.items() if not rows]
            stops = [e for e in empty if wants[e][3] == 'stop' and not any(set(events) & set(groups) - set(empty) for events in conditions.must(self.ix.sources[b]) if e in events)]
            strict = [e for e in stops if wants[e][4] == 'required']
            idle = strict or (stops if len(empty) == len(groups) else [])
            if idle or empty and len(empty) == len(groups) and pieces[b]['kind'] != 'skill':                    # skill: kullanılamıyor ya da hiç başlamıyor; öbür parçalar: etkisi doğmuyor
                event, level = (idle or empty)[0], 'stop' if idle and pieces[b]['kind'] == 'skill' else 'effect'
                broken.append({'id': b, 'level': level, 'name': pieces[b]['name'], 'event': event, 'eventName': self.ix.name(event, lang), 'line': self.ix.row(wants[event][1], lang, pieces[b]['name']),
                               'text': t(f'{pieces[b]["name"]} için {self.ix.name(event, "tr")} gerekiyor; build\'inde onu üreten bir parça görünmüyor.', f'{pieces[b]["name"]} needs {self.ix.name(event, "en")}; nothing in your build seems to make it.') if level == 'stop' else
                               t(f'{pieces[b]["name"]} etkisi {self.ix.name(event, "tr")} olunca ortaya çıkar; build\'inde onu üreten bir parça görünmüyor.' + (' Takılı olduğu skill yine çalışır.' if pieces[b]['kind'] == 'support' else ''), f'The effect of {pieces[b]["name"]} appears with {self.ix.name(event, "en")}; nothing in your build seems to make it.' + (' The skill it is socketed in still works.' if pieces[b]['kind'] == 'support' else '')),
                               'fill': self.offer(self.ix.makers(event), c, pieces, event, True)})
        out, starts = [], [i for i in pieces if any(e['from'] == i for e in edges)]
        def walk(at, path, seen):
            nexts = [e for e in edges if e['from'] == at and e['to'] not in seen]
            if not nexts:
                if path:
                    out.append(path)
                return
            for e in nexts[:4]:
                walk(e['to'], [*path, e], seen | {e['to']})
        for i in starts:
            if not any(e['to'] == i and e['from'] != i for e in edges):
                walk(i, [], {i})
        if not out and edges:
            walk(edges[0]['from'], [], {edges[0]['from']})
        shown = [self.chain(path, pieces, c) for path in sorted(out, key=len, reverse=True)[:6]]
        spare = []
        eaten = {e['event'] for e in edges}
        for a, events in made.items():
            for event, (sure, how) in events.items():
                if event in eaten or event == 'shatter' or event in ('chill', 'exposure') or pieces[a]['kind'] == 'passive':
                    continue
                spare.append({'event': event, 'eventName': self.ix.name(event, lang), 'from': pieces[a]['name'], 'sure': sure, 'use': self.offer(self.ix.users(event), c, pieces, event, False)})
        contest = []
        for event in eaten:
            eaters = [pieces[e['to']]['name'] for e in edges if e['event'] == event and e['eats']]
            others = [pieces[e['to']]['name'] for e in edges if e['event'] in (event, 'shatter' if event == 'freeze' else event) and pieces[e['to']]['name'] not in eaters]
            if eaters and others:
                a, b = ', '.join(dict.fromkeys(eaters)), ', '.join(dict.fromkeys(others))
                contest.append(t(f'{a} {self.ix.name(event, "tr")} etkisini tüketir; aynı düşmanda {b} için kalmayabilir.', f'{a} consumes {self.ix.name(event, "en")}; there may be none left for {b} on the same enemy.'))
        return {'list': shown, 'broken': broken, 'spare': [x for x in spare if x['use']][:5], 'contest': contest, 'edges': edges, 'perks': conditions.perks(self.ix, list(pieces), lang, {i: p['host'] for i, p in pieces.items() if p['kind'] == 'support' and p['host']}, {i: (p['pick'].get('lv') or {}).get('level') for i, p in pieces.items() if p['kind'] == 'skill' and p['pick']})}

    def chain(self, path, pieces, c):
        t, lang = c['t'], c['lang']
        steps = [{'kind': pieces[path[0]['from']]['kind'], 'name': pieces[path[0]['from']]['name'], 'id': path[0]['from']}]
        for e in path:
            steps.append({'kind': 'event', 'name': self.ix.name(e['event'], lang), 'sure': e['sure'], 'note': e['made'] if not e['sure'] else '', 'line': self.ix.row(e['used'], lang, pieces[e['to']]['name']), 'eats': e['eats'], 'skips': e['role'] == 'bypass'})
            steps.append({'kind': pieces[e['to']]['kind'], 'name': pieces[e['to']]['name'], 'id': e['to']})
        last = path[-1]['to']
        deals = [self.title(x) for x in c['comps'] if x['hit'] and (x['source'] == last and not x['_support'] or 'gem:' + x['_support'] == last)]
        weak = [s['name'] for s in steps if s['kind'] == 'event' and not s['sure']]
        kills = any(e['event'] in CLEAR_ONLY for e in path)
        return {'steps': steps, 'deals': deals, 'state': 'cond' if weak else 'yes', 'clear': kills,
                'note': ' '.join(x for x in (t(f'En zayıf halka: {", ".join(weak)}. Her vuruşta olacağı garanti değil.', f'Weakest link: {", ".join(weak)}. It is not guaranteed on every hit.') if weak else '',
                                             t('Ölen düşman ister: harita temizlerken çalışır, tek boss\'ta buna güvenme.', 'It needs an enemy to die: good for clearing, do not rely on it against a lone boss.') if kills else '') if x)}

    def offer(self, ids, c, pieces, event, making, keep=3):
        """Boş halkayı doldurabilecek skill ve support'lar. Aynı kelimeyi taşıması yetmez: gerçek bağ (Index.link) ve uygun silah gerekir."""
        out, main, char = [], c['main'], c['char']
        hands = [w['type'] for w in (c['load']['main'], c['load']['main2']) if w]
        everyone = list(pieces)
        for sid in ids:
            x = self.ix.sources.get(sid)
            if not x or sid in pieces or x['kind'] not in ('skill', 'support') or char.get('level') and x['level'] > char['level']:
                continue
            if x['kind'] == 'skill' and (not x.get('tier') or x['weapon'] and not any(discovery.usable(x['weapon'], h) == 'yes' for h in hands) or x.get('who') == 'minion'):
                continue
            if x['kind'] == 'support' and not (main and x['gem'] in main['supports']):
                continue
            facts = [f for f in x['facts'] if f['event'] == event and f['conf'] == 'text' and (f['rel'] == 'produces') == making]
            if not facts:
                continue
            mates = [i for i in everyone if (self.ix.link(sid, i, event) if making else self.ix.link(i, sid, event))]
            natural = not making and event in ('freeze', 'ignite', 'shock', 'chill', 'bleed', 'poison')
            if not mates and not natural:
                continue
            link = mates and (self.ix.link(sid, mates[0], event) if making else self.ix.link(mates[0], sid, event))
            if link and self.ix.relation(link, (), [*everyone, sid]) in ('incompatible', 'unverified', 'missing'):
                continue
            hits = x.get('type') in ('Attack', 'Spell')
            out.append((0 if hits else 1, 0 if x['weapon'] else 1, len(out), {'card': self.ix.card(sid, c['lang']), 'line': self.ix.row(facts[0]['line'], c['lang'], x['name']), 'eats': any(f['rel'] == 'consumes' for f in facts), 'event': event}))
        return [row for *_, row in sorted(out, key=lambda r: r[:3])[:keep]]

    # ---------- sınırlar ----------
    def limits(self, c, shown, chains):
        """Hasarı tutan şeyler; her biri neden ve ne yapılacağıyla. rank: küçük olan önce."""
        t, out, main, char = c['t'], [], c['main'], c['char']
        def add(rank, key, title, text, fix='', go='', level='need', nums=None):
            out.append({'rank': rank, 'key': key, 'title': title, 'text': text, 'fix': fix, 'go': go, 'level': level, **({'nums': nums} if nums else {})})
        for x in c['load']['shut']:
            if x['pick']['role'] == 'main' and x.get('say'):
                add(0, 'shut', t(f'{x["pick"]["s"]["name"]} şu an kullanılamaz', f'{x["pick"]["s"]["name"]} cannot be used now'), t(*x['say']), t('Bu sorun çözülene kadar bu skill hasar vermez.', 'Until this is solved the skill deals no damage.'), 'skills', 'block')
            elif x['pick']['role'] == 'main':
                add(0, 'shut', t(f'{x["pick"]["s"]["name"]} şu an kapalı', f'{x["pick"]["s"]["name"]} is off now'), t(f'{x["by"]} bu skill\'i kullandırmıyor; hasarı yok.', f'{x["by"]} does not let you use this skill; it deals nothing.'), t('Kuralı ya da ana skill\'i değiştir.', 'Change the rule or the main skill.'), 'skills', 'block')
        if not main:
            return out
        mine = [x for x in c['comps'] if x['main']]
        hits = [x for x in mine if x['hit'] and not x['_support']]
        lead = self.lead(c)
        now = next((self.b.avail(p, c['load'], c['lang']) for p in c['picks'] if p['s']['id'] == main['id']), None)
        if now and now['state'] in ('blocked', 'planned') and now['code'] != 'weapon':
            add(0, 'shut', t(f'{main["name"]} şu an kullanılamaz', f'{main["name"]} cannot be used now'), now['why'], t('Aşağıdaki sayılar ancak bu şart sağlanınca geçerlidir.', 'The numbers below hold only once this is met.'), 'skills', 'block')
        if any(x['lacks'] and not x['_weapon'] for x in hits):
            add(1, 'weapon', t('Uygun silah yok', 'No suitable weapon'), t(f'{main["name"]} için {main["weapon"]} gerekiyor. Silah olmadan taban hasar da yok.', f'{main["name"]} needs {main["weapon"]}. Without the weapon there is no base damage.'), t('Önce silahı seç.', 'Choose the weapon first.'), 'gear', 'block')
        elif lead and lead['base']['source'] == 'weapon' and lead['_weapon']:
            self.weak_weapon(lead, c, add)
        if lead and lead['base']['source'] == 'gem' and not lead['level'] and lead['levels'] > 1:
            add(3, 'level', t('Gem seviyesi yazılmadı', 'Gem level not entered'), t(f'{main["name"]} taban hasarını gem seviyesinden alıyor; seviyesi bilinmeden ne kadar vurduğu söylenemez.', f'{main["name"]} gets its base damage from the gem level; without it the size of the hit cannot be told.'), t('Skill\'ler sekmesinde seviyeyi yaz.', 'Enter the level in the Skills tab.'), 'skills', 'info')
        elif lead and not lead['level'] and lead['levels'] > 1 and not lead['minion']:
            add(6, 'level', t('Gem seviyesi yazılmadı', 'Gem level not entered'), t(f'Çarpan gem seviyesiyle büyür; {main["name"]} seviyesi yazılmadığı için vuruş sayısı verilmiyor.', f'The multiplier grows with the gem level; the level of {main["name"]} is not entered, so no hit number is given.'), t('Skill\'ler sekmesinde seviyeyi yaz.', 'Enter the level in the Skills tab.'), 'skills', 'info')
        if any(x['minion'] for x in mine):
            add(5, 'minion', t('Hasarı sen değil, minion veriyor', 'Your minion deals the damage, not you'), t('Silahının hasarı ve "Minions ..." yazmayan artışlar ona işlemez.', 'Your weapon damage and increases that do not say "Minions ..." do not affect it.'), t('"Minions deal increased Damage" gibi satırlara ve gem seviyesine bak.', 'Look for lines like "Minions deal increased Damage" and for gem levels.'), '', 'info')
        waste = self.wasted(c, mine)
        for name, why in waste['supports'][:3]:
            add(4, 'support:' + name, t(f'{name} hasarını artırmıyor', f'{name} does not raise your damage'), why, t('Yerine bu skill\'in parçalarına işleyen bir support dene.', 'Try a support that affects the parts of this skill.'), 'versus')
        for x in chains['broken'][:3] if not now or now['state'] not in ('blocked', 'planned', 'user') else ():      # ana skill kapalıyken "halka eksik" demek yanıltır
            add(3.5, 'chain:' + x['name'], t(f'{x["name"]} boşta: {x["eventName"]} yok', f'{x["name"]} idles: no {x["eventName"]}') if x['level'] == 'stop' else t(f'{x["name"]} etkisi çalışmıyor: {x["eventName"]} yok', f'The effect of {x["name"]} is off: no {x["eventName"]}'), x['text'], t('Onu üretecek bir parça ekle ya da bu parçayı çıkar.', 'Add a piece that makes it, or drop this one.'), 'chains')
        if lead and not lead['minion']:
            rows = self.judged(lead, c)
            sums = [self.factor(rows, k, 1) for k in lead['types']] or [(0, 1)]
            inc, more = max(s[0] for s in sums), max(s[1] for s in sums)
            outer = more > 1.01 or any(r['layer'] == 'extra' and r['state'] == 'yes' for r in rows)
            if inc >= 100 and not outer:
                add(7, 'layers', t('Tek katmana yığılmış', 'Stacked in one layer'), t(f'Kesin işleyen increased toplamın %{pct(inc)}, ama more ya da ek hasar yok. Yeni bir %10 increased artık vuruşunu yalnız %{pct(1000 / (100 + inc))} büyütür.', f'Your certain increased total is {pct(inc)}%, with no more or gained damage. Another 10% increased now raises your hit by only {pct(1000 / (100 + inc))}%.'),
                    t('Başka bir katmana bak: more, ek olarak kazanılan, direnç delme.', 'Look at another layer: more, gained as extra, penetration.'), 'opps')
            foe = [r for r in rows if r['layer'] == 'enemy' and r['state'] in ('yes', 'cond')]
            if set(lead['types']) & set(ELEMENTAL) and not foe:
                add(8, 'enemy', t('Boss direncine karşı bir şeyin yok', 'Nothing against boss resistance'), t(f'Hasarın {"/".join(k for k in lead["types"] if k in ELEMENTAL)}; direnç delme, Exposure ya da direnç düşüren bir Curse görünmüyor. Direncin sayısını bilmediğimiz için kaybı söyleyemeyiz.', f'You deal {"/".join(k for k in lead["types"] if k in ELEMENTAL)}; there is no penetration, Exposure or resistance Curse. We do not know the resistance, so we cannot say how much you lose.'), '', 'opps')
            cond = [r for r in rows if r['state'] == 'cond' and r['layer'] in ('increased', 'more', 'extra') and (r['value'] or 0) > 0]
            sure = [r for r in rows if r['state'] == 'yes' and r['layer'] in ('increased', 'more', 'extra') and not r['local'] and (r['value'] or 0) > 0]
            if len(cond) >= 2 and len(cond) > len(sure):
                add(9, 'cond', t('Artışların çoğu koşullu', 'Most of your increases are conditional'), t(f'{len(cond)} satır yalnız belli anlarda işliyor, {len(sure)} satır her zaman. Koşul sağlanmadığında hasarın düşer.', f'{len(cond)} lines work only at certain moments, {len(sure)} always. When the condition is off, your damage drops.'), '', 'layers', 'info')
            crit = [r for r in rows if r['layer'] == 'crit_bonus' and r['state'] == 'yes' and not r['local']]
            chance = self.crit(lead, rows, c)
            if crit and chance and chance['chance'] < 20:
                add(8.5, 'crit', t('Kritik bonusu var, şansı düşük', 'Critical bonus with a low chance'), t(f'Kritik şansın yaklaşık %{pct(chance["chance"])}; bonus vuruşlarının yalnız o kadarına işler.', f'Your critical chance is about {pct(chance["chance"])}%; the bonus works only on that share of hits.'), t('Önce kritik şansı, sonra bonus.', 'Chance first, bonus after.'), 'layers')
        if waste['lines']:
            names = ', '.join(dict.fromkeys(x['from'] for x in waste['lines']))
            add(7.5, 'waste', t(f'{len(waste["lines"])} hasar satırı boşa gidiyor', f'{len(waste["lines"])} damage lines are wasted'), t(f'Hasar yazdığı halde ana skill\'inin hiçbir parçasına işlemiyor: {names}.', f'They mention damage but affect no part of your main skill: {names}.'), t('Satırların nedenini Katmanlar bölümünde gör.', 'See the reasons in the Layers section.'), 'layers')
        for text in chains['contest'][:1]:
            add(8.7, 'contest', t('Aynı kaynağı iki parça istiyor', 'Two pieces want the same resource'), text, '', 'chains', 'info')
        c['waste'] = waste
        return sorted(out, key=lambda x: x['rank'])

    def lead(self, c):
        """Ana skill'in sayılara örnek olacak parçası: kendisinin, vuran, ilk parça."""
        mine = [x for x in c['comps'] if x['main'] and not x['_support'] and x['kind'] != 'ailment']
        hit, over = next((x for x in mine if x['hit']), None), next((x for x in mine if x['dot'] and not x['hit']), None)
        if hit and over and hit['kind'] == 'spell' and hit['source'] == over['source']:        # aynı skill hem vuruyor hem zamanla hasar veriyor: taban sayısı büyük olan (ikisi de aynı seviyenin oyun verisi)
            size = [sum(v[1] for v in x['base']['pool'].values()) for x in (hit, over)]
            return over if size[1] > size[0] else hit
        return hit or (mine[0] if mine else None)

    def weak_weapon(self, lead, c, add):
        t, w, level = c['t'], lead['_weapon'], c['char'].get('level')
        if not w['pasted'] and any('(' in line for line in w['lines']):
            add(6.5, 'rolls', t(f'{w["name"]} sayıları aralıklı', f'{w["name"]} has rolled values'), t('Elindeki eşyanın gerçek değerlerini bilmiyoruz; oyun verisindeki aralığı kullanıyoruz. Rune da dahil değil.', 'We do not know the real values of your copy; we use the range from the game data. Runes are not included either.'), t('Oyunda Ctrl+C ile kopyalayıp Ekipman\'a yapıştır.', 'Copy it in game with Ctrl+C and paste it in Gear.'), 'gear', 'info')
        if not lead['base']['known']:
            add(2.5, 'weaponnum', t('Silahın hasarı bilinmiyor', 'Weapon damage unknown'), t(f'{w["name"]} için sayı yok; tabanı seç ya da eşyayı yapıştır.', f'There are no numbers for {w["name"]}; choose its base or paste the item.'), '', 'gear', 'info')
            return
        if not level:
            return
        rate = lambda v: v.get('AttackRateBase') or 0
        mean = lambda v: ((v.get('PhysicalMin') or 0) + (v.get('PhysicalMax') or 0) + sum((v.get(k + 'Min') or 0) + (v.get(k + 'Max') or 0) for k in ('Fire', 'Cold', 'Lightning', 'Chaos'))) / 2
        need, spot = lead['_pick']['s']['weapon'], 'main2' if w is c['load']['main2'] else 'main'
        fit = [(mean(b['values']) * rate(b['values']), b) for b in self.d.bases.values() if b.get('type') == w['type'] and b.get('values') and not b['name'].startswith('Runeforged') and (b['req'].get('level') or 0) <= level
               and (not need or discovery.usable(need, b['type']) == 'yes')
               and self.b.gate.wear(c, self.d.item({'base': b['name']}), spot)['ok'] is not False and not self.b.gate.light(c, self.d.item({'base': b['name']}), spot)]          # tabanın kendi satırı ("Cannot load or fire Ammunition") ana skill'i kapatıyorsa hedef gösterilmez
        if not fit:
            return
        best = max(fit, key=lambda x: x[0])[1]
        asks = ', '.join(f'{best["req"][k]} {name}' for name, k in self.b.ATTRS if best['req'].get(k))
        sure = self.b.gate.wear(c, self.d.item({'base': best['name']}), spot)['ok'] is True
        catch = '' if not asks else t(f' {asks} ister' + ('; sende var.' if sure else '; niteliklerin yazılmadığı için takabileceğin kesin değil.'), f' It needs {asks}' + ('; you have it.' if sure else '; your attributes are not entered, so it is not certain you can equip it.'))
        have = lead['base']['pool']
        mine = [sum(v[n] for v in have.values()) for n in range(3)]
        most = mean(best['values'])
        if mine[2] < most * 0.75:
            add(2, 'base', t('Silahının taban hasarı düşük', 'Your weapon has low base damage'),
                t(f'{w["name"]} vuruş başına ortalama {self.span(mine)} hasar taşıyor (kendi modları dahil). Seviyenin ({level}) yettiği {best["name"]} tabanı, hiç mod olmadan {pct(most)}.{catch} Skill çarpanın ve bütün artışların bu küçük sayıyı çarpıyor.',
                  f'{w["name"]} carries {self.span(mine)} damage per hit on average (its own mods included). The {best["name"]} base, within your level ({level}), has {pct(most)} with no mods at all.{catch} Your skill multiplier and every increase multiply this small number.'),
                t('Silahın özel satırı build\'inin temeli değilse önce tabanı büyüt. Örnek hedef: ', 'Unless its special line is the core of your build, raise the base first. Example target: ') + best['name'] + '.', 'gear', 'need', {'have': [round(x, 1) for x in mine], 'best': round(most, 1), 'base': best['name'], 'wear': 'yes' if sure else 'unknown', 'asks': asks, 'level': (best['req'].get('level') or 0)})

    def wasted(self, c, mine):
        """Ana skill'in hiçbir parçasına işlemeyen hasar satırları ve support'lar."""
        t, supports, lines = c['t'], [], []
        for p in c['picks']:
            if not c['main'] or p['s']['id'] != c['main']['id']:
                continue
            for i in p['supports']:
                if i not in p['s']['supports'] or len(self.d.gems[i]['effects']) > 1:
                    continue
                read = [(line, [self.verdict(x, self.d.gems[i]['name'], line, 'support', False, c) for x in mine if not x['_support']]) for line in self.texts(i)]
                read = [(line, rows) for line, rows in read if rows and rows[0]]
                if read and all(r['state'] == 'no' for _, rows in read for r in rows):
                    supports.append((self.d.gems[i]['name'], read[0][1][0]['why']))
        others = [x for x in c['comps'] if not x['main']]
        for name, line, where, local in dict.fromkeys(c['rows'][False]):
            rows = [self.verdict(x, name, line, where, local, c) for x in mine]
            if rows and rows[0] and rows[0]['layer'] not in ('speed', 'delivery') and (rows[0]['value'] or 0) >= 0 and all(r['state'] == 'no' for r in rows):
                also = [self.title(x) for x in others if (self.verdict(x, name, line, where, local, c) or {}).get('state') in ('yes', 'cond')]
                if not also:
                    lines.append({**self.brief(rows[0], c), 'layer': rows[0]['layer']})
        return {'supports': supports, 'lines': lines[:12]}

    # ---------- fırsatlar ----------
    def candidate(self, name, lines, comps, c, where='support'):
        """Denenen parçanın her bileşene etkisi: [{comp, layer, state, why, gain, line}]."""
        out = []
        for x in comps:
            rows = [r for line in lines for r in [self.verdict(x, name, line, where, False, c)] if r]
            good = [r for r in rows if r['state'] in ('yes', 'cond', 'wait') and ((r['value'] is None) or r['value'] > 0 or r['sub'] == 'resist')]
            if not good:
                continue
            best = min(good, key=lambda r: (('yes', 'cond', 'wait').index(r['state']), list(rules.LAYERS).index(r['layer']) if r['layer'] != 'more' else -1))
            out.append({'comp': self.title(x), 'id': x['id'], 'layer': best['layer'], 'layerName': rules.LAYERS[best['layer']][1 if c['lang'] == 'en' else 0], 'sub': best['sub'], 'state': best['state'], 'why': best['why'], 'line': best['line'],
                        'gain': self.gain(x, [(name, line, where) for line in lines], c)})
        return out

    def opportunities(self, c, chains):
        t, lang, main = c['t'], c['lang'], c['main']
        if not main:
            return []
        out, mine = [], [x for x in c['comps'] if x['main'] and not x['_support'] and x['kind'] != 'ailment']
        lead = self.lead(c)
        rows = self.judged(lead, c) if lead else []
        have = {r['layer'] for r in rows if r['state'] in ('yes', 'cond') and not r['local'] and (r['value'] is None or r['value'] > 0)}
        pick = next((p for p in c['picks'] if p['s']['id'] == main['id']), None)
        for x in chains['spare'] + [{'event': b['event'], 'eventName': b['eventName'], 'from': '', 'use': b['fill'], 'sure': False, 'need': b['name']} for b in chains['broken']]:
            for u in x['use'][:2]:
                if any(o['card']['id'] == u['card']['id'] for o in out):
                    next(o for o in out if o['card']['id'] == u['card']['id'])['how'].append(t(f'{x["eventName"]}: {x["from"] or "eksik halka"}', f'{x["eventName"]}: {x["from"] or "missing link"}'))
                    continue
                how = t(f'{x["from"]} zaten {x["eventName"]} yaratıyor; {u["card"]["name"]} onu kullanır.', f'{x["from"]} already makes {x["eventName"]}; {u["card"]["name"]} uses it.') if not x.get('need') else t(f'{x["need"]} için eksik olan {x["eventName"]} halkasını kurar.', f'It supplies the {x["eventName"]} that {x["need"]} lacks.')
                clear = x['event'] in CLEAR_ONLY
                out.append({'kind': 'chain', 'card': u['card'], 'how': [how], 'line': u['line'], 'on': [], 'layer': '', 'state': 'yes' if x['sure'] else 'cond', 'needs': '' if x['sure'] else t(f'{x["eventName"]} her vuruşta garanti değil.', f'{x["eventName"]} is not guaranteed on every hit.'),
                            'cost': [t(f'{x["eventName"]} etkisini tüketir.', f'It consumes {x["eventName"]}.')] if u['eats'] else [], 'where': 'clear' if clear else 'both', 'gain': None, 'rank': 1 if x['sure'] else 2, 'over': t('Yeni bir hasar parçası ekler; mevcut vuruşunu büyütmez.', 'It adds a new source of damage; it does not raise your current hit.')})
        if pick and lead:
            out += self.support_ideas(pick, mine, lead, have, c)
        best = {}                                                  # aynı support'un rütbelerinden yalnız en çok katkı veren kalır
        for o in out:
            key = re.sub(r' (?:I{1,3}|IV|V)$', '', o['card']['name'])
            if key not in best or (o['gain'] or o.get('if') or 0) >= (best[key]['gain'] or best[key].get('if') or 0):
                best[key] = o
        out = list(best.values())
        for o in out:
            if o['kind'] == 'chain':
                self.links_too(o, c, chains)
        out.sort(key=lambda o: (o['rank'], -(o['gain'] or 0)))
        kept, seen = [], {}
        for o in out:                                              # aynı katmandan en çok iki öneri: çeşit, liste uzunluğundan önemli
            key = o['layer'] + o.get('sub', '') if o['layer'] else 'chain'
            seen[key] = seen.get(key, 0) + 1
            if seen[key] <= (3 if key == 'chain' else 2):
                kept.append(o)
        return kept[:MAX_OPPS]

    def links_too(self, o, c, chains):
        """Önerilen parçanın build'le öteki bağları ve bozabileceği zincir."""
        t, lang, pieces = c['t'], c['lang'], self.pieces(c)
        wants = self.uses(o['card']['id'])
        made = {e: (pieces[i]['name'], sure) for i, p in pieces.items() for e, (sure, _) in self.makes(i, p, c).items()}
        for event, (_, line, eats, *_) in wants.items():
            name = self.ix.name(event, lang)
            if event in made and not any(name in h for h in o['how']):
                o['how'].append(t(f'{made[event][0]} yaratıyor: {name}. {o["card"]["name"]} bunu da kullanır.', f'{made[event][0]} makes {name}; {o["card"]["name"]} uses that too.'))
                o['rank'], o['state'] = (1, 'yes') if made[event][1] else (o['rank'], o['state'])
            if eats:
                rivals = [pieces[e['to']]['name'] for e in chains['edges'] if e['event'] in (event, 'shatter' if event == 'freeze' else event)]
                if rivals:
                    o['cost'].append(t(f'Aynı düşmanda {", ".join(dict.fromkeys(rivals))} için {name} kalmayabilir.', f'There may be no {name} left for {", ".join(dict.fromkeys(rivals))} on the same enemy.'))

    def support_ideas(self, pick, mine, lead, have, c):
        t, lang, s, out = c['t'], c['lang'], pick['s'], []
        family = lambda i: set(self.d.gems[i].get('family') or [re.sub(r' (?:I{1,3}|IV|V)$', '', self.d.gems[i]['name'])])
        used = {i for p in c['picks'] for i in p['supports']}
        taken = set().union(*(family(i) for i in pick['supports'] if i in self.d.gems)) if pick['supports'] else set()
        for i in s['supports']:
            gem, source = self.d.gems.get(i), self.ix.sources.get('gem:' + i)
            if not gem or not source or i in used or family(i) & taken or 'Lineage' in gem['tags'] or c['char'].get('level') and source['level'] > c['char']['level']:
                continue
            lines = self.texts(i)
            on = self.candidate(gem['name'], lines, mine, c)
            good = [x for x in on if x['state'] in ('yes', 'cond') and x['layer'] not in ('ailment', 'area', 'delivery', 'convert')]
            if not good or (good[0]['gain'] is not None and good[0]['gain'] <= 0) or any(re.search(r'\bcannot\b|deal no ', line, re.I) for line in lines):
                continue
            first = next((x for x in good if x['id'] == lead['id']), good[0])
            r = rules.read(first['line'])
            row = [x for x in [self.verdict(lead, gem['name'], line, 'support', False, c) for line in lines] if x]
            slow = [line for line in lines if re.search(r'Cooldown (?:of|Uses)|second Cooldown|\brequires?\b|Sacrifice|\b[Pp]enalty|cannot|\bless\b|\breduced\b', line)]
            bad = [line for line in lines if line in slow or linerules.drawback(line) or any(x['line'] == line and (x['value'] or 0) < 0 for x in row)]
            fresh = first['layer'] not in have
            if first['layer'] in ('crit_chance', 'crit_bonus') and (first['gain'] or 0) < 5:
                continue
            missing = [x['name'] for x in mine and [{'name': self.title(y)} for y in mine if self.title(y) not in {g['comp'] for g in good}]]
            cost = [self.ix.row(line, lang)[1] or line for line in bad[:2]]
            if source.get('spirit'):
                cost.append(t(f'{source["spirit"]} Spirit ayırır.', f'Reserves {source["spirit"]} Spirit.'))
            boss = first['layer'] == 'enemy' or bool(re.search(r'Rare|Unique', first['line']))
            rank = 3 + (first['id'] != lead['id']) * 1.5 + (first['state'] != 'yes') * 2 + (not fresh) * 0.5 + (first['layer'] == 'enemy') * 0.5 + (first['layer'] == 'speed') * 1 + (2 if any(re.search(r'Cooldown|require', x) for x in slow) else 0.6 if slow else 0)
            out.append({'kind': 'support', 'card': self.ix.card(source['id'], lang), 'how': [t(f'{first["layerName"]} katmanına girer: {rules.LAYERS[first["layer"]][2]}', f'It goes into the {first["layerName"]} layer: {rules.LAYERS[first["layer"]][3]}')], 'line': self.ix.row(first['line'], lang, gem['name']),
                        'on': good, 'miss': missing, 'layer': first['layer'], 'sub': first['sub'], 'state': first['state'], 'needs': '' if first['state'] == 'yes' else (linerules.clause(first['line']) or first['why']), 'cost': cost, 'where': 'boss' if boss else 'both', 'gain': first['gain'] if first['state'] == 'yes' else None,
                        'if': round(r['value'], 1) if r and r['value'] and first['state'] == 'cond' and r['layer'] == 'more' and not r['varies'] else None, 'rank': rank,
                        'over': t('Bu katmanda kesin çalışan bir şeyin yok.', 'You have nothing certain in this layer.') if fresh else t('Bu katmanda zaten satırların var; çarpansa yine ayrı çarpar, increased ise toplanır.', 'You already have lines in this layer; a multiplier still multiplies separately, increased adds up.')})
        return out

    # ---------- pasif verimi ----------
    def passives(self, c):
        t, nodes, lead = c['t'], self.d.tree.get('nodes') or {}, self.lead(c)
        taken = c['report'].get('nodes') or []
        out = {'taken': len([i for i in taken if not nodes[i].get('a')]), 'damage': 0, 'idle': [], 'next': [], 'cls': c['char'].get('cls') or ''}
        if not lead:
            return out
        for i in taken:
            rows = [(line, r) for block in self.b.node_lines(i, c['char']) for line in block.split('\n') for r in [self.verdict(lead, nodes[i]['n'], line, 'tree', False, c)] if r]
            if any(r['state'] in ('yes', 'cond') for _, r in rows):
                out['damage'] += 1
            elif rows and nodes[i].get('t') != 'keystone':
                out['idle'].append({'id': i, 'name': nodes[i]['n'], 'line': self.ix.row(rows[0][0], c['lang'], nodes[i]['n']), 'why': rows[0][1]['why']})
        out['idle'] = out['idle'][:6]
        ideas = (c['report'].get('ideas') or {}).get('passives') or {}
        read = lambda ids: [(nodes[k]['n'], line, 'tree') for k in dict.fromkeys(ids) if k in nodes for block in self.b.node_lines(k, c['char']) for line in block.split('\n')]
        judge = lambda rows: [r for name, line, _ in rows for r in [self.verdict(lead, name, line, 'tree', False, c)] if r]
        good = lambda r: r['state'] in ('yes', 'cond', 'wait') and r['layer'] != 'ailment' and (r['value'] is None or r['value'] > 0 or r['sub'] == 'resist')
        far = self.b.distance(c['char']['cls'], taken) if out['cls'] else {}
        start = {i for i, v in far.items() if v == 0}
        near = [i for i, v in far.items() if 0 < v <= 6 and nodes.get(i, {}).get('t') == 'notable' and not nodes[i].get('a')] if taken else [r['node'] for r in ideas.get('now') or []]
        found = []
        small = sorted(((-(g / far[i]), i) for i, v in far.items() if 0 < v <= 4 and nodes.get(i, {}).get('t') not in ('notable', 'keystone', 'socket') and not nodes[i].get('a') for g in [self.gain(lead, read([i]), c)] if g), key=lambda x: x[0])[:4] if out['cls'] else []
        for i in [*near, *(i for _, i in small)]:
            rows = [r for r in judge(read([i])) if good(r)]
            gain = self.gain(lead, read([i]), c)
            if rows and i in far and (gain is None or gain > 0):
                found.append((-(gain or 0) / max(far[i], 1), i, gain, rows))
        for _, i, gain, rows in sorted(found, key=lambda x: (x[2] is None, x[0]))[:9]:
            ways = self.stones.paths(i, c, far, start)
            path = [str(x) for x in ways[0]['nodes']] if ways else []
            row = self.reach(i, path, gain, rows, read, judge, nodes, c, lead)
            stop = self.stop(path, i, row, read, nodes, c, lead)
            if stop:
                row['stop'] = stop
            if len(ways) > 1:                                      # daha uzun ama daha çok yarayan yol
                other = self.reach(i, [str(x) for x in ways[1]['nodes']], gain, rows, read, judge, nodes, c, lead)
                if other['whole'] and other['whole'] > (row['whole'] or 0):
                    row['alt'] = {'points': other['points'], 'whole': other['whole'], 'each': other['each']}
            out['next'].append({**row, '_path': path})
        kept = []                                                  # aynı yolun ardışık küçük pasifleri tek öneri olur: verimi düşmeyen en uzak durak
        for x in sorted(out['next'], key=lambda x: (not x['small'], -x['points'])):
            if not x['small'] or x['each'] and not any(x['id'] in y['_path'] and y['small'] and y['each'] >= x['each'] * 0.85 for y in kept):
                kept.append(x)
        out['next'] = kept
        out['next'] = [{k: v for k, v in x.items() if k != '_path'} for x in sorted(out['next'], key=lambda x: (x['gain'] is None or x['state'] != 'yes', -(x['each'] or 0)))[:5]]
        return out

    def reach(self, i, path, gain, rows, read, judge, nodes, c, lead):
        """Bir pasif hedefinin dökümü: hedefin kendi katkısı, yoldakilerin katkısı, toplam puan, boşta kalan hasar satırları, yanında gelen savunma ve kaynak."""
        lines, road = read([*path, i]), [k for k in path if k != i]
        whole, points = self.gain(lead, lines, c) if path else None, len(dict.fromkeys([*path, i])) if path else None
        best = min(rows, key=lambda r: ('yes', 'cond', 'wait').index(r['state']))
        extra = lambda test: [self.ix.row(line, c['lang'], name) for name, line in dict.fromkeys((name, line) for name, line, _ in lines) if test(line)][:3]
        return {'id': i, 'name': nodes[i]['n'], 'small': nodes[i].get('t') != 'notable', 'points': points or 0, 'gain': gain, 'road': self.gain(lead, read(road), c) if road else 0, 'whole': whole, 'each': round(whole / points, 1) if whole and points else None,
                'layer': rules.LAYERS[best['layer']][1 if c['lang'] == 'en' else 0], 'state': best['state'], 'why': best['why'], 'line': self.ix.row(best['line'], c['lang'], nodes[i]['n']), 'far': bool((points or 0) > 4),
                'idle': [{'line': self.ix.row(r['line'], c['lang'], name), 'why': r['why']} for name, line, _ in dict.fromkeys(lines) for r in judge([(name, line, 'tree')]) if r['state'] in ('no', 'open') and (r['value'] or 0) >= 0][:4],
                'guard': extra(lambda x: linerules.role(x) == 'guard' and linerules.sway_up(x)), 'fuel': extra(lambda x: linerules.effect(x) == 'resource')}

    def stop(self, path, i, row, read, nodes, c, lead):
        """Katkının çoğu yoldan geliyorsa ve hedef o kadar etmiyorsa daha verimli bitiş noktası: puan başına katkısı en yüksek erken durak."""
        if not row['each'] or len(path) < 2:
            return None
        best = None
        for n in range(1, len(path)):
            got = self.gain(lead, read(path[:n]), c)
            if got and (not best or got / n > best['whole'] / best['points']):
                best = {'id': path[n - 1], 'name': nodes[path[n - 1]].get('n') or '', 'points': n, 'whole': got, 'each': round(got / n, 1)}
        return best if best and best['each'] > row['each'] * 1.15 else None

    # ---------- öncelik ----------
    def steps(self, c, limits, opps, passives):
        """En çok beş adım. Sıra açık bir kuraldır (puan değil): çalışmayan -> taban -> kopuk zincir -> boşa giden support -> hazır fırsat -> katman dengesi -> pasif."""
        t, out = c['t'], []
        put = lambda key, title, why, go, level, card=None: out.append({'key': key, 'title': title, 'why': why, 'go': go, 'level': level, 'card': card})
        for x in limits:
            if x['level'] in ('block', 'need') and x['rank'] < 6:
                put(x['key'], x['title'], x['fix'] or x['text'], x['go'], x['level'])
        sure = [o for o in opps if o['state'] == 'yes']
        for o in ([o for o in sure if o['kind'] == 'chain'][:1] + [o for o in sure if o['kind'] == 'support'][:2]):
            gain = t(f' Bu vuruşa göreli katkısı: +%{pct(o["gain"])}.', f' Relative effect on this hit: +{pct(o["gain"])}%.') if o['gain'] else ''
            put('opp:' + o['card']['name'], t(f'{o["card"]["name"]} dene', f'Try {o["card"]["name"]}'), o['how'][0] + gain, 'versus' if o['kind'] == 'support' else 'opps', 'idea', o['card'])
        for x in limits:
            if x['level'] == 'need' and x['rank'] >= 6:
                put(x['key'], x['title'], x['fix'] or x['text'], x['go'], 'idea')
        near = next((p for p in passives['next'] if p['each'] and p['state'] == 'yes'), None)
        if near:
            put('passive', t(f'{near["name"]}: {near["points"]} puan', f'{near["name"]}: {near["points"]} points'), t(f'Yoluyla birlikte vuruşuna göreli katkısı +%{pct(near["whole"])} (puan başına yaklaşık %{pct(near["each"])}).', f'With its path, its relative effect on your hit is +{pct(near["whole"])}% (about {pct(near["each"])}% per point).'), 'passives', 'idea')
        return out[:MAX_STEPS]

    # ---------- {op: 'damage'} ----------
    def report(self, request):
        c = self.look(request)
        t, lang = c['t'], c['lang']
        chains = self.chains(c)
        order = sorted(c['comps'], key=lambda x: (not x['main'], bool(x['_support']), x['kind'] == 'ailment'))
        shown = [self.show(x, c) for x in order]
        limits, opps = self.limits(c, shown, chains), self.opportunities(c, chains)
        passives = self.passives(c)
        fixed = lambda rows: [{k: v for k, v in x.items() if k != 'rank'} for x in rows]
        unknown = list(dict.fromkeys(m for x in shown if x['main'] for m in x['calc']['missing']))
        never = [t('Düşmanın direnci ve zırhı', 'Enemy resistance and armour'), t('Saniyede kaç isabet olduğu', 'How many hits land per second'), t('Koşulların ne kadar süre açık kaldığı', 'How long conditions stay up')]
        pick = next((p for p in c['picks'] if c['main'] and p['s']['id'] == c['main']['id']), None)
        off = [{'name': r['name'], 'gem': r['gemId'], 'img': r.get('img') or '', 'kind': r['off']['kind'], 'why': r['off']['why'], 'line': r['off']['line']} for x in c['load']['shut'] for r in [self.b.dark(x, c['load'], c['char'], [], lang)]]
        return {'gates': self.b.gate.worn(c, lang), 'off': off, 'main': c['main'] and {'name': c['main']['name'], 'id': c['main']['id'], 'gem': c['main']['gem'], 'lead': (self.lead(c) or {}).get('id', '')}, 'comps': shown, 'limits': fixed(limits), 'chains': {k: chains[k] for k in ('list', 'broken', 'spare', 'contest', 'perks')},
                'waste': [x for x in (c.get('waste') or {}).get('lines', [])], 'opps': fixed(opps), 'steps': self.steps(c, limits, opps, passives), 'passives': passives, 'unknown': unknown, 'never': never, 'boss': self.boss(c, shown),
                'supports': [{'id': i, 'name': self.d.gems[i]['name']} for i in (pick['supports'] if pick else []) if i in self.d.gems], 'gear': self.gear_ideas(c),
                'rules': [{'text': r[3 if lang == 'en' else 2], 'source': r[0], 'state': {'data': t('oyun verisi', 'game data'), 'glossary': t('oyunun terim açıklaması', 'game glossary'), 'pob': t('Path of Building 2 hesabı', 'Path of Building 2 calculation'), 'text': t('satırın metni', 'the line itself')}[r[1]]} for r in rules.RULES.values()], 'version': self.version[:10]}

    def boss(self, c, shown):
        """Boss hasarının neden farklı olduğu: yalnız bu build'de bulunan nedenler."""
        t, out = c['t'], []
        gone = [x['name'] for x in shown if x['clear']]
        if gone:
            out.append(t(f'{", ".join(dict.fromkeys(gone))} ölen ya da parçalanan düşman ister. Yalnız başına duran bir boss\'ta bu hasar yoktur.', f'{", ".join(dict.fromkeys(gone))} needs an enemy to die or Shatter. Against a lone boss this damage is absent.'))
        shots = [x for x in shown if x['main'] and x['shots'] and x['shots'] > 1]
        for x in shots[:1]:
            merge = next((v for k, v in x['facts'] if k == 'Projectile'), '')
            out.append(f'{x["name"]}: {merge}.')
        if any(r['layer'] == 'area' and r['state'] == 'yes' for x in c['comps'] if x['main'] and not x['minion'] and x['kind'] != 'ailment' for r in self.judged(x, c)):
            out.append(t('Alan artışların daha çok düşmana ulaştırır; tek hedefte vuruşu büyütmez.', 'Your area increases reach more enemies; they do not raise the hit on one target.'))
        if any(set(x['types']) & set(ELEMENTAL) for x in shown if x['main']):
            out.append(t('Boss\'ların elemental direnci genelde daha yüksektir; Exposure güçlü düşmanda daha az etki eder. Sayıyı bilmediğimiz için oran vermiyoruz.', 'Bosses usually have more elemental resistance, and Exposure is weaker on strong enemies. We do not know the number, so we give no ratio.'))
        return out

    def gear_ideas(self, c):
        """Rare eşyada bu hasara işleyen satır türleri, yuva yuva: Eşya danışmanının mod listesinden. Örnek hedeftir, elindeki eşya değildir."""
        t, lead, out = c['t'], self.lead(c), []
        if not lead or lead['minion']:
            return out
        slots = [('main', gearadvisor.TYPE_SLOT.get(lead['_weapon']['type'], ''))] if lead['_weapon'] and lead['base']['source'] == 'weapon' else []
        slots += [(k, k) for k in ('gloves', 'ring', 'amulet')]
        for slot, key in slots:
            mods, seen = (self.gear.slots.get(key) or {}).get('mods') or [], {}
            for m in mods:
                line = m['tiers'][-1]['text'] if m.get('tiers') else ''
                if not line or m.get('corrupt') or '\n' in line:
                    continue
                r = self.verdict(lead, '', line, 'gear', slot == 'main' and self.gear.is_local(line, 'w_'), c)
                if r and r['state'] == 'yes' and (r['value'] or 0) > 0 and r['layer'] in rules.HIT_LAYERS + ('speed', 'enemy'):
                    layer = 'base' if r['local'] and r['layer'] in ('increased', 'added') else r['layer']
                    seen.setdefault(layer, re.sub(r'\(?-?\d[\d.]*(?:--?[\d.]+)?\)?', '#', line))
            if seen:
                out.append({'slot': slot, 'rows': [{'layer': rules.LAYERS[k][1 if c['lang'] == 'en' else 0], 'line': v} for k, v in sorted(seen.items(), key=lambda x: list(rules.LAYERS).index(x[0]))][:5]})
        return out

    # ---------- {op: 'damagevs'} ----------
    def versus(self, request):
        """İki support'un aynı skill'deki etkisi, parça parça. pick: skill'in gem kimliği, supports: [a, b]. Kazanan ilan edilmez; neyi değiştirdikleri söylenir."""
        c = self.look(request)
        t, lang = c['t'], c['lang']
        pick = next((p for p in c['picks'] if p['s']['gem'] == request.get('pick') and not p.get('host')), None)
        ids = [i for i in dict.fromkeys(str(x) for x in (request.get('supports') or [])[:2]) if i in self.d.gems and self.d.gems[i]['support']]
        if not pick or len(ids) != 2:
            return {'error': 'pick'}
        bare = {**request, 'skills': [{**r, 'supports': [i for i in r.get('supports') or [] if i not in ids]} if isinstance(r, dict) and r.get('gem') == request['pick'] else r for r in request.get('skills') or []]}
        base = self.look(bare)                                     # ikisi de takılı değilken: adil karşılaştırma
        mine = [x for x in base['comps'] if x['source'] == pick['s']['id'] and x['kind'] != 'ailment' and not x['_support']]
        plain = next(p for p in base['picks'] if p['s']['id'] == pick['s']['id'])
        now = self.d.gems[pick['s']['gem']] and self.price(plain, base)
        out = []
        for i in ids:
            gem, lines = self.d.gems[i], self.texts(i)
            fits = i in pick['s']['supports']
            rows = []
            for x in mine:
                read = [r for line in lines for r in [self.verdict(x, gem['name'], line, 'support', False, base)] if r]
                rows.append({'comp': self.title(x), 'types': x['types'], 'gain': self.gain(x, [(gem['name'], line, 'support') for line in lines], base), 'rows': [self.brief(r, base) | {'layer': rules.LAYERS[r['layer']][1 if lang == 'en' else 0], 'key': r['layer']} for r in read], 'area': self.wider(x, read, base)})
            has = lambda key, st=('yes', 'cond'): any(r['key'] in key and r['state'] in st for x in rows for r in x['rows'])
            inner = len(gem['effects']) > 1
            say = []
            if inner:
                say.append(t('Kendi ayrı hasar parçasını ekler; mevcut vuruşunu büyütmez.', 'It adds its own separate damage; it does not raise your current hit.'))
            if has(('increased', 'more', 'extra', 'added', 'crit_chance', 'crit_bonus')):
                say.append(t('Vuruşun kendisini büyütür: tek hedefte de harita temizlerken de işler.', 'It raises the hit itself: it works on a single target and while clearing.'))
            if has(('area',)):
                say.append(t('Alanı büyütür: daha çok düşmana ulaşır. Tek hedefte vuruş aynı kalır; patlamalar üst üste geliyorsa daha çoğu aynı hedefe ulaşabilir, ama kaçının ulaşacağını bilemeyiz.', 'It widens the area: you reach more enemies. On one target the hit stays the same; if explosions overlap more of them may reach the target, but we cannot know how many.'))
            if has(('enemy',)):
                say.append(t('Düşmanın korumasını düşürür: farkı dirençli düşmanda, özellikle boss\'ta görülür.', 'It lowers enemy mitigation: the difference shows on resistant enemies, above all bosses.'))
            if has(('speed',)):
                say.append(t('Vuruşu değil, ne sıklıkla vurduğunu değiştirir.', 'It changes how often you hit, not the hit.'))
            if not say:
                say.append(t('Bu skill\'in hasar parçalarına işleyen bir satırı görünmüyor.', 'We see no line that affects the damage parts of this skill.'))
            plugged = {**plain, 'supports': [*plain['supports'], i]}
            cost = self.price(plugged, base)
            conds = [r['line'] for x in rows for r in x['rows'] if r['state'] == 'cond' and r['key'] != 'level']
            out.append({'id': i, 'name': gem['name'], 'card': self.ix.card('gem:' + i, lang), 'fits': fits, 'lines': [self.ix.row(line, lang, gem['name']) for line in lines], 'parts': rows, 'say': say, 'cost': cost and cost.get('value'), 'costState': cost and cost['state'], 'costBy': (cost or {}).get('unit', ''),
                        'times': next(iter(gem['effects'][0].get('info', {}).values()), {}).get('manaMultiplier') or 0, 'conds': [list(x) for x in dict.fromkeys(tuple(x) for x in conds)]})
        return {'skill': pick['s']['name'], 'sides': out, 'costNow': now and now.get('value'), 'end': self.closing(out, t)}

    def price(self, pick, c):
        return self.b.loop.price(pick, c['load'])

    def wider(self, comp, read, c):
        """Alan artışının yarıçapa etkisi (PoB: yarıçap alanın kareköküyle büyür). Metinde yarıçap yazmıyorsa yalnız oran."""
        rows = [r for r in self.judged(comp, c) if r['layer'] == 'area' and r['state'] == 'yes' and r['value'] is not None and not r['mult']]
        new = [r['value'] for r in read if r['layer'] == 'area' and r['state'] == 'yes' and r['value'] is not None and not r['mult']]
        if not new:
            return None
        have = sum(r['value'] for r in rows)
        before, after = 1 + have / 100, 1 + (have + sum(new)) / 100
        radius = next((float(m.group(1)) for line in comp['_lines'] for m in [re.search(r'radius is ([\d.]+) met', line)] if m), None)
        return {'area': round(100 * (after / before - 1), 1), 'radius': round(100 * ((after / before) ** 0.5 - 1), 1), 'from': radius and round(radius * before ** 0.5, 2), 'to': radius and round(radius * after ** 0.5, 2)}

    @staticmethod
    def closing(sides, t):
        """Karşılaştırmanın sonucu: hangisi neye yarar."""
        best = [max((x['gain'] or 0 for x in s['parts']), default=0) for s in sides]
        wide = [any(x['area'] for x in s['parts']) for s in sides]
        a, b = sides
        out = []
        if best[0] != best[1]:
            hi, lo = (a, b) if best[0] > best[1] else (b, a)
            out.append(t(f'Vuruşu daha çok büyüten: {hi["name"]} (+%{pct(max(best))}' + (f'; {lo["name"]} +%{pct(min(best))}' if min(best) else f'; {lo["name"]} kesin bir artış vermiyor') + ').', f'Raises the hit more: {hi["name"]} (+{pct(max(best))}%' + (f'; {lo["name"]} +{pct(min(best))}%' if min(best) else f'; {lo["name"]} gives no certain increase') + ').'))
        if wide[0] != wide[1]:
            w = a if wide[0] else b
            out.append(t(f'Daha geniş alana ulaşan: {w["name"]}. Kalabalıkta işe yarar.', f'Reaches a wider area: {w["name"]}. Useful against groups.'))
        if a['cost'] and b['cost'] and a['cost'] != b['cost']:
            hi = a if a['cost'] > b['cost'] else b
            out.append(t(f'Daha pahalıya gelen: {hi["name"]}.', f'Costs more: {hi["name"]}.'))
        if not out:
            out.append(t('Kesin sayılarla ayrılmıyorlar; koşullarına ve hangi parçaya işlediklerine göre seç.', 'Certain numbers do not separate them; choose by their conditions and by the part they affect.'))
        return out

    # ---------- {op: 'damagetry'} ----------
    def trial(self, request):
        """{before, after}: iki halin hasar parçaları ve mekanik farkı. Kaydedilen build'e dokunmaz; sonucu istemci uygular ya da atar."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        bodies = [{**(request.get(k) if isinstance(request.get(k), dict) else {}), 'lang': lang} for k in ('before', 'after')]
        a = self.look({k: v for k, v in bodies[0].items() if k != 'op'})
        bodies[1] = self.same_main(bodies[0], bodies[1], a)
        b = self.look({**{k: v for k, v in bodies[1].items() if k != 'op'}, 'brief': True})          # denenen halin öneri listeleri gösterilmez, kurulmaz
        t = a['t']
        old, new = ({x['id']: x for x in c['comps']} for c in (a, b))
        rows = []
        for i in [*old, *(i for i in new if i not in old)]:
            x, y = old.get(i), new.get(i)
            if not x or not y:
                rows.append({'name': self.title(x or y), 'change': 'gone' if x else 'new', 'types': (x or y)['types'], 'main': (x or y)['main']})
                continue
            p, q = self.solve(x, a), self.solve(y, b)
            ratio, why = self.ratio(x, y, a, b, p, q)
            row = {'name': self.title(y), 'change': 'same', 'main': y['main'], 'types': y['types'], 'was': x['types'], 'ratio': ratio, 'why': why, 'before': p['hit'], 'after': q['hit'], 'each': [p.get('each'), q.get('each')], 'crit': [p['crit'], q['crit']], 'layers': self.moved(x, y, a, b), 'base': [p.get('base'), q.get('base')]}
            if row['types'] != row['was'] or ratio not in (0, None) or row['layers'] or p['hit'] != q['hit'] or why:
                row['change'] = 'changed'
            rows.append(row)
        ca, cb = self.chains(a), self.chains(b)
        starved = {x['name']: x['text'] for x in cb['broken'] if x['level'] == 'stop' and x['id'] not in {y['id'] for y in ca['broken']}}
        for r, i in zip(rows, [*old, *(i for i in new if i not in old)]):          # onu başlatan halka koptu: sayısı aynı kalsa da artık tetiklenmez
            if i in old and i in new and new[i]['skill'] in starved and not new[i]['_support']:
                r.update(change='idle', ratio=None, layers=[], base=None, why=starved[new[i]['skill']])
        key = lambda e, c, names: (names[e['from']]['name'], e['event'], names[e['to']]['name'])
        ea, eb = {key(e, a, self.pieces(a)) for e in ca['edges']}, {key(e, b, self.pieces(b)) for e in cb['edges']}
        say = lambda rows: [f'{x} → {self.ix.name(e, lang)} → {y}' for x, e, y in sorted(rows)]
        costs = []
        for p in a['picks']:
            q = next((z for z in b['picks'] if z['s']['id'] == p['s']['id'] and z.get('host') == p.get('host')), None)
            u, v = self.price(p, a), q and self.price(q, b)
            if q and u and v and u.get('value') != v.get('value'):
                costs.append({'name': p['s']['name'], 'from': u.get('value'), 'to': v.get('value'), 'unit': v['unit'], 'state': 'about' if 'about' in (u['state'], v['state']) else v['state']})
        arms = []                                                  # silah değiştiyse tabanın kendisi (modsuz oyun verisi)
        for key, name in (('main', t('Ana el', 'Main hand')), ('main2', t('2. set ana el', 'Set 2 main hand'))):
            u, v = a['load'][key], b['load'][key]
            if (u and u['name']) != (v and v['name']):
                part = lambda w, k: ((w or {}).get('values') or {}).get(k)
                arms.append({'slot': name, 'from': u['name'] if u else '', 'to': v['name'] if v else '', 'rows': [[title, part(u, k), part(v, k)] for k, title in (('AttackRateBase', t('Taban saldırı hızı', 'Base attack rate')), ('CritChanceBase', t('Taban kritik şansı (%)', 'Base critical chance (%)')), ('ReloadTimeBase', t('Doldurma süresi (sn)', 'Reload time (s)'))) if part(u, k) != part(v, k)]})
        gates = [g for g in self.b.gate.worn(b, lang) if (g['item'], g['status']) not in {(x['item'], x['status']) for x in self.b.gate.worn(a, lang)}]
        lead, alive = self.b.gate.lead(b), {p['s']['name'] for p in b['picks'] + b['given'] if b['load']['avail'][p['at']]['state'] != 'blocked'}
        invalid = bool(a['main'] and lead and lead['s']['name'] not in alive)
        if invalid:                                                # ana skill kapalı: öbür parçaların artışı "hasar kazandın" gibi okunamaz
            for r in rows:
                r.update(ratio=None, layers=[], base=None, why=r['why'] if r['change'] == 'idle' else '')
                if r['change'] == 'changed':
                    r['change'] = 'same'
        what = self.dec.whatif({'before': bodies[0], 'after': bodies[1], 'lang': lang})
        heads = what.get('heads') or {}
        still = list(dict.fromkeys(m for x in new.values() if x['main'] for m in self.solve(x, b)['missing']))
        unsure = [t(f'{r["from"]}: "{r["line"]}" yalnız koşulu sağlanınca işler.', f'{r["from"]}: "{r["line"]}" works only while its condition holds.') for y in new.values() if y['main'] and y['kind'] != 'ailment' for r in self.judged(y, b) if r['state'] in ('cond', 'wait') and r['layer'] in rules.HIT_LAYERS + ('enemy',)
                  and y['id'] in old and r['line'] not in {z['line'] for z in self.judged(old[y['id']], a)}]
        return {'gates': gates, 'invalid': t(f'{lead["s"]["name"]} bu değişiklikle kullanılamaz: hasar karşılaştırması geçersiz.', f'{lead["s"]["name"]} cannot be used after this change: the damage comparison is not valid.') if invalid else '', 'parts': rows, 'chains': {'gained': say(eb - ea), 'lost': say(ea - eb), 'broken': [x['text'] for x in cb['broken'] if x['name'] not in {z['name'] for z in ca['broken']}]}, 'costs': costs, 'arms': arms, 'heads': {k: heads.get(k) or [] for k in ('direct', 'chain', 'gains', 'relief', 'toll', 'needs', 'eased')}, 'conflicts': what.get('conflicts') or [], 'needs': what.get('needs') or [],
                'unsure': list(dict.fromkeys(unsure))[:6], 'missing': still, 'quiet': all(r['change'] == 'same' for r in rows) and ea == eb and not costs}

    def nodes(self, request):
        """{before, after, deep}: pasif rotasının ya da toplu kaldırmanın önizlemesi. Yeni hesap yoktur: sayı trial ile aynı yoldan (look, solve, ratio), satırın türü linerules'tan, işleyip işlemediği verdict'ten gelir.
        lines: gelen (sign +) ve giden (sign -) satırlar; kind damage / defence / resource / utility / other; state yalnız damage'da: ana skill'e işliyor mu."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        first, second = ({**(request.get(k) if isinstance(request.get(k), dict) else {}), 'lang': lang} for k in ('before', 'after'))
        strip = lambda body: {k: v for k, v in body.items() if k != 'op'}
        key = json.dumps(first, sort_keys=True)
        kept = getattr(self, '_kept', None)                         # imleç gezerken build aynıdır: ilk hal bir kez okunur
        a = kept[1] if kept and kept[0] == key else self.look(strip(first))
        self._kept = (key, a)
        b = self.look({**strip(self.same_main(first, second, a)), 'brief': True})
        tree, lead = self.d.tree.get('nodes') or {}, self.lead(b) or self.lead(a)
        had, has = ([str(x) for x in body.get('nodes') or [] if str(x) in tree] for body in (first, second))
        rows, seen = [], {}
        for sign, ids, c in (('-', [i for i in had if i not in has], a), ('+', [i for i in has if i not in had], b)):
            for i in ids:
                for line in (x for block in self.b.node_lines(i, c['char']) for x in str(block).split('\n') if x.strip()):
                    if (sign, line) in seen:
                        seen[sign, line]['count'] += 1
                        continue
                    seen[sign, line] = row = {'sign': sign, 'line': line, 'count': 1, **self.kind_of(line, tree[i].get('n') or '', c)}
                    rows.append(row)
        out = {'main': lead['skill'] if lead else '', 'lines': rows, 'ratio': None, 'why': '', 'before': None, 'after': None, 'invalid': ''}
        gate = self.b.gate.lead(b)
        if a['main'] and gate and gate['s']['name'] not in {p['s']['name'] for p in b['picks'] + b['given'] if b['load']['avail'][p['at']]['state'] != 'blocked'}:
            out['invalid'] = a['t'](f'{gate["s"]["name"]} bu değişiklikle kullanılamaz: hasar karşılaştırması geçersiz.', f'{gate["s"]["name"]} cannot be used after this change: the damage comparison is not valid.')
        old, new = self.lead(a), self.lead(b)
        if old and new and old['id'] == new['id'] and not out['invalid']:
            p, q = self.solve(old, a), self.solve(new, b)
            ratio, why = self.ratio(old, new, a, b, p, q)
            out.update(ratio=ratio, why=why, before=p['hit'], after=q['hit'], part=self.title(new))
        if request.get('deep') and a['main']:
            tried = self.trial({'before': first, 'after': second, 'lang': lang})
            out['chains'], out['unsure'], out['invalid'] = {k: tried['chains'][k] for k in ('gained', 'lost', 'broken')}, tried['unsure'], out['invalid'] or tried['invalid']
        return out

    def kind_of(self, line, name, c):
        """Bir pasif satırının önizlemedeki yeri: ana skill'in vuran parçalarından birine değiyorsa hasar; değmiyorsa linerules'un ayrımı."""
        order = ('yes', 'cond', 'wait', 'open', 'no')
        found = [r for x in c['comps'] if x['main'] and not x['_support'] for r in [self.verdict(x, name, line, 'tree', False, c)] if r and r['state'] in order]
        if found:
            best = min(found, key=lambda r: order.index(r['state']))
            return {'kind': 'damage', 'state': best['state'], 'why': best['why'], 'layer': rules.LAYERS[best['layer']][1 if c['lang'] == 'en' else 0], 'hit': best['layer'] in rules.HIT_LAYERS, 'down': bool(best['value'] is not None and best['value'] < 0)}
        effect = linerules.effect(line)
        if linerules.role(line) == 'guard':
            return {'kind': 'defence', 'down': not linerules.sway_up(line)}
        return {'kind': {'defence': 'defence', 'resource': 'resource', 'utility': 'utility'}.get(effect, 'other')}

    @staticmethod
    def same_main(before, after, a):
        """Ana skill'i kullanıcı seçmediyse iki halde ayrı ayrı tahmin edilmez: ilk halin ana skill'i ikincide de sürer. Kullanıcı seçimi değiştirdiyse ona uyulur."""
        rows = [r for r in after.get('skills') or [] if isinstance(r, dict)]
        chosen = [r.get('role') == 'main' for body in (before, after) for r in body.get('skills') or [] if isinstance(r, dict)]
        if any(chosen) or not a['main'] or not any(r.get('gem') == a['main']['gem'] for r in rows):
            return after
        return {**after, 'skills': [{**r, 'role': 'main'} if r.get('gem') == a['main']['gem'] else r for r in rows]}

    def ratio(self, x, y, a, b, p, q):
        """(göreli değişim % ya da None, neden söylenemediği)."""
        t = a['t']
        if p['hit'] and q['hit'] and p['hit'][1]:
            m, n = p['raw'], q['raw']
            return round(100 * (n / m - 1), 1), ''
        if x['minion'] or x['kind'] == 'ailment':
            return None, ''
        if x['base']['known'] and y['base']['known'] and x['level'] == y['level'] and x['base']['source'] == 'weapon':          # aynı gem seviyesi: çarpan sadeleşir
            before, after = sum(self.total(x, self.judged(x, a), 1).values()), sum(self.total(y, self.judged(y, b), 1).values())
            return (round(100 * (after / before - 1), 1), '') if before else (None, '')
        if x['level'] != y['level']:
            return None, t('Gem seviyelerinden biri yazılmadığı için oran söylenemiyor.', 'One of the gem levels is not entered, so no ratio can be given.')
        old, new = self.judged(x, a), self.judged(y, b)
        same = lambda rows: sorted((r['line'], r['state']) for r in rows if r['layer'] in rules.HIT_LAYERS)
        if x['base']['pool'] == y['base']['pool'] and x['base']['source'] == 'gem' and sum(1 for v in x['base']['pool'].values() if v[1]) == 1:
            before, after = sum(self.total(x, old, 1).values()), sum(self.total(y, new, 1).values())
            return (round(100 * (after / before - 1), 1), '') if before else (None, '')
        return (0, '') if same(old) == same(new) and x['base'] == y['base'] else (None, t('Taban hasar bilinmediği için oran söylenemiyor.', 'The base damage is unknown, so no ratio can be given.'))

    def moved(self, x, y, a, b):
        """Katman katman değişen satırlar: [{'layer', 'in': [...], 'out': [...]}]."""
        out, lang = [], a['lang']
        old, new = ([r for r in self.judged(z, c) if r['state'] != 'no'] for z, c in ((x, a), (y, b)))
        for key in rules.LAYERS:
            u, v = ([(r['from'], r['line'], r['state'], (r['value'] or 0) < 0 and r['sub'] != 'resist') for r in rows if r['layer'] == key] for rows in (old, new))
            plus, minus = list(v), list(u)
            for r in u:
                if r in plus:
                    plus.remove(r)
                    minus.remove(r)
            if plus or minus:
                pack = lambda rows: [{'line': self.ix.row(line, lang, who), 'state': state, 'down': down} for who, line, state, down in rows][:6]
                out.append({'layer': rules.LAYERS[key][1 if lang == 'en' else 0], 'in': pack(plus), 'out': pack(minus)})
        return out

