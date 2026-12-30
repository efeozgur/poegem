"""Build keşfi: kuşanım kuralları (iki silah seti, eller, nitelik gereksinimi, Spirit) ve silahın mekanizmaları.

Eşya adı geçmez: kurallar mechrules.EQUIP desenlerinden gelir ve eşyanın verdiği keystone'un satırlarına da uygulanır.
Metinler (Türkçe, İngilizce) çiftidir; bilinmeyen sayı tahmin edilmez.
"""
import functools
import re

import mechrules as rules

ONE_HANDED = {'Two Hand Mace', 'Two Hand Axe', 'Two Hand Sword'}     # "Two-Handed Axes, Maces and Swords in one hand"
SETS = (('main', 'off'), ('main2', 'off2'))
ATTRIBUTES = (('str', 'Strength'), ('dex', 'Dexterity'), ('int', 'Intelligence'))


@functools.lru_cache(maxsize=30000)
def equips(line):
    """Satırın taşıdığı kuşanım kuralları (mechrules.EQUIP anahtarları); satır başına bir kez okunur."""
    return tuple(key for key, pattern in rules.EQUIP.items() if pattern.search(line))


class Gear:
    def __init__(self, index, weapons, offhands, bases=()):
        self.ix, self.weapons, self.offhands = index, weapons, offhands
        kinds = {}
        for base in bases:
            asks = frozenset(key for key, _ in ATTRIBUTES if (base.get('req') or {}).get(key))
            if asks:
                kinds.setdefault(base.get('type'), []).append(asks)
        # {tür: nitelikler}: tabanların en az %90'ı aynı nitelikleri istiyorsa türün gereksinimi bilinir sayılır (sayısı değil, hangi nitelik olduğu)
        self._marks = {}                       # eşyanın satırları -> taşıdığı kurallar
        self.usual = {kind: top for kind, rows in kinds.items() for top in [max(set(rows), key=rows.count)] if rows.count(top) >= 0.9 * len(rows)}

    def rows(self, load, parts):
        """[(eşya, satır)]: verilen yuvalardakiler + giyilenler; eşyanın verdiği keystone'un satırları eşyanın adıyla eklenir."""
        out = []
        for item in [load[p] for p in parts if load.get(p)] + load['items']:
            for line in item['lines']:
                out.append((item, line))
                keystone = self.ix.keystones.get(line)
                out += [(item, text) for text in keystone['text']] if keystone else []
        return out

    def effects(self, load, parts):
        """{kural: (eşya, satır)}: bu sette geçerli kuşanım kuralları."""
        out = {}
        for item in [load[p] for p in parts if load.get(p)] + load['items']:
            for key, line in self.marks(tuple(item['lines'])):
                out.setdefault(key, (item, line))
        return out

    def marks(self, lines):
        """[(kural, satır)]: bir eşyanın (ve verdiği keystone'un) satırlarındaki kuşanım kuralları; eşya başına bir kez okunur."""
        found = self._marks.get(lines)
        if found is None:
            if len(self._marks) >= 20000:
                self._marks.clear()
            found = self._marks[lines] = tuple((key, line) for _, line in self.rows({'items': [{'lines': lines}]}, ()) for key in equips(line))
        return found

    def martial(self, item):
        return bool(item) and item['type'] in self.weapons and self.weapons[item['type']][4]

    def check(self, load, char, lang):
        """İki setin takılabilirliği: [{set, main, off, ok, state, notes: [{level, text, line}], needs: [...]}]."""
        n, out = 1 if lang == 'en' else 0, []
        for number, (first, second) in enumerate(SETS, 1):
            main, off = load.get(first), load.get(second)
            if not main and not off:
                continue
            notes, on = [], self.effects(load, (first, second))

            def say(level, texts, key='', item=None):
                src = on.get(key)
                notes.append({'level': level, 'text': texts[n], 'line': self.ix.row(src[1], lang, src[0]['name']) if src else None})

            two = bool(main) and main['type'] in self.weapons and self.weapons[main['type']][2] == 2
            eased = two and 'one_hand' in on and main['type'] in ONE_HANDED
            if eased:
                giver = on['one_hand'][0]['name']
                say('info', (f'{giver} sayesinde {main["name"]} tek elde taşınır; diğer elin boşta kalır.', f'{giver} lets you hold {main["name"]} in one hand, so your other hand is free.'), 'one_hand')
                if "Giant's Blood" in on['one_hand'][0]['lines']:
                    say('info', ("Giant's Blood'ı eşya veriyor; ağaçtan ayrıca almana gerek yok.", "The item already gives Giant's Blood; do not take it on the tree as well."))
            elif two and off and (main['type'] == 'Bow' and off['type'] == 'Wand' and 'bow_wand' in on or main['type'] == 'Talisman' and off['type'] == 'Sceptre' and not off.get('source') and 'talisman_sceptre' in on):
                key = 'bow_wand' if main['type'] == 'Bow' else 'talisman_sceptre'
                say('info', (f'{on[key][0]["name"]} sayesinde {off["name"]} ikinci ele takılabiliyor.', f'{on[key][0]["name"]} lets you hold {off["name"]} in your off hand.'), key)
            elif two and off and not (main['type'] == 'Bow' and off['type'] == 'Quiver'):
                hint = main['type'] in ONE_HANDED
                say('block', (f'{main["name"]} iki el ister; {off["name"]} aynı anda takılamaz' + (" (Giant's Blood olmadan)." if hint else '.'),
                              f'{main["name"]} needs both hands; {off["name"]} cannot be worn with it' + (" without Giant's Blood." if hint else '.')))
            if off and off['type'] == 'Quiver' and main and main['type'] != 'Bow':
                say('block', ('Sadak (quiver) yalnız yayla takılır.', 'A quiver only goes with a bow.'))
            if off and off['type'] in self.weapons and self.weapons[off['type']][2] == 2 and not ('one_hand' in on and off['type'] in ONE_HANDED):
                say('block', (f'{off["name"]} iki elli bir silah; ikinci ele takılamaz.', f'{off["name"]} is two-handed; it does not fit in the off hand.'))
            if main and off and off['type'] in self.weapons and not (self.martial(main) and self.martial(off)):
                say('info', (f'{off["name"]} martial silah değil: ondan saldırı çıkmaz, "Dual Wielding" satırları çalışmaz.', f'{off["name"]} is not a martial weapon: it does not attack and "Dual Wielding" lines do nothing.'))
            needs = [row for item, hand in ((main, 'main'), (off, 'off')) if item for row in self.needs(item, hand, on, char)]
            for row in needs:
                if row['ok'] is False:
                    say('block', (f'{row["item"]}: {row["need"]} {row["attr"]} gerekiyor, sende {row["have"]} var.', f'{row["item"]}: needs {row["need"]} {row["attr"]}, you have {row["have"]}.'))
                    notes[-1]['need'] = True                     # sayı eksiği; eksik listesi (gate.wear) bunu 'needs' satırından okur
            if 'triple' in on or 'double' in on:
                key, times = ('triple', ('üç', 'tripled')) if 'triple' in on else ('double', ('iki', 'doubled'))
                hit = [i['name'] for i in (main, off) if self.martial(i)]
                # Yalnız katlamadan sonra hâlâ bir gereksinim kalıyorsa uyar: Strength'i kaldırılan silahta üç kat sıfır yine sıfırdır.
                left = [i['name'] for i, hand in ((main, 'main'), (off, 'off')) if self.martial(i) and self.remains(i, hand, on) is not False]
                freed = [name for name in hit if name not in left]
                if freed:
                    guess = (' (tabanı verimizde yok; bu türün tabanları neredeyse hep yalnız Strength ister)', ' (its base is not in our data; bases of this type almost always need only Strength)') if any(i and i['name'] in freed and not i['req'] for i in (main, off)) else ('', '')
                    say('info', (f'{", ".join(freed)}: son nitelik gereksinimi yok{guess[0]}. {on["no_str"][0]["name"]} Strength\'i kaldırdığı için {times[0]} kat kuralının çarpacağı bir şey kalmıyor.',
                                 f'{", ".join(freed)}: no attribute requirement is left{guess[1]}. {on["no_str"][0]["name"]} removes Strength, so there is nothing for the multiplier to raise.'), 'no_str')
                hit = left
                if hit:
                    say('conditional', (f'Bedeli: martial silahların nitelik gereksinimi {times[0]} katına çıkar ({", ".join(hit)}).', f'Its price: attribute requirements of martial weapons are {times[1]} ({", ".join(hit)}).'), key)
                if hit and off and not self.martial(off):
                    say('info', (f'{off["name"]} martial silah olmadığı için bu katlama onu etkilemez.', f'{off["name"]} is not a martial weapon, so that multiplier does not touch it.'))
            if 'no_str' in on and main and not (self.martial(main) and ('triple' in on or 'double' in on) and self.remains(main, 'main', on) is False):
                keeps = self.remains(main, 'main', on)
                rest = ', '.join(f'{r["need"]} {r["attr"]}' for r in self.needs(main, 'main', on, char) if r['need'])
                say('info', (f'{on["no_str"][0]["name"]} {main["name"]} için Strength gereksinimini kaldırır; ' + (f'geriye {rest} kalır.' if rest else 'geriye nitelik gereksinimi kalmaz.' if keeps is False else 'başka nitelik istiyorsa o kalır.'),
                             f'{on["no_str"][0]["name"]} removes the Strength requirement of {main["name"]}; ' + (f'{rest} is still needed.' if rest else 'no attribute requirement is left.' if keeps is False else 'any other attribute it needs stays.')), 'no_str')
            if 'half_life' in on:
                say('risk', ('Strength\'in kendiliğinden verdiği Life yarıya iner.', 'The Life you get from Strength is halved.'), 'half_life')
            if 'spirit' in on:
                percent = int(rules.EQUIP['spirit'].search(on['spirit'][1]).group(1))
                left = f' ({char["spirit"]} → ~{round(char["spirit"] * (1 - percent / 100))})' if char.get('spirit') else ''
                say('risk', (f'{on["spirit"][0]["name"]} bu setteki Spirit\'ini %{percent} azaltır{left}: aura, minion ve Meta skill\'lere daha az yer kalır.',
                             f'{on["spirit"][0]["name"]} lowers the Spirit of this set by {percent}%{left}: less room for auras, minions and meta skills.'), 'spirit')
            unknown = [i['name'] for i, hand in ((main, 'main'), (off, 'off')) if i and i['base'] and not i['req'] and not i['pasted'] and self.remains(i, hand, on) is not False]
            if unknown:
                say('uncertain', (f'{", ".join(unknown)}: tabanının nitelik gereksinimi verimizde yok, oyunda bak.', f'{", ".join(unknown)}: we have no attribute requirement for its base, check it in game.'))
            blocked = any(note['level'] == 'block' for note in notes)
            open_ = any(row['ok'] is None for row in needs) or any(i and i['level'] and ('level' not in char or char.get('about') and i['level'] > char['level']) for i in (main, off))      # yazılmamış nitelik ya da seviye "karşılanıyor" demek değildir
            late = not char.get('about') and any(i and i['level'] and i['level'] > char.get('level', 100) for i in (main, off))
            out.append({'wear': 'no' if blocked or late else 'unknown' if open_ or unknown else 'yes', 'set': number, 'main': main and main['name'], 'off': off and off['name'], 'ok': not blocked, 'state': 'incompatible' if blocked else 'conditional' if unknown or open_ else 'meets', 'notes': notes, 'needs': needs})
        return out

    def remains(self, item, hand, on):
        """Kurallardan sonra eşyadan nitelik gereksinimi kalıyor mu: True / False / None (tabanı verimizde yok ve türünden de çıkarılamıyor)."""
        free = {'str'} if hand == 'main' and 'no_str' in on else set()
        asks = {key for key, _ in ATTRIBUTES if item['req'].get(key)}
        if asks:
            return bool(asks - free)
        if not item['base'] or item['pasted']:
            return None
        usual = self.usual.get(item['type'])                # verideki aynı tür tabanların neredeyse hepsi yalnız bu niteliği istiyor
        return False if usual and usual <= free else None

    def needs(self, item, hand, on, char):
        """Eşyanın son nitelik gereksinimi: taban × katlama, Strength kaldırılmışsa 0. ok: True / False / None (karakter bilinmiyor)."""
        out = []
        for key, label in ATTRIBUTES:
            base = item['req'].get(key, 0)
            need = base * (3 if 'triple' in on else 2 if 'double' in on else 1) if self.martial(item) else base
            if key == 'str' and hand == 'main' and 'no_str' in on:
                need = 0
            if base:
                out.append({'item': item['name'], 'attr': label, 'base': base, 'need': need, 'have': char.get(key), 'ok': True if not need else char[key] >= need if key in char else None})
        return out


