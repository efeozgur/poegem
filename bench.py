"""Build Atölyesi (/atolye, POST /api/bench): kullanıcının kurduğu (yarım da olabilen) build'i mevcut motorla değerlendirir.

Kural yazmaz: kuşanım gearrules'tan, hasar ve öneriler discovery'den, döngü playloop'tan, çiftler mechanics.Index'ten gelir. Burada yalnız
kullanıcının SEÇTİKLERİ bir araya getirilir. Puan, yüzde ve DPS yoktur; verisi olmayan alan 'unknown' kalır.
"""
import functools
import re
from itertools import permutations
from collections import deque

import conditions as rule
import discovery
import fitrules
import gate
import gearrules
import linerules
import mechrules as rules
import playloop
import relevance

MAX_NODES, MAX_SKILLS, MAX_SUPPORTS = 200, 9, 5
ROLES = ('main', 'clear', 'boss', 'resource', 'burst', 'utility', 'defence', 'mobility')
COLOURS = {1: 'str', 2: 'dex', 3: 'int'}
VERDICTS = ('incompatible', 'experimental', 'missing', 'conditional', 'meets')
CONFLICTS = {'block', 'conditional', 'uncertain'}
AREA = re.compile(r'\bradius\b|\barea\b|Chain|Pierce|fissure', re.I)
TERM_LIMIT = 6
# "X hasarı da Freeze'e katkı verir" satırları: durum -> onu normalde yaratan tür (relevance.NEEDS ile aynı eşleme).
CONTRIBUTES = {'Freeze': 'Cold', 'Chill': 'Cold', 'Ignite': 'Fire', 'Flammability': 'Fire', 'Shock': 'Lightning', 'Electrocut': 'Lightning', 'Poison': 'Chaos', 'Bleeding': 'Physical'}
# Eksik -> çözüm aranabilecek yerler (POST /api/bench {op: 'solve', key}).
SOLVE = {'mana': ('items', 'passives', 'supports'), 'life': ('items', 'passives', 'supports'), 'defence': ('items', 'passives', 'skills'), 'stun': ('passives', 'items'), 'spirit': ('items', 'passives'),
         'attribute': ('items',), 'move': ('skills',), 'main': ('skills',), 'feed': ('skills',), 'boss': ('skills',), 'clear': ('skills',)}
SOLVE_LIMIT = 8


def nested(request):
    """Meta gem'in içinde skill taşıyan build (elle kurulmuş olsa da) içe aktarılan build'le aynı yoldan okunur: ilişkiyi açan tek yer Decoder.unfold'dur.
    Deneme gövdelerindeki `before` / `after` build'leri de aynı kurala uyar. Gövde değiştirilmez."""
    if not isinstance(request, dict):
        return request
    out = {**request, **{k: nested(request[k]) for k in ('before', 'after') if isinstance(request.get(k), dict)}}
    rows = request.get('skills') if isinstance(request.get('skills'), list) else ()
    return {**out, 'full': True} if any(isinstance(r, dict) and isinstance(r.get('inside'), list) and r['inside'] for r in rows) else out


@functools.lru_cache(maxsize=20000)
def _granting(line):
    return re.match(r'^Grants Skill: (?:Level (?:\((\d+)-(\d+)\)|(\d+)) )?(.+)$', line) if line.startswith('Grants Skill') else None


