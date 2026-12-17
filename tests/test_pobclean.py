"""python -m unittest tests/test_pobclean.py"""
import base64
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pobclean  # noqa: E402


def code(xml):
    return base64.urlsafe_b64encode(zlib.compress(xml.encode('utf-8'))).decode()


GOOD = ('<PathOfBuilding2><Build className="Ranger" level="97" mainSocketGroup="2" viewMode="TREE"><PlayerStat stat="X" value="1"/></Build>'
        '<Import importLink="secret-account"/><Notes>private</Notes>'
        '<Skills activeSkillSet="1"><SkillSet id="1">'
        '<Skill enabled="true" source="x"><Gem nameSpec="Granted"/></Skill>'
        '<Skill enabled="true"><Gem nameSpec="Lightning Arrow"/></Skill>'
        '<Skill enabled="false"><Gem nameSpec="Off"/></Skill></SkillSet></Skills>'
        '<Tree><Spec nodes="1,2"><URL>http://x</URL></Spec></Tree>'
        '<Config><ConfigSet id="1"><Input name="conditionMoving" boolean="true"/><Input name="customMods" string="x"/></ConfigSet></Config>'
        '</PathOfBuilding2>')


class CleanTest(unittest.TestCase):
    def test_keeps_only_what_the_engine_needs(self):
        xml, groups = pobclean.clean(code(GOOD))
        for gone in ('secret-account', 'private', 'PlayerStat', 'http://x', 'customMods', 'viewMode'):
            self.assertNotIn(gone, xml)
        self.assertIn('conditionMoving', xml)
        self.assertEqual(groups, [{'index': 2, 'name': 'Lightning Arrow', 'main': True}])

    def test_rejects_bad_input(self):
        bomb = code('<PathOfBuilding2>' + ' ' * (pobclean.MAX_XML + 10) + '</PathOfBuilding2>')
        for bad in ('', 'abc!', code('<PathOfBuilding/>'), code('<!DOCTYPE x [<!ENTITY a "b">]><PathOfBuilding2/>'), bomb, None):
            with self.assertRaises(ValueError):
                pobclean.clean(bad)


if __name__ == '__main__':
    unittest.main()
