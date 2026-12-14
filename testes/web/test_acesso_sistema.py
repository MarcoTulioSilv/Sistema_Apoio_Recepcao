"""Entrada e saída no navegador (Playwright), com o banco de testes: cookie de sessão, teclado e axe-core."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from sar.web import COOKIE_SESSAO
from testes.apoio.acesso import SENHA, CriarUsuario
from testes.web.conftest import sair_pela_barra, sem_violacao

pytestmark = pytest.mark.sistema  # usa o banco de testes, mas roda na etapa do Playwright


@pytest.mark.requisito("RF-1002", "DD-19", "RNF-406")
def test_entrar_pelo_teclado_e_sair(criar_usuario: CriarUsuario, endereco: str, page: Page) -> None:
    criar_usuario("sis_recepcao")
    page.goto(f"{endereco}/")
    expect(page).to_have_url(f"{endereco}/entrar")
    sem_violacao(page)

    page.get_by_label("Login").fill("sis_recepcao")
    page.get_by_label("Senha").fill(SENHA)
    page.keyboard.press("Enter")  # sem mouse
    expect(page).to_have_url(f"{endereco}/")
    expect(page.get_by_role("heading", level=1)).to_contain_text("Turnos de hoje")  # tela inicial (DD-132)
    cookie = next(c for c in page.context.cookies() if c["name"] == COOKIE_SESSAO)
    assert cookie["secure"] and cookie["httpOnly"] and cookie["sameSite"] == "Strict"
    sem_violacao(page)

    sair_pela_barra(page)
    expect(page).to_have_url(f"{endereco}/entrar?motivo=saida")
    expect(page.get_by_role("status")).to_contain_text("Você saiu do sistema")


@pytest.mark.requisito("RF-1002", "CT-ACE-04", "RNF-406")
def test_entrada_recusada_mostra_o_alerta_acessivel(criar_usuario: CriarUsuario, endereco: str, page: Page) -> None:
    criar_usuario("sis_errada")
    page.goto(f"{endereco}/entrar")
    page.get_by_label("Login").fill("sis_errada")
    page.get_by_label("Senha").fill("senha errada")
    page.get_by_role("button", name="Entrar").click()
    expect(page.get_by_role("alert")).to_have_text("Login ou senha incorretos. Confira e tente de novo.")
    expect(page.get_by_label("Senha")).to_be_focused()  # o login fica preenchido; a senha recebe o foco
    sem_violacao(page)


@pytest.mark.requisito("DD-83", "RNF-406")
def test_troca_da_senha_provisoria_no_navegador(criar_usuario: CriarUsuario, endereco: str, page: Page) -> None:
    criar_usuario("sis_provisoria", trocar=True)
    page.goto(f"{endereco}/entrar")
    page.get_by_label("Login").fill("sis_provisoria")
    page.get_by_label("Senha").fill(SENHA)
    page.get_by_role("button", name="Entrar").click()
    expect(page.get_by_role("status")).to_contain_text("provisória")
    sem_violacao(page)
    page.get_by_label("Senha provisória").fill(SENHA)
    page.get_by_label("Senha nova", exact=True).fill("Jabuticaba madura!")
    page.get_by_label("Repita a senha nova").fill("Jabuticaba madura!")
    page.get_by_role("button", name="Trocar a senha e entrar").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Turnos de hoje")  # tela inicial (DD-132)


@pytest.mark.requisito("DD-124", "RNF-406")
def test_olho_e_medidor_da_senha_nova(criar_usuario: CriarUsuario, endereco: str, page: Page) -> None:
    """ASVS V2.1.12: o olho dentro do campo mostra e oculta; V2.1.8: o medidor marca as exigências da DD-124."""
    criar_usuario("sis_medidor")
    page.goto(f"{endereco}/entrar")
    page.get_by_label("Login").fill("sis_medidor")
    page.get_by_label("Senha").fill(SENHA)
    page.get_by_role("button", name="Entrar").click()
    page.goto(f"{endereco}/senha")
    nova = page.get_by_label("Senha nova", exact=True)
    olho = page.get_by_role("button", name="Mostrar a senha").nth(1)
    expect(nova).to_have_attribute("type", "password")
    olho.click()
    expect(nova).to_have_attribute("type", "text")
    expect(page.get_by_role("button", name="Ocultar a senha")).to_have_attribute("aria-pressed", "true")
    expect(nova).to_be_focused()

    exigencias = page.locator("#nova_senha_exigencias > li")
    nova.fill("jabuticaba")
    expect(page.get_by_text("Força: Fraca")).to_be_visible()  # só o tamanho: um ponto
    expect(exigencias.nth(0)).to_have_attribute("data-ok", "")
    expect(exigencias.nth(1)).not_to_have_attribute("data-ok", "")
    nova.fill("Café com leite!")
    expect(page.get_by_text("Força: Forte")).to_be_visible()
    expect(page.locator("#nova_senha_exigencias > li[data-ok]")).to_have_count(3)
    sem_violacao(page)
    page.get_by_role("button", name="Ocultar a senha").click()
    expect(nova).to_have_attribute("type", "password")
