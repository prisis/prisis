# Draws the cards of the profile README into src/ in the anolilab.com style: ruled thirds, paper, white and black
# bands, square edges, Onest 600 and one lime accent. Some cards are hand-made (hero, links, now, callout), the rest come
# from live GitHub data (stats, heatmap, months, project stars, recent activity, releases).
# Run: GH_TOKEN=... python draw.py && python build.py (build.py embeds the font). A GitHub Action runs both.
import datetime as dt, json, os, re, subprocess, urllib.request
from collections import defaultdict
from fontTools.ttLib import TTFont

LOGIN = 'prisis'
W = 1200
# Every card is drawn once with colour tokens and written twice, light and dark; the README picks one with <picture>.
# The dark theme swaps the bands (paper and white go dark, the black band goes white); text on lime stays near-black.
THEMES = {
    '': {'lime': '#DFFF1B', 'on-lime': '#0A0A0A', 'ink': '#0A0A0A', 'muted': '#525252', 'paper': '#F5F5F5', 'surface': '#FFFFFF',
         'inverse': '#000000', 'on-inverse': '#FFFFFF', 'rule-plain': '#DDDDDD', 'rule-white': '#E6E6E6', 'rule-black': '#262626',
         'heat1': '#F0FAB0', 'heat1-fg': '#525252', 'heat2': '#E8FF66', 'heat2-fg': '#0A0A0A', 'heat4': '#0A0A0A', 'heat4-fg': '#DFFF1B'},
    '-dark': {'lime': '#DFFF1B', 'on-lime': '#0A0A0A', 'ink': '#F5F5F5', 'muted': '#A3A3A3', 'paper': '#0A0A0A', 'surface': '#141414',
              'inverse': '#FFFFFF', 'on-inverse': '#0A0A0A', 'rule-plain': '#262626', 'rule-white': '#2A2A2A', 'rule-black': '#E6E6E6',
              'heat1': '#2A3105', 'heat1-fg': '#C9D88C', 'heat2': '#5C6B0A', 'heat2-fg': '#F5F5F5', 'heat4': '#F5F5F5', 'heat4-fg': '#0A0A0A'},
}
tok = lambda name: f'@{name}@'
LIME, ON_LIME, INK, MUTED, PAPER, WHITE, BLACK, ON_BLACK = map(tok, ['lime', 'on-lime', 'ink', 'muted', 'paper', 'surface', 'inverse', 'on-inverse'])
RULE = {'plain': tok('rule-plain'), 'white': tok('rule-white'), 'black': tok('rule-black')}
BG = {'plain': PAPER, 'white': WHITE, 'black': BLACK}

# Text widths from the font itself, so buttons and wrapped lines fit. hmtx holds the default (400) instance; 600 runs wider.
_font = TTFont(os.path.join('fonts', 'Onest.woff2'))
_cmap, _hmtx, _upm = _font.getBestCmap(), _font['hmtx'], _font['head'].unitsPerEm
def tw(text, size, weight=400, tracking=0.0):
    units = sum(_hmtx[_cmap.get(ord(c), _cmap[ord('n')])][0] for c in text)
    return units / _upm * size * (1.035 if weight >= 600 else 1) + tracking * size * len(text)

def wrap(text, size, width, weight=400):
    lines, cur = [], ''
    for word in text.split():
        nxt = f'{cur} {word}'.strip()
        if cur and tw(nxt, size, weight) > width: lines.append(cur); cur = word
        else: cur = nxt
    return lines + [cur] if cur else lines

esc = lambda s: s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
fmt = lambda n: f'{n:,}'

