"""1.63 düzeltmelerinin regresyon testleri: meta gem ilişkisi, liste/ayrıntı tutarlılığı, gerçek silah kontrolü, pasif bütçesi.
Kullanıcının zorunlu senaryoları; parça adları yalnız sınamadır, kurallarda ad yoktur."""
import copy
import json
import unittest

from tests.test_combo_ready import GLOVES, Links, Points

import server  # noqa: E402
import bench as benchmod  # noqa: E402
import comboproof as proof  # noqa: E402


class Kit(Links):
    LIONEYE = {'name': "Lioneye's Glare"}

    def hold(self, name, *skills, **char):
        b = self.body(skills=skills, char={'dex': 200, 'str': 200, 'int': 200, 'spirit': 100, **char}, main=None)
        b['loadout']['main'] = {'name': name}
        return b

    @staticmethod
    def bench(b, **more):
        return json.loads(json.dumps(server.bench_body(json.dumps({**b, **more}))))

    def moved(self, spirit=100):
        """Komboyu aktar, aktarılan parçalardan atölyenin build'ini kur."""
        got = self.see(self.ice(), op='transfer')
        b = self.hold("Lioneye's Glare", spirit=spirit)
        b['skills'] = copy.deepcopy(got['skills'])
        return got, b

    def weapon(self, got):
        return next(r for r in got['me'] if r['key'] == 'weapon')


for _name in [n for n in dir(Links) if n.startswith('test')]:
    setattr(Kit, _name, None)                    # miras alınan testler kendi dosyasında koşar


class Meta(Kit):
    HOST, INNER = 'Cast on Elemental Ailment', 'Tornado (Cast on Elemental Ailment)'

    def test_transfer_keeps_the_relation(self):
        got, _ = self.moved()
        rows = {k['gem']: k for k in got['skills']}
        host, tornado = self.sid(self.HOST)[4:], self.sid('Tornado')[4:]
        self.assertEqual(set(rows), {self.sid('Ice Shot')[4:], host})                 # Tornado bağımsız skill değil
        self.assertEqual([x['gem'] for x in rows[host]['inside']], [tornado])
        self.assertNotIn(tornado, rows[host]['supports'])

    def test_workshop_reads_it_everywhere(self):
        _, b = self.moved()
        a = self.bench(b)
        rows = {r['name']: r for r in a['skills']}
        self.assertEqual((rows[self.INNER]['host'], rows[self.INNER]['who'], rows[self.INNER]['use']), (self.HOST, 'triggered', 'triggered'))
        self.assertEqual(a['main'], self.sid('Ice Shot'))
        node = next(n for n in a['graph']['nodes'] if n['name'] == self.INNER)
        self.assertEqual(node['kind'], 'triggered')
        edges = {(e['from'], e['to']): e for e in a['graph']['edges']}
        self.assertEqual((edges[self.HOST, self.INNER]['cls'], edges[self.HOST, self.INNER]['tie']), ('conditional', 'trigger'))
        self.assertIn('Energy', edges[self.HOST, self.INNER]['why'])
        self.assertIn(('Ice Shot', 'Freeze'), edges)
        self.assertIn(('Freeze', self.HOST), edges)
        auto = next(r for r in a['rotations'] if r['key'] == 'auto')
        self.assertEqual([s['name'] for s in auto['steps']], [self.INNER])
        self.assertFalse([s for r in a['rotations'] if r['key'] != 'auto' for s in r['steps'] if 'Tornado' in s['name']])      # elle kullanılacak skill gibi sunulmaz
        self.assertIn(self.INNER, json.dumps(self.bench(b, op='damage'), ensure_ascii=False))
        boss = self.bench(b, op='boss', scene='boss', foe={})
        self.assertIn(self.INNER, [r['name'] for r in boss['roles']])

    def test_no_weapon_yet(self):
        """Aktarılan iskelette silah yoktur: ana skill yine Ice Shot'tır, tetiklenen skill onun yerine geçmez."""
        _, b = self.moved()
        b['loadout'], b['char'] = {'items': []}, {}
        a = self.bench(b)
        self.assertEqual((a['main'], [r['role'] for r in a['skills'] if r['name'] == self.INNER]), (self.sid('Ice Shot'), ['utility']))

    def test_spirit_is_counted_once(self):
        _, b = self.moved()
        self.assertEqual(self.bench(b)['needs']['spirit'], {'need': 100, 'have': 100})

    def test_spirit_short_is_not_working(self):
        _, b = self.moved(spirit=30)
        a = self.bench(b)
        self.assertEqual(a['needs']['spirit'], {'need': 100, 'have': 30})
        self.assertEqual(next(c for c in a['checks'] if c['key'] == 'spirit')['state'], 'missing')
        edge = next(e for e in a['graph']['edges'] if e['to'] == self.INNER)
        self.assertEqual(edge['cls'], 'missing')
        self.assertIn('30', edge['why'])
        self.assertTrue(next(r for r in a['rotations'] if r['key'] == 'auto')['missing'])
        self.assertEqual(next(r for r in a['skills'] if r['name'] == self.INNER)['avail']['state'], 'cond')
        got = self.see(self.ice(), b)
        self.assertEqual(got['ready']['state'], 'missing')
        self.assertIn('spirit', [s['key'] for s in got['ready']['short']])

    def test_combo_page_sees_it_as_owned(self):
        _, b = self.moved()
        got = self.see(self.ice(), b)
        self.assertEqual((self.tags(got, 'Tornado'), got['ready']['state'] in ('ready', 'unknown')), (['have'], True))

    def test_trial_bodies_follow_the_same_rule(self):
        _, b = self.moved()
        got = benchmod.nested({'op': 'damagetry', 'before': b, 'after': b})
        self.assertTrue(got['before']['full'] and got['after']['full'])
        self.assertNotIn('full', b)                                                    # gönderilen gövde değişmez
        self.assertNotIn('full', benchmod.nested(self.hold("Lioneye's Glare", 'Ice Shot')))

    def test_every_meta_gem_works_the_same(self):
        """Tornado'ya özel değil: yuvasına skill alan her meta gem, içindekini grafikte ve kartta gösterir."""
        seen = 0
        for host in sorted(self.f.holds):
            gem = next((s for s in self.f.sources.values() if s['kind'] == 'skill' and s.get('tier') and self.f._holds(self.f.sources[host], s, next((st for st in self.f.by_sid.get(s['id'], ()) if st.into == 'fired'), self.step('Tornado', 'fired')))), None)
            if not gem or not self.f.sources[host].get('tier'):
                continue
            b = self.hold("Lioneye's Glare")
            b['skills'] = [{'gem': host[4:], 'supports': [], 'inside': [{'gem': gem['gem']}]}]
            a, name = self.bench(b), f'{gem["name"]} ({self.f.sources[host]["name"]})'
            self.assertIn(name, [r['name'] for r in a['skills']])
            if next(r for r in a['skills'] if r['name'] == self.f.sources[host]['name'])['status'] != 'yes':      # bu silahla kapalı olan gem grafiğe girmez
                continue
            self.assertIn((self.f.sources[host]['name'], name), [(e['from'], e['to']) for e in a['graph']['edges']])
            seen += 1
            if seen == 8:
                break
        self.assertGreater(seen, 5)


