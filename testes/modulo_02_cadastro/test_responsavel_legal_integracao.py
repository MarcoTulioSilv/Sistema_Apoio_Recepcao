"""Responsável legal do paciente menor de idade (RNF-803, DD-126): calculado, nunca gravado. Menor é quem ainda não
completou 18 anos na data de hoje; o responsável é o primeiro contato, na ordem de cadastro."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy import Engine, text

from sar.modulo_02_cadastro.contrato import DadosContato
from sar.modulo_05_emissao.ficha import secoes
from sar.nucleo.erros import RegraViolada
from testes.apoio.cadastro import INICIO, dados_completos, montar, pessoa
from testes.apoio.fabrica import Fabrica

pytestmark = pytest.mark.integracao


def _paciente(engine: Engine, ids: dict[str, int], fabrica: Fabrica, nascimento: date,
              contatos: tuple[DadosContato, ...] = ()) -> int:  # fmt: skip
    dados = replace(dados_completos(fabrica), data_nascimento=nascimento)
    return montar(engine).pacientes.criar(pessoa(ids), dados, INICIO, contatos=contatos)


@pytest.mark.requisito("RNF-803", "DD-126", "RF-105")
def test_primeiro_contato_do_menor_e_o_responsavel_legal(
    cadastro_zerado: dict[str, int], engine_web: Engine, fabrica: Fabrica
) -> None:
    cadastro = montar(engine_web)
    contatos = (DadosContato("Helena Duarte Fictícia", "Pai ou mãe"), DadosContato("Rui Duarte Fictício", None))
    pid = _paciente(engine_web, cadastro_zerado, fabrica, date(2014, 5, 10), contatos)
    ficha = cadastro.pacientes.ver_ficha(pessoa(cadastro_zerado), pid)
    assert (ficha.idade, ficha.menor_de_idade) == (12, True)
    assert ficha.responsavel_legal is not None and ficha.responsavel_legal.nome == "Helena Duarte Fictícia"

    [contatos_impressos] = [s.itens for s in secoes(ficha) if s.titulo == "Contatos"]
    assert contatos_impressos[0][0] == "Responsável legal (Pai ou mãe)"  # a ficha de cadastro impressa marca
    assert contatos_impressos[1][0] == "Contato"


@pytest.mark.requisito("RNF-803", "DD-126")
def test_remover_o_responsavel_do_menor_exige_escolher_o_novo(
    cadastro_zerado: dict[str, int], engine_web: Engine, engine_migracao: Engine, fabrica: Fabrica
) -> None:
    cadastro, contexto = montar(engine_web), pessoa(cadastro_zerado)
    contatos = (DadosContato("Helena Duarte Fictícia", "Pai ou mãe"), DadosContato("Rui Duarte Fictício", None),
                DadosContato("Ana Prado Fictícia", "Outro parente"))  # fmt: skip
    pid = _paciente(engine_web, cadastro_zerado, fabrica, date(2014, 5, 10), contatos)
    helena, rui, ana = (c.id for c in cadastro.pacientes.ver_ficha(contexto, pid).contatos)

    for novo, codigo in ((None, "contato.escolher_responsavel"), (helena, "contato.responsavel_invalido"),
                         (999_999, "contato.responsavel_invalido")):  # fmt: skip
        with pytest.raises(RegraViolada) as erro:
            cadastro.contatos.remover_contato(contexto, helena, novo)
        assert erro.value.codigo == codigo  # nunca passa sozinho ao próximo da lista
    cadastro.contatos.remover_contato(contexto, helena, ana)  # escolha explícita: a Ana, e não o Rui
    ficha = cadastro.pacientes.ver_ficha(contexto, pid)
    assert ficha.responsavel_legal is not None and ficha.responsavel_legal.id == ana
    cadastro.contatos.remover_contato(contexto, rui)  # quem não é o responsável sai sem escolha

    with pytest.raises(RegraViolada) as erro:
        cadastro.contatos.remover_contato(contexto, ana, None)
    assert erro.value.codigo == "contato.responsavel_unico"  # o único contato do menor não sai

    cadastro.contatos.incluir_contato(contexto, pid, "Rui Duarte Fictício", "Pai ou mãe")
    [_, rui_de_novo] = cadastro.pacientes.ver_ficha(contexto, pid).contatos
    assert not rui_de_novo.responsavel  # já há responsável: o novo não toma o lugar
    cadastro.contatos.definir_responsavel_legal(contexto, rui_de_novo.id)  # troca explícita
    assert cadastro.pacientes.ver_ficha(contexto, pid).responsavel_legal.id == rui_de_novo.id  # type: ignore[union-attr]
    with engine_migracao.connect() as c:
        trilha = c.execute(text("SELECT entidade_id, alteracoes FROM auditoria WHERE alteracoes LIKE "
                                "'%responsavel_legal%' ORDER BY id")).all()  # fmt: skip
    assert (str(ana), '{"responsavel_legal":[true,false]}') in [tuple(r) for r in trilha]
    with engine_migracao.begin() as c, pytest.raises(Exception, match="uq_contato__paciente_responsavel"):
        c.execute(text("UPDATE contato SET responsavel_legal = 1 WHERE paciente_id = :p"), {"p": pid})


@pytest.mark.requisito("RNF-803", "DD-126")
def test_adulto_remove_livre_e_a_correcao_do_nascimento_pede_a_escolha(
    cadastro_zerado: dict[str, int], engine_web: Engine, fabrica: Fabrica
) -> None:
    cadastro, contexto = montar(engine_web), pessoa(cadastro_zerado)
    contatos = (DadosContato("Ana Prado Fictícia", "Cônjuge"), DadosContato("Rui Duarte Fictício", None))
    pid = _paciente(engine_web, cadastro_zerado, fabrica, date(1980, 1, 1), contatos)
    ana, rui = (c.id for c in cadastro.pacientes.ver_ficha(contexto, pid).contatos)
    cadastro.contatos.remover_contato(contexto, ana)  # adulto: o bloqueio e a escolha não valem
    ficha = cadastro.pacientes.ver_ficha(contexto, pid)
    assert [c.responsavel for c in ficha.contatos] == [False] and not ficha.escolher_responsavel

    menor = replace(ficha, idade=12)  # a correção do nascimento o tornou menor: nenhum responsável marcado
    assert menor.responsavel_legal is None and menor.escolher_responsavel
    cadastro.contatos.remover_contato(contexto, rui)  # adulto, único contato: sai


@pytest.mark.requisito("RNF-803", "DD-126")
def test_maioridade_aos_18_completos_e_sem_nascimento_nao_ha_menor(
    cadastro_zerado: dict[str, int], engine_web: Engine, fabrica: Fabrica
) -> None:
    cadastro = montar(engine_web)
    contato = (DadosContato("Ana Prado Fictícia", "Cônjuge"),)
    # "hoje" é 13/10/2026 no contexto dos testes
    vespera = _paciente(engine_web, cadastro_zerado, fabrica, date(2008, 10, 14), contato)  # 18 anos amanhã
    no_dia = _paciente(engine_web, cadastro_zerado, fabrica, date(2008, 10, 13), contato)  # 18 anos hoje
    sem_data = _paciente(engine_web, cadastro_zerado, fabrica, date(2000, 1, 1), contato)
    contexto = pessoa(cadastro_zerado)
    assert cadastro.pacientes.ver_ficha(contexto, vespera).menor_de_idade
    adulto = cadastro.pacientes.ver_ficha(contexto, no_dia)
    assert not adulto.menor_de_idade and adulto.responsavel_legal is None
    assert [s.itens[0][0] for s in secoes(adulto) if s.titulo == "Contatos"] == ["Cônjuge"]
    sem_nascimento = replace(cadastro.pacientes.ver_ficha(contexto, sem_data), idade=None)
    assert not sem_nascimento.menor_de_idade and sem_nascimento.responsavel_legal is None


@pytest.mark.requisito("RNF-803", "DD-126")
def test_menor_sem_contato_nao_tem_responsavel_ainda(
    cadastro_zerado: dict[str, int], engine_web: Engine, fabrica: Fabrica
) -> None:
    pid = _paciente(engine_web, cadastro_zerado, fabrica, date(2016, 2, 29))
    ficha = montar(engine_web).pacientes.ver_ficha(pessoa(cadastro_zerado), pid)
    assert ficha.menor_de_idade and ficha.responsavel_legal is None
    assert ficha.idade == 10
