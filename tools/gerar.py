"""Gera os SVGs do perfil (pasta assets/).

    pip install fonttools
    python tools/gerar.py

Os textos ficam todos aqui em cima: mude e rode de novo.
As fontes são embutidas nos SVGs (Chakra Petch e Share Tech Mono, SIL OFL).
"""
import base64, html, io, re
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

# ------------------------------------------------------------------ TEXTOS
NOME = "Keven Costa"
SUBTITULO = "Sistemas de Informação. Cibersegurança, hardware e código."
CHIPS = ["SEC", "HARDWARE", "FRONT-END"]
TELEMETRIA = [  # (rótulo, valor, destaque)
    ("STATUS", "ACTIVE", True),
    ("FOCO", "CIBERSEGURANÇA", False),
    ("STACK", "8 MÓDULOS", False),
    ("PROJETOS", "1 ONLINE", False),
    ("APRENDENDO", "JAVA · C · PY", False),
    ("UPTIME", "DESDE 2025", False),
]
WHOAMI = [
    "Estudante de Sistemas",
    "de Informação.",
    "",
    "Curto entender como as",
    "coisas funcionam por dentro,",
    "e como elas quebram.",
]
STACK = [  # (nome, nível 1-4, status)
    ("HTML / CSS", 4, "ATIVO"), ("JAVASCRIPT", 4, "ATIVO"), ("GIT", 4, "ATIVO"), ("FIGMA", 3, "ATIVO"),
    ("JAVA", 2, "ESTUDO"), ("C", 2, "ESTUDO"), ("PYTHON", 2, "ESTUDO"), ("ARDUINO", 2, "ESTUDO"),
]
FOCO = [
    ("CIBERSEGURANÇA", "redes, vulnerabilidades, defesa"),
    ("HARDWARE", "arduino, sensores, protoboard"),
    ("FRONT-END", "interface com cara própria"),
]
PROJETO = {
    "nome": "Kev's Mercado",
    "desc": ["Loja de hortifrúti e empório numa página só:",
             "catálogo, sacola, checkout e painel admin."],
    "tags": ["HTML", "CSS", "JAVASCRIPT", "LOCALSTORAGE"],
    "ficha": [("HOST", "GITHUB PAGES"), ("FRAMEWORK", "NENHUM"), ("DADOS", "LOCALSTORAGE"), ("TELAS", "7")],
}

# ------------------------------------------------------------------ ESTILO
BG, PANEL, BORDER = "#05080c", "#0a1117", "#173039"
ACC, TXT, SOFT, DIM, ALERT = "#2cc5d8", "#e6edf3", "#a9b6bf", "#5f707b", "#ff4d5e"

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "assets"
FILES = {"Head": ROOT / "fonts/ChakraPetch-Bold.ttf", "Body": ROOT / "fonts/ChakraPetch-Regular.ttf",
         "Mono": ROOT / "fonts/ShareTechMono.ttf"}
_fonts = {k: TTFont(v) for k, v in FILES.items()}


def adv(font, text, size, spacing=0.0):
    f = _fonts[font]
    cmap, hmtx, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    return sum(hmtx[cmap.get(ord(c), cmap[32])][0] for c in text) * size / upm + spacing * max(len(text) - 1, 0)


def face(name, text):
    opts = subset.Options()
    opts.flavor, opts.layout_features, opts.name_IDs = "woff", ["kern", "liga"], ["*"]
    font = TTFont(FILES[name])
    s = subset.Subsetter(opts)
    s.populate(text=text + " 0123456789")
    s.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    return f"@font-face{{font-family:'{name}';src:url(data:font/woff;base64,{base64.b64encode(buf.getvalue()).decode()}) format('woff')}}"


def esc(s):
    return html.escape(s, quote=False)


def svg(name, w, h, body, css=""):
    visible = html.unescape(re.sub(r"<[^>]+>", " ", body))
    used = [f for f in FILES if re.search(rf'class="{f[0].lower()}[" ]', body)]
    for fn in used:
        miss = sorted({c for c in visible if not c.isspace() and ord(c) not in _fonts[fn].getBestCmap()})
        if miss:
            print(f"  ! {name}: {fn} sem glifo para {miss}")
    fonts = "".join(face(f, visible) for f in used)
    doc = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<defs><style>{fonts}
