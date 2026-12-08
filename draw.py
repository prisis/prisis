# Draws the cards of the profile README in the anolilab.com style: ruled thirds, paper, white and black bands, square
# edges, Onest 600 and one lime accent. It fetches the live GitHub numbers once, draws every card in a light and a dark
# theme with a subset of Onest embedded, writes them to img/ and writes README.md from the same card list.
# Run: GH_TOKEN=... python draw.py (needs fonttools and brotli, see requirements.txt). A GitHub Action runs it hourly.
import base64, datetime as dt, html, io, json, os, re, subprocess, urllib.request
from collections import defaultdict, namedtuple
from fontTools import subset
from fontTools.ttLib import TTFont

LOGIN = 'prisis'
W = 1200
FONT = os.path.join('fonts', 'Onest.woff2')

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
SHADES = [(tok('heat1'), tok('heat1-fg')), (tok('heat2'), tok('heat2-fg')), (LIME, ON_LIME), (tok('heat4'), tok('heat4-fg'))]

# A card is one SVG (with colour tokens), its alt text, and where it links in the README.
Card = namedtuple('Card', 'name svg alt href')

# ---- text ----
# Widths from the font itself, so buttons and wrapped lines fit. hmtx holds the default (400) instance; 600 runs wider.
_font = TTFont(FONT)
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

def ellipsize(text, size, width, weight=400):
    if tw(text, size, weight) <= width: return text
    while text and tw(text + '…', size, weight) > width: text = text[:-1]
    return text.rstrip(' ,.') + '…'

esc = lambda s: s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
attr = lambda s: esc(s).replace('"', '&quot;')
fmt = lambda n: f'{n:,}'

def tspans(lines, x, step):
    return ''.join(f'<tspan x="{x}" dy="{0 if j == 0 else step}">{esc(l)}</tspan>' for j, l in enumerate(lines))

# ---- shapes ----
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
def svg(w, h, alt, body, css=''):
    return HEAD.format(w=w, h=h, a=attr(alt), css=css) + body + '\n</svg>'

def card(name, w, h, alt, body, href=None, css=''):
    """The alt text is the SVG's aria-label and the README's alt, so the two cannot drift apart."""
    return Card(name, svg(w, h, alt, body, css), alt, href)

def frame(h, tone, cols=2):
    """A band with the container's outer rules and, like RuledSection, a rule at one third (cols=1) or at both (cols=2)."""
    r = RULE[tone]
    s = f'<rect width="{W}" height="{h}" fill="{BG[tone]}"/><rect x=".5" y=".5" width="{W-1}" height="{h-1}" fill="none" stroke="{r}"/>'
    if cols: s += '<path d="' + ''.join(f'M{400 * k + .5} 0V{h}' for k in range(1, cols + 1)) + f'" stroke="{r}"/>'
    return s

def mark(x, y, h=16):
    """The three lime bars from the logo, leaning 18°, as the eyebrow's brand mark; y is the baseline."""
    lean, out = h * 0.325, ''
    for i, op in enumerate((1, 1, .5)):
        fade = f' opacity="{op}"' if op < 1 else ''
        out += f'<path d="M{x + i*10 + lean:.1f} {y-h}h6l{-lean:.1f} {h}h-6z" fill="{LIME}"{fade}/>'
    return out

def eyebrow(x, y, label, fill=INK):
    return f'<g class="in">{mark(x, y + 1)}<text x="{x + 40}" y="{y}" class="lb" fill="{fill}">[ {esc(label.upper())} ]</text></g>'

def arrow(x, y, size, fill):
    """The up-right link arrow, drawn so it does not depend on the font's glyph set; (x, y) is its bottom left."""
    s = size
    return f'<path d="M{x} {y}L{x+s} {y-s}M{x+s*.3:.1f} {y-s}H{x+s}V{y-s*.7:.1f}" stroke="{fill}" stroke-width="{max(1.6, s/7):.1f}" fill="none" stroke-linecap="square"/>'

