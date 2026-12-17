"""Rehber (/rehber): guide/*.md sayfaları ve guide/surumler.json sürüm notları.

Yalnızca standart kütüphane. Sayfalar küçük bir Markdown alt kümesiyle yazılır (guide/OKU.md): ## ve ### başlıklar, paragraf,
- ve 1. listeler, > not kutuları, ![açıklama](resim.webp) şekiller, **kalın**, *italik*, `kod`, [metin](adres), {{surum}}.
Sunucu sayfayı hem arama motorları için (SSR) hem de /api/rehber için aynı HTML'e çevirir; tarayıcıda ayrıca bir çevirici yoktur.
Her sayfa başında '---' arası üst bilgi taşır: baslik, ozet, sira.
"""
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GUIDE_DIR = ROOT / 'guide'
IMG_DIR = GUIDE_DIR / 'img'
SLUG = re.compile(r'^[a-z0-9-]+$')
IMAGE_NAME = re.compile(r'^[a-z0-9-]+\.webp$')
TAGS = {'yeni': 'Yeni', 'iyilestirme': 'İyileştirme', 'duzeltme': 'Düzeltme'}   # sürüm notu etiket anahtarları (iki dilde de aynı)
# Dile bağlı sabitler: not kutusu başlık sözcükleri, sürüm tablosu metinleri, sürüm notları sayfasının adresi.
LANGS = {
    'tr': {
        'tags': TAGS, 'callouts': (('İpucu', 'tip'), ('Uyarı', 'warn'), ('Not', 'note'), ('Sınır', 'warn')), 'notes_slug': 'surumler',
        'notes_title': 'Sürüm notları', 'notes_summary': "Exilepedia'nın her sürümünde eklenenler, iyileştirilenler ve düzeltilenler.",
        'current': 'güncel', 'link_title': 'Bu sürümün bağlantısı', 'region': 'Sürüm notları tablosu', 'cols': ('Sürüm', 'Başlık', 'Neler değişti'),
        'hint': 'Tabloyu kaydırarak tüm sürümleri görebilirsin; başlık satırı yerinde kalır. Sürüm numarasına tıklayınca o sürümün bağlantısı oluşur.',
    },
    'en': {
        'tags': {'yeni': 'New', 'iyilestirme': 'Improvement', 'duzeltme': 'Fix'},
        'callouts': (('Tip', 'tip'), ('Warning', 'warn'), ('Note', 'note'), ('Limit', 'warn')), 'notes_slug': 'release-notes',
        'notes_title': 'Release notes', 'notes_summary': 'What was added, improved and fixed in every version of Exilepedia.',
        'current': 'current', 'link_title': 'Link to this version', 'region': 'Release notes table', 'cols': ('Version', 'Title', 'What changed'),
        'hint': 'Scroll the table to see all versions; the header row stays in place. Click a version number to get a link to that version.',
    },
}

_TR = str.maketrans('çğıöşüÇĞİÖŞÜâîû', 'cgiosucgiosuaiu')


def slugify(text):
    text = re.sub(r'<[^>]+>', '', text).translate(_TR).lower()
    return re.sub(r'[^a-z0-9]+', '-', text).strip('-') or 'bolum'


def inline(text, version=''):
    """Satır içi biçim: önce HTML kaçırılır, sonra güvenli etiketler eklenir."""
    text = html.escape(text.replace('{{surum}}', version), quote=False)
    text = re.sub(r'`([^`]+)`', lambda m: '<code>' + m.group(1) + '</code>', text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])', r'<em>\1</em>', text)

    def link(m):
        label, url = m.group(1), m.group(2).strip()
        if not re.match(r'^(/[A-Za-z0-9/_#.?=&%-]*|#[A-Za-z0-9_-]+|https://[A-Za-z0-9./_#?=&%:-]+)$', url):
            return label                         # beklenmeyen adres: yalnız metin
        external = url.startswith('https://')
        extra = ' target="_blank" rel="noopener"' if external else ''
        return f'<a href="{html.escape(url, quote=True)}"{extra}>{label}</a>'
    return re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', link, text)


def render(md, version='', lang='tr'):
    """Markdown alt kümesi -> (HTML, içindekiler [{id, text, level}])."""
    out, toc, ids = [], [], {}
    lines = md.replace('\r\n', '\n').split('\n')
    i = 0

    def unique(base):
        ids[base] = ids.get(base, 0) + 1
        return base if ids[base] == 1 else f'{base}-{ids[base]}'

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = re.match(r'^(#{2,3})\s+(.+)$', line)
        if m:
            level, text = len(m.group(1)), m.group(2).strip()
            ident = unique(slugify(text))
            toc.append({'id': ident, 'text': re.sub(r'[`*]', '', text), 'level': level})
            out.append(f'<h{level} id="{ident}">{inline(text, version)}</h{level}>')
            i += 1
            continue
        m = re.match(r'^!\[([^\]]*)\]\(([a-z0-9-]+\.webp)\)\s*$', line)
        if m:
            alt, name = html.escape(m.group(1), quote=True), m.group(2)
            out.append(f'<figure><img src="/rehber/img/{name}" alt="{alt}" loading="lazy">'
                       f'<figcaption>{inline(m.group(1), version)}</figcaption></figure>')
            i += 1
            continue
        if re.match(r'^(-|\d+\.)\s+', line):
            ordered = bool(re.match(r'^\d+\.', line))
            items = []
            while i < len(lines) and re.match(r'^(-|\d+\.)\s+', lines[i]):
                items.append(re.sub(r'^(-|\d+\.)\s+', '', lines[i]))
                i += 1
                while i < len(lines) and lines[i].startswith('  ') and lines[i].strip():   # girintili devam satırı
                    items[-1] += ' ' + lines[i].strip()
                    i += 1
            tag = 'ol' if ordered else 'ul'
            out.append(f'<{tag}>' + ''.join(f'<li>{inline(t, version)}</li>' for t in items) + f'</{tag}>')
            continue
        if line.startswith('>'):
            body = []
            while i < len(lines) and lines[i].startswith('>'):
                body.append(lines[i][1:].strip())
                i += 1
            text = ' '.join(body)
            kind = 'note'
            for word, cls in LANGS[lang]['callouts']:
                if text.startswith(f'**{word}'):
                    kind = cls
                    break
            out.append(f'<blockquote class="callout {kind}">{inline(text, version)}</blockquote>')
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r'^(#{2,3}\s|-\s|\d+\.\s|>|!\[)', lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append(f'<p>{inline(" ".join(para), version)}</p>')
    return '\n'.join(out), toc


