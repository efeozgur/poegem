"""Stat kimliklerini İngilizce cümlelere çevirir.

PoB'nin StatDescriber.lua ve CalcTools.lua (buildSkillInstanceStats) mantığının
Python karşılığıdır (PathOfBuilding-PoE2, MIT, (c) David Gowor ve katkıda bulunanlar).
"""
import math
import re

from luadata import seq

BASE_EFFECTIVENESS = 3.885209  # Data/Misc.lua; build_data.py günceller


def lua_round(v, dec=None):
    if dec:
        return math.floor(v * 10 ** dec + 0.5) / 10 ** dec
    return math.floor(v + 0.5)


def instance_stats(effect, stat_set, level):
    stats = {}
    effect_levels = effect.get('levels') or {}
    set_levels = stat_set.get('levels') or {}
    ge_level = effect_levels.get(level) or {}
    set_level = set_levels.get(level) or set_levels.get(1) or {}
    interpolation = set_level.get('statInterpolation') or {}
    actor_level = ge_level.get('levelRequirement', 1)
    available = None
    for index, stat in enumerate(seq(stat_set.get('stats')), 1):
        value = set_level.get(index, 1)
        mode = interpolation.get(index)
        if mode == 3:
            if available is None:
                actor_level = set_level.get('actorLevel', actor_level)
                available = (BASE_EFFECTIVENESS * stat_set.get('baseEffectiveness', 1)
                             * (1 + stat_set.get('incrementalEffectiveness', 0) * (actor_level - 1))
                             * (1 + stat_set.get('damageIncrementalEffectiveness', 0)) ** (actor_level - 1))
            value = lua_round(available * value)
        elif mode == 2:
            ordered = sorted(effect_levels)
            if len(ordered) > 1 and level in ordered:
                nxt = max(1, min(ordered.index(level) + 1, len(ordered) - 1))
                hi, lo = effect_levels[ordered[nxt]], effect_levels[ordered[nxt - 1]]
                if index in hi and index in lo and hi['levelRequirement'] != lo['levelRequirement']:
                    value = lua_round(lo[index] + (hi[index] - lo[index]) * (actor_level - lo['levelRequirement'])
                                      / (hi['levelRequirement'] - lo['levelRequirement']))
        stats[stat] = stats.get(stat, 0) + value
    for pair in seq(stat_set.get('constantStats')):
        stats[pair[1]] = stats.get(pair[1], 0) + pair.get(2, 0)
    return stats


def _per_minute(v):
    return math.floor(v / 60 * 10 + 0.0001) / 10


# ad: (işlem, biçim). Biçim None ise değişmez.
SPECIAL = {
    'divide_by_two_0dp': (lambda v: lua_round(v / 2), None),
    'divide_by_three': (lambda v: v / 3, 'g'),
    'divide_by_four': (lambda v: v / 4, 'g'),
    'divide_by_five': (lambda v: v / 5, 'g'),
    'divide_by_six': (lambda v: v / 6, 'g'),
    'divide_by_ten_0dp': (lambda v: lua_round(v / 10), None),
    'divide_by_ten_1dp': (lambda v: lua_round(v / 10, 1), 'g'),
    'divide_by_ten_1dp_if_required': (lambda v: lua_round(v / 10, 1), 'g'),
    'divide_by_twelve': (lambda v: v / 12, 'g'),
    'divide_by_fifteen_0dp': (lambda v: lua_round(v / 15), None),
    'divide_by_twenty': (lambda v: v / 20, 'g'),
    'divide_by_twenty_then_double_0dp': (lambda v: lua_round(v / 20) * 2, None),
    'divide_by_fifty': (lambda v: v / 50, 'g'),
    'divide_by_one_hundred': (lambda v: v / 100, 'g'),
    'divide_by_one_hundred_0dp': (lambda v: lua_round(v / 100), 'g'),
    'divide_by_one_hundred_1dp': (lambda v: lua_round(v / 100, 1), 'g'),
    'divide_by_one_hundred_2dp': (lambda v: lua_round(v / 100, 2), 'g'),
    'divide_by_one_hundred_2dp_if_required': (lambda v: lua_round(v / 100, 2), 'g'),
    'divide_by_one_hundred_and_negate': (lambda v: -v / 100, 'g'),
    'divide_by_one_thousand': (lambda v: v / 1000, 'g'),
    'divide_by_ten_thousand_1dp': (lambda v: lua_round(v / 10000, 1), 'g'),
    'per_minute_to_per_second': (_per_minute, 'g'),
    'per_minute_to_per_second_0dp': (lambda v: lua_round(v / 60), None),
    'per_minute_to_per_second_1dp': (lambda v: lua_round(v / 60, 1), 'g'),
    'per_minute_to_per_second_2dp': (lambda v: lua_round(v / 60, 2), 'g'),
    'per_minute_to_per_second_2dp_if_required': (lambda v: lua_round(v / 60, 2), 'g'),
    'milliseconds_to_seconds': (lambda v: v / 1000, 'g'),
    'milliseconds_to_seconds_halved': (lambda v: v / 2000, 'g'),
    'milliseconds_to_seconds_0dp': (lambda v: lua_round(v / 1000), None),
    'milliseconds_to_seconds_1dp': (lambda v: lua_round(v / 1000, 1), 'g'),
    'milliseconds_to_seconds_2dp': (lambda v: lua_round(v / 1000, 2), 'g'),
    'milliseconds_to_seconds_2dp_if_required': (lambda v: lua_round(v / 1000, 2), 'g'),
    'deciseconds_to_seconds': (lambda v: v / 10, '.2f'),
    '30%_of_value': (lambda v: v * 0.3, None),
    '60%_of_value': (lambda v: v * 0.6, None),
    'one_hundred_divide_by_value': (lambda v: lua_round(100 / v, 2) if v else 0, 'g'),
    'multiplicative_damage_modifier': (lambda v: 100 + v, None),
    'multiplicative_permyriad_damage_modifier': (lambda v: 100 + v / 100, 'g'),
    'times_one_point_five': (lambda v: v * 1.5, None),
    'double': (lambda v: v * 2, None),
    'multiply_by_four': (lambda v: v * 4, None),
    'multiply_by_ten': (lambda v: v * 10, None),
    'times_twenty': (lambda v: v * 20, None),
    'multiply_by_one_hundred': (lambda v: v * 100, None),
    'plus_two_hundred': (lambda v: v + 200, None),
    'subtract_one': (lambda v: v - 1, None),
}
# min ve max'ın yer değiştirdiği işlemler
SWAPPING = {
    'negate': lambda v: -v,
    'invert_chance': lambda v: 100 - v,
    'negate_and_double': lambda v: -2 * v,
    'multiply_by_four_and_negate': lambda v: -4 * v,
}


