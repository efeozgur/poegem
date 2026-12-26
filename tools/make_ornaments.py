"""Temanın kabartmalı metal süslerini (web/orn/*.svg) üretir. Kendi çizimimizdir; oyun görseli kullanılmaz.

    python -I tools/make_ornaments.py

Aynalanan parçalarda filtre her zaman aynalamanın DIŞINDA kalır; yoksa ışık yönü de ters döner.
"""
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'web' / 'orn'


def relief(name, blur, scale, grain):
    noise = ('<feTurbulence type="fractalNoise" baseFrequency=".8" numOctaves="3" result="n"/>'
             '<feColorMatrix in="n" values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1.5 -.55" result="g"/>'
             '<feComposite in="g" in2="SourceAlpha" operator="in" result="gr"/>') if grain else ''
    top = '<feMergeNode in="gr"/>' if grain else ''
    return (f'<filter id="{name}" x="-30%" y="-30%" width="160%" height="160%" color-interpolation-filters="sRGB">'
            f'<feGaussianBlur in="SourceAlpha" stdDeviation="{blur}" result="b"/>'
            f'<feSpecularLighting in="b" surfaceScale="{scale}" specularConstant=".9" specularExponent="18" lighting-color="#ffeebb" result="sp">'
            '<feDistantLight azimuth="235" elevation="36"/></feSpecularLighting>'
            '<feComposite in="sp" in2="SourceAlpha" operator="in" result="spc"/>'
            f'<feDiffuseLighting in="b" surfaceScale="{scale}" diffuseConstant="1.25" lighting-color="#fff" result="df">'
            '<feDistantLight azimuth="235" elevation="55"/></feDiffuseLighting>'
            '<feComposite in="SourceGraphic" in2="df" operator="arithmetic" k1=".85" k2=".15" result="lit"/>'
            '<feComposite in="lit" in2="spc" operator="arithmetic" k2="1" k3=".8" result="m"/>'
            f'{noise}<feMerge result="all"><feMergeNode in="m"/>{top}</feMerge>'
            '<feComposite in="all" in2="SourceAlpha" operator="in" result="cut"/>'
            '<feDropShadow in="cut" dx="0" dy="1.5" stdDeviation="1.4" flood-opacity=".85"/></filter>')


DEFS = ('<defs>' + relief('r', 2.2, 4.5, True) + relief('s', .9, 2.4, False) +
        '<linearGradient id="brass" x1="0" y1="0" x2=".35" y2="1"><stop offset="0" stop-color="#f7e3ad"/><stop offset=".22" stop-color="#b8934f"/>'
        '<stop offset=".45" stop-color="#6d5027"/><stop offset=".62" stop-color="#d6b56c"/><stop offset=".82" stop-color="#7a5a2b"/>'
        '<stop offset="1" stop-color="#2f210e"/></linearGradient>'
        '<linearGradient id="iron" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8b8272"/><stop offset=".45" stop-color="#3b352c"/>'
        '<stop offset=".6" stop-color="#564d40"/><stop offset="1" stop-color="#15120e"/></linearGradient>'
        '<radialGradient id="ruby" cx=".4" cy=".32" r=".75"><stop offset="0" stop-color="#ff8a70"/><stop offset=".3" stop-color="#d51f24"/>'
        '<stop offset=".72" stop-color="#6b060c"/><stop offset="1" stop-color="#230103"/></radialGradient></defs>')


def svg(name, width, height, body):
    text = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">{DEFS}{body}</svg>'
    (OUT / f'{name}.svg').write_text(text, encoding='utf-8')


def path(d, fill, f='r', stroke='#0a0704', width=1):
    lit = f' filter="url(#{f})"' if f else ''
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"{lit}/>'


def poly(points):
    return 'M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in points) + 'Z'