def button(x, y, label, hot):
    """A square 48px button with an uppercase label and the arrow; lime for the one action, black otherwise."""
    t = label.upper()
    bw = int(tw(t, 13, 600, .025) + 48 + 22)
    fg, bg = (ON_LIME, LIME) if hot else (ON_BLACK, BLACK)
    return (f'<rect x="{x}" y="{y}" width="{bw}" height="48" fill="{bg}"/>'
            f'<text x="{x + 24}" y="{y + 29}" font-size="13" font-weight="600" letter-spacing=".33" fill="{fg}">{esc(t)}</text>'
            + arrow(x + bw - 34, y + 29, 10, fg)), bw

def ruled_row(y, tone, head, sub=None, side=None, rule=True):
    """One row over the second and third column: a rule on top, the lime slash, the text; with sub and side, two lines."""
    top = f'<path d="M400 {y+.5}H{W}" stroke="{RULE[tone]}"/>' if rule else ''
    if sub is None:
        return top + f'<path d="M447 {y+28}h6l-5.2 16h-6z" fill="{LIME}"/><text x="472" y="{y+43}" font-size="19" fill="{INK}">{esc(head)}</text>'
    return top + f'''<path d="M447 {y+24}h6l-5.2 16h-6z" fill="{LIME}"/>
<text x="472" y="{y+38}" font-size="17" font-weight="600" fill="{INK}">{esc(head)}</text>
<text x="{W-40}" y="{y+38}" font-size="14" fill="{MUTED}" text-anchor="end">{esc(side)}</text>
<text x="472" y="{y+62}" font-size="15" fill="{MUTED}">{esc(sub)}</text>'''

# The logo bars band, from src/lib/brand-bars.ts on anolilab.com.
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

# ---- data ----
PROJECTS = [('lunora', 'anolilab/lunora', 'Lunora', 'Type-safe, real-time backend on your own Cloudflare account: Workers, Durable Objects, D1, R2.'),
            ('visulima', 'visulima/visulima', 'Visulima', '60+ TypeScript packages for Node.js, incl. packem (bundler) and vis-mcp (MCP server for coding agents).'),
            ('msr', 'anolilab/semantic-release', 'multi-semantic-release', 'semantic-release for monorepos. One command versions and publishes every package that changed.')]
NOW = ['Lunora, a type-safe, real-time backend on your own Cloudflare account',
       'Visulima, 60+ TypeScript packages for Node.js',
       'vis, Rust-backed tooling: task runner, MCP server, secret scanner, terminal UI',
       'Neore, an AI chat app on React, TanStack Start and Lunora',
       'Lanthari, website checks with history and alerts',
       'Web and AI products for startups at Anolilab']

def fetch():
    """Everything the cards show from GitHub, in one query."""
    token = os.environ.get('GH_TOKEN') or subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True).stdout.strip()
    stars = ' '.join(f'{key}: repository(owner:"{repo.split("/")[0]}", name:"{repo.split("/")[1]}"){{ stargazerCount }}' for key, repo, *_ in PROJECTS)
    query = '''{ %s user(login:"%s"){
      contributionsCollection{
        contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } }
        commitContributionsByRepository(maxRepositories:25){
          repository{ nameWithOwner description isPrivate isFork }
          contributions(first:1, orderBy:{field:OCCURRED_AT, direction:DESC}){ nodes{ occurredAt } } } }
      contributed: repositoriesContributedTo(first:50, privacy:PUBLIC, includeUserRepositories:true, contributionTypes:[COMMIT, PULL_REQUEST]){
        nodes{ nameWithOwner isFork latestRelease{ tagName publishedAt } } } } }''' % (stars, LOGIN)
    req = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': query}).encode(),
                                 {'Authorization': f'bearer {token}', 'User-Agent': 'profile-readme'})
    res = json.load(urllib.request.urlopen(req))
    if res.get('errors'): raise SystemExit(f'GitHub GraphQL: {res["errors"]}')
    return res['data']

