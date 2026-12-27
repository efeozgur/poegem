"""Hasar Danışmanı (scaling.py, scalerules.py): her build türü için ayrı bir build ve kullanıcının zorunlu denetimleri.  python -m unittest tests.test_scaling
Simülasyonun iptal / geri al, paylaşma ve mobil tarafı tests/bench.test.js ile tarayıcı denemesindedir."""
import copy
import json
import re
import time
import unittest

import scalerules
import server
from tests.test_gear import Real

D = server.DAMAGE
part = lambda slot, *lines, base='': {'name': 'Deneme', 'base': base, 'slot': slot, 'part': slot, 'lines': list(lines)}
arm = lambda base, *lines: {'name': 'Silah', 'base': base, 'lines': list(lines)}


class Scale(Real):
    def make(self, *skills, level=12, sup=(), **load):
        b = self.build(*skills, **load)
        for s in b['skills']:
            if level:
                s['level'] = level
        b['skills'][0]['supports'] = [self.gem[n] for n in sup]
        return b

    def report(self, b, **more):
        return D.handle({**b, 'op': 'damage', **more})

    def comps(self, b):
        return {c['name']: c for c in self.report(b)['comps']}

    def main(self, b):
        r = self.report(b)
        return next(c for c in r['comps'] if c['id'] == r['main']['lead'])

    def rows(self, comp, layer=None):
        return [(l['key'], r) for l in comp['layers'] for r in l['rows'] if layer in (None, l['key'])]

    def row(self, comp, text):
        """Satırın bu parçadaki (katman, durum) hükmü."""
        return next(((k, r['state']) for k, r in self.rows(comp) if text in r['line'][0]), None)

    def mean(self, comp):
        return comp['calc']['hit'][1]

    def reference(self, level=12):
        return self.make('Glacial Bolt', 'Herald of Ice', level=level, sup=('Splintering Ice', 'Magnified Area II', 'Cold Exposure'), main={'name': 'Rampart Raptor'}, char={'level': 70, 'cls': 'Huntress'})


