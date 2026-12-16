"""DPS motoru: Path of Building'i ekransız çalıştıran ayrı, uzun ömürlü süreç.

Sitenin sunucusu (server.py) saf standart kütüphane kalır; `lupa` yalnız burada gerekir. Motor yerel bir soketten
(Linux: unix soketi, Windows: 127.0.0.1:8766; POEGEMS_DPS ile değişir) bir satır JSON alır, bir satır JSON döner.
İstekler sırayla işlenir. Girdi yalnız KİMLİKLERDİR (sınıf, node, gem, items.json mod grubu + kademe seviyesi);
PoB'a giden bütün metni motor kendi verisinden kurar, istemcinin yazdığı serbest metin PoB'a girmez.

Hazırlık: python -I tools/build_pob.py   ve   python -m pip install --target data/pob/lib lupa==2.8
Çalıştır: python -I tools/dps_engine.py
"""
import json
import os
import re
import socketserver
import sys
import time
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
POB = DATA / 'pob'
ADDRESS = os.environ.get('POEGEMS_DPS') or '127.0.0.1:8766'
RECYCLE = int(os.environ.get('POEGEMS_DPS_RECYCLE') or 0)    # bu kadar hesaptan sonra süreç kapanır (servis yeniden açar, bellek sıfırlanır)
MAX_REQUEST = 32 * 1024
SLOTS = ['Weapon 1', 'Weapon 2', 'Helmet', 'Body Armour', 'Gloves', 'Boots', 'Belt', 'Ring 1', 'Ring 2', 'Amulet']
CONDITIONS = {'frozen': 'conditionEnemyFrozen', 'ignited': 'conditionEnemyIgnited', 'shocked': 'conditionEnemyShocked'}

# items.json slotu -> PoB taban eşyasının "type" alanı. Zırhta ayrıca tür etiketi (str/dex/int_armour) aranır.
TYPES = {'helmet': 'Helmet', 'body': 'Body Armour', 'gloves': 'Gloves', 'boots': 'Boots', 'belt': 'Belt', 'ring': 'Ring', 'amulet': 'Amulet',
         'o_focus': 'Focus', 'o_shield': 'Shield', 'o_quiver': 'Quiver', 'w_bow': 'Bow', 'w_crossbow': 'Crossbow', 'w_wand': 'Wand', 'w_sceptre': 'Sceptre',
         'w_staff': 'Staff', 'w_warstaff': 'Staff', 'w_spear': 'Spear', 'w_sword1': 'One Hand Sword', 'w_sword2': 'Two Hand Sword', 'w_axe1': 'One Hand Axe',
         'w_axe2': 'Two Hand Axe', 'w_mace1': 'One Hand Mace', 'w_mace2': 'Two Hand Mace', 'w_dagger': 'Dagger', 'w_claw': 'Claw', 'w_flail': 'Flail',
         'w_talisman': 'Talisman', 'w_trap': 'Trap'}
ARMOUR = {'helmet', 'body', 'gloves', 'boots'}

# lua-utf8 yerine yeterli küçük bir karşılık (arayüz biçimlendirmesinde kullanılır).
PRELUDE = r'''
package.preload['lua-utf8'] = function()
  local u = { reverse = string.reverse, sub = string.sub, len = string.len, gsub = string.gsub, find = string.find, match = string.match }
  u.next = function(s, i, n) local j = (i or 0) + (n or 1); if j < 1 or j > #s then return nil end return j end
  return u
end
package.path = '../runtime/lua/?.lua;../runtime/lua/?/init.lua;' .. package.path
arg = {}
print = function() end
ConPrintf = function() end
'''

