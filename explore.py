"""Keşfet (/mekanik) çalışma alanının sunucu yarısı: süzgeçler, cümleden niyet, parçalar, mekanik zinciri fikirleri, inceleme, grafik, karşılaştırma, keşif listesi.

İkinci bir mekanik motoru DEĞİLDİR: olaylar mechanics.Index'ten, silah ve hasar uyumu discovery.Discovery'den gelir. Buradaki iş onları süzmek, zincir
olarak anlatmak ve her bağın dayanağını (oyun metni / kural / dolaylı / doğrulanmamış / uyumsuz) yazmaktır. DPS, puan ya da fiyat üretilmez; bilinmeyen
'bilinmiyor' olarak döner. POST /api/explore {op, lang, ...}; istek önbelleğe alınır, hiçbir şey saklanmaz.
"""
import itertools
import re

import conditions as rule
import discovery
import explorerules as book
import gearrules
import linerules
import mechanics
import mechrules as rules

REACH = ('direct', 'worn', 'via')
BRIDGE_NOT = re.compile(r'Minion|Totem|Allies|Thorns|taken|[Tt]ake |[Ww]hen (?:you|an? )|[Rr]ecently|\bif you|[Ff]or each')
DAMAGE, WEAPONS = discovery.DAMAGE, discovery.WEAPONS
KINDS = ('unique', 'skill', 'support', 'ascendancy', 'passive')
PAGE, IDEAS, NEAR = 24, 60, 6
DOT = {'poison', 'bleed', 'ignite', 'corrupted_blood', 'blood_loss'}
KILLS = {'kill', 'enemy_dies', 'killing_blow', 'corpse'}
MOVE = re.compile(r'metres travelled|\b[Ww]hile (?:you are )?(?:moving|Moving|[Ss]printing)\b|with every step')
EVERY = re.compile(r'(?<!once )(?<!one )\b[Ee]very ([\d.()-]+) seconds?\b')
# Sınır ("no more than once every"), düşmana yarayan satır ve başka bir skill'in kullanımı kendiliğinden çalışma değildir.
NOT_AUTO = re.compile(r'[Nn]o more than|[Cc]annot create more|used while moving|^Enemies in your Presence (?:[Gg]ain|have \d+% increased)|instead Trigger')
NEARBY = re.compile(r'[Ee]nemies in your Presence\b')
FIRES = re.compile(r'[Tt]riggers? (?:Level \d+ )?([A-Z][\w\'’ -]+?)(?= (?:every|when|on|while|at|if|for|against|in)\b|[.,]|$)')
SPENDS = re.compile(r'\b(?:[Cc]onsum|[Ss]pend|[Ll]os)\w* (?:up to )?(?:all |an? |\d+ |your |the |any )*([A-Z][\w\' ]+?)(?= (?:to|when|on|every|from|if|and|in|for|while|per)\b|[.,]|$)')
DEALS = re.compile(r'as though dealing|\b[Dd]eal(?:s|ing)? [^.]*[Dd]amage|[Dd]amage to (?:enemies|surrounding)|are Ignited|Ignites enemies|Ignited Ground|Thorns [Dd]amage|[Ee]xplod|Damages enemies|Poison(?:s|ed) (?:enemies|by)')
HURTS = re.compile(r'^(?!.*(?:taken|Recoup)).*[Dd]amage')          # hasarını artıran satır; "Damage is taken from Mana" savunmadır
KIND_NAME = {'unique': ('eşya', 'item'), 'skill': ('skill', 'skill'), 'support': ('support', 'support'), 'passive': ('pasif', 'passive'), 'ascendancy': ('Ascendancy düğümü', 'Ascendancy node')}
# Güven: yalnız oyun metninin söylediği 'text'tir. (anahtar, sıra)
TRUST = ('text', 'rule', 'helper', 'unverified', 'conflict')


def texts(value, count=12, limit=120):
    return [x[:limit] for x in value if isinstance(x, str) and x][:count] if isinstance(value, list) else []