# ---------- silahın mekanizmaları ----------
MECHANISMS = {     # sıra ekrandaki sıradır
    'scale': ('Ölçeklendirme mekanizması', 'Scaling mechanism'), 'convert': ('Hasar dönüşümü', 'Damage conversion'), 'turn_leech': ('Leech dönüşümü', 'Leech conversion'), 'turn_cost': ('Bedel dönüşümü', 'Cost conversion'), 'turn_recovery': ('Geri kazanım dönüşümü', 'Recovery conversion'), 'turn_pool': ('Kaynak ya da savunma dönüşümü', 'Resource or defence conversion'), 'turn_other': ('Dönüşüm', 'Conversion'),
    'granted': ('Verdiği özel skill', 'Granted skill'),
    'rule': ('Özel kural', 'Special rule'), 'base': ('Temel hasar mekanizması', 'Base damage mechanism'), 'defence': ('Savunma mekanizması', 'Defence mechanism'),
    'resource': ('Kaynak yönetimi', 'Resource management'), 'need': ('Gereksinimler', 'Requirements'), 'drawback': ('Dezavantajlar', 'Drawbacks'),
}
POOLS = {'Mana': 'max_mana', 'Life': 'max_life', 'Energy Shield': 'energy_shield'}
# "X, Y'nin azaminin yüzdesi kadar hasar ekler" -> (hasar türü, havuz). Tek başına "+maximum Mana" bu değildir.
SCALES = re.compile(r'(?:Added |as (?:Extra )?)?(Physical|Fire|Cold|Lightning|Chaos)?\s?[Dd]amage[^.]*equal to [^.]*of (?:your )?[Mm]aximum (Mana|Life|Energy Shield)|per [\d()-]+ (?:of your )?[Mm]aximum (Mana|Life|Energy Shield)')
POOL_ADD = re.compile(r'[Mm]aximum (Mana|Life|Energy Shield)$')
OF_CLASS = {'damage': 'base', 'added': 'base', 'crit': 'base', 'speed': 'base', 'convert': 'convert', 'granted': 'granted', 'defence': 'defence', 'recovery': 'resource', 'resource': 'resource',
            'restrict': 'drawback', 'ailment': 'rule', 'trigger': 'rule', 'enabler': 'rule', 'other': 'rule'}


