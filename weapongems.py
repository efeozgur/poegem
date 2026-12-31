"""Silah DPS Hesaplayıcı'nın "Skill ve support'lar" bölümü (POST /api/bench): `weaponskills` = silahla vuran skill'ler, `weaponsupports` = birinin support'ları,
`weaponhit` = seçilen skill ve support'larla iki silahın hasarı.
Kendi hasar kuralı yoktur: çarpanlar scaling.py / boss.py'den gelir. Silahın sayıları tooltip'in SON değerleridir; tabanın hızı ve kritiği yerine onlar geçer, silahın modları
yeniden uygulanmaz. Sonuç düşmandan ÖNCEKİ hasardır (direnç ve zırh yok); ağaç, öteki eşyalar ve çift silah dahil değildir."""
from bench import nested
from discovery import DAMAGE, WEAPONS, usable

OPS = ('weaponskills', 'weaponsupports', 'weaponhit')
ROOM, PARTS = 5, 4                       # bir skill'in en çok support soketi; gösterilen parça


def number(raw, key, high):
    v = raw.get(key)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= high else 0.0


class WeaponGems:
    def __init__(self, boss, gems, text, damage):
        self.boss, self.gems, self.text, self.d, self.data = boss, gems, text, boss.s.d, damage.get('gems') or {}

    def handle(self, request):
        return {'weaponskills': self.skills, 'weaponsupports': self.supports, 'weaponhit': self.hit}[request['op']](request)

    def need(self, gem):
        """İstediği silah; tuzak atan skill'lerin 'Trap' şartını mekanik dizini ekler (gem verisinde boştur)."""
        return (self.d.ix.sources.get(gem['id']) or self.d.ix.sources.get('gem:' + gem['id']) or gem).get('weapon') or ''

    def arms(self, gem):
        """Skill'in tek başına kabul ettiği silah türleri."""
        return [k for k in WEAPONS if usable(self.need(gem), k) == 'yes']

    def fits(self, gem):
        return bool(gem) and not gem['support'] and gem['type'] == 'Attack' and bool(self.arms(gem)) and self.strikes(gem)

    def strikes(self, gem):
        """Skill'in silahın hasarıyla vuran bir parçası var mı (yalnız güç veren ya da kendi hasarıyla vuran skill listeye girmez)."""
        return any(p.get('hit') and p.get('mult') and 'nonWeaponAttack' not in (p.get('flags') or []) for e in self.data.get(gem['id']) or [] for p in e['sets'])

    def skills(self, request):
        return {'skills': sorted(({'id': g['id'], 'name': g['name'], 'img': g.get('icon'), 'weapon': self.need(g)} for g in self.gems.values() if self.fits(g)), key=lambda x: x['name'])}

    def supports(self, request):
        gem = self.gems.get(request.get('id')) if isinstance(request.get('id'), str) else None
        if not self.fits(gem):
            return None
        en, first = request.get('lang') == 'en', gem.get('recommended') or []
        rows = [{'id': i, 'name': s['name'], 'img': s.get('icon'), 'family': s.get('family') or [i], 'rec': i in first, 'weak': i in (gem.get('warn') or {}), 'text': self.text(s, en)}
                for i in dict.fromkeys([*first, *(gem.get('supports') or [])]) if (s := self.gems.get(i))]
        return {'id': gem['id'], 'max': gem.get('maxLevel') or 20, 'supports': sorted(rows, key=lambda r: (not r['rec'], r['weak'], r['name']))}

    # ---------- hesap ----------
    def hit(self, request):
        gem = self.gems.get(request.get('id')) if isinstance(request.get('id'), str) else None
        if not self.fits(gem):
            return None
        en = request.get('lang') == 'en'
        level = int(max(1, min(40, number(request, 'level', 40) or 1)))
        asked = request.get('supports') if isinstance(request.get('supports'), list) else []
        picked = [i for i in dict.fromkeys(x for x in asked if isinstance(x, str)) if i in (gem.get('supports') or []) and i in self.gems][:ROOM]
        arms = [w if isinstance(w, dict) else {} for w in (request.get('weapons') if isinstance(request.get('weapons'), list) else [])][:2]
        out = [self.one(gem, level, picked, w, en) for w in arms]
        # Her support'un payı: o çıkarılınca ana parça ne kadar değişir (hesaplanabilen ilk silahla).
        at = next((n for n, r in enumerate(out) if r.get('parts') and r['parts'][0]['mean']), None)
        worth = []
        for i in picked:
            less = self.one(gem, level, [x for x in picked if x != i], arms[at], en) if at is not None else {}
            a, b = (out[at]['parts'][0], less['parts'][0]) if less.get('parts') else ({}, {})
            key = 'mean' if a.get('dps') is None else 'dps'
            a, b = a.get(key), b.get(key)
            worth.append({'id': i, 'name': self.gems[i]['name'], 'gain': round(100 * (a / b - 1), 1) if a and b else None})
        return {'name': gem['name'], 'level': level, 'weapons': out, 'worth': worth}

    def one(self, gem, level, picked, w, en):
        t = lambda tr, e: e if en else tr
        damage = w.get('damage') if isinstance(w.get('damage'), dict) else {}
        damage = {k: number(damage, k, 1e6) for k in DAMAGE if number(damage, k, 1e6)}
        if not damage:
            return {'stop': t('Silahın hasarını yaz.', 'Enter the damage of the weapon.')}
        name, base = (str(w.get(k) or '')[:80] for k in ('name', 'base'))
        known = self.d.item({'name': name, 'base': base}) or {}
        kind, base = (known['type'], known['base']) if known.get('type') in WEAPONS else ('', '')
        if kind and usable(self.need(gem), kind) != 'yes':
            return {'stop': t(f'Bu silahla kullanılamaz. İstediği silah: {self.need(gem)}', f'Cannot be used with this weapon. It needs: {self.need(gem)}')}
        kind = kind or self.arms(gem)[0]                      # elle yazılan silahın türü bilinmez: skill'e uyan bir tür sayılır
        bonus = round(100 * (number(w, 'crit_multiplier', 100) - 2), 2)
        lines = [f'{"+" if bonus > 0 else ""}{bonus:g}% to Critical Damage Bonus'] if bonus else ['-']       # boş liste "tabanın kendi satırlarını kullan" demektir; onlar tooltip'in sayısında zaten var
        body = {'lang': 'en' if en else 'tr', 'char': {}, 'nodes': [], 'style': '', 'skills': [{'gem': gem['id'], 'role': 'main', 'level': level, 'supports': picked}],
                'loadout': {'main': {'name': t('Silahın', 'Your weapon'), 'base': base, 'type': kind, 'lines': lines, 'damage': damage}, 'items': []}}
        c, foe = self.boss.look(nested(body), chains=False)
        lead, held = c['lead'], c['load']['main']
        if not lead or not held:
            return {'stop': t('Bu skill bu silahla hesaplanamadı.', 'This skill could not be calculated with this weapon.')}
        real = {**held, 'values': {**held['values'], 'AttackRateBase': number(w, 'aps', 100), 'CritChanceBase': number(w, 'crit', 100)}}         # tooltip'in son hızı ve kritiği
        rows = sorted((x for x in c['comps'] if x['kind'] != 'ailment' and x['hit'] and x['base']['source'] == 'weapon'), key=lambda x: (x is not lead, bool(x['_support'])))
        if not rows or rows[0]['_weapon'] is None:
            return {'stop': t('Bu skill\'in hasarı silahından gelmiyor ya da verimizde sayısı yok.', 'The damage of this skill does not come from your weapon, or our data has no number for it.')}
        parts = []
        for comp in rows[:PARTS]:
            comp['_weapon'] = real
            p = self.boss.power(comp, c, foe)
            calc, rate, second, crit = p['calc'], p['pace']['rate'], p['hits']['second'], p['calc'].get('crit')
            more = 1 + crit['chance'] / 100 * crit['bonus'] / 100 if crit else 1
            parts.append({'name': self.boss.s.title(comp), 'hit': p['mean'] and round(p['mean'] / more, 2), 'more': round(more, 4), 'mean': p['mean'] and round(p['mean'], 2), 'types': calc.get('types') or {}, 'rate': rate and round(rate, 4),
                          'dps': round(p['mean'] * rate, 2) if p['mean'] and rate and not second else None, 'second': second, 'cooldown': p['pace']['cap'] == 'cooldown', 'steps': [*(calc.get('steps') or []), *p['pace']['steps']], 'missing': list(dict.fromkeys(p['missing'])),
                          'cond': list(dict.fromkeys(self.boss.say(x['line'], c) for x in self.boss.s.judged(comp, c) if x['state'] in ('cond', 'wait') and x['layer'] in ('increased', 'more', 'extra', 'added', 'crit_chance', 'crit_bonus', 'speed')))[:6]})
        cost = self.boss.s.price(lead['_pick'], c)
        return {'parts': parts, 'cost': cost if cost and cost.get('value') else None}
