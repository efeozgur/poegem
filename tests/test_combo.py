"""Kombo Keşfi (combo.py, comborules.py): zincirler elle yazılmaz, oyun metninden bulunur. Gerçek veriyle çalışır; data/ yoksa atlanır.
Buradaki parça adları yalnız sınamadır, kurallarda ad yoktur (test_no_names_in_rules)."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.argv = sys.argv[:1]
import comborules as book  # noqa: E402
import comboproof as proof  # noqa: E402
import conditions as rule  # noqa: E402

READY = all((ROOT / 'data' / f).exists() for f in ('gems.json', 'uniques.json', 'tree.json', 'keywords.json', 'fitrules.json', 'items.json', 'craft.json', 'catalog.json'))
FIRED = 'fired'


@unittest.skipUnless(READY, 'data/ yok')
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server, cls.f = server, server.COMBO

    def ask(self, op, **raw):
        return self.f.handle({'op': op, 'lang': 'tr', **raw}, self.server.EXPLORER, self.server.fold)

    def sid(self, name, kind='skill'):
        return next(i for i, s in self.f.sources.items() if s['name'] == name and s['kind'] == kind)

    def step(self, name, into, kind='skill'):
        return next(st for st in self.f.by_sid[self.sid(name, kind)] if st.into == into)

    def link(self, a, b, event, auto=False):
        """(ad, giriş, tür) ikilisi arasındaki halka."""
        return self.f.edge(self.step(*a), self.step(*b), event, auto)

    def rows(self, **raw):
        return self.f.discover({k: v for k, v in self.f.query(raw).items()})['rows']

    def pair(self, a, b):
        return self.f.pair(self.f.sources[a], self.f.sources[b])


class Level(Real):
    """Seviyeye göre listeleme (1.68): isteğe bağlı üst sınır."""

    def test_every_piece_is_unlocked(self):
        for cap in (10, 20, 45):
            rows = self.rows(cap=cap)
            self.assertTrue(rows, cap)
            for x in rows:
                self.assertLessEqual(x['at'], cap)
                self.assertTrue(all((self.f.at(i) or 0) <= cap for i in x['ids']))

    def test_without_an_ascendancy(self):
        rows = self.rows(cap=20, noasc=True)
        self.assertTrue(rows)
        self.assertFalse(any(self.f.sources[i]['kind'] == 'ascendancy' for x in rows for i in x['ids']))

    def test_off_by_default(self):
        self.assertEqual(self.f.query({})['cap'], None)
        self.assertEqual(self.f.query({'cap': 0})['cap'], None)
        self.assertTrue(any(x['at'] > 45 for x in self.rows()))
        self.assertEqual([x['ids'] for x in self.rows()], [x['ids'] for x in self.rows(cap=100)])

    def test_levels_come_from_the_data(self):
        self.assertEqual(self.f.at(self.sid("Berek's Pass", 'unique')), 42)
        self.assertEqual(self.f.at(self.sid('Wake of Destruction', 'unique')), 16)      # yalnız tabanda yazıyor
        self.assertIsNone(self.f.at(self.sid('Blackheart', 'unique')))                  # veride yok: bilinmiyor

    def test_late_piece_says_so_and_link_still_opens(self):
        late = next(x for x in self.rows() if x['at'] > 45)
        sid = max(late['ids'], key=lambda i: self.f.at(i) or 0)
        got = self.ask('search', **{'from': [sid]}, cap=5)
        self.assertEqual(got['list'], [])
        self.assertIn('cap', [o['drop'] for o in got['other']])
        self.assertEqual(self.ask('combo', id=self.f.code(late['path']), cap=5)['at'], late['at'])


class Finds(Real):
    """Olumlu senaryolar: zincirler gerçekten bulunuyor."""

    def test_two_three_and_longer_chains(self):
        sizes = {len(x['steps']) for style in ('auto', 'chain') for x in self.rows(style=style)}
        self.assertTrue({2, 3, 4} <= sizes, sizes)
        self.assertLessEqual(max(sizes), book.LIMITS['stages'])

    def test_no_build_is_needed(self):
        self.assertGreater(len(self.rows()), 20)

    def test_three_stage_trigger_chain(self):
        """Dodge Roll -> meta gem -> yuvadaki Spell -> onun yaptığı durumla başlayan parça."""
        chains = [x for x in self.rows(style='dodge') if FIRED in x['events'] and len(x['steps']) >= 3]
        self.assertTrue(chains)
        for x in chains:
            i = x['events'].index(FIRED) - (x['steps'][0].into in book.ACTS)
            self.assertIn(x['steps'][i].sid, self.f.holds)

    def test_charge_maker_feeds_its_user(self):
        rows = [x for x in self.rows(style='charges') if any(e in ('frenzy', 'power', 'endurance') for e in x['events'])]
        self.assertTrue(rows)

    def test_state_maker_feeds_its_user(self):
        self.assertTrue([x for x in self.rows(style='freeze') if {'freeze', 'shatter', 'ice_crystal'} & set(x['events']) or any('freeze' in (o for n in (st.fact or {}).get('need') or () for o in n) for st in x['steps'])])

    def test_granted_skill_brings_its_giver(self):
        """Eşyanın ya da düğümün verdiği skill, veren parçayla birlikte gelir."""
        found = 0
        for style in ('auto', 'walk', 'revenge', 'dodge'):
            for x in self.rows(style=style):
                for st in x['steps']:
                    s = self.f.sources[st.sid]
                    if s['kind'] == 'skill' and not s.get('tier'):
                        found += 1
                        self.assertIn(st.sid, x['givers'], s['name'])
                        self.assertIn(x['givers'][st.sid], x['ids'])
        self.assertGreater(found, 10)

    def test_ascendancy_start(self):
        asc = next(self.f.sources[st.sid]['asc'] for st in self.f.steps if self.f.sources[st.sid].get('asc'))
        rows = self.rows(asc=asc, mode='asc')
        self.assertTrue(rows)
        for x in rows:
            self.assertLessEqual({self.f.sources[i]['asc'] for i in x['ids'] if self.f.sources[i].get('asc')}, {asc})

    def test_ascendancy_without_links_is_said(self):
        own = {self.f.sources[st.sid].get('asc') for st in self.f.steps}
        bare = next(a for a in self.f.ix.asc_names if a not in own)
        self.assertTrue(self.ask('search', asc=bare, mode='asc')['plain'])

    def test_reverse_from_a_result(self):
        for goal in ('tornado', 'heal', 'cooldown'):
            rows = self.rows(goal=goal)
            self.assertTrue(rows, goal)
            for x in rows:
                self.assertIn(goal, x['steps'][-1].pays)

    def test_from_a_skill_keeps_the_skill(self):
        for name in ('Snipe', 'Ice Shot', 'Boneshatter'):
            sid = self.sid(name)
            rows = self.rows(**{'from': [sid]})
            self.assertTrue(rows, name)
            self.assertTrue(all(sid in x['ids'] for x in rows), name)

    def test_connection_between_two_pieces(self):
        a, b = self.sid('Mirage Deadeye'), self.sid('Rain of Arrows')
        rows = self.rows(**{'from': [a], 'to': [b]})
        self.assertTrue(rows)
        self.assertTrue(all({a, b} <= set(x['ids']) for x in rows))

    def test_alternatives_do_the_same_job(self):
        n = 0
        for x in self.rows(style='auto')[:8]:
            for i, (st, event) in enumerate(x['path']):
                for to, y in self.f.swaps(x, i, self.f.query({}), count=4):
                    n += 1
                    self.assertEqual(to.into, st.into)
                    self.assertFalse(y.get('bad'))
                    self.assertTrue(event in to.outs if event else set(to.pays) & set(st.pays))
        self.assertGreater(n, 5)

    def test_every_style_has_results(self):
        for style in book.STYLES:
            self.assertTrue(self.rows(style=style), style)

    def test_surprise_changes_and_repeats(self):
        first, again, other = ([x['path'] for x in self.rows(seed=n)[:9]] for n in (11, 11, 12))
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)
        self.assertLessEqual({x['trust'] for n in (11, 12) for x in self.rows(seed=n)}, {'verified', 'conditional'})


class Refuses(Real):
    """Olumsuz senaryolar: kurala uymayan zincir kurulmaz."""

    def test_weapon_and_slot_conflicts(self):
        self.assertFalse(self.pair(self.sid('Ice Shot'), self.sid('Boneshatter')))                      # Bow + Mace
        body = [i for i, s in self.f.sources.items() if s['kind'] == 'unique' and s.get('slot') == 'body'][:2]
        self.assertFalse(self.pair(*body))

    def test_granting_base_weapon_must_match(self):
        """Wand'in verdiği skill, Quarterstaff isteyen skill'le aynı silah setinde olamaz; yan el, iki elli silahla takılmaz."""
        wand = next(i for i, s in self.f.sources.items() if s['kind'] == 'base' and s['type'] == 'Wand')
        shield = next(i for i, s in self.f.sources.items() if s['kind'] == 'unique' and s.get('type') == 'Shield')
        quiver = next(i for i, s in self.f.sources.items() if s['kind'] == 'unique' and s.get('type') == 'Quiver')
        staff, bow = self.sid('Charged Staff'), self.sid('Ice Shot')
        self.assertEqual([self.pair(wand, staff), self.pair(shield, staff), self.pair(quiver, staff), self.pair(quiver, bow)], [False, False, False, True])

    def test_two_ascendancies(self):
        by = {}
        for i, s in self.f.sources.items():
            if s.get('asc'):
                by.setdefault(s['asc'], i)
        a, b = list(by.values())[:2]
        self.assertFalse(self.pair(a, b))

    def test_all_results_can_be_worn_together(self):
        for raw in ({}, {'style': 'boss'}, {'goal': 'charge'}, {'seed': 3}):
            for x in self.rows(**raw):
                ids = [i for i in x['ids']]
                self.assertTrue(all(self.pair(a, b) for n, a in enumerate(ids) for b in ids[n + 1:]), ids)

    def test_triggered_skill_gives_no_energy(self):
        """Sözlük: Energy, tetiklenen skill'lerin doğrudan etkilerinden kazanılmaz."""
        for style in ('cascade', 'auto', 'crit', 'loop'):
            for x in self.rows(style=style):
                for i, link in enumerate(x['links']):
                    if 'energy' in link['why'] and x['steps'][i].sid not in ():
                        self.assertFalse(x['autos'][i] and self.f.sources[x['steps'][i].sid]['kind'] == 'skill' and x['steps'][i].into == FIRED and link['event'] in ('hit', 'crit', 'cast_spell'), [s.sid for s in x['steps']])

    def test_spell_trigger_needs_a_spell_hit(self):
        """Spell ile kullanılan ama Attack'lara hasar ekleyen skill, "Critical Hit with Spells" tetiğini başlatamaz."""
        caller = next(st for st in self.f.steps if st.line == 'Trigger Elemental Storm on Critical Hit with Spells')
        self.assertIsNone(self.f.edge(self.step('Charged Staff', 'power'), caller, 'crit'))
        self.assertTrue(self.f.edge(self.step('Frost Wall', ''), caller, 'crit'))

    def test_own_effect_does_not_meet_own_need(self):
        """Zehirli düşman isteyen support, zehri kendisi yapıyor sayılmaz."""
        for x in self.rows(style='poison') + self.rows(style='chain'):
            for st in x['steps']:
                for options in (st.fact or {}).get('need') or ():
                    others = {e for o in x['steps'] if o is not st for e, m in o.outs.items() if not self.f.luck(e, m)} | set(x['events'])
                    if not others & set(options):
                        self.assertTrue(x['soft'] or x['needs'], st.said)

    def test_triggering_is_not_using(self):
        a, b = self.step('Frost Wall', FIRED), self.step('Spellslinger', 'cast_spell')
        self.assertIsNone(self.f.edge(a, b, 'cast_spell', True))

    def test_meta_gem_never_holds_a_meta_gem(self):
        for x in self.rows(style='cascade'):
            for i, st in enumerate(x['steps']):
                if st.into == FIRED:
                    self.assertNotIn(st.sid, self.f.holds)

    def test_meta_gem_type_rule(self):
        """Cast on Dodge yalnız Spell alır: Attack yuvaya girmez."""
        meta = self.step('Cast on Dodge', 'dodge')
        self.assertIsNone(self.f.edge(meta, self.step('Boneshatter', FIRED), FIRED, True))
        self.assertTrue(self.f.edge(meta, self.step('Frost Wall', FIRED), FIRED, True))

    def test_players_state_is_not_the_enemys(self):
        """"when you Shock an Enemy" halkasına, oyuncuyu Shock'layan parça giremez."""
        for st in self.f.steps:
            for e, made in st.outs.items():
                if e in ('shock', 'ignite', 'freeze', 'poison', 'bleed'):
                    self.assertNotRegex(made.get('said') or '', r'(?i)\b(?:shocks|ignites|freezes|poisons) you\b')

    def test_loops_are_classed(self):
        seen = set()
        for raw in ({'style': 'loop'}, {}, {'style': 'auto'}):
            for x in self.rows(**raw):
                if x['loop']:
                    seen.add(x['loop']['cls'])
                    if any('kill' in l['why'] for l in x['links']):
                        self.assertNotEqual(x['loop']['cls'], 'stable')
        self.assertTrue(seen <= set(book.LOOPS))
        self.assertTrue(all(x['loop'] and x['loop']['cls'] != 'blocked' for x in self.rows(style='loop')))
        self.assertFalse(re.search('sonsuz', json.dumps(book.LOOPS, ensure_ascii=False)))

    def test_same_combo_once(self):
        for raw in ({}, {'style': 'auto'}, {'seed': 5}):
            rows = [tuple(sorted(self.f.sources[i]['name'] for i in x['ids'])) + tuple(x['events']) for x in self.rows(**raw)]
            self.assertEqual(len(rows), len(set(rows)))

    def test_no_piece_twice(self):
        for x in self.rows():
            self.assertEqual(len({s.sid for s in x['steps']}), len(x['steps']))

    def test_unknown_piece_is_not_answered_with_something_else(self):
        got = self.ask('search', **{'from': ['gem:YokBoyleBirSkill']})
        self.assertEqual((got['total'], got['unknown']), (0, ['gem:YokBoyleBirSkill']))


