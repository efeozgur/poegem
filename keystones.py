"""Keystone Danışmanı: bir Keystone build'de neyi değiştirir, bedeli ne, neyi ister; eklemeden önce build'in önce/sonra farkı.

Ayrı bir motor DEĞİLDİR. Satırları linerules, yasakları Discovery.laws/outlawed, hasar türünü Discovery.damage, build'in mekaniklerini Decoder.snapshot, eşya satırlarının değerini
Advisor.judge okur; burada yalnız o cevaplar bir Keystone için birleştirilir. Satırların anlamı keyrules.RULES'tadır; keystone, eşya ya da skill adı yazılmaz.
Kullanıcının build'i hiç değişmez: her deneme isteğin kopyasına yapılır. Planlanan (request.stones) Keystone'lar hesaba girmez. DPS, EHP, puan yüzdesi verilmez.

Uyum (FITS): direct önemli koşullar karşılanıyor ve build'in temeli duruyor · cond yararlı olabilir ama bir şart eksik, doğrulanamıyor ya da etkisi genel · turn büyük değişiklik ister · clash build'in dayandığı bir şeyi durdurur · open karar için gereken veri yok.
Mekanik ilişki tek başına yetmez: assess() önce ilişkiyi, sonra weigh() ile yeterliliği (rests), kayıpları, Ascendancy'yi ve seçilen hedefi tartar. Bilinmeyen hiçbir şey karşılanmış sayılmaz.
"""
import re
from collections import deque

import discovery
import gearadvisor
import gearrules
import keyrules
import linerules

FITS = {'direct': ('Doğrudan uyumlu', 'Directly compatible'), 'cond': ('Koşullu', 'Conditional'), 'turn': ('Alternatif build yönü', 'Alternative direction'), 'clash': ('Çelişen', 'Conflicts'), 'open': ('Yetersiz veri', 'Not enough data')}
# İki ayrı hüküm: mekanik uyum (match) ve build'e katkı (worth).
MATCH = {'direct': 'yes', 'cond': 'cond', 'turn': 'cond', 'clash': 'clash', 'open': 'open'}
MATCHES = {'yes': ('Uyumlu', 'Compatible'), 'cond': ('Koşullu uyumlu', 'Conditionally compatible'), 'clash': ('Çelişen', 'Conflicts'), 'open': ('Yetersiz veri', 'Not enough data')}
WORTHS = {'high': ('Yüksek katkı', 'High benefit'), 'help': ('Destekleyici', 'Supportive'), 'cond': ('Durumsal', 'Situational'), 'low': ('Düşük katkı', 'Low benefit'), 'none': ('Fayda sağlamıyor', 'No benefit'), 'unknown': ('Belirlenemiyor', 'Cannot tell')}
MAX_DETOUR, OPS = 3, ('stones', 'stone', 'stoneplan')
# Bir ihtiyacı karşılayan eşya / pasif satırı.
LINE = {k: re.compile(v) for k, v in {
    'mana': r'(?:to|increased) maximum Mana$', 'life_pool': r'(?:to|increased) maximum Life$', 'es': r'to maximum Energy Shield$|increased (?:maximum )?Energy Shield$|increased (?:Armour and|Evasion and) Energy Shield$',
    'armour': r'to Armour$|increased Armour(?: and [\w ]+)?$', 'evasion': r'to Evasion Rating$|increased (?:Armour and )?Evasion(?: Rating)?(?: and [\w ]+)?$', 'deflect': r'Deflection Rating|chance to Deflect', 'recharge': r'(?:increased|faster) (?:Energy Shield Recharge|start of Energy Shield)',
    'crit': r'increased (?:\w+ )?Critical (?:Hit Chance|Damage Bonus)|to Critical Hit Chance', 'rage': r'\bRage\b', 'charge': r'\b(?:Power|Frenzy|Endurance) Charges?\b', 'infusion': r'\bInfusion', 'spirit': r'to Spirit$|increased Spirit$', 'charm': r'\bCharms?\b', 'life_flask': r'Life Flask|Life Recovery from Flasks',
    'minion': r'\bMinions?\b', 'companion': r'\bCompanions?\b', 'totem': r'\bTotems?\b', 'curse': r'\bCurses?\b', 'grenade': r'\bGrenades?\b', 'invocation': r'\bInvocat|\bInvoked|Meta Skills', 'bleed': r'\bBleeding\b', 'ignite': r'\bIgnite', 'poison': r'\bPoison', 'wither': r'\bWither', 'chaos_hit': r'Chaos Damage',
    'attack': r'\bAttack', 'spell': r'\bSpell|\bCast Speed', 'fire_spell': r'(?:increased|to Level of all) (?:Fire|Spell)', 'storm_spell': r'Storm|Plant', 'lowlife': r'\bLow Life\b', 'threshold': r'Energy Shield.*Threshold|Threshold.*Energy Shield', 'dot': r'Damage over Time|Damaging Ailments', 'reserve': r'Reservation'}.items()}
FROM = {'life_regen': ('Life', ('regen',)), 'life_leech': ('Life', ('leech',)), 'life_other': ('Life', ('hit', 'kill', 'recoup', 'event')), 'mana_back': ('Mana', None), 'life_back': ('Life', None)}
POOL_NAME = {'es': 'Energy Shield', 'mana': 'Mana'}
TAGS = {'minion': {'Minion', 'Companion'}, 'companion': {'Companion'}, 'totem': {'Totem'}, 'curse': {'Curse'}, 'grenade': {'Grenade'}, 'invocation': {'Invocation'}}
AILS = {'bleed': 'Bleeding', 'ignite': 'Ignite', 'poison': 'Poison'}
SETS = ('Keystone her iki silah setinde de geçerlidir: oyunda Keystone bir silah setine bağlanamaz (kaynak: Path of Building\'in pasif ağaç kuralı). Yolundaki küçük pasifler bağlanabilir.',
        'A Keystone works in both weapon sets: the game does not let you bind it to one set (source: the passive tree rule in Path of Building). The small passives on the way can be bound.')


