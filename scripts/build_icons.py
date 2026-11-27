"""Builds static/icons.svg, a sprite of the Lucide icons the UI uses.

Usage: python scripts/build_icons.py <path-to-lucide-static/icons>
(get it with `npm pack lucide-static` and extract the tarball). Lucide is ISC-licensed.
"""
import re
import sys
from pathlib import Path

ICONS = """search map-pin map calendar calendar-days users user wallet plane train-front bus car bed-double hotel
building-2 house heart bookmark plus minus x check circle-check menu chevron-down chevron-up chevron-right chevron-left
arrow-right arrow-left arrow-up arrow-down grip-vertical pencil trash-2 log-out log-in settings compass route sun cloud
cloud-rain cloud-sun cloud-drizzle cloud-snow cloud-lightning cloud-fog thermometer luggage briefcase file-text upload
download eye lock shield-check star image camera receipt indian-rupee credit-card refresh-cw triangle-alert info bell
clock list layout-dashboard chart-column package store thumbs-up thumbs-down mail link copy sliders-horizontal
external-link mountain waves landmark utensils trees ban loader-circle wand-sparkles list-checks user-plus scale""".split()

src = Path(sys.argv[1])
out = ['<svg xmlns="http://www.w3.org/2000/svg" style="display:none"><!-- Lucide icons (ISC licence), https://lucide.dev -->']
for name in ICONS:
    body = (src / f'{name}.svg').read_text(encoding='utf-8')
    inner = re.search(r'>\s*(.*)</svg>', body.split('<svg', 1)[1], re.S).group(1)
    inner = re.sub(r'\s+', ' ', inner).strip()
    out.append(f'<symbol id="i-{name}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" '
               f'stroke-linecap="round" stroke-linejoin="round">{inner}</symbol>')
out.append('</svg>')
Path(__file__).resolve().parent.parent.joinpath('static', 'icons.svg').write_text('\n'.join(out), encoding='utf-8')
print(f'wrote {len(ICONS)} icons')
