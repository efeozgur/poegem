"""PoB ve repoe-fork verisinden data/gems.json üretir.

İndirilen dosyalar yalnızca veri olarak okunur, hiçbiri çalıştırılmaz.
Oyun güncellenince COMMIT değerini yükseltip yeniden çalıştır.
"""
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import describe as D  # noqa: E402
from compat import can_support  # noqa: E402
from luadata import load_assignments, load_return, seq  # noqa: E402

COMMIT = 'b1c563eee0bd08f10cd74a63ae7aa23cafd4dc9f'  # b1c563eee0
POB = f'https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/{COMMIT}/src/'
REPOE = 'https://repoe-fork.github.io/poe2/'

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data' / 'raw' / COMMIT[:10]
OUT = ROOT / 'data' / 'gems.json'
# Skill'in nasıl kullanıldığını söyleyen oyun türleri (effects[].kinds): vuruyor mu, kendiliğinden mi tetikleniyor, sürekli açık mı.
# Satırların kapsamını ("Rain Skills", "Melee Damage", "additional Projectile") belirleyen oyun türleri (effects[].scope; okuyan: linerules.within).
SCOPE = ('Area', 'Projectile', 'ProjectileNumber', 'ProjectileSpeed', 'ProjectilesNumberModifiersNotApplied', 'RangedAttack', 'Melee', 'Strike', 'Slam', 'Rain', 'Storm', 'Wind', 'Nova', 'Plant', 'Fragment', 'Grenade', 'ThrowsTrap', 'Warcry',
         'Banner', 'Offering', 'Mark', 'AppliesCurse', 'Herald', 'Channel', 'SummonsTotem', 'GeneratesRemnants', 'Hazard', 'CrossbowAmmoSkill', 'Detonator', 'Travel', 'Shapeshift', 'Bear', 'Wolf', 'Wyvern', 'Bone', 'Orb', 'Triggered', 'Meta', 'Invocation')
KINDS = ('Hit', 'Triggered', 'Persistent', 'Aura', 'Buff', 'Meta')
SKILL_FILES = ['act_str', 'act_dex', 'act_int', 'sup_str', 'sup_dex', 'sup_int', 'other', 'minion']


def download(url, rel):
    path = RAW / rel
    if not path.exists():
        with urllib.request.urlopen(url, timeout=60) as r:
            body = r.read()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return path.read_text(encoding='utf-8')


def pob(rel):
    return download(POB + urllib.parse.quote(rel), rel)


class Scopes:
    def __init__(self):
        self.cache = {}

    def get(self, name):
        if name not in self.cache:
            short = name.removeprefix('specific_skill_stat_descriptions/')
            try:
                src = pob(f'Data/StatDescriptions/Specific_Skill_Stat_Descriptions/{short}.lua')
            except urllib.error.HTTPError:
                try:  # dosya adları küçük harfli olabiliyor (ör. Skewer -> skewer.lua)
                    src = pob(f'Data/StatDescriptions/Specific_Skill_Stat_Descriptions/{short.lower()}.lua')
                except urllib.error.HTTPError:
                    try:
                        src = pob(f'Data/StatDescriptions/{short}.lua')
                    except urllib.error.HTTPError:
                        # PoB bazen yeni bir skill'in açıklama dosyasını henüz eklemeden
                        # kapsamı kullanıyor (ör. 1.0.1'de Detonate): boş kapsam, derleme sürsün
                        print(f'UYARI: stat açıklama dosyası PoB\'da yok: {short}', file=sys.stderr)
                        self.cache[name] = [{}]
                        return self.cache[name]
            table = load_return(src)
            parent = table.get('parent')
            self.cache[name] = [table] + (self.get(parent) if parent else [])
        return self.cache[name]


def hits(effect, stat_set):
    """Bileşen gerçekten Hit yapıyor mu. Oyunun kendi işaretleri: 'fakeHit' (vurmuş gibi durum etkisi verir) ve 'display_statset_no_hit_damage'."""
    stats = {x for x in seq(stat_set.get('stats')) if isinstance(x, str)}
    return bool((effect.get('skillTypes') or {}).get('SkillType.Hit')) and not (stat_set.get('baseFlags') or {}).get('fakeHit') and 'display_statset_no_hit_damage' not in stats


