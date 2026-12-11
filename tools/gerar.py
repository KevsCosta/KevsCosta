"""Gera assets/header.svg e assets/atividade.svg (contribuições reais via API do GitHub).

    pip install fonttools
    GITHUB_TOKEN=... python tools/gerar.py      (sem token, usa `gh auth token`)

A Action .github/workflows/perfil.yml roda isto a cada 6 horas e só faz commit
quando algo mudou. Fontes embutidas: Chakra Petch e Share Tech Mono (SIL OFL).
"""
import base64, html, io, json, math, os, re, subprocess, urllib.request
from datetime import date, datetime
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

USUARIO = "KevsCosta"
TITULO = "KevsCosta"
SUBTITULO = "sistemas de informação · segurança defensiva"
FORA = {"KevsCosta"}  # repositórios ignorados na lista de projetos
DESTAQUE = ["tocaia"]  # sempre no topo da lista, nesta ordem
LINGUAGEM = {"anotacoes": "Markdown"}  # quando a linguagem detectada pelo GitHub engana
FUSO = -3                 # horário de Brasília

BG, PANEL, BORDER, ACC, TXT, SOFT, DIM = "#05080c", "#0a1117", "#173039", "#2cc5d8", "#e6edf3", "#a9b6bf", "#5f707b"
ALERT = "#ff4d5e"
PALETA = ["#2cc5d8", "#1a8797", "#7fe6f2", "#0f5561", "#a9b6bf", "#5f707b"]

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
    q = """query($u:String!){ user(login:$u){ createdAt
          repositories(privacy:PUBLIC, ownerAffiliations:OWNER){ totalCount }
          contributionsCollection{ restrictedContributionsCount
          contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }"""
    user = _api("graphql", {"query": q, "variables": {"u": USUARIO}})["data"]["user"]
    cc = user["contributionsCollection"]
    days = [(d["date"], d["contributionCount"]) for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]

    meses = {}
    for dia, n in days:
        meses[dia[:7]] = meses.get(dia[:7], 0) + n

    linguagens, horas = {}, [0] * 24
    repos = [r["name"] for r in _api(f"users/{USUARIO}/repos?type=owner&per_page=100")
             if not r["private"] and not r["fork"]]
    for nome in repos:
        for lang, n in _api(f"repos/{USUARIO}/{nome}/languages").items():
            linguagens[lang] = linguagens.get(lang, 0) + n
        for c in _api(f"repos/{USUARIO}/{nome}/commits?author={USUARIO}&per_page=100"):
            utc = datetime.fromisoformat(c["commit"]["author"]["date"].replace("Z", "+00:00"))
            horas[(utc.hour + FUSO) % 24] += 1

    return {
        "meses": sorted(meses.items())[-13:],
        "total": cc["contributionCalendar"]["totalContributions"],
        "private": cc["restrictedContributionsCount"],
        "active": sum(1 for _, n in days if n),
        "repos": user["repositories"]["totalCount"],
        "desde": user["createdAt"][:10],
        "linguagens": sorted(linguagens.items(), key=lambda kv: -kv[1]),
        "horas": horas,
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
    W, H = 1000, 220
    x, y = 44, 104
    # painel do "SIEM": volume de eventos rolando, com um pico acima do limiar
    px, py, pw, ph = 556, 40, 404, 140
    base, topo = py + ph - 22, py + 40
    periodo, passo = pw, 8
    n = periodo // passo
    pico = 31
    vals = []
    for i in range(n):
        ruido = ((i * 73 + 17) % 29) / 29
        v = .12 + .16 * ruido + .06 * math.sin(i / 3.1)
        dist = abs(i - pico)
        if dist <= 3:
            v = max(v, [1, .78, .42, .2][dist])
        vals.append(v)
    pts = [(i * passo, base - vals[i % n] * (base - topo)) for i in range(2 * n + 1)]
    curva = monotone(pts)
    area = f"{curva}L{2*periodo} {base}L0 {base}Z"
    limiar = base - .62 * (base - topo)
    marcas = ""
    for k in (0, 1):
        mx, my = k * periodo + pico * passo, pts[pico][1]
        marcas += (f'<line x1="{mx}" y1="{my-6}" x2="{mx}" y2="{py+20}" stroke="{ALERT}" stroke-dasharray="2 3"/>'
                   f'<circle cx="{mx}" cy="{my}" r="3.5" fill="{ALERT}"/>'
                   f'<circle class="ping" cx="{mx}" cy="{my}" r="3.5" fill="none" stroke="{ALERT}"/>'
                   f'<text class="m" x="{mx+8}" y="{py+30}" font-size="10" fill="{ALERT}">T1110 · BRUTE FORCE</text>')
    css = (f"@keyframes rola{{to{{transform:translateX(-{periodo}px)}}}} .rola{{animation:rola 14s linear infinite}}"
           "@keyframes ping{0%{transform:scale(1);opacity:.9}100%{transform:scale(4);opacity:0}}"
           ".ping{transform-box:fill-box;transform-origin:center;animation:ping 1.6s ease-out infinite}")
    tw = adv("Head", TITULO, 62)
    svg("header.svg", W, H, f"""
<style>{css}</style>
<rect width="{W}" height="{H}" fill="{BG}"/>
<text class="m" x="{x+2}" y="{y-58}" font-size="11" fill="{ACC}">// BLUE TEAM</text>
<text class="h" x="{x}" y="{y}" font-size="62" fill="{TXT}">{html.escape(TITULO)}</text>
<rect class="blink" x="{x+tw+6:.1f}" y="{y-7}" width="26" height="7" fill="{ACC}"/>
<text class="m" x="{x+2}" y="{y+36}" font-size="13" fill="{SOFT}">{html.escape(SUBTITULO)}</text>
<text class="m" x="{x+2}" y="{y+62}" font-size="11" fill="{DIM}">detecção · logs · mitre att&amp;ck · hardware</text>
<rect x="{px}" y="{py}" width="{pw}" height="{ph}" fill="{PANEL}" stroke="{BORDER}"/>
<text class="m" x="{px+14}" y="{py+18}" font-size="10" fill="{DIM}">EVENTOS / MIN</text>
<clipPath id="janela"><rect x="{px+1}" y="{py+1}" width="{pw-2}" height="{ph-2}"/></clipPath>
<linearGradient id="ga" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ACC}" stop-opacity=".35"/><stop offset="1" stop-color="{ACC}" stop-opacity="0"/></linearGradient>
<g clip-path="url(#janela)"><g transform="translate({px} 0)"><g class="rola">
<path d="{area}" fill="url(#ga)"/>
<path d="{curva}" fill="none" stroke="{ACC}" stroke-width="1.6"/>
{marcas}
</g></g></g>
<line x1="{px}" y1="{limiar:.1f}" x2="{px+pw}" y2="{limiar:.1f}" stroke="{SOFT}" stroke-opacity=".5" stroke-dasharray="4 4"/>
<text class="m" x="{px+pw-10}" y="{limiar-6:.1f}" font-size="9" fill="{DIM}" text-anchor="end">LIMIAR</text>
<line x1="{px}" y1="{base}" x2="{px+pw}" y2="{base}" stroke="{BORDER}"/>
""")


MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def nice(maxv, n=4):
    raw = max(maxv, 1) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    step = max(1, round(step)) if maxv >= n else 1
    return step, step * math.ceil(max(maxv, 1) / step)


def monotone(pts):
    """Curva suave que não ultrapassa os dados (Fritsch-Carlson), em comandos SVG."""
    n = len(pts)
    if n < 2:
        return ""
    dx = [pts[i + 1][0] - pts[i][0] for i in range(n - 1)]
    d = [(pts[i + 1][1] - pts[i][1]) / dx[i] for i in range(n - 1)]
    m = [d[0]] + [0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0
            continue
        a, b = m[i] / d[i], m[i + 1] / d[i]
        if a * a + b * b > 9:
            t = 3 / math.hypot(a, b)
            m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    out = []
    for i in range(n - 1):
        (x0, y0), (x1, y1), h = pts[i], pts[i + 1], dx[i] / 3
        out.append(f"C{x0+h:.1f} {y0+m[i]*h:.1f} {x1-h:.1f} {y1-m[i+1]*h:.1f} {x1:.1f} {y1:.1f}")
    return f"M{pts[0][0]:.1f} {pts[0][1]:.1f}" + "".join(out)


def card(w, h, titulo, direita=""):
    return (f'<rect width="{w}" height="{h}" fill="{BG}"/>'
            f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" fill="{PANEL}" stroke="{BORDER}"/>'
            f'<text class="m" x="28" y="38" font-size="11" fill="{ACC}">{html.escape(titulo)}</text>'
            + (f'<text class="m" x="{w-28}" y="38" font-size="10" fill="{DIM}" text-anchor="end">{html.escape(direita)}</text>' if direita else ""))


def resumo(d):
    W, H = 1000, 250
    pct = round(100 * d["private"] / d["total"]) if d["total"] else 0
    desde = date.fromisoformat(d["desde"])
    linhas = [
        f"{d['total']} contribuições no último ano",
        f"{d['active']} dias com atividade",
        f"{pct}% em repositórios privados",
        f"{d['repos']} repositórios públicos · desde {MESES[desde.month-1]}/{desde.year}",
    ]
    texto = "".join(f'<rect x="30" y="{92+i*34}" width="6" height="6" fill="{ACC}"/>'
                    f'<text class="m" x="48" y="{99+i*34}" font-size="13" fill="{SOFT}">{html.escape(t)}</text>'
                    for i, t in enumerate(linhas))
    # gráfico de área: contribuições por mês
    cx0, cx1, cy0, cy1 = 520, 920, 60, 200
    vals = [n for _, n in d["meses"]]
    step, top = nice(max(vals))
    xs = [cx0 + i * (cx1 - cx0) / (len(vals) - 1) for i in range(len(vals))]
    ys = [cy1 - v / top * (cy1 - cy0) for v in vals]
    curva = monotone(list(zip(xs, ys)))
    area = f"{curva}L{cx1} {cy1}L{cx0} {cy1}Z"
    ticks = "".join(f'<line x1="{cx1}" y1="{cy1 - t/top*(cy1-cy0):.1f}" x2="{cx1+5}" y2="{cy1 - t/top*(cy1-cy0):.1f}" stroke="{DIM}"/>'
                    f'<text class="m" x="{cx1+10}" y="{cy1 - t/top*(cy1-cy0)+4:.1f}" font-size="10" fill="{DIM}">{t}</text>'
                    for t in range(0, top + 1, step))
    rotulos = "".join(f'<text class="m" x="{xs[i]:.1f}" y="{cy1+20}" font-size="10" fill="{DIM}" text-anchor="middle">{MESES[int(m[5:])-1]}/{m[2:4]}</text>'
                      for i, (m, _) in enumerate(d["meses"]) if i % 2 == 0)
    svg("resumo.svg", W, H, f"""
{card(W, H, "", "contribuições por mês")}
<text class="h" x="28" y="56" font-size="28" fill="{TXT}">{html.escape(TITULO)}</text>
{texto}
<linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ACC}" stop-opacity=".45"/><stop offset="1" stop-color="{ACC}" stop-opacity=".03"/></linearGradient>
<path d="{area}" fill="url(#g)"/>
<path d="{curva}" fill="none" stroke="{ACC}" stroke-width="2"/>
<line x1="{cx0}" y1="{cy1}" x2="{cx1}" y2="{cy1}" stroke="{BORDER}"/>
<line x1="{cx1}" y1="{cy0}" x2="{cx1}" y2="{cy1}" stroke="{DIM}"/>
{ticks}{rotulos}
""")


def linguagens(d):
    W, H = 490, 280
    total = sum(n for _, n in d["linguagens"]) or 1
    itens = d["linguagens"][:5]
    resto = total - sum(n for _, n in itens)
    if resto > 0:
        itens.append(("outras", resto))
    cx, cy, r, sw = 368, 160, 72, 24
    circ = 2 * math.pi * r
    arcos, legenda, acc = [], [], 0
    for i, (lang, n) in enumerate(itens):
        frac = n / total
        seg = max(frac * circ - 2, 0.5)
        arcos.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{PALETA[i]}" stroke-width="{sw}" '
                     f'stroke-dasharray="{seg:.2f} {circ:.2f}" stroke-dashoffset="{-acc*circ:.2f}" transform="rotate(-90 {cx} {cy})"/>')
        acc += frac
        y = 86 + i * 32
        legenda.append(f'<rect x="28" y="{y-11}" width="12" height="12" fill="{PALETA[i]}"/>'
                       f'<text class="m" x="50" y="{y}" font-size="13" fill="{TXT}">{html.escape(lang)}</text>'
                       f'<text class="m" x="236" y="{y}" font-size="12" fill="{DIM}" text-anchor="end">{frac*100:.0f}%</text>')
    svg("linguagens.svg", W, H, f"""
{card(W, H, "LINGUAGENS", "por volume de código")}
{''.join(legenda)}{''.join(arcos)}
""")


def horas(d):
    W, H = 490, 280
    x0, x1, y0, y1 = 58, 462, 68, 228
    v = d["horas"]
    step, top = nice(max(v))
    bw = (x1 - x0) / 24
    barras = "".join(f'<rect x="{x0 + h*bw + 2:.1f}" y="{y1 - n/top*(y1-y0):.1f}" width="{bw-4:.1f}" height="{n/top*(y1-y0):.1f}" fill="{ACC}"/>'
                     for h, n in enumerate(v) if n)
    ticks = "".join(f'<line x1="{x0-5}" y1="{y1 - t/top*(y1-y0):.1f}" x2="{x0}" y2="{y1 - t/top*(y1-y0):.1f}" stroke="{DIM}"/>'
                    f'<text class="m" x="{x0-10}" y="{y1 - t/top*(y1-y0)+4:.1f}" font-size="10" fill="{DIM}" text-anchor="end">{t}</text>'
                    for t in range(0, top + 1, step))
    xl = "".join(f'<text class="m" x="{x0 + h*bw + bw/2:.1f}" y="{y1+20}" font-size="10" fill="{DIM}" text-anchor="middle">{h}h</text>' for h in (0, 6, 12, 18, 23))
    svg("horas.svg", W, H, f"""
{card(W, H, "COMMITS POR HORA", "utc-3")}
<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="{BORDER}"/>
<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}" stroke="{DIM}"/>
{ticks}{barras}{xl}
""")


def projetos():
    """Reescreve a lista de projetos no README, entre os marcadores."""
    repos = [r for r in _api(f"users/{USUARIO}/repos?type=owner&sort=pushed&per_page=100")
             if not r["private"] and not r["fork"] and not r["archived"] and r["name"] not in FORA]
    repos.sort(key=lambda r: DESTAQUE.index(r["name"]) if r["name"] in DESTAQUE else len(DESTAQUE))
    linhas = []
    for r in repos:
        extras = [LINGUAGEM.get(r["name"], r["language"] or "")]
        if r["homepage"]:
            extras.append(f"[demo]({r['homepage']})")
        meta = " · ".join(e for e in extras if e)
        linhas.append(f"- **[{r['name']}]({r['html_url']})**" + (f" · {meta}" if meta else "")
                      + (f"<br>{r['description']}" if r["description"] else ""))
    inicio, fim = "<!-- projetos:inicio -->", "<!-- projetos:fim -->"
    readme = ROOT.parent / "README.md"
    texto = readme.read_text(encoding="utf-8")
    a, b = texto.index(inicio), texto.index(fim) + len(fim)
    novo = texto[:a] + inicio + "\n" + "\n".join(linhas) + "\n" + fim + texto[b:]
    readme.write_text(novo, encoding="utf-8")
    print(f"README.md: {len(linhas)} projetos{'' if novo != texto else ' (sem mudança)'}")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    dados = coletar()
    header()
    resumo(dados)
    linguagens(dados)
    horas(dados)
    projetos()