class Honest(Real):
    """Güven, eksikler ve karakter soruları."""

    def test_trust_is_the_weakest_link(self):
        for raw in ({}, {'style': 'auto'}, {'style': 'crit'}, {'goal': 'charge'}):
            for x in self.rows(**raw):
                if x['trust'] != 'missing':
                    self.assertGreaterEqual(book.ORDER.index(x['trust']), max([l['rank'] for l in x['links']] or [0]))
                else:
                    self.assertTrue(x['needs'])

    def test_text_chance_is_never_verified(self):
        for x in self.rows(style='chain'):
            if any(re.search(r'\d+% chance', st.said or '') and '100%' not in st.said for st in x['steps']):
                self.assertNotEqual(x['trust'], 'verified', [st.said for st in x['steps']])

    def test_heavy_stun_reward_is_conditional(self):
        """Charge, Heavy Stun olunca gelir: kesin değildir."""
        link = self.link(('Boneshatter', ''), ('Ancestral Warrior Totem', 'endurance'), 'endurance')
        self.assertGreaterEqual(link['rank'], 1)
        self.assertIn('fills', link['why'])                                     # 3 Charge ister: bir vuruş yetmez

    def test_kill_chain_fails_on_a_lone_boss(self):
        n = 0
        for x in self.rows(style='chain'):
            if any('kill' in l['why'] for l in x['links']):
                n += 1
                self.assertEqual(x['boss'], 'no')
                scene = {s['key']: s['level'] for s in self.f.scenes(x, 'tr')}
                self.assertEqual((scene['alone'], scene['adds']), ('no', 'some'))
        self.assertTrue(n)
        self.assertTrue(all(x['boss'] != 'no' for x in self.rows(style='chain', boss=True)))

    def test_every_link_quotes_the_game(self):
        for style in ('auto', 'one'):
            for card in self.ask('search', style=style)['list']:
                d = self.ask('combo', id=card['id'])
                for link in d['links']:
                    self.assertTrue(link['made'][0] and link['used'][0], card['title'])
                    self.assertTrue(link['event'] and link['rel'])

    def test_theory_and_character_are_apart(self):
        """Karakter süzgeç değildir: kombo aynı kalır, yalnız "şu an kullanabilir miyim" cevabı değişir."""
        card = next(c for c in self.ask('search', style='auto')['list'] + self.ask('search', style='dodge')['list'] for d in [self.ask('combo', id=c['id'])] if any(r['say'].startswith('Ascendancy') for r in d['me']))
        plain = self.ask('combo', id=card['id'])
        other = next(a for a in self.f.ix.asc_names if self.f.ix.asc_names[a][0] not in ' '.join(r['say'] for r in plain['me']))
        mine = self.ask('combo', id=card['id'], me={'asc': other, 'spirit': 1, 'level': 1})
        self.assertEqual(plain['trust'], mine['trust'])
        self.assertIn('unknown', {r['ok'] for r in plain['me']})
        self.assertEqual(next(r['ok'] for r in mine['me'] if r['say'].startswith('Ascendancy')), 'no')

    def test_spirit_and_level(self):
        x = next(x for x in self.rows(style='auto') if sum(self.f.sources[i].get('spirit') or 0 for i in x['ids']) > 1)
        def ok(**me):
            return next(r['ok'] for r in self.f.me(x, self.f.person(me, ()), 'tr') if r['say'].startswith('Spirit'))
        self.assertEqual((ok(), ok(spirit=1), ok(spirit=900)), ('unknown', 'no', 'yes'))

    def test_unreachable_passive(self):
        x = next(x for x in self.rows(style='chain') + self.rows() if any(self.f.sources[i]['kind'] == 'passive' for i in x['ids']))
        def ok(cls, **me):
            return {r['ok'] for r in self.f.me(x, self.f.person({'cls': cls, **me}, ()), 'tr') if r['say'].startswith('Pasif')}
        # Puan sayısı bilinmiyorsa ulaşılabilir bir düğüm bile "alınabilir" diye yazılmaz
        self.assertEqual((ok(''), ok('Ranger'), ok('Ranger', points=123), ok('Ranger', points=0)), ({'unknown'}, {'unknown'}, {'yes'}, {'no'}))
        node = next(self.f.sources[i] for i in x['ids'] if self.f.sources[i]['kind'] == 'passive')
        self.f.bench.route = lambda *a: None
        try:
            self.assertEqual(ok('Ranger', points=123), {'no'}, node['name'])
        finally:
            del self.f.bench.route

    def test_scores_are_words(self):
        d = self.ask('combo', id=self.ask('search', style='auto')['list'][0]['id'])
        self.assertTrue(all(s['level'] in (0, 1, 2) and s['say'] for s in d['scores']))
        self.assertNotRegex(json.dumps(d, ensure_ascii=False), r'(?i)\bDPS\b')

    def test_coverage_is_reported(self):
        d = self.ask('diag')
        self.assertEqual({r['kind'] for r in d['read']}, set(book.KINDS))
        for r in d['read']:
            self.assertEqual(r['read'], r['pieces'] + r['silent'])
            self.assertGreater(r['read'], 100)
        self.assertTrue(any(u['rows'] for u in d['unread']))

    def test_no_names_in_rules(self):
        """Motor ve sözlük hiçbir skill, eşya ya da düğüm adı tanımaz (tek sözcüklü oyun terimleri dışında)."""
        text = (ROOT / 'combo.py').read_text(encoding='utf-8') + (ROOT / 'comborules.py').read_text(encoding='utf-8')
        names = {s['name'] for s in self.f.sources.values() if s['kind'] in ('skill', 'unique', 'support', 'ascendancy') and ' ' in s['name'] and len(s['name']) > 7}
        mods = ' '.join(s['name'] for s in self.f.sources.values() if s['kind'] == 'mod')                      # düğüm adı aynı zamanda oyunun stat adıysa (Critical Hit Chance) ad sayılmaz
        terms = {t['term'] for t in json.loads((ROOT / 'data' / 'keywords.json').read_text(encoding='utf-8'))}             # Arcane Surge gibi oyun terimleri
        self.assertEqual([n for n in names - terms if n in text and n not in mods], [])

    def test_game_rules_are_quoted(self):
        """comborules.GAME cümleleri oyunun kendi sözlüğünde aynen geçer: bir yamada değişirse burada görünür."""
        texts = ' '.join(json.dumps(k, ensure_ascii=False) for k in json.loads((ROOT / 'data' / 'keywords.json').read_text(encoding='utf-8')))
        plain = re.sub(r'\[([^\]|]*\|)?([^\]]*)\]', r'\2', texts)
        for key, row in book.GAME.items():
            self.assertIn(row[1], plain, key)