# ---- cards ----
def card_hero():
    H = 480
    intro = wrap("Full-stack & AI engineer from Germany. I build web and AI products, and the open-source tools other developers ship with.", 18, 320)
    name_w = tw('Daniel.', 120, 600, -.04)
    return card('hero', W, H, "Hi, I'm Daniel. Full-stack and AI engineer from Germany, founder of Anolilab. I build web and AI products, and the open-source tools other developers ship with.",
        frame(H, 'white') + f'''
<clipPath id="c3"><rect x="801" y="1" width="398" height="{H-2}"/></clipPath>
<g clip-path="url(#c3)" class="in" style="animation-delay:.15s"><g transform="translate(838,-190) scale(.62)">{band('prisis')}</g></g>
{eyebrow(40, 64, 'Anolilab — Daniel Bannert')}
<text y="{H - 40 - 30 * (len(intro) - 1) - 86}" font-size="18" fill="{MUTED}" class="in" style="animation-delay:.1s">{tspans(intro, 40, 30)}</text>
<text y="{H - 62}" class="lb in" fill="{INK}" style="animation-delay:.15s">{tspans(['120+ NPM PACKAGES', '1.4M+ DOWNLOADS A WEEK'], 40, 22)}</text>
<g class="in" style="animation-delay:.05s">
<text x="{W - 40}" y="{H - 150}" font-size="120" font-weight="600" letter-spacing="-4.8" fill="{INK}" text-anchor="end">Hi, I'm</text>
<rect x="{W - 40 - name_w - 8:.0f}" y="{H - 132}" width="{name_w + 22:.0f}" height="108" fill="{LIME}"/>
<text x="{W - 40}" y="{H - 40}" font-size="120" font-weight="600" letter-spacing="-4.8" fill="{ON_LIME}" text-anchor="end">Daniel.</text>
</g>''', 'https://anolilab.com')

def card_buttons():
    out = []
    for name, label, alt, href, hot in [('btn-site', 'anolilab.com', 'anolilab.com', 'https://anolilab.com', True),
                                        ('btn-linkedin', 'LinkedIn', 'LinkedIn', 'https://www.linkedin.com/in/danielbannert', False),
                                        ('btn-x', 'X @_prisis_', 'X @_prisis_', 'https://twitter.com/_prisis_', False),
                                        ('btn-sponsor', 'Sponsor', 'Sponsor me on GitHub', 'https://github.com/sponsors/prisis', False)]:
        body, bw = button(0, 0, label, hot)
        out.append(card(name, bw, 48, alt, body, href))
    return out

def card_stats(d):
    H = 330
    tiles = [(fmt(d.total), 'contributions in the last year', True),
             (fmt(d.months[d.busiest]), f'in my busiest month, {dt.date(*d.busiest, 1).strftime("%B %Y")}', False),
             (fmt(d.best_n), f'on my busiest day, {d.best_day.day} {d.best_day.strftime("%b %Y")}', False)]
    ts = ''
    for i, (big, small, hot) in enumerate(tiles):
        ts += f'''<g class="in" style="animation-delay:{.05 + i*.05:.2f}s"><rect x="{i*400 + 1}" y="104" width="{399 if i < 2 else 398}" height="{H-105}" fill="{LIME if hot else WHITE}"/>
<text x="{i*400 + 40}" y="232" font-size="88" font-weight="600" letter-spacing="-3.5" fill="{ON_LIME if hot else INK}">{big}</text>
<text x="{i*400 + 40}" y="{H-40}" font-size="16" fill="{ON_LIME if hot else MUTED}">{esc(small)}</text></g>'''
    return card('stats', W, H, f'On GitHub: {tiles[0][0]} contributions in the last year, {tiles[1][0]} in my busiest month, {tiles[2][0]} on my busiest day.',
        frame(H, 'plain') + f'''
<path d="M0 104.5H{W}" stroke="{RULE['plain']}"/>
{eyebrow(40, 60, 'On GitHub')}
<text x="{W-40}" y="60" font-size="14" fill="{MUTED}" text-anchor="end" class="in">{d.stamp}</text>
{ts}
<path d="M400.5 104V{H}M800.5 104V{H}" stroke="{RULE['plain']}"/>''')

