"""Eşya uyumluluk kapısı: bir eşya bu build'de gerçekten çalışır mı. Bütün öneri ekranları (Eşya, Hasar, Keystone danışmanı, Keşfet, Çözümleyici, atölye) aynı kapıya sorar.

Kendi mekanik kuralı yoktur: kısıtlayan satırları linerules.limit okur, skill'in kullanılabilirliğini Bench.shut / Discovery.halted, hasar türünü Discovery.damage, oluşan durumları Discovery.context söyler.
Yöntem: build bir kez o yuvada nötr bir eşyayla, bir kez de sorulan eşyayla okunur; ikisi arasında kaybolan, eşyanın bedelidir. Eşya ya da skill adına özel kural yoktur.

Durumlar: ok (uyumlu) · cond (koşullu) · partial (kısmen uyumsuz) · blocked (tamamen uyumsuz) · unknown (doğrulanamadı). blocked olan hiçbir listede öneri olamaz; hasarı da karşılaştırılmaz."""
import re

import conditions
import discovery
import explorerules
import linerules

STATES = {'ok': ('Uyumlu', 'Compatible'), 'cond': ('Koşullu uyumlu', 'Conditionally compatible'), 'partial': ('Kısmen uyumsuz', 'Partly incompatible'),
          'blocked': ('Tamamen uyumsuz', 'Incompatible'), 'unknown': ('Doğrulanamadı', 'Could not be verified')}
SCOPES = {'char': ('Karakterinin tamamı', 'Your whole character'), 'set': ('Bu silah seti', 'This weapon set'), 'weapon': ('Yalnız bu silahın vuruşları', 'Only hits with this weapon'),
          'skill': ('Belirli skill\'ler', 'Specific skills'), 'chain': ('Mekanik zinciri', 'Mechanic chain'), 'need': ('Takma şartı', 'Requirement'), 'part': ('Hasarın bir parçası', 'One part of your damage'),
          'pool': ('Kaynak havuzu', 'Resource pool'), 'defence': ('Savunma', 'Defence')}
HANDS = ('main', 'off', 'main2', 'off2')
NEEDLESS = ('ring', 'amulet', 'belt', 'jewel', 'flask', 'charm')          # nitelik şartı taşımayan eşya türleri
AILMENTS = {'freeze', 'chill', 'shock', 'ignite', 'electrocute', 'bleed', 'poison', 'pin', 'heavy_stun'}
CHARGES = {'Power': 'power_charge', 'Frenzy': 'frenzy_charge', 'Endurance': 'endurance_charge'}
FOLLOWS = [(a, b) for a, how, b, *_ in explorerules.DEFINED if how == 'produces']          # Freeze -> Shatter


def joined(names, lang):
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + (' and ' if lang == 'en' else ' ve ') + names[-1] if names else ''


