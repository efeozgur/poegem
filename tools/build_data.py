"""PoB ve repoe-fork verisinden data/gems.json üretir.

İndirilen dosyalar yalnızca veri olarak okunur, hiçbiri çalıştırılmaz.
Oyun güncellenince COMMIT değerini yükseltip yeniden çalıştır.
"""
import json
import math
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
            out['sets'].append({'label': D.clean(stat_set.get('label', name)), 'lines': lines})
    quality_stats = seq(effect.get('qualityStats'))
    if quality_stats and stat_sets:
        stats = {q[1]: math.trunc(q[2] * 20) for q in quality_stats}
        scope = scopes.get(stat_sets[0].get('statDescriptionScope', 'skill_stat_descriptions'))
        out['quality'] = D.describe(stats, scope, quality=True)
    return out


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
