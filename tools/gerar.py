"""Gera as imagens do perfil (assets/) com dados reais da API do GitHub.

    pip install fonttools
    PERFIL_TOKEN=... python tools/gerar.py      (sem token, usa `gh auth token`)

Cada imagem sai em duas versões, escura e clara (-claro.svg), com fundo transparente,
para combinar com o tema de quem visita. A Action .github/workflows/perfil.yml roda
isto a cada 6 horas e só faz commit quando algo mudou.
Fontes embutidas: Space Grotesk, JetBrains Mono e IBM Plex (SIL OFL). Ícones das linguagens: Simple Icons (CC0).
"""
import base64, hashlib, html, io, json, math, os, re, subprocess, urllib.parse, urllib.request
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

ROOT = Path(__file__).resolve().parent
ICONES = json.loads((ROOT / "icones.json").read_text(encoding="utf-8"))
COR_ICONE = os.environ.get("COR_ICONE", "tema")   # "tema": ciano e cinza do perfil; "marca": a cor de cada linguagem
OUT = ROOT.parent / "assets"
FILES = {"Head": ROOT / "fonts/SpaceGrotesk-Bold.ttf", "Num": ROOT / "fonts/SpaceGrotesk-Medium.ttf",
         "Mono": ROOT / "fonts/JetBrainsMono-Regular.ttf",
         "Plex": ROOT / "fonts/IBMPlexSans-SemiBold.ttf", "Reg": ROOT / "fonts/IBMPlexSans-Regular.ttf",
         "Code": ROOT / "fonts/IBMPlexMono-Regular.ttf"}
_fonts = {k: TTFont(v, recalcTimestamp=False) for k, v in FILES.items()}