def _apply(val, spec):
    kind = spec.get('k')
    if kind is None:
        return
    item = val.get(spec.get('v'))
    if item is None:
        return
    if kind in SWAPPING:
        fn = SWAPPING[kind]
        item['min'], item['max'] = fn(item['max']), fn(item['min'])
    elif kind in SPECIAL:
        fn, fmt = SPECIAL[kind]
        item['min'], item['max'] = fn(item['min']), fn(item['max'])
        if fmt:
            item['fmt'] = fmt


def _match(lang, val, quality):
    for desc in seq(lang):
        if desc.get('gem_quality') and not quality:
            continue
        for i, limit in enumerate(seq(desc.get('limit')), 1):
            v = val.get(i, {}).get('min', 0)
            low, high = limit.get(1), limit.get(2)
            if low == '!':
                if v == high:
                    break
            elif (high != '#' and v > high) or (low != '#' and v < low):
                break
        else:
            return desc


def _fmt(item, sign=''):
    spec = '%' + sign + item['fmt']
    low, high = item['min'], item['max']
    if low == high:
        return spec % low
    if sign and high < 0:
        return '-(%d-%d)' % (-low, -high)
    if sign:
        return '+(%d-%d)' % (low, high)
    return f'({spec % low}-{spec % high})'


def clean(text):
    """[Etiket|Görünen] işaretlemesini sadeleştirir."""
    text = re.sub(r'\[(?:[^\]|]*\|)?([^\]]*)\]', r'\1', text)
    return re.sub(r'<<[^>]*>>|<[^>]*>\{([^}]*)\}', lambda m: m.group(1) or '', text).strip()


def describe(stats, scopes, quality=False):
    """scopes: en özelden en genele doğru açıklama tabloları."""
    wanted = {}
    for stat, value in stats.items():
        if not value:
            continue
        for depth, scope in enumerate(scopes, 1):
            order = scope.get(stat)
            if order:
                desc = scope[order]
                if desc.get(1):
                    wanted[desc['stats'][1]] = (depth, order, desc)
                break
    lines = []
    for _, order, desc in sorted(wanted.values(), key=lambda x: (-x[0], x[1])):
        val = {}
        for i, stat in enumerate(seq(desc.get('stats')), 1):
            v = stats.get(stat, 0)
            val[i] = {'min': v, 'max': v, 'fmt': 'd'}
        found = _match(desc[1], val, quality)
        if not found:
            continue
        for spec in seq(found):
            _apply(val, spec)

        def sub(m, val=val):
            index = int(m.group(1) or m.group(3) or 0) + 1
            item = val.get(index) or val[1]
            return _fmt(item, m.group(4) or m.group(2) or '')

        text = re.sub(r'\{(\d)\}|\{:(\+?)d\}|\{(\d):([+-]?)d\}|\{\}', sub, found.get('text', ''))
        text = text.replace('%%', '%')
        # tek stat'ın satır kırıkları tek cümledir: hover çevirisi bütün kalsın
        line = ' '.join(c for c in (clean(x) for x in re.split(r'\\n|\n', text)) if c)
        if line:
            lines.append(line)
    return lines
