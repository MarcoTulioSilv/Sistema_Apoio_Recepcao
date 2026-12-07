"""Contagem da atividade incomum numa janela de 5 minutos (DD-125). Sem banco."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from sar.modulo_01_acesso.atividade import ContadorJanela

T0 = datetime(2026, 12, 7, 13, 0, tzinfo=UTC)


@pytest.mark.requisito("DD-125")
def test_conta_so_o_que_cabe_na_janela() -> None:
    contador = ContadorJanela(timedelta(minutes=5))
    for segundos in range(0, 240, 60):  # 4 eventos em 3 minutos
        contador.contar("a", T0 + timedelta(seconds=segundos))
    assert contador.contar("a", T0 + timedelta(minutes=4)) == 5
    assert contador.contar("a", T0 + timedelta(minutes=5, seconds=30)) == 5  # entrou um, saiu o do minuto zero
    assert contador.contar("b", T0 + timedelta(minutes=6)) == 1  # cada chave conta à parte


@pytest.mark.requisito("DD-125")
def test_alerta_uma_vez_por_janela_e_de_novo_depois_dela() -> None:
    contador = ContadorJanela(timedelta(minutes=5))
    assert contador.primeiro_alerta("a", T0)
    assert not contador.primeiro_alerta("a", T0 + timedelta(minutes=4))  # continua acima: não repete
    assert contador.primeiro_alerta("b", T0 + timedelta(minutes=4))
    assert contador.primeiro_alerta("a", T0 + timedelta(minutes=5))


@pytest.mark.requisito("DD-125")
def test_memoria_tem_teto_de_chaves() -> None:
    contador = ContadorJanela(timedelta(minutes=5), maximo=3)
    for chave in ("a", "b", "c", "d"):
        contador.contar(chave, T0)
    assert contador.contar("a", T0) == 1  # "a", a menos usada, tinha saído
