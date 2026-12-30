"""Tek hedef (Rare / Boss) analizi. scaling.Scaling'in üstünde bir okuyucudur: hangi satırın işlediğini, vuruşu, zinciri ve silah uyumunu ONA sorar; kendi mekanik kuralı yoktur.

Buradaki ek hesaplar yalnız üç şeydir ve her biri ayrı gösterilir, birbirine karıştırılmaz:
  pace  = saniyedeki kullanım (Path of Building 2'nin süre formülü),
  hits  = bir kullanımın AYNI hedefe isabeti (mermi sayısı çarpan değildir),
  land  = varsayımsal düşmanın direnci ve zırhından sonra kalan.
Biri eksikse DPS verilmez, neyin eksik olduğu yazılır. Güven: calc (doğrulanmış) · about (varsayımlı) · open (sayısallaştırılamaz).
Kullanıcının build'i değişmez; öneri yalnız istemcide denenir. Eşya, skill, pasif adı yazılmaz (tests/test_boss.py).
"""
import copy
import re

import bossrules as rules
import conditions
import decoderoles
import discovery
import linerules
import scalerules

OPS = ('boss', 'bosstry', 'bossgear')
ELE = ('Fire', 'Cold', 'Lightning')
_CURSE = re.compile(r'Curse inflicts (-\d+)% to (Elemental|Chaos|Fire|Cold|Lightning) Resistances?')
_BOLTS = re.compile(r'\+?(\d+) Bolts? loaded per clip')
_EXTRA = re.compile(r'(?:fires? |\+)?(\d+|an) additional (?:Projectile|Arrow|Bolt)', re.I)
_ONCE = re.compile(r'can Hit the same target no more than once|Cannot affect the same target more than once')
_COOL = re.compile(r'Supported Skills have a Cooldown of (\d+(?:\.\d+)?) seconds?')
_GATE = re.compile(r'become usable after|can only be used after|unusable again after use|\brequires? [^.]*\bto use\b')
_ABOVE = re.compile(r'does not apply to enemies above level (\d+)')
_TOTAL = re.compile(r'Curse inflicts (-\d+) to Total Armour')
_HOLD = re.compile(r'Perfect Timing')
KEEP_COMBOS, KEEP_SUPPORTS, KEEP_WAYS, KEEP_ITEMS = 5, 6, 5, 5


def pct(x):
    return f'{x:.1f}'.rstrip('0').rstrip('.') if x is not None else '?'