HEAD = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{a}">
<style>
/*FONTS*/
text{{font-family:'Onest',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif}}
.lb{{font-size:14px;font-weight:600;letter-spacing:.35px}}
.in{{animation:in .3s cubic-bezier(.2,0,0,1) both}}
@keyframes in{{from{{opacity:0;transform:translateY(8px)}}}}
{css}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
'''

def frame(h, tone, thirds=True, first_only=False):
    """A band with the container's outer rules and, like RuledSection, rules at one and two thirds."""
    r = RULE[tone]
    s = f'<rect width="{W}" height="{h}" fill="{BG[tone]}"/><rect x=".5" y=".5" width="{W-1}" height="{h-1}" fill="none" stroke="{r}"/>'
    if thirds: s += f'<path d="M400.5 0V{h}' + ('' if first_only else f'M800.5 0V{h}') + f'" stroke="{r}"/>'
    return s

def mark(x, y, h=16):
    """The three lime bars from the logo, leaning 18°, as the eyebrow's brand mark; y is the baseline."""
    lean, out = h * 0.325, ''
    for i, op in enumerate((1, 1, .5)):
        bx = x + i * 10
        fade = f' opacity="{op}"' if op < 1 else ''
        out += f'<path d="M{bx+lean:.1f} {y-h}h6l{-lean:.1f} {h}h-6z" fill="{LIME}"{fade}/>'
    return out

def eyebrow(x, y, label, fill=INK, cls=''):
    return f'<g class="in {cls}">{mark(x, y + 1)}<text x="{x + 40}" y="{y}" class="lb" fill="{fill}">[ {esc(label.upper())} ]</text></g>'

def arrow(x, y, size, fill):
    """The up-right link arrow, drawn so it does not depend on the font's glyph set; (x, y) is its bottom left."""
    s = size
    return f'<path d="M{x} {y}L{x+s} {y-s}M{x+s*.3:.1f} {y-s}H{x+s}V{y-s*.7:.1f}" stroke="{fill}" stroke-width="{max(1.6, s/7):.1f}" fill="none" stroke-linecap="square"/>'

def write(name, svg):
    for suffix, colours in THEMES.items():
        out = svg
        for key, value in colours.items(): out = out.replace(tok(key), value)
        open(f'src/{name}{suffix}.svg', 'w').write(out)

# ---- the logo bars band, from src/lib/brand-bars.ts on anolilab.com ----
MOD = 2147483647
def seeded(seed):
    st = 1
    for ch in seed: st = (st * 31 + ord(ch)) % MOD
    st = st or 1
    def rnd():
        nonlocal st
        st = (st * 48271) % MOD
        return (st - 1) / (MOD - 1)
    return rnd

def band(seed):
    rnd, paths = seeded(seed), defaultdict(str)
    for row in range(9):
        for i in range(14):
            dist = abs(i - (6 + row * .6)); edge = 4 + rnd() * 2
            tone = 'ink' if rnd() < .15 else 'lime'
            if dist <= edge:
                x, y = i * 30 + row * 26, row * 70 - 20 + 52
                paths[(tone, dist > 3)] += f'M{x+17} {y-52}h10l-17 52h-10z'
    return ''.join(f'<path d="{d}" fill="{INK if t == "ink" else LIME}"' + (' opacity=".45"' if f else '') + '/>' for (t, f), d in paths.items())

# ---- hero: white band, eyebrow and intro in the first column, the title over the other two ----
H = 480
intro = wrap("Full-stack & AI engineer from Germany. I build web and AI products, and the open-source tools other developers ship with.", 18, 320)
il = ''.join(f'<tspan x="40" dy="{0 if i == 0 else 30}">{esc(l)}</tspan>' for i, l in enumerate(intro))
name_w = tw('Daniel.', 120, 600, -.04)
write('hero', HEAD.format(w=W, h=H, a="Hi, I'm Daniel. Full-stack and AI engineer from Germany, founder of Anolilab. I build web and AI products, and the open-source tools other developers ship with.", css='') +
  frame(H, 'white') + f'''
<clipPath id="c3"><rect x="801" y="1" width="398" height="{H-2}"/></clipPath>
<g clip-path="url(#c3)" class="in" style="animation-delay:.15s"><g transform="translate(838,-190) scale(.62)">{band('prisis')}</g></g>
{eyebrow(40, 64, 'Anolilab — Daniel Bannert')}
<text y="{H - 40 - 30 * (len(intro) - 1) - 86}" font-size="18" fill="{MUTED}" class="in" style="animation-delay:.1s">{il}</text>
<text y="{H - 62}" class="lb in" fill="{INK}" style="animation-delay:.15s"><tspan x="40">120+ NPM PACKAGES</tspan><tspan x="40" dy="22">1.4M+ DOWNLOADS A WEEK</tspan></text>
<g class="in" style="animation-delay:.05s">
<text x="{W - 40}" y="{H - 150}" font-size="120" font-weight="600" letter-spacing="-4.8" fill="{INK}" text-anchor="end">Hi, I'm</text>
<rect x="{W - 40 - name_w - 8:.0f}" y="{H - 132}" width="{name_w + 22:.0f}" height="108" fill="{LIME}"/>
<text x="{W - 40}" y="{H - 40}" font-size="120" font-weight="600" letter-spacing="-4.8" fill="{ON_LIME}" text-anchor="end">Daniel.</text>
</g>
</svg>''')

# ---- link buttons: square, uppercase labels; lime for the one action, black for the rest ----
for name, label, hot in [('btn-site', 'anolilab.com', 1), ('btn-linkedin', 'LinkedIn', 0), ('btn-x', 'X @_prisis_', 0), ('btn-sponsor', 'Sponsor', 0)]:
    t = label.upper()
    bw = int(tw(t, 13, 600, .025) + 48 + 22)
    fg, bg = (ON_LIME, LIME) if hot else (ON_BLACK, BLACK)
    write(name, HEAD.format(w=bw, h=48, a=label, css='') + f'''<rect width="{bw}" height="48" fill="{bg}"/>