def card_heatmap(d):
    """The last 26 weeks, one square per day, lime by quartile and black for the busiest days."""
    last = d.weeks[-26:]
    vals = sorted(n for w_ in last for _, n in w_ if n)
    cut = [vals[min(len(vals) - 1, int(len(vals) * f))] for f in (.25, .5, .75)] if vals else [1, 2, 3]
    P_, C_ = 43, 41
    gx = (W - (26 * P_ - 2)) / 2
    cells, labels, prev = [], [], None
    for ci, w_ in enumerate(last):
        x = gx + ci * P_
        # One label per column at most: the month of the column's first day, when it differs from the column before.
        if w_[0][0].month != prev:
            prev = w_[0][0].month
            labels.append(f'<text x="{x:.1f}" y="152" font-size="14" font-weight="600" fill="{MUTED}">{w_[0][0].strftime("%b")}</text>')
        for day, n in w_:
            y = 168 + ((day.weekday() + 1) % 7) * P_
            bg, fg = SHADES[sum(n > c for c in cut)] if n else (PAPER, None)
            cells.append(f'<rect x="{x:.1f}" y="{y}" width="{C_}" height="{C_}" fill="{bg}"/>' + (f'<text x="{x + C_/2:.1f}" y="{y + 25}" font-size="{12 if n < 100 else 11}" font-weight="600" fill="{fg}" text-anchor="middle">{n}</text>' if n else ''))
    six = sum(n for w_ in last for _, n in w_)
    H = 168 + 7 * P_ + 64
    legend = ''.join(f'<rect x="{W - 40 - 44 - 5*22 + k*22}" y="{H-46}" width="16" height="16" fill="{c}"' + (f' stroke="{RULE["white"]}"' if k == 0 else '') + '/>' for k, c in enumerate([PAPER] + [s[0] for s in SHADES]))
    return card('heatmap', W, H, f'{fmt(six)} contributions in the last 6 months, shown per day.', frame(H, 'white', cols=0) + f'''
{eyebrow(40, 60, 'Last 6 months')}
<text x="40" y="112" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in" style="animation-delay:.05s">{fmt(six)} contributions</text>
<text x="{W-40}" y="60" font-size="14" fill="{MUTED}" text-anchor="end" class="in">{d.stamp}</text>
<g class="in" style="animation-delay:.1s">{''.join(labels)}{''.join(cells)}</g>
<text x="40" y="{H-33}" font-size="14" fill="{MUTED}">Contributions per day</text>
<text x="{W - 40 - 44 - 5*22 - 10}" y="{H-33}" font-size="14" fill="{MUTED}" text-anchor="end">Less</text>{legend}<text x="{W-40}" y="{H-33}" font-size="14" fill="{MUTED}" text-anchor="end">More</text>''')

