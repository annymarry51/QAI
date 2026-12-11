"""Análise dos dados coletados pelo dispositivo QAI (Cap. 5 do TCC2).

Uso:
    python analise/analisar.py          # baixa os dados do Supabase e gera tudo
    python analise/analisar.py --csv    # usa analise/dados/leituras.csv, sem rede

Gera:
    analise/dados/leituras.csv                       cópia bruta dos dados
    TCC2AnaERafael/imagens/resultados/*.pdf          gráficos
    TCC2AnaERafael/tabelas/resultados_*.tex          tabelas para o LaTeX

Configuração em analise/.env (ver .env.example).

A comparação com a ABNT NBR 17037 é indicativa: não houve instrumento de
referência. Por isso, cada leitura é classificada como dentro, fora ou
indeterminada (quando a distância até o limite é menor que a exatidão
declarada pelo fabricante do sensor).
"""

import argparse
import json
import math
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

PASTA = Path(__file__).resolve().parent
RAIZ = PASTA.parent
CSV = PASTA / "dados" / "leituras.csv"
PASTA_FIG = RAIZ / "TCC2AnaERafael" / "imagens" / "resultados"
PASTA_TAB = RAIZ / "TCC2AnaERafael" / "tabelas"
FUSO = "America/Maceio"  # Sergipe: UTC-3, sem horário de verão

# Uma coleta é um bloco contínuo de leituras do mesmo local. Um intervalo maior que
# LACUNA_SESSAO_MIN separa duas coletas; coletas com menos de MIN_LEITURAS (testes,
# ajustes antes do experimento) são descartadas e listadas no terminal.
LACUNA_SESSAO_MIN = 10
MIN_LEITURAS = 10
LACUNA_GRAFICO_S = 120  # acima disso, o gráfico interrompe a linha (dado ausente)

# Nome usado no texto para cada valor da coluna de local (sem diferenciar maiúsculas).
NOMES_LOCAIS = {
    "103": "Sala 103",
    "biblioteca": "BICAMPI",
    "sala pet": "Laboratório de Robótica",
}

# Nome abreviado nas tabelas, cujas colunas são estreitas.
NOMES_TABELA = {
    "Laboratório de Robótica": "Lab. de Robótica",
}

# Mesmos limites de include/indicadores.h (ABNT NBR 17037).
# exatidao(v) = exatidão declarada no datasheet para a leitura v.
INDICADORES = [
    # coluna, nome no texto, unidade, mínimo, máximo, exatidão
    ("CO2", "CO\\textsubscript{2}", "ppm", None, 400 + 700, lambda v: 50 + 0.025 * v),        # SCD41
    # SPS30 (datasheet v2.0): MP2,5 ±(5 µg/m³ + 5% VM) até 100 µg/m³ e ±10% VM acima;
    # MP10 ±25 µg/m³ até 100 µg/m³ e ±25% VM acima (estimado a partir da distribuição de tamanhos).
    ("mc2p5", "MP\\textsubscript{2,5}", "µg/m³", None, 25, lambda v: 5 + 0.05 * v if v <= 100 else 0.10 * v),
    ("mc10p0", "MP\\textsubscript{10}", "µg/m³", None, 50, lambda v: 25 if v <= 100 else 0.25 * v),
    ("temperaturaSHT", "Temperatura", "°C", 21, 26, lambda v: 0.2),                           # SHT40
    ("umidadeSHT", "Umidade relativa", "\\%", 35, 65, lambda v: 1.8),                        # SHT40
]

# Valores fisicamente impossíveis ou fora da faixa de operação dos sensores.
FAIXA_POSSIVEL = {
    "CO2": (300, 10000),
    "mc2p5": (0, 1000),
    "mc10p0": (0, 1000),
    "temperaturaSHT": (0, 50),
    "umidadeSHT": (0, 100),
}


# ---------------------------------------------------------------- utilidades

