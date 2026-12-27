"""Kombo hazırlığı (1.62: comboready.py, combolink.py): zincir KENDİ karakterinde nasıl kurulur ve eski bağlantı ne olur.
Parça adları yalnız sınamadır; kurallarda ad yoktur (test_no_names_in_rules)."""
import copy
import json
import re
import unittest

from tests.test_combo import FIRED, READY, ROOT, Real

import combolink  # noqa: E402
import comborules as book  # noqa: E402
import comboproof as proof  # noqa: E402

GLOVES = {'name': 'Storm Fist', 'slot': 'gloves', 'part': 'gloves', 'rarity': 'Rare', 'lines': ['+80 to maximum Life', '+35% to Fire Resistance', '+20 to Dexterity', 'Adds 5 to 9 Lightning damage to Attacks']}


class Base(Real):
    BOOTS = {'name': 'Birth of Fury', 'slot': 'boots', 'part': 'boots'}

    def body(self, items=(), skills=('Ice Shot',), char=None, main='Bow'):
        return {'lang': 'tr', 'loadout': {**({'main': {'type': main, 'name': 'Test'}} if main else {}), 'items': list(items)}, 'char': {'cls': 'Ranger', 'level': 90, 'str': 100, 'dex': 100, 'int': 100, 'mana': 500, **(char or {})},
                'skills': [{'gem': self.sid(n)[4:], 'supports': [], **({'role': 'main'} if i == 0 else {})} for i, n in enumerate(skills)], 'nodes': [], 'style': ''}

    def me(self, b, **more):
        own = ['gem:' + s['gem'] for s in b['skills']] + ['unique:' + i['name'] for i in b['loadout']['items']]
        return {'own': own, 'me': {'cls': b['char']['cls'], 'level': b['char'].get('level'), 'nodes': b['nodes'], 'held': own, 'build': b, 'weapon': [t for t in [(b['loadout'].get('main') or {}).get('type')] if t],
                                   **{k: b['char'][k] for k in ('spirit', 'points', 'asc') if k in b['char']}, **more}}

    def see(self, path, b=None, op='combo', **more):
        return self.ask(op, id=path if isinstance(path, str) else self.f.code(path), **(self.me(b, **more) if b else {}))

    def fire(self):
        return ((self.step('Flamewalker', 'moving'), 'ignite'), (self.step('Frostflame', 'ignite'), ''))

    def rage(self):
        return next(x['path'] for x in self.f.discover(self.f.query({'from': [self.sid('Fellflight', 'unique')], 'to': [self.sid('Ice-Tipped Arrows')]}))['rows'] if len(x['path']) == 3)

    def ice(self):
        return ((self.step('Ice Shot', ''), 'freeze'), (self.step('Cast on Elemental Ailment', 'freeze'), FIRED), (self.step('Tornado', FIRED), ''))

    def piece(self, got, name):
        return next(p for p in got['ready']['pieces'] if p['card']['name'] == name)

    def tags(self, got, name):
        return [t['key'] for t in self.piece(got, name)['tags']]