@functools.lru_cache(maxsize=20000)
def _scales(line):
    """Satır azami bir kaynaktan hasar üretiyor mu: (hasar türü, havuz) ya da None."""
    found = SCALES.search(line)
    if found and re.search(r'[Dd]amage', line) and not re.search(r'taken|Regenerat|Recover|Leech', line):
        return found.group(1) or '', found.group(2) or found.group(3)
    return None


def scaling(lines):
    """[(kaynak, satır, hasar türü, havuz)]: azami bir kaynaktan hasar üreten satırlar (gerçek 'stacking' mekanizması)."""
    out = []
    for name, line in lines:
        found = _scales(line)
        if found:
            out.append((name, line, *found))
    return out


def mechanism(cls, line, pools):
    """Satırın mekanizma sınıfı ve öne çıkıp çıkmadığı: (anahtar, öncelik). pools: silahın hasara çevirdiği havuzlar."""
    if SCALES.search(line) and scaling([('', line)]):
        return 'scale', 0
    if re.search(r'Attribute [Rr]equirements|Strength Requirements', line):
        return 'need', 1
    key = OF_CLASS.get(cls, 'rule')
    feeds = POOL_ADD.search(line)
    if key == 'resource' and feeds and feeds.group(1) in pools:
        return 'resource', 1
    return key, 0 if key in ('convert', 'granted') else 1 if key in ('rule', 'defence', 'drawback') else 2
