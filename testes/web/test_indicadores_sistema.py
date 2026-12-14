"""Painel de indicadores no navegador (RF-923, DD-133): os gráficos de cada perfil, a tabela que abre com um clique em
qualquer ponto do cartão, o pop-up das ausências pelo teclado e o PDF da administração; axe-core sem violação
(RNF-406) e nenhum erro de script (DD-09). Com SAR_CAPTURAS apontando para uma pasta, guarda as capturas nas larguras
de referência (1900, 1100 e 700).

O relógio do servidor é o de segunda, 19/10/2026, às 10h; a implantação foi na segunda anterior, e a sessão do primeiro
turno de 12/10 foi confirmada com uma ausência.
"""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import Engine

from sar.modulo_02_cadastro.contrato import Sexo
from sar.modulo_08_dados.relogio import FUSO_CLINICA
from sar.nucleo.contexto import Perfil
from testes.apoio.acesso import CriarUsuario
from testes.apoio.cadastro import dados_completos
from testes.apoio.fabrica import Fabrica
from testes.apoio.operacao import confirmar, contexto, definir_implantacao, local, montar
from testes.apoio.relogio_controlado import RelogioControlado
from testes.web.conftest import entrar_no_navegador, sem_violacao

pytestmark = pytest.mark.sistema

IMPLANTACAO = date(2026, 10, 12)


@pytest.fixture
def relogio_do_servidor() -> RelogioControlado:
    return RelogioControlado(datetime(2026, 10, 19, 10, 0, tzinfo=FUSO_CLINICA))


def capturar(page: Page, nome: str, larguras: tuple[int, ...] = (1900, 1100, 700)) -> None:
    pasta = os.environ.get("SAR_CAPTURAS")
    if not pasta:
        return
    tamanho = page.viewport_size
    for largura in larguras:
        page.set_viewport_size({"width": largura, "height": 1000})
        page.screenshot(path=str(Path(pasta) / f"{nome}-{largura}.png"), full_page=True)
    if tamanho:
        page.set_viewport_size(tamanho)


def vigiar_erros(page: Page) -> list[str]:
    erros: list[str] = []
    page.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: erros.append(str(e)))
    return erros


def preparar(engine_web: Engine, engine_migracao: Engine, usuarios: dict[str, int], fabrica: Fabrica) -> None:
    """Oito pacientes fictícios em duas escalas, com sexo; o primeiro turno de 12/10 confirmado com uma ausência."""
    definir_implantacao(engine_migracao, IMPLANTACAO, usuarios["ti"])
    op = montar(engine_web)
    recepcao = contexto(usuarios, "recepcao", Perfil.RECEPCAO)
    enfermeira = contexto(usuarios, "enfermagem", Perfil.ENFERMAGEM)
    primeiro = []
    for i in range(8):
        dados = replace(dados_completos(fabrica), sexo=Sexo.FEMININO if i % 3 else Sexo.MASCULINO)
        pid = op.cadastro.pacientes.criar(recepcao, dados, date(2026, 10, 1))
        op.escalas.alocar(enfermeira, pid, 1 if i < 5 else 4, date(2026, 10, 1))
        if i < 5:
            primeiro.append(pid)
    quando = contexto(usuarios, "recepcao", Perfil.RECEPCAO, local(IMPLANTACAO, 7, 0))
    op.turnos.marcar_ausencia(quando, IMPLANTACAO, 1, primeiro[0])
    confirmar(op, usuarios, IMPLANTACAO, 1)