class Items(Base):
    def test_granting_item_is_a_requirement(self):
        """Kullanıcının örneği: Frostflame'i veren eldiven takılı değilken "gereksinim yok" denemez."""
        got = self.see(self.fire(), self.body([self.BOOTS, GLOVES]))
        self.assertEqual(self.tags(got, 'Birth of Fury'), ['worn'])
        self.assertEqual(self.tags(got, 'Blueflame Bracers'), ['wear', 'clash', 'buy'])
        self.assertEqual(got['ready']['state'], 'change')
        self.assertEqual([(s['slot'], s['out'], s['in']) for s in got['ready']['swaps']], [('gloves', ['Storm Fist'], 'Blueflame Bracers')])
        self.assertIn(('no', 'item'), [(r['ok'], r['key']) for r in got['me']])

    def test_without_a_build_the_items_are_still_named(self):
        got = self.see(self.fire())
        self.assertEqual({r['say'].split(' gerekli')[0] for r in got['me'] if r['key'] == 'item'}, {'Birth of Fury', 'Blueflame Bracers'})
        self.assertEqual(got['ready']['state'], 'theory')
        self.assertIn('unknown', self.tags(got, 'Blueflame Bracers'))

    def test_wearable_is_not_owned(self):
        got = self.see(self.fire(), self.body([self.BOOTS]))
        self.assertEqual(self.tags(got, 'Blueflame Bracers'), ['wear', 'buy'])
        self.assertEqual((got['ready']['state'], got['ready']['merge']), ('fits', {'gloves': 'Blueflame Bracers'}))

    def test_everything_worn_is_ready(self):
        got = self.see(self.fire(), self.body([self.BOOTS, {'name': 'Blueflame Bracers', 'slot': 'gloves', 'part': 'gloves'}]))
        self.assertEqual((got['ready']['state'], got['ready']['swaps'], got['ready']['short']), ('ready', [], []))

    def test_attributes_too_low_or_unknown(self):
        low = self.see(self.fire(), self.body([self.BOOTS], char={'int': 5}))
        self.assertEqual((self.tags(low, 'Blueflame Bracers'), low['ready']['state']), (['wear', 'unable'], 'missing'))
        self.assertTrue(any('Intelligence' in s['say'] for s in low['ready']['short']))
        b = self.body([self.BOOTS])
        del b['char']['int']
        blind = self.see(self.fire(), b)
        self.assertEqual((self.tags(blind, 'Blueflame Bracers'), blind['ready']['state']), (['wear', 'unknown'], 'unknown'))

    def test_change_has_a_price_from_the_advisors(self):
        got = self.see(self.fire(), self.body([self.BOOTS, GLOVES]), op='impact')
        row = got['list'][0]
        self.assertEqual({(n['key'], n['from'], n['to']) for n in row['numbers'] if n['key'] in ('life', 'dexterity')}, {('life', 80, 0), ('dexterity', 20, 0)})
        self.assertIn('Frostflame', row['fresh'])
        self.assertTrue(any('Lightning' in r['line'][0] for r in row['lost']))
        for part in got['damage']['parts']:                       # hesaplanamayan oran uydurulmaz
            self.assertTrue(part['ratio'] is None or isinstance(part['ratio'], (int, float)))
        self.assertIsNone(self.ask('impact', id=self.f.code(self.fire())))

    def test_same_answer_in_the_transfer(self):
        b = self.body([self.BOOTS, GLOVES])
        page, box = self.see(self.fire(), b), self.see(self.fire(), b, op='transfer')
        self.assertEqual(page['ready'], box['ready'])
        self.assertEqual(box['slots']['gloves'], 'Blueflame Bracers')              # yeni build'e gider
        self.assertNotIn('gloves', box['merge'])                                 # dolu yuvaya kendiliğinden girmez

    def test_nothing_is_changed(self):
        b = self.body([self.BOOTS, GLOVES])
        for op in ('combo', 'transfer', 'impact'):
            raw = {'op': op, 'lang': 'tr', 'id': self.f.code(self.fire()), **self.me(b)}
            was = copy.deepcopy(raw)
            self.f.handle(raw, self.server.EXPLORER, self.server.fold)
            self.assertEqual(raw, was, op)


class Links(Base):
    """Eksik halka önce build'de aranır."""

    def test_ice_shot_completes_the_chain(self):
        plain, got = self.see(self.rage()), self.see(self.rage(), self.body())
        self.assertEqual((plain['trust'], plain['ready']['state']), ('missing', 'missing'))
        self.assertEqual([f['say'] for f in got['filled']], ['Ice Shot bu gereksinimi karşılıyor.'])
        self.assertEqual((got['needs'], got['steps'][-1]['card']['name']), ([], 'Ice Shot'))
        self.assertNotEqual(got['trust'], 'missing')

    def test_being_in_the_list_is_not_enough(self):
        for b in (self.body(main='Crossbow'), {**self.body(), 'skills': [{**self.body()['skills'][0], 'off': True}]}, self.body(skills=('Tornado',))):
            got = self.see(self.rage(), b)
            self.assertEqual(got['filled'], [])
            self.assertEqual(got['ready']['state'], 'missing')

    def test_combat_frenzy_is_offered(self):
        got = self.see(self.rage(), self.body(skills=('Ice Shot', 'Combat Frenzy')))
        self.assertEqual([[b['card']['name'] for b in h['by']] for h in got['have']], [['Combat Frenzy']])

    def test_completed_chain_reaches_the_workshop(self):
        got = self.see(self.rage(), self.body(), op='transfer')
        self.assertIn(self.sid('Ice Shot')[4:], [s['gem'] for s in got['skills']])
        self.assertFalse([g for g in got['goal']['gaps'] if 'uyumlu bir skill' in g])

    def test_ice_shot_ailment_tornado(self):
        got = self.see(self.ice(), self.body(char={'spirit': 100}))
        self.assertEqual((got['trust'], self.tags(got, 'Ice Shot'), self.tags(got, 'Tornado')), ('conditional', ['have'], ['get']))
        self.assertEqual(got['ready']['state'], 'fits')
        self.assertTrue(any('Ice Shot' in h for h in got['ready']['hand']))
        self.assertFalse(any('Tornado' in h for h in got['ready']['hand']))      # tetiklenen skill'in tuşuna basılmaz

    def test_weapon_you_cannot_hold(self):
        """Skill silahla çalışıyorsa ve karakter o silahın niteliğini karşılamıyorsa "uygun" denmez."""
        b = self.body(char={'spirit': 100})
        b['loadout']['main'] = {'type': 'Bow', 'base': 'Warmonger Bow', 'name': ''}
        got = self.see(self.ice(), b)
        self.assertEqual(got['ready']['state'], 'missing')
        self.assertTrue([s for s in got['ready']['short'] if s['key'] == 'worn' and 'Warmonger Bow' in s['say']])
        b['char']['dex'] = 200
        self.assertEqual(self.see(self.ice(), b)['ready']['state'], 'fits')

    def test_spirit_short(self):
        got = self.see(self.ice(), self.body(char={'spirit': 30}))
        self.assertEqual(got['ready']['state'], 'missing')
        self.assertIn('spirit', [s['key'] for s in got['ready']['short']])

    def test_every_result_gets_a_state(self):
        b = self.body([self.BOOTS, GLOVES], char={'spirit': 60, 'points': 20})
        states = set()
        for style in ('auto', 'walk', 'one', 'freeze', 'cooldown', 'charges'):
            for x in self.rows(style=style)[:8]:
                got = self.see(x['path'], b)
                self.assertFalse(got.get('bad'), got)
                r = got['ready']
                states.add(r['state'])
                if r['state'] == 'ready':
                    self.assertFalse([p for p in r['pieces'] if p['group'] not in ('have', 'comes')])
                for p in r['pieces']:
                    if p['card']['kind'] in ('unique', 'base') and p['group'] != 'have':
                        self.assertTrue({'wear'} & {t['key'] for t in p['tags']}, p)
        self.assertGreater(len(states), 2, states)


