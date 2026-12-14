"""Hangi support hangi skill'i destekler.

PoB CalcTools.lua içindeki doesTypeExpressionMatch / canGrantedEffectSupportActiveSkill
kurallarının Python karşılığı. Silah kısıtı ve başka support'ların eklediği
etiketler (addSkillTypes) hesaba katılmaz.
"""
from luadata import seq


def matches(expression, types, minion_types=None):
    """Postfix (ters Lehçe) skill type ifadesini değerlendirir."""
    stack = []
    for item in expression:
        if item in ('SkillType.OR', 'SkillType.AND') and len(stack) >= 2:
            a, b = stack.pop(), stack.pop()
            stack.append((a or b) if item == 'SkillType.OR' else (a and b))
        elif item == 'SkillType.NOT' and stack:
            stack.append(not stack.pop())
        else:
            stack.append(bool(types.get(item) or (minion_types or {}).get(item)))
    return any(stack)


def can_support(support, active):
    if active.get('cannotBeSupported'):
        return False
    types = active.get('skillTypes') or {}
    minion = None if support.get('ignoreMinionTypes') else active.get('minionSkillTypes')
    exclude = seq(support.get('excludeSkillTypes'))
    if exclude and matches(exclude, types):
        return False
    require = seq(support.get('requireSkillTypes'))
    return not require or matches(require, types, minion)
