"""Gera assets/header.svg e assets/atividade.svg (contribuições reais via API do GitHub).

    pip install fonttools
    GITHUB_TOKEN=... python tools/gerar.py      (sem token, usa `gh auth token`)

A Action .github/workflows/perfil.yml roda isto a cada 6 horas e só faz commit
quando algo mudou. Fontes embutidas: Chakra Petch e Share Tech Mono (SIL OFL).
"""
import base64, html, io, json, os, re, subprocess, urllib.request
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

USUARIO = "KevsCosta"
TITULO = "KevsCosta"
SUBTITULO = "sistemas de informação · segurança defensiva"

BG, BORDER, ACC, TXT, SOFT, DIM = "#05080c", "#173039", "#2cc5d8", "#e6edf3", "#a9b6bf", "#5f707b"

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "assets"
FILES = {"Head": ROOT / "fonts/ChakraPetch-Bold.ttf", "Mono": ROOT / "fonts/ShareTechMono.ttf"}
_fonts = {k: TTFont(v, recalcTimestamp=False) for k, v in FILES.items()}


# ------------------------------------------------------------------ dados
def _api(path, body=None):
    token = os.environ.get("GITHUB_TOKEN") or subprocess.run(
        ["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    req = urllib.request.Request(
        f"https://api.github.com/{path}",
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {token}", "User-Agent": "perfil-svg"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def coletar():
    q = """query($u:String!){ user(login:$u){ contributionsCollection{ restrictedContributionsCount
          contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }"""
    cc = _api("graphql", {"query": q, "variables": {"u": USUARIO}})["data"]["user"]["contributionsCollection"]
    weeks = [[(d["date"], d["contributionCount"]) for d in w["contributionDays"]] for w in cc["contributionCalendar"]["weeks"]]
    return {
        "weeks": weeks,
        "total": cc["contributionCalendar"]["totalContributions"],
        "private": cc["restrictedContributionsCount"],
        "active": sum(1 for w in weeks for _, n in w if n),
    }


# ------------------------------------------------------------------ svg
def adv(font, text, size):
    f = _fonts[font]
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    return sum(hmtx[cmap.get(ord(c), cmap[32])][0] for c in text) * size / f["head"].unitsPerEm


def face(name, text):
    opts = subset.Options()
    opts.flavor, opts.layout_features, opts.name_IDs = "woff", ["kern", "liga"], ["*"]
    font = TTFont(FILES[name], recalcTimestamp=False)
    s = subset.Subsetter(opts)
    s.populate(text=text + " ")
    s.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    return f"@font-face{{font-family:'{name}';src:url(data:font/woff;base64,{base64.b64encode(buf.getvalue()).decode()}) format('woff')}}"


def svg(name, w, h, body):
    visible = html.unescape(re.sub(r"<[^>]+>", " ", body))
    used = [f for f in FILES if re.search(rf'class="{f[0].lower()}[" ]', body)]
    doc = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<defs><style>{"".join(face(f, visible) for f in used)}
.h{{font-family:'Head',sans-serif;font-weight:700}} .m{{font-family:'Mono',monospace;letter-spacing:1.5px}}
@keyframes blink{{50%{{opacity:0}}}} .blink{{animation:blink 1.1s steps(1) infinite}}</style></defs>
{body}
</svg>"""
    path = OUT / name
    changed = not path.exists() or path.read_text(encoding="utf-8") != doc
    path.write_text(doc, encoding="utf-8")
    print(f"{name}: {len(doc.encode()) // 1024} KB{'' if changed else ' (sem mudança)'}")


def header():
    W, H, x, y = 1000, 150, 40, 84
    tw = adv("Head", TITULO, 56)
    svg("header.svg", W, H, f"""
<rect width="{W}" height="{H}" fill="{BG}"/>
<path d="M10 30V10H30 M{W-30} 10H{W-10}V30 M{W-10} {H-30}V{H-10}H{W-30} M30 {H-10}H10V{H-30}" fill="none" stroke="{ACC}" stroke-width="1.5" opacity=".7"/>
<text class="h" x="{x}" y="{y}" font-size="56" fill="{TXT}">{html.escape(TITULO)}</text>
<rect class="blink" x="{x+tw+6:.1f}" y="{y-6}" width="26" height="6" fill="{ACC}"/>
<text class="m" x="{x+2}" y="{y+34}" font-size="13" fill="{DIM}">{html.escape(SUBTITULO)}</text>
""")


def atividade(d):
    W, cell, gap = 1000, 13, 3
    weeks = d["weeks"][-53:]
    gw = len(weeks) * (cell + gap) - gap
    gx, gy = (W - gw) / 2, 64
    H = gy + 7 * (cell + gap) + 10
    counts = sorted(n for wk in weeks for _, n in wk if n)
    cuts = [counts[int(len(counts) * q)] for q in (.25, .5, .75)] if counts else [1, 2, 3]
    ops = [0, .28, .5, .75, 1]
    meses = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
    parts, last = [], None
    for i, wk in enumerate(weeks):
        for j, (_, n) in enumerate(wk):
            lv = 0 if not n else 1 + sum(n > c for c in cuts)
            fill = f'fill="{BORDER}" fill-opacity=".6"' if not lv else f'fill="{ACC}" fill-opacity="{ops[lv]}"'
            parts.append(f'<rect x="{gx + i*(cell+gap):.1f}" y="{gy + j*(cell+gap)}" width="{cell}" height="{cell}" {fill}/>')
        m = int(wk[0][0][5:7])
        if m != last and i < len(weeks) - 2:
            parts.append(f'<text class="m" x="{gx + i*(cell+gap):.1f}" y="{gy-10}" font-size="10" fill="{DIM}">{meses[m-1]}</text>')
            last = m
    pct = round(100 * d["private"] / d["total"]) if d["total"] else 0
    resumo = f"{d['total']} contribuições no último ano · {d['active']} dias ativos · {pct}% em repositórios privados"
    svg("atividade.svg", W, H, f"""
<rect width="{W}" height="{H}" fill="{BG}"/>
<text class="m" x="{gx:.1f}" y="26" font-size="12" fill="{SOFT}">{html.escape(resumo)}</text>
{''.join(parts)}
""")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    header()
    atividade(coletar())