# ------------------------------------------------------------------ dados
def _api(path, body=None):
    token = os.environ.get("PERFIL_TOKEN") or os.environ.get("GITHUB_TOKEN") or subprocess.run(
        ["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    req = urllib.request.Request(
        f"https://api.github.com/{path}",
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {token}", "User-Agent": "perfil-svg"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def buscar_commits(filtro=""):
    q = urllib.parse.quote(f"author:{USUARIO}{filtro}")
    return _api(f"search/commits?q={q}&per_page=1")["total_count"]


# dependência (npm ou Python) -> ferramenta mostrada no perfil
DEPENDENCIAS = {"react": "React", "vite": "Vite", "tailwindcss": "Tailwind CSS", "vitest": "Vitest",
                "fastapi": "FastAPI", "pydantic": "Pydantic", "sqlalchemy": "SQLAlchemy", "pytest": "Pytest",
                "redis": "Redis", "ioredis": "Redis", "pg": "PostgreSQL", "psycopg": "PostgreSQL",
                "psycopg2": "PostgreSQL", "psycopg2-binary": "PostgreSQL", "asyncpg": "PostgreSQL", "langchain": "LangChain"}


def ferramentas_do_repo(repo):
    """Ferramentas que um repositório usa, lidas dos arquivos dele (nunca sai daqui o nome do repositório)."""
    achou = {"Git"}
    if repo["docker"] or repo["compose"]:
        achou.add("Docker")
    if repo["workflows"]:
        achou.add("GitHub Actions")
    if any(e["name"].startswith("nginx") for e in (repo["raiz"] or {}).get("entries", [])):
        achou.add("Nginx")
    if any(e["node"]["name"] == "PLpgSQL" for e in repo["languages"]["edges"]):
        achou.add("PostgreSQL")
    deps = set()
    if repo["pacote"]:
        achou.add("Node.js")
        try:
            p = json.loads(repo["pacote"]["text"])
            deps |= set(p.get("dependencies", {})) | set(p.get("devDependencies", {}))
        except ValueError:
            pass
    texto = ((repo["requisitos"] or {}).get("text", "") + "\n" + (repo["pyproject"] or {}).get("text", "")).lower()
    deps |= set(re.findall(r'^\s*"?([a-z0-9_.\-]+)', texto, re.M))
    for dep in deps:
        nome = DEPENDENCIAS.get(dep) or ("LangChain" if dep.startswith("langchain") else None)
        if nome:
            achou.add(nome)
    return achou


def coletar():
    """Números que só acumulam. Com um token pessoal entram os repositórios privados (só os totais, nunca os nomes)."""
    q = """query($u:String!){ user(login:$u){
          contributionsCollection{ restrictedContributionsCount contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } }
          repositoriesContributedTo(first:100, includeUserRepositories:true, contributionTypes:[COMMIT, PULL_REQUEST, REPOSITORY]){
            nodes{ nameWithOwner isFork languages(first:10){ edges{ size node{ name } } }
              docker: object(expression:"HEAD:Dockerfile"){ id } compose: object(expression:"HEAD:docker-compose.yml"){ id }
              workflows: object(expression:"HEAD:.github/workflows"){ id }
              pacote: object(expression:"HEAD:package.json"){ ... on Blob{ text } }
              requisitos: object(expression:"HEAD:requirements.txt"){ ... on Blob{ text } }
              pyproject: object(expression:"HEAD:pyproject.toml"){ ... on Blob{ text } }
              raiz: object(expression:"HEAD:"){ ... on Tree{ entries{ name } } } } } } }"""
    user = _api("graphql", {"query": q, "variables": {"u": USUARIO}})["data"]["user"]
    cc = user["contributionsCollection"]
    repos = [n for n in user["repositoriesContributedTo"]["nodes"] if not n["isFork"]]
    # linguagens mais usadas: cada repositório pesa pelos commits do usuário nele,
    # repartidos pela proporção de cada linguagem no código do repositório
    linguagens = {}
    for repo in repos:
        bordas = repo["languages"]["edges"]
        soma = sum(e["size"] for e in bordas)
        peso = buscar_commits(f" repo:{repo['nameWithOwner']}") if soma else 0
        for e in bordas:
            nome = e["node"]["name"]
            linguagens[nome] = linguagens.get(nome, 0) + peso * e["size"] / soma
    ferramentas = {}
    for repo in repos:
        for f in ferramentas_do_repo(repo):
            ferramentas[f] = ferramentas.get(f, 0) + 1
    meses = {}
    for w in cc["contributionCalendar"]["weeks"]:
        for dia in w["contributionDays"]:
            meses[dia["date"][:7]] = meses.get(dia["date"][:7], 0) + dia["contributionCount"]
    return {
        "meses": sorted(meses.items())[-12:],
        "ferramentas": sorted(ferramentas, key=lambda f: (-ferramentas[f], f.lower())),
        "commits": buscar_commits(),
        "total": cc["contributionCalendar"]["totalContributions"],
        "private": cc["restrictedContributionsCount"],
        "repos": repos,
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
    """Quatro números grandes (commits, contribuições, repositórios, linguagens) e a curva por mês."""
    W = 1000
    n_langs = sum(1 for _, n in d["linguagens"] if n / (sum(m for _, m in d["linguagens"]) or 1) >= .01)
    stats = [(str(d["commits"]), "commits"), (str(d["total"]), "contribuições em 1 ano"),
             (str(len(d["repos"])), "repositórios"), (str(n_langs), "linguagens")]
    partes = [rotulo(t, "NO GITHUB", 16)]
    for i, (v, l) in enumerate(stats):
        x = i * 250
        partes.append(f'<text class="n" x="{x-2}" y="84" font-size="44" letter-spacing="-1" fill="{t["txt"]}">{esc(v)}</text>'
                      f'<text class="m" x="{x}" y="112" font-size="14" fill="{t["dim"]}">{esc(l)}</text>')

    # contribuições por mês: a curva suave com o pico marcado
    partes.append(rotulo(t, "CONTRIBUIÇÕES POR MÊS", 170))
    y0, y1 = 212, 302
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
    svg(f"atividade{sufixo}.svg", W, y1 + 30, "".join(partes))


def linguagens(d, t, sufixo):
    """Linguagens mais usadas, pelos commits em cada repositório (privados entram só no total)."""
    W, lin = 1000, 34
    total = sum(n for _, n in d["linguagens"]) or 1
    itens = d["linguagens"][:5]
    resto = total - sum(n for _, n in itens)
    if resto > 0:
        itens.append(("outras", resto))
    partes = [rotulo(t, "LINGUAGENS MAIS USADAS", 16)]
    x0, x1 = 170, W - 60
    for i, (lang, n) in enumerate(itens):
        y = 58 + i * lin
        pct = n / total * 100
        topo = i == 0
        partes.append(icone(lang, 0, y - 13, 16, t["acc"] if topo else t["soft"]))
        partes.append(f'<text class="m" x="26" y="{y}" font-size="14" fill="{t["txt"] if topo else t["soft"]}">{esc(lang)}</text>'
                      f'<rect x="{x0}" y="{y-9}" width="{x1-x0}" height="6" rx="1" fill="{t["line"]}" fill-opacity=".55"/>'
                      f'<rect x="{x0}" y="{y-9}" width="{max(2, pct / 100 * (x1 - x0)):.1f}" height="6" rx="1" fill="{t["acc"] if topo else t["langs"][3]}"/>'
                      f'<text class="m" x="{W}" y="{y}" font-size="14" fill="{t["soft"] if topo else t["dim"]}" text-anchor="end">{pct:.0f}%</text>')
    svg(f"linguagens{sufixo}.svg", W, 58 + (len(itens) - 1) * lin + 10, "".join(partes))


def icone(nome, x, y, tam, cor_tema):
    """Ícone da marca (Simple Icons) num quadrado de tam px com canto em (x, y)."""
    item = ICONES.get(nome)
    if not item:
        return ""
    cor = item["cor"] if COR_ICONE == "marca" else cor_tema
    return f'<path transform="translate({x:.1f} {y:.1f}) scale({tam / 24:.4f})" d="{item["d"]}" fill="{cor}"/>'


def ferramentas(d, t, sufixo):
    """Ferramentas achadas nos repositórios em que o usuário contribui, em grade de quatro colunas."""
    W, lin, cols = 1000, 40, 4
    itens = [f for f in d["ferramentas"] if f in ICONES][:16]
    partes = [rotulo(t, "FERRAMENTAS", 16)]
    for i, nome in enumerate(itens):
        x, y = (i % cols) * 250, 58 + (i // cols) * lin
        partes.append(icone(nome, x, y - 15, 20, t["soft"]))
        partes.append(f'<text class="m" x="{x+32}" y="{y}" font-size="14" fill="{t["soft"]}">{esc(nome)}</text>')
    svg(f"ferramentas{sufixo}.svg", W, 58 + (max(len(itens), 1) - 1) // cols * lin + 10, "".join(partes))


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
    # Na Action, o GITHUB_TOKEN só vê o que é público: sem o PERFIL_TOKEN (um token pessoal
    # guardado nos secrets do repositório) os números cairiam, então esses cards ficam como estão.
    pessoal = bool(os.environ.get("PERFIL_TOKEN")) or not os.environ.get("GITHUB_ACTIONS")
    dados = coletar() if pessoal else None
    if not pessoal:
        print("sem PERFIL_TOKEN: atividade e linguagens ficam como estão")
    for sufixo, tema in TEMAS.items():
        header(tema, sufixo)
        if dados:
            atividade(dados, tema, sufixo)
            linguagens(dados, tema, sufixo)
            ferramentas(dados, tema, sufixo)
    versionar()
