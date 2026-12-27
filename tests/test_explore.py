"""Keşfet motoru (explore.py, explorerules.py) ve unique ayrıştırıcının sürüm süzgeci (tools/build_uniques.py).
Explore* sınıfları gerçek veriyle çalışır; data/ yoksa atlanır. ParseTest veri istemez."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import build_uniques  # noqa: E402
import explorerules as book  # noqa: E402

READY = all((ROOT / 'data' / f).exists() for f in ('gems.json', 'uniques.json', 'tree.json', 'keywords.json'))
TURKISH = re.compile('[çğışöüÇĞİŞÖÜ]')


class ParseTest(unittest.TestCase):
    BLOCK = """[[
Old Boots
{version:1}Iron Shoes
{version:2}Steel Shoes
Version: 0.3
Version: Current
Implicits: 0
{version:1}Kills everything
{version:2}Hums quietly
{version:1,2}+5 to Strength
Always here
]]"""

    def test_only_the_current_version_is_read(self):
        item = build_uniques.parse(self.BLOCK, 'boots')[0]
        text = json.dumps(item)
        self.assertIn('Steel Shoes', text)
        for line in ('Hums quietly', '+5 to Strength', 'Always here'):
            self.assertIn(line, text)
        for gone in ('Kills everything', 'Iron Shoes', '{version'):
            self.assertNotIn(gone, text)


class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not READY:
            raise unittest.SkipTest('data/ yok')
        import server
        cls.e = server.EXPLORER

    def ask(self, op, **body):
        return self.e.handle({'op': op, 'lang': 'tr', **body})

    def ideas(self, q='', lang='tr', **filters):
        return self.ask('ideas', q=q, filters=filters, lang=lang)


class ExploreSearch(Real):
    def test_mandatory_sentences_all_answer(self):
        for q in ('Yürürken düşmanlara hasar vermek istiyorum', 'Dondurduğum düşmanlar patlasın', 'Tek tuşla oynamak istiyorum', 'Mana üzerinden hasarımı artırmak istiyorum', 'Vuruldukça düşmanlara hasar vermek istiyorum',
                  'Ritualist ile iki elli topuz kullanmak istiyorum', "Çok dayanıklı bir zehir build'i yapmak istiyorum", 'Düşmanları öldürdükçe zincirleme patlamalar oluşsun'):
            with self.subTest(q):
                got = self.ideas(q)
                self.assertTrue(got['read'] or got['chain'] or got['names'], 'cümle anlaşılmadı')
                self.assertGreater(got['total'], 0)

    def test_freeze_explosion_is_a_chain_not_a_word_match(self):
        for q, lang in (('Dondurduğum düşmanlar patlasın', 'tr'), ('Enemies I freeze should explode', 'en')):
            got = self.ideas(q, lang)
            keys = [c['key'] for c in got['chain']]
            self.assertEqual(keys[0], 'freeze')
            self.assertGreater(len(keys), 1)
            for x in got['list'][:4]:
                text = ' '.join(r[0] for r in x['lines'])
                self.assertRegex(text, r'Fr[eo]+z|Shatter')
                self.assertRegex(text, r'[Ee]xplo|Shatter|Ice Fragments')

    def test_sentence_sets_filters(self):
        f = self.ideas('Ritualist ile iki elli topuz kullanmak istiyorum')['filters']
        self.assertEqual((f['asc'], f['weapon']), ('Huntress3', ['Two Hand Mace']))

    def test_nonsense_is_empty_and_says_so(self):
        got = self.ideas('qwxz blorp')
        self.assertEqual(got['total'], 0)
        self.assertIn('blorp', got['unknown'])

    def test_glossary_phrases_still_exist(self):
        words = ' '.join(re.sub(r'\s+', ' ', json.dumps(k, ensure_ascii=False).replace('\\n', ' ').replace('\\"', '"')) for k in json.loads((ROOT / 'data' / 'keywords.json').read_text(encoding='utf-8')))
        for row in book.DEFINED:
            line = next(x for x in (row if isinstance(row, (list, tuple)) else book.DEFINED[row]) if isinstance(x, str) and ' ' in x)
            with self.subTest(line):
                self.assertIn(line, words)


class ExploreFilters(Real):
    MACE = {'asc': 'Huntress3', 'weapon': ['Two Hand Mace'], 'damage': ['Cold']}

    def test_ritualist_mace_cold(self):
        got = self.ideas(**self.MACE)
        self.assertGreaterEqual(got['total'], 3)
        for x in got['list']:
            self.assertIn('Cold', x['damage']['types'], x['title'])
            for c in x['pieces']:
                if c['kind'] == 'skill' and c.get('weapon'):
                    self.assertRegex(c['weapon'], 'Two Hand Mace|Any Martial', c['name'])
                self.assertIn(c.get('asc') or 'Huntress3', ('Huntress3',))

    def test_weapon_conversion_counts_in_its_own_chain(self):
        for x in self.ideas(**self.MACE, unique=['Twisted Empyrean'])['list']:
            if any(c['name'] == 'Forge Hammer' for c in x['pieces']):
                self.assertNotIn('Fire', x['damage']['types'])        # "Convert 100% of Fire Damage with Mace Skills to Cold"

    def test_incompatible_parts_are_hidden_and_explained(self):
        got = self.ask('parts', filters=self.MACE, bad=True)
        self.assertTrue(got['bad'])
        for b in got['bad']:
            self.assertIn(b['why']['code'], ('weapon', 'offhand', 'support', 'asc', 'cls'))
            self.assertTrue(b['why']['need'])

    def test_damage_filter_shows_its_evidence(self):
        for p in self.ask('parts', filters=self.MACE)['list']:
            if p['kind'] == 'unique':
                self.assertTrue(p['why'][0]['line'][0], p['name'])

    def test_twisted_empyrean_weapon_block(self):
        got = self.ask('weapon', filters={'unique': ['Twisted Empyrean']}, bad=True)
        self.assertTrue(all(re.search('Two Hand Mace|Any Martial', s['card']['weapon']) for s in got['skills'] if s['card']['weapon']))
        self.assertIn('Starborn Onslaught', [g['name'] for g in got['granted']])
        self.assertEqual({r['what'] for r in got['scaling']}, {'scale', 'convert'})
        self.assertTrue(got['badList'] and all(b['need'] for b in got['badList']))
        self.assertFalse({s['card']['id'] for s in got['skills']} & {b['card']['id'] for b in got['badList']})

    def test_combining_filters_narrows(self):
        wide, narrow = self.ideas(style=['freeze']), self.ideas(style=['freeze'], focus=['boss'], weapon=['Crossbow'])
        self.assertTrue(narrow['total'])
        self.assertLessEqual(narrow['total'], wide['total'])


class ExploreWalking(Real):
    def test_behaviour_groups(self):
        auto = lambda i: {b['group'] for b in self.e.auto.get(i, ())}
        self.assertEqual(auto('unique:Corpsewade'), {'corpse'})
        self.assertIn('moving', auto('unique:Birth of Fury'))
        self.assertNotIn('unique:Kaom\'s Roots', [r['card']['id'] for g in self.ideas(style=['walking'])['groups'] if g['key'] == 'moving' for r in g['list']])

    def test_control_style_is_never_ignored(self):
        got = self.ideas(style=['walking'], weapon=['Two Hand Mace'], damage=['Cold'])
        self.assertTrue(got['groups'] or not got['total'])
        for x in self.ideas(style=['walking'])['list'] + got['list']:
            self.assertTrue(any(c['id'] in self.e.auto for c in x['pieces']), x['title'])
        half = self.ideas("Çok dayanıklı bir zehir build'i yapmak istiyorum")['list']
        self.assertTrue(any(m['code'] == 'filter' for x in half for m in x['missing']))        # karşılanmayan seçim söylenir

    def test_conversion_does_not_make_a_skill_a_combo(self):
        got = self.ideas(style=['one'], weapon=['Bow'], damage=['Lightning'])
        self.assertGreater(got['total'], 0)

    def test_every_effect_answers_every_question(self):
        for g in self.ideas(style=['walking'])['groups']:
            for r in g['list']:
                self.assertEqual([a['key'] for a in r['answers']], list(book.QUESTIONS))
                self.assertTrue(all(a['text'] for a in r['answers']))


class ExploreRelations(Real):
    def test_graph_is_directed_and_paged(self):
        got = self.ask('graph', id='unique:Corpsewade')
        ids = {n['id'] for n in got['nodes']}
        for e in got['edges']:
            self.assertTrue({e['from'], e['to']} <= ids)
            self.assertIn(e['trust'], ('text', 'rule', 'helper', 'unverified', 'conflict'))
            self.assertIn('unique:Corpsewade', (e['from'], e['to']))
        self.assertLess(len(got['nodes']), 60)
        more = next(m for m in self.ask('graph', id='e:freeze')['more'] if m['left'] > 0)
        key = more['rel'] + ('>' if more['out'] else '<')
        first, page = self.ask('graph', id='e:freeze'), self.ask('graph', id='e:freeze', rel=key, offset=6)
        seen = {(e['from'], e['to']) for e in first['edges'] if e['rel'] == more['rel']}
        self.assertTrue(page['edges'])
        self.assertFalse(seen & {(e['from'], e['to']) for e in page['edges']})

    def test_corpsewade_makes_nothing_it_only_needs(self):
        got = self.ask('inspect', id='unique:Corpsewade')
        self.assertFalse({r['id'] for r in got['makes']} & {'e:corpse'})
        self.assertTrue(got['uses'] and got['text'] and got['auto'])

    def test_optional_and_natural_needs_are_not_gaps(self):
        nova = self.ask('find', q='Ice Nova', kinds=['skill'])['list'][0]['id']
        gaps = {m['key'] for m in self.ask('list', ids=[nova])['missing']}
        self.assertFalse(gaps & {'cold_infusion', 'chill'})         # "if possible"; Cold Hit'i Chill verir
        self.assertFalse([r for r in self.ask('inspect', id=nova)['uses'] if r['id'] == 'e:chill'])         # Chilled Ground bırakır, istemez
        names = [c['name'] for m in self.ask('list', ids=['unique:Twisted Empyrean'])['missing'] for c in m['give']]
        self.assertEqual(len(names), len(set(names)))

    def test_talking_about_other_skills_is_not_a_job(self):
        contagion = self.ask('find', q='Contagion', kinds=['skill'])['list'][0]['id']       # "detonating a corpse affected by Contagion": başka skill'in işi
        got = self.ask('inspect', id=contagion)
        self.assertFalse({r['id'] for r in got['makes'] + got['uses']} & {'e:corpse', 'e:corpse_explosion'})

    def test_glossary_text_comes_in_turkish(self):
        got = self.ask('inspect', id='e:poison')
        self.assertTrue(got['text'] and all(tr and tr != en for en, tr, _ in got['text']))

    def test_compare_list_and_transfer(self):
        two = ['unique:Corpsewade', 'unique:Twisted Empyrean']
        self.assertEqual([len(r['cells']) for r in self.ask('compare', ids=two)['rows']][0], 2)
        self.assertTrue(self.ask('list', ids=two)['missing'])
        ballista = next(g['id'] for g in (n for n in self.ask('find', q='Artillery Ballista', kinds=['skill'])['list']))
        got = self.ask('transfer', ids=two + [ballista, 'e:freeze'], filters={'asc': 'Huntress3', 'style': ['freeze']})
        self.assertEqual(got['char'], {'cls': 'Huntress', 'asc': 'Huntress3'})
        self.assertEqual(set(got['slots'].values()), {'Corpsewade', 'Twisted Empyrean'})
        self.assertTrue(got['warnings'], 'topuzla arbalet skill\'i bildirilmeli')
        self.assertTrue(got['goal']['events'] and got['goal']['styles'])


class ExploreRequests(Real):
    def test_bad_requests(self):
        for body in ({'op': 'nope'}, {}):
            with self.subTest(body), self.assertRaises(ValueError):
                self.e.handle(body)
        self.assertIsNone(self.ask('inspect', id='unique:Yok Böyle'))
        self.assertIsNone(self.ask('graph', id='e:nothing'))
        self.assertIsNone(self.ask('compare', ids='x'))
        self.assertEqual(self.ask('ideas', filters={'weapon': ['Lazer'], 'asc': 'Hacker'}, q=5)['filters']['weapon'], [])

    def test_english_answers_hold_no_turkish(self):
        def walk(x, path=''):
            if isinstance(x, dict):
                for k, v in x.items():
                    walk(v, path + '.' + k)
            elif isinstance(x, (list, tuple)):
                for v in x:
                    walk(v, path)
            elif isinstance(x, str) and TURKISH.search(x) and 'Maelström' not in x:
                bad.append((path, x[:80]))
        bad = []
        i = self.ideas('Enemies I freeze should explode', 'en')['list'][0]['id']
        for body in ({'op': 'facets'}, {'op': 'ideas', 'filters': {'style': ['walking']}}, {'op': 'idea', 'id': i, 'q': 'Enemies I freeze should explode'}, {'op': 'inspect', 'id': 'unique:Corpsewade'}, {'op': 'inspect', 'id': 'e:freeze'},
                     {'op': 'weapon', 'filters': {'unique': ['Twisted Empyrean']}, 'bad': True}, {'op': 'compare', 'ids': ['unique:Corpsewade', 'e:freeze']}, {'op': 'list', 'ids': ['unique:Corpsewade', 'unique:Twisted Empyrean']},
                     {'op': 'transfer', 'ids': ['unique:Corpsewade'], 'filters': {'style': ['walking']}}, {'op': 'graph', 'id': 'e:freeze'}):
            walk(self.e.handle({**body, 'lang': 'en'}), body['op'])
        self.assertEqual(bad, [])


class Keystones(Real):
    """Keşfet'te Keystone adı: tam ad > öteki ad > Türkçe karşılık > kısmi ad > mekanik sözcük."""
    def names(self, q):
        got = self.e.handle({'op': 'ideas', 'lang': 'tr', 'q': q})
        return [c['name'] for c in got['names']], got

    def test_every_full_name(self):
        for s in (s for s in self.e.rows if s.get('keystone')):
            names, got = self.names(s['name'])
            self.assertEqual((names, got['read'], got['unknown'], got['events'] if 'events' in got else []), ([s['name']], [], [], []))
            self.assertEqual(got['list'][0]['id'], s['id'])

    def test_other_names_and_parts(self):
        for q, name in {'CI': 'Chaos Inoculation', 'kan büyüsü': 'Blood Magic', 'demir refleksler': 'Iron Reflexes', 'inoculation': 'Chaos Inoculation', 'eldritch': 'Eldritch Battery', 'resolute tech': 'Resolute Technique', 'chaos inoc': 'Chaos Inoculation'}.items():
            self.assertEqual(self.names(q)[0], [name], q)

    def test_mechanic_words_stay_mechanics(self):
        for q in ('chaos', 'zehir', 'kritik'):
            names, got = self.names(q)
            self.assertFalse(names)
            self.assertTrue(got['read'])

    def test_name_file_is_current(self):
        rows = json.loads((ROOT / 'keystoneadlari.json').read_text(encoding='utf-8'))
        self.assertEqual({k for k in rows if k != '_not'}, {s['name'] for s in self.e.rows if s.get('keystone')})
        words = [self.e.fold(w) for k, v in rows.items() if k != '_not' for w in v]
        self.assertEqual(len(words), len(set(words)))

    def test_no_invented_link(self):
        lone = self.names('Resolute Technique')[1]
        self.assertEqual(lone['total'], 1)                                    # onu besleyen bir satır yok: uydurulmaz
        for x in self.names('Chaos Inoculation')[1]['list'][1:]:
            line = x['flow']['edges'][0]['line'][0]
            self.assertIn(line, self.e.ix.sources[x['pieces'][0]['id']]['text'])

    def test_detail_parts_compare_and_transfer(self):
        x = self.names('Chaos Inoculation')[1]['list'][1]
        d = self.e.handle({'op': 'idea', 'lang': 'tr', 'q': 'Chaos Inoculation', 'id': x['id']})
        self.assertTrue(d['lines'] and d['flow']['edges'] and d['stone'])
        parts = self.e.handle({'op': 'parts', 'lang': 'tr', 'q': 'Chaos Inoculation'})
        self.assertEqual(parts['list'][0]['name'], 'Chaos Inoculation')
        self.assertTrue(all(p['why'][0]['line'][0] for p in parts['list']))
        ids = [x['pieces'][-1]['id'], next(s['id'] for s in self.e.rows if s['name'] == 'Blood Magic' and s.get('keystone'))]
        self.assertEqual(self.e.handle({'op': 'compare', 'lang': 'tr', 'ids': ids})['bond'][0]['state'], 'incompatible')
        sent = self.e.handle({'op': 'transfer', 'lang': 'tr', 'ids': [c['id'] for c in x['pieces']]})
        self.assertEqual([s['name'] for s in sent['stones']], ['Chaos Inoculation'])
        self.assertTrue(sent['slots'])


if __name__ == '__main__':
    unittest.main()
