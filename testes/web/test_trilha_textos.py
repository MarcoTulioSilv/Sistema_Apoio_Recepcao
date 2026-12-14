"""A trilha em linguagem de quem usa o sistema (RF-1012, DD-136): as frases das operações, dos registros e dos
detalhes, e a hora de Brasília. Funções puras, sem banco."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from sar.modulo_01_acesso.matriz import MATRIZ
from sar.web import trilha_textos as textos


def alteracoes(**campos: object) -> str:
    return json.dumps(campos)


@pytest.mark.requisito("RF-1012", "DD-136")
def test_toda_operacao_da_matriz_tem_frase_e_area() -> None:
    sem_frase = sorted({e.codigo for e in MATRIZ} - set(textos.OPERACOES))
    assert sem_frase == []
    prefixos = {p for p, _, _ in textos.AREAS}
    assert {codigo.split(".")[0] for codigo in textos.OPERACOES} <= prefixos
    assert textos.operacao("acesso.auditoria.consultar") == "Consultou a trilha de auditoria"
    assert textos.operacao("codigo.desconhecido") == "codigo.desconhecido"  # sem tradução, como está


@pytest.mark.requisito("RF-1012", "DD-136")
def test_lista_de_operacoes_por_area_comeca_pela_area_inteira() -> None:
    grupos = dict(textos.opcoes_de_operacao())
    assert grupos["Pacientes"][0] == ("cadastro", "Qualquer ação em pacientes")
    assert ("cadastro.paciente.ver_ficha", "Abriu a ficha do paciente") in grupos["Pacientes"]


@pytest.mark.requisito("RF-1012", "DD-136")
def test_hora_de_brasilia_e_registro_pelo_nome() -> None:
    assert textos.quando(datetime(2026, 12, 14, 17, 52, 3, tzinfo=UTC)) == "14/12/2026 14:52:03"
    assert textos.sobre("paciente", "213") == "Paciente nº 213"
    assert textos.sobre("auditoria", None) == "Trilha de auditoria"
    assert textos.sobre("coisa_nova", "4") == "Coisa nova nº 4"


@pytest.mark.requisito("RF-1012", "DD-136")
def test_detalhes_em_frases() -> None:
    # A consulta da trilha: sem filtro e com filtros por extenso.
    assert textos.detalhes(alteracoes(resultados=[None, 100], filtros=[None, {}])) == "Nenhum filtro · 100 resultados"
    com_filtros = textos.detalhes(
        alteracoes(
            resultados=[None, 1],
            filtros=[None, {"de": "2026-12-01", "ate": "2026-12-14", "usuario_id": 4, "operacao": "cadastro"}],
        ),
        nomes_usuarios={4: "Ana Souza (Recepção)"},
    )
    assert com_filtros == (
        "Filtros: período: 01/12/2026 a 14/12/2026; quem: Ana Souza (Recepção); "
        "o que foi feito: qualquer ação em pacientes · 1 resultado"
    )
    # Mudança de campo, antes → depois; vazio e sexo por extenso.
    assert textos.detalhes(alteracoes(sexo=[None, "F"])) == "Sexo: feminino"
    assert textos.detalhes(alteracoes(sexo=["M", "F"])) == "Sexo: masculino → feminino"
    assert textos.detalhes(alteracoes(data_nascimento=["1950-03-14", "1950-04-14"])) == (
        "Nascimento: 14/03/1950 → 14/04/1950"
    )
    # Criação com muitos campos: só os nomes, nunca os valores.
    criacao = textos.detalhes(
        alteracoes(nome=[None, "Fulano Fictício"], prontuario=[None, "N1"], cpf=[None, "123"], cns=[None, "9"])
    )
    assert criacao == "Preencheu 4 campos: nome, prontuário, CPF, CNS" and "Fulano" not in criacao
    # Contagens, referências, formato e motivo.
    assert textos.detalhes(alteracoes(presentes=[None, [1, 2, 3]], ausentes=[None, [4]])) == "3 presentes · 1 ausente"
    assert textos.detalhes(alteracoes(ddd=[None, "64"], paciente_id=[None, 9])) == "DDD: 64 · paciente nº 9"
    assert textos.detalhes(alteracoes(formato=[None, "pdf"], filtros=[None, {}])) == "Formato PDF · Nenhum filtro"
    assert textos.detalhes(None, "Dado digitado errado") == "Motivo: Dado digitado errado"
    assert textos.detalhes(None) == ""