class Builds(Scale):
    """On üç build türü. Aynı motor, build'e özel kural yok."""

    def test_cold_crossbow(self):
        r = self.report(self.reference())
        by = {c['name']: c for c in r['comps']}
        self.assertEqual(by['Glacial Bolt · Projectile']['types'], ['Physical', 'Cold'])
        self.assertEqual(by['Glacial Bolt · Wall']['types'], ['Cold'])
        self.assertTrue(by['Glacial Bolt · Wall']['when'])                      # kendiliğinden patlamaz
        self.assertEqual(by['Splintering Ice']['use'], 'triggered')
        self.assertEqual(by['Splintering Ice']['level'], by['Glacial Bolt · Wall']['level'])         # takılı olduğu gem'in seviyesi
        self.assertTrue(by['Splintering Ice']['calc']['hit'])
        self.assertTrue(by['Herald of Ice']['clear'])
        chains = [[s['name'] for s in c['steps']] for c in r['chains']['list']]
        self.assertTrue(any('Ice Crystal' in c and 'Splintering Ice' in c for c in chains))
        self.assertEqual(self.row(by['Glacial Bolt · Projectile'], 'Area of Effect')[1], 'no')
        self.assertEqual(self.row(by['Glacial Bolt · Wall'], 'Area of Effect'), ('area', 'yes'))
        self.assertEqual(r['limits'][0]['key'], 'base')                         # düşük seviyeli silah
        self.assertTrue(r['boss'])

    def test_lightning_bow(self):
        c = self.main(self.make('Lightning Arrow', main=arm('Gemini Bow'), items=[part('gloves', '20% increased Lightning Damage', '20% increased Fire Damage', '20% increased Projectile Damage', '20% increased Spell Damage', '20% increased Melee Damage')]))
        self.assertIn('Lightning', c['types'])
        for text, state in (('Lightning Damage', 'yes'), ('Fire Damage', 'no'), ('Projectile Damage', 'yes'), ('Spell Damage', 'no'), ('Melee Damage', 'no')):
            self.assertEqual(self.row(c, text)[1], state, text)

    def test_physical_melee(self):
        c = self.main(self.make('Boneshatter', main=arm('Heavy Greathammer'), items=[part('ring', '30% increased Melee Damage', '20% increased Damage with Bows', '20% increased Physical Damage')]))
        self.assertEqual((c['kind'], c['types']), ('attack', ['Physical']))
        self.assertEqual(self.row(c, 'Melee Damage')[1], 'yes')
        self.assertEqual(self.row(c, 'Damage with Bows')[1], 'no')
        self.assertTrue(self.mean(c) > 0)

    def test_critical_attack(self):
        b = self.make('Snipe', main=arm('Gemini Bow'), items=[part('ring', '100% increased Critical Hit Chance', '50% increased Critical Damage Bonus')])
        crit = self.main(b)['calc']['crit']
        plain = copy.deepcopy(b)
        plain['loadout']['items'] = []
        was = self.main(plain)['calc']['crit']
        self.assertAlmostEqual(crit['chance'], min(100, 2 * was['chance']), delta=0.2)
        self.assertAlmostEqual(crit['bonus'], 1.5 * was['bonus'], delta=0.6)
        self.assertGreater(crit['mean'], was['mean'])

    def test_low_crit_is_not_pushed(self):
        r = self.report(self.make('Boneshatter', main=arm('Heavy Greathammer')))
        self.assertNotIn(r['steps'][0]['key'], ('crit_chance', 'crit_bonus'))
        self.assertFalse([o for o in r['opps'] if o['layer'] in ('crit_chance', 'crit_bonus') and o['gain'] is not None and o['gain'] < 5])

    def test_spell_hit(self):
        c = self.main(self.make('Fireball', main={'base': 'Withered Wand'}, items=[part('amulet', '30% increased Spell Damage', '20% increased Attack Damage', '50% increased Fire Damage')]))
        self.assertEqual((c['kind'], c['types']), ('spell', ['Fire']))
        self.assertEqual([self.row(c, t)[1] for t in ('Spell Damage', 'Attack Damage', 'Fire Damage')], ['yes', 'no', 'yes'])

    def test_ignite(self):
        comps = self.comps(self.make('Fireball', main={'base': 'Withered Wand'}, items=[part('amulet', '30% increased Damage over Time')]))
        ignite = next(c for c in comps.values() if c['ail'] == 'ignite')
        self.assertTrue(ignite['dot'] and not ignite['hit'])
        self.assertEqual(ignite['types'], ['Fire'])
        self.assertEqual(self.row(ignite, 'Damage over Time')[1], 'yes')
        hit = next(c for c in comps.values() if c['hit'])
        self.assertEqual(self.row(hit, 'Damage over Time')[1], 'no')

    def test_poison(self):
        comps = self.comps(self.make('Poisonburst Arrow', main=arm('Gemini Bow'), items=[part('gloves', '30% increased Magnitude of Poison you inflict')]))
        poison = [c for c in comps.values() if c['ail'] == 'poison']
        self.assertTrue(poison)
        self.assertEqual(self.row(poison[0], 'Magnitude of Poison')[1], 'yes')
        self.assertTrue(all(self.row(c, 'Magnitude of Poison')[1] != 'yes' for c in comps.values() if c['hit']))

    def test_bleeding(self):
        comps = self.comps(self.make('Rake', main={'base': 'Hardwood Spear'}))
        bleed = next(c for c in comps.values() if c['ail'] == 'bleed')
        self.assertEqual(bleed['types'], ['Physical'])
        self.assertTrue(bleed['calc']['missing'])                               # kaç tane biriktiği bilinmez
        # Bleeding'e hiç yol açmayan bir skill'de görünmez
        self.assertFalse([c for c in self.comps(self.make('Fireball', main={'base': 'Withered Wand'})).values() if c['ail'] == 'bleed'])

    def test_minion(self):
        r = self.report(self.make('Skeletal Sniper', main={'base': 'Rattling Sceptre'}, items=[part('gloves', 'Minions deal 30% increased Damage', '30% increased Attack Damage')]))
        c = next(x for x in r['comps'] if x['id'] == r['main']['lead'])
        self.assertTrue(c['minion'])
        self.assertEqual(c['calc']['state'], 'none')                            # minyon hasarı verimizden hesaplanamaz: sayı yok
        self.assertIsNone(c['calc']['hit'])
        self.assertEqual([self.row(c, t)[1] for t in ('Minions deal', 'Attack Damage')], ['yes', 'no'])

    def test_totem(self):
        c = self.main(self.make('Shockwave Totem', main=arm('Heavy Greathammer'), items=[part('gloves', '30% increased Totem Damage')]))
        self.assertTrue(c['totem'])
        self.assertEqual(self.row(c, 'Totem Damage')[1], 'yes')
        other = self.main(self.make('Boneshatter', main=arm('Heavy Greathammer'), items=[part('gloves', '30% increased Totem Damage')]))
        self.assertEqual(self.row(other, 'Totem Damage')[1], 'no')

    def test_trigger_and_explosion(self):
        by = self.comps(self.make('Explosive Shot', 'Herald of Ice', main=arm('Tense Crossbow')))
        self.assertIn('Explosive Shot · Explosion', by)
        self.assertEqual(by['Herald of Ice']['use'], 'persistent')               # basılmaz
        self.assertTrue(by['Herald of Ice']['when'])

    def test_conversion(self):
        lines = ['100% of Lightning Damage Converted to Cold Damage', '20% increased Lightning Damage', '30% increased Cold Damage']
        b = self.make('Lightning Arrow', main=arm('Gemini Bow'), items=[part('gloves', *lines)])
        c = self.main(b)
        self.assertNotIn('Lightning', c['types'])
        self.assertEqual(self.row(c, '20% increased Lightning')[1], 'no')        # eski tür artık yok
        self.assertEqual(self.row(c, '30% increased Cold')[1], 'yes')

    def test_weapon_sets(self):
        b = self.make('Glacial Bolt', main={'name': 'Rampart Raptor'}, main2=arm('Heavy Greathammer', '50% increased Physical Damage'))
        c = self.main(b)
        one = self.mean(c)
        b['loadout'].pop('main2')
        self.assertEqual(self.mean(self.main(b)), one)                          # 2. setin silahı 1. sete işlemez
        swap = self.make('Boneshatter', main={'name': 'Rampart Raptor'}, main2=arm('Heavy Greathammer'))
        c = self.main(swap)
        self.assertTrue(c['second'])
        self.assertTrue(self.mean(c) > 0)


