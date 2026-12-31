"""Sade ana sayfanın iki cevabı (simple.py): en çok üç öneri, tek başlangıç.  python -m unittest tests.test_simple"""
import copy
import json

import server
from tests.test_scaling import Scale, arm

S = server.SIMPLE
LINE = 'Adds 49 to 67 Cold Damage'


class Simple(Scale):
    def test_three_plain_cards(self):
        build = self.make('Ice Shot', level=12, main=arm('Gemini Bow'), char={'level': 80, 'cls': 'Ranger'})
        for lang in ('tr', 'en'):
            r = S.handle({**build, 'op': 'fix', 'lang': lang})
            self.assertEqual(r['main']['name'], 'Ice Shot')
            self.assertTrue(1 <= len(r['rows']) <= 3)
            self.assertTrue(all(x['title'] and x['why'] for x in r['rows']))
            json.dumps(r)

    def test_resistance_from_the_code_decides(self):
        build = self.make('Ice Shot', level=12, main=arm('Gemini Bow'), char={'level': 80, 'cls': 'Ranger'})
        ask = lambda **res: ' '.join(x['title'] + x['why'] for x in S.handle({**build, 'op': 'fix', 'lang': 'en', 'res': res})['rows'])
        self.assertIn('Lightning', ask(fire=75, cold=75, lightning=10))
        self.assertNotIn('resistance', ask(fire=75, cold=75, lightning=75))

    def test_every_skill_on_stage_can_be_started(self):
        skills = S.handle({'op': 'stage', 'lang': 'tr'})['skills']
        self.assertEqual({c for s in skills for c in s['classes']}, set(server.simple.ATTRS))
        for s in skills:
            self.assertTrue(s['video'].startswith('/video/') and s['text'] and s['weapon'])
            for level in (1, 30, 70):
                with self.subTest(skill=s['name'], level=level):
                    r = S.handle({'op': 'start', 'id': s['id'], 'level': level, 'lang': 'tr'})
                    self.assertEqual(r['level'], max(level, s['level']))
                    self.assertTrue(r['weapon']['name'])
                    self.assertTrue(all(x['text'] for x in r['supports']))

    def test_bad_requests(self):
        for body in ({}, {'id': 'yok'}, {'id': 5}, {'id': []}, {'id': 'yok', 'level': 'x'}):
            self.assertIsNone(S.handle({'op': 'start', 'lang': 'tr', **body}))

    def test_weapon_added_line_counted_once(self):
        """Yapıştırılan yayın son hasarı "Adds ..." satırını zaten içerir; satırı silmek sayıyı değiştirmez."""
        def hit(lines):
            weapon = {'name': 'x', 'base': 'Gemini Bow', 'pasted': True, 'damage': {'Physical': 100, 'Cold': 58}, 'lines': lines}
            r = self.report(self.make('Ice Shot', level=12, main=weapon, char={'level': 80, 'cls': 'Ranger'}))
            return [c['calc']['hit'] for c in r['comps']]
        self.assertEqual(hit([LINE]), hit([]))