def card_months(d):
    """The last 12 months as square bars, the busiest one in lime."""
    top = max(d.months[k] for k in d.shown) or 1
    H, base = 420, 340
    bars = ''
    for i, k in enumerate(d.shown):
        n = d.months[k]; h = max(2, 180 * n / top); x = 40 + i * 93.3; y = base - h
        bars += f'''<rect x="{x+8:.1f}" y="{y:.1f}" width="77" height="{h:.1f}" fill="{LIME if k == d.busiest else INK}" class="bar" style="animation-delay:{.05 + i*.03:.2f}s"/>
<text x="{x+46.5:.1f}" y="{y-12:.1f}" font-size="15" font-weight="600" fill="{INK}" text-anchor="middle">{fmt(n)}</text>
<text x="{x+46.5:.1f}" y="{base+28}" font-size="14" fill="{MUTED}" text-anchor="middle">{dt.date(*k, 1).strftime("%b")}</text>''' + (f'<text x="{x+46.5:.1f}" y="{base+48}" font-size="12" fill="{MUTED}" text-anchor="middle">so far</text>' if k == d.current else '')
    # The range covers the finished months only; the current one is still filling up.
    finished = [d.months[k] for k in d.shown if k != d.current and d.months[k]]
    lo, hi = min(finished), d.months[d.busiest]
    return card('months', W, H, f'Contributions per month over the last 12 months, from {fmt(lo)} to {fmt(hi)}.',
        frame(H, 'plain', cols=0) + f'''
{eyebrow(40, 60, 'Last 12 months')}
<text x="40" y="112" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in" style="animation-delay:.05s">From {fmt(lo)} to {fmt(hi)} a month</text>
<path d="M40 {base+.5}H{W-40}" stroke="{RULE['plain']}"/>
{bars}''', css='.bar{transform-box:fill-box;transform-origin:bottom;animation:gr .3s cubic-bezier(.2,0,0,1) both}@keyframes gr{from{transform:scaleY(0)}}')

def card_projects(d):
    STAR = 'M8 .8l2.2 4.6 5 .7-3.6 3.5.9 5L8 12.2 3.5 14.6l.9-5L.8 6.1l5-.7z'
    cw, H, out = 400, 300, []
    for i, (key, repo, title, desc) in enumerate(PROJECTS):
        n = d.stars[key]
        tsz = 34 if tw(title, 34, 600) < cw - 64 else 26
        out.append(card(f'project-{key}', cw, H, f'{title}: {desc} {n} stars on GitHub.', f'''
<rect width="{cw}" height="{H}" fill="{WHITE}"/><path d="M{cw} .5H.5V{H-.5}H{cw}{f'M{cw-.5} 0V{H}' if i == len(PROJECTS) - 1 else ''}" fill="none" stroke="{RULE['plain']}"/>
<text x="32" y="52" class="lb" fill="{MUTED}">[ 0{i+1} ]</text>{arrow(cw - 46, 52, 14, INK)}
<text x="32" y="112" font-size="{tsz}" font-weight="600" letter-spacing="{-tsz*.03:.1f}" fill="{INK}">{esc(title)}</text>
<text y="150" font-size="16" fill="{MUTED}">{tspans(wrap(desc, 16, cw - 64), 32, 25)}</text>
<path d="M0 {H-64.5}H{cw}" stroke="{RULE['white']}"/>
<g transform="translate(32,{H-41})"><path d="{STAR}" fill="{LIME}" stroke="{ON_LIME}" stroke-width="1.2" stroke-linejoin="round"/></g>
<text x="58" y="{H-27}" font-size="15" font-weight="600" fill="{INK}">{fmt(n)} stars</text>
<text x="{cw-32}" y="{H-27}" class="lb" fill="{MUTED}" text-anchor="end">{esc(repo.upper())}</text>''', f'https://github.com/{repo}'))
    return out

def ruled_list(name, label, title, rows, alt, stamp, tone='white'):
    """Eyebrow and title in the first column; one two-line ruled row per item over the other two."""
    out, y = '', 24
    for i, (head, sub, side) in enumerate(rows):
        out += f'<g class="in" style="animation-delay:{.05 + i*.04:.2f}s">{ruled_row(y, tone, head, sub, side, rule=i > 0)}</g>'
        y += 84
    h = max(y + 24, 300)
    return card(name, W, h, alt, frame(h, tone, cols=1) + f'''
{eyebrow(40, 60, label)}
<text y="120" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in">{tspans(wrap(title, 40, 320, 600), 40, 44)}</text>
<text x="40" y="{h-40}" font-size="14" fill="{MUTED}">{stamp}</text>
{out}''', f'https://github.com/{LOGIN}?tab=repositories&sort=updated')