<text x="24" y="29" font-size="13" font-weight="600" letter-spacing=".33" fill="{fg}">{esc(t)}</text>{arrow(bw - 34, 29, 10, fg)}
</svg>''')

# ---- live GitHub numbers ----
token = os.environ.get('GH_TOKEN') or subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True).stdout.strip()
def gql(q):
    req = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': q}).encode(), {'Authorization': f'bearer {token}', 'User-Agent': 'profile-readme'})
    return json.load(urllib.request.urlopen(req))['data']

cal = gql('{ user(login:"%s"){ contributionsCollection{ contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }' % LOGIN)['user']['contributionsCollection']['contributionCalendar']
weeks = [[(dt.date.fromisoformat(d['date']), d['contributionCount']) for d in w_['contributionDays']] for w_ in cal['weeks']]
days = [d for w_ in weeks for d in w_]
today = days[-1][0]
months = defaultdict(int)
for d, n in days: months[(d.year, d.month)] += n
full = {k: v for k, v in months.items() if k != (today.year, today.month)}
bk = max(full, key=full.get)
stamp = f'Updated {today.day} {today.strftime("%b %Y")}'

# ---- stats: one cell per third; the lead number on lime ----
H = 330
yr = [(d, n) for d, n in days if d > today - dt.timedelta(days=365)]
bd_day, bd_n = max(yr, key=lambda x: x[1])
tiles = [(fmt(cal['totalContributions']), 'contributions in the last year', 1),
         (fmt(full[bk]), f'in my busiest month, {dt.date(bk[0], bk[1], 1).strftime("%B %Y")}', 0),
         (fmt(bd_n), f'on my busiest day, {bd_day.day} {bd_day.strftime("%b %Y")}', 0)]
ts = ''
for i, (big, small, hot) in enumerate(tiles):
    ts += f'''<g class="in" style="animation-delay:{.05 + i*.05:.2f}s"><rect x="{i*400 + 1}" y="104" width="{399 if i < 2 else 398}" height="{H-105}" fill="{LIME if hot else WHITE}"/>
<text x="{i*400 + 40}" y="232" font-size="88" font-weight="600" letter-spacing="-3.5" fill="{ON_LIME if hot else INK}">{big}</text>
<text x="{i*400 + 40}" y="{H-40}" font-size="16" fill="{ON_LIME if hot else MUTED}">{esc(small)}</text></g>'''
write('stats', HEAD.format(w=W, h=H, a=f"On GitHub: {tiles[0][0]} contributions in the last year, {tiles[1][0]} in my busiest month, {tiles[2][0]} on my busiest day.", css='') +
  frame(H, 'plain') + f'''