class Moves(Real):
    """Paylaşım kodu ve atölyeye aktarma."""

    def test_code_round_trip(self):
        for x in self.rows(style='auto')[:20]:
            self.assertEqual([(s.n, e) for s, e in self.f.decode(self.f.code(x['path']))], [(s.n, e) for s, e in x['path']])
        self.assertEqual(self.f.decode('00000.1-2'), 'old')
        for junk in ('', None, self.f.stamp + '.', self.f.stamp + '.zzzzzz', self.f.stamp + '.1_zz-??', '2.', '2.1.3.0.zz'):
            self.assertIsNone(self.f.decode(junk), junk)

    def test_transfer_puts_the_spell_inside_its_host(self):
        card = next(c for c in self.ask('search', style='dodge')['list'] if any(s['card']['name'] == 'Cast on Dodge' for s in c['steps']))
        got = self.ask('transfer', id=card['id'])
        host = next(s for s in got['skills'] if 'CastOnDodge' in s['gem'])
        self.assertEqual(len(host['inside']), 1)
        self.assertNotIn(host['inside'][0]['gem'], [s['gem'] for s in got['skills']])
        self.assertTrue(got['skeleton'])

    def test_transfer_works_for_every_result(self):
        """Eşyanın verdiği meta skill'in yuvasına gidecek gem de söylenir."""
        told = 0
        for style in ('auto', 'walk', 'cascade', 'one'):
            for x in self.rows(style=style)[:15]:
                got = self.ask('transfer', id=self.f.code(x['path']))
                told += any('yuvasına takılmalı' in g for g in got['goal']['gaps'])
        self.assertGreater(told, 0)

    def test_transfer_never_invents_a_rare_item(self):
        x = next(x for raw in ({'style': 'charges'}, {'goal': 'charge'}, {'style': 'storm'}) for x in self.rows(**raw) if any(self.f.sources[i]['kind'] in ('mod', 'base', 'rune') for i in x['ids']))
        got = self.ask('transfer', id=self.f.code(x['path']))
        loose = [self.f.sources[i]['name'] for i in x['ids'] if self.f.sources[i]['kind'] in ('mod', 'base', 'rune')]
        self.assertFalse(set(loose) & set(got['slots'].values()))
        self.assertTrue(any(loose[0] in g for g in got['goal']['gaps']))

    def test_missing_needs_travel(self):
        for style in ('cooldown', 'ignite', 'poison', 'loop'):
            for x in self.rows(style=style):
                if x['needs'] and self.f.code(x['path']):
                    got = self.ask('transfer', id=self.f.code(x['path']))
                    self.assertTrue(any(self.f.sources[x['needs'][0][0]]['name'] in g for g in got['goal']['gaps']))
                    return
        self.fail('eksikli zincir yok')

    def test_other_pages_do_not_see_the_extra_sources(self):
        self.assertFalse([i for i in self.server.MECHANICS.sources if i.split(':')[0] in ('mod', 'base', 'rune')])

    def test_bad_requests(self):
        for op in ('yok', None, 5):
            with self.assertRaises(ValueError):
                self.ask(op)
        for raw in ({'id': 5}, {'id': []}, {'id': 'x.y'}):
            for op in ('combo', 'swap', 'fill', 'transfer'):
                got = self.ask(op, **raw)
                self.assertTrue(got is None or got.get('old'))
        self.ask('search', style=5, goal=[], **{'from': 'x', 'to': 3}, stages=['a', 2], page=-1, buttons=True, seed='x', weapon=[{}])

    def test_english_has_no_turkish(self):
        for style in ('auto', 'chain', 'walk'):
            for card in self.f.handle({'op': 'search', 'lang': 'en', 'style': style})['list'][:5]:
                d = self.f.handle({'op': 'combo', 'lang': 'en', 'id': card['id']})
                said = re.sub(r'"(?:line|made|used)": \[[^\]]*\]', '', json.dumps(d, ensure_ascii=False))
                for name in {s['name'] for s in self.f.sources.values() if re.search('[çğışöüÇĞİŞÖÜ]', s['name'])}:      # eşyanın kendi adı (Mjölner)
                    said = said.replace(name, '')
                self.assertNotRegex(said, '[çğışöüÇĞİŞÖÜ]')