def feather(x, y, angle, length, wide, fill, mirror):
    if mirror:
        x, angle, wide = 300 - x, 180 - angle, -wide
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)

    def q(t, o):
        return f'{x + ux * length * t - uy * wide * o:.1f} {y + uy * length * t + ux * wide * o:.1f}'

    body = f'M{q(0, -.5)} Q{q(.45, -.8)} {q(.82, -.55)} Q{q(1, .05)} {q(.86, .5)} Q{q(.5, .6)} {q(0, .5)}Z'
    return (path(body, fill, 's') +
            f'<path d="M{q(.06, 0)} Q{q(.5, -.15)} {q(.9, .05)}" stroke="#1d1307" stroke-width=".9" fill="none" opacity=".8"/>')


def emblem():
    out = []
    for mirror in (False, True):
        out += [feather(116, 92 - i * 1.5, 222 - i * 10, 108 - i * 7, 15, 'url(#iron)', mirror) for i in range(7)]
        out += [feather(118, 96 + i, 204 - i * 11, 74 - i * 4, 12, 'url(#brass)', mirror) for i in range(6)]
        m = (lambda x: 300 - x) if mirror else (lambda x: x)
        out.append(path(f'M{m(122)} 72 C{m(100)} 62 {m(78)} 62 {m(66)} 70 {m(80)} 74 {m(90)} 84 {m(96)} 96 '
                        f'{m(108)} 100 {m(120)} 96 {m(126)} 90Z', 'url(#brass)'))
    out.append(path('M150 4 L159 30 176 14 173 40 194 34 182 56 150 46 118 56 106 34 127 40 124 14 141 30Z', 'url(#brass)'))
    out.append(path('M150 14 L156 34 150 44 144 34Z', 'url(#ruby)', 's'))
    out.append(path('M150 34 L198 56 C201 108 181 143 150 176 119 143 99 108 102 56Z', 'url(#brass)'))
    out.append(path('M150 45 L188 63 C190 104 174 133 150 160 126 133 110 104 112 63Z', 'url(#iron)'))
    out.append(path('M150 52 L180 68 C181 100 170 124 150 148 130 124 119 100 120 68Z', '#150d0a', 's'))
    outer = [(150, 54), (175, 78), (172, 104), (150, 140), (128, 104), (125, 78)]
    inner = [(150, 70), (163, 83), (161, 100), (150, 114), (139, 100), (137, 83)]
    out.append(path(poly(outer), 'url(#ruby)', 'r', '#c9a45e', 2.2))
    for i, (color, alpha) in enumerate([('#fff', .2), ('#000', .12), ('#000', .38), ('#000', .22), ('#fff', .06), ('#fff', .42)]):
        j = (i + 1) % 6
        out.append(f'<path d="{poly([outer[i], outer[j], inner[j], inner[i]])}" fill="{color}" fill-opacity="{alpha}" '
                   'stroke="#ffb9a0" stroke-opacity=".35" stroke-width=".6"/>')
    out.append(f'<path d="{poly(inner)}" fill="url(#ruby)" stroke="#ffc9b0" stroke-opacity=".55" stroke-width=".8"/>')
    out.append('<path d="M139 84L149 73 155 80 144 92Z" fill="#fff" opacity=".38"/><circle cx="143" cy="80" r="2.6" fill="#fff" opacity=".9"/>')
    for x, y in [(150, 40), (108, 61), (192, 61), (112, 102), (188, 102), (150, 168)]:
        out.append(f'<circle cx="{x}" cy="{y}" r="3.3" fill="url(#brass)" stroke="#000" stroke-width=".8" filter="url(#s)"/>')
    # isim levhası; yazı HTML'dedir (Cinzel sayfadan gelir)
    out.append(path('M44 116 L20 130 44 144 36 130Z M256 116 L280 130 256 144 264 130Z', 'url(#brass)'))
    out.append(path('M40 112 H260 L274 130 260 148 H40 L26 130Z', 'url(#brass)'))
    out.append(path('M46 117 H254 L264 130 254 143 H46 L36 130Z', '#17100b', 's', '#000', 1.5))
    for x in (46, 254):
        out.append(f'<circle cx="{x}" cy="130" r="3.6" fill="url(#ruby)" stroke="#c9a45e"/>')
    svg('emblem', 300, 184, ''.join(out))