HELPERS = r'''
return {
  classes = function()
    newBuild()
    local t, out = build.spec.tree, {}
    for id, index in pairs(t.classIntegerIdMap) do out[#out + 1] = t.classes[index].name .. "=" .. id end
    return table.concat(out, ";")
  end,
  -- Türü (ve varsa zırh etiketi) tutan, gereken seviyesi en yüksek (ama adımı aşmayan) taban. "Staff" türünde quarterstaff'lar Warstaff alt türüdür.
  base = function(kind, warstaff, tag, level)
    local best, bestLevel
    for _, base in pairs(data.itemBases) do
      local tags = base.tags or {}
      local ok = base.type == kind and not base.hidden and not tags.not_for_sale and not tags.demigods
      if kind == "Staff" then ok = ok and (base.subType == "Warstaff") == warstaff end
      if tag ~= "" then ok = ok and tags[tag] end
      local need = base.req and base.req.level or 0
      if ok and need <= level and (not best or need > bestLevel or (need == bestLevel and base.name < best)) then best, bestLevel = base.name, need end
    end
    return best or ""
  end,
  load = function(xml, conditions)
    loadBuildFromXML(xml, "poegems")
    for name in conditions:gmatch("[^,]+") do build.configTab.input[name] = true end
    build.configTab:BuildModList()
  end,
  -- i. skill grubu ana skill yapılıp hesap okunur.
  calc = function(i)
    build.mainSocketGroup = i
    build.buildFlag = true
    runCallback("OnFrame")
    local o, env = build.calcsTab.mainOutput, build.calcsTab.mainEnv
    local main = env.player.mainSkill
    local minion = o.Minion
    local missing = {}
    for _, gem in ipairs(build.skillsTab.socketGroupList[i].gemList) do if not gem.gemData then missing[#missing + 1] = gem.nameSpec or "?" end end
    return o.CombinedDPS or 0, main and main.skillData.showAverage and true or false, o.Speed or 0,
      minion and (minion.CombinedDPS or minion.TotalDPS) or -1, main and main.disableReason or "",
      o.Life or 0, o.EnergyShield or 0, table.concat(missing, ",")
  end,
}
'''


class BadRequest(ValueError):
    pass


def load(name):
    return json.loads((DATA / name).read_text(encoding='utf-8'))


class Engine:
    def __init__(self):
        lib = POB / 'lib'
        if lib.is_dir():
            sys.path.append(str(lib))
        from lupa import luajit21

        gems = load('gems.json')
        gems = gems['gems'] if isinstance(gems, dict) and 'gems' in gems else gems
        self.gems = {g['id']: g for g in (gems.values() if isinstance(gems, dict) else gems)}
        self.items = load('items.json')['slots']
        tree = load('tree.json')
        self.nodes = set(tree['nodes'])
        self.ascendancies = {c['name']: {a['id'] for a in c.get('asc', [])} for c in tree['classes']}
        os.chdir(POB / 'src')                                   # PoB dosyalarını göreli yoldan okur
        lua = luajit21.LuaRuntime(unpack_returned_tuples=True)
        lua.execute(PRELUDE)
        lua.execute('dofile("HeadlessWrapper.lua")')
        self.lua = lua.execute(HELPERS)
        self.class_ids = dict(part.split('=') for part in self.lua['classes']().split(';'))

    # ---- doğrulama ve XML ----
    def gem(self, gem_id, level):
        gem = self.gems.get(gem_id)
        if not gem:
            raise BadRequest('bilinmeyen gem')
        game_id, _, variant = gem_id.partition(':')
        return (f'<Gem nameSpec={quoteattr(gem["name"])} gemId={quoteattr(game_id)} variantId={quoteattr(variant)} '
                f'level="{level}" quality="0" enabled="true"/>')

    def item(self, entry, level, kind):
        slot = entry.get('slot')
        info = self.items.get(slot)
        if not info or slot not in TYPES:
            raise BadRequest('bilinmeyen eşya slotu')
        groups = {g['g']: g for g in info['mods']}
        lines = []
        for mod in entry.get('mods', [])[:6]:
            group = groups.get(mod[0])
            tier = group and next((t for t in group['tiers'] if t['lvl'] == mod[1]), None)
            if not tier:
                raise BadRequest('bilinmeyen eşya modu')
            # orta kalite: her aralığın ortası
            text = re.sub(r'\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)', lambda m: f'{round((float(m[1]) + float(m[2])) / 2, 1):g}', tier['text'])
            lines.extend(text.split('\n'))
        base = self.lua['base'](TYPES[slot], slot == 'w_warstaff', f'{kind}_armour' if slot in ARMOUR else '', level)
        if not base:                    # bu seviyede giyilebilen taban yok
            return None
        return slot, '\n'.join(['Rarity: RARE', 'Exilepedia', base, f'Item Level: {level}', 'Implicits: 0', *lines])

    def build_xml(self, req):
        cls, asc = req.get('cls'), req.get('asc') or ''
        if cls not in self.class_ids or (asc and asc not in self.ascendancies.get(cls, ())):
            raise BadRequest('bilinmeyen sınıf')
        level = max(1, min(100, int(req.get('level', 90))))
        nodes = [str(n) for n in req.get('nodes', [])][:200]
        if any(n not in self.nodes for n in nodes):
            raise BadRequest('bilinmeyen node')
        kind = req.get('kind') if req.get('kind') in ('str', 'dex', 'int') else 'int'
        skills = req.get('skills') or []
        if not 1 <= len(skills) <= 12:
            raise BadRequest('skill sayısı')
        groups = ''
        for skill in skills:
            gem_level = max(1, min(40, int(skill.get('level', 1))))
            gems = self.gem(skill.get('gem'), gem_level) + ''.join(self.gem(s, 1) for s in skill.get('supports', [])[:5])
            groups += f'<Skill enabled="true" mainActiveSkill="1">{gems}</Skill>'
        items, used = [], {'ring': 0}
        for entry in req.get('gear', [])[:12]:
            made = self.item(entry, level, kind)
            if not made:
                continue
            slot, text = made
            if slot == 'ring':
                items += [('Ring 1', text), ('Ring 2', text)]
            else:
                name = {'helmet': 'Helmet', 'body': 'Body Armour', 'gloves': 'Gloves', 'boots': 'Boots', 'belt': 'Belt', 'amulet': 'Amulet'}.get(slot)
                items.append((name or ('Weapon 1' if slot.startswith('w_') else 'Weapon 2'), text))
        items = [(slot, text) for slot, text in items if slot in SLOTS]
        item_xml = ''.join(f'<Item id="{i}">\n{escape(text)}\n</Item>' for i, (_, text) in enumerate(items, 1))
        slot_xml = ''.join(f'<Slot name="{slot}" itemId="{i}"/>' for i, (slot, _) in enumerate(items, 1))
        ascendancy = f' ascendancyInternalId={quoteattr(asc)}' if asc else ''
        return (f'<?xml version="1.0" encoding="UTF-8"?><PathOfBuilding2><Build level="{level}" targetVersion="0_1" className={quoteattr(cls)} mainSocketGroup="1"/>'
                f'<Tree activeSpec="1"><Spec treeVersion="1_0" classInternalId="{self.class_ids[cls]}"{ascendancy} nodes="{",".join(nodes)}"/></Tree>'
                f'<Skills activeSkillSet="1"><SkillSet id="1">{groups}</SkillSet></Skills>'
                f'<Items activeItemSet="1">{item_xml}<ItemSet id="1">{slot_xml}</ItemSet></Items></PathOfBuilding2>'), len(skills)

    def run(self, req):
        started = time.perf_counter()
        xml, count = self.build_xml(req)
        conditions = ','.join(CONDITIONS[c] for c in req.get('conditions', []) if c in CONDITIONS)
        self.lua['load'](xml, conditions)
        skills, life, shield = [], 0, 0
        for i in range(1, count + 1):
            dps, average, speed, minion, why, life, shield, missing = self.lua['calc'](i)
            skills.append({'dps': round(dps), 'average': bool(average), 'speed': round(speed, 2), 'minion': round(minion) if minion >= 0 else None,
                           'why': why, 'missing': missing})
        return {'skills': skills, 'life': round(life), 'energyShield': round(shield), 'seconds': round(time.perf_counter() - started, 2)}


