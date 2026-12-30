"""Seviyeye göre skill (levelskill.py), gerçek oyun verisiyle.  python -m unittest tests.test_levelskill"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
READY = all((ROOT / 'data' / n).exists() for n in ('gems.json', 'uniques.json', 'catalog.json', 'items.json', 'tree.json'))
if READY:
    import discovery
    import levelskill
    import server


def web(name):
    return (ROOT / 'web' / name).read_text(encoding='utf-8')


@unittest.skipUnless(READY, 'data/ yok')
class Skills(unittest.TestCase):
    GEMS = {} if not READY else {g['name']: i for i, g in server.gems.items() if not g.get('support')}
    SUPPORTS = {} if not READY else {g['name']: i for i, g in server.gems.items() if g.get('support')}

    def ask(self, level, *names, main=None, lang='tr', supports=(), **more):
        skills = [{'gem': self.GEMS[n], 'role': '' if i else 'main', 'supports': [] if i else [self.SUPPORTS[x] for x in supports]} for i, n in enumerate(names)]
        body = {'lang': lang, 'char': {'cls': 'Witch', 'level': 95}, 'nodes': [], 'style': '', 'loadout': {'main': main, 'items': []}, 'skills': skills}
        got = server.bench_body(json.dumps({**body, 'op': 'levelskill', 'level': level, **more}))
        return got, {r['name']: r for r in got['rows']}

    def test_tables_match_the_screen(self):
        for name, mine in (('SKILL_TIER_LEVEL', levelskill.SKILL_AT), ('SUPPORT_TIER_LEVEL', levelskill.SUPPORT_AT)):
            self.assertEqual(tuple(json.loads(re.search(name + r' = (\[[^\]]*\])', web('buildsummary.js')).group(1))), mine)
        for name, theirs in (('ARMS', discovery.WEAPONS), ('OFFS', discovery.OFFHANDS)):
            self.assertEqual(set(re.findall(r"'([^']+)'", re.search(name + r' = \[([^\]]*)\]', web('levelskill.js')).group(1))), set(theirs))

    def test_locked_skill_gets_usable_substitutes(self):
        got, rows = self.ask(20, 'Comet', main={'base': 'Attuned Wand'})
        comet = rows['Comet']
        self.assertEqual((comet['state'], comet['at']), ('later', 42))
        self.assertIn('Ice Nova', [a['name'] for a in comet['alts']])
        self.assertTrue(all('Cold' in server.gems[a['gem']]['tags'] for a in comet['alts']))
        self.assertIn({'kind': 'switch', 'from': comet['alts'][0]['name'], 'name': 'Comet', 'main': True, 'needs': []}, next(s for s in got['steps'] if s['at'] == 42)['do'])
        self.assertEqual(self.ask(42, 'Comet', main={'base': 'Attuned Wand'})[1]['Comet']['state'], 'unknown')

    def test_every_suggestion_can_be_used(self):
        """Hiçbir yedek seviyenin üstünde, başka silah isteyen ya da niteliğin yetmediği bir skill olamaz; support'u da takılır ve açıktır."""
        names = ['Comet', 'Glacial Bolt', 'Forge Hammer', 'Lightning Arrow', 'Elemental Weakness', 'Archmage']
        for level in (1, 12, 30, 60):
            for arm in ('Wand', 'Bow', 'One Hand Mace', 'Crossbow', 'none'):
                got, rows = self.ask(level, *names, main={'base': 'Attuned Wand'}, hold={'main': arm, 'off': 'none'}, stats={'str': 20, 'dex': 20, 'int': 20, 'spirit': 0})
                for r in rows.values():
                    for a in r['alts']:
                        s = server.BENCH.ix.sources['gem:' + a['gem']]
                        self.assertLessEqual(a['at'], level)
                        self.assertFalse([c for c in a['checks'] if c['ok'] is False], a['name'])
                        self.assertEqual(discovery.usable(s['weapon'], '' if arm == 'none' else arm), 'yes', a['name'])
                        self.assertNotIn(a['name'], names)
                        for g in a['supports']:
                            self.assertTrue(g['gem'] in s['supports'] and levelskill.LevelSkill.support_at(server.gems[g['gem']]) <= level)

    def test_unknown_is_not_met(self):
        ask = lambda **k: next(c for c in self.ask(42, 'Comet', main={'base': 'Attuned Wand'}, **k)[1]['Comet']['checks'] if c['key'] == 'int')
        self.assertIsNone(ask()['ok'])
        self.assertIs(ask(stats={'int': 30})['ok'], False)
        self.assertIs(ask(stats={'int': 200})['ok'], True)
        self.assertIsNone(ask(stats={'int': True})['ok'])

    def test_other_weapon(self):
        """Silahı farklıysa skill'in kendisi değil, build'in silahı eksik diye söylenir."""
        xbow = {'name': 'Crossbow', 'type': 'Crossbow'}
        got, rows = self.ask(20, 'Permafrost Bolts', main=xbow, hold={'main': 'Bow'})
        r = rows['Permafrost Bolts']
        self.assertEqual((got['hold']['asked'], r['state'], r['arm']), (True, 'weapon', 'Crossbow'))
        self.assertTrue(r['alts'] and all('Crossbow' not in a['weapon'] for a in r['alts']))
        got, rows = self.ask(20, 'Permafrost Bolts', main=xbow)
        self.assertEqual((got['hold']['asked'], got['hold']['main'], rows['Permafrost Bolts']['state']), (False, 'Crossbow', 'now'))
        self.assertIsNone(next(c for c in self.ask(20, 'Shield Charge', main=xbow, hold={'main': 'One Hand Mace'})[1]['Shield Charge']['checks'] if c['key'] == 'weapon')['ok'])

    def test_no_weapon_known(self):
        ask = lambda **k: self.ask(20, 'Permafrost Bolts', **k)[1]['Permafrost Bolts']['state']
        self.assertEqual((ask(), ask(hold={'main': 'none'})), ('unknown', 'weapon'))
        self.assertTrue(all(not a['weapon'] for a in self.ask(20, 'Glacial Bolt')[1]['Glacial Bolt']['alts']))

    def test_supports_and_steps(self):
        got, rows = self.ask(20, 'Glacial Bolt', main={'name': 'Crossbow', 'type': 'Crossbow'}, supports=['Fortress II', 'Crystalline Shards'])
        sup = {g['name']: g for g in rows['Glacial Bolt']['supports']}
        self.assertEqual((sup['Fortress II']['ok'], sup['Fortress II']['lower']['name'], sup['Crystalline Shards']['ok']), (False, 'Fortress I', True))
        ats = [s['at'] for s in got['steps']]
        self.assertEqual((ats, ats[0]), (sorted(set(ats)), 20))

    def test_english_and_bad_level(self):
        got, _ = self.ask(20, 'Comet', 'Glacial Bolt', main={'base': 'Attuned Wand'}, lang='en')
        self.assertIsNone(re.search('[çğışöüÇĞİŞÖÜ]', json.dumps(got, ensure_ascii=False)))
        for level in (0, 101, '20', None, True):
            with self.assertRaises(ValueError):
                self.ask(level, 'Comet')


if __name__ == '__main__':
    unittest.main()