class Gate:
    def __init__(self, bench):
        self.b, self.d, self.ix = bench, bench.d, bench.ix

    # ---------- build'in iki hali ----------
    @staticmethod
    def everyone(c):
        return c['picks'] + c['given'] + [x['pick'] for x in c['load'].get('shut') or ()]

    def lead(self, c):
        """Ana skill'in seçimi: senin 'Ana hasar' dediğin; yoksa raporun ana skill'i; o da (takılı eşya kapattığı için) yoksa listendeki ilk hasar skill'i."""
        rows = self.everyone(c)
        named = next((p for p in rows if p['role'] == 'main'), None)
        if named:
            return named
        off = {id(x['pick']) for x in c['load'].get('shut') or () if x['why'] in ('ammo', 'type', 'weapon')}
        main = c.get('main')
        first = next((p for p in sorted(rows, key=lambda p: p.get('at', 0)) if p['s']['type'] in ('Attack', 'Spell', 'Minion') and not p.get('host') and not p.get('off') and (id(p) in off or main and p['s']['id'] == main['id'])), None)
        return first or next((p for p in rows if main and p['s']['id'] == main['id']), None)

    @staticmethod
    def seat(c, slot, item):
        """Bu eşya takılınca yerinden kalkanlar (silah dışı yuvalar). Zaten takılı olan eşya kendi yerindedir; ikinci yüzük boşsa kimse kalkmaz."""
        kind = slot.rstrip('12')
        old = [i for i in c['load']['items'] if i['slot'] == kind]
        return [item] if any(i is item for i in old) else old if kind != 'ring' else old[-1:] if len(old) > 1 else []

    def refit(self, c, slot, item, gone=()):
        """Aynı build, yuvasında başka eşyayla: (load, picks, given). Kapalı skill'ler yeniden tartılır; istek ve kayıt değişmez."""
        load = {k: v for k, v in c['load'].items() if k not in ('avail', 'shut', 'nospirit', 'sockets')}
        if slot in HANDS:
            load[slot] = item
            grip = item and discovery.WEAPONS.get(item['type'])
            if slot in ('main', 'main2') and grip and grip[2] == 2 and c['load'].get(slot.replace('main', 'off')) and not item.get('_blank'):
                load[slot.replace('main', 'off')] = c['load'][slot.replace('main', 'off')] if item['type'] == 'Bow' or self.d.gear.effects(load, (slot, slot.replace('main', 'off'))) else None
        else:
            load['items'] = [i for i in c['load']['items'] if not any(i is x for x in gone)] + ([item] if item else [])
        grants = self.d.grants(load)
        rows = [{**p} for p in sorted(self.everyone(c), key=lambda p: p.get('at', 0))]
        given = [p for p in rows if 'owned' not in p]
        picks, given = [p for p in rows if 'owned' in p], [p for p in given if p['s']['name'] in grants]
        load, _, _, picks, _, given = self.b.shut(load, c['char'], [], picks, [], given)
        # Ana skill silahı uymadığında da listede kalır (nedenini anlatabilmek için): burada o da kullanılamaz sayılır.
        fallen = load['shut'] + [{'pick': p, 'why': load['avail'][p['at']]['code'], 'by': '', 'line': '', 'host': ''} for p in picks + given if load['avail'][p['at']]['state'] == 'blocked']
        off = {x['pick']['at'] for x in fallen}
        return {'load': load, 'picks': [p for p in picks if p['at'] not in off], 'given': [p for p in given if p['at'] not in off], 'char': c['char'], 'fallen': fallen}

    def blank(self, c, slot, item, lead):
        """Karşılaştırmanın nötr eli: ana skill'in kullanabildiği türden, satırı olmayan bir silah. Öteki yuvalarda boş."""
        if slot not in ('main', 'main2') or item['type'] not in discovery.WEAPONS:
            return None
        need = lead and lead['s']['weapon'] or ''
        fits = lambda kind: discovery.usable(need, kind) == 'yes'
        kind = item['type'] if not need or fits(item['type']) else next((k for k in discovery.WEAPONS if fits(k)), item['type'])
        return {**self.d.item({'type': kind}), '_blank': True}

    def events(self, st, lang):
        """Build'in oluşturabildiği durumlar (oyunun tanımladığı devamlarıyla: Freeze -> Shatter)."""
        out = set(self.d.context(st['load'], st['char'], [p['s'] for p in st['picks'] + st['given']], lang, self.b.socket_lines(st['picks']))['events'])
        for p in st['picks'] + st['given']:
            if p['s']['type'] in ('Attack', 'Spell'):
                out |= {e['event'] for e in self.d.damage(p['s'], st['load'], st['char'])['effects'] if e['ok']}
        return out | {b for a, b in FOLLOWS if a in out}

    # ---------- takma şartı ----------
    def leaves(self, c, slot, item):
        """Bu eşya takılınca karakterden çıkanlar: yuvadaki eski eşya, iki elli silahta yan el. İkinci silah setinin eşyası karakter sayılarında zaten yoktur."""
        if slot in ('main2', 'off2'):
            return []
        if c.get('was') and c.get('slot') == slot:
            out = [c['was']]
        elif slot in HANDS:
            out = [c['load'].get(slot)]
        else:
            out = self.seat(c, slot, item) if slot else []
        grip = item and slot == 'main' and discovery.WEAPONS.get(item['type'])
        if grip and grip[2] == 2 and item['type'] != 'Bow' and not self.d.gear.effects({**c['load'], 'main': item}, ('main', 'off')):
            out.append(c['load'].get('off'))
        return [i for i in out if i and not (item and (i is item or i['name'] == item['name']))]          # zaten takılı olan eşya yerinden kalkmaz

    def have(self, c, slot, item=None):
        """Eşyayı takacağın andaki niteliklerin: çıkan eşyanın verdiği düşülür, yeni eşyanın kendi verdiği SAYILMAZ (takmadan kazanamazsın). Yazılmamış nitelik None kalır."""
        lost = linerules.attributes([line for i in self.leaves(c, slot, item) for line in i['lines']])
        return {k: None if c['char'].get(k) is None else max(0, round(c['char'][k] - lost[k])) for _, k in self.b.ATTRS} | {'about': lost['about'], 'lost': {k: round(lost[k]) for _, k in self.b.ATTRS if lost[k]}}

    def wear(self, c, item, slot, lang='tr'):
        """Karakter bu eşyayı şimdi takabilir mi; bütün danışmanlar buna sorar.
        {'ok': True | False | None (bilinmiyor), 'missing': [{key,name,need,have,short}], 'open': [{key,name,need}], 'block': [cümle], 'say': [cümle]}. Yazılmamış sayı ne var ne de sıfır sayılır."""
        t = lambda tr, en: en if lang == 'en' else tr
        have, missing, open_, block, blind = self.have(c, slot, item), [], [], [], []
        char = {k: v for k, v in c['char'].items() if k not in have} | {k: have[k] for _, k in self.b.ATTRS if have[k] is not None}

        def ask(key, name, need, now, sure=True):
            if need and now is not None and now >= need:
                return
            if need:
                (missing if now is not None and sure else open_).append({'key': key, 'name': name, 'need': need, 'have': now, 'short': need - now if now is not None else None})
        ask('level', t('Seviye', 'Level'), int(item.get('level') or item['req'].get('level') or 0), char.get('level'), not char.get('about'))
        if slot in HANDS:                                         # Giant's Blood gibi katlayan ya da kaldıran kurallar gearrules'ta
            names = {word: k for word, k in self.b.ATTRS}
            for part in self.d.gear.check({**c['load'], slot: item}, char, lang):
                if part['set'] == (2 if slot.endswith('2') else 1):
                    block += [x['text'] for x in part['notes'] if x['level'] == 'block' and not x.get('need')]
                    for r in part['needs']:
                        if r['item'] == item['name'] and not any(x['key'] == names[r['attr']] for x in missing + open_):
                            ask(names[r['attr']], r['attr'], r['need'], r['have'])
        else:
            for word, k in self.b.ATTRS:
                ask(k, word, item['req'].get(k, 0), have[k])
        # Tabanın nitelik gereksinimi verimizde yoksa "yok" demek değildir; takı ve kemerin nitelik gereksinimi olmaz.
        if slot.rstrip('12') not in NEEDLESS and item['base'] and not item['req'] and not item['pasted']:
            blind.append(t(f'{item["base"]}: tabanının nitelik gereksinimi verimizde yok, oyunda bak.', f'{item["base"]}: we have no attribute requirement for its base, check it in game.'))
        own = linerules.attributes(item['lines'])
        say = []
        for r in missing:
            if r['key'] == 'level':
                say.append(t(f'Gerekli seviye: {r["need"]}/{r["have"]}.', f'Required level: {r["need"]}/{r["have"]}.'))
            else:
                less = t(', bu yuvadaki eşyan çıkınca', ' once the item in this slot comes off') if have['lost'].get(r['key']) else ''
                say.append(t(f'Eksik {r["name"]}: {r["short"]} ({r["need"]} gerekiyor, sende {r["have"]} var{less}).', f'Missing {r["name"]}: {r["short"]} (needs {r["need"]}, you have {r["have"]}{less}).')
                           + (t(' Eşyanın kendi niteliği onu takmaya yetmez.', ' The attribute on the item itself does not count for wearing it.') if own[r['key']] > 0 else ''))
        ask_ = [t(f'{r["need"]} {r["name"]} istiyor; seninkini yazmadın.', f'Needs {r["need"]} {r["name"]}; you have not entered yours.') if r['key'] != 'level' else
                t(f'Seviye {r["need"]} istiyor; seviyen kesin bilinmiyor.', f'Needs level {r["need"]}; your level is not known for certain.') if r['have'] is not None else
                t(f'Seviye {r["need"]} istiyor; seviyeni yazmadın.', f'Needs level {r["need"]}; you have not entered yours.') for r in open_] + blind
        return {'ok': False if missing or block else None if open_ or blind else True, 'missing': missing, 'open': open_, 'block': block, 'say': say + block + ask_}

    def limits(self, c, slot, kind=''):
        """Ticaret aramasının üst sınırları: [{key, name, max, have, times, state}]. state: ok (süzgeç yazılır) · unknown (sayı yazılmamış, süzgeç yazılmaz) · free (bir kural o şartı kaldırıyor).
        Sınır, eşyanın üstünde YAZAN şarta göredir: silah şartını katlayan bir kural varsa sınır o kata bölünür."""
        item = self.d.item({'name': kind, 'type': kind}) if slot in HANDS and kind else None
        have, level = self.have(c, slot, item), c['char'].get('level')
        out = [{'key': 'level', 'name': 'Level', 'max': level or None, 'have': level or None, 'times': 1, 'state': 'ok' if level else 'unknown', 'about': False}]
        if slot.rstrip('12') in NEEDLESS:
            return out
        pair = ('main2', 'off2') if slot.endswith('2') else ('main', 'off')
        on = self.d.gear.effects({**c['load'], slot: item}, pair) if slot in HANDS else {}
        times = (3 if 'triple' in on else 2 if 'double' in on else 1) if item and self.d.gear.martial(item) else 1
        for word, k in self.b.ATTRS:
            free = k == 'str' and slot in ('main', 'main2') and 'no_str' in on
            out.append({'key': k, 'name': word, 'max': None if free or have[k] is None else have[k] // times, 'have': have[k], 'times': times, 'state': 'free' if free else 'unknown' if have[k] is None else 'ok', 'about': bool(have['about'] and have['lost'].get(k))})
        return out

    def instead(self, c, item, slot, hold, lang='tr'):
        """Uyumsuz eşya hangi başka düzende çalışırdı: cümle ya da ''. Yalnız kendi satırlarının izin verdiği skill'ler sayılır."""
        t = lambda tr, en: en if lang == 'en' else tr
        if not hold['invalid']:
            names = joined([*hold['skills'], *(x['name'] for x in hold['chains'])], lang)
            return t(f'{names} build\'inin parçası olmasaydı ana skill\'inle kullanılabilirdi.', f'Without {names} in your build it could be used with your main skill.') if names else ''
        lead, held = self.lead(c), item['type'] if slot in HANDS else (c['load']['main'] or {}).get('type', '')
        if not lead or lead['s']['name'] not in hold['skills'] or held not in discovery.WEAPONS:
            return ''
        rows = [s for s in self.ix.sources.values() if s['kind'] == 'skill' and s['id'].startswith('gem:') and s['type'] == 'Attack' and s.get('use') != 'triggered' and s['weapon'] and not s['weapon'].startswith('Any')
                and discovery.usable(s['weapon'], held) == 'yes' and s['name'] not in hold['skills'] and not any(linerules.shuts(b['line'], s, False) for b in self.bars(item))]
        if not rows:
            return ''
        mine = {p['s']['name'] for p in c['picks']}
        rows.sort(key=lambda s: (s['name'] not in mine, s.get('level') or 0, s['name']))
        names, more = [s['name'] for s in rows[:4]], len(rows) - 4
        return t(f'Ana skill\'in şunlardan biri olsaydı mekanik olarak çalışırdı: {", ".join(names)}' + (f' (+{more})' if more > 0 else '') + '.', f'It would work mechanically if your main skill were one of these: {", ".join(names)}' + (f' (+{more})' if more > 0 else '') + '.')

    # ---------- hüküm ----------
    def bars(self, item):
        """Eşyanın (ve verdiği Keystone'un) kısıtlayan satırları: [linerules.limit sonucu + by]."""
        out = []
        for line in item['lines']:
            for text in [line, *(self.ix.keystones[line]['text'] if line in self.ix.keystones else ())]:
                got = linerules.limit(text)
                if got:
                    out.append({**got, 'by': line if text is not line else item['name']})
        return out

    def dead(self, st, name, culprits, slot):
        """Skill bu halde kullanılamıyorsa kaydı: kural bu eşyanınsa ya da silah uymuyorsa."""
        for x in st['fallen']:
            if x['pick']['s']['name'] == name:
                return x if x['by'] in culprits or slot in HANDS and x['why'] == 'weapon' or x['why'] == 'host' else None
        return None

    def light(self, c, item, slot):
        """Öneri olamaz mı: ana skill'i ya da build'in kullandığı bir skill'i, zinciri kapatıyor. Uzun listeler için; see() ile aynı koşullar, aynı kurallar."""
        got = self.see(c, item, slot, 'en', brief=True)
        return got['critical'] or bool(self.bars(item)) and self.see(c, item, slot, 'en')['critical']

    def see(self, c, item, slot, lang='tr', brief=False):
        """{'status', 'name', 'head', 'text', 'reasons', 'skills', 'chains', 'types', 'idle', 'wear', 'main'}. c: Advisor.look ya da {'load','char','picks','given','main'}."""
        t = lambda tr, en: en if lang == 'en' else tr
        n = 1 if lang == 'en' else 0
        name, bars, lead = item['name'], self.bars(item), self.lead(c)
        culprits = {name} | {b['by'] for b in bars}
        main, reasons, hard = lead and lead['s']['name'], [], []
        memo = c.setdefault('gates', {})

        def add(scope, level, text, line=None, area=''):
            row = {'scope': scope, 'scopeName': SCOPES[scope][n], 'area': area, 'level': level, 'text': text, 'line': self.ix.row(line, lang, name) if line and not brief else [line, ''] if line else None}
            if not any(r['text'] == text for r in reasons):
                reasons.append(row)

        rough = {'weapon': bool(slot in HANDS), 'bars': bool(bars)}
        lost, chains, types, idle = [], [], None, []
        if lead and (rough['weapon'] or rough['bars']):
            neutral = self.blank(c, slot, item, lead)
            gone = self.seat(c, slot, item) if slot not in HANDS else []
            key = (slot, neutral and neutral['type'], tuple(id(i) for i in gone))
            if key not in memo:
                memo[key] = self.refit(c, slot, neutral, gone)
            before, after = memo[key], self.refit(c, slot, item, gone)
            alive = lambda st: {p['s']['name'] for p in st['picks'] + st['given']}
            for x in after['fallen']:
                s = x['pick']['s']
                hit = self.dead(after, s['name'], culprits, slot)
                if hit and (s['name'] in alive(before) or s['name'] == main):
                    lost.append((s['name'], x))
            dark = [name_ for name_, _ in lost]
            for by, line, why in dict.fromkeys((x['by'], x['line'], x['why']) for _, x in lost):
                names = [name_ for name_, x in lost if (x['by'], x['line'], x['why']) == (by, line, why)]
                need = ', '.join(dict.fromkeys(x['pick']['s']['weapon'] for _, x in lost if x['why'] == 'weapon'))
                said = {'ammo': (f'{by}, Ammunition yüklemeyi ve ateşlemeyi engeller. Bu nedenle {joined(names, "tr")} kullanılamaz.', f'{by} stops you from loading and firing Ammunition. So {joined(names, "en")} cannot be used.'),
                        'spirit': (f'{by} varken Spirit\'in yok. Bu nedenle {joined(names, "tr")} açık kalamaz.', f'With {by} you have no Spirit. So {joined(names, "en")} cannot stay active.'),
                        'granted': (f'{by}, eşyaların verdiği skill\'leri yasaklar. Bu nedenle {joined(names, "tr")} kullanılamaz.', f'{by} forbids skills granted by equipment. So {joined(names, "en")} cannot be used.'),
                        'type': (f'{by} bu tür skill\'leri yasaklar. Bu nedenle {joined(names, "tr")} kullanılamaz.', f'{by} forbids this kind of skill. So {joined(names, "en")} cannot be used.'),
                        'weapon': (f'{item["type"]} ile {joined(names, "tr")} kullanılamaz; istediği silah: {need}.', f'{joined(names, "en")} cannot be used with a {item["type"]}; it needs: {need}.'),
                        }.get(why, (f'{joined(names, "tr")} artık kullanılamaz: onu kullanan skill kapalı.', f'{joined(names, "en")} can no longer be used: the skill that uses it is off.'))
                fatal = main in names
                add('skill' if why != 'spirit' else 'pool', 'hard' if fatal else 'part', t(*said), line or None, 'skill')
                hard += [said] if fatal else []
            if not hard and (bars or not brief):
                self.effects(c, item, slot, lead, before, after, bars, add, hard, t, lang, types_ := [], chains, idle, brief)
                types = types_[0] if types_ else None
        else:
            dark = []
        for b in bars:                                             # etkisi yukarıda bu build'de görünmeyen kısıtlama yine de yazılır
            if not any(r['line'] and r['line'][0] == b['line'] for r in reasons):
                if b['area'] == 'open':
                    add('char', 'open', t('Bu satır bir şeyi kısıtlıyor ama build\'ine etkisini kesin okuyamıyoruz.', 'This line restricts something, but we cannot read its effect on your build for certain.'), b['line'], 'open')
                else:
                    add(b['scope'], 'note', t('Kısıtlama; seçtiğin skill\'lerde bundan etkilenen bir parça bulamadık.', 'A restriction; we found nothing it affects among the parts you chose.'), b['line'], b['area'])
        worn = self.wear(c, item, slot, lang)
        wear = {True: 'yes', False: 'no', None: 'unknown'}[worn['ok']]
        if wear != 'yes':
            add('need', 'cond', ' '.join(worn['say']))
        levels = {r['level'] for r in reasons}
        status = 'blocked' if hard else 'partial' if 'part' in levels else 'unknown' if 'open' in levels or not lead else 'cond' if 'cond' in levels else 'ok'
        order = {'hard': 0, 'part': 1, 'open': 2, 'cond': 3, 'note': 4}
        reasons.sort(key=lambda r: order[r['level']])
        head = {'blocked': ('Bu eşya build\'inle çalışmaz.', 'This item does not work with your build.'), 'partial': ('Bu eşya build\'inin bir bölümünü bozar.', 'This item breaks part of your build.'),
                'cond': ('Bu eşya ancak şartı sağlanırsa uyar.', 'This item fits only if its condition is met.'), 'ok': ('Build\'inle çakışan bir kısıtlaması yok.', 'It has no restriction that conflicts with your build.'),
                'unknown': ('Uyumluluğu doğrulayamadık.', 'We could not verify whether it fits.') if lead else ('Ana skill seçmedin; uyumluluk doğrulanamadı.', 'You have not chosen a main skill, so the fit could not be verified.')}[status]
        return {'status': status, 'name': STATES[status][n], 'item': name, 'head': t(*head), 'text': ' '.join(r['text'] for r in reasons if r['level'] == ('hard' if hard else 'part')), 'reasons': reasons, 'skills': dark,
                'chains': chains, 'types': types, 'idle': idle, 'wear': wear, 'main': main or '', 'invalid': bool(hard),
                'missing': worn['missing'], 'open': worn['open'], 'critical': bool(hard or dark or chains)}

    def effects(self, c, item, slot, lead, before, after, bars, add, hard, t, lang, types_, chains, idle, brief):
        """Skill kapanmadan bozulanlar: hasar türü, zincir, kaynak, geri kazanım, savunma, boşa düşen satırlar."""
        s, name, areas = lead['s'], item['name'], {b['area'] for b in bars}
        first = lambda *want: next((b for b in bars if b['area'] in want), None)
        still = {p['s']['name']: p for p in after['picks'] + after['given']}
        if s['type'] in ('Attack', 'Spell') and s.get('who') != 'minion' and s['name'] in still:
            was, now = (self.d.damage(s, st['load'], st['char'])['types'] for st in (before, after))
            types_.append({'before': was, 'after': now})
            gone = [k for k in was if k not in now]
            line = first('damage', 'base')
            if line and gone and not now:
                said = (f'{name} varken {s["name"]} hiç hasar vermez: {", ".join(gone)} hasarı yasak.', f'With {name}, {s["name"]} deals no damage at all: {", ".join(gone)} damage is not allowed.')
                hard.append(said)
                add('part', 'hard', t(*said), line['line'], 'damage')
                return
            if line and gone:
                add('part', 'part', t(f'{s["name"]} artık {", ".join(gone)} hasarı vermez; kalan: {", ".join(now)}.', f'{s["name"]} no longer deals {", ".join(gone)} damage; what is left: {", ".join(now)}.'), line['line'], 'damage')
        own = [(n_, x) for n_, x in self.d.lines(before['load']) if n_ != name] + self.b.socket_lines(before['picks'])
        if first('resource', 'recovery', 'own'):
            self.pools(c, item, lead, before, after, bars, own, add, hard, t)
            if hard:
                return
        if first('defence'):
            self.guard(before, bars, own, add, t)
        if brief:
            return
        for b in bars:                                            # başka parçalarının bu kural yüzünden hiçbir şey yapmayan satırları
            rows = [(n_, x) for n_, x in own if linerules.stops(b['line'], x) or b['area'] == 'critbonus' and b['scope'] == 'weapon' and self.d.uses_weapon(s) and 'Critical Damage Bonus' in x and 'against you' not in x]
            rows = list(dict.fromkeys(rows))
            if rows:
                idle += [self.ix.row(x, lang, n_) for n_, x in rows[:6]]
                add('weapon' if b['scope'] == 'weapon' else 'char', 'part', t(f'Bu kural yüzünden {len(rows)} satırın boşa gider: {joined([n_ for n_, _ in rows][:4], "tr")}.', f'This rule makes {len(rows)} of your lines useless: {joined([n_ for n_, _ in rows][:4], "en")}.')
                    + (t(' Kritik vuruş yine olur, yalnız fazladan hasar vermez.', ' You still land Critical Hits; they just deal no extra damage.') if b['area'] == 'critbonus' else ''), b['line'], b['area'])
        if first('curse') and any(self.d.hexes(p['s']) for p in still.values()):
            b = first('curse')
            add('char', 'part', t('Curse\'lerin etkisi sıfırlanır.', 'Your Curses have no effect.'), b['line'], 'curse')
        if first('equip'):
            for b in (x for x in bars if x['area'] == 'equip'):
                kind = {'Body Armour': 'body', 'other Rings': 'ring'}.get(b['what'], b['what'].lower().rstrip('s') if b['what'] == 'Helmets' else b['what'].lower())
                worn = [i['name'] for i in after['load']['items'] if i['slot'] == kind and i['name'] != name]
                if worn:
                    add('char', 'part', t(f'{joined(worn, "tr")} takılı kalamaz.', f'{joined(worn, "en")} cannot stay equipped.'), b['line'], 'equip')
        # Zincir: artık oluşmayan durumlar ve onları bekleyen parçalar
        if not bars and not after['fallen']:
            return
        had, has = self.events(before, lang), self.events(after, lang)
        withheld = {e for b in bars for e in linerules.withheld(b['line'])}
        barred = set(withheld) | ({'crit'} if 'crit' in areas else set()) | {CHARGES[k] for b in bars if b['area'] == 'charge' for k in ([b['what']] if b['what'] else CHARGES)}
        gone = (had - has) | {e for e in barred if e in had or e not in AILMENTS}
        why = first('ailment', 'crit', 'charge', 'damage', 'base')
        rows = []
        for p in still.values():
            for source, title in [(p['s'], p['s']['name'])] + [(self.ix.sources['gem:' + i], self.d.gems[i]['name']) for i in p['supports'] if 'gem:' + i in self.ix.sources and i in p['s']['supports']]:
                hit = [f['event'] for f in source['facts'] if conditions.breaks(f) and f['conf'] != 'possible' and f['event'] in gone and not self.fed(source, f, gone)]
                soft = [e for e in hit if not any(conditions.lost(source, f) or not conditions.spare(f) for f in source['facts'] if f['event'] == e and conditions.breaks(f))]
                if hit and len(soft) == len(hit):               # skill onsuz da çalışır: yalnız ek etkisi gider, zincir kopmaz
                    add('chain', 'part', t(f'{title} çalışmaya devam eder ama {joined([self.ix.name(e, "tr") for e in dict.fromkeys(soft)], "tr")} ile açtığı ek etkiyi kaybeder.', f'{title} keeps working but loses the extra effect it gets from {joined([self.ix.name(e, "en") for e in dict.fromkeys(soft)], "en")}.'), why['line'] if why else None, 'ailment')
                elif hit:
                    rows.append((title, list(dict.fromkeys(hit))))
        label = lambda e: self.ix.name(e, lang)
        for title, hit in rows:
            roots = [a for a, b in FOLLOWS if b in hit and a in gone]
            path = list(dict.fromkeys([*(label(e) for e in roots), *(label(e) for e in hit if e not in roots)]))
            chains.append({'name': title, 'lost': path})
            add('chain', 'part', t(f'{" → ".join([*path, title])} zinciri kopar: {path[0]} artık oluşmaz, {title} etkisi ve hasarı bundan etkilenir.', f'The chain {" → ".join([*path, title])} breaks: {path[0]} no longer happens, and that affects what {title} does and its damage.'), why['line'] if why else None, 'chain')
        plain = [label(e) for e in sorted(gone & (AILMENTS if withheld or 'damage' in areas or 'base' in areas else withheld)) if e in had and not any(label(e) in x['lost'] for x in chains)]
        if plain and why:
            add('char', 'part', t(f'Artık veremezsin: {", ".join(plain)}.', f'You can no longer inflict: {", ".join(plain)}.'), why['line'] if not chains else None, 'ailment')

    @staticmethod
    def fed(source, fact, gone):
        """Aynı cümlede yeterli bir başka yol var mı ("Shocking or Electrocuting"): o yol duruyorsa parça çalışır."""
        said = fact.get('said') or fact['line']
        return any((f.get('said') or f['line']) == said and f['rel'] == fact['rel'] and f['event'] not in gone and f['event'] in AILMENTS and f['conf'] != 'possible' for f in source['facts'])

    def pools(self, c, item, lead, before, after, bars, own, add, hard, t):
        name, texts = item['name'], [x for _, x in self.d.lines(after['load'])]
        for b in bars:
            if b['area'] == 'own':
                add('weapon', 'note', t('Bu eşyanın kendi Spirit\'i yoktur; karakterinin Spirit\'ine dokunmaz.', 'This item has no Spirit of its own; it does not touch your Spirit.'), b['line'], 'resource')
            elif b['area'] == 'resource' and b['what'] == 'Mana':
                paid = any((linerules.converts(x) or {}).get('kind') == 'cost' or re.search(r'Costs? Life instead', x) for x in texts)
                cost = any(row.get('costMana') for e in self.d.gems[lead['s']['gem']]['effects'] for row in e['info'].values())
                if cost and not paid:
                    said = (f'{name} varken Mana\'n yok; {lead["s"]["name"]} bedelini ödeyemezsin.', f'With {name} you have no Mana; you cannot pay for {lead["s"]["name"]}.')
                    hard.append(said)
                    add('pool', 'hard', t(*said), b['line'], 'resource')
                elif cost:
                    add('pool', 'cond', t('Mana\'n olmaz; bedelleri build\'indeki kural Life\'tan ödetir.', 'You have no Mana; a rule in your build makes you pay with Life.'), b['line'], 'resource')
            elif b['area'] == 'resource' and b['what'] == 'Energy Shield':
                worn = [i['name'] for i in before['load']['items'] + [before['load']['off']] if i and (i.get('values') or {}).get('EnergyShield')]
                if any(re.search(r'^Maximum Life is 1$', x) for x in texts):
                    said = (f'{name} varken Energy Shield\'in olmaz; Maximum Life\'ın da 1. Hayatta kalamazsın.', f'With {name} you have no Energy Shield, and your maximum Life is 1. You cannot survive.')
                    hard.append(said)
                    add('defence', 'hard', t(*said), b['line'], 'resource')
                elif worn:
                    add('defence', 'part', t(f'Energy Shield\'in tamamen gider; {joined(worn, "tr")} bu havuz için takılı.', f'You lose all Energy Shield; {joined(worn, "en")} is there for that pool.'), b['line'], 'resource')

    def guard(self, before, bars, own, add, t):
        gear = [i for i in before['load']['items'] + [before['load']['off']] if i]
        for b in (x for x in bars if x['area'] == 'defence'):
            if b['what'] == 'Block' and (any(i['type'] in ('Shield', 'Buckler') for i in gear) or any(re.search(r'\bBlock chance\b|chance to Block', x) for _, x in own)):
                add('defence', 'part', t('Block artık çalışmaz; build\'in onu kullanıyor.', 'Block no longer works, and your build uses it.'), b['line'], 'defence')
            elif b['what'] == 'Evade' and any((i.get('values') or {}).get('Evasion') for i in gear):
                add('defence', 'part', t('Düşman saldırılarından kaçamazsın; Evasion zırhların bunun için takılı.', 'You cannot evade enemy Attacks, which is what your Evasion gear is for.'), b['line'], 'defence')
            else:
                add('defence', 'cond', t('Bu savunma tümden gider; başka yerden karşılaman gerekir.', 'This defence is gone entirely; you have to cover it elsewhere.'), b['line'], 'defence')

    def stops(self, item, s):
        """Bu eşyanın kendi satırı bu skill'i kullanılamaz yapıyor mu (Keşfet: build yok, yalnız iki parça var)."""
        return next((b['line'] for b in self.bars(item) if linerules.shuts(b['line'], s, False)), '')

    @staticmethod
    def place(kind):
        return {'weapon': 'main', 'offhand': 'off'}.get(kind, kind)

    # ---------- istek ----------
    def item(self, raw, slot):
        raw = raw if isinstance(raw, dict) else {'name': str(raw or '')}
        return self.d.item({**raw, 'slot': raw.get('slot') or slot.rstrip('12')} if slot not in HANDS else raw)

    def worn(self, c, lang):
        """Takılı eşyalardan build'i bozanlar: [{slot, ...see}]. Sorunsuzlar yazılmaz."""
        out = []
        for slot, item in [*((h, c['load'].get(h)) for h in HANDS), *((i['slot'], i) for i in c['load']['items'] if i['slot'] != 'tree')]:
            if item and self.bars(item):
                got = self.see(c, item, slot, lang)
                if got['status'] in ('blocked', 'partial'):
                    out.append({'slot': slot, **got})
        return out