CORNER = ('<path d="M1 25V1H25L19 7H7V19Z" fill="url(#brass)" stroke="#000"/>'
          '<path d="M10 10L14 14M10 17V10H17" stroke="#c2a064" fill="none"/><circle cx="5" cy="5" r="2.4" fill="url(#brass)"/>')

WING = ('<path d="M110 20H74C66 4 46 6 46 18c0 9 13 10 14 2 0-5-7-6-7-1M74 20C66 36 40 36 30 22M30 22C24 12 8 14 2 20c10 0 14 8 22 6'
        'M46 18C38 8 22 6 14 12" fill="none" stroke="url(#br2)" stroke-width="3.6" stroke-linecap="round"/>'
        '<path d="M90 20l10-8 10 8-10 8z" fill="url(#brass)"/><circle cx="100" cy="20" r="3.2" fill="url(#ruby)"/>')

CAP = ('<path d="M54 9H30C28 2 18 0 14 7c8-1 10 5 6 9C8 18 2 28 2 38s6 20 18 22c4 4 2 10-6 9 4 7 14 5 16-2h24V58H32C20 56 14 48 14 38'
       's6-18 18-20h22Z" fill="url(#brass)" stroke="#000" stroke-width="1.5"/><circle cx="28" cy="38" r="9" fill="url(#iron)" stroke="#000"/>'
       '<circle cx="28" cy="38" r="5.5" fill="url(#ruby)"/><circle cx="26.2" cy="36" r="1.4" fill="#fff" opacity=".8"/>')


def mirrored(body, width, height, x, y, f):
    move = f'translate({width if x else 0} {height if y else 0}) scale({-1 if x else 1} {-1 if y else 1})'
    return f'<g filter="url(#{f})"><g transform="{move}">{body}</g></g>'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    emblem()
    for name, x, y in [('corner-tl', 0, 0), ('corner-tr', 1, 0), ('corner-bl', 0, 1), ('corner-br', 1, 1)]:
        svg(name, 26, 26, mirrored(CORNER, 26, 26, x, y, 's'))
    # Kanatın yatay çizgisinin yüksekliği sıfır olduğundan degrade kullanıcı koordinatındadır.
    stops = ('<defs><linearGradient id="br2" gradientUnits="userSpaceOnUse" x1="0" y1="4" x2="0" y2="36">'
             '<stop offset="0" stop-color="#f1d99a"/><stop offset=".55" stop-color="#9a7840"/><stop offset="1" stop-color="#5a4320"/></linearGradient></defs>')
    for name, x in [('wing-l', 0), ('wing-r', 1)]:
        svg(name, 110, 40, stops + mirrored(WING, 110, 40, x, 0, 's'))
    for name, x in [('cap-l', 0), ('cap-r', 1)]:
        svg(name, 54, 76, mirrored(CAP, 54, 76, x, 0, 'r'))
    svg('seal', 150, 54,
        path('M4 27C30 25 44 8 62 8l13-7 13 7c18 0 32 17 58 19-26 2-40 19-58 19l-13 7-13-7C44 46 30 29 4 27Z', 'url(#brass)') +
        path('M30 27C46 24 52 14 64 14l11-6 11 6c12 0 18 10 34 13-16 3-22 13-34 13l-11 6-11-6C52 40 46 30 30 27Z', 'url(#iron)') +
        path('M75 12l15 15-15 15-15-15z', 'url(#ruby)', 'r', '#c9a45e', 1.5) +
        '<path d="M75 16l-9 11 9 2z" fill="#fff" opacity=".35"/>')
    (OUT / 'noise.svg').write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="220" height="220"><filter id="n"><feTurbulence type="fractalNoise" baseFrequency=".55" '
        'numOctaves="4" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 .55 0 0 0 0 .5 0 0 0 0 .42 0 0 0 .28 -.07"/></filter>'
        '<rect width="220" height="220" filter="url(#n)"/></svg>', encoding='utf-8')
    print('web/orn:', len(list(OUT.glob('*.svg'))), 'dosya')


if __name__ == '__main__':
    main()