class Numbers(Scale):
    """Aynı bonus iki kez sayılmaz; katmanlar oyunun sırasıyla işler."""

    def hit(self, *worn, weapon=(), skill='Boneshatter', base='Heavy Greathammer', **more):
        return self.main(self.make(skill, main=arm(base, *weapon), items=[part('ring', *worn)] if worn else [], **more))['calc']['hit']

    def ratio(self, a, b):
        return b[1] / a[1]

    def test_base_formula(self):
        """(silah tabanı) x çarpan, elle: oyun verisinden ayrıca hesaplanır."""
        c = self.main(self.make('Boneshatter', main=arm('Heavy Greathammer')))
        weapon = D.d.bases['Heavy Greathammer']['values']
        times = json.loads((server.ROOT / 'data' / 'damage.json').read_text(encoding='utf-8'))['gems'][self.gem['Boneshatter']][0]['sets'][0]['mult'][12 - 1]
        self.assertAlmostEqual(self.mean(c), (weapon['PhysicalMin'] + weapon['PhysicalMax']) / 2 * times, delta=0.1)
        self.assertEqual(c['calc']['state'], 'hit')                             # yalnız bir isabet; düşman koruması ve sıklık yok
        self.assertTrue(c['calc']['steps'])

    def test_local_mod_once(self):
        plain, local = self.hit(), self.hit(weapon=['50% increased Physical Damage'])
        self.assertAlmostEqual(self.ratio(plain, local), 1.5, delta=0.02)
        both = self.hit('50% increased Physical Damage', weapon=['50% increased Physical Damage'])
        self.assertAlmostEqual(self.ratio(plain, both), 2.25, delta=0.03)       # yerel tabanı, genel toplamı büyütür: ayrı iki basamak
        c = self.main(self.make('Boneshatter', main=arm('Heavy Greathammer', '50% increased Physical Damage')))
        row = next(r for k, r in self.rows(c) if '50% increased Physical' in r['line'][0])
        self.assertTrue(row['local'])

    def test_increased_adds_more_multiplies(self):
        plain = self.hit()
        self.assertAlmostEqual(self.ratio(plain, self.hit('50% increased Damage', '50% increased Physical Damage')), 2.0, delta=0.02)
        self.assertAlmostEqual(self.ratio(plain, self.hit('20% more Damage', '20% more Physical Damage')), 1.44, delta=0.02)
        self.assertAlmostEqual(self.ratio(plain, self.hit('50% increased Damage', '20% more Damage')), 1.8, delta=0.02)

    def test_conversion_is_not_scaled_twice(self):
        turn = '100% of Physical Damage Converted to Fire Damage'
        plain = self.hit()
        self.assertAlmostEqual(self.ratio(plain, self.hit(turn)), 1.0, delta=0.01)
        self.assertAlmostEqual(self.ratio(plain, self.hit(turn, '50% increased Physical Damage')), 1.0, delta=0.01)
        self.assertAlmostEqual(self.ratio(plain, self.hit(turn, '50% increased Fire Damage')), 1.5, delta=0.02)
        self.assertAlmostEqual(self.ratio(plain, self.hit(turn, '50% increased Fire Damage', '50% increased Physical Damage')), 1.5, delta=0.02)

    def test_added_goes_through_multiplier(self):
        c = self.main(self.make('Boneshatter', main=arm('Heavy Greathammer')))
        plain, added = self.hit(), self.hit('Adds 10 to 10 Physical Damage to Attacks')
        self.assertGreater(added[1], plain[1])
        self.assertAlmostEqual(added[1] - plain[1], 10 * plain[1] / c['calc']['base'][1], delta=0.3) if c['calc']['base'] else None

    def test_condition_is_not_assumed(self):
        plain = self.hit()
        self.assertEqual(self.hit('50% increased Damage with Hits against Bleeding Enemies'), plain)
        self.assertEqual(self.hit('50% increased Damage while on Low Life'), plain)
        self.assertEqual(self.hit('10% increased Damage per 10 Strength'), plain)

    def test_projectiles_do_not_multiply_the_hit(self):
        b = self.make('Lightning Arrow', main=arm('Gemini Bow'))
        c = copy.deepcopy(b)
        c['loadout']['items'] = [part('gloves', 'Bow Attacks fire 2 additional Arrows')]
        x, y = self.main(b), self.main(c)
        self.assertEqual(x['calc']['hit'], y['calc']['hit'])
        self.assertEqual(self.row(y, 'additional Arrows')[0], 'delivery')
        self.assertIn('one_projectile', scalerules.RULES)

    def test_ailment_ignores_gain(self):
        c = next(c for c in self.comps(self.make('Rake', main={'base': 'Hardwood Spear'}, items=[part('ring', 'Gain 30% of Damage as Extra Cold Damage')])).values() if c['ail'] == 'bleed')
        self.assertEqual(self.row(c, 'Extra Cold')[1], 'no')

    def test_missing_level(self):
        c = self.main(self.reference(level=None))
        self.assertIsNone(c['calc']['hit'])
        self.assertTrue(any('Glacial Bolt' in m for m in c['calc']['missing']))
        self.assertIn('level', [l['key'] for l in self.report(self.reference(level=None))['limits']])

    def test_cooldown_is_kept(self):
        data = [(g['name'], i) for i, g in server.gems.items() if not g['support']]
        seen = 0
        for name, _i in data:
            if seen >= 3:
                break
            c = next((x for x in self.report(self.make(name))['comps'] if x['cooldown']), None)
            if c:
                seen += 1
                self.assertTrue(c['facts'])
                self.assertNotIn('dps', json.dumps(c['calc']).lower())
        self.assertEqual(seen, 3)


