"""Gráficos e cálculos do painel de indicadores (RF-923, DD-133), em funções puras: a geometria do SVG e as contagens
que alimentam os gráficos."""

from __future__ import annotations

import math
import re
from datetime import date, time
from pathlib import Path

import pytest

from sar.modulo_02_cadastro.contrato import PacienteRelatorio, PeriodoRelatorio, Sexo, TipoCobertura, TipoEvento
from sar.modulo_03_operacao.contrato import Escala
from sar.modulo_05_emissao import consultas, graficos
from sar.modulo_05_emissao.graficos import Parte
from sar.modulo_06_configuracao.contrato import FaixaEtaria

FAIXAS = [FaixaEtaria(i * 10, i * 10 + 9, f"{i * 10} a {i * 10 + 9}") for i in range(10)] + [
    FaixaEtaria(100, None, "100 ou mais")
]


def _paciente(
    pid: int, sexo: Sexo | None, nascimento: date | None, evento: TipoEvento | None = None
) -> PacienteRelatorio:
    periodo = PeriodoRelatorio(
        id=pid, inicio=date(2026, 1, 5), evento_tipo=evento, evento_data=date(2026, 10, 10) if evento else None,
        comprovante=False, cobertura=TipoCobertura.SUS, convenio_id=None,
    )  # fmt: skip
    return PacienteRelatorio(pid, f"Paciente {pid} Fictício", f"P{pid:03d}", sexo, nascimento, "5211909", (periodo,))


@pytest.mark.requisito("DD-133")
def test_rosca_com_um_setor_por_parte_e_o_total_no_meio() -> None:
    svg = graficos.rosca("Sexo", [Parte("Feminino", 1), Parte("Masculino", 3), Parte("Não informado", 0)], "pacientes")
    assert svg.count("<path") == 2  # a parte com zero não desenha nada
    assert 'class="serie-1"' in svg and 'class="serie-2"' in svg  # a cor segue a ordem das partes, não o tamanho
    assert ">4</text>" in svg and "<title>Masculino: 3 (75%)</title>" in svg
    assert 'aria-label="Sexo: Feminino 1; Masculino 3; Não informado 0"' in svg


@pytest.mark.requisito("DD-133")
def test_rosca_de_uma_parte_so_fecha_o_anel_e_sem_dados_mostra_o_anel_vazio() -> None:
    cheio = graficos.rosca("Saídas", [Parte("Óbito", 2)], "saídas")
    assert cheio.count(" A72,72 ") == 2  # dois arcos externos: um arco só não fecha um círculo
    vazio = graficos.rosca("Saídas", [Parte("Óbito", 0)], "saídas")
    assert 'class="vazio"' in vazio and ">0</text>" in vazio


@pytest.mark.requisito("DD-133")
def test_setor_comeca_no_alto_e_gira_no_sentido_horario() -> None:
    caminho = graficos.setor(80, 80, 72, 46, 0, math.pi / 2)
    assert caminho.startswith("M80.00,8.00 A72,72 0 0 1 152.00,80.00")


@pytest.mark.requisito("DD-133")
def test_barra_segmentada_proporcional_sem_texto_dentro() -> None:
    svg = graficos.segmentada("Ocupação", [Parte("A", 30), Parte("B", 10), Parte("C", 0)])
    larguras = [float(w) for w in re.findall(r'width="([\d.]+)"', svg)]
    assert larguras == [298.0, 98.0]  # 300 e 100 de 400, menos os 2 px de superfície entre os blocos
    assert "<text" not in svg and "<title>A: 30 (75%)</title>" in svg  # o percentual fica na legenda


@pytest.mark.requisito("DD-133")
def test_colunas_com_a_ultima_listrada_e_o_texto_escapado() -> None:
    svg = graficos.colunas("Ausências <mês>", [Parte("set", 2), Parte("out", 4)], provisoria_ultima=True)
    assert 'class="serie-1 listrada"' in svg and "&lt;mês&gt;" in svg and "<mês>" not in svg


@pytest.mark.requisito("DD-133")
def test_partes_juntam_o_que_passa_do_maximo_em_outros() -> None:
    linhas = [("Jataí", 9), ("Rio Verde", 3), ("Mineiros", 2), ("Caiapônia", 1), ("Total", 15)]
    assert consultas.partes(linhas, 3, "Outras ({})") == [Parte("Jataí", 9), Parte("Rio Verde", 3),
                                                         Parte("Outras (2)", 3)]  # fmt: skip
    assert consultas.partes(linhas, 4, "Outras ({})")[-1] == Parte("Caiapônia", 1)  # cabe: nada se junta


@pytest.mark.requisito("RF-923", "RF-910", "DD-121")
def test_piramide_por_sexo_com_as_medias_e_os_que_ficam_fora() -> None:
    base = [
        _paciente(1, Sexo.MASCULINO, date(1960, 1, 1)),  # 66 em 13/10/2026
        _paciente(2, Sexo.FEMININO, date(1970, 1, 1)),  # 56
        _paciente(3, Sexo.FEMININO, None),  # sem nascimento: fora
        _paciente(4, None, date(1980, 1, 1)),  # sem sexo: fora, mas entra na média geral
    ]
    linhas, media, homens, mulheres, fora = consultas.piramide(base, date(2026, 10, 1), date(2026, 10, 13), FAIXAS)
    por_faixa = {rotulo: (m, f) for rotulo, m, f in linhas}
    assert por_faixa["60 a 69"] == (1, 0) and por_faixa["50 a 59"] == (0, 1) and len(linhas) == 11
    assert (media, homens, mulheres, fora) == (56.0, 66.0, 56.0, 2)


@pytest.mark.requisito("RF-923", "RF-904")
def test_saidas_por_tipo_na_ordem_fixa_mesmo_com_zero() -> None:
    base = [_paciente(1, Sexo.MASCULINO, None, TipoEvento.OBITO), _paciente(2, Sexo.FEMININO, None, TipoEvento.ALTA)]
    saidas = consultas.saidas_por_tipo(base, date(2026, 10, 1), date(2026, 10, 13))
    assert saidas == [Parte("Óbito", 1), Parte("Alta", 1), Parte("Transferência", 0), Parte("Transplante", 0),
                      Parte("Desistência", 0)]  # fmt: skip
    assert consultas.saidas_por_tipo(base, date(2026, 10, 11), date(2026, 10, 13))[0].valor == 0


@pytest.mark.requisito("DD-75", "DD-133")
def test_rotulo_da_escala_sem_o_codigo() -> None:
    escala = Escala(4, "2-ter", 2, frozenset({1, 3, 5}), time(11), time(15))
    assert consultas.rotulo_curto_escala(escala) == "Segundo turno · ter, qui, sáb"


@pytest.mark.requisito("DD-133")
def test_no_pdf_a_cor_vai_em_atributo_e_vale_a_ultima_classe() -> None:
    svg = graficos.para_pdf(graficos.colunas("Ausências", [Parte("set", 2), Parte("out", 4)], provisoria_ultima=True))
    assert 'class="serie-1" fill="#257de0"' in svg
    assert 'class="serie-1 listrada" fill="#84b9f3"' in svg  # um fill só: o do mês em curso, mais claro


@pytest.mark.requisito("DD-133")
def test_cores_do_pdf_iguais_aos_tokens_da_tela() -> None:
    css = (Path(__file__).resolve().parents[2] / "sar" / "web" / "src" / "sar.css").read_text(encoding="utf-8")
    tokens = dict(re.findall(r"--color-serie-(\d): (#[0-9a-f]{6});", css))
    assert tuple(tokens[str(i)] for i in range(1, 7)) == graficos.CORES