# Hasar bileşeninin oyundaki işaretleri: stat adı -> kısa ad (scaling.py okur).
MARKS = {'projectiles_can_shotgun': 'shotgun', 'never_freeze': 'no_freeze', 'never_freeze_or_chill': 'no_freeze', 'never_shock': 'no_shock', 'never_ignite': 'no_ignite',
         'active_skill_never_freeze_shock_ignite': 'no_ailment', 'cannot_cause_bleeding': 'no_bleed', 'cannot_poison': 'no_poison', 'global_cannot_crit': 'no_crit', 'global_always_hit': 'always_hit',
         'attack_speed_cannot_be_modified': 'fixed_speed', 'spell_cast_time_cannot_be_modified': 'fixed_speed', 'number_of_projectiles_cannot_be_modified': 'fixed_count',
         'base_skill_show_average_damage_instead_of_dps': 'no_dps', 'global_poison_on_hit': 'poisons', 'attacks_inflict_bleeding_on_hit': 'bleeds', 'display_skill_poisons_without_hit': 'poisons',
         'cast_time_overrides_attack_duration': 'own_time', 'perfectly_timed': 'perfect'}      # perfect: bu parça yalnız Perfect Timing ile oluşur
PULSE = re.compile(r'(?:hit_(?:interval|frequency)|pulse_frequency|damage_tick_interval|damage_interval|beam_frequency|attack_interval|hit_prevention_duration)_ms$')      # kendi aralığıyla vuran parça: kullanım hızı isabet sayısını vermez
SOURCES = {'spell': 'spell', 'secondary': 'secondary', 'main_hand_weapon': 'own'}      # hasarın tabanı: gem'in kendi sayısı; own = silahın yerine geçen taban (Shapeshift, Unarmed)


HOLDS = re.compile(r'^skills\["([^"]+)"\] = \{(?:(?!^skills\[).)*?skillData\.hitTimeMultiplier = activeSkill\.skillData\.channelPercentOfAttackTime', re.M | re.S)      # PoB'nin vuruş süresini basılı tutmadan hesapladığı skill'ler


def damage_data(effect):
    """Skill bileşenlerinin (stat kümesi) hesap verisi: [{label, hit, flags, marks, mult, crit, shots, base, dot}]. Değerler seviye sırasıyla; her seviyede aynıysa tek sayı."""
    levels = effect.get('levels') or {}
    numbers = sorted(k for k in levels if isinstance(k, int)) or [1]
    pack = lambda row: None if all(x is None for x in row) else row[0] if all(x == row[0] for x in row) else row
    out = []
    for stat_set in seq(effect.get('statSets')):
        try:
            stats = [D.instance_stats(effect, stat_set, lv) for lv in numbers]
        except (KeyError, TypeError, ZeroDivisionError):
            stats = [{} for _ in numbers]
        own = stat_set.get('levels') or {}
        at = lambda key: pack([(own.get(lv) or own.get(1) or {}).get(key, (levels.get(lv) or {}).get(key)) for lv in numbers])
        row = {'label': D.clean(stat_set.get('label', effect.get('name', ''))), 'hit': hits(effect, stat_set), 'flags': sorted(k for k, v in (stat_set.get('baseFlags') or {}).items() if v),
               'marks': sorted({MARKS[k] for s in stats for k in s if k in MARKS} | ({'pulse'} if any(PULSE.search(k) for s in stats for k in s) else set())), 'mult': at('baseMultiplier'), 'crit': at('critChance'), 'speed': at('attackSpeedMultiplier'), 'wait': at('additionalAttackTime'),
               'shots': pack([s.get('base_number_of_projectiles') for s in stats]),
               'hold': pack([s.get('channel_end_duration_as_%_of_use_time') for s in stats]) if effect.get('holds') else None}      # basılı tutma = kullanma süresinin yüzdesi (PoB HitTime)
        base, dot = {}, {}
        for kind in ('physical', 'fire', 'cold', 'lightning', 'chaos'):
            for word, name in SOURCES.items():
                ends = [pack([s.get(f'{word}_{end}_base_{kind}_damage' if name != 'own' else f'{word}_{end}_{kind}_damage') for s in stats]) for end in ('minimum', 'maximum')]
                if None not in ends:
                    base[kind.capitalize()] = [name, *ends]
            over = pack([s.get(f'base_{kind}_damage_to_deal_per_minute') for s in stats])
            if over is not None:
                dot[kind.capitalize()] = [round(x / 60, 1) for x in over] if isinstance(over, list) else round(over / 60, 1)
        out.append({k: v for k, v in {**row, 'base': base, 'dot': dot}.items() if v not in (None, [], {})})
    return {'levels': len(numbers), 'sets': out}