class Explorer:
    def __init__(self, engine, bench, fold, terms, slots=None, nicks=None):
        self.slots = slots or {}            # data/items.json: yuva -> çıkabilen modlar (can_have)
        self.d, self.ix, self.bench, self.fold = engine, engine.ix, bench, fold
        self.terms = {t['term']: t.get('text') or '' for t in terms if t.get('term')}
        self.rows = [s for s in self.ix.sources.values() if self.ix.offered(s['id']) and (not s.get('asc') or s['asc'] in self.ix.asc_names)]
        self.extra = {e: {'makes': {}, 'uses': {}} for e in book.EXTRA_RE}
        for s in self.rows:
            for line in s.get('text') or []:
                for event, (_, _, makes, uses) in book.EXTRA_RE.items():
                    if makes.search(line) and not linerules.drawback(line) and not re.match(r'^(?:Minions|Enemies|Allies)', line):
                        self.extra[event]['makes'].setdefault(s['id'], line)
                    elif uses.search(line) and not book.NOT_SCALING.search(line):
                        self.extra[event]['uses'].setdefault(s['id'], line)
        self.auto = {s['id']: found for s in self.rows if (found := self.behaviours(s))}
        # Ada göre bulma: yalnız eşya, skill ve support (pasif adları gündelik sözcüklerdir).
        events = {self.fold(w) for row in rules.EVENTS.values() for w in (row[1], row[2])}
        # Sıra: tam ad (uzun olan önce), sonra Keystone'un öteki adları ve Türkçe karşılıkları (keystoneadlari.json); kısmi ad en sonda, understand() içinde.
        whole = [(self.fold(s['name']), s['id']) for s in self.rows if s.get('keystone') or s['kind'] in ('unique', 'skill', 'support') and len(s['name']) > 4 and self.fold(s['name']) not in events]
        other = [(self.fold(w), s['id']) for s in self.rows if s.get('keystone') for w in (nicks or {}).get(s['name'], ())]
        self.names = [r for rows in (whole, other) for r in sorted(rows, key=lambda r: -len(r[0]))]
        self.styled = {}
        self.walls = {}                                  # kaynak -> [(savunma türü, satır)]
        for s in self.rows:
            rows = [(k, line) for line in s.get('text') or [] if s['kind'] not in ('skill', 'support') and not linerules.drawback(line) and not book.NOT_GUARD.search(line) for k in self.shields(line)]
            if rows:
                self.walls[s['id']] = rows

    # ---------- ortak ----------
    @staticmethod
    def shields(line):
        """Satırın gerçekten sağladığı savunma türleri (explorerules.DEFENCES). Kelimenin geçmesi yetmez: Life için linerules.shield, ötekiler için role karar verir."""
        out = []
        for k, (_, pattern) in book.DEFENCES.items():
            if not re.search(pattern, line):
                continue
            if k == 'life':
                ok = linerules.shield(line) in ('maxlife', 'regen', 'leech', 'recovery')
            elif k == 'manarec':
                ok = bool(linerules.sustain(line, 'Mana')) and linerules.sustain(line, 'Mana') != 'cost'
            elif k == 'ailment':
                ok = bool(re.search(r'Ailment Threshold', line)) and linerules.sway_up(line) and not re.search(r'\bper\b|^Gains?\b', line) or 'Threshold' not in line and any(e in book.AILMENT_NAMES for e in linerules.named(line)) or 'Ailment' in line and 'Threshold' not in line
            elif k == 'stun':
                ok = not re.search(r'reduced Stun Threshold|less Stun Threshold', line)
            else:
                ok = linerules.role(line) == 'guard' or k in ('as', 'mom')
            if ok:
                out.append(k)
        return out

    def useful(self, key, line, lang):
        """Savunma satırının ne işe yaradığı: satırın kendisine göre; genel açıklama yalnız satır tür yazmıyorsa."""
        n = 1 if lang == 'en' else 0
        if key == 'life':
            return linerules.SHIELDS[linerules.shield(line)][2 + n]
        if key == 'ailment':
            if 'Threshold' in line:
                return book.THRESHOLD[n]
            names = [book.AILMENT_NAMES[e] for e in linerules.named(line) if e in book.AILMENT_NAMES]
            return book.ONLY_AILMENT[n].format(', '.join(names)) if names else self.say(book.WHEN_USEFUL[key], lang)
        if key == 'resist':
            kinds = [k for k in DAMAGE if re.search(rf'\b{k}\b', line.split('Resistance')[0])]
            return book.ONLY_RESIST[n].format(', '.join(kinds)) if kinds and 'all ' not in line else self.say(book.WHEN_USEFUL[key], lang)
        return self.say(book.WHEN_USEFUL[key], lang)

    def armour(self, s, lang):
        """Parçanın savunma ve bedel satırları: [{'kind', 'name', 'say', 'line', 'cost'}]. Koruma ile bedel ayrı söylenir; satır Life'tan götürüyorsa savunma sayılmaz."""
        n, out = 1 if lang == 'en' else 0, []
        for key, line in self.walls.get(s['id'], ()):
            kind = linerules.shield(line) if key == 'life' else ''
            out.append({'kind': kind or key, 'name': linerules.SHIELDS[kind][n] if kind else self.say(book.DEFENCES[key][0], lang), 'say': self.useful(key, line, lang), 'line': self.ix.row(line, lang), 'cost': False})
        for line in s.get('text') or () if s['kind'] not in ('skill', 'support') else ():
            kind = linerules.shield(line)
            if kind in ('cost', 'sacrifice', 'convert'):
                out.append({'kind': kind, 'name': linerules.SHIELDS[kind][n], 'say': linerules.SHIELDS[kind][2 + n], 'line': self.ix.row(line, lang), 'cost': kind != 'convert'})
            elif linerules.drawback(line) and linerules.purpose(line) in linerules.GUARDING | {'life'}:
                out.append({'kind': 'trade', 'name': ('Savunma bedeli', 'Defensive trade-off')[n], 'say': ('Bu satır savunmandan götürür.', 'This line takes away from your defence.')[n], 'line': self.ix.row(line, lang), 'cost': True})
        return out

    @staticmethod
    def say(pair, lang):
        return pair[1 if lang == 'en' else 0]

    def label(self, event, lang):
        return self.say(book.EXTRA[event], lang) if event in book.EXTRA else self.ix.name(event, lang)

    def known(self, event):
        return event in book.EXTRA or event in rules.EVENTS

    def request(self, raw):
        """İstek -> temiz süzgeçler. Tanınmayan değer atılır (link başkasından gelmiş olabilir)."""
        f = raw.get('filters') if isinstance(raw.get('filters'), dict) else {}
        pick = lambda key, allowed, count=8: [x for x in dict.fromkeys(texts(f.get(key), count)) if x in allowed]
        classes = {c for _, c in self.ix.asc_names.values()}
        out = {'cls': f.get('cls') if f.get('cls') in classes else '', 'asc': f.get('asc') if isinstance(f.get('asc'), str) and f.get('asc') in self.ix.asc_names else '',
               'weapon': pick('weapon', WEAPONS), 'weapon2': pick('weapon2', WEAPONS), 'unique': [n for n in texts(f.get('unique')) if 'unique:' + n in self.ix.sources], 'skill': [g for g in texts(f.get('skill')) if 'gem:' + g in self.ix.sources],
               'damage': pick('damage', DAMAGE), 'style': pick('style', book.STYLES, 12), 'trigger': pick('trigger', book.TRIGGERS), 'defence': pick('defence', book.DEFENCES), 'resource': pick('resource', book.RESOURCES), 'focus': pick('focus', book.FOCUS)}
        if out['asc']:
            out['cls'] = self.ix.asc_names[out['asc']][1]
        return out

    def loads(self, f):
        """Süzgeçteki silahla kurulan kuşanımlar (her silah türü için bir tane). Unique silah seçildiyse o."""
        worn = [self.d.item({'name': n}) for n in f['unique']]
        arms, rest = [i for i in worn if i and i['slot'] == 'weapon'], [i for i in worn if i and i['slot'] != 'weapon']
        off, items = [i for i in rest if i['slot'] == 'offhand'], [i for i in rest if i['slot'] != 'offhand']
        second = self.d.item({'type': f['weapon2'][0]}) if f['weapon2'] else None
        mains = arms or [self.d.item({'type': kind}) for kind in f['weapon']]
        return [{'main': m, 'off': off[0] if off else None, 'main2': second, 'off2': None, 'items': items} for m in mains]

    # ---------- kendiliğinden çalışan etkiler ----------
    def behaviours(self, s):
        """Kaynağın kendi kendine çalışan etkileri: ne başlatır, hasar verir mi, ceset ya da hazırlık ister mi. Metnin söylemediği 'unknown' kalır."""
        out, lines = [], list(s.get('text') or [])
        for name in s.get('grants') or []:
            gem = self.ix.sources.get(self.ix.gem_names.get(name, ''))
            if gem and gem['use'] != 'used':
                lines += [(line, name) for line in gem['text']]
        for row in lines:
            line, via = row if isinstance(row, tuple) else (row, '')
            fired = FIRES.search(line)
            gem = self.ix.sources.get(self.ix.gem_names.get(fired.group(1).strip(), '')) if fired else None
            acts = bool(fired) or bool(re.search(r'^Drops? |leaving a trail|[Cc]reates? |[Rr]elease|[Ss]pawn|[Gg]ain |[Gg]rant|[Bb]linded|are (?:Ignited|Chilled|Shocked|Intimidated|Maimed|Hindered|Slowed)|Cursed|Consume a|[Ee]xplod|Retaliate|Thorns', line))
            if not acts or NOT_AUTO.search(line):
                continue
            every = EVERY.search(line)
            facts = [x for x in s['facts'] if x['line'] == line]
            hurt = any(x['rel'] == 'triggers_on' and x['event'] in ('hit_taken', 'enemy_hit', 'damage_taken') for x in facts) or bool(re.search(r'[\d)] (?:\w+ )?Thorns [Dd]amage', line))
            kills = any(x['rel'] == 'triggers_on' and x['event'] in KILLS for x in facts) or any(x['event'] in ('kill_explosion', 'chain_explosion') and x['rel'] == 'produces' for x in facts)
            start = 'moving' if MOVE.search(line) else 'interval' if every else 'presence' if NEARBY.search(line) and not hurt and not kills else 'hit_taken' if hurt else 'kill' if kills else ''
            if s.get('use') == 'used' and start in ('interval', 'presence', 'hit_taken') and not via:      # kullandığın bir skill'in kendi ritmi
                continue
            if not start or start != 'kill' and re.search(r'^(?:Minions|Allies|You and Allies)', line):
                continue
            if gem:
                deals = any(x['rel'] == 'produces' and x['conf'] in ('text', 'data') and (x['event'].startswith('dmg_') or x['event'] in DOT) for x in gem['facts'])
            else:
                deals = None if fired else bool(DEALS.search(line))
            corpse = any(x['event'] == 'corpse' and x['rel'] == 'consumes' for x in (gem['facts'] if gem else [])) or bool(re.search(r'[Cc]onsumes? an? (?:nearby )?Corpse|[Cc]orpses? (?:within|in|near)', line))
            spent = next((m.group(1).strip() for m in SPENDS.finditer(line) if 'Corpse' not in m.group(1)), '')
            group = 'support' if deals is False else 'corpse' if corpse else 'setup' if spent else start
            boss = 'no' if corpse or start == 'kill' else 'some' if spent else 'hit' if start == 'hit_taken' else 'yes'
            out.append({'group': group, 'start': start, 'line': line, 'via': via or (fired.group(1).strip() if fired else ''), 'deals': deals, 'corpse': corpse, 'spent': spent, 'boss': boss, 'every': every.group(1) if every else '',
                        'gem': gem['id'] if gem else '', 'press': s.get('use') == 'used' or s['kind'] == 'support'})
        # Aynı etkinin birkaç satırı olabilir: her başlangıçtan en çok şey söyleyen kalır.
        best = {}
        for b in out:
            old = best.get((b['start'], b['group'] == 'support'))
            if not old or (b['deals'] is True, bool(b['spent']), b['corpse']) > (old['deals'] is True, bool(old['spent']), old['corpse']):
                best[(b['start'], b['group'] == 'support')] = b
        rows = sorted(best.values(), key=lambda b: (b['group'] == 'support', b['start'] == 'kill'))
        return [b for b in rows if b['group'] != 'support'] or rows

    def answers(self, b, lang):
        """Altı soru: kararı metin veriyorsa cevap, vermiyorsa 'bilinmiyor'."""
        start = b['start']
        got = {'skill': 'use' if b['press'] else 'kill' if start == 'kill' or b['corpse'] else 'setup' if b['spent'] else 'hit' if start == 'hit_taken' else 'no',
               'first': 'unknown' if b['deals'] is None else 'self' if b['deals'] and not b['corpse'] and start != 'kill' else 'other', 'corpse': 'yes' if b['corpse'] else 'unknown' if b['deals'] is None else 'no',
               'spend': 'yes' if b['spent'] or b['corpse'] else 'no', 'steady': 'setup' if b['spent'] else {'moving': 'moving', 'interval': 'timer', 'presence': 'presence'}.get(start, 'event'), 'boss': 'unknown' if b['deals'] is None else b['boss']}
        fill = {'spend': ', '.join(x for x in (b['spent'], 'Corpse' if b['corpse'] else '') if x), 'steady': b['every'].strip('()')}
        return [{'key': q, 'q': self.say(text, lang), 'answer': key, 'text': self.say(book.UNKNOWN if key == 'unknown' else book.ANSWERS[q][key], lang).replace('{0}', fill.get(q, ''))} for q, text in book.QUESTIONS.items() for key in [got[q]]]

    # ---------- tarz: parça bu tarza metniyle mi giriyor ----------
    def style(self, key, s):
        """(güç 0-3, kanıt satırı): 3 işi yapar, 2 kullanır ya da büyütür, 1 yalnız yardım eder."""
        memo = self.styled.setdefault(key, {})
        if s['id'] not in memo:
            memo[s['id']] = self._style(key, s)
        return memo[s['id']]

    def _style(self, key, s):
        row, tags = book.STYLES[key], set(s.get('tags') or ())
        first = (s.get('text') or [''])[0]
        find = lambda pattern: next((line for line in s.get('text') or [] if re.search(pattern, line) and not linerules.drawback(line)), '')
        if key == 'walking':
            b = next(iter(self.auto.get(s['id'], ())), None)
            return (0, '') if not b or b['start'] == 'kill' else (1 if b['group'] == 'support' else 2 if b['corpse'] or b['spent'] or b['start'] == 'hit_taken' else 3, b['line'])
        if key == 'one':
            strict = [f for f in s['facts'] if f['rel'] in ('consumes', 'requires') and f['conf'] == 'text' and f['event'] not in rules.CONDITIONS and not f['event'].startswith('dmg_') and not rule.spare(f)]       # hasar dönüşümü hazırlık değildir
            ok = s['kind'] == 'skill' and s['use'] == 'used' and s['type'] in ('Attack', 'Spell') and not s['cooldown'] and not strict and not tags & {'Totem', 'Minion', 'Trap', 'Hazard', 'Mark', 'Curse', 'Payoff'} and any(f['event'] == 'hit' for f in s['facts'])
            return (3 if tags & {'Sustained', 'Channelling'} else 2 if 'Repeatable' in tags else 1, first) if ok else (0, '')
        if key == 'trigger':
            f = next((f for f in s['facts'] if f['event'] == 'trigger' and f['rel'] == 'produces' and f['conf'] in ('text', 'data')), None) or next((f for f in s['facts'] if re.search(r'\b[Tt]riggers? (?!skills)', f['line']) and f['rel'] == 'triggers_on'), None)
            line = f['line'] if f else find(r'^Trigger |\b[Tt]riggers? (?:Level|Socketed|[A-Z])')
            return (3, line) if line else (0, '')
        if key == 'combo':
            f = next((f for f in s['facts'] if f['event'] == 'combo'), None)
            if f:
                return 3, f['line']
            f = next((f for f in s['facts'] if s['kind'] == 'skill' and s['use'] == 'used' and f['rel'] == 'consumes' and f['conf'] == 'text' and f['event'] in rules.LASTING), None)
            return (2, f['line']) if f else (0, '')
        if key in ('minion', 'totem'):
            word = 'Minion|Companion|Spectre|Skelet' if key == 'minion' else 'Totem|Ballista'
            if tags & ({'Minion', 'Companion'} if key == 'minion' else {'Totem'}):
                return 3, first
            line = find(word)
            return (2, line) if line else (0, '')
        if key == 'tank':
            line = next((line for line in s.get('text') or [] if linerules.role(line) == 'guard' and not linerules.drawback(line)), '')
            return (2 if s['kind'] != 'support' else 1, line) if line else (0, '')
        if key == 'attribute':
            hits = [(self.style(k, s)) for k in ('str', 'dex', 'int')]
            line = find(r'all Attributes|increased Attributes|per \d+ (?:of your )?(?:lowest|highest) Attribute')
            return (3, max(hits)[1]) if sum(h[0] > 1 for h in hits) > 1 else (2, line) if line else (1, max(hits)[1]) if max(hits)[0] > 1 else (0, '')
        best = (0, '')
        for event in row.get('events', ()):
            if event in self.extra:
                made, used = self.extra[event]['makes'].get(s['id']), self.extra[event]['uses'].get(s['id'])
                best = max(best, (3, used or made) if used and event != 'thorns' or made and event == 'thorns' else (2, used) if used else (1, made) if made else (0, ''))
                continue
            for f in s['facts']:
                if f['event'] != event or f['conf'] == 'possible' or f['rel'] in ('prevents', 'lowers', 'diverts'):
                    continue
                power = {'produces': 3, 'fills': 3, 'consumes': 3, 'triggers_on': 3, 'requires': 2, 'scales': 2}.get(f['rel'], 0)
                if event == 'max_mana':
                    power = (3 if HURTS.search(f['line']) else 2) if f['rel'] == 'scales' else 1
                if event == 'crit' and f['rel'] == 'produces':
                    continue
                best = max(best, (power, f['line']))
        if row.get('line'):
            line = find(row['line'])
            best = max(best, (2, line) if line else (0, ''))
        return best

    # ---------- süzgeç denetimi ----------
    def blocked(self, s, f, loads):
        """Parça bu süzgeçlerle hiç olamıyorsa nedeni: {'code', ...}; olabiliyorsa None."""
        if s.get('asc'):
            asc, cls = self.ix.asc_names[s['asc']]
            if f['asc'] and s['asc'] != f['asc']:
                return {'code': 'asc', 'need': asc}
            if f['cls'] and cls != f['cls']:
                return {'code': 'cls', 'need': cls}
        if s['kind'] == 'skill' and (f['weapon'] or loads):
            states = {self.fits(s, load) for load in loads}
            if not states & {'yes', 'set2', 'Shield', 'Buckler', 'dual'}:
                law = next((x for load in loads for x in [self.d.barred(s, load)] if x), None)
                if law:
                    return {'code': 'law', 'need': law[1], 'line': law[2]}
                return {'code': 'weapon', 'need': s['weapon']}
        if s['kind'] == 'unique' and s['slot'] == 'weapon' and s['name'] not in f['unique']:
            kinds = set(f['weapon']) | {load['main']['type'] for load in loads if load['main']} | set(f['weapon2'])
            if kinds and s.get('type') not in kinds:
                return {'code': 'weapon', 'need': s.get('type') or ''}
        if s['kind'] == 'unique' and f['skill'] and s['name'] not in f['unique']:            # seçtiğin skill'lerin hepsini kapatan eşya
            item, mine = any(linerules.shutter(x) for x in s['text']) and self.d.item({'name': s['name']}), [self.ix.sources['gem:' + g] for g in f['skill'] if 'gem:' + g in self.ix.sources]
            law = item and mine and [self.bench.gate.stops(item, x) for x in mine]
            if law and all(law):
                return {'code': 'law', 'need': s['name'], 'line': law[0]}
        if s['kind'] == 'unique' and s['slot'] == 'offhand' and s['name'] not in f['unique']:
            kinds = set(f['weapon']) | {load['main']['type'] for load in loads if load['main']} | set(f['weapon2'])
            if kinds and not any(k == 'Bow' if s.get('type') == 'Quiver' else WEAPONS[k][2] == 1 for k in kinds if k in WEAPONS):
                return {'code': 'offhand', 'need': s.get('type') or ''}
        if s['kind'] == 'support' and f['skill']:
            if not any('gem:' + g in self.ix.sources and s['gem'] in self.ix.sources['gem:' + g].get('supports', ()) for g in f['skill']):
                return {'code': 'support', 'need': ', '.join(self.ix.sources['gem:' + g]['name'] for g in f['skill'])}
        return None

    def fits(self, s, load):
        kind = (load['main'] or {}).get('type', '')
        state = discovery.usable(s['weapon'], kind, (load['off'] or {}).get('type', ''))
        law = self.d.barred(s, load)
        if (state != 'yes' or law) and load['main2'] and discovery.usable(s['weapon'], load['main2']['type']) == 'yes' and not self.d.barred(s, load, True):
            return 'set2'
        return 'no' if law else state

    @staticmethod
    def arms(line, kinds):
        """Satır yalnız başka bir silahtan mı söz ediyor (mace ararken 'with Bows')."""
        words = {row[5] for row in WEAPONS.values() if re.search(rf'\b{row[5]}s?\b', line)}
        return not words or not kinds or bool(words & {WEAPONS[k][5] for k in kinds})

    def test(self, s, kind, value, f, loads):
        """Süzgecin tek değeri için (güç, kanıt satırı)."""
        if kind == 'style':
            return self.style(value, s)
        if kind == 'damage':
            if s['kind'] == 'skill' and s['type'] in ('Attack', 'Spell'):
                if loads:
                    load = next((x for x in loads if self.fits(s, x) in ('yes', 'set2')), None)
                    return (3, '') if load and value in self.d.damage(s, load, {})['types'] else (0, '')
            fact = next((x for x in s['facts'] if x['event'] == 'dmg_' + value.lower() and x['rel'] == 'produces' and not (s['kind'] == 'skill' and not re.search(value, ' '.join(s['text']) + ' '.join(s['tags'])))), None)
            if fact:
                return 3, fact['line'] if fact['conf'] == 'text' else ''
            fact = next((x for x in s['facts'] if x['event'] == 'dmg_' + value.lower() and x['rel'] == 'scales'), None)
            line = fact['line'] if fact else next((x for x in s.get('text') or [] if re.search(rf'\b{value} (?:Damage|Skills)|as (?:Extra )?{value}|to {value} Damage', x) and 'Resistance' not in x and not re.search(r'[Tt]ake|taken', x)), '')
            return (2, line) if line else (0, '')
        if kind == 'trigger':
            for b in self.auto.get(s['id'], ()):
                if b['start'] == value:
                    return (1 if b['group'] == 'support' else 3), b['line']
            for fact in s['facts']:
                if fact['event'] in book.TRIGGERS[value][1] and fact['rel'] in ('triggers_on', 'requires') and fact['conf'] == 'text':
                    return (3 if fact['rel'] == 'triggers_on' else 1), fact['line']
            line = next((self.extra[e]['makes'][s['id']] for e in book.TRIGGERS[value][1] if e in self.extra and s['id'] in self.extra[e]['makes']), '')
            return (3, line) if line else (0, '')
        if kind == 'defence':
            line = next((x for x in s.get('text') or [] if any(k == value and row == x for k, row in self.walls.get(s['id'], ())) or s['kind'] in ('skill', 'support') and re.search(book.DEFENCES[value][1], x) and linerules.role(x) == 'guard' and not linerules.drawback(x) and not book.NOT_GUARD.search(x)), '')
            return (2, line) if line else (0, '')
        if kind == 'resource':
            best = (0, '')
            for event in book.RESOURCES[value][1]:
                if event in self.extra:
                    for job, power in (('uses', 3), ('makes', 2)):
                        if s['id'] in self.extra[event][job]:
                            best = max(best, (power, self.extra[event][job][s['id']]))
                for fact in s['facts']:
                    if fact['event'] == event and fact['conf'] != 'possible' and fact['rel'] not in ('prevents', 'lowers', 'diverts'):
                        best = max(best, (3 if fact['rel'] in ('consumes', 'scales', 'requires') else 2, fact['line']))
            return best
        if kind == 'focus':
            if value == 'map':
                return self.style('clear', s)
            only = [b for b in self.auto.get(s['id'], ())]
            return (0, '') if only and all(b['boss'] == 'no' for b in only) else self.style('boss', s)
        return 0, ''

    @staticmethod
    def wishes(f):
        """[(süzgeç, seçili değerler)]; oynanış tarzları gruplarına göre ayrı ölçülür: 'zehir + dayanıklılık' iki ayrı istektir."""
        out = [(k, f[k]) for k in ('damage', 'trigger', 'defence', 'resource', 'focus') if f[k]]
        return out + [('style', rows) for g in book.GROUPS for rows in [[k for k in f['style'] if book.STYLES[k]['group'] == g]] if rows]

    # ---------- cümle ----------
    def understand(self, query, lang):
        """Cümleyi okur; tanınmayan sözcük kaldıysa bir Keystone adının parçası mı diye bakar ('eldritch', 'resolute tech'). Ad bulununca sözcükleri ayrıca mekanik diye okunmaz."""
        got = self.read_words(query, lang)
        if got['names'] or not got['unknown']:
            return got
        words = re.sub(r'[^\w\' -]', ' ', self.fold(query)[:200]).split()
        spans = sorted(((a, b) for a in range(len(words)) for b in range(a + 1, len(words) + 1) if set(words[a:b]) & set(got['unknown'])), key=lambda r: r[0] - r[1])
        for a, b in spans:
            part = ' ' + ' '.join(words[a:b])
            found = [s['id'] for s in self.rows if s.get('keystone') and part in ' ' + self.fold(s['name'])] if len(part) > 4 else []
            if 0 < len(found) <= 3:
                rest = self.read_words(' '.join(words[:a] + words[b:]), lang)
                return {**rest, 'names': [*found, *rest['names']], 'partial': True}
        return got

    def read_words(self, query, lang):
        """Yazılandan süzgeç, mekanik zinciri ve parça adı çıkarır; anlamadığı sözcükleri söyler."""
        text = ' ' + ' '.join(re.sub(r'[^\w\' &-]', ' ', self.fold(query)[:200]).split()) + ' '
        read, used, names = [], [], []

        def note(kind, value, name, found):
            if not any(r['kind'] == kind and r['value'] == value for r in read):
                read.append({'kind': kind, 'value': value, 'name': name, 'word': found.strip()})
            used.append(found)
        rest = text
        for name, sid in self.names:                    # tam ad: uzun olan önce, aynı yer iki kez sayılmaz
            if re.search(rf'(?<!\w){re.escape(name)}(?!\w)', rest) and len(names) < 4:
                names.append(sid)
                rest = rest.replace(name, ' ')
                used.append(name)
        for asc, (name, cls) in self.ix.asc_names.items():
            if re.search(rf'(?<!\w){re.escape(self.fold(name))}(?!\w)', rest):
                note('asc', asc, name, self.fold(name))
                rest = rest.replace(self.fold(name), ' ')
        if not any(r['kind'] == 'asc' for r in read):
            for cls in {c for _, c in self.ix.asc_names.values()}:
                if re.search(rf'(?<!\w){re.escape(self.fold(cls))}(?!\w)', rest):
                    note('cls', cls, cls, self.fold(cls))
        for pattern, kinds in book.WEAPON_WORDS:
            found = pattern.search(rest)
            if found:
                for k in kinds:
                    note('weapon', k, WEAPONS[k][1 if lang == 'en' else 0], found.group(0))
                rest = rest.replace(found.group(0), ' ')
        spoken = {}
        for pattern, gives in book.INTENTS:
            found = pattern.search(rest)
            if found:
                for kind, value in gives.items():
                    note(kind, value, self.option(kind, value, lang), self.whole(rest, found))
                    spoken[value] = found.start()
        blast = book.BLAST.search(rest)
        chain = []
        if blast:
            used.append(self.whole(rest, blast))
            states = [e for r in read if r['kind'] == 'style' for e in book.STYLES[r['value']].get('events', ()) if e in rules.SHARED and e not in rules.BLASTS and e != 'corpse']
            events = [e for e, (_, tr, en, words) in rules.EVENTS.items() if e in rules.SHARED - rules.BLASTS - {'enemy_dies', 'detonate'} and any(re.search(r'(?<!\w)' + re.escape(w), rest) for w in words.split('|'))]
            chain = list(dict.fromkeys([e for e in states if e in ('freeze', 'poison', 'bleed', 'ignite')] + events))[:2]
            if not any(r['value'] == 'chain' for r in read) and not chain:
                note('style', 'chain', self.option('style', 'chain', lang), self.whole(rest, blast))
        # Tarzı olmayan mekanik sözcükler (Shock, Curse, Mark...): motorun kendi sözcük tablosu.
        events, taken = [], {e for r in read if r['kind'] == 'style' for e in book.STYLES[r['value']].get('events', ())} | {e for r in read if r['kind'] in ('trigger', 'resource') for e in (book.TRIGGERS.get(r['value'], ('', ()))[1] if r['kind'] == 'trigger' else book.RESOURCES[r['value']][1])}
        for key, (cat, tr, en, words) in rules.EVENTS.items():
            if cat in ('damage', 'gear') or key in rules.BROAD | rules.BLASTS | taken | {'trigger', 'auto', 'presence_damage', 'detonate'}:
                continue
            found = next((m for w in [*words.split('|'), self.fold(en)] if len(w) > 2 and (m := re.search(r'(?<!\w)' + re.escape(w) + r'\w*', rest))), None)
            if found and not any(found.group(0) in u or u in found.group(0) for u in used):
                events.append(key)
                note('event', key, self.ix.name(key, lang), found.group(0))
        seen = ' '.join(used)
        unknown = [w for w in rest.split() if len(w) > 2 and not book.FILLER.match(w) and w not in seen and not book.FILLER.match(w.split("'")[0])]
        return {'read': read, 'names': names, 'chain': chain, 'blast': bool(blast), 'events': events, 'unknown': unknown}

    @staticmethod
    def whole(text, found):
        """Eşleşmenin geçtiği sözcüklerin tamamı ('dondur' -> 'dondurdugum')."""
        a, b = found.span()
        while a > 0 and text[a - 1] != ' ':
            a -= 1
        while b < len(text) and text[b] != ' ':
            b += 1
        return text[a:b].strip()

    def option(self, kind, value, lang):
        table = {'style': lambda: book.STYLES[value]['name'], 'trigger': lambda: book.TRIGGERS[value][0], 'defence': lambda: book.DEFENCES[value][0], 'focus': lambda: book.FOCUS[value]}
        if kind in table:
            return self.say(table[kind](), lang)
        return book.RESOURCES[value][0] if kind == 'resource' else WEAPONS[value][1 if lang == 'en' else 0] if kind == 'weapon' else value

    def scope(self, raw):
        """İsteğin tamamı: süzgeçler + cümleden okunanlar tek süzgeçte. Kullanıcının seçtiği sınıf ve Ascendancy cümledekinden önce gelir."""
        lang = 'en' if raw.get('lang') == 'en' else 'tr'
        f = self.request(raw)
        q = self.understand(raw.get('q'), lang) if isinstance(raw.get('q'), str) and raw['q'].strip() else {'read': [], 'names': [], 'chain': [], 'blast': False, 'events': [], 'unknown': []}
        for r in q['read']:
            if r['kind'] == 'asc' and not f['asc'] and (not f['cls'] or f['cls'] == self.ix.asc_names[r['value']][1]):
                f['asc'], f['cls'] = r['value'], self.ix.asc_names[r['value']][1]
            elif r['kind'] == 'cls' and not f['cls']:
                f['cls'] = r['value']
            elif isinstance(f.get(r['kind']), list) and r['value'] not in f[r['kind']]:
                f[r['kind']].append(r['value'])
        for sid in q['names']:
            s = self.ix.sources[sid]
            if s['kind'] == 'unique' and s['name'] not in f['unique']:
                f['unique'].append(s['name'])
            elif s['kind'] == 'skill' and s['gem'] not in f['skill']:
                f['skill'].append(s['gem'])
        if q['chain']:                                    # "dondurduğum düşmanlar patlasın": zincirin kendisi aranır, ayrı ayrı etiketler değil
            f['style'] = [k for k in f['style'] if k != 'chain']
        return lang, f, q

    # ---------- parçalar ----------
    def payoff(self, s, event):
        """Parça bu durumu patlamaya mı çeviriyor: (tür, satır). Aynı etkide hem durum hem patlama yazmalı; ayrı ayrı geçmeleri yetmez."""
        words = {'freeze': r'Fr[eo]zen?\b|Freeze|Shatter', 'poison': r'Poison', 'bleed': r'Bleed|Blood', 'ignite': r'Ignit|Burning', 'shock': r'Shock', 'curse': r'Curse|Hex', 'mark': r'Mark(?:ed)?\b', 'corpse': r'Corpse', 'armour_break': r'Broken Armour', 'pin': r'Pinned|Immobil', 'electrocute': r'Electrocut'}.get(event, re.escape(rules.EVENTS[event][2]))
        best = None
        given = [x for n in s.get('grants') or [] for g in [self.ix.sources.get(self.ix.gem_names.get(n, ''))] if g for x in g['text']]
        for line in [*(s.get('text') or []), *given]:
            for sentence in re.split(r'(?<=\.)\s+', line):
                if re.search(r'[Cc]annot|more effective|increased|\d% more', sentence) or not re.search(words, sentence) or not re.search(r'\bexplo|\bimplo|blast\b|Fragments on Killing Blow', sentence, re.I):
                    continue
                kind = 'kill' if re.search(r'Shatter|[Kk]ill|\bdies\b|slain|Killing Blow', sentence) else 'use'
                if best is None or kind == 'kill' and best[0] != 'kill':
                    best = (kind, line)
        return best

    def parts(self, raw):
        """İlgili Parçalar: süzgeçlere kanıtıyla uyanlar, türe göre sayfalı. bad: uymayan skill'ler nedeniyle birlikte."""
        lang, f, q = self.scope(raw)
        if self.asked_stones(q):
            return self.stone_parts(raw, lang, f, q)
        kind = raw.get('kind') if raw.get('kind') in KINDS else ''
        at = raw.get('offset') if isinstance(raw.get('offset'), int) and raw['offset'] >= 0 else 0
        rows, hidden = self.ranked(f, q)
        counts = {k: sum(1 for r in rows if r['s']['kind'] == k) for k in KINDS}
        rows = [r for r in rows if not kind or r['s']['kind'] == kind]
        if not kind and not at:                          # karışık listede ilk sayfada her türden örnek olsun
            head = [r for k in KINDS for r in [r for r in rows if r['s']['kind'] == k][:5]]
            ids = {id(r) for r in head}
            rows = sorted(head, key=lambda r: r['rank'])[:PAGE] + [r for r in rows if id(r) not in ids]
        out = {'total': len(rows), 'counts': counts, 'offset': at, 'list': [self.part(r, lang) for r in rows[at:at + PAGE]], **self.readout(f, q, lang)}
        bad = [h for h in hidden if h[1]['code'] in ('weapon', 'support') and h[0]['kind'] in ('skill', 'support') and (not kind or h[0]['kind'] == kind)]
        out['hidden'] = len(bad)
        if raw.get('bad') and bad:
            out['bad'] = [{'card': self.ix.card(s['id'], lang), 'why': why} for s, why in bad[at:at + PAGE]]
        return out

    def readout(self, f, q, lang):
        return {'filters': f, 'read': q['read'], 'unknown': q['unknown'], 'chain': [{'key': e, 'name': self.label(e, lang)} for e in q['chain']] + ([{'key': 'kill_explosion', 'name': self.label('kill_explosion', lang)}] if q['chain'] else []),
                'names': [self.ix.card(i, lang) for i in q['names']]}

    def ranked(self, f, q):
        loads = self.loads(f)
        soft = self.wishes(f)
        arms = set(f['weapon']) | {x['main']['type'] for x in loads if x['main']}
        chosen = {'unique:' + n for n in f['unique']} | {'gem:' + g for g in f['skill']}
        near = self.around(chosen) if chosen else {}
        rows, hidden, bridges = [], [], self.bridges(f, loads) if f['damage'] and loads else []
        for s in self.rows:
            why = self.blocked(s, f, loads)
            if why:
                hidden.append((s, why))
                continue
            proof, met, power = [], 0, 0
            for event in q['chain']:
                hit = self.payoff(s, event)
                if hit:
                    met, power = met + 3, power + (6 if hit[0] == 'kill' else 4)
                    proof.append(('payoff', event, hit[1]))
                else:
                    made = next((x for x in s['facts'] if x['event'] == event and x['rel'] in ('produces', 'scales') and x['conf'] == 'text'), None)
                    if made:
                        met, power = met + 1, power + 3 * (made['rel'] == 'produces')
                        proof.append(('starter' if made['rel'] == 'produces' else 'boost', event, made['line']))
            if q['chain'] and not proof:
                continue
            for kind, values in soft:
                if q['chain'] and kind == 'style' and set(book.STYLES[values[0]].get('events', ())) & set(q['chain']):
                    continue
                best = max((self.test(s, kind, v, f, loads) + (v,) for v in values), key=lambda r: r[0])
                if best[0] and (not best[1] or self.arms(best[1], arms)):
                    met, power = met + 1, power + best[0]
                    proof.append((kind, best[2], best[1]))
                elif kind == 'damage' and s['kind'] == 'skill' and s['weapon'] and s['type'] == 'Attack' and loads:
                    load = next((y for y in loads if self.fits(s, y) in ('yes', 'set2')), None)
                    how = load and self.reach(s, self.d.damage(s, load, {}), f, bridges, load['main'])
                    if how:
                        met, power = met + 1, power - 1
                        proof.append(('via', how[1], how[2]))
            for event in q['events']:
                fact = next((x for x in s['facts'] if x['event'] == event and x['conf'] != 'possible'), None)
                if fact:
                    met, power = met + 1, power + 2
                    proof.append(('event', event, fact['line']))
            if s['id'] in chosen:
                met, power = met + 9, 9
            elif s['id'] in near:
                met, power = met + 1, power + 3
                proof.append(('near', near[s['id']][0], near[s['id']][1]))
            asked = bool(soft or q['events'] or q['chain'] or chosen)
            if f['asc'] and s.get('asc') == f['asc']:
                met, power = met + (not asked), power + 1
                proof = proof or [('asc', f['asc'], (s['text'] or [''])[0])] if not asked else proof
            if arms and not asked:
                line = next((x for x in s['text'] if re.search('|'.join(rf'\b{WEAPONS[k][5]}s?\b' for k in arms), x)), '')
                if s['kind'] == 'skill':
                    state = {self.fits(s, x) for x in loads}
                    if s['weapon']:
                        met, proof = 1, [('weapon', 'set2' if 'yes' not in state and 'set2' in state else 'needs', s['weapon'])]
                elif s['kind'] == 'unique' and s['slot'] == 'weapon' or line:
                    met, proof = 1, [('weapon', 'line', line)]
            if (asked or arms or f['asc']) and not met:
                continue
            if f['cls'] and not asked and not arms and not f['asc'] and s['kind'] in ('ascendancy',):
                power += 2
            rows.append({'s': s, 'proof': proof, 'met': met, 'rank': (-met, -power, KINDS.index(s['kind']), s['name'])})
        rows.sort(key=lambda r: r['rank'])
        return rows, hidden

    def around(self, ids):
        """Seçili parçalara gerçekten bağlanan kaynaklar: {kimlik: (olay, satır)}. Ortak etiket bağ sayılmaz."""
        out = {}
        for sid in ids:
            for ev in dict.fromkeys(e for e, _, _ in self.ix.outputs(sid)):
                for a, b in self.ix.pairs(ev, a=sid):
                    link = b not in out and self.ix.fits(a, b) and self.ix.link(a, b, ev)
                    if link and not link['conflict']:
                        out[b] = (ev, link['used']['line'])
            for ev in dict.fromkeys(f['event'] for f in self.ix.sources[sid]['facts'] if f['rel'] in mechanics.DRIVES and f['event'] not in rules.BROAD | rules.CONDITIONS):
                for a, b in self.ix.pairs(ev, b=sid):
                    link = a not in out and self.ix.fits(a, b) and self.ix.link(a, b, ev)
                    if link and not link['conflict']:
                        out[a] = (ev, link['made']['line'])
        return out

    def part(self, r, lang):
        s, rows = r['s'], []
        for kind, value, line in r['proof'][:4]:
            if not line and kind == 'damage':       # tür metnin kendisinde değil verdiği skill'de olabilir: o satır gösterilir
                line = next((x for x in s.get('text') or [] if re.search(rf'\b{value}\b', x) and 'Resistance' not in x), '') or next((x for x in s.get('text') or [] if x.startswith('Grants Skill')), '')
            name = self.label(value, lang) if kind in ('payoff', 'starter', 'boost', 'event', 'near') else value if kind == 'via' else '' if kind in ('weapon', 'asc') else self.option(kind, value, lang)
            rows.append({'kind': kind, 'value': value, 'name': name, 'line': self.ix.row(line, lang) if line and kind != 'weapon' or value == 'line' else [line, '']})
        return {**self.ix.card(s['id'], lang), 'why': rows, 'auto': self.auto[s['id']][0]['group'] if s['id'] in self.auto else ''}

    # ---------- koşul denetimi (conditions.py): kart, grafik, karşılaştırma ve liste aynı kararı okur ----------
    def told(self, s, line, event=''):
        """Satırın taşıdığı zorunlu koşullar: {'act', 'need'}. Aynı satırın tetik ya da patlama olgusundan gelir."""
        found = [y for y in s['facts'] if y['line'] == line and (y.get('act') or y.get('need')) and (y['rel'] in ('triggers_on', 'fills') or y['event'] in rules.BLASTS or y['event'] == event)]
        return {'act': next((y['act'] for y in found if y.get('act')), None), 'need': next((y['need'] for y in found if y.get('need')), [])}

    def stock(self, x):
        """Zincirin kullanım kaynağı: {'event', 'amount', 'gem', 'line', 'pressed'}. Doldurmak, eşiğe ulaşmak, kullanıma açılmak ve kullanmak ayrı adımlardır; skill kendiliğinden tetiklenmez."""
        if x['rel'] not in ('fills', 'consumes', 'requires') or x['how'] != 'link':
            return None
        end = self.ix.sources[x['ids'][-1]]
        gem = self.ix.sources.get(self.ix.gem_names.get(x['used'].get('via') or '', '')) or (end if end['kind'] == 'skill' else None)
        if not gem or gem['use'] not in ('used', 'buff'):
            return None
        for events, line, _ in rule.asks(gem):
            if 'glory' in events if x['rel'] == 'fills' or x['event'] == 'glory' else x['event'] in events and x['event'] in ('power', 'frenzy', 'endurance', 'rage', 'combo'):
                amount = re.search(r'Requires (\d+) Glory', line)
                return {'event': 'glory' if x['rel'] == 'fills' or x['event'] == 'glory' else x['event'], 'amount': amount.group(1) if amount else '', 'gem': gem, 'line': line}
        return None

    def holes(self, x):
        """Fikirde eksik kalan zorunlu halkalar: eylem, düşmanın durumu ya da kaynak."""
        got = rule.judge(self.ix, x, x['ids'])
        via = {(x['ids'][0], (x['made'] or {}).get('via') or ''), (x['ids'][-1], x['used'].get('via') or '')} | {(i, '') for i in x['ids']}
        return got['missing'] + rule.lacking(self.ix, x['ids'], via)

    def state(self, x):
        """Fikrin altı durumdan biri. İki parçalı bağda karar Index.relation'ındır; öteki fikirler aynı ölçüyle okunur."""
        if self.holes(x) or x['how'] == 'payoff' and len(x['ids']) == 1:
            return 'missing'
        if x['how'] == 'link':
            return rule.OF_RELATION[self.ix.relation(x['link'], (), x['ids'])]
        if x['conf'] == 'verify':
            return 'unverified'
        if x['how'] in ('boost', 'stack'):
            return 'supporting'
        maybe = rule.judge(self.ix, x, x['ids'])['maybe'] or x['how'] not in ('auto', 'skill', 'convert') and rule.unsure(self.ix, x, x['ids']) or x['when'] or mechanics.CHANCE.search(x['used']['line']) or x['how'] == 'auto' and (x['auto']['spent'] or x['auto']['start'] in ('kill', 'hit_taken') or x['auto']['deals'] is None)
        made = x.get('made') or {}
        return 'supporting' if x['how'] != 'convert' and made.get('rel') == 'scales' else 'conditional' if maybe or x['conf'] == 'possible' or made.get('conf') == 'possible' or x['how'] == 'payoff' else 'verified'

    def doers(self, act, f, lang, count=4, beside=(), event=''):
        """Eksik eylemi yapabilen skill'ler: silaha ve sınıfa uyan, istenen türde vuran önce."""
        loads, out = self.loads(f), []
        tie = {w for i in beside for w in self.ix.weapon_needs(self.ix.sources[i])} & set(WEAPONS)
        for s in self.rows:
            if s['kind'] != 'skill' or s['use'] != 'used' or s['type'] not in ('Attack', 'Spell') or self.blocked(s, f, loads) or rule.asks(s) or loads and not any(self.fits(s, y) in ('yes', 'set2') for y in loads):
                continue
            got = rule.fulfils(self.ix, s, act)
            if got != 'missing' and (self.deals(s) or 'Detonator' in s['tags']):
                needs = self.ix.weapon_needs(s)
                out.append(((got != 'met', bool(f['damage']) and not any(self.test(s, 'damage', v, f, loads)[0] > 1 for v in f['damage']), bool(tie and needs) and not needs & tie, bool(event) and not any(y['event'] == event and y['rel'] == 'produces' and y['conf'] == 'text' for y in s['facts']), bool(s['cooldown']), s['tier'] or 99, s['name']), s['id']))
        return [self.ix.card(i, lang) for _, i in sorted(out)[:count]]

    def gap(self, hole, x, f, lang):
        """Eksik halkanın kart satırı: ne, neden, hangi parçalar sağlar."""
        t = lambda tr, eng: eng if lang == 'en' else tr
        name = rule.say(self.ix, hole, lang) if hole['code'] != 'resource' else t(' ya da ', ' or ').join(self.label(e, lang) for e in hole['events'])
        end = x['used'].get('via') or self.ix.sources[x['ids'][-1]]['name']
        row = {'code': hole['code'], 'name': name, 'line': self.ix.row(hole['line'], lang), 'give': []}
        if hole['code'] == 'act':
            used = [s for s in rule.actors(self.ix, x['ids']) if s['use'] == 'used' and s['type'] in ('Attack', 'Spell')]
            why = ', '.join(f'{s["name"]} ({s["type"]})' for s in used)
            row['text'] = t(f'{end} şunu ister: {name}.' + (f' {why} bunu yapamaz; zincire uygun bir skill daha gerekir.' if why else ' Bunu yapacak skill henüz seçilmedi.'), f'{end} needs: {name}.' + (f' {why} cannot do that; the chain needs one more skill.' if why else ' No skill that does this is chosen yet.'))
            row['give'] = self.doers({'ways': hole['ways'], 'said': hole['said']}, f, lang, beside=x['ids'], event=x['event'])
        elif hole['code'] == 'state':
            row['text'] = t(f'{end} için düşmanda {name} olmalı; bu ikisinden hiçbiri uygulamıyor.', f'{end} needs {name} on the enemy; nothing here applies it.')
            row['event'] = hole['events'][0]
            row['give'] = self.feeders(hole['events'], f, x['ids'], lang)
        else:
            row['event'] = hole['events'][0]
            if 'corpse' in hole['events']:
                row['text'] = t(f'{hole["by"]} ceset harcar. İlk cesedi başka bir hasar kaynağın bırakmalı: öldürdüğün düşman ceset bırakır, Shatter olan bırakmaz.', f'{hole["by"]} consumes a Corpse. Another source of damage has to leave the first one: enemies you kill leave a Corpse, Shattered ones do not.')
            else:
                fill = t(' ya da ', ' or ').join(self.label(e, lang) for e in hole['fills'])
                row['text'] = t(f'{hole["by"]} için {name} gerekir ama bu parçalar üretmiyor.' + (f' Metnine göre dolduran: {fill}.' if fill else ''), f'{hole["by"]} needs {name}, but these pieces do not make it.' + (f' By its text it fills from: {fill}.' if fill else ''))
            row['give'] = self.feeders(hole['fills'] or hole['events'], f, x['ids'], lang) if 'corpse' not in hole['events'] else []
        return row

    def feeders(self, events, f, ids, lang, count=4):
        loads = self.loads(f)
        good = [m for e in events for m in self.givers(e) if m not in ids and not self.blocked(self.ix.sources[m], f, loads) and all(self.ix.fits(m, i) for i in ids) and not (e in rules.PRIVATE and all(rule.private(self.ix.sources[m], y) for y in self.ix.sources[m]['facts'] if y['event'] == e and y['rel'] == 'produces'))]
        return [self.ix.card(m, lang) for m in list({self.ix.sources[m]['name']: m for m in reversed(good)}.values())[::-1][:count]]

    # ---------- fikirler ----------
    def ideas(self, raw):
        """Build Fikirleri: her biri bir mekanik zinciri. Eksikler gizlenmez, 'missing' olarak döner."""
        lang, f, q = self.scope(raw)
        at = raw.get('offset') if isinstance(raw.get('offset'), int) and raw['offset'] >= 0 else 0
        stones = self.asked_stones(q)
        bare = self.empty(f, {**q, 'names': [i for i in q['names'] if i not in stones]})
        own = self.stone_ideas(stones, f, lang)                                     # adı yazılan Keystone'un kendi fikirleri önce gelir
        rows = [] if (q['unknown'] or stones) and bare else self.chains(f, q)      # hiçbir sözcüğü anlaşılmayan cümleye rastgele fikir gösterilmez
        size = 8
        page = [*own, *rows][at:at + size]
        out = {'total': len(own) + len(rows), 'offset': at, 'list': [row if 'pieces' in row else self.story(row, f, lang) for row in page], 'stones': [self.ix.card(i, lang) for i in stones], **self.readout(f, q, lang)}
        if self.empty(f, q) and rows:
            by = {}
            for row in rows:
                by.setdefault(row.get('from', ''), []).append(row)
            out['sections'] = [{'key': k, 'name': self.say(book.STYLES[k]['name'], lang), 'say': self.say(book.STYLES[k]['say'], lang), 'group': book.STYLES[k]['group'], 'list': [self.story(row, f, lang) for row in found[:2]]} for k in book.STYLES if k in by for found in [by[k]]]
            out['list'] = []
        if 'walking' in f['style'] or not self.empty(f, q) and set(f['trigger']) & {'moving', 'interval', 'presence', 'hit_taken'}:
            out['groups'] = self.walking(f, lang)
        return out

    @staticmethod
    def empty(f, q):
        return not any(f.values()) and not q['chain'] and not q['events'] and not q['names']

    def walking(self, f, lang):
        """Kendiliğinden çalışan etkiler, nasıl çalıştığına göre ayrı gruplarda. Altı sorunun cevabı her satırda."""
        loads, groups = self.loads(f), {}
        for sid, found in self.auto.items():
            s, b = self.ix.sources[sid], found[0]
            if s['kind'] == 'passive' and b['group'] == 'support' or self.blocked(s, f, loads):
                continue
            if f['damage'] and not any(self.test(s, 'damage', v, f, loads)[0] for v in f['damage']):
                continue
            groups.setdefault(b['group'], []).append((sid, b))
        return [{'key': k, 'name': self.say(name, lang), 'total': len(groups[k]), 'list': [{'card': self.ix.card(sid, lang), 'line': self.ix.row(b['line'], lang), 'via': b['via'], 'answers': self.answers(b, lang)}
                for sid, b in sorted(groups[k], key=lambda r: (KINDS.index(self.ix.sources[r[0]]['kind']), self.ix.sources[r[0]]['name']))[:12]]} for k, name in book.BEHAVIOUR.items() if k in groups]

    def deals(self, s, event=''):
        """Parça kendisi hasar veriyor mu (skill, kendiliğinden etki ya da patlama)."""
        if s['kind'] == 'skill':
            return s['type'] in ('Attack', 'Spell') and any(x['event'].startswith('dmg_') and x['rel'] == 'produces' for x in s['facts']) or any(x['event'] in rules.BLASTS and x['rel'] == 'produces' for x in s['facts'])
        return any(b['deals'] for b in self.auto.get(s['id'], ())) or any(x['event'] in rules.BLASTS and x['rel'] == 'produces' and x['conf'] == 'text' for x in s['facts'])

    def seeds(self, f, q):
        """Fikrin kurulacağı bağlar: seçili parçalar, tarzların olayları, cümledeki zincir ya da (hiç seçim yoksa) farklı tarzlardan örnekler."""
        ix, out = self.ix, []
        base = lambda ids, event, made, used, how, conf='text', rel='triggers_on', results=(), when=(): {'ids': ids, 'event': event, 'made': made, 'used': used, 'how': how, 'conf': conf, 'rel': rel, 'results': list(results), 'when': list(when), 'alt': [], 'altSide': 'start'}

        def link(pairs, by='end', limit=IDEAS, how='link'):
            for i in ix.ideas(pairs, by=by, limit=limit):
                x = i['link']
                out.append({**base(i['ids'], x['event'], x['made'], x['used'], how, x['conf'], x['rel'], x['results'], x['when']), 'alt': i['alt'], 'altSide': i['altSide'], 'link': x})

        def alone(sid):
            for b in self.auto.get(sid, ())[:1]:
                out.append({**base([sid], b['start'], None, {'line': b['line'], 'via': b['via'], 'when': [], **self.told(ix.sources[sid], b['line'])}, 'auto'), 'auto': b})

        def stack(event):
            users, makers = self.extra[event]['uses'], self.extra[event]['makes']
            for sid, line in users.items():
                s = ix.sources[sid]
                feed = [m for m in makers if m != sid and ix.fits(m, sid) and ix.sources[m]['kind'] in ('unique', 'ascendancy', 'passive') and (not ix.sources[m].get('asc') or ix.sources[m]['asc'] == f['asc'] or ix.sources[m]['asc'] == s.get('asc'))]
                feed.sort(key=lambda m: (KINDS.index(ix.sources[m]['kind']), -max([0, *discovery.numbers(makers[m])]), ix.sources[m]['name']))
                a = feed[:1]
                out.append({**base(a + [sid], event, {'line': makers[a[0]], 'via': '', 'when': []} if a else None, {'line': line, 'via': '', 'when': []}, 'stack', 'text' if a else 'rule', 'scales'), 'alt': feed[1:7]})
        def boost(event):
            helpers = [s for s in self.rows if any(y['event'] == event and y['rel'] in ('scales', 'enhances') and y['conf'] == 'text' and y['owner'] == 'player' for y in s['facts'])]
            for s in self.rows:
                made = next((y for y in s['facts'] if y['event'] == event and y['rel'] == 'produces' and y['conf'] == 'text'), None)
                if not made or s['kind'] != 'skill' or s['use'] != 'used' or not self.deals(s):
                    continue
                good = [h for h in helpers if h['id'] != s['id'] and any(y['event'] == event and y['rel'] in ('scales', 'enhances') and self.feeds(y, [s]) for y in h['facts']) and ix.fits(s['id'], h['id']) and (not h.get('asc') or h['asc'] == f['asc'])]
                good.sort(key=lambda h: (('support', 'unique', 'ascendancy', 'passive').index(h['kind']) if h['kind'] != 'skill' else 9, h['name']))
                if good:
                    used = next(y for y in good[0]['facts'] if y['event'] == event and y['rel'] in ('scales', 'enhances') and y['conf'] == 'text')
                    out.append({**base([s['id'], good[0]['id']], event, made, used, 'boost', 'text', 'scales'), 'alt': [h['id'] for h in good[1:7]], 'altSide': 'end'})
        picked = ['unique:' + n for n in f['unique']] + ['gem:' + g for g in f['skill']]
        for sid in picked:
            i = ix.explore_source(sid, limit=IDEAS)['ideas']
            alone(sid)
            link([(x['ids'][0], x['ids'][-1]) for x in i if x['link']['made']['rel'] != 'player'], by='start')
            for x in ix.solo_of(sid) if hasattr(ix, 'solo_of') else ():
                out.append(x)
        loads = self.loads(f)

        def turn(event, kills=False):
            """Durum -> patlama zincirleri: önce patlamaya çeviren parça, sonra o durumu metniyle yaratan bir başlatıcı."""
            starts = [m for m in ix.makers(event) if ix.offered(m) and ix.sources[m]['kind'] in ('skill', 'unique', 'support') and not self.payoff(ix.sources[m], event) and not self.blocked(ix.sources[m], f, loads)
                      and any(x['event'] == event and x['rel'] == 'produces' and x['conf'] in ('text', 'data') and x['owner'] == 'player' for x in ix.sources[m]['facts'])]
            for s in self.rows:
                found = self.payoff(s, event)
                if not found or kills and found[0] != 'kill':
                    continue
                end, (kind, line) = s['id'], found
                a = [m for m in starts if m != end and ix.fits(m, end)]
                told = self.told(s, line, event)
                poor = {m: bool(told['act']) and rule.doer(ix, [m, end], told['act'])[0] == 'missing' for m in a}      # cümlenin istediği eylemi yapabilen önce
                a.sort(key=lambda m: (poor[m], ix.sources[m]['kind'] != 'skill', ix.sources[m].get('use') != 'used', not self.deals(ix.sources[m]), bool(ix.sources[m].get('cooldown')), not (ix.weapon_needs(ix.sources[m]) & ix.weapon_needs(s)), bool(ix.weapon_needs(ix.sources[m])), ix.sources[m]['name']))
                made = next((x for m in a[:1] for x in ix.sources[m]['facts'] if x['event'] == event and x['rel'] == 'produces'), None)
                out.append({**base(a[:1] + [end], event, made, {'line': line, 'via': '', 'when': [], **told}, 'payoff', 'text', 'triggers_on' if kind == 'kill' else 'consumes', ['kill_explosion' if kind == 'kill' else 'explosion']), 'alt': a[1:7], 'kill': kind == 'kill'})
        for event in q['chain']:
            turn(event)
        styles = [k for k in f['style'] if book.STYLES[k]['group'] != 'goal'] or ([] if picked or q['chain'] or f['trigger'] or f['resource'] or q['events'] or f['asc'] or f['weapon'] or f['damage'] else ['walking', 'freeze', 'chain', 'mana', 'poison', 'thorns', 'trigger', 'str', 'bleed', 'ignite', 'crit', 'combo'])
        used = lambda sid: ix.sources[sid]['kind'] == 'skill' and ix.sources[sid]['use'] == 'used'
        for key in styles:
            before = len(out)
            events = [e for e in book.STYLES[key].get('events', ()) if e not in q['chain']]
            if q['chain'] and set(book.STYLES[key].get('events', ())) & set(q['chain']):
                continue
            if key in ('walking', 'thorns'):
                for sid, found in self.auto.items():
                    b = found[0]
                    if b['start'] != 'kill' and (key == 'walking' or b['start'] == 'hit_taken') and (b['group'] != 'support' or f['asc'] and ix.sources[sid].get('asc') == f['asc']) and ix.sources[sid]['kind'] != 'support':
                        alone(sid)
            if key == 'chain':
                turn('freeze', kills=True)
                for sid in list(self.auto):
                    if self.auto[sid][0]['start'] == 'kill' and any(x['event'] in rules.BLASTS for x in ix.sources[sid]['facts']):
                        size = len(out)           # patlayanın istediği durumu yaratan bir parça varsa zincir ondan başlar
                        link([p for e in dict.fromkeys(x['event'] for x in ix.sources[sid]['facts'] if x['rel'] in mechanics.DRIVES and x['event'] in rules.SHARED - KILLS - {'shatter', 'detonate'}) for p in ix.pairs(e, b=sid)], limit=3)
                        if len(out) == size:
                            alone(sid)
            for e in events:
                if e in self.extra:
                    stack(e)
                elif key != 'chain':
                    link(ix.pairs(e), limit=80)
                    if book.STYLES[key]['group'] == 'damage' and e != 'shatter':
                        boost(e)
            if key in ('one', 'combo', 'trigger', 'minion', 'totem'):
                pairs = [(s['id'], b) for s in self.rows if self.style(key, s)[0] > 1 and s['kind'] in ('skill', 'support', 'unique') for e in dict.fromkeys(x for x, _, _ in ix.outputs(s['id'])) for _, b in ix.pairs(e, a=s['id'])]
                if key == 'one':
                    pairs = [(a, b) for a, b in pairs if used(a) and not used(b) and ix.sources[b]['kind'] != 'passive']
                elif key == 'combo':
                    pairs = [(a, b) for a, b in pairs if used(a) and used(b)] + [(a, s['id']) for s in self.rows if used(s['id']) and self.style('combo', s)[0] == 2 for x in s['facts'] if x['rel'] == 'consumes' and x['conf'] == 'text' and x['event'] in rules.LASTING for a, _ in ix.pairs(x['event'], b=s['id']) if used(a)]
                else:                                 # öteki uç ya aynı tarzdandır ya da takılıp bırakılan bir parçadır
                    pairs = [(a, b) for a, b in pairs if not used(b) or self.style(key, ix.sources[b])[0] > 1]
                link(pairs[:4000], by='start' if key == 'one' else 'end', limit=80)
            for x in out[before:]:
                x.setdefault('from', key)
        # Silahın skill'inin türünü değiştiren parçalar: istenen tür için bütün köprüler, tür istenmemişse seçili silahın kendi satırları.
        arm = next((y['main'] for y in loads if y['main'] and y['main']['name'] in f['unique']), None)
        turned = {**f, 'damage': f['damage'] or [k for k in DAMAGE if arm and k != 'Physical' and any(re.search(rf'Damage to {k} Damage|Added {k} Damage equal', y) for y in arm['lines'])]}
        if turned['damage'] and loads:
            hands = [s for s in self.rows if used(s['id']) and s['type'] == 'Attack' and s['weapon'] and any(self.fits(s, y) == 'yes' for y in loads)]
            n = 0
            for sid, line, kind in self.bridges(turned, loads):
                s = ix.sources[sid]
                if not f['damage'] and s['name'] != arm['name']:
                    continue
                own = self.d.item({'name': s['name']}) if s['kind'] == 'unique' and s['slot'] == 'weapon' else None
                if own and arm and own['name'] != arm['name']:
                    continue
                load = {**loads[0], 'main': own} if own else loads[0]
                good = [h for h in hands if ix.fits(sid, h['id']) and linerules.fits(line, h['type'], h) and (kind in self.d.damage(h, load, {})['types'] if own else self.turns(line, kind, self.d.damage(h, load, {})['types']))]
                if good:
                    good = good[n % len(good):] + good[:n % len(good)]
                    good.sort(key=lambda h: h['gem'] not in f['skill'])
                    n += 1
                    out.append({**base([sid, good[0]['id']], 'dmg_' + kind.lower(), {'rel': 'produces', 'event': 'dmg_' + kind.lower(), 'line': line, 'via': '', 'when': [], 'conf': 'text', 'owner': 'player'}, {'line': (good[0]['text'] or [''])[0], 'via': '', 'when': []}, 'convert', 'rule', 'scales'), 'alt': [h['id'] for h in good[1:7]], 'altSide': 'end'})
        for value in f['trigger']:
            for sid, found in self.auto.items():
                if any(b['start'] == value and b['group'] != 'support' for b in found) and ix.sources[sid]['kind'] != 'support':
                    alone(sid)
            for e in book.TRIGGERS[value][1]:
                if e not in rules.CONDITIONS and e in rules.EVENTS and not (q['blast'] and value == 'kill'):
                    link(ix.pairs(e), limit=60)
        for value in f['resource']:
            if value in [r for r in ('max_mana', 'max_life', 'str', 'dex', 'int')] and f['style'] and value.replace('max_', '') in f['style']:
                continue
            for e in book.RESOURCES[value][1]:
                stack(e) if e in self.extra else link(ix.pairs(e), limit=60)
        for e in q['events']:
            link(ix.pairs(e), limit=60)
        if not out or f['asc'] and not f['style'] and not q['chain']:
            if f['asc']:
                nodes = [s['id'] for s in self.rows if s.get('asc') == f['asc']]
                for sid in nodes:
                    alone(sid)
                    link([p for e in dict.fromkeys(x for x, _, _ in ix.outputs(sid)) for p in ix.pairs(e, a=sid)], by='start', limit=20)
                    link([p for x in ix.sources[sid]['facts'] if x['rel'] in mechanics.DRIVES and x['event'] not in rules.BROAD | rules.CONDITIONS for p in ix.pairs(x['event'], b=sid)], limit=20)
        if (f['weapon'] or self.loads(f)) and not f['style'] and not q['chain'] and not f['trigger'] and not f['resource'] or f['damage'] and not out:
            loads = self.loads(f)
            mine = [s['id'] for s in self.rows if used(s['id']) and s['type'] in ('Attack', 'Spell') and (not loads or s['weapon'] and any(self.fits(s, x) in ('yes', 'set2') for x in loads)) and (not f['damage'] or any(self.test(s, 'damage', v, f, loads)[0] for v in f['damage']))]
            link([p for sid in mine for e in dict.fromkeys(x for x, _, _ in ix.outputs(sid)) for p in ix.pairs(e, a=sid)], by='start', limit=120)
            for sid in mine[:60] if not (f['damage'] and out) else ():
                if sid not in {i for x in out for i in x['ids']}:
                    out.append(base([sid], '', None, {'line': (ix.sources[sid]['text'] or [''])[0], 'via': '', 'when': []}, 'skill'))
        return out

    def chains(self, f, q):
        """Tohumları süzgeçlere göre ayıklar ve sıralar: çok süzgece kanıtla uyan, metni açık olan ve eksiği az olan önce."""
        key = repr((sorted(f.items()), q['chain'], q['events'], q['names'], q['blast']))
        memo = self.__dict__.setdefault('chained', {})
        if key in memo:
            return memo[key]
        loads, soft = self.loads(f), self.wishes(f)
        chosen = {'unique:' + n for n in f['unique']} | {'gem:' + g for g in f['skill']}
        rows, seen = [], set()
        for x in self.seeds(f, q):
            pieces = [self.ix.sources[i] for i in x['ids']]
            mark = tuple(sorted(x['ids'])) + (x['event'] if x['how'] != 'link' else '',)
            if mark in seen or not all(self.ix.offered(i) for i in x['ids']):
                continue
            x = self.repair(x, f, loads)
            if not x:
                continue
            pieces = [self.ix.sources[i] for i in x['ids']]
            mark = tuple(sorted(x['ids']))
            if mark in seen:
                continue
            seen.add(mark)
            met, power, unmet = [], 0, []
            for kind, values in soft:
                tests = [max((self.test(s, kind, v, f, loads)[0] for s in pieces), default=0) for v in values]
                if x.get('from') in values and kind == 'style':
                    tests.append(2)
                if kind == 'focus':
                    ok = {'map': True, 'boss': self.boss(x) != 'no'}
                    tests = [2 if ok[v] else 0 for v in values]
                hits = sum(1 for t in tests if t)
                if not hits and kind != 'damage':
                    unmet += [(kind, v) for v in values]
                if hits:
                    met.append(kind)
                    power += sum(sorted(tests)[-2:]) + (hits - 1 if kind == 'style' else 0) * 2
            if f['asc'] and any(s.get('asc') == f['asc'] for s in pieces):
                met.append('asc')
            if loads and any(s['kind'] == 'skill' and s['weapon'] and any(self.fits(s, y) in ('yes', 'set2') for y in loads) or s['kind'] == 'unique' and s['slot'] == 'weapon' for s in pieces):
                met.append('weapon')
            met += ['chosen'] * len(chosen & set(x['ids']))
            hard = {k for k, v in soft if k in ('damage', 'defence') and len(v)} if x['how'] != 'payoff' else set()
            if f['trigger'] and 'trigger' not in met and x['how'] in ('auto', 'link') and not q['chain']:
                continue
            if any(k == 'style' and book.STYLES[v]['group'] == 'control' for k, v in unmet) or 'style' not in met and any(k == 'style' for k, _ in soft):
                continue            # "yürüyerek" istenmişse yürüyerek çalışmayan zincir gösterilmez
            only = {v for k, vs in soft for v in vs if k == 'style'} <= {'tank'} and not f['trigger'] and not f['resource'] and not f['damage'] and not q['chain'] and not q['events'] and not chosen
            if only and soft and ('tank' in f['style'] or f['defence']) and not any(line == y['line'] for s in pieces for k, line in self.walls.get(s['id'], ()) if not f['defence'] or k in f['defence'] for y in (x['made'], x['used']) if y):
                continue            # yalnız savunma istenmişse zincirin kendisi seni korumalı; Armour yazan rastgele parça yetmez
            if 'damage' in hard and 'damage' not in met or chosen and not chosen & set(x['ids']):
                continue
            if f['damage'] and x['how'] not in ('payoff', 'convert') and not set(self.dealt(x, f)[2]) & set(f['damage']):
                continue            # zincirin kendisi istenen türde vurmalı; parçada o türün geçmesi yetmez
            deal = any(self.deals(s) for s in pieces)
            trust = TRUST.index(self.trust(x))
            x = {**x, 'met': met, 'unmet': unmet}
            chance = bool(mechanics.CHANCE.search(x['used']['line']))
            grows = x['how'] == 'stack' or x['event'] in rules.BY_AMOUNT       # "Mana ile hasar": hasar yazan satır önce
            wanted = any(kind == 'style' and book.STYLES[values[0]]['group'] == 'boost' for kind, values in soft)
            hurts = any(kind == 'style' and book.STYLES[values[0]]['group'] == 'damage' for kind, values in soft)
            state = self.state(x)
            if state == 'incompatible':
                continue
            x['state'] = state
            rows.append(((hurts and not deal, -len(met), state in ('missing', 'unverified'), not deal and not only and not wanted, x['how'] == 'skill', not (x.get('kill') or x['how'] != 'payoff'), wanted and not (grows and HURTS.search(x['used']['line'])), not deal, trust, -power, not x['results'] and x['how'] == 'link', len(self.holes(x)), chance, sum(s['kind'] == 'passive' for s in pieces), sum(s['kind'] == 'support' for s in pieces), pieces[-1]['name'], pieces[0]['name']), x))
        rows.sort(key=lambda r: r[0])
        # Sonuçlar birbirinin kopyası gibi görünmesin: aynı son parça ya da aynı tarz arka arkaya gelmez.
        out, late, tail, turn = [], [], {}, {}
        for _, x in rows:
            if len(x['ids']) > 1 and x['altSide'] == 'start' and x['ids'][0] not in chosen:
                first = self.ix.sources[x['ids'][0]]
                turn[first['name']] = turn.get(first['name'], 0) + 1
                fresh = next((i for i in x['alt'] if turn[first['name']] > 1 and self.ix.sources[i]['kind'] == first['kind'] and self.ix.sources[i]['name'] not in turn and self.deals(self.ix.sources[i]) >= self.deals(first) and self.ix.sources[i].get('asc') == first.get('asc')
                              and (not f['damage'] or any(self.test(self.ix.sources[i], 'damage', v, f, loads)[0] > 1 for v in f['damage']))), None)
                y = fresh and self.swap(x, fresh)
                if y and tuple(sorted(y['ids'])) not in seen and len(self.holes(y)) <= len(self.holes(x)):
                    seen.add(tuple(sorted(y['ids'])))
                    turn[self.ix.sources[fresh]['name']] = 1
                    x = {**y, 'state': self.state(y), 'alt': [i for i in [x['ids'][0], *x['alt']] if i != fresh][:7]}
            end = self.ix.sources[x['ids'][-1]]['name']
            tail[end] = tail.get(end, 0) + 1
            (out if tail[end] <= 1 else late).append(x)
        if self.empty(f, q):
            by = {}
            for x in out:
                by.setdefault(x.get('from', ''), []).append(x)
            out = self.ix.mix(*by.values())
        memo[key] = (out + late)[:IDEAS]
        if len(memo) > 200:
            memo.clear()
        return memo.get(key) or (out + late)[:IDEAS]

    def repair(self, x, f, loads):
        """Süzgeçle çatışan başlatıcıyı uyan bir seçenekle değiştirir; ana parça çatışıyorsa fikir düşer."""
        end = x['ids'][-1] if x['altSide'] == 'start' else x['ids'][0]
        if self.blocked(self.ix.sources[end], f, loads):
            return None
        if len(x['ids']) == 1:
            return x
        other = x['ids'][0] if x['altSide'] == 'start' else x['ids'][-1]
        prefer = lambda sid: self.ix.sources[sid]
        good = [i for i in [other, *x['alt']] if not self.blocked(prefer(i), f, loads)]
        if not good:
            return None
        mine = {'unique:' + n for n in f['unique']} | {'gem:' + g for g in f['skill']}
        if loads or f['asc'] or f['damage'] or mine:           # aynı işi gören seçeneklerden süzgece en çok uyan başa gelir
            fit = lambda i: 20 * bool(x['used'].get('act') and x['altSide'] == 'start' and rule.doer(self.ix, [i, end], x['used']['act'])[0] == 'missing') - 50 * (i in mine) - (2 * (bool(f['asc']) and prefer(i).get('asc') == f['asc']) + (bool(loads) and prefer(i)['kind'] == 'skill' and bool(prefer(i)['weapon'])) + 2 * any(self.test(prefer(i), 'damage', v, f, loads)[0] > 1 for v in f['damage']) + (prefer(i)['kind'] == 'skill'))
            good.sort(key=fit)
        x = self.swap(x, good[0]) if good[0] != other else x
        return x and {**x, 'alt': good[1:]}

    def swap(self, x, new):
        """Fikrin değiştirilebilir ucuna başka bir parça koyar; kanıt satırları da onunki olur. Bağ kurulamıyorsa None."""
        ids = [new, x['ids'][-1]] if x['altSide'] == 'start' else [x['ids'][0], new]
        if x['how'] == 'link':
            link = self.ix.link(*ids, x['event']) or self.ix.link(*ids)
            if not link or link['conflict']:
                return None
            return {**x, 'ids': ids, 'link': link, 'event': link['event'], 'made': link['made'], 'used': link['used'], 'conf': link['conf'], 'rel': link['rel'], 'results': link['results'], 'when': link['when']}
        if x['how'] == 'convert':
            return {**x, 'ids': ids, 'used': {'line': (self.ix.sources[new]['text'] or [''])[0], 'via': '', 'when': []}}
        rels = ('scales', 'enhances') if x['altSide'] == 'end' else ('produces',)
        line = self.extra[x['event']]['makes'].get(new) if x['event'] in self.extra else None
        fact = {'line': line, 'via': '', 'when': []} if line else next((y for y in self.ix.sources[new]['facts'] if y['event'] == x['event'] and y['rel'] in rels and y['conf'] != 'possible'), None)
        return {**x, 'ids': ids, 'used' if x['altSide'] == 'end' else 'made': fact} if fact else None

    def trust(self, x):
        """Fikrin güveni en zayıf bağınınkidir."""
        if x['how'] in ('auto', 'stack', 'skill', 'boost'):
            return 'rule' if x['how'] == 'stack' else 'helper' if x['how'] == 'boost' else 'text'
        if x['conf'] == 'verify':
            return 'unverified'
        made = x.get('made')
        if x['conf'] == 'possible' or made and made.get('rel') == 'scales':
            return 'helper'
        return 'text' if x['conf'] == 'text' and x['how'] == 'link' and (not made or x['event'] == made.get('event')) else 'rule'

    def boss(self, x):
        if x['how'] == 'auto':
            return x['auto']['boss']
        if x.get('kill') or x['event'] in KILLS or {'kill_explosion', 'chain_explosion', 'corpse_explosion'} & set(x['results']) or x['used'].get('line') and re.search(r'\bon Kill\b|[Ee]nemies you [Kk]ill', x['used']['line']):
            return 'no'
        return 'some' if x['when'] or x['event'] in ('freeze', 'heavy_stun', 'stun', 'electrocute', 'pin') else 'yes'

    def dealt(self, x, f):
        """(hasarı veren parça, hasar satırının sahibi, hasar türleri). Kart ve hasar türü süzgeci aynı cevabı kullanır."""
        pieces, kinds, whole = [self.ix.sources[i] for i in x['ids']], [], None
        stock = self.stock(x)                    # kaynağı dolunca açılan skill varsa sonucu o verir, dolduran değil
        dealer = stock['gem'] if stock and stock['event'] == 'glory' and self.deals(stock['gem']) else next((s for s in (pieces[-1], pieces[0]) if self.deals(s)), None)
        gem = self.ix.sources.get(x['auto']['gem']) if x['how'] == 'auto' and x['auto']['gem'] else dealer
        if gem:
            arm = next((s for s in pieces if s['kind'] == 'unique' and s['slot'] == 'weapon'), None)      # zincirdeki silahın kendi dönüşümü de sayılır
            load = next((y for y in self.loads({**f, 'unique': [arm['name']], 'weapon': []} if arm else f) if gem['kind'] == 'skill' and self.fits(gem, y) in ('yes', 'set2')), None)
            whole = self.d.damage(gem, load, {}) if load and gem['type'] in ('Attack', 'Spell') else None
            kinds = whole['types'] if whole else [y['event'][4:].title() for y in gem['facts'] if y['rel'] == 'produces' and y['event'].startswith('dmg_') and y['event'] != 'dmg_elemental']
            if gem['kind'] == 'skill' and gem['type'] in ('Attack', 'Spell'):          # şartı sağlanmayan dalın hasarı ("Ignited targets release ...") sayılmaz
                every = (whole or self.d.damage(gem, {'main': None, 'off': None, 'main2': None, 'off2': None, 'items': []}, {}))['every']
                off = rule.idle(self.ix, x['ids'], gem, every)
                quiet = {k for p in every if p['label'] in off for k in p['types']} - {k for p in every if p['label'] not in off for k in p['types']}
                kinds = [k for k in kinds if k not in quiet]
        if x['how'] == 'auto' and gem and self.bangs(x):
            # "Deals 9 to 14 Fire Damage" satırı da ayrı eylem isteyen patlamanın kendi vuruşudur
            calm = ' '.join(p for line in gem['text'] if not re.match(r'Deals [\d(]', line) for p in re.split(r'(?<=\.)\s+', line) if not rule.DETONATOR.search(p))
            kinds = [k for k in kinds if k in calm or k == 'Chaos' and 'Poison' in calm]
        return dealer, gem, kinds, whole

    def story(self, x, f, lang):
        """Fikir kartı: isim, oynanış mantığı, hasar, başlangıç, tetiklenen, gerekenler, seçenekler, kaynak, harita/boss, eksikler, uyumsuzluklar."""
        ix, en, t = self.ix, lang == 'en', lambda tr, eng: eng if lang == 'en' else tr
        pieces = [ix.sources[i] for i in x['ids']]
        a, b = pieces[0], pieces[-1]
        cards = [ix.card(s['id'], lang) for s in pieces]
        event = self.label(x['event'], lang) if x['event'] and x['how'] != 'auto' else ''
        flow, missing, warn = self.flow(x, lang, f), [], []
        dealer, gem, kinds, _ = self.dealt(x, f)
        if x['how'] == 'auto' and not x['auto']['gem']:            # etkinin kendi satırı hangi türü yazıyorsa o
            kinds = [k for k in DAMAGE if re.search(rf'\b{k}\b', x['auto']['line'])] or kinds
        if x['how'] == 'convert':
            kinds = [*kinds, x['event'][4:].title()]
        kinds = [k for k in DAMAGE if k in kinds]
        dots = [e for s in pieces for e in DOT for y in s['facts'] if y['event'] == e and y['rel'] == 'produces' and y['conf'] == 'text']
        blast = next((r for r in x['results'] if r in rules.BLASTS), '') or (x['how'] == 'auto' and next((y['event'] for y in b['facts'] if y['line'] == x['auto']['line'] and y['event'] in rules.BLASTS), ''))
        blur = x['how'] == 'auto' and x['auto']['deals'] is None
        deal = {'types': kinds, 'by': (gem or dealer or b)['name'] if dealer else '', 'text': t('Bilinmiyor: tetiklenen etkinin hasarı oyun verisinde yazmıyor.', 'Unknown: the game data does not state the damage of the triggered effect.') if blur else t('Bu zincir kendi başına hasar vermiyor.', 'This chain deals no damage by itself.') if not dealer else self.label(blast, lang) if blast else self.label(dots[0], lang) if dots and x['how'] != 'convert' else t('Metin hasar türünü yazmıyor.', 'The text does not name the damage type.') if x['how'] == 'auto' and not kinds else t('Vuruş hasarı', 'Hit damage')}
        # başlangıç ve tetiklenen
        press = [s for s in pieces if s['kind'] == 'skill' and s['use'] == 'used']
        if x['how'] == 'auto':
            start = t('Hareket etmen ve yerde ceset olması gerekir.', 'You have to move, and there has to be a Corpse.') if x['auto']['corpse'] and x['auto']['start'] == 'moving' else t('Yerde ceset oldukça, kendiliğinden.', 'On its own, as long as there is a Corpse.') if x['auto']['corpse'] else self.say({'moving': ('Hareket etmen yeter.', 'Moving is enough.'), 'interval': ('Kendiliğinden, belirli aralıklarla.', 'On its own, on a timer.'), 'presence': ('Düşmanın Presence\'ına girmesi.', 'An enemy entering your Presence.'), 'hit_taken': ('Düşmanın sana vurması.', 'An enemy hitting you.'), 'kill': ('Bir düşmanı öldürmen.', 'Killing an enemy.')}[x['auto']['start']], lang)
            then = x['auto']['via'] or b['name']
        elif x['how'] == 'stack':
            start = t(f'{event} artırmak' + (f': {a["name"]}' if len(pieces) > 1 else ''), f'Raising {event}' + (f': {a["name"]}' if len(pieces) > 1 else ''))
            then = b['name']
        else:
            start = (press[0]['name'] + t(' kullanırsın.', ': you use it.')) if press else a['name']
            then = x['used'].get('via') or b['name']
        # eksikler
        if not dealer and not blur:
            missing.append({'code': 'damage', 'text': t('Ana hasarı verecek bir skill seçmelisin.', 'You still need a skill that deals the main damage.')})
        elif self.boss(x) == 'no' and (x['how'] == 'auto' or not press):
            missing.append({'code': 'first', 'text': t('İlk düşmanı öldürecek ayrı bir hasar kaynağı gerekir.', 'You need a separate source of damage to kill the first enemy.')})
        if len(pieces) == 1 and x['how'] == 'payoff':
            missing.append({'code': 'starter', 'text': t(f'{event} sağlayacak bir parça bulunamadı.', f'No piece that provides {event} was found.')})
        missing += [self.gap(h, x, f, lang) for h in self.holes(x)]
        if any(m['code'] == 'resource' and m.get('event') == 'corpse' for m in missing):
            missing = [m for m in missing if m['code'] != 'first']
        fed = next((b for s in pieces for b in self.auto.get(s['id'], ()) if b['corpse']), None)
        if fed and 'corpse' != x['event'] and not any(m.get('event') == 'corpse' for m in missing):
            by = rule.leaves(ix, x['ids'], fed['via'])
            missing.append({'code': 'corpse', 'optional': True, 'text': t(f'{fed["via"] or b["name"]} ceset harcar. İlk cesedi {by or "başka bir hasar kaynağın"} bırakabilir: düşman Shatter olmadan ölmeli.', f'{fed["via"] or b["name"]} consumes a Corpse. {by or "Another source of damage"} can leave the first one: the enemy has to die without Shattering.')})
        if x['how'] == 'auto' and x['auto']['spent']:
            missing.append({'code': 'spend', 'text': t(f'Önce {x["auto"]["spent"]} biriktirmelisin.', f'You have to build up {x["auto"]["spent"]} first.')})
        for s, y in self.bangs(x):
            missing.append({'code': 'boom', 'optional': True, 'name': y['act']['said'], 'text': t(f'{s} kendiliğinden patlamaz: patlama için ayrıca {y["act"]["said"]} gerekir. Bu halka isteğe bağlıdır.', f'{s} does not explode on its own: the explosion also needs a {y["act"]["said"]}. This link is optional.'), 'line': ix.row(y['line'], lang), 'give': self.doers(y['act'], f, lang, beside=x['ids'])})
        if any(s['kind'] == 'support' for s in pieces) and not press:
            missing.append({'code': 'host', 'text': t('Support\'un takılacağı skill henüz belli değil.', 'The skill for this support is not chosen yet.')})
        needs = {w for s in pieces for w in [s.get('weapon') or ''] if w and s['kind'] == 'skill'}
        if needs and not f['weapon'] and not any(s['kind'] == 'unique' and s['slot'] == 'weapon' for s in pieces):
            missing.append({'code': 'weapon', 'choice': True, 'text': t('Silah seçilmedi. İstenen: ', 'No weapon chosen. Needed: ') + ' + '.join(sorted(needs))})
        if x.get('unmet'):
            names = ', '.join(dict.fromkeys(self.option(k, v, lang) for k, v in x['unmet']))
            missing.append({'code': 'filter', 'text': t(f'Bu zincir şu seçimini karşılamıyor: {names}.', f'This chain does not cover your choice: {names}.')})
        for w in ix.localize(ix.check(x['ids'], {'asc': f['asc']} if f['asc'] else {}), en):
            if w['code'] in ('no_source', 'no_bonus'):
                left = [e for e in w['events'] if e not in {x['event']}]
                left = [e for e in left if e not in {m.get('event') for m in missing}]
                must = {k for s in pieces for events, _, _ in rule.asks(s) for k in events}
                missing += [{'code': 'source', 'event': e, 'text': t(f'{self.label(e, lang)} sağlayan bir parça eksik.', f'Nothing here provides {self.label(e, lang)}.')} if e in must else
                            {'code': 'source', 'event': e, 'optional': True, 'text': t(f'{self.label(e, lang)} varsa harcanır ve etkiyi büyütür; yoksa da çalışır.', f'{self.label(e, lang)} is spent if you have it and makes the effect stronger; it works without it too.')} for e in left[:2]]
            elif w['code'] == 'no_doer':
                continue
            elif w['level'] in ('block', 'risk', 'uncertain') or w['code'] in ('hidden', 'locked', 'weapon'):
                warn.append(w)
        if x.get('kill') and any(re.search(r'Killing Blow', s_line) for s_line in b['text']):
            warn.append({'level': 'conditional', 'text': t('Son darbeyi Hit indirmeli: zamanla hasar Killing Blow sayılmaz (oyun sözlüğü).', 'A Hit has to land the kill: damage over time cannot cause Killing Blows (game glossary).')})
        if x['event'] in ('freeze', 'shatter') and any(y['event'] in ('corpse', 'corpse_explosion') for s in pieces for y in s['facts'] if y['rel'] in ('consumes', 'produces')):
            warn.append({'level': 'risk', 'text': t('Shatter cesedi yok eder; ceset isteyen parçalar donmuş düşmandan yararlanamaz (oyun sözlüğü).', 'Shatter destroys the Corpse; pieces that need Corpses get nothing from Frozen enemies (game glossary).')})
        turned = self.turned(x, f, lang)
        boss, spirit = self.boss(x), sum(s.get('spirit') or 0 for s in pieces)
        spare = {e for r in rule.open_branches(ix, x['ids']) for e in r['need']}         # çalışmayan dalın tükettiği sayılmaz
        eats = list(dict.fromkeys(self.label(y['event'], lang) for s in pieces for y in s['facts'] if y['rel'] == 'consumes' and y['conf'] == 'text' and y['event'] in rules.LASTING and y['event'] not in spare))[:4]
        logic = x['how'] == 'link' and ix.say(x['link'], (x['made'].get('via') or a['name']), then, lang) or (
            t(f'{start[:-1] if start.endswith(".") else start} → {then}', f'{start[:-1] if start.endswith(".") else start} → {then}') if x['how'] == 'auto' else
            t(f'{a["name"]}, {then} vuruşlarına {event} katar ya da hasarını buna çevirir.', f'{a["name"]} adds {event} to {then}, or converts its damage to it.') if x['how'] == 'convert' else
            t(f'{a["name"]} {event} uygular; {then} bu etkiyi büyütür.', f'{a["name"]} applies {event}; {then} makes it stronger.') if x['how'] == 'boost' else
            t(f'{then}, {event} arttıkça güçlenir.', f'{then} gets stronger as {event} goes up.') if x['how'] == 'stack' else
            t(f'{then} kendi başına oynanır; ona bağlanan açık bir mekanik bulunamadı.', f'{then} is played on its own; no stated mechanic links to it.') if x['how'] == 'skill' else
            t(f'{a["name"] if len(pieces) > 1 else "Bir parça"} {event} uygular; {then} ' + ('donan düşman ölünce patlatır.' if x.get('kill') and x['event'] == 'freeze' else 'düşman ölünce patlatır.' if x.get('kill') else 'bunu patlamaya çevirir.'),
              f'{a["name"] if len(pieces) > 1 else "A piece"} applies {event}; {then} ' + ('makes the enemy explode when it dies.' if x.get('kill') else 'turns it into an explosion.')))
        stock = self.stock(x)
        if stock and stock['event'] == 'glory':
            many = f'{stock["amount"]} Glory' if stock['amount'] else t('Maksimum Glory', 'maximum Glory')
            logic = t(f'{logic.split(" → ")[0].rstrip(".")}. {many} dolunca {then} kullanıma açılır; kendiliğinden tetiklenmez, sen kullanırsın ve Glory harcanır.', f'{logic.split(" → ")[0].rstrip(".")}. At {many} {then} becomes usable; it does not trigger on its own: you use it and the Glory is spent.')
        wants = list(dict.fromkeys((f'{m.group(1)} Glory' if (m := re.search(r'Requires (\d+) Glory', line)) else self.label(events[0], lang), name) for s in pieces for via in ['', *(s.get('grants') or ())] for events, line, gem in rule.asks(s, via) for name in [gem or s['name']] if events[0] in rules.RESOURCES and events[0] in rules.LASTING - rules.SHARED))
        for r in rule.open_branches(ix, x['ids']):          # bağımsız dal: yokluğu ötekini durdurmaz
            name = r['name'] or t(' ya da ', ' or ').join(self.label(e, lang) for e in r['need'])
            missing = [m for m in missing if not (m['code'] == 'source' and m.get('event') in r['need'])]
            missing.append({'code': 'branch', 'optional': True, 'name': name, 'text': t(f'{r["by"]} için ayrı bir dal: {name} varsa bu etkisi de çalışır. Yoksa zincirin geri kalanı etkilenmez.', f'A separate branch of {r["by"]}: with {name} this effect works too. Without it the rest of the chain is not affected.'), 'line': ix.row(r['said'] if ix.turkish(r['said']) else r['line'], lang), **({'event': r['need'][0]} if r['need'] else {})})
        title = then if len(pieces) == 1 else f'{a["name"]} + {b["name"]}'
        return {'id': '~'.join(x['ids']), 'title': title, 'logic': logic, 'trust': self.trust(x), 'state': self.state(x), 'turned': turned, 'when': ix.when(x['when'], lang), 'damage': deal, 'start': start, 'then': then, 'opens': bool(stock),
                'pieces': cards, 'alt': [ix.card(i, lang) for i in x['alt'][:6]], 'altFor': a['name'] if x['altSide'] == 'start' else b['name'], 'flow': flow, 'missing': missing, 'warnings': warn[:5], 'guard': self.guard(x, f, lang, 2) if 'tank' in f['style'] or f['defence'] else [],
                'resource': {'spirit': spirit, 'needs': [{'name': k, 'by': who} for k, who in wants], 'eats': eats, 'weapon': sorted(needs)}, 'boss': boss, 'bossText': self.say(book.ANSWERS['boss'][boss], lang),
                'mapText': t('Ölen her düşman yeni bir patlama başlatabilir; zincirin sürmesi patlamanın öldürmesine bağlı, doğrulanmadı.', 'Every killed enemy can start another explosion; it only goes on if the explosion kills, which is not verified.') if boss == 'no' and blast and blast != 'explosion' else t('Harita için bilinen bir engel yok.', 'No known obstacle in maps.'),
                'answers': self.answers(x['auto'], lang) if x['how'] == 'auto' else [], 'lines': [ix.row(y['line'], lang, y.get('via') or '') for y in (x['made'], x['used']) if y and y.get('line')], 'style': book.STYLES[x['from']]['as'] if x.get('from') else ''}

    def bangs(self, x):
        """Zincirdeki parçanın yarattığı ama ayrı bir eylem isteyen patlamalar: [(ad, olgu)] (gaz bulutunu Detonator patlatır)."""
        ends = [self.ix.sources[i] for i in dict.fromkeys([*x['ids'], *([x['auto']['gem']] if x['how'] == 'auto' and x['auto']['gem'] else [])])]
        out = {y.get('via') or s['name']: (y.get('via') or s['name'], y) for s in ends for y in s['facts'] if y['event'] in rules.BLASTS and y['rel'] == 'produces' and y.get('act') and any(k == 'tag:Detonator' for w in y['act']['ways'] for k in w) and not rule.holds(self.ix, y, x['ids'])}
        return list(out.values())[:1]

    def turned(self, x, f, lang):
        """Dönüşen hasarın kuralı (oyun sözlüğü): dönüşen kısma yeni türün satırları işler, eskisininkiler işlemez."""
        got, t = self.dealt(x, f)[3], lambda tr, eng: eng if lang == 'en' else tr
        if not got or not got['moved']:
            return None
        rows = [f'{a} → {", ".join(b)}' for a, b in got['moved'].items()]
        lost = [k for k in got['moved'] if k not in got['types']]
        text = t(f'Dönüşen kısma yalnız yeni türü artıran satırlar işler.' + (f' {", ".join(lost)} artıran satırlar bu zincirde boşa gider.' if lost else ''), f'Only modifiers to the new type apply to the converted part.' + (f' Modifiers to {", ".join(lost)} do nothing in this chain.' if lost else ''))
        return {'rows': rows, 'text': text, 'line': self.row(self.sentence('Damage Conversion', 'no longer scale'), lang), 'lines': [self.ix.row(line, lang, name) for name, line in got['lines']]}

    def feeds(self, fact, sources):
        """Durumu yeni bir hasar türüne açan satır ("Physical Damage ... Contributes to Freeze") bu parçalara bir şey katar mı: katılan türden, o durumu zaten vermeyen bir hasar olmalı."""
        turn = linerules.turns(fact.get('said') or fact['line'])
        if not turn or not turn['by']:
            return True
        types = {y['event'][4:].title() for s in sources for y in s['facts'] if y['rel'] == 'produces' and y['event'].startswith('dmg_')}
        return bool(types & set(turn['by']) - set(rules.INNATE.get(fact['event'], ((),))[0]))

    def growth(self, x, f, lang):
        """Zinciri güçlendiren parçalar: yalnız zincirdeki olayı ya da verilen hasar türünü adıyla büyüten satırlar."""
        ix, pieces, loads = self.ix, [self.ix.sources[i] for i in x['ids']], self.loads(f)
        dots = [e for s in pieces for e in DOT for y in s['facts'] if y['event'] == e and y['rel'] == 'produces' and y['conf'] == 'text']
        kinds = ['dmg_' + k.lower() for k in self.dealt(x, f)[2]]              # dönüşümden SONRAKİ türler
        themes = list(dict.fromkeys([*dots, *([x['event']] if x['event'] in rules.EVENTS and x['event'] not in rules.BROAD | rules.CONDITIONS else []), *kinds]))
        arms, out = {t for s in pieces for t in ix.weapon_needs(s)} & set(WEAPONS) | set(f['weapon']), []
        for n, event in enumerate(themes):
            for sid, facts in ix.by_event.get(event, {}).get('scales', {}).items():
                s = ix.sources[sid]
                fact = next((y for y in facts if y['conf'] == 'text' and y['owner'] == 'player' and not linerules.drawback(y['line']) and 'taken' not in y['line'] and self.feeds(y, pieces)), None)
                if not fact or sid in x['ids'] or not ix.offered(sid) or s['kind'] == 'skill' or self.blocked(s, f, loads) or not all(ix.fits(sid, p['id']) for p in pieces if s['kind'] != 'support' or p['kind'] == 'skill') or not self.arms(fact['line'], arms):
                    continue
                if s['kind'] == 'support' and not any(p['kind'] == 'skill' for p in pieces) or s.get('asc') and s['asc'] != f['asc']:
                    continue
                out.append((n, KINDS.index(s['kind']), s['name'], {'card': ix.card(sid, lang), 'line': ix.row(fact['line'], lang), 'event': self.label(event, lang)}))
        return self.spread(out, 3, 8)

    @staticmethod
    def spread(rows, each, count):
        """Sıralı listeden, her türden en çok 'each' parça: tek tür listeyi doldurmaz."""
        out, had, names = [], {}, set()
        for row in sorted(rows, key=lambda r: r[:3]):
            card = row[3]['card']
            if card['name'] not in names and had.get(card['kind'], 0) < each and len(out) < count:
                names.add(card['name'])
                had[card['kind']] = had.get(card['kind'], 0) + 1
                out.append(row[3])
        return out

    def guard(self, x, f, lang, count=6):
        """Savunma seçenekleri: zincirin olayına bağlı olan önce, sonra seçilen Ascendancy, sonra genel savunma satırları. Dayanıklılık vaadi değildir."""
        ix, pieces, loads, out = self.ix, [self.ix.sources[i] for i in x['ids']], self.loads(f), []
        words = [w for e in {x['event'], *(e for s in pieces for y in s['facts'] for e in [y['event']] if y['rel'] == 'produces' and e in DOT | {'freeze', 'shock', 'chill', 'curse'})} if e in rules.EVENTS for w in (rules.EVENTS[e][2],) if len(w) > 3]
        theme = re.compile('|'.join(re.escape(w) for w in words) or r'(?!)')
        for sid, rows in self.walls.items():
            s = ix.sources[sid]
            if sid in x['ids'] or self.blocked(s, f, loads) or s.get('asc') and s['asc'] != f['asc'] or not all(ix.fits(s['id'], p['id']) for p in pieces if p['kind'] != 'support'):
                continue
            keys = f['defence'] or book.DEFENCES
            found = [(not theme.search(line), k, line) for k, line in rows if k in keys]
            if found:
                far, key, line = min(found, key=lambda r: r[0])
                out.append(((far, not (f['asc'] and s.get('asc') == f['asc']), -len({k for k, _ in rows})), KINDS.index(s['kind']), s['name'], {'card': ix.card(s['id'], lang), 'line': ix.row(line, lang), 'event': linerules.SHIELDS[linerules.shield(line)][1 if lang == 'en' else 0] if key == 'life' else self.say(book.DEFENCES[key][0], lang), 'near': not far, 'use': self.useful(key, line, lang), 'toll': next((self.ix.row(y, lang) for y in s['text'] if linerules.drawback(y) or linerules.shield(y) in ('cost', 'sacrifice')), None)}))
        return self.spread(out, max(1, count // 2), count)

    def idea(self, raw):
        """Tek fikrin ayrıntısı (kart açılınca): kartın kendisi + güçlendirme ve savunma seçenekleri."""
        lang, f, q = self.scope(raw)
        ids = str(raw.get('id') or '')[:240].split('~')
        if self.ix.sources.get(ids[-1], {}).get('keystone') and self.stones:
            return next((x for x in self.stone_ideas([ids[-1]], f, lang) if x['id'] == '~'.join(ids)), None)
        x = next((x for x in self.chains(f, q) if x['ids'] == ids), None)
        if not x:
            return None
        return {**self.story(x, f, lang), 'scaling': self.growth(x, f, lang), 'defence': self.guard(x, f, lang)}

    # ---------- adı yazılan Keystone'lar ----------
    def asked_stones(self, q):
        return [i for i in q['names'] if self.ix.sources[i].get('keystone')] if self.stones else []

    def stone_feeds(self, stone, f):
        """{ihtiyaç: [(kimlik, satır)]}: Keystone'un şartını, dayandığı kaynağı ya da olası desteğini kendi satırıyla veren parçalar. Keystone'un durdurduğu satır sayılmaz."""
        out, loads = {}, self.loads(f)
        for x in self.stones.feeders(stone):
            s = self.ix.sources[x['id']]
            if self.ix.offered(x['id']) and not self.blocked(s, f, loads) and (not s.get('asc') or s['asc'] == f['asc']):
                out.setdefault(x['for'], []).append((x['id'], x['line']))
        for rows in out.values():
            rows.sort(key=lambda r: (KINDS.index(self.ix.sources[r[0]]['kind']), bool(re.search(r'\b(?:if|while|when)\b', r[1])), self.ix.sources[r[0]]['name']))
        return out

    def stone_ideas(self, ids, f, lang):
        """Keystone'un kendisi, sonra her ihtiyacı için onu veren bir parça. Yeterlilik build'e bağlıdır: burada en çok 'koşullu' denir."""
        out, n, t = [], 1 if lang == 'en' else 0, lambda tr, en: en if lang == 'en' else tr
        for sid in ids:
            stone = self.stones.all.get(self.ix.sources[sid]['node'])
            if not stone:
                continue
            name, feeds = stone['name'], self.stone_feeds(stone, f)
            good = [r for r in stone['rules'] if r['sign'] not in ('price', '')] or stone['rules'][:1]
            price = [r for r in stone['rules'] if r['sign'] == 'price' or r['swap']]
            role = {k: 'must' for r in stone['rules'] if r['sign'] != 'price' for a in r['asks'] for k in a}
            for key, new in (('rests', 'rest'), ('helps', 'help')):       # önce metnin istediği, sonra build'in dayanacağı, en son olası destek
                role.update({k: new for r in stone['rules'] for k in r[key] if new == 'rest' or k not in role})
            say = {'must': t('Metni bunu ister', 'Its text asks for it'), 'rest': t('Build bunun üstünde duracak; miktarı yetmeli', 'The build will rest on it; you need enough'), 'help': t('Olası destek; zorunlu değildir', 'Possible support; not required')}
            word = lambda k: self.stones.token(k, lang)
            hole = lambda k: {'code': 'stone', 'name': word(k), 'text': f'{word(k)}. {say[role[k]]}.', 'give': [self.ix.card(i, lang) for i, _ in feeds.get(k, [])[:4]], **({'optional': True} if role[k] == 'help' else {})}
            cost = [{'level': 'risk', 'text': f'{name}: {r["say"][n]}'} for r in price]
            def make(piece, k, line, alt):
                pieces = [piece, sid] if piece else [sid]
                edges = [self.edge(piece, 'x:' + word(k), 'produces', 'text', line, lang), self.edge('x:' + word(k), sid, 'requires' if role[k] == 'must' else 'enhances', 'rule', next((r['said'] for r in stone['rules'] if k in r['rests'] + r['helps'] or any(k in a for a in r['asks'])), ''), lang)] if piece else \
                    [self.edge(sid, 'x:' + r['say'][n], 'produces', 'text', r['said'], lang) for r in good[:3]]
                nodes = [self.node(i, lang) for i in dict.fromkeys(y for e in edges for y in (e['from'], e['to']))]
                gives = self.ix.sources[piece]['name'] if piece else ''
                return {'id': '~'.join(pieces), 'stone': True, 'title': f'{gives} + {name}' if piece else name, 'logic': t(f'{gives} şunu verir: {word(k)}. {say[role[k]]}.', f'{gives} gives {word(k)}. {say[role[k]]}.') if piece else ' '.join(r['say'][n] for r in good[:2]),
                        'trust': 'text', 'state': 'supporting' if piece and role[k] == 'help' else 'conditional' if role or price else 'verified', 'turned': None, 'when': [], 'damage': {'types': [], 'by': '', 'text': ''}, 'start': ' '.join(r['say'][n] for r in good), 'then': ' '.join(r['say'][n] for r in price), 'opens': False,
                        'pieces': [self.ix.card(i, lang) for i in pieces], 'alt': alt, 'altFor': gives, 'flow': {'nodes': nodes, 'edges': edges}, 'missing': [hole(x) for x in role if x != k], 'warnings': cost[:5], 'guard': [],
                        'resource': {'spirit': 0, 'needs': [], 'eats': [], 'weapon': []}, 'boss': 'some', 'bossText': t('Metinde bir boss farkı yazmıyor.', 'The text states no difference on bosses.'), 'mapText': t('Metinde bir harita farkı yazmıyor.', 'The text states no difference in maps.'),
                        'answers': [], 'lines': [self.ix.row(r['said'], lang, name) for r in stone['rules']] + ([self.ix.row(line, lang, gives)] if piece else []), 'style': '', 'scaling': [], 'defence': []}
            out.append(make('', '', '', []))
            for k in role:
                rows = [r for r in feeds.get(k, []) if r[0] != sid]
                for piece, line in rows[:3]:
                    out.append(make(piece, k, line, [self.ix.card(i, lang) for i, _ in rows[3:9]]))
        return out

    def stone_parts(self, raw, lang, f, q):
        """Adı yazılan Keystone'un parçaları: kendisi, onu veren eşyalar ve ihtiyacını kendi satırıyla karşılayanlar."""
        rows, seen = [], set()
        for sid in self.asked_stones(q):
            stone = self.stones.all.get(self.ix.sources[sid]['node'])
            if not stone:
                continue
            found = [(sid, '', stone['lines'][0] if stone['lines'] else '')] + [(u['id'], stone['name'], next((x for x in u['text'] if stone['name'] in x), '')) for u in self.stones.grants.get(stone['name'], [])]
            feeds = [[(i, self.stones.token(k, lang), line) for i, line in found_] for k, found_ in self.stone_feeds(stone, f).items()]
            for i, name, line in [*found, *(r for group in itertools.zip_longest(*feeds) for r in group if r)]:
                if i not in seen:
                    seen.add(i)
                    rows.append((i, name, line))
        kind = raw.get('kind') if raw.get('kind') in KINDS else ''
        at = raw.get('offset') if isinstance(raw.get('offset'), int) and raw['offset'] >= 0 else 0
        counts = {k: sum(1 for r in rows if self.ix.sources[r[0]]['kind'] == k) for k in KINDS}
        rows = [r for r in rows if not kind or self.ix.sources[r[0]]['kind'] == kind]
        return {'total': len(rows), 'counts': counts, 'offset': at, 'hidden': 0, **self.readout(f, q, lang),
                'list': [{**self.ix.card(i, lang), 'why': [{'kind': 'stone', 'value': '', 'name': name, 'line': self.ix.row(line, lang)}], 'auto': ''} for i, name, line in rows[at:at + PAGE]]}

    # ---------- bağlar ----------
    stones = None                                                # sunucu bağlar (keystones.Keystones)

    def edge(self, a, b, rel, trust, line='', lang='tr', when=(), clash='', via=''):
        return {'from': a, 'to': b, 'rel': rel, 'trust': trust, 'line': self.row(line, lang, via) if line else ['', '', ''], 'when': [w for w in when if w], 'clash': clash}

    def node(self, sid, lang):
        """Grafik kutusu: parça, ya da 'e:<olay>'."""
        if sid.startswith('x:'):                                 # zincirin kutusu ama bir kayıt değil: eksik eylem ya da ara aşama
            return {'id': sid, 'name': sid[2:], 'kind': 'condition', 'state': 'have', 'loose': True}
        if sid.startswith('e:'):
            e = sid[2:]
            kind = 'damage' if e.startswith('dmg_') else 'resource' if e in book.EXTRA and e != 'thorns' or e in rules.EVENTS and rules.EVENTS[e][0] == 'resource' else 'event'
            return {'id': sid, 'name': self.label(e, lang), 'kind': kind, 'state': 'have'}
        card = self.ix.card(sid, lang)
        return {'id': sid, 'name': card['name'], 'kind': card['kind'], 'card': card, 'state': 'have', **({'triggered': True} if self.ix.sources[sid].get('use') == 'triggered' else {})}

    def flow(self, x, lang, f):
        """Fikrin zinciri: kutular ve anlamlı oklar. 'Olası zincirleme' yalnız metin patlamanın yenisini başlatabileceğini söylüyorsa çizilir."""
        ix, ids, edges, nodes, gone = self.ix, x['ids'], [], [], set()
        holes = self.holes(x)
        title = lambda said: 'x:' + said[0].upper() + said[1:]
        t = lambda tr, eng: eng if lang == 'en' else tr
        end, event = ids[-1], 'e:' + x['event'] if x['event'] else ''
        if x['how'] == 'auto':
            b, sid = x['auto'], ids[0]
            event = {'moving': 'e:moving', 'hit_taken': 'e:hit_taken', 'kill': 'e:kill'}.get(b['start'], '')
            if event:
                edges.append(self.edge(event, sid, 'triggers', 'text', b['line'], lang))
            last = sid
            if b['gem'] and b['gem'] != sid:
                edges.append(self.edge(sid, b['gem'], 'triggers', 'text', b['line'], lang))
                last = b['gem']
            if b['corpse']:
                edges.append(self.edge('e:corpse', last, 'consumes', 'text', next((y['line'] for y in ix.sources[last]['facts'] if y['event'] == 'corpse'), b['line']), lang))
            makes = [y for y in ix.sources[last]['facts'] if y['rel'] == 'produces' and y['conf'] in ('text', 'data') and (y['event'] in DOT | rules.BLASTS or y['event'].startswith('dmg_'))]
            shown = {'dmg_' + k.lower() for k in self.dealt(x, f)[2]}       # ayrı eylem isteyen patlamanın hasarı kendiliğinden verilmez
            makes = sorted((y for y in {y['event']: y for y in reversed(makes)}.values() if not y['event'].startswith('dmg_') or y['event'] in shown), key=lambda y: (y['event'].startswith('dmg_'), y['event'] in rules.BLASTS))
            for y in makes[:3]:
                if y.get('act') and not rule.holds(ix, y, ids):      # bulut kendiliğinden patlamaz: araya eksik eylem girer
                    extra = title(y['act']['said'])
                    gone |= {extra, 'e:' + y['event']}
                    edges += [self.edge(last, extra, 'requires', 'text', y['line'], lang), self.edge(extra, 'e:' + y['event'], 'triggers', 'text', y['line'], lang)]
                    continue
                edges.append(self.edge(last, 'e:' + y['event'], 'produces', 'text', y['line'], lang))
        elif x['how'] == 'skill':
            for y in list({y['event']: y for y in ix.sources[end]['facts'] if y['rel'] == 'produces' and y['event'].startswith('dmg_')}.values())[:3]:
                edges.append(self.edge(end, 'e:' + y['event'], 'produces', 'text', y['line'], lang))
        else:
            made, last = x.get('made'), event
            first = 'e:' + made['event'] if made and made.get('event') else event
            when = ix.when((made or {}).get('when') or [], lang)
            head = ids[0]
            gem = ix.gem_names.get(made.get('via') or '') if made and len(ids) > 1 else None
            if gem in ix.sources and gem != head:                # olayı eşyanın verdiği skill yaratıyor: o da zincirin kutusudur
                edges.append(self.edge(head, gem, 'grants', 'text', next((y for y in ix.sources[head].get('text') or [] if made['via'] in y), made['line']), lang))
                head = gem
                for events, line, _ in rule.asks(ix.sources[gem]):
                    edges.append(self.edge('e:' + events[0], gem, 'consumes', 'text', line, lang))
            if len(ids) > 1 and made:
                edges.append(self.edge(head, first, 'enhances' if made.get('rel') == 'scales' else 'produces', 'helper' if made.get('rel') == 'scales' else 'text' if made.get('conf', 'text') in ('text', 'data') else 'rule', made['line'], lang, when, via=made.get('via') or ''))
            if first != event:
                edges.append(self.edge(first, event, 'produces', 'unverified' if x['conf'] == 'verify' else 'rule', '', lang))
            told = x['used'].get('act')
            if x['event'] == 'freeze' and made and 'Buildup' in made['line'] and edges:       # Freeze Buildup ile Freeze ayrı aşamalardır
                edges[-1]['to'] = 'x:Freeze Buildup'
                edges.append(self.edge('x:Freeze Buildup', event, 'produces', 'text', self.sentence('Freeze', 'Freeze Buildup'), lang, [t('%100 birikince', 'At 100% buildup')]))
            if told and x['how'] in ('payoff', 'link') and (x['event'] in rule.OPEN_ACTS | {'freeze', 'shock'} or any(h['code'] == 'act' for h in holes)):
                short = any(h['code'] == 'act' and h['said'] == told['said'] for h in holes)
                extra = title(told['said'])
                edges.append(self.edge(event, extra, 'requires', 'text', x['used']['line'], lang))
                last = extra
                if short:
                    gone.add(extra)
                else:
                    by = next((s for s in rule.actors(ix, ids) if rule.fulfils(ix, s, told) != 'missing'), None)
                    if by:
                        edges.append(self.edge(by['id'], extra, 'produces', 'rule', x['used']['line'], lang))
            shatters = x['event'] == 'freeze' and any(y['event'] == 'shatter' and y['rel'] == 'triggers_on' and y.get('act') == told for y in ix.sources[end]['facts'])
            if x['event'] == 'freeze' and x.get('kill') or shatters:
                row = book.DEFINED[0]
                edges.append(self.edge(last, 'e:shatter', 'produces', 'text', self.sentence(row[3], row[4]), lang, [self.say(row[5], lang)]))
                last = 'e:shatter'
            rel = {'fills': 'fills', 'triggers_on': 'triggers', 'consumes': 'consumes', 'requires': 'requires', 'scales': 'scales'}['triggers_on' if shatters else x['rel']]
            edges.append(self.edge(last, end, rel, self.trust(x) if self.trust(x) != 'helper' else 'rule', x['used']['line'], lang, ix.when(x['used'].get('when') or [], lang), via=x['used'].get('via') or ''))
            if rel in ('consumes', 'requires') and x['used'].get('role'):
                edges[-1]['role'] = x['used']['role']
            stock = self.stock(x)
            if stock and stock['event'] == 'glory':           # Chill -> Glory birikimi -> eşik -> skill açılır -> sen kullanırsın -> hasar
                pile, full = t('x:Glory birikimi', 'x:Glory buildup'), t(f'x:Maksimum Glory ({stock["amount"]})' if stock['amount'] else 'x:Maksimum Glory', f'x:Maximum Glory ({stock["amount"]})' if stock['amount'] else 'x:Maximum Glory')
                gem_id, fills = stock['gem']['id'], edges.pop()
                also = [y for y in ix.sources[end]['facts'] if y['rel'] == 'fills' and y['line'] == x['used']['line'] and y['event'] != x['event'] and y['event'] in {e for e, _, _ in ix.outputs(ids[0])}]
                if x['event'] == 'glory':                    # Glory'yi doğrudan veren parça
                    pile = 'e:glory'
                else:
                    edges.append({**fills, 'to': pile})
                edges += [self.edge('e:' + y['event'], pile, 'fills', 'text', y['line'], lang, via=y.get('via') or '') for y in also[:1]]
                edges += [self.edge(head, 'e:' + y['event'], 'produces', 'rule', next((z['line'] for z in ix.sources[head]['facts'] if z['event'] == y['event'] and z['rel'] == 'produces'), ''), lang) for y in also[:1]]
                edges.append(self.edge(pile, full, 'reaches', 'text', stock['line'], lang, via=stock['gem']['name']))
                edges.append(self.edge(full, gem_id, 'unlocks', 'text', stock['line'], lang, via=stock['gem']['name']))
                if gem_id != end:
                    edges.append(self.edge(end, gem_id, 'grants', 'text', next((y for y in ix.sources[end]['text'] if stock['gem']['name'] in y), ''), lang))
            if stock:
                kinds = [y for y in dict.fromkeys(self.dealt(x, f)[2])][:2]
                press = t('x:Skill\'i sen kullanırsın', 'x:You use the skill')
                edges.append(self.edge(stock['gem']['id'], press, 'awaits', 'text', self.sentence('Glory', 'must be spent') if stock['event'] == 'glory' else stock['line'], lang, [t('Kaynak harcanır', 'The resource is spent')]))
                edges += [self.edge(press, 'e:dmg_' + k.lower(), 'produces', 'rule', (stock['gem']['text'] or [''])[0], lang) for k in kinds]
            if x['how'] == 'boost':                           # büyüten parça olaya doğru akar, olaydan çıkmaz
                edges[-1] = self.edge(end, event, 'enhances', 'text', x['used']['line'], lang, ix.when(x['used'].get('when') or [], lang))
            if x['how'] == 'convert':
                edges[-1] = self.edge(event, end, 'enhances', 'rule', x['made']['line'], lang)
            for h in holes:
                for ev in h.get('events', ())[:1]:                     # zorunlu ama eksik durum / kaynak
                    gone.add('e:' + ev)
                    edges.append(self.edge('e:' + ev, end, 'requires', 'text', h['line'], lang))
            for r in x['results'][:2]:
                y = next((y for y in ix.sources[end]['facts'] if y['event'] == r and y['rel'] == 'produces'), None)
                edges.append(self.edge(end, 'e:' + r, 'produces', 'text', y['line'] if y else x['used']['line'], lang))
        for blast in [e['to'][2:] for e in edges if e['to'] in ('e:kill_explosion', 'e:chain_explosion')]:
            line = next((y['line'] for s in (ix.sources[i] for i in ids) for y in s['facts'] if y['event'] == blast), '')
            if blast == 'chain_explosion' or not rules.NO_REPEAT.search(' '.join(ix.sources[end]['text'])):
                said = {'tr': 'Patlama başka bir düşmanı öldürürse', 'en': 'If the explosion kills another enemy'}[lang]
                edges.append(self.edge('e:' + blast, 'e:shatter' if x.get('kill') and x['event'] == 'freeze' else 'e:kill', 'triggers', 'text' if blast == 'chain_explosion' else 'unverified', line, lang, [said]))
        for i in dict.fromkeys([*ids, *(y for e in edges for y in (e['from'], e['to']))]):
            nodes.append(self.node(i, lang))
            if i in gone or x['how'] == 'auto' and i == 'e:corpse' and holes:
                nodes[-1]['state'] = 'missing'
        late = {n['id'] for n in nodes if n['state'] == 'missing'}
        for _ in nodes:                                         # eksik halkadan sonrası henüz çalışmıyor
            late |= {e['to'] for e in edges if e['from'] in late}
        for n in nodes:
            if n['id'] in late and n['state'] == 'have' and not n.get('card'):
                n['state'] = 'conditional'
        ends = {n['id'] for n in nodes if n['state'] == 'missing'}
        for e in edges:
            e['gap'] = e['from'] in ends or e['to'] in ends
        return {'nodes': nodes, 'edges': edges}

    def row(self, line, lang, via=''):
        out = self.ix.row(line, lang, via)
        return out if out[1] or lang == 'en' else [line, self.glossary(line), via]

    def sentence(self, term, phrase):
        return next((x for x in self.terms.get(term, '').split('\n') if phrase in x), phrase + '.')

    def glossary(self, line):
        """Sözlük satırının Türkçesi: çeviri bütün maddeye aittir, satır satır eşlenir."""
        memo = self.__dict__.setdefault('glossed', {})
        if line not in memo:
            for text in self.terms.values():
                rows = text.split('\n')
                if line in rows:
                    done = (self.ix.turkish(text) or '').split('\n')
                    memo[line] = done[rows.index(line)] if len(done) == len(rows) else ''
                    break
            else:
                memo[line] = ''
        return memo[line]

    def links(self, sid, lang):
        """Kutunun bütün bağları (sunucuda), ilişki türüne göre. Ortak etiket bağ değildir: her satır bir oyun metnine dayanır."""
        ix, out = self.ix, []
        trust = lambda y: 'text' if y['conf'] == 'text' else 'rule'
        if sid.startswith('e:'):
            e = sid[2:]
            for a, rel, b, term, phrase, when in book.DEFINED:
                if e in (a, b):
                    out.append(self.edge('e:' + a, 'e:' + b, rel, 'text', self.sentence(term, phrase), lang, [self.say(when, lang)] if when else []))
            for wider, conf in rules.IMPLIES.get(e, ()):
                out.append(self.edge(sid, 'e:' + wider, 'produces', 'unverified' if conf == 'verify' else 'rule', '', lang))
            if e in self.extra:
                out += [self.edge(s, sid, 'produces', 'text', line, lang) for s, line in self.extra[e]['makes'].items()] + [self.edge(sid, s, 'scales', 'text', line, lang) for s, line in self.extra[e]['uses'].items()]
            for rel, found in ix.by_event.get(e, {}).items():
                for s, facts in found.items():
                    fact = next((y for y in facts if y['conf'] == 'text'), next((y for y in facts if y['conf'] != 'possible'), None))
                    if fact and ix.offered(s):
                        out.append(self.fact_edge(s, fact, lang, trust(fact)))
            return [x for x in out if x]
        s, seen = ix.sources[sid], set()
        for y in s['facts']:
            if (y['rel'], y['event']) in seen or y['conf'] == 'possible' or y['event'] in rules.BROAD and not y['event'].startswith('dmg_'):
                continue
            seen.add((y['rel'], y['event']))
            out.append(self.fact_edge(sid, y, lang, trust(y)))
        for e, jobs in self.extra.items():
            out += [self.edge(sid, 'e:' + e, 'produces', 'text', jobs['makes'][sid], lang)] if sid in jobs['makes'] else []
            out += [self.edge('e:' + e, sid, 'scales', 'text', jobs['uses'][sid], lang)] if sid in jobs['uses'] else []
        for line in s.get('text') or []:
            for a, b in rules.CONVERT.findall(line) if rules.CONVERT.groups == 2 else ():
                out.append(self.edge('e:dmg_' + a.lower(), 'e:dmg_' + b.lower(), 'converts', 'text', line, lang, via=s['name']))
        for name in s.get('grants') or []:
            gem = ix.gem_names.get(name)
            if gem in ix.sources:
                out.append(self.edge(sid, gem, 'grants', 'text', next((x for x in s['text'] if name in x), name), lang))
        for b in self.auto.get(sid, ()):
            if b['gem'] and b['gem'] not in {e['to'] for e in out}:
                out.append(self.edge(sid, b['gem'], 'triggers', 'text', b['line'], lang))
        if s['kind'] == 'support':
            hosts = [x['id'] for x in self.rows if x['kind'] == 'skill' and s['gem'] in x['supports']]
            out += [self.edge(sid, h, 'supports', 'rule', (s['text'] or [''])[0], lang) for h in hosts]
        out += self.stone_links(s, lang) if self.stones else []
        needs = {y['event'] for y in s['facts'] if y['rel'] in mechanics.DRIVES}
        made = {y['event']: y['line'] for y in s['facts'] if y['rel'] == 'produces' and y['conf'] in ('text', 'data')}
        for e in dict.fromkeys([*needs, *made]):
            for other, facts in [*ix.by_event.get(e, {}).get('prevents', {}).items(), *((o, y) for o, y in ix.by_event.get(e, {}).get('diverts', {}).items() if e in needs or rule.diverted(ix, [sid, o], {e}))]:
                o = ix.sources[other]
                if other == sid or not ix.offered(other) or facts[0]['owner'] != 'player':
                    continue
                if o['kind'] == 'support':               # support yalnız takıldığı skill'i keser; başka parçayla çelişmez
                    if e in made and e not in rules.BROAD and s['kind'] == 'skill' and o['gem'] in s['supports']:
                        out.append(self.edge(other, sid, 'conflicts', 'conflict', facts[0]['line'], lang, clash=self.say((f'Bu support takılırsa skill artık {self.label(e, lang)} yapamaz.', f'With this support the skill can no longer cause {self.label(e, lang)}.'), lang)))
                elif e in needs or facts[0]['rel'] == 'diverts':
                    out.append(self.edge(other, sid, 'conflicts', 'conflict', facts[0]['line'], lang, clash=self.say((f'{self.label(e, lang)} artık {" / ".join(facts[0]["by"]) + " Hit" if facts[0].get("by") else "bu yolla"} ile oluşmaz; başka bir kaynağı varsa o etkilenmeyebilir.', f'{self.label(e, lang)} no longer comes from {" / ".join(facts[0]["by"]) + " Hits" if facts[0].get("by") else "this"}; another source of it may still work.') if facts[0]['rel'] == 'diverts' else (f'{self.label(e, lang)} engellenir; bu parça onu istiyor.', f'It prevents {self.label(e, lang)}, which this piece needs.'), lang)))
        return [x for x in out if x and 'e:auto' not in (x['from'], x['to'])]          # 'auto' iç işarettir; nasıl çalıştığını behaviours anlatır

    def stone_links(self, s, lang):
        """Keystone'un bağları (keystones.py): veren eşya, şartını sağlayan parçalar, öteki Keystone'larla çelişki ve destek. Keystone değilse: bu eşyanın verdiği Keystone'lar."""
        sid, out = s['id'], []
        if not s.get('keystone'):
            return [self.edge(sid, 'node:' + self.stones.by_name[name]['id'], 'grants', 'text', name, lang) for name in s.get('grants') or () if name in self.stones.by_name]
        stone = self.stones.all.get(s['node'])
        if not stone:
            return out
        out += [self.edge(u['id'], sid, 'grants', 'text', s['name'], lang) for u in self.stones.grants.get(s['name'], [])]
        for other in self.stones.all.values():
            for x in self.stones.pair(stone, other, lang)[:1] if other is not stone else ():
                if x['kind'] != 'share':
                    out.append(self.edge('node:' + other['id'], sid, 'conflicts' if x['kind'] == 'clash' else 'enhances', 'conflict' if x['kind'] == 'clash' else 'rule', (x['lines'] or [['']])[0][0], lang, [] if x['kind'] == 'clash' else [x['text']], clash=x['text'] if x['kind'] == 'clash' else ''))
        for x in self.stones.feeders(stone):
            out.append(self.edge(x['id'], sid, 'enhances', 'rule', x['line'], lang, [self.say((f'Şunu sağlıyor: {self.stones.token(x["for"], "tr")}', f'Provides: {self.stones.token(x["for"], "en")}'), lang)]))
        return out

    def fact_edge(self, sid, y, lang, trust):
        """Olgudan ok. Yön, işin akışıdır: yaratan → olay → kullanan."""
        e, rel = 'e:' + y['event'], y['rel']
        when = self.ix.when(y['when'], lang)
        kind = {'produces': 'produces', 'consumes': 'consumes', 'requires': 'requires', 'triggers_on': 'triggers', 'fills': 'fills', 'lowers': 'lowers', 'diverts': 'prevents', 'turns': 'converts', 'prevents': 'prevents', 'restricts': 'prevents', 'enables': 'enhances', 'mitigates': 'enhances'}.get(rel)
        if rel == 'scales':
            kind = 'scales' if y['event'] in rules.BY_AMOUNT else 'enhances'
        if not kind:
            return None
        into = kind in ('consumes', 'requires', 'triggers', 'fills', 'scales')
        if y['rel'] in ('diverts', 'turns') and y.get('by'):       # yalnız bu türden hasarla
            when = [*when, ('Yalnız {0} Hit\'leri', 'Only {0} Hits')[1 if lang == 'en' else 0].format(' / '.join(y['by']))]
        return {**self.edge(e if into else sid, sid if into else e, kind, trust, y['line'], lang, when, via=y.get('via') or ''), **({'role': y['role']} if y.get('role') and kind in ('consumes', 'requires') else {})}

    def graph(self, raw):
        """Seçilen kutunun komşuları, ilişki başına sınırlı (more: kalan sayı). Bütün veritabanı hiçbir zaman gönderilmez."""
        lang, f, _ = self.scope({**raw, 'q': ''})
        sid, only = str(raw.get('id') or '')[:120], raw.get('rel') if isinstance(raw.get('rel'), str) else ''
        if not (sid in self.ix.sources or sid.startswith('e:') and self.known(sid[2:])):
            return None
        at, loads, groups = raw.get('offset') if isinstance(raw.get('offset'), int) and raw['offset'] >= 0 else 0, self.loads(f), {}
        for x in self.links(sid, lang):
            other = x['to'] if x['from'] == sid else x['from']
            if other == sid or not other.startswith('e:') and self.blocked(self.ix.sources[other], f, loads):
                continue
            groups.setdefault((x['rel'], x['from'] == sid), {}).setdefault(other, x)
        edges, more = [], []
        for (rel, out), found in groups.items():
            if only and only != rel + ('>' if out else '<'):
                continue
            rows = sorted(found.items(), key=lambda r: (not r[0].startswith('e:'), *self.weight(r[0], r[1], f)))
            size = NEAR * 2 if only else NEAR
            edges += [x for _, x in rows[at:at + size]]
            if len(rows) > at + size:
                more.append({'rel': rel, 'out': out, 'left': len(rows) - at - size})
        nodes = {i: self.node(i, lang) for i in dict.fromkeys([sid, *(y for e in edges for y in (e['from'], e['to']))])}
        return {'id': sid, 'nodes': list(nodes.values()), 'edges': edges, 'more': more}

    def weight(self, sid, edge, f):
        s = self.ix.sources.get(sid)
        if not s:
            return 0, 0, 0, sid
        soft = sum(1 for k in ('style', 'damage') if any(self.test(s, k, v, f, [])[0] for v in f[k])) + (bool(f['asc']) and s.get('asc') == f['asc'])
        return -soft, TRUST.index(edge['trust']), ('skill', 'unique', 'ascendancy', 'support', 'passive').index(s['kind']), s['name']

    # ---------- inceleme ----------
    def inspect(self, raw):
        """Sağ panel: bir parçanın ya da olayın bütün cevapları, geçerli süzgeçlere göre uyumu."""
        lang, f, _ = self.scope({**raw, 'q': ''})
        t = lambda tr, en: en if lang == 'en' else tr
        sid = str(raw.get('id') or '')[:120]
        if sid.startswith('e:'):
            if not self.known(sid[2:]):
                return None
            e, links = sid[2:], self.links(sid, lang)
            word = self.label(e, 'en')
            text = next((v for k, v in self.terms.items() if k.lower() in (word.lower(), word.lower() + 's', word.lower() + 'ing')), '')
            count = lambda rels, into: sum(1 for x in links if x['rel'] in rels and (x['to'] == sid) == into)
            chains = self.chains({**self.request({}), 'asc': f['asc'], 'cls': f['cls']}, {'read': [], 'names': [], 'chain': [], 'blast': False, 'events': [e] if e in rules.EVENTS and e not in rules.BROAD | rules.CONDITIONS else [], 'unknown': []}) if e in rules.EVENTS and e not in rules.BROAD | rules.CONDITIONS else []
            return {'id': sid, 'event': True, 'name': self.label(e, lang), 'term': word, 'kind': self.node(sid, lang)['kind'], 'text': [self.row(x, lang) for x in text.split('\n') if x.strip()],
                    'made': count(('produces', 'enhances'), True), 'used': count(('triggers', 'fills', 'consumes', 'requires', 'scales'), False), 'stopped': count(('prevents',), True), 'defined': [x for x in links if x['from'].startswith('e:') and x['to'].startswith('e:')],
                    'names': {i: self.label(i[2:], lang) for x in links for i in (x['from'], x['to']) if i.startswith('e:')}, 'ideas': [self.brief(x, lang) for x in chains[:4]]}
        if sid not in self.ix.sources:
            return None
        s, loads = self.ix.sources[sid], self.loads(f)
        links = self.links(sid, lang)
        row = lambda x: {'rel': x['rel'], 'trust': x['trust'], 'id': x['to'] if x['from'] == sid else x['from'], 'line': x['line'], 'when': x['when'], 'clash': x['clash'], 'role': x.get('role', ''),
                         'name': self.node(x['to'] if x['from'] == sid else x['from'], lang)['name']}
        makes = [row(x) for x in links if x['from'] == sid and x['rel'] in ('produces', 'enhances', 'grants', 'triggers', 'converts')]
        uses = [row(x) for x in links if x['to'] == sid and x['rel'] in ('triggers', 'fills', 'consumes', 'requires', 'scales')]
        stops = [row(x) for x in links if x['from'] == sid and x['rel'] in ('prevents', 'lowers')]
        clash = [row(x) for x in links if x['rel'] == 'conflicts'][:6]
        fits = []
        if s.get('asc'):
            name, cls = self.ix.asc_names[s['asc']]
            fits.append({'key': 'asc', 'state': 'missing' if self.blocked(s, f, []) else 'ok' if f['asc'] == s['asc'] else 'unknown', 'text': f'{cls} · {name}'})
        if s['kind'] == 'skill':
            state = None if not loads else 'missing' if self.blocked(s, f, loads) else 'ok'
            fits.append({'key': 'weapon', 'state': state or ('unknown' if s['weapon'] else 'ok'), 'text': s['weapon'] or t('Silah şartı yazmıyor.', 'No weapon requirement stated.')})
        elif s['kind'] == 'unique':
            state = 'missing' if self.blocked(s, f, loads) else 'ok' if loads and s['slot'] == 'weapon' else 'unknown'
            fits.append({'key': 'slot', 'state': state if s['slot'] == 'weapon' else 'ok', 'text': ' · '.join(x for x in (s.get('type') if s['slot'] in ('weapon', 'offhand') else s['slot'], s.get('base')) if x)})
        elif s['kind'] == 'support':
            bad = self.blocked(s, f, loads)
            fits.append({'key': 'support', 'state': 'missing' if bad else 'ok' if f['skill'] else 'unknown', 'text': t(f'{sum(1 for x in links if x["rel"] == "supports")} skill\'e takılabilir.', f'Fits {sum(1 for x in links if x["rel"] == "supports")} skills.')})
        lines, cost = s.get('text') or [], []
        if s.get('spirit'):
            cost.append(t(f'{s["spirit"]} Spirit ayırır', f'Reserves {s["spirit"]} Spirit'))
        if s.get('level'):
            cost.append(t(f'Seviye {s["level"]}', f'Level {s["level"]}'))
        cost += [t(f'{b["spent"]} harcar', f'Spends {b["spent"]}') for b in self.auto.get(sid, ()) if b['spent']]
        limits = list(dict.fromkeys([*([t(f'Bekleme süresi {s["cooldown"]} sn', f'{s["cooldown"]}s cooldown')] if s.get('cooldown') else []), *(m.group(0) for line in lines if (m := mechanics.LIMIT.search(line)))]))
        rulesay = [{'key': k, 'name': self.say(name, lang), 'line': self.ix.row(line, lang)} for k, name, line in rule.limits(lines)]
        strict = [{'text': rule.say(self.ix, {'code': 'act', 'said': y['act']['said']}, lang), 'line': self.ix.row(y['line'], lang, y.get('via', ''))} for y in {y['act']['said']: y for y in s['facts'] if y.get('act')}.values()]
        chosen = {**self.request({}), 'asc': f['asc'], 'cls': f['cls'], 'weapon': f['weapon'], **({'unique': [s['name']]} if s['kind'] == 'unique' else {'skill': [s['gem']]} if s['kind'] == 'skill' else {})}
        none = {'read': [], 'names': [], 'chain': [], 'blast': False, 'events': [], 'unknown': []}
        if s['kind'] in ('unique', 'skill'):
            found = [x for x in self.chains(chosen, none) if sid in x['ids']]
        else:
            found = [{'ids': i['ids'], 'event': i['link']['event'], 'how': 'link', 'conf': i['link']['conf'], 'rel': i['link']['rel'], 'made': i['link']['made'], 'used': i['link']['used'], 'results': i['link']['results'], 'when': i['link']['when'], 'link': i['link']} for i in self.ix.explore_source(sid, limit=12)['ideas'] if i['link']['made']['rel'] != 'player' and self.ix.offered(sid)]
        full = self.ix.card(sid, lang, full=True)
        return {'id': sid, 'card': self.ix.card(sid, lang), 'text': full['text'], 'parts': full['parts'][:12], 'makes': makes, 'uses': uses, 'stops': stops, 'clash': clash, 'guard': self.armour(s, lang), 'branches': [{'name': r['name'] or t(' ya da ', ' or ').join(self.label(e, lang) for e in r['need']), 'line': self.ix.row(r['said'] if self.ix.turkish(r['said']) else r['line'], lang)} for via in ['', *(s.get('grants') or ())] for r in rule.branches(s, via)], 'fits': fits, 'cost': cost, 'limits': limits, 'rules': rulesay, 'strict': strict, 'version': self.ix.version,
                'auto': [{'group': b['group'], 'name': self.say(book.BEHAVIOUR[b['group']], lang), 'line': self.ix.row(b['line'], lang), 'answers': self.answers(b, lang)} for b in self.auto.get(sid, ())[:3]],
                'synergy': [self.brief(x, lang) for x in found if len(x['ids']) > 1][:8], 'blocked': self.blocked(s, f, loads), 'support': [row(x) for x in links if x['rel'] == 'supports'][:8]}

    def brief(self, x, lang):
        """Kısa eş satırı: kiminle, hangi olay üzerinden, ne kadar kesin."""
        cards = [self.ix.card(i, lang) for i in x['ids']]
        return {'pieces': cards, 'event': self.label(x['event'], lang) if x['event'] and self.known(x['event']) else '', 'rel': x['rel'], 'trust': self.trust(x), 'state': self.state(x), 'line': self.ix.row(x['used']['line'], lang)}

    # ---------- karşılaştırma ve liste ----------
    def facts(self, sid, lang):
        """Karşılaştırma sütunu: yalnız metinden çıkan cevaplar; bilinmeyen boş değil 'bilinmiyor'."""
        t = lambda tr, en: en if lang == 'en' else tr
        if sid.startswith('e:'):
            links = self.links(sid, lang)
            names = lambda rels, into: [self.node(x['from'] if into else x['to'], lang)['name'] for x in links if x['rel'] in rels and (x['to'] == sid) == into]
            made, used = names(('produces',), True), names(('triggers', 'fills', 'consumes', 'requires', 'scales'), False)
            show = lambda rows: ', '.join(rows[:3]) + (t(f' ve {len(rows) - 3} parça daha', f' and {len(rows) - 3} more') if len(rows) > 3 else '') if rows else t('Bilinmiyor', 'Unknown')
            boss = sid[2:] in KILLS | {'shatter', 'kill_explosion', 'chain_explosion', 'corpse_explosion'}
            return {'kind': t('Mekanik', 'Mechanic'), 'makes': show(made), 'uses': show(used), 'start': '—', 'boss': self.say(book.ANSWERS['boss']['no'], lang) if boss else t('Metinde bir engel yazmıyor.', 'The text states no obstacle.'), 'cost': '—', 'weapon': '—', 'damage': '—', 'trust': t('Oyun metni', 'Game text')}
        s, links = self.ix.sources[sid], self.links(sid, lang)
        names = lambda rels, out: list(dict.fromkeys(self.node(x['to'] if out else x['from'], lang)['name'] for x in links if x['rel'] in rels and (x['from'] == sid) == out))
        b = next(iter(self.auto.get(sid, ())), None)
        kinds = [y['event'][4:].title() for y in s['facts'] if y['rel'] == 'produces' and y['event'].startswith('dmg_')]
        none, unknown = t('Yazmıyor', 'Not stated'), t('Bilinmiyor', 'Unknown')
        return {'kind': self.say(KIND_NAME[s['kind']], lang), 'start': self.say(book.TRIGGERS[b['start']][0], lang) if b else t('Sen kullanırsın', 'You use it') if s.get('use') == 'used' else t('Verdiği skill\'i sen kullanırsın: ', 'You use the skill it grants: ') + ', '.join(pressed) if (pressed := [g for g in s.get('grants') or () if self.ix.sources.get(self.ix.gem_names.get(g, ''), {}).get('use') == 'used']) else ', '.join(names(('triggers',), False)) or t('Takılıyken etkili', 'While equipped or allocated'),
                'makes': ', '.join(names(('produces', 'enhances', 'grants', 'triggers'), True)[:6]) or none, 'uses': ', '.join(names(('triggers', 'fills', 'consumes', 'requires', 'scales'), False)[:6]) or none, 'damage': ', '.join(k for k in DAMAGE if k in kinds) or none,
                'weapon': s.get('weapon') or (s.get('type') if s['kind'] == 'unique' and s['slot'] == 'weapon' else '') or none, 'cost': (f'{s["spirit"]} Spirit' if s.get('spirit') else '') or (b and b['spent']) or none,
                'boss': self.say(book.UNKNOWN, lang) if b and b['deals'] is None else self.say(book.ANSWERS['boss'][b['boss']], lang) if b else self.say(book.ANSWERS['boss']['no'], lang) if any(y['event'] in KILLS and y['rel'] in ('triggers_on', 'consumes') for y in s['facts']) else unknown}

    def compare(self, raw):
        lang, _, _ = self.scope({**raw, 'q': ''})
        ids = [i for i in texts(raw.get('ids'), 2) if i in self.ix.sources or i.startswith('e:') and self.known(i[2:])]
        if len(ids) < 2:
            return None
        cols, t = [self.facts(i, lang) for i in ids], lambda tr, en: en if lang == 'en' else tr
        heads = (('kind', 'Tür', 'Type'), ('start', 'Ne başlatır?', 'What starts it?'), ('makes', 'Ne üretir?', 'What does it produce?'), ('uses', 'Neyi kullanır?', 'What does it use?'), ('damage', 'Hasar türü', 'Damage type'), ('cost', 'Kaynak', 'Resource'), ('weapon', 'Silah', 'Weapon'), ('boss', 'Tek başına boss', 'Lone boss'))
        touch = [{y for x in self.links(i, lang) for y in (x['from'], x['to']) if y.startswith('e:') and y != i and not y.startswith('e:dmg_')} for i in ids]
        both = [self.node(e, lang) for e in sorted(touch[0] & touch[1])]
        bond, warn = [], []
        pair = [self.stones.all.get(self.ix.sources[i].get('node')) if not i.startswith('e:') and self.ix.sources[i].get('keystone') and self.stones else None for i in ids]
        for i, stone in zip(ids, pair):                           # Keystone sütunu kendi satırlarından okunur (keyrules)
            if stone:
                en, col = int(lang == 'en'), cols[ids.index(i)]
                said = lambda *signs: ' '.join(r['say'][en] for r in stone['rules'] if r['sign'] in signs)
                need = list(dict.fromkeys(self.stones.token(k, lang) for r in stone['rules'] if r['sign'] != 'price' for k in [*(k for a in r['asks'] for k in a), *r['rests']]))
                col.update(kind='Keystone', start=t('Alındığı sürece işler', 'Works as long as you have it'), makes=said('gain', 'perm', 'guard') or col['makes'], uses=', '.join(need) or t('Yazmıyor', 'Not stated'), cost=said('price', 'swap') or t('Yazmıyor', 'Not stated'))
        if all(pair):
            for x in self.stones.pair(*pair, lang):
                bond.append({'from': pair[0]['name'], 'to': pair[1]['name'], 'event': '', 'say': x['text'], 'trust': 'conflict' if x['kind'] == 'clash' else 'rule', 'state': 'incompatible' if x['kind'] == 'clash' else 'supporting', 'record': {'missing': []}})
        elif any(pair):
            stone, other = next(x for x in pair if x), next(i for i, x in zip(ids, pair) if not x)
            for x in self.stones.feeders(stone):
                if x['id'] == other:
                    bond.append({'from': self.ix.sources[other]['name'], 'to': stone['name'], 'event': '', 'say': t(f'{self.ix.sources[other]["name"]} şunu veriyor: {self.stones.token(x["for"], lang)}. {stone["name"]} buna dayanıyor.', f'{self.ix.sources[other]["name"]} gives {self.stones.token(x["for"], lang)}, which {stone["name"]} relies on.'), 'trust': 'rule', 'state': 'supporting', 'record': {'missing': []}})
            for line in [] if other.startswith('e:') else self.ix.sources[other]['text']:
                law = not linerules.drawback(line) and self.stones.dies(stone, line)
                if law:
                    bond.append({'from': stone['name'], 'to': self.ix.sources[other]['name'], 'event': '', 'say': t(f'{stone["name"]} şu satırı boşa düşürür: "{line}"', f'{stone["name"]} makes this line do nothing: "{line}"'), 'trust': 'conflict', 'state': 'incompatible', 'record': {'missing': []}})
        if not any(i.startswith('e:') for i in ids):
            for a, b in (ids, ids[::-1]):
                x = self.ix.link(a, b, loose=True)
                if x and self.ix.fits(a, b):
                    state = self.ix.relation(x, (), (a, b))
                    bond.append({'from': self.ix.sources[a]['name'], 'to': self.ix.sources[b]['name'], 'event': self.label(x['event'], lang), 'say': self.ix.say(x, x['made'].get('via') or self.ix.sources[a]['name'], x['used'].get('via') or self.ix.sources[b]['name'], lang) + rule.tail(self.ix, x, (a, b), lang), 'trust': {'incompatible': 'conflict', 'conflict': 'conflict', 'unverified': 'unverified', 'indirect': 'helper', 'conditional': 'rule'}.get(state, 'text'), 'state': rule.OF_RELATION[state], 'record': self.ix.verdict(x, (a, b), lang)})
            warn = self.ix.localize([w for w in self.ix.check(ids) if w['level'] != 'info'], lang == 'en')
        return {'ids': ids, 'nodes': [self.node(i, lang) for i in ids], 'rows': [{'key': k, 'name': t(tr, en), 'cells': [c.get(k, '') for c in cols], 'same': cols[0].get(k) == cols[1].get(k)} for k, tr, en in heads], 'shared': both, 'bond': bond, 'warnings': warn}

    # ---------- tek satırın bu build'deki işi (Gear Advisor'ın kullanacağı ortak cevap; ekranı yok) ----------
    def assess(self, line, skill, load=None, char=None, others=(), slot='', lang='tr', own=None):
        """Bir eşya satırı bu ana skill ve kuşanımla ne yapar. Yeni kural koymaz; ortak okuyucuları (linerules, Index, Discovery) birleştirir.
        {'helps': 'direct' | 'indirect' | 'waits' (koşulu bu build'de yok) | 'no' | 'unknown', 'why', 'needs': eksik koşullar, 'conflicts': [{'event', 'how', 'kinds', 'to', 'sure'}],
         'defence': [{'kind', 'name', 'say'}], 'toll': bedel mi, 'damage': {'before', 'after'}, 'appears': can_have() cevabı, 'line'}. Puan ya da DPS vermez."""
        load, char = load or {'main': None, 'off': None, 'main2': None, 'off2': None, 'items': []}, char or {}
        t = lambda tr, en: en if lang == 'en' else tr
        crew = [skill, *others]
        old = self.d.damage(skill, load, char) if skill['type'] in ('Attack', 'Spell') else {'types': [], 'effects': []}
        new = discovery.convert(self.d.gems[skill['gem']], load['main'], [*self.d.lines(load), ('', line)], char.get('mana', 0)) if old['types'] and skill.get('who') != 'minion' else old
        before, after = old['types'], new['types']
        own = own or self.d.context(load, char, crew, lang)
        needs, facts, aim = linerules.unmet(line, own), self.ix.reads([line]), linerules.purpose(line)
        lives = own['events'] | {f['event'] for s in crew for f in s['facts'] if f['rel'] in ('produces', 'fills', 'consumes', 'requires', 'triggers_on') and f['conf'] in ('text', 'data')}      # build'in gerçekten kullandığı mekanikler
        lives |= {'glory'} if any(f['rel'] == 'fills' for s in crew for f in s['facts']) else set()
        conflicts = []
        for f in facts:
            if f['rel'] in ('diverts', 'prevents', 'lowers') and f['event'] in lives and not (f['rel'] == 'diverts' and f['by'] and not set(f['by']) & set(before)):
                firm = f['rel'] == 'prevents' or f['rel'] == 'diverts' and not (f['by'] and any(y['event'] == f['event'] and y['rel'] == 'produces' and y['conf'] == 'text' and not rule.BY_HIT.search(y.get('said') or y['line']) for s in crew for y in s['facts']))
                conflicts.append({'event': self.label(f['event'], lang), 'key': f['event'], 'how': f['rel'], 'kinds': list(f.get('by') or ()), 'to': [self.label(e, lang) for e in f.get('to') or ()], 'sure': firm})
        for event in dict.fromkeys(e['event'] for e in old['effects']):       # dönüşüm, eski türün kendiliğinden verdiği durumu kapatabilir (Cold gidince Freeze)
            if event in lives and event not in {e['event'] for e in new['effects']} and event not in {c['key'] for c in conflicts}:
                conflicts.append({'event': self.label(event, lang), 'key': event, 'how': 'converted', 'kinds': [k for k in before if k not in after], 'to': [k for k in after if k not in before], 'sure': True})
        guards = [{'kind': linerules.shield(line) if k == 'life' else k, 'name': linerules.SHIELDS[linerules.shield(line)][1 if lang == 'en' else 0] if k == 'life' else self.say(book.DEFENCES[k][0], lang), 'say': self.useful(k, line, lang)} for k in self.shields(line) if not linerules.drawback(line)]
        toll = bool(linerules.drawback(line)) or linerules.shield(line) in ('cost', 'sacrifice')
        helps, why = self._reach(line, skill, load, before, after, aim, facts, lives, t)
        less = toll or any(f['rel'] in ('lowers', 'prevents') for f in facts)
        if less and helps in ('direct', 'indirect') or conflicts and helps == 'indirect':
            helps, why = 'no', t('Bu satır build\'in kullandığı bir şeyi azaltıyor ya da bedel getiriyor.', 'This line lowers something the build uses, or is a price you pay.')
        if needs and helps in ('direct', 'indirect'):
            why, helps = t(f'{why} Ama önce şu gerekir: {", ".join(needs)}.', f'{why} But it first needs: {", ".join(needs)}.'), 'waits'
        return {'line': line, 'aim': aim, 'helps': helps, 'why': why, 'needs': needs, 'conflicts': conflicts, 'defence': guards, 'toll': toll, 'damage': {'before': list(before), 'after': list(after)}, 'appears': self.can_have(line, slot) if slot else None}

    def _reach(self, line, skill, load, before, after, aim, facts, lives, t):
        """assess'in "ana skill'i güçlendirir mi" bölümü: (cevap, neden). Kelimenin geçmesi yetmez: satır bu skill türüne, SON hasar türüne ve var olan bir mekaniğe işlemeli."""
        attack = skill['type'] == 'Attack'
        if linerules.OTHERS.match(line) or aim in ('minion', 'totem') and skill.get('who') != 'minion':
            return 'no', t('Sana değil, başka bir varlığa işler.', 'It affects another entity, not you.')
        if set(after) != set(before) and before:
            return 'direct', t(f'Hasar türün değişir: {"/".join(before)} → {"/".join(after)}.', f'Your damage type changes: {"/".join(before)} → {"/".join(after)}.')
        if not linerules.fits(line, 'Attack' if attack else 'Spell'):
            return 'no', t(f'Bu skill {skill["type"]}; satır ona işlemez.', f'This skill is {"an Attack" if attack else "a Spell"}; the line does not apply to it.')
        state, say = linerules.outside(line, skill, 'tr' if t(True, False) else 'en')
        if state:
            return ('no' if state == 'no' else 'unknown'), say
        if aim == 'ailment' and re.search(r'(?:increased|more) (?:[A-Z]\w+ )*Damage\b(?! over| Bonus)', line) and 'Magnitude' not in line:       # "increased Damage against Ignited Enemies": durum yalnız şarttır
            aim, line = 'damage', re.sub(r'(?:with|against) [\w ]*Enemies', '', line)
        if aim in ('damage', 'added', 'gain', 'penetration'):
            if re.search(r'\btaken\b|against you', line):
                return 'no', t('Aldığın hasarla ilgilidir.', 'It is about the damage you take.')
            if re.search(r'Damage over Time', line) and not lives & {'ignite', 'poison', 'bleed'}:
                return 'no', t('Yalnız zamanla hasara işler; bu skill Hit yapıyor.', 'Only for damage over time; this skill Hits.')
            source = line.split(' as ')[0] if aim == 'gain' else line        # "Gain 10% of Cold Damage as Extra Fire": işlemesi için Cold gerekir
            kinds = [k for k in DAMAGE if re.search(rf'\b{k}\b', source)] or (list(discovery.ELEMENTAL) if 'Elemental' in source else [])
            if aim == 'added' or not kinds:
                return ('direct', t('Skill\'in vuruşuna işler.', 'It applies to the hit of the skill.')) if before else ('unknown', t('Bu skill\'in hasar türü bilinmiyor.', 'The damage type of this skill is not known.'))
            hit = [k for k in kinds if k in before]
            return ('direct', t(f'Son hasarında {", ".join(hit)} var.', f'Your final damage has {", ".join(hit)}.')) if hit else ('no', t(f'Satır {"/".join(kinds)} ister; son hasarın {"/".join(before) or "bilinmiyor"}.', f'The line needs {"/".join(kinds)}; your final damage is {"/".join(before) or "not known"}.'))
        met = [f for f in facts if f['rel'] in ('scales', 'produces', 'turns') and f['event'] in lives and not f['event'].startswith('dmg_') and not (f.get('by') and not set(f['by']) & set(before))]
        if met:
            name = self.label(met[0]['event'], 'en')
            return 'indirect', t(f'Hasarı değil, build\'in kullandığı {name} mekaniğini besler.', f'It feeds {name}, which the build uses, not the damage itself.')
        if aim in ('speed', 'crit') and before:
            return 'direct', t('Skill\'in vuruşuna işler.', 'It applies to the hit of the skill.')
        if aim in ('mana', 'spirit', 'attribute', 'level'):
            return 'unknown', t('Dolaylı bir kaynak ya da şart satırı; etkisi metinden kesin söylenemez.', 'An indirect resource or requirement line; its effect cannot be stated from the text alone.')
        if self.shields(line):
            return 'no', t('Savunma satırıdır; skill\'i güçlendirmez.', 'A defence line; it does not strengthen the skill.')
        return ('no', t('Bu build\'in kullandığı bir mekaniğe dokunmuyor.', 'It does not touch a mechanic this build uses.')) if aim else ('unknown', t('Satırın ne yaptığı okunamadı.', 'What this line does could not be read.'))

    def can_have(self, line, slot):
        """Satır bu eşya türünde gerçekten çıkabilir mi (data/items.json): {'state': 'yes' | 'no' | 'unknown', 'level': en düşük eşya seviyesi, 'on': taban türleri, 'uniques': satırı taşıyan unique'ler}.
        Veri yoksa 'unknown' denir; "çıkmaz" yalnız yuvanın mod listesi elimizdeyse söylenir."""
        shape = lambda x: re.sub(r'\(?-?[\d.]+(?:-[\d.]+)?\)?', '#', x).strip().casefold()
        key, mods = shape(line), (self.slots.get(slot) or {}).get('mods')
        uniques = sorted(s['name'] for s in self.ix.sources.values() if s['kind'] == 'unique' and any(shape(x) == key for x in s['text']))
        tiers = [y for m in mods or () for y in m['tiers'] if any(shape(part) == key for part in y['text'].split('\n'))]
        return {'state': 'unknown' if not mods else 'yes' if tiers else 'no', 'level': min((y['lvl'] for y in tiers), default=None), 'on': sorted({o for y in tiers for o in y.get('on') or ()}), 'uniques': uniques}

    def shelf(self, raw):
        """Keşif listesi: ortak mekanikler (kim yaratır, kim kullanır), bağlar, eksik halkalar ve çelişkiler."""
        lang, f, _ = self.scope({**raw, 'q': ''})
        t = lambda tr, en: en if lang == 'en' else tr
        ids = [i for i in dict.fromkeys(texts(raw.get('ids'), 24)) if i in self.ix.sources or i.startswith('e:') and self.known(i[2:])]
        pieces, wants = [i for i in ids if not i.startswith('e:')], [i[2:] for i in ids if i.startswith('e:')]
        made, used = {}, {}
        for i in pieces:
            for x in self.links(i, lang):
                e = (x['to'] if x['from'] == i else x['from'])
                if not e.startswith('e:') or e[2:] in rules.BROAD | rules.CONDITIONS:
                    continue
                if x['from'] == i and x['rel'] == 'produces':
                    made.setdefault(e[2:], []).append(i)
                    for wider, _ in rules.IMPLIES.get(e[2:], ()):
                        made.setdefault(wider, []).append(i)
                elif x['to'] == i and not (self.ix.sources[i]['kind'] == 'skill' and self.spare(i, e[2:])):
                    used.setdefault(e[2:], []).append((i, x['rel']))
            for ailment, (kinds, how, *_) in rules.INNATE.items():         # Cold Hit'i kaynaksız Chill verir
                if how == 'default' and self.deals(self.ix.sources[i]) and any(y['event'] == 'dmg_' + k.lower() and y['rel'] == 'produces' for y in self.ix.sources[i]['facts'] for k in kinds):
                    made.setdefault(ailment, []).append(i)
        if 'freeze' in made and any(self.deals(self.ix.sources[i]) for i in pieces):
            made.setdefault('shatter', made['freeze'])
        name = lambda i: self.ix.sources[i]['name']
        shared = [{'key': e, 'name': self.label(e, lang), 'makes': [name(i) for i in dict.fromkeys(made.get(e, []))], 'uses': [name(i) for i in dict.fromkeys(i for i, _ in used.get(e, []))]} for e in dict.fromkeys([*made, *used]) if len({*made.get(e, []), *(i for i, _ in used.get(e, []))}) > 1]
        shared.sort(key=lambda r: (not (r['makes'] and r['uses']), -len(r['makes']) - len(r['uses'])))
        missing = []
        player = {'kill', 'enemy_dies', 'hit_taken', 'enemy_hit', 'damage_taken', 'dodge', 'mana_spent', 'killing_blow', 'block', 'evade'}
        by = {}                                          # bir parçanın birkaç başlatıcısı varsa ("Freeze ya da Chill") biri yeter
        for e, rows in used.items():
            for i, rel in rows:
                part = any(e in r['need'] for via in ['', *(self.ix.sources[i].get('grants') or ())] for r in rule.branches(self.ix.sources[i], via))
                by.setdefault((i, 'any' if rel in ('triggers', 'fills') else 'branch' if part else e), []).append(e)
        lack = {}
        for (i, _), events in by.items():
            if not any(e in made or e in player for e in events):
                lack.setdefault(tuple(events), []).append(i)
        for events, hosts in lack.items():
            if events == ('shatter',) and any('freeze' in other for other in lack):
                continue
            label = t(' ya da ', ' or ').join(self.label(e, lang) for e in events)
            give = [m for e in events for m in self.givers(e)[:12] if not self.blocked(self.ix.sources[m], f, self.loads(f)) and all(self.ix.fits(m, i) for i in pieces)]
            text = t('Ceset gerekiyor: düşmanı öldürecek bir hasarın olmalı ve düşman Shatter olmadan ölmeli.', 'You need Corpses: something has to kill the enemy, and it has to die without Shattering.') if events == ('corpse',) else t(f'{label} isteniyor ama listede yaratan yok.', f'{label} is needed, but nothing on the list creates it.')
            missing.append({'key': events[0], 'name': label, 'by': list(dict.fromkeys(name(i) for i in hosts)), 'text': text, 'give': [self.ix.card(m, lang) for m in {self.ix.sources[m]['name']: m for m in reversed(give)}.values()][::-1][:4]})
        for e in wants:
            if e not in made and e not in used:
                missing.append({'key': e, 'name': self.label(e, lang), 'by': [], 'text': t(f'Hedefin {self.label(e, lang)}; listede buna değen bir parça yok.', f'Your goal is {self.label(e, lang)}; nothing on the list touches it.'), 'give': [self.ix.card(m, lang) for m in self.givers(e)[:4]]})
        told = set()                                        # cümlenin istediği eylemi (Attack Hit, Detonator...) yapan skill listede var mı
        for i in pieces:
            for y in self.ix.sources[i]['facts']:
                if y.get('act') and (y['rel'] in ('triggers_on', 'fills') or y['event'] in rules.BLASTS and y['rel'] == 'produces') and (i, y['act']['said']) not in told and rule.doer(self.ix, pieces, y['act'])[0] == 'missing':
                    told.add((i, y['act']['said']))
                    who, said = y.get('via') or name(i), y['act']['said']
                    missing.append({'key': 'act', 'name': said, 'by': [name(i)], 'text': t(f'{who} şunu ister: {said}. Listede bunu yapan bir skill yok.', f'{who} needs: {said}. No skill on the list does that.'), 'give': self.doers(y['act'], f, lang, beside=pieces)})
        if pieces and not any(self.deals(self.ix.sources[i]) for i in pieces):
            missing.append({'key': 'damage', 'name': t('Ana hasar', 'Main damage'), 'by': [], 'text': t('Listedeki hiçbir parça kendi başına hasar vermiyor.', 'Nothing on the list deals damage by itself.'), 'give': []})
        warn = [w for w in self.ix.localize(self.ix.check(pieces, {'asc': f['asc']} if f['asc'] else {}), lang == 'en') if w['level'] != 'info' and w['code'] not in ('no_source', 'no_bonus', 'no_doer')]
        arms = {self.ix.sources[i]['type'] for i in pieces if self.ix.sources[i]['kind'] == 'unique' and self.ix.sources[i]['slot'] == 'weapon'} or set(f['weapon'])
        for i in pieces:
            s = self.ix.sources[i]
            if s['kind'] == 'skill' and s['weapon'] and arms and not any(discovery.usable(s['weapon'], k) in ('yes', 'Shield', 'Buckler', 'dual') for k in arms):
                if not any(w['code'] == 'weapon' and s['name'] in w['names'] for w in warn if w.get('code')):
                    warn.append({'level': 'block', 'text': t(f'{s["name"]} şunu ister: {s["weapon"]}. Seçili silah: {", ".join(sorted(arms))}.', f'{s["name"]} needs: {s["weapon"]}. Chosen weapon: {", ".join(sorted(arms))}.')})
            if s['kind'] == 'support':
                hosts = [j for j in pieces if self.ix.sources[j]['kind'] == 'skill']
                if not hosts:
                    missing.append({'key': 'host', 'name': s['name'], 'by': [], 'text': t(f'{s["name"]} için bir skill eklemelisin.', f'Add a skill for {s["name"]}.'), 'give': []})
                elif not any(s['gem'] in self.ix.sources[j]['supports'] for j in hosts):
                    warn.append({'level': 'block', 'text': t(f'{s["name"]}, listedeki hiçbir skill\'e takılamaz.', f'{s["name"]} does not fit any skill on the list.')})
        if 'freeze' in made and any(e == 'corpse' for e in used):
            warn.append({'level': 'risk', 'text': t('Shatter cesedi yok eder: donmuş düşmandan ceset kalmaz (oyun sözlüğü).', 'Shatter destroys the Corpse: Frozen enemies leave none (game glossary).')})
        edges = []
        for a in pieces:
            for b in pieces:
                x = a != b and self.ix.fits(a, b) and self.ix.link(a, b)
                if x:
                    edges.append({'from': name(a), 'to': name(b), 'event': self.label(x['event'], lang), 'conflict': bool(x['conflict']), 'state': rule.OF_RELATION[self.ix.relation(x, (), pieces)], 'say': self.ix.say(x, x['made'].get('via') or name(a), x['used'].get('via') or name(b), lang) + rule.tail(self.ix, x, pieces, lang)})
        return {'nodes': [self.node(i, lang) for i in ids], 'shared': shared[:12], 'missing': missing[:10], 'warnings': warn[:12], 'links': edges[:16]}

    def spare(self, sid, event):
        """Skill bu kaynağı yalnız varsa mı harcıyor ("Consumes a Cold Infusion if possible")? Öyleyse eksik sayılmaz."""
        rows = [y for y in self.ix.sources[sid]['facts'] if y['event'] == event and y['rel'] in ('consumes', 'requires') and y['conf'] == 'text']
        return bool(rows) and all(rule.spare(y) for y in rows)

    def givers(self, event):
        """Olayı metniyle yaratanlar, başlaması kolay olandan (skill, eşya) pasife."""
        if event in self.extra:
            found = list(self.extra[event]['makes'])
        else:
            found = [i for i, facts in self.ix.by_event.get(event, {}).get('produces', {}).items() if self.ix.offered(i) and any(y['conf'] == 'text' for y in facts)]
            if event == 'shatter':
                found = self.givers('freeze')
        return sorted(found, key=lambda i: (('skill', 'unique', 'support', 'ascendancy', 'passive').index(self.ix.sources[i]['kind']), self.ix.sources[i]['name']))

    def similar(self, raw):
        """Aynı işi gören seçenekler: aynı türde, aynı olayı aynı ilişkiyle taşıyanlar."""
        lang, f, _ = self.scope({**raw, 'q': ''})
        sid = str(raw.get('id') or '')
        if sid not in self.ix.sources:
            return None
        s, loads = self.ix.sources[sid], self.loads(f)
        jobs = lambda x: {(y['rel'], y['event']) for y in x['facts'] if y['conf'] == 'text' and y['event'] not in rules.CONDITIONS} | {('auto', b['group']) for b in self.auto.get(x['id'], ()) if b['group'] != 'support'}
        mine, rows = jobs(s), []
        for o in self.rows:
            if o['id'] == sid or o['kind'] != s['kind'] or self.blocked(o, f, loads):
                continue
            both = mine & jobs(o)
            if both:
                rows.append((-len(both), s['kind'] == 'unique' and o['slot'] != s['slot'], o['name'], o['id'], both))
        rows.sort(key=lambda r: r[:3])
        name = lambda job: self.say(book.BEHAVIOUR[job[1]], lang) if job[0] == 'auto' else self.label(job[1], lang)
        return {'id': sid, 'list': [{'card': self.ix.card(i, lang), 'both': list(dict.fromkeys(name(j) for j in sorted(both)))[:3], 'slot': other} for _, other, _, i, both in rows[:8]]}

    # ---------- silah ----------
    def bridges(self, f, loads):
        """İstenen hasar türünü ekleyen ya da ona çeviren parçalar: [(kimlik, satır, tür)]. Koşullu, minion'a ait ya da başka silahın satırı girmez."""
        arms, out = {y['main']['type'] for y in loads if y['main']}, []
        for kind in f['damage']:
            for s in self.rows:
                if s['kind'] == 'skill' or s.get('asc') and s['asc'] != f['asc'] or self.blocked(s, f, loads):
                    continue
                line = next((x for x in s.get('text') or [] if re.search(rf'Convert [^.]* to {kind}\b|Converted to {kind}\b|as [Ee]xtra {kind}\b|Adds [^.]*{kind} Damage|Added {kind} Damage', x) and not BRIDGE_NOT.search(x) and not linerules.drawback(x) and self.arms(x, arms)), '')
                if line:
                    out.append((s['id'], line, kind))
        order = {'unique': 0, 'support': 1, 'ascendancy': 2, 'passive': 3}
        return sorted(out, key=lambda r: (not re.search('[Cc]onvert', r[1]), order[self.ix.sources[r[0]]['kind']], self.ix.sources[r[0]]['name']))

    @staticmethod
    def turns(line, kind, types):
        """Dönüşüm / ek hasar satırı bu skill'de bir şey değiştirir mi: çevirdiği tür skill'in hasarında yoksa hayır."""
        source = re.search(r'of (Physical|Fire|Cold|Lightning|Chaos|Elemental) [Dd]amage', line)
        return not source or source.group(1) in types or source.group(1) == 'Elemental' and bool({'Fire', 'Cold', 'Lightning'} & set(types))

    def reach(self, s, got, f, bridges, main):
        """Silaha uyan skill'in istenen türe ulaşma yolu: ('direct', '', '') kendi vurur, ('worn', eşya, satır) seçili eşya çevirir / ekler, ('via', parça, satır) ek parça ister; None yolu yok."""
        if not f['damage']:
            return 'direct', '', ''
        for kind in f['damage']:
            if kind in got['types']:
                if any(y['event'] == 'dmg_' + kind.lower() and y['rel'] == 'produces' for y in s['facts']):
                    return 'direct', '', ''
                line = next(((by, x) for by, x in got['lines'] if kind in x), None) or next(((main['name'], x) for x in main['lines'] if re.search(rf'\b{kind} Damage', x)), ('', ''))
                return ('worn', *line)
        for sid, line, kind in bridges:
            b = self.ix.sources[sid]
            if self.turns(line, kind, got['types']) and (b['kind'] != 'support' or b['gem'] in s['supports']) and linerules.fits(line, s['type'], s) and (b['kind'] != 'unique' or b['slot'] != 'weapon' or main['name'] == b['name'] or 'unique:' + main['name'] not in self.ix.sources):
                return 'via', b['name'], line
        return None

    def eases(self, loads, f, lang):
        """Silahın takılma kuralını değiştiren parçalar (iki elli silahı tek elde tutmak gibi)."""
        if not any(y['main'] and y['main']['type'] in gearrules.ONE_HANDED for y in loads):
            return []
        return [{'card': self.ix.card(s['id'], lang), 'line': self.ix.row(line, lang)} for s in self.rows if not self.blocked(s, f, []) for line in s.get('text') or [] if rules.EQUIP['one_hand'].search(line)][:4]

    def weapon(self, raw):
        """Silah üzerinden keşif: hangi skill'ler, hangisi neden olmaz, silahın satırları neyi büyütür, hangi pasif / Ascendancy / unique ona değiniyor."""
        lang, f, _ = self.scope({**raw, 'q': ''})
        loads = self.loads(f)
        if not loads:
            return None
        load, main, n = loads[0], loads[0]['main'], 1 if lang == 'en' else 0
        words = {WEAPONS[x['main']['type']][5] for x in loads}
        pattern = re.compile('|'.join(rf'\b{w}s?\b' for w in words))
        good, set2, bad = [], [], []
        given = self.d.grants(load)
        for s in self.rows:
            if s['kind'] != 'skill' or s['type'] not in ('Attack', 'Spell'):
                continue
            state = next((x for x in ('yes', 'set2', 'Shield', 'Buckler', 'dual') if x in {self.fits(s, y) for y in loads}), 'no')
            if state == 'no':
                bad.append(s)
            elif s['weapon']:
                (set2 if state == 'set2' else good).append((s, state))
        kinds = {s['id']: self.d.damage(s, load, {}) for s, _ in good}
        types, bridges, fit = (lambda s: kinds[s['id']]['types']), self.bridges(f, loads), []
        for s, st in good:                                   # silah uyumu ile hasar türü uyumu ayrı sorulardır
            how = self.reach(s, kinds[s['id']], f, bridges, main)
            if how:
                fit.append((s, st, *how))
        scale = [{'line': self.ix.row(line, lang), 'what': 'scale'} for _, line, _, _ in self.d.scaling(load)] + [{'line': self.ix.row(line, lang), 'what': 'convert'} for line in main['lines'] if any(p.search(line) for p in discovery.ITEM_CONVERT)]
        about = lambda kind: [s for s in self.rows if s['kind'] == kind and s['id'] != 'unique:' + main['name'] and not self.blocked(s, f, loads) and any(pattern.search(x) for x in s['text'])]
        row = lambda s: {'card': self.ix.card(s['id'], lang), 'line': self.ix.row(next(x for x in s['text'] if pattern.search(x)), lang)}
        near = self.around({'unique:' + main['name']}) if 'unique:' + main['name'] in self.ix.sources else {}
        friends = [{'card': self.ix.card(i, lang), 'line': self.ix.row(line, lang), 'event': self.label(e, lang)} for i, (e, line) in near.items() if self.ix.sources[i]['kind'] == 'unique' and self.ix.offered(i)]
        granted = [{'name': g, 'by': by, 'card': self.ix.card(self.ix.gem_names[g], lang) if self.ix.gem_names.get(g) in self.ix.sources else None} for g, by in given.items()]
        return {'name': main['name'] if 'unique:' + main['name'] in self.ix.sources else ', '.join(WEAPONS[x['main']['type']][n] for x in loads), 'id': 'unique:' + main['name'] if 'unique:' + main['name'] in self.ix.sources else '', 'types': [WEAPONS[x['main']['type']][n] for x in loads],
                'skills': [{'card': self.ix.card(s['id'], lang), 'state': st, 'types': types(s), 'cls': cls, 'how': [self.ix.row(line, lang, by)] if line else [], 'by': by} for s, st, cls, by, line in sorted(fit, key=lambda r: (REACH.index(r[2]), r[1] != 'yes', r[0]['tier'], r[0]['name']))[:80]], 'total': len(fit),
                'classes': {k: sum(1 for r in fit if r[2] == k) for k in REACH}, 'bridges': [{'card': self.ix.card(i, lang), 'line': self.ix.row(line, lang)} for i, line, _ in bridges[:8]], 'eases': self.eases(loads, f, lang), 'other': len(good) - len(fit), 'set2': [{'card': self.ix.card(s['id'], lang), 'state': 'set2', 'types': []} for s, _ in set2[:12]],
                'bad': len(bad), 'badList': [{'card': self.ix.card(s['id'], lang), 'need': s['weapon']} for s in sorted(bad, key=lambda s: s['name'])[:200]] if raw.get('bad') else [], 'scaling': scale, 'granted': granted,
                'passives': [row(s) for s in about('passive')[:8]], 'ascendancies': [row(s) for s in about('ascendancy')[:6]], 'supports': [row(s) for s in about('support')[:6]], 'uniques': ([row(s) for s in about('unique') if s['slot'] != 'weapon'] + friends)[:8]}

    # ---------- süzgeç seçenekleri, ad arama, aktarım denetimi ----------
    def facets(self, raw):
        lang = 'en' if raw.get('lang') == 'en' else 'tr'
        n = 1 if lang == 'en' else 0
        used = {s['asc'] for s in self.rows if s.get('asc')}
        return {'version': self.ix.version, 'classes': [{'name': c, 'ascs': [{'id': a, 'name': m} for a, (m, k) in self.ix.asc_names.items() if k == c and a in used]} for c in dict.fromkeys(c for a, (_, c) in self.ix.asc_names.items() if a in used)],
                'weapons': [{k: w[k] for k in ('key', 'name', 'img', 'uniques')} for w in self.d.available(lang) if w['ready']], 'damage': list(DAMAGE),
                'groups': [{'key': g, 'name': self.say(name, lang), 'list': [{'key': k, 'name': s['name'][n], 'say': s['say'][n]} for k, s in book.STYLES.items() if s['group'] == g]} for g, name in book.GROUPS.items()],
                'triggers': [{'key': k, 'name': v[0][n]} for k, v in book.TRIGGERS.items()], 'defences': [{'key': k, 'name': v[0][n]} for k, v in book.DEFENCES.items()],
                'resources': [{'key': k, 'name': v[0]} for k, v in book.RESOURCES.items()], 'focus': [{'key': k, 'name': v[n]} for k, v in book.FOCUS.items()]}

    def find(self, raw):
        """Yazarken ad önerisi (süzgeçteki unique ve skill kutuları, karşılaştırma)."""
        lang = 'en' if raw.get('lang') == 'en' else 'tr'
        text, kinds = ' '.join(self.fold(str(raw.get('q') or '')[:60]).split()), [k for k in texts(raw.get('kinds'), 5) if k in KINDS] or KINDS
        if len(text) < 2:
            return {'list': []}
        found = [s for s in self.rows if s['kind'] in kinds and text in self.fold(s['name'])]
        events = [e for e, row in rules.EVENTS.items() if raw.get('events') and self.ix.by_event.get(e) and (text in self.fold(row[1]) or text in self.fold(row[2]))]
        return {'list': [self.node('e:' + e, lang) for e in events[:4]] + [self.node(s['id'], lang) for s in sorted(found, key=lambda s: (not self.fold(s['name']).startswith(text), s['name']))[:10]]}

    def transfer(self, raw):
        """Atölyeye aktarım özeti: seçilenlerin yuvaları, support'ların takılacağı skill, aktarılamayanlar (nedeniyle), uyumsuzluklar ve hedefler. Build'i yazan istemcidir."""
        lang, f, _ = self.scope(raw)
        t, n = (lambda tr, en: en if lang == 'en' else tr), 1 if lang == 'en' else 0
        known = [i for i in dict.fromkeys(texts(raw.get('ids'), 24)) if i in self.ix.sources or i.startswith('e:') and self.known(i[2:])]
        ids = list(dict.fromkeys([*known, *('unique:' + u for u in f['unique']), *('gem:' + g for g in f['skill'])]))
        pieces = [self.ix.sources[i] for i in ids if not i.startswith('e:')]
        out, slots, skills, nodes, stones = [], {}, [], [], []
        leave = lambda s, why, given=False: out.append({'card': self.ix.card(s['id'], lang), 'why': why, 'given': given})      # given: eksik değil, eşyasıyla gelir
        ascs = list(dict.fromkeys([f['asc']] * bool(f['asc']) + [s['asc'] for s in pieces if s.get('asc')]))
        asc = ascs[0] if ascs else ''
        char = {'cls': self.ix.asc_names[asc][1] if asc else f['cls'], 'asc': asc}
        for s in sorted((s for s in pieces if s['kind'] == 'unique'), key=lambda s: s['slot'] == 'offhand'):
            kind, hands = s['slot'], WEAPONS[s['type']][2] if s.get('type') in WEAPONS else 0
            main = self.ix.sources.get('unique:' + slots.get('main', ''), {}).get('type')
            if kind == 'weapon':
                place = [p for p in ('main', 'main2') if p not in slots]
            elif kind == 'offhand':
                place = ['off'] if 'off' not in slots and (not main or main == 'Bow' if s.get('type') == 'Quiver' else not main or WEAPONS.get(main, (0, 0, 1))[2] == 1) else []
            else:
                place = [p for p in ({'ring': ('ring1', 'ring2')}.get(kind) or (kind,)) if p not in slots and p in ('ring1', 'ring2', 'helmet', 'body', 'gloves', 'boots', 'belt', 'amulet')]
            if kind in ('weapon', 'offhand') and not hands and kind == 'weapon' or not place:
                busy = {'offhand': t('Seçilen silah iki eli de kullanıyor ya da yan el dolu.', 'The chosen weapon takes both hands, or the off hand is taken.')}.get(kind) or (t('Atölyede bu eşya için yuva yok (jewel ve flask).', 'The workshop has no slot for this item (jewels and flasks).') if kind in ('jewel', 'flask', 'charm') else t('Aynı yuvada başka bir seçimin var.', 'Another pick already uses this slot.'))
                leave(s, busy)
            else:
                slots[place[0]] = s['name']
        for s in (s for s in pieces if s['kind'] == 'skill'):
            if not s.get('tier'):
                given = next((g for g in slots.values() if s['name'] in (self.ix.sources['unique:' + g].get('grants') or ())), '')
                leave(s, t(f'{given} ile kendiliğinden gelir.', f'Comes with {given}.') if given else t('Gem olarak alınmaz; onu veren eşya ya da düğüm gerekir.', 'Not a gem you can socket; you need the item or node that grants it.'), bool(given))
            elif len(skills) >= 9:
                leave(s, t('Bir karakter en çok 9 skill gem\'i taşır.', 'A character holds at most 9 skill gems.'))
            else:
                skills.append({'gem': s['gem'], 'supports': []})
        for s in (s for s in pieces if s['kind'] == 'support'):
            host = next((k for k in skills if s['gem'] in self.ix.sources['gem:' + k['gem']]['supports'] and len(k['supports']) < 5 and not any(self.ix.sources['gem:' + x].get('family') and self.ix.sources['gem:' + x].get('family') == s.get('family') for x in k['supports'])), None)
            if host:
                host['supports'].append(s['gem'])
            else:
                leave(s, t('Seçtiğin skill\'lerin hiçbirine takılamıyor.', 'It fits none of the skills you picked.') if skills else t('Takılacağı skill seçilmedi.', 'No skill to socket it into.'))
        for s in (s for s in pieces if s['kind'] in ('passive', 'ascendancy')):
            if s.get('asc') and s['asc'] != asc:
                leave(s, t('Karakterde tek Ascendancy olur.', 'A character has one Ascendancy.'))
            else:
                (stones if s.get('keystone') and self.stones else nodes).append(s['node'] if s.get('keystone') and self.stones else s['name'])
        fit = {**f, 'asc': asc, 'cls': char['cls'], 'unique': list(slots.values())}
        loads, warn = self.loads(fit), []
        for k in skills:
            why = self.blocked(self.ix.sources['gem:' + k['gem']], fit, loads)
            if why:
                name = self.ix.sources['gem:' + k['gem']]['name']
                warn.append({'level': 'block', 'text': t(f'{name} bu silahla kullanılamaz; istenen: {why["need"]}', f'{name} cannot be used with this weapon; needed: {why["need"]}')})
        shelf = self.shelf({'ids': ids, 'filters': fit, 'lang': lang})
        warn += [w for w in shelf['warnings'] if w['level'] != 'info' and w.get('code') != 'weapon']
        arms = [WEAPONS[w][n] for w in f['weapon']] if 'main' not in slots else []
        if arms:
            shelf['missing'].insert(0, {'text': t(f'Silah seçilmedi. İstenen tür: {", ".join(arms)}', f'No weapon chosen yet. Wanted type: {", ".join(arms)}')})
        return {'char': char, 'slots': slots, 'skills': skills, 'stones': [{'id': i, 'name': self.stones.all[i]['name']} for i in stones[:12]], 'out': out, 'warnings': warn[:12], 'cards': [self.ix.card(i, lang) for i in ids if not i.startswith('e:')],
                'style': next((book.STYLES[k]['as'] for k in f['style'] if book.STYLES[k]['as']), ''),
                'goal': {'styles': [book.STYLES[k]['name'][n] for k in f['style']], 'events': [self.label(i[2:], lang) for i in ids if i.startswith('e:')] + [f'{k} Damage' for k in f['damage']], 'weapon': ', '.join(arms), 'nodes': nodes[:12], 'gaps': [m['text'] for m in shelf['missing']][:8]}}

    def cards(self, raw):
        """Linkten gelen kimliklerin adı ve resmi (liste, karşılaştırma, etkin süzgeçler)."""
        lang = 'en' if raw.get('lang') == 'en' else 'tr'
        return {'nodes': [self.node(i, lang) for i in texts(raw.get('ids'), 40) if i in self.ix.sources or i.startswith('e:') and self.known(i[2:])]}

    def handle(self, raw):
        work = {'facets': self.facets, 'ideas': self.ideas, 'idea': self.idea, 'parts': self.parts, 'graph': self.graph, 'inspect': self.inspect, 'compare': self.compare, 'list': self.shelf, 'similar': self.similar, 'weapon': self.weapon, 'find': self.find, 'transfer': self.transfer, 'cards': self.cards}.get(str(raw.get('op')))
        if not work:
            raise ValueError
        return work(raw)