class OneAnswer(Kit):
    """Liste kartı = ayrıntı sayfası = aktarma."""

    def cards(self, b, **q):
        return self.ask('search', **q, **(self.me(b) if b else {}))['list']

    def test_fellflight_and_ice_shot(self):
        q = {'from': [self.sid('Fellflight', 'unique')], 'to': [self.sid('Ice-Tipped Arrows')]}
        b, code = self.hold("Lioneye's Glare", 'Ice Shot'), self.f.code(self.rage())
        plain = next(x for x in self.cards(None, **q) if x['id'] == code)
        self.assertEqual((plain['title']['end'], plain.get('filled'), bool(plain['needs'])), ('Ice-Tipped Arrows', None, True))      # build yokken sahipmiş gibi yazılmaz
        card, page = next(x for x in self.cards(b, **q) if x['id'] == code), self.see(code, b)
        self.assertEqual((card['title']['end'], card['filled'], card['needs']), ('Ice Shot', ['Ice Shot'], []))
        self.assertEqual((card['title'], card['trust'], card['state']['key']), (page['title'], page['trust'], page['ready']['state']))
        self.assertEqual(page['link']['id'], card['id'])                                # paylaşılan bağlantı build'den bağımsız
        move = self.see(code, b, op='transfer')
        self.assertTrue({s['card']['id'][4:] for s in card['steps'] if s['card']['id'].startswith('gem:')} <= {k['gem'] for k in move['skills']})
        other = next(x for x in self.cards(self.hold("Lioneye's Glare", 'Tornado'), **q) if x['id'] == code)                       # build değişince yeniden hesaplanır
        self.assertEqual((other['title']['end'], other['filled'], bool(other['needs'])), ('Ice-Tipped Arrows', [], True))

    def test_lists_never_contradict_the_page(self):
        for b in (self.hold("Lioneye's Glare", 'Ice Shot', 'Combat Frenzy'), self.body([self.BOOTS, GLOVES], char={'spirit': 60, 'points': 20}), self.hold('Redemption', 'Explosive Shot')):
            for q in ({'style': 'auto'}, {'style': 'walk'}, {'from': [self.sid('Fellflight', 'unique')]}, {'from': [self.sid('Explosive Shot')]}):
                for card in self.cards(b, **q)[:6]:
                    page = self.ask('combo', id=card['id'], **q, **self.me(b))
                    self.assertEqual((card['title'], card['trust'], card['needs'], [s['card']['id'] for s in card['steps']], card['press'], card['state']['key']),
                                     (page['title'], page['trust'], page['needs'], [s['card']['id'] for s in page['steps']], page['press'], page['ready']['state']))