<path d="M0 104.5H{W}" stroke="{RULE['plain']}"/>
{eyebrow(40, 60, 'On GitHub')}
<text x="{W-40}" y="60" font-size="14" fill="{MUTED}" text-anchor="end" class="in">{stamp}</text>
{ts}
<path d="M400.5 104V{H}M800.5 104V{H}" stroke="{RULE['plain']}"/>
</svg>''')

# ---- heatmap: the last 26 weeks, one square per day, lime by quartile and black for the busiest days ----
last = weeks[-26:]
vals = sorted(n for w_ in last for _, n in w_ if n)
cut = [vals[min(len(vals) - 1, int(len(vals) * f))] for f in (.25, .5, .75)] if vals else [1, 2, 3]
SHADES = [(tok('heat1'), tok('heat1-fg')), (tok('heat2'), tok('heat2-fg')), (LIME, ON_LIME), (tok('heat4'), tok('heat4-fg'))]
def shade(n):
    if not n: return PAPER, None
    return SHADES[sum(n > c for c in cut)]
P_, C_ = 43, 41
gx = (W - (26 * P_ - 2)) / 2
cells, labels, seen = [], [], set()
for ci, w_ in enumerate(last):
    x = gx + ci * P_
    for d, n in w_:
        if d.month not in seen and (d.day <= 7 or ci == 0):
            seen.add(d.month); labels.append(f'<text x="{x:.1f}" y="152" font-size="14" font-weight="600" fill="{MUTED}">{d.strftime("%b")}</text>')
        y = 168 + ((d.weekday() + 1) % 7) * P_
        bg, fg = shade(n)
        cells.append(f'<rect x="{x:.1f}" y="{y}" width="{C_}" height="{C_}" fill="{bg}"/>' + (f'<text x="{x + C_/2:.1f}" y="{y + 25}" font-size="{12 if n < 100 else 11}" font-weight="600" fill="{fg}" text-anchor="middle">{n}</text>' if n else ''))
six = sum(n for w_ in last for _, n in w_)
H = 168 + 7 * P_ + 64
legend = ''.join(f'<rect x="{W - 40 - 44 - 5*22 + k*22}" y="{H-46}" width="16" height="16" fill="{c}"' + (f' stroke="{RULE["white"]}"' if k == 0 else '') + '/>' for k, c in enumerate([PAPER] + [s[0] for s in SHADES]))
write('heatmap', HEAD.format(w=W, h=H, a=f'{fmt(six)} contributions in the last 6 months, shown per day.', css='') + frame(H, 'white', thirds=False) + f'''
{eyebrow(40, 60, 'Last 6 months')}
<text x="40" y="112" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in" style="animation-delay:.05s">{fmt(six)} contributions</text>
<text x="{W-40}" y="60" font-size="14" fill="{MUTED}" text-anchor="end" class="in">{stamp}</text>
<g class="in" style="animation-delay:.1s">{''.join(labels)}{''.join(cells)}</g>
<text x="40" y="{H-33}" font-size="14" fill="{MUTED}">Contributions per day</text>
<text x="{W - 40 - 44 - 5*22 - 10}" y="{H-33}" font-size="14" fill="{MUTED}" text-anchor="end">Less</text>{legend}<text x="{W-40}" y="{H-33}" font-size="14" fill="{MUTED}" text-anchor="end">More</text>
</svg>''')

# ---- months: the last 12 months as square bars, the busiest one in lime ----
keys = sorted(months)[-12:]
top = max(months[k] for k in keys) or 1
H, base = 420, 340
bars = ''
for i, k in enumerate(keys):
    n = months[k]; h = max(2, 180 * n / top); x = 40 + i * 93.3; y = base - h
    hot = k == bk
    bars += f'''<rect x="{x+8:.1f}" y="{y:.1f}" width="77" height="{h:.1f}" fill="{LIME if hot else INK}" class="bar" style="animation-delay:{.05 + i*.03:.2f}s"/>
