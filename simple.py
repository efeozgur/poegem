"""Sade giriş ekranının iki cevabı (POST /api/bench): `fix` = build'inde önce değiştirilecek en çok üç şey, `begin` = build'i olmayana tek bir başlangıç.
Kendi kuralı yoktur: hasar ve support sayıları boss.py'den, dirençler gearadvisor'dan, skill'ler gems.json'dan gelir. Eşya ya da skill adı yazılmaz; bilinmeyen şey söylenmez."""
import re

from gearadvisor import ELEMENTS, RES_TARGET, resists
from levelskill import SKILL_AT, SUPPORT_AT

OPS = ('fix', 'stage', 'start')
TOP = 3
PENALTY, ENDGAME = 60, 65                 # poe2wiki "Resistance": 65 ve üstü bölgelerde bütün elemental dirençler -60
ASC_LEVEL = 40                            # bu seviyede ilk Ascendancy denemesi çoktan açıktır
SLOTS = {'helmet': ('miğferini', 'helmet'), 'body': ('zırhını', 'body armour'), 'gloves': ('eldivenini', 'gloves'), 'boots': ('botunu', 'boots'), 'belt': ('kemerini', 'belt'),
         'amulet': ('kolyeni', 'amulet'), 'ring1': ('yüzüğünü', 'ring'), 'ring2': ('yüzüğünü', 'ring'), 'main': ('silahını', 'weapon'), 'off': ('yan elindeki eşyayı', 'off-hand')}
# Sınıfın alışılmış silahı (web/workshop.js TYPICAL ile aynı): yalnız sıralar, sınıf silaha kilitli değildir.
TYPICAL = {'Ranger': 'Bow', 'Duelist': 'Sword', 'Shadow': 'Dagger', 'Warrior': 'Mace', 'Huntress': 'Spear', 'Mercenary': 'Crossbow', 'Monk': 'Quarterstaff'}
ATTRS = {'Witch': 'Int', 'Ranger': 'Dex', 'Duelist': 'Str Dex', 'Shadow': 'Dex Int', 'Warrior': 'Str', 'Sorceress': 'Int', 'Huntress': 'Dex', 'Mercenary': 'Str Dex', 'Monk': 'Dex Int', 'Druid': 'Str Int'}
FULL = {'Str': 'Strength', 'Dex': 'Dexterity', 'Int': 'Intelligence'}
STYLES = ('far', 'near', 'minion')
WEAPON = {'Bow': ('Yay', 'Bow', ('Bow',)), 'Crossbow': ('Arbalet', 'Crossbow', ('Crossbow',)), 'Spear': ('Mızrak', 'Spear', ('Spear',)), 'Quarterstaff': ('Quarterstaff', 'Quarterstaff', ('Warstaff', 'Quarterstaff')), 'Sword': ('Kılıç', 'Sword', ('One Hand Sword', 'Two Hand Sword')),
          'Mace': ('Gürz', 'Mace', ('One Hand Mace', 'Two Hand Mace')), 'Dagger': ('Hançer', 'Dagger', ('Dagger',)), 'Talisman': ('Talisman', 'Talisman', ('Talisman',))}


class Simple:
    def __init__(self, bench, boss, gems, tree, catalog, art):
        self.b, self.boss, self.gems, self.nodes = bench, boss, gems, tree.get('nodes') or {}
        self.bases, self.art, self.worn_art = catalog.get('bases') or [], art.get('bases') or {}, art.get('uniques') or {}

    def handle(self, request):
        return {'stage': self.stage, 'start': self.start}.get(request.get('op'), self.fix)(request)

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
            picks.append({'id': i, 'name': s['name'], 'img': s.get('icon'), 'text': self.text(s, en)})
        return {'id': gem['id'], 'level': level, 'weapon': self.weapon(gem, level, t), 'supports': picks}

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
