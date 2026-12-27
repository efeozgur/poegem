"""Zorunlu koşullar ve ekranlar arası tutarlılık (conditions.py, mechanics.py, explore.py, bench.py). Her senaryonun çalışan ve çalışmayan yarısı vardır.
Motor kuralları eşya ya da skill adı bilmez; buradaki adlar yalnız örnek veridir."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import conditions as rule  # noqa: E402
import relations  # noqa: E402

READY = all((ROOT / 'data' / f).exists() for f in ('gems.json', 'uniques.json', 'tree.json', 'keywords.json'))


class Reading(unittest.TestCase):
    """Cümle okuma: veri istemez."""
    def test_attack_hit_and_spell_hit_are_different_acts(self):
        for text, event, want in (('Shattering an enemy with a non-Herald Attack Hit will cause an explosion', 'shatter', {'!tag:Herald', 'attack', 'hit'}), ('Enemies you Kill with Spell Hits explode', 'kill', {'spell', 'hit'})):
            got = rule.act(text, event)
            self.assertEqual(set(got['ways'][0]), want, text)

    def test_or_gives_alternative_ways(self):
        got = rule.act('Trigger this when you Freeze an enemy with Mace or Unarmed Hits', 'freeze')
        self.assertEqual(len(got['ways']), 2)

    def test_detonator_is_needed_for_the_cloud(self):
        self.assertEqual(rule.act('Detonator Skills will explode the gas cloud', 'explosion')['ways'], [['tag:Detonator']])

    def test_support_host_is_not_a_condition(self):
        self.assertIsNone(rule.act('Supports Attack Skills.', 'freeze'))

    def test_enemy_state(self):
        self.assertIn(('poison',), [tuple(x) for x in rule.need('Deals more damage against Poisoned enemies')])
        self.assertFalse(rule.need('Hits against enemies that are not Poisoned enemies'.replace('not Poisoned enemies', 'at full Life')))

    def test_no_exception_word_is_lost(self):
        lines = ['Cannot Shock.', 'Only works while moving.', 'Has no effect unless you are on Low Life.', 'Deals Cold instead.', 'Consumes a Corpse if possible.']
        self.assertEqual({k for k, _, _ in rule.limits(lines)}, {'cannot', 'only', 'unless', 'instead', 'optional'})


@unittest.skipUnless(READY, 'data/ yok')
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.e, cls.ix, cls.server = server.EXPLORER, server.EXPLORER.ix, server

    def gem(self, name):
        return self.ix.gem_names[name]

    def ids(self, *names):
        return tuple(self.gem(n) if n in self.ix.gem_names and 'unique:' + n not in self.ix.sources else 'unique:' + n for n in names)

    def state(self, *names):
        a, b = self.ids(*names)
        link = self.ix.link(a, b, loose=True)
        return self.ix.verdict(link, (a, b))['state'] if link else None

    def ask(self, op, **body):
        return self.e.handle({'op': op, 'lang': 'tr', **body})


class Triggers(Real):
    def test_ice_nova_does_not_set_off_herald_of_ice(self):
        self.assertEqual(self.state('Ice Nova', 'Herald of Ice'), 'missing')
        self.assertEqual(self.state('Fangs of Frost', 'Herald of Ice') in ('verified', 'conditional'), True)

    def test_the_missing_attack_is_named_and_can_be_filled(self):
        ids = self.ids('Ice Nova', 'Herald of Ice')
        d = self.ask('idea', id='~'.join(ids), filters={'skill': [ids[0][4:]]})
        gap = next(m for m in d['missing'] if m['code'] == 'act')
        self.assertEqual((d['state'], gap['name']), ('missing', 'Non-Herald Attack Hit'))
        self.assertTrue(gap['give'])
        for card in gap['give']:
            s = self.ix.sources[card['id']]
            self.assertEqual(s['type'], 'Attack')
            self.assertNotIn('Herald', s['tags'])
        flow = d['flow']
        names = {n['id']: n for n in flow['nodes']}
        order = [names[e['from']]['name'] for e in flow['edges']]
        self.assertLess(order.index('Freeze Buildup'), order.index('Freeze'))
        self.assertEqual(names['x:Non-Herald Attack Hit']['state'], 'missing')
        self.assertNotEqual(next(n for n in flow['nodes'] if n['kind'] == 'event' and 'patla' in n['name'].lower())['state'], 'have')

    def test_no_consumer_accepts_the_wrong_kind_of_hit(self):
        """Bütün veri: Attack isteyen hiçbir parça tek başına bir Spell ile 'çalışıyor' görünmez, Spell isteyen de Attack ile."""
        makers = {k: [i for i, s in self.ix.sources.items() if s['kind'] == 'skill' and s['type'] == k and s['use'] == 'used' and not s.get('grants')] for k in ('Attack', 'Spell')}
        seen = 0
        for sid, s in self.ix.sources.items():
            for f in s['facts']:
                ways = (f.get('act') or {}).get('ways')
                if f['rel'] not in ('triggers_on', 'requires') or not ways:
                    continue
                for need, wrong in (('attack', 'Spell'), ('spell', 'Attack')):
                    if not all(need in w for w in ways) or s['kind'] == 'skill' and s['use'] == 'used' and s['type'] != wrong:
                        continue
                    for m in makers[wrong]:
                        link = self.ix.link(m, sid)
                        if link and link['used']['line'] == f['line'] and rule.doer(self.ix, (m, sid), f['act'])[0] == 'missing':
                            seen += 1
                            self.assertNotIn(self.ix.verdict(link, (m, sid))['state'], ('verified', 'conditional'), (m, sid))
        self.assertGreater(seen, 3)

    def test_freeze_buildup_is_not_a_sure_freeze(self):
        for name in ('Combat Frenzy', 'Frostbreath'):
            self.assertNotEqual(self.state('Ice Nova', name), 'verified')

    def test_same_words_every_screen(self):
        """Fikir, karşılaştırma, liste ve Atölye aynı çift için aynı kararı verir."""
        for pair in (('Ice Nova', 'Herald of Ice'), ('Fangs of Frost', 'Herald of Ice'), ('Arc', 'Herald of Thunder')):
            ids = self.ids(*pair)
            want = self.state(*pair)
            bond = next(b for b in self.ask('compare', ids=list(ids))['bond'] if b['to'] == pair[1])
            links = [x for x in self.ask('list', ids=list(ids))['links'] if x['to'] == pair[1]]
            idea = self.ask('idea', id='~'.join(ids), filters={'skill': [ids[0][4:]]})
            self.assertEqual({bond['state'], *(x['state'] for x in links)}, {want}, pair)
            if idea:
                self.assertEqual(idea['state'], want, pair)
            bench = self.e.bench.analyse({'skills': [{'gem': i[4:]} for i in ids], 'lang': 'tr'})
            into = [e for e in bench['graph']['edges'] if e['to'] == pair[1] and e['from'] not in pair]
            self.assertEqual(any(e['cls'] == 'missing' for e in into), want == 'missing', pair)

    def test_relation_record_is_complete(self):
        ids = self.ids('Ice Nova', 'Herald of Ice')
        r = self.ix.verdict(self.ix.link(*ids), ids)
        self.assertLessEqual({'from', 'to', 'rel', 'state', 'name', 'met', 'missing', 'blocked', 'lines', 'version'}, set(r))
        self.assertTrue(r['version'] and r['missing'] and r['lines'])

    def test_chain_explosion_is_never_called_certain(self):
        for x in self.ask('ideas', filters={'style': ['chain']})['list']:
            self.assertNotEqual((x['state'], any(n['id'] == 'e:chain_explosion' for n in x['flow']['nodes'])), ('verified', True), x['title'])


class Damage(Real):
    def test_fire_becomes_cold_and_fire_bonuses_stop(self):
        d = self.ask('idea', id='~'.join(self.ids('Twisted Empyrean', 'Forge Hammer')), filters={'unique': ['Twisted Empyrean'], 'skill': [self.gem('Forge Hammer')[4:]], 'damage': ['Cold']})
        self.assertEqual(set(d['damage']['types']), {'Physical', 'Cold'})
        self.assertIn('Fire', d['turned']['text'])
        for row in d['scaling']:
            text = row['line'][0]
            self.assertFalse(re.search(r'increased Fire Damage', text) and 'Cold' not in text, text)

    def test_the_chosen_pair_leads(self):
        got = self.ask('ideas', filters={'unique': ['Twisted Empyrean'], 'skill': [self.gem('Forge Hammer')[4:]], 'damage': ['Cold']})['list'][0]
        self.assertEqual({p['name'] for p in got['pieces']}, {'Twisted Empyrean', 'Forge Hammer'})

    def test_other_weapons_do_not_convert(self):
        w = self.ask('weapon', filters={'weapon': ['Two Hand Mace']})
        hammer = next(s for s in w['skills'] if s['card']['name'] == 'Forge Hammer')
        self.assertIn('Fire', hammer['types'])

    def test_mace_and_cold_is_not_empty(self):
        w = self.ask('weapon', filters={'weapon': ['Two Hand Mace'], 'damage': ['Cold']})
        self.assertGreater(w['classes']['via'], 5)
        self.assertEqual(w['classes']['direct'], 0)
        for s in w['skills']:
            self.assertTrue(s['how'] and 'Cold' in s['how'][0][0], s['card']['name'])
        worn = self.ask('weapon', filters={'unique': ['Twisted Empyrean'], 'damage': ['Cold']})
        self.assertGreater(worn['classes']['worn'], 5)

    def test_a_conversion_needs_its_source_type(self):
        w = self.ask('weapon', filters={'weapon': ['Two Hand Mace'], 'damage': ['Cold']})
        for s in w['skills']:
            if re.search(r'of Fire Damage Converted', s['how'][0][0]):
                self.assertIn('Fire', s['types'])

    def test_mana_stacking_names_the_line_that_does_it(self):
        w = self.ask('weapon', filters={'unique': ['Twisted Empyrean']})
        self.assertTrue(any(r['what'] == 'scale' and 'maximum Mana' in r['line'][0] for r in w['scaling']))
        plain = self.ask('weapon', filters={'weapon': ['Two Hand Mace']})
        self.assertFalse([r for r in plain['scaling'] if r['what'] == 'scale'])


class Corpses(Real):
    def test_moving_alone_is_not_enough(self):
        got = self.ask('ideas', filters={'unique': ['Corpsewade']})['list']
        solo = next(x for x in got if x['title'] == 'Decompose')
        self.assertEqual(solo['state'], 'missing')
        self.assertIn('ceset', solo['start'])
        self.assertNotIn('yeter', solo['start'])
        self.assertTrue(any(m.get('event') == 'corpse' and 'Shatter' in m['text'] for m in solo['missing']))
        spend = next(a for a in solo['answers'] if a['key'] == 'spend') if 'key' in solo['answers'][0] else next(a for a in solo['answers'] if 'Corpse' in a['text'])
        self.assertIn('Corpse', spend['text'])

    def test_a_real_damage_source_supplies_the_corpse(self):
        self.assertTrue(rule.lacking(self.ix, self.ids('Corpsewade')))
        self.assertFalse(rule.lacking(self.ix, self.ids('Corpsewade', 'Viper Strike')))

    def test_the_cloud_explodes_only_with_a_detonator(self):
        solo = next(x for x in self.ask('ideas', filters={'unique': ['Corpsewade']})['list'] if x['title'] == 'Decompose')
        boom = next(m for m in solo['missing'] if m['code'] == 'boom')
        self.assertTrue(boom['optional'] and boom['give'])
        for card in boom['give']:
            self.assertIn('Detonator', self.ix.sources[card['id']]['tags'])
        self.assertNotIn('Fire', solo['damage']['types'])
        self.assertNotIn('e:dmg_fire', [n['id'] for n in solo['flow']['nodes']])
        self.assertEqual(next(n['state'] for n in solo['flow']['nodes'] if n['id'] == 'x:Detonator Skill'), 'missing')

    def test_optional_corpse_is_not_a_gap(self):
        for s in self.ix.sources.values():
            for _, line, _ in rule.asks(s):
                self.assertNotRegex(line, r'^[^.]*Consumes? [^.]*if possible')

    def test_moving_effects_without_a_corpse_stay_simple(self):
        walk = self.ask('ideas', filters={'style': ['walking']})['list']
        self.assertTrue(any(x['start'] == 'Hareket etmen yeter.' and not x['missing'] for x in walk))
        self.assertTrue(any('vurması' in x['start'] and x['state'] != 'verified' for x in walk))


class Parts(Real):
    def test_applying_and_consuming_poison_differ(self):
        rels = lambda n: {f['rel'] for f in self.ix.sources[self.ids(n)[0]]['facts'] if f['event'] == 'poison' and f['conf'] == 'text'}
        self.assertIn('produces', rels('Viper Strike'))
        for event in ('poison', 'freeze', 'shock', 'ignite'):
            has = lambda s, *kinds: any(f['event'] == event and f['rel'] in kinds and f['conf'] != 'possible' for f in s['facts'])
            users = [s for s in self.ix.sources.values() if has(s, 'consumes', 'requires') and not has(s, 'produces', 'scales')]
            self.assertTrue(users, event)
            for a in users[:12]:                 # kullanan iki parça birbirini beslemez; ortak ad sinerji değildir
                for b in users[:12]:
                    link = a is not b and self.ix.link(a['id'], b['id'], event)
                    self.assertFalse(link and link['made']['event'] == event and self.ix.relation(link, (), (a['id'], b['id'])) == 'direct', (a['name'], b['name'], event))

    def test_cannot_never_produces(self):
        for s in self.ix.sources.values():
            for f in s['facts']:
                if f['rel'] == 'produces' and f['event'] in ('freeze', 'shock', 'ignite', 'poison', 'bleed'):
                    word = {'freeze': 'Freeze', 'shock': 'Shock', 'ignite': 'Ignite', 'poison': 'Poison', 'bleed': 'Bleed'}[f['event']]
                    self.assertNotRegex(f['line'], rf'^(?:Supported Skills |Hits )?[Cc]annot (?:inflict )?{word}\w*\.?$', s['name'])

    def test_ascendancy_support_and_weapon_mismatch(self):
        ascs = {}
        for i, s in self.ix.sources.items():
            if s.get('asc'):
                ascs.setdefault(s['asc'], i)
        a, b = list(ascs.values())[:2]
        self.assertIn('ascendancy', {w['code'] for w in self.ix.check([a, b])})
        support, skill = next((i, k) for i, s in self.ix.sources.items() if s['kind'] == 'support' for k in self.ids('Ice Nova', 'Boneshatter') if s['gem'] not in self.ix.sources[k]['supports'])
        self.assertFalse(self.ix.fits(support, skill))
        self.assertIsNone(self.ask('idea', id=support + '~' + skill, filters={'skill': [skill[4:]]}))
        pair = self.ids('Boneshatter', 'Fangs of Frost')
        self.assertIn('weapon', {w['code'] for w in self.ix.check(list(pair))})
        one = self.ask('weapon', filters={'weapon': ['Two Hand Mace']})
        two = self.ask('weapon', filters={'weapon': ['Two Hand Mace'], 'weapon2': ['Spear']})
        self.assertNotIn('Fangs of Frost', [s['card']['name'] for s in one['skills']])
        self.assertIn('Fangs of Frost', [s['card']['name'] for s in two['set2']])

    def test_spirit_need_is_told(self):
        codes = {w['code'] for w in self.ix.check(list(self.ids('Herald of Ice', 'Herald of Thunder')), spirit=10)} if 'spirit' in self.ix.check.__code__.co_varnames else {w['code'] for w in self.ix.check(list(self.ids('Herald of Ice', 'Herald of Thunder')))}
        self.assertTrue(codes & {'spirit', 'spirit_total'}, codes)

    def test_charge_spender_needs_a_producer(self):
        spend = next(i for i, s in self.ix.sources.items() if s['kind'] == 'skill' and s['use'] == 'used' and any(e == ('frenzy',) for e, _, _ in rule.asks(s)) and 'frenzy' not in rule.made(self.ix, (i,)))
        self.assertTrue(rule.lacking(self.ix, (spend,)))
        maker = next(i for i in self.e.givers('frenzy') if self.ix.fits(i, spend) and self.ix.sources[i]['kind'] == 'skill' and not rule.lacking(self.ix, (i,)))          # kendisi de bir şey bekleyen üretici (ör. Rage harcayan) eksiği kapatmaz
        self.assertFalse(rule.lacking(self.ix, (maker, spend)))

    def test_defence_lines_do_not_cost_life(self):
        for sid, rows in self.e.walls.items():
            for _, line in rows:
                self.assertNotRegex(line, r'\b[Ll]ose\b|Sacrific', sid)

    def test_missing_links_never_lead_the_list(self):
        for q in ('Dondurduğum düşmanlar patlasın', 'Yürürken düşmanlara hasar vermek istiyorum'):
            states = [x['state'] for x in self.ask('ideas', q=q)['list']]
            self.assertNotIn('incompatible', states)
            self.assertNotEqual(states[0], 'missing', q)

    def test_verified_never_carries_a_gap(self):
        import explorerules
        for style in explorerules.STYLES:
            for x in self.ask('ideas', filters={'style': [style]})['list']:
                gaps = [m['text'] for m in x['missing'] if not m.get('optional') and not m.get('choice') and m['code'] != 'filter']
                self.assertFalse(x['state'] == 'verified' and gaps, (x['title'], gaps))

    def test_home_is_sorted_into_sections(self):
        got = self.ask('ideas')
        self.assertGreater(len(got['sections']), 6)
        self.assertFalse(got['list'])
        for s in got['sections']:
            self.assertTrue(s['name'] and 1 <= len(s['list']) <= 2)

    def test_graph_nodes_have_names_and_states(self):
        for x in [y for s in self.ask('ideas')['sections'] for y in s['list']]:
            ids = {n['id'] for n in x['flow']['nodes']}
            for n in x['flow']['nodes']:
                self.assertTrue(n['name'] and n['state'] in ('have', 'conditional', 'missing'), n)
                self.assertNotRegex(n['name'], r'^[ex]:|_|undefined')
            for e in x['flow']['edges']:
                self.assertTrue({e['from'], e['to']} <= ids)

    def test_version_change_is_noticed(self):
        now = relations.picture(self.ix)
        sid = self.gem('Ice Nova')
        old = {'version': '0', 'sources': {**now['sources'], sid: {**now['sources'][sid], 'text': 'x', 'facts': []}, 'gone': {'name': 'Gone', 'text': '', 'facts': []}}}
        got = relations.compare(old, now)
        self.assertEqual((got['gone'], [r['name'] for r in got['changed']]), (['Gone'], ['Ice Nova']))
        self.assertGreater(got['changed'][0]['touched'], 0)
        self.assertFalse(relations.compare(now, now)['changed'])



if __name__ == '__main__':
    unittest.main()
