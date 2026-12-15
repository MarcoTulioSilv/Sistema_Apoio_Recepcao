"""Regras puras da tela de Escalas, sem banco: quando a faixa "sem escala" é renderizada e o nome da escala na tela
(RF-403, DD-75, DD-140)."""

from __future__ import annotations

from datetime import time

import pytest

from sar.modulo_03_operacao.contrato import Escala, PacienteNaEscala
from sar.web.rotas_escalas import ha_sem_escala, nome_escala

PRIMEIRO_SEG = Escala.de_texto(1, "1-seg", 1, "seg,qua,sex", time(6), time(10))
SEGUNDO_TER = Escala.de_texto(4, "2-ter", 2, "ter,qui,sab", time(11), time(15))


def paciente(pid: int, escala: Escala | None) -> PacienteNaEscala:
    return PacienteNaEscala(pid, f"Paciente {pid} Fictício", f"F{pid:06d}", None, escala)


@pytest.mark.requisito("RF-403", "DD-140")
def test_faixa_sem_escala_so_quando_ha_alguem_sem_escala() -> None:
    assert ha_sem_escala([]) is False
    assert ha_sem_escala([paciente(1, PRIMEIRO_SEG), paciente(2, SEGUNDO_TER)]) is False
    assert ha_sem_escala([paciente(1, PRIMEIRO_SEG), paciente(2, None)]) is True
    assert ha_sem_escala([paciente(3, None)]) is True


@pytest.mark.requisito("DD-75", "DD-140")
def test_nome_da_escala_por_extenso_sem_codigo() -> None:
    assert nome_escala(PRIMEIRO_SEG) == "Primeiro turno (seg, qua, sex)"
    assert nome_escala(SEGUNDO_TER) == "Segundo turno (ter, qui, sáb)"
