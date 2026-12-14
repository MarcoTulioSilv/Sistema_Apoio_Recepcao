"""Gráficos do painel de indicadores (DD-133): funções puras que recebem as contagens e devolvem o SVG como texto, o
mesmo na tela e no PDF (o WeasyPrint desenha SVG). Sem biblioteca de gráficos e sem script: a cor vem de classes
(`serie-1` a `serie-6`, na ordem fixa validada para daltonismo) que a folha de estilo de cada lado define; o texto do
SVG usa a fonte da página. Cada marca leva um <title> com o nome e o número, e o SVG inteiro um rótulo acessível; a
tabela de cada gráfico fica ao lado, na tela.

Regras de desenho (skill de gráficos): marcas finas, pontas arredondadas de 4 px presas à base, 2 px de superfície
entre as partes, grade discreta, cor da categoria sempre na mesma ordem e nunca pela posição no ranking."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape

_SEM_PROPORCAO = 'preserveAspectRatio="none" aria-hidden="true" focusable="false"'  # barras que esticam na grade
MAXIMO_SERIES = 6  # a paleta validada tem seis cores; o que passar disso vira "Outros" antes de chegar aqui


@dataclass(frozen=True, slots=True)
class Parte:
    rotulo: str
    valor: int


def percentual(valor: int, total: int) -> str:
    """ "42%", arredondado; "0%" sem total."""
    return f"{round(100 * valor / total)}%" if total else "0%"


def _serie(indice: int) -> str:
    return f"serie-{indice % MAXIMO_SERIES + 1}"


def _titulo(rotulo: str, valor: int, total: int | None = None) -> str:
    texto = f"{rotulo}: {valor}" + (f" ({percentual(valor, total)})" if total is not None else "")
    return f"<title>{escape(texto)}</title>"


def _rotulo_svg(titulo: str, partes: Sequence[Parte]) -> str:
    return escape(f"{titulo}: " + "; ".join(f"{p.rotulo} {p.valor}" for p in partes), quote=True)


# ------------------------------------------------------------------ rosca
def _ponto(cx: float, cy: float, raio: float, angulo: float) -> tuple[float, float]:
    """Ângulo em radianos, zero no alto, crescendo no sentido horário."""
    return cx + raio * math.sin(angulo), cy - raio * math.cos(angulo)


def setor(cx: float, cy: float, externo: float, interno: float, inicio: float, fim: float) -> str:
    """O caminho de um setor da rosca entre dois ângulos."""
    grande = 1 if fim - inicio > math.pi else 0
    x1, y1 = _ponto(cx, cy, externo, inicio)
    x2, y2 = _ponto(cx, cy, externo, fim)
    x3, y3 = _ponto(cx, cy, interno, fim)
    x4, y4 = _ponto(cx, cy, interno, inicio)
    return (f"M{x1:.2f},{y1:.2f} A{externo},{externo} 0 {grande} 1 {x2:.2f},{y2:.2f} "
            f"L{x3:.2f},{y3:.2f} A{interno},{interno} 0 {grande} 0 {x4:.2f},{y4:.2f} Z")  # fmt: skip


def rosca(titulo: str, partes: Sequence[Parte], centro: str) -> str:
    """A rosca com o total no meio. Uma parte com tudo vira um anel inteiro; parte com zero não desenha nada."""
    total = sum(p.valor for p in partes)
    marcas: list[str] = []
    if total:
        lacuna = 0.035 if sum(1 for p in partes if p.valor) > 1 else 0.0  # 2 px de superfície entre os setores
        angulo = 0.0
        for i, parte in enumerate(partes):
            if not parte.valor:
                continue
            fatia = 2 * math.pi * parte.valor / total
            if fatia >= 2 * math.pi - 1e-9:  # o anel inteiro: dois arcos, porque um arco não fecha em si mesmo
                caminho = setor(80, 80, 72, 46, 0, math.pi) + " " + setor(80, 80, 72, 46, math.pi, 2 * math.pi)
            else:
                caminho = setor(80, 80, 72, 46, angulo + lacuna / 2, angulo + fatia - lacuna / 2)
            marcas.append(f'<path class="{_serie(i)}" d="{caminho}">{_titulo(parte.rotulo, parte.valor, total)}</path>')
            angulo += fatia
    else:
        marcas.append('<circle class="vazio" cx="80" cy="80" r="59" fill="none" stroke-width="26"/>')
    return (f'<svg class="grafico-rosca" viewBox="0 0 160 160" role="img" aria-label="{_rotulo_svg(titulo, partes)}">'
            f'{"".join(marcas)}<text class="rosca-total" x="80" y="80" text-anchor="middle">{total}</text>'
            f'<text class="rosca-unidade" x="80" y="100" text-anchor="middle">{escape(centro)}</text>'
            "</svg>")  # fmt: skip


# ------------------------------------------------------------------ barra segmentada
def segmentada(titulo: str, partes: Sequence[Parte]) -> str:
    """Um todo dividido em blocos proporcionais. O percentual fica na legenda ao lado, e não no bloco: a barra estica
    com a largura da tela, e o texto dentro dela se deformaria."""
    total = sum(p.valor for p in partes)
    blocos, x = [], 0.0
    for i, parte in enumerate(partes):
        if not parte.valor:
            continue
        largura = 400 * parte.valor / total
        blocos.append(f'<rect class="{_serie(i)}" x="{x:.1f}" y="0" width="{max(largura - 2, 1):.1f}" height="56" '
                      f'rx="4">{_titulo(parte.rotulo, parte.valor, total)}</rect>')  # fmt: skip
        x += largura
    return (
        f'<svg class="grafico-segmentado" viewBox="0 0 400 56" preserveAspectRatio="none" role="img" '
        f'aria-label="{_rotulo_svg(titulo, partes)}">{"".join(blocos)}</svg>'
    )


# ------------------------------------------------------------------ barras e colunas
def barra(parte: Parte, maximo: int, classe: str = "serie-1") -> str:
    """Uma barra horizontal só, na largura do espaço (a lista de barras alinha nome, barra e número em grade)."""
    largura = 100 * parte.valor / maximo if maximo else 0
    retangulo = (f'<rect class="{classe}" x="0" y="0" width="{max(largura, 0.6):.1f}" height="16" rx="2">'
                 f"{_titulo(parte.rotulo, parte.valor)}</rect>") if parte.valor else ""  # fmt: skip
    return f'<svg class="grafico-barra" {_SEM_PROPORCAO} viewBox="0 0 100 16">{retangulo}</svg>'


def barra_espelhada(valor: int, maximo: int, classe: str, a_esquerda: bool) -> str:
    """Meia linha da pirâmide etária: a barra cresce a partir do eixo do meio, para a esquerda ou para a direita, com o
    número encostado na ponta. O SVG mantém a proporção, para o número não se deformar."""
    util = 268  # de 300: sobra lugar para o número depois da barra mais longa
    largura = util * valor / maximo if maximo else 0
    if a_esquerda:
        retangulo = f'<rect class="{classe}" x="{300 - largura:.1f}" y="1" width="{largura:.1f}" height="20" rx="3"/>'
        numero = f'<text class="meia-numero" x="{300 - largura - 5:.1f}" y="16" text-anchor="end">{valor}</text>'
    else:
        retangulo = f'<rect class="{classe}" x="0" y="1" width="{largura:.1f}" height="20" rx="3"/>'
        numero = f'<text class="meia-numero" x="{largura + 5:.1f}" y="16">{valor}</text>'
    return (f'<svg class="grafico-meia-barra" viewBox="0 0 300 22" aria-hidden="true" focusable="false">'
            f'{retangulo if valor else ""}{numero if valor else ""}</svg>')  # fmt: skip


def colunas(titulo: str, partes: Sequence[Parte], provisoria_ultima: bool = False) -> str:
    """Colunas verticais numa base comum, um tom só; a última listrada quando é o mês ainda em curso. Os rótulos e os
    números ficam fora do SVG, na grade da página, para não encolherem com ele."""
    maximo = max((p.valor for p in partes), default=0) or 1
    largura = 100 / max(len(partes), 1)
    marcas = []
    for i, parte in enumerate(partes):
        altura = 96 * parte.valor / maximo
        classe = "serie-1 listrada" if provisoria_ultima and i == len(partes) - 1 else "serie-1"
        x = i * largura + largura * 0.18
        if parte.valor:
            marcas.append(f'<rect class="{classe}" x="{x:.2f}" y="{100 - altura:.2f}" width="{largura * 0.64:.2f}" '
                          f'height="{altura:.2f}" rx="1">{_titulo(parte.rotulo, parte.valor)}</rect>')  # fmt: skip
    grade = "".join(f'<line class="grade" x1="0" x2="100" y1="{y}" y2="{y}"/>' for y in (4, 52))
    return (f'<svg class="grafico-colunas" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" '
            f'aria-label="{_rotulo_svg(titulo, partes)}">{grade}<line class="base" x1="0" x2="100" y1="100" y2="100"/>'
            f'{"".join(marcas)}</svg>')  # fmt: skip


LISTRAS = ('<svg class="definicoes-graficos" width="0" height="0" aria-hidden="true" focusable="false"><defs>'
           '<pattern id="listras-provisorio" width="6" height="6" patternUnits="userSpaceOnUse" '
           'patternTransform="rotate(45)"><rect class="listra-fundo" width="6" height="6"/>'
           '<rect class="listra" width="3" height="6"/></pattern></defs></svg>')  # fmt: skip


# ------------------------------------------------------------------ no PDF
# O WeasyPrint não aplica ao SVG as regras da folha de estilo da página: no PDF, cor e texto vão como atributos do
# próprio SVG. As cores são as dos tokens --color-serie-N do sar.css (um teste confere que continuam iguais).
CORES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
_TINTA, _SUAVE, _LINHA = "#1b2230", "#4e5663", "#eceae4"
_ATRIBUTOS_PDF: dict[str, dict[str, str]] = {
    **{f"serie-{i + 1}": {"fill": cor} for i, cor in enumerate(CORES)},
    "listrada": {"fill": "#84b9f3"},  # o WeasyPrint não liga o padrão de outro SVG: no PDF, um azul mais claro
    "listra-fundo": {"fill": "#cce3fd"},
    "listra": {"fill": CORES[0]},
    "vazio": {"stroke": _LINHA},
    "grade": {"stroke": _LINHA, "stroke-width": "0.4", "vector-effect": "non-scaling-stroke"},
    "base": {"stroke": "#b9b5aa", "stroke-width": "1", "vector-effect": "non-scaling-stroke"},
    "rosca-total": {"font-size": "30", "font-weight": "700", "fill": _TINTA},
    "rosca-unidade": {"font-size": "12", "fill": _SUAVE},
    "meia-numero": {"font-size": "13", "font-weight": "700", "fill": _TINTA},
}


def para_pdf(svg: str) -> str:
    """O mesmo SVG com a cor e o texto em atributos, para o WeasyPrint. Com duas classes, vale a última."""

    def atributos(achado: re.Match[str]) -> str:
        juntos: dict[str, str] = {}
        for classe in achado.group(1).split():
            juntos.update(_ATRIBUTOS_PDF.get(classe, {}))
        return achado.group(0) + "".join(f' {nome}="{valor}"' for nome, valor in juntos.items())

    return re.sub(r'class="([^"]+)"', atributos, svg)
