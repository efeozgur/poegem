"""Deneme Alanı (/deneme, POST /api/bench): `labskills` = denenebilen skill'ler, `lab` = seçilen skill'in yalın hâli ve denenecek kartlar,
`labtry` = tek bir kart eklenince ne değişir ve neden.
Kendi hasar kuralı yoktur: sayılar scaling.py / boss.py'den, açıklamalar oyunun kendi metninden ve scalerules.LAYERS'tan gelir.
Sonuç kuklaya vurulan hasardır: direnç, zırh, eşyaların kalanı ve ağaçtaki yolun kendisi yoktur."""
import functools
import re

import scalerules
from bench import nested
from simple import SKILL_AT, SUPPORT_AT

OPS = ('labskills', 'lab', 'labtry')
ROOM = 5                                # bir skill'in en çok support soketi
MOST = 14                               # aynı anda duran kart
NUMBER = scalerules.HIT_LAYERS + ('speed', 'dot')

# Silah kartları: (anahtar, Türkçe ad, İngilizce ad, satır). {a}-{b}: silahın kendi hasarına göre dolan sayılar.
ATTACK = (('sharp', 'Daha sert vuran silah', 'A harder hitting weapon', '80% increased Physical Damage'),
          ('fast', 'Daha hızlı silah', 'A faster weapon', '20% increased Attack Speed'),
          ('fire', 'Fire hasarı ekleyen silah', 'A weapon with added Fire', 'Adds {a} to {b} Fire Damage'),
          ('crit', 'Kritik şansı yüksek silah', 'A weapon with more Critical Hit Chance', '+4% to Critical Hit Chance'),
          ('bonus', 'Kritiği sert vuran silah', 'A weapon with a harder Critical Hit', '+30% to Critical Damage Bonus'),
          ('mana', 'Mana veren silah', 'A weapon that gives Mana', 'Gain 20 Mana per enemy killed'))
SPELL = (('sharp', 'Büyüyü büyüten silah', 'A weapon for stronger Spells', '80% increased Spell Damage'),
         ('fast', 'Hızlı büyü yaptıran silah', 'A weapon for faster Spells', '20% increased Cast Speed'),
         ('level', 'Gem seviyesi veren silah', 'A weapon that raises gem level', '+2 to Level of all Spell Skills'),
         ('crit', 'Kritik şansı yüksek silah', 'A weapon with more Critical Hit Chance', '60% increased Critical Hit Chance for Spells'),
         ('bonus', 'Kritiği sert vuran silah', 'A weapon with a harder Critical Hit', '40% increased Critical Spell Damage Bonus'),
         ('mana', 'Mana veren silah', 'A weapon that gives Mana', 'Gain 20 Mana per enemy killed'))

# Sayı büyüyünce söylenen neden, günlük dille (scalerules.LAYERS'ın kısası). Azalınca ve öteki katmanlarda LAYERS'ın kendi metni kalır.
PLAIN = {
    'level': ('Gem\'in seviyesi arttıkça skill\'in kendi hasarı büyür. Mana bedeli de artar.', 'The higher the gem level, the more damage the skill itself deals. It costs more Mana too.'),
    'added': ('Hasarına düz bir sayı eklendi. Skill bunu da kendi yüzdesiyle çarpar.', 'A flat number was added to your damage. The skill multiplies it as well.'),
    'extra': ('Hasarının bir kısmı üstüne ekstra olarak eklendi, eskisinden bir şey eksilmedi.', 'Part of your damage was added on top as extra; nothing was taken from the original.'),
    'increased': ('"Artırılmış" (increased) satırların hepsi önce toplanır, sonra bir kez çarpılır. Üst üste koydukça her yenisi daha az katar.', 'All "increased" lines are added up first and multiply once. The more you stack, the less each new one gives.'),
    'more': ('"Daha fazla" (more) tek başına çarpar, ötekilerle toplanmaz. O yüzden üst üste koydukça değeri düşmez.', '"More" multiplies on its own and is not added to the others, so it does not lose value as you stack.'),
    'crit_chance': ('Daha sık kritik vuruyorsun. Kritiğin çok sert vurmuyorsa bu tek başına az katar.', 'You land Critical Hits more often. If they do not hit very hard, this alone gives little.'),
    'crit_bonus': ('Kritiklerin daha sert vuruyor. Seyrek kritik vuruyorsan bunu az hissedersin.', 'Your Critical Hits hit harder. If you rarely crit, you will barely feel it.'),
    'speed': ('Vuruşun aynı, ama daha sık vuruyorsun. Mana\'n da daha çabuk harcanır.', 'The hit is the same, but you hit more often. You also spend Mana faster.'),
    'dot': ('Düşmana zamanla verdiğin hasar büyüdü.', 'The damage you deal over time grew.'),
}