class Points(Base):
    """Pasif bütçesi: gerçekten harcanan ve boşta kalan puan."""

    def far(self, low, high, count=1):
        far = self.f.bench.distance('Ranger', [])
        return [s for s in self.f.sources.values() if s['kind'] == 'passive' and low <= far.get(s.get('node'), 0) <= high][:count], far

    def state(self, ids, **me):
        return proof.passives(self.f, ids, self.f.person({'cls': 'Ranger', **me}, ()))[0]

    def test_enough_short_taken_and_spent(self):
        (node,), far = self.far(15, 15)
        path = self.f.bench.route('Ranger', [], [node['node']])
        self.assertEqual(self.state([node['id']], points=15)['state'], 'reach')
        self.assertEqual(self.state([node['id']], points=14)['short'], 1)
        self.assertEqual(self.state([node['id']], points=14, nodes=[node['node']])['state'], 'taken')
        half = path[-5:] if self.f.nodes[path[-1]].get('t') and path[0] == node['node'] else path[:5]      # yolun başlangıca bağlı beşi alınmış
        got = self.state([node['id']], points=15, nodes=half)
        self.assertEqual((got['cost'], got['free'], got['spent'], got['state']), (10, 10, 5, 'reach'))

    def test_loose_nodes_do_not_shorten_the_way(self):
        (node,), far = self.far(15, 15)
        path = self.f.bench.route('Ranger', [], [node['node']])
        ends = [n for n in path if n != node['node']]
        alone = next(n for n in ends if far[n] == 14)
        self.assertGreaterEqual(self.state([node['id']], points=30, nodes=[alone])['cost'], 14)      # başlangıca bağlı olmayan düğümden yol çıkmaz

    def test_shared_way(self):
        two, far = self.far(12, 20, 2)
        cost = self.state([s['id'] for s in two], points=100)['cost']
        self.assertLessEqual(cost, sum(far[s['node']] for s in two))

    def test_respec(self):
        (node,), far = self.far(15, 15)
        want = set(self.f.bench.route('Ranger', [], [node['node']]))
        other = next(p for s in self.f.sources.values() if s['kind'] == 'passive' and far.get(s.get('node')) == 14 for p in [self.f.bench.route('Ranger', [], [s['node']])] if not want & set(p))
        got = self.state([node['id']], points=16, nodes=other)
        self.assertEqual((got['free'], got['state']), (2, 'respec'))
        self.assertEqual(self.state([node['id']], points=10, nodes=other[:0])['state'], 'more')

    def test_ascendancy_points_run_out(self):
        node = next(s for s in self.f.sources.values() if s['kind'] == 'ascendancy' and self.f.nodes.get(s.get('node'), {}).get('t') == 'notable' and s.get('asc') and not self.f.nodes[s['node']].get('free'))
        cls = self.f.ix.asc_names[node['asc']][1]
        way = self.f.bench.route(cls, [], [node['node']], node['asc'])
        rest = [n for n, v in self.f.nodes.items() if v.get('a') == node['asc'] and v['t'] in ('small', 'notable') and not v.get('free') and not v.get('parent') and n not in way]
        got = proof.passives(self.f, [node['id']], self.f.person({'cls': cls, 'asc': node['asc'], 'nodes': rest[:8]}, ()))[0]
        self.assertEqual((got['free'], got['state']), (0, 'ascfull'))