def escape(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def main():
    engine = Engine()
    served = [0]

    class Handler(socketserver.StreamRequestHandler):
        timeout = 5

        def handle(self):
            try:
                line = self.rfile.readline(MAX_REQUEST + 1)
                if len(line) > MAX_REQUEST:
                    raise BadRequest('istek çok büyük')
                req = json.loads(line)
                reply = {'ok': True} if req.get('ping') else {'ok': True, 'result': engine.run(req)}
                served[0] += not req.get('ping')
            except (BadRequest, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
                reply = {'ok': False, 'error': f'geçersiz istek: {error}'}
            except Exception as error:
                print('hesap hatası:', str(error)[:2000], file=sys.stderr, flush=True)
                reply = {'ok': False, 'error': 'hesaplanamadı'}
            self.wfile.write(json.dumps(reply, ensure_ascii=False).encode('utf-8') + b'\n')

    if ':' in ADDRESS:
        host, port = ADDRESS.rsplit(':', 1)
        server = socketserver.TCPServer((host, int(port)), Handler)
    else:
        Path(ADDRESS).unlink(missing_ok=True)
        server = socketserver.UnixStreamServer(ADDRESS, Handler)
        os.chmod(ADDRESS, 0o660)
    print(f'DPS motoru hazır: {ADDRESS}', file=sys.stderr, flush=True)
    while not RECYCLE or served[0] < RECYCLE:
        server.handle_request()


if __name__ == '__main__':
    main()