<text x="{x+46.5:.1f}" y="{y-12:.1f}" font-size="15" font-weight="600" fill="{INK}" text-anchor="middle">{fmt(n)}</text>
<text x="{x+46.5:.1f}" y="{base+28}" font-size="14" fill="{MUTED}" text-anchor="middle">{dt.date(k[0], k[1], 1).strftime("%b")}</text>''' + (f'<text x="{x+46.5:.1f}" y="{base+48}" font-size="12" fill="{MUTED}" text-anchor="middle">so far</text>' if k == (today.year, today.month) else '')
first = next(months[k] for k in keys if months[k])
write('months', HEAD.format(w=W, h=H, a=f'Contributions per month over the last 12 months, from {fmt(first)} to {fmt(full[bk])}.', css='.bar{transform-box:fill-box;transform-origin:bottom;animation:gr .3s cubic-bezier(.2,0,0,1) both}@keyframes gr{from{transform:scaleY(0)}}') +
  frame(H, 'plain', thirds=False) + f'''
{eyebrow(40, 60, 'Last 12 months')}
<text x="40" y="112" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in" style="animation-delay:.05s">From {fmt(first)} to {fmt(full[bk])} a month</text>
<path d="M40 {base+.5}H{W-40}" stroke="{RULE['plain']}"/>
{bars}
</svg>''')

# ---- projects: one white cell each, live stars ----
PROJECTS = [('lunora', 'anolilab/lunora', 'Lunora', 'Type-safe, real-time backend on your own Cloudflare account: Workers, Durable Objects, D1, R2.'),
            ('visulima', 'visulima/visulima', 'Visulima', '60+ TypeScript packages for Node.js, incl. packem (bundler) and vis-mcp (MCP server for coding agents).'),
            ('msr', 'anolilab/semantic-release', 'multi-semantic-release', 'semantic-release for monorepos. One command versions and publishes every package that changed.')]
q = ' '.join(f'{key}: repository(owner:"{r.split("/")[0]}", name:"{r.split("/")[1]}"){{ stargazerCount }}' for key, r, *_ in PROJECTS)
stars = gql('{ %s }' % q)
STAR = 'M8 .8l2.2 4.6 5 .7-3.6 3.5.9 5L8 12.2 3.5 14.6l.9-5L.8 6.1l5-.7z'
for i, (key, repo, title, desc) in enumerate(PROJECTS):
    cw, H = 400, 300
    dl = ''.join(f'<tspan x="32" dy="{0 if j == 0 else 25}">{esc(l)}</tspan>' for j, l in enumerate(wrap(desc, 16, cw - 64)))
    n = stars[key]['stargazerCount']
    tsz = 34 if tw(title, 34, 600) < cw - 64 else 26
    write(f'project-{key}', HEAD.format(w=cw, h=H, a=f'{title}: {desc} {n} stars on GitHub.', css='') + f'''
<rect width="{cw}" height="{H}" fill="{WHITE}"/><path d="M{cw if i == len(PROJECTS) - 1 else cw + 1} .5H.5V{H-.5}H{cw}" fill="none" stroke="{RULE['plain']}"/>{f'<path d="M{cw-.5} 0V{H}" stroke="{RULE["plain"]}"/>' if i == len(PROJECTS) - 1 else ''}
<text x="32" y="52" class="lb" fill="{MUTED}">[ 0{i+1} ]</text>{arrow(cw - 46, 52, 14, INK)}
<text x="32" y="112" font-size="{tsz}" font-weight="600" letter-spacing="{-tsz*.03:.1f}" fill="{INK}">{esc(title)}</text>
<text y="150" font-size="16" fill="{MUTED}">{dl}</text>
<path d="M0 {H-64.5}H{cw}" stroke="{RULE['white']}"/>
<g transform="translate(32,{H-41})"><path d="{STAR}" fill="{LIME}" stroke="{ON_LIME}" stroke-width="1.2" stroke-linejoin="round"/></g>
<text x="58" y="{H-27}" font-size="15" font-weight="600" fill="{INK}">{fmt(n)} stars</text>
<text x="{cw-32}" y="{H-27}" class="lb" fill="{MUTED}" text-anchor="end">{esc(repo.upper())}</text>
</svg>''')

# ---- recent activity and releases: the repos I committed to last, and the newest release among the repos I work on ----
repos = gql('''{ user(login:"%s"){
  contributed: repositoriesContributedTo(first:50, privacy:PUBLIC, includeUserRepositories:true, contributionTypes:[COMMIT, PULL_REQUEST]){
    nodes{ nameWithOwner isFork latestRelease{ tagName publishedAt } } } } }''' % LOGIN)['user']['contributed']['nodes']
repos = [r for r in repos if not r['isFork']]
when = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00')).date()
def ago(d):
    n = (today - d).days
    if n < 1: return 'today'
    if n < 30: return f'{n} day{"s" if n > 1 else ""} ago'
    m = n // 30
    return f'{m} month{"s" if m > 1 else ""} ago'

def ellipsize(text, size, width, weight=400):
    if tw(text, size, weight) <= width: return text
    while text and tw(text + '…', size, weight) > width: text = text[:-1]
    return text.rstrip(' ,.') + '…'

def ruled_list(name, label, title, rows, alt, tone='white'):
    """Eyebrow and title in the first column; one ruled row per item over the other two."""
    out, y = '', 24
    for i, (head, sub, side) in enumerate(rows):
        rule = f'<path d="M400 {y+.5}H{W}" stroke="{RULE[tone]}"/>' if i else ''
        out += f'''<g class="in" style="animation-delay:{.05 + i*.04:.2f}s">{rule}