def host_lines(effect, scopes):
    """Support'un kendi seviyesi yoktur (levels: [1]) ama bazı değerleri takılı olduğu gem'in seviyesiyle büyür (ör. Ice Fragments için gereken Life kaybı): {seviye: [satır]}. Sabitse None."""
    if not effect.get('support') or len([k for k in effect.get('levels') or {} if isinstance(k, int)]) > 1:
        return None
    out = {}
    for stat_set in seq(effect.get('statSets')):
        rows = {k: v for k, v in (stat_set.get('levels') or {}).items() if isinstance(k, int)}
        if len(rows) < 2:
            continue
        lines = {lv: D.describe(D.instance_stats(effect, stat_set, lv), scopes.get(stat_set.get('statDescriptionScope', 'skill_stat_descriptions'))) for lv in rows}
        if len({tuple(v) for v in lines.values()}) > 1:
            for lv, row in lines.items():
                out.setdefault(lv, []).extend(row)
    return out or None


def opened(gems, defs, supports):
    """{skill: {support b: [support a, ...]}}: b tek başına takılamaz ama aynı gruptaki a skill'e bir tür eklediği (addSkillTypes) için takılabilir. PoB'un kuralı (CalcActiveSkill); gems.json'daki `supports` bunu içermez."""
    adds = {i: {t for e in effects for t in seq(e.get('addSkillTypes'))} for i, effects in supports}
    out = {}
    for g in gems:
        if g['support']:
            continue
        actives, able, rows, seen = [e for e in defs[g['id']] if not e.get('support') and not e.get('cannotBeSupported')], set(g['supports']), {}, {}
        for a in g['supports']:
            extra = frozenset(adds[a])
            if not extra:
                continue
            if extra not in seen:           # aynı türleri ekleyen support'lar bir kez hesaplanır
                grown = [{**e, 'skillTypes': {**(e.get('skillTypes') or {}), **dict.fromkeys(extra, True)}} for e in actives]
                seen[extra] = [b for b, effects in supports if b not in able and any(can_support(s, e) for s in effects for e in grown)]
            for b in seen[extra]:
                rows.setdefault(b, []).append(a)
        if rows:
            out[g['id']] = rows
    return out


def fit_rules(defs, gems):
    """{gem: {'active': [[türler, minion türleri, support kabul etmez]], 'support': [[istenen, dışlanan, minion türlerini saymaz]]}}: uyumsuzluğun nedenini yazmak için (fitrules.py)."""
    bare = lambda items: [str(x).replace('SkillType.', '') for x in items]
    out = {}
    for g in gems:
        active = [[bare(k for k, on in (e.get('skillTypes') or {}).items() if on), bare(k for k, on in (e.get('minionSkillTypes') or {}).items() if on), bool(e.get('cannotBeSupported'))] for e in defs[g['id']] if not e.get('support')]
        plugs = [[bare(seq(e.get('requireSkillTypes'))), bare(seq(e.get('excludeSkillTypes'))), bool(e.get('ignoreMinionTypes'))] for e in defs[g['id']] if e.get('support')]
        out[g['id']] = {'support': plugs} if g['support'] else {'active': active}
        if not g['support'] and plugs:                       # meta gem: yuvasına hangi skill'ler girer ve onları tetikler mi (gizli "Support..." etkisi)
            out[g['id']]['holds'] = [[*plug, bool(e.get('isTrigger'))] for plug, e in zip(plugs, (e for e in defs[g['id']] if e.get('support')))]
    return out