class Lab:
    def __init__(self, simple, levels):
        self.s, self.b, self.boss, self.gems, self.levels = simple, simple.b, simple.boss, simple.gems, levels
        self.notables = {k: n for k, n in self.b.d.tree['nodes'].items() if n['t'] == 'notable' and not n.get('a') and not n.get('req') and n['s']}
        self.measure = functools.lru_cache(maxsize=600)(self._measure)

    def handle(self, request):
        return {'labskills': self.skills, 'lab': self.open, 'labtry': self.attempt}[request['op']](request)

    @staticmethod
    def fits(gem):
        return bool(gem) and not gem['support'] and gem['type'] in ('Attack', 'Spell') and 'Minion' not in gem['tags']

    def skills(self, request):
        rows = self.s.stage(request)['skills']
        return {'skills': [{k: x[k] for k in ('id', 'name', 'img', 'video', 'spare', 'poster', 'text', 'level')} for x in rows if self.fits(self.gems[x['id']])]}

    # ---------- istek ----------
    def read(self, request):
        """(gem, karakter seviyesi, gem seviyesi) ya da None."""
        gem = self.gems.get(request.get('id')) if isinstance(request.get('id'), str) else None
        if not self.fits(gem):
            return None
        level = request.get('level')
        level = max(min(level, 100) if isinstance(level, int) and not isinstance(level, bool) else 1, SKILL_AT[gem['tier']])
        source = self.b.ix.sources.get('gem:' + gem['id'])
        return gem, level, (self.levels.gem_level(source, level) if source else None) or 1

    def held(self, gem, level):
        return self.s.weapon(gem, level, lambda tr, en: tr)['base']

    def line(self, gem, level, key):
        """Silah kartının satırı; eklenen hasar tabanın ortalamasının yaklaşık yarısıdır."""
        row = next((r for r in (ATTACK if gem['type'] == 'Attack' else SPELL) if r[0] == key), None)
        if not row:
            return None
        values = (self.b.d.item({'base': self.held(gem, level) or ''}) or {}).get('values') or {}
        middle = ((values.get('PhysicalMin') or 0) + (values.get('PhysicalMax') or 0)) / 2
        return row[3].format(a=max(1, round(middle * .35)), b=max(2, round(middle * .65)))

    def sound(self, gem, level, keys):
        """Bilinen, bu skill'e uyan kartlar: en çok ROOM support, aileden bir tane."""
        out, families, sockets = [], set(), 0
        for key in dict.fromkeys(k for k in keys if isinstance(k, str)):
            kind, _, i = key.partition(':')
            if kind == 's' and i in gem['supports'] and i in self.gems:
                family = set(self.gems[i].get('family') or [i])
                if sockets < ROOM and not families & family:
                    sockets += 1
                    families |= family
                    out.append(key)
            elif kind == 'w' and self.line(gem, level, i) or kind == 'n' and i in self.notables:
                out.append(key)
        return tuple(out[:MOST])

    # ---------- kartlar ----------
    def card(self, gem, level, key, en):
        kind, _, i = key.partition(':')
        say = lambda line: line if en else self.b.ix.row(line, 'tr')[1] or line
        if kind == 's':
            s = self.gems[i]
            source = self.b.ix.sources.get('gem:' + i)
            text = [x for x in (source['text'] if source else []) if not x.startswith('Supports ')] or [self.s.text(s, True)]
            return {'key': key, 'kind': 's', 'name': s['name'], 'img': s.get('icon'), 'family': s.get('family') or [i], 'lines': [say(x) for x in text[:4]]}
        if kind == 'w':
            row = next(r for r in (ATTACK if gem['type'] == 'Attack' else SPELL) if r[0] == i)
            return {'key': key, 'kind': 'w', 'name': row[2 if en else 1], 'img': self.s.art.get(self.held(gem, level)), 'lines': [say(self.line(gem, level, i))]}
        n = self.notables[i]
        return {'key': key, 'kind': 'n', 'name': n['n'], 'img': None, 'lines': [say(x) for x in n['s'][:4]]}

    def supports(self, gem, level):
        """Oyunun önerdikleri (seviyede açık en üst kademesi), sonra ötekiler. Aileden bir tane."""
        out, taken = [], set()
        for i in dict.fromkeys([*(gem.get('recommended') or []), *gem['supports']]):
            s = self.gems.get(i)
            if not s or s.get('once') or s['tier'] >= len(SUPPORT_AT) or SUPPORT_AT[s['tier']] > level or set(s.get('family') or [i]) & taken:
                continue
            s = self.s.rank(gem, s, level)
            taken |= set(s.get('family') or [s['id']])
            out.append(s['id'])
        return out

    def nodes(self, gem):
        """Skill'in satırlarına en çok dokunan notable'lar ve arada hiç dokunmayan birkaçı: hangi düğümün boşa gittiği de öğrenilsin."""
        own = {'Strength', 'Dexterity', 'Intelligence'}
        score = {k: sum(p[1] for line in n['s'] if (p := self.s.pull(line, gem, own)) and p[0] == 'hit') for k, n in self.notables.items()}
        good = sorted((k for k in score if score[k]), key=lambda k: (-score[k], k))
        idle = sorted(k for k, n in self.notables.items() if not score[k] and re.match(r'^\d+% increased (?:[A-Z][a-z]+ )?Damage(?: with [A-Z][a-z]+)?$', n['s'][0]))       # başka türün ya da silahın hasarı
        idle = idle[::max(1, len(idle) // 3)]
        return good[:9], idle[:3]

    def open(self, request):
        got = self.read(request)
        if not got:
            return None
        gem, level, rank = got
        en = request.get('lang') == 'en'
        supports, (good, idle) = self.supports(gem, level), self.nodes(gem)
        arms = [r[0] for r in (ATTACK if gem['type'] == 'Attack' else SPELL)]
        cards = lambda kind, ids: [self.card(gem, level, f'{kind}:{i}', en) for i in ids]
        mix = [*good[:3], *idle[:1], *good[3:6], *idle[1:2], *good[6:], *idle[2:]]
        base = self.held(gem, level)
        return {'id': gem['id'], 'level': level, 'rank': rank, 'weapon': {'name': base, 'img': self.s.art.get(base)}, 'now': self.measure(gem['id'], level, rank, (), en)[0],
                'first': len([i for i in supports if i in (gem.get('recommended') or [])]) or min(6, len(supports)), 'cards': {'s': cards('s', supports), 'w': cards('w', arms), 'n': cards('n', mix)}}

    # ---------- ölçüm ----------
    def _measure(self, gid, level, rank, keys, en):
        """(sayılar, ana parçanın okunan satırları). unit: 'dps' saniyelik hasar bilinir, 'hit' yalnız tek vuruş bilinir."""
        gem = self.gems[gid]
        of = lambda kind: [k.partition(':')[2] for k in keys if k.startswith(kind + ':')]
        arms = of('w')
        rank += 2 * ('level' in arms)                           # "+2 to Level of all Spell Skills": gem'in iki seviye üstü
        lines = [self.line(gem, level, i) for i in arms if i != 'level'] or ['-']           # boş liste "tabanın kendi satırları" demektir
        base = self.held(gem, level)
        body = {'lang': 'en' if en else 'tr', 'char': {'level': level}, 'nodes': of('n'), 'style': '', 'skills': [{'gem': gid, 'role': 'main', 'level': rank, 'supports': of('s')}],
                'loadout': {'main': {'name': '', 'base': base, 'lines': lines} if base else None, 'items': []}}
        c, foe = self.boss.look(nested(body), chains=False)
        lead = c['lead']
        if not lead:
            return {'unit': None}, []
        rows = self.boss.s.judged(lead, c)
        p = self.boss.power(lead, c, foe)
        mean, rate, crit = p['mean'], p['pace']['rate'], p['calc'].get('crit')
        if not mean:
            return {'unit': None, 'held': p['pace']['held']}, rows
        steady = lead['dot'] and not lead['hit']                 # zamanla hasar zaten saniyeliktir
        known = steady or rate and not p['hits']['second']
        cost = self.boss.s.price(lead['_pick'], c) or {}
        return {'unit': 'dps' if known else 'hit', 'dps': round(mean if steady else mean * rate, 2) if known else None, 'hit': round(mean, 2), 'steady': bool(steady), 'rate': round(rate, 3) if rate and not steady else None,
                'speed': round(p['pace']['factor'], 4), 'crit': round(crit['chance'], 1) if crit else None, 'held': p['pace']['held'], 'cost': cost.get('value'), 'pool': cost.get('unit'), 'types': p['calc'].get('types') or {}}, rows

    def attempt(self, request):
        got = self.read(request)
        if not got or not isinstance(request.get('kept'), list):
            return None
        gem, level, rank = got
        en = request.get('lang') == 'en'
        kept = self.sound(gem, level, request['kept'])
        both = self.sound(gem, level, [*kept, request.get('add')])
        if len(both) == len(kept):
            return None
        a, old = self.measure(gem['id'], level, rank, kept, en)
        b, new = self.measure(gem['id'], level, rank, both, en)
        return {'before': a, 'after': b, 'kept': list(both), **self.why(gem, both[-1], a, b, old, new, en)}

    def why(self, gem, key, a, b, old, new, en):
        """gain (yüzde ya da None), says = ne değişti (sayılarla), because = neden (kuralın kendi açıklaması)."""
        t = lambda tr, e: e if en else tr
        num = lambda v: f'{v:,.0f}'.replace(',', ' ') if v >= 100 else f'{v:.1f}'.rstrip('0').rstrip('.') if v >= 10 else f'{v:.2f}'.rstrip('0').rstrip('.')
        show = lambda v: num(v) if en else num(v).replace('.', ',')
        ask = b.get('held') if b.get('held') != a.get('held') else ''
        ask = ask and t('Bir şartı var: ', 'It comes with a condition: ') + (ask if en else self.b.ix.row(ask, 'tr')[1] or ask).rstrip('.') + '.'
        if not a.get('unit') or not b.get('unit') or a['unit'] != b['unit']:
            return {'gain': None, 'verdict': 'open', 'says': [], 'because': t('Bunun etkisini hesaplayamıyoruz. Sayı uydurmaktansa boş bırakıyoruz.', 'We cannot calculate this one. We would rather leave it blank than make up a number.'), 'ask': ask}
        unit = a['unit']
        x, y = a[unit], b[unit]
        gain, says = 100 * (y / x - 1), []
        moved = lambda p, q: p and q and abs(q / p - 1) > .002
        if moved(a['hit'], b['hit']):
            says.append(t(f'Saniyede verdiği hasar {show(a["hit"])} → {show(b["hit"])}.', f'Damage per second {show(a["hit"])} → {show(b["hit"])}.') if a['steady'] else t(f'Ortalama vuruşun {show(a["hit"])} → {show(b["hit"])}.', f'Your average hit {show(a["hit"])} → {show(b["hit"])}.'))
        if moved(a['rate'], b['rate']):
            says.append(t(f'Saniyedeki kullanım {show(a["rate"])} → {show(b["rate"])}.', f'Uses per second {show(a["rate"])} → {show(b["rate"])}.'))
        elif unit == 'hit' and moved(a['speed'], b['speed']):
            says.append(t(f'Hızın %{show(abs(100 * (b["speed"] / a["speed"] - 1)))} {"arttı" if b["speed"] > a["speed"] else "azaldı"}.', f'Your speed went {"up" if b["speed"] > a["speed"] else "down"} by {show(abs(100 * (b["speed"] / a["speed"] - 1)))}%.'))
        if a.get('cost') and b.get('cost') and a['cost'] != b['cost'] and a['pool'] == b['pool']:
            says.append(t(f'Bir kullanım {show(a["cost"])} yerine {show(b["cost"])} {b["pool"]} istiyor.', f'One use costs {show(b["cost"])} {b["pool"]} instead of {show(a["cost"])}.'))
        if ask:
            says.append(ask)
        seen = {(r['line'], r['from'], r['layer']) for r in old}
        fresh = [r for r in new if (r['line'], r['from'], r['layer']) not in seen]
        name = gem['name']
        live = [r for r in fresh if r['state'] == 'yes' and r['layer'] in NUMBER]
        if abs(gain) >= .05 or unit == 'hit' and moved(a['speed'], b['speed']):
            lead = max(live, key=lambda r: abs(r['value'] or 0), default=None)
            layer = lead['layer'] if lead else 'level' if key == 'w:level' else 'base'
            info = scalerules.LAYERS[layer]
            because = PLAIN[layer][1 if en else 0] if gain >= .05 and layer in PLAIN else info[3 if en else 2]
            if gain <= -.05 and key.startswith('s:'):
                because += t(' Kart ayrıca başka bir hasar veriyorsa (patlama ya da zehir gibi) o burada sayılmaz.', ' If the card also deals another kind of damage (an explosion or a poison), that is not counted here.')
            return {'gain': round(gain, 1), 'verdict': 'up' if gain >= .05 else 'down' if gain <= -.05 else 'other', 'says': says, 'term': info[1 if en else 0], 'because': because}
        held = next((r for r in fresh if r['state'] in ('cond', 'wait') and r['layer'] in NUMBER + ('enemy',) and r['layer'] != 'level'), None)
        if held:
            return {'gain': 0, 'verdict': 'cond', 'says': says, 'because': t('Şu an sayı değişmedi: bu, bir koşula bağlı. Koşulu sağlamazsan hasarına bir şey katmaz.', 'No change right now: this one waits for a condition. If you do not meet it, it adds nothing to your damage.')}
        off = next((r for r in fresh if r['state'] == 'no' and r['layer'] in NUMBER), None)
        if off:
            return {'gain': 0, 'verdict': 'no', 'says': says, 'because': t(f'{name} bundan yararlanmıyor. ', f'{name} gets nothing from this. ') + (off['why'] or '')}
        murky = next((r for r in fresh if r['state'] not in ('yes', 'no') or (r['value'] is None or r['layer'] == 'level') and r['layer'] in NUMBER), None)
        if murky:
            return {'gain': None, 'verdict': 'open', 'says': says, 'because': t('Bunun hasara etkisini kesin hesaplayamıyoruz.', 'We cannot calculate its effect on damage for certain.')}
        side = next((r for r in fresh if r['layer'] in scalerules.LAYERS), None)
        if side:
            info = scalerules.LAYERS[side['layer']]
            more = {'enemy': t(' Buradaki kuklanın direnci ve zırhı yok, o yüzden sayı değişmedi.', ' The dummy here has no resistance or armour, so the number did not change.'),
                    'speed': t(' Bu skill\'de burada yalnız tek vuruşu ölçebiliyoruz, o yüzden sayı aynı kaldı.', ' For this skill we can only measure a single hit here, so the number stayed the same.') if unit == 'hit' else ''}.get(side['layer'], '')
            return {'gain': 0, 'verdict': 'other', 'says': says, 'term': info[1 if en else 0], 'because': info[3 if en else 2] + more}
        return {'gain': 0, 'verdict': 'other', 'says': says, 'because': t('Vuruşunu büyütmüyor, başka bir işe yarıyor. Ne yaptığı aşağıda yazıyor; ayrıca bir hasar veriyorsa o burada sayılmaz.', 'It does not make your hit bigger; it does something else. The text below says what; if it deals damage of its own, that is not counted here.')}