class Reliable(Real):
    """1.61: bir bağın bulunması, oyunda çalıştığını kanıtlamaz. Zorunlu geri dönüş sınamaları (kullanıcı şartnamesi, madde 18)."""

    def combo(self, x, **raw):
        return self.ask('combo', id=self.f.code(x['path']), **raw)

    def chain(self, *steps):
        """[(ad, giriş, çıkan olay, tür)] ile kurulmuş zincir."""
        path = tuple((self.step(n, into, *kind), event) for n, into, event, *kind in steps)
        return self.f.build(path, self.f.query({}))

    # --- etiket tetik değildir ---
    def test_tag_alone_never_triggers(self):
        arsonist = self.f.sources[self.sid('Skeletal Arsonist')]
        self.assertIn('Detonator', arsonist['tags'])
        self.assertNotIn('detonate', {st.into for st in self.f.by_sid[arsonist['id']]})
        gas = self.sid('Gas Grenade')
        for x in self.rows(**{'from': [gas]}) + self.rows(**{'from': [gas], 'to': [arsonist['id']]}):
            for link, a, b in zip(x['links'], x['steps'], x['steps'][1:]):
                self.assertFalse(a.sid == gas and b.sid == arsonist['id'])

    def test_no_link_rests_on_a_tag_line(self):
        """Kaynağın etiket satırı hiçbir halkanın giriş kanıtı değildir; tek ayrık durum, nesneyi senin patlatman."""
        for style in ('auto', 'cascade', 'chain', 'clear', 'one'):
            for x in self.rows(style=style):
                for link, st in zip(x['links'], x['steps'][1:]):
                    tags = ', '.join(self.f.sources[st.sid].get('tags') or ['-'])
                    if link['used'].get('line') == tags:
                        self.assertEqual((link['event'], link['rel']), ('detonate', 'detonates'))

    def test_detonator_is_used_by_hand(self):
        got = self.link(('Gas Grenade', ''), ('Explosive Shot', 'detonate'), 'detonate')
        self.assertEqual(got['rel'], 'detonates')
        self.assertGreaterEqual(got['rank'], 1)
        self.assertIn('detonate', got['why'])

    # --- öldürme nitelikleri ---
    def test_empowered_kill_needs_an_empowered_attack(self):
        ee = self.step('Explosive Empowerment', 'kill', 'passive')
        self.assertIsNone(self.f.edge(self.step('Earthquake', ''), ee, 'kill', False))                 # sıradan vuruşun öldürmesi
        self.assertIsNotNone(self.f.edge(self.step('Earthquake', 'empowered'), ee, 'kill', False))     # güçlendirilmiş vuruşun öldürmesi
        for st in self.f.by_sid[self.sid('Blood Boil')]:
            self.assertFalse({'kill', 'killing_blow', 'enemy_dies'} & set(st.outs))
        rows = self.rows(to=[ee.sid])
        self.assertTrue(rows)
        for x in rows:
            i = next(n for n, st in enumerate(x['steps']) if st.sid == ee.sid)
            self.assertEqual((x['events'][i - 1], x['steps'][i - 1].into), ('kill', 'empowered'))
            self.assertNotEqual(x['trust'], 'verified')

    def test_special_kill_satisfies_general_not_the_other_way(self):
        general = next(st for st in self.f.by_in['kill'] if self.f.sources[st.sid]['kind'] == 'unique' and not (st.fact.get('act') or {}).get('ways') and self.f.edge(self.step('Earthquake', ''), st, 'kill', False))
        self.assertIsNotNone(general)
        ee = self.step('Explosive Empowerment', 'kill', 'passive')
        self.assertIsNone(self.f.edge(self.step('Fireball', ''), ee, 'kill', False))                   # Spell öldürmesi, Attack öldürmesi değildir

    def test_minion_kill_is_not_yours(self):
        for st in self.f.steps:
            s = self.f.sources[st.sid]
            if s['kind'] == 'skill' and s['type'] == 'Minion':
                self.assertFalse({k for k in ('kill', 'killing_blow') if st.outs.get(k, {}).get('deed')}, s['name'])

    # --- otomasyon ---
    def test_walking_is_automatic(self):
        rows = self.rows(style='walk')
        self.assertGreater(len(rows), 5)
        for x in rows:
            self.assertIn(x['level'], ('full', 'prep'))
            self.assertFalse(x['press'])
        half = self.rows(style='walk', semi=True)
        self.assertTrue(any(x['level'] == 'semi' for x in half))
        self.assertFalse(any(x['level'] == 'manual' for x in half))

    def test_manual_skill_at_the_end_is_not_automatic(self):
        x = next(x for style in ('freeze', 'charges', 'cooldown') for x in self.rows(style=style) if x['level'] == 'manual')
        self.assertTrue(x['press'])
        snap = next(x for x in self.rows(to=[self.sid('Snap')]) if x['steps'][-1].sid != self.sid('Snap'))
        self.assertIn(self.sid('Snap'), snap['press'])

    def test_buff_you_cast_is_a_button(self):
        for name in ('Barrage', 'Unleash', 'Blood Rage', 'Pain Offering'):
            self.assertTrue(self.f.manual(self.f.sources[self.sid(name)]), name)
        for name in ('Mana Battery', 'Herald of Ice', 'Cast on Critical'):
            self.assertFalse(self.f.manual(self.f.sources[self.sid(name)]), name)

    def test_jobs_are_separated(self):
        x = next(x for x in self.rows(style='cascade') if FIRED in x['events'] and x['press'])
        d = self.combo(x)
        jobs = {s['job'] for s in d['steps']}
        self.assertTrue(len(jobs) > 1)
        for s, row in zip(x['steps'], d['steps']):
            if self.f.sources[s.sid]['kind'] == 'unique':
                self.assertNotEqual(row['job'], book.JOBS['auto'][0])
        self.assertFalse(set(d['worn']) & set(d['auto']))

    # --- bütçeler ---
    def test_spirit_counts_what_is_reserved(self):
        costly = sorted((i for i, s in self.f.sources.items() if (s.get('spirit') or 0) == 30 and s['kind'] == 'skill'))
        me = self.f.person({'spirit': 100, 'held': costly[:2]}, costly[:2])
        got = proof.spirit(self.f, costly[2:3], me)
        self.assertEqual((got['total'], got['held'], got['free'], got['need'], got['short']), (100, 60, 40, 30, 0))
        self.assertEqual(proof.spirit(self.f, costly[2:4], me)['short'], 20)
        self.assertEqual(proof.spirit(self.f, costly[:1], me)['need'], 0)                             # build'dekini iki kez saymaz
        self.assertIsNone(proof.spirit(self.f, costly[2:3], self.f.person({}, ()))['free'])

    def test_passive_route_against_points(self):
        far = self.f.bench.distance('Ranger', [])
        node = next(s for s in self.f.sources.values() if s['kind'] == 'passive' and far.get(s.get('node')) == 27)
        def state(**me):
            return proof.passives(self.f, [node['id']], self.f.person({'cls': 'Ranger', **me}, ()))[0]
        got = state(points=15)
        self.assertEqual((got['cost'], got['free'], got['short'], got['state']), (27, 15, 12, 'more'))
        self.assertEqual([state(points=27)['state'], state()['state'], state(points=15, level=100)['state'], state(points=15, nodes=[node['node']])['state']], ['reach', 'open', 'respec', 'taken'])
        self.assertEqual(proof.passives(self.f, [node['id']], self.f.person({}, ()))[0]['state'], 'unknown')

    def test_shared_route_is_paid_once(self):
        far = self.f.bench.distance('Ranger', [])
        two = [s for s in self.f.sources.values() if s['kind'] == 'passive' and 12 <= far.get(s.get('node'), 0) <= 20][:2]
        cost = proof.passives(self.f, [s['id'] for s in two], self.f.person({'cls': 'Ranger', 'points': 100}, ()))[0]['cost']
        self.assertLessEqual(cost, sum(far[s['node']] for s in two))
        self.assertGreaterEqual(cost, max(far[s['node']] for s in two))

    def test_ascendancy_points_are_separate(self):
        node = next(s for s in self.f.sources.values() if s['kind'] == 'ascendancy' and self.f.nodes.get(s.get('node'), {}).get('t') == 'notable' and s.get('asc'))
        cls = node['asc'].rstrip('0123456789')
        got = proof.passives(self.f, [node['id']], self.f.person({'cls': cls, 'asc': node['asc'], 'points': 0}, ()))[0]
        self.assertEqual((got['asc'], got['state']), (True, 'asc'))
        self.assertGreater(got['cost'], 0)

    # --- Energy ---
    def test_energy_and_freeze_stay_conditions(self):
        path = ((self.step('Ice Shot', ''), 'freeze'), (self.step('Cast on Elemental Ailment', 'freeze'), FIRED), (self.step('Tornado', FIRED), ''))
        x = self.f.build(path, self.f.query({}))
        self.assertEqual(x['trust'], 'conditional')
        d = self.combo(x)
        row = d['energy'][0]
        self.assertEqual((row['need'], [r['gain'] for r in row['rows']], row['cap']), (75.0, [10.0, 20.0, 50.0, 200.0], 1))
        self.assertTrue(any('her' in s.lower() and 'değil' in s for s in row['say']))
        self.assertTrue(d['links'][0]['notes'])
        self.assertTrue(all(r['ok'] != 'yes' for r in d['bossRows'] if r['code'] in ('state', 'energy')))

    def test_monster_power_is_the_glossary(self):
        text = next(t for n, t in self.f.terms.items() if n == 'Monster Power')
        for n in ('1', '2', '5', '20'):
            self.assertIn(n, text)
        self.assertEqual(sorted(proof.POWER.values()), [1, 2, 5, 20])

    # --- etkiler ---
    def test_tornado_is_not_a_defence(self):
        st = self.step('Tornado', '')
        self.assertFalse({'guard', 'bolt'} & set(st.pays))
        facets = {f['key']: f['list'] for f in proof.facets(self.f, st, 'en')}
        self.assertEqual(facets['base'], ['Physical'])
        self.assertNotIn('defence', facets)

    def test_lightning_effect_is_lightning(self):
        for st in self.f.steps:
            s = self.f.sources[st.sid]
            if 'bolt' in st.pays and s['kind'] == 'skill':
                self.assertRegex(' '.join(s['text']), r'(?i)lightning|electricity', s['name'])
        for name in ('Glacial Bolt', 'Permafrost Bolts', 'Explosive Shot'):
            self.assertNotIn('bolt', {p for st in self.f.by_sid[self.sid(name)] for p in st.pays})

    # --- zincirin bütünü ---
    def test_wrong_weapon_breaks_the_chain(self):
        bow, mace = self.sid('Ice Shot'), self.sid('Earthquake')
        self.assertFalse(self.pair(bow, mace) and proof.whole(self.f, {'ids': [bow, mace], 'steps': [], 'links': []})[0] != 'weapon')

    def test_swap_is_checked_as_a_whole(self):
        seen = 0
        for x in self.rows(style='cascade')[:4]:
            for i in range(len(x['steps'])):
                for _, y in self.f.swaps(x, i, self.f.query({})):
                    seen += 1
                    self.assertFalse(y.get('bad'))
                    self.assertLessEqual(y['keys'], x['keys'])
                    self.assertLessEqual(list(book.LEVEL).index(y['level']), list(book.LEVEL).index(x['level']))
                    self.assertFalse(y['trust'] == 'missing' and x['trust'] != 'missing')
        self.assertGreater(seen, 3)

    def test_trust_is_the_weakest_link(self):
        for style in ('auto', 'loop', 'clear'):
            for x in self.rows(style=style):
                if x['trust'] != 'missing' and x['links']:
                    self.assertGreaterEqual(book.ORDER.index(x['trust']), max(l['rank'] for l in x['links']))

    def test_who_it_works_on(self):
        """\"Rare and Unique enemies' yazan halka Normal düşmanda, "non-Unique" yazan parça boss'ta çalışır görünmez."""
        seen = set()
        for raw in ({'style': 'walk'}, {'style': 'auto'}, {'from': [self.sid('Blood Boil')]}):
            for x in self.rows(**raw):
                if x['only']:
                    seen.add(x['only'])
                    level = {r['key']: r['level'] for r in self.f.scenes(x, 'tr')}
                    self.assertEqual(level['normal' if x['only'] == 'strong' else 'alone'], 'no')
        self.assertEqual(seen, {'strong', 'weak'})

    def test_link_needs_the_exact_thing(self):
        """Zemin durum değildir, hasar vermeyen skill \"damaging Skill\" değildir, Human form'a dönmek ayrıca senin işindir."""
        self.assertIsNone(self.link(('Frost Bomb', ''), ("Berek's Pass", 'chill', 'unique'), 'chill'))
        self.assertIsNone(self.link(('Blood Rage', 'rage'), ('Ruzhan, the Blazing Sword', 'use_skill'), 'use_skill'))
        self.assertIsNotNone(self.link(('Snap', 'freeze'), ('Ruzhan, the Blazing Sword', 'use_skill'), 'use_skill'))
        self.assertEqual(self.link(('Frost Wall', ''), ('Splintering Ice', 'ice_crystal', 'support'), 'ice_crystal')['rank'], 1)      # Crystal'ın Life kaybetmesi gerekir
        self.assertEqual(self.link(('Furious Slam', ''), ('Surging Beast', 'shapeshift', 'passive'), 'shapeshift')['rank'], 1)
        self.assertGreaterEqual(self.link(("Bloodhound's Mark", ''), ('Tidebreaker', 'stun', 'unique'), 'stun')['rank'], 1)

    def test_state_does_not_replace_the_kill(self):
        """Herald of Ice donmuş düşmanla değil, onu Attack Hit ile öldürmenle patlar."""
        ice = self.sid('Herald of Ice')
        self.assertNotIn('freeze', {st.into for st in self.f.by_sid[ice]})
        rows = self.rows(to=[ice])
        for x in rows:
            i = next(n for n, st in enumerate(x['steps']) if st.sid == ice)
            if i:
                self.assertEqual(x['events'][i - 1], 'shatter')
                self.assertIn('Attack', (self.f.sources[x['steps'][i - 1].gem]['tags'], self.f.sources[x['steps'][i - 1].gem]['type']).__str__())
                self.assertEqual(x['boss'], 'no')

    def test_conditional_is_never_certain(self):
        """Koşula bağlı (Pinned iken, son 2 saniyede ...) bir halka doğrulanmış sayılmaz."""
        seen = 0
        for style in ('auto', 'chain', 'defence', 'revenge', 'crit'):
            for x in self.rows(style=style):
                for link in x['links']:
                    if link['when']:
                        seen += 1
                        self.assertGreaterEqual(link['rank'], 1)
        self.assertGreater(seen, 0)

    # --- kanıt ---
    def test_every_link_is_explained(self):
        for style in ('auto', 'walk', 'charges'):
            for x in self.rows(style=style)[:8]:
                for link in self.combo(x)['links']:
                    self.assertEqual([r['key'] for r in link['proof'] if r['key'] != 'odds'], [k for k in book.PROOF if k != 'odds'])      # hesap yalnız şans yazan halkada
                    self.assertTrue(all(r['say'] for r in link['proof']))
                    c = link['contract']
                    self.assertEqual({'eventType', 'eventSource', 'eventActor', 'eventTarget', 'eventQualifier', 'producer', 'consumer', 'requiredConditions', 'excludedConditions', 'resultingEffect', 'activationMode', 'causalityDirection', 'evidence', 'validationStatus'} - set(c), set())
                    self.assertTrue(c['evidence'][1], c)

    def test_diag_gives_real_examples(self):
        self.rows(style='walk')
        self.rows(**{'from': [self.sid('Snap')]})
        rows = self.ask('diag')['cut']
        self.assertTrue(any(r['example'] and r['example']['from'] for r in rows))
        self.assertIn('tag', {r['code'] for r in rows})
        self.assertIn('automation', {r['code'] for r in rows})

    # --- aktarma ---
    def test_broken_link_is_not_transferred(self):
        path = ((self.step('Earthquake', ''), 'kill'), (self.step('Explosive Empowerment', 'kill', 'passive'), ''))
        got = self.ask('transfer', id=self.f.code(path))
        self.assertTrue(got.get('blocked'))
        self.assertNotIn('skills', got)

    def test_transfer_warns_and_keeps_the_weapon(self):
        x = next(x for style in ('loop', 'crit', 'clear') for x in self.rows(style=style) if x['trust'] == 'experimental' and self.f.arms(x['ids']))
        got = self.ask('transfer', id=self.f.code(x['path']))
        self.assertTrue(got['risk'])
        self.assertTrue(got['goal']['weapon'])

    def test_transfer_sends_ascendancy_nodes_as_goals(self):
        x = next(x for style in ('auto', 'walk', 'chain', 'revenge') for x in self.rows(style=style) if any(self.f.sources[i]['kind'] == 'ascendancy' for i in x['ids']))
        got = self.ask('transfer', id=self.f.code(x['path']))
        names = [self.f.sources[i]['name'] for i in x['ids'] if self.f.sources[i]['kind'] == 'ascendancy']
        self.assertTrue(set(names) & set(got['goal']['nodes']) or got['char'].get('asc'), names)

    def test_asking_changes_nothing(self):
        """İstek (build) hiçbir işlemde değişmez: vazgeçince elde ne varsa odur."""
        x = self.rows(style='cascade')[0]
        raw = {'op': 'transfer', 'lang': 'tr', 'id': self.f.code(x['path']), 'own': [], 'me': {'cls': 'Ranger', 'nodes': [], 'spirit': 100, 'held': []}}
        before = json.dumps(raw, sort_keys=True)
        self.f.handle(raw, self.server.EXPLORER, self.server.fold)
        self.assertEqual(json.dumps(raw, sort_keys=True), before)

    # --- kaynak üretimi, koşul, elle kullanım ve tetikleme ayrı şeylerdir ---
    def bypass(self):
        """Kaynak -> şansla Charge -> cooldown atlatma; son skill güçlendirendir."""
        rage = next(st for st in self.f.by_sid[self.sid('Fellflight', 'unique')] if 'rage' in st.outs)
        return ((rage, 'rage'), (self.step('Blood Rage', 'rage'), 'frenzy'), (self.step('Ice-Tipped Arrows', 'frenzy'), ''))

    def test_resource_does_not_use_the_skill(self):
        got = self.ask('combo', id=self.f.code(self.bypass()))
        self.assertEqual(got['press'], ['Blood Rage', 'Ice-Tipped Arrows'])
        self.assertEqual([s.get('press') for s in got['steps']], [None, 2, 3])                         # Sprint 1. tuştur
        self.assertTrue(got['startPress'])
        self.assertNotIn('Tetikleyen', [s['role'] for s in got['steps']])
        self.assertEqual((got['auto'], got['level']), ([], 'manual'))
        self.assertEqual([k['contract']['nature'] for k in got['links']], ['resource', 'bypass'])
        for k in got['links']:
            self.assertFalse(k['contract']['starts'])
            self.assertEqual(k['contract']['activationMode'], 'manual')

    def test_full_resource_never_starts_a_pressed_skill(self):
        """Genel kural: kaynak dolması ya da harcanması hiçbir zincirde tetikleme sayılmaz, basılan skill hep basılan listesindedir."""
        seen = 0
        for style in ('charges', 'cooldown', 'walk', 'auto', 'one'):
            for x in self.rows(style=style, semi=True):
                for i, st in enumerate(x['steps'][1:]):
                    nature = proof.contract(self.f, x, i)['nature']
                    if x['links'][i]['event'] in rule.STORES:
                        seen += 1
                        self.assertNotEqual(nature, 'trigger') if x['links'][i]['rel'] in ('consumes', 'requires') else None
                    if self.f.manual(self.f.sources[st.sid]) and st.into != 'fired':
                        self.assertIn(st.sid, x['press'])
                        self.assertNotEqual(nature, 'trigger')
        self.assertGreater(seen, 20)

    def test_hand_played_chain_is_not_walking(self):
        ids = [st.sid for st, _ in self.bypass()]
        for semi in (False, True):
            for more in ({}, {'from': ids[:1]}, {'from': ids[:1], 'to': ids[2:]}):
                for x in self.rows(style='walk', semi=semi, **more):
                    self.assertNotIn(ids[2], x['ids'])
                    self.assertNotEqual(x['level'], 'manual')
        self.assertFalse(self.f.behaves(self.f.build(self.bypass(), self.f.query({})), book.STYLES['walk'][2], self.f.query({'semi': True})))

    def test_it_is_a_charge_engine_and_a_bypass(self):
        fell, blood, arrows = (st.sid for st, _ in self.bypass())
        for style in ('charges', 'cooldown'):
            self.assertTrue(self.f.behaves(self.f.build(self.bypass(), self.f.query({})), book.STYLES[style][2], self.f.query({})), style)
            self.assertTrue(any({fell, blood, arrows} <= set(x['ids']) for x in self.rows(style=style, **{'from': [fell], 'to': [arrows]})), style)
        self.assertTrue(any({fell, blood, arrows} <= set(x['ids']) for x in self.rows(style='cooldown', **{'from': [fell]})))

    def test_chance_per_amount_is_worked_out(self):
        got = self.ask('combo', id=self.f.code(self.bypass()))
        self.assertNotEqual(got['links'][1]['trust'], 'verified')
        calc = ' '.join(got['steps'][1]['calc'])
        for part in ('%5', '20 Rage', '30 Rage', '%150', '10 saniye', 'bilinmiyor'):
            self.assertIn(part, calc)
        self.assertRegex(self.f.terms['Rage'], book.TOP % 'Rage')                                      # üst sınır oyun sözlüğünden
        self.assertIsNone(self.step('Snipe', '').outs.get('frenzy', {}).get('odds'))

    def test_every_stated_chance_reaches_the_link(self):
        for st in self.f.steps:
            for e, f in st.outs.items():
                if f.get('odds'):
                    for to in self.f.by_in.get(e, ())[:12]:
                        got = self.f.edge(st, to, e, False)
                        self.assertTrue(not got or got['rank'] >= 1 and 'chance' in got['why'])

    def test_empowering_skill_needs_the_attack(self):
        path = self.bypass()
        x = self.f.build(path, self.f.query({}))
        self.assertEqual((x['trust'], [n[1] for n in x['needs']]), ('missing', [['empowered_use']]))
        fill = self.ask('fill', id=self.f.code(path), events=['empowered_use'], own=[self.sid('Snipe')])['list']
        self.assertTrue(fill[0]['mine'])                                                               # build'dekiler önce
        names = [o['card']['name'] for o in fill]
        self.assertIn('Snipe', names)
        self.assertNotIn('Earthquake', names)
        done = self.ask('combo', id=next(o['id'] for o in fill if o['card']['name'] == 'Snipe'))
        self.assertEqual((done['needs'], done['trust'], done['press'][-1]), ([], 'conditional', 'Snipe'))
        self.assertEqual(done['links'][-1]['contract']['nature'], 'empower')

    def test_empowering_skill_makes_no_hit_itself(self):
        for st in self.f.steps:
            if st.lent:
                self.assertFalse(st.hurts)
                self.assertFalse({'hit', 'crit', 'kill', 'killing_blow', 'explosion', 'fire_projectile'} & set(st.outs), st.sid)

    def test_build_is_asked_before_new_items(self):
        fell, blood, arrows = (st.sid for st, _ in self.bypass())
        frenzy = self.sid('Combat Frenzy')
        got = self.ask('combo', id=self.f.code(self.bypass()), own=[frenzy, arrows], me={'cls': 'Ranger', 'nodes': []})
        self.assertEqual([(h['event'], [b['card']['id'] for b in h['by']], h['fresh']) for h in got['have']], [('Frenzy Charge', [frenzy], ['Fellflight', 'Blood Rage'])])
        self.assertIn('Freeze', got['have'][0]['by'][0]['line'][0])                                     # kendi koşuluyla yazılır
        self.assertEqual(self.ask('combo', id=self.f.code(self.bypass()))['have'], [])
        q = self.f.query({'from': [fell], 'to': [arrows]})
        plain, held = ({x['key']: x['total'] for x in [{'key': self.f.key(x['path']), 'total': x['total']} for x in self.f.discover(k)['rows']]} for k in (q, {**q, 'own': {frenzy}}))
        key = self.f.key(self.bypass())
        self.assertLess(held[key], plain[key])


if __name__ == '__main__':
    unittest.main()
