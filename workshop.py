"""Workshop sayfası: skill'leri "ne yaptığına" göre gruplar (hareket ettirir, mermi saçar, yerde iz bırakır...).

Gem açıklaması ve 1. seviye satırlarındaki sözcüklere bakar; oyunda denenmiş bilgi değildir. Yanlış eşleşme BEHAVIOURS'ta düzeltilir.
"""
import re

import catalogfx
import synergy

# Unique ekipman (tools/build_uniques.py): düz özellik satırları "farklı bir şey yapan" sayılmaz.
PLAIN = re.compile(r'^([+-]?\(?[\d.]+(-[\d.]+)?\)?%? (to|increased|reduced) [\w \',]+'
                   r'|Adds \(?[\d.-]+\)? to \(?[\d.-]+\)? [\w ]*Damage( to Attacks)?'
                   r'|\(?[\d.-]+\)? (Life|Mana) Regeneration per second|Has \(?[\d.-]+\)? (Charm|Socket)s? ?\w*)$', re.I)
ID_LINE = re.compile(r'^Unique[A-Za-z0-9_]+$')   # PoB bazı modları yalnız kimliğiyle yazar; metni yok
IMMOBILISE = ('pin', 'freeze', 'electrocute', 'stun')

BEHAVIOURS = {
    'move': r'moving forward|\b(dash(es)?|leap(s)?|charge forward|spin forward|advance|roll|jump|teleport|blink|retreat|move forward|while moving)\b',
    'spray': r'\b(volley|spiral|in a nova|in all directions|fly out|fires? (multiple|several|many)|showers?|barrage|fragments|shards|sprays?|rains?)\b|projectiles? (around|outwards)',
    'auto': r'\b(triggers?|automatically|periodically)\b|while active',
    'ground': r'ground surface|\b(ignited|chilled|shocked|consecrated|jagged|blood|oil) ground\b|\b(trail|storm|cloud|zone|wall)\b',
    'boom': r'explod|detonat|\bburst',
    'pet': r'\b(orbits?|totems?|summons?|minions?|companion|follows? you|travel with you|floating)\b',
    'hold': r'\bChannel to\b|^Channel\b',
}


def texts(gem):
    """Açıklamalar ve her setin ilk seviye satırları (kart sırasıyla)."""
    out = [e.get('description') or '' for e in gem.get('effects', [])]
    for effect in gem.get('effects', []):
        for part in effect.get('sets', []):
            for lines in list(part.get('lines', {}).values())[:1]:
                out += lines
    return [t for t in out if t]


def is_trigger_gem(gem):
    """İçine takılan büyüleri kendiliğinden tetikleyen Meta gem'ler."""
    return 'Meta' in gem['tags'] and 'Trigger' in gem['tags']


def build(gems):
    """{'acts': {gem id: {davranış: kanıt satırı}}, 'triggers': [gem id]}; yalnız kesilebilen skill'ler."""
    acts, triggers = {}, []
    for gem_id, gem in gems.items():
        if gem['support']:
            continue
        if is_trigger_gem(gem):
            if gem.get('tier') or gem['name'].startswith('Cast on'):
                triggers.append(gem_id)
            continue
        if not gem.get('tier'):
            continue
        lines = texts(gem)
        found = {}
        for key, pattern in BEHAVIOURS.items():
            line = next((t for t in lines if re.search(pattern, t, re.I)), None)
            if line:
                found[key] = line
        if 'Channelling' in gem['tags'] and lines:
            found.setdefault('hold', lines[0])
        if found:
            acts[gem_id] = found
    about = {i: ' '.join(e.get('description') or '' for e in g.get('effects', [])) for i, g in gems.items() if not g['support']}
    return {'about': about, 'acts': acts, 'triggers': sorted(triggers, key=lambda i: gems[i]['name'])}