<path d="M447 {y+24}h6l-5.2 16h-6z" fill="{LIME}"/>
<text x="472" y="{y+38}" font-size="17" font-weight="600" fill="{INK}">{esc(head)}</text>
<text x="{W-40}" y="{y+38}" font-size="14" fill="{MUTED}" text-anchor="end">{esc(side)}</text>
<text x="472" y="{y+62}" font-size="15" fill="{MUTED}">{esc(sub)}</text></g>'''
        y += 84
    h = max(y + 24, 300)
    tl = ''.join(f'<tspan x="40" dy="{0 if j == 0 else 44}">{esc(l)}</tspan>' for j, l in enumerate(wrap(title, 40, 320, 600)))
    write(name, HEAD.format(w=W, h=h, a=alt, css='') + frame(h, tone, first_only=True) + f'''
{eyebrow(40, 60, label)}
<text y="120" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in">{tl}</text>
<text x="40" y="{h-40}" font-size="14" fill="{MUTED}">{stamp}</text>
{out}
</svg>''')

byrepo = gql('''{ user(login:"%s"){ contributionsCollection{ commitContributionsByRepository(maxRepositories:25){
  repository{ nameWithOwner description isPrivate isFork } contributions(first:1, orderBy:{field:OCCURRED_AT, direction:DESC}){ nodes{ occurredAt } } } } } }''' % LOGIN)['user']['contributionsCollection']['commitContributionsByRepository']
active = sorted(({**c['repository'], 'at': c['contributions']['nodes'][0]['occurredAt']} for c in byrepo
                 if not c['repository']['isPrivate'] and not c['repository']['isFork'] and c['repository']['nameWithOwner'] != f'{LOGIN}/{LOGIN}'),
                key=lambda r: r['at'], reverse=True)[:5]
ruled_list('activity', 'Recent activity', 'Where I committed last',
  [(r['nameWithOwner'], ellipsize(re.sub(r':[a-z0-9_+-]+:\s*', '', r['description'] or ''), 15, 680), ago(when(r['at']))) for r in active],
  'Recent activity: ' + '; '.join(f"{r['nameWithOwner']} ({ago(when(r['at']))})" for r in active) + '.')

released = sorted((r for r in repos if r['latestRelease']), key=lambda r: r['latestRelease']['publishedAt'], reverse=True)[:5]
ruled_list('releases', 'Releases', 'Latest releases I worked on',
  [(r['nameWithOwner'], r['latestRelease']['tagName'], ago(when(r['latestRelease']['publishedAt']))) for r in released],
  'Latest releases: ' + '; '.join(f"{r['nameWithOwner']} {r['latestRelease']['tagName']} ({ago(when(r['latestRelease']['publishedAt']))})" for r in released) + '.',
  tone='plain')

# ---- sponsors: plain band; the scale in the title, what a sponsorship pays for and gets below it, the button in the first column ----
btn = 'SPONSOR ON GITHUB'
bw = int(tw(btn, 13, 600, .025) + 48 + 22)
title = wrap('120+ npm packages, 1.4M+ downloads a week, one maintainer.', 40, 720, 600)
body = wrap('Lunora, Visulima, packem and multi-semantic-release are open source, and I maintain them in my spare time. '
            'If your team ships with them, a sponsorship pays for the hours behind bug fixes, releases and issue replies.', 18, 720)
perks = wrap('From $25 a month, your company logo goes on anolilab.com/thanks. At $75, your issues get answered first.', 18, 720, 600)
fb = wrap("Not ready to sponsor? Tell me what works and what doesn't in an issue, or mail d.bannert@anolilab.de.", 15, 320)
lines = lambda ls, x, step: ''.join(f'<tspan x="{x}" dy="{0 if j == 0 else step}">{esc(l)}</tspan>' for j, l in enumerate(ls))
by = 104 + 46 * (len(title) - 1) + 52
py = by + 30 * (len(body) - 1) + 44
H = max(py + 30 * (len(perks) - 1) + 56, 360)
write('sponsors', HEAD.format(w=W, h=H, a="120+ npm packages, 1.4M+ downloads a week, one maintainer. Lunora, Visulima, packem and multi-semantic-release are open source and maintained in my spare time. From $25 a month, your company logo goes on anolilab.com/thanks; at $75, your issues get answered first. Sponsor on GitHub.", css='') + frame(H, 'plain', first_only=True) + f'''
{eyebrow(40, 60, 'Sponsors')}
<text y="{H - 88 - 32 - 24 * (len(fb) - 1)}" font-size="15" fill="{MUTED}" class="in" style="animation-delay:.1s">{lines(fb, 40, 24)}</text>
<g class="in" style="animation-delay:.1s"><rect x="40" y="{H-88}" width="{bw}" height="48" fill="{LIME}"/>
<text x="64" y="{H-59}" font-size="13" font-weight="600" letter-spacing=".33" fill="{ON_LIME}">{btn}</text>{arrow(40 + bw - 34, H-59, 10, ON_LIME)}</g>
<text y="104" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in">{lines(title, 440, 46)}</text>
<text y="{by}" font-size="18" fill="{MUTED}" class="in" style="animation-delay:.05s">{lines(body, 440, 30)}</text>
<text y="{py}" font-size="18" font-weight="600" fill="{INK}" class="in" style="animation-delay:.1s">{lines(perks, 440, 30)}</text>
</svg>''')

# ---- now: what I'm on, as ruled rows over the second and third column ----
NOW = ['Lunora, a type-safe, real-time backend on your own Cloudflare account',
       'Visulima, 60+ TypeScript packages for Node.js',
       'vis, Rust-backed tooling: task runner, MCP server, secret scanner, terminal UI',
       'Neore, an AI chat app on React, TanStack Start and Lunora',
       'Lanthari, website checks with history and alerts',
       'Web and AI products for startups at Anolilab']
rows, y = '', 104
for i, t in enumerate(NOW):
    rows += f'''<g class="in" style="animation-delay:{.05 + i*.05:.2f}s"><path d="M400 {y+.5}H{W}" stroke="{RULE['white']}"/>