class Shared(Base):
    """Paylaşım bağlantıları."""

    def test_id_has_no_index(self):
        code = self.f.code(self.fire())
        self.assertRegex(code, r'^2\.[\d-]+\.\d+\.\d\.sk\*flamewalker\*moving\*ignite\.sk\*frostflame\*ignite$')

    def test_every_step_has_one_name(self):
        names = [self.f.names.step(s) for s in self.f.steps]
        self.assertEqual(len(set(names)), len(names))
        self.assertTrue(all(re.fullmatch(r'[\w*-]+', n, re.A) for n in names))

    def test_live_links_still_open(self):
        """1.61.1 bağlantıları (sıra numaralı) tabloyla açılır ve kalıcı kimliğe döner."""
        got = self.see('0ba7d.cv_19-4i')
        self.assertEqual([s['card']['name'] for s in got['steps']], ['Flamewalker', 'Frostflame'])
        self.assertEqual(got['link']['id'], self.f.code(self.fire()))
        table = json.loads((ROOT / 'combolinks.json').read_text(encoding='utf-8'))
        for stamp, old in table.items():
            found = sum(bool(self.f.names.read('.'.join(['2', '1-0-1', '3', '', *[s + ('*' * (2 - s.count('*')) if s.count('*') < 2 else '')]]), 5)) for s in old['steps'])
            self.assertGreater(found, len(old['steps']) * 0.98, stamp)

    def test_unknown_old_link(self):
        got = self.see('00000.1-2')
        self.assertTrue(got['old'])
        self.assertNotIn('steps', got)

    def test_older_version_is_checked_again(self):
        code = self.f.code(self.fire()).split('.')
        got = self.see('.'.join(['2', '0-9-0', '1', '0', *code[4:]]))
        self.assertIn('0.9.0', got['link']['say'])
        self.assertTrue(any('Metinle doğrulanmış' in n and 'Koşullu' in n for n in got['link']['notes']), got['link'])

    def test_vanished_piece_is_named_and_not_accepted(self):
        code = self.f.code(self.fire()).replace('flamewalker', 'lost-ember')
        got = self.see(code)
        self.assertTrue(got['bad'])
        self.assertTrue(any('Lost Ember' in n for n in got['notes']))
        self.assertEqual([p['name'] for p in got['pieces']], ['Frostflame'])
        self.assertTrue(got['list'])                                             # kalan parçadan bugünkü zincirler
        self.assertIn('blocked', self.see(code, op='transfer'))

    def test_broken_link_says_which_one(self):
        path = (self.fire()[0], (self.step('Tornado', FIRED), ''))
        got = self.see(self.f.names.write(path, '0.9.0', '1', [0]))
        self.assertTrue(got['bad'])
        self.assertTrue(any('Flamewalker → Tornado' in n for n in got['notes']), got['notes'])

    def test_junk(self):
        for junk in ('2', '2.1.3.0', '2.1-0-1.3.0.xx*a*b', '2.1-0-1.3.0.sk*tornado*fired*hit', '2.1-0-1.3.x.sk*tornado', '2.1-0-1.3.0.' + 'sk*a*b*c.' * 9, '2.1-0-1.3.0.sk*<b>*x*y.sk*tornado*fired'):
            self.assertIsNone(self.see(junk), junk)

    def test_english(self):
        got = self.f.handle({'op': 'combo', 'lang': 'en', 'id': self.f.code(self.fire()), **self.me(self.body([self.BOOTS, GLOVES]))}, self.server.EXPLORER, self.server.fold)
        text = json.dumps([got['ready'], got['me'], got['filled']], ensure_ascii=False)
        self.assertFalse(re.search('[ğşıĞŞİ]', text), text)

    def test_no_names_in_rules(self):
        names = {s['name'] for s in self.f.sources.values() if s['kind'] in ('skill', 'unique', 'support') and len(s['name']) > 6}
        for file in ('comboready.py', 'combolink.py'):
            text = (ROOT / file).read_text(encoding='utf-8')
            self.assertFalse([n for n in names if re.search(rf'\b{re.escape(n)}\b', text)], file)


del Real, Base
if __name__ == '__main__':
    unittest.main()
