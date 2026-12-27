"""Eşya uyumluluk kapısı (gate.py): build'de çalışmayan eşya hiçbir ekranda önerilmez. python -m unittest tests.test_gate"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import linerules  # noqa: E402
import server as s  # noqa: E402

CHAR = {'level': 80, 'str': 200, 'dex': 200, 'int': 200}
XBOW = {'base': 'Siege Crossbow'}
AMMO = ('Glacial Bolt', 'Fragmentation Rounds', 'Hailstorm Rounds', 'Permafrost Bolts')
GEM = {g['name']: i for i, g in s.BENCH.d.gems.items()}
G = s.BENCH.gate


def build(*skills, main=XBOW, items=(), char=None, supports=(), lang='tr', **hands):
    rows = [{'gem': GEM[n], 'level': 18, 'supports': [GEM[x] for x in supports] if not k else [], 'role': 'main' if not k else ''} for k, n in enumerate(skills)]
    return {'lang': lang, 'char': {**CHAR, **(char or {})}, 'skills': rows, 'nodes': [], 'loadout': {'main': main, **hands, 'items': [{'part': p, 'slot': p.rstrip('12'), **i} for p, i in items]}}


def see(slot, item, *skills, **kw):
    return s.GEAR.handle({**build(*skills, **kw), 'op': 'gate', 'slot': slot, 'item': item})


def ask(op, *skills, extra=None, **kw):
    return s.GEAR.handle({**build(*skills, **kw), 'op': op, **(extra or {})})


class Ammunition(unittest.TestCase):
    def test_redemption_blocks_every_ammunition_skill(self):
        for name in AMMO:
            for item in ({'name': 'Redemption'}, {'base': 'Trarthan Cannon'}):
                got = see('main', item, name)
                self.assertEqual((name, got['status'], got['skills'], got['invalid']), (name, 'blocked', [name], True))
                self.assertIn('Ammunition', got['text'])

    def test_every_ammunition_gem_in_the_data(self):
        names = [g['name'] for g in s.BENCH.d.gems.values() if 'Ammunition' in g['tags'] and not g.get('support') and 'gem:' + GEM[g['name']] in s.BENCH.ix.sources and s.BENCH.ix.sources['gem:' + GEM[g['name']]]['kind'] == 'skill']
        self.assertGreater(len(names), 10)
        for name in names:
            self.assertEqual((name, see('main', {'name': 'Redemption'}, name)['status']), (name, 'blocked'))

    def test_grenades_are_judged_by_their_own_rules(self):
        self.assertIn(see('main', {'name': 'Redemption'}, 'Explosive Grenade')['status'], ('ok', 'cond'))
        self.assertEqual(see('main', {'name': 'Redemption'}, 'Explosive Grenade', char={'level': 20})['status'], 'cond')

    def test_pasted_and_corrupted_copy(self):
        line = 'Cannot load or fire Ammunition'
        self.assertEqual(see('main', {'name': 'Doom Bringer', 'base': 'Siege Crossbow', 'lines': ['50% increased Physical Damage', line]}, AMMO[0])['status'], 'blocked')      # satır sonradan geldiyse de okunur
        self.assertEqual(see('main', {'name': 'Doom Bringer', 'base': 'Trarthan Cannon', 'lines': ['50% increased Physical Damage']}, AMMO[0])['status'], 'blocked')          # implicit metinde yoksa tabandan bilinir
        self.assertEqual(see('main', {'name': 'Doom Bringer', 'base': 'Siege Crossbow', 'lines': ['50% increased Physical Damage']}, AMMO[0])['status'], 'ok')

    def test_other_weapon_set_keeps_the_skill(self):
        self.assertEqual(see('main2', {'name': 'Redemption'}, AMMO[0])['skills'], [])
        self.assertEqual(see('main', {'name': 'Redemption'}, AMMO[0], main2=XBOW)['skills'], [])
        self.assertEqual(see('main', {'name': 'Redemption'}, AMMO[0], main2={'name': 'Redemption'})['status'], 'blocked')


class Limits(unittest.TestCase):
    def test_damage_types(self):
        self.assertEqual(see('main', {'name': 'Screamcatcher'}, 'Fireball', main={'base': 'Roaring Staff'})['status'], 'blocked')
        self.assertEqual(see('main', {'name': 'Screamcatcher'}, 'Bone Cage', main={'base': 'Roaring Staff'})['invalid'], False)
        item = lambda line: {'name': 'X', 'type': 'Amulet', 'slot': 'amulet', 'lines': [line]}
        got = see('amulet', item('Cannot deal Chaos Damage'), 'Glacial Bolt')
        self.assertFalse(got['invalid'])
        self.assertEqual(see('amulet', item('Deal no Elemental Damage'), 'Fireball', main=None)['status'], 'blocked')
        self.assertEqual(linerules.denied(['Deal no Non-Fire Damage']), {'Physical', 'Cold', 'Lightning', 'Chaos'})
        self.assertEqual(linerules.denied(['Supported Skills deal no Elemental Damage']), {'Fire', 'Cold', 'Lightning'})

    def test_ailments_break_the_chain(self):
        for name in ('Plaguefinger', "The Prisoner's Manacles"):
            got = see('gloves', {'name': name}, 'Glacial Bolt', 'Herald of Ice')
            self.assertEqual(got['status'], 'partial', name)
            self.assertEqual([(x['name'], x['lost']) for x in got['chains']], [('Herald of Ice', ['Freeze', 'Shatter'])])
        one = see('gloves', {'name': 'X', 'type': 'Gloves', 'slot': 'gloves', 'lines': ['Cannot inflict Freeze']}, 'Glacial Bolt', 'Herald of Ice')
        self.assertTrue(one['chains'])
        self.assertFalse(see('gloves', {'name': 'X', 'type': 'Gloves', 'slot': 'gloves', 'lines': ['Cannot be Frozen']}, 'Glacial Bolt', 'Herald of Ice')['reasons'])

    def test_crit_and_crit_bonus_are_two_things(self):
        never, bonus = linerules.limit('Hits cannot be Critical Hits'), linerules.limit('You have no Critical Damage Bonus')
        self.assertEqual((never['area'], bonus['area']), ('crit', 'critbonus'))
        self.assertEqual(linerules.limit('Hits with this Weapon have no Critical Damage Bonus')['scope'], 'weapon')
        self.assertTrue(linerules.stops('You have no Critical Damage Bonus', '30% increased Critical Damage Bonus'))
        self.assertFalse(linerules.stops('You have no Critical Damage Bonus', '30% increased Critical Hit Chance'))
        self.assertFalse(see('amulet', {'name': "Ungil's Harmony"}, 'Glacial Bolt')['invalid'])

    def test_crit_bonus_leaves_the_average_hit(self):
        def crit(items):
            got = s.DAMAGE.handle({**build('Glacial Bolt', items=items), 'op': 'damage'})
            return next(x for x in got['comps'] if x['main'])['calc']['crit']
        self.assertGreater(crit([])['bonus'], 0)
        self.assertEqual(crit([('amulet', {'name': "Ungil's Harmony"})])['bonus'], 0)

    def test_leech_charge_and_defence_rules(self):
        self.assertTrue(linerules.stops('Cannot Leech', 'Leech 5% of Physical Attack Damage as Life'))
        self.assertFalse(linerules.stops('Cannot Leech Mana', 'Leech 5% of Physical Attack Damage as Life'))
        self.assertTrue(linerules.stops('Cannot gain Charges', 'Gain a Power Charge on Critical Hit'))
        self.assertFalse(linerules.stops('Cannot gain Power Charges', 'Gain a Frenzy Charge on Kill'))
        self.assertTrue(linerules.stops('Cannot Block', '20% increased Block chance'))
        self.assertTrue(linerules.stops('You have no Lightning Resistance', '+30% to Lightning Resistance'))
        self.assertFalse(linerules.stops('You have no Lightning Resistance', '+30% to Cold Resistance'))
        got = see('amulet', {'name': 'X', 'type': 'Amulet', 'slot': 'amulet', 'lines': ['Cannot Leech']}, 'Glacial Bolt', items=[('ring1', {'name': 'R', 'type': 'Ring', 'slot': 'ring', 'lines': ['Leech 5% of Physical Attack Damage as Life']})])
        self.assertEqual(got['status'], 'partial')

    def test_spirit_and_mana(self):
        heart = see('body', {'name': "Kaom's Heart"}, 'Glacial Bolt', 'Herald of Ice')
        self.assertEqual((heart['status'], heart['skills']), ('partial', ['Herald of Ice']))
        self.assertEqual(see('body', {'name': "Kaom's Heart"}, 'Glacial Bolt')['skills'], [])
        dry = {'name': 'X', 'type': 'Amulet', 'slot': 'amulet', 'lines': ['You have no Mana']}
        self.assertEqual(see('amulet', dry, 'Glacial Bolt')['status'], 'blocked')
        self.assertFalse(see('amulet', {**dry, 'lines': ['You have no Mana', 'Skill Mana Costs Converted to Life Costs']}, 'Glacial Bolt')['invalid'])

    def test_requirements_and_weapon_type(self):
        self.assertEqual(see('main', {'base': 'Siege Crossbow'}, 'Glacial Bolt', char={'str': 1})['wear'], 'no')
        self.assertEqual(see('main', {'type': 'Bow', 'name': 'x'}, 'Glacial Bolt')['status'], 'blocked')

    def test_every_restricting_line_is_classified(self):
        """Yeni yamada gelen, sınıflanmamış kısıtlayan satır burada görünür. Bilinen açıklar listede: 'Doğrulanamadı' diye gösterilirler."""
        known = {'Flasks do not recover Life', 'Left ring slot: Projectiles from Spells cannot Chain', 'Projectiles from Spells cannot Pierce', 'Right ring slot: Projectiles from Spells cannot Fork', 'No Mana Recovery',
                 'Other Modifiers to Movement Speed except for Sprinting do not apply', 'Your other Modifiers to Rarity of Items found do not apply', "Lightning Resistance does not affect Lightning damage taken"}
        lines = {x for pool in (s.BENCH.d.uniques, s.BENCH.d.bases) for u in pool.values() for x in u.get('lines') or []}
        self.assertEqual({x for x in lines if (linerules.limit(x) or {}).get('area') == 'open'} - known, set())

    def test_unknown_restriction_is_never_fine(self):
        self.assertEqual(see('ring1', {'name': 'Snakepit'}, 'Fireball', main={'base': 'Roaring Staff'})['status'], 'unknown')

    def test_no_names_in_the_rules(self):
        text = (ROOT / 'gate.py').read_text(encoding='utf-8')
        self.assertEqual([n for n in [*s.BENCH.d.uniques, *GEM, *s.BENCH.d.bases] if len(n) > 5 and ' ' in n and n in text], [])


class Everywhere(unittest.TestCase):
    """Bir ekranda tamamen uyumsuz olan eşya başka ekranda önerilemez."""
    @classmethod
    def setUpClass(cls):
        rows = ask('gates', 'Glacial Bolt', 'Herald of Ice', extra={'slot': 'main'})['rows']
        cls.bad = {k.split(':', 1)[1] for k, v in rows.items() if v == 'blocked'}

    def test_lists(self):
        self.assertLessEqual({'Redemption', 'Trarthan Cannon'}, self.bad)
        uniques = ask('uniques', 'Glacial Bolt', extra={'slot': 'main'})
        self.assertFalse({r['name'] for r in uniques['rows']} & self.bad)
        self.assertIn('Redemption', [r['item'] for r in uniques['blocked']])
        rare = ask('rare', 'Glacial Bolt', extra={'slot': 'main'})
        self.assertNotIn('Trarthan Cannon', json.dumps(rare, ensure_ascii=False))
        self.assertEqual({x['line'] for x in rare['avoid']}, {'Cannot load or fire Ammunition', 'Cannot use Projectile Attacks'})          # ticaret araması o satırı dışarıda bırakır
        self.assertNotIn('Cannot load or fire Ammunition', [x['line'] for x in ask('rare', 'Explosive Grenade', extra={'slot': 'main'})['avoid']])
        for level in (65, 70, 80, 100):
            got = s.DAMAGE.handle({**build('Glacial Bolt', main={'base': 'Makeshift Crossbow'}, char={'level': level}), 'op': 'damage'})
            self.assertNotIn('Trarthan Cannon', json.dumps(got, ensure_ascii=False), level)
        ideas = s.BENCH.analyse(build('Glacial Bolt', main=None))['ideas']
        self.assertFalse({r['card']['name'] for r in ideas['weapons'] + ideas['items']} & self.bad)

    def test_grenade_build_may_see_it(self):
        self.assertNotIn('Redemption', [r['item'] for r in ask('uniques', 'Explosive Grenade', extra={'slot': 'main'})['blocked']])

    def test_worn_item_is_reported(self):
        got = s.BENCH.analyse(build('Glacial Bolt', main={'name': 'Redemption'}))
        self.assertEqual([(g['slot'], g['status']) for g in got['gates']], [('main', 'blocked')])
        slot = next(r for r in ask('gear', 'Glacial Bolt', main={'name': 'Redemption'})['slots'] if r['slot'] == 'main')
        self.assertEqual((slot['rank'], slot['core']), (0, ''))
        better = ask('uniques', 'Glacial Bolt', main={'name': 'Redemption'}, extra={'slot': 'main'})
        self.assertEqual(better['main'], None if better['main'] is None else 'Glacial Bolt')

    def test_versus_is_invalid(self):
        got = ask('versus', 'Glacial Bolt', extra={'slot': 'main', 'item': {'name': 'Redemption'}})
        self.assertEqual((got['verdict'], got['invalid'], got['weapon']), ('blocked', True, None))
        self.assertFalse([r for r in got['gained'] + got['moved'] if r['kind'] == 'offence'])
        chain = ask('versus', 'Glacial Bolt', 'Herald of Ice', extra={'slot': 'gloves', 'item': {'name': 'Plaguefinger'}})
        self.assertNotIn(chain['verdict'], ('better', 'guard', 'glass', 'shell', 'same'))

    def test_trial_and_undo(self):
        a, b = build('Glacial Bolt', 'Herald of Ice'), build('Glacial Bolt', 'Herald of Ice', main={'name': 'Redemption'})
        before = json.dumps(a, sort_keys=True)
        first = s.DAMAGE.handle({**a, 'op': 'damage'})
        got = s.DAMAGE.handle({'op': 'damagetry', 'lang': 'tr', 'before': a, 'after': b})
        self.assertTrue(got['invalid'])
        self.assertEqual([g['status'] for g in got['gates']], ['blocked'])
        self.assertFalse([p for p in got['parts'] if (p.get('ratio') or 0) > 0])
        self.assertEqual({p['name']: p['change'] for p in got['parts'] if 'Herald' in p['name']}, {'Herald of Ice': 'idle'})          # onu başlatan Freeze -> Shatter halkası koptu; "değişmedi" denemez
        self.assertEqual(json.dumps(a, sort_keys=True), before)
        self.assertEqual(json.dumps(s.DAMAGE.handle({**a, 'op': 'damage'})), json.dumps(first))
        self.assertFalse([p for p in got['parts'] if p.get('base')])          # yeni silahın yüksek tabanı kazanç gibi gösterilmez
        back = s.DAMAGE.handle({'op': 'damagetry', 'lang': 'tr', 'before': b, 'after': a})
        self.assertFalse(back['invalid'] or back['gates'])

    def test_support_ban_breaks_the_chain_of_its_own_skill(self):
        a = build('Glacial Bolt', 'Herald of Ice')
        for name, still in (('Biting Frost I', False), ('Elemental Focus', False), ('Pure Brutality', False), ('Magnified Area I', True)):
            b = json.loads(json.dumps(a))
            b['skills'][0]['supports'] = [next(i for i, g in s.gems.items() if g['name'] == name)]
            got = s.DAMAGE.handle({'op': 'damagetry', 'lang': 'tr', 'before': a, 'after': b})
            herald = next(p for p in got['parts'] if p['name'] == 'Herald of Ice')
            self.assertEqual(bool(got['chains']['lost']), not still, name)
            self.assertEqual(herald['change'] != 'idle', still, name)
            load = s.BENCH.setup(b, 'tr')[0]
            self.assertEqual(set(load['muted']), set() if still else {'gem:' + GEM['Glacial Bolt']}, name)          # yasak yalnız takılı olduğu skill'e

    def test_decoder_names_the_blocker(self):
        got = s.DECODER.analyse(build('Glacial Bolt', 'Herald of Ice', main={'name': 'Redemption'}))
        item = next(i for i in got['items'] if i['name'] == 'Redemption')
        self.assertEqual(item['classes'], ['blocker'])
        self.assertIn('Glacial Bolt', item['role'])
        got = s.DECODER.analyse(build('Explosive Grenade', main={'name': 'Redemption'}))
        self.assertNotIn('blocker', next(i for i in got['items'] if i['name'] == 'Redemption')['classes'])

    def test_explore(self):
        red, bolt = 'unique:Redemption', 'gem:' + GEM['Glacial Bolt']
        ix = s.BENCH.ix
        self.assertFalse(ix.fits(red, bolt))
        self.assertTrue(ix.fits(red, 'gem:' + GEM['Explosive Grenade']))
        x = s.EXPLORER
        load = {'main': s.BENCH.d.item({'name': 'Redemption'}), 'off': None, 'main2': None, 'off2': None, 'items': []}
        self.assertEqual(x.fits(ix.sources[bolt], load), 'no')

    def test_decoder(self):
        a, b = build('Glacial Bolt'), build('Glacial Bolt', main={'name': 'Redemption'})
        self.assertEqual([g['status'] for g in s.DECODER.whatif({'before': a, 'after': b})['gates']], ['blocked'])
        alt = s.DECODER.alternatives({'slot': 'main', 'build': build('Glacial Bolt', main={'name': 'Mist Whisper'})})
        self.assertFalse({r['name'] for r in (alt or {}).get('rows', [])} & self.bad)

    def test_keystones(self):
        c = s.GEAR.look(build('Glacial Bolt'))
        u = {'name': 'Redemption', 'slot': 'weapon', 'type': 'Crossbow'}
        self.assertFalse(s.STONES.holds(u, c, {'nodes': []}))

    def test_random_builds_agree(self):
        """Kapı 'tamamen uyumsuz' dediyse atölyenin kendi okuması da ana skill'i kapalı ya da hasarsız bulur."""
        for skill in ('Glacial Bolt', 'Fireball', 'Lightning Arrow', 'Earthquake'):
            need = s.BENCH.ix.sources['gem:' + GEM[skill]]['weapon']
            main = {'type': re.split(r', | or ', need)[0], 'name': 'x'} if need else {'base': 'Roaring Staff'}
            for name in ('Redemption', 'Screamcatcher', 'Splinter of Lorrata', "Tyranny's Grip", 'The Empty Roar'):
                got = see('main', {'name': name}, skill, main=main)
                real = s.BENCH.analyse(build(skill, main={'name': name}), ideas=False)
                row = next(r for r in real['skills'] if r['name'] == skill)
                works = row['status'] in ('yes', 'set2') and bool((real['damage'] or {}).get('types'))
                self.assertEqual((skill, name, got['status'] != 'blocked'), (skill, name, works))