def card_activity(d):
    rows = [(r['name'], ellipsize(r['description'], 15, 680), d.ago(r['at'])) for r in d.active]
    return ruled_list('activity', 'Recent activity', 'Where I committed last', rows,
                      'Recent activity: ' + '; '.join(f'{name} ({side})' for name, _, side in rows) + '.', d.stamp)

def card_releases(d):
    rows = [(r['name'], r['tag'], d.ago(r['at'])) for r in d.released]
    return ruled_list('releases', 'Releases', 'Latest releases I worked on', rows,
                      'Latest releases: ' + '; '.join(f'{name} {tag} ({side})' for name, tag, side in rows) + '.', d.stamp, tone='plain')

def card_sponsors():
    title = wrap('120+ npm packages, 1.4M+ downloads a week, one maintainer.', 40, 720, 600)
    body = wrap('Lunora, Visulima, packem and multi-semantic-release are open source, and I maintain them in my spare time. '
                'If your team ships with them, a sponsorship pays for the hours behind bug fixes, releases and issue replies.', 18, 720)
    perks = wrap('From $25 a month, your company logo goes on anolilab.com/thanks. At $75, your issues get answered first.', 18, 720, 600)
    fb = wrap("Not ready to sponsor? Tell me what works and what doesn't in an issue, or mail d.bannert@anolilab.de.", 15, 320)
    by = 104 + 46 * (len(title) - 1) + 52
    py = by + 30 * (len(body) - 1) + 44
    H = max(py + 30 * (len(perks) - 1) + 56, 360)
    btn, _ = button(40, H - 88, 'Sponsor on GitHub', True)
    alt = ('120+ npm packages, 1.4M+ downloads a week, one maintainer. Lunora, Visulima, packem and multi-semantic-release are open source '
           'and maintained in my spare time. From $25 a month, your company logo goes on anolilab.com/thanks; at $75, your issues get answered first. Sponsor on GitHub.')
    return card('sponsors', W, H, alt, frame(H, 'plain', cols=1) + f'''
{eyebrow(40, 60, 'Sponsors')}
<text y="{H - 88 - 32 - 24 * (len(fb) - 1)}" font-size="15" fill="{MUTED}" class="in" style="animation-delay:.1s">{tspans(fb, 40, 24)}</text>
<g class="in" style="animation-delay:.1s">{btn}</g>
<text y="104" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in">{tspans(title, 440, 46)}</text>
<text y="{by}" font-size="18" fill="{MUTED}" class="in" style="animation-delay:.05s">{tspans(body, 440, 30)}</text>
<text y="{py}" font-size="18" font-weight="600" fill="{INK}" class="in" style="animation-delay:.1s">{tspans(perks, 440, 30)}</text>''', 'https://github.com/sponsors/prisis')

def card_sponsor_banner():
    """The banner on github.com/sponsors/prisis; not part of the README."""
    H = 460
    title = ['120+ npm packages,', '1.4M+ downloads a week,', 'one maintainer.']
    last_w = tw(title[-1], 64, 600, -.04)
    return card('sponsor-banner', W, H, '120+ npm packages, 1.4M+ downloads a week, one maintainer: Daniel Bannert, full-stack and AI engineer from Germany.',
        frame(H, 'white') + f'''
<clipPath id="c3"><rect x="801" y="1" width="398" height="{H-2}"/></clipPath>
<g clip-path="url(#c3)" class="in" style="animation-delay:.15s"><g transform="translate(838,-250) scale(.62)">{band('prisis-sponsors')}</g></g>
{eyebrow(40, 64, 'GitHub Sponsors')}
<text x="40" y="{H - 66}" font-size="24" font-weight="600" letter-spacing="-.5" fill="{INK}" class="in" style="animation-delay:.1s">Daniel Bannert</text>
<text x="40" y="{H - 40}" font-size="16" fill="{MUTED}" class="in" style="animation-delay:.1s">Full-stack &amp; AI engineer from Germany</text>
<g class="in" style="animation-delay:.05s">
<rect x="432" y="{H - 40 - 56}" width="{last_w + 4:.0f}" height="74" fill="{LIME}"/>
<text y="{H - 40 - 2 * 72}" font-size="64" font-weight="600" letter-spacing="-2.6" fill="{INK}">{tspans(title[:2], 440, 72)}</text>
<text x="440" y="{H - 40}" font-size="64" font-weight="600" letter-spacing="-2.6" fill="{ON_LIME}">{esc(title[-1])}</text>
</g>''')

