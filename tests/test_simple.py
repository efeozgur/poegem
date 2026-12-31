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

    def test_low_resistance_names_the_worn_piece(self):
        """Yapıştırılan kodda eşyalar da gelir: direnç düşükse en az işe yarayan parça adıyla söylenir."""
        build = self.make('Ice Shot', level=12, main=arm('Gemini Bow'), char={'level': 80, 'cls': 'Ranger'})
        piece = lambda part, name, *lines: {'slot': part, 'part': part, 'name': name, 'base': '', 'rarity': 'RARE', 'lines': list(lines)}
        parts = [k for k in server.simple.SLOTS][:2]
        build['loadout']['items'] = [piece(parts[0], 'Good Piece', '+120 to maximum Life', '+40% to Lightning Resistance'), piece(parts[1], 'Weak Piece', '+5 to Strength')]
        for lang in ('tr', 'en'):
            r = S.handle({**build, 'op': 'fix', 'lang': lang, 'res': {'fire': 75, 'cold': 75, 'lightning': 10}})
            self.assertTrue(any('Weak Piece' in x['title'] for x in r['rows']), r['rows'])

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

    def test_steps_after_the_weapon(self):
        """Her skill için: açılmamış ya da başka silah isteyen skill önerilmez, ağaç yolu puanı aşmaz, Spirit tek parçaya harcanır."""
        for s in S.handle({'op': 'stage', 'lang': 'tr'})['skills']:
            cls = next((c for c, usual in s['classes'].items() if usual), None) or next(iter(s['classes']))
            for level in (1, 79):
                with self.subTest(skill=s['name'], level=level):
                    r = S.handle({'op': 'next', 'id': s['id'], 'cls': cls, 'level': level, 'lang': 'en'})
                    names = [c['name'] for c in r['crew']]
                    self.assertTrue(len(names) <= 3 and len(set(names)) == len(names) and s['name'] not in names)
                    self.assertTrue(r['crew'] or level == 1)
                    self.assertLessEqual(sum(bool(c['spirit']) for c in r['crew']), 1)
                    self.assertTrue(all(server.simple.SKILL_AT[S.gems[c['id']]['tier']] <= r['level'] for c in r['crew']))
                    self.assertLessEqual(r['tree']['points'], max(r['level'] - 1, 12))
                    self.assertTrue(all(g['text'] for g in r['tree']['goals']) and 6 <= len(r['gear']['rows']) <= 9 and all(1 <= len(g['lines']) <= 4 and g['search']['mods'] for g in r['gear']['rows']))
                    self.assertTrue(r['tree']['goals'], 'yol boş')
                    self.assertTrue(level == 1 or r['tree']['points'] >= 55, r['tree']['points'])          # yüksek seviyede puanlar boşta kalmaz
                    self.assertEqual([k for g in r['tree']['goals'] for k in g['way']], r['tree']['ids'])
                    self.assertEqual(len(set(r['tree']['ids'])), r['tree']['points'])
                    have = {next(c['start'] for c in S.b.d.tree['classes'] if c['name'] == cls)}          # her puan alınmış bir düğüme değer
                    for k in r['tree']['ids']:
                        self.assertTrue(have & set(S.b.d.links.get(k, ())), k)
                        have.add(k)
        self.assertIsNone(S.handle({'op': 'next', 'id': 'yok', 'cls': 'Witch'}))

    def test_shade_needs_engulfed_in_darkness(self):
        """Shadow Extraction'ın gölgesi yalnız "Engulfed in Darkness" olan düşmandan çıkar: onu bırakan skill önce gelir."""
        r = S.handle({'op': 'next', 'id': next(g['id'] for g in S.gems.values() if g['name'] == 'Shadow Extraction'), 'cls': 'Shadow', 'level': 70, 'lang': 'tr'})
        self.assertEqual((r['crew'][0]['name'], r['crew'][0]['first']), ('Blade of Night', True))
        self.assertIn('Engulfed in Darkness', r['crew'][0]['why'])

    def test_supports_grow_with_the_level(self):
        i = next(g['id'] for g in S.gems.values() if g['name'] == 'Shadow Extraction')
        names = lambda level: [x['name'] for x in S.handle({'op': 'start', 'id': i, 'level': level, 'lang': 'en'})['supports']]
        self.assertIn('Rapid Attacks I', names(4))
        self.assertTrue({'Brutality II', 'Rapid Attacks II', 'Behead II'} <= set(names(79)))

    def test_tree_points_serve_the_skill(self):
        """Ağaçtaki her hedef skill'e doğrudan işler: başka element, başka silah, can götüren ya da koşula bağlı satır gelmez."""
        ask = lambda name, cls: S.handle({'op': 'next', 'id': next(g['id'] for g in S.gems.values() if g['name'] == name), 'cls': cls, 'level': 70, 'lang': 'en'})['tree']
        for name, cls, want, never in (('Ball Lightning', 'Witch', 'Lightning', 'Fire|Attack(?! and Cast)|Ignite|Flammability'), ('Comet', 'Witch', 'Cold', 'Lightning|Attack'), ('Raise Zombie', 'Witch', 'Minions', 'Spell|Attack Speed'), ("Viper's Bite", 'Shadow', 'Chaos|Poison', 'Spell|Cast'), ('Rake', 'Huntress', 'Spears', 'Bow|Spell')):
            with self.subTest(skill=name):
                texts = [g['text'] for g in ask(name, cls)['goals']]
                self.assertRegex(' '.join(texts), want)
                self.assertNotRegex(' '.join(texts), never + r'|\b(if|while|against)\b')
        names = {g['name'] for n, c in (("Viper's Bite", 'Shadow'), ('Entangle', 'Druid'), ('Essence Drain', 'Witch')) for g in ask(n, c)['goals']}
        self.assertFalse(names & {'Event Horizon', 'Relinquish Your Life'})          # can götürür

    def test_whirling_blades_kit(self):
        r = S.handle({'op': 'next', 'id': next(g['id'] for g in S.gems.values() if g['name'] == 'Whirling Blades'), 'cls': 'Shadow', 'level': 70, 'lang': 'tr'})
        self.assertEqual([c['name'] for c in r['crew']], ['Shroud', 'Blade Vortex', 'Grim Bargain'])
        self.assertEqual(r['crew'][0]['support']['name'], 'Conceal')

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
