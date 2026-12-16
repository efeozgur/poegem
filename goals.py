"""Support gem'lerin hangi oyun hedefine hizmet ettiği: açıklama ve seviye-1 stat satırlarındaki sözcüklere bakar.

Kurulum sayfasında kullanıcı "Yakma", "Dondurma" gibi hedefleri seçince o hedefle eşleşen support'lar öne alınır.
Bu METİN eşleşmesidir, gerçek etki ya da DPS hesabı değil. Kasıtlı olarak dardır: etiketlere ya da "Fire" gibi geniş
sözcüklere bakılmaz (ör. her elementin Attunement'ı ateşle eşleşirdi). Hatalı eşleşme görülürse düzeltmek için tek yer burası.
Sıra, web/kurulum.js içindeki GOALS dizisiyle (paylaşım kodundaki bit sırası) aynı kalmalıdır.
"""
import re

GOALS = {
    'ignite': r'\bignit\w*|\bburn(?:ing|s|ed)?\b',
    'freeze': r'\bfreez\w*|\bfrozen\b|\bshatter\w*|\bchill\w*',
    'shock': r'\bshock\w*|\belectrocut\w*',
    'bleed': r'\bbleed\w*',
    'poison': r'\bpoison\w*',
    'crit': r'\bcritical\b|\bcrit\b',
}
PATTERNS = {key: re.compile(pattern) for key, pattern in GOALS.items()}

# Support kombinasyonlarının türleri (yine METİN eşleşmesi). GOALS'tan ayrıdır: paylaşım kodu bit sırasına girmez.
KINDS = {
    'damage': re.compile(r'\bmore (?:[a-z]+ ){0,2}damage\b|\bas extra\b'),
    'ailment': re.compile('|'.join(pattern for key, pattern in GOALS.items() if key != 'crit')),
    'utility': re.compile(r'\bcooldown\b|\bcosts?\b|\bspeed\b|\barea of effect\b|\bduration\b'),
}


def kinds(gem):
    body = text(gem)
    return [key for key, pattern in KINDS.items() if pattern.search(body)]


def text(gem):
    effect = gem['effects'][0] if gem['effects'] else {}
    sets = effect.get('sets') or []
    lines = next(iter(sets[0]['lines'].values()), []) if sets else []
    return ((effect.get('description') or '') + ' ' + ' '.join(lines)).lower()


def tag(gem):
    """Gem'in eşleştiği hedef anahtarları, GOALS sırasıyla."""
    body = text(gem)
    return [key for key, pattern in PATTERNS.items() if pattern.search(body)]