def card_now():
    rows, y = '', 104
    for i, t in enumerate(NOW):
        rows += f'<g class="in" style="animation-delay:{.05 + i*.05:.2f}s">{ruled_row(y, "white", t)}</g>'
        y += 66
    H = y + 40
    return card('now', W, H, 'Now: ' + '. '.join(NOW) + '.', frame(H, 'white', cols=1) + f'''
{eyebrow(40, 60, 'Now')}
<text x="440" y="70" font-size="40" font-weight="600" letter-spacing="-1.6" fill="{INK}" class="in">What I'm building</text>
<text x="40" y="{H-40}" font-size="14" fill="{MUTED}">Open source and client work</text>
{rows}''')

def card_callout():
    H = 360
    btn, _ = button(40, H - 88, 'Book a free call', True)
    alt = 'Work with me at Anolilab: you talk to the developer who writes your code. Web and AI products for startups and small teams. Book a free call.'
    return card('callout', W, H, alt, frame(H, 'black', cols=1) + f'''
{eyebrow(40, 60, 'Work with me', fill=ON_BLACK)}
<text y="150" font-size="16" fill="{ON_BLACK}" fill-opacity=".7" class="in" style="animation-delay:.05s">{tspans(wrap('Anolilab is my one-person studio for web, app and AI development. Startups and small teams in Germany, mostly.', 16, 320), 40, 26)}</text>
<g class="in" style="animation-delay:.1s">{btn}</g>
<text x="440" y="{H - 40 - 70}" font-size="64" font-weight="600" letter-spacing="-2.6" fill="{ON_BLACK}" class="in">You talk to the developer</text>
<text x="440" y="{H - 40}" font-size="64" font-weight="600" letter-spacing="-2.6" fill="{ON_BLACK}" class="in" style="animation-delay:.05s">who writes your code.</text>''', 'https://anolilab.com/contact')

class Data:
    """The fetched numbers, shaped the way the cards read them."""
    def __init__(self, raw):
        user = raw['user']; cc = user['contributionsCollection']; cal = cc['contributionCalendar']
        self.weeks = [[(dt.date.fromisoformat(x['date']), x['contributionCount']) for x in w_['contributionDays']] for w_ in cal['weeks']]
        days = [x for w_ in self.weeks for x in w_]
        self.today = days[-1][0]
        self.total = cal['totalContributions']
        self.stamp = f'Updated {self.today.day} {self.today.strftime("%b %Y")}'
        self.months = defaultdict(int)
        for day, n in days: self.months[(day.year, day.month)] += n
        self.current = (self.today.year, self.today.month)
        # The calendar reaches back about 53 weeks, into a 13th month; the cards only talk about the 12 they show.
        self.shown = sorted(self.months)[-12:]
        self.busiest = max((k for k in self.shown if k != self.current), key=self.months.get)
        self.best_day, self.best_n = max(((day, n) for day, n in days if day > self.today - dt.timedelta(days=365)), key=lambda x: x[1])
        self.stars = {key: raw[key]['stargazerCount'] for key, *_ in PROJECTS}
        when = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00')).date()
        own = lambda r: not r['isFork'] and r['nameWithOwner'] != f'{LOGIN}/{LOGIN}'
        self.active = sorted(({'name': c['repository']['nameWithOwner'], 'at': when(c['contributions']['nodes'][0]['occurredAt']),
                               'description': re.sub(r':[a-z0-9_+-]+:\s*', '', c['repository']['description'] or '')}
                              for c in cc['commitContributionsByRepository'] if not c['repository']['isPrivate'] and own(c['repository'])),
                             key=lambda r: r['at'], reverse=True)[:5]
        self.released = sorted(({'name': r['nameWithOwner'], 'tag': r['latestRelease']['tagName'], 'at': when(r['latestRelease']['publishedAt'])}
                                for r in user['contributed']['nodes'] if r['latestRelease'] and not r['isFork']),
                               key=lambda r: r['at'], reverse=True)[:5]

    def ago(self, day):
        n = (self.today - day).days
        if n < 1: return 'today'
        if n < 30: return f'{n} day{"s" if n > 1 else ""} ago'
        m = n // 30
        return f'{m} month{"s" if m > 1 else ""} ago'

