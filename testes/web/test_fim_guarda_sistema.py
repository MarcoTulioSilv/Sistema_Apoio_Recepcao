"""Cadastros ao fim da guarda no navegador (DDS §6.10, DD-120): da pendência à aprovação, pelo teclado e com o
axe-core sem violação (RNF-406). Com SAR_CAPTURAS apontando para uma pasta, guarda as capturas nas larguras de
referência (1900, 1100 e 700), para revisão do leiaute."""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import Engine, text

from sar.modulo_08_dados.relogio import FUSO_CLINICA
from sar.nucleo.portas import Relogio
from testes.apoio.acesso import CriarUsuario
from testes.apoio.cadastro import INICIO, dados_completos, pessoa
from testes.apoio.cadastro import montar as montar_cadastro
from testes.apoio.fabrica import Fabrica
from testes.apoio.relogio_controlado import RelogioControlado
from testes.web.conftest import entrar_no_navegador, sem_violacao

pytestmark = pytest.mark.sistema


@pytest.fixture
def relogio_do_servidor() -> Relogio | None:
    return RelogioControlado(datetime(2047, 6, 1, 10, 0, tzinfo=FUSO_CLINICA))


def capturar(page: Page, nome: str) -> None:
    pasta = os.environ.get("SAR_CAPTURAS")
    if not pasta:
        return
    for largura in (1900, 1100, 700):
        page.set_viewport_size({"width": largura, "height": 1000})
        page.screenshot(path=str(Path(pasta) / f"{nome}-{largura}.png"), full_page=True)
    page.set_viewport_size({"width": 1280, "height": 900})


@pytest.mark.requisito("RNF-406", "RF-112", "DD-120")
def test_da_pendencia_a_aprovacao_pelo_teclado(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], engine_web: Engine, engine_migracao: Engine,
    fabrica: Fabrica, endereco: str, page: Page,
) -> None:  # fmt: skip
    dados = dados_completos(fabrica)
    pid = montar_cadastro(engine_web).pacientes.criar(pessoa(cadastro_zerado), dados, INICIO)
    with engine_migracao.begin() as c:
        sql = ("UPDATE periodo_tratamento SET evento_tipo = 'obito', evento_data = :d, evento_registrado_em = NOW(6)"
               " WHERE paciente_id = :p")  # fmt: skip
        c.execute(text(sql), {"d": date(2026, 10, 20), "p": pid})
    criar_usuario("sisfg_adm", perfil="administracao")
    entrar_no_navegador(page, endereco, "sisfg_adm")
    page.wait_for_load_state("networkidle")

    page.goto(f"{endereco}/pendencias")
    page.get_by_role("link", name="Revisar").first.click()
    expect(page.get_by_role("heading", name="Cadastros ao fim da guarda")).to_be_visible()
    linha = page.locator(f"tr[data-paciente='{pid}']")
    expect(linha).to_contain_text("20/10/2026 · óbito")
    sem_violacao(page)
    capturar(page, "fim_guarda")

    caixa = page.get_by_label(f"Aprovar a eliminação de {dados.nome}")
    caixa.focus()
    page.keyboard.press("Space")  # sem mouse
    expect(caixa).to_be_checked()
    page.get_by_role("button", name="Aprovar a eliminação dos selecionados").press("Enter")
    expect(page.get_by_role("status")).to_contain_text("Eliminação aprovada: 1 cadastro(s)")
    expect(linha).to_contain_text("Aprovada em")
    sem_violacao(page)
