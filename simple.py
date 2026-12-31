"""Sade giriş ekranının iki cevabı (POST /api/bench): `fix` = build'inde önce değiştirilecek en çok üç şey, `begin` = build'i olmayana tek bir başlangıç.
Kendi kuralı yoktur: hasar ve support sayıları boss.py'den, dirençler gearadvisor'dan, skill'ler gems.json'dan gelir. Eşya ya da skill adı yazılmaz; bilinmeyen şey söylenmez."""
import heapq
import re

from gearadvisor import ELEMENTS, RES_TARGET, SEQUENCE, resists
from levelskill import SKILL_AT, SUPPORT_AT

OPS = ('fix', 'stage', 'start', 'next')
TOP = 3
PENALTY, ENDGAME = 60, 65                 # poe2wiki "Resistance": 65 ve üstü bölgelerde bütün elemental dirençler -60
ASC_LEVEL = 40                            # bu seviyede ilk Ascendancy denemesi çoktan açıktır
SLOTS = {'helmet': ('miğferini', 'helmet'), 'body': ('zırhını', 'body armour'), 'gloves': ('eldivenini', 'gloves'), 'boots': ('botunu', 'boots'), 'belt': ('kemerini', 'belt'),
         'amulet': ('kolyeni', 'amulet'), 'ring1': ('yüzüğünü', 'ring'), 'ring2': ('yüzüğünü', 'ring'), 'main': ('silahını', 'weapon'), 'off': ('yan elindeki eşyayı', 'off-hand')}
# Sınıfın alışılmış silahı (web/workshop.js TYPICAL ile aynı): yalnız sıralar, sınıf silaha kilitli değildir.
TYPICAL = {'Ranger': 'Bow', 'Duelist': 'Sword', 'Shadow': 'Dagger', 'Warrior': 'Mace', 'Huntress': 'Spear', 'Mercenary': 'Crossbow', 'Monk': 'Quarterstaff'}
ATTRS = {'Witch': 'Int', 'Ranger': 'Dex', 'Duelist': 'Str Dex', 'Shadow': 'Dex Int', 'Warrior': 'Str', 'Sorceress': 'Int', 'Huntress': 'Dex', 'Mercenary': 'Str Dex', 'Monk': 'Dex Int', 'Druid': 'Str Int'}
GUARDS = {'Str': ('armour', 'Armour'), 'Dex': ('evasion', 'Evasion'), 'Int': ('es', 'Energy Shield')}      # zırh parçasının savunması niteliğe göre
TRADE = {'armour': 'ar', 'evasion': 'ev', 'es': 'es'}                 # ticaret sitesinin savunma süzgeçleri
FULL = {'Str': 'Strength', 'Dex': 'Dexterity', 'Int': 'Intelligence'}
STYLES = ('far', 'near', 'minion')
WEAPON = {'Bow': ('Yay', 'Bow', ('Bow',)), 'Crossbow': ('Arbalet', 'Crossbow', ('Crossbow',)), 'Spear': ('Mızrak', 'Spear', ('Spear',)), 'Quarterstaff': ('Quarterstaff', 'Quarterstaff', ('Warstaff', 'Quarterstaff')), 'Sword': ('Kılıç', 'Sword', ('One Hand Sword', 'Two Hand Sword')),
          'Mace': ('Gürz', 'Mace', ('One Hand Mace', 'Two Hand Mace')), 'Dagger': ('Hançer', 'Dagger', ('Dagger',)), 'Talisman': ('Talisman', 'Talisman', ('Talisman',))}

# Oyun metninde geçen, bir skill'in bırakıp ötekinin kullandığı şeyler: ad -> metinde aranan söz.
TERMS = {'Engulfed in Darkness': 'Engulfed in Darkness', 'Darkness': '(?<!Engulfed in )(?<!Grasp of )Darkness|Stealth|Ambush', 'Impale': 'Impal', 'Freeze': 'Fre+z|Frozen', 'Shock': 'Shock', 'Ignite': 'Ignit', 'Chill': 'Chill', 'Poison': 'Poison', 'Bleeding': 'Bleed|Blood Loss', 'Heavy Stun': 'Heavy Stun|Primed', 'Pin': r'\bPin', 'Electrocute': 'Electrocut',
         'Rage': r'\bRage\b', 'Frenzy Charge': 'Frenzy Charge', 'Power Charge': 'Power Charge', 'Endurance Charge': 'Endurance Charge', 'Cold Infusion': 'Cold Infusion', 'Fire Infusion': 'Fire Infusion', 'Lightning Infusion': 'Lightning Infusion',
         'Armour Break': r'Break(?:s|ing)? (?:\w+ )?Armour|Broken Armour|Armour Break|Fully Broken', 'Corpse': 'Corpse', 'Combo': r'\bCombo\b', 'Parried': 'Parr(?:y|ied)'}
SPENDS = r'(?i:\b(?:Consum|Extract|Expend|Spend|Detonat)\w*)'                                     # harcama sözü: şeyin önünde de arkasında da olabilir
NEEDS = r'(?i:\b(?:against|enem(?:y|ies) (?:affected|that|with)|when(?:ever)? you|if (?:the|a) target is|(?:for|per) (?:each|every)?|Shattering|triggers? on)\b)'      # koşul sözü: hemen ardından gelir
HEXES = {'Physical': 'Vulnerability', 'Chaos': 'Despair', 'Fire': 'Elemental Weakness', 'Cold': 'Elemental Weakness', 'Lightning': 'Elemental Weakness'}
ELEMENTS_ALL = ('Physical', 'Fire', 'Cold', 'Lightning', 'Chaos')
POINTS = 99                               # seviyeden gelen en çok pasif puan (görev puanları ayrı)


