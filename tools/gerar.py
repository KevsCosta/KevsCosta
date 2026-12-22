"""Gera as imagens do perfil (assets/) com dados reais da API do GitHub, e a lista de projetos do README.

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
FICHA = [("ÁREA DE ESTUDO", "Segurança defensiva"), ("FOCO", "Detecção e análise de logs"), ("PROJETO PRINCIPAL", "Trama")]
FORA = {"KevsCosta"}                   # repositórios fora da lista de projetos
DESTAQUE = ["trama"]                  # sempre no topo da lista, nesta ordem

TEMAS = {
    "": {"txt": "#e6edf3", "soft": "#9da7b1", "dim": "#6e7781", "line": "#30363d", "acc": "#2cc5d8",
         "langs": ["#2cc5d8", "#1b8a99", "#8ee6f0", "#3d5a63", "#6e7781"]},
    "-claro": {"txt": "#1f2328", "soft": "#59636e", "dim": "#8c959f", "line": "#d8dee4", "acc": "#0b8a9b",
               "langs": ["#0b8a9b", "#5cc3d1", "#06525c", "#a9c9cf", "#8c959f"]},
}
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
PROJETO = "trama"                      # de onde sai a cobertura ATT&CK
NOTAS = "anotacoes"                    # de onde saem as anotações recentes
# As 14 táticas da matriz Enterprise do MITRE ATT&CK, na ordem da matriz.
TATICAS = [("TA0043", "Reconhecimento"), ("TA0042", "Desenvolvimento de recursos"), ("TA0001", "Acesso inicial"),
           ("TA0002", "Execução"), ("TA0003", "Persistência"), ("TA0004", "Escalada de privilégio"),
           ("TA0005", "Evasão de defesa"), ("TA0006", "Acesso a credenciais"), ("TA0007", "Descoberta"),
           ("TA0008", "Movimento lateral"), ("TA0009", "Coleta"), ("TA0011", "Comando e controle"),
           ("TA0010", "Exfiltração"), ("TA0040", "Impacto")]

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


def arquivo(repo, caminho):
    """Texto de um arquivo de outro repositório público do usuário."""
    return base64.b64decode(_api(f"repos/{USUARIO}/{repo}/contents/{caminho}")["content"]).decode("utf-8")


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
    return {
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
        f'<text class="c" x="{i*333}" y="158" font-size="12.5" letter-spacing="2" fill="{t["dim"]}">{esc(k)}</text>'
        f'<text class="r" x="{i*333}" y="185" font-size="18" fill="{t["acc"] if i == len(FICHA) - 1 else t["txt"]}">{esc(v)}</text>'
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

    # linguagens: uma barra fina e a legenda em linha
    yl = ys0 + 146
    partes.append(rotulo(t, "LINGUAGENS", yl))
    total = sum(n for _, n in d["linguagens"]) or 1
    itens = d["linguagens"][:4]
    resto = total - sum(n for _, n in itens)
    if resto > 0:
        itens.append(("outras", resto))
    x, gap = 0.0, 3
    larg = W - gap * (len(itens) - 1)
    lx = 0.0
    for i, (lang, n) in enumerate(itens):
        w = n / total * larg
        cor = t["langs"][i]
        partes.append(f'<rect x="{x:.1f}" y="{yl+22}" width="{w:.1f}" height="6" rx="1" fill="{cor}"/>')
        x += w + gap
        txt = f"{lang} {n/total*100:.0f}%"
        partes.append(f'<rect x="{lx:.1f}" y="{yl+46}" width="10" height="10" rx="1" fill="{cor}"/>'
                      f'<text class="m" x="{lx+16:.1f}" y="{yl+56}" font-size="14" fill="{t["soft"]}">{esc(txt)}</text>')
        lx += 16 + adv("Mono", txt, 14) + 30
    svg(f"atividade{sufixo}.svg", W, yl + 66, "".join(partes))


def cobertura(t, sufixo, tecnicas):
    """Matriz de táticas do ATT&CK com as técnicas que o projeto detecta."""
    W = 1000
    por_tatica = {}
    for tid, tat in tecnicas:
        por_tatica.setdefault(tat, []).append(tid)
    cobertas = sum(1 for tid, _ in TATICAS if tid in por_tatica)
    resumo = f"{len(tecnicas)} técnicas detectadas pelas regras do {PROJETO.capitalize()} · {cobertas} de {len(TATICAS)} táticas"
    partes = [rotulo(t, "COBERTURA MITRE ATT&CK", 16),
              f'<text class="m" x="0" y="46" font-size="14" fill="{t["soft"]}">{esc(resumo)}</text>']
    meia, lin, y0 = 7, 34, 82
    largura = (W - 30) / 2
    for i, (tid, nome) in enumerate(TATICAS):
        x = (i // meia) * (largura + 30)
        y = y0 + (i % meia) * lin
        tem = por_tatica.get(tid, [])
        partes.append(f'<line x1="{x:.1f}" y1="{y+12}" x2="{x+largura:.1f}" y2="{y+12}" stroke="{t["line"]}" stroke-opacity=".6"/>')
        partes.append(f'<circle cx="{x+4:.1f}" cy="{y-4}" r="3" fill="{t["acc"] if tem else "none"}" stroke="{t["acc"] if tem else t["dim"]}" stroke-opacity="{1 if tem else .6}"/>'
                      f'<text class="r" x="{x+16:.1f}" y="{y+1}" font-size="14.5" fill="{t["txt"] if tem else t["dim"]}">{esc(nome)}</text>')
        cx = x + largura
        for tec in sorted(tem, reverse=True):
            cw = adv("Code", tec, 12.5) + 16
            cx -= cw
            partes.append(f'<rect x="{cx:.1f}" y="{y-13}" width="{cw:.1f}" height="20" rx="10" fill="{t["acc"]}" fill-opacity=".12" stroke="{t["acc"]}" stroke-opacity=".45"/>'
                          f'<text class="c" x="{cx+8:.1f}" y="{y+1}" font-size="12.5" fill="{t["acc"]}">{esc(tec)}</text>')
            cx -= 6
        if not tem:
            partes.append(f'<text class="c" x="{x+largura:.1f}" y="{y+1}" font-size="12.5" fill="{t["dim"]}" fill-opacity=".7" text-anchor="end">—</text>')
    svg(f"cobertura{sufixo}.svg", W, y0 + (meia - 1) * lin + 22, "".join(partes))


def tecnicas_do_projeto():
    """Técnicas que as regras do projeto realmente usam, com a tática de cada uma."""
    mitre = arquivo(PROJETO, "src/mitre.js")
    regras = arquivo(PROJETO, "src/rules.js")
    tatica = dict(re.findall(r"'(T\d{4}(?:\.\d{3})?)':\s*\{[^}]*?tactic:\s*'(TA\d{4})'", mitre))
    usadas = {tid for bloco in re.findall(r"mitre:\s*\[([^\]]*)\]", regras) for tid in re.findall(r"T\d{4}(?:\.\d{3})?", bloco)}
    return sorted((tid, tatica[tid]) for tid in usadas if tid in tatica)


def trocar_bloco(nome, linhas):
    inicio, fim = f"<!-- {nome}:inicio -->", f"<!-- {nome}:fim -->"
    readme = ROOT.parent / "README.md"
    texto = readme.read_text(encoding="utf-8")
    a, b = texto.index(inicio), texto.index(fim) + len(fim)
    novo = texto[:a] + inicio + "\n" + "\n".join(linhas) + "\n" + fim + texto[b:]
    readme.write_text(novo, encoding="utf-8")
    print(f"README.md: {nome}, {len(linhas)} linhas{'' if novo != texto else ' (sem mudança)'}")


def notas(quantas=3):
    """As anotações mais recentes do repositório de notas, pela data em que cada uma foi criada."""
    arvore = _api(f"repos/{USUARIO}/{NOTAS}/git/trees/HEAD?recursive=1")["tree"]
    lista = []
    for item in arvore:
        caminho = item["path"]
        if item["type"] != "blob" or not caminho.endswith(".md") or "/" not in caminho:
            continue
        # data de criação: o commit mais antigo que mexeu no arquivo
        commits = _api(f"repos/{USUARIO}/{NOTAS}/commits?path={caminho}&per_page=100")
        quando = commits[-1]["commit"]["author"]["date"][:10]
        texto = arquivo(NOTAS, caminho)
        titulo = next((l[2:].strip() for l in texto.splitlines() if l.startswith("# ")), Path(caminho).stem)
        lista.append((quando, titulo, caminho))
    lista.sort(reverse=True)
    linhas = [f"- [{titulo}](https://github.com/{USUARIO}/{NOTAS}/blob/HEAD/{caminho}) · `{q[8:10]}/{q[5:7]}/{q[:4]}`"
              for q, titulo, caminho in lista[:quantas]]
    trocar_bloco("notas", linhas)


def projetos():
    """Reescreve a lista de projetos no README, entre os marcadores."""
    repos = [r for r in _api(f"users/{USUARIO}/repos?type=owner&sort=pushed&per_page=100")
             if not r["private"] and not r["fork"] and not r["archived"] and r["name"] not in FORA]
    repos.sort(key=lambda r: DESTAQUE.index(r["name"]) if r["name"] in DESTAQUE else len(DESTAQUE))
    linhas = []
    for r in repos:
        demo = f" · [demo]({r['homepage']})" if r["homepage"] else ""
        desc = f" · {r['description']}" if r["description"] else ""
        linhas.append(f"- **[{r['name']}]({r['html_url']})**{desc}{demo}")
    trocar_bloco("projetos", linhas)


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
    tecnicas = tecnicas_do_projeto()
    for sufixo, tema in TEMAS.items():
        header(tema, sufixo)
        cobertura(tema, sufixo, tecnicas)
        atividade(dados, tema, sufixo)
    projetos()
    notas()
    versionar()