def names(got, group):
    return [r.get('name') if group != 'blocked' else r['item'] for r in got[group]]


class Groups(unittest.TestCase):
    """Unique önerileri üç grupta: şimdi kullanılabilir, gelecekte kullanılabilir, uyumsuz. Bilinmeyen sayı hiçbirine sokulmaz."""
    def uniques(self, skill, slot='main', **char):
        return ask('uniques', skill, char=char, extra={'slot': slot})

    def test_redemption(self):
        bolt = self.uniques('Glacial Bolt')
        row = next(r for r in bolt['blocked'] if r['item'] == 'Redemption')
        self.assertTrue(row['invalid'])
        self.assertIn('Ammunition', row['text'])
        self.assertIn('Grenade', row['instead'])                                   # başka mekanikle çalışacağı söylenir
        for group in ('rows', 'later', 'unsure'):
            self.assertNotIn('Redemption', names(bolt, group))
        grenade = self.uniques('Explosive Grenade')
        self.assertIn('Redemption', names(grenade, 'rows'))
        self.assertNotIn('Redemption', names(grenade, 'blocked'))
        self.assertIn('Redemption', names(self.uniques('Explosive Grenade', str=80), 'later'))      # mekanik uyar, Strength yetmez

    def test_level(self):
        got = self.uniques('Glacial Bolt', level=70)
        row = next(r for r in got['later'] if r['name'] == 'The Last Lament')
        self.assertEqual([(m['key'], m['need'], m['have'], m['short']) for m in row['missing']], [('level', 75, 70, 5)])
        self.assertEqual((row['fit'], row['wear']), ('no', False))
        self.assertNotIn('The Last Lament', names(got, 'rows'))
        self.assertIn('The Last Lament', names(self.uniques('Glacial Bolt', level=75), 'rows'))

    def test_attributes(self):
        got = self.uniques('Glacial Bolt', str=65, dex=77)
        row = next(r for r in got['later'] if r['name'] == 'The Last Lament')
        self.assertEqual({m['name']: m['short'] for m in row['missing']}, {'Strength': 24, 'Dexterity': 12})
        self.assertIn('Eksik Strength: 24', ' '.join(row['wearSay']))
        self.assertEqual(see('main', {'name': 'The Last Lament'}, 'Glacial Bolt', char={'str': 65, 'dex': 77})['missing'], row['missing'])      # eşya penceresi aynı hükmü verir

    def test_active_list_is_wearable(self):
        for skill, slot in (('Glacial Bolt', 'main'), ('Fireball', 'helmet'), ('Lightning Arrow', 'gloves')):
            for char in ({'level': 40, 'str': 60, 'dex': 60, 'int': 60}, {'level': 80, 'str': 120, 'dex': 40, 'int': 30}):
                got = s.GEAR.handle({**build(skill, main=XBOW if skill == 'Glacial Bolt' else {'base': 'Roaring Staff'} if skill == 'Fireball' else {'type': 'Bow', 'name': 'x'}, char=char), 'op': 'uniques', 'slot': slot})
                for r in got['rows']:
                    self.assertLessEqual(r['level'], char['level'], r['name'])
                    self.assertFalse([k for k in ('str', 'dex', 'int') if r['req'].get(k, 0) > char[k]], r['name'])
                    self.assertFalse(r['gate']['critical'], r['name'])
                for r in got['later']:
                    self.assertTrue(r['missing'] or r['block'], r['name'])

    def test_unknown_is_not_zero_and_not_met(self):
        body = build('Glacial Bolt')
        body['char'] = {'level': 80}
        got = s.GEAR.handle({**body, 'op': 'uniques', 'slot': 'main'})
        self.assertFalse([r['name'] for r in got['rows'] if any(r['req'].get(k) for k in ('str', 'dex', 'int'))])
        row = next(r for r in got['unsure'] if r['name'] == 'The Last Lament')
        self.assertEqual((row['fit'], row['missing'], [m['key'] for m in row['need']]), ('unknown', [], ['str', 'dex']))
        self.assertNotIn('The Last Lament', names(got, 'later'))                     # bilinmeyen sayı "eksik" de sayılmaz
        body['char'] = {'level': 80, 'str': 10}
        row = next(r for r in s.GEAR.handle({**body, 'op': 'uniques', 'slot': 'main'})['later'] if r['name'] == 'The Last Lament')
        self.assertEqual(([m['key'] for m in row['missing']], [m['key'] for m in row['need']]), (['str'], ['dex']))

    def test_critical_chain(self):
        got = ask('uniques', 'Glacial Bolt', 'Herald of Ice', extra={'slot': 'gloves'})
        for r in got['rows'] + got['later'] + got['unsure']:
            self.assertFalse(r['gate']['critical'], r['name'])
        self.assertTrue(G.light(s.GEAR.look(build('Glacial Bolt', 'Herald of Ice')), s.BENCH.d.item({'name': 'Plaguefinger'}), 'gloves'))          # Freeze -> Shatter -> Herald of Ice zincirini koparır

    def test_every_advisor_asks_the_same_gate(self):
        """Seviyenin yetmediği unique hiçbir öneri listesinde yok."""
        low = {'level': 30, 'str': 60, 'dex': 60, 'int': 60}
        ideas = s.BENCH.analyse(build('Glacial Bolt', main=None, char=low))['ideas']
        c = {'load': {'main': None, 'off': None, 'main2': None, 'off2': None, 'items': []}, 'char': low}
        for r in ideas['weapons'] + ideas['items']:
            item = s.BENCH.d.item({'name': r['card']['name']})
            self.assertIsNot(G.wear(c, item, G.place(item['slot']))['ok'], False, item['name'])
        self.assertFalse(s.STONES.holds({'name': 'The Last Lament', 'slot': 'weapon', 'type': 'Crossbow'}, s.GEAR.look(build('Glacial Bolt', char={'level': 70})), {'nodes': []}))