<path d="M447 {y+28}h6l-5.2 16h-6z" fill="{LIME}"/><text x="472" y="{y+43}" font-size="19" fill="{INK}">{esc(t)}</text></g>'''
    y += 66
H = y + 40
write('now', HEAD.format(w=W, h=H, a='Now: ' + '. '.join(NOW) + '.', css='') + frame(H, 'white', first_only=True) + f'''
{eyebrow(40, 60, 'Now')}
<text x="440" y="70" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in">What I'm building</text>
<text x="40" y="{H-40}" font-size="14" fill="{MUTED}">Open source and client work</text>
{rows}
</svg>''')

# ---- callout: black band with the one lime action ----
H = 360
head = ['You talk to the developer', 'who writes your code.']
btn = 'BOOK A FREE CALL'
bw = int(tw(btn, 13, 600, .025) + 48 + 22)
write('callout', HEAD.format(w=W, h=H, a='Anolilab: you talk to the developer who writes your code. Web and AI products for startups and small teams. Book a free call.', css='') + frame(H, 'black', first_only=True) + f'''
{eyebrow(40, 60, 'Work with me', fill=ON_BLACK)}
<text y="150" font-size="16" fill="{ON_BLACK}" fill-opacity=".7" class="in" style="animation-delay:.05s">{''.join(f'<tspan x="40" dy="{0 if j == 0 else 26}">{esc(l)}</tspan>' for j, l in enumerate(wrap('Anolilab is my one-person studio for web, app and AI development. Startups and small teams in Germany, mostly.', 16, 320)))}</text>
<g class="in" style="animation-delay:.1s"><rect x="40" y="{H-88}" width="{bw}" height="48" fill="{LIME}"/>
<text x="64" y="{H-59}" font-size="13" font-weight="600" letter-spacing=".33" fill="{ON_LIME}">{btn}</text>{arrow(40 + bw - 34, H-59, 10, ON_LIME)}</g>
<text x="440" y="{H - 40 - 70}" font-size="64" font-weight="600" letter-spacing="-2.6" fill="{ON_BLACK}" class="in">{head[0]}</text>
<text x="440" y="{H - 40}" font-size="64" font-weight="600" letter-spacing="-2.6" fill="{ON_BLACK}" class="in" style="animation-delay:.05s">{head[1]}</text>
</svg>''')

print('drawn', today, '| last year:', cal['totalContributions'], '| top month:', full[bk], '| stars:', {k: v['stargazerCount'] for k, v in stars.items()})
