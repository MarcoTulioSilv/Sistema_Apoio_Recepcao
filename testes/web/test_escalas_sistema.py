"""Tela de Escalas no navegador (DD-140): os turnos em cartões de altura fixa que carregam mais nomes ao rolar, a busca
geral com os achados abaixo do campo, a janela do paciente sobre a tela e a faixa "sem escala" com busca e lote;
axe-core (RNF-406) e nenhum erro de script (DD-09)."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import Engine, text

from sar.modulo_08_dados.relogio import FUSO_CLINICA
from sar.nucleo.contexto import Perfil
from testes.apoio.acesso import CriarUsuario
from testes.apoio.cadastro import INICIO, dados_completos
from testes.apoio.fabrica import Fabrica
from testes.apoio.operacao import contexto, definir_implantacao, montar, pacientes_no_turno
from testes.apoio.relogio_controlado import RelogioControlado
from testes.web.conftest import entrar_no_navegador, ir_pela_barra, sem_violacao

pytestmark = pytest.mark.sistema


@pytest.fixture
def relogio_do_servidor() -> RelogioControlado:
    return RelogioControlado(datetime(2026, 10, 19, 10, 0, tzinfo=FUSO_CLINICA))


def capturar(page: Page, nome: str, inteira: bool = True) -> None:
    """Com SAR_CAPTURAS apontando para uma pasta, guarda a tela nas larguras de referência, para revisão do leiaute."""
    pasta = os.environ.get("SAR_CAPTURAS")
    if not pasta:
        return
    tamanho = page.viewport_size
    for largura in (1900, 1100, 700):
        page.set_viewport_size({"width": largura, "height": 1000})
        page.screenshot(path=str(Path(pasta) / f"{nome}-{largura}.png"), full_page=inteira)
    if tamanho:
        page.set_viewport_size(tamanho)


def escalas(engine: Engine) -> dict[int, object]:
    """A escala de cada paciente na vigência mais recente."""
    with engine.connect() as c:
        sql = ("SELECT p.paciente_id, a.escala_id FROM alocacao a JOIN periodo_tratamento p ON p.id = a.periodo_id"
               " ORDER BY a.vigencia_inicio, a.id")  # fmt: skip
        return {pid: escala for pid, escala in c.execute(text(sql))}


@pytest.mark.requisito("RNF-406", "RF-404", "RF-405", "RF-403", "DD-140")
def test_escalas_rolagem_busca_janela_e_lote(
    operacao_zerada: dict[str, int],
    criar_usuario: CriarUsuario,
    engine_web: Engine,
    engine_migracao: Engine,
    endereco: str,
    page: Page,
    fabrica: Fabrica,
) -> None:
    erros: list[str] = []
    page.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: erros.append(str(e)))
    definir_implantacao(engine_migracao, INICIO, operacao_zerada["ti"])
    muitos = pacientes_no_turno(engine_web, operacao_zerada, fabrica, 45, 1, INICIO)
    recepcao = contexto(operacao_zerada, "recepcao", Perfil.RECEPCAO)
    novos = [dados_completos(fabrica) for _ in range(2)]
    sem = [montar(engine_web).cadastro.pacientes.criar(recepcao, d, INICIO) for d in novos]
    criar_usuario("sistesc_enf", perfil="enfermagem")
    page.set_viewport_size({"width": 1400, "height": 1000})
    entrar_no_navegador(page, endereco, "sistesc_enf")
    ir_pela_barra(page, "Escalas")

    # Cartão de altura fixa: 40 nomes de início; rolar a lista por dentro traz o resto, sem a página crescer.
    primeiro = page.get_by_role("list", name="Pacientes do Primeiro turno (seg, qua, sex)")
    expect(primeiro.locator("a.nome-turno")).to_have_count(40)
    altura = page.evaluate("document.documentElement.scrollHeight")
    primeiro.evaluate("l => l.scrollTop = l.scrollHeight")
    expect(primeiro.locator("a.nome-turno")).to_have_count(45)
    assert page.evaluate("document.documentElement.scrollHeight") == altura
    expect(page.get_by_text("2 pacientes sem escala")).to_be_visible()
    sem_violacao(page)
    capturar(page, "escalas-visao")

    # Busca geral: os achados aparecem abaixo do campo, com o turno; clicar abre a janela do paciente.
    alvo_id, alvo_nome = muitos[-1]
    page.get_by_label("Buscar paciente nas escalas").fill(alvo_nome)
    achado = page.locator("#achados-escalas").get_by_role("link", name=alvo_nome)
    expect(achado).to_contain_text("Primeiro turno (seg, qua, sex)")
    capturar(page, "escalas-busca", inteira=False)
    achado.click()
    janela = page.get_by_role("dialog", name=alvo_nome)
    expect(janela).to_be_visible()
    expect(janela).to_contain_text("Escala atual: Primeiro turno (seg, qua, sex), 06:00 às 10:00")
    expect(page.locator("#achados-escalas")).to_be_empty()
    sem_violacao(page)
    capturar(page, "escalas-janela", inteira=False)
    page.keyboard.press("Escape")
    expect(janela).to_be_hidden()

    # Pelo nome no cartão, a mesma janela: muda a escala com a data, e a tela volta com o aviso.
    primeiro.get_by_role("link", name=alvo_nome).click()
    expect(janela).to_be_visible()
    janela.get_by_label("Nova escala").select_option(label="Segundo turno (ter, qui, sáb)")
    janela.get_by_role("combobox", name="A partir de").fill("20/10/2026")
    janela.get_by_role("button", name="Mudar escala").click()
    expect(page.locator(".aviso-feito")).to_contain_text("Alocação registrada.")
    assert escalas(engine_web)[alvo_id] == 4

    # Faixa "sem escala": a busca filtra, a marca sobrevive à busca, e os marcados vão juntos.
    faixa = page.locator(".faixa-sem")
    faixa.get_by_label("Buscar entre os pacientes sem escala").fill(novos[0].nome or "")
    expect(faixa.locator(".linha-sem")).to_have_count(1)
    faixa.get_by_role("checkbox", name=f"Marcar {novos[0].nome}").check()
    faixa.get_by_label("Buscar entre os pacientes sem escala").fill("")
    expect(faixa.locator(".linha-sem")).to_have_count(2)
    expect(faixa.get_by_role("checkbox", name=f"Marcar {novos[0].nome}")).to_be_checked()
    faixa.get_by_role("checkbox", name=f"Marcar {novos[1].nome}").check()
    expect(faixa.locator("[data-marcados]")).to_have_text("2 marcados")
    capturar(page, "escalas-sem")
    faixa.get_by_label("Mover para").select_option(label="Primeiro turno (ter, qui, sáb)")
    faixa.get_by_role("button", name="Mover 2").click()
    expect(page.locator(".aviso-feito")).to_contain_text("2 alocações registradas")
    expect(page.locator(".faixa-sem")).to_have_count(0)  # ninguém mais sem escala: a faixa some
    assert escalas(engine_web)[sem[0]] == 2 and escalas(engine_web)[sem[1]] == 2
    sem_violacao(page)
    assert erros == []
