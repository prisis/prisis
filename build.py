# Inlines a subset of Onest (the anolilab.com typeface, SIL Open Font License) into each SVG, so GitHub shows the real type.
# Run: python build.py (needs fonttools + brotli). Reads src/*.svg, writes img/*.svg
import base64, glob, io, os, re
from fontTools import subset
from fontTools.ttLib import TTFont
os.makedirs('img', exist_ok=True)

def face(text):
    f = TTFont(os.path.join('fonts', 'Onest.woff2'))
    s = subset.Subsetter(subset.Options(flavor='woff2', layout_features=['kern']))
    s.populate(text=text); s.subset(f)
    b = io.BytesIO(); f.flavor = 'woff2'; f.save(b)
    return "@font-face{font-family:'Onest';src:url(data:font/woff2;base64,%s) format('woff2');font-weight:100 900}" % base64.b64encode(b.getvalue()).decode()

for src in sorted(glob.glob('src/*.svg')):
    svg = open(src).read()
    body = re.sub(r'<style>.*?</style>', '', svg, flags=re.S)
    text = ''.join(re.findall(r'>([^<>]+)<', body)).replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>') + ' '
    svg = svg.replace('/*FONTS*/', face(text))
    out = 'img/' + os.path.basename(src)
    open(out, 'w').write(svg)
    print(out, round(len(svg) / 1024), 'KB')