@pytest.mark.requisito("RF-923", "DD-133", "RNF-406", "CT-REL-05")
def test_administracao_ve_os_graficos_abre_as_tabelas_e_o_pop_up(
    operacao_zerada: dict[str, int], criar_usuario: CriarUsuario, engine_web: Engine, engine_migracao: Engine,
    endereco: str, page: Page, fabrica: Fabrica,
) -> None:  # fmt: skip
    erros = vigiar_erros(page)
    preparar(engine_web, engine_migracao, operacao_zerada, fabrica)
    criar_usuario("sistind_adm", perfil="administracao")
    page.set_viewport_size({"width": 1280, "height": 1000})
    entrar_no_navegador(page, endereco, "sistind_adm")
    page.goto(f"{endereco}/relatorios")

    painel = page.locator(".painel-indicadores")
    expect(painel.get_by_role("heading", name="Indicadores")).to_be_visible()
    for titulo in (
        "Sexo",
        "Convênio",
        "Saídas por tipo",
        "Ausências",
        "Pirâmide etária",
        "Cidade",
        "Ocupação por escala",
    ):
        expect(painel.get_by_role("region", name=titulo, exact=True)).to_be_visible()
    expect(painel.get_by_text("Em tratamento hoje")).to_be_visible()
    capturar(page, "indicadores-admin")
    sem_violacao(page)

    # A tabela abre com um clique em qualquer ponto do cartão, e fecha com outro.
    sexo = painel.get_by_role("region", name="Sexo", exact=True)
    tabela = sexo.locator(".tabela-grafico table")
    expect(tabela).to_be_hidden()
    sexo.get_by_role("heading", name="Sexo").click()
    expect(tabela).to_be_visible()
    sexo.get_by_role("heading", name="Sexo").click()
    expect(tabela).to_be_hidden()

    # As ausências abrem o pop-up pelo teclado; Esc fecha e o foco volta ao botão.
    botao = painel.get_by_role("button", name="Ver detalhes das ausências")
    botao.focus()
    page.keyboard.press("Enter")
    dialogo = page.get_by_role("dialog", name="Ausências")
    expect(dialogo).to_be_visible()
    expect(dialogo.get_by_role("region", name="Ausências por turno")).to_be_visible()
    if pasta := os.environ.get("SAR_CAPTURAS"):  # o pop-up fica na área visível: sem a página inteira
        for largura in (1900, 700):
            page.set_viewport_size({"width": largura, "height": 1000})
            page.screenshot(path=str(Path(pasta) / f"indicadores-ausencias-{largura}.png"))
        page.set_viewport_size({"width": 1280, "height": 1000})
    sem_violacao(page)
    page.keyboard.press("Escape")
    expect(dialogo).to_be_hidden()
    expect(botao).to_be_focused()

    with page.expect_download() as baixado:
        painel.get_by_role("button", name="Baixar PDF").click()
    assert baixado.value.suggested_filename == "indicadores-2026-10-19.pdf"
    if pasta := os.environ.get("SAR_CAPTURAS"):
        baixado.value.save_as(Path(pasta) / "indicadores.pdf")
    assert erros == []


@pytest.mark.requisito("RF-923", "DD-133", "RNF-406")
def test_recepcao_ve_so_os_indicadores_de_frequencia(
    operacao_zerada: dict[str, int], criar_usuario: CriarUsuario, engine_web: Engine, engine_migracao: Engine,
    endereco: str, page: Page, fabrica: Fabrica,
) -> None:  # fmt: skip
    erros = vigiar_erros(page)
    preparar(engine_web, engine_migracao, operacao_zerada, fabrica)
    criar_usuario("sistind_rec")
    entrar_no_navegador(page, endereco, "sistind_rec")
    page.goto(f"{endereco}/relatorios")
    painel = page.locator(".painel-indicadores")
    expect(painel.get_by_role("region", name="Ausências", exact=True)).to_be_visible()
    expect(painel.get_by_role("region", name="Ocupação por escala")).to_be_visible()
    for titulo in ("Sexo", "Pirâmide etária", "Cidade"):  # os de cadastro são dos relatórios gerenciais (§4.5)
        expect(painel.get_by_role("region", name=titulo, exact=True)).to_have_count(0)
    expect(painel.get_by_role("button", name="Baixar PDF")).to_have_count(0)  # exportar é da administração
    sem_violacao(page)
    assert erros == []
