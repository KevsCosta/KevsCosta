"""Gera as imagens do perfil (assets/) com dados reais da API do GitHub.

    pip install fonttools
    PERFIL_TOKEN=... python tools/gerar.py      (sem token, usa `gh auth token`)

Cada imagem sai em duas versões, escura e clara (-claro.svg), com fundo transparente,
para combinar com o tema de quem visita. A Action .github/workflows/perfil.yml roda
isto a cada 6 horas e só faz commit quando algo mudou.
Fontes embutidas: Space Grotesk e JetBrains Mono (SIL OFL).
"""
import base64, hashlib, html, io, json, os, re, subprocess, urllib.parse, urllib.request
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

ROOT = Path(__file__).resolve().parent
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


def coletar():
    """Números que só acumulam. Com um token pessoal entram os repositórios privados (só os totais, nunca os nomes)."""
    q = """query($u:String!){ user(login:$u){
          contributionsCollection{ restrictedContributionsCount contributionCalendar{ totalContributions } }
          repositoriesContributedTo(first:100, includeUserRepositories:true, contributionTypes:[COMMIT, PULL_REQUEST, REPOSITORY]){
            nodes{ nameWithOwner isFork languages(first:10){ edges{ size node{ name } } } } } } }"""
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
    return {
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
    """Quatro números grandes: commits, contribuições, repositórios e linguagens."""
    W = 1000
    n_langs = sum(1 for _, n in d["linguagens"] if n / (sum(m for _, m in d["linguagens"]) or 1) >= .01)
    stats = [(str(d["commits"]), "commits"), (str(d["total"]), "contribuições no último ano"),
             (str(len(d["repos"])), "repositórios com contribuição"), (str(n_langs), "linguagens")]
    partes = [rotulo(t, "NO GITHUB", 16)]
    for i, (v, l) in enumerate(stats):
        x = i * 250
        partes.append(f'<text class="n" x="{x-2}" y="84" font-size="44" letter-spacing="-1" fill="{t["txt"]}">{esc(v)}</text>'
                      f'<text class="m" x="{x}" y="112" font-size="14" fill="{t["dim"]}">{esc(l)}</text>')
    svg(f"atividade{sufixo}.svg", W, 120, "".join(partes))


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
    versionar()
