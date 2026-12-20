"""Eşyalar sayfasının "özel etki" sınıfları: eşyanın mod satırlarından ve verdiği skill'den ne yaptığını çıkarır (yalnız standart kütüphane).

Kural tabanlı metin eşleşmesidir; oyunda tek tek doğrulanmamıştır."""
import re

GRANTS = re.compile(r'^Grants Skill: (?:Level \S+ )?(.+)$')
ON_EVENT = re.compile(r'\bon (?:Hit|Kill|Critical Hit|Block)\b|\bwhen you (?:kill|hit|block)\b|\bHits? .*\bhave .* chance\b', re.I)
TRIGGERS = re.compile(r'^Trigger |\btriggers? (?!skills refund)|\bhaunts your\b', re.I)
# Etiketi bunu söylemeyen ama kendi başına saldıran skill'ler
ON_ITS_OWN = {'Spiralling Conspiracy', 'Azmerian Swarms', 'Harbinger of Madness', 'The Stars Answer', 'Crackling Palm', 'Midnight Zenith'}
CREATURES = {'Spiralling Conspiracy', 'Bursting Fen Toad', 'Harbinger of Madness'}
BASIC = {'Raise Shield', 'Parry'}          # her kalkanın verdiği temel hareket: "skill verir" sayılmaz
# Oyun verisinin açıklamadığı satırlar: satır -> not kimliği (metni web/catalog.js NOTES'ta)
NOTES = {'The Bodach haunts your Presence': 'bodach'}


def skill_names(lines):
    return [m.group(1) for m in map(GRANTS.match, lines) if m]


def classify(lines, tags_of):
    """lines: İngilizce mod satırları; tags_of: skill adı -> etiket listesi. Döner: sıralı sınıf kimlikleri."""
    out = set()
    for line in lines:
        if 'haunts your' in line or line.startswith('Possessed by'):
            out |= {'creature', 'auto'}
        if TRIGGERS.search(line):
            out.add('auto')
        if ON_EVENT.search(line):
            out.add('event')
        if 'in your Presence' in line:
            out.add('aura')
    for name in skill_names(lines):
        tags = set(tags_of.get(name, []))
        if name not in BASIC:
            out.add('skill')
        if tags & {'Companion', 'Minion'} or name in CREATURES or 'Skeletal' in name:
            out |= {'creature', 'auto'}
        if tags & {'Trigger', 'Herald'} or name in ON_ITS_OWN:
            out.add('auto')
        if 'Aura' in tags:
            out.add('aura')
    return sorted(out)
