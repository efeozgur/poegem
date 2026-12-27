"""Pasif ağaç önizlemesinin sunucu yarısı (Scaling.nodes, op: damagenodes): sayı Hasar Danışmanı'nın denemesiyle aynı, build'e dokunulmaz, koşullu ve ilgisiz satır kesin hasar sayılmaz."""
import copy
import unittest

from tests.test_gate import build, s

BASE = build('Ice Shot', main={'base': 'Crude Bow'}, char={'cls': 'Ranger', 'level': 70})
NODES = s.BENCH.d.tree['nodes']


def with_line(text, count=1):
    """Tek satırı bu olan, Ascendancy'ye bağlı olmayan pasifler (yanında başka hasar satırı yok)."""
    out = [i for i, n in NODES.items() if not n.get('a') and len(n.get('s') or []) == 1 and n['s'][0].endswith(text)]
    assert len(out) >= count, text
    return out[:count]


def ask(before, after, **more):
    return s.DAMAGE.nodes({'lang': 'tr', 'before': {**BASE, 'nodes': before}, 'after': {**BASE, 'nodes': after}, **more})


class Preview(unittest.TestCase):
    def test_same_number_as_the_damage_advisor(self):
        ids = with_line('increased Projectile Damage', 3)
        got = ask([], ids)
        tried = s.DAMAGE.trial({'lang': 'tr', 'before': {**BASE, 'nodes': []}, 'after': {**BASE, 'nodes': ids}})
        main = next(p for p in tried['parts'] if p['name'] == got['part'])
        self.assertGreater(got['ratio'], 0)
        self.assertEqual((got['ratio'], got['before'], got['after']), (main['ratio'], main['before'], main['after']))

    def test_the_build_is_not_touched(self):
        body = {'lang': 'tr', 'before': {**BASE, 'nodes': []}, 'after': {**BASE, 'nodes': with_line('increased Projectile Damage')}, 'deep': True}
        copied = copy.deepcopy(body)
        s.DAMAGE.nodes(body)
        self.assertEqual(body, copied)

    def test_removing_is_the_other_side(self):
        ids = with_line('increased Projectile Damage', 2)
        got = ask(ids, [])
        self.assertLess(got['ratio'], 0)
        self.assertEqual({x['sign'] for x in got['lines']}, {'-'})

    def test_unrelated_damage_is_told_apart_and_changes_nothing(self):
        got = ask([], with_line('increased Spell Damage'))
        row = next(x for x in got['lines'] if 'increased Spell Damage' in x['line'])
        self.assertEqual((row['kind'], row['state'], got['ratio']), ('damage', 'no', 0.0))

    def test_a_condition_is_never_certain_damage(self):
        got = ask([], with_line('increased Damage with Hits against Enemies affected by Ailments'))
        row = next(x for x in got['lines'] if 'affected by Ailments' in x['line'])
        self.assertEqual((row['state'], row['hit'], got['ratio']), ('cond', True, 0.0))

    def test_speed_and_defence_do_not_count_as_a_bigger_hit(self):
        speed = next(x for x in ask([], with_line('increased Attack Speed'))['lines'] if x['line'].endswith('increased Attack Speed'))
        self.assertEqual((speed['state'], speed['hit']), ('yes', False))
        self.assertEqual(next(x for x in ask([], with_line('increased Evasion Rating'))['lines'] if x['line'].endswith('increased Evasion Rating'))['kind'], 'defence')

    def test_no_main_skill_means_no_number(self):
        char = {'cls': 'Ranger'}
        got = s.DAMAGE.nodes({'before': {'char': char, 'nodes': []}, 'after': {'char': char, 'nodes': with_line('increased Projectile Damage')}, 'deep': True})
        self.assertEqual((got['main'], got['ratio']), ('', None))
        self.assertTrue(got['lines'])

    def test_deep_lists_broken_mechanics(self):
        self.assertEqual(set(ask([], with_line('increased Projectile Damage'), deep=True)['chains']), {'gained', 'lost', 'broken'})

    def test_broken_request(self):
        self.assertEqual(s.DAMAGE.nodes({})['lines'], [])
        self.assertEqual(ask([], ['yok', '999999999'])['lines'], [])


if __name__ == '__main__':
    unittest.main()