class Keystones:
    def __init__(self, bench, gear, decoder):
        self.b, self.d, self.ix, self.gear, self.dec = bench, bench.d, bench.ix, gear, decoder
        self.nodes = self.d.tree.get('nodes') or {}
        self.all = {i: self.model(i, n) for i, n in self.nodes.items() if n.get('t') == 'keystone'}
        self.by_name = {s['name']: s for s in self.all.values()}
        self.uniques = [s for s in self.ix.sources.values() if s['kind'] == 'unique']
        self.grants = {}
        for u in self.uniques:
            for name in u.get('grants') or ():
                if name in self.by_name:
                    self.grants.setdefault(name, []).append(u)

    # ---------- veri modeli ----------
    def model(self, key, node):
        """Keystone'un yapılandırılmış hali. Kuralı bulunamayan satır 'read': False kalır ve ekranda söylenir."""
        rules = [r for said in linerules.clauses(node.get('s') or []) for r in self.effect(said)]
        flat = lambda k: list(dict.fromkeys(x for r in rules for x in r[k]))
        return {'id': key, 'name': node['n'], 'icon': node.get('i') or '', 'x': node.get('x'), 'y': node.get('y'), 'lines': node.get('s') or [], 'rules': rules, 'version': self.ix.sources.get('node:' + key, {}).get('version', ''),
                'gives': flat('gives'), 'kills': flat('kills'), 'asks': list(dict.fromkeys('|'.join(a) for r in rules for a in r['asks'])), 'known': all(r['read'] for r in rules)}

    @staticmethod
    def effect(said):
        """Cümle -> [{said, read, sign, topic, say, asks, hurts, gives, kills, swap}]."""
        for rule in keyrules.RULES:
            found = rule['re'].search(said)
            if found:
                words = ['', *(g or '' for g in found.groups())]
                say = tuple(re.sub(r'\{(\d)\}', lambda m: words[int(m.group(1))] if int(m.group(1)) < len(words) else '', text) for text in rule['say'])
                return [{**{k: rule[k] for k in ('sign', 'topic', 'asks', 'hurts', 'gives', 'kills', 'swap', 'rests', 'helps', 'over')}, 'said': said, 'read': True, 'say': say, 'args': words[1:]}]
        return [{'said': said, 'read': False, 'sign': '', 'topic': '', 'say': ('Bu satırı okuyamadık; etkisini oyunda kontrol et.', 'We could not read this line; check what it does in game.'), 'asks': [], 'hurts': [], 'gives': [], 'kills': [], 'swap': False, 'rests': [], 'helps': [], 'over': '', 'args': []}]

    def supplies(self, token, line):
        """Bu satır o ihtiyacı gerçekten karşılar mı (bedel satırı ve başkasına ait satır sayılmaz)."""
        if linerules.drawback(line) or re.search(r'\breduced\b|\bless\b|^No |[Cc]annot', line) or linerules.converts(line):
            return False
        if token in FROM:
            pool, kinds = FROM[token]
            found = linerules.sustain(line, pool)
            return bool(found) and found != 'cost' and (kinds is None or found in kinds)
        if token not in LINE or token not in ('minion', 'companion', 'totem') and linerules.OTHERS.match(line):
            return False
        if token in ('bleed', 'ignite', 'poison', 'wither') and re.search(r'\bon [Yy]ou\b|against you|to be |Duration of', line):
            return False
        return bool(LINE[token].search(line))

    # ---------- bağlam ----------
    def base(self, request, nodes=None):
        out = {k: v for k, v in request.items() if k not in ('op', 'stone', 'stones', 'slot', 'item', 'start')}
        return out if nodes is None else {**out, 'nodes': nodes}

    def look(self, request, nodes=None):
        """Eşya Danışmanı'nın bağlamı (ana skill, hasar türü, savunma, ihtiyaçlar, kurallar) ve ona ek: eşyaların kural değiştiren satırları."""
        base = self.base(request, nodes)
        work = self.gear.prepare(base) if base.get('full') else base
        c = self.gear.look(base, report=self.b.analyse(work, ideas=False))
        c['nodes'] = [i for i in dict.fromkeys(str(x) for x in base.get('nodes') or []) if i in self.nodes]
        c['flasks'] = [x for x in base.get('extras') or [] if isinstance(x, dict) and x.get('kind') in ('flask', 'charm')]
        given = {name for name in self.by_name if name not in {self.nodes[i].get('n') for i in c['nodes']}}
        c['rules'] = [(name, r) for name, line in dict.fromkeys(c['lines']) if name not in self.by_name or name in given for r in self.effect(line) if r['read'] and r['kills']]
        c['pillars'] = self.pillars(c)
        return c

    def has(self, token, c):
        """Build bunu sağlıyor mu: ('yes' | 'no' | 'unknown' | 'blocked', [kim]). Yazılmamış değer 'unknown' kalır, sıfır sayılmaz."""
        state, who = self._has(token, c)
        if state == 'yes':
            stop = next((name for name, r in c['rules'] if token in r['kills']), None)
            if stop:
                return 'blocked', [stop]
        return state, list(dict.fromkeys(w for w in who if w))[:4]

    def _has(self, token, c):
        main, crew, load, n = c['main'], c['crew'], c['load'], c['nature']
        every = ([main] if main else []) + crew
        yes = lambda who: ('yes', list(who)) if who else ('no', [])
        lines = lambda key: [name for name, line in c['lines'] if self.supplies(key, line) and not self.d.outlawed(line, linerules.purpose(line), c['laws'])]
        weapon = load['main'] and load['main']['type']
        if token in ('attack', 'spell'):
            return yes([main['name']] if main and main['type'].lower() == token else [])
        if token == 'fire_spell':
            return yes([s['name'] for s in every if s['type'] == 'Spell' and 'Fire' in s['tags']])
        if token == 'storm_spell':
            return yes([s['name'] for s in every if s['type'] == 'Spell' and {'Storm', 'Plant'} & set(s['tags'])])
        if token in TAGS:
            return yes([s['name'] for s in every if self.kind(token, s)])
        if token in AILS:
            made = [e for e in c['damage']['effects'] if e['ok'] and e['name'] == AILS[token]]
            return yes([e['by'] or main['name'] for e in made] or [s['name'] for s in crew if s['type'] in ('Attack', 'Spell') and any(f['event'] == token and f['rel'] == 'produces' and f['conf'] == 'text' for f in s['facts'])])
        if token == 'wither':
            return yes([s['name'] for s in every if any(re.search(r'\bWither', x) for x in s['text'])] + [name for name, line in self.b.socket_lines(c['picks']) if 'Wither' in line] + lines('wither'))
        if token == 'chaos_hit':
            return yes([main['name']] if main and 'Chaos' in c['damage']['types'] and n.get('hits') else [])
        if token == 'nonfire':
            return yes([main['name']] if main and set(c['damage']['types']) - {'Fire'} else [])
        if token == 'dot':
            found = [w for k in AILS for w in self._has(k, c)[1] if k != 'ignite' or lines('ignite')]
            return yes(([main['name']] if main and n.get('dot') and main['type'] in ('Attack', 'Spell') else []) + found + lines('dot'))
        if token == 'manacost':
            return yes([main['name']] if main and n.get('mana') else [])
        if token == 'mana':
            return yes([name for name, _, _, pool in c['pools'] if pool == 'Mana'] + lines('mana') + [name for name, _, f in c['flows'] if f['to'] == 'mana' and f['how'] == 'pool'])
        if token == 'life_pool':
            return ('no', []) if any(re.search(r'^Maximum Life is 1$', x) for _, x in c['laws']) else ('yes', lines('life_pool'))
        if token == 'life_leech':
            if main and not (n['attack'] and n['hits']):          # leech yalnız Attack vuruşuyla çalışır
                return 'no', []
            return yes([name for name, line in c['lines'] if self.supplies('life_leech', line)] + [name for name, line in self.b.socket_lines(c['picks']) if linerules.sustain(line, 'Life') == 'leech'])
        if token in ('es', 'armour', 'evasion'):
            return yes([i['name'] for i in load['items'] + [load['off']] if i and (i.get('values') or {}).get({'es': 'EnergyShield', 'armour': 'Armour', 'evasion': 'Evasion'}[token])] + lines(token) or ([''] if token in c['guards'] else []))
        if token == 'recharge':
            return self._has('es', c)
        if token in ('life_back', 'mana_back'):
            return yes([r['by'] for r in self.sources(token, c)])
        if token == 'es_regen':
            return yes([name for name, line in c['lines'] if re.search(r'Regenerate[^.]*Energy Shield', line)])
        if token == 'rage_spend':
            return yes([s['name'] for s in every if any(re.search(r'\b(?:[Cc]onsum\w+|[Cc]osts?|[Ss]pen[dt]\w*)\b[^.]*\bRage\b', x) for x in s['text'])])
        if token in ('rage', 'charge', 'infusion'):
            return yes([s['name'] for s in every if any(LINE[token].search(x) for x in s['text'])] + [name for name, line in self.b.socket_lines(c['picks']) if LINE[token].search(line)] + lines(token))
        if token == 'spirit':
            row = c['need']['spirit']
            return ('unknown', []) if row['have'] is None else ('yes' if row['have'] > row['need'] else 'no', [])
        if token == 'reserve':
            return yes([s['name'] for s in every if s['spirit'] and not TAGS['minion'] & set(s['tags'])])
        if token in ('life_flask', 'charm'):
            found = [x.get('name') or x.get('base') or 'Flask' for x in c['flasks'] if (x.get('kind') == 'charm') == (token == 'charm') and (token == 'charm' or 'Mana' not in str(x.get('base') or x.get('name')))]
            return ('yes', found) if found else ('unknown', [])
        if token == 'lowlife':
            found = [name for name, line in c['lines'] if re.search(r'\bReserves? [^.]*Life|always (?:be )?on Low Life|count as [^.]*Low Life', line)]
            return ('yes', found) if found else ('unknown', [])
        if token == 'amulet':
            return yes([i['name'] for i in load['items'] if i['slot'] == 'amulet'])
        if token == 'party':
            return ('yes', self._has('minion', c)[1]) if self._has('minion', c)[1] else ('unknown', [])
        if token == 'w_heavy':
            return yes([load['main']['name']] if weapon in gearrules.ONE_HANDED else [])
        if token in ('w_talisman', 'w_bow'):
            return yes([load['main']['name']] if weapon == {'w_talisman': 'Talisman', 'w_bow': 'Bow'}[token] else [])
        if token == 'w_martial':
            return yes([load['main']['name']] if self.d.gear.martial(load['main']) else [])
        if token == 'w_none':
            return ('yes' if not load['main'] and not load['off'] and main and 'Quarterstaff' in (main['weapon'] or '') else 'no'), []
        if token == 'offhand':
            return yes([load['off']['name']] if load['off'] else [])
        return yes(lines(token))

    def pillars(self, c):
        """{şey: neden}: build'in üstüne kurulduğu şeyler; bir Keystone bunu durduruyorsa çelişir."""
        t, out = c['t'], {}
        for name, line, _, pool in c['pools']:
            if pool == 'Mana':
                out.setdefault('mana', t(f'{name} Mana\'yı hasara çeviriyor: "{line}".', f'{name} turns Mana into damage: "{line}".'))
            if pool == 'Life':
                out.setdefault('life_pool', t(f'{name} Life\'ı hasara çeviriyor: "{line}".', f'{name} turns Life into damage: "{line}".'))
        crit = [name for name, line in c['lines'] if self.supplies('crit', line)] + [name for name, line in self.b.socket_lines(c['picks']) if self.supplies('crit', line)]
        if len(crit) >= 2:
            out['crit'] = t(f'Kritik için yatırımın var: {", ".join(dict.fromkeys(crit))}.', f'You invest in critical hits: {", ".join(dict.fromkeys(crit))}.')
        dot = self.has('dot', c)
        if c['main'] and (dot[0] == 'yes' and (c['nature'].get('dot') or c['nature'].get('ails') or any(self.has(k, c)[0] == 'yes' for k in ('bleed', 'poison')) or any(self.supplies('dot', line) or self.supplies('ignite', line) for _, line in c['lines']))):
            out['dot'] = t(f'Hasarın zamanla işliyor: {", ".join(dot[1])}.', f'You rely on damage over time: {", ".join(dot[1])}.')
        if any(re.search(r'^Maximum Life is 1$', line) for _, line in c['laws']) or c['guards'] == {'es'}:
            out['es'] = out['recharge'] = t('Savunman Energy Shield üstüne kurulu.', 'Your defence is built on Energy Shield.')
        for kind, name in (('evasion', 'Evasion'), ('armour', 'Armour')):
            if c['guards'] == {kind}:
                out[kind] = t(f'Savunman {name} üstüne kurulu.', f'Your defence is built on {name}.')
        held = [s['name'] for s in ([c['main']] if c['main'] else []) + c['crew'] if s['spirit']]
        if held:
            out['reserve'] = out['spirit'] = t(f'Spirit ayıran skill\'lerin var: {", ".join(held[:3])}.', f'You use skills that reserve Spirit: {", ".join(held[:3])}.')
        return out

    # ---------- değerlendirme ----------
    def token(self, key, lang):
        return keyrules.TOKENS[key][1 if lang == 'en' else 0] if key in keyrules.TOKENS else key

    def ask(self, options, c):
        """Bir şart (veya'lar): {state, tokens, who, names, identity, how}. Biri bile varsa karşılanmıştır."""
        n, found = 1 if c['lang'] == 'en' else 0, [(k, *self.has(k, c)) for k in options]
        best = next((f for s in ('yes', 'blocked', 'unknown', 'no') for f in found if f[1] == s), None)
        shown = [best[0]] if best[1] in ('yes', 'blocked') else list(options)
        return {'state': best[1], 'tokens': shown, 'who': best[2], 'name': c['t'](' ya da ', ' or ').join(self.token(k, c['lang']) for k in shown), 'identity': all(keyrules.TOKENS[k][2] for k in shown), 'how': ' '.join(dict.fromkeys(keyrules.TOKENS[k][3 + n] for k in shown))}

    def sources(self, token, c):
        """Life ya da Mana'yı geri veren, bu build'de gerçekten işleyen kaynaklar (Loop.sustain): kapatılmış ya da ana skill'e uymayan leech sayılmaz."""
        (pool, kinds), main, n = FROM[token], c['main'], c['nature']
        load = {**c['load'], 'sockets': self.b.sockets(main, c['picks'])} if main else c['load']
        dead = {k for _, r in c['rules'] for k in r['kills']}
        rows = self.b.loop.sustain(load, pool, c['damage']['types'], c['lang'])['sources']
        return [r for r in rows if r['kind'] != 'cost' and (kinds is None or r['kind'] in kinds) and not (r['kind'] == 'leech' and (main and not (n.get('attack') and n.get('hits')) or pool.lower() + '_leech' in dead))]

    def enough(self, token, c):
        """Build'in üstüne yıkılacağı şey yetiyor mu: {state: ok | unknown | short | missing, name, text, how}. Havuzun ölçüsü yazdığın Life'tır (yerine geçtiği ya da önünde durduğu şey); geri kazanımın miktarı hiç bilinmez."""
        t, name, who = c['t'], self.token(token, c['lang']), self.has(token, c)
        out = lambda state, text: {'token': token, 'state': state, 'name': name, 'text': text, 'who': who[1], 'how': keyrules.TOKENS[token][4 if c['lang'] == 'en' else 3]}
        if token in POOL_NAME:
            pool, have, life = POOL_NAME[token], c['char'].get(token), c['char'].get('life')
            if have is None:
                return out('missing', t(f'Build\'inde {pool} yatırımı görünmüyor.', f'We see no {pool} investment in your build.')) if who[0] in ('no', 'blocked') else \
                    out('unknown', t(f'{pool} miktarını yazmadın: seni ayakta tutmaya yetip yetmediği bilinmiyor. {pool} veren bir eşya takmak tek başına yeterli değildir.', f'You did not enter your {pool}: we cannot tell whether it is enough to keep you alive. Wearing an item with {pool} is not enough by itself.'))
            if life is None:
                return out('unknown', t(f'{have} {pool} yazdın ama Life\'ını yazmadın; hangisinin seni taşıdığı bilinmiyor.', f'You entered {have} {pool} but not your Life, so we cannot tell which one carries you.'))
            return out('ok', t(f'{have} {pool}, {life} Life\'ından küçük değil.', f'Your {have} {pool} is not smaller than your {life} Life.')) if have >= life and have else \
                out('short', t(f'{pool} havuzun küçük: {have} {pool}, {life} Life.', f'Your {pool} pool is small: {have} {pool} against {life} Life.'))
        pool, rows = FROM[token][0], self.sources(token, c)
        both = [r for r in rows if r['map'] == r['boss'] == 'yes']
        say = lambda rows: ', '.join(dict.fromkeys(f'{r["by"]} ({r["name"]})' for r in rows))
        if both:
            return out('unknown', t(f'{pool} geri kazanımın var: {say(both)}. Yetip yetmediği hesaplanamıyor.', f'You have {pool} recovery: {say(both)}. We cannot work out whether it is enough.'))
        if rows:
            return out('short', t(f'{pool} geri kazanımın her durumda işlemiyor: {say(rows)}.', f'Your {pool} recovery does not work in every situation: {say(rows)}.'))
        return out('missing', t(f'{pool} yenileyen bir satır görünmüyor; yalnız doğal yenilenme ve flask kalır.', f'We see no line that restores {pool}; only natural regeneration and flasks are left.'))

    def price_of(self, s, c):
        """Ana skill'in bedeli, Keystone alınmış gibi (Loop.price): gem seviyesi yazılmadıysa 'unknown', sayı verilmez. Bedeli yoksa None."""
        pick = next((p for p in c['picks'] + c['given'] if p['s']['id'] == c['main']['id']), None) or {'s': c['main'], 'supports': []}
        return self.b.loop.price(pick, c['load'], [(s['name'], x) for x in s['lines']], s['name'])

    def dies(self, s, line):
        """Keystone alınınca bu satır hiçbir şey yapmaz mı: durduran kural satırı ya da ''."""
        laws = [(s['name'], x) for x in s['lines'] if discovery.LAW.search(x) or discovery.IMMUNE.search(x)]
        return next((r['said'] for r in s['rules'] if linerules.stops(r['said'], line)), '') or (self.d.outlawed(line, linerules.purpose(line), laws) or ('', ''))[1]

    def origin(self, name, c):
        """Satırın sahibi: 'item' | 'passive' | 'asc'."""
        node = next((self.nodes[i] for i in c['nodes'] if self.nodes[i].get('n') == name), None)
        return 'item' if not node else 'asc' if node.get('a') else 'passive'

    def waste(self, s, c):
        """Build'de boşa düşecek satırlar: [{by, line, kind, law}]."""
        return [{'by': name, 'line': line, 'kind': self.origin(name, c), 'law': law} for name, line in dict.fromkeys(c['lines']) if name != s['name'] and not linerules.drawback(line) for law in [self.dies(s, line)] if law]

    def weigh(self, s, c):
        """Mekanik uyumdan SONRAKİ sorular: yeterli mi, neyi kaybettirir, Ascendancy ve hedefle çakışır mı. {turn: [neden], cond: [neden], risks: [...], rests: [...], waste: [...]}."""
        t, out = c['t'], {'turn': [], 'cond': [], 'risks': [], 'waste': self.waste(s, c)}
        out['rests'] = rests = [self.enough(k, c) for k in dict.fromkeys(k for r in s['rules'] for k in r['rests'])]
        asked = {k for r in s['rules'] for a in r['asks'] for k in a}
        for r in s['rules']:
            for x in [x for x in rests if x['token'] in r['rests'] and x['state'] != 'ok']:
                if 'life_pool' in r['kills']:                              # bütün Life gidiyor: yerine geçecek havuz yoksa bu başka bir build'dir
                    life = {name for name, line in c['lines'] if self.supplies('life_pool', line)}
                    held = self._has(x['token'], c)[1]
                    if x['state'] in ('missing', 'short'):
                        out['turn'].append(x['text'] + t(' Life\'ın kalkınca seni taşıyacak havuz bu olur; önce onu büyütmen gerekir.', ' Once your Life is gone this is the pool that carries you; you would have to grow it first.'))
                    elif len(life) > len(set(held)):
                        out['turn'].append(t(f'Yatırımın Life\'ta: {", ".join(sorted(life))}. Bu satırlar boşa gider. ', f'Your investment is in Life: {", ".join(sorted(life))}. Those lines would do nothing. ') + x['text'])
                    else:
                        out['cond'].append(x['text'])
                elif x['token'] in asked or r['sign'] != 'price' or any(self.has(k, c)[0] == 'yes' for k in r['hurts']):
                    out['cond'].append(x['text'])
        rules = [r for r in s['rules'] if r['read']]
        cost, more = self.price_of(s, c), any(r['topic'] == 'cost' and r['sign'] == 'price' for r in rules)
        paid = any((linerules.converts(r['said']) or {}).get('kind') == 'cost' for r in rules)
        if cost and (more or paid or any('mana_back' in r['rests'] for r in rules)):
            pool = {'Mana': 'mana', 'Life': 'life'}.get(cost['unit'])
            turns = any(f and f['how'] == 'pool' and pool in (f['from'], f['to']) for r in rules for f in [linerules.flow(r['said'])])
            uses = t(f'{cost["unit"]} havuzun bu Keystone ile değişir; yeni miktarı oyunda görmeden kullanım sayısı yazmıyoruz.', f'This Keystone changes your {cost["unit"]} pool; we give no number of uses until you see the new amount in game.') if turns and cost['state'] != 'unknown' else self.b.loop.price_uses(cost, c['char'].get(pool), c['lang'])
            out['risks'].append(' '.join(x for x in (self.b.loop.price_say(c['main']['name'], cost, c['lang']), uses, '' if c['main'].get('cooldown') else t('Skill\'in cooldown\'ı olmadığı için bunu sürekli ödersin.', 'The skill has no cooldown, so you pay it constantly.')) if x))
        before = any(f['how'] == 'before' and f['to'] == 'mana' for _, _, f in c['flows'])
        if any(f and f['how'] == 'before' and f['to'] == 'mana' for r in rules for f in [linerules.flow(r['said'])]) and self.has('manacost', c)[0] == 'yes':
            out['risks'].append(t('Gelen hasar ve skill bedelin aynı Mana\'yı yer: ağır bir vuruştan sonra skill\'ini kullanamayabilirsin.', 'Incoming damage and your skill cost eat the same Mana: after a heavy hit you may be unable to use your skill.'))
        for f in [linerules.flow(r['said']) for r in rules]:
            if f and f['how'] == 'pool' and f['to'] == 'mana' and self.has(f['from'], c)[0] == 'yes' and not before:
                lost = ', '.join(self.has(f['from'], c)[1])
                out['risks'].append(t(f'{POOL_NAME[f["from"]]} artık seni korumaz: {lost}. Hasarı Mana\'dan karşılayan bir kuralın yok; bu savunmayı kaybedersin.', f'{POOL_NAME[f["from"]]} no longer protects you: {lost}. You have no rule that takes damage from Mana, so you lose that defence.'))
                if not any(pool == 'Mana' for _, _, _, pool in c['pools']):
                    out['cond'].append(t('Mana\'yı hasara ya da savunmaya çeviren bir parçan yok: kazandığın Mana yalnız bedel ödemeye yarar.', 'Nothing in your build turns Mana into damage or defence: the Mana you gain only pays costs.'))
        for f in [linerules.flow(r['said']) for r in rules]:
            who = self.has(f['from'], c)[1] if f and f['how'] == 'pool' and f['from'] in keyrules.TOKENS and self.has(f['from'], c)[0] == 'yes' else []
            if len(set(who)) == 1 and c['char'].get(f['from']) is None:            # tek parçanın verdiği savunmayı çevirmek bir yön sayılmaz
                name = self.token(f['from'], c['lang'])
                out['cond'].append(t(f'{name} veren tek parçan {who[0]}. Ne kadar {name}\'ın olduğu bilinmiyor; azsa çevirmenin etkisi küçük kalır.', f'{who[0]} is your only piece that gives {name}. We do not know how much {name} you have; with little of it the conversion does little.'))
        asc = [x for x in out['waste'] if x['kind'] == 'asc']
        if asc:
            out['turn'].append(t(f'Ascendancy\'nle çakışıyor: {asc[0]["by"]} düğümünün "{asc[0]["line"]}" satırı boşa gider.', f'It conflicts with your Ascendancy: the line "{asc[0]["line"]}" of {asc[0]["by"]} would do nothing.'))
        rest = list(dict.fromkeys(x['by'] for x in out['waste'] if x['kind'] != 'asc'))
        if rest:
            out['cond'].append(t(f'Boşa giden satırların olur: {", ".join(rest[:5])}.', f'Some of your lines would do nothing: {", ".join(rest[:5])}.'))
        if c['asked'] and c['goal'] in keyrules.GOAL_COST:
            hit = next((r for r in rules if r['sign'] == 'price' and r['topic'] in keyrules.GOAL_COST[c['goal']] and (not r['hurts'] or any(self.has(k, c)[0] in ('yes', 'unknown') for k in r['hurts']))), None)
            if hit:
                out['cond'].append(t('Seçtiğin hedefe ters düşen bir bedeli var: ', 'One of its prices goes against the goal you chose: ') + hit['say'][1 if c['lang'] == 'en' else 0])
        return {k: list(dict.fromkeys(v)) if v and isinstance(v[0], str) else v for k, v in out.items()}

    def needs(self, s, c, core, rests):
        """Şartlar, önemiyle: must (metin ister) · invest (yetmesi gereken havuz, geri kazanım) · support / other (yollar) · ban (yasaklanan)."""
        n, out = 1 if c['lang'] == 'en' else 0, {}
        soft = {x['token'] for x in rests}
        put = lambda role, row: out.setdefault((row['name']), {**{k: row[k] for k in ('name', 'state', 'how', 'who', 'tokens')}, 'role': role, 'roleName': keyrules.ROLES[role][n], 'note': row.get('note', '')})
        for x in rests:
            put('invest', {'name': x['name'], 'state': {'ok': 'yes', 'unknown': 'unknown'}.get(x['state'], 'no'), 'how': x['how'], 'who': x['who'], 'tokens': [x['token']], 'note': x['text']})
        for row, _ in core:
            for a in row['asks']:
                put('invest' if set(a['tokens']) & soft else 'must', a)
        ways = []
        for k in dict.fromkeys(k for r in s['rules'] for k in r['helps']):
            stop = next((name for name, r in c['rules'] if name != s['name'] and k in r['kills']), '')        # henüz kullanmasan da bir eşyan bu yolu kapatıyorsa önerilmez
            ways.append((k, 'blocked', [stop]) if stop else (k, *self.has(k, c)))
        shut = [k for k, state, _ in ways if state == 'blocked']
        for k, state, who in ways:
            put('other' if shut and state != 'blocked' else 'support', {'name': self.token(k, c['lang']), 'state': state, 'who': who, 'tokens': [k], 'how': keyrules.TOKENS[k][3 + n],
                'note': c['t'](f'{who[0]} yüzünden kapalı. Zorunlu değildir: başka bir yol da aynı işi görür.', f'Turned off by {who[0]}. It is not required: another way does the same job.') if state == 'blocked' else ''})
        for k in dict.fromkeys(k for r in s['rules'] for k in r['kills'] if k in keyrules.TOKENS):
            state, who = self._has(k, c)
            if (self.token(k, c['lang'])) not in out:
                put('ban', {'name': self.token(k, c['lang']), 'state': 'hit' if state == 'yes' else 'free', 'who': [w for w in dict.fromkeys(who) if w][:4], 'tokens': [k], 'how': ''})
        if any(r['state'] == 'hit' for r in out.values()):                       # kullandığın bir şey yasaklanıyorsa yalnız onlar yazılır
            out = {k: r for k, r in out.items() if r['state'] != 'free'}
        order = list(keyrules.ROLES)
        return sorted(out.values(), key=lambda r: order.index(r['role']))

    def trade(self, r, c):
        """"Y yerine X" kuralı (Infusion, Charge): Y'yi kim yaratıyor, X'i ve Y'yi kim harcıyor. Yaratanı yoksa kural hiçbir şey yapmaz; yalnız Y harcanıyorsa zarar verir."""
        t, (to, was), kind = c['t'], r['args'][:2], 'Infusion' if r['topic'] == 'infusion' else 'Charge'
        every, texts = ([c['main']] if c['main'] else []) + c['crew'], [*c['lines'], *self.b.socket_lines(c['picks'])]
        def who(word, rel):
            hint = rf'(?:[Gg]ain|[Gg]rant|[Gg]enerat|[Cc]reat)\w*[^.]*\b{word}\b[^.]*{kind}' if rel == 'produces' else rf'(?:[Cc]onsum\w*|[Pp]er|[Ff]or each|[Rr]emov\w*|[Ss]pen[dt]\w*)[^.]*\b{word}\b[^.]*{kind}'
            return list(dict.fromkeys([s['name'] for s in every if any(f['event'] == f'{word.lower()}_{kind.lower()}' and f['rel'] == rel for f in s['facts']) or any(re.search(hint, x) for x in s['text'])] + [name for name, x in texts if re.search(hint, x) and name not in self.by_name]))
        made, uses, loses = who(was, 'produces'), who(to, 'consumes'), who(was, 'consumes')
        row = lambda state, name, by, how: {'state': state, 'tokens': [r['topic']], 'who': by, 'name': name, 'identity': False, 'how': how}
        if not made:
            return row('no', t(f'{was} {kind} kaynağı', f'a source of {was} {kind}s'), [], t(f'{was} {kind} yaratmıyorsan bu satır hiçbir şey yapmaz.', f'If you never create {was} {kind}s, this line does nothing.'))
        if uses:
            return row('yes', f'{to} {kind}', [*made[:2], *uses[:2]], '')
        if loses:
            return row('blocked', f'{was} {kind}', [c['stone']], '')
        return row('no', t(f'{to} {kind} harcayan bir skill', f'a skill that uses {to} {kind}s'), [], t(f'{made[0]} artık {to} {kind} yaratır; onu harcayan bir skill gerekir.', f'{made[0]} would now create {to} {kind}s; you need a skill that uses them.'))

    def turned(self, sid, request, c):
        """Keystone eklenince motorun gördüğü hızlı fark: hasar türleri, ana skill kullanılabiliyor mu, elde tutulamayan silah."""
        load, char, _, picks, skills, given = self.b.setup(self.base(request, [*c['nodes'], sid]) if not request.get('full') else self.gear.prepare(self.base(request, [*c['nodes'], sid])), c['lang'])
        main = next((p['s'] for p in picks + given if c['main'] and p['s']['id'] == c['main']['id']), c['main'])
        types = self.d.damage(main, load, char)['types'] if main and main['type'] in ('Attack', 'Spell') else []
        bad = lambda l, ch: [x['text'] for p in self.d.gear.check(l, ch, c['lang']) for x in p['notes'] if x['level'] == 'block']
        old = bad(c['load'], c['char'])
        return {'types': types, 'blocks': [x for x in bad(load, char) if x not in old]}

    def assess(self, sid, request, c):
        """Bir Keystone'un bu build'deki yeri. c: Keystone'un kendisi alınmamışken okunan bağlam."""
        s, t, n = self.all[sid], c['t'], 1 if c['lang'] == 'en' else 0
        rows, reasons, now = [], [], self.turned(sid, request, c)
        c = {**c, 'stone': s['name']}
        for r in s['rules']:
            asks = [self.trade(r, c)] if r['topic'] in ('infusion', 'charge') and len(r['args']) == 2 else [self.ask(a, c) for a in r['asks']]
            state = '' if not asks else 'no' if any(a['state'] in ('no', 'blocked') for a in asks) else 'unknown' if any(a['state'] == 'unknown' for a in asks) else 'yes'
            hits = [(k, *self.has(k, c)) for k in dict.fromkeys([*r['hurts'], *r['kills']])]
            hit = [(k, who) for k, st, who in hits if st == 'yes']
            row = {'line': self.ix.row(r['said'], c['lang'], s['name']), 'sign': r['sign'], 'signName': keyrules.SIGN[r['sign']][n], 'topic': r['topic'], 'say': r['say'][n], 'read': r['read'], 'state': state, 'asks': asks, 'who': [], 'note': ''}
            if r['sign'] == 'price':
                row['state'] = 'hit' if hit or not hits else 'unknown' if any(st == 'unknown' for _, st, _ in hits) else 'free'
                row['who'] = list(dict.fromkeys(w for _, who in hit for w in who))[:5]
                row['note'] = '' if not hits else t(f'Build\'inde etkilediği: {", ".join(row["who"]) or ", ".join(self.token(k, "tr") for k, _ in hit)}.', f'What it touches in your build: {", ".join(row["who"]) or ", ".join(self.token(k, "en") for k, _ in hit)}.') if hit else \
                    t('Build\'inde buna bağlı bir parça görünmüyor.', 'Nothing in your build seems to depend on this.') if row['state'] == 'free' else t('Buna bağlı bir şeyin var mı, build\'den okunamıyor.', 'We cannot tell from the build whether anything depends on this.')
            elif asks:
                row['who'] = list(dict.fromkeys(w for a in asks if a['state'] == 'yes' for w in a['who']))[:5]
                miss = [a for a in asks if a['state'] != 'yes']
                row['note'] = (t(f'Build\'inde bunu kullanan: {", ".join(row["who"])}.', f'What uses it in your build: {", ".join(row["who"])}.') if row['who'] else t('Şartı build\'inde var.', 'Your build meets its condition.')) if not miss else \
                    ' '.join(t(f'{a["who"][0]} yüzünden {a["name"]} çalışmıyor.', f'{a["name"]} does not work because of {a["who"][0]}.') if a['state'] == 'blocked' else t(f'{a["name"]}: build\'de var mı bilmiyoruz.', f'{a["name"]}: we do not know whether you have it.') if a['state'] == 'unknown' else t(f'Eksik: {a["name"]}.', f'Missing: {a["name"]}.') + (' ' + a['how'] if len(miss) == 1 and len(a['tokens']) == 1 else '') for a in miss)
            elif r['sign'] == 'guard':
                row['note'] = t('Her build\'de aynı çalışır; seninkine özel bir bağı yok.', 'It works the same in every build; it has no special link to yours.')
            if r['over'] and row['state'] == 'yes':
                own = [x['name'] for x in ([c['main']] if c['main'] else []) + c['crew'] if self.kind(r['over'], x)]
                room = 1 + sum(x['over'] == r['over'] for name, line in dict.fromkeys(c['lines']) if name != s['name'] for x in self.effect(line))
                if len(own) <= room:
                    row.update(state='short', who=own, note=t(f'Build\'inde {len(own)} tane var: {", ".join(own)}. Ek hak, {room + 1}. bir {self.token(r["over"], "tr")} eklemedikçe boşta kalır.', f'Your build has {len(own)}: {", ".join(own)}. The extra room stays empty until you add number {room + 1}: {self.token(r["over"], "en")}.'))
            rows.append(row)
        # --- karar ---
        core = [(row, r) for row, r in zip(rows, s['rules']) if r['sign'] in ('gain', 'perm', 'swap') and r['asks']]
        core.sort(key=lambda x: x[1]['topic'] in ('infusion', 'charge') and x[0]['state'] != 'yes')
        # Yalnız "Life'ın var" demek özel bir bağ değildir: kanıtlayan parça yoksa doğrudan uyum yazılmaz.
        plain = [row for row, _ in core if row['state'] == 'yes' and not row['who'] and not any(a['identity'] for a in row['asks'])]
        fatal, moved = [], []
        for r in s['rules']:
            for k in r['kills']:
                if k in c['pillars'] and c['pillars'][k] not in fatal + moved:
                    (moved if any(x['swap'] and k in x['kills'] for x in s['rules']) else fatal).append(c['pillars'][k])
        before = c['damage']['types']
        same = bool(before) and any(r['topic'] == 'type' for r in s['rules']) and set(before) == set(now['types'])
        shift = bool(before) and set(before) != set(now['types'])
        blocked = [a for row, _ in core for a in row['asks'] if a['state'] == 'blocked']
        if before and not now['types']:
            fatal.append(t(f'{c["main"]["name"]} artık hasar vermez.', f'{c["main"]["name"]} no longer deals damage.'))
        clash = self.mine(s, c)
        yes = [row for row, _ in core if row['state'] == 'yes']
        miss = [a for row, _ in core for a in row['asks'] if a['state'] in ('no', 'blocked')]
        lead = core[0][0] if core else None
        if not s['known']:
            fit, reasons = 'open', [t('Bir satırını okuyamadık; kesin bir şey söylemiyoruz.', 'We could not read one of its lines, so we give no firm answer.')]
        elif not c['main']:
            fit, reasons = 'open', [t('Ana skill seçilmedi: Keystone\'un build\'inle ilişkisi söylenemez.', 'No main skill is chosen, so we cannot relate the Keystone to your build.')]
        elif fatal or clash:
            fit, reasons = 'clash', [*fatal, *clash]
        elif now['blocks']:
            fit, reasons = 'cond', now['blocks'][:2]
        elif blocked:
            fit, reasons = 'clash', [t(f'{blocked[0]["who"][0]}, {blocked[0]["name"]} mekaniğini kapatıyor; Keystone ona dayanıyor.', f'{blocked[0]["who"][0]} turns off {blocked[0]["name"]}, which the Keystone needs.')]
        elif same and yes and not any(c['main']['name'] in row['who'] for row in yes):
            helper = ', '.join(dict.fromkeys(w for row in yes for w in row['who']))
            fit, reasons = 'cond', [t(f'Ana hasarına dokunmaz; yalnız yardımcı skill\'ine işler: {helper}.', f'It does not touch your main damage, only your helper skill: {helper}.')]
        elif same and yes:
            fit, reasons = 'cond', [t(f'Hasarın zaten {"/".join(before)}: bu build\'de bir şey kazandırmaz.', f'Your damage is already {"/".join(before)}: it gains you nothing here.')]
        elif shift:
            fit, reasons = 'turn', [t(f'Son hasarın {"/".join(before)} iken {"/".join(now["types"])} olur; eski türü artıran satırları değiştirmen gerekir.', f'Your final damage goes from {"/".join(before)} to {"/".join(now["types"])}; you would have to replace the lines that raise the old type.')]
        elif lead and any(a['identity'] for a in miss if a['state'] == 'no') and not yes:
            fit, reasons = 'turn', [t(f'Bu Keystone {next(a["name"] for a in miss if a["identity"])} üstüne kurulu bir build ister; seninkinde yok.', f'This Keystone wants a build around {next(a["name"] for a in miss if a["identity"])}; yours has none.')]
        elif moved:
            good = [row for row in yes if row not in plain]
            guard = set(s['gives']) & {'armour', 'evasion', 'es'} or 'mana' in s['gives'] and any(f['how'] == 'before' and f['to'] == 'mana' for _, _, f in c['flows'])      # gittiği yer de seni koruyor mu
            fit, reasons = ('cond' if good and guard else 'turn'), [*(row['note'] for row in good[:1]), *moved, t('Bu Keystone onu başka bir şeye çevirir; ekipmanını yeniden düzenlemen gerekir.', 'This Keystone turns it into something else; you would have to rearrange your gear.')]
        elif lead and lead['state'] == 'yes' and lead in plain:
            fit, reasons = 'cond', [t('Her build\'de aynı çalışır; seninkine özel bir bağı yok. Bedeline bakarak karar ver.', 'It works the same in every build and has no special link to yours. Decide by its price.')]
        elif lead and lead['state'] == 'yes':
            fit, reasons = 'direct', [lead['note']]
        elif lead and lead['state'] == 'short':
            fit, reasons = 'cond', [lead['note']]
        elif lead and not yes and not miss:
            fit, reasons = 'open', [lead['note'], t('Karar için gereken bilgi build\'de yok; varmış ya da yokmuş gibi davranmıyoruz.', 'The information we need to decide is not in the build; we do not act as if you had it or lacked it.')]
        elif yes:
            fit, reasons = 'cond', [yes[0]['note'], *[f'{row["say"]} {row["note"]}' for row, _ in core if row['state'] != 'yes'][:1]]
        elif lead:
            fit, reasons = 'cond', [lead['note']]
        else:
            fit, reasons = 'cond', [t('Genel bir koruma: her build\'de aynı çalışır, seninkine özel bir bağı yok. Bedeline bakarak karar ver.', 'General protection: it works the same in every build and has no special link to yours. Decide by its price.')]
        gone = next((name for name, r in c['rules'] if name != s['name'] and 'life_pool' in r['kills']), '')
        if gone and any(FROM.get(k, ('',))[0] == 'Life' for r in s['rules'] for k in r['rests']):
            fit, reasons = 'clash', [t(f'{gone} yüzünden Life\'ın 1; bu Keystone ise build\'ini Life geri kazanımına dayar.', f'{gone} leaves you with 1 Life, while this Keystone makes your build rest on Life recovery.')]
        w = self.weigh(s, c) if s['known'] and c['main'] else {'turn': [], 'cond': [], 'risks': [], 'waste': [], 'rests': []}
        if fit in ('direct', 'cond') and w['turn']:
            fit, reasons = 'turn', [*w['turn'], *reasons]
        elif fit == 'direct' and w['cond']:
            fit, reasons = 'cond', [*w['cond'], t('İlişkisi: ', 'How it relates: ') + reasons[0]]
        elif fit in ('cond', 'turn'):
            reasons = [*reasons, *w['cond']]
        gain = lead or next((r for r in rows if r['sign'] in ('gain', 'perm', 'swap', 'guard')), rows[0])
        price = next((r for r in rows if r['sign'] == 'price' and r['state'] == 'hit'), next((r for r in rows if r['sign'] == 'price'), None))
        needs = self.needs(s, c, core, w['rests'])
        worth, about = self.worth(c, rows, core, fit, w, same, shift, moved)
        return {'fit': fit, 'fitName': FITS[fit][n], 'match': MATCH[fit], 'matchName': MATCHES[MATCH[fit]][n], 'worth': worth, 'worthName': WORTHS[worth][n], 'worthWhy': about, 'risks': w['risks'], 'unsure': [x['name'] for x in needs if x['role'] in ('must', 'invest') and x['state'] == 'unknown'], 'why': list(dict.fromkeys(reasons))[:5], 'gain': gain['say'], 'price': price['say'] if price else '', 'needs': needs, 'rows': rows, 'types': {'before': before, 'after': now['types']}, 'blocks': now['blocks'],
                'trust': 'unknown' if fit == 'open' else 'cond' if fit == 'cond' else 'rule' if shift or fatal or clash else 'text'}

    def worth(self, c, rows, core, fit, w, same, shift, moved):
        """Uyumdan AYRI soru: bu build'e ne katar. (anahtar, neden). Güç ölçüsü değildir; yalnız kazancı gerçekten kullanan parçalara bakar."""
        t = c['t']
        lifts = [r for r in rows if r['sign'] in ('gain', 'perm', 'swap', 'guard')]
        used, free = [r for r in lifts if r['state'] == 'yes'], [r for r in lifts if r['state'] == '']
        if fit == 'open' or not lifts:
            return 'unknown', t('Karar için gereken bilgi build\'de yok.', 'The information needed to decide is not in the build.')
        idle = next((r for r, _ in core if r['state'] in ('no', 'short', 'blocked')), None)
        rested = {x['token'] for x in w['rests']}
        poor = [a for a in idle['asks'] if a['state'] != 'yes'] if idle else []
        if not used and not free and not (poor and all(set(a['tokens']) & rested for a in poor)):          # eksiği yalnız havuzun büyüklüğüyse kazanç sıfır değil, küçüktür (aşağıda)
            blind = next((r for r, _ in core if r['state'] == 'unknown'), None)
            return ('none', idle['note']) if idle and not blind else ('unknown', (blind or rows[0])['note'])
        if same and used:
            return ('none', t(f'Hasarın zaten {"/".join(c["damage"]["types"])}; dönüşüm ana skill\'ine bir şey eklemez.', f'Your damage is already {"/".join(c["damage"]["types"])}; the conversion adds nothing to your main skill.')) if any(c['main']['name'] in r['who'] for r in used) else \
                ('low', t(f'Yalnız yardımcı skill\'ine işler: {", ".join(dict.fromkeys(x for r in used for x in r["who"]))}.', f'It works only on your helper skill: {", ".join(dict.fromkeys(x for r in used for x in r["who"]))}.'))
        if fit == 'clash':
            return 'low', t(f'Bir şey verir ({(used or free or lifts)[0]["say"]}), ama build\'inin dayandığı bir şeyi durdurur. İkisini tartmak sana kalır.', f'It gives something ({(used or free or lifts)[0]["say"]}), but it stops something your build relies on. Weighing the two is up to you.')
        weak = next((x for k in ('missing', 'short', 'unknown') for x in w['rests'] if x['state'] == k), None)
        if weak:
            return ('unknown' if weak['state'] == 'unknown' else 'low'), weak['text']
        if shift:
            return 'unknown', t('Hasar türün değişir: katkısı, eski türü artıran satırlarını değiştirip değiştirmeyeceğine bağlı.', 'Your damage type changes: what it adds depends on whether you replace the lines that raise the old type.')
        if moved:
            return 'cond', t('Bir savunmanı verip başkasını alırsın: kazanç ile kayıp birlikte değerlendirilmeli. ', 'You trade one defence for another: weigh the gain and the loss together. ') + moved[0]
        if not used and not free:
            return 'low', idle['note']
        if not used:
            when = [r for r in free if linerules.clause(r['line'][0])]
            return ('cond', t('Yalnız koşulu sağlandığında işler: ', 'Works only while its condition holds: ') + when[0]['say']) if len(when) == len(free) else ('low', idle['note']) if idle else ('help', t('Her build\'de aynı şeyi verir; seninkinde onu ayrıca büyüten bir parça yok.', 'It gives the same in every build; nothing in yours makes it bigger.'))
        who = list(dict.fromkeys(x for r in used for x in r['who']))
        if all(linerules.clause(r['line'][0]) for r in used):
            return 'cond', t('Yalnız koşulu sağlandığında işler: ', 'Works only while its condition holds: ') + used[0]['say']
        if fit == 'direct' and c['main'] and c['main']['name'] in who and len(who) >= 2 and not w['waste'] and not idle:
            return 'high', t(f'Kazancını birden çok parçan kullanıyor: {", ".join(who[:4])}. Bu bir güç ölçüsü değildir.', f'Several of your pieces use what it gives: {", ".join(who[:4])}. This is not a measure of power.')
        if idle or w['waste']:
            return 'cond', idle['note'] if idle else t(f'Kazancını kullanan var ({", ".join(who[:3]) or "-"}), ama {len(w["waste"])} satırın boşa gider.', f'Something uses what it gives ({", ".join(who[:3]) or "-"}), but {len(w["waste"])} of your lines would do nothing.')
        return 'help', t(f'Kazancını kullanan: {", ".join(who[:4])}.', f'What uses it: {", ".join(who[:4])}.') if who else t('Her build\'de aynı şeyi verir; seninkine özel bir bağı yok.', 'It gives the same in every build; it has no special link to yours.')

    def mine(self, s, c):
        """Seçili Keystone'lar ve eşya kurallarıyla açık çelişkiler."""
        out, t = [], c['t']
        for name in dict.fromkeys(name for name, _ in c['laws']):
            other = self.by_name.get(name)
            if other and other is not s:
                out += [x['text'] for x in self.pair(s, other, c['lang']) if x['kind'] == 'clash']
        return out

    # ---------- birlikte ----------
    def pair(self, a, b, lang):
        """İki Keystone'un ilişkisi: [{kind: clash | help | share, text, lines, fix}]. Çelişki ve destek satırlardan çıkar."""
        t, out = (lambda tr, en: en if lang == 'en' else tr), []
        for x, y in ((a, b), (b, a)):
            for r in x['rules']:
                for q in y['rules']:
                    lines = [self.ix.row(r['said'], lang, x['name']), self.ix.row(q['said'], lang, y['name'])]
                    cut = [k for k in r['kills'] if q['sign'] != 'price' and any(k in ask and not [o for o in ask if o not in x['kills']] for ask in q['asks'])]
                    if cut or linerules.stops(r['said'], q['said']):
                        what = self.token(cut[0], lang) if cut else t('ona bağlı satır', 'the line that depends on it')
                        out.append({'kind': 'clash', 'text': t(f'{x["name"]} şunu kapatıyor: {what}. {y["name"]} ise buna dayanıyor.', f'{x["name"]} turns off {what}, which {y["name"]} relies on.'), 'lines': lines, 'fix': t('İkisinden birini bırak.', 'Drop one of the two.')})
                    base = [k for k in r['kills'] if k in q['rests'] or k == 'life_pool' and any(FROM.get(x_, ('',))[0] == 'Life' for x_ in q['rests'])]      # öbürünün üstünde durduğu havuz ortadan kalkıyor
                    if base and not cut:
                        out.append({'kind': 'clash', 'text': t(f'{x["name"]} şunu kapatıyor: {self.token(base[0], lang)}. {y["name"]} alınca build bunun üstünde durur.', f'{x["name"]} turns off {self.token(base[0], lang)}, and a build with {y["name"]} rests on it.'), 'lines': lines, 'fix': t('İkisinden birini bırak.', 'Drop one of them.')})
                    lost = [k for k in r['kills'] if k in q['gives']]
                    if lost:
                        out.append({'kind': 'clash', 'text': t(f'{y["name"]} şunu veriyor: {self.token(lost[0], lang)}. {x["name"]} onu sıfırlıyor.', f'{y["name"]} gives {self.token(lost[0], lang)} and {x["name"]} cancels it.'), 'lines': lines, 'fix': t('İkisinden birini bırak.', 'Drop one of the two.')})
                    made = [k for k in r['gives'] if any(k in ask for ask in q['asks'])]
                    if made and q['sign'] != 'price':
                        out.append({'kind': 'help', 'text': t(f'{x["name"]} şunu sağlıyor: {self.token(made[0], lang)}. {y["name"]} bundan yararlanıyor.', f'{x["name"]} provides {self.token(made[0], lang)}, which {y["name"]} uses.'), 'lines': lines, 'fix': ''})
        hands = [next((k for r in x['rules'] for ask in r['asks'] for k in ask if k in keyrules.EXCLUSIVE), '') for x in (a, b)]
        if all(hands) and hands[0] != hands[1]:
            out.append({'kind': 'clash', 'text': t(f'{a["name"]} {self.token(hands[0], lang)} ister, {b["name"]} {self.token(hands[1], lang)}: aynı silah setinde birlikte işlemezler.', f'{a["name"]} wants {self.token(hands[0], lang)}, {b["name"]} wants {self.token(hands[1], lang)}: they cannot work in the same weapon set.'), 'lines': [], 'fix': t('Ayrı silah setleri kullanmadıkça birini bırak.', 'Drop one unless you use separate weapon sets.')})
        kinds = {x['kind'] for x in out}
        both = [k for k in {k for r in a['rules'] for ask in r['asks'] for k in ask} & {k for r in b['rules'] for ask in r['asks'] for k in ask} if k not in ('attack', 'spell', 'life_pool', 'offhand')]
        if both and 'clash' not in kinds:
            out.append({'kind': 'share', 'text': t(f'İkisi de aynı şeye dayanıyor: {", ".join(self.token(k, lang) for k in sorted(both)[:2])}. Ona yaptığın yatırım ikisine de yarar.', f'Both rely on the same thing: {", ".join(self.token(k, lang) for k in sorted(both)[:2])}. What you invest there helps both.'), 'lines': [], 'fix': ''})
        seen = {}
        for x in sorted(out, key=lambda x: ('clash', 'help', 'share').index(x['kind'])):
            seen.setdefault((x['kind'], x['text']), {**x, 'ids': [a['id'], b['id']], 'names': [a['name'], b['name']]})
        rows = list(seen.values())
        return [x for x in rows if x['kind'] == 'clash'][:2] or rows[:2]

    def together(self, ids, c):
        """Seçilen ve planlanan Keystone'ların hepsi birlikte: çelişkiler önce. Üç ve üstü zincir ayrıca söylenir (A'nın verdiğini B, B'ninkini C kullanır)."""
        stones, lang, t = [self.all[i] for i in ids], c['lang'], c['t']
        out = [x for k, a in enumerate(stones) for b in stones[k + 1:] for x in self.pair(a, b, lang)]
        helps = {(x['names'][0], x['names'][1]) for x in out if x['kind'] == 'help'} | {(x['names'][1], x['names'][0]) for x in out if x['kind'] == 'help'}
        team = next(([a, b, d] for a in stones for b in stones for d in stones if len({a['id'], b['id'], d['id']}) == 3 and (a['name'], b['name']) in helps and ((b['name'], d['name']) in helps)), None)
        if team and not any(x['kind'] == 'clash' and set(x['ids']) <= {s['id'] for s in team} for x in out):
            out.append({'kind': 'help', 'text': t(f'{", ".join(s["name"] for s in team)} aynı zincirde: her biri bir ötekinin kullandığını sağlıyor ya da büyütüyor.', f'{", ".join(s["name"] for s in team)} form one chain: each provides or grows what another uses.'), 'lines': [], 'fix': '', 'ids': [s['id'] for s in team], 'names': [s['name'] for s in team]})
        return sorted(out, key=lambda x: ('clash', 'help', 'share').index(x['kind']))

    def feeders(self, s):
        """Keystone'un şartlarını sağlayan unique, notable ve Ascendancy düğümleri (build'den bağımsız): [{id, for, line}]. Keşfet'in grafiği kullanır."""
        want = [k for k in dict.fromkeys([k for r in s['rules'] if r['sign'] != 'price' for ask in r['asks'] for k in ask] + [k for r in s['rules'] for k in [*r['rests'], *r['helps']]]) if (k in LINE or k in FROM) and k not in ('attack', 'spell', 'life_pool')]
        out = []
        for x in self.ix.sources.values():
            if x['kind'] == 'unique' or x['kind'] == 'ascendancy' or x['kind'] == 'passive' and not x['keystone'] and self.nodes.get(x['node'], {}).get('t') == 'notable':
                hit = next(((k, line) for k in want for line in x['text'] if self.supplies(k, line) and not self.dies(s, line)), None)
                if hit:
                    out.append({'id': x['id'], 'for': hit[0], 'line': hit[1]})
        return out

    # ---------- pasif ağaç ----------
    def reach(self, c):
        """(uzaklıklar, bağlı alınmış node'lar). Sınıf seçilmediyse boş: yol uydurulmaz."""
        far = self.b.distance(c['char']['cls'], c['nodes']) if c['char']['cls'] else {}
        return far, {i for i, v in far.items() if v == 0}

    def paths(self, sid, c, far, start):
        """En kısa yol ve (varsa) en çok MAX_DETOUR puan fazlasıyla build'e yarayan daha çok pasiften geçen yol."""
        if sid not in far:
            return []
        short, links = far[sid], self.d.links
        if not short:
            return []
        back, queue = {sid: 0}, deque([sid])          # hedeften uzaklık: dallanmayı keser
        while queue:
            at = queue.popleft()
            for to in links.get(at, ()):
                node = self.nodes.get(to)
                if node and to not in back and not node.get('a') and node.get('t') not in ('classStart', 'ascStart') and back[at] < short + MAX_DETOUR:
                    back[to] = back[at] + 1
                    queue.append(to)
        def worth(i):
            node, best = self.nodes[i], 0
            if i == sid or node.get('t') == 'keystone':
                return 0
            for line in node.get('s') or []:
                j = self.gear.judge(line, c)
                best = max(best, {'must': 3, 'high': 2, 'useful': 1}.get(j['cls'], 0))
            return best * (2 if node.get('t') == 'notable' else 1)
        value, best = {}, {i: (0, ()) for i in start}
        plain = None
        found = []
        for step in range(1, short + MAX_DETOUR + 1):
            layer = {}
            for at, (score, way) in best.items():
                for to in links.get(at, ()):
                    if to not in back or to in start or to in way or step + back[to] > short + MAX_DETOUR or at == sid or self.nodes[to].get('t') == 'keystone' and to != sid:
                        continue
                    if to not in value:
                        value[to] = worth(to)
                    row = (score + value[to], (*way, to))
                    if to not in layer or row[0] > layer[to][0]:
                        layer[to] = row
            best = layer
            if sid in best:
                found.append((step, *best[sid]))
                plain = plain or found[0]
        if not plain:
            return []
        rich = max(found, key=lambda f: (f[1] - (f[0] - short), -f[0]))
        return [self.way(f, 'short' if f is plain else 'rich', value, c) for f in ([plain] if rich is plain else [plain, rich])]

    def way(self, found, kind, value, c):
        step, _, way = found
        good = [i for i in way if value.get(i)]
        return {'kind': kind, 'points': step, 'nodes': list(way), 'useful': [{'id': i, 'name': self.nodes[i].get('n') or '', 'notable': self.nodes[i].get('t') == 'notable', 'line': self.ix.row(max(self.nodes[i]['s'], key=lambda x: {'must': 3, 'high': 2, 'useful': 1}.get(self.gear.judge(x, c)['cls'], 0)), c['lang'])} for i in good][:8], 'plain': len(way) - 1 - len(good)}

    # ---------- istekler ----------
    def handle(self, request):
        request = {**request, 'nodes': [str(x) for x in request['nodes']] if isinstance(request.get('nodes'), list) else []}
        planned = [i for i in dict.fromkeys(str(x) for x in request['stones'][:12]) if i in self.all] if isinstance(request.get('stones'), list) else []
        planned = [i for i in planned if i not in request['nodes']]
        op, sid = request.get('op'), str(request.get('stone') or '')
        if op == 'stones':
            return self.list(request, planned)
        if sid not in self.all:                         # başka sürümün Keystone'u: sessizce geçilmez, benzeriyle değiştirilmez
            return {'missing': sid}
        return self.plan(sid, request, planned) if op == 'stoneplan' else self.detail(sid, request, planned)

    def states(self, request, c):
        """Alınmış Keystone'lar kendileri yokken okunur; yoksa kendi etkilerini kendilerine kanıt sayarız."""
        return {i: self.look(request, [x for x in c['nodes'] if x != i]) for i in c['nodes'] if i in self.all}

    def card(self, sid, request, c, planned, far, given):
        s, t = self.all[sid], c['t']
        row, cost, left = self.assess(sid, request, c), far.get(sid), self.b.left(c['char'], [i for i in request['nodes'] if i in self.nodes])
        by = given.get(s['name'])
        status = 'active' if sid in request['nodes'] else 'granted' if by else 'planned' if sid in planned else 'far' if far and cost is None else ''
        return {'id': sid, 'name': s['name'], 'icon': s['icon'], 'status': status, 'by': by or '', 'cost': cost, 'left': left, 'over': bool(left is not None and cost and cost > left), 'off': [x['pick']['s']['name'] for x in c['load']['shut'] if x['by'] == s['name']] if status in ('active', 'granted') else [], 'gains': [r['say'] for r in row['rows'] if r['sign'] in ('gain', 'perm', 'swap', 'guard') and r['state'] in ('yes', '')][:4], 'items': [u['name'] for u in self.grants.get(s['name'], [])], **{k: row[k] for k in ('fit', 'fitName', 'match', 'matchName', 'worth', 'worthName', 'worthWhy', 'why', 'gain', 'price', 'needs', 'trust', 'risks', 'unsure')}}

    def list(self, request, planned):
        c = self.look(request)
        own, given, far = self.states(request, c), self.given(c), self.reach(c)[0]
        rows = [self.card(i, request, own.get(i, c), planned, far, given) for i in self.all]
        for r in rows:                                             # alınmış Keystone kendisi yokken okunur; kapattıkları ise şimdiki build'den
            r['off'] = [x['pick']['s']['name'] for x in c['load']['shut'] if x['by'] == r['name']]
        order = {k: n for n, k in enumerate(FITS)}
        rows.sort(key=lambda r: (order[r['fit']], r['cost'] is None, r['cost'] or 0, r['name']))
        mine = [r['id'] for r in rows if r['status'] in ('active', 'granted', 'planned')]
        return {'rows': rows, 'together': self.together(mine, c), 'left': self.b.left(c['char'], [i for i in request['nodes'] if i in self.nodes]), 'cls': c['char']['cls'], 'main': c['main'] and c['main']['name'], 'alerts': self.alerts(rows, c),
                'unknown': [i for i in request['nodes'] if i not in self.nodes][:20]}

    def given(self, c):
        """{Keystone: veren eşya}."""
        taken = {self.nodes[i].get('n') for i in c['nodes']}
        return {name: by for name, by in self.d.grants(c['load']).items() if name in self.by_name and name not in taken}

    def alerts(self, rows, c):
        """Alınmış ya da planlanmış Keystone'lar için uyarılar: kritik olan önce."""
        t, out = c['t'], []
        for r in rows:
            if r['status'] not in ('active', 'granted', 'planned'):
                continue
            plan = r['status'] == 'planned'
            if r['fit'] == 'clash':
                out.append({'level': 'high', 'id': r['id'], 'text': f'{r["name"]}: {r["why"][0]}'})
            for a in r['needs']:
                if a['role'] in ('must', 'invest') and a['state'] in ('no', 'blocked') and r['fit'] != 'clash':
                    out.append({'level': 'mid', 'id': r['id'], 'text': f'{r["name"]}: {a["note"]}' if a['note'] else t(f'{r["name"]}: {a["name"]} eksik. {a["how"]}', f'{r["name"]}: {a["name"]} is missing. {a["how"]}')})
                elif a['role'] == 'invest' and a['state'] == 'unknown' and a['note'] and r['fit'] != 'clash':
                    out.append({'level': 'mid', 'id': r['id'], 'text': f'{r["name"]}: {a["note"]}'})
            if r['status'] == 'planned' and r['over']:
                out.append({'level': 'mid', 'id': r['id'], 'text': t(f'{r["name"]}: {r["cost"]} puan ister, {r["left"]} puanın kaldı.', f'{r["name"]}: needs {r["cost"]} points, you have {r["left"]} left.')})
            if r['status'] == 'active' and r['by']:
                out.append({'level': 'low', 'id': r['id'], 'text': t(f'{r["name"]}: {r["by"]} zaten veriyor; puanı geri alabilirsin.', f'{r["name"]}: {r["by"]} already grants it; you can take the point back.')})
            if plan and c['main'] and r['fit'] == 'direct':
                out.append({'level': 'low', 'id': r['id'], 'text': t(f'{r["name"]} planında; alana kadar hesaba katılmaz.', f'{r["name"]} is planned; it does not count until you take it.')})
        plans = {r['id'] for r in rows if r['status'] == 'planned'}
        return sorted([{**x, 'plan': x['id'] in plans} for x in out], key=lambda x: (x['plan'], ('high', 'mid', 'low').index(x['level'])))[:10]

    def detail(self, sid, request, planned):
        """Tek Keystone: satır satır etki, denemede ne değişir, yol, uyan parçalar, öteki Keystone'larla ilişki."""
        here = [i for i in request['nodes'] if i in self.nodes]
        without = [i for i in here if i != sid]
        c = self.look(request, without)
        given, (far, start) = self.given(c), self.reach(c)
        s, row = self.all[sid], self.assess(sid, request, c)
        card = self.card(sid, {**request, 'nodes': here}, c, planned, far, given)
        after = self.look(request, [*without, sid])
        cut = self.cut(c, after)
        mine = [i for i in dict.fromkeys([*here, *planned, *(self.by_name[n]['id'] for n in given)]) if i in self.all and i != sid]
        parts = self.parts(s, c, after, far)
        return {**card, 'off': list(cut), 'rows': row['rows'], 'original': s['lines'], 'text': [self.ix.row(x, c['lang']) for x in s['lines']], 'known': s['known'], 'x': s['x'], 'y': s['y'], 'version': s['version'], 'sets': SETS[1 if c['lang'] == 'en' else 0], 'sim': self.simulate(sid, request, c, after, without, cut, row, parts['mods']), 'paths': self.paths(sid, c, far, start),
                'pairs': [x for i in mine for x in self.pair(s, self.all[i], c['lang'])], 'links': self.links(s, c), **parts}

    def links(self, s, c):
        """Bütün öteki Keystone'larla ilişkisi (kısa liste): birlikte kurulabilecekler ve bir arada olmayanlar."""
        out = [(o, x) for o in self.all.values() if o is not s for x in self.pair(s, o, c['lang'])[:1]]
        return {k: [{'id': o['id'], 'name': o['name'], 'icon': o['icon'], 'text': x['text']} for o, x in out if x['kind'] == k][:8] for k in ('help', 'share', 'clash')}

    @staticmethod
    def cut(c, after):
        """Keystone alınınca kapanan skill'ler: {ad: {why, by}}. Hangisinin kapandığını tek yer söyler: Bench.shut."""
        was = {x['pick']['s']['name'] for x in c['load']['shut']}
        return {r['name']: r['off'] for r in after['report']['skills'] if r['status'] == 'shut' and r['name'] not in was}

    def simulate(self, sid, request, c, after, without, cut, row, mods):
        """Önce / sonra: build'in iki okuması arasındaki gerçek fark. Sayı yalnız motorun bildiği şart ve direnç için yazılır."""
        t, lang = c['t'], c['lang']
        snap = lambda body, nodes: self.dec.snapshot(self.dec.state(self.gear.prepare(self.base(body, nodes)), lang))
        a, b = snap(request, without), {k: r for k, r in snap(request, [*without, sid]).items() if r['name'] not in cut and not set(r['by']) & set(cut)}
        s, n = self.all[sid], 1 if lang == 'en' else 0
        name = self.all[sid]['name']
        show = lambda rows: [{'kind': r['kind'], 'name': r['name'], 'text': r['text'], 'line': r['line'], 'by': r['by'][:3]} for r in rows if r['key'] != 'keystone:' + name and not r['minor']][:12]
        dead, awake, seen, neck = [], [], set(), {i['name'] for i in c['load']['items'] if i['slot'] == 'amulet'}
        for by, line in dict.fromkeys(c['lines']):
            if by == name or (line, by) in seen:
                continue
            seen.add((line, by))
            key = 'amulet' if by in neck else ''
            x, y = self.gear.judge(line, c, key), self.gear.judge(line, after, key)
            if y['cls'] in ('none', 'clash') and x['cls'] not in ('none', 'clash') or y['cls'] == 'none' and self.d.outlawed(line, linerules.purpose(line), after['laws']) and not self.d.outlawed(line, linerules.purpose(line), c['laws']):
                dead.append({'line': self.ix.row(line, lang, by), 'why': y['why'], 'kind': self.origin(by, c)})
            elif gearadvisor.CLASSES.index(y['cls']) < gearadvisor.CLASSES.index(x['cls']) and y['cls'] in ('must', 'high', 'useful'):
                awake.append({'line': self.ix.row(line, lang, by), 'why': y['why']})
        needs = [{'name': y['name'], 'before': c['need'][k]['need'], 'after': y['need'], 'have': y['have'], 'short': y['short']} for k, y in after['need'].items() if y['need'] != c['need'][k]['need'] or (y['short'] or 0) > (c['need'][k]['short'] or 0)]
        checks = {r['key']: r for r in c['report']['checks']}
        moved = [{'name': r['name'], 'before': checks[r['key']]['state'], 'after': r['state'], 'text': r['text']} for r in after['report']['checks'] if r['key'] in checks and (r['state'] != checks[r['key']]['state'] or r['text'] != checks[r['key']]['text'])]
        fit = lambda x: {(p['name'], s['name']): s for p in x['report']['skills'] for s in p['supports']}
        old, new = fit(c), {k: x for k, x in fit(after).items() if k[0] not in cut}
        sups = [{'skill': k[0], 'name': k[1], 'before': old[k]['fit'], 'after': s['fit'], 'why': s['fitWhy']} for k, s in new.items() if k in old and s['fit'] != old[k]['fit']]
        res = [r['name'] + ' Resistance' for el, r in after['res'].items() if r['immune'] and not c['res'][el]['immune']]
        blocks = self.turned(sid, request, c)['blocks']
        out = {'types': {'before': c['damage']['types'], 'after': after['damage']['types']}, 'gained': show([r for k, r in b.items() if k not in a]), 'lost': show([r for k, r in a.items() if k not in b and r['name'] not in cut and not set(r['by']) & set(cut) and not (r['kind'] == 'support' and r['name'].split(' → ')[-1] in cut)]), 'dead': dead[:16], 'awake': awake[:12], 'needs': needs, 'checks': moved, 'supports': sups[:8], 'free': res, 'blocks': blocks}
        # --- kapanan skill'ler ve onlara bağlı olan her şey ---
        plugs = {p['name']: [x['name'] for x in p['supports']] for p in c['report']['skills']}
        jobs = {}
        for r in a.values():
            for name in set(r['by']) & set(cut):
                if r['name'] != name and r['kind'] not in ('support', 'damage'):
                    jobs.setdefault(r['key'], {'kind': r['kind'], 'name': r['name'], 'text': r['text'], 'line': r['line'], 'by': r['by'][:3], 'cut': name, 'minor': r['minor']})
        ends = {r['name'] for r in b.values()}
        out['disabled'] = [{'name': name, 'why': x['why']} for name, x in cut.items()]
        out['chain'] = sorted(({**r, 'text': r['text'] + t(f' {r["cut"]} olmayınca bu bağ kopar.', f' Without {r["cut"]} this link breaks.')} for r in jobs.values() if r['name'] not in ends), key=lambda r: r['minor'])[:12]
        spends = lambda name: next((x.get('spirit') for x in self.ix.sources.values() if x['kind'] == 'support' and x['name'] == name), 0)
        shut = [{'skill': k, 'name': x, 'why': t(f'{k} kapandığı için boşta kalır.', f'It is left without a skill because {k} is off.')} for k in cut for x in plugs.get(k, [])]
        if 'reserve' in s['kills']:
            shut += [{'skill': k, 'name': x, 'why': t('Kendisi Spirit ayırır; açılamaz.', 'It reserves Spirit itself; it cannot be turned on.')} for k, xs in plugs.items() if k not in cut for x in xs if spends(x)]
        out['unplugged'] = shut + [{'skill': x['skill'], 'name': x['name'], 'why': x['why']} for x in out['supports'] if x['after'] in ('wasted', 'no') and x['before'] not in ('wasted', 'no')]
        out['supports'] = [x for x in out['supports'] if x['after'] not in ('wasted', 'no')]
        # --- kurallar, kaynak, savunma: Keystone'un kendi satırlarından ---
        say = lambda rows: [{'text': r['say'], 'note': r['note'], 'line': r['line']} for r in rows]
        pairs = list(zip(row['rows'], s['rules']))
        guards = lambda r: r['topic'] in keyrules.GUARD_TOPICS and (r['topic'] != 'mana' or (linerules.flow(r['said']) or {}).get('how') == 'before')
        out['gains'] = say([x for x, r in pairs if r['sign'] in ('gain', 'perm', 'guard') and x['state'] in ('yes', '')])
        out['rules'] = say([x for x, r in pairs if r['sign'] == 'swap' or r['sign'] == 'price' and x['state'] != 'free' and r['kills']])
        out['costs'] = say([x for x, r in pairs if r['topic'] == 'cost' or 'manacost' in r['hurts'] + r['kills']])
        out['guards'] = say([x for x, r in pairs if guards(r) and not (r['sign'] in ('gain', 'perm', 'guard') and x['state'] in ('yes', ''))])      # kazanılanlar yukarıda zaten yazılı
        out['asc'] = [{k: x[k] for k in ('line', 'why')} for x in dead if x['kind'] == 'asc']
        out['gear'] = [{k: r[k] for k in ('line', 'before', 'after', 'why', 'slots')} for r in mods['up'][:6]]
        # --- çözülmesi gerekenler ---
        todo = [*out['blocks'], *(x['note'] or x['how'] for x in row['needs'] if x['role'] in ('must', 'invest') and x['state'] != 'yes'), *row['risks']]
        if cut:
            todo.insert(0, t(f'Kapanan skill\'lerin işini başka bir şey yapmalı: {", ".join(cut)}.', f'Something else has to do the job of the skills that turn off: {", ".join(cut)}.'))
        todo += [f'{x["name"]}: {x["text"]}' for x in out['checks'] if x['after'] == 'missing' and x['before'] != 'missing']
        todo += [t(f'{x["name"]}: {x["short"]} eksik.', f'{x["name"]}: {x["short"]} short.') for x in needs if x['short']]
        out['todo'] = list(dict.fromkeys(x for x in todo if x))[:8]
        out['empty'] = not any(out[k] for k in ('gained', 'lost', 'dead', 'awake', 'needs', 'checks', 'supports', 'free', 'blocks', 'disabled', 'unplugged')) and out['types']['before'] == out['types']['after']
        return out

    def parts(self, s, c, after, far):
        """Keystone'un istediklerini karşılayan gerçek parçalar ve boşa çıkardıkları: eşya, mod, skill, support, Ascendancy, notable."""
        lang, t = c['lang'], c['t']
        want = list(dict.fromkeys(k for r in s['rules'] if r['sign'] != 'price' for ask in r['asks'] for k in ask))
        have = {k: self.has(k, c)[0] for k in want}
        order = sorted((k for k in want if k in LINE or k in FROM), key=lambda k: (have[k] == 'yes', want.index(k)))
        weak = [k for k in order if k not in ('attack', 'spell', 'life_pool', 'chaos_hit')] or order
        dies = lambda line: self.dies(s, line)
        def score(lines):
            hits = [(k, x) for x in lines for k in weak if self.supplies(k, x) and not dies(x)]
            return len({k for k, _ in hits}), len(hits), hits
        def feed(rows, take, name):
            out = []
            for x in rows:
                kinds, count, hits = score(x['text'])
                if kinds:
                    lost = [y for y in x['text'] if dies(y)]
                    out.append((-kinds, -count + len(lost), {'id': x['id'], 'name': x['name'], **name(x), 'line': self.ix.row(hits[0][1], lang, x['name']), 'for': self.token(hits[0][0], lang), 'lost': [self.ix.row(y, lang, x['name']) for y in lost[:2]]}))
            return [r for _, _, r in sorted(out, key=lambda r: (r[0], r[1], r[2].get('cost') or 0, r[2]['name']))[:take]]
        level = c['char'].get('level')
        uniques = feed([u for u in self.uniques if (not level or (u.get('level') or 0) <= level) and self.holds(u, c, after)], 8, lambda x: {'img': x.get('img') or '', 'slot': x.get('slot') or '', 'level': x.get('level') or 0})
        grant = [{'id': u['id'], 'name': u['name'], 'img': u.get('img') or '', 'slot': u.get('slot') or '', 'level': u.get('level') or 0} for u in self.grants.get(s['name'], [])]
        notes = [x for x in self.ix.sources.values() if x['kind'] == 'passive' and not x['keystone'] and self.nodes.get(x['node'], {}).get('t') == 'notable' and x['node'] not in c['nodes'] and (not far or x['node'] in far)]
        notes = feed(notes, 400, lambda x: {'node': x['node'], 'icon': x['icon'], 'cost': far.get(x['node'])})
        notes = sorted(notes, key=lambda r: r['cost'] if r['cost'] is not None else 0)[:8] if far else notes[:8]
        # Ascendancy: seninki önce; ötekiler yalnız "ayrı bir seçenek"tir.
        asc = {}
        for x in self.ix.sources.values():
            if x['kind'] != 'ascendancy':
                continue
            for line in x['text']:
                hit, gone = next((k for k in weak if self.supplies(k, line)), None), dies(line)
                if hit or gone:
                    asc.setdefault(x['asc'], []).append({'id': x['id'], 'node': x['node'], 'name': x['name'], 'kind': 'clash' if gone else 'help', 'for': '' if gone else self.token(hit, lang), 'line': self.ix.row(line, lang, x['name'])})
                    break
        title = lambda key: self.ix.asc_names[key][0] if key in self.ix.asc_names else key
        own = c['char']['asc']
        others = sorted((k for k in asc if k != own and any(r['kind'] == 'help' for r in asc[k])), key=lambda k: -sum(r['kind'] == 'help' for r in asc[k]))[:3]
        # Skill'ler: Keystone'un istediği türden olanlar ve seninkilerin durumu.
        kinds = [k for k in want if k in TAGS or k in ('attack', 'spell', 'fire_spell', 'storm_spell')]
        skills = [x for x in self.ix.sources.values() if x['kind'] == 'skill' and x['tier'] and any(self.kind(k, x) for k in kinds)] if set(kinds) - {'attack', 'spell'} else []
        skills = sorted(skills, key=lambda x: (x['tier'], x['name']))[:10]
        mine = []
        for x in ([c['main']] if c['main'] else []) + c['crew']:
            ok = [k for k in kinds if self.kind(k, x)]
            cut = x['name'] in self.cut(c, after) or 'dot' in s['kills'] and 'Hit' not in {y for e in self.d.gems[x['gem']]['effects'] for y in e.get('kinds') or ()} and x['type'] in ('Attack', 'Spell') and self.gear.d.damage(x, c['load'], c['char'])['types'] and not self.gear.d.damage(x, c['load'], c['char'])['hits']
            mine.append({'id': x['id'], 'name': x['name'], 'state': 'clash' if cut else 'help' if ok else 'same', 'why': t('Bu Keystone ile kullanılamaz.', 'Cannot be used with this Keystone.') if cut else t(f'Keystone\'un istediği türden: {self.token(ok[0], lang)}.', f'The kind the Keystone wants: {self.token(ok[0], lang)}.') if ok else t('Keystone bu skill\'e doğrudan dokunmuyor.', 'The Keystone does not touch this skill directly.')})
        sups = []
        if c['main']:
            worn = {i for p in c['picks'] for i in p['supports']}
            for i in c['main']['supports']:
                x = self.ix.sources.get('gem:' + i)
                if x and i not in worn:
                    hit = next(((k, y) for k in weak for y in x['text'] if (self.supplies(k, y) or k in ('wither', 'bleed', 'ignite', 'poison', 'rage') and LINE[k].search(y) and not re.search(r'[Cc]annot|\bless\b|\breduced\b', y)) and not dies(y)), None)
                    if hit:
                        sups.append({'id': x['id'], 'name': x['name'], 'img': x.get('img') or '', 'for': self.token(hit[0], lang), 'line': self.ix.row(hit[1], lang, x['name'])})
        return {'wants': [{'key': k, 'name': self.token(k, lang), 'state': have[k]} for k in want], 'uniques': uniques, 'granters': grant, 'notables': notes, 'mods': self.mods(c, after, weak, dies), 'skills': [{'id': x['id'], 'name': x['name'], 'gem': x['gem'], 'img': x.get('img') or '', 'weapon': x['weapon'] or ''} for x in skills], 'mySkills': mine,
                'supports': sups[:8], 'asc': {'mine': {'name': title(own), 'rows': asc.get(own, [])[:6]} if own else None, 'others': [{'key': k, 'name': title(k), 'rows': [r for r in asc[k] if r['kind'] == 'help'][:3]} for k in others]}}

    def holds(self, u, c, after):
        """Bu unique eldeki silahla birlikte tutulabilir ve ana skill onunla çalışır mı (Keystone alınmış haliyle). Silah ya da yan el değilse her zaman."""
        main, item = c['main'], self.d.item({'name': u['name']})
        spot = self.b.gate.place(u.get('slot') or '')
        if item and (self.b.gate.wear(c, item, spot)['missing'] or self.b.gate.light(c, item, spot)):          # takılamayan ya da ana skill'i kapatan eşya Keystone'a uysa da önerilmez
            return False
        if u.get('slot') == 'weapon':
            return not (main and main['weapon']) or discovery.usable(main['weapon'], u.get('type') or '') in ('yes', 'Shield', 'Buckler', 'dual')
        if u.get('slot') != 'offhand' or not c['load']['main']:
            return True
        found = self.b.setup({'lang': c['lang'], 'char': c['char'], 'nodes': after['nodes'], 'skills': [], 'loadout': {'main': {'name': c['load']['main']['name'], 'base': c['load']['main'].get('base') or c['load']['main']['name']}, 'off': {'name': u['name']}, 'items': []}}, c['lang'])[0]
        return all(row['ok'] for row in self.d.gear.check(found, {}, c['lang']))

    @staticmethod
    def kind(token, s):
        tags = set(s['tags'])
        return bool(TAGS[token] & {*s['tags'], s['type']}) if token in TAGS else s['type'].lower() == token if token in ('attack', 'spell') else s['type'] == 'Spell' and bool({'Fire'} & tags if token == 'fire_spell' else {'Storm', 'Plant'} & tags)

    def mods(self, c, after, weak, dies):
        """Rare modların önceliği Keystone'dan önce ve sonra: yükselenler, düşenler. Aynı hüküm (Advisor.judge), iki bağlam."""
        rank, up, down = {k: n for n, k in enumerate(gearadvisor.CLASSES)}, {}, {}
        hand = c['load']['main'] and gearadvisor.TYPE_SLOT.get(c['load']['main']['type'])
        for key in [*dict.fromkeys(gearadvisor.WORN.values()), *([hand] if hand else [])]:
            for mod in (self.gear.slots.get(key) or {'mods': []})['mods']:
                line = mod['tiers'][-1]['text'].split('\n')[0]
                a, b = self.gear.judge(line, c, key, mod.get('local', False)), self.gear.judge(line, after, key, mod.get('local', False))
                if a['cls'] == b['cls']:
                    continue
                rows = up if rank[b['cls']] < rank[a['cls']] else down
                if rows is up and b['cls'] not in ('must', 'high', 'useful'):
                    continue
                row = rows.setdefault(gearadvisor.shape(line), {'line': self.ix.row(line, c['lang']), 'before': a['cls'], 'after': b['cls'], 'why': b['why'], 'slots': []})
                name = self.gear.slots[key]['name']
                if name not in row['slots']:
                    row['slots'].append(name)
        order = lambda rows: sorted(rows.values(), key=lambda r: (rank[r['after']], -len(r['slots'])))[:10]
        return {'up': order(up), 'down': sorted(down.values(), key=lambda r: (rank[r['before']], -len(r['slots'])))[:10]}

    # ---------- keystone merkezli build ----------
    def plan(self, sid, request, planned):
        """On soruya cevap; hepsi seçenek listesidir, tek bir build dayatılmaz. start: 'build' eldeki build'den, 'zero' boş build'den."""
        zero = request.get('start') == 'zero'
        if zero:
            request = {**{k: request[k] for k in ('lang',) if k in request}, 'char': {k: v for k, v in (request.get('char') or {}).items() if k in ('cls', 'asc', 'level')} if isinstance(request.get('char'), dict) else {}, 'nodes': [], 'loadout': {'items': []}, 'skills': [], 'style': ''}
        row, s = self.detail(sid, request, planned), self.all[sid]
        en = request.get('lang') == 'en'
        t = lambda tr, english: english if en else tr
        lang, wants = 'en' if en else 'tr', row['wants']
        names = lambda keys: ', '.join(self.token(k, lang) for k in keys)
        ident = [w['key'] for w in wants if keyrules.TOKENS[w['key']][2]]
        weapons = {'w_heavy': sorted(gearrules.ONE_HANDED), 'w_talisman': ['Talisman'], 'w_bow': ['Bow'], 'w_martial': sorted(k for k in discovery.WEAPONS if self.d.gear.martial({'type': k})), 'w_none': []}
        tools = list(dict.fromkeys(w for k in ident for w in weapons.get(k, ())))
        if not tools and row['skills']:
            tools = list(dict.fromkeys(w for x in row['skills'] for w in re.split(r', | or ', x['weapon']) if w in discovery.WEAPONS))
        mods = []
        for w in wants:
            for key, slot in self.gear.slots.items():
                for mod in slot['mods'] if key in gearadvisor.WORN.values() else ():
                    line = mod['tiers'][-1]['text'].split('\n')[0]
                    if self.supplies(w['key'], line) and not any(linerules.stops(r['said'], line) for r in s['rules']):
                        found = next((m for m in mods if gearadvisor.shape(m['line'][0]) == gearadvisor.shape(line)), None)
                        if found:
                            found['slots'] = list(dict.fromkeys([*found['slots'], slot['name']]))
                        elif sum(m['for'] == w['name'] for m in mods) < 4:
                            mods.append({'line': self.ix.row(line, lang), 'for': w['name'], 'slots': [slot['name']]})
        say = lambda sign: [r['say'][1 if en else 0] for r in s['rules'] if r['sign'] in sign]
        pools = [k for k in ('mana', 'es', 'armour', 'evasion', 'life_pool', 'nightguard') if k in s['gives'] or any(k in ask for r in s['rules'] for ask in r['asks'])]
        gone = [k for k in s['kills'] if k in keyrules.TOKENS]
        q = lambda key, ask, text='', **more: {'key': key, 'q': ask, 'text': text, **more}
        return {'id': sid, 'name': s['name'], 'icon': s['icon'], 'from': 'zero' if zero else 'build', 'fit': row['fit'], 'fitName': row['fitName'], 'why': row['why'], 'paths': row['paths'], 'cost': row['cost'], 'questions': [
            q('mechanic', t('Hangi mekanik üstüne kurulur?', 'What mechanic is it built on?'), ' '.join(say(('gain', 'perm', 'swap', 'guard')))),
            q('skills', t('Hangi skill\'ler uyar?', 'Which skills fit?'), '' if row['skills'] else t('Belirli bir skill türü istemiyor' + (f'; {names([k for k in ident if k in ("attack", "spell")])} yeterli.' if set(ident) & {'attack', 'spell'} else '.'), 'It does not ask for a particular kind of skill' + (f'; {names([k for k in ident if k in ("attack", "spell")])} is enough.' if set(ident) & {'attack', 'spell'} else '.')), skills=row['skills']),
            q('weapons', t('Hangi silahlar?', 'Which weapons?'), t('İki elin boş kalır.', 'Both your hands stay empty.') if 'w_none' in ident else '' if tools else t('Silah türünü Keystone değil, seçeceğin skill belirler.', 'The skill you choose decides the weapon, not the Keystone.'), weapons=tools[:10]),
            q('uniques', t('Hangi unique\'ler işe yarar?', 'Which uniques help?'), '' if row['uniques'] or row['granters'] else t('Metninden uyduğunu söyleyebileceğimiz bir unique bulamadık.', 'We found no unique whose text clearly fits.'), uniques=row['uniques'], granters=row['granters']),
            q('mods', t('Rare eşyada hangi modlar?', 'Which mods on Rare items?'), '' if mods else t('Keystone belirli bir mod istemiyor; ana skill\'ine göre seç.', 'The Keystone asks for no particular mod; choose by your main skill.'), mods=mods[:12]),
            q('asc', t('Hangi Ascendancy\'ler destekler?', 'Which Ascendancies support it?'), '', asc=row['asc']),
            q('notables', t('Hangi notable\'lar?', 'Which notables?'), '' if row['notables'] else t('Metninden uyan bir notable bulamadık.', 'We found no notable whose text fits.'), notables=row['notables']),
            q('resource', t('Kaynak nasıl yönetilir?', 'How do you manage resources?'), (t(f'Duran ya da kaybolan: {names(gone)}. ', f'What stops or disappears: {names(gone)}. ') if gone else '') + (t(f'Gereken: {names([w["key"] for w in wants if w["key"] not in ident])}.', f'What you need: {names([w["key"] for w in wants if w["key"] not in ident])}.') if [w for w in wants if w['key'] not in ident] else t('Ek bir kaynak istemiyor.', 'It asks for no extra resource.'))),
            q('defence', t('Savunma neye dayanır?', 'What does your defence rest on?'), t(f'{names([k for k in pools if k in keyrules.TOKENS])} üstüne kur.', f'Build it on {names([k for k in pools if k in keyrules.TOKENS])}.') if [k for k in pools if k in keyrules.TOKENS] else t('Savunmanı bu Keystone belirlemiyor; zırhının türüne göre kur.', 'This Keystone does not decide your defence; build it by the kind of armour you wear.')),
            q('block', t('Ne engel olur?', 'What gets in the way?'), ' '.join(say(('price',))) or t('Yazılı bir bedeli yok.', 'It has no written price.'), clash=row['links']['clash'])]}