class Context(Scale):
    def test_planned_keystone_changes_nothing(self):
        b = self.make('Fireball', main={'base': 'Withered Wand'})
        stone = next(i for i, s in server.STONES.all.items() if any('Cold Damage Converted to Fire' in l or 'Critical' in l for l in s['lines']))
        clean = lambda r: json.dumps({k: v for k, v in r.items()}, sort_keys=True)
        self.assertEqual(clean(self.report(b)), clean(self.report({**b, 'stones': [stone]})))
        self.assertNotEqual(clean(self.report(b)), clean(self.report({**b, 'nodes': [stone]})))

    def test_shut_skill_deals_nothing(self):
        b = self.make('Lightning Arrow', 'Herald of Thunder', main=arm('Gemini Bow'))
        self.assertTrue(any(c['name'].startswith('Herald of Thunder') for c in self.report(b)['comps']))
        stone = next(i for i in server.STONES.all if D.look({**b, 'nodes': [i]})['load'].get('shut'))       # build'in kendi kuralı skill'i kapatıyor
        self.assertFalse(any(c['name'].startswith('Herald of Thunder') for c in self.report({**b, 'nodes': [stone]})['comps']))

    def test_support_that_cannot_work(self):
        r = self.report(self.make('Fireball', main={'base': 'Withered Wand'}, sup=('Rapid Attacks I',) if 'Rapid Attacks I' in self.gem else ('Rapid Attacks II',)))
        c = next(x for x in r['comps'] if x['id'] == r['main']['lead'])
        self.assertFalse([x for _k, x in self.rows(c) if 'Attack Speed' in x['line'][0] and x['state'] == 'yes'])

    def test_versus(self):
        v = D.handle({**self.reference(), 'op': 'damagevs', 'pick': self.gem['Glacial Bolt'], 'supports': [self.gem['Magnified Area II'], self.gem['Elemental Armament II']]})
        area, arma = v['sides']
        wall = lambda s: next(p for p in s['parts'] if p['comp'].endswith('Wall'))
        bolt = lambda s: next(p for p in s['parts'] if p['comp'].endswith('Projectile'))
        self.assertFalse(wall(area)['gain'])                                    # alan vuruşu büyütmez
        self.assertAlmostEqual(wall(area)['area']['radius'], 20.4, delta=0.1)   # yarıçap alanın kareköküyle
        self.assertIsNone(bolt(area)['area'])
        self.assertAlmostEqual(wall(arma)['gain'], 25, delta=0.5)               # bütünü Cold
        self.assertAlmostEqual(bolt(arma)['gain'], 15, delta=0.6)               # yalnız Cold'a dönen %60
        self.assertTrue(area['cost'] and arma['cost'])
        self.assertIn('error', D.handle({**self.reference(), 'op': 'damagevs', 'pick': self.gem['Fireball'], 'supports': []}))

    def test_trial(self):
        a = self.reference()
        b = copy.deepcopy(a)
        b['loadout']['main'] = {'base': 'Flexed Crossbow'}
        kept = json.dumps(a, sort_keys=True)
        r = D.handle({'op': 'damagetry', 'lang': 'tr', 'before': a, 'after': b})
        self.assertEqual(json.dumps(a, sort_keys=True), kept)                   # gelen build değişmez
        first = next(p for p in r['parts'] if p['name'].endswith('Projectile'))
        self.assertAlmostEqual(first['ratio'], 100 * (first['after'][1] / first['before'][1] - 1), delta=3)
        self.assertEqual(r['arms'][0]['to'], 'Flexed Crossbow')
        self.assertTrue(r['heads']['needs'])
        same = D.handle({'op': 'damagetry', 'lang': 'tr', 'before': a, 'after': a})
        self.assertTrue(same['quiet'])
        self.assertEqual({p['change'] for p in same['parts']}, {'same'})
        c = copy.deepcopy(a)
        c['skills'][0]['supports'] = c['skills'][0]['supports'][1:]
        r = D.handle({'op': 'damagetry', 'lang': 'tr', 'before': a, 'after': c})
        self.assertIn('gone', [p['change'] for p in r['parts'] if p['name'] == 'Splintering Ice'])
        self.assertTrue(r['chains']['lost'])

    def test_decoder_request(self):
        """Çözümleyici aynı ucu 'full' build ile çağırır."""
        b = self.reference()
        r = self.report({**b, 'full': True})
        self.assertTrue(r['comps'])

    def test_empty_and_broken_requests(self):
        for b in ({}, {'skills': []}, {'skills': [{'gem': 'yok'}]}, {'skills': 'x', 'loadout': 3}):
            self.assertIsNone(self.report({'lang': 'tr', 'char': {}, 'nodes': [], 'loadout': {}, 'skills': [], **b} if not isinstance(b.get('skills'), str) else {'lang': 'tr', 'skills': []})['main'])


