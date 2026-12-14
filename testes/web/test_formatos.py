"""Formatos de tela de telefone, CEP, relógio e iniciais: só na tela; o banco guarda os dígitos e o UTC (DDS §6.4)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from sar.web.formatos import cep, dia_semana, iniciais, relogio, telefone


@pytest.mark.requisito("RF-202")
@pytest.mark.parametrize(
    ("entrada", "tela"),
    [("999990001", "99999-0001"), ("36310002", "3631-0002"), ("99999-0001", "99999-0001"), ("123", "123"), (None, "")],
)
def test_telefone_celular_5_4_e_fixo_4_4(entrada: str | None, tela: str) -> None:
    assert telefone(entrada) == tela


@pytest.mark.requisito("RF-101")
@pytest.mark.parametrize(
    ("entrada", "tela"), [("75800000", "75800-000"), ("75800-000", "75800-000"), ("758", "758"), (None, "")]
)
def test_cep_5_3(entrada: str | None, tela: str) -> None:
    assert cep(entrada) == tela


@pytest.mark.requisito("DD-127")
def test_relogio_da_barra_na_hora_da_clinica() -> None:
    # 01h05 de sexta em UTC ainda é quinta, 22h05, em Jataí.
    assert relogio(datetime(2026, 12, 11, 1, 5, tzinfo=UTC)) == ("Quinta, 10/12/2026, 22:05", "10/12, 22:05")


@pytest.mark.requisito("DD-127")
@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("Ana Souza", "AS"),
        ("Maria das Dores e Silva", "MS"),
        ("joão", "J"),
        ("  ", ""),
        ("Carla de Souza Mendes", "CM"),
    ],
)
def test_iniciais_do_botao_do_usuario(nome: str, esperado: str) -> None:
    assert iniciais(nome) == esperado


@pytest.mark.requisito("DD-132")
def test_dia_da_semana_abreviado() -> None:
    assert [dia_semana(date(2026, 10, d)) for d in range(12, 19)] == ["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"]