def effect_data(effect, scopes, problems):
    name = D.clean(effect.get('name', ''))
    levels = effect.get('levels') or {}
    stat_sets = seq(effect.get('statSets'))
    numbers = sorted(k for k in levels if isinstance(k, int)) or [1]
    out = {
        'name': name,
        'description': D.clean(effect.get('description', '')),
        'castTime': effect.get('castTime'),
        'levels': numbers,
        'info': {},
        'sets': [],
        'quality': [],
        'kinds': [k for k in KINDS if (effect.get('skillTypes') or {}).get('SkillType.' + k)],
        'scope': [k for k in SCOPE if (effect.get('skillTypes') or {}).get('SkillType.' + k)],
        'parts': [[D.clean(s.get('label', name)), hits(effect, s)] for s in stat_sets],     # satırı olmayan bileşenler de (ör. Poisonburst Arrow'un oku)
    }
    for level in numbers:
        row = dict(levels.get(level) or {})
        cost = row.pop('cost', None) or {}
        info = {k: v for k, v in row.items() if isinstance(k, str) and isinstance(v, (int, float))}
        info.update({f'cost{k}': v for k, v in cost.items()})
        out['info'][level] = info
    for stat_set in stat_sets:
        scope_name = stat_set.get('statDescriptionScope', 'skill_stat_descriptions')
        try:
            scope = scopes.get(scope_name)
            lines = {lv: D.describe(D.instance_stats(effect, stat_set, lv), scope) for lv in numbers}
        except Exception as e:  # raporlanır, sessizce atlanmaz
            problems.append(f'{name}: {type(e).__name__}: {e}')
            continue
        if any(lines.values()):
            out['sets'].append({'label': D.clean(stat_set.get('label', name)), 'lines': lines, 'hit': hits(effect, stat_set)})
    quality_stats = seq(effect.get('qualityStats'))
    if quality_stats and stat_sets:
        stats = {q[1]: math.trunc(q[2] * 20) for q in quality_stats}
        scope = scopes.get(stat_sets[0].get('statDescriptionScope', 'skill_stat_descriptions'))
        out['quality'] = D.describe(stats, scope, quality=True)
    return out


def foes(misc):
    """Tek hedef hesabının düşman sayıları: seviyeye göre canavar zırhı ve (PoB'nin yaptığı gibi) güçlü boss'ların ortalama zırh çarpanı. Direnç varsayımları bossrules.py'dedir."""
    armour = [int(x) for x in re.search(r'monsterArmourTable = \{([^}]*)\}', misc).group(1).split(',') if x.strip()]
    cap = int(re.search(r'data\.monsterConstants = \{.*?"maximum_physical_damage_reduction_%"\] = (\d+)', misc, re.S).group(1))
    mults = [int(x) for x in re.findall(r'armourMult = (-?\d+)', pob('Data/Bosses.lua'))]
    return {'armour': armour, 'cap': cap, 'pinnacle': round(1 + sum(mults) / len(mults) / 100, 3)}


