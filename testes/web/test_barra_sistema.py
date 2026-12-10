"""A barra superior no navegador (DD-127): a navegação do dia a dia na barra, o "Mais" com os grupos, o menu do usuário,
o menu de três traços abaixo de 1024 px e o número de urgências no item Pendências. Pelo teclado, com o axe-core sem
violação (RNF-406) e sem erro de script (DD-09). Com SAR_CAPTURAS apontando para uma pasta, guarda as capturas nas
larguras de referência (1900, 1100 e 700), para revisão do leiaute.

O relógio do servidor é o de segunda, 19/10/2026, às 05h30, e a implantação foi na sexta anterior: as sessões de
sexta e de sábado ficaram sem confirmação, o que dá urgências (DD-30).
"""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import Engine

from sar.modulo_08_dados.relogio import FUSO_CLINICA
from testes.apoio.acesso import CriarUsuario
from testes.apoio.fabrica import Fabrica
from testes.apoio.operacao import definir_implantacao, pacientes_no_turno
from testes.apoio.relogio_controlado import RelogioControlado
from testes.web.conftest import entrar_no_navegador, sem_violacao

pytestmark = pytest.mark.sistema

IMPLANTACAO = date(2026, 10, 16)


@pytest.fixture
def relogio_do_servidor() -> RelogioControlado:
    return RelogioControlado(datetime(2026, 10, 19, 5, 30, tzinfo=FUSO_CLINICA))


def vigiar_erros(page: Page) -> list[str]:
    erros: list[str] = []
    page.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: erros.append(str(e)))
    return erros


def capturar(page: Page, nome: str, larguras: tuple[int, ...] = (1900, 1100, 700)) -> None:
    pasta = os.environ.get("SAR_CAPTURAS")
    if not pasta:
        return
    tamanho = page.viewport_size
    for largura in larguras:
        page.set_viewport_size({"width": largura, "height": 1000})
        page.screenshot(path=str(Path(pasta) / f"{nome}-{largura}.png"))
    if tamanho:
        page.set_viewport_size(tamanho)


def sem_sobreposicao(page: Page, larguras: tuple[int, ...] = (1900, 1800, 1799, 1100, 1024)) -> None:
    """Em cada largura, os itens da barra cabem: nenhum passa da navegação nem invade a data e o usuário."""
    tamanho = page.viewport_size
    for largura in larguras:
        page.set_viewport_size({"width": largura, "height": 1000})
        medida = page.evaluate(
            """() => {
              const nav = document.querySelector('header nav[aria-label="Navegação principal"]:not(.painel-gaveta)');
              const direita = nav.nextElementSibling.getBoundingClientRect();
              const itens = Array.from(nav.children).map((i) => i.getBoundingClientRect());
              return {sobra: nav.scrollWidth - nav.clientWidth, fim: Math.max(...itens.map((r) => r.right)),
                      inicio: direita.left, largura: document.documentElement.scrollWidth};
            }"""
        )
        assert medida["sobra"] <= 0 and medida["fim"] <= medida["inicio"], (largura, medida)
        assert medida["largura"] <= largura, (largura, medida)  # nada passa da borda direita
    if tamanho:
        page.set_viewport_size(tamanho)


@pytest.mark.requisito("RNF-406", "DD-127")
def test_recepcao_navega_pela_barra_e_pelo_menu_do_usuario(
    operacao_zerada: dict[str, int], criar_usuario: CriarUsuario, engine_web: Engine, engine_migracao: Engine,
    endereco: str, page: Page, fabrica: Fabrica,
) -> None:  # fmt: skip
    erros = vigiar_erros(page)
    definir_implantacao(engine_migracao, IMPLANTACAO, operacao_zerada["ti"])
    pacientes_no_turno(engine_web, operacao_zerada, fabrica, 6, 1, IMPLANTACAO)
    criar_usuario("sistbarra_rec")
    entrar_no_navegador(page, endereco, "sistbarra_rec")

    barra = page.get_by_role("navigation", name="Navegação principal")
    expect(barra.get_by_role("link", name="Início")).to_have_attribute("aria-current", "page")
    pendencias = barra.get_by_role("link", name="Pendências")
    contador = pendencias.locator("[data-urgencias]")
    urgencias = page.locator('#pendencias-resumo [data-contagem="U"] .numero')
    expect(urgencias).not_to_have_text("0")
    expect(contador).to_be_visible()  # o mesmo número do quadro da tela inicial
    expect(contador.locator("[data-numero]")).to_have_text(urgencias.inner_text())
    expect(
        barra.locator('[data-menu="mais"]')
    ).to_be_visible()  # a recepção tem Scanners e Pedidos do titular no "Mais"
    expect(page.get_by_role("link", name="Trocar senha")).to_be_hidden()  # fica no menu do usuário
    sem_sobreposicao(page)
    capturar(page, "barra-recepcao")
    sem_violacao(page)

    usuario = page.locator('[data-menu="usuario"] > summary')
    usuario.click()
    expect(page.get_by_role("link", name="Trocar senha")).to_be_visible()
    expect(page.get_by_role("button", name="Sair")).to_be_visible()
    capturar(page, "barra-recepcao-usuario", (1900, 1100))
    sem_violacao(page)
    page.keyboard.press("Escape")  # fecha, e o foco volta ao botão do usuário
    expect(page.get_by_role("link", name="Trocar senha")).to_be_hidden()
    expect(usuario).to_be_focused()

    barra.locator('[data-menu="mais"] > summary').click()
    expect(barra.get_by_role("link", name="Scanners")).to_be_visible()
    page.get_by_role("heading", level=1).click()  # o clique fora fecha
    expect(barra.get_by_role("link", name="Scanners")).to_be_hidden()

    pendencias.click()
    expect(page).to_have_url(f"{endereco}/pendencias")
    expect(barra.get_by_role("link", name="Pendências")).to_have_attribute("aria-current", "page")
    assert erros == []


