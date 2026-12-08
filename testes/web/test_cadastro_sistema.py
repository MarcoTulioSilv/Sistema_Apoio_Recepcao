"""Novo cadastro no navegador: htmx e o script da tela sob a CSP estrita (DD-09), teclado e axe-core (RNF-406)."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import Engine, text

from testes.apoio.acesso import CriarUsuario
from testes.apoio.fabrica import Fabrica
from testes.web.conftest import entrar_no_navegador, sem_violacao

pytestmark = pytest.mark.sistema


@pytest.mark.requisito("RNF-406", "RF-919", "RF-201", "QAS-03", "DD-09")
def test_cadastro_completo_pelo_navegador(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], endereco: str, page: Page,
    engine_web: Engine, fabrica: Fabrica,
) -> None:  # fmt: skip
    erros: list[str] = []
    page.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: erros.append(str(e)))
    criar_usuario("sistcad_rec")
    entrar_no_navegador(page, endereco, "sistcad_rec")
    page.get_by_role("link", name="Novo cadastro").click()
    expect(page.get_by_role("heading", name="Novo cadastro", level=1)).to_be_visible()
    sem_violacao(page)

    salvar = page.get_by_role("button", name="Salvar paciente")
    expect(salvar).to_be_disabled()  # mínimo da P-03 contado pelo script da tela
    page.get_by_label("Nome completo").fill(fabrica.nome())
    page.get_by_label("Nome completo").press("Tab")  # "change": o htmx salva o rascunho
    expect(page.locator("#rascunho-estado")).to_contain_text("Rascunho salvo automaticamente às")

    page.get_by_label("CPF").fill("111.111.111-11")
    page.get_by_label("CPF").press("Tab")
    expect(page.locator("#cpf-erro")).to_contain_text("CPF inválido")  # conferência imediata pelo servidor
    page.get_by_label("CPF").fill("")
    page.get_by_label("CPF").press("Tab")
    expect(page.locator("#cpf-erro")).to_have_text("")

    page.get_by_label("CEP").fill("75800-000")
    page.get_by_label("CEP").press("Tab")  # o provedor dos testes está fora do ar
    expect(page.get_by_text("Consulta de CEP fora do ar")).to_be_visible()

    page.get_by_role("button", name="Adicionar telefone", exact=True).click()
    expect(page.locator('input[name="tel-1-ddd"]')).to_be_focused()  # linha nova, com o foco nela
    page.locator('input[name="tel-0-ddd"]').fill("64")
    page.locator('input[name="tel-0-numero"]').fill("999990001")
    page.locator('input[name="tel-1-ddd"]').fill("64")
    page.locator('input[name="tel-1-numero"]').fill("36310002")
    page.locator('select[name="tel-1-tipo"]').select_option("fixo")
    page.get_by_role("button", name="Adicionar contato").click()
    page.locator('input[name="contato-1-nome"]').fill(fabrica.nome())
    sem_violacao(page)

    page.get_by_label("Prontuário").fill(fabrica.prontuario())
    page.get_by_role("combobox", name="Início do tratamento").fill("01/10/2026")
    expect(salvar).to_be_enabled()
    salvar.click()
    expect(page.get_by_role("status").filter(has_text="Paciente cadastrado")).to_be_visible()
    sem_violacao(page)

    with engine_web.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM telefone")).scalar_one() == 2
        assert c.execute(text("SELECT COUNT(*) FROM contato")).scalar_one() == 1
        assert c.execute(text("SELECT cep_verificado FROM paciente")).scalar_one() == 0  # CT-CAD-04
        assert c.execute(text("SELECT COUNT(*) FROM rascunho_cadastro")).scalar_one() == 0
    assert erros == []  # nenhum bloqueio da CSP nem erro de script


@pytest.mark.requisito("RF-301", "RNF-406")
def test_cobertura_sus_mostra_o_cns_e_esconde_o_convenio(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], endereco: str, page: Page, fabrica: Fabrica
) -> None:
    criar_usuario("sistcad_rec2")
    entrar_no_navegador(page, endereco, "sistcad_rec2")
    page.get_by_role("link", name="Novo cadastro").click()
    convenio, carteirinha = page.get_by_label("Convênio", exact=True), page.get_by_label("Carteirinha do convênio")
    resumo = page.locator("[data-cns-resumo]")
    expect(convenio).to_be_hidden()  # cobertura ainda não informada
    expect(resumo).to_be_hidden()
    page.get_by_label("Cobertura").select_option("sus")
    expect(convenio).to_be_hidden()
    expect(carteirinha).to_be_hidden()
    expect(resumo).to_have_text("CNS ainda não informado: preencha o campo Cartão do SUS (CNS), na identificação.")
    cns = fabrica.cns()
    page.get_by_label("Cartão do SUS (CNS)").fill(cns)
    expect(resumo).to_have_text(f"CNS já informado na identificação: {cns}")
    sem_violacao(page)
    page.get_by_label("Cobertura").select_option("convenio")
    expect(convenio).to_be_visible()
    expect(carteirinha).to_be_visible()
    expect(resumo).to_be_hidden()


@pytest.mark.requisito("RNF-406", "RF-919", "RF-202")
def test_menu_recolhivel_mascaras_e_aviso_do_rascunho(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], endereco: str, page: Page, fabrica: Fabrica
) -> None:
    erros: list[str] = []
    page.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
    criar_usuario("sistcad_rec3")
    entrar_no_navegador(page, endereco, "sistcad_rec3")
    menu = page.get_by_role("navigation", name="Navegação principal")
    expect(menu.get_by_role("link", name="Trocar senha")).to_be_visible()
    abrir = page.get_by_role("button", name="Abrir o menu")
    expect(abrir).to_be_hidden()  # aberto: só o botão do topo do menu
    page.get_by_role("button", name="Recolher o menu").click()
    expect(menu).to_be_hidden()  # recolhido: o menu some por inteiro
    expect(abrir).to_be_visible()
    expect(abrir).to_be_focused()  # o foco vai para o botão que ficou visível
    titulo = page.get_by_role("heading", level=1)
    assert abrir.bounding_box()["x"] < titulo.bounding_box()["x"]  # ao lado do nome da tela, à esquerda
    sem_violacao(page)
    page.reload()  # a escolha fica guardada nesta estação
    expect(menu).to_be_hidden()
    page.get_by_role("button", name="Abrir o menu").click()
    expect(menu.get_by_role("link", name="Novo cadastro")).to_be_visible()
    expect(page.get_by_role("button", name="Recolher o menu")).to_be_focused()

    menu.get_by_role("link", name="Novo cadastro").click()
    page.locator('input[name="tel-0-numero"]').press_sequentially("999990001")
    expect(page.locator('input[name="tel-0-numero"]')).to_have_value("99999-0001")
    page.locator('input[name="tel-0-numero"]').fill("")
    page.locator('input[name="tel-0-numero"]').press_sequentially("36310002")
    expect(page.locator('input[name="tel-0-numero"]')).to_have_value("3631-0002")
    page.get_by_label("CEP", exact=True).press_sequentially("75800000")
    expect(page.get_by_label("CEP", exact=True)).to_have_value("75800-000")

    aviso = page.locator("#rascunho-estado")
    page.get_by_label("Nome completo").fill(fabrica.nome())
    page.get_by_label("Nome completo").press("Tab")
    expect(aviso).to_contain_text("Rascunho salvo automaticamente às")
    expect(aviso).to_be_visible()
    sem_violacao(page)
    expect(aviso).to_be_hidden(timeout=8000)  # some sozinho
    assert erros == []


@pytest.mark.requisito("RF-919", "RF-920")
def test_salvar_o_cadastro_cancela_o_salvamento_pendente_do_rascunho(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], endereco: str, page: Page, fabrica: Fabrica
) -> None:
    """Defeito: salvar o paciente antes dos 800 ms do salvamento automático deixava esse salvamento pendente; ele
    chegava depois e recriava o rascunho que o cadastro tinha acabado de eliminar."""
    rascunhos: list[str] = []
    page.on("request", lambda r: rascunhos.append(r.url) if r.url.endswith("/cadastro/rascunho") else None)
    page.clock.install()
    criar_usuario("sistcad_rec4")
    entrar_no_navegador(page, endereco, "sistcad_rec4")
    page.get_by_role("link", name="Novo cadastro").click()
    page.get_by_label("Nome completo").fill(fabrica.nome())
    page.get_by_label("Prontuário").fill(fabrica.prontuario())
    page.get_by_role("combobox", name="Início do tratamento").fill("05/01/2026")
    page.get_by_role("combobox", name="Início do tratamento").press("Tab")  # "change": rascunho agendado
    # Segura o envio aqui, para a página não navegar antes de o relógio passar dos 800 ms.
    page.evaluate("document.addEventListener('submit', (e) => e.preventDefault())")
    page.get_by_role("button", name="Salvar paciente").click()
    page.clock.run_for(2000)
    page.wait_for_timeout(200)
    assert rascunhos == []


@pytest.mark.requisito("RNF-803", "DD-126", "RF-105", "RNF-406")
def test_menor_de_idade_anuncia_o_responsavel_legal(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], endereco: str, page: Page, fabrica: Fabrica,
) -> None:  # fmt: skip
    """A idade aparece ao preencher o nascimento; menor de 18, o primeiro contato é anunciado como responsável legal,
    no cadastro (pelo script) e na ficha (pelo servidor)."""
    criar_usuario("sistcad_menor")
    entrar_no_navegador(page, endereco, "sistcad_menor")
    page.goto(f"{endereco}/cadastro/novo")
    aviso = page.locator("[data-aviso-menor]")
    expect(aviso).to_be_hidden()
    page.get_by_label("Nome completo").fill(fabrica.nome())
    page.get_by_label("Prontuário").fill(fabrica.prontuario())
    page.get_by_role("combobox", name="Início do tratamento").fill("01/10/2026")
    nascimento = page.get_by_role("combobox", name="Data de nascimento")
    nascimento.fill("10/05/2014")
    nascimento.press("Tab")
    expect(page.locator("[data-idade]")).to_have_text(re.compile(r"· \d+ anos"))
    expect(aviso).to_be_visible()
    expect(aviso).to_contain_text("Paciente menor de idade")
    page.locator('input[name="contato-0-nome"]').fill("Helena Duarte Fictícia")
    expect(page.locator("[data-contato]").first.get_by_text("Responsável legal")).to_be_visible()
    expect(aviso).to_contain_text("O primeiro contato é o responsável legal.")
    sem_violacao(page)
    page.get_by_role("button", name="Salvar paciente").click()
    expect(page.get_by_role("status").filter(has_text="Paciente cadastrado")).to_be_visible()

    secao = page.locator("section[aria-labelledby=cont-t]")
    expect(secao.locator("[data-aviso-menor]")).to_contain_text("Helena Duarte Fictícia é o responsável legal.")
    expect(secao.get_by_text("Responsável legal", exact=True)).to_be_visible()
    # Único contato do menor: a remoção fica desativada, com o motivo (DD-126)
    expect(secao.get_by_role("button", name="Remover contato Helena Duarte Fictícia")).to_be_disabled()
    expect(secao.get_by_text("Não pode ser removido")).to_be_visible()
    sem_violacao(page)

    # Com outro contato, remover a responsável pede a escolha explícita do novo
    secao.get_by_text("Incluir contato", exact=True).first.click()
    secao.locator('input[name="nome"]').last.fill("Rui Duarte Fictício")
    secao.get_by_role("button", name="Incluir contato").click()
    expect(page.get_by_role("status").filter(has_text="Contato incluído")).to_be_visible()
    rui = secao.locator("[data-contato]").last
    expect(rui.get_by_role("button", name=re.compile("Tornar responsável legal"))).to_be_visible()
    responsavel = secao.locator("[data-contato][data-responsavel]")
    responsavel.get_by_text("Remover contato").click()
    expect(responsavel.get_by_text("Para removê-lo, escolha quem passa a ser o responsável legal")).to_be_visible()
    expect(responsavel.get_by_role("radio", name="Rui Duarte Fictício")).not_to_be_checked()  # nenhuma pré-marcada
    sem_violacao(page)
    responsavel.get_by_role("radio", name="Rui Duarte Fictício").check()
    responsavel.get_by_role("button", name="Remover e trocar o responsável legal").click()
    expect(page.get_by_role("status").filter(has_text="Contato removido")).to_be_visible()
    expect(secao.locator("[data-aviso-menor]")).to_contain_text("Rui Duarte Fictício é o responsável legal.")

    page.get_by_role("link", name="Editar dados").click()
    expect(page.locator("[data-idade]")).to_have_text(re.compile(r"· \d+ anos"))  # a edição mostra a idade