def parse_page(text):
    """'---' arası basit 'anahtar: değer' üst bilgisi ve gövde."""
    meta, body = {}, text
    m = re.match(r'^---\n(.*?)\n---\n(.*)$', text.replace('\r\n', '\n'), re.S)
    if m:
        for line in m.group(1).split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                meta[key.strip()] = value.strip()
        body = m.group(2)
    return meta, body


def load_versions(path=None):
    data = json.loads((path or GUIDE_DIR / 'surumler.json').read_text(encoding='utf-8'))
    return data


def versions_html(versions, lang='tr'):
    """Sürüm notları: kaydırılabilir tablo (Sürüm + tarih | Başlık | Neler değişti). Her satırın kendi adresi (#v1-13) vardır."""
    text = LANGS[lang]
    rows, toc = [], []
    for n, v in enumerate(versions):
        ident = 'v' + v['version'].replace('.', '-')
        toc.append({'id': ident, 'text': f'{v["version"]} · {v["title"]}', 'level': 2})
        items = ''.join(f'<li><span class="vtag {i["etiket"]}">{text["tags"].get(i["etiket"], i["etiket"])}</span><span class="vtext">{inline(i["metin"])}</span></li>'
                        for i in v['maddeler'])
        summary = f'<small>{inline(v["ozet"])}</small>' if v.get('ozet') else ''
        current = ' class="current"' if n == 0 else ''
        badge = f'<em>{text["current"]}</em>' if n == 0 else ''
        version = html.escape(v['version'])
        rows.append(f'<tr id="{ident}"{current}><td class="vver"><a href="#{ident}" title="{text["link_title"]}">{version}</a>{badge}<span class="vdate">{html.escape(v["date"])}</span></td>'
                    f'<td class="vname"><b>{html.escape(v["title"])}</b>{summary}</td><td><ul class="vlist">{items}</ul></td></tr>')
    c1, c2, c3 = text['cols']
    table = (f'<p class="vhint">{text["hint"]}</p>'
             f'<div class="vtable-wrap" tabindex="0" role="region" aria-label="{text["region"]}"><table class="vtable"><thead><tr>'
             f'<th scope="col">{c1}</th><th scope="col">{c2}</th><th scope="col">{c3}</th></tr></thead>'
             '<tbody>' + ''.join(rows) + '</tbody></table></div>')
    return table, toc


class Guide:
    """Yüklenmiş rehber: sayfalar (sıralı), sürüm listesi ve güncel sürüm."""

    def __init__(self, directory=None, lang='tr'):
        directory = Path(directory or GUIDE_DIR)
        self.lang = lang
        text = LANGS[lang]
        self.notes_slug = text['notes_slug']
        self.versions = load_versions(directory / 'surumler.json')
        self.version = self.versions[0]['version'] if self.versions else '0'
        self.pages = {}
        for file in sorted(directory.glob('*.md')):
            slug = file.stem.lower()
            if not SLUG.match(slug) or slug == 'oku':
                continue
            meta, body = parse_page(file.read_text(encoding='utf-8'))
            page_html, toc = render(body, self.version, lang)
            self.pages[slug] = {'slug': slug, 'title': meta.get('baslik', slug), 'summary': meta.get('ozet', ''),
                                'order': int(meta.get('sira', 50)), 'html': page_html, 'toc': toc, 'esdeger': meta.get('esdeger', slug)}
        notes, notes_toc = versions_html(self.versions, lang)
        other_notes = LANGS['en' if lang == 'tr' else 'tr']['notes_slug']
        self.pages[self.notes_slug] = {'slug': self.notes_slug, 'title': text['notes_title'], 'order': 99, 'toc': notes_toc, 'html': notes,
                                       'summary': text['notes_summary'], 'esdeger': other_notes}
        self.order = [p['slug'] for p in sorted(self.pages.values(), key=lambda p: (p['order'], p['slug']))]

    def nav(self):
        return [{'slug': s, 'title': self.pages[s]['title'], 'summary': self.pages[s]['summary']} for s in self.order]

    def page(self, slug):
        """İstenen sayfa (slug boşsa 'index'); önceki/sonraki ile birlikte. Yoksa None."""
        slug = slug or 'index'
        page = self.pages.get(slug)
        if not page:
            return None
        i = self.order.index(slug)
        prev = self.pages[self.order[i - 1]] if i else None
        nxt = self.pages[self.order[i + 1]] if i + 1 < len(self.order) else None
        link = lambda p: {'slug': p['slug'], 'title': p['title']} if p else None   # noqa: E731
        other = 'en' if self.lang == 'tr' else 'tr'
        return {**page, 'prev': link(prev), 'next': link(nxt), 'version': self.version, 'alt': {self.lang: slug, other: page['esdeger']}}

    def paths(self):
        """Sitemap için adresler."""
        return ['/rehber'] + [f'/rehber/{s}' for s in self.order if s != 'index']