.h{{font-family:'Head',sans-serif;font-weight:700}} .b{{font-family:'Body',sans-serif}} .m{{font-family:'Mono',monospace;letter-spacing:2px}}
@keyframes blink{{50%{{opacity:0}}}} .blink{{animation:blink 1.1s steps(1) infinite}}
@keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:.3}}}} .pulse{{animation:pulse 2s ease-in-out infinite}}
@keyframes eq{{0%,100%{{transform:scaleY(.35)}}50%{{transform:scaleY(1)}}}}
.eq{{transform-box:fill-box;transform-origin:bottom;animation:eq 1.8s ease-in-out infinite}}
{css}</style>
<pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="{ACC}" stroke-opacity=".045"/></pattern>
</defs>
{body}
</svg>"""
    (OUT / name).write_text(doc, encoding="utf-8")
    print(f"{name}: {len(doc.encode()) // 1024} KB")


def brackets(x, y, w, h, l=14, op=".9"):
    p = (f"M{x} {y+l}V{y}H{x+l} M{x+w-l} {y}H{x+w}V{y+l} "
         f"M{x+w} {y+h-l}V{y+h}H{x+w-l} M{x+l} {y+h}H{x}V{y+h-l}")
    return f'<path d="{p}" fill="none" stroke="{ACC}" stroke-width="1.5" opacity="{op}"/>'


def panel(x, y, w, h, title=None, right=None):
    out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{PANEL}" stroke="{BORDER}"/>'
    if title:
        out += f'<text class="m" x="{x+18}" y="{y+28}" font-size="11" fill="{ACC}">{esc(title)}</text>'
        out += f'<line x1="{x+18}" y1="{y+42}" x2="{x+w-18}" y2="{y+42}" stroke="{BORDER}"/>'
    if right:
        out += (f'<circle class="pulse" cx="{x+w-18-adv("Mono", right, 11, 2)-12:.1f}" cy="{y+24}" r="3.5" fill="{ACC}"/>'
                f'<text class="m" x="{x+w-18}" y="{y+28}" font-size="11" fill="{ACC}" text-anchor="end">{esc(right)}</text>')
    return out


def spark(x, y, n=7, w=4, gap=3, h=14, seed=0):
    bars = []
    for i in range(n):
        bars.append(f'<rect class="eq" x="{x+i*(w+gap)}" y="{y-h}" width="{w}" height="{h}" fill="{ACC}" '
                    f'style="animation-delay:-{((i*37+seed*13) % 17)/10:.1f}s"/>')
    return "".join(bars)


# ------------------------------------------------------------------ PEÇAS
def header():
    W, H = 1000, 300
    nx, ny = 48, 150
    name_w = adv("Head", NOME, 76)
    chips, cx = [], nx
    for c in CHIPS:
        cw = adv("Mono", c, 11, 2) + 24
        chips.append(f'<rect x="{cx}" y="214" width="{cw:.1f}" height="26" fill="none" stroke="{BORDER}"/>'
                     f'<text class="m" x="{cx+12}" y="231" font-size="11" fill="{SOFT}">{esc(c)}</text>')
        cx += cw + 10
    px, py, pw, ph = 648, 26, 304, 250
    rows = []
    for i, (lab, val, hi) in enumerate(TELEMETRIA):
        ry = py + 72 + i * 24
        rows.append(f'<text class="m" x="{px+18}" y="{ry}" font-size="11" fill="{DIM}">{esc(lab)}</text>'
                    f'<text class="m" x="{px+pw-18}" y="{ry}" font-size="11" fill="{ACC if hi else TXT}" text-anchor="end">{esc(val)}</text>')
    sy = py + 72 + len(TELEMETRIA) * 24 + 2
    body = f"""
