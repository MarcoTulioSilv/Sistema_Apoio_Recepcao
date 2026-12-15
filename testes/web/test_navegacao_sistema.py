"""Navegação no navegador (DD-134): a trilha e o "Voltar" das telas filhas, o item da barra marcado nelas, as abas da
ficha, a busca rápida da barra (com a tecla "/"), o "Pular para o conteúdo", o aviso padronizado depois de salvar, a
volta à lista de pacientes onde parou (apagada no Sair) e o título da aba sem o nome do paciente. Pelo teclado, com o
axe-core sem violação (RNF-406) e sem erro de script (DD-09). Com SAR_CAPTURAS, guarda as capturas de referência.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import Engine

from sar.modulo_02_cadastro.contrato import DadosPaciente
from testes.apoio.acesso import CriarUsuario
from testes.apoio.cadastro import INICIO, montar, pessoa
from testes.apoio.fabrica import Fabrica
from testes.web.conftest import entrar_no_navegador, ir_pela_barra, sair_pela_barra, sem_violacao
from testes.web.test_barra_sistema import capturar, sem_sobreposicao, vigiar_erros

pytestmark = pytest.mark.sistema


def criar_pacientes(engine_web: Engine, cadastro_zerado: dict[str, int], quantos: int) -> list[int]:
    cadastro = montar(engine_web)
    recepcao = pessoa(cadastro_zerado)
    return [
        cadastro.pacientes.criar(
            recepcao, DadosPaciente(nome=f"Paciente {i:02d} Fictício", prontuario=f"N{i:03d}"), INICIO
        )
        for i in range(quantos)
    ]


@pytest.mark.requisito("RNF-406", "DD-134", "DD-141")
def test_trilha_voltar_abas_e_aviso_na_ficha(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], endereco: str, page: Page, engine_web: Engine,
    fabrica: Fabrica,
) -> None:  # fmt: skip
    criar_pacientes(engine_web, cadastro_zerado, 3)
    erros = vigiar_erros(page)
    criar_usuario("nav_rec")
    entrar_no_navegador(page, endereco, "nav_rec")
    ir_pela_barra(page, "Pacientes")
    expect(page.get_by_role("navigation", name="Você está em")).to_have_count(0)  # tela de primeiro nível
    page.get_by_role("link", name="Abrir ficha de Paciente 01 Fictício").click()

    # Ficha: trilha "Pacientes › nome", item Pacientes marcado na barra, título da aba sem o nome.
    trilha = page.get_by_role("navigation", name="Você está em")
    expect(trilha.get_by_role("link", name="Pacientes", exact=True)).to_be_visible()
    expect(trilha.locator("[aria-current=page]")).to_have_text("Paciente 01 Fictício")
    barra = page.get_by_role("navigation", name="Navegação principal")
    expect(barra.get_by_role("link", name="Pacientes", exact=True)).to_have_attribute("aria-current", "page")
    expect(page).to_have_title("Ficha do paciente — SAR")
    abas = page.get_by_role("navigation", name="Partes da ficha")
    expect(abas.get_by_role("link")).to_have_text(
        ["Dados e tratamento", "Frequência", "Documentos digitalizados", "Imprimir", "Telefones", "Contatos"]
    )  # DD-141: Dados e Tratamento numa aba só, os nomes novos das partes
    expect(page.get_by_role("heading", name="Documentos digitalizados")).to_be_attached()
    expect(page.get_by_role("heading", name="Imprimir", exact=True)).to_be_attached()
    # O cabeçalho (nome, prontuário e situação) está no mesmo cartão das abas (DD-141).
    cartao = page.locator("[data-cabeca-ficha]")
    expect(cartao.get_by_role("heading", name="Paciente 01 Fictício", level=1)).to_be_visible()
    expect(cartao.get_by_role("navigation", name="Partes da ficha")).to_be_visible()
    expect(cartao).to_contain_text("Prontuário N001")
    # Telefones e contatos sem a seta do <details> (DD-141).
    seta = "s => getComputedStyle(s).listStyleType"
    assert page.locator("#telefones summary").first.evaluate(seta) == "none"
    assert page.locator("#contatos summary").first.evaluate(seta) == "none"
    sem_violacao(page)
    capturar(page, "navegacao-ficha")

    # A aba leva à parte e fica marcada; ao rolar, o nome passa sob a barra e só as abas ficam à vista.
    abas.get_by_role("link", name="Contatos").click()
    expect(abas.get_by_role("link", name="Contatos")).to_have_attribute("aria-current", "location")
    expect(abas).to_be_in_viewport()
    expect(page.get_by_role("heading", name="Contatos")).to_be_in_viewport()
    barra = page.get_by_role("banner").bounding_box()
    nome = cartao.get_by_role("heading", level=1).bounding_box()
    caixa_abas = abas.bounding_box()
    assert barra and nome and caixa_abas
    assert nome["y"] + nome["height"] <= barra["y"] + barra["height"] + 1  # o nome está sob a barra
    assert caixa_abas["y"] >= barra["y"] + barra["height"] - 1  # as abas, logo abaixo dela

    # Editar dados: trilha com a ficha no meio; salvar volta à ficha com o aviso verde.
    page.goto(page.url.split("#")[0])
    page.get_by_role("link", name="Editar dados").click()
    trilha = page.get_by_role("navigation", name="Você está em")
    expect(trilha.get_by_role("link")).to_have_text(
        ["Voltar para Paciente 01 Fictício", "Pacientes", "Paciente 01 Fictício"]
    )
    expect(trilha.locator("[aria-current=page]")).to_have_text("Editar dados do paciente")
    sem_violacao(page)
    page.get_by_role("button", name="Salvar alterações").click()
    expect(page.get_by_role("status").filter(has_text="Dados do paciente atualizados.")).to_be_visible()
    expect(page.locator(".aviso-feito svg")).to_have_count(1)

    # O "Voltar" leva ao pai (a lista), não ao histórico.
    page.get_by_role("link", name="Voltar para Pacientes").click()
    expect(page.get_by_role("heading", name="Pacientes", level=1)).to_be_visible()
    assert erros == []


@pytest.mark.requisito("RNF-406", "DD-134")
def test_busca_rapida_atalho_e_pular_para_o_conteudo(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], endereco: str, page: Page, engine_web: Engine,
) -> None:  # fmt: skip
    criar_pacientes(engine_web, cadastro_zerado, 3)
    erros = vigiar_erros(page)
    criar_usuario("nav_rec2")
    entrar_no_navegador(page, endereco, "nav_rec2")
    page.set_viewport_size({"width": 1100, "height": 900})

    # "Pular para o conteúdo" é o primeiro Tab e leva ao conteúdo.
    page.keyboard.press("Tab")
    pular = page.get_by_role("link", name="Pular para o conteúdo")
    expect(pular).to_be_focused()
    expect(pular).to_be_in_viewport()
    page.keyboard.press("Enter")
    expect(page.locator("main")).to_be_focused()

    # A tecla "/" abre a busca rápida; prontuário exato abre a ficha, por POST (nada no endereço).
    page.locator("body").press("/")
    campo = page.get_by_role("searchbox", name="Buscar paciente")
    expect(campo).to_be_focused()
    sem_violacao(page)
    capturar(page, "navegacao-busca-rapida", (1900, 1100, 700))
    campo.fill("N002")
    campo.press("Enter")
    expect(page.get_by_role("heading", name="Paciente 02 Fictício", level=1)).to_be_visible()
    assert "N002" not in page.url

    # Outro termo abre a lista já filtrada.
    page.locator("[data-menu=busca] > summary").click()
    page.get_by_role("searchbox", name="Buscar paciente").fill("fictício")
    page.get_by_role("button", name="Buscar", exact=True).first.click()
    expect(page.get_by_role("heading", name="Pacientes", level=1)).to_be_visible()
    expect(page.locator("[data-paciente]")).to_have_count(3)
    expect(page.get_by_label("Nome, prontuário, CPF ou CNS")).to_have_value("fictício")

    # Com a lupa, a barra continua cabendo em toda largura.
    sem_sobreposicao(page)
    assert erros == []


@pytest.mark.requisito("DD-134")
def test_lista_de_pacientes_volta_onde_parou_e_o_sair_apaga(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], endereco: str, page: Page, engine_web: Engine,
) -> None:  # fmt: skip
    criar_pacientes(engine_web, cadastro_zerado, 40)
    erros = vigiar_erros(page)
    criar_usuario("nav_rec3")
    entrar_no_navegador(page, endereco, "nav_rec3")
    ir_pela_barra(page, "Pacientes")
    linhas = page.locator("[data-paciente]")
    page.get_by_role("button", name="Prontuário").click()
    expect(page.get_by_role("columnheader", name="Prontuário")).to_have_attribute("aria-sort", "ascending")
    page.locator("[data-mais]").scroll_into_view_if_needed()
    expect(linhas).to_have_count(40)
    page.get_by_role("link", name="Abrir ficha de Paciente 37 Fictício").click()

    page.get_by_role("link", name="Voltar para Pacientes").click()
    expect(linhas).to_have_count(40)  # as duas páginas de volta, na mesma ordem
    expect(page.get_by_role("columnheader", name="Prontuário")).to_have_attribute("aria-sort", "ascending")
    rolagem = page.evaluate("window.scrollY")
    assert rolagem > 0
    expect(page.get_by_role("link", name="Abrir ficha de Paciente 37 Fictício")).to_be_in_viewport()

    # O Sair apaga: na próxima entrada, a lista volta do começo, em ordem de nome.
    sair_pela_barra(page)
    entrar_no_navegador(page, endereco, "nav_rec3")
    ir_pela_barra(page, "Pacientes")
    expect(linhas).to_have_count(30)
    expect(page.get_by_role("columnheader", name="Nome", exact=True)).to_have_attribute("aria-sort", "ascending")
    assert page.evaluate("Object.keys(sessionStorage).filter((k) => k.startsWith('sar.pacientes'))") == []
    assert erros == []
