"""DPS motoru: Path of Building'i ekransız çalıştıran ayrı, uzun ömürlü süreç.

Sitenin sunucusu (server.py) saf standart kütüphane kalır; `lupa` yalnız burada gerekir. Motor yerel bir soketten
(Linux: unix soketi, Windows: 127.0.0.1:8766; POEGEMS_DPS ile değişir) bir satır JSON alır, bir satır JSON döner.
İstekler sırayla işlenir. Girdi oyuncunun Path of Building XML'idir; server.py onu önce pobclean.py ile temizler.

Hazırlık: python -I tools/build_pob.py   ve   python -m pip install --target data/pob/lib lupa==2.8
Çalıştır: python -I tools/dps_engine.py
"""
import json
import os
import socketserver
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
POB = DATA / 'pob'
ADDRESS = os.environ.get('POEGEMS_DPS') or '127.0.0.1:8766'
RECYCLE = int(os.environ.get('POEGEMS_DPS_RECYCLE') or 0)    # bu kadar hesaptan sonra süreç kapanır (servis yeniden açar, bellek sıfırlanır)
MAX_REQUEST = 256 * 1024          # içe aktarılan karakterin XML'i (server.py pobclean ile temizler)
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
  load = function(xml)
    loadBuildFromXML(xml, "poegems")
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
    return o.CombinedDPS or 0, main and main.skillData.showAverage and true or false,
      minion and (minion.CombinedDPS or minion.TotalDPS) or -1, main and main.disableReason or "",
      o.Life or 0, o.EnergyShield or 0, o.Speed or 0, o.CritChance or 0
  end,
  -- Son hesaplanan grubun karakter değerleri; sıra STATS ile aynıdır.
  stats = function()
    local o = build.calcsTab.mainOutput
    return o.Str or 0, o.Dex or 0, o.Int or 0, ((o.EffectiveMovementSpeedMod or 1) - 1) * 100,
      o.Life or 0, o.EnergyShield or 0, o.Ward or 0, o.Mana or 0, o.Spirit or 0, o.Armour or 0, o.Evasion or 0,
      o.EffectiveBlockChance or o.BlockChance or 0, o.FireResist or 0, o.ColdResist or 0, o.LightningResist or 0, o.ChaosResist or 0, o.TotalEHP or 0,
      o.PhysicalMaximumHitTaken or 0, o.FireMaximumHitTaken or 0, o.ColdMaximumHitTaken or 0, o.LightningMaximumHitTaken or 0, o.ChaosMaximumHitTaken or 0
  end,
}
'''


STATS = ('str', 'dex', 'int', 'move', 'life', 'es', 'ward', 'mana', 'spirit', 'armour', 'evasion',
         'block', 'fire', 'cold', 'lightning', 'chaos', 'ehp', 'hitPhysical', 'hitFire', 'hitCold', 'hitLightning', 'hitChaos')


def number(value):
    """PoB sonsuz ya da tanımsız değer verebilir (ör. hasar alınmayan tür): JSON'a yazılamaz, None olur."""
    return round(value) if value == value and abs(value) != float('inf') else None


class BadRequest(ValueError):
    pass


class Engine:
    def __init__(self):
        lib = POB / 'lib'
        if lib.is_dir():
            sys.path.append(str(lib))
        from lupa import luajit21

        os.chdir(POB / 'src')                                   # PoB dosyalarını göreli yoldan okur
        lua = luajit21.LuaRuntime(unpack_returned_tuples=True)
        lua.execute(PRELUDE)
        lua.execute('dofile("HeadlessWrapper.lua")')
        self.lua = lua.execute(HELPERS)

    def run(self, req):
        """Oyuncunun kendi build'i: XML server.py'de temizlenmiştir (pobclean.py), her grup kendi adıyla hesaplanır."""
        started = time.perf_counter()
        xml, groups = req['xml'], req['groups']
        if not isinstance(xml, str) or not 1 <= len(groups) <= 20:
            raise BadRequest('xml')
        self.lua['load'](xml)
        skills, life, shield, stats = [], 0, 0, None
        for group in groups:
            dps, average, minion, why, life, shield, speed, crit = self.lua['calc'](int(group['index']))
            skills.append({'name': str(group['name']), 'main': bool(group['main']), 'dps': round(dps), 'average': bool(average),
                           'minion': round(minion) if minion >= 0 else None, 'why': why,
                           'speed': round(speed, 2), 'crit': round(crit, 1)})
            # Karakter değerleri ana skill seçiliyken okunur; ana skill yoksa ilk grupta.
            if stats is None or group['main']:
                stats = dict(zip(STATS, map(number, self.lua['stats']())))
        return {'skills': skills, 'life': round(life), 'energyShield': round(shield), 'stats': stats,
                'seconds': round(time.perf_counter() - started, 2)}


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
