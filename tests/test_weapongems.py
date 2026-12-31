"""Silah DPS Hesaplayıcı'nın skill + support hesabı (weapongems.py).  python -m unittest tests.test_weapongems"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
READY = all((ROOT / 'data' / n).exists() for n in ('gems.json', 'damage.json', 'catalog.json', 'items.json', 'tree.json'))
if READY:
    import server

DAGGER = {'name': 'Gale Thirst', 'base': 'Obsidian Dagger', 'damage': {'Physical': 134.5, 'Cold': 43.5}, 'aps': 1.9, 'crit': 15, 'crit_multiplier': 2}
PLAIN = {'damage': {'Physical': 100}, 'aps': 1.5, 'crit': 0, 'crit_multiplier': 2}


@unittest.skipUnless(READY, 'data/ yok')
class Hits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gem = {g['name']: i for i, g in server.gems.items()}

    def ask(self, op, **more):
        return server.WEAPONGEMS.handle({'lang': 'tr', 'op': op, **more})

    def hit(self, skill, *supports, weapons=(PLAIN,), level=16):
        return self.ask('weaponhit', id=self.gem[skill], level=level, supports=[self.gem[s] for s in supports], weapons=list(weapons))

    def lead(self, *args, **more):
        return self.hit(*args, **more)['weapons'][0]['parts'][0]

    def test_skill_multiplier_and_speed(self):
        x = self.lead('Blade of Night')                       # 16. seviye: %141 hasar, %20 yavaş saldırı
        self.assertAlmostEqual(x['mean'], 141, places=1)
        self.assertAlmostEqual(x['dps'], 100 * 1.41 * 1.5 * 0.8, places=1)

    def test_tooltip_numbers_replace_the_base(self):
        x = self.lead('Blade of Night', weapons=(DAGGER,))
        self.assertAlmostEqual(x['mean'], 178 * 1.41 * 1.15, delta=0.1)
        self.assertAlmostEqual(x['rate'], 1.9 * 0.8, places=3)

    def test_brutality_both_ways(self):
        x = self.lead('Blade of Night', 'Brutality II', weapons=(DAGGER,))        # hasarın %30'u ek Physical, elemental yarıya
        self.assertAlmostEqual(x['types']['Physical'], (134.5 + 178 * 0.3) * 1.41, delta=0.1)
        self.assertAlmostEqual(x['types']['Cold'], 43.5 * 1.41 / 2, delta=0.1)

    def test_critical_multiplier(self):
        x = self.lead('Blade of Night', weapons=({**PLAIN, 'crit': 10, 'crit_multiplier': 2.5},))
        self.assertAlmostEqual(x['more'], 1.15, places=4)

    def test_support_share_equals_the_real_difference(self):
        r = self.hit('Blade of Night', 'Brutality II', 'Rapid Attacks I', weapons=(DAGGER,))
        less = self.lead('Blade of Night', 'Brutality II', weapons=(DAGGER,))
        gain = {w['name']: w['gain'] for w in r['worth']}
        self.assertAlmostEqual(gain['Rapid Attacks I'], 100 * (r['weapons'][0]['parts'][0]['dps'] / less['dps'] - 1), delta=0.06)

    def test_secondary_parts_have_no_dps(self):
        parts = self.hit('Blade of Night')['weapons'][0]['parts']
        self.assertEqual([p['dps'] is not None for p in parts], [True, False, False])

    def test_no_dps_says_why(self):
        x = self.lead('Cyclone')
        self.assertIsNone(x['dps'])
        self.assertTrue(x['mean'] and x['missing'])

    def test_wrong_weapon_and_empty_weapon(self):
        self.assertIn('Bow', self.hit('Lightning Arrow', weapons=(DAGGER,))['weapons'][0]['stop'])
        self.assertIn('stop', self.hit('Blade of Night', weapons=({},))['weapons'][0])
        self.assertIn('parts', self.hit('Lightning Arrow')['weapons'][0])           # türü bilinmeyen silah skill'e uyar sayılır

    def test_bad_requests(self):
        self.assertIsNone(self.ask('weaponhit', id='yok'))
        self.assertIsNone(self.ask('weaponsupports', id=['x']))
        r = self.ask('weaponhit', id=self.gem['Blade of Night'], level='x', supports=['yok', 5], weapons=[{**PLAIN, 'aps': float('nan')}, 'x'])
        self.assertEqual((r['worth'], 'stop' in r['weapons'][1]), ([], True))

    def test_lists(self):
        skills = self.ask('weaponskills')['skills']
        names = {s['name'] for s in skills}
        self.assertTrue({'Blade of Night', 'Shadow Extraction', 'Lightning Arrow'} <= names)
        self.assertFalse({'Herald of Ash', 'Blood Nova', 'Fireball'} & names)
        s = self.ask('weaponsupports', id=self.gem['Blade of Night'])
        self.assertTrue(s['supports'][0]['rec'] and all(x['family'] for x in s['supports']))

    def test_traps(self):
        self.assertIn('parts', self.hit('Fire Trap')['weapons'][0])


if __name__ == '__main__':
    unittest.main()