def items(uniques, art, gems=None, bases=()):
    """Farklı bir şey yapan unique'ler: davranışlar, sağladığı / istediği / engellediği durumlar (synergy.py kuralları).

    gems verilirse "Grants Skill: X" satırındaki skill gem kimliğine bağlanır (grants); eşleşmeyen ad atlanır.
    bases (catalog.json tabanları) verilirse tabanın istediği nitelikler (attrs) ve seviye eklenir."""
    needs = {b['name']: b.get('req') or {} for b in bases}
    ids = {}
    for gem_id, g in (gems or {}).items():
        if not g.get('support'):
            ids.setdefault(g['name'], gem_id)
    out = []
    for u in uniques:
        lines = [t for t in u['lines'] if not ID_LINE.match(t)]
        special = [t for t in lines if not PLAIN.match(t)]
        if not special:
            continue
        acts = {key: line for key, pattern in BEHAVIOURS.items() if (line := next((t for t in special if re.search(pattern, t, re.I)), None))}
        grant = next((t for t in special if t.startswith('Grants Skill') or re.search(r'\bTrigger', t)), None)
        if grant:
            acts['grant'] = grant
        gives, uses = synergy.analyse({'name': u['name'], 'type': 'Item', 'tags': [], 'effects': [{'sets': [{'lines': {'1': special}}]}]})
        blocks = sorted({state for t in special if re.search(r'cannot immobilise', t, re.I) for state in IMMOBILISE}
                        | {state for t in special for state, word in (('freeze', 'freeze'), ('ignite', 'ignite'), ('shock', 'shock'))
                           if re.search(rf'cannot (inflict )?{word}\b', t, re.I)})
        req = needs.get(u['base'], {})
        out.append({'name': u['name'], 'base': u['base'], 'slot': u['slot'], 'kind': art['classes'].get(u['base'], ''),
                    'level': u['level'] or req.get('level') or art['levels'].get(u['base'], 0),
                    'attrs': [a.title() for a in ('str', 'dex', 'int') if req.get(a)],
                    'icon': art['uniques'].get(u['name']) or art['bases'].get(u['base']), 'lines': lines, 'special': special, 'acts': acts,
                    'gives': sorted(gives), 'uses': sorted(uses), 'blocks': blocks,
                    'evidence': {state: row for state, (_strength, row) in gives.items() if row},
                    'grants': sorted({ids[n] for n in catalogfx.skill_names(special) if n in ids and n not in catalogfx.BASIC})})
    return sorted(out, key=lambda i: i['name'])


def ascendancy_skills(tree, gems):
    """Ağaçta skill veren ascendancy node'ları: [{cls, asc, node, gem}] (yalnız gem verisinde adı bulunanlar)."""
    names = {g['name']: i for i, g in gems.items() if not g['support']}
    owners = {a['id']: (c['name'], a['name']) for c in tree.get('classes', []) for a in c.get('asc', [])}
    nodes = tree.get('nodes', {})
    out = []
    for node in (nodes.values() if isinstance(nodes, dict) else nodes):
        for line in (node.get('s', []) if node.get('a') in owners else []):
            gem = names.get(line.removeprefix('Grants Skill: ')) if line.startswith('Grants Skill: ') else None
            if gem:
                cls, asc = owners[node['a']]
                out.append({'cls': cls, 'asc': asc, 'node': node['n'], 'gem': gem})
    return out


def ascendancy_nodes(tree):
    """Bütün ascendancy node'ları (satırı olanlar), sağladığı / istediği durumlarla."""
    owners = {a['id']: (c['name'], a['name']) for c in tree.get('classes', []) for a in c.get('asc', [])}
    nodes = tree.get('nodes', {})
    out = []
    for node in (nodes.values() if isinstance(nodes, dict) else nodes):
        lines = node.get('s') or []
        if node.get('a') not in owners or not lines:
            continue
        gives, uses = synergy.analyse({'name': node['n'], 'type': 'Node', 'tags': [], 'effects': [{'sets': [{'lines': {'1': lines}}]}]})
        cls, asc = owners[node['a']]
        out.append({'cls': cls, 'asc': asc, 'node': node['n'], 'lines': lines, 'gives': sorted(gives), 'uses': sorted(uses)})
    return out
