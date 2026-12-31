"""Deneme Alanı (lab.py): tek kart eklenir, fark ve nedeni söylenir.  python -m unittest tests.test_lab"""
import json
import unittest

import server

L = server.LAB
ID = {g['name']: g['id'] for g in server.gems.values()}


def ask(op, name, **more):
    return L.handle({'op': op, 'id': ID[name], 'level': 79, 'lang': 'tr', **more})


def attempt(name, add, kept=(), **more):
    return ask('labtry', name, kept=list(kept), add=add, **more)


class Lab(unittest.TestCase):
    def test_list_has_no_minions_and_every_skill_has_a_video(self):
        rows = L.handle({'op': 'labskills', 'lang': 'tr'})['skills']
        self.assertGreater(len(rows), 60)
        self.assertTrue(all(r['video'] and 'Minion' not in server.gems[r['id']]['tags'] for r in rows))

    def test_physical_support_helps_a_physical_skill(self):
        r = attempt('Shadow Extraction', 's:' + ID['Brutality II'])
        self.assertEqual((r['gain'], r['verdict']), (30.0, 'up'))
        self.assertTrue(r['says'] and r['because'])
        self.assertGreater(r['after']['cost'], r['before']['cost'])

    def test_speed_changes_the_rate_not_the_hit(self):
        r = attempt('Shadow Extraction', 'w:fast')
        self.assertEqual(r['before']['hit'], r['after']['hit'])
        self.assertAlmostEqual(r['gain'], 20, delta=1)

    def test_useless_cards_say_why(self):
        self.assertEqual((r := attempt('Essence Drain', 'w:crit'))['verdict'], 'no')
        self.assertIn('Hit', r['because'])
        self.assertEqual((r := attempt('Shadow Extraction', 'w:mana'))['gain'], 0)
        self.assertTrue(r['because'])

    def test_a_new_condition_is_told(self):
        r = attempt('Flicker Strike', 's:' + ID['Combo Finisher II'])
        self.assertTrue(any('8 Combo' in x for x in r['says']))

    def test_unknown_rate_measures_the_hit(self):
        now = ask('lab', 'Flicker Strike')['now']
        self.assertEqual((now['unit'], now['dps']), ('hit', None))

    def test_kept_cards_stay_and_one_family_takes_one_socket(self):
        first = attempt('Shadow Extraction', 's:' + ID['Brutality II'])
        second = attempt('Shadow Extraction', 'w:fast', first['kept'])
        self.assertEqual(second['before'], first['after'])
        self.assertIsNone(attempt('Shadow Extraction', 's:' + ID['Brutality I'], first['kept']))

    def test_cards_fit_the_level(self):
        low, high = (L.handle({'op': 'lab', 'id': ID['Shadow Extraction'], 'level': n, 'lang': 'en'}) for n in (10, 90))
        self.assertLess(low['rank'], high['rank'])
        self.assertLess(len(low['cards']['s']), len(high['cards']['s']))
        self.assertTrue(all(c['name'] and c['lines'] for k in high['cards'].values() for c in k))
        json.dumps(high)

    def test_bad_requests(self):
        for body in ({'op': 'lab', 'id': 'yok'}, {'op': 'lab'}, {'op': 'labtry', 'id': ID['Spark']}, {'op': 'labtry', 'id': ID['Spark'], 'kept': [], 'add': 'x:1'}, {'op': 'labtry', 'id': ID['Spark'], 'kept': [3, None], 'add': None}):
            self.assertIsNone(L.handle(body))


if __name__ == '__main__':
    unittest.main()