# ---- output ----
def font_face(svg_text):
    """A woff2 subset of Onest with just the glyphs this card uses. The timestamp stays fixed, so a redraw with the same
    text gives the same bytes and the Action commits nothing."""
    body = re.sub(r'<style>.*?</style>', '', svg_text, flags=re.S)
    text = html.unescape(''.join(re.findall(r'>([^<>]+)<', body))) + ' '
    f = TTFont(FONT, recalcTimestamp=False)
    s = subset.Subsetter(subset.Options(flavor='woff2', layout_features=['kern']))
    s.populate(text=text); s.subset(f)
    b = io.BytesIO(); f.flavor = 'woff2'; f.save(b)
    return "@font-face{font-family:'Onest';src:url(data:font/woff2;base64,%s) format('woff2');font-weight:100 900}" % base64.b64encode(b.getvalue()).decode()

def picture(card, size):
    img = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="img/{card.name}-dark.svg">'
           f'<img src="img/{card.name}.svg" {size} alt="{attr(card.alt)}"></picture>')
    return f'<a href="{attr(card.href)}">{img}</a>' if card.href else img

def readme(c):
    blocks = [picture(c['hero'], 'width="100%"'),
              '<p align="center">\n' + '\n'.join('  ' + picture(c[n], 'height="40"') for n in ['btn-site', 'btn-linkedin', 'btn-x', 'btn-sponsor']) + '\n</p>',
              *(picture(c[n], 'width="100%"') for n in ['stats', 'heatmap', 'months', 'now', 'callout', 'activity', 'releases']),
              '<p>' + ''.join(picture(c[f'project-{key}'], 'width="33.33%"') for key, *_ in PROJECTS) + '</p>',
              picture(c['sponsors'], 'width="100%"'),
              '<p align="center"><sub>Drawn in the <a href="https://anolilab.com">anolilab.com</a> style · redrawn by a GitHub Action · '
              '<a href="mailto:d.bannert@anolilab.de">d.bannert@anolilab.de</a></sub></p>']
    return '<!-- Generated by draw.py; edit the cards there. -->\n' + '\n\n'.join(blocks) + '\n'

def main():
    d = Data(fetch())
    cards = [card_hero(), *card_buttons(), card_stats(d), card_heatmap(d), card_months(d), card_now(), card_callout(),
             card_activity(d), card_releases(d), *card_projects(d), card_sponsors(), card_sponsor_banner()]
    # Everything is drawn before anything is written, so a failed fetch or card leaves img/ and README.md as they were.
    files = {}
    for card in cards:
        face = font_face(card.svg)
        for suffix, colours in THEMES.items():
            out = card.svg.replace('/*FONTS*/', face)
            for key, value in colours.items(): out = out.replace(tok(key), value)
            files[f'img/{card.name}{suffix}.svg'] = out
    files['README.md'] = readme({card.name: card for card in cards})
    os.makedirs('img', exist_ok=True)
    for path, text in files.items(): open(path, 'w').write(text)
    print('drawn', d.today, '| last year:', d.total, '| busiest month:', d.months[d.busiest], '| stars:', d.stars)

if __name__ == '__main__':
    main()