class Simple:
    def __init__(self, bench, boss, gems, tree, catalog, art, advisor):
        self.advisor = advisor                # Atölyenin eşya danışmanı
        self.b, self.boss, self.gems, self.nodes = bench, boss, gems, tree.get('nodes') or {}
        self.bases, self.art, self.worn_art = catalog.get('bases') or [], art.get('bases') or {}, art.get('uniques') or {}

    def handle(self, request):
        return {'stage': self.stage, 'start': self.start, 'next': self.next}.get(request.get('op'), self.fix)(request)

    # ---------- build'im var ----------
    def fix(self, request):
        en = request.get('lang') == 'en'
        t = lambda tr, e: e if en else tr
        char = request.get('char') if isinstance(request.get('char'), dict) else {}
        level = char.get('level') if isinstance(char.get('level'), (int, float)) else 0
        report = self.boss.handle({**request, 'op': 'boss'}) or {}
        nodes = [str(n) for n in request.get('nodes') or [] if str(n) in self.nodes]
        rows = [*self.shut(report, t), *self.points(char, level, nodes, t), *self.resist(request, char, level, nodes, report, t), *self.support(report, t), *self.gear(request, report, t)]
        seen, out = set(), []
        for r in sorted(rows, key=lambda r: -r['rank']):
            if r['on'] in seen:                                    # aynı eşya için iki ayrı kart çıkmaz
                continue
            seen.add(r['on'])
            out.append({k: v for k, v in r.items() if k not in ('rank', 'on')})
        main = report.get('main')
        return {'main': main and {**main, 'img': (self.gems.get(main['gem']) or {}).get('icon')}, 'stop': report.get('stop') or '', 'rows': out[:TOP], 'level': level or None}

    @staticmethod
    def shut(report, t):
        return [{'rank': 900, 'on': 'skill:' + x['name'], 'title': t(f'{x["name"]} şu an çalışmıyor.', f'{x["name"]} is not working right now.'), 'why': x['why'], 'more': [], 'img': None, 'gain': None} for x in (report.get('off') or [])[:1]]

    def points(self, char, level, nodes, t):
        """Boşta kalan puanlar. Kaç puanın olduğu yazılmadıysa seviyeden gelen kesin alt sınır (seviye - 1) kullanılır; görev puanları sayılmaz."""
        out, own = [], [n for n in nodes if not self.nodes[n].get('a')]
        if char.get('asc') and level >= ASC_LEVEL and nodes and len(own) == len(nodes):
            out.append({'rank': 800, 'on': 'asc', 'title': t('Ascendancy puanlarını harca.', 'Spend your Ascendancy points.'), 'img': None, 'gain': None, 'more': [],
                        'why': t('Bu build\'de hiç Ascendancy puanı görünmüyor. Bunlar oyundaki en güçlü puanlar. Oyunda harcadıysan bunu geç.', 'This build shows no Ascendancy points at all. They are the strongest points in the game. If you have spent them in game, skip this.')})
        have = char.get('points') if isinstance(char.get('points'), (int, float)) else level - 1
        left = int(have - len(own))
        if nodes and level and left >= 3:
            out.append({'rank': 500 + min(left, 90), 'on': 'points', 'title': t(f'{left} pasif puanın boşta.', f'You have {left} unspent passive points.'), 'img': None, 'gain': None, 'more': [],
                        'why': t('Harcanmayan puan hiçbir işe yaramaz. Yolunun yakınındaki hasar ve can düğümlerini al.', 'Unspent points do nothing. Take the damage and Life passives close to your path.')})
        return out

    def resist(self, request, char, level, nodes, report, t):
        """En düşük elemental direnç ve onu kapatmak için değiştirilecek takı/zırh. Path of Building'in sonucu varsa o, yoksa satırların toplamı (yalnız oyun sonunda, cezası bilinen yerde)."""
        load, given = request.get('loadout') if isinstance(request.get('loadout'), dict) else {}, request.get('res') if isinstance(request.get('res'), dict) else {}
        worn = [i for i in load.get('items') or [] if isinstance(i, dict) and i.get('part') in SLOTS]
        have = {el: given[el] for el in ELEMENTS[:3] if isinstance(given.get(el), (int, float))}
        exact = len(have) == 3
        if not exact:
            if level < ENDGAME or len(worn) < 4 or not all(i.get('lines') for i in worn if i.get('rarity')):
                return []
            lines = [line for i in [*worn, *(load.get(k) or {} for k in ('main', 'off')), *(request.get('extras') or [])] if isinstance(i, dict) for line in i.get('lines') or []]
            lines += [line for n in nodes for line in self.nodes[n].get('s') or []]
            have = {el: round(v) - PENALTY for el, v in resists(lines).items() if el in ELEMENTS[:3]}
        low = min(have, key=have.get)
        if have[low] >= RES_TARGET - 10:
            return []
        name, value = low.title(), round(have[low])
        about = '' if exact else t('yaklaşık ', 'about ')
        out = {'rank': 700 + min(90, RES_TARGET - value), 'on': 'res', 'title': t(f'{name} direncini yükselt.', f'Raise your {name} resistance.'), 'img': None, 'gain': None, 'more': [],
               'why': t(f'{name} direncin {about}%{value}, hedef %{RES_TARGET}. {name} vuran her şey canını fazla yakıyor.', f'Your {name} resistance is {about}{value}%, the target is {RES_TARGET}%. Everything that hits with {name} hurts you too much.')}
        if not exact:
            out['more'].append(t('Eşya ve pasif satırlarından toplandı, oyun sonu cezası (-60) düşüldü. Görevlerden gelen direnç görünmez; karakter ekranından bak.', 'Added up from item and passive lines minus the endgame penalty (-60). Resistance from quests is not visible here; check your character screen.'))
        share = {g['item']: g['share'] or 0 for g in report.get('gear') or []}
        pick = min((i for i in worn if not any('Grants Skill' in line for line in i.get('lines') or [])), key=lambda i: self.worth(i, share), default=None)
        if pick:
            title = pick.get('name') or pick.get('base')
            kind = SLOTS[pick['part']]
            out.update(on='item:' + title, item=title, img=self.worn_art.get(title) or self.art.get(pick.get('base')), title=t(f'{kind[0].capitalize()} değiştir: {title}', f'Replace your {kind[1]}: {title}'))
            out['why'] += ' ' + t(f'Yerine {name} direnci ve can veren bir rare tak.', f'Wear a rare with {name} resistance and Life instead.')
            out['more'].insert(0, t('Direncine, canına ve ana skill\'inin hasarına en az katan parçan bu görünüyor.', 'This looks like the piece that adds least to your resistances, Life and main skill damage.'))
            if pick.get('rarity') == 'UNIQUE':
                out['more'].insert(1, t('Bu bir unique: özel gücünü bilerek kullanıyorsan ona dokunma, başka bir takını değiştir.', 'This is a unique: if you use its special power on purpose, keep it and change another piece.'))
        return [out]

    @staticmethod
    def worth(item, share):
        lines = item.get('lines') or []
        life = sum(float(m.group(1)) for line in lines for m in [re.match(r'^\+(\d+) to maximum Life$', line)] if m)
        speed = 60 if any('increased Movement Speed' in line for line in lines) else 0
        return sum(resists(lines).values()) + life / 2 + 5 * share.get(item.get('name'), 0) + speed

    def support(self, report, t):
        s = report.get('supports') or {}
        best = next((x for x in s.get('sure') or [] if not x['cost']), None)
        if not best or (best['swap'] or 0) < 5:
            return []
        skill, gain = s['skill'], round(best['swap'])
        title = t(f'{skill}: {best["outName"]} yerine {best["name"]} tak.', f'{skill}: replace {best["outName"]} with {best["name"]}.') if best['out'] else t(f'{skill}: boş yuvaya {best["name"]} tak.', f'{skill}: put {best["name"]} into an open socket.')
        idle = [m['name'] for m in s.get('mine') or [] if m['state'] == 'on' and not m['all']]
        more = [t('Bu, bir support gem. Değiştirmesi en kolay ve ucuz parça.', 'This is a support gem, the easiest and cheapest thing to change.')]
        if not best['out'] and idle:
            names = ', '.join(idle)
            more.append(t(f'Boş yuvan yoksa şunlardan birinin yerine tak, hasara kesin bir katkıları görünmüyor: {names}.', f'No open socket? Put it in place of one of these, which show no certain damage: {names}.'))
        return [{'rank': 600 + min(gain, 90), 'on': 'support', 'title': title, 'why': self.said(best['line'], t), 'gain': gain, 'img': best['img'], 'more': more}]

    @staticmethod
    def said(line, t):
        return t(line[1] or line[0], line[0])

    def gear(self, request, report, t):
        """Ana skill'e hasarca en az katan ve yerine gelebilecek satırların en çok kazandırdığı yuva."""
        out = []
        for g in report.get('gear') or []:
            rows = [r for r in g['rows'] if r['gain']][:2]
            if not g['item'] or g['share'] is None or len(rows) < 2 or g['slot'] not in ('off', 'gloves', 'ring', 'ring1', 'ring2', 'amulet'):
                continue
            gain = round(sum(r['gain'] for r in rows) - g['share'])
            if gain >= 8:
                kind = SLOTS['ring1' if g['slot'] == 'ring' else g['slot']]
                out.append({'rank': 550 + min(gain, 40), 'on': 'item:' + g['item'], 'item': g['item'], 'title': t(f'{kind[0].capitalize()} değiştir: {g["item"]}', f'Replace your {kind[1]}: {g["item"]}'), 'gain': gain, 'img': self.worn_art.get(g['item']),
                            'why': t('Tek bir güçlü düşmana karşı hasarına az katıyor. Yerine hasar satırları olan bir rare daha çok vurur.', 'It adds little damage against a single strong enemy. A rare with damage lines hits harder.'),
                            'more': [t('Ara: ', 'Look for: ') + ' · '.join(self.said(r['line'], t) for r in rows)]})
        return sorted(out, key=lambda r: -r['gain'])[:1]

    # ---------- build'im yok ----------
    def suits(self, gem, cls, style):
        kinds, tags = gem['effects'][0].get('kinds') or [], gem['tags']
        need = [a for a in ('Str', 'Dex', 'Int') if (gem.get('req') or {}).get(FULL[a])]
        if gem['support'] or not gem['tier'] or not set(need) <= set(ATTRS[cls].split()):
            return False
        if style == 'minion':
            return gem['type'] == 'Minion' and 'Undead' in tags
        if gem['type'] not in ('Attack', 'Spell') or 'Hit' not in kinds or {'Meta', 'Persistent', 'Trigger', 'Payoff', 'Conditional', 'Travel', 'Minion', 'Channelling', 'Grenade'} & set(tags) or set(gem.get('uses') or {}) - set(gem.get('spare') or {}):
            return False
        if gem['type'] == 'Attack' and not self.arm(gem):
            return False
        return ('Melee' in tags) == (style == 'near') and (gem['type'] != 'Spell' or style == 'far')

    @staticmethod
    def arm(gem):
        return next((k for k in WEAPON if re.search(rf'\b{k}\b', gem.get('weapon') or '')), '')

    def stage(self, request):
        """Ana sayfanın sahnesi: tek başına oynanabilen, oyun içi videosu olan skill'ler. classes: {sınıf: sınıfın alışılmış silahı mı}."""
        en = request.get('lang') == 'en'
        t = lambda tr, e: e if en else tr
        out = []
        for g in self.gems.values():
            classes = {c: self.arm(g) == TYPICAL.get(c) if TYPICAL.get(c) else True for c in ATTRS if any(self.suits(g, c, s) for s in STYLES)} if g.get('hd') or g.get('video') else {}
            if classes:
                level = SKILL_AT[g['tier']]
                out.append({'id': g['id'], 'name': g['name'], 'slug': g.get('slug'), 'img': g.get('icon'), 'video': g.get('hd') or g['video']['url'], 'spare': g['video']['url'] if g.get('hd') and g.get('video') else None, 'poster': g.get('hdPoster'), 'sharp': 'hd' in g, 'text': self.text(g, en), 'level': level, 'weapon': self.weapon(g, level, t)['name'], 'classes': classes})
        sharp = [x for x in out if x['sharp']]          # net videosu olanlar varken bulanık kopya gösterilmez
        return {'skills': sorted(sharp or out, key=lambda x: x['name'])}

    def start(self, request):
        """{id, level}: skill'in silahı ve oyunun kendi önerdiği support'lar, o seviyede açık olanlardan."""
        en = request.get('lang') == 'en'
        t = lambda tr, e: e if en else tr
        gem, level = self.gems.get(request.get('id')) if isinstance(request.get('id'), str) else None, request.get('level')
        if not gem or not any(self.suits(gem, c, s) for c in ATTRS for s in STYLES):
            return None
        level = max(min(level, 100) if isinstance(level, int) else 1, SKILL_AT[gem['tier']])
        room, taken, picks = 2 if level < 30 else 3 if level < 60 else 4, set(), []
        for i in gem.get('recommended') or []:
            s = self.gems.get(i)
            family = tuple(s.get('family') or [i]) if s else ()
            if not s or len(picks) >= room or s.get('once') or i in (gem.get('warn') or {}) or s['tier'] >= len(SUPPORT_AT) or SUPPORT_AT[s['tier']] > level or taken & set(family):
                continue
            taken |= set(family)
            s = self.rank(gem, s, level)
            picks.append({'id': s['id'], 'name': s['name'], 'img': s.get('icon'), 'text': self.text(s, en)})
        return {'id': gem['id'], 'level': level, 'weapon': self.weapon(gem, level, t), 'supports': picks}

    # ---------- silahtan sonrası ----------
    def next(self, request):
        """{id, cls, level}: yanına konacak en çok üç skill, ağaçtaki ilk hedefler ve eşyada bakılacaklar. Oyunun metninden ve ağacından çıkar; güç ölçümü değildir."""
        en, cls = request.get('lang') == 'en', request.get('cls')
        t = lambda tr, e: e if en else tr
        first = self.start(request)
        if not first or cls not in ATTRS:
            return None
        gem, level = self.gems[first['id']], first['level']
        crew, tree = self.crew(gem, cls, level, en, t), self.path(gem, cls, level, en, t)
        return {'id': gem['id'], 'level': level, 'crew': crew, 'tree': tree, 'gear': self.wants(first, gem, cls, level, tree['ids'], en, t)}

    def words(self, gem):
        source = self.b.ix.sources.get('gem:' + gem['id'])
        return source['text'] if source else [e.get('description') or '' for e in gem['effects']]

    @staticmethod
    def wastes(line, pattern):
        """Cümle bu şeyi harcıyor ya da ona bağlı mı? (Yalnız yaratan cümle değil.)"""
        return bool(re.search(SPENDS, line) or re.search(rf'{NEEDS}[^.;]{{0,45}}?(?:{pattern})', line))

    def bond(self, a, b):
        """İki skill'i bağlayan şey: (ad, kullanan ikinci mi). Yalnız biri onu bırakıyor, öteki harcıyor ya da ona bağlıysa; ikisi de harcıyorsa bağ sayılmaz."""
        mine, other = [[x for line in self.words(g) for x in re.split(r'(?<=[.!?]) ', line)] for g in (a, b)]
        for name, pattern in TERMS.items():
            have = [[x for x in rows if re.search(pattern, x)] for rows in (mine, other)]
            if all(have):
                gives, takes = [any(not self.wastes(x, pattern) for x in rows) for rows in have], [any(self.wastes(x, pattern) for x in rows) for rows in have]
                puts = [any(re.search(rf'\bInflicts (?:the )?(?:{pattern})', x) for x in rows) for rows in have]          # açıkça bırakan, aynı metinde sonucunu anlatsa da bırakandır
                for second in (True, False):
                    if takes[second] and (puts[not second] and not puts[second] or gives[not second] and not takes[not second]):
                        return name, second
        return None

    def feeds(self, gem, g):
        """Skill'in harcadığı kaynağı artıran, sürekli açık duran skill: metni o kaynağı kazandırdığını söyler."""
        return next(((name, True, 'feeds') for name in ('Darkness', 'Rage', 'Power Charge', 'Frenzy Charge', 'Endurance Charge') if any(re.search(TERMS[name], x) and self.wastes(x, TERMS[name]) for x in self.words(gem)) and any(re.search(rf'\b[Gg]ain[^.]*{name}', x) for x in self.words(g))), None)

    def must(self, gem, g, bond):
        """Skill'in harcadığı ama kendisinin bırakmadığı şeyi bu skill mi bırakıyor? Öyleyse önce bu kullanılır."""
        rows = [x for line in self.words(gem) for x in re.split(r'(?<=[.!?]) ', line) if re.search(TERMS[bond[0]], x)] if bond and len(bond) == 2 and not bond[1] else []
        return bool(rows) and all(self.wastes(x, TERMS[bond[0]]) for x in rows) and any(re.search(rf'enem(?:y|ies) (?:that|who) (?:is|are) (?:{TERMS[bond[0]]})[^.]*Consum', x) for x in rows)          # yük ve Infusion sende durur, şart sayılmaz

    def crew(self, gem, cls, level, en, t):
        own, arm, spell = set(ATTRS[cls].split()), self.arm(gem), gem['type'] == 'Spell'
        kinds = [k for k in HEXES if k in gem['tags']] or (['Physical'] if gem['type'] == 'Attack' else [])
        groups = {'move': [], 'boss': [], 'aura': [], 'hex': [], 'more': []}
        for g in self.gems.values():
            tags = set(g['tags'])
            if g['support'] or not g['tier'] or g['name'] == gem['name'] or SKILL_AT[g['tier']] > level or not {k for k, v in FULL.items() if (g.get('req') or {}).get(v)} <= own or {'Meta', 'Shapeshift', 'Totem', 'Trap'} & tags - set(gem['tags']):
                continue
            weapon = g.get('weapon') or ''
            fits = not weapon or bool(arm) and self.arm(g) == arm and '&' not in weapon or weapon.startswith('Any Martial') and bool(arm) or weapon.startswith('Any Melee') and bool(arm) and arm not in ('Bow', 'Crossbow')
            if not fits:
                continue
            bond, spirit = self.bond(gem, g), (self.b.ix.sources.get('gem:' + g['id']) or {}).get('spirit') or 0
            same, first = bool(set(kinds) & tags), self.must(gem, g, bond)
            if 'Travel' in tags:
                groups['move'].append((2 * bool(weapon) + bool(bond) - spirit / 100, g, bond, spirit))
            elif g['name'] in {HEXES[k] for k in kinds}:
                groups['hex'].append((1, g, None, 0))
            elif 'Persistent' in tags:
                bond = bond or self.feeds(gem, g)
                if bond and spirit and g['type'] != 'Minion' and gem['type'] != 'Minion' and ('Melee' in gem['tags'] or not any('Melee' in x for x in self.words(g))):
                    groups['aura'].append((2 * (spirit <= 60) + same, g, bond, spirit))
            elif g['type'] == gem['type'] and (first or not {'Curse', 'Mark', 'Conditional', 'Trigger'} & tags) and (spell or weapon) and g['type'] in ('Attack', 'Spell') and 'Hit' in (g['effects'][0].get('kinds') or []):
                groups['boss' if bond or same else 'more'].append((9 * first + 4 * bool(bond and bond[1]) + 3 * bool(bond) + 2 * same + SKILL_AT[g['tier']] / 100, g, bond, 0))
        groups['boss'] = groups['boss'] or ([] if spell else groups['more'])          # büyüde alakasız bir şey önermektense hiç önermez
        out = []
        for key in ('move', 'boss', 'aura', 'hex'):
            best = max(groups[key], key=lambda r: (r[0], r[1]['name']), default=None)
            if not best or key == 'move' and best[3] and groups['aura']:         # Spirit tek parçaya yeter: hareket için olan, skill'e bağlı olana yer bırakır
                continue
            _, g, bond, spirit = best
            out.append(self.mate(key, g, gem, bond, spirit, level, en, t))
        return sorted(out[:3], key=lambda c: not c['first'])

    def mate(self, key, g, gem, bond, spirit, level, en, t):
        role = {'move': t('Hareket ve kaçış', 'Moving and escaping'), 'boss': t('Ana skill\'inin yanına', 'Next to your main skill'), 'aura': t('Sürekli açık dursun', 'Keep it always on'), 'hex': t('Düşmanı zayıflatır', 'Weakens enemies')}[key]
        why, first = '', key == 'boss' and self.must(gem, g, bond)
        if first:
            role, why = t('Önce bunu kullan', 'Use this first'), t(f'Düşmana {bond[0]} bırakır. {gem["name"]} bunu harcar, yoksa o etkisi çalışmaz.', f'It puts {bond[0]} on the enemy. {gem["name"]} consumes it; without it that effect does not happen.')
        elif bond and len(bond) == 3:
            why = t(f'{gem["name"]} {bond[0]} harcar, bu onu besler.', f'{gem["name"]} spends {bond[0]} and this keeps it coming.')
        elif bond:
            a, b = (gem['name'], g['name']) if bond[1] else (g['name'], gem['name'])
            why = t(f'{a} {bond[0]} bırakır, {b} onu kullanır.', f'{a} sets up {bond[0]} and {b} makes use of it.')
        elif key == 'boss':
            why = t('Aynı silahla kullanılır.', 'Uses the same weapon.') if g.get('weapon') else t('Aynı hasar türünü verir.', 'Deals the same damage type.')
        picks = [s for s in (self.gems.get(i) for i in g.get('recommended') or []) if s and not s.get('once') and s['id'] not in (g.get('warn') or {}) and s['tier'] < len(SUPPORT_AT) and SUPPORT_AT[s['tier']] <= level]
        linked = [s for s in picks if self.bond(gem, s)]
        named = [s for s in picks if bond and any(bond[0] in x for x in self.words(s))]
        support = (named or linked or picks or [None])[0]
        video = g.get('hd') or (g.get('video') or {}).get('url')
        return {'id': g['id'], 'name': g['name'], 'img': g.get('icon'), 'slug': g.get('slug'), 'role': role, 'key': key, 'first': first, 'text': self.text(g, en), 'why': why, 'spirit': spirit, 'video': video, 'poster': g.get('hdPoster'),
                'support': support and {'id': support['id'], 'name': support['name'], 'img': support.get('icon'), 'text': self.text(support, en)}}

    def pull(self, line, gem, own):
        """Ağaç satırı bu skill'e koşulsuz ve doğrudan işliyor mu: ('hit' | 'guard', kaba ağırlık) ya da None. Ağırlık yalnız sıralamak içindir, ekranda yazmaz; koşullu ya da tanınmayan satır sayılmaz."""
        tags, kind, arm = set(gem['tags']), gem['type'], gem.get('weapon') or ''
        kinds = {k for k in ELEMENTS_ALL if k in tags} or {'Physical'}
        burns = kinds & {'Fire', 'Cold', 'Lightning'}
        if m := re.fullmatch(r'(\d+)% increased (?:maximum )?(Armour|Evasion Rating|Energy Shield|Life)(?:(?:, | and )(?:maximum )?(Armour|Evasion Rating|Evasion|Energy Shield|Life))*', line):
            names = set(re.findall('Armour|Evasion|Energy Shield|Life', line))
            fits = {'Armour': 'Strength', 'Evasion': 'Dexterity', 'Energy Shield': 'Intelligence'}
            return ('guard', int(m[1]) * (6 if names == {'Life'} else 1)) if all(n == 'Life' or fits[n] in own for n in names) else None
        if kind == 'Minion':
            m = re.fullmatch(r'Minions (?:deal|have) (\d+)% increased (Damage|Physical Damage|Attack and Cast Speed|Critical Damage Bonus|Critical Hit Chance|maximum Life)', line)
            if not m or m[2] == 'Physical Damage' and 'Physical' not in kinds:
                return None
            return 'hit', int(m[1]) * {'Attack and Cast Speed': 2.5, 'Critical Damage Bonus': .3, 'Critical Hit Chance': .3, 'maximum Life': .5}.get(m[2], 1)
        attack = kind == 'Attack'
        with_ = {'Attacks': attack, 'Spells': not attack, **{k + ' Skills': k in kinds for k in ELEMENTS_ALL}, 'Elemental Skills': bool(burns), 'Projectile Skills': 'Projectile' in tags,
                 'Bows': arm == 'Bow', 'Crossbows': arm == 'Crossbow', 'Spears': arm == 'Spear', 'Daggers': 'Dagger' in arm, 'Quarterstaves': arm == 'Quarterstaff', 'Maces': 'Mace' in arm, 'Swords': 'Sword' in arm}
        if m := re.fullmatch(r'(.+?) with ([A-Z][A-Za-z ]+)', line):
            if not with_.get(m[2]):
                return None
            line = m[1]
        sorts = {'': True, 'Attack': attack, 'Spell': not attack, 'Melee': 'Melee' in tags, 'Projectile': 'Projectile' in tags, 'Area': 'AoE' in tags, 'Attack Area': attack and 'AoE' in tags, 'Spell Area': not attack and 'AoE' in tags, 'Elemental': bool(burns), **{k: k in kinds for k in ELEMENTS_ALL}}
        if (m := re.fullmatch(r'(\d+)% increased (?:(.+) )?Damage', line)) and sorts.get(m[2] or ''):
            return 'hit', int(m[1])
        if (m := re.fullmatch(r'(Spells |Attacks )?Gain (\d+)% of (?:(\w+) )?Damage as [Ee]xtra (?:\w+) [Dd]amage', line)) and (not m[1] or (m[1] == 'Attacks ') == attack) and sorts.get(m[3] or ''):
            return 'hit', int(m[2]) * 3
        if m := re.fullmatch(r'(\d+)% increased (Attack Speed|Cast Speed|Attack and Cast Speed|Skill Speed)', line):
            return ('hit', int(m[1]) * 2.5) if m[2] not in ('Attack Speed', 'Cast Speed') or (m[2] == 'Attack Speed') == attack else None
        if m := re.fullmatch(r'(\d+)% increased Critical (Hit Chance|Damage Bonus)(?: for (Attacks|Spells|Attack Damage|Spell Damage))?', line):
            return ('hit', int(m[1]) * .4) if not m[3] or m[3].startswith('Attack') == attack else None
        if (m := re.fullmatch(r'Damage Penetrates (\d+)% (\w+) Resistance', line)) and m[2] in kinds:
            return 'hit', int(m[1]) * 1.5
        if (m := re.fullmatch(r'\+(\d+) to Level of all (\w+) Skills', line)) and m[2] in kinds:
            return 'hit', int(m[1]) * 12
        if (m := re.fullmatch(r'(\d+)% increased Magnitude of (Poison|Bleeding|Ignite) you inflict', line)) and any(re.search(TERMS[m[2]], x) for x in self.words(gem)):
            return 'hit', int(m[1])
        return None

    def rank(self, gem, s, level):
        """Aynı support'un (Brutality I, II, III) bu seviyede açılmış en üst kademesi."""
        base = lambda g: re.sub(r' [IVX]+$', '', g['name'])
        same = [g for i in gem['supports'] if (g := self.gems.get(i)) and base(g) == base(s) and g['name'] != base(g) and g.get('family') == s.get('family') and not g.get('once') and i not in (gem.get('warn') or {}) and g['tier'] < len(SUPPORT_AT) and SUPPORT_AT[g['tier']] <= level]
        return max([s, *same], key=lambda g: g['tier'])

    def path(self, gem, cls, level, en, t):
        """Sınıf başlangıcından skill'e doğrudan işleyen notable'lara tek yol: her adımda puan başına en çok işe yarayan hedef; her iki hedeften sonra bir korunma düğümü. Puan sınırı: seviyeden gelen puan, en çok POINTS."""
        start, own = next(c['start'] for c in self.b.d.tree['classes'] if c['name'] == cls), {FULL[a] for a in ATTRS[cls].split()}
        # Skill'in kendi elementi, silahı ya da ailment'ı geçen satır genel satırdan önce gelir.
        words = [k for k in ELEMENTS_ALL if k in gem['tags'] and k != 'Physical'] + ([gem['weapon'].split(',')[0].split()[-1]] if gem.get('weapon') else []) + ['Poison', 'Bleeding', 'Ignite']
        near = re.compile('|'.join(words))
        value, best = {}, {}
        for i, n in self.nodes.items():
            if n.get('a') or n.get('t') not in ('small', 'notable') or n.get('variants'):
                continue
            rows = [((w[0], w[1] * (1.6 if near.search(line) else 1)), line) for line in n.get('s') or [] if (w := self.pull(line, gem, own))]
            harm = any(re.search(r'^\d+% (?:reduced|less) (?!.*(?:Penalty|on you|Cost|Duration|taken))|^(?:You )?[Cc]annot|^Lose |^-\d|\d+% increased .*(?:Cost|taken)', line) for line in n.get('s') or [])
            if rows and not harm:
                value[i] = {k: sum(w[1] for w, _ in rows if w[0] == k) for k in ('hit', 'guard')}
                best[i] = {k: max(((w[1], line) for w, line in rows if w[0] == k), default=(0, ''))[1] for k in ('hit', 'guard')}
        room, have, goals = min(POINTS, max(level - 1, 12)), {start}, []
        kinds = ['hit', 'hit', 'guard'] * 6
        while kinds:
            kind = kinds.pop(0)
            back, cost, queue = {}, {k: (0, 0) for k in have}, [(0, 0, k) for k in have]          # en kısa yol; eşitlikte işe yarayan küçük düğümlerden geçen
            heapq.heapify(queue)
            while queue:
                far, gain, at = heapq.heappop(queue)
                if cost[at] < (far, gain):
                    continue
                for to in self.b.d.links.get(at, ()):
                    n = self.nodes.get(to) or {}
                    if n.get('a') or n.get('t') not in ('small', 'notable', 'keystone', 'jewel') or n.get('t') == 'keystone' or far >= room:
                        continue
                    row = (far + 1, gain - sum((value.get(to) or {}).values()))
                    if to not in cost or row < cost[to]:
                        cost[to], back[to] = row, at
                        heapq.heappush(queue, (*row, to))
            found = [(-(value[i][kind] - cost[i][1] / 2) / (cost[i][0] + 1), i) for i in value if i in cost and cost[i][0] and self.nodes[i]['t'] == 'notable' and value[i][kind]]
            found = [x for x in found if cost[x[1]][0] <= 20] or ([] if goals else found)          # tek düğüm için ağacı dolaştırma
            if found and kind == 'guard' and 'hit' in kinds and cost[min(found)[1]][0] > 7:
                kinds.insert(kinds.index('hit') + 1, 'guard')          # korunma uzaksa bir hedef sonraya kalsın
            elif found:
                goal, way = min(found)[1], []
                at = goal
                while at not in have:
                    way.append(at)
                    at = back[at]
                have |= set(way)
                room -= len(way)
                goals.append((goal, kind, way[::-1]))
        need = [name for name in FULL.values() if (gem.get('req') or {}).get(name)] or [FULL[a] for a in ATTRS[cls].split()]
        ids = [k for _, _, way in goals for k in way]
        said = lambda i, kind: self.said(self.b.ix.row(best[i][kind], 'en' if en else 'tr', self.nodes[i]['n']), lambda tr, e: e if en else tr)
        return {'points': len(ids), 'ids': ids, 'attribute': t(' ve ', ' and ').join(need) if any(self.nodes[k].get('attr') for k in ids) else '',
                'goals': [{'id': i, 'name': self.nodes[i]['n'], 'text': (t('Korunma: ', 'Defence: ') if kind == 'guard' else '') + said(i, kind), 'way': way} for i, kind, way in goals]}

    def wants(self, first, gem, cls, level, nodes, en, t):
        """Eşyada parça parça ne aranacağı. Hangi satırın bu skill'e işlediğini eşya danışmanı (gearadvisor.judge) söyler; burada yalnız sadeleştirilir:
        parça başına en çok dört satır, seviyede açık kademelerin üçte ikisi hedef, ortası aramanın alt sınırı."""
        guards = [GUARDS[a] for a in ATTRS[cls].split()]
        kind = '_'.join(a.lower() for a in ATTRS[cls].split())
        base = {'lang': 'en' if en else 'tr', 'char': {'cls': cls, 'level': level}, 'slots': {'main': {'base': first['weapon']['base']}} if first['weapon']['base'] else {}, 'nodes': nodes,
                'skills': [{'gem': gem['id'], 'role': 'main', 'supports': [x['id'] for x in first['supports']]}], 'gear': {'defence': guards[0][0] if len(guards) == 1 else 'hybrid'}}
        off = 'o_quiver' if self.arm(gem) == 'Bow' else 'o_focus' if gem['type'] in ('Spell', 'Minion') else ''
        held = self.advisor.d.bases.get(first['weapon']['base'] or '')
        kinds = {'main': self.advisor.base_key(held) if held else '', 'off': off}
        rows = []
        for slot in SEQUENCE['']:
            if slot in ('ring2', 'main2', 'off2') or slot == 'off' and not off:
                continue
            full = self.advisor.rare({**base, 'op': 'rare', 'slot': slot, 'ilvl': level, **({'kind': kinds[slot]} if kinds.get(slot) else {})})
            lines = self.pieces(full, gem, kind, [g[1] for g in guards], level, en, t) if full else []
            if lines:
                name = t('Yüzükler (2 tane)', 'Rings (2)') if slot == 'ring1' else t('Yan el: ' + ('Quiver' if off == 'o_quiver' else 'Focus'), 'Off hand: ' + ('Quiver' if off == 'o_quiver' else 'Focus')) if slot == 'off' else t('Silah', 'Weapon') if slot == 'main' else full['name']
                worn = slot in ('body', 'boots', 'helmet', 'gloves')
                rows.append({'slot': slot, 'name': name, 'img': first['weapon']['img'] if slot == 'main' else self.picture(full['key'], kind if worn else 'int' if off == 'o_focus' and slot == 'off' else '', level), 'base': ' / '.join(g[1] for g in guards) if worn else '',
                             'lines': [{'text': x['text'], 'own': x['own']} for x in lines], 'search': {'from': max(1, min(level, 80) - 15), 'guards': [TRADE[g[0]] for g in guards] if worn else [], 'cat': full['cat'], 'group': full['group'], 'avoid': [i for a in full.get('avoid') or [] for i in a['ids']], 'mods': [m for x in lines for m in x['mods']]}})
        note = t('Fire, Cold ve Lightning Resistance\'ın her biri %75 olsun.', 'Get Fire, Cold and Lightning Resistance to 75% each.') if level >= ENDGAME else t('Fire, Cold ve Lightning Resistance artıda kalsın, %75 hikâye bitince gerekir.', 'Keep Fire, Cold and Lightning Resistance above zero, you need 75% after the campaign.')
        return {'note': note, 'rows': rows}

    def pieces(self, full, gem, kind, guards, level, en, t):
        """Bir parçanın satırları: silahta hasar; ötekilerde hareket hızı, can, dirençler, ardından skill'e işleyen en iyi satır ya da parçanın kendi savunması."""
        hand, found, res = full['key'][:2] in ('w_', 'o_'), {}, []
        ranks = (r'^[\d(].*increased Physical Damage$', r'^Adds .* Physical Damage$', r'Level of all', r'Attack Speed', r'Critical') if gem['type'] == 'Attack' else (r'Level of all .*(?:Spell|Minion) ', r'Level of all', r'(?:Spell|Minion).*Damage|Minions deal', r'Cast Speed', r'Critical')
        for m in full['mods']:
            line, tiers = m['lines'][0][0], [x for x in m['tiers'] if x['lvl'] <= level and (not x['on'] or not kind or kind in x['on'])]
            if len(m['lines']) > 1 or not tiers or m['locked'] or m['cls'] not in ('must', 'high', 'useful'):
                continue
            at = lambda share: tiers[round(share * (len(tiers) - 1))]
            must = m['kind'] == 'move' or bool(re.search(r' to maximum Life$', line))
            goal = re.sub(r'\((\d+(?:\.\d+)?)-\d+(?:\.\d+)?\)', r'\1', at(2 / 3)['text'][0][0])
            row = {'line': goal, 'text': self.advisor.text(goal, 'en' if en else 'tr')[0 if en else 1] or goal, 'own': m['kind'] == 'offence', 'mods': [{'trade': at(1 / 2)['trade'][:1], 'min': at(1 / 2)['min'], 'must': must}]}
            one = re.search(r'% to (Fire|Cold|Lightning) Resistance$', line)
            if one:
                res.append(row)
            elif m['kind'] == 'offence' and m['cls'] != 'useful':
                spot = next((i for i, r in enumerate(ranks) if re.search(r, line)), len(ranks))
                found.setdefault(('hit', spot), row)
            elif m['kind'] == 'move':
                found.setdefault(('move', 0), row)
            elif re.search(r' to maximum Life$', line):
                found.setdefault(('life', 0), row)
            elif m['kind'] == 'defence' and '%' in line and re.search(r'increased (?:maximum )?(?:Armour|Evasion|Energy Shield)', line) and not set(re.findall(r'Armour|Evasion|Energy Shield', line)) - set(guards):
                found.setdefault(('guard', 0), row)
        hits = [found[k] for k in sorted(k for k in found if k[0] == 'hit')]
        if hand and hits:
            return hits[:3]
        out = [found[k] for k in (('move', 0), ('life', 0)) if k in found]
        if len(res) > 1:
            least = min(int(re.search(r'\d+', r['line']).group()) for r in res)
            out.append({'text': t(f'Fire, Cold, Lightning Resistance: ikisi, her biri +%{least}', f'Fire, Cold, Lightning Resistance: two of them, +{least}% each'), 'own': False, 'mods': [m for r in res for m in r['mods']]})
        return out + (hits[:1] or [found[k] for k in (('guard', 0),) if k in found])

    def picture(self, key, kind, level):
        """Yuvanın resmi: bu türden, seviyede takılabilen en yüksek taban."""
        need = lambda b: (b.get('req') or {}).get('level') or 0
        fit = [b for b in self.advisor.d.bases.values() if self.advisor.base_key(b) == key and self.advisor.armour_kind(b) == kind and need(b) <= level and self.art.get(b['name']) and not b['name'].startswith('Runeforged')]
        return self.art[max(fit, key=need)['name']] if fit else None

    def text(self, gem, en):
        source = self.b.ix.sources.get('gem:' + gem['id'])
        lines = source['text'] if source else []
        best = next((x for x in lines[1:] if not re.search(r'\b(less|reduced|cannot|no)\b', x)), None) if gem.get('support') else None
        line = best or (lines[0] if lines else gem['effects'][0].get('description') or '')      # support'un ilk satırı yalnız "şunu destekler" der
        row = self.b.ix.row(line, 'en' if en else 'tr', gem['name'])
        full = line if en else row[1] or line
        return re.split(r'(?<=[.;]) ', full, maxsplit=1)[0].rstrip(';.') + '.'          # ilk cümle yeter; tamamı gem kartında

    def weapon(self, gem, level, t):
        """Skill'in silahı ve bu seviyede takılabilen en yüksek taban."""
        quarter = False
        if gem['type'] == 'Minion':
            name, kinds = ('Sceptre', 'Sceptre'), ('Sceptre',)
        elif gem['type'] == 'Spell':          # büyüler silahla vurmaz: çubuk en sade başlangıç
            name, kinds = ('Wand ya da Staff', 'Wand or Staff'), ('Wand',)
        else:
            row = WEAPON[self.arm(gem)]
            name, kinds = row[:2], row[2]
        quarter = name[1] == 'Quarterstaff'
        kinds = ('Staff',) if quarter else kinds
        fit = [b for b in self.bases if b.get('type') in kinds and not b['name'].startswith('Runeforged') and ('Quarterstaff' in b['name']) == quarter and ((b.get('req') or {}).get('level') or 1) <= level]
        best = max(fit, key=lambda b: (b.get('req') or {}).get('level') or 1, default=None)
        return {'name': t(*name), 'base': best and best['name'], 'img': best and self.art.get(best['name'])}
