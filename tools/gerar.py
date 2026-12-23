"""Gera as imagens do perfil (assets/) com dados reais da API do GitHub.

    pip install fonttools
    GITHUB_TOKEN=... python tools/gerar.py      (sem token, usa `gh auth token`)

Cada imagem sai em duas versões, escura e clara (-claro.svg), com fundo transparente,
para combinar com o tema de quem visita. A Action .github/workflows/perfil.yml roda
isto a cada 6 horas e só faz commit quando algo mudou.
Fontes embutidas: Space Grotesk e JetBrains Mono (SIL OFL).
"""
import base64, datetime, hashlib, html, io, json, math, os, re, subprocess, urllib.request
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

USUARIO = "KevsCosta"
NOME = "Keven"
FICHA = [("ÁREA DE ESTUDO", "Segurança defensiva"), ("FOCO", "Detecção e análise de logs")]

TEMAS = {
    "": {"txt": "#e6edf3", "soft": "#9da7b1", "dim": "#6e7781", "line": "#30363d", "acc": "#2cc5d8",
         "langs": ["#2cc5d8", "#1b8a99", "#8ee6f0", "#3d5a63", "#6e7781"]},
    "-claro": {"txt": "#1f2328", "soft": "#59636e", "dim": "#8c959f", "line": "#d8dee4", "acc": "#0b8a9b",
               "langs": ["#0b8a9b", "#5cc3d1", "#06525c", "#a9c9cf", "#8c959f"]},
}
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "assets"
FILES = {"Head": ROOT / "fonts/SpaceGrotesk-Bold.ttf", "Num": ROOT / "fonts/SpaceGrotesk-Medium.ttf",
         "Mono": ROOT / "fonts/JetBrainsMono-Regular.ttf",
         "Plex": ROOT / "fonts/IBMPlexSans-SemiBold.ttf", "Reg": ROOT / "fonts/IBMPlexSans-Regular.ttf",
         "Code": ROOT / "fonts/IBMPlexMono-Regular.ttf"}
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
    q = """query($u:String!){ user(login:$u){
          contributionsCollection{ restrictedContributionsCount
          contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }"""
    user = _api("graphql", {"query": q, "variables": {"u": USUARIO}})["data"]["user"]
    cc = user["contributionsCollection"]
    days = [(d["date"], d["contributionCount"]) for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    meses = {}
    for dia, n in days:
        meses[dia[:7]] = meses.get(dia[:7], 0) + n
    linguagens = {}
    for r in _api(f"users/{USUARIO}/repos?type=owner&per_page=100"):
        if not r["private"] and not r["fork"]:
            for lang, n in _api(f"repos/{USUARIO}/{r['name']}/languages").items():
                linguagens[lang] = linguagens.get(lang, 0) + n
    # sequência de dias com contribuição: a atual (hoje ainda vazio não quebra) e a maior
    maior = atual = 0
    for _, n in days:
        atual = atual + 1 if n else 0
        maior = max(maior, atual)
    seq = 0
    for i, (_, n) in enumerate(reversed(days)):
        if n:
            seq += 1
        elif i:
            break
    semana = [0] * 7
    for dia, n in days:
        semana[datetime.date.fromisoformat(dia).weekday()] += n
    # destaques: melhor dia, mês mais forte, média nos dias ativos, semanas com atividade
    melhor = max(days, key=lambda dn: (dn[1], dn[0]))
    mes_top = max(meses.items(), key=lambda kv: kv[1])
    ativos = [n for _, n in days if n]
    semanas = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in cc["contributionCalendar"]["weeks"]]
    return {
        "melhor": melhor, "mes_top": mes_top, "media": sum(ativos) / len(ativos) if ativos else 0,
        "semanas": (sum(1 for s in semanas if s), len(semanas)),
        "seq": seq, "recorde": maior, "semana": semana,
        "meses": sorted(meses.items())[-12:],
        "total": cc["contributionCalendar"]["totalContributions"],
        "private": cc["restrictedContributionsCount"],
        "active": sum(1 for _, n in days if n),
        "linguagens": sorted(linguagens.items(), key=lambda kv: -kv[1]),
    }


# ------------------------------------------------------------------ svg
def adv(font, text, size, spacing=0.0):
    f = _fonts[font]
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    return sum(hmtx[cmap.get(ord(c), cmap[32])][0] for c in text) * size / f["head"].unitsPerEm + spacing * len(text)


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
    for fn in used:
        falta = sorted({c for c in visible if not c.isspace() and ord(c) not in _fonts[fn].getBestCmap()})
        if falta:
            print(f"  ! {name}: {fn} sem glifo para {falta}")
    doc = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<defs><style>{"".join(face(f, visible) for f in used)}
