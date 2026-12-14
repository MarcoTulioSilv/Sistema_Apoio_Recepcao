"""Relatórios com o banco (DDS §9.3, §9.4, §4.5): CT-REL-01, permissões por perfil (P-20, DEC-55), marcas (RF-907,
RF-914, RF-915, DD-47) e a auditoria de ver e exportar (RNF-607).

A implantação é segunda, 28/09/2026: setembro tem só nove sessões (28, 29 e 30, três turnos cada). Os contextos são
de terça, 13/10/2026, às 10h, quando setembro já terminou e outubro está em aberto.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from sqlalchemy import Engine, text

from sar.modulo_01_acesso.servicos import ServicoAuditoria
from sar.modulo_03_operacao.leitura import ServicoLeituraOperacao
from sar.modulo_05_emissao import ficticios
from sar.modulo_05_emissao.contrato import Filtros, FormatoExportacao, Relatorio
from sar.modulo_05_emissao.relatorios import ServicoRelatorios
from sar.modulo_06_configuracao.contrato import DadosInstitucionais
from sar.modulo_06_configuracao.servicos import ServicoConfiguracao, ServicoReferencias
from sar.nucleo.contexto import Contexto, Perfil
from sar.nucleo.erros import AcessoNegado, RegraViolada
from testes.apoio.cadastro import JATAI, dados_completos, pessoa
from testes.apoio.fabrica import Fabrica
from testes.apoio.modelos import texto_do_pdf
from testes.apoio.operacao import Operacao, confirmar, contexto, definir_implantacao, local, montar

pytestmark = pytest.mark.integracao

SEG_1, TER_2 = 1, 4
IMPLANTACAO = date(2026, 9, 28)
SETEMBRO = [(date(2026, 9, d), e) for d, es in ((28, (1, 3, 5)), (29, (2, 4, 6)), (30, (1, 3, 5))) for e in es]
OUTUBRO = Filtros(inicio=date(2026, 9, 28), fim=date(2026, 10, 13))
NO_PERIODO = Filtros(inicio=date(2026, 10, 1), fim=date(2026, 10, 13))  # os de cadastro (DD-121)
NA_DATA = Filtros(data_referencia=date(2026, 10, 13))  # a ocupação continua numa data


@dataclass
class Cenario:
    op: Operacao
    relatorios: ServicoRelatorios
    ids: dict[str, int]
    pacientes: list[tuple[int, str]]

    def de(self, perfil: Perfil, chave: str | None = None) -> Contexto:
        padrao = {Perfil.RECEPCAO: "recepcao", Perfil.ENFERMAGEM: "enfermagem", Perfil.TI: "ti"}.get(perfil, "admin")
        return contexto(self.ids, chave or padrao, perfil)

    def fechar_setembro(self) -> None:
        for data, escala in SETEMBRO:
            confirmar(self.op, self.ids, data, escala)


@pytest.fixture
def cenario(
    engine_web: Engine, engine_migracao: Engine, operacao_zerada: dict[str, int], fabrica: Fabrica
) -> Iterator[Cenario]:
    definir_implantacao(engine_migracao, IMPLANTACAO, operacao_zerada["ti"])
    op = montar(engine_web)
    relatorios = ServicoRelatorios(op.cadastro.executar, op.cadastro.leitura, ServicoAuditoria(),
                                   ServicoLeituraOperacao(op.cadastro.leitura, op.parametros), ServicoReferencias(),
                                   op.parametros)  # fmt: skip
    enfermeira = contexto(operacao_zerada, "enfermagem", Perfil.ENFERMAGEM)
    pacientes = []
    for escala in (SEG_1, SEG_1, TER_2):
        dados = dados_completos(fabrica)
        pid = op.cadastro.pacientes.criar(pessoa(operacao_zerada), dados, date(2026, 9, 1))
        op.escalas.alocar(enfermeira, pid, escala, date(2026, 9, 1))
        pacientes.append((pid, dados.nome or ""))
    yield Cenario(op, relatorios, operacao_zerada, pacientes)
    with engine_migracao.begin() as c:
        c.execute(text("DELETE FROM instituicao"))


def auditorias(engine: Engine, operacao: str) -> list[tuple[str, dict[str, list[object]]]]:
    with engine.connect() as c:
        sql = "SELECT entidade_id, alteracoes FROM auditoria WHERE operacao = :o ORDER BY id"
        return [(e, json.loads(a)) for e, a in c.execute(text(sql), {"o": operacao})]


# ------------------------------------------------------------------ CT-REL-01
@pytest.mark.requisito("RF-913", "RF-906", "RF-916", "DEC-66", "CT-REL-01")
def test_relatorio_mensal_bloqueado_com_a_lista_do_que_falta(cenario: Cenario) -> None:
    admin = cenario.de(Perfil.ADMINISTRACAO)
    setembro = Filtros(competencia="2026-09")
    with pytest.raises(RegraViolada) as erro:
        cenario.relatorios.gerar(admin, Relatorio.FREQUENCIA_MENSAL, setembro)
    assert erro.value.codigo == "relatorio.mes_incompleto" and erro.value.detalhe["quantidade"] == 9
    assert erro.value.detalhe["pendentes"][:3] == [("28/09/2026", "Primeiro turno"), ("28/09/2026", "Segundo turno"),
                                                   ("28/09/2026", "Terceiro turno")]  # fmt: skip
    cenario.fechar_setembro()
    tabela = cenario.relatorios.gerar(admin, Relatorio.FREQUENCIA_MENSAL, setembro)
    assert tabela.titulo == "Frequência mensal"  # DD-107: frequência e balanço num relatório só
    assert [c.titulo for c in tabela.colunas] == ["Paciente", "Prontuário", "Previstas", "Realizadas", "Ausências",
                                                  "Reposições", "Ausências não compensadas", "Extras"]  # fmt: skip
    por_nome = {linha[0]: linha[2:] for linha in tabela.linhas}
    primeiro, _, terca = cenario.pacientes
    assert por_nome[primeiro[1]] == (2, 2, 0, 0, 0, 0) and por_nome[terca[1]] == (1, 1, 0, 0, 0, 0)  # 28 e 30; 29
    um_so = cenario.relatorios.gerar(admin, Relatorio.FREQUENCIA_MENSAL, Filtros(competencia="2026-09",
                                                                                paciente_id=terca[0]))  # fmt: skip
    assert [linha[0] for linha in um_so.linhas] == [terca[1]] and ("Paciente", terca[1]) in um_so.filtros
    with pytest.raises(RegraViolada) as erro:  # outubro ainda está em aberto: só a prévia (DD-47)
        cenario.relatorios.gerar(admin, Relatorio.FREQUENCIA_MENSAL, Filtros(competencia="2026-10"))
    assert erro.value.codigo == "relatorio.mes_incompleto"


@pytest.mark.requisito("DD-47", "RF-916")
def test_previa_do_mes_corrente_com_a_marca(cenario: Cenario) -> None:
    tabela = cenario.relatorios.gerar(cenario.de(Perfil.RECEPCAO), Relatorio.PREVIA, Filtros())
    assert tabela.titulo == "Prévia do mês corrente" and ("Competência", "10/2026") in tabela.filtros
    assert [m.tipo for m in tabela.marcas] == ["previa"] and len(tabela.linhas) == 3


@pytest.mark.requisito("RF-915", "DD-26", "P-21")
def test_mes_alterado_aparece_nos_relatorios_de_frequencia_do_periodo(cenario: Cenario, engine_web: Engine) -> None:
    cenario.fechar_setembro()
    recepcao, admin = pessoa(cenario.ids), cenario.de(Perfil.ADMINISTRACAO)
    pid = cenario.pacientes[0][0]
    sid = cenario.op.turnos.solicitar_alteracao_confirmada(recepcao, date(2026, 9, 28), SEG_1, pid, False,
                                                            "Presença lançada por engano")  # fmt: skip
    cenario.op.autorizacoes.aprovar(admin, sid)
    for relatorio, filtros in ((Relatorio.FREQUENCIA_MENSAL, Filtros(competencia="2026-09")),
                               (Relatorio.RECORTE_LIVRE, OUTUBRO)):  # fmt: skip
        marcas = [
            m.texto for m in cenario.relatorios.gerar(admin, relatorio, filtros).marcas if m.tipo == "mes_alterado"
        ]
        assert marcas == ["Mês 09/2026 alterado após o fechamento em 13/10/2026. Motivo: Presença lançada por engano"]
    sexo = cenario.relatorios.gerar(admin, Relatorio.SEXO, Filtros(inicio=date(2026, 9, 1), fim=date(2026, 9, 30)))
    assert sexo.marcas == ()  # a marca é só dos relatórios de frequência (DEC-69)


@pytest.mark.requisito("RF-914", "RF-907")
def test_recorte_livre_sinaliza_sessoes_nao_confirmadas_e_o_inicio_da_serie(cenario: Cenario) -> None:
    cenario.fechar_setembro()
    tabela = cenario.relatorios.gerar(cenario.de(Perfil.ENFERMAGEM), Relatorio.RECORTE_LIVRE, OUTUBRO)
    tipos = [m.tipo for m in tabela.marcas]
    assert tipos[:2] == ["inicio_serie", "nao_confirmadas"]
    assert tabela.marcas[0].texto == "Série histórica a partir de 28/09/2026, data de implantação do sistema."
    assert {linha[0]: linha[2] for linha in tabela.linhas}[cenario.pacientes[0][1]] == 2  # 28 e 30 de setembro


@pytest.mark.requisito("RF-902", "RF-903", "RF-905", "RF-908", "RF-910", "RF-911", "RF-901")
def test_relatorios_gerenciais_e_ocupacao(cenario: Cenario) -> None:
    visualizador = cenario.de(Perfil.VISUALIZADOR)
    setembro = Filtros(inicio=date(2026, 9, 1), fim=date(2026, 9, 30))
    entradas = cenario.relatorios.gerar(visualizador, Relatorio.ENTRADAS, setembro)
    assert len(entradas.linhas) == 3 and entradas.marcas[0].tipo == "inicio_serie"
    for relatorio in (Relatorio.CIDADE, Relatorio.SEXO, Relatorio.FAIXA_ETARIA):
        tabela = cenario.relatorios.gerar(visualizador, relatorio, NO_PERIODO)
        assert tabela.linhas[-1] == ("Total", 3) and ("Período", "01/10/2026 a 13/10/2026") in tabela.filtros
    faixa = cenario.relatorios.gerar(visualizador, Relatorio.FAIXA_ETARIA, NO_PERIODO)
    assert len(faixa.notas) == 1 and faixa.notas[0].startswith("Média de idade: ")
    assert faixa.notas[0].endswith(" anos (3 com nascimento informado)")
    convenio = cenario.relatorios.gerar(visualizador, Relatorio.CONVENIO, NO_PERIODO)
    assert convenio.linhas == (("Não informado", 3), ("Total de pacientes", 3))
    ocupacao = cenario.relatorios.gerar(cenario.de(Perfil.ENFERMAGEM), Relatorio.OCUPACAO, NA_DATA)
    primeiro, segundo, terca = cenario.pacientes
    blocos = {b.titulo: b for b in ocupacao.blocos}
    assert next(iter(blocos)) == "Primeiro turno — segunda, quarta e sexta" and len(blocos) == 6  # ninguém sem alocação
    assert {n for n, _ in blocos["Primeiro turno — segunda, quarta e sexta"].linhas} == {primeiro[1], segundo[1]}
    assert blocos["Segundo turno — terça, quinta e sábado"].linhas[0][0] == terca[1]
    assert blocos["Segundo turno — terça, quinta e sábado"].total == "1 paciente"
    assert ocupacao.total_geral == "Total geral: 3 pacientes" and len(ocupacao.linhas) == 3
    eventos = cenario.relatorios.gerar(visualizador, Relatorio.EVENTOS, Filtros(inicio=date(2026, 9, 1),
                                                                                 fim=date(2026, 10, 13)))  # fmt: skip
    assert eventos.linhas == () and ("Tipo de evento", "Todos") in eventos.filtros


@pytest.mark.requisito("RF-901")
@pytest.mark.parametrize(
    ("relatorio", "filtros", "codigo"),
    [
        (Relatorio.ENTRADAS, Filtros(), "relatorio.filtro.periodo"),
        (Relatorio.ENTRADAS, Filtros(inicio=date(2026, 10, 2), fim=date(2026, 10, 1)), "relatorio.filtro.periodo"),
        (Relatorio.SEXO, Filtros(), "relatorio.filtro.periodo"),
        (Relatorio.OCUPACAO, Filtros(), "relatorio.filtro.data_referencia"),
        (Relatorio.FREQUENCIA_MENSAL, Filtros(competencia="2026-13"), "relatorio.filtro.competencia"),
        (Relatorio.EVENTOS, Filtros(inicio=date(2026, 1, 1), fim=date(2026, 2, 1), tipo_evento="fuga"),
         "relatorio.filtro.tipo_evento"),
        (Relatorio.CONVENIO, Filtros(data_referencia=date(2026, 10, 13)), "relatorio.filtro.periodo"),
    ],
)  # fmt: skip
def test_filtro_faltante_ou_invalido_e_recusado(
    cenario: Cenario, relatorio: Relatorio, filtros: Filtros, codigo: str
) -> None:
    with pytest.raises(RegraViolada) as erro:
        cenario.relatorios.gerar(cenario.de(Perfil.ADMINISTRACAO), relatorio, filtros)
    assert erro.value.codigo == codigo


@pytest.mark.requisito("P-20", "DEC-55", "RF-1004")
def test_cada_perfil_ve_os_relatorios_que_lhe_cabem(cenario: Cenario) -> None:
    operacionais = [Relatorio.FREQUENCIA_MENSAL, Relatorio.PREVIA, Relatorio.OCUPACAO, Relatorio.RECORTE_LIVRE]
    assert cenario.relatorios.disponiveis(cenario.de(Perfil.RECEPCAO)) == operacionais
    assert cenario.relatorios.disponiveis(cenario.de(Perfil.ENFERMAGEM)) == operacionais
    assert cenario.relatorios.disponiveis(cenario.de(Perfil.VISUALIZADOR)) == list(Relatorio)
    assert cenario.relatorios.disponiveis(cenario.de(Perfil.ADMINISTRACAO)) == list(Relatorio)
    assert cenario.relatorios.disponiveis(cenario.de(Perfil.TI)) == []
    for perfil in (Perfil.RECEPCAO, Perfil.ENFERMAGEM, Perfil.TI):
        with pytest.raises(AcessoNegado):
            cenario.relatorios.gerar(cenario.de(perfil), Relatorio.SEXO, NO_PERIODO)
    with pytest.raises(AcessoNegado):
        cenario.relatorios.gerar(cenario.de(Perfil.TI), Relatorio.OCUPACAO, NA_DATA)


@pytest.mark.requisito("RNF-607", "DD-45", "RF-912")
def test_ver_e_exportar_auditados_com_os_filtros_e_so_a_administracao_exporta(
    cenario: Cenario, engine_web: Engine
) -> None:
    na_data = NA_DATA
    cenario.relatorios.gerar(cenario.de(Perfil.VISUALIZADOR), Relatorio.SEXO, NO_PERIODO)
    assert auditorias(engine_web, "relatorio.gerencial.ver") == [
        ("sexo", {"filtros": [None, "inicio=2026-10-01; fim=2026-10-13"]})
    ]
    for perfil in (Perfil.RECEPCAO, Perfil.VISUALIZADOR, Perfil.ENFERMAGEM):
        with pytest.raises(AcessoNegado):
            cenario.relatorios.exportar(cenario.de(perfil), Relatorio.OCUPACAO, na_data, FormatoExportacao.XLSX)
    admin = cenario.de(Perfil.ADMINISTRACAO)
    xlsx = cenario.relatorios.exportar(admin, Relatorio.OCUPACAO, na_data, FormatoExportacao.XLSX)
    pdf = cenario.relatorios.exportar(admin, Relatorio.OCUPACAO, na_data, FormatoExportacao.PDF)
    assert xlsx.conteudo.startswith(b"PK") and xlsx.nome_arquivo == "ocupacao-2026-10-13.xlsx"
    assert pdf.conteudo.startswith(b"%PDF-") and pdf.tipo_mime == "application/pdf"
    assert auditorias(engine_web, "relatorio.exportar") == [
        ("ocupacao", {"formato": [None, "xlsx"], "filtros": [None, "data_referencia=2026-10-13"]}),
        ("ocupacao", {"formato": [None, "pdf"], "filtros": [None, "data_referencia=2026-10-13"]}),
    ]


# ------------------------------------------------------------------ dados de cadastro num relatório só (DD-109)
@pytest.mark.requisito("DD-109", "RF-903", "RF-905", "RF-910", "RF-911", "RNF-607")
def test_dados_de_cadastro_escolhidos_num_relatorio_so(cenario: Cenario, engine_web: Engine) -> None:
    visualizador = cenario.de(Perfil.VISUALIZADOR)
    na_data = NO_PERIODO
    # Fora de ordem e com repetição: saem na ordem do catálogo, uma vez cada, as tabelas iguais às de cada relatório.
    composto = cenario.relatorios.gerar_cadastrais(
        visualizador, [Relatorio.SEXO, Relatorio.CIDADE, Relatorio.SEXO], na_data
    )
    assert [t.relatorio for t in composto.tabelas] == [Relatorio.CIDADE, Relatorio.SEXO]
    sozinho = cenario.relatorios.gerar(visualizador, Relatorio.SEXO, na_data)
    assert composto.tabelas[1].linhas == sozinho.linhas and composto.tabelas[1].colunas == sozinho.colunas
    assert composto.filtros == (
        ("Período", "01/10/2026 a 13/10/2026"), ("Série histórica", "a partir de 28/09/2026"),
        ("Incluídos", "cidade, sexo"),
    )  # fmt: skip
    assert all(t.marcas == () for t in composto.tabelas)  # o início da série vai uma vez só, no alto (DD-121)
    assert [e for e, _ in auditorias(engine_web, "relatorio.gerencial.ver")] == ["cidade", "sexo", "sexo"]

    with pytest.raises(RegraViolada) as vazia:
        cenario.relatorios.gerar_cadastrais(visualizador, [], na_data)
    assert vazia.value.codigo == "relatorio.selecao.vazia"
    with pytest.raises(RegraViolada) as invalida:
        cenario.relatorios.gerar_cadastrais(visualizador, [Relatorio.SEXO, Relatorio.OCUPACAO], na_data)
    assert invalida.value.codigo == "relatorio.selecao.invalida"
    with pytest.raises(AcessoNegado):  # P-20: a recepção não vê os gerenciais
        cenario.relatorios.gerar_cadastrais(cenario.de(Perfil.RECEPCAO), [Relatorio.SEXO], na_data)


@pytest.mark.requisito("DD-109", "RF-912", "RNF-607")
def test_dados_de_cadastro_exportados_num_arquivo_so_pela_administracao(cenario: Cenario, engine_web: Engine) -> None:
    na_data = NO_PERIODO
    escolhidos = [Relatorio.CIDADE, Relatorio.FAIXA_ETARIA]
    with pytest.raises(AcessoNegado):
        cenario.relatorios.exportar_cadastrais(cenario.de(Perfil.VISUALIZADOR), escolhidos, na_data,
                                               FormatoExportacao.PDF)  # fmt: skip
    admin = cenario.de(Perfil.ADMINISTRACAO)
    pdf = cenario.relatorios.exportar_cadastrais(admin, escolhidos, na_data, FormatoExportacao.PDF)
    xlsx = cenario.relatorios.exportar_cadastrais(admin, escolhidos, na_data, FormatoExportacao.XLSX)
    assert pdf.nome_arquivo == "cadastro-2026-10-13.pdf" and xlsx.nome_arquivo == "cadastro-2026-10-13.xlsx"
    assert [(e, a["formato"][1]) for e, a in auditorias(engine_web, "relatorio.exportar")] == [
        ("cidade", "pdf"), ("faixa_etaria", "pdf"), ("cidade", "xlsx"), ("faixa_etaria", "xlsx")
    ]  # fmt: skip


# ------------------------------------------------------------------ painel de indicadores (RF-923, DD-133, CT-REL-05)
PAINEL = (date(2026, 9, 1), date(2026, 10, 13))


def _com_uma_ausencia(cenario: Cenario) -> int:
    """Setembro fechado, com o primeiro paciente ausente no primeiro turno de 28/09 (sem reposição)."""
    pid = cenario.pacientes[0][0]
    quando = contexto(cenario.ids, "recepcao", Perfil.RECEPCAO, local(date(2026, 9, 28), 7, 0))
    cenario.op.turnos.marcar_ausencia(quando, date(2026, 9, 28), SEG_1, pid)
    cenario.fechar_setembro()
    return pid


@pytest.mark.requisito("RF-923", "DD-133", "CT-REL-05")
def test_indicadores_com_os_numeros_dos_relatorios(cenario: Cenario) -> None:
    _com_uma_ausencia(cenario)
    painel = cenario.relatorios.indicadores(cenario.de(Perfil.ADMINISTRACAO), *PAINEL)
    c, f = painel.cadastro, painel.frequencia
    assert c is not None and f is not None
    assert (c.em_tratamento_hoje, c.entradas, c.saidas) == (3, 3, 0)
    assert [p.rotulo for p in c.saidas_por_tipo] == ["Óbito", "Alta", "Transferência", "Transplante", "Desistência"]
    assert sum(p.valor for p in c.sexo) == 3 and sum(p.valor for p in c.cidades) == 3
    assert sum(fx.masculino + fx.feminino for fx in c.piramide) + c.fora_da_piramide == 3
    assert [fx.rotulo for fx in c.piramide][:2] == ["0 a 9", "10 a 19"]  # da mais nova para a mais velha
    # Frequência: 28 e 30 no primeiro turno (dois pacientes) e 29 no segundo de terça; uma ausência em 28/09.
    assert (f.realizadas, f.ausencias, f.nao_compensadas, f.presenca) == (4, 1, 1, 80)
    assert f.sem_confirmacao > 0  # as sessões de outubro já começadas
    assert [p.rotulo for p in f.ausencias_por_mes][-2:] == ["set", "out"] and len(f.ausencias_por_mes) == 12
    assert f.ausencias_por_mes[-2].valor == 1 and f.mes_em_curso
    por_turno = {p.rotulo: p.valor for p in f.ausencias_por_turno}
    assert por_turno["Primeiro turno · seg, qua, sex"] == 1 and sum(por_turno.values()) == 1  # sem o código (DD-75)
    ocupacao = {p.rotulo: p.valor for p in f.ocupacao}
    assert ocupacao["Primeiro turno · seg, qua, sex"] == 2 and ocupacao["Segundo turno · ter, qui, sáb"] == 1
    assert f.sem_alocacao == 0


@pytest.mark.requisito("RF-923", "DD-133", "RF-1004", "CT-REL-05")
def test_indicadores_seguem_o_perfil_e_entram_na_trilha(cenario: Cenario, engine_web: Engine) -> None:
    relatorios = cenario.relatorios
    recepcao = relatorios.indicadores(cenario.de(Perfil.RECEPCAO), *PAINEL)
    assert recepcao.cadastro is None and recepcao.frequencia is not None  # só os operacionais (§4.5)
    enfermagem = relatorios.indicadores(cenario.de(Perfil.ENFERMAGEM), *PAINEL)
    assert enfermagem.cadastro is not None and enfermagem.frequencia is not None  # o painel inteiro (DD-133)
    with pytest.raises(AcessoNegado):  # mas não os relatórios gerenciais, que têm nome de paciente
        relatorios.gerar(cenario.de(Perfil.ENFERMAGEM), Relatorio.ENTRADAS, NO_PERIODO)
    visualizador = relatorios.indicadores(cenario.de(Perfil.VISUALIZADOR, "admin"), *PAINEL)
    assert visualizador.cadastro is not None and visualizador.frequencia is not None
    with pytest.raises(AcessoNegado):  # o TI não vê relatório nenhum
        relatorios.indicadores(cenario.de(Perfil.TI), *PAINEL)
    with pytest.raises(RegraViolada) as erro:
        relatorios.indicadores(cenario.de(Perfil.ADMINISTRACAO), date(2026, 10, 2), date(2026, 10, 1))
    assert erro.value.codigo == "relatorio.filtro.periodo"
    vistos = [e for e, _ in auditorias(engine_web, "relatorio.operacional.ver") if e == "indicadores"]
    assert len(vistos) == 3  # recepção, enfermagem e visualizador
    cadastro = auditorias(engine_web, "relatorio.indicadores.cadastro.ver")
    assert len(cadastro) == 2  # enfermagem e visualizador
    assert cadastro[0] == ("indicadores", {"filtros": [None, "inicio=2026-09-01; fim=2026-10-13"]})


def tem_vinho_no_cabecalho(conteudo: bytes) -> bool:
    """O rim da marca do SAR (#7a2440) desenhado no alto, à esquerda, da primeira página."""
    imagem = pdfium.PdfDocument(conteudo)[0].render(scale=1).to_pil().convert("RGB")
    alto = imagem.crop((0, 0, imagem.width // 3, imagem.height // 8))
    vinho = (0x7A, 0x24, 0x40)
    return any(all(abs(c - v) < 12 for c, v in zip(pixel, vinho, strict=True)) for pixel in alto.get_flattened_data())


@pytest.mark.requisito("RF-923", "RF-912", "RF-802", "RNF-607", "DD-133", "DD-138", "CT-REL-05")
def test_indicadores_em_pdf_so_pela_administracao(cenario: Cenario, engine_web: Engine) -> None:
    _com_uma_ausencia(cenario)
    with pytest.raises(AcessoNegado):
        cenario.relatorios.exportar_indicadores(cenario.de(Perfil.RECEPCAO), *PAINEL)
    admin = cenario.de(Perfil.ADMINISTRACAO)
    configuracao = ServicoConfiguracao(cenario.op.cadastro.executar, ServicoAuditoria())
    configuracao.alterar_institucional(admin, DadosInstitucionais("Clínica Fictícia", "Rua das Flores, 100", "75803000",
                                                                 JATAI, None, None))  # fmt: skip
    configuracao.enviar_logotipo(admin, ficticios.logotipo())
    arquivo = cenario.relatorios.exportar_indicadores(admin, *PAINEL)
    assert arquivo.conteudo.startswith(b"%PDF") and arquivo.nome_arquivo == "indicadores-2026-10-13.pdf"
    texto = texto_do_pdf(arquivo.conteudo)
    assert "SAR - Sistema de Apoio à Recepção · Clínica Fictícia" in texto  # o cabeçalho, numa linha
    # DD-138: a marca do SAR, em desenho (vetor), no lugar do logotipo da clínica, que não entra como imagem.
    assert b"/Subtype /Image" not in arquivo.conteudo and tem_vinho_no_cabecalho(arquivo.conteudo)
    if pasta := os.environ.get("SAR_CAPTURAS"):  # para revisar o leiaute
        (Path(pasta) / "indicadores-com-marca.pdf").write_bytes(arquivo.conteudo)
    [(entidade, alteracoes)] = auditorias(engine_web, "relatorio.exportar")  # o logotipo não é relatório
    assert entidade == "indicadores" and alteracoes["formato"] == [None, "pdf"]