class Bench:
    def __init__(self, engine, opens=None, fits=None):
        self.d, self.ix, self.loop = engine, engine.ix, engine.loop
        self.dist, self.fits = {}, fits or {}              # fits: takılma kuralları (fitrules.py)
        self.gate = gate.Gate(self)                        # eşya uyumluluk kapısı: bütün öneri ekranları buna sorar
        self.opens = opens or {}          # opens: {skill: {support: [tür ekleyen support'lar]}} (tools/build_data.py opened)

    # --- girdi ---
    def nodes(self, request, char):
        """Alınan pasifler: (geçerli kimlikler, [sözde eşya]). Satırları eşya satırı gibi motora girer (Giant's Blood'ı ağaçtan almak da sayılır)."""
        nodes, lang = self.d.tree.get('nodes') or {}, request.get('lang')
        ids = [i for i in dict.fromkeys(str(x) for x in (request.get('nodes') or [])[:MAX_NODES]) if i in nodes and (not nodes[i].get('a') or nodes[i]['a'] == char['asc'])]
        out, small = [], []
        for i in ids:
            node, lines = nodes[i], self.node_lines(i, char)
            if node.get('t') in ('notable', 'keystone') or node.get('a') and node.get('n'):
                out.append(self.passive(node['n'], lines, 'node:' + i if 'node:' + i in self.ix.sources else ''))
            else:
                small += lines
        if small:
            out.append(self.passive('Passive tree' if lang == 'en' else 'Pasif ağaç', list(dict.fromkeys(small)), ''))
        return ids, out

    def node_lines(self, i, char):
        """Node'un satırları; sınıfın ya da Ascendancy'nin değiştirdiği node kendi satırlarıyla."""
        cls = next((c for c in self.d.tree.get('classes') or [] if c['name'] == char.get('cls')), {})
        over = {**(cls.get('overrides') or {}), **next((a.get('overrides') or {} for a in cls.get('asc') or [] if a['id'] == char.get('asc')), {})}
        return (over.get(i) or {}).get('s') or self.d.tree['nodes'][i].get('s') or []

    @staticmethod
    def passive(name, lines, source):
        return {'name': name, 'base': '', 'type': '', 'pasted': False, 'lines': lines, 'values': {}, 'typical': 0, 'req': {}, 'level': 0, 'damage': {}, 'source': source, 'slot': 'tree'}

    def picks(self, request):
        """[{s, role, supports, level}]: tanınan skill'ler. Aynı skill iki kez alınmaz; bir meta gem'in içindeki kopyası (host) ayrı bir skill'dir: onu sen değil o gem kullanır."""
        out, seen, full = [], set(), bool(request.get('full'))
        for row in (request.get('skills') or [])[:40 if full else MAX_SKILLS]:          # full: içe aktarılan build'in bütün skill'leri (Build Çözümleyici)
            s = self.ix.sources.get('gem:' + str(row.get('gem'))) if isinstance(row, dict) else None
            host = self.ix.sources.get('gem:' + str(row.get('host'))) if s and full and row.get('host') else None
            if not s or s['kind'] != 'skill' or (s['id'], host and host['id']) in seen:
                continue
            seen.add((s['id'], host and host['id']))
            if host:
                s = self.inner(s, host)
            supports = [i for i in dict.fromkeys(str(x) for x in (row.get('supports') or [])[:MAX_SUPPORTS]) if 'gem:' + i in self.ix.sources]
            via = self.opened(s['gem'], supports, s['supports'])
            if via:
                s = {**s, 'supports': [*s['supports'], *via]}
            # Takılamaz demek için oyun verisinde açık bir kural gerekir; yoksa support 'belirsiz' sayılır.
            unsure = {i for i in supports if i not in s['supports'] and (i in (row.get('unsure') or ()) and full or not fitrules.refusal(self.fits, s['gem'], i))}
            out.append({'off': row.get('off') is True, 's': s, 'role': row.get('role') if row.get('role') in ROLES else '', 'supports': supports, 'owned': bool(row.get('owned')), 'via': via, 'unsure': unsure,
                        'level': self.level(row.get('level')), 'levels': {str(k): n for k, v in row['supportLevels'].items() for n in [self.level(v.get('level') if isinstance(v, dict) else v)] if n} if isinstance(row.get('supportLevels'), dict) else {},
                        **({'host': host['name'] if host else '', 'by': str(row.get('by') or '')[:80]} if full else {})})
        return out

    @staticmethod
    def level(value):
        return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 1 <= value <= 40 else None

    def opened(self, gem, supports, able):
        """{support: [adlar]}: tek başına takılamayan ama yanındaki support skill'e bir tür eklediği için takılabilenler (Path of Building'in kendi kuralı)."""
        rules_ = self.opens.get(gem) or {}
        return {i: [self.d.gems[a]['name'] for a in rules_[i] if a in supports and a in able] for i in supports if i not in able and any(a in supports and a in able for a in rules_.get(i, ()))}

    @staticmethod
    def inner(s, host):
        """Meta gem'in içindeki skill: adı gem'iyle birlikte, kullananı belli (minion | totem | triggered)."""
        who = 'minion' if host['type'] == 'Minion' else 'totem' if host['type'] == 'Totem' else 'triggered'
        return {**s, 'plain': s['name'], 'name': f'{s["name"]} ({host["name"]})', 'use': 'triggered', 'who': who, 'host': host['name']}

    @staticmethod
    def plugs(picks):
        """Takılı support gem'leri: aynı gruptaki birkaç skill'e işleyen support bir kez sayılır."""
        return [i for _, i in dict.fromkeys((p.get('host') or p['s']['name'], i) for p in picks for i in p['supports'])]

    @staticmethod
    def pressed(s):
        """Skill'i oyuncu kendisi mi kullanıyor: tetiklenen, minion'un kullandığı ve yalnız açık duran skill'ler değil. Açık dururken sana ayrı bir skill veren ya da kaçışını değiştiren (Blink) sayılır."""
        return not s.get('host') and (s['use'] in ('used', 'buff') or s['use'] == 'persistent' and any(re.search(r'\byou can use\b|replaces your dodge roll', x) for x in s['text']))

    def distance(self, cls, taken):
        """Alınan pasiflerden (ya da sınıf başlangıcından) her node'a gereken puan."""
        start = next((c['start'] for c in self.d.tree.get('classes') or [] if c['name'] == cls), None)
        if not start:
            return {}
        nodes = self.d.tree.get('nodes') or {}
        mine = {start, *(i for i in taken if not nodes[i].get('a'))}
        # Başlangıca bağlı olmayan seçimlerden uzaklık ölçülmez: oraya henüz ulaşılamıyor.
        linked, queue = {start}, deque([start])
        while queue:
            for to in self.d.links.get(queue.popleft(), ()):
                if to in mine and to not in linked:
                    linked.add(to)
                    queue.append(to)
        seen, queue = dict.fromkeys(linked, 0), deque(linked)
        while queue:
            at = queue.popleft()
            for to in self.d.links.get(at, ()):
                node = nodes.get(to)
                if to in seen or not node or node.get('a') or node.get('t') in ('classStart', 'ascStart'):
                    continue
                seen[to] = seen[at] + 1
                queue.append(to)
        return seen

    def route(self, cls, taken, goals, asc=''):
        """Hedeflerin hepsini alınmış ağaca bağlayan, en az puanlı yolun node'ları (ortak yol bir kez); ulaşılamıyorsa None. asc: Ascendancy ağacı."""
        nodes = self.d.tree.get('nodes') or {}
        start = next((k for k, n in nodes.items() if n.get('t') == 'ascStart' and n.get('a') == asc), None) if asc else next((c['start'] for c in self.d.tree.get('classes') or [] if c['name'] == cls), None)
        if not start or any(g not in nodes for g in goals):
            return None
        home = lambda k: k in nodes and (nodes[k].get('a') or '') == asc
        def grown(have):
            linked, queue = {start}, deque([start])
            while queue:
                for to in self.d.links.get(queue.popleft(), ()):
                    if to in have and to not in linked:
                        linked.add(to)
                        queue.append(to)
            return linked
        def to(linked, goal):
            back, queue = dict.fromkeys(linked), deque(linked)
            while queue:
                at = queue.popleft()
                if at == goal:
                    path = []
                    while at not in linked:
                        path.append(at)
                        at = back[at]
                    return path
                for one in self.d.links.get(at, ()):
                    if one not in back and home(one) and nodes[one].get('t') not in ('classStart', 'ascStart', 'mastery'):
                        back[one] = at
                        queue.append(one)
            return None
        base, best = {start, *(k for k in taken if home(k))}, None
        for order in list(permutations(goals))[:24]:
            have, new = set(base), []
            for goal in order:
                path = to(grown(have), goal)
                if path is None:
                    return None
                new += [k for k in path if k not in have]
                have |= set(path)
            if best is None or len(new) < len(best):
                best = new
        return best

    # --- değerlendirme ---
    def setup(self, request, lang):
        """İstek -> (kuşanım + pasifler, karakter, alınan node'lar, seçilen skill'ler, kullanılabilen skill'ler, eşyanın verdikleri)."""
        load, char = self.d.read(request)
        for part in discovery.SLOT_PARTS:                       # ellere yalnız silah ve yan el eşyası girer
            if load[part] and load[part]['type'] not in discovery.WEAPONS and not (part.startswith('off') and load[part]['type'] in discovery.OFFHANDS):
                load[part] = None
        ids, passives = self.nodes(request, char)
        load['items'] = load['items'] + passives + self.extras(request)
        picks, skills, grants = self.picks(request), self.d.skills(load), self.d.grants(load)
        own = {p['s']['id'] for p in picks if not p.get('host')}
        given = [{'s': s, 'role': '', 'supports': [], 'by': grants[s['name']]} for s, _, cat in skills if cat == 'granted' and s['id'] not in own]
        load['muted'] = {}
        for p in picks:
            fit = {x['id'] if isinstance(x, dict) else x for x in self.d.gems[p['s']['gem']].get('supports') or ()} if p['s'].get('gem') in self.d.gems else set()
            bans = [(x['name'], ban) for i in p['supports'] if i in fit for x in [self.ix.sources.get('gem:' + i)] if x for ban in map(linerules.muted, x['text']) if ban]
            if bans and not p.get('host'):
                load['muted'][p['s']['id']] = list(dict.fromkeys(bans))
        return self.shut(load, char, ids, picks, skills, given)

    def shut(self, load, char, ids, picks, skills, given):
        """Build'in kendi kurallarının (Keystone, eşya) kapattığı skill'ler ayrılır: load['shut'] = [{pick, why, by, line, host}]. Bütün ekranlar yalnız geri kalanı "kullanılıyor" sayar; hiçbir şey silinmez,
        kural kalkınca istek aynı kaldığı için skill kendiliğinden geri gelir."""
        worn, everyone = {i['name'] for i in self.d.worn(load) + self.d.worn(load, True) if i['slot'] != 'tree'}, picks + given
        for at, p in enumerate(everyone):
            p['at'] = at
        laws, off = list(dict.fromkeys(self.d.lines(load))), {}
        rules_ = self.d.shutters(load), self.d.shutters(load, True)
        stop = lambda s, by: self.d.halted(s, load, by in worn, rules_) if rules_[0] else None
        for p in everyone:
            hit = stop(p['s'], p.get('by') or '')
            if hit:
                off[p['at']] = {'pick': p, 'why': hit[0], 'by': hit[1], 'line': hit[2], 'host': ''}
        names = {x['pick']['s']['name']: x for x in off.values()}
        for p in everyone:                                      # içindeki skill, onu kullanan gem'le birlikte durur
            if p.get('host') in names:
                off[p['at']] = {**names[p['host']], 'pick': p, 'why': 'host', 'host': p['host']}
        # Kullanılabilirlik tek yerde: kapalı olan hiçbir ekranda hasar, üretici ya da zincir halkası sayılmaz. Ana skill (yoksa tek hasar skill'i) nedenini anlatabilmek için listede kalır.
        load['avail'] = {p['at']: ({'state': 'blocked', 'code': 'law', 'why': None} if p['at'] in off else self.available(p, load, char, skills, picks + given)) for p in everyone}
        dead = lambda p: load['avail'][p['at']]['state'] in ('blocked', 'user', 'planned')
        hitting = lambda p: p['s']['type'] in ('Attack', 'Spell', 'Minion') and p['at'] not in off
        lead = next((p for p in picks if p['role'] == 'main'), None) or (None if any(hitting(p) and not dead(p) for p in everyone) else next((p for p in picks if hitting(p)), None))
        for p in everyone:
            state = load['avail'][p['at']]
            if p['at'] not in off and dead(p) and (p is not lead or state['state'] == 'user'):
                off[p['at']] = {'pick': p, 'why': state['code'], 'by': '', 'line': '', 'host': '', 'say': state['why']}
        shutters = {x['pick']['s']['name']: x for x in off.values() if x.get('say')}
        for p in everyone:
            if p['at'] not in off and p.get('host') in shutters:
                off[p['at']] = {**shutters[p['host']], 'pick': p, 'why': 'host', 'host': p['host']}
        for p in everyone:
            p['lv'] = self.source_level(p, load, char)
        load['shut'] = [off[k] for k in sorted(off)]
        load['nospirit'] = next(((name, law) for name, law in laws if re.search(r'^You have no Spirit$', law)), None)
        keep = lambda rows: [p for p in rows if p['at'] not in off]
        return load, char, ids, keep(picks), [row for row in skills if not stop(row[0], '')] if rules_[0] else skills, keep(given)

    ATTRS = (('Strength', 'str'), ('Dexterity', 'dex'), ('Intelligence', 'int'))

    @staticmethod
    def gem_need(gem, level, multi):
        """Gem'in bu seviyedeki nitelik şartı (Path of Building 2: calcLib.getGemStatRequirement). Seviye bilinmiyorsa None."""
        info = (gem['effects'][0].get('info') or {}).get(str(level)) if level and gem['effects'] else None
        if not info or not multi:
            return None
        need = int((5 + ((info.get('levelRequirement') or 0) - 3) * 1.7) * (multi / 100) ** 0.9 + 0.5) + 4
        return need if need >= 8 else 0

    # ---------- seviye nereden geliyor ----------
    def highest(self, gem, cap, char):
        """Verilen skill'in seviyesi: üst sınırı aşmayan, karakterin seviyesinin (ve biliniyorsa niteliklerinin) yettiği en yüksek seviye (Path of Building 2: getGrantedSkillLevel). Karakter seviyesi yoksa None."""
        info = {int(k): v for k, v in (gem['effects'][0].get('info') or {}).items()} if gem['effects'] else {}
        if len(info) == 1:
            return next(iter(info))
        if not char.get('level'):
            return None
        able = lambda lv: (info[lv].get('levelRequirement') or 0) <= char['level'] and not any(char.get(key) is not None and (self.gem_need(gem, lv, (gem.get('req') or {}).get(word)) or 0) > char[key] for word, key in self.ATTRS)
        return max((lv for lv in info if lv <= cap and able(lv)), default=min(info, default=None))

    def source_level(self, p, load, char):
        """{'level', 'src', 'by'}. src: gem (kendi yazılı seviyesi) · item (eşyanın satırı) · range (eşya bir aralık veriyor, değeri yazılmamış) · char (pasif / Ascendancy: karakter seviyesiyle) · fixed (tek seviyeli) · unknown."""
        gem, by = self.d.gems[p['s']['gem']], p.get('by') or ''
        if p.get('level'):
            return {'level': p['level'], 'src': 'gem', 'by': ''}
        if gem['effects'] and len(gem['effects'][0].get('info') or {}) == 1:
            return {'level': int(next(iter(gem['effects'][0]['info']))), 'src': 'fixed', 'by': by}
        plain = p['s'].get('plain') or p['s']['name']
        for item in self.d.worn(load) + self.d.worn(load, True) if not p.get('host') else ():
            for line in item['lines']:
                found = _granting(line)
                if not found or found.group(4).strip() != plain or by and by != item['name']:
                    continue
                if item['slot'] == 'tree':
                    return {'level': self.highest(gem, gem.get('maxLevel') or 20, char), 'src': 'char', 'by': item['name']}
                if found.group(3):
                    return {'level': self.highest(gem, int(found.group(3)), char) or int(found.group(3)), 'src': 'item', 'by': item['name']}
                return {'level': None, 'src': 'range' if found.group(2) else 'unknown', 'by': item['name'], 'cap': int(found.group(2)) if found.group(2) else None}
        return {'level': None, 'src': 'unknown', 'by': by}

    @staticmethod
    def inner_level(p, count):
        """Support'un içindeki ayrı skill'in seviyesi: birden çok seviyesi varsa takılı olduğu gem'in seviyesini kopyalar, tek seviyesi varsa sabittir."""
        if count <= 1:
            return {'level': 1, 'src': 'fixed', 'by': ''}
        host = p.get('lv') or {'level': p.get('level'), 'src': 'gem', 'by': ''}
        return {'level': host['level'], 'src': 'host', 'by': p['s']['name'], 'of': host}

    def available(self, p, load, char, skills, everyone):
        """Skill şu an kullanılabilir mi: {'state', 'code', 'why': (tr, en)}.
        ready: aktif · cond: koşullu · blocked: kullanılamaz · user: kullanıcı kapattı · planned: karakterin seviyesi henüz yetmiyor · unknown: karar için bilgi eksik. Bilinmeyen, karşılanmış sayılmaz ama skill'i de kapatmaz."""
        s, gem, say = p['s'], self.d.gems[p['s']['gem']], lambda state, code, tr, en: {'state': state, 'code': code, 'why': (tr, en)}
        name, need = s['name'], s['weapon']
        if p.get('off'):
            return say('user', 'user', f'{name} skill\'ini sen kapattın.', f'You switched {name} off.')
        got = self.d.wield(s, load) if need and s.get('who') != 'minion' else 'yes'
        if got not in ('yes', 'set2') and load['main']:
            return say('blocked', 'weapon', f'{name} için {need} gerekiyor; takılı silah {load["main"]["type"]}.', f'{name} needs {need}; the weapon you hold is {load["main"]["type"]}.')
        level, own = p.get('level'), p.get('owned') or p.get('by') or p.get('host')          # içe aktarılan ve eşyanın verdiği skill'de seviye / nitelik şartını biz yeniden yargılamayız
        info = (gem['effects'][0].get('info') or {}).get(str(level)) or {} if gem['effects'] else {}
        if char.get('level') and not own and (info.get('levelRequirement') or 0) > char['level']:
            return say('planned', 'level', f'{level}. seviye {name} gem\'i için karakter seviyesi {info["levelRequirement"]} gerekir; seninki {char["level"]}.', f'A level {level} {name} gem needs character level {info["levelRequirement"]}; yours is {char["level"]}.')
        for word, key in self.ATTRS:
            ask = self.gem_need(gem, level, (gem.get('req') or {}).get(word))
            if ask and char.get(key) is not None and ask > char[key]:
                return say('cond' if own else 'blocked', 'attr', f'{level}. seviye {name} yaklaşık {ask} {word} ister; seninki {char[key]}.', f'A level {level} {name} needs about {ask} {word}; you have {char[key]}.')
        if got not in ('yes', 'set2'):
            return say('unknown', 'noweapon', f'{name} için {need} gerekiyor; silah seçilmedi.', f'{name} needs {need}; no weapon is chosen.')
        home = next((x['s'] for x in everyone if x['s']['name'] == p['host'] and not x.get('host')), {}) if p.get('host') else s
        if home.get('spirit') and char.get('spirit') is not None:                # içindeki skill, meta gem açık kalamıyorsa çalışamaz
            total = sum(x['s'].get('spirit') or 0 for x in everyone if not x.get('host') and not x.get('off'))
            if total > char['spirit']:
                return say('cond', 'spirit', f'Spirit ayıran skill\'lerin toplamı {total}, elindeki {char["spirit"]}: hepsi aynı anda açık kalamaz.', f'Your Spirit skills reserve {total} in total and you have {char["spirit"]}: they cannot all be active.')
        if got == 'set2':
            return say('cond', 'set2', f'{name} 2. silah setiyle kullanılır; set değiştirmen gerekir.', f'{name} works with weapon set 2; you have to swap.')
        if not s['tier'] and not own and not any(row['id'] == s['id'] for row, _, cat in skills if cat == 'granted'):
            return say('cond', 'giver', f'{name} gem olarak takılmaz; onu veren eşya ya da pasif gerekir.', f'{name} is not a socketable gem; you need the item or passive that grants it.')
        if s['use'] == 'triggered':
            return say('cond', 'trigger', f'{name} skill\'ini sen kullanmazsın; tetikleyicisi çalışınca devreye girer.', f'You do not use {name} yourself; it fires when its trigger happens.')
        return say('ready', '', '', '')

    def dark(self, x, load, char, skills, lang):
        """Kapalı skill'in satırı: seçimin ve support'ları durur, ama şu an hiçbiri işlemez."""
        t, row = (lambda tr, en: en if lang == 'en' else tr), self.skill(x['pick'], load, char, skills, lang, light=True)
        name, by = row['name'], x['by']
        row['role'] = x['pick']['role']                          # kapalı skill'e görev tahmin edilmez, yalnız senin seçtiğin yazar
        if x.get('say'):                                        # kural değil; silah, seviye, nitelik ya da kullanıcının kendi seçimi
            why = t(*x['say']) if x['why'] != 'host' else t(f'Onu kullanan {x["host"]} kapalı.', f'{x["host"]}, which uses it, is off.')
            idle = t(f'{name} şu an kullanılamadığı için bir fayda sağlamıyor.', f'It gives no benefit now, because {name} cannot be used.')
            return {**row, 'status': row['status'] if x['why'] == 'weapon' and row['status'] != 'giver' else 'no' if x['why'] == 'weapon' else 'shut', 'carries': [], 'wasted': {}, 'off': {'by': '', 'why': why, 'line': None, 'kind': x['why']},
                    'supports': [{**s, 'fit': 'no' if s['bad'] else 'off', 'fitWhy': idle, 'weak': ''} for s in row['supports']]}
        why = {'spirit': t(f'{x["pick"]["s"].get("spirit")} Spirit ayırır; {by} yüzünden Spirit\'in yok.', f'It reserves {x["pick"]["s"].get("spirit")} Spirit, and {by} leaves you with none.'),
               'granted': t(f'Onu bir eşya veriyor; {by} eşyaların verdiği skill\'leri yasaklıyor.', f'An item grants it, and {by} forbids skills granted by equipment.'),
               'type': t(f'{by} bu tür skill\'leri yasaklıyor.', f'{by} forbids this kind of skill.'),
               'ammo': t(f'{name} mermi (Ammunition) yükleyip ateşler; {by} bunu yasaklıyor.', f'{name} loads and fires Ammunition; {by} forbids that.'), 'host': t(f'Onu kullanan {x["host"]} kapalı.', f'{x["host"]}, which uses it, is off.')}[x['why']]
        idle = t(f'{name} kapalı olduğu için şu an aktif bir fayda sağlamıyor.', f'It gives no active benefit now, because {name} is off.')
        return {**row, 'status': 'shut', 'carries': [], 'wasted': {}, 'off': {'by': by, 'why': why, 'line': self.ix.row(x['line'], lang, by), 'kind': x['why']}, 'supports': [{**s, 'fit': 'no' if s['bad'] else 'off', 'fitWhy': idle, 'weak': '' if s['bad'] else idle} for s in row['supports']]}

    def extras(self, request):
        """Atölyede yuvası olmayan ama satırları seni etkileyen parçalar (Build Çözümleyici: jewel, üçüncü yüzük, elle yazılmış satırlar). Flask ve charm sürekli açık değildir, buraya girmez."""
        out = []
        for row in [r for r in request.get('extras') or [] if isinstance(r, dict)][:40]:
            lines = [str(line)[:300] for line in row.get('lines') or [] if isinstance(line, str)][:40]
            if lines and row.get('kind') not in ('flask', 'charm'):
                name = str(row.get('name') or row.get('base') or row.get('kind') or '')[:80]
                out.append({**self.passive(name, lines, 'unique:' + name if 'unique:' + name in self.ix.sources else ''), 'slot': 'jewel'})
        return out

    def socket_lines(self, picks):
        return [(self.d.gems[i]['name'], line) for p in picks for i in p['supports'] if i in p['s']['supports'] for line in relevance.lines(self.d.gems[i])]

    def left(self, char, taken):
        """Kalan pasif puanı; toplamı yazılmadıysa None."""
        nodes = self.d.tree.get('nodes') or {}
        return max(0, char['points'] - sum(not nodes[i].get('a') for i in taken)) if char.get('points') else None

    def analyse(self, request, ideas=True):
        """POST /api/bench: {loadout, char, skills, nodes, style, lang} -> bütün panellerin verisi. ideas=False: öneriler hesaplanmaz (Build Çözümleyici); istekteki `brief` de aynı işi görür (eşya danışmanının kıyas build'leri)."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        t = lambda tr, en: en if lang == 'en' else tr
        load, char, ids, picks, skills, given = self.setup(request, lang)
        worn = self.d.wearing({**load, 'items': [i for i in load['items'] if i['slot'] != 'tree']}, lang)
        rows = [self.skill(p, load, char, skills, lang) for p in picks + given]
        dark = [self.dark(x, load, char, skills, lang) for x in load['shut']]
        perks = rule.perks(self.ix, [*(i['source'] for i in self.d.worn(load) if i['source'] and i is not load['off']), *ids, *(p['s']['id'] for p in picks + given), *('gem:' + i for p in picks for i in p['supports'])], lang, {'gem:' + i: p['s']['id'] for p in picks for i in p['supports']}, {p['s']['id']: (p.get('lv') or {}).get('level') for p in picks + given})
        for row in rows:                                   # zorunlu olmayan kaynaklar: skill onsuz da çalışır
            row['perks'] = [p for p in perks if row['id'] in (p['id'], p['host'])]
        main = self.main(picks, given, rows, load)
        load['sockets'] = self.sockets(main, picks)
        equip = self.d.gear.check(load, char, lang)
        directions = self.d.directions(load, char, skills, lang) if load['main'] else []
        style = request.get('style') if request.get('style') in discovery.STYLES else ''
        used = style or self.style(main, directions, load, char)
        sources = [i['source'] for i in self.d.worn(load) if i['source'] and i is not load['off']] + [p['s']['id'] for p in picks + given] + ['gem:' + i for p in picks for i in p['supports']]
        warnings = self.ix.localize([w for w in self.ix.check(sources, char) if w['code'] not in ('slot', 'level', 'spirit', 'spirit_total', 'weapon')], lang == 'en')
        notes = self.d.interactions(load, char, lang)
        notes += self.unusable(rows + dark, lang)
        loop = self.loop.plan(load, char, main, skills, lang, [p['s'] for p in picks + given if p['s']['id'] != main['id']]) if main else None
        for a in loop['answers'] if loop else ():            # support kaynağı değiştirebilir (Endurance Charge yerine Rage): cevap skill kartıyla aynıdır
            perk = next((p for p in perks if a.get('bypass') and p['role'] == 'bypass' and main['id'] in (p['id'], p['host'])), None)
            if perk:
                a.update(a=perk['text'], line=perk['line'])
        if loop and main['id'] not in {p['s']['id'] for p in picks}:
            loop['assumed'] = next((p['by'] for p in given if p['s']['id'] == main['id']), '')
        notes += self.drawbacks(load, main, lang)
        checks = self.checks(load, char, main, picks, given, rows, skills, loop, equip, warnings, lang, dark)
        strong = self.strong(load, main, picks + given, rows, loop, lang)
        verdict = self.verdict(load, picks or dark, notes, warnings, checks, loop)
        taken = [(str(x), (self.d.tree.get('nodes') or {}).get(str(x)) or {}) for x in dict.fromkeys(request.get('nodes') or [])]
        out = {'stones': [{'id': i, 'name': n['n']} for i, n in taken if n.get('t') == 'keystone'], 'verdict': verdict, 'worn': worn, 'sets': [{k: p[k] for k in ('set', 'main', 'off', 'ok', 'state', 'wear', 'needs')} for p in equip], 'notes': notes, 'warnings': warnings,
               'skills': [row for _, row in sorted([*((p['at'], row) for p, row in zip(picks + given, rows)), *((x['pick']['at'], row) for x, row in zip(load['shut'], dark))], key=lambda r: r[0])], 'main': main and main['id'], 'damage': self.d.damage(main, load, char) if main else None, 'loop': loop, 'checks': checks, 'strong': strong,
               'graph': self.graph(load, char, main, picks + given, loop, notes, warnings, lang), 'rotations': self.rotations(main, picks + given, rows, loop, load, lang) if main else [],
               'directions': [{k: d[k] for k in ('key', 'name', 'say', 'cls', 'img', 'why')} for d in directions], 'style': used, 'styleChosen': bool(style),
               'mods': self.d.mods(load, skills, lang) if load['main'] else [], 'nodes': ids, 'title': self.d.title(used, main, load, char) if main else ''}
        out['overview'] = self.overview(load, char, main, rows, loop, checks, out['damage'], lang)
        out['needs'] = self.needs(load, char, picks, given, equip)
        out['gates'] = self.gate.worn({'load': load, 'char': char, 'picks': picks, 'given': given, 'main': main}, lang)
        out['ideas'] = self.ideas(load, char, main, picks, given, skills, used, ids, lang, [d['key'] for d in directions[:4]]) if ideas and not request.get('brief') else None
        out['damage'] = out['damage'] and {'types': out['damage']['types']}         # ham ayrıntı iki dillidir; arayüz overview.damage'ı gösterir
        return out

    def main(self, picks, given, rows, load):
        """Ana skill: kullanıcı 'Ana hasar' dediyse o; yoksa seçtiklerinden kendisinin kullandığı ilk hasar skill'i. Eşyanın verdiği skill yalnız başka hasar skill'i yoksa,
        elle kullanılıyorsa (tetiklenen ve sürekli açık duranlar değil) ve silahın hasarını boşa bırakmıyorsa sayılır; o zaman da 'sen seçmedin' denir (loop.assumed)."""
        named = next((p['s'] for p in picks if p['role'] == 'main'), None)
        if any(x['pick']['role'] == 'main' for x in load['shut']):          # seçtiğin ana skill kapalıysa yerine sessizce başkası geçmez
            return None
        hits = [(p, row) for p, row in zip(picks + given, rows) if row['types'] and not self.d.hexes(p['s']) and row['role'] not in ('mobility', 'utility', 'defence')]
        martial = self.d.gear.martial(load['main'])
        return named or next((p['s'] for p, _ in hits if not p.get('by') or not martial or self.d.uses_weapon(p['s'])), None)

    def style(self, main, directions, load, char):
        """Yön seçilmemişse: kuşanımın kendi mekanizması (hasara çeviren satır, dönüşüm); yoksa ana skill'in kendi uyguladığı durum etkisi (Poisonburst -> Poison);
        o da yoksa kuşanımın genel yönü, en sonda ana skill'in metninin en çok değindiği. "Daha hızlı vurur" gibi genel bir satır skill'in mekaniğinin önüne geçmez."""
        key = lambda d: d['key'] if d['key'] in discovery.STYLES else 'bleed'
        if directions and directions[0]['cls'] in ('direct', 'converter'):
            return key(directions[0])
        if main:
            own = {e['event'] for e in self.d.damage(main, load, char)['effects'] if e['from'] in ('skill', 'phantom')} if main['type'] in ('Attack', 'Spell') else set()
            made = next((k for k, rule in discovery.STYLES.items() if rule.get('types') and rule['core'][0] in own), '')
            if made:
                return made
        if directions:
            return key(directions[0])
        if not main:
            return ''
        best = max(discovery.STYLES, key=lambda key: self.d.touch(main, key))
        return best if self.d.touch(main, best) else 'one'

    def costs(self, load, main):
        """[(eşya, satır)]: verdiğin hasarı düşüren bedeller, yalnız bu skill'e işleyenler ("40% less Attack Damage" bir Attack'ı, "reduced Cast Speed" yalnız Spell'i)."""
        types, pools = set(self.d.damage(main, load, {})['types']) if main and main['type'] in ('Attack', 'Spell') else set(), self.d.pools(load)
        kind = main['type'] if main else 'Attack' if self.d.gear.martial(load['main']) else 'Spell'
        out = []
        for name, line in self.loop.own(load):
            cost = linerules.drawback(line)
            named = {k for k in discovery.DAMAGE if re.search(rf'\b{k}\b', line)}
            pool = any(re.search(rf'(?:less|reduced) maximum {p}\b', line) for p in pools)
            if pool or cost == 'offence' and linerules.fits(line, kind, main) and (not named or not types or named & types) and (name, line) not in out:
                out.append((name, line))
        return out

    def drawbacks(self, load, main, lang):
        """Aynı bedeller not olarak: hangi eşya, neyi düşürüyor."""
        t, out = (lambda tr, en: en if lang == 'en' else tr), []
        for name, line in self.costs(load, main):
            slow, who = re.search(r'Speed', line), main['name'] if main else t('saldırıların', 'your attacks')
            out.append({'level': 'risk', 'line': self.ix.row(line, lang, name), 'text': t(f'{name} bedeli: {who} {"yavaşlar" if slow else "zayıflar"}. Eşyanın artısını bununla birlikte değerlendir.',
                                                                                         f'Drawback of {name}: {who} {"gets slower" if slow else "gets weaker"}. Weigh its bonus against this.')})
        return out

    def status(self, s, load, skills):
        found = next(((status, cat) for row, status, cat in skills if row['id'] == s['id']), None)
        if found:
            return found
        if not s['tier']:
            return 'giver', ''
        return ('noweapon' if not load['main'] else 'no'), ''

    def skill(self, pick, load, char, skills, lang, light=False):
        """Skill satırı. light: yalnız takılı support'lar değerlendirilir (Çözümleyici eşya eşya yeniden ölçerken)."""
        s, gem = pick['s'], self.d.gems[pick['s']['gem']]
        n = 1 if lang == 'en' else 0
        status, cat = self.status(s, load, skills)
        if status == 'giver' and pick.get('owned'):                 # içe aktarılan kodda yazarın kendi skill'i: vereni ayrıca sormayız
            status = 'yes'
        damage = self.d.damage(s, load, char) if s['type'] in ('Attack', 'Spell') else {'types': [], 'moved': {}, 'parts': [], 'lines': []}
        mana, price = playloop.cost(gem), self.loop.price(pick, load)
        load.setdefault('prices', {})[s['id']] = price
        role = pick['role'] or self.role(s, cat)
        if not pick['role'] and role == 'burst' and s['type'] in ('Attack', 'Spell') and not damage['types']:        # cooldown'u var diye kendi hasarı olmayan skill büyük vuruş sayılmaz
            role = 'utility'
        supports = []
        taken = {}
        for i in pick['supports']:
            sup = self.d.gems[i]
            why = ''
            unsure = i not in s['supports'] and i in pick.get('unsure', ())
            if i not in s['supports'] and not unsure:
                why = self.misfit(s, sup, lang)
            fit = {'state': 'unsure', 'why': (f'Belirsiz: {s["name"]} için verimizdeki tür listesi bu support\'u göstermiyor, ama bu gem\'in içindeki ya da çağırdığı şeyin kendi kuralı olabilir. Takılamaz diyemeyiz.',
                                              f'Uncertain: the type list we have for {s["name"]} does not include this support, but what sits inside or is summoned by this gem may follow its own rule. We cannot say it does not fit.')[n]} if unsure else {'state': 'no', 'why': ''} if why else self.support_fit(s, sup, damage, [x for x in pick['supports'] if x != i], load, lang)
            family = set(sup.get('family') or [re.sub(r' (?:I{1,3}|IV|V)$', '', sup['name'])])
            clash = next((taken[f] for f in family if f in taken), '')
            taken.update(dict.fromkeys(family, sup['name']))
            if not why and clash:
                why = (f'{clash} ile aynı kategoride; oyun ikisini birden kabul etmez.', f'Same category as {clash}; the game does not allow both.')[n]
            if i in pick.get('via', {}) and not why:
                fit = {**fit, 'why': (fit['why'] + ' ' + (f'Tek başına takılmazdı: {", ".join(pick["via"][i][:3])} skill\'e gereken türü ekliyor.', f'It would not fit alone: {", ".join(pick["via"][i][:3])} adds the type it needs.')[n]).strip()}
            held = (self.ix.sources.get('gem:' + i) or {}).get('spirit')
            if held and load['nospirit'] and not why:
                fit = {'state': 'wasted', 'why': (f'Kendisi {held} Spirit ayırır; {load["nospirit"][0]} yüzünden Spirit\'in yok.', f'It reserves {held} Spirit itself, and {load["nospirit"][0]} leaves you with none.')[n]}
            supports.append({**self.ix.card('gem:' + i, lang), 'gem': i, 'colour': COLOURS.get(sup.get('color'), ''), 'bad': why, 'fit': 'no' if why else fit['state'], 'fitWhy': fit['why'], 'weak': fit['why'] if fit['state'] == 'wasted' and not why else '', 'line': self.ix.row((relevance.lines(sup) or [''])[0], lang)})
        carries = self.d.carries(s, load, damage, lang) if load['main'] and damage['types'] and s.get('who') != 'minion' else []
        when = list(dict.fromkeys(text for f in s['facts'] if f['rel'] in ('requires', 'consumes') and f['event'] not in rules.BROAD and f['conf'] != 'possible' and f['role'] not in (*linerules.SPARE, 'damage') for text in [self.ix.name(f['event'], lang)]))
        hurts = list(dict.fromkeys(self.ix.name(f['event'], lang) for f in s['facts'] if f['rel'] in ('requires', 'consumes') and f.get('role') == 'damage' and f['conf'] == 'text' and f['event'] not in rules.BROAD and not f['event'].startswith('dmg_')))
        apart = list(dict.fromkeys(self.ix.name(e, lang) for b in rule.branches(s) for e in b['need']))      # bağımsız dallar: biri yeter, hepsi birden şart gibi yazılmaz
        if len(apart) > 1:
            when = [f'{" ya da ".join(apart)} (ayrı etkiler, biri yeter)' if lang == 'tr' else f'{" or ".join(apart)} (separate effects, one is enough)', *(w for w in when if w not in apart)]
        # Uyumlu ama bu haliyle boşa giden support'lar: seçici listedeki ⚠ da bu cevabı kullanır (gem kartındaki eşyasız tahmin değil).
        wasted = {i: f['why'] for i in s['supports'] if i in self.d.gems and (f := self.support_fit(s, self.d.gems[i], damage, pick['supports'], load, lang))['state'] == 'wasted'} if damage['types'] and not light else {}
        return {**self.ix.card(s['id'], lang), 'name': s['name'], **({'host': s['host'], 'who': s['who']} if s.get('host') else {}), 'use': s['use'], 'wasted': wasted, 'gemId': s['gem'], 'role': role, 'status': status, 'cat': cat, 'by': pick.get('by', ''), 'types': damage['types'], 'moved': damage['moved'], 'mana': mana and list(mana), 'cost': price and {**price, 'say': self.loop.price_say(s['name'], price, lang)}, 'level': pick.get('level'),
                'attr': max(((v, k) for k, v in (gem.get('req') or {}).items() if v), default=(0, ''))[1], 'supports': supports, 'carries': carries, 'when': when[:4], 'text': [self.ix.row(line, lang) for line in s['text'][:12]],
                'area': any(AREA.search(line) for line in s['text']), 'waits': discovery.waits(s), 'hurts': hurts, 'avail': self.avail(pick, load, lang)}

    @staticmethod
    def avail(pick, load, lang):
        x = (load.get('avail') or {}).get(pick.get('at')) or {'state': 'ready', 'code': '', 'why': None}
        return {'state': x['state'], 'code': x['code'], 'why': x['why'][1 if lang == 'en' else 0] if x['why'] else ''}

    def support_fit(self, s, support, damage, others, load, lang):
        """Takılabilen support bu haliyle İŞE yarıyor mu: 'works' | 'part' (bir alt bileşene) | 'if' (bir durum oluşursa) | 'wasted' | 'open' (veriden okunamaz).
        Teknik uyumluluk ayrı sorudur (misfit). Son hasar türleri Discovery.dealt'ten gelir; öneri listesi de aynı işlevi kullanır."""
        t = lambda tr, en: en if lang == 'en' else tr
        if not damage['types'] and 'Minion' in (s['type'], *s['tags']) and s['use'] == 'persistent':
            named = {k for line in relevance.lines(support) for k in discovery.DAMAGE if re.search(rf'\b{k}\b', line)}
            if not named or named & set(s['tags']):
                return {'state': 'works', 'why': t('Oyunun uyumluluk kuralına göre bu skill\'e takılır; etkisini sen değil minion\'ları alır.', 'By the game\'s compatibility rules it fits this skill; its minions get the effect, not you.')}
            return {'state': 'open', 'why': t(f'Takılır, ama {"/".join(sorted(named))} ile ilgili; minion\'un hangi hasarı verdiğini verimizden kesin okuyamıyoruz.', f'It fits, but it is about {"/".join(sorted(named))}; our data does not say for sure what damage the minion deals.')}
        rows = [line for line in relevance.lines(support) if any(linerules.more_charges(line, k) for k in ('power', 'frenzy', 'endurance'))]
        if rows:                                             # Charge'ı çoğaltan support hasara değil, skill'in Charge kazandırmasına bakar
            gives = [self.ix.name(k, lang) for k in ('power', 'frenzy', 'endurance') if any(f['rel'] == 'produces' and f['event'] == k and f['conf'] == 'text' and f['owner'] == 'player' for f in s['facts'])]
            if gives:
                return {'state': 'works', 'why': t(f'Bu skill {", ".join(gives)} kazandırıyor; support her kazanışta fazladan Charge ihtimali ekler.', f'This skill gives {", ".join(gives)}; the support adds a chance of an extra Charge each time.')}
        if not damage['types']:
            return {'state': 'open', 'why': t('Bu skill kendi hasarını vermiyor; support\'un etkisini metninden oku.', 'This skill deals no damage of its own; read the effect in the support text.')}
        rows, extra = relevance.lines(support), set()
        for i in others:
            if i in self.d.gems:
                extra |= relevance.granted_types(relevance.lines(self.d.gems[i]))
        for line in self.d.contributing(load) if s.get('who') != 'minion' else ():
            turn = linerules.turns(line)
            if turn and set(turn['by']) & set(damage['types']):
                got = re.sub(r' instead of .*', '', line)
                extra |= {kind for word, kind in CONTRIBUTES.items() if word in got.split('Contribute')[1] and any(word[:6] in row for row in rows)}
        deal = self.d.dealt(support, damage, extra)
        if deal['nohit']:
            return {'state': 'wasted', 'why': t('Takılır ama boşa gider: etkisi gerçek bir Hit ister, bu skill ise Hit yapmadan durum etkisi verir.', 'It fits but is wasted: its effect needs a real Hit, and this skill applies its ailment without Hitting.')}
        wants = '/'.join(k for k in discovery.DAMAGE if k in deal['wants'])
        if not deal['ok']:
            return {'state': 'wasted', 'why': t(f'Takılır ama boşa gider: {wants} hasarı ister; bu kuşanımla skill {", ".join(damage["types"])} vuruyor.', f'It fits but is wasted: it wants {wants} damage; with this gear the skill deals {", ".join(damage["types"])}.')}
        source = self.ix.sources.get('gem:' + support['id'])
        lacking = next((f for f in (source or {'facts': []})['facts'] if f['rel'] in ('requires', 'consumes') and f['event'] in rules.RESOURCES and f['conf'] == 'text'), None)
        hits = ', '.join(deal['hits'])
        made = [f'{kind} → {", ".join(to)}' for kind, to in damage['moved'].items() if set(to) & set(deal['hits'])]
        why = t(f'Skill\'in son hasarında {hits} var' + (f' ({made[0]})' if made else '') + '.', f'The final damage of the skill includes {hits}' + (f' ({made[0]})' if made else '') + '.') if hits else ''
        if lacking and not self.loop.makes(s, lacking['event'], load, {}, lang):
            return {'state': 'if', 'why': t(f'{self.ix.name(lacking["event"], lang)} olunca işler; bunu skill\'in kendisi yaratmıyor.', f'Works when there is {self.ix.name(lacking["event"], lang)}; the skill does not create it itself.')}
        if len(deal['parts']) < len(damage['every']) and deal['parts']:
            return {'state': 'part', 'why': (why + ' ' + t(f'Yalnız şu parçaya işler: {", ".join(dict.fromkeys(p["label"] for p in deal["parts"]))}.', f'Works only on this part: {", ".join(dict.fromkeys(p["label"] for p in deal["parts"]))}.')).strip()}
        event = next((key for key, (kinds, how, *_) in rules.INNATE.items() if how == 'buildup' and set(kinds) & set(deal['hits']) and any(key.capitalize()[:6] in row for row in rows)), None)
        if event:
            why += t(f' {self.ix.name(event, lang)} yine de birikerek oluşur, garanti değildir.', f' {self.ix.name(event, lang)} still has to build up; it is not guaranteed.')
        return {'state': 'works', 'why': why or t('Belirli bir hasar türü istemiyor.', 'It does not ask for a certain damage type.')}

    def sockets(self, main, picks):
        """Ana skill'in support satırları: Mana sürdürülebilirliğinde sayılır."""
        mine = next((p for p in picks if main and p['s']['id'] == main['id']), None)
        return [(self.d.gems[i]['name'], line) for i in (mine['supports'] if mine else []) if i in mine['s']['supports'] for line in relevance.lines(self.d.gems[i])]

    def needs(self, load, char, picks, given, equip):
        """Gereksinimler sayı olarak: {level, str, dex, int, spirit: {need, have}}. Karşılaştırma ekranı farkı buradan yazar."""
        out = {'level': {'need': max([i['level'] or 0 for i in [*(load[p] for p in discovery.SLOT_PARTS), *load['items']] if i] + [0]), 'have': char.get('level')}}
        out.update({k: {'need': v['need'], 'have': v['have']} for k, v in self.attributes(load, char, picks, equip).items()})
        need, have, _ = self.spirit(load, char, picks, given)
        out['spirit'] = {'need': need, 'have': have}
        return {k: v for k, v in out.items() if v['need']}

    @staticmethod
    def role(s, cat):
        if cat == 'movement' or 'Travel' in s['tags']:
            return 'mobility'
        if cat == 'defence' or s['type'] == 'Blocking':
            return 'defence'
        if s['use'] != 'used' and s['type'] in ('Attack', 'Spell'):       # tetiklenen ya da sürekli açık skill: yardımcı hasar, senin saldırın değil
            return 'utility'
        if s['use'] == 'buff' or cat in ('curse', 'buff', 'spirit') or s['type'] not in ('Attack', 'Spell', 'Minion'):
            return 'utility'
        if discovery.waits(s) or s['type'] in ('Attack', 'Spell') and s['cooldown']:
            return 'burst'
        return 'resource' if cat == 'producer' else 'main'

    def misfit(self, s, support, lang):
        """Support bu skill'e neden takılamaz: oyun verisindeki tür kuralı (fitrules) ve support'un kendi "Supports ..." cümlesi."""
        text = next((e.get('description') or '' for e in support['effects']), '')
        says = re.match(r'(Supports? .+?[.,;])', text)
        rule, n = fitrules.refusal(self.fits, s['gem'], support['id']), 1 if lang == 'en' else 0
        quote = (says.group(1).rstrip(',;.') if says else text[:160])
        return ((fitrules.say(s['name'], *rule, n) + ' ') if rule else '') + (f'Metni: “{quote}”.', f'Its text: “{quote}”.')[n]

    def unusable(self, rows, lang):
        n, out = 1 if lang == 'en' else 0, []
        say = lambda level, *text: out.append({'level': level, 'text': text[n], 'line': None})
        for row in rows:
            name, need = row['name'], row.get('weapon', '')
            if row['status'] == 'shut' and not row['off']['by']:
                say('info' if row['off']['kind'] == 'user' else 'conditional', *[row['off']['why']] * 2)
            elif row['status'] == 'shut':
                say('block', f'{name} şu an kullanılamaz. {row["off"]["why"]} Seçimin silinmedi: {row["off"]["by"]} kalkınca geri gelir.', f'{name} cannot be used now. {row["off"]["why"]} Your pick is kept: it returns when {row["off"]["by"]} is gone.')
            elif row['status'] == 'noweapon':
                say('conditional', f'{name} için silah seçmelisin: {need}.', f'{name} needs a weapon: {need}.')
            elif row['status'] == 'no':
                say('block', f'{name} bu silahla kullanılamaz; istediği: {need}.', f'{name} cannot be used with this weapon; it needs: {need}.')
            elif row['status'] == 'set2':
                say('conditional', f'{name} 2. silah setiyle kullanılır; set değiştirmen gerekir.', f'{name} works with weapon set 2; you have to swap.')
            elif row['status'] == 'giver':
                say('conditional', f'{name} gem olarak takılmaz; onu veren eşya ya da pasif gerekir.', f'{name} is not a socketable gem; you need the item or passive that grants it.')
            elif row['status'] != 'yes':
                part = {'Shield': ('kalkan', 'a shield'), 'Buckler': ('buckler', 'a buckler'), 'dual': ('iki silah', 'two weapons')}.get(row['status'], (need, need))
                say('conditional', f'{name} ek bir parça ister: {part[0]}.', f'{name} needs another piece: {part[1]}.')
            for sup in row['supports']:
                if sup['bad']:
                    say('block', f'{sup["name"]}, {name} skill\'ine takılamaz. {sup["bad"]}', f'{sup["name"]} does not fit {name}. {sup["bad"]}')
        return out

    # --- eksikler ---
    def spirit(self, load, char, picks, given):
        """(gereken, elde kalan ya da None, azaltan satır): support'ların Spirit'i dahil. Yalnız gerçekten açılabilen skill'ler sayılır; Spirit'i yok eden kural varsa havuz 0'dır."""
        if load.get('nospirit'):
            return 0, 0, None
        need = sum(p['s'].get('spirit') or 0 for p in picks + given if not p.get('host')) + sum(self.ix.sources['gem:' + i].get('spirit') or 0 for i in self.plugs(picks))
        have, on = char.get('spirit'), self.d.gear.effects(load, ('main', 'off'))
        if have is not None and 'spirit' in on:
            have = round(have * (1 - int(rules.EQUIP['spirit'].search(on['spirit'][1]).group(1)) / 100))
        return need, have, on.get('spirit')

    def attributes(self, load, char, picks, equip):
        """{str|dex|int: {need, have, who}}: eşyaların en yükseği ile support'ların toplamından büyük olanı."""
        out = {}
        names = {label: key for key, label in gearrules.ATTRIBUTES}
        def ask(key, need, who):
            if need and need > out.get(key, {'need': 0})['need']:
                out[key] = {'need': need, 'have': char.get(key), 'who': who}
        for part in equip:
            for row in part['needs']:
                ask(names[row['attr']], row['need'], row['item'])
        for i in load['items']:
            for key, _ in gearrules.ATTRIBUTES:
                ask(key, i['req'].get(key, 0), i['name'])
        total = {}
        for i in self.plugs(picks + [x['pick'] for x in load.get('shut', ()) if x['pick']['supports']]):          # kapalı skill'in support'u da takılı durur: niteliğini ister
            key = COLOURS.get(self.d.gems[i].get('color'))
            if key:
                total[key] = total.get(key, 0) + 5
        for key, need in total.items():
            ask(key, need, "Support'lar")
        return out

    def checks(self, load, char, main, picks, given, rows, skills, loop, equip, warnings, lang, dark=()):
        """Eksikler listesi: motorun tamlık satırları + kullanıcının bütün seçimine bakan satırlar."""
        t, dark = (lambda tr, en: en if lang == 'en' else tr), list(dark)
        out = {}
        put = lambda key, name, state, text, line=None: out.__setitem__(key, {'key': key, 'name': name, 'state': state, 'text': text, 'line': line})
        if main:
            for row in self.loop.complete(load, char, main, skills, loop, equip, warnings, [], lang)['rows']:
                out[row['key']] = {**row, 'line': None}
        else:
            put('main', t('Ana hasar', 'Main damage'), 'missing', t('Henüz hasar veren bir skill seçmedin.', 'You have not picked a skill that deals damage yet.'))
        if not load['main']:
            put('weapon', t('Silah', 'Weapon'), 'missing', t('Silah seçilmedi. Skill\'lerin çoğu ve hasarın kaynağı buna bağlı.', 'No weapon yet. Most skills and the source of your damage depend on it.'))
        elif any(row['status'] in ('no', 'Shield', 'Buckler', 'dual') for row in rows + dark):
            put('weapon', t('Silah uyumu', 'Weapon match'), 'missing', ', '.join(f'{row["name"]} ({row.get("weapon", "")})' for row in rows + dark if row['status'] in ('no', 'Shield', 'Buckler', 'dual')))
        need, have, less = self.spirit(load, char, picks, given)
        half = '' if not less else t(f' ({less[0]["name"]} azalttıktan sonra)', f' (after {less[0]["name"]} lowers it)')
        if load['nospirit']:
            by, held = load['nospirit'][0], [x['pick']['s']['name'] for x in load['shut'] if x['why'] == 'spirit']
            put('spirit', 'Spirit', 'missing' if held else 'ok', t(f'{by} yüzünden Spirit\'in yok. ', f'{by} leaves you with no Spirit. ') + (t(f'Bu yüzden kapalı olanlar: {", ".join(held)}.', f'Off because of it: {", ".join(held)}.') if held else t('Spirit ayıran bir skill\'in de yok.', 'You use no skill that reserves Spirit either.')), self.ix.row(load['nospirit'][1], lang, by))
        elif not need:
            put('spirit', 'Spirit', 'ok', t('Seçtiklerin Spirit ayırmıyor.', 'Your picks reserve no Spirit.'))
        elif have is None:
            put('spirit', 'Spirit', 'unknown', t(f'{need} Spirit gerekiyor; seninkini yazmadın.', f'You need {need} Spirit; you did not enter yours.'))
        else:
            put('spirit', 'Spirit', 'ok' if have >= need else 'missing', t(f'{need} gerekiyor, {have} var{half}.', f'You need {need} and have {have}{half}.'))
        wants = self.attributes(load, char, picks, equip)
        label = dict(gearrules.ATTRIBUTES)
        short = [k for k, v in wants.items() if v['have'] is not None and v['have'] < v['need']]
        open_ = [k for k, v in wants.items() if v['have'] is None]
        say = lambda keys: ', '.join(f'{wants[k]["need"]} {label[k]} ({t(wants[k]["who"], wants[k]["who"].replace("Support" + chr(39) + "lar", "Supports"))})' + (t(f', sende {wants[k]["have"]}', f', you have {wants[k]["have"]}') if wants[k]['have'] is not None else '') for k in keys)
        blind = [part for part in equip if part['wear'] == 'unknown']
        put('attribute', t('Nitelik gereksinimleri', 'Attribute requirements'), 'missing' if short else 'unknown' if open_ or blind else 'ok',
            say(short) if short else say(open_) + t(' gerekiyor; niteliğini yazmadın.', ' needed; you did not enter your attributes.') if open_ else
            t('Silahın seviye gereksinimi doğrulanamadı; seviyeni yazmadın.', 'The level requirement of the weapon could not be verified; you did not enter your level.') if blind and not char.get('level') else
            t('Silahın gereksinimi verimizde yok, oyunda bak.', 'We have no requirement for this weapon, check in game.') if blind else
            t('Bilinenler karşılanıyor. Skill gem\'lerin seviyeye bağlı gereksinimi verimizde yok.', 'The known ones are met. We do not have the level based requirement of skill gems.') if wants else t('Eşya ve support\'lar nitelik istemiyor.', 'Items and supports need no attributes.'))
        moves = [row['name'] for row in rows if row['role'] == 'mobility']
        could = [s['name'] for s, status, cat in skills if cat == 'movement' and status == 'yes']
        if main or moves:
            put('move', t('Hareket', 'Movement'), 'ok' if moves else 'missing', ', '.join(moves) if moves else t('Hareket skill\'i seçmedin.', 'You picked no movement skill.') + (t(' Bu silahla olanlar: ', ' With this weapon you could use: ') + ', '.join(could[:3]) + '.' if could else ''))
        area = [row['name'] for row in rows if row['area'] and row['types'] and row['status'] in ('yes', 'set2')]
        if area:
            put('clear', t('Alan temizleme', 'Clearing packs'), 'conditional', t(f'Alana vuran seçimlerin: {", ".join(area)}. Yeterli mi, oyunda görülür.', f'Your area skills: {", ".join(area)}. Only the game shows whether that is enough.'))
        guard = [row['name'] for row in rows if row['role'] == 'defence']
        if guard and main:
            out['defence'] = {**out['defence'], 'state': 'conditional', 'text': ', '.join(guard) + '. ' + (out['defence']['text'] if out['defence']['state'] != 'missing' else '')}
        for row in out.values():
            if row['state'] in ('missing', 'unknown') and not (row['key'] == 'spirit' and load['nospirit']) and (row['key'] != 'boss' or loop and loop['missing']):
                row['solve'] = list(SOLVE.get(row['key'], ()))
        order = {'missing': 0, 'unknown': 1, 'conditional': 2, 'ok': 3}
        return sorted(out.values(), key=lambda row: order[row['state']])

    def verdict(self, load, picks, notes, warnings, checks, loop):
        if not picks and not any(load[p] for p in discovery.SLOT_PARTS) and not load['items']:
            return 'empty'
        levels = {w['level'] for w in warnings} | {n['level'] for n in notes}
        states = {row['state'] for row in checks}
        if 'block' in levels:
            return 'incompatible'
        if any(w['code'] == 'damage_not_hit' for w in warnings):
            return 'experimental'
        if 'missing' in states or loop and loop['missing'] or any(w['code'] == 'no_doer' for w in warnings):
            return 'missing'
        return 'conditional' if states - {'ok'} or levels & {'conditional', 'uncertain', 'risk'} else 'meets'

    # --- güçlü yönler ---
    def pairs(self, chosen):
        """Seçilen parçalar arasındaki gerçek bağlar: [(a, b, link)]. Ortak etiket bağ değildir (Index.link)."""
        out = []
        for a in chosen:
            for b in chosen:
                if a is b or 'support' in (a['kind'], b['kind']) and not self.ix.fits(a['id'], b['id']):
                    continue
                link = self.ix.link(a['id'], b['id'])
                if link and any(x.get('who') == 'minion' for x in (a, b)) and (link['event'] in rules.RESOURCES or link['rel'] in ('triggers_on', 'fills')):
                    continue                            # "you Freeze" minion'un Freeze'iyle çalışmaz; onun topladığı kaynak da sende birikmez
                if link and link['event'] not in rules.BROAD:
                    out.append((a, b, link))
        return out

    def chosen(self, load, picks):
        ids = [i['source'] for i in self.d.worn(load)]
        rows = [self.ix.sources[i] for i in dict.fromkeys(ids) if i in self.ix.sources]
        return rows + list({p['s']['name']: p['s'] for p in picks if p['s']['id'] in self.ix.sources and p['s']['id'] not in ids}.values())

    def strong(self, load, main, picks, rows, loop, lang):
        t = lambda tr, en: en if lang == 'en' else tr
        out, scale = [], self.d.scaling(load)
        for source, line, kind, pool in scale:
            users = [row['name'] for row in rows if any(c['state'] == 'yes' and c['line'][0] == line for c in row['carries'])]
            if users:
                out.append({'cls': 'direct', 'text': t(f'Maksimum {pool} büyüdükçe {", ".join(users)} her vuruşta daha çok {kind} hasar ekler.', f'The more maximum {pool}, the more {kind} damage {", ".join(users)} adds to every hit.').replace('  ', ' '), 'line': self.ix.row(line, lang, source)})
            feeds = [(name, text) for name, text in self.d.lines(load) if (m := gearrules.POOL_ADD.search(text)) and m.group(1) == pool and text.startswith('+')]
            for name, text in feeds[:3]:
                out.append({'cls': 'supporting', 'text': t(f'{name} maksimum {pool} veriyor; {source} bunu hasara çeviriyor.', f'{name} gives maximum {pool}; {source} turns it into damage.'), 'line': self.ix.row(text, lang, name)})
        for row in rows:
            for c in row['carries']:
                if c['state'] == 'yes' and not c['scale']:
                    out.append({'cls': 'converter', 'text': f'{row["name"]}: {c["why"]}', 'line': c['line']})
        chosen = self.chosen(load, picks)
        for a, b, link in self.pairs(chosen):
            cls = self.ix.relation(link, (), [s['id'] for s in chosen])
            if cls in ('direct', 'indirect', 'supporting', 'conditional'):
                out.append({'cls': cls, 'text': self.ix.say(link, link['made'].get('via') or a['name'], link['used'].get('via') or b['name'], lang), 'line': self.ix.row(link['made']['line'], lang, a['name']), 'when': self.ix.when(link['when'], lang)})
        order = ('direct', 'converter', 'supporting', 'indirect', 'conditional')
        seen = {}
        for row in sorted(out, key=lambda r: order.index(r['cls'])):
            seen.setdefault(row['text'], row)
        return list(seen.values())[:12]

    # --- genel bakış ---
    def overview(self, load, char, main, rows, loop, checks, damage, lang):
        t = lambda tr, en: en if lang == 'en' else tr
        by = {row['key']: row for row in checks}
        scale = [{'text': t(f'Maksimum {pool} → ek {kind} hasar', f'Maximum {pool} → added {kind} damage').replace('  ', ' '), 'line': self.ix.row(line, lang, source)} for source, line, kind, pool in self.d.scaling(load)]
        hits = {k for k in (damage or {}).get('types', [])}
        for name, line in self.d.lines(load):
            found = re.search(r'increased (?:(Physical|Fire|Cold|Lightning|Chaos|Elemental|Melee|Attack|Projectile|Spell) )?Damage\b|Critical|(?:Attack|Cast) Speed', line)
            if found and not re.search(r'reduced|taken|Allies|Minion', line) and not linerules.drawback(line) and (not main or linerules.fits(line, main['type'], main)) and (not found.group(1) or found.group(1) in hits or found.group(1) not in discovery.DAMAGE):
                scale.append({'text': '', 'line': self.ix.row(line, lang, name)})
        # Düşmanın direncini / zırhını aşan satır saldırıdır; vurduğun türle ilgiliyse burada görünür.
        for name, line in self.loop.own(load):
            named = [k for k in discovery.DAMAGE if re.search(rf'\b{k}\b', line)] or (list(discovery.ELEMENTAL) if re.search('Elemental|Resist', line) else ['Physical'])
            if linerules.role(line) == 'pierce' and set(named) & hits:
                scale.append({'text': '', 'kind': 'pierce', 'line': self.ix.row(line, lang, name)})
        # Bedel, geldiği eşyanın artısının hemen altında durur; liste kısalırken düşmez.
        scale = [row for i, row in enumerate(scale) if row['line'] not in [r['line'] for r in scale[:i]]]
        bad = [(name, {'text': t('Bedeli', 'Drawback'), 'kind': 'cost', 'line': self.ix.row(line, lang, name)}) for name, line in self.costs(load, main)][:4]
        scale = scale[:8 - len(bad)]
        for name, row in bad:
            at = max((i for i, r in enumerate(scale) if r['line'][2] == name), default=len(scale) - 1)
            scale.insert(at + 1, row)
        guard, void, laws = [], {}, self.d.laws(load)
        for name, line in self.loop.own(load):
            if linerules.role(line) == 'guard':
                law = self.d.outlawed(line, linerules.purpose(line), laws)          # Chaos Inoculation'da +maksimum Life seni korumaz
                (void.setdefault(law, []) if law else guard).append({'line': self.ix.row(line, lang, name)})
        void = [{'by': by, 'rule': self.ix.row(rule, lang, by), 'lines': [r['line'] for r in rows]} for (by, rule), rows in void.items()]
        return {'damage': None if not damage or not damage['types'] else {'types': damage['types'], 'known': damage['known'], 'parts': damage['parts'], 'weapon': damage['weapon'], 'added': damage['added'], 'lines': [self.ix.row(line, lang, name) for name, line in damage['lines']],
                                                                        'effects': [{'name': e['name'], 'ok': e['ok'], 'text': e['text'][1 if lang == 'en' else 0]} for e in damage['effects']]},
                'scale': scale[:8], 'defence': guard[:8], 'void': void, 'mana': [a for a in (loop or {}).get('answers', []) if 'Mana' in a['q']], 'gaps': [by[row['key']] for row in checks if row['state'] == 'missing']}

    # --- mekanik grafiği ---
    def graph(self, load, char, main, picks, loop, notes, warnings, lang):
        """{'nodes': [{id, kind, name, card?}], 'edges': [...]}. deep: ana zincirin dışındaki bağ; istenince gösterilir."""
        t = lambda tr, en: en if lang == 'en' else tr
        nodes, edges = {}, []
        named = {s['name']: s for s in self.chosen(load, picks)}

        def node(name, kind=''):
            if name not in nodes:
                s = named.get(name)
                nodes[name] = {'id': name, 'name': name, 'kind': kind or ('triggered' if s and s['kind'] == 'skill' and s.get('use') == 'triggered' else s['kind'] if s else 'event')}
                if s:
                    nodes[name]['card'] = self.ix.card(s['id'], lang)
            return name

        def edge(a, b, cls, why, conf='text', line=None, when=(), clash='', deep=False, tie='boost'):
            # tie: ilişkinin ne yaptığı (boost, make, spend, convert, trigger, need, support); cls rengi ve kesinliği söyler.
            if a != b and not any(e['from'] == a and e['to'] == b for e in edges):
                edges.append({'from': node(a), 'to': node(b), 'cls': 'unverified' if conf == 'verify' else cls, 'why': why, 'conf': conf, 'line': line, 'when': list(when), 'clash': clash, 'deep': deep, 'tie': tie})

        for source, line, kind, pool in self.d.scaling(load)[:2]:
            top = t(f'Maksimum {pool}', f'Maximum {pool}')
            for name, text in self.d.lines(load):
                found = gearrules.POOL_ADD.search(text)
                if found and found.group(1) == pool and text.startswith('+'):
                    edge(name, top, 'resource', t(f'{pool} veriyor. Kendisi hasar değildir.', f'It gives {pool}. That is not damage by itself.'), 'text', self.ix.row(text, lang, name), tie='make')
        # İki elli silahı tek ele indiren parça (Giant's Blood) yan eli mümkün kılar: zincirin gerçek bir halkasıdır.
        for hands in gearrules.SETS:
            big, other = (load.get(h) for h in hands)
            gift = big and other and self.d.gear.effects(load, hands).get('one_hand')
            if gift and big['type'] in gearrules.ONE_HANDED:
                edge(gift[0]['name'], big['name'], 'direct', t(f'{big["name"]} tek elde taşınır; {other["name"]} bu sayede yan ele takılabilir.', f'{big["name"]} is held in one hand, so {other["name"]} fits in the off hand.'), 'text', self.ix.row(gift[1], lang, gift[0]['name']), tie='need')
        kinds = {'scales': 'direct', 'produces': 'direct', 'fills': 'resource', 'consumes': 'resource'}
        ties = {'scales': 'boost', 'produces': 'make', 'fills': 'make', 'consumes': 'spend', 'triggers_on': 'trigger', 'requires': 'need'}
        for e in (loop or {}).get('edges', []):
            soft = e['when'] or e['conf'] in ('rule', 'possible')
            cls = 'conditional' if soft and e['rel'] in ('produces', 'fills') else kinds.get(e['rel'], 'direct')
            edge(e['from'], e['to'], cls, e['why'], e['conf'], e['line'], e['when'], e['clash'], tie=ties.get(e['rel'], 'boost'))
        if loop and loop['suggested'] and loop['main']:
            suggested = self.ix.sources[loop['main']]
            if suggested['name'] in nodes and 'card' not in nodes[suggested['name']]:
                nodes[suggested['name']].update(kind='skill', card=self.ix.card(suggested['id'], lang), suggested=True)
        for p in picks:
            if not load['main'] or p['s']['type'] not in ('Attack', 'Spell'):
                continue
            damage, deep = self.d.damage(p['s'], load, char), not main or p['s']['id'] != main['id']
            for source, line in damage['lines']:
                turns = next((m for pattern in discovery.ITEM_CONVERT if (m := pattern.search(line))), None)
                if turns and damage['moved']:
                    for kind, to in damage['moved'].items():
                        middle = f'{kind} → {", ".join(to)}'
                        edge(source, middle, 'direct', t('Eşya hasarın türünü çeviriyor.', 'The item changes the damage type.'), 'text', self.ix.row(line, lang, source), deep=deep, tie='convert')
                        edge(middle, p['s']['name'], 'direct', t(f'Skill\'in kendi {kind} hasarı böyle dönüşüyor.', f'This is how the skill\'s own {kind} damage changes.'), 'rule', self.ix.row(line, lang, source), deep=deep, tie='convert')
        chosen = self.chosen(load, picks)
        for a, b, link in self.pairs(chosen):
            cls = self.ix.relation(link, (), [s['id'] for s in chosen])
            look = {'direct': 'trigger' if link['rel'] == 'triggers_on' else 'resource' if link['event'] in rules.RESOURCES else 'direct', 'incompatible': 'conflict', 'conflict': 'conflict', 'unverified': 'unverified', 'conditional': 'conditional', 'missing': 'missing'}.get(cls, 'direct')
            event, when = self.ix.name(link['event'], lang), self.ix.when(link['when'], lang)
            say = self.ix.say(link, link['made'].get('via') or a['name'], link['used'].get('via') or b['name'], lang) + (rule.tail(self.ix, link, [s['id'] for s in chosen], lang) if cls == 'missing' else '')
            deep = bool(loop) and not (main and main['id'] in (a['id'], b['id']))
            edge(a['name'], event, 'conditional' if look == 'conditional' else 'direct', say, link['conf'], self.ix.row(link['made']['line'], lang, a['name']), when, deep=deep, tie='make')
            nodes[event]['res'] = link['event'] in rules.RESOURCES
            edge(event, b['name'], look, say, link['conf'], self.ix.row(link['used']['line'], lang, b['name']), when, deep=deep, tie=ties.get(link['rel'], 'boost'))
        for p in picks:                                          # meta gem -> içindeki skill: her zaman koşullu, çünkü dolma hızını bilmiyoruz
            home = p.get('host') and next((x for x in picks if x['s']['name'] == p['host'] and not x.get('host')), None)
            if home:
                hold = load['avail'][home['at']] if load.get('avail') else {'code': ''}
                edge(home['s']['name'], p['s']['name'], 'missing' if hold['code'] == 'spirit' else 'conditional', self.inside_say(p, home, lang) + (' ' + t(*hold['why']) if hold['code'] == 'spirit' else ''),
                     'text', self.ix.row(next((x for x in home['s']['text'] if 'ocketed' in x), (home['s']['text'] or [''])[0]), lang, home['s']['name']), tie='trigger')
        for p in picks:
            for i in p['supports']:
                s = self.ix.sources['gem:' + i]
                named[s['name']] = s
                if i in p.get('unsure', ()):
                    edge(s['name'], p['s']['name'], 'unverified', t('Uyumluluğu verimizden kesinleşmiyor.', 'Our data cannot settle whether it fits.'), 'verify', self.ix.row((relevance.lines(self.d.gems[i]) or [''])[0], lang, s['name']), deep=True, tie='support')
                    continue
                bad = i not in p['s']['supports']
                edge(s['name'], p['s']['name'], 'conflict' if bad else 'direct', self.misfit(p['s'], self.d.gems[i], lang) if bad else t('Bu skill\'e takılı; oyunun uyumluluk kurallarına göre çalışır.', 'Socketed in this skill; it fits by the game\'s compatibility rules.'),
                     'data', self.ix.row((relevance.lines(self.d.gems[i]) or [''])[0], lang, s['name']), deep=not bad, tie='support')
        for w in warnings:
            if w['level'] in ('block', 'uncertain') and len(w['names']) > 1:
                edge(w['names'][0], w['names'][1], 'conflict' if w['level'] == 'block' else 'unverified', '', 'text', self.ix.row(w['line'], lang) if w.get('line') else None)
                edges[-1]['warn'] = w
        if load['main'] and load['off'] and any(n['level'] == 'block' and load['off']['name'] in n['text'] and load['main']['name'] in n['text'] for n in notes):
            why = next(n['text'] for n in notes if n['level'] == 'block' and load['off']['name'] in n['text'] and load['main']['name'] in n['text'])
            edge(load['main']['name'], load['off']['name'], 'conflict', why)
        for item in self.d.worn(load):                      # hiçbir bağa girmeyen eşya da görünür: "bağlı değil" bilgisi önemlidir
            if item['slot'] != 'tree' and item['name'] not in nodes:
                node(item['name'], 'unique')
                nodes[item['name']]['loose'] = True
        for p in picks:
            if p['s']['name'] not in nodes:
                node(p['s']['name'])
                nodes[p['s']['name']]['loose'] = True
        for miss in (loop or {}).get('missing', []):            # kaynağı isteyen var, üreten yok: kırık halka da çizilir
            burst = self.ix.sources.get(loop['burst'] or '')
            if burst:
                edge(self.ix.name(miss['event'], lang), burst['name'], 'missing', miss['text'], 'text', miss['line'])
                nodes[self.ix.name(miss['event'], lang)]['state'] = 'missing'
        # Düğümün durumu: 'have' seçtiğin parça ya da ondan kesin gelen mekanik, 'suggested' henüz sende olmayan öneri, 'conditional' yalnız koşulla oluşan, 'missing' eksik.
        for n in nodes.values():
            into = [e for e in edges if e['to'] == n['id']]
            n.setdefault('state', 'suggested' if n.get('suggested') else 'have' if n.get('card') else 'conditional' if into and all(e['cls'] in ('conditional', 'unverified') for e in into) else 'have')
        soft = [n['id'] for n in nodes.values() if n['state'] == 'suggested']
        for e in edges:
            e['maybe'] = e['from'] in soft or e['to'] in soft
        for n in nodes.values():                                 # yalnız önerilen parçadan gelen mekanik de henüz yoktur
            into = [e for e in edges if e['to'] == n['id']]
            if not n.get('card') and into and all(e['maybe'] for e in into):
                n['state'] = 'suggested'
        return {'nodes': list(nodes.values()), 'edges': edges}

    def inside_say(self, p, home, lang):
        """Meta gem'in içindeki skill'i kim, ne zaman kullanıyor (metinde Energy geçiyorsa o da söylenir)."""
        name, inner = home['s']['name'], p['s'].get('plain') or p['s']['name']
        if p['s'].get('who') != 'triggered':
            return f'{name} uses {inner}; you do not press it.' if lang == 'en' else f'{inner} skill\'ini {name} kullanır; sen basmazsın.'
        if any('Energy' in x for x in home['s']['text']):
            return f'{name} triggers {inner} once it has enough Energy; you do not press it.' if lang == 'en' else f'{name}, yeterli Energy dolunca {inner} skill\'ini tetikler; sen basmazsın.'
        return f'{name} starts {inner} when its condition is met; you do not press it.' if lang == 'en' else f'{name}, koşulu gerçekleşince {inner} skill\'ini çalıştırır; sen basmazsın.'

    # --- oynanış döngüleri ---
    def rotations(self, main, picks, rows, loop, load, lang):
        """Harita, boss, kaynak, savunma: yalnız seçilen skill'lerden. Boş kalan görev 'missing' olarak yazılır."""
        t = lambda tr, en: en if lang == 'en' else tr
        whole = [row for row in rows if row['status'] in ('yes', 'set2')]
        press = {id(row) for p, row in zip(picks, rows) if self.pressed(p['s'])}
        live = [row for row in whole if id(row) in press]                        # kendiliğinden çalışan skill "kullan" diye önerilmez
        of = lambda *roles: [row for row in live if row['role'] in roles]
        step = lambda row, why: {'id': row['id'], 'name': row['name'], 'img': row.get('img', ''), 'why': why}
        out = []

        reach = playloop.reach(loop['edges'])

        def add(key, name, steps, missing, note=''):
            # Ok yalnız gerçek bağımlılıkta çizilir (döngünün bağları ya da "önce" denen hazırlık); gerisi birbirinden bağımsızdır.
            for i, s in enumerate(steps[1:], 1):
                before = steps[:i]
                s.setdefault('link', 'then' if any(p.get('first') and not s.get('first') and s['id'] == main['id'] or s['name'] in reach.get(p['name'], ()) for p in before) else 'also')
            out.append({'key': key, 'name': name, 'steps': steps, 'missing': missing, 'note': note})

        head = next((row for row in whole if row['name'] == main['name']), None)
        auto = main['use'] == 'triggered'                             # kendiliğinden çalışan ana hasar: basılacak olan o değil, onu çalıştırandır
        area = [row for row in live if row['area'] and row['types'] and not row['waits'] and row['role'] != 'mobility' and not self.d.hexes(self.ix.sources[row['id']])]
        army = main['use'] == 'persistent'                          # sürekli açık minion skill'i: vuran sen değilsin, tekrar basılmaz
        up = [step(head, t('Savaştan önce aç, açık kalır; vuranlar minion\'ların.', 'Turn it on before the fight; it stays on and your minions do the hitting.') if main['type'] == 'Minion' or 'Minion' in main['tags'] else t('Savaştan önce aç, açık kalır.', 'Turn it on before the fight; it stays on.'))] if head and army else []
        up += [{**step(head, t('Command: seçtiğin hedefe yaptırdığın hareket. Metnindeki koşulu oku; kendiliğinden kullanılmaz.', 'Command: the action you order on a target. Read its condition in the text; it is not used by itself.')), 'link': 'then'}] if head and army and 'Command' in main['tags'] else []
        up += [step(head, t(f'Kendiliğinden çalışır: {main.get("host") or t("metnindeki olay", "the event in its text")} başlatır, sen basmazsın.', f'Runs by itself: {main.get("host") or "the event in its text"} starts it, you do not press it.'))] if head and auto else []
        clear = of('clear') or area[:1]
        steps = [dict(s) for s in up] + [step(row, t('Düşman grubuna yaklaş; durduğun yerde vurulma.', 'Close in on the pack; do not stand still.')) for row in of('mobility')[:1]]
        steps += [{**step(row, t('Metni bir alana vurduğunu söylüyor: kalabalığa bunu kullan.', 'Its text hits an area: use this on packs.')), **({'link': 'or'} if i else {})} for i, row in enumerate(clear[:2])]
        gone = [] if clear or army or auto else [t('Alana vuran bir skill seçmedin; kalabalık yavaş temizlenir.', 'You picked no area skill; packs will die slowly.')]
        gone += [] if of('mobility') else [t('Hareket skill\'i yok.', 'No movement skill.')]
        add('map', t('Harita temizleme', 'Map clearing'), steps, gone)
        prep = [row for row in live if row['cat'] in ('curse', 'buff', 'prep') and row['id'] != main['id']]
        aids = [(row, s) for row in live for s in [self.ix.sources[row['id']]] if row not in prep and row['id'] != main['id'] and row['role'] == 'utility' and not row['types'] and s['use'] in ('used', 'buff')]
        steps = [dict(s) for s in up] + [{**step(row, t('Önce bunu aç: sonraki vuruşlar bundan yararlanır.', 'Use it first: the following hits benefit from it.')), 'first': True} for row in prep[:2]]
        steps += [step(row, (t(f'{s["cooldown"]} saniye cooldown\'u var, hazır oldukça kullan. ', f'It has a {s["cooldown"]} second cooldown; use it when ready. ') if s['cooldown'] else '') + ((self.ix.row(s['text'][0], lang)[1] or s['text'][0]) if s['text'] else '')) for row, s in aids[:3]]
        burst = next((row for row in live if loop['burst'] == row['id']), None) or next(iter(of('burst', 'boss')), None)
        if head and not head['waits'] and not army and not auto:
            steps.append(step(head, t('Kaynak beklemeden tekrarladığın vuruş.', 'The hit you repeat without waiting.')))
        if burst and burst['id'] != main['id'] or burst and burst['waits']:
            steps.append(step(burst, t('Dolunca ya da cooldown bitince kullan; sonra ana vuruşa dön.', 'Use it when it is full or off cooldown, then go back to your main hit.')))
        add('boss', t('Boss dövüşü', 'Boss fight'), steps, [m['text'] for m in loop['missing']], '' if burst else t('Büyük tek vuruş (burst) seçmedin; bu zorunlu değil.', 'You picked no burst skill; that is optional.'))
        homes = [(p, row, home) for p, row in zip(picks, rows) if p.get('host') and p['s'].get('who') == 'triggered' and row['status'] in ('yes', 'set2') for home in picks if home['s']['name'] == p['host'] and not home.get('host')]
        if homes:                                                               # meta gem'in içindekiler: basılmaz, neyin başlattığı söylenir
            short = [t(*load['avail'][home['at']]['why']) for _, _, home in homes if load['avail'][home['at']]['code'] == 'spirit']
            add('auto', t('Kendiliğinden çalışanlar', 'Runs by itself'), [step(row, self.inside_say(p, home, lang)) for p, row, home in homes[:6]], list(dict.fromkeys(short)))
        steps = [{'id': s['ids'][0] if s['ids'] else '', 'name': s['name'], 'why': s['text'], 'state': s['role'] == 'state', 'sure': s['sure'], 'suggested': s['suggested'], 'link': 'then' if s['joined'] else 'also',
                  'img': self.ix.sources[s['ids'][0]].get('img', '') if s['ids'] else ''} for s in loop['chain']] if loop['burst'] or len(loop['chain']) > 1 else []
        add('resource', t('Kaynak üretimi', 'Resource generation'), steps, [m['text'] for m in loop['missing']], '' if steps or loop['missing'] else t('Seçtiğin skill\'ler Glory, charge gibi bir kaynak beklemiyor; ayrı bir döngü gerekmiyor.', 'Your skills do not wait for a resource such as Glory or charges; no separate loop is needed.'))
        steps = [step(row, t('Vurulmadan önce kullan.', 'Use it before you get hit.')) for row in of('defence')[:2]] + [step(row, t('Tehlikeden çıkmak için sakla.', 'Keep it to get out of danger.')) for row in of('mobility')[:1]]
        laws = self.d.laws(load)
        guard = [line for _, line in self.loop.own(load) if linerules.role(line) == 'guard' and not self.d.outlawed(line, linerules.purpose(line), laws)]
        add('defence', t('Savunma', 'Defence'), steps, ([] if of('defence') else [t('Savunma skill\'i seçmedin.', 'You picked no defensive skill.')]) + ([] if guard else [t('Eşyalarında ve pasiflerinde savunma satırı yok.', 'Your items and passives have no defensive line.')]))
        return out

    # --- öneriler ---
    def ideas(self, load, char, main, picks, given, skills, style, taken, lang, others=()):
        """Henüz seçilmemiş, bu build'e değen parçalar; her birinin nedeni satırıyla."""
        out = {'items': [], 'weapons': [], 'passives': {'now': [], 'needs': [], 'other': [], 'unfit': []}, 'ascendancies': [], 'skills': [], 'supports': [], 'badSupports': []}
        t = lambda tr, en: en if lang == 'en' else tr
        have = {p['s']['id'] for p in picks + given}
        if not main:
            if load['main'] and style:
                out['skills'] = [{'card': row['card'], 'why': (row['versus'] and [row['versus']] or []) + row['why'][:2], 'but': row['but'][:1]} for row in self.d.rank(load, char, skills, style, lang) if row['card']['id'] not in have][:6]
            return out
        mine = next((p for p in picks if p['s']['id'] == main['id']), {'supports': []})
        used = {i for p in picks for i in p['supports']}
        families = {f for i in mine['supports'] for f in self.d.gems[i].get('family') or [self.d.gems[i]['name']]}
        ctx = {'load': load, 'char': char, 'picks': picks, 'given': given, 'main': main}
        found = self.d.supports(main, load, char, style, lang, self.d.reachable(main, load, char, skills, lang))
        out['supports'] = [row for row in found['good'] if not set(self.d.gems[row['card']['gem']].get('family') or [self.d.gems[row['card']['gem']]['name']]) & families
                           and not (row['card']['gem'] in used and self.d.gems[row['card']['gem']].get('once'))][:6]
        out['badSupports'] = found['bad']
        for row in self.d.items(main, load, char, style, lang):
            item, slot = self.d.item({'name': row['card']['name']}), self.gate.place(row['card'].get('slot') or '')
            wear = self.gate.wear(ctx, item, slot, lang)
            if len(out['items']) < 6 and wear['ok'] is not False and not self.gate.light(ctx, item, slot):
                out['items'].append({'card': row['card'], 'why': [*wear['say'], t('Bu yöne ya da ana skill\'ine değen satırı:', 'Its line that touches this direction or your main skill:')], 'line': row['line']})
        if not load['main'] and main['weapon']:
            out['weapons'] = self.weapons(main, char, style, lang, ctx)
        far = self.distance(char['cls'], taken) if char['cls'] else {}
        owned = {'node:' + i for i in taken}
        own = self.d.context(load, char, [p['s'] for p in picks + given], lang, self.socket_lines(picks))
        out['passives'] = self.d.passive_fit(main, load, char, style, lang, far, own, self.left(char, taken), others, set(taken))
        for row in out['items']:
            row['needs'] = linerules.unmet(row['line'][0], own)
        out['items'].sort(key=lambda row: bool(row['needs']))
        out['ascendancies'] = [{**a, 'nodes': [n for n in a['nodes'] if n['id'] not in owned]} for a in self.d.ascendancies(main, load, char, style, lang)]
        for a in out['ascendancies']:
            for n in a['nodes']:
                n['needs'] = linerules.unmet(n['line'][0], own) if n.get('line') and n['line'][0] else []
        out['ascendancies'] = [a for a in out['ascendancies'] if a['nodes']][:3]
        before, extras = self.d.partners(main, load, skills, lang, style)
        rows = []
        if self.loop_missing(load, char, main, picks + given, skills, lang):
            rows = [{'card': self.ix.card(f['id'], lang), 'why': [f['why']], 'but': []} for f in self.loop_missing(load, char, main, picks + given, skills, lang)]
        for row in before:
            other = next(i for i in row['idea']['ids'] if i != main['id'])
            rows.append({'card': self.ix.card(other, lang), 'why': [row['idea']['say']] if row['idea'].get('say') else [self.ix.say(self.ix.link(*row['idea']['ids']), *(self.ix.sources[i]['name'] for i in row['idea']['ids']), lang)], 'but': []})
        for row in extras:
            rows.append({'card': row['card'], 'why': [row['line'][1] or row['line'][0]], 'but': []})
        seen = set()
        for row in rows:
            if row['card']['id'] not in have and row['card']['id'] not in seen and row['card'].get('tier') and len(out['skills']) < 8:
                seen.add(row['card']['id'])
                out['skills'].append(row)
        return out

    def loop_missing(self, load, char, main, picks, skills, lang):
        """Kaynağı dolduran yoksa ya da ana saldırı öneriyse, onu dolduracak skill'ler (nedeniyle)."""
        plan = self.loop.plan(load, char, main, skills, lang, [p['s'] for p in picks if p['s']['id'] != main['id']])
        return plan['fillers'] if plan['missing'] or plan['suggested'] else []

    def weapons(self, main, char, style, lang, ctx):
        """Ana skill'in istediği türden, bu yöne değen unique silahlar."""
        rows = []
        for name, u in self.d.uniques.items():
            kind = self.d.kinds.get(u['base'], '')
            source = self.ix.sources.get('unique:' + name)
            if not source or discovery.usable(main['weapon'], kind) != 'yes' or char.get('level') and source['level'] > char['level']:
                continue
            weapon = self.d.item({'name': name})
            wear = self.gate.wear(ctx, weapon, 'main', lang)
            if wear['ok'] is False:                                  # seviyenin ya da niteliğin yetmediği silah "takılabilir" diye önerilmez
                continue
            if self.gate.light(ctx, weapon, 'main'):                 # hasarı ne olursa olsun ana skill'i kapatan silah önerilmez
                continue
            load = {'main': weapon, 'off': None, 'main2': None, 'off2': None, 'items': []}
            score = self.d.interest(self.d.damage(main, load, char)['types'], style, weapon, self.d.pools(load), main)
            points = max(((score(line, main['type'] == 'Attack'), line) for line in u['lines']), default=(0, ''))
            if points[0] >= 3:
                rows.append((-points[0], name, {'card': self.ix.card(source['id'], lang), 'why': wear['say'], 'line': self.ix.row(points[1], lang)}))
        return [row for _, _, row in sorted(rows, key=lambda r: r[:2])[:6]]

    # --- eksiğin çözümü ---
    def solve(self, request):
        """{op: 'solve', key, ...build}: bir eksiği kapatabilecek gerçek parçalar. {'key', 'groups': [{kind, rows}]}; her satır kanıtıyla, koşulu ve uzaklığıyla."""
        key, lang = request.get('key'), 'en' if request.get('lang') == 'en' else 'tr'
        if key not in SOLVE:
            return None
        t = lambda tr, en: en if lang == 'en' else tr
        load, char, taken, picks, skills, given = self.setup(request, lang)
        rows = [self.skill(p, load, char, skills, lang) for p in picks + given]
        main = self.main(picks, given, rows, load)
        own = self.d.context(load, char, [p['s'] for p in picks + given], lang, self.socket_lines(picks))
        ctx = {'load': load, 'char': char, 'picks': picks, 'given': given, 'main': main}
        types = self.d.damage(main, load, char)['types'] if main else []
        wants = self.attributes(load, char, picks, self.d.gear.check(load, char, lang)) if key == 'attribute' else {}
        names = [name for k, name in gearrules.ATTRIBUTES if k in wants and (wants[k]['have'] is None or wants[k]['have'] < wants[k]['need'])]

        def read(line):
            """(sıra, etiket, not) ya da None: satır bu eksiği kapatıyor mu."""
            if key in ('mana', 'life'):
                kind = linerules.sustain(line, key.capitalize())
                only = re.search(r'(Physical|Fire|Cold|Lightning|Chaos) (?:Attack )?Damage as', line)
                if not kind or key == 'life' and kind == 'cost' or kind == 'leech' and only and only.group(1) not in types:
                    return None
                row = linerules.SOURCES[kind]
                return {'yes': 0, 'some': 1, 'no': 2}[row[3]] + (kind == 'cost'), row[1 if lang == 'en' else 0], row[5 if lang == 'en' else 4]
            if key == 'defence':
                return (0, '', '') if linerules.role(line) == 'guard' else None
            pattern = {'stun': r'^(?!.*reduced).*Stun Threshold', 'spirit': r'^\+.*\bSpirit\b', 'attribute': rf'^\+.* to (?:.*(?:{"|".join(names) or "$^"})|all Attributes)'}.get(key)
            return (0, '', '') if pattern and re.search(pattern, line) else None

        def best(lines):
            found = [(r[0] + 3 * bool(need), i, line, r, need) for i, line in enumerate(lines) if (r := read(line)) for need in [linerules.unmet(line, own)]]
            return min(found, default=None)

        def items():
            worn, out = {i['slot'] for i in load['items']} | {'weapon', 'offhand'}, []
            for name, u in self.d.uniques.items():
                source, hit = self.ix.sources.get('unique:' + name), best(u['lines'])
                if not source or not hit or u['slot'] in ('flask', 'jewel') or name in {i['name'] for i in self.d.worn(load)} or char.get('level') and source['level'] > char['level']:
                    continue
                item = self.d.item({'name': name})
                wear = self.gate.wear(ctx, item, self.gate.place(u['slot']), lang) if item else {'ok': True, 'say': []}
                if wear['ok'] is False or item and self.gate.light(ctx, item, self.gate.place(u['slot'])):
                    continue
                out.append(((hit[0], u['slot'] in worn, name), {'card': self.ix.card(source['id'], lang), 'line': self.ix.row(hit[2], lang), 'tag': hit[3][1], 'say': ' '.join([hit[3][2], *wear['say']]).strip(), 'needs': hit[4], 'full': u['slot'] in worn}))
            return out

        def passives():
            far, left, out, small = self.distance(char['cls'], taken) if char['cls'] else {}, self.left(char, taken), [], 0
            for i, node in sorted((self.d.tree.get('nodes') or {}).items(), key=lambda row: far.get(row[0], 999)):
                if i in taken or node.get('a') or node.get('t') not in ('notable', 'keystone', 'normal') or far and i not in far:
                    continue
                hit = best(node.get('s') or [])
                if not hit or node['t'] == 'normal' and (small >= 3 or not far):
                    continue
                small += node['t'] == 'normal'
                cost = far.get(i)
                out.append(((bool(left is not None and cost and cost > left), hit[0] * 4 + (cost or 0) / (1 if node['t'] == 'normal' else 2), node['n']), {'node': i, 'name': node['n'], 'cost': cost, 'over': bool(left is not None and cost and cost > left),
                                                                                                          'line': self.ix.row(hit[2], lang), 'tag': hit[3][1], 'say': hit[3][2], 'needs': hit[4]}))
            return out

        def supports():
            mine, out = next((p for p in picks if main and p['s']['id'] == main['id']), None), []
            for i in mine['s']['supports'] if mine else ():
                g = self.d.gems.get(i)
                hit = best(relevance.lines(g)) if g and i not in mine['supports'] and 'gem:' + i in self.ix.sources else None
                if hit and not (char.get('level') and self.ix.sources['gem:' + i]['level'] > char['level']):
                    out.append(((hit[0], g['name']), {'card': self.ix.card('gem:' + i, lang), 'line': self.ix.row(hit[2], lang), 'tag': hit[3][1], 'say': hit[3][2], 'needs': hit[4]}))
            return out

        def skills_():
            have, out = {p['s']['id'] for p in picks + given}, []
            if key in ('feed', 'boss', 'main') and main and (found := self.loop_missing(load, char, main, picks + given, skills, lang)):
                return [((i,), {'card': self.ix.card(f['id'], lang), 'why': f['why'], 'needs': []}) for i, f in enumerate(found)]
            if key == 'main' and load['main']:
                style = request.get('style') if request.get('style') in discovery.STYLES else self.style(None, self.d.directions(load, char, skills, lang)) or 'one'
                return [((i,), {'card': row['card'], 'why': (row['why'] or [''])[0], 'needs': []}) for i, row in enumerate(self.d.rank(load, char, skills, style, lang)) if row['card']['id'] not in have]
            for s, status, cat in skills:
                if s['id'] in have or status != 'yes' or not s['tier'] or char.get('level') and s['level'] > char['level']:
                    continue
                line = next((x for x in s['text'] if AREA.search(x)), '') if key == 'clear' and s['type'] in ('Attack', 'Spell') and not discovery.waits(s) and cat != 'movement' else \
                    (s['text'] or [''])[0] if key == 'move' and cat == 'movement' or key == 'defence' and cat == 'defence' else ''
                if line:
                    out.append(((not s['weapon'], s['name']), {'card': self.ix.card(s['id'], lang), 'line': self.ix.row(line, lang), 'needs': []}))
            return out

        found = {'items': items, 'passives': passives, 'supports': supports, 'skills': skills_}
        groups = [{'kind': kind, 'rows': [row for _, row in sorted(found[kind](), key=lambda r: r[0])[:SOLVE_LIMIT]]} for kind in SOLVE[key]]
        return {'key': key, 'main': main and main['id'], 'groups': groups}

    # --- eşya kartı ---
    def item(self, request):
        """{op: 'item', item, loadout...}: eşya ne yapar, neyle güçlenir, neyi açar, ne zaman verimsiz, kimle çalışır."""
        lang = 'en' if request.get('lang') == 'en' else 'tr'
        load, _ = self.d.read(request)
        item = self.d.item(request.get('item'))
        if not item:
            return None
        weapon = item['type'] in discovery.WEAPONS
        view = {**load, 'main': item} if weapon else load
        mods = self.d.mods(view, self.d.skills(view), lang, item)
        source = self.ix.sources.get(item['source'])
        friends, rows = [], []
        pools = {pool for _, _, _, pool in gearrules.scaling([(item['name'], line) for line in item['lines']])}
        for name, u in self.d.uniques.items():
            other = self.ix.sources.get('unique:' + name)
            if not other or name == item['name'] or u['slot'] == item['slot'] and u['slot'] != 'ring' or u['slot'] in ('flask', 'jewel'):
                continue
            feed = next((line for line in u['lines'] if (m := gearrules.POOL_ADD.search(line)) and m.group(1) in pools and line.startswith('+')), '')
            link = source and (self.ix.link(item['source'], other['id']) or self.ix.link(other['id'], item['source']))
            if feed:
                rows.append((0, name, {'card': self.ix.card(other['id'], lang), 'line': self.ix.row(feed, lang)}))
            elif link and not link['conflict'] and link['event'] not in rules.BROAD and link['conf'] in ('text', 'data'):
                line = link['used'] if link['used'] in other['facts'] else link['made']
                rows.append((1, name, {'card': self.ix.card(other['id'], lang), 'line': self.ix.row(line['line'], lang)}))
        friends = [row for _, _, row in sorted(rows, key=lambda r: r[:2])[:6]]
        opens = [{'name': self.ix.name(e, lang), 'event': e} for e in dict.fromkeys(f['event'] for f in (source or {'facts': []})['facts'] if f['rel'] == 'produces' and f['conf'] != 'possible' and f['event'] not in rules.BROAD)]
        return {'item': {k: item[k] for k in ('name', 'base', 'type', 'slot', 'level', 'req', 'lines')}, 'card': source and self.ix.card(source['id'], lang), 'mods': mods, 'friends': friends, 'opens': opens[:8]}

    # --- terim ---
    def term(self, word, lang):
        """Bir oyun terimini metninde geçiren kaynaklar, türlerine göre ve satırıyla; olaysa üretenler önde."""
        if not re.fullmatch(r"[A-Za-z][A-Za-z' -]{1,39}", word or ''):
            return None
        stem = re.sub(r'(?:ing|ed|e|s)$', '', word) if len(word) > 5 and ' ' not in word else word
        pattern = re.compile(rf'\b{re.escape(stem)}', re.I)
        events = [e for e, row in rules.EVENTS.items() if re.sub(r'^(?:While|In) | \(.*\)$', '', row[2]).lower() == word.lower()]
        gains = re.compile(rf'(?:gain|grants?|inflict|causes?|creates?|generat|apply|applies|chance to)[^.]*{re.escape(stem)}', re.I)
        groups = {}
        for s in self.ix.sources.values():
            if s['kind'] == 'skill' and not s['tier']:
                continue
            rows = [row for row in s.get('text') or [] if not row.startswith(('Grants Skill', 'Cannot be'))]
            made = next((f['line'] for f in s['facts'] if f['event'] in events and f['rel'] == 'produces' and f['conf'] in ('text', 'data')), '')
            line = made or next((row for row in rows if gains.search(row)), '')
            if line and pattern.search(line):
                groups.setdefault(s['kind'], []).append((not made, s['name'], s['id'], line))

        return {'word': word, 'event': events[0] if events else '',
                'groups': [{'kind': kind, 'total': len(groups[kind]), 'list': [{**self.ix.card(i, lang), 'line': self.ix.row(line, lang)} for _, _, i, line in sorted(groups[kind])[:TERM_LIMIT]]} for kind in ('unique', 'skill', 'support', 'passive', 'ascendancy') if kind in groups]}