def main():
    print('PoB dosyaları indiriliyor / okunuyor…')
    misc = pob('Data/Misc.lua')
    D.BASE_EFFECTIVENESS = float(misc.split('["SkillDamageBaseEffectiveness"] =')[1].split(',')[0])
    gems = load_return(pob('Data/Gems.lua'))
    with ThreadPoolExecutor(8) as pool:
        sources = list(pool.map(lambda n: pob(f'Data/Skills/{n}.lua'), SKILL_FILES))
    skills = {}
    for name, src in zip(SKILL_FILES, sources):
        found = load_assignments(src, 'skills')
        print(f'  {name}: {len(found)} yetenek')
        for key in HOLDS.findall(src):
            if key in found:
                found[key]['holds'] = True
        skills.update(found)

    repoe = json.loads(download(REPOE + 'skill_gems.min.json', 'repoe_skill_gems.json'))
    by_key, by_name = {}, {}
    for key, entry in repoe.items():
        icon = entry.get('icon_dds_file') or ''
        if icon.endswith('.dds'):
            url = REPOE + urllib.parse.quote(icon[:-4] + '.webp')
            by_key[key.rsplit('/', 1)[-1]] = url
            by_name.setdefault((entry.get('base_item') or {}).get('display_name'), url)

    # İşlenme seviyesi olmayan, Lineage de olmayan support'lar oyundan kaldırılmış
    # (ör. Untouchable, 0.3.0); veri dosyalarında yine de duruyorlar.
    removed = {key for key, entry in repoe.items()
               if entry.get('gem_type') == 'support' and not entry.get('is_lineage')
               and entry.get('crafting_level') == 0}
    skipped = []
    # Oyun verisinde eşya kaydı ve poe2db'de sayfası olmayanlar.
    absent = {"Morrigan's Insight", "Oisin's Oath"}

    scopes, problems, out = Scopes(), [], []
    defs = {}  # gem id -> yetenek tanımları (uyumluluk için)
    game_of, id_of = {}, {}  # gem id -> oyundaki kimlik, oyundaki kimlik -> gem id (oyunun önerilen support'ları için)
    print(f'{len(gems)} gem işleniyor (ilk çalıştırmada açıklama dosyaları da iner)…')
    for key, gem in gems.items():
        if gem.get('gameId') in removed or D.clean(gem['name']) in absent:
            skipped.append(D.clean(gem['name']))
            continue
        ids = [gem.get('grantedEffectId')]
        ids += [gem[f'additionalGrantedEffectId{i}'] for i in range(1, 10) if f'additionalGrantedEffectId{i}' in gem]
        effects = [effect_data(skills[i], scopes, problems) for i in ids if i in skills]
        if not effects:
            problems.append(f'{gem["name"]}: yetenek verisi bulunamadı ({ids[0]})')
            continue
        name = D.clean(gem['name'])
        gem_id = f'{key.rsplit("/", 1)[-1]}:{gem.get("variantId", "")}'
        defs[gem_id] = [skills[i] for i in ids if i in skills]
        game_of[gem_id] = gem.get('gameId') or key
        id_of[game_of[gem_id]] = gem_id
        is_support = gem.get('gemType') == 'Support' or bool(skills[ids[0]].get('support'))
        # Oyunun support kategorisi (bir skill'e her kategoriden tek support; bazıları iki kategoride) ve rengi
        # (1 Str, 2 Dex, 3 Int: her support o nitelikten 5 puan ister).
        extra = {'family': [f.strip() for f in gem['gemFamily'].split(',')] if gem.get('gemFamily') else [],
                 'color': skills[ids[0]].get('color')} if is_support else {}
        out.append({
            **extra,
            'id': gem_id,
            'name': name,
            'type': gem.get('gemType', ''),
            'support': gem.get('gemType') == 'Support' or bool(skills[ids[0]].get('support')),
            'tags': [t.strip() for t in gem.get('tagString', '').split(',') if t.strip()],
            'tier': gem.get('Tier'),
            'req': {'Strength': gem.get('reqStr', 0), 'Dexterity': gem.get('reqDex', 0), 'Intelligence': gem.get('reqInt', 0)},
            'weapon': gem.get('weaponRequirements'),
            'maxLevel': gem.get('naturalMaxLevel', 1),
            'icon': by_key.get(key.rsplit('/', 1)[-1]) or by_name.get(name),
            'effects': effects,
        })
    out.sort(key=lambda g: g['name'])
    supports = [(g['id'], [e for e in defs[g['id']] if e.get('support')]) for g in out if g['support']]
    for g in out:
        if not g['support']:
            actives = [e for e in defs[g['id']] if not e.get('support')]
            g['supports'] = [sid for sid, effects in supports
                             if any(can_support(s, a) for s in effects for a in actives)]
            # Oyunun bu skill için önerdiği support'lar (oyunun sırasıyla). Kimlikler PoB'un gameId'siyle birebir
            # eşleşir; oyundan kaldırılmış ya da skill'in uyumlu listesinde olmayanlar atılır.
            listed = (repoe.get(game_of[g['id']]) or {}).get('recommended_supports') or []
            compatible = set(g['supports'])
            g['recommended'] = [sid for sid in dict.fromkeys(id_of.get(r) for r in listed) if sid in compatible]
    (OUT.parent / 'opens.json').write_text(json.dumps(opened(out, defs, supports), separators=(',', ':')), encoding='utf-8')
    (OUT.parent / 'fitrules.json').write_text(json.dumps(fit_rules(defs, out), separators=(',', ':')), encoding='utf-8')
    (OUT.parent / 'damage.json').write_text(json.dumps({'version': COMMIT, 'foes': foes(misc), 'gems': {g['id']: [{**damage_data(e), **({'host': h} if (h := host_lines(e, scopes)) else {})} for e in defs[g['id']]] for g in out}}, separators=(',', ':')), encoding='utf-8')
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')

    print(f'oyundan kaldırıldığı için alınmayan support: {len(skipped)}  ({"; ".join(sorted(skipped))})')
    no_desc = [g['name'] for g in out if not any(e['description'] for e in g['effects'])]
    no_lines = [g['name'] for g in out if not any(e['sets'] for e in g['effects'])]
    no_icon = [g['name'] for g in out if not g['icon']]
    print(f'\n{len(out)} gem yazıldı -> {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)')
    print(f'açıklaması olmayan: {len(no_desc)}  stat satırı olmayan: {len(no_lines)}  ikonu olmayan: {len(no_icon)}')
    no_support = [g['name'] for g in out if not g['support'] and not g['supports']]
    print(f'uyumlu support bulunamayan skill: {len(no_support)}  ({"; ".join(no_support[:8])})')
    for label, items in (('açıklamasız', no_desc), ('satırsız', no_lines), ('ikonsuz', no_icon), ('sorun', problems)):
        if items:
            print(f'  {label} ({len(items)}): {"; ".join(items[:8])}')


if __name__ == '__main__':
    main()