.h{{font-family:'Head',sans-serif;font-weight:700}} .n{{font-family:'Num',sans-serif;font-weight:500}} .m{{font-family:'Mono',monospace}}
.p{{font-family:'Plex',sans-serif;font-weight:600}} .r{{font-family:'Reg',sans-serif}} .c{{font-family:'Code',monospace}}</style></defs>
{body}
</svg>"""
    path = OUT / name
    mudou = not path.exists() or path.read_text(encoding="utf-8") != doc
    path.write_text(doc, encoding="utf-8")
    print(f"{name}: {len(doc.encode()) // 1024} KB{'' if mudou else ' (sem mudança)'}")


def esc(s):
    return html.escape(s, quote=False)


def monotone(pts):
    """Curva suave que não ultrapassa os dados (Fritsch-Carlson), em comandos SVG."""
    n = len(pts)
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
    out = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(n - 1):
        (x0, y0), (x1, y1), h = pts[i], pts[i + 1], dx[i] / 3
        out.append(f"C{x0+h:.1f} {y0+m[i]*h:.1f} {x1-h:.1f} {y1-m[i+1]*h:.1f} {x1:.1f} {y1:.1f}")
    return "".join(out)


def rotulo(t, texto, y, w=1000):
    """Título de seção: texto pequeno em caixa alta e um fio até a borda."""
    tw = adv("Mono", texto, 12.5, 1.5)
    return (f'<text class="m" x="0" y="{y}" font-size="12.5" letter-spacing="1.5" fill="{t["dim"]}">{esc(texto)}</text>'
            f'<line x1="{tw+14:.1f}" y1="{y-4}" x2="{w}" y2="{y-4}" stroke="{t["line"]}"/>')


# ------------------------------------------------------------------ peças
def header(t, sufixo):
    W, H = 1000, 198
    ficha = "".join(
        f'<text class="c" x="{i*500}" y="158" font-size="12.5" letter-spacing="2" fill="{t["dim"]}">{esc(k)}</text>'
        f'<text class="r" x="{i*500}" y="185" font-size="18" fill="{t["txt"]}">{esc(v)}</text>'
        for i, (k, v) in enumerate(FICHA))
    svg(f"header{sufixo}.svg", W, H, f"""
<text class="c" x="0" y="20" font-size="13" letter-spacing="2.6" fill="{t["acc"]}">PORTFÓLIO</text>
<text class="p" x="-3" y="94" font-size="68" letter-spacing="-1.2" fill="{t["txt"]}">{esc(NOME)}</text>
<line x1="0" y1="126.5" x2="{W}" y2="126.5" stroke="{t["line"]}"/>
{ficha}
""")


def atividade(d, t, sufixo):
    W = 1000
    pct = round(100 * d["private"] / d["total"]) if d["total"] else 0
    seq = f"{d['seq']} dia{'s' if d['seq'] != 1 else ''}"
    stats = [(str(d["total"]), "contribuições"), (str(d["active"]), "dias ativos"),
             (seq, f"seguidos · recorde {d['recorde']}"), (f"{pct}%", "em repositórios privados")]
    partes = [rotulo(t, "ATIVIDADE · ÚLTIMOS 12 MESES", 16)]
    for i, (v, l) in enumerate(stats):
        x = i * 250
        partes.append(f'<text class="n" x="{x-2}" y="84" font-size="44" letter-spacing="-1" fill="{t["txt"]}">{esc(v)}</text>'
                      f'<text class="m" x="{x}" y="112" font-size="14" fill="{t["dim"]}">{esc(l)}</text>')

    # contribuições por mês
    y0, y1 = 150, 250
    vals = [n for _, n in d["meses"]]
    top = max(vals) or 1
    xs = [i * W / (len(vals) - 1) for i in range(len(vals))]
    ys = [y1 - v / top * (y1 - y0) for v in vals]
    curva = monotone(list(zip(xs, ys)))
    pico = vals.index(top)
    ax = min(max(xs[pico], 30), W - 30)
    partes.append(f"""
<linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t["acc"]}" stop-opacity=".22"/><stop offset="1" stop-color="{t["acc"]}" stop-opacity="0"/></linearGradient>
<path d="{curva}L{W} {y1}L0 {y1}Z" fill="url(#g)"/>
<path d="{curva}" fill="none" stroke="{t["acc"]}" stroke-width="1.75"/>
<line x1="0" y1="{y1}" x2="{W}" y2="{y1}" stroke="{t["line"]}"/>
<circle cx="{xs[pico]:.1f}" cy="{ys[pico]:.1f}" r="3.5" fill="{t["acc"]}"/>
<text class="m" x="{ax:.1f}" y="{ys[pico]-12:.1f}" font-size="13" fill="{t["soft"]}" text-anchor="middle">{top}</text>""")
    for i, (m, _) in enumerate(d["meses"]):
        anc = "start" if i == 0 else "end" if i == len(vals) - 1 else "middle"
        partes.append(f'<text class="m" x="{xs[i]:.1f}" y="{y1+24}" font-size="13" fill="{t["dim"]}" text-anchor="{anc}">{MESES[int(m[5:])-1]}</text>')

    # dias da semana: em que dia mais sai contribuição
    ys0 = 318
    partes.append(rotulo(t, "POR DIA DA SEMANA", ys0))
    sem = d["semana"]
    tot_sem = sum(sem) or 1
    maxs = max(sem) or 1
    col = W / 7
    for i, n in enumerate(sem):
        x = i * col
        h = max(2, n / maxs * 44)
        cor = t["acc"] if n == maxs else t["langs"][3]
        topo = ys0 + 76 - h
        partes.append(f'<rect x="{x:.1f}" y="{topo:.1f}" width="{col-18:.1f}" height="{h:.1f}" rx="1.5" fill="{cor}"/>'
                      f'<text class="m" x="{x:.1f}" y="{topo-8:.1f}" font-size="12.5" fill="{t["soft"] if n == maxs else t["dim"]}">{round(n/tot_sem*100)}%</text>'
                      f'<text class="m" x="{x:.1f}" y="{ys0+98}" font-size="13" fill="{t["txt"] if n == maxs else t["dim"]}">{SEMANA[i]}</text>')
    svg(f"atividade{sufixo}.svg", W, ys0 + 104, "".join(partes))


def destaques(d, t, sufixo):
    """Quatro números tirados do calendário de contribuições."""
    W = 1000
    dia, n = d["melhor"]
    mes, nm = d["mes_top"]
    ativas, total = d["semanas"]
    stats = [(str(n), f"no melhor dia · {int(dia[8:])} {MESES[int(dia[5:7]) - 1]}"),
             (MESES[int(mes[5:]) - 1], f"mês mais forte · {nm}"),
             (f"{d['media']:.1f}".replace(".", ","), "por dia ativo, em média"),
             (f"{ativas}/{total}", "semanas com atividade")]
    partes = [rotulo(t, "DESTAQUES", 16)]
    for i, (v, l) in enumerate(stats):
        x = i * 250
        partes.append(f'<text class="n" x="{x-2}" y="84" font-size="44" letter-spacing="-1" fill="{t["txt"]}">{esc(v)}</text>'
                      f'<text class="m" x="{x}" y="112" font-size="14" fill="{t["dim"]}">{esc(l)}</text>')
    svg(f"destaques{sufixo}.svg", W, 120, "".join(partes))


def linguagens(d, t, sufixo):
    """Top linguagens dos repositórios públicos, pelo tamanho do código em cada uma."""
    W, lin = 1000, 34
    total = sum(n for _, n in d["linguagens"]) or 1
    itens = d["linguagens"][:5]
    resto = total - sum(n for _, n in itens)
    if resto > 0:
        itens.append(("outras", resto))
    partes = [rotulo(t, "TOP LINGUAGENS · REPOSITÓRIOS PÚBLICOS", 16)]
    x0, x1 = 170, W - 60
    for i, (lang, n) in enumerate(itens):
        y = 58 + i * lin
        pct = n / total * 100
        topo = i == 0
        partes.append(f'<text class="m" x="0" y="{y}" font-size="14" fill="{t["txt"] if topo else t["soft"]}">{esc(lang)}</text>'
                      f'<rect x="{x0}" y="{y-9}" width="{x1-x0}" height="6" rx="1" fill="{t["line"]}" fill-opacity=".55"/>'
                      f'<rect x="{x0}" y="{y-9}" width="{max(2, pct / 100 * (x1 - x0)):.1f}" height="6" rx="1" fill="{t["acc"] if topo else t["langs"][3]}"/>'
                      f'<text class="m" x="{W}" y="{y}" font-size="14" fill="{t["soft"] if topo else t["dim"]}" text-anchor="end">{pct:.0f}%</text>')
    svg(f"linguagens{sufixo}.svg", W, 58 + (len(itens) - 1) * lin + 10, "".join(partes))


def versionar():
    """Copia cada imagem para assets/v/<nome>.<hash>.svg e aponta o README para essa cópia.

    O GitHub redireciona as imagens do README para raw.githubusercontent.com descartando
    a query string, então ?v= não fura o cache: o nome do arquivo precisa mudar.
    """
    pasta = OUT / "v"
    pasta.mkdir(exist_ok=True)
    readme = ROOT.parent / "README.md"
    texto = readme.read_text(encoding="utf-8")
    usados = set()

    def troca(m):
        base = OUT / f"{m.group(1)}.svg"
        if not base.exists():
            return m.group(0)
        dados = base.read_bytes()
        nome = f"{m.group(1)}.{hashlib.sha256(dados).hexdigest()[:8]}.svg"
        (pasta / nome).write_bytes(dados)
        usados.add(nome)
        return f"assets/v/{nome}"

    novo = re.sub(r"assets/(?:v/)?([a-z-]+?)(?:\.[0-9a-f]{8})?\.svg(?:\?v=\w+)?", troca, texto)
    readme.write_text(novo, encoding="utf-8")
    for velho in pasta.glob("*.svg"):
        if velho.name not in usados:
            velho.unlink()


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    dados = coletar()
    for sufixo, tema in TEMAS.items():
        header(tema, sufixo)
        atividade(dados, tema, sufixo)
        destaques(dados, tema, sufixo)
        linguagens(dados, tema, sufixo)
    versionar()