@pytest.mark.requisito("RNF-406", "DD-127")
def test_na_tela_estreita_a_navegacao_vai_para_o_menu(
    operacao_zerada: dict[str, int], criar_usuario: CriarUsuario, engine_migracao: Engine, endereco: str, page: Page
) -> None:
    erros = vigiar_erros(page)
    definir_implantacao(engine_migracao, IMPLANTACAO, operacao_zerada["ti"])
    criar_usuario("sistbarra_adm", perfil="administracao")
    page.set_viewport_size({"width": 700, "height": 1000})
    entrar_no_navegador(page, endereco, "sistbarra_adm")

    expect(page.get_by_role("navigation", name="Navegação principal")).to_be_hidden()
    page.locator('[data-menu="gaveta"] > summary').focus()
    page.keyboard.press("Enter")  # pelo teclado
    gaveta = page.get_by_role("navigation", name="Navegação principal")
    expect(gaveta.get_by_role("link", name="Novo cadastro")).to_be_visible()
    expect(gaveta.get_by_role("link", name="Convênios")).to_be_visible()  # os grupos do "Mais" no fim da lista
    capturar(page, "barra-admin-gaveta", (700,))
    sem_violacao(page)
    page.keyboard.press("Escape")
    expect(page.get_by_role("navigation", name="Navegação principal")).to_be_hidden()

    page.set_viewport_size({"width": 1100, "height": 1000})
    sem_sobreposicao(page)
    barra = page.get_by_role("navigation", name="Navegação principal")
    barra.locator('[data-menu="mais"] > summary').click()
    expect(barra.get_by_role("link", name="Convênios")).to_be_visible()
    capturar(page, "barra-admin-mais", (1900, 1100))
    sem_violacao(page)
    barra.get_by_role("link", name="Convênios").click()
    expect(page).to_have_url(f"{endereco}/convenios")
    assert erros == []


@pytest.mark.requisito("RNF-406", "DD-128")
def test_ti_entra_na_trilha_com_a_barra_inteira(criar_usuario: CriarUsuario, endereco: str, page: Page) -> None:
    erros = vigiar_erros(page)
    criar_usuario("sistbarra_ti", perfil="ti")
    entrar_no_navegador(page, endereco, "sistbarra_ti")

    expect(page).to_have_url(f"{endereco}/trilha")
    expect(page.get_by_role("heading", name="Trilha de auditoria", level=1)).to_be_visible()
    barra = page.get_by_role("navigation", name="Navegação principal")
    expect(barra.get_by_role("link", name="Trilha de auditoria")).to_have_attribute("aria-current", "page")
    expect(barra.locator('[data-menu="mais"]')).to_have_count(0)
    expect(barra.get_by_role("link", name="Início")).to_have_count(0)
    for rotulo in ("Pendências", "Integridade", "Usuários", "Jobs", "Parâmetros", "Scanners"):
        expect(barra.get_by_role("link", name=rotulo)).to_be_visible()
    sem_sobreposicao(page)
    capturar(page, "barra-ti")
    sem_violacao(page)

    page.set_viewport_size({"width": 700, "height": 1000})  # abaixo de 1024 px, o menu de três traços continua
    page.locator('[data-menu="gaveta"] > summary').click()
    expect(
        page.get_by_role("navigation", name="Navegação principal").get_by_role("link", name="Scanners")
    ).to_be_visible()
    capturar(page, "barra-ti-gaveta", (700,))
    page.keyboard.press("Escape")

    page.set_viewport_size({"width": 1280, "height": 900})
    barra.get_by_role("link", name="Jobs").click()
    expect(page).to_have_url(f"{endereco}/agendamento")
    page.get_by_role("link", name="SAR").click()  # a marca leva à tela inicial do TI, a trilha
    expect(page).to_have_url(f"{endereco}/trilha")
    assert erros == []
