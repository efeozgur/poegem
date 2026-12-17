"""Tarayıcıdan gelen Path of Building 2 kodunu DPS motoruna vermeden önce temizler (yalnız standart kütüphane).

Kod = zlib ile sıkıştırılmış XML'in base64'ü. Motora yalnız hesap için gereken bölümler gider: Build öznitelikleri, Tree, Skills,
Items ve Config'in ayar satırları. Import (hesap adı taşıyabilir), Notes, Party, hazır sonuçlar (PlayerStat) ve serbest mod metni
atılır. DOCTYPE/ENTITY içeren XML ve boyut sınırını aşan girdi reddedilir. Hatalı girdide ValueError verir."""
import base64
import re
import xml.etree.ElementTree as ET
import zlib

MAX_CODE = 64 * 1024
MAX_XML = 512 * 1024
MAX_CLEAN = 200 * 1024
MAX_ELEMENTS = 4000
MAX_TEXT = 4000
BUILD_ATTRS = ('className', 'ascendClassName', 'level', 'mainSocketGroup', 'targetVersion')
SECTIONS = ('Tree', 'Skills', 'Items')


def decode(code):
    text = re.sub(r'\s+', '', code) if isinstance(code, str) else ''
    if not text or len(text) > MAX_CODE or not re.fullmatch(r'[A-Za-z0-9_\-+/]+=*', text):
        raise ValueError('kod')
    text = text.replace('-', '+').replace('_', '/').rstrip('=')
    try:
        unzip = zlib.decompressobj()
        data = unzip.decompress(base64.b64decode(text + '=' * (-len(text) % 4)), MAX_XML + 1)
    except (zlib.error, ValueError):
        raise ValueError('kod') from None
    if len(data) > MAX_XML or unzip.unconsumed_tail or not unzip.eof:
        raise ValueError('boyut')
    return data.decode('utf-8')


def clean(code):
    """Kod -> (temizlenmiş XML metni, [{index, name, main}] hesaplanacak skill grupları)."""
    source = decode(code)
    if '<!DOCTYPE' in source or '<!ENTITY' in source:
        raise ValueError('xml')
    try:
        root = ET.fromstring(source.encode('utf-8'))
    except ET.ParseError:
        raise ValueError('xml') from None
    if root.tag != 'PathOfBuilding2':
        raise ValueError('poe2')
    if sum(1 for _ in root.iter()) > MAX_ELEMENTS:
        raise ValueError('boyut')
    for element in root.iter():
        if len(element.text or '') > MAX_TEXT or any(len(v) > 20000 for v in element.attrib.values()):
            raise ValueError('boyut')
    build = root.find('Build')
    if build is None:
        raise ValueError('xml')
    out = ET.Element('PathOfBuilding2')
    ET.SubElement(out, 'Build', {k: build.get(k) for k in BUILD_ATTRS if build.get(k) is not None})
    for name in SECTIONS:
        part = root.find(name)
        if part is not None:
            for parent in part.iter():
                for child in list(parent):
                    if child.tag == 'URL':
                        parent.remove(child)
            out.append(part)
    config = root.find('Config')
    if config is not None:
        kept = ET.SubElement(out, 'Config', {'activeConfigSet': config.get('activeConfigSet', '1')})
        for conf in config.findall('ConfigSet'):
            target = ET.SubElement(kept, 'ConfigSet', {'id': conf.get('id', '1')})
            for entry in conf.findall('Input'):
                if re.fullmatch(r'[\w \'\-]{1,120}', entry.get('name', '')) and entry.get('name') != 'customMods':
                    ET.SubElement(target, 'Input', dict(entry.attrib))
    text = ET.tostring(out, encoding='unicode')
    if len(text.encode('utf-8')) > MAX_CLEAN:
        raise ValueError('boyut')

    # Hesaplanacak gruplar: açık, eşyadan gelmeyen ve gem'i olanlar. index, PoB'un etkin skill setindeki sırasıdır (1'den).
    skills = out.find('Skills')
    groups = []
    if skills is not None:
        sets = skills.findall('SkillSet')
        active = next((s for s in sets if s.get('id') == skills.get('activeSkillSet', '1')), sets[0] if sets else skills)
        main = build.get('mainSocketGroup', '1')
        for index, group in enumerate(active.findall('Skill'), 1):
            gem = group.find('Gem')
            if gem is None or group.get('enabled') == 'false' or group.get('source'):
                continue
            groups.append({'index': index, 'name': gem.get('nameSpec', '')[:80], 'main': str(index) == main})
    if not groups:
        raise ValueError('skill')
    return '<?xml version="1.0" encoding="UTF-8"?>' + text, groups[:20]