<rect width="{W}" height="{H}" fill="{BG}"/>
<rect width="{W}" height="{H}" fill="url(#grid)"/>
<radialGradient id="glow" cx=".15" cy=".1" r=".7"><stop offset="0" stop-color="{ACC}" stop-opacity=".10"/><stop offset="1" stop-color="{ACC}" stop-opacity="0"/></radialGradient>
<rect width="{W}" height="{H}" fill="url(#glow)"/>
{brackets(14, 14, W-28, H-28, 22)}
<circle class="pulse" cx="{nx+4}" cy="76" r="4" fill="{ACC}"/>
<text class="m" x="{nx+18}" y="80" font-size="12" fill="{ACC}">KEVSCOSTA // ONLINE</text>
<text class="h" x="{nx}" y="{ny}" font-size="76" fill="{TXT}">{esc(NOME)}</text>
<rect class="blink" x="{nx+name_w+8:.1f}" y="{ny-8}" width="34" height="7" fill="{ACC}"/>
<text class="b" x="{nx}" y="{ny+42}" font-size="19" fill="{SOFT}">{esc(SUBTITULO)}</text>
{''.join(chips)}
{panel(px, py, pw, ph, "KEVS.SYS", "LIVE")}
{''.join(rows)}
<line x1="{px+18}" y1="{sy-6}" x2="{px+pw-18}" y2="{sy-6}" stroke="{BORDER}"/>
<text class="m" x="{px+18}" y="{sy+16}" font-size="11" fill="{DIM}">SINAL</text>
{spark(px+pw-18-12*7+3, sy+18, n=12, w=4, gap=3, h=16)}
"""
    svg("header.svg", W, H, body)


def painel():
    W, H = 1000, 300
    pw, gap, x0, y0, ph = 290, 16, 48, 14, 272
    xs = [x0 + i * (pw + gap) for i in range(3)]
    # 01 whoami
    p1 = panel(xs[0], y0, pw, ph, "01 / WHOAMI")
    for i, line in enumerate(WHOAMI):
        p1 += f'<text class="b" x="{xs[0]+18}" y="{y0+76+i*24}" font-size="16" fill="{TXT if i < 2 else SOFT}">{esc(line)}</text>'
    p1 += (f'<text class="m" x="{xs[0]+18}" y="{y0+ph-22}" font-size="12" fill="{ACC}">$ whoami</text>'
           f'<rect class="blink" x="{xs[0]+18+adv("Mono", "$ whoami", 12, 2)+6:.1f}" y="{y0+ph-32}" width="7" height="12" fill="{ACC}"/>')
    # 02 stack
    p2 = panel(xs[1], y0, pw, ph, "02 / STACK")
    for i, (nome, lvl, st) in enumerate(STACK):
        ry = y0 + 72 + i * 25
        ativo = st == "ATIVO"
        segs = "".join(f'<rect x="{xs[1]+pw-18-4*14+k*14}" y="{ry-9}" width="10" height="9" '
                       f'fill="{ACC if k < lvl and ativo else (SOFT if k < lvl else BORDER)}"/>' for k in range(4))
        p2 += (f'<text class="m" x="{xs[1]+18}" y="{ry}" font-size="12" fill="{TXT}">{esc(nome)}</text>'
               f'<text class="m" x="{xs[1]+pw-18-4*14-10}" y="{ry}" font-size="10" fill="{ACC if ativo else DIM}" text-anchor="end">{st}</text>{segs}')
    # 03 foco
    p3 = panel(xs[2], y0, pw, ph, "03 / FOCO")
    for i, (t, d) in enumerate(FOCO):
        ry = y0 + 80 + i * 66
        p3 += (f'<text class="m" x="{xs[2]+18}" y="{ry}" font-size="12" fill="{TXT}">{esc(t)}</text>'
               f'{spark(xs[2]+pw-18-6*7+3, ry+1, n=6, h=12, seed=i+1)}'
               f'<text class="b" x="{xs[2]+18}" y="{ry+24}" font-size="14" fill="{SOFT}">{esc(d)}</text>'
               + (f'<line x1="{xs[2]+18}" y1="{ry+42}" x2="{xs[2]+pw-18}" y2="{ry+42}" stroke="{BORDER}" stroke-dasharray="2 4"/>' if i < 2 else ""))
    body = f'<rect width="{W}" height="{H}" fill="{BG}"/>{p1}{p2}{p3}'
    svg("painel.svg", W, H, body)


def projeto():
    W, H = 1000, 232
    x, y, w, h = 48, 14, 904, 204
    tags, tx = [], x + 24
    for t in PROJETO["tags"]:
        tw = adv("Mono", t, 11, 2) + 22
        tags.append(f'<rect x="{tx:.1f}" y="{y+152}" width="{tw:.1f}" height="24" fill="none" stroke="{BORDER}"/>'
                    f'<text class="m" x="{tx+11:.1f}" y="{y+168}" font-size="11" fill="{SOFT}">{esc(t)}</text>')
        tx += tw + 8
    fx = x + 620
    ficha = "".join(
        f'<text class="m" x="{fx+18}" y="{y+76+i*26}" font-size="11" fill="{DIM}">{esc(a)}</text>'
        f'<text class="m" x="{x+w-24}" y="{y+76+i*26}" font-size="11" fill="{TXT}" text-anchor="end">{esc(b)}</text>'
        for i, (a, b) in enumerate(PROJETO["ficha"]))
    desc = "".join(f'<text class="b" x="{x+24}" y="{y+108+i*22}" font-size="16" fill="{SOFT}">{esc(l)}</text>'
                   for i, l in enumerate(PROJETO["desc"]))
    body = f"""