class Requirements(unittest.TestCase):
    """Takma şartı: eşyanın kendi satırları, çıkan eşyanın niteliği, ticaret sınırları."""
    def test_lines_change_the_requirement_of_their_own_item(self):
        need = lambda *lines: linerules.required({'level': 60, 'str': 100, 'dex': 40}, list(lines))
        self.assertEqual(need(), {'level': 60, 'str': 100, 'dex': 40})
        self.assertEqual(need('Has no Attribute Requirements'), {'level': 60})
        self.assertEqual(need('100% increased Attribute Requirements'), {'level': 60, 'str': 200, 'dex': 80})
        self.assertEqual(need('50% increased Strength Requirement'), {'level': 60, 'str': 150, 'dex': 40})
        self.assertEqual(need('+200 Intelligence Requirement'), {'level': 60, 'str': 100, 'dex': 40, 'int': 200})
        self.assertEqual(need('Skill Gems have no Attribute Requirements', 'Ignore Strength Requirements of main hand Weapon'), need())          # başka parçaların şartı

    def test_own_bonus_never_meets_its_own_requirement(self):
        item = {'name': 'Q', 'base': 'Siege Crossbow', 'lines': ['+50 to Strength', '+(10-20) to all Attributes'], 'req': {'level': 60, 'str': 100, 'dex': 40}}
        got = see('main', item, 'Glacial Bolt', char={'str': 80})
        self.assertEqual((got['wear'], [(m['key'], m['short']) for m in got['missing']]), ('no', [('str', 20)]))
        self.assertIn('kendi niteliği', ' '.join(r['text'] for r in got['reasons']))

    def test_bonus_of_the_replaced_item_leaves(self):
        old = [('gloves', {'name': 'Old', 'base': '', 'lines': ['+30 to Strength', '+(4-8) to Strength and Dexterity']})]
        new = {'name': 'New', 'slot': 'gloves', 'base': '', 'lines': ['+10% to Fire Resistance'], 'req': {'level': 10, 'str': 180}}
        self.assertEqual([(m['have'], m['short']) for m in see('gloves', new, 'Glacial Bolt', items=old)['missing']], [(164, 16)])
        self.assertEqual(see('boots', {**new, 'slot': 'boots'}, 'Glacial Bolt', items=old)['wear'], 'yes')

    def test_trade_limits(self):
        def limits(slot, **kw):
            return {r['key']: (r['state'], r['max']) for r in ask('rare', 'Glacial Bolt', extra={'slot': slot}, **kw)['wearable']}
        self.assertEqual(limits('main', char={'level': 70, 'str': 81, 'dex': 82, 'int': 83}), {'level': ('ok', 70), 'str': ('ok', 81), 'dex': ('ok', 82), 'int': ('ok', 83)})
        self.assertEqual(limits('main', char={'level': 71, 'str': 90, 'dex': 82, 'int': 83})['str'], ('ok', 90))                   # karakter değişince sınır da değişir
        self.assertEqual(limits('main', char={'dex': None})['dex'], ('unknown', None))
        self.assertEqual(limits('ring1'), {'level': ('ok', 80)})
        self.assertEqual(limits('gloves', items=[('gloves', {'name': 'Old', 'base': '', 'lines': ['+30 to Strength']})])['str'], ('ok', 170))

    def test_trade_limits_follow_equip_rules(self):
        rules = [('helmet', {'name': 'Rule', 'base': '', 'lines': ["Giant's Blood"]})]
        load = s.BENCH.setup(build('Boneshatter', main={'base': 'Oak Greathammer'}, items=rules), 'tr')[0]
        on = s.BENCH.d.gear.effects(load, ('main', 'off'))
        got = {r['key']: r for r in ask('rare', 'Boneshatter', main={'base': 'Oak Greathammer'}, items=rules, extra={'slot': 'main'})['wearable']}
        times = 3 if 'triple' in on else 2 if 'double' in on else 1
        self.assertGreater(times, 1)
        self.assertEqual((got['str']['times'], got['str']['max']), (times, 200 // times))

if __name__ == '__main__':
    unittest.main()
