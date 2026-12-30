"""Seviyeye göre eşya (levelgear.py), gerçek oyun verisiyle.  python -m unittest tests.test_levelgear"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
READY = all((ROOT / 'data' / n).exists() for n in ('gems.json', 'uniques.json', 'catalog.json', 'items.json', 'tree.json'))
if READY:
    import levelgear
    import server


@unittest.skipUnless(READY, 'data/ yok')
class Levels(unittest.TestCase):
    def ask(self, level, items=(), lang='tr', **hands):
        gem = next(i for i, g in server.gems.items() if g['name'] == 'Ice Nova')
        body = {'lang': lang, 'char': {'cls': 'Witch', 'level': 97}, 'nodes': [], 'style': '', 'loadout': {**hands, 'items': list(items)}, 'skills': [{'gem': gem, 'role': 'main', 'supports': []}]}
        return {r['slot']: r for r in server.bench_body(json.dumps({**body, 'op': 'levelgear', 'level': level}))['rows']}

    def rare(self, slot, base, *lines):
        return {'name': 'Doom Test', 'base': base, 'rarity': 'rare', 'lines': list(lines), 'slot': slot.rstrip('12'), 'part': slot}

    def test_nothing_above_the_level(self):
        """Hiçbir taban, unique ya da kademe istenen seviyenin üstünde olamaz."""
        items = [self.rare('helmet', 'Ancestral Tiara', '+45% to Cold Resistance', '+180 to maximum Life', '120% increased Energy Shield'), self.rare('boots', 'Sekhema Sandals', '35% increased Movement Speed'),
                 {'name': "Atziri's Splendour", 'slot': 'body', 'part': 'body'}, {'name': 'Mageblood', 'slot': 'belt', 'part': 'belt'}]
        for level in (1, 20, 45, 70):
            rows = self.ask(level, items)
            self.assertEqual(set(rows), {'helmet', 'boots', 'body', 'belt'})
            for r in rows.values():
                self.assertTrue(all(b['level'] <= level for b in r['bases']) and all((u['level'] or 0) <= level for u in r['uniques']))
                self.assertTrue(all(x['tier']['lvl'] <= level for x in r['lines'] if x['state'] == 'ok') and all(x['from'] > level for x in r['lines'] if x['state'] == 'late'))
                self.assertNotIn(r['item'], [u['name'] for u in r['uniques']])

    def test_same_line_in_a_lower_tier(self):
        cold = next(x for x in self.ask(20, [self.rare('helmet', 'Ancestral Tiara', '+45% to Cold Resistance')])['helmet']['lines'])
        self.assertEqual((cold['state'], cold['tier']['line'][0], cold['tier']['stat'], cold['high']), ('ok', '+(11-15)% to Cold Resistance', 'explicit.stat_4220027924', True))
        self.assertLessEqual(cold['tier']['min'], 11)
        weak = self.ask(20, [self.rare('ring1', 'Sapphire Ring', '+5% to Cold Resistance')])['ring1']
        self.assertTrue(weak['now'])                                                       # taban 12, satır en düşük kademe: zaten takılır
        self.assertEqual(weak['lines'][0]['tier']['min'], 5)                               # aranan alt değer asıl eşyadakini geçmez

    def test_combined_line_is_split(self):
        body = self.ask(20, [{'name': "Atziri's Splendour", 'slot': 'body', 'part': 'body'}])['body']
        parts = {x['raw'] for x in body['lines'] if x.get('of')}
        self.assertTrue({'+1% to Fire Resistance', '+1% to Cold Resistance', '+1% to Lightning Resistance'} <= parts)
        self.assertEqual(levelgear.split('+30% to Cold Resistance'), [])
        self.assertEqual(levelgear.split('+(10-20) to Dexterity and Intelligence'), ['+1 to Dexterity', '+1 to Intelligence'])
        self.assertEqual(levelgear.split('-20% to all Elemental Resistances'), [])

    def test_minus_lines_are_not_searched(self):
        ring = self.ask(20, [{'name': 'Andvarius', 'slot': 'ring', 'part': 'ring1'}])['ring1']
        self.assertEqual({x['state'] for x in ring['lines'] if x['raw'].startswith('-')}, {'cost'})

    def test_weapon_keeps_its_type(self):
        main = self.ask(20, main={'name': 'Twisted Empyrean'})['main']
        self.assertEqual(main['cat'], 'weapon.twomace')
        self.assertTrue(main['bases'] and all(server.DISCOVERY.kinds[b['name']] == 'Two Hand Mace' for b in main['bases']))

    def test_bad_level_and_empty_build(self):
        self.assertEqual(self.ask(20), {})
        for bad in (0, 101, '20', None, True, 3.5):
            with self.assertRaises(ValueError):
                self.ask(bad)


if __name__ == '__main__':
    unittest.main()