<rect width="{W}" height="{H}" fill="{BG}"/>
{panel(x, y, w, h, "04 / PROJETO EM DESTAQUE", "ONLINE")}
<text class="h" x="{x+24}" y="{y+82}" font-size="34" fill="{TXT}">{esc(PROJETO["nome"])}</text>
{desc}
{''.join(tags)}
<line x1="{fx}" y1="{y+56}" x2="{fx}" y2="{y+h-20}" stroke="{BORDER}"/>
{ficha}
{brackets(x, y, w, h, 12, ".7")}
"""
    svg("projeto.svg", W, H, body)


def botao(name, label, primario):
    W, H, c = 240, 48, 10
    tw = adv("Mono", label, 13, 3)
    body = (f'<path d="M{c} 1H{W-1}V{H-c}L{W-c} {H-1}H1V{c}Z" fill="{ACC if primario else BG}" fill-opacity="{".12" if primario else "1"}" stroke="{ACC}" stroke-width="1.5"/>'
            f'<text class="m" x="{(W-tw)/2:.1f}" y="{H/2+5}" font-size="13" fill="{TXT}" letter-spacing="3" style="letter-spacing:3px">{esc(label)}</text>')
    svg(name, W, H, body)


def rotulo(name, num, titulo, direita):
    W, H = 1000, 48
    t = f"{num} / {titulo}"
    tw = adv("Mono", t, 12, 2)
    rw = adv("Mono", direita, 11, 2)
    body = (f'<rect width="{W}" height="{H}" fill="{BG}"/>'
            f'<text class="m" x="48" y="30" font-size="12" fill="{ACC}">{esc(t)}</text>'
            f'<line x1="{48+tw+18:.1f}" y1="26" x2="{W-48-rw-18:.1f}" y2="26" stroke="{BORDER}"/>'
            f'<text class="m" x="{W-48}" y="30" font-size="11" fill="{DIM}" text-anchor="end">{esc(direita)}</text>')
    svg(name, W, H, body)


def rodape():
    W, H = 1000, 70
    t = "EOF // conexão encerrada"
    body = (f'<rect width="{W}" height="{H}" fill="{BG}"/>'
            f'<line x1="48" y1="14" x2="{W-48}" y2="14" stroke="{BORDER}"/>'
            f'<text class="m" x="48" y="46" font-size="12" fill="{DIM}">{esc(t)}</text>'
            f'<rect class="blink" x="{48+adv("Mono", t, 12, 2)+6:.1f}" y="36" width="7" height="12" fill="{ACC}"/>'
            f'<text class="m" x="{W-48}" y="46" font-size="11" fill="{DIM}" text-anchor="end">github.com/KevsCosta</text>')
    svg("rodape.svg", W, H, body)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    header()
    painel()
    projeto()
    botao("btn-demo.svg", "ABRIR A DEMO", True)
    botao("btn-codigo.svg", "VER O CÓDIGO", False)
    rotulo("sec-fliperama.svg", "05", "FLIPERAMA", "INSERT COIN")
    rotulo("sec-sinal.svg", "06", "SINAL", "CONTRIBUIÇÕES")
    rodape()