class Boss:
    def __init__(self, scaling, foes):
        self.s, self.b, self.d, self.ix, self.gear, self.stones = scaling, scaling.b, scaling.d, scaling.ix, scaling.gear, scaling.stones
        self.foes = foes or {}

    def handle(self, request):
        return {'boss': self.report, 'bosstry': self.trial, 'bossgear': self.uniques}[request['op']](request)

    @staticmethod
    def body(request, **more):
        return {**{k: v for k, v in request.items() if k not in ('op', 'scene', 'foe', 'before', 'after', 'slot')}, **more}

    # ---------- düşman ----------
    def foe(self, request, c):
        """Kullanıcının seçtiği ya da varsayılan düşman; her sayı bir varsayımdır ve değiştirilebilir."""
        scene = request.get('scene') if request.get('scene') in rules.SCENES else 'boss'
        raw = request.get('foe') if isinstance(request.get('foe'), dict) else {}
        kind = raw.get('kind') if raw.get('kind') in rules.FOES else {'clear': 'normal'}.get(scene, scene)
        plan, armour = rules.FOES[kind], self.foes.get('armour') or [0]

        def num(key, low, high, back):
            v = raw.get(key)
            return max(low, min(high, round(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e9 else back
        level = num('level', 1, 100, c['char'].get('level') or 80)
        own = round(armour[min(level, len(armour)) - 1] * (plan['armour'] or self.foes.get('pinnacle') or 1))
        lang = 1 if c['lang'] == 'en' else 0
        asked = raw.get('on') if isinstance(raw.get('on'), list) else []
        on = [k for k in dict.fromkeys([*rules.STATES, *rules.FIGHT]) if k in asked and k not in rules.COUNTED]
        for a, b in rules.AGAINST:                               # birlikte olamazlar: son seçilen kalır
            if a in on and b in on:
                on.remove(a if asked.index(a) < asked.index(b) else b)
        many = raw.get('count') if isinstance(raw.get('count'), dict) else {}
        count = {k: min(int(v), 10) for k, v in many.items() if k in rules.COUNTED and isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v < 1e6}
        return {'count': count, 'scene': scene, 'kind': kind, 'level': level, 'res': num('res', -200, 90, plan['res']), 'chaos': num('chaos', -200, 90, plan['chaos']), 'armour': num('armour', 0, 1000000, own), 'weak': plan['weak'],
                'from': plan['from'][lang], 'name': plan['name'][lang], 'on': on, 'edited': any(isinstance(raw.get(k), (int, float)) for k in ('level', 'res', 'chaos', 'armour'))}

    @staticmethod
    def held(foe):
        """Hesapta açık sayılan koşullar. Rare / boss sahnesinde düşmanın Rare ya da Unique olduğu zaten bellidir; gerisini kullanıcı açar."""
        sure = {'rare': {'strong': 1}, 'boss': {'strong': 1, 'unique': 1}}.get(foe['scene'], {})
        return {**sure, **{k: 1 for k in foe['on']}, **foe['count']}

    def fight(self, c, foe):
        """Koşul paneli: yalnız build'inin bir satırının sorduğu ya da düşmana verebildiği durumlar. warn = build'inde onu sağlayan parça görünmüyor."""
        en, lines, made = c['lang'] == 'en', {}, {}
        for x in c['comps'][:16]:
            if x['kind'] != 'ailment':
                for r in self.s.judged(x, c):
                    if r['state'] in ('cond', 'wait') or r.get('held'):
                        for k in linerules.wanted(r['line']):
                            lines.setdefault(k, {})[r['line']] = r['from']
        for name, line in self.repeats(c['lead'], c) if c['lead'] else []:
            for k in linerules.wanted(line):
                lines.setdefault(k, {})[line] = name
        for sid, p in c['pieces'].items():
            for e in self.s.makes(sid, p, c):
                made.setdefault(e, []).append(p['name'])
        out, states = [], c['debuffs'][0]
        for key, (group, tr, en_) in rules.FIGHT.items():
            mine = lines.get(key) or {}
            if not mine and key not in states:
                continue
            by = list(dict.fromkeys(states.get(key) or made.get(key) or []))
            most = rules.COUNTED.get(key)
            if key in rules.CHARGES:
                most += sum(int(m.group(1)) for _, line, _, _ in c['rows'][c['lead']['second']] for m in [re.match(rf'\+(\d+) to Maximum {key.title()} Charges', line)] if m)
            out.append({'key': key, 'group': group, 'name': en_ if en else tr, 'max': most and min(most, 10), 'value': min(foe['count'].get(key, 0), most) if most else int(key in foe['on']), 'by': by[:4],
                        'warn': not by and (group == 'foe' and key not in ('dying', 'fresh') or key in rules.CHARGES), 'lines': [self.ix.row(x, c['lang'], who) for x, who in list(mine.items())[:4]]})
        return [{'key': g, 'name': v[1 if en else 0], 'rows': rows} for g, v in rules.GROUPS.items() for rows in [[x for x in out if x['group'] == g]] if rows]

    def debuffs(self, c, pieces):
        """{durum: [kaynak]}: build'inde düşmana bu etkiyi verebilen parçalar. curses = lanetin yazılı direnç satırı (gem seviyesiyle)."""
        out, curses = {}, []
        for sid, p in pieces.items():
            made = self.s.makes(sid, p, c)
            for key, event in (('exposure', 'exposure'), ('curse', 'curse'), ('shock', 'shock'), ('broken', 'armour_break')):
                if event in made:
                    out.setdefault(key, []).append(p['name'])
            if p['kind'] == 'skill' and 'curse' in made:
                for effect in self.d.gems[p['pick']['s']['gem']]['effects']:
                    for part in effect['sets']:
                        said = (part['lines'] or {}).get(str(p['pick'].get('level')), [])
                        top = next((int(m.group(1)) for x in said for m in [_ABOVE.search(x)] if m), 100)          # gem seviyesinin yettiği en yüksek düşman
                        for line in said:
                            m = _TOTAL.search(line)
                            if m:
                                curses.append((p['name'], int(m.group(1)), ('Armour',), top))
                            m = _CURSE.search(line)
                            if m:
                                curses.append((p['name'], int(m.group(1)), ELE if m.group(2) == 'Elemental' else (m.group(2),), top))
        return out, curses

    def land(self, comp, c, calc, rows, foe):
        """Vuruşun bu düşmana kalan kısmı. {'share': 0-1, 'types': [{type, raw, res, pen, keep}], 'notes'}; vuruş bilinmiyorsa türlerin payı 100 üstünden."""
        t, on = c['t'], set(foe['on']) & {*c['debuffs'][0], *c['asked']}
        types = calc.get('types') or {}
        whole = sum(types.values())
        if not whole:
            return None
        hit, out, kept = calc['state'] == 'hit', [], 0.0
        weak = 1 - foe['weak'] / 100
        curses = [(v, kinds) for _, v, kinds, top in c['debuffs'][1] if top >= foe['level']]
        sure = [r for r in rows if r['layer'] == 'enemy' and r['state'] == 'yes' and r['value'] is not None]
        for kind, raw in types.items():
            if not raw:
                continue
            res, pen, keep, note = 0, 0, 1.0, ''
            if kind == 'Physical':
                armour = 0 if 'broken' in on else foe['armour'] + (min((v * weak for v, kinds in curses if 'Armour' in kinds), default=0) if 'curse' in on else 0)
                armour = max(0, armour)
                cut = min(self.foes.get('cap') or 75, 100 * armour / (armour + rules.RATIO * raw)) if armour and hit and comp['hit'] else 0
                keep, res = 1 - cut / 100, round(cut)
                note = t('zırh', 'armour')
                if not hit and armour:
                    note = t('zırhın payı vuruşun büyüklüğüne bağlı: hesaplanamadı', 'the effect of armour depends on the size of the hit: not computed')
                if 'broken' in on and comp['hit']:
                    keep *= 1 + rules.BROKEN / 100
            else:
                base = foe['chaos'] if kind == 'Chaos' else foe['res']
                if 'exposure' in on and kind != 'Chaos':
                    base -= rules.EXPOSURE * weak
                if 'curse' in on:
                    base += min((v * weak for v, kinds in curses if kind in kinds), default=0)
                pen = sum(r['value'] for r in sure if r['sub'] == 'pen' and (not r['types'] or kind in r['types'])) if comp['hit'] else 0
                res = round(max(base, -200))
                keep = 1 - min(90, max(res - pen, 0) if res > 0 else res) / 100
            taken = sum(r['value'] for r in sure if r['sub'] == 'taken' and (not r['types'] or kind in r['types'])) + (rules.SHOCK if 'shock' in on else 0)
            keep *= 1 + taken / 100
            kept += raw * keep
            out.append({'type': kind, 'raw': round(raw, 1) if hit else None, 'share': round(100 * raw / whole), 'res': res, 'pen': round(pen), 'keep': round(100 * keep), 'note': note})
        return {'share': kept / whole, 'types': out}

    # ---------- sıklık ----------
    def pace(self, comp, c, rows, more=()):
        """Saniyedeki kullanım. Eksik bir şey varsa rate None ve missing dolu: sayı uydurulmaz."""
        t, part, s, miss = c['t'], comp['_part'], comp['_pick']['s'], []
        w, marks = comp['_weapon'], set(comp['marks'])
        level, tags = comp['level'], set(comp['_gem']['tags'])
        speed = [r for r in rows if r['layer'] == 'speed' and r['state'] == 'yes' and r['value'] is not None and not ('fixed_speed' in marks and r['sub'] == '')]
        def mods(sub, local=False):
            inc, more = 0.0, 1.0
            for r in speed:
                if r['sub'] == sub and bool(r['local']) == local:
                    if r['mult']:
                        more *= 1 + r['value'] / 100
                    else:
                        inc += r['value']
            return max(0.01, (1 + inc / 100) * more)
        out = {'rate': None, 'time': None, 'cap': '', 'missing': miss, 'steps': [], 'factor': mods(''), 'held': '', 'cool': 0, 'shot': None}
        if comp['minion'] or comp['totem']:
            miss.append(t('Minion\'un ya da Totem\'in kendi saldırı hızı ve sayısı', 'The own attack speed and number of the Minion or Totem'))
        elif comp['born'] == 'caused' and comp['use'] == 'buff':          # skill'i sen açarsın; bu hasarı ise onun güçlendirdiği vuruşlar doğurur
            most = next((m.group(1) for x in s['text'] for m in [re.search(r'^Empowers (\d+)', x)] if m), '')
            name = comp['part'] or comp['_gem']['effects'][-1]['name']
            miss.append(t(f'{name} kaç kez oluşuyor: {comp["skill"]} skill\'ini sen açarsın, {name} ise güçlenen vuruşların isabet ettikçe doğar' + (f' (her açışta en çok {most} vuruş güçlenir)' if most else ''),
                          f'How many times {name} happens: you activate {comp["skill"]} yourself, {name} then comes from your empowered hits' + (f' (at most {most} per activation)' if most else '')))
        elif comp['use'] != 'used' or s.get('host'):
            miss.append(t('Tetiklenme sıklığı (onu sen kullanmıyorsun)', 'How often it triggers (you do not use it yourself)'))
        elif 'pulse' in marks:
            miss.append(t('Bu parça kendi aralığıyla vurur; bir kullanımda kaç kez isabet ettiği', 'This part hits on its own interval; how many times it hits per use'))
        elif 'Channelling' in tags:
            miss.append(t('Basılı tutma süresi (skill sen bırakınca vurur ya da basılı tuttukça işler)', 'How long you hold it (the skill hits on release or works while you hold it)'))
        elif 'no_dps' in marks:
            miss.append(t('Oyun bu parça için saniyelik hasar değil, tek vuruş gösterir', 'The game shows a single hit for this part, not damage per second'))
        said = [line for _, line in self.s.supported(comp)] + [line for _, line, where in more if where == 'support']
        held = out['held'] = next((x for x in said if _GATE.search(x)), '')
        cool = out['cool'] = max([comp['cooldown'] or 0, *(float(m.group(1)) for x in said for m in [_COOL.search(x)] if m)])
        if held and not miss:
            miss.append(t('Kullanma koşulunun ne sıklıkla sağlandığı: ', 'How often its usage condition is met: ') + self.say(held, c))
        hold = self.s.at(part.get('hold'), level) if 'Channelling' in tags and len(miss) == 1 else None
        if miss and not hold:
            return out
        slow, wait = self.s.at(part.get('speed'), level) or 0, self.s.at(part.get('wait'), level) or 0
        if comp['kind'] == 'attack' and 'own_time' not in marks:
            base = ((w or {}).get('values') or {}).get('AttackRateBase')
            if not base:
                miss.append(t('Silahın saldırı hızı', 'The attack speed of the weapon'))
                return out
            rate = round(base * mods('', True), 2)
            time = 1 / (rate * out['factor'] * (1 + slow / 100)) + wait / out['factor']
            out['steps'] += [[t('Silahın saldırı hızı', 'Attack speed of the weapon'), f'{rate:g}/s'], *([[t('Skill\'in kendi hızı', 'Speed of the skill itself'), f'× {1 + slow / 100:.2f}']] if slow else []), *([[t('Hız satırları', 'Speed lines'), f'× {out["factor"]:.2f}']] if abs(out['factor'] - 1) > 0.001 else []), *([[t('Ek kullanım süresi', 'Extra use time'), f'+{wait:g} s']] if wait else [])]
            if w['type'] == 'Crossbow' and any(x['name'].startswith('Load ') for x in comp['_gem']['effects']):
                texts = [line for e in comp['_gem']['effects'] for p in e['sets'] for line in (p['lines'] or {}).get(str(level), [])]
                bolts = max(1, sum(int(m.group(1)) for line in texts for m in [_BOLTS.search(line)] if m) + sum(1 for _, line, _, _ in c['rows'][comp['second']] if re.search(r'Loads? an additional [Bb]olt', line)))
                reload_ = (w['values'] or {}).get('ReloadTimeBase')
                if not reload_ or not level:
                    miss.append(t('Crossbow\'un doldurma süresi', 'The reload time of the Crossbow') if level else t(f'{comp["skill"]} gem seviyesi', f'The gem level of {comp["skill"]}'))
                    return out
                reload_ /= mods('reload') * mods('reload', True)
                time += reload_ / bolts
                out['steps'].append([t('Doldurma', 'Reload'), t(f'{reload_:.2f} s / {bolts} Bolt', f'{reload_:.2f} s / {bolts} Bolts')])
        else:
            effect = comp['_gem']['effects'][min(int(comp['id'].rsplit('|', 1)[1].split('.')[0]), len(comp['_gem']['effects']) - 1)] if '.' in comp['id'].rsplit('|', 1)[1] else {}
            base = effect.get('castTime')
            if not base:
                miss.append(t('Kullanma süresi', 'The use time'))
                return out
            time = base / out['factor']
            out['steps'].append([t('Kullanma süresi', 'Use time'), f'{base:g} s' + (f' ÷ {out["factor"]:.2f}' if abs(out['factor'] - 1) > 0.001 else '')])
        if hold:                                                 # bırakınca vuran skill: tam basılı tutma süresi bilinir, ne sıklıkla kullandığın bilinmez
            out['shot'] = time * hold / 100
            miss[:] = [t('Ne sıklıkla kullandığın: hazırlığı ve bırakma anı sana bağlı', 'How often you use it: the set-up and the release are up to you')]
            out['steps'].append([t('Tam basılı tutma', 'Full hold'), f'{out["shot"]:.2f} s'])
            return out
        must = conditions.must(self.ix.sources[s['id']]) if s['id'] in self.ix.sources else []
        if must:
            names = ', '.join(self.any(events, c) for events in must)
            miss.append(t(f'{names} ne sıklıkla doluyor: onsuz kullanılamaz', f'How often {names} is refilled: it cannot be used without it'))
            return out
        rate = 1 / time
        if cool:
            cool /= mods('cooldown') if not comp['_support'] else 1
            if 1 / cool < rate:
                rate, out['cap'] = 1 / cool, 'cooldown'
                out['steps'].append([t('Cooldown sınırı', 'Cooldown limit'), f'{cool:.2f} s'])
        out.update(rate=rate, time=1 / rate)
        return out

    # ---------- aynı hedefe isabet ----------
    def hits(self, comp, c, rows):
        """Bir kullanımın tek hedefe kaç kez isabet ettiği: sayıya giren (n) ve girmeyen her şeyin nedeni."""
        t, notes, marks = c['t'], [], set(comp['marks'])
        flying = 'projectile' in comp['flags']
        more = [r for r in rows if r['layer'] == 'delivery' and r['sub'] == 'count' and r['state'] == 'yes']
        extra = sum(1 if m.group(1).lower() == 'an' else int(m.group(1)) for r in more for m in [_EXTRA.search(r['line'])] if m)
        shots = (comp['shots'] or 1) + extra
        texts = [*comp['_lines'], *(line for _, line in self.s.supported(comp)), *(r['line'] for r in rows)]
        out = {'n': 1, 'shots': shots if flying and shots > 1 else 0, 'extra': extra, 'max': None, 'notes': notes, 'second': False}
        first = next((x for x in c['comps'] if x['source'] == comp['source'] and x['_support'] == comp['_support'] and x['hit'] and x['kind'] != 'ailment'), comp)
        if c['lead'] and c['lead']['source'] == comp['source'] and not comp['_support']:
            first = c['lead']
        if first is not comp or comp['_support']:
            out['second'] = True
            notes.append(t('İkincil parça: ana vuruşla birlikte aynı boss\'a isabet edip etmediği metinde yazmıyor; toplama katılmaz.', 'Secondary part: the text does not say whether it also hits the same boss as the main hit; it is not added to a total.'))
        if flying and shots > 1:
            wild = any(re.search(r'random directions?', x) for x in texts)
            if 'shotgun' in marks:
                out['max'] = shots
                notes.append(t(f'Bu skill\'in mermileri aynı hedefe birlikte isabet edebilir: {shots} merminin 1 ile {shots} arası. Kaçının geleceği bilinmediği için 1 sayıldı.', f'The projectiles of this skill can hit the same target together: between 1 and {shots} of {shots}. How many land is not known, so 1 is counted.'))
            else:
                notes.append(t(f'Bir atışta {shots} mermi çıkar, ama birlikte atılan mermilerden bir hedefe yalnız biri isabet eder. Boss hasarı {shots} katına çıkmaz: 1 sayıldı.', f'{shots} projectiles leave per shot, but only one projectile of a volley can hit each target. Boss damage is not multiplied by {shots}: 1 is counted.'))
            if wild:
                notes.append(t('Mermiler rastgele yönlere gider; isabet eden bile olmayabilir.', 'The projectiles go in random directions; it may even be that none hits.'))
        for line in dict.fromkeys(x for x in texts if _ONCE.search(x)):
            notes.append(t('Oyunun kendi sınırı: ', 'The game\'s own limit: ') + self.say(line, c))
        for name, line in self.repeats(comp, c):
            held = linerules.clause(line)
            notes.append(t(f'Repeat ({name}): "{self.say(line, c)}". Tekrar ek mermi değildir, atışın yeniden yapılmasıdır. ', f'Repeat ({name}): "{line}". A Repeat is not an extra projectile; the shot is made again. ') + (t('Koşulu her an sağlanmadığı için sayıya katılmadı.', 'Its condition does not always hold, so it is not in the number.') if held else t('Kaç atışta bir olduğu ve tekrarların hasarı değişebildiği için sayıya katılmadı.', 'It is not in the number, because how often it happens and how much the Repeats deal can vary.')))
        return out

    def repeats(self, comp, c):
        """Bu skill'i tekrarlatan satırlar. Channelling, tetiklenen ve Repeatable etiketi olmayan skill tekrarlanmaz (oyunun terim açıklaması)."""
        tags = set(comp['_gem']['tags'])
        if 'Channelling' in tags or comp['use'] == 'triggered' or 'Repeatable' not in tags:
            return []
        rows = [(name, line) for name, line, _, _ in c['rows'][comp['second']]] + self.s.supported(comp) + [(p['s']['name'], line) for p in c['picks'] for line in p['s']['text'] if p['s']['id'] != comp['source']]
        return [(n, x) for n, x in dict.fromkeys(rows) if re.search(r'Attacks?\b[^.]*\bRepeat|Skills? Repeat|\bRepeat \+?\d', x) and not re.search(r'\bSpells?\b', x if comp['kind'] == 'attack' else '')][:3]

    def any(self, events, c):
        return c['t'](' ya da ', ' or ').join(self.ix.name(e, c['lang']) for e in events)

    def say(self, line, c):
        row = self.ix.row(line, c['lang'])
        return row[1] or row[0] if c['lang'] == 'tr' else row[0]

    # ---------- bir parçanın bütün sayıları ----------
    def power(self, comp, c, foe, rows=None):
        """{'hit' (ortalama), 'mean' (kritik dahil), 'land' (düşmandan sonra), 'rate', 'dps', ...}. dps yalnız bütün parçaları bilinince dolar."""
        rows = self.s.judged(comp, c) if rows is None else rows
        calc, pace, hits = self.s.solve(comp, c, rows), self.pace(comp, c, rows), self.hits(comp, c, rows)
        known = calc['state'] == 'hit' and comp['kind'] != 'ailment'
        land = self.land(comp, c, calc, rows, foe) if known else None
        mean = calc.get('raw') if known else None
        out = {'calc': calc, 'pace': pace, 'hits': hits, 'land': land, 'mean': mean, 'after': mean * land['share'] if land else None, 'dps': None, 'missing': list(calc['missing']) if comp['kind'] != 'ailment' else []}
        if comp['dot'] and not comp['hit']:                     # zamanla hasar: tabanı zaten saniyeliktir
            out['dps'] = out['after']
        else:
            out['missing'] += pace['missing']
            if known and pace['rate'] and not hits['second']:
                out['dps'] = out['after'] * pace['rate']
        return out

    def kept(self, comp, c):
        """Bileşenin satırları, build başına bir kez okunur (liste ortaktır, DEĞİŞTİRİLMEZ)."""
        rows = c.setdefault('_judged', {})
        if comp['id'] not in rows:
            rows[comp['id']] = self.s.judged(comp, c)
        return rows[comp['id']]

    def worth(self, comp, extra, c, foe):
        """Denenen satırların etkisi, ayrı ayrı: {'hit', 'speed', 'foe', 'all'} yüzde; None = bilinmiyor / sayı değiştirmiyor. extra: [(ad, satır, nerede)]."""
        if comp['minion'] or comp['kind'] == 'ailment':
            return None
        base = self.kept(comp, c)
        new = [r for name, line, where in extra for r in [self.s.verdict(comp, name, line, where, False, c)] if r]
        if any(r['layer'] == 'convert' and r['state'] == 'yes' for r in new):
            return None
        sure = [r for r in new if r['state'] == 'yes' and r['value'] is not None]
        size = self.s.gain(comp, extra, c, base)
        a, b = self.pace(comp, c, base), self.pace(comp, c, [*base, *sure], extra)
        if a['rate'] and not b['rate'] or a['held'] != b['held'] or not a['rate'] and a['cool'] != b['cool']:                         # yeni bir kullanma koşulu getiriyor: sıklık artık bilinmiyor
            return None
        speed = 100 * ((b['rate'] / a['rate'] if a['rate'] and b['rate'] else b['factor'] / a['factor']) - 1)
        full = c['_solved'].get(comp['id'])
        if not full:
            full = c['_solved'][comp['id']] = self.s.solve(comp, c, base)
        pen = [r for r in sure if r['layer'] == 'enemy' and r['sub'] in ('pen', 'taken')]
        foe_ = 0.0
        if pen and full.get('types'):
            x, y = self.land(comp, c, full, base, foe), self.land(comp, c, full, [*base, *pen], foe)
            foe_ = 100 * (y['share'] / x['share'] - 1) if x and x['share'] else 0.0
        elif pen:
            return None
        if size is None and abs(speed) < 0.05 and abs(foe_) < 0.05:
            return None
        whole = 100 * ((1 + (size or 0) / 100) * (1 + speed / 100) * (1 + foe_ / 100) - 1)
        return {'hit': round(size or 0, 1), 'speed': round(speed, 1), 'foe': round(foe_, 1), 'all': round(whole, 1)}

    # ---------- build ----------
    def look(self, request, foe=None, chains=True, report=None, only=None):
        if foe is None:
            foe = self.foe(request, {'t': None, 'lang': request.get('lang') or 'tr', 'char': request['char'] if isinstance(request.get('char'), dict) and isinstance(request['char'].get('level'), int) else {}})
        c = self.s.look({**self.body(request), '_held': self.held(foe)}, report, only)
        c['pieces'] = self.s.pieces(c)
        c['debuffs'], c['_solved'] = self.debuffs(c, c['pieces']), {}
        c['lead'] = self.s.lead(c)
        c['asked'] = {k for r in self.s.judged(c['lead'], c) for k in linerules.wanted(r['line'])} if c['lead'] else set()
        if chains:
            c['chains'] = self.s.chains(c)
        return c, foe

    def report(self, request):
        c, foe = self.look(request)
        t, lang, lead = c['t'], c['lang'], c['lead']
        out = {'scene': foe['scene'], 'foe': {**foe, 'fight': self.fight(c, foe),
               'kinds': [{'key': k, 'name': v['name'][1 if lang == 'en' else 0]} for k, v in rules.FOES.items()]}, 'main': c['main'] and {'name': c['main']['name'], 'gem': c['main']['gem']}, 'gates': self.b.gate.worn(c, lang)}
        shut = [{'name': r['name'], 'why': r['off']['why']} for x in c['load']['shut'] for r in [self.b.dark(x, c['load'], c['char'], [], lang)]]
        if not lead or any(x['pick']['s']['id'] == lead['source'] for x in c['load']['shut']):
            why = next((x['why'] for x in shut if c['main'] and x['name'] == c['main']['name']), '')
            return {**out, 'stop': why or t('Önce ana skill\'ini seç: analiz onun üstüne kurulur.', 'Choose your main skill first: the analysis is built on it.'), 'off': shut}
        order = sorted((x for x in c['comps'] if x['kind'] != 'ailment'), key=lambda x: (x is not lead, not x['main'], bool(x['_support'])))
        rows = self.s.judged(lead, c)
        power = self.power(lead, c, foe, rows)
        mechs, supports = self.mechanics(c), self.supports(c, foe, request)
        combos = self.combos(c, foe, request) if foe['scene'] != 'clear' else {'list': [], 'weak': [], 'other': []}
        ways, gear = self.ways(c, foe), self.gears(c, foe, request)
        roles = self.roles(c)
        limits = self.limits(c, foe, power, rows, mechs, supports, roles, combos)
        return {**out, 'off': shut, 'parts': [self.show(x, c, foe, power if x is lead else None) for x in order[:8]], 'layers': self.layers(c, foe, lead, rows, power), 'mechs': mechs[:16], 'works': self.works(c, mechs), 'guards': self.guards(c), 'scenes': self.scenes(c, foe) if foe['scene'] != 'clear' else [], 'limits': limits, 'supports': supports, 'combos': combos,
                'ways': ways, 'gear': gear, 'roles': roles, 'rotation': self.rotation(None, c, foe, False), 'first': self.first(c, foe, supports, combos, ways, power),
                'unknown': [t('Isabet şansı (Accuracy ve kaçınma): her vuruş isabet etmiş sayılır.', 'Chance to hit (Accuracy and Evasion): every hit is taken to land.'), t('Koşullu satırların ne kadar süre açık kaldığı: sayıya katılmaz, ayrıca yazılır.', 'How long conditional lines stay active: they are not in the number and are listed apart.'),
                            t('Mana yetişiyor mu, kaçınırken ne kadar vuramıyorsun: saniyelik sayı kesintisiz vuruş içindir.', 'Whether your Mana lasts and how much time you lose dodging: the per-second number is for uninterrupted hitting.'), t('Düşmanın gerçek direnci ve zırhı: yukarıdaki profil bir varsayımdır.', 'The real resistance and armour of the enemy: the profile above is an assumption.')]}

    def show(self, comp, c, foe, p=None):
        p = p or self.power(comp, c, foe)
        t, calc, pace = c['t'], p['calc'], p['pace']
        r = lambda x: None if x is None else round(x, 1)
        uses = pace['rate']
        chance = calc.get('crit')
        off = self.s.clear_only(comp)
        return {'id': comp['id'], 'name': self.s.title(comp), 'gem': comp['_pick']['s']['gem'], 'main': comp['main'], 'lead': comp is c['lead'], 'dot': comp['dot'] and not comp['hit'], 'hit': r(calc['hit'][1]) if calc['hit'] else None, 'mean': r(p['mean']), 'crit': chance,
                'after': r(p['after']), 'keep': round(100 * p['land']['share']) if p['land'] else None, 'types': p['land']['types'] if p['land'] else [], 'rate': round(uses, 2) if uses else None, 'cap': pace['cap'], 'steps': pace['steps'], 'dps': r(p['dps']), 'raw': r(p['mean'] * uses) if p['mean'] and uses and not p['hits']['second'] else None,
                'hits': p['hits'], 'missing': list(dict.fromkeys(p['missing'])), 'assume': calc['assume'], 'conf': 'open' if calc['state'] != 'hit' else 'cond' if any(x.get('held') and set(x['held']) - {'strong', 'unique'} for x in self.s.judged(comp, c)) or set(foe['on']) & {*c['debuffs'][0], *c['asked']} else 'about' if calc['assume'] else 'calc', 'clear': off or '', 'shot': pace['shot'] and round(pace['shot'], 2), 'perfect': 'perfect' in comp['marks'],
                'held': [{'line': self.ix.row(x['line'], c['lang'], x['from']), 'by': [rules.FIGHT[k][2 if c['lang'] == 'en' else 1] if k in rules.FIGHT else t('Rare / Unique düşman', 'Rare / Unique enemy') for k in x['held']]} for x in self.s.judged(comp, c) if x.get('held')][:6] if comp['main'] else [],
                'mana': self.drain(comp, c, uses) if comp is c['lead'] else None,
                'cond': [{'line': self.ix.row(x['line'], c['lang'], x['from']), 'why': x['why']} for x in self.s.judged(comp, c) if x['state'] in ('cond', 'wait') and x['layer'] in ('increased', 'more', 'extra', 'added', 'crit_chance', 'crit_bonus', 'speed', 'enemy')][:6] if comp['main'] else []}

    def drain(self, comp, c, rate):
        """Kesintisiz vuruşun saniyelik bedeli ya da None. Yetip yetmediği söylenmez: yenilenmenin tamamı bilinmez."""
        got = self.s.price(comp['_pick'], c)
        if not got or not got.get('value') or got['per'] == 'use' and not rate:
            return None
        return {'value': round(got['value'] * (rate if got['per'] == 'use' else 1), 1), 'unit': got['unit'], 'about': got['state'] != 'calc'}

    # ---------- katman dökümü ----------
    def layers(self, c, foe, lead, rows, p):
        """Hasarın her katmanı ayrı: değer, durum (ok / low / none / open)."""
        t, calc, land, out = c['t'], p['calc'], p['land'], []
        sure = [r for r in rows if r['state'] == 'yes' and not r['local'] and r['value'] is not None]
        name = lambda k: scalerules.LAYERS[k][1 if c['lang'] == 'en' else 0]
        add = lambda group, title, value, state='ok', note='': out.append({'group': group, 'title': title, 'value': value, 'state': state, 'note': note})
        w = lead['_weapon']
        if lead['base']['source'] == 'weapon':
            rate = ((w or {}).get('values') or {}).get('AttackRateBase')
            if lead['base']['known'] and rate:
                rate = round(rate * (1 + sum(r['value'] for r in rows if r['layer'] == 'speed' and r['local']) / 100), 2)
                pool = {k: v[1] for k, v in lead['base']['pool'].items()}
                add('base', t('Silahın Physical DPS\'i', 'Physical DPS of the weapon'), pct(pool.get('Physical', 0) * rate), 'ok' if pool.get('Physical') else 'none')
                ele = sum(pool.get(k, 0) for k in ELE)
                add('base', t('Silahın elemental DPS\'i', 'Elemental DPS of the weapon'), pct(ele * rate), 'ok' if ele else 'none')
                add('base', t('Silahın saldırı hızı', 'Attack speed of the weapon'), f'{rate:g}/s')
            else:
                add('base', t('Silah', 'Weapon'), '?', 'open', t('Hasar ya da hız sayısı bilinmiyor; oyundan kopyaladığın eşyayı yapıştır.', 'Its damage or speed is not known; paste the item you copied in game.'))
            if not c['load']['off'] and w and (discovery.WEAPONS.get(w['type']) or (0, 0, 2))[2] == 1 or w and w['type'] == 'Bow' and not c['load']['off']:
                add('base', t('Yan el', 'Off-hand'), t('boş', 'empty'), 'none', t('Ok kılıfı / yan el hasar satırı taşıyabilir.', 'A Quiver or off-hand can carry damage lines.'))
        mult = self.s.at(lead['_part'].get('mult'), lead['level']) if lead['_part'].get('mult') is not None else None
        if lead['_part'].get('mult') is not None:
            add('base', t('Skill\'in hasar çarpanı', 'Damage multiplier of the skill'), f'{round(mult * 100)}%' if mult else '?', 'ok' if mult else 'open')
        add('base', t('Gem seviyesi', 'Gem level'), str(lead['level'] or '?'), 'ok' if lead['level'] else 'open', '' if lead['level'] else t('Skiller sekmesinde yaz.', 'Enter it in the Skills tab.'))
        for key in ('added', 'extra'):
            mine = [r for r in sure if r['layer'] == key]
            add('base', name(key), ', '.join(f'+{pct(r["value"])}{"%" if key == "extra" else ""} {r["to"] or "/".join(r["types"])}' for r in mine[:3]) or '–', 'ok' if mine else 'none')
        turned = self.s.turns(lead, sure)
        add('base', name('convert'), turned or '–', 'ok' if turned else 'none')
        big = max(calc['types'], key=calc['types'].get) if calc.get('types') else (lead['types'] or ['Physical'])[0]
        inc, more = self.s.factor([r for r in rows if r['state'] == 'yes'], big, 1)
        up = [r['value'] for r in sure if r['layer'] == 'more' and r['value'] > 0]
        down = [r['value'] for r in sure if r['layer'] == 'more' and r['value'] < 0]
        add('mult', name('increased') + f' ({big})', f'+{pct(inc)}%', 'ok' if inc >= 50 else 'low' if inc > 0 else 'none')
        add('mult', name('more'), ' × '.join(f'{1 + v / 100:.2f}' for v in up) or '–', 'ok' if up else 'none')
        if down:
            add('mult', t('Less (ceza)', 'Less (penalty)'), ' × '.join(f'{1 + v / 100:.2f}' for v in down), 'low')
        crit = calc.get('crit')
        if crit:
            add('mult', name('crit_chance'), f'{pct(crit["chance"])}%', 'ok' if crit['chance'] >= 30 else 'low')
            add('mult', name('crit_bonus'), f'+{crit["bonus"]}%', 'ok' if crit['bonus'] > 100 else 'low')
        pace = p['pace']
        add('mult', t('Saldırı / kullanma hızı satırları', 'Attack / Cast Speed lines'), f'× {pace["factor"]:.2f}', 'ok' if pace['factor'] > 1.001 else 'low' if pace['factor'] < 0.999 else 'none')
        twice = [(n, x) for n, x, _, _ in c['rows'][lead['second']] if 'Double Damage' in x]
        if twice:
            add('mult', 'Double Damage', self.say(twice[0][1], c), 'open', t('Sayıya katılmadı.', 'Not in the number.'))
        wait = sum(1 for r in rows if r['state'] in ('cond', 'wait') and r['layer'] in ('increased', 'more', 'extra', 'added', 'crit_chance', 'crit_bonus', 'speed'))
        add('mult', t('Koşullu satırlar', 'Conditional lines'), str(wait), 'open' if wait else 'none', t('Sayıya katılmadı; koşul tutunca hasarın artar.', 'Not in the number; your damage is higher while they hold.') if wait else '')
        for x in land['types'] if land else []:
            label = t('Zırh azaltması', 'Armour reduction') if x['type'] == 'Physical' else t(f'{x["type"]} direnci', f'{x["type"]} Resistance')
            add('foe', label, f'{x["res"]}%', 'low' if x['res'] - x['pen'] >= 20 else 'ok', t(f'Bu türün %{x["keep"]} kadarı geçer', f'{x["keep"]}% of this type gets through') + (t(f'; {x["pen"]} Penetration dahil', f'; {x["pen"]} Penetration included') if x['pen'] else ''))
        for key, label in rules.STATES.items():
            by, on = c['debuffs'][0].get(key), key in foe['on']
            if key == 'broken' and 'Physical' not in lead['types'] or key == 'exposure' and not set(ELE) & set(lead['types']):
                continue
            add('foe', label[1 if c['lang'] == 'en' else 0], ', '.join(dict.fromkeys(by)) if by else t('kaynağın yok', 'no source'), 'ok' if on and by else 'open' if by else 'none', t('Sayıya katıldı.', 'In the number.') if on and by else t('Kaynağın var; yukarıdan açarsan sayıya katılır.', 'You have a source; switch it on above to include it.') if by else '')
        return out

    # ---------- harita / tek hedef ayrımı ----------
    def mechanics(self, c):
        """Build'indeki her ilgili satır: haritada ve tek hedefte ne işe yarar, neden."""
        lang, lead, out = c['lang'], c['lead'], {}
        flying = any('projectile' in x['flags'] for x in c['comps'] if x['main'])
        lines = [(n, x, w) for n, x, w, _ in c['rows'][lead['second']]] + [(n, x, 'support') for n, x in self.s.supported(lead)]
        for p in c['picks'] + c['given']:
            roads = linerules.ways(p['s']['text'])
            if roads:                                            # VEYA: bir yolu kapalı diye skill boşa sayılmaz
                out[(p['s']['name'], 'ways')] = self.roads(p['s'], roads, c)
                continue
            lines += [(p['s']['name'], sentence.strip(), 'skill') for x in p['s']['text'] for sentence in re.split(r'(?<=\.)\s+', x)]
        for name, line, where in lines:
            row = rules.scene_of(line)
            if not row or where == 'gear' and re.match(r'Grants Skill', line):
                continue
            key, _, clear, lone, tr, en = row
            if key in ('pierced', 'random', 'chain', 'return', 'fork', 'split', 'pierce', 'count') and (not flying or re.search(r'cannot be modified', line)):
                continue
            r = self.s.verdict(lead, name, line, where if where != 'skill' else 'gear', False, c) if where != 'skill' else None
            if r and r['state'] == 'no' and key not in ('count', 'pierce', 'fork', 'chain', 'split'):
                continue
            if where == 'skill' and key in ('area', 'control', 'curse', 'exposure') and len(line) < 40 or linerules.drawback(line) and key not in ('repeat',):
                continue
            back = linerules.returns(line) if key == 'return' else None
            if back and back[0] > 1:                             # tek düşman en çok bir kez delinir: koşul boss yalnızken tutmaz
                lone, need = rules.NONE, f'{back[0]}-{back[1]}' if back[0] != back[1] else str(back[0])
                tr, en = f'Geri dönmesi için merminin en az {need} kez delmesi gerekir. Tek boss\'ta bu olmaz; yanında yeterince düşman varsa olur.', f'The projectile must Pierce at least {need} times to Return. With a lone boss that does not happen; it can with enough other enemies around.'
            slot = out.setdefault((name, key), {'key': key, 'title': rules.TITLES[key][1 if lang == 'en' else 0], 'from': name, 'where': where, 'line': self.ix.row(line, lang, name), 'clear': clear, 'lone': lone, 'why': en if lang == 'en' else tr, 'more': 0})
            if slot['line'][0] != line:
                slot['more'] += 1
        for x in c['comps']:
            if x['kind'] != 'ailment' and self.s.clear_only(x) and not any(m['from'] == self.s.title(x) for m in out.values()):
                out[(x['id'], 'kill')] = {'key': 'kill', 'title': rules.TITLES['explode'][1 if lang == 'en' else 0], 'from': self.s.title(x), 'where': 'skill', 'line': [self.s.clear_only(x), '', ''] if isinstance(self.s.clear_only(x), str) else [x['skill'], '', ''], 'clear': rules.GOOD, 'lone': rules.NONE,
                                          'why': c['t']('Ölen ya da parçalanan bir düşman ister; tek boss\'ta oluşmaz.', 'It needs an enemy to die or Shatter; it does not happen against a lone boss.'), 'more': 0}
        return sorted(out.values(), key=lambda m: ((rules.NONE, rules.PART, rules.GOOD).index(m['lone']), m['where'] == 'skill'))

    def roads(self, s, roads, c):
        t, en = c['t'], c['lang'] == 'en'
        name = lambda r: ' + '.join(rules.WAYS['rare' if k == 'corpse' and r['rare'] else k][1 if en else 0] for k in r['needs']) + (f' (%{r["pct"]} {r["pool"]})' if r['pct'] and not en else f' ({r["pct"]}% {r["pool"]})' if r['pct'] else '')
        ways = [{'name': name(r), 'random': r['random'], 'lone': 'corpse' not in r['needs'], 'line': self.ix.row(r['line'] or s['text'][0], c['lang'], s['name'])} for r in roads]
        free = [w for w in ways if w['lone']]
        why = t('Yollardan biri yeter: ', 'One of these ways is enough: ') + t(' ya da ', ' or ').join(w['name'] for w in ways) + '. '
        why += t(f'Ceset yoksa bile şu yolla kullanılır: {free[0]["name"]}.', f'Even without a Corpse you can use it this way: {free[0]["name"]}.') if free and len(free) < len(ways) else ''
        if any(w['random'] for w in ways):
            why += t(' Bu yolla gelen mod rastgeledir: hiçbir hasar sayısına katılmadı.', ' What you gain this way is random: it is in none of the damage numbers.')
        return {'key': 'ways', 'title': t('Birden çok kullanma yolu', 'More than one way to use it'), 'from': s['name'], 'where': 'skill', 'line': self.ix.row(s['text'][0], c['lang'], s['name']), 'clear': rules.GOOD, 'lone': rules.PART if free else rules.NONE, 'why': why.strip(), 'more': 0, 'ways': ways}

    def works(self, c, mechs):
        """Bir satırı boss'ta karşılıksız kalan eşyanın öteki satırları: bütün eşya boşa sayılmasın."""
        weak, out = {m['from'] for m in mechs if m['lone'] != rules.GOOD and m['where'] == 'gear'}, {}
        told = {m['line'][0] for m in mechs}
        for name, line, where, _ in c['rows'][c['lead']['second']]:
            if name in weak and line not in told and not rules.scene_of(line) and not linerules.drawback(line) and not line.startswith('Grants Skill'):
                r = self.s.verdict(c['lead'], name, line, where, False, c)
                out.setdefault(name, []).append({'line': self.ix.row(line, c['lang'], name), 'hit': bool(r and r['state'] == 'yes'), 'cond': bool(r and r['state'] in ('cond', 'wait') or linerules.clause(line))})
        return [{'from': k, 'rows': v[:8]} for k, v in out.items()]

    def guards(self, c):
        """Seni koruyan bağışıklık satırları. Koşulu olan koşuluyla yazılır; hiçbiri hücum mekaniği sayılmaz."""
        t, rows = c['t'], {}
        for name, line, _, _ in c['rows'][False]:
            if linerules.target(line) == ('player', 'immune') and line not in rows:
                when = linerules.clause(line)
                rows[line] = {'from': name, 'line': self.ix.row(line, c['lang'], name), 'always': not when, 'text': t('Sana gelen etkiyi engeller; düşmana yaptıklarını değiştirmez.', 'It protects you; it does not change what you do to enemies.') if not when else t(f'Yalnız koşulu tutarken korur ("{when}"); her an açık değil.', f'It protects you only while its condition holds ("{when}"); it is not always on.')}
        return list(rows.values())[:8]

    # ---------- senaryolar ----------
    def scenes(self, c, foe):
        """Konuma ve araya giren düşmana göre ayrı sonuçlar. Repeat hazır bir çarpan değildir: süreyi uzatır, her tekrarın isabeti ayrıca bir koşuldur; bu yüzden aralık verilir."""
        t, lead, out = c['t'], c['lead'], []
        rows = self.s.judged(lead, c)
        asks = {k for r in rows for k in linerules.wanted(r['line']) if r['state'] != 'no'}
        again = [(name, line, int(m.group(1)), 'alone' in linerules.wanted(line)) for name, line in self.repeats(lead, c) for m in [re.search(r'\bRepeat \+?(\d+)(?! time per)', line)] if m]
        r1 = lambda v: None if v is None else round(v, 1)

        def add(title, note, more, times=0, conf='cond'):
            alt = {**c, 'verdicts': {}, '_solved': {}, '_judged': {}, 'assume': {**{k: v for k, v in c['assume'].items() if k not in {b for pair in rules.AGAINST for a in pair if a in more for b in pair}}, **more}}
            p = self.power(lead, alt, foe)
            rate, calc = p['pace']['rate'], p['calc']
            if times and rate and p['pace']['cap'] != 'cooldown':       # her Repeat kullanımı %5 uzatır (oyunun terim açıklaması)
                rate /= 1 + times * rules.REPEAT / 100
            low = p['after'] * rate if p['after'] and rate and not p['hits']['second'] else None
            out.append({'title': title, 'note': note, 'mean': r1(p['mean']), 'after': r1(p['after']), 'rate': rate and round(rate, 2), 'dps': r1(low), 'high': r1(low * (1 + times)) if low and times else None, 'times': times, 'conf': conf if p['after'] else 'open'})
        near = any(alone for *_, alone in again) or 'alone' in asks or 'inside' in asks
        if near:
            add(t('Boss yakınında (Presence içinde, 4 metre)', 'Boss close to you (inside your Presence, 4 metres)'), t('"Presence alanında düşman yok" isteyen satırlar kapalı.', 'Lines that want no enemies in your Presence are off.'), {'inside': 1})
        if near or again:
            total = sum(n for _, _, n, _ in again)
            say = t(f'Atış {total} kez daha tekrarlanır ve kullanım %{total * rules.REPEAT} uzar. En düşük sayı: yalnız ilk atış isabet eder. En yüksek: bütün tekrarlar da isabet eder. Tekrar ek mermi değildir.', f'The shot repeats {total} more times and the use takes {total * rules.REPEAT}% longer. Lowest number: only the first shot lands. Highest: every Repeat lands too. A Repeat is not an additional projectile.') if total else ''
            add(t('Boss uzakta (Presence dışında)', 'Boss further away (outside your Presence)') if near else t('Repeat ile', 'With Repeats'), say, {'alone': 1} if near else {}, total)
        back = next((x for name, line, _, _ in c['rows'][lead['second']] for x in [linerules.returns(line)] if x), None) if 'projectile' in lead['flags'] else None
        if 'pierced' in asks or back and back[1]:
            need = f'{back[0]}-{back[1]}' if back and back[0] != back[1] else str(back[0]) if back else ''
            add(t('Boss yalnız', 'The boss alone'), t('Mermi boss\'tan önce kimseyi delmez: delme bonusları 0.', 'The projectile Pierces nobody before the boss: Pierce bonuses are 0.') + (t(f' Return en az {need} delme ister; tek boss\'ta oluşmaz.', f' Return needs at least {need} Pierces; it does not happen with a lone boss.') if back and back[0] > 1 else ''), {'pierced': 0}, 0, 'about')
            add(t('Boss\'un önünde bir düşman daha var', 'One more enemy in front of the boss'), t('Mermi önce onu deler, sonra boss\'a vurur: delme bonusları bir kez işler.', 'The projectile Pierces that enemy first and then hits the boss: Pierce bonuses apply once.') + (t(' Return\'un ek vuruşu sayılmadı.', ' No extra hit from Return is counted.') if back else ''), {'pierced': 1})
        return out

    # ---------- skill görevleri ----------
    def roles(self, c):
        """Her skill'in boss dövüşündeki görevleri; bir skill'in birden çok görevi olabilir. Her görev oyun metninden ya da veriden bir gerekçe taşır."""
        t, en, out = c['t'], c['lang'] == 'en', []
        eats = {e['to'] for e in c['chains']['edges'] if e['eats']}
        for p in c['picks'] + c['given']:
            s, got = p['s'], {}
            if s['id'] not in c['pieces']:
                continue
            tags, facts = set(self.d.gems[s['gem']]['tags']), s['facts']
            mine = [x for x in c['comps'] if x['source'] == s['id'] and x['hit'] and x['kind'] != 'ailment' and not x['_support']]
            put = lambda key, tr, en_: got.setdefault(key, t(tr, en_))
            main = c['main'] and s['id'] == c['main']['id']
            if mine:
                wide = 'AoE' in tags or any((x['shots'] or 1) > 1 for x in mine) or 'Chaining' in tags
                if main or wide:
                    put('clear', 'Alana ya da birden çok düşmana vurur.' if wide else 'Ana hasar kaynağın.', 'It hits an area or several enemies.' if wide else 'It is your main damage.')
                if any(f['rel'] == 'consumes' and f.get('role') in ('spend', 'required') for f in facts) or 'Payoff' in tags or 'Channelling' in tags and re.search('releas', ' '.join(s['text'])):
                    put('burst', 'Hazırlanan bir durumu ya da kaynağı harcayıp büyük vurur.', 'It spends a prepared state or resource for a big hit.')
                    put('single', 'Hasarını tek vuruşta toplar.', 'It puts its damage into one hit.')
                elif main:
                    put('single', 'Tek hedefte de bununla vuruyorsun; ayrı bir boss skill\'in yok.' if len([x for x in c['picks'] if any(y['source'] == x['s']['id'] and y['hit'] for y in c['comps'])]) < 2 else 'Tek hedefte de sürekli vuruşun.', 'You also use it on single targets; you have no separate boss skill.' if len([x for x in c['picks'] if any(y['source'] == x['s']['id'] and y['hit'] for y in c['comps'])]) < 2 else 'Also your steady hit on single targets.')
            made = {f['event'] for f in facts if f['rel'] == 'produces' and f['conf'] in ('text', 'data')}
            weak = made & {'curse', 'mark', 'exposure', 'armour_break'}
            if weak:
                names = ', '.join(self.ix.name(e, c['lang']) for e in sorted(weak))
                put('debuff', f'Düşmana şunu verir: {names}.', f'It applies {names} to the enemy.')
            for f in facts:
                if f.get('role') == 'generate' and f['event'] in rules.CHARGES:
                    put('source', f'{self.ix.name(f["event"], "tr")} üretir.', f'It generates {self.ix.name(f["event"], "en")}.')
                elif f['rel'] == 'consumes' and f['event'] in rules.CHARGES and f.get('role') == 'bypass':
                    put('spend', f'İstersen {self.ix.name(f["event"], "tr")} harcayıp cooldown\'unu beklemezsin; şart değildir.', f'You can spend {self.ix.name(f["event"], "en")} to skip its cooldown; it is not required.')
                elif f['rel'] == 'consumes' and f['event'] in rules.CHARGES and f.get('role') == 'optional':
                    put('spend', f'{self.ix.name(f["event"], "tr")} varsa ek etki verir; onsuz da çalışır.', f'It gives an extra effect with {self.ix.name(f["event"], "en")}; it also works without it.')
                elif f['rel'] == 'consumes' and f['event'] in rules.CHARGES:
                    put('spend', f'{self.ix.name(f["event"], "tr")} harcar.', f'It spends {self.ix.name(f["event"], "en")}.')
            text = ' '.join(s['text'])
            if not mine and decoderoles.GUARDS.search(text):
                put('guard', 'Hasarı azaltır ya da emer.', 'It reduces or absorbs damage.')
            if 'Travel' in tags or re.search(r'\b[Tt]eleport|\b[Ll]eap\b|\b[Dd]ash\b|replaces your [Dd]odge', text):
                put('move', 'Yer değiştirir.', 'It moves you.')
            if re.search(r'\bEmpower', text) or any(e['from'] == s['id'] and e['event'] not in made for e in c['chains']['edges']):
                put('boost', 'Sonraki vuruşlarını güçlendirir.', 'It empowers your next hits.')
            if s['id'] in eats:
                put('spend', 'Build\'indeki bir durumu tüketir.', 'It consumes a state your build creates.')
            roads = linerules.ways(s['text'])
            if roads:
                why = self.roads(s, roads, c)['why']
                put('luck', why, why) if any(r['random'] for r in roads) else put('boost', why, why)
            out.append({'name': s['name'], 'gem': s['gem'], 'img': s.get('img') or '', 'main': bool(main), 'kinds': self.kinds(s, c, p.get('by') or ''), 'roles': [{'key': k, 'name': rules.ROLES[k][1 if en else 0], 'why': v} for k, v in got.items()]})
        return out

    def kinds(self, s, c, given=''):
        """Skill nasıl kullanılıyor: birden çok tür olabilir; her biri oyunun skill türünden ya da metninden."""
        en, out = c['lang'] == 'en', []
        for key, more in linerules.kinds(self.d.gems[s['gem']], {**s, 'by': given or s.get('by')}, rules.CHARGES):
            tail = f'{more} s' if key == 'cooldown' else more if key == 'secondary' or not more else self.ix.name(more, c['lang'])
            out.append({'key': key, 'name': rules.KINDS[key][1 if en else 0] + (f': {tail}' if tail else '')})
        return out

    # ---------- support ----------
    def supports(self, c, foe, request):
        """Takılı support'ların tek hedefe gerçek katkısı ve yerlerine gelebilecekler. Katkı = support'suz halle karşılaştırma (aynı hesap iki kez)."""
        t, lang, lead = c['t'], c['lang'], c['lead']
        pick = lead['_pick']
        whole, mine = self.power(lead, c, foe), []
        for i in pick['supports']:
            if i not in self.d.gems:
                continue
            gem, lines, state = self.d.gems[i], self.s.texts(i), 'on'
            if i not in pick['s']['supports']:
                state = 'off'
            rows = [r for line in lines for r in [self.s.verdict(lead, gem['name'], line, 'support', False, c)] if r]
            without = {**c, 'verdicts': dict(c['verdicts']), '_solved': {}}
            lighter = {**lead, '_pick': {**pick, 'supports': [x for x in pick['supports'] if x != i]}}
            less = self.power(lighter, without, foe, self.s.judged(lighter, without))
            mine.append({'id': i, 'name': gem['name'], 'img': self.ix.sources['gem:' + i].get('img') or '', 'state': state, **self.compare(less, whole), 'effects': self.effects(lead, gem['name'], lines, rows, c), 'inner': len(gem['effects']) > 1})
        ideas, seen = [], set()
        hits = [x for x in c['comps'] if x['source'] == lead['source'] and x['kind'] != 'ailment']
        have = {r['layer'] for r in self.s.judged(lead, c) if r['state'] == 'yes' and r['where'] != 'skill'}
        for o in self.s.support_ideas(pick, hits, lead, have, c):
            i = o['card']['gem']
            gem, lines = self.d.gems[i], self.s.texts(i)
            got = self.worth(lead, [(gem['name'], line, 'support') for line in lines], c, foe)
            family = re.sub(r' (?:I{1,3}|IV|V)$', '', gem['name'])
            ideas.append({'id': i, 'name': gem['name'], 'img': o['card'].get('img') or '', 'family': family, 'gain': got, 'if': o['if'], 'state': o['state'], 'needs': o['needs'], 'cost': o['cost'], 'line': o['line'],
                          'effects': self.effects(lead, gem['name'], lines, [r for line in lines for r in [self.s.verdict(lead, gem['name'], line, 'support', False, c)] if r], c)})
        ideas.sort(key=lambda x: (x['gain'] is None, -(x['gain'] or {}).get('all', 0), x['state'] != 'yes'))
        best = []
        for x in ideas:                                          # bir gem'in kademelerinden en iyisi
            if x['family'] not in seen and not (x['gain'] and x['gain']['all'] <= 0):
                seen.add(x['family'])
                best.append(x)
        sure, maybe = [x for x in best if x['gain'] and x['state'] == 'yes'][:KEEP_SUPPORTS], [x for x in best if not x['gain'] or x['state'] != 'yes'][:4]
        weak = min((m for m in mine if m['state'] == 'on' and m['all'] is not None and not m['inner']), key=lambda m: m['all'], default=None)
        full = len(pick['supports']) >= 5
        for x in sure + maybe:                                  # en zayıf support'un yerine takılırsa: gerçek ikinci okuma
            x['out'] = weak['id'] if weak and (full or weak['all'] < 0) else ''
            x['outName'] = weak['name'] if x['out'] else ''
            x.pop('family')
            x['swap'] = None
            if x in maybe:                                      # katkısı bilinmeyenin değişim sayısı yalnız çıkanın payını gösterirdi: yazılmaz
                continue
            new = {**lead, '_pick': {**pick, 'supports': [y for y in pick['supports'] if y != x['out']] + [x['id']]}}
            other = {**c, 'verdicts': dict(c['verdicts']), '_solved': {}}
            x['swap'] = self.compare(whole, self.power(new, other, foe, self.s.judged(new, other)))['all']
        sure.sort(key=lambda x: -(x['swap'] if x['swap'] is not None else -99))
        return {'skill': lead['skill'], 'gem': pick['s']['gem'], 'mine': mine, 'sure': [x for x in sure if x['swap'] is None or x['swap'] > 0], 'maybe': maybe, 'full': full}

    @staticmethod
    def compare(a, b):
        """İki halin oranı (%): vuruş, sıklık, düşmandan geçen pay ve hepsi. Bilinmeyen None."""
        rel = lambda x, y: round(100 * (y / x - 1), 1) if x and y else None
        hit, speed = rel(a['mean'], b['mean']), rel(a['pace']['rate'] or a['pace']['factor'], b['pace']['rate'] or b['pace']['factor']) if bool(a['pace']['rate']) == bool(b['pace']['rate']) and a['pace']['held'] == b['pace']['held'] and (a['pace']['rate'] or a['pace']['cool'] == b['pace']['cool']) else None
        foe = rel(a['land'] and a['land']['share'], b['land'] and b['land']['share'])
        whole = None if hit is None or speed is None else round(100 * ((1 + hit / 100) * (1 + speed / 100) * (1 + (foe or 0) / 100) - 1), 1)
        return {'hit': hit, 'speed': speed, 'foe': foe, 'all': whole}

    def effects(self, lead, name, lines, rows, c):
        """Support'un satırları tek hedef açısından: [{line, layer, state, scene, why}]."""
        out = []
        for line in lines:
            r, scene = next((x for x in rows if x['line'] == line), None), rules.scene_of(line)
            if not r and not scene:
                continue
            en = c['lang'] == 'en'
            out.append({'line': self.ix.row(line, c['lang'], name), 'layer': scalerules.LAYERS[r['layer']][1 if en else 0] if r else rules.TITLES[scene[0]][1 if en else 0], 'state': r['state'] if r else 'cond', 'bad': bool(r and r['value'] is not None and r['value'] < 0), 'lone': scene[3] if scene else rules.GOOD if r and r['state'] == 'yes' else rules.PART,
                        'why': (scene[5] if en else scene[4]) if scene else r['why']})
        return out[:5]

    # ---------- skill kombinasyonları ----------
    def combos(self, c, foe, request):
        """Build'inle gerçek bir bağı olan ek skill'ler. Aday: takılı bir parçanın ürettiğini kullanan ya da kullandığını üreten (Index.link). Her aday build'e takılıp yeniden okunur; bağ orada kurulmuyorsa önerilmez."""
        t, lang, pieces, lead = c['t'], c['lang'], c['pieces'], c['lead']
        asked, events = {}, {}
        for sid, p in pieces.items():
            for e, (sure, how) in self.s.makes(sid, p, c).items():
                if e not in ('shatter', 'corpse'):
                    events.setdefault((e, False), []).append((sid, sure))
            for e in self.s.uses(sid):
                events.setdefault((e, True), []).append((sid, True))
        want = {'exposure': bool(set(ELE) & set(lead['types'])), 'curse': True, 'mark': True, 'armour_break': 'Physical' in lead['types']}
        for e, ok in want.items():                              # düşmanı zayıflatan skill'in bağı doğrudan hasarınadır
            if ok and e not in c['debuffs'][0]:
                events.setdefault((e, None), [])
        for (event, making) in events:
            pool = self.s.offer(self.ix.makers(event) if making is not False else self.ix.users(event), c, pieces, event, making is not False, 6) if making is not None else self.weakeners(event, c, pieces, lead)
            for x in pool:
                if x['card']['kind'] == 'skill':
                    asked.setdefault(x['card']['id'], []).append({**x, 'making': making})
        level, found = lead['level'], []
        base = self.power(lead, c, foe)
        room = len(request.get('skills') or []) < 12
        for sid, links in list(asked.items())[:14]:
            s = self.ix.sources[sid]
            raw = self.b.level(level) or None
            if any(x['making'] is None for x in links):          # zayıflatan skill: karakterinin takabileceği en yüksek seviye (Curse, seviyesinin üstündeki düşmana işlemez)
                raw = max((int(k) for k, v in (self.d.gems[s['gem']]['effects'][0].get('info') or {}).items() if int(k) <= 20 and (v.get('levelRequirement') or 0) <= (c['char'].get('level') or 100)), default=raw)
            body = self.body(request, skills=[*(request.get('skills') or []), {'gem': s['gem'], 'level': raw, 'supports': []}])
            b, _ = self.look(body, foe, report=c['report'], only=(sid,))
            row = next((p for p in b['picks'] if p['s']['id'] == sid), None)
            if not row or b['load']['avail'][row['at']]['state'] in ('blocked', 'planned') or any(x['id'] == sid and x['level'] == 'stop' for x in b['chains']['broken']):
                continue
            debuff = any(x['making'] is None for x in links)
            edges = [e for e in b['chains']['edges'] if sid in (e['from'], e['to']) and e['from'] != e['to']]
            if not edges and not debuff:
                continue
            found.append(self.combo(s, row, links, edges, debuff, b, c, foe, base))
        found = [x for x in found if x]
        found.sort(key=lambda x: -x['rank'])
        for x in found:
            x.pop('rank')
        return {'list': [x for x in found if not x['weak']][:KEEP_COMBOS], 'weak': [x for x in found if x['weak']][:KEEP_COMBOS], 'other': self.other_weapon(events, c, pieces), 'room': room}

    def weakeners(self, event, c, pieces, lead):
        """Düşmanın direncini / zırhını düşüren, kendi metninde öyle yazan skill'ler."""
        out, char = [], c['char']
        hands = [w['type'] for w in (c['load']['main'], c['load']['main2']) if w]
        for sid in self.ix.makers(event):
            x = self.ix.sources[sid]
            if x['kind'] != 'skill' or sid in pieces or not x.get('tier') or x.get('who') == 'minion' or char.get('level') and x['level'] > char['level'] or x['weapon'] and not any(discovery.usable(x['weapon'], h) == 'yes' for h in hands):
                continue
            facts = [f for f in x['facts'] if f['event'] == event and f['rel'] == 'produces' and f['conf'] in ('text', 'data')]
            line = next((l for l in x['text'] if decoderoles.RAISES.search(l) and not linerules.drawback(l)), '')
            kinds = {k for k in discovery.DAMAGE if re.search(rf'\b{k}\b', line)}
            if 'Elemental' in line:
                kinds |= set(ELE)
            if not facts or not line or kinds & set(discovery.DAMAGE) and not kinds & set(lead['types']) or re.search('Armour', line) and 'Physical' not in lead['types']:
                continue
            out.append({'card': self.ix.card(sid, c['lang']), 'line': self.ix.row(line, c['lang'], x['name']), 'eats': False, 'event': event})
        return out[:4]

    def combo(self, s, row, links, edges, debuff, b, c, foe, base, plain=False):
        """plain: kullanıcı bu skill'i kendisi ekledi (simülasyon); bağı olmasa da sayıları gösterilir."""
        t, lang, sid = c['t'], c['lang'], s['id']
        mine = [x for x in b['comps'] if x['source'] == sid and x['kind'] != 'ailment' and x['hit'] and not x['_support']]
        parts = [(x, self.power(x, b, foe)) for x in mine]
        own = {p['s']['id'] for p in b['picks'] + b['given']}
        chain, seen = [], set()
        for e in sorted(edges, key=lambda e: (e['to'] != sid, not e['sure'])):
            other = e['from'] if e['to'] == sid else e['to']
            if (e['event'], e['to'] == sid) in seen:
                continue
            seen.add((e['event'], e['to'] == sid))
            kind = rules.kind_of(e['event'], next((f['rel'] for f in self.ix.sources[e['to']]['facts'] if f['event'] == e['event'] and f['rel'] != 'produces'), ''), e['eats'], e['role'])
            chain.append({'key': e['event'], 'kind': kind[1 if lang == 'en' else 0], 'from': b['pieces'][e['from']]['name'], 'event': self.ix.name(e['event'], lang), 'to': b['pieces'][e['to']]['name'], 'sure': e['sure'], 'made': self.say(e['made'], c) if e['made'] else '', 'line': self.ix.row(e['used'], lang, b['pieces'][e['to']]['name']), 'eats': e['eats'], 'skill': other in own, 'spare': e['role'] in linerules.SPARE})
        gives = None
        if debuff:
            event = next(x['event'] for x in links if x['making'] is None)
            kind = rules.kind_of(event, '', False)
            chain.insert(0, {'key': event, 'kind': kind[1 if lang == 'en' else 0], 'from': s['name'], 'event': self.ix.name(event, lang), 'to': c['lead']['skill'], 'sure': True, 'made': '', 'line': next(x['line'] for x in links if x['making'] is None), 'eats': False, 'skill': True, 'spare': False})
            key = {'armour_break': 'broken'}.get(event, event)
            if key in rules.STATES and base['after']:
                lead2 = b['lead']
                on = self.power(lead2, b, {**foe, 'on': [*foe['on'], key]}) if lead2 else None
                if on and on['after']:
                    gives = round(100 * (on['after'] / base['after'] - 1), 1)
        if not plain and (not chain or debuff and gives is not None and gives < 1 and len(chain) < 2):
            return None
        text, tags = ' '.join(s['text']), set(self.d.gems[s['gem']]['tags'])
        needs = []
        if _HOLD.search(text):
            needs.append(t('Perfect Timing: tam doğru anda bırakmalısın; kaçırırsan etkinin bu kısmı oluşmaz.', 'Perfect Timing: you must release at the right moment; if you miss it, this part of the effect does not happen.'))
        if 'Channelling' in tags:
            needs.append(t('Channelling: basılı tutarken yerinde kalırsın; Repeat ve tetikleme bu skill\'e işlemez.', 'Channelling: you commit while holding it; Repeats and Triggers do not apply to it.'))
        for x in chain:
            if x['to'] == s['name'] and x['key'] in rules.BUILDUP:
                needs.append(t(f'{x["event"]} her vuruşta oluşmaz; güçlü düşmanda birikmesi gerekir. Oluşunca kullan.', f'{x["event"]} does not happen on every hit; on strong enemies it has to build up. Use the skill once it is there.'))
            elif x['to'] == s['name'] and not x['sure']:
                needs.append(t(f'{x["event"]} her vuruşta kesin değil; oluşunca kullan.', f'{x["event"]} is not certain on every hit; use the skill once it is there.'))
        for e in conditions.must(self.ix.sources[sid]):
            needs.append(t(f'Kullanmak için {self.any(e, c)} şart.', f'{self.any(e, c)} is required to use it.'))
        if any(x['key'] == 'curse' for x in chain) and debuff:
            needs.append(t('Bir düşmanda aynı anda yalnız bir Curse olur (bir kural değiştirmiyorsa).', 'An enemy can have only one Curse at a time (unless a rule changes that).'))
        top = min((top for name, _, _, top in b['debuffs'][1] if name == s['name']), default=100)
        if top < foe['level']:
            needs.append(t(f'Bu gem seviyesinde {top}. seviyenin üstündeki düşmana işlemez.', f'At this gem level it does not apply to enemies above level {top}.'))
        if s.get('cooldown'):
            needs.append(t(f'Cooldown: {s["cooldown"]:g} saniye.', f'Cooldown: {s["cooldown"]:g} seconds.'))
        price = self.s.price(row, b)
        cost = {'value': price['value'], 'per': price['per'], 'unit': price['unit']} if price and price.get('value') else None
        if s.get('spirit'):
            free = c['char'].get('spirit')
            needs.append(t(f'{s["spirit"]} Spirit ayırır', f'It reserves {s["spirit"]} Spirit') + (t('; Spirit\'in yazılı değil.', '; your Spirit is not entered.') if free is None else '.'))
        avail = b['load']['avail'][row['at']]
        if avail['state'] in ('cond', 'unknown') and avail['why']:
            needs.append(avail['why'][1 if lang == 'en' else 0])
        shown = []
        for x, p in parts:
            rel = round(p['after'] / base['after'], 1) if p['after'] and base['after'] else None
            crit = p['calc'].get('crit')
            shown.append({'name': x['part'] or s['name'], 'after': p['after'] and round(p['after'], 1), 'times': rel, 'second': p['hits']['second'], 'missing': p['missing'][:2], 'hit': round(p['calc']['hit'][1], 1) if p['calc']['hit'] else None, 'crit': crit and crit['hit'], 'mean': p['mean'] and round(p['mean'], 1),
                          'types': x['types'], 'dps': p['dps'] and round(p['dps'], 1), 'shot': p['pace']['shot'] and round(p['pace']['shot'], 2), 'rate': p['pace']['rate'] and round(p['pace']['rate'], 2), 'when': 'Perfect Timing' if 'perfect' in x['marks'] else '', 'instead': ''})
        better, timed = linerules.enhanced(text), [x for x in shown if x['when']]
        for x in timed[1:] if better else []:                    # "Consuming Freeze enhances the explosion": güçlü hali, sade halinin yerine çıkar
            x['when'], x['instead'] = f'Perfect Timing + {better}', timed[0]['name']
        together = t('Parçaların aynı düşmana birlikte isabet edip etmediği oyunun metninde yazmıyor: toplanmadı, her biri ayrı gösterildi.', 'The game text does not say whether these parts hit the same enemy together: they are not added up, each is shown on its own.') if len(shown) > 1 else ''
        spend = any(x['eats'] and x['to'] == s['name'] for x in chain)
        best = max((x['times'] or 0 for x in shown), default=0)
        speed = [x['after'] * (x['rate'] or 1 / x['shot']) for x in shown if x['after'] and (x['rate'] or x['shot'])]       # aynı süreyi ana vuruşa harcasan ne olurdu
        share = max(speed) / base['dps'] if speed and base['dps'] else None
        solid = (gives or 0) >= 3 or best >= 1.5 and (share is None or share >= 1.1) or not shown and (debuff or any(x['from'] == s['name'] and x['skill'] and not x['spare'] for x in chain))
        weak = '' if solid else t(f'Bağı gerçek ama tek hedefte güçlü değil: en büyük vuruşu ana vuruşunun {best:g} katı.', f'The link is real, but it is not strong on a single target: its largest hit is {best:g} times your main hit.') if best and best < 1.5 else \
            t(f'Vuruşu büyük ama hazırlığı uzun: aynı sürede ana skill\'inle vurmaya göre hasarı {share:.1f} katı.', f'Its hit is large but slow: over the same time it deals {share:.1f} times what your main skill would.') if share is not None else t('Tek hedefe katkısı sayıyla gösterilemiyor.', 'Its value on a single target cannot be shown with a number.')
        rank = (gives or 0) / 25 + (2 + min(best, 6) / 2 if spend and mine else 0) + (0.8 if any(x['skill'] for x in chain) else 0) + sum(0.5 for x in chain if x['sure']) - (1.2 if all(x['spare'] for x in chain) else 0) - (0.6 if s.get('spirit') else 0) - 0.3 * len(needs) + (min(share, 5) if share else 0) - (3 if weak else 0) + (0.6 if s['weapon'] else 0)
        if not plain and (s['type'] == 'Minion') or not plain and not mine and not debuff and not any(x['skill'] for x in chain):
            return None
        return {'gem': s['gem'], 'name': s['name'], 'img': s.get('img') or '', 'weapon': s['weapon'] or '', 'links': chain[:4], 'needs': list(dict.fromkeys(needs))[:5], 'cost': cost, 'parts': shown, 'gives': gives, 'level': row.get('level'), 'steps': self.rotation(s, b, foe, gives is not None or debuff), 'weak': weak, 'share': share and round(share, 1), 'together': together, 'burst': max((x for x in shown if x['after']), key=lambda x: x['after'], default=None), 'kinds': self.kinds(s, c), 'cooldown': s.get('cooldown') or 0, 'conf': 'cond' if best and (needs or spend) else 'about' if gives is not None or best else 'open', 'rank': rank}

    def other_weapon(self, events, c, pieces):
        """Elindeki silahla kullanılamayan ama bağı gerçek olanlar: ikinci bir Weapon Set gerektirdiği açıkça yazılır."""
        t, out = c['t'], []
        hands = [w['type'] for w in (c['load']['main'], c['load']['main2']) if w]
        if not hands or c['load']['main2']:
            return out
        for (event, making) in events:
            if making is not False or event in ('chill', 'curse', 'exposure'):
                continue
            for sid in self.ix.users(event):
                x = self.ix.sources[sid]
                if x['kind'] != 'skill' or sid in pieces or not x.get('tier') or not x['weapon'] or x.get('type') != 'Attack' or any(discovery.usable(x['weapon'], h) == 'yes' for h in hands) or c['char'].get('level') and x['level'] > c['char']['level'] or any(o['name'] == x['name'] for o in out):
                    continue
                fact = next((f for f in x['facts'] if f['event'] == event and f['rel'] == 'consumes' and f['conf'] == 'text' and f.get('role') != 'bypass'), None)
                mate = fact and next((i for i in pieces if self.ix.link(i, sid, event)), None)
                if mate:
                    out.append({'gem': x['gem'], 'name': x['name'], 'img': x.get('img') or '', 'event': self.ix.name(event, c['lang']), 'weapon': x['weapon'], 'line': self.ix.row(fact['line'], c['lang'], x['name']), 'from': pieces[mate]['name']})
        return out[:3]

    # ---------- dövüş sırası ----------
    def rotation(self, new, b, foe, debuff):
        """Uygulanabilir sıra: yalnız bu build'in gerçek bağlarından. [{do, name, text}]."""
        t, lang, lead, out = b['t'], b['lang'], b['lead'], []
        edges, main = [e for e in b['chains']['edges'] if e['role'] not in linerules.SPARE], b['main']      # isteğe bağlı kaynak sırayı belirlemez
        live = [p for p in b['picks'] if p['s']['id'] in b['pieces']]
        fed = {e['to'] for e in edges if b['pieces'][e['from']]['kind'] == 'skill' and b['pieces'][e['to']]['kind'] == 'skill'}
        def made(p, *events):
            return next((e for e in events if any(f['event'] == e and f['rel'] == 'produces' and f['conf'] in ('text', 'data') for f in p['s']['facts'])), '')
        for p in live:
            if p['s']['use'] == 'persistent' and (new and p['s']['id'] == new['id'] or any(p['s']['id'] in (e['from'], e['to']) for e in edges)):
                out.append(('ready', p['s']['name'], t('Dövüşten önce açık olsun; bir kez açılır.', 'Have it active before the fight; you switch it on once.')))
        for p in live:
            e = made(p, 'curse', 'exposure', 'mark')
            if e and p['s']['use'] != 'persistent' and p['s'] is not main and p['s']['id'] != (main or {}).get('id') and p['s']['id'] not in fed:
                cool = f' Cooldown {p["s"]["cooldown"]:g} s.' if p['s'].get('cooldown') else ''
                out.append(('weaken', p['s']['name'], t(f'{self.ix.name(e, "tr")} ver; süresi bitince yenile.', f'Apply {self.ix.name(e, "en")}; renew it when it runs out.') + cool))
        for p in live:
            if p['s']['use'] == 'buff' and p['s']['id'] not in fed and not made(p, 'curse', 'mark'):
                out.append(('boost', p['s']['name'], t('Ana vuruşundan önce kullan.', 'Use it before your main hits.') + (f' Cooldown {p["s"]["cooldown"]:g} s.' if p['s'].get('cooldown') else '')))
        pays = [(p, [e for e in edges if e['to'] == p['s']['id'] and b['pieces'][e['from']]['kind'] == 'skill' and e['from'] != p['s']['id']]) for p in live if p['s']['id'] in fed and p['s']['use'] != 'persistent' and (not main or p['s']['id'] != main['id'])]
        waits = list(dict.fromkeys(self.ix.name(e['event'], lang) for _, es in pays for e in es))
        feeds = [(p, e) for p in live for e in edges if main and e['to'] == main['id'] and e['from'] == p['s']['id'] and e['from'] != main['id'] and p['s']['use'] != 'persistent']
        for n, (p, e) in enumerate(feeds):                      # ana skill hazırlanan durumu kullanan taraf: önce hazırlayan
            if p['s']['id'] not in {q['s']['id'] for q, _ in feeds[:n]}:
                out.append(('make', p['s']['name'], t(f'{self.ix.name(e["event"], "tr")} oluşana kadar kullan.', f'Use it until {self.ix.name(e["event"], "en")} is there.')))
        if feeds:
            names = self.any(list(dict.fromkeys(e['event'] for _, e in feeds)), b)
            out.append(('pay', main['name'], t(f'{names} varken kullan', f'Use it while {names} is there') + (t('; Perfect Timing anında bırak.', '; release it with Perfect Timing.') if _HOLD.search(' '.join(main['text'])) else '.')))
        elif main:
            out.append(('hit', main['name'], t(f'Vur; {" ya da ".join(waits)} oluşana kadar sürdür.', f'Keep hitting until {" or ".join(waits)} is there.') if waits else t('Ana vuruşun: araları bununla doldur.', 'Your main hit: fill the time with it.')))
        for p, es in pays:
            names = list(dict.fromkeys(self.ix.name(e['event'], lang) for e in es))
            hold = t(' Perfect Timing anında bırak.', ' Release it with Perfect Timing.') if _HOLD.search(' '.join(p['s']['text'])) else ''
            out.append(('pay', p['s']['name'], t(f'{" ya da ".join(names)} varken kullan.', f'Use it while {" or ".join(names)} is there.') + hold + (t(' Durumu tüketir.', ' It consumes the state.') if any(e['eats'] for e in es) else '') + (f' Cooldown {p["s"]["cooldown"]:g} s.' if p['s'].get('cooldown') else '')))
        if pays and main:
            out.append(('back', main['name'], t('Ana vuruşa dön; durum ya da kaynak yeniden oluşunca tekrarla.', 'Return to your main hit; repeat once the state or resource is back.')))
        if new and not any(n == new['name'] for _, n, _ in out):
            out.append(('use', new['name'], t('Cooldown\'u doldukça kullan.', 'Use it whenever its cooldown is ready.') if new.get('cooldown') else t('Hazır oldukça araya ekle.', 'Add it in whenever you can.')))
        return [{'do': k, 'name': n, 'text': x} for k, n, x in out] if len(out) > 1 else []

    # ---------- pasif ----------
    def ways(self, c, foe):
        """Kalan puana sığan rotalar. Puan başına katkı bu düşmana göredir (vuruş x hız x Penetration). plan = üst üste binmeyen birleşim: ortak düğüm bir kez sayılır."""
        t, lang, lead, nodes, char = c['t'], c['lang'], c['lead'], self.d.tree.get('nodes') or {}, c['char']
        taken = c['report'].get('nodes') or []
        out = {'list': [], 'plan': None, 'left': self.b.left(char, taken), 'cls': char.get('cls') or '', 'none': ''}
        if not out['cls'] or lead['minion']:
            out['none'] = t('Sınıfını seç: yol bedeli sınıfın başlangıcından ölçülür.', 'Choose your class: the cost of a route is measured from its start.') if not out['cls'] else t('Minion\'un hasarı verimizde yok; pasiflerin katkısı ölçülemiyor.', 'The damage of the Minion is not in our data; the value of passives cannot be measured.')
            return out
        read = lambda ids: [(nodes[k]['n'], line, 'tree') for k in dict.fromkeys(ids) if k in nodes for block in self.b.node_lines(k, char) for line in block.split('\n')]
        far = self.b.distance(char['cls'], taken)
        start, limit = {i for i, v in far.items() if v == 0}, 8 if out['left'] is None else min(8, out['left'])
        near = [i for i, v in far.items() if 0 < v <= limit and not nodes[i].get('a') and nodes[i].get('t') not in ('keystone', 'socket')]
        judged = lambda ids: [r for name, line, _ in read(ids) for r in [self.s.verdict(lead, name, line, 'tree', False, c)] if r]
        rough = []
        for i in near:
            got = self.worth(lead, read([i]), c, foe)
            hope = [r for r in judged([i]) if r['state'] == 'cond' and (r['value'] or 0) > 0]
            if got and got['all'] > 0 or hope and nodes[i].get('t') == 'notable':
                rough.append(((got or {}).get('all', 0) / far[i] + (2 if nodes[i].get('t') == 'notable' else 0), i))
        rows = []
        for _, i in sorted(rough, reverse=True)[:12]:
            ways = self.stones.paths(i, c, far, start)
            for way in ways[:2]:
                path = [str(x) for x in way['nodes']]
                if out['left'] is not None and len(path) > out['left']:
                    continue
                got = self.worth(lead, read(path), c, foe)
                if got and got['all'] > 0:
                    rows.append((got['all'] / len(path), i, path, got))
        rows.sort(key=lambda r: -r[0])
        rows = [x for x in rows if not any(set(x[2]) < set(y[2]) and y[0] >= x[0] * 0.85 for y in rows)]      # aynı yolun ilk adımları tek öneridir: verimi düşmeyen en uzak durak
        kept = []
        for each, i, path, got in rows:
            if any(set(path) <= set(k[2]) for k in kept) or any(k[1] == i for k in kept):
                continue
            kept.append((each, i, path, got))
        for each, i, path, got in kept[:KEEP_WAYS]:
            lines = list(dict.fromkeys((name, line) for name, line, _ in read(path)))
            tell = lambda test: [self.ix.row(line, lang, name) for name, line in lines if test(line)][:3]
            hope = [r for r in judged(path) if r['state'] in ('cond', 'wait') and (r['value'] or 0) > 0]
            out['list'].append({'id': i, 'name': nodes[i]['n'], 'nodes': path, 'points': len(path), 'gain': got, 'each': round(each, 1), 'road': [{'name': nodes[k]['n'], 'line': self.ix.row(line, lang, nodes[k]['n'])} for k in path for block in self.b.node_lines(k, char) for line in block.split('\n')[:3]][:12],
                                'cond': [self.ix.row(r['line'], lang, r['from']) for r in hope][:3], 'guard': tell(lambda x: linerules.role(x) == 'guard' and linerules.sway_up(x)), 'loss': tell(lambda x: linerules.drawback(x))})
        if out['left'] is not None and kept:                     # açgözlü birleşim: her adımda, alınmış ortak düğümler bedava sayılarak en verimli rota
            have, budget = [], out['left']
            pool = kept[:8]
            while pool:
                now = self.worth(lead, read(have), c, foe) if have else {'all': 0}
                best = None
                for x in pool:
                    fresh = [k for k in x[2] if k not in have]
                    if fresh and len(fresh) <= budget:
                        got = self.worth(lead, read([*have, *fresh]), c, foe)
                        gain = ((1 + got['all'] / 100) / (1 + now['all'] / 100) - 1) * 100 / len(fresh) if got else 0
                        if gain > 0.3 and (not best or gain > best[0]):
                            best = (gain, x, fresh)
                if not best:
                    break
                have += best[2]
                budget -= len(best[2])
                pool.remove(best[1])
            if have:
                got = self.worth(lead, read(have), c, foe)
                out['plan'] = {'nodes': have, 'points': len(have), 'gain': got, 'names': [nodes[k]['n'] for k in have if nodes[k].get('t') == 'notable'], 'left': out['left'] - len(have)}
        if not out['list']:
            out['none'] = t('Yakınında bu hasara kesin işleyen bir pasif bulunamadı.', 'No passive nearby certainly applies to this damage.') if out['left'] != 0 else t('Pasif puanın kalmadı.', 'You have no passive points left.')
        return out

    # ---------- eşya ----------
    SLOTS = ('main', 'off', 'gloves', 'ring', 'amulet', 'helmet', 'body', 'boots', 'belt')

    def gears(self, c, foe, request):
        """Yuva yuva: Rare eşyada aranacak satır ve bu düşmana katkısı; takılı eşyanın bu hasardaki payı. Unique'ler ayrı istekle (bossgear)."""
        import gearadvisor
        t, lang, lead, out = c['t'], c['lang'], c['lead'], []
        if lead['minion']:
            return out
        arm = c['load']['main2' if lead['second'] else 'main']

        def forged(*more):                                       # silahın kendi satırı: silah o satırla yeniden okunur
            body = self.put(request, 'main2' if lead['second'] else 'main', {'name': arm['name'], 'base': arm['base'], 'type': arm['type'], 'quality': arm['quality'], 'lines': [*arm['lines'], *more]})
            b, _ = self.look(body, foe, chains=False, report=c['report'], only=())
            return self.power(b['lead'], b, foe) if b['lead'] and b['lead']['source'] == lead['source'] else None
        plain = forged() if arm and arm['lines'] and not arm['damage'] and lead['base']['source'] == 'weapon' else None
        worn = {i.get('part') or i['slot']: i for i in self.d.worn(c['load'], lead['second']) if i['slot'] != 'tree'}
        for slot in self.SLOTS:
            hand = c['load']['main2' if lead['second'] else 'main'] if slot == 'main' else c['load']['off2' if lead['second'] else 'off'] if slot == 'off' else None
            key = gearadvisor.TYPE_SLOT.get(hand['type'], '') if hand else 'o_quiver' if slot == 'off' and lead['_weapon'] and lead['_weapon']['type'] == 'Bow' else slot if slot not in ('main', 'off') else ''
            mods, best = (self.gear.slots.get(key) or {}).get('mods') or [], {}
            for m in mods:
                tiers = [x for x in m.get('tiers') or [] if not c['char'].get('level') or x['lvl'] <= c['char']['level']]
                line = tiers[-1]['text'] if tiers else ''
                if not line or m.get('corrupt') or '\n' in line:
                    continue
                local = slot == 'main' and self.gear.is_local(line, 'w_')
                if local:
                    r = scalerules.read(line)
                    if r and r['layer'] in ('increased', 'added', 'speed', 'crit_chance') and lead['base']['source'] == 'weapon':
                        new = forged(line) if plain else None
                        got = self.compare(plain, new)['all'] if new else None
                        old = best.get((0, r['layer'], ''))
                        if not old or got is not None and got > (old[0] or 0):
                            best[(0, r['layer'], '')] = (got, line, t('Silahın kendisini büyütür; sayısı silaha bağlı.', 'It raises the weapon itself; the amount depends on the weapon.'))
                    continue
                r = self.s.verdict(lead, '', line, 'gear', False, c)
                got = self.worth(lead, [('', line, 'gear')], c, foe) if r and r['state'] == 'yes' else None
                if got and got['all'] > 0.4:
                    old = best.get((1, r['layer'], r['sub']))
                    if not old or old[0] < got['all']:
                        best[(1, r['layer'], r['sub'])] = (got['all'], line, '')
            rows = sorted(best.values(), key=lambda x: -(x[0] if x[0] is not None else 999))[:4]
            item = hand if slot in ('main', 'off') else next((v for k, v in worn.items() if k.startswith(slot)), None)
            if rows or item:
                share = None
                if item and slot != 'main':
                    lines = [x for x in item['lines']]
                    judged = self.kept(lead, c)
                    left = [r for r in judged if not (r['from'] == item['name'] and r['line'] in lines and r['where'] == 'gear')]
                    share = self.compare(self.power(lead, c, foe, left), self.power(lead, c, foe, judged))['all']
                out.append({'slot': slot if slot != 'ring' else 'ring1', 'kind': slot, 'limits': [{'name': x['name'], 'max': x['max']} for x in self.b.gate.limits(c, slot if slot != 'ring' else 'ring1', hand['type'] if hand else '') if x['state'] == 'ok'], 'item': item['name'] if item else '', 'share': share, 'rows': [{'line': self.ix.row(x[1], lang), 'gain': x[0], 'note': x[2], 'raw': x[1]} for x in rows]})
        return out

    def uniques(self, request):
        """Bir yuva için şimdi takılabilen Unique'ler: takılıp yeniden okunur. Koşullu satırları haritada / tek hedefte ayrı yazılır; sayıya yalnız kesin işleyenler girer."""
        c, foe = self.look(request, chains=False)
        t, lang, slot, lead = c['t'], c['lang'], str(request.get('slot') or ''), c['lead']
        if slot not in ('main', 'off', 'gloves', 'ring1', 'ring2', 'amulet', 'helmet', 'body', 'boots', 'belt') or not lead:
            return {'slot': slot, 'rows': [], 'skipped': 0}
        got = self.gear.handle({**self.body(request), 'op': 'uniques', 'slot': slot})
        base, out, skipped = self.power(lead, c, foe), [], 0
        hand = request.get('loadout') if isinstance(request.get('loadout'), dict) else {}          # şu an o yuvada takılı olan önerilmez
        held = {x.get('name') for x in [hand.get(slot), *(i for i in hand.get('items') or [] if isinstance(i, dict) and i.get('part') == slot)] if isinstance(x, dict)}
        for state, rows in (('yes', got['rows']), ('unknown', got['unsure'])):
            for u in rows[:24]:
                source = self.ix.sources.get('unique:' + u['name'])
                if not source or u['name'] in held:
                    continue
                notes = []
                for line in source['text']:
                    m = rules.scene_of(line)
                    if m and m[2] != m[3] or m and m[3] == rules.PART:
                        notes.append({'line': self.ix.row(line, lang, u['name']), 'clear': m[2], 'lone': m[3], 'why': m[5] if lang == 'en' else m[4]})
                body = self.put(request, slot, {'name': u['name']})
                b, _ = self.look(body, foe, chains=False, report=c['report'], only=())
                if not b['lead'] or b['lead']['source'] != lead['source'] or any(x['pick']['s']['id'] == lead['source'] for x in b['load']['shut']):
                    skipped += 1
                    continue
                new = self.power(b['lead'], b, foe)
                diff = self.compare(base, new)
                hope = any(r['state'] == 'cond' and r['from'] == u['name'] and (r['value'] or 0) > 0 for r in self.s.judged(b['lead'], b))
                if diff['all'] is None and not hope or (diff['all'] or 0) <= 0 and not hope:
                    skipped += 1
                    continue
                out.append({'name': u['name'], 'base': u.get('base') or '', 'img': u.get('img') or '', 'level': u.get('level'), 'req': u.get('req'), 'wear': state, 'gain': diff, 'assume': any(re.search(r'\(\d', x) for x in source['text']), 'notes': notes[:3], 'cond': hope})
        out.sort(key=lambda x: (x['wear'] != 'yes', -(x['gain']['all'] or 0)))
        return {'slot': slot, 'rows': out[:KEEP_ITEMS], 'skipped': skipped, 'blocked': len(got.get('blocked') or [])}

    @staticmethod
    def put(request, slot, item):
        body = copy.deepcopy(Boss.body(request))
        load = body.setdefault('loadout', {})
        if slot in ('main', 'off', 'main2', 'off2'):
            load[slot] = item
        else:
            load['items'] = [r for r in load.get('items') or [] if isinstance(r, dict) and r.get('part') != slot] + [{**item, 'slot': 'ring' if slot.startswith('ring') else slot, 'part': slot}]
        return body

    # ---------- neden düşük ----------
    def limits(self, c, foe, p, rows, mechs, supports, roles, combos):
        """Hasarı sınırlayanlar, önem sırasıyla. Genel nedenler Hasar Danışmanı'ndan (Scaling.limits) gelir; burada yalnız tek hedefe özgü olanlar eklenir."""
        t, lead, out = c['t'], c['lead'], []
        add = lambda rank, key, title, text, fix='', go='', level='need', act=None: out.append({'rank': rank, 'key': key, 'title': title, 'text': text, 'fix': fix, 'go': go, 'level': level, 'act': act})
        solo = foe['scene'] != 'clear'
        if solo:
            for m in supports['mine']:
                if m['all'] is not None and m['all'] < -2:
                    wide = any(e['lone'] == rules.NONE for e in m['effects'])
                    add(80 - m['all'], 'support', t(f'{m["name"]} tek hedefte hasarını düşürüyor', f'{m["name"]} lowers your single target damage'), t(f'Bu support\'la tek hedefe hasarın %{pct(-m["all"])} daha az.' + (' Haritada daha çok düşman vurdurur, boss\'ta karşılığı yok.' if wide else ''), f'With this support your single target damage is {pct(-m["all"])}% lower.' + (' It reaches more enemies in maps, but gives nothing back on a boss.' if wide else '')),
                        t('Boss için başka bir support ile değiştirmeyi dene.', 'Try replacing it with another support for bosses.'), 'supports', 'stop', {'do': 'unplug', 'gem': supports['gem'], 'out': m['id']})
            land = p['land']
            if land:
                worst = max(land['types'], key=lambda x: x['share'] * (100 - x['keep']))
                lost = round(100 * (1 - land['share']))
                if lost >= 15:
                    phys = worst['type'] == 'Physical'
                    add(40 + lost, 'foe', t(f'Düşmanın koruması vuruşunun %{lost} kadarını kesiyor', f'Enemy defences stop {lost}% of your hit'), t(f'En çok {worst["type"]} tarafında (varsayılan düşman: %{worst["res"]} {"zırh azaltması" if phys else "direnç"}).', f'Mostly on the {worst["type"]} side (assumed enemy: {worst["res"]}% {"armour reduction" if phys else "resistance"}).'),
                        t('Zırh kırma (Armour Break) ya da daha büyük tek vuruş ara.', 'Look for Armour Break or a bigger single hit.') if phys else t('Penetration, Exposure ya da direnç düşüren bir Curse ara.', 'Look for Penetration, Exposure or a Curse that lowers resistance.'), 'combos')
            dead = [m for m in mechs if m['lone'] == rules.NONE and m['where'] != 'skill' and m['key'] != 'count']
            if dead:
                names = ', '.join(dict.fromkeys(f'{m["from"]} ({m["title"]})' for m in dead))
                add(38 + 4 * len(dead), 'map', t('Bazı parçaların yalnız haritada işe yarıyor', 'Some of your pieces only help in maps'), t(f'{names}: yalnız bu satırlar tek düşmanda karşılıksız. Parçanın öteki satırları çalışmaya devam eder.', f'{names}: only these lines do nothing against a single enemy. The other lines of the piece keep working.'), t('Nedenleri "Haritada çalışan, boss\'ta sınırlanan" bölümünde.', 'See the reasons under "Works in maps, limited on bosses".'), 'mechs')
            single = [r for r in roles if not r['main'] and any(x['key'] in ('single', 'burst') for x in r['roles'])]
            if not single and combos['list'] and not any(x['key'] == 'burst' for r in roles if r['main'] for x in r['roles']):
                add(30, 'solo', t('Boss için ayrı bir skill\'in yok', 'You have no separate skill for bosses'), t('Bu tek başına hata değildir; ana skill\'in boss\'a da vurur. Ama build\'inin zaten ürettiği bir durumu kullanan ikinci bir skill, dövüşün büyük vuruşu olabilir.', 'That is not a mistake by itself; your main skill also hits bosses. But a second skill that uses a state your build already creates can be the big hit of the fight.'), t('Boss skill kombinasyonlarına bak.', 'See the boss skill combinations.'), 'combos', 'info')
            if p['pace']['factor'] < 0.9:
                add(36, 'slow', t('Ceza satırları seni yavaşlatıyor', 'Penalty lines slow you down'), t(f'Hız satırlarının toplamı × {p["pace"]["factor"]:.2f}.', f'Your speed lines multiply to × {p["pace"]["factor"]:.2f}.'), '', 'supports', 'info')
        shown = [self.s.show(x, c) for x in sorted(c['comps'], key=lambda x: (not x['main'], bool(x['_support']), x['kind'] == 'ailment'))]
        seen = {x['key'] for x in out}
        for n, x in enumerate(self.s.limits(c, shown, c['chains'])):
            if x['key'] not in seen and not (solo and x['key'] == 'enemy'):          # genel "direnci bilmiyoruz" satırı: burada düşman profili var
                add(70 - 6 * n if x.get('level') != 'info' else 25 - n, x['key'], x['title'], x['text'], x.get('fix') or '', x.get('go') or '', x.get('level') or 'need')
        out.sort(key=lambda x: -x['rank'])
        return [{k: v for k, v in x.items() if k != 'rank'} for x in out[:8]]

    # ---------- önce ne yapmalı ----------
    def first(self, c, foe, supports, combos, ways, power):
        """Ucuz ve etkili olan önde: support değişimi (bedava denecek kadar ucuz) -> skill eklemek -> puan harcamak. Sayısı olmayan öneri sayısı olandan sonra gelir."""
        t, out = c['t'], []
        bare, speed = t('Uygun bir silah', 'A suitable weapon'), t('Silahın saldırı hızı', 'The attack speed of the weapon')
        arms = (bare, speed, t('Silahın hasar sayıları', 'The damage numbers of the weapon'))
        for m in power['missing']:
            if not power['mean'] and not (m == speed and bare in power['missing']):          # silah yoksa hızı ayrıca sorulmaz
                out.append({'kind': 'fill', 'rank': 1000, 'title': m, 'text': t('Bu yazılmadan hasar hesaplanamaz.', 'Damage cannot be calculated without it.'), 'gain': None, 'act': None, 'go': 'gear' if m in arms else 'skills'})
        if foe['scene'] == 'clear':
            return out[:3]
        if supports['sure']:
            x = next((y for y in supports['sure'] if not y['cost']), supports['sure'][0])          # bedeli olmayan önce
            text = t(f'{x["outName"]} yerine {x["name"]} tak.', f'Replace {x["outName"]} with {x["name"]}.') if x['out'] else t(f'Boş support yuvasına {x["name"]} tak.', f'Put {x["name"]} into an open support socket.')
            out.append({'kind': 'support', 'rank': 300 + (x['swap'] or 0), 'title': text, 'text': self.say(x['line'][0], c), 'gain': x['swap'], 'act': {'do': 'support', 'gem': supports['gem'], 'in': x['id'], 'out': x['out']}})
        if combos['list'] and combos['room']:
            x = next((y for y in combos['list'] if y['gives']), combos['list'][0])
            out.append({'kind': 'skill', 'rank': 200 + (x['gives'] or 0), 'title': t(f'{x["name"]} ekle.', f'Add {x["name"]}.'), 'text': ' · '.join(dict.fromkeys(f'{y["from"]} → {y["event"]} → {y["to"]}' for y in x['links'][:2])), 'gain': x['gives'], 'cond': x['gives'] is not None, 'act': {'do': 'skill', 'gem': x['gem'], 'level': x['level']}})
        plan = ways['plan'] or (ways['list'][0] if ways['list'] else None)
        if plan and (ways['left'] is None or ways['left']):
            out.append({'kind': 'passive', 'rank': 150 + plan['gain']['all'], 'title': t(f'{plan["points"]} pasif puanı hasara yatır.', f'Spend {plan["points"]} passive points on damage.'), 'text': ', '.join(plan.get('names') or [plan.get('name', '')]), 'gain': plan['gain']['all'], 'act': {'do': 'nodes', 'nodes': plan['nodes']}})
        out.sort(key=lambda x: -x['rank'])
        return [{k: v for k, v in x.items() if k != 'rank'} for x in out[:5]]

    # ---------- deneme ----------
    def trial(self, request):
        """{before, after, scene, foe}: Hasar Danışmanı'nın denemesi + bu düşmana karşı sayılar ve haritada / tek hedefte kaybedilen, kazanılan satırlar."""
        en_ = request.get('lang') == 'en'
        foe0 = self.foe({'scene': request.get('scene'), 'foe': request.get('foe')}, {'t': None, 'lang': 'en' if en_ else 'tr', 'char': {}})
        out = self.s.trial({**request, **{k: {**request[k], '_held': self.held(foe0)} for k in ('before', 'after') if isinstance(request.get(k), dict)}})
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        bodies = [{**(request.get(k) if isinstance(request.get(k), dict) else {}), 'lang': lang} for k in ('before', 'after')]
        a = self.s.look(self.body(bodies[0]))
        bodies[1] = self.s.same_main(bodies[0], bodies[1], a)
        sides = [self.look({**b, 'scene': request.get('scene'), 'foe': request.get('foe'), **more}) for b, more in zip(bodies, ({}, {'brief': True}))]
        (a, fa), (b, _) = sides
        fb = {**fa}
        t, x, y = a['t'], a['lead'], b['lead']
        rows = {'before': None, 'after': None, 'ratio': None, 'states': []}
        if x and y and x['source'] == y['source'] and not out['invalid']:
            p, q = self.power(x, a, fa), self.power(y, b, fb)
            r = lambda v: None if v is None else round(v, 1)
            cut = lambda z: {'hit': r(z['calc']['hit'][1]) if z['calc']['hit'] else None, 'crit': z['calc']['crit'] and z['calc']['crit']['hit'], 'mean': r(z['mean']), 'after': r(z['after']), 'rate': z['pace']['rate'] and round(z['pace']['rate'], 2), 'dps': r(z['dps']), 'missing': list(dict.fromkeys(z['missing']))}
            rows.update(name=self.s.title(y), before=cut(p), after=cut(q), ratio=self.compare(p, q))
            for key in rules.STATES:                             # yeni gelen zayıflatma: açık sayılırsa ne olur, ayrıca yazılır
                if key in b['debuffs'][0] and key not in a['debuffs'][0] and q['after']:
                    more = self.power(y, b, {**fb, 'on': [*fb['on'], key]})
                    rows['states'].append({'name': rules.STATES[key][1 if lang == 'en' else 0], 'by': b['debuffs'][0][key][0], 'gain': round(100 * (more['after'] / q['after'] - 1), 1)})
        had, added = {p['s']['id'] for p in a['picks'] + a['given']}, []          # eklenen skill kendi başına okunur: ana skill'in sayısı değişmese de ne getirdiği görülür
        for p in b['picks'] + b['given']:
            if p['s']['id'] in had or p['s']['id'] not in b['pieces'] or not x or not y or out['invalid']:
                continue
            edges = [e for e in b['chains']['edges'] if p['s']['id'] in (e['from'], e['to']) and e['from'] != e['to']]
            card = self.combo(p['s'], p, [], edges, False, b, a, fa, self.power(x, a, fa), True)
            card.pop('rank')
            added.append({**card, 'roles': next((r['roles'] for r in self.roles(b) if r['name'] == p['s']['name']), [])})
        old, new = (self.mechanics(z) if z['lead'] else [] for z in (a, b))
        key = lambda m: (m['from'], m['key'])
        slim = lambda ms, other: [{k: m[k] for k in ('title', 'from', 'line', 'clear', 'lone', 'why')} for m in ms if key(m) not in {key(z) for z in other}][:5]
        reqs = [f'{g["item"]}: {g.get("say") or ""}' for g in out['gates'] if isinstance(g, dict) and g.get('item')]
        out['foe'] = {'name': fa['name'], 'scene': fa['scene'], 'added': added[:4], **rows, 'lost': slim(old, new), 'gained': slim(new, old), 'reqs': reqs}
        return out