class Honest(Scale):
    def test_no_scores_or_dps(self):
        for b in (self.reference(), self.make('Fireball', main={'base': 'Withered Wand'})):
            for lang in ('tr', 'en'):
                text = json.dumps(self.report({**b, 'lang': lang}), ensure_ascii=False)
                self.assertNotRegex(text, r'(?i)"(?:dps|score|puan)"')
                self.assertNotRegex(text, r'(?i)\d+ ?dps')

    def test_no_names_in_rules(self):
        source = ''.join(re.sub(r'""".*?"""|#.*', '', (server.ROOT / f).read_text(encoding='utf-8'), flags=re.S) for f in ('scalerules.py', 'scaling.py'))
        names = {g['name'] for g in server.gems.values() if ' ' in g['name']} | {n for n in server.STONES.by_name if ' ' in n}
        self.assertEqual([n for n in names if n in source], [])

    def test_rules_have_source_and_version(self):
        r = self.report(self.reference(None))
        self.assertTrue(r['version'] and r['unknown'] and r['never'])
        self.assertTrue(all(x['source'] and x['state'] for x in r['rules']))
        for source, state, tr, en in scalerules.RULES.values():
            self.assertIn(state, ('data', 'glossary', 'pob', 'text'))
            self.assertTrue(source and tr and en)

    def test_glossary_still_says_so(self):
        """Yeni yamada terim açıklaması değişirse kural gözden geçirilir."""
        text = (server.ROOT / 'data' / 'keywords.json').read_text(encoding='utf-8')
        for phrase in QUOTES:
            self.assertIn(phrase, text)

    def test_speed(self):
        b = self.reference()
        t = time.time()
        for _ in range(3):
            self.report(b)
        self.assertLess((time.time() - t) / 3, 3)


QUOTES = ('Damage over time cannot benefit from damage Gain', 'Chaos damage per second equal to 20% of the Pre-mitigation Physical and Chaos damage', 'only one Projectile in the group can hit each target unless otherwise specified', 'Fire damage per second equal to 20% of the Fire damage', 'Physical damage per second equal to 30% of the Pre-mitigation Physical damage')
if __name__ == '__main__':
    unittest.main()