class Weapon(Kit):
    def test_named_unique_is_enough(self):
        """Kayıtta yalnız adı duran unique'in türü sunucuda okunur; istemcinin gönderdiği tür listesi boş olsa da."""
        b = self.hold("Lioneye's Glare", 'Ice Shot')
        sent = self.me(b)
        self.assertEqual(sent['me']['weapon'], [])
        got = self.ask('combo', id=self.f.code(self.ice()), **sent)
        self.assertEqual(self.weapon(got)['ok'], 'yes')
        self.assertIn('Heavy Bow', self.weapon(got)['say'])
        self.assertNotIn('weapon', [r['key'] for r in got['ready']['open']])

    def test_class_alone_is_not_enough(self):
        """Redemption bir Crossbow'dur ama Ammunition yükleyemez."""
        b = self.hold('Redemption', 'Explosive Shot')
        card = self.ask('search', **{'from': [self.sid('Explosive Shot')]}, **self.me(b))['list'][0]
        got = self.see(card['id'], b)
        self.assertEqual((self.weapon(got)['ok'], got['ready']['state']), ('no', 'missing'))
        self.assertIn('Cannot load or fire Ammunition', self.weapon(got)['say'])
        self.assertIn('Redemption', self.piece(got, 'Explosive Shot')['say'][0])
        self.assertNotEqual(self.bench(b)['skills'][0]['status'], 'yes')                 # Atölye aynı cevabı verir
        gate = self.bench(self.hold("Lioneye's Glare", 'Explosive Shot'), op='gate', slot='main', item={'name': 'Redemption'})
        self.assertNotEqual(gate['status'], 'ok')                                         # Eşya Danışmanı da

    def test_grenades_still_work_with_it(self):
        b = self.hold('Redemption')
        card = next(x for x in self.ask('search', **{'from': [self.sid('Explosive Grenade')]}, **self.me(b))['list'] if [s['card']['name'] for s in x['steps']] == ['Explosive Grenade', 'Mirage Deadeye'])
        self.assertEqual(self.weapon(self.see(card['id'], b))['ok'], 'yes')

    def test_other_set_none_and_wrong_type(self):
        path = self.ice()
        b = self.hold('Redemption', 'Ice Shot')
        got = self.see(path, b)
        self.assertEqual((self.weapon(got)['ok'], self.piece(got, 'Ice Shot')['told']), ('no', True))      # aynı eksik ekranda iki kez yazılmaz
        b['loadout']['main2'] = {'name': "Lioneye's Glare"}
        row = self.weapon(self.see(path, b))
        self.assertEqual((row['ok'], '2. silah seti' in row['say']), ('yes', True))
        b['loadout'] = {'items': []}
        self.assertEqual(self.weapon(self.see(path, b))['ok'], 'no')
        self.assertEqual(self.weapon(self.see(path))['ok'], 'unknown')                    # build yoksa bilinmez

    def test_explosive_shot_does_not_start_the_minion(self):
        got = self.ask('search', **{'from': [self.sid('Explosive Shot')], 'to': [self.sid('Skeletal Arsonist')]})
        self.assertEqual((got['total'], got['list']), (0, []))


class Budget(Points):
    test_enough_short_taken_and_spent = test_loose_nodes_do_not_shorten_the_way = test_shared_way = test_respec = test_ascendancy_points_run_out = None

    def test_several_passives_and_connection_points(self):
        two, far = self.far(12, 20, 2)
        ids, nodes = [s['id'] for s in two], [s['node'] for s in two]
        cost = len([n for n in self.f.bench.route('Ranger', [], nodes)])
        got = self.state(ids, points=cost)
        self.assertEqual((got['cost'], got['short'], got['state'], len(got['missing'])), (cost, 0, 'reach', 2))
        self.assertGreater(cost, 2)                                                       # bağlantı puanları da sayılır
        self.assertEqual(self.state(ids, points=cost - 1)['short'], 1)

    def test_unknown_cost_is_not_invented(self):
        (node,), _ = self.far(15, 15)
        got = proof.passives(self.f, [node['id']], self.f.person({}, ()))[0]
        self.assertEqual((got['state'], got['cost']), ('unknown', None))
        self.assertEqual(self.state([node['id']])['state'], 'open')                        # puan yazılmadı: yeter denmez

    def test_foreign_ascendancy(self):
        node = next(s for s in self.f.sources.values() if s['kind'] == 'ascendancy' and s.get('asc') and self.f.ix.asc_names.get(s['asc'], ('', ''))[1] == 'Witch' and self.f.nodes.get(s.get('node'), {}).get('t') == 'notable')
        mine = next(a for a, (_, cls) in self.f.ix.asc_names.items() if cls == 'Ranger')
        self.assertEqual(self.state([node['id']], asc=mine)['state'], 'clash')

    def test_transfer_says_the_shortage_and_changes_nothing(self):
        b = self.body(char={'points': 1})
        card = next(x for x in self.ask('search', style='walk', **self.me(b))['list'] if any(s['card']['kind'] == 'passive' for s in x['steps']))
        before = copy.deepcopy(b)
        got = self.see(card['id'], b, op='transfer')
        self.assertEqual(b, before)
        self.assertEqual(got['ready']['state'], 'missing')
        self.assertIn('passive', [s['key'] for s in got['ready']['short']])


del Kit, Links, Points
if __name__ == '__main__':
    unittest.main()