def ler_env():
    env = {}
    arq = PASTA / ".env"
    if arq.exists():
        for linha in arq.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                k, v = linha.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("SUPABASE_URL", "SUPABASE_KEY", "COLUNA_LOCAL", "COLUNA_TEMPO"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def br(v, casas=1):
    """Número com vírgula decimal."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "--"
    return f"{round(v, casas) + 0.0:.{casas}f}".replace(".", ",")  # + 0.0 evita "-0,0"


def tex(texto):
    """Escapa caracteres especiais do LaTeX."""
    for a, b in [("\\", "\\textbackslash{}"), ("&", "\\&"), ("%", "\\%"), ("$", "\\$"),
                 ("#", "\\#"), ("_", "\\_"), ("{", "\\{"), ("}", "\\}")]:
        texto = texto.replace(a, b)
    return texto


def slug(texto):
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-") or "local"


def eixo_br(ax):
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",")))


# ---------------------------------------------------------------- dados

def baixar(env):
    url, chave = env.get("SUPABASE_URL"), env.get("SUPABASE_KEY")
    if not url or not chave:
        sys.exit("Preencha SUPABASE_URL e SUPABASE_KEY em analise/.env (veja .env.example).")
    base = url.split("?")[0]
    cabecalhos = {"apikey": chave}
    if chave.count(".") == 2:  # chave antiga (JWT) também precisa do Authorization
        cabecalhos["Authorization"] = "Bearer " + chave
    tempo = env.get("COLUNA_TEMPO", "created_at")
    linhas, pagina = [], 1000
    while True:
        q = f"{base}?select=*&order={tempo}.asc&limit={pagina}&offset={len(linhas)}"
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers=cabecalhos), timeout=60) as r:
                lote = json.load(r)
        except urllib.error.HTTPError as e:
            corpo = e.read().decode("utf-8", "replace")[:300]
            dica = ""
            if e.code == 401:
                dica = ("\nA chave foi recusada. Confira se ela é do mesmo projeto da URL "
                        "(Project Settings > API Keys) e prefira a chave secreta (sb_secret_...).")
            sys.exit(f"Erro {e.code} ao ler o Supabase: {corpo}{dica}")
        linhas += lote
        if len(lote) < pagina:
            break
    if not linhas:
        sys.exit("A consulta não retornou linhas. Se a chave for a publicável, a tabela "
                 "provavelmente não tem política RLS de leitura: use a chave secreta.")
    CSV.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(linhas)
    df.to_csv(CSV, index=False, encoding="utf-8")
    print(f"{len(df)} linhas salvas em {CSV}")
    return df


def preparar(df, env):
    col_local = env.get("COLUNA_LOCAL", "local")
    col_tempo = env.get("COLUNA_TEMPO", "created_at")
    faltando = [c for c in [col_local, col_tempo] + [i[0] for i in INDICADORES] + ["temperaturaSCD", "umidadeSCD"]
                if c not in df.columns]
    if faltando:
        sys.exit(f"Colunas não encontradas: {faltando}\nColunas da tabela: {list(df.columns)}\n"
                 "Ajuste COLUNA_LOCAL / COLUNA_TEMPO em analise/.env.")
    df = df.copy()
    df["tempo"] = pd.to_datetime(df[col_tempo], utc=True, format="ISO8601").dt.tz_convert(FUSO)
    if "Dispositivo" in df.columns:
        df = df[df["Dispositivo"] == 1]
    df = df[df[col_local].notna() & (df[col_local].astype(str).str.strip() != "")]
    chave = df[col_local].astype(str).str.strip()
    df["local"] = chave.map(lambda v: NOMES_LOCAIS.get(v.lower(), v))
    return df.sort_values("tempo")


def coletas(df):
    """Separa as leituras em coletas contínuas e descarta testes curtos."""
    validas, descartadas = [], []
    for local, g in df.groupby("local"):
        bloco = (g["tempo"].diff().dt.total_seconds() > LACUNA_SESSAO_MIN * 60).cumsum()
        for _, c in g.groupby(bloco):
            if len(c) < MIN_LEITURAS or c["CO2"].isna().all():
                descartadas.append((local, c))
            else:
                validas.append([local, c])
    for local, c in descartadas:
        print(f"descartada: {local}, {c['tempo'].iloc[0]:%d/%m %Hh%M}--{c['tempo'].iloc[-1]:%Hh%M}, "
              f"{len(c)} leituras")
    validas.sort(key=lambda lc: lc[1]["tempo"].iloc[0])
    nomes = [l for l, _ in validas]
    for lc in validas:  # mesmo local em mais de um dia: acrescenta a data ao nome
        if nomes.count(lc[0]) > 1:
            lc[0] = f"{lc[0]} ({lc[1]['tempo'].iloc[0]:%d/%m})"
    return [tuple(lc) for lc in validas]


def com_quebras(g):
    """Insere linhas vazias nas lacunas para o gráfico não ligar pontos distantes."""
    lacuna = g["tempo"].diff().dt.total_seconds() > LACUNA_GRAFICO_S
    vazias = pd.DataFrame({"tempo": g.loc[lacuna, "tempo"] - pd.Timedelta(seconds=1)})
    return pd.concat([g, vazias]).sort_values("tempo")


# ---------------------------------------------------------------- análises

def classificar(v, minimo, maximo, exatidao):
    """dentro / fora / indeterminado, considerando a exatidão do sensor."""
    e = exatidao(v)
    if maximo is not None:
        if v > maximo + e:
            return "fora"
        if v >= maximo - e:
            return "indeterminado"
    if minimo is not None:
        if v < minimo - e:
            return "fora"
        if v <= minimo + e:
            return "indeterminado"
    return "dentro"


def funcionamento(g):
    t = g["tempo"]
    intervalos = t.diff().dt.total_seconds().dropna()
    mediano = intervalos.median() if len(intervalos) else float("nan")
    duracao = (t.iloc[-1] - t.iloc[0]).total_seconds()
    esperadas = duracao / mediano + 1 if mediano and mediano > 0 else len(g)
    impossiveis = sum(((g[c] < a) | (g[c] > b)).sum() for c, (a, b) in FAIXA_POSSIVEL.items())
    return {
        "inicio": t.iloc[0], "fim": t.iloc[-1], "duracao_min": duracao / 60,
        "leituras": len(g), "intervalo_s": mediano,
        "completude": 100 * min(len(g) / esperadas, 1),
        "lacunas": int((intervalos > 120).sum()),
        "impossiveis": int(impossiveis),
    }


def faixa(minimo, maximo):
    """Faixa de referência da norma, como aparece na tabela (ex.: "≤ 1100", "21 a 26")."""
    n = lambda v: f"{v:g}".replace(".", ",")
    if minimo is None:
        return f"$\\leq$ {n(maximo)}"
    return f"{n(minimo)} a {n(maximo)}"


def indicadores(g):
    res = []
    for col, nome, un, mn, mx, exat in INDICADORES:
        v = g[col].dropna()
        cls = v.apply(lambda x: classificar(x, mn, mx, exat)).value_counts(normalize=True) * 100
        res.append({
            "coluna": col, "nome": nome, "unidade": un, "faixa": faixa(mn, mx),
            "media": v.mean(), "min": v.min(), "max": v.max(), "dp": v.std(),
            "dentro": cls.get("dentro", 0.0), "indet": cls.get("indeterminado", 0.0), "fora": cls.get("fora", 0.0),
        })
    return res


def coerencia(g):
    co2 = g["CO2"].dropna()
    return {
        "co2_inicio": co2.iloc[0], "co2_fim": co2.iloc[-1],
        "co2_min": co2.min(), "co2_max": co2.max(),
        "dif_t": (g["temperaturaSCD"] - g["temperaturaSHT"]).mean(),
        "dif_ur": (g["umidadeSCD"] - g["umidadeSHT"]).mean(),
    }


# ---------------------------------------------------------------- gráficos

def grafico_local(local, g):
    g = com_quebras(g)
    fig, ax = plt.subplots(4, 1, figsize=(8, 10), sharex=True)
    ax[0].plot(g["tempo"], g["CO2"], color="#1f4e79")
    ax[0].axhline(1100, color="#c0392b", ls="--", label="Limite NBR 17037 (1100 ppm)")
    ax[0].set_ylabel("CO$_2$ (ppm)")

    # MP2,5 mais grossa e por baixo: quando MP10 coincide com MP2,5, as duas continuam visíveis
    ax[1].plot(g["tempo"], g["mc2p5"], color="#7d3c98", lw=3.5, alpha=0.5, label="MP$_{2,5}$")
    ax[1].plot(g["tempo"], g["mc10p0"], color="#b9770e", label="MP$_{10}$")
    ax[1].axhline(25, color="#7d3c98", ls="--", lw=1, label="Limite MP$_{2,5}$ (25)")
    ax[1].axhline(50, color="#b9770e", ls="--", lw=1, label="Limite MP$_{10}$ (50)")
    ax[1].set_ylabel("MP (µg/m³)")

    ax[2].plot(g["tempo"], g["temperaturaSHT"], color="#c0392b")
    ax[2].axhspan(21, 26, color="#27ae60", alpha=0.12, label="Faixa NBR 17037 (21 a 26 °C)")
    ax[2].set_ylabel("Temperatura (°C)")

    ax[3].plot(g["tempo"], g["umidadeSHT"], color="#2471a3")
    ax[3].axhspan(35, 65, color="#27ae60", alpha=0.12, label="Faixa NBR 17037 (35 a 65 %)")
    ax[3].set_ylabel("Umidade relativa (%)")
    ax[3].set_xlabel("Horário")
    ax[3].xaxis.set_major_formatter(mdates.DateFormatter("%Hh%M", tz=g["tempo"].dt.tz))

    for a in ax:
        a.grid(alpha=0.3)
        a.legend(loc="best", fontsize=8)
        eixo_br(a)
    fig.tight_layout()
    arq = PASTA_FIG / f"{slug(local)}.pdf"
    fig.savefig(arq, metadata={"CreationDate": None})  # sem data: rodar de novo não altera o arquivo
    plt.close(fig)
    return arq


def grafico_co2(grupos):
    fig, ax = plt.subplots(figsize=(8, 4))
    for local, g in grupos:
        g = com_quebras(g)
        minutos = (g["tempo"] - g["tempo"].iloc[0]).dt.total_seconds() / 60
        ax.plot(minutos, g["CO2"], label=local)
    ax.axhline(1100, color="#c0392b", ls="--", label="Limite NBR 17037 (1100 ppm)")
    ax.set_xlabel("Minutos desde o início da coleta")
    ax.set_ylabel("CO$_2$ (ppm)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    eixo_br(ax)
    fig.tight_layout()
    arq = PASTA_FIG / "co2-comparativo.pdf"
    fig.savefig(arq, metadata={"CreationDate": None})  # sem data: rodar de novo não altera o arquivo
    plt.close(fig)
    return arq


# ---------------------------------------------------------------- tabelas

def tabela(arquivo, legenda, label, colunas, cabecalho, linhas, nota, tamanho="small"):
    # sinal de menos tipográfico nos números negativos
    linhas = [[f"$-${c[1:]}" if re.fullmatch(r"-[0-9,]+", c) else c for c in l] for l in linhas]
    corpo = "\n".join(" & ".join(l) + " \\\\" for l in linhas)
    conteudo = f"""% Gerado por analise/analisar.py -- não edite à mão.
\\begin{{table}}[htbp]
\\centering
\\caption{{{legenda}}}
\\label{{{label}}}
\\{tamanho}
\\begin{{tabularx}}{{\\textwidth}}{{{colunas}}}
\\toprule
{cabecalho} \\\\
\\midrule
{corpo}
\\bottomrule
\\end{{tabularx}}
\\source{{Fonte: Autores (2026).{(' ' + nota) if nota else ''}}}
\\end{{table}}
"""
    (PASTA_TAB / arquivo).write_text(conteudo, encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--csv", action="store_true", help="usar analise/dados/leituras.csv em vez da API")
    args = p.parse_args()

    env = ler_env()
    if args.csv:
        if not CSV.exists():
            sys.exit(f"{CSV} não existe; rode uma vez sem --csv.")
        df = pd.read_csv(CSV)
    else:
        df = baixar(env)
    df = preparar(df, env)
    if df.empty:
        sys.exit("Nenhuma leitura com local preenchido.")

    PASTA_FIG.mkdir(parents=True, exist_ok=True)
    PASTA_TAB.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42})  # PDF vetorial, fontes embutidas

    grupos = coletas(df)
    if not grupos:
        sys.exit("Nenhuma coleta com pelo menos MIN_LEITURAS leituras.")
    lin_func, lin_ind, lin_coe = [], [], []
    for local, g in grupos:
        f, ind, c = funcionamento(g), indicadores(g), coerencia(g)
        print(f"\n=== {local} ===")
        print(f"  {f['inicio']:%d/%m %Hh%M} a {f['fim']:%Hh%M} ({br(f['duracao_min'], 0)} min), "
              f"{f['leituras']} leituras, intervalo mediano {br(f['intervalo_s'], 0)} s, "
              f"completude {br(f['completude'])} %, lacunas > 2 min: {f['lacunas']}, "
              f"valores impossíveis: {f['impossiveis']}")
        for i in ind:
            print(f"  {i['coluna']:15s} média {br(i['media'])}  mín {br(i['min'])}  máx {br(i['max'])}  "
                  f"dentro {br(i['dentro'])} %  indet. {br(i['indet'])} %  fora {br(i['fora'])} %")
        print(f"  CO2 início {br(c['co2_inicio'], 0)} -> fim {br(c['co2_fim'], 0)} ppm; "
              f"SCD41 - SHT40: {br(c['dif_t'])} °C, {br(c['dif_ur'])} % UR")
        print(f"  gráfico: {grafico_local(local, g)}")

        nome = tex(NOMES_TABELA.get(local, local))
        lin_func.append([nome, f"{f['inicio']:%d/%m}", f"{f['inicio']:%Hh%M}--{f['fim']:%Hh%M}",
                         br(f["duracao_min"], 0), str(f["leituras"]), br(f["intervalo_s"], 0),
                         br(f["completude"]), str(f["lacunas"]), str(f["impossiveis"])])
        for k, i in enumerate(ind):
            lin_ind.append([nome if k == 0 else "", f"{i['nome']} ({i['unidade']})", i["faixa"], br(i["media"]),
                            br(i["min"]), br(i["max"]), br(i["dentro"]), br(i["indet"]), br(i["fora"])])
        lin_coe.append([nome, br(c["co2_inicio"], 0), br(c["co2_fim"], 0), br(c["co2_min"], 0),
                        br(c["co2_max"], 0), br(c["dif_t"]), br(c["dif_ur"])])
    print(f"\ngráfico: {grafico_co2(grupos)}")

    X = ">{\\raggedright\\arraybackslash}X"
    N = ">{\\centering\\arraybackslash}X"  # colunas numéricas que quebram linha no cabeçalho
    tabela("resultados_funcionamento.tex", "Funcionamento do dispositivo em cada coleta",
           "tab:res_funcionamento", f"{X} c c " + " ".join([N] * 6),
           "Local & Data & Horário & Duração (min) & Leituras & Intervalo mediano (s) & Comple\\-tude (\\%) & Lacunas $>$ 2~min & Valores impos\\-síveis",
           lin_func, "Completude: leituras gravadas em relação às esperadas pelo intervalo mediano.")
    tabela("resultados_indicadores.tex",
           "Leituras em cada ambiente comparadas, de forma indicativa, aos limites da ABNT NBR 17037",
           "tab:res_indicadores", ">{\\raggedright\\arraybackslash}p{1.6cm} >{\\raggedright\\arraybackslash}p{2.8cm} " + " ".join([N] * 7),
           "Local & Indicador & Faixa NBR 17037 & Média & Mín. & Máx. & Dentro (\\%) & Indeterm. (\\%) & Fora (\\%)",
           lin_ind, "Indeterminado: distância até o limite menor que a exatidão declarada pelo fabricante. "
                    "Para MP, a norma usa a média de 24 horas; os valores referem-se apenas ao período da coleta.",
           tamanho="footnotesize")
    tabela("resultados_coerencia.tex", "Variação do CO\\textsubscript{2} e concordância entre os sensores de temperatura e umidade",
           "tab:res_coerencia", f"{X} " + " ".join([N] * 6),
           "Local & CO\\textsubscript{2} início (ppm) & CO\\textsubscript{2} fim (ppm) & CO\\textsubscript{2} mín. (ppm) & CO\\textsubscript{2} máx. (ppm) & $\\Delta T$ (°C) & $\\Delta$UR (\\%)",
           lin_coe, "$\\Delta T$ e $\\Delta$UR: diferença média entre as leituras do SCD41 e do SHT40 (SCD41 $-$ SHT40).")
    print(f"tabelas: {PASTA_TAB / 'resultados_*.tex'}")


if __name__ == "__main__":
    main()
