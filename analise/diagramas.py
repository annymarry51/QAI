"""Gera os diagramas do TCC2 em PDF vetorial.

Uso:
    python analise/diagramas.py

Gera:
    TCC2AnaERafael/imagens/arquitetura.pdf      arquitetura do sistema
    TCC2AnaERafael/imagens/fluxo-firmware.pdf   diagrama de blocos do firmware
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

PASTA = Path(__file__).resolve().parent.parent / "TCC2AnaERafael" / "imagens"
plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42})

AZUL, VERDE, LARANJA, CINZA, ROXO = "#dbe9f6", "#dff0d8", "#fdebd0", "#eeeeee", "#e8daef"


def caixa(ax, x, y, w, h, texto, cor, negrito_titulo=True, fonte=9):
    """Caixa centrada em (x, y). A primeira linha do texto sai em negrito."""
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=cor, ec="#333333", lw=1))
    linhas = texto.split("\n")
    if negrito_titulo and len(linhas) > 1:
        ax.text(x, y + h / 2 - 0.12, linhas[0], ha="center", va="top", fontsize=fonte, fontweight="bold")
        ax.text(x, y - 0.06, "\n".join(linhas[1:]), ha="center", va="center", fontsize=fonte - 1, linespacing=1.3)
    else:
        ax.text(x, y, texto, ha="center", va="center", fontsize=fonte,
                fontweight="bold" if negrito_titulo else "normal", linespacing=1.3)


def seta(ax, a, b, texto="", lado="cima", estilo="-|>", tracejada=False, desloc=0.12, cor="#333333"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=estilo, mutation_scale=12, lw=1.1, color=cor,
                                 linestyle="--" if tracejada else "-", shrinkA=0, shrinkB=0))
    if texto:
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if lado == "cima":
            ax.text(mx, my + desloc, texto, ha="center", va="bottom", fontsize=7.5)
        elif lado == "baixo":
            ax.text(mx, my - desloc, texto, ha="center", va="top", fontsize=7.5)
        elif lado == "direita":
            ax.text(mx + desloc, my, texto, ha="left", va="center", fontsize=7.5)
        else:
            ax.text(mx - desloc, my, texto, ha="right", va="center", fontsize=7.5)


def salvar(fig, nome):
    arq = PASTA / nome
    fig.savefig(arq, bbox_inches="tight", metadata={"CreationDate": None})
    plt.close(fig)
    print(arq)


def arquitetura():
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.set_xlim(0, 16.4)
    ax.set_ylim(0.9, 6.6)
    ax.axis("off")

    # contorno do dispositivo
    ax.add_patch(FancyBboxPatch((0.15, 1.2), 7.6, 5.2, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc="none", ec="#777777", lw=1, ls="--"))
    ax.text(0.35, 6.25, "Dispositivo", ha="left", va="center", fontsize=8.5, color="#555555", style="italic")

    caixa(ax, 1.75, 5.35, 2.9, 0.8, "SCD41\nCO$_2$ (NDIR)", AZUL)
    caixa(ax, 1.75, 4.15, 2.9, 0.8, "SHT40\ntemperatura e umidade", AZUL)
    caixa(ax, 1.75, 2.95, 2.9, 0.8, "SPS30\nmaterial particulado", AZUL)
    caixa(ax, 5.75, 4.15, 2.8, 1.6, "ESP32-S3\nlê os sensores,\navalia as leituras\ne monta o JSON", VERDE)
    caixa(ax, 5.75, 1.95, 3.3, 0.8, "Alimentação\nfonte 12 V e módulo 5 V / 3,3 V", CINZA)

    seta(ax, (3.2, 5.35), (4.35, 4.6), "I²C", "cima", estilo="<|-|>", desloc=0.05)
    seta(ax, (3.2, 4.15), (4.35, 4.15), "I²C", "cima", estilo="<|-|>", desloc=0.05)
    seta(ax, (3.2, 2.95), (4.35, 3.7), "UART", "baixo", estilo="<|-|>", desloc=0.05)
    seta(ax, (5.75, 2.35), (5.75, 3.35))

    caixa(ax, 9.9, 4.15, 2.1, 1.0, "Roteador\nWi-Fi / Internet", LARANJA)
    caixa(ax, 14.5, 4.15, 3.4, 1.6, "Supabase\nAPI REST e banco de\ndados PostgreSQL\n(uma linha por leitura)", ROXO)
    caixa(ax, 14.5, 1.75, 3.4, 1.2, "Análise (Python)\ngráficos e tabelas\nda Seção 5", CINZA)
    caixa(ax, 9.9, 1.75, 2.4, 0.8, "Notebook (USB)\nmonitor serial", CINZA)

    seta(ax, (7.15, 4.15), (8.85, 4.15), "Wi-Fi", "cima", desloc=0.08)
    seta(ax, (10.95, 4.15), (12.8, 4.15), "HTTPS POST\n(JSON)", "cima", desloc=0.08)
    seta(ax, (14.5, 3.35), (14.5, 2.35), "leitura dos dados\n(API REST)", "direita", desloc=0.1)
    seta(ax, (7.15, 3.6), (8.7, 2.15), "", tracejada=True)
    ax.text(8.05, 3.05, "painel de leituras\n(depuração)", ha="left", va="bottom", fontsize=7.5)

    salvar(fig, "arquitetura.pdf")


def fluxo_firmware():
    fig, ax = plt.subplots(figsize=(8.2, 8.6))
    ax.set_xlim(0, 11)
    ax.set_ylim(1.2, 11.6)
    ax.axis("off")
    x = 4.2
    w = 4.6

    # inicialização
    caixa(ax, x, 11.0, 2.4, 0.6, "Início (energizado)", CINZA)
    caixa(ax, x, 9.8, w, 1.25, "Inicialização (setup)\nconecta ao Wi-Fi; inicia o SHT40 e o SPS30;\n"
                               "reinicia o SCD41 e inicia sua medição", VERDE)
    seta(ax, (x, 10.7), (x, 10.43))

    # ciclo
    etapas = [
        (8.35, "Lê o SCD41\nCO$_2$, temperatura e umidade", AZUL),
        (7.05, "Lê o SPS30\nmaterial particulado", AZUL),
        (5.75, "Lê o SHT40\ntemperatura e umidade", AZUL),
        (4.45, "Avalia as leituras\nsituação e tendência (NBR 17037)", LARANJA),
        (3.15, "Monta o JSON e envia\nHTTPS POST para o Supabase", ROXO),
        (1.85, "Atualiza o painel e aguarda 60 s\n(o painel é redesenhado a cada 1 s)", CINZA),
    ]
    h = 0.95
    seta(ax, (x, 9.17), (x, 8.35 + h / 2))
    for i, (y, txt, cor) in enumerate(etapas):
        caixa(ax, x, y, w, h, txt, cor)
        if i + 1 < len(etapas):
            seta(ax, (x, y - h / 2), (x, etapas[i + 1][0] + h / 2))

    # falha de leitura -> espera 5 s e recomeça
    xf = 8.9
    caixa(ax, xf, 7.05, 2.6, 1.0, "Falha na leitura\nmostra o erro e\naguarda 5 s", "#f9d6d5")
    for y in (8.35, 7.05, 5.75):
        seta(ax, (x + w / 2, y), (xf - 1.3, 7.05 + (y - 7.05) * 0.35), tracejada=True, cor="#b03a2e")
    ax.text(xf, 8.05, "erro", ha="center", va="bottom", fontsize=7.5, color="#b03a2e")
    # volta ao início do ciclo
    ax.add_patch(FancyArrowPatch((xf, 7.55), (xf, 8.95), arrowstyle="-", lw=1.1, color="#b03a2e", ls="--"))
    ax.add_patch(FancyArrowPatch((xf, 8.95), (x + 0.6, 8.95), arrowstyle="-", lw=1.1, color="#b03a2e", ls="--"))
    ax.add_patch(FancyArrowPatch((x + 0.6, 8.95), (x + 0.6, 8.35 + h / 2), arrowstyle="-|>", mutation_scale=12,
                                 lw=1.1, color="#b03a2e", ls="--", shrinkA=0, shrinkB=0))

    # repetição do ciclo
    xl = 1.2
    ax.add_patch(FancyArrowPatch((x - w / 2, 1.85), (xl, 1.85), arrowstyle="-", lw=1.1, color="#333333"))
    ax.add_patch(FancyArrowPatch((xl, 1.85), (xl, 8.35), arrowstyle="-", lw=1.1, color="#333333"))
    ax.add_patch(FancyArrowPatch((xl, 8.35), (x - w / 2, 8.35), arrowstyle="-|>", mutation_scale=12, lw=1.1,
                                 color="#333333", shrinkA=0, shrinkB=0))
    ax.text(xl - 0.12, 5.1, "ciclo de leitura (loop): cerca de 71 s", rotation=90, ha="right", va="center",
            fontsize=7.5)

    salvar(fig, "fluxo-firmware.pdf")


if __name__ == "__main__":
    arquitetura()
    fluxo_firmware()
