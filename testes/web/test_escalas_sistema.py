"""Escalas da enfermagem no navegador (RF-405): a linha arrastada vira cartão no turno, o seletor e o autocompletar
movem, nada grava até salvar; axe-core (RNF-406) e nenhum erro de script (DD-09)."""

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
from testes.web.conftest import entrar_no_navegador, sair_pela_barra, sem_violacao

pytestmark = pytest.mark.sistema


@pytest.fixture
def relogio_do_servidor() -> RelogioControlado:
    return RelogioControlado(datetime(2026, 10, 19, 10, 0, tzinfo=FUSO_CLINICA))


def capturar(page: Page, nome: str) -> None:
    """Com SAR_CAPTURAS apontando para uma pasta, guarda a tela nas larguras de referência, para revisão do leiaute."""
    pasta = os.environ.get("SAR_CAPTURAS")
    if not pasta:
        return
    tamanho = page.viewport_size
    for largura in (1900, 1100, 700):
        page.set_viewport_size({"width": largura, "height": 1000})
        page.screenshot(path=str(Path(pasta) / f"{nome}-{largura}.png"), full_page=True)
    if tamanho:
        page.set_viewport_size(tamanho)


def escalas(engine: Engine) -> dict[int, object]:
    """A escala de cada paciente na vigência mais recente."""
    with engine.connect() as c:
        sql = ("SELECT p.paciente_id, a.escala_id FROM alocacao a JOIN periodo_tratamento p ON p.id = a.periodo_id"
               " ORDER BY a.vigencia_inicio, a.id")  # fmt: skip
        return {pid: escala for pid, escala in c.execute(text(sql))}


@pytest.mark.requisito("RNF-406", "RF-405", "RF-403", "RF-503")
def test_distribuicao_por_arraste_seletor_e_autocompletar(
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
    [(alocado, nome_alocado)] = pacientes_no_turno(engine_web, operacao_zerada, fabrica, 1, 1, INICIO)
    recepcao = contexto(operacao_zerada, "recepcao", Perfil.RECEPCAO)
    novos = [dados_completos(fabrica) for _ in range(2)]
    sem = [montar(engine_web).cadastro.pacientes.criar(recepcao, d, INICIO) for d in novos]
    criar_usuario("sistesc_enf", perfil="enfermagem")
    page.set_viewport_size({"width": 1280, "height": 1600})  # o arraste automatizado não rola a página
    entrar_no_navegador(page, endereco, "sistesc_enf")

    page.get_by_role("link", name="Escalas").click()
    lista = page.locator('[data-zona="sem"]')
    quadro_1seg, quadro_2ter = page.locator('[data-lista="1"]'), page.locator('[data-lista="4"]')
    expect(lista.locator(".cartao-escala")).to_have_count(2)
    expect(quadro_1seg.locator(".cartao-escala")).to_have_count(1)
    expect(page.locator('[data-contagem="sem"]')).to_have_text("2")
    sem_violacao(page)

    # Arraste: a linha vira cartão no quadro do 1-seg, marcada como não salva.
    lista.locator(f'[data-paciente="{sem[0]}"] [data-nome]').drag_to(
        page.locator('[data-zona="1"]')
    )  # pelo nome: o seletor não inicia arraste
    cartao = quadro_1seg.locator(f'[data-paciente="{sem[0]}"]')
    expect(cartao).to_be_visible()
    expect(cartao.get_by_text("Não salvo")).to_be_visible()
    expect(page.locator('[data-contagem="1"]')).to_have_text("2")

    # Seletor do cartão (o caminho do teclado): o paciente já alocado vai para o 2-ter.
    page.get_by_label(f"Turno de {nome_alocado}").select_option(label="2-ter")
    expect(quadro_2ter.locator(f'[data-paciente="{alocado}"]')).to_be_visible()

    # Autocompletar do turno: o outro sem alocação entra no 2-ter pelo nome.
    page.get_by_label("Acrescentar a 2-ter").fill(f"{novos[1].nome} · ")
    page.get_by_label("Acrescentar a 2-ter").press_sequentially(novos[1].prontuario or "")
    expect(quadro_2ter.locator(f'[data-paciente="{sem[1]}"]')).to_be_visible()
    expect(page.locator("[data-pendentes]")).to_have_text("3 mudanças não salvas")
    expect(page.locator('[data-vazio="sem"]')).to_be_visible()
    assert escalas(engine_web) == {alocado: 1}  # nada gravado ainda
    sem_violacao(page)

    page.get_by_role("combobox", name="A partir de").fill("20/10/2026")
    page.get_by_role("button", name="Salvar alocações").click()
    expect(page.get_by_role("status")).to_contain_text("3 alocações registradas")
    assert escalas(engine_web) == {alocado: 4, sem[0]: 1, sem[1]: 4}
    expect(page.locator(".cartao-escala[data-mudou]")).to_have_count(0)
    assert erros == []


@pytest.mark.requisito("RNF-406", "RF-405", "DD-130")
def test_alocacao_em_lote_arraste_em_grupo_rolagem_e_rascunho_da_aba(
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
    recepcao = contexto(operacao_zerada, "recepcao", Perfil.RECEPCAO)
    sem = [montar(engine_web).cadastro.pacientes.criar(recepcao, dados_completos(fabrica), INICIO) for _ in range(5)]
    criar_usuario("sistesc_lote", perfil="enfermagem")
    entrar_no_navegador(page, endereco, "sistesc_lote")
    page.get_by_role("link", name="Escalas").click()
    lista = page.locator('[data-zona="sem"]')
    linha = {pid: lista.locator(f'[data-paciente="{pid}"]') for pid in sem}
    mover = page.locator("[data-mover-lote]")
    expect(mover).to_be_disabled()  # nada marcado

    # Pelo "Mover para", sem arrastar: dois marcados vão juntos para o 2-seg.
    for pid in sem[:2]:
        linha[pid].get_by_role("checkbox").check()
    expect(page.locator("[data-selecionados]")).to_have_text("2 selecionados")
    capturar(page, "escalas-lote")
    page.get_by_label("Mover para").select_option(label="2-seg")
    expect(mover).to_have_text("Mover 2 pacientes")
    mover.click()
    quadro_2seg = page.get_by_label("Pacientes de 2-seg")
    expect(quadro_2seg.locator(".cartao-escala")).to_have_count(2)
    expect(page.locator("[data-anuncio]")).to_have_text("2 pacientes: 2-seg, ainda não salvo.")
    expect(quadro_2seg.get_by_role("checkbox")).to_have_count(0)  # no quadro do turno, a caixa de marcar não aparece
    sem_violacao(page)

    # Arraste em grupo, numa janela baixa: perto da borda de baixo, a página rola até o quadro do 3-ter.
    page.set_viewport_size({"width": 1280, "height": 620})
    page.evaluate("window.scrollTo(0, 0)")
    page.get_by_role("checkbox", name="Selecionar todos sem alocação").check()
    expect(page.locator("[data-selecionados]")).to_have_text("3 selecionados")
    origem = linha[sem[2]].locator("[data-nome]").bounding_box()
    assert origem is not None
    page.mouse.move(origem["x"] + 10, origem["y"] + 5)
    page.mouse.down()
    page.mouse.move(origem["x"] + 40, 600)  # para perto da borda de baixo: a página rola sozinha
    terceiro = page.get_by_label("Pacientes de 3-ter")
    page.mouse.move(origem["x"] + 41, 601)  # o arraste automatizado só avisa a posição quando o cursor se move
    page.wait_for_function(
        "() => document.querySelector('[aria-label=\"Pacientes de 3-ter\"]').getBoundingClientRect().top < 400"
    )
    assert page.evaluate("window.scrollY") > 0
    alvo = terceiro.bounding_box()
    assert alvo is not None
    page.mouse.move(alvo["x"] + 30, alvo["y"] + 30)
    page.mouse.up()
    expect(page.get_by_label("Pacientes de 3-ter").locator(".cartao-escala")).to_have_count(3)
    expect(page.locator("[data-pendentes]")).to_have_text("5 mudanças não salvas")

    # Sair da tela e voltar: o rascunho desta aba volta, com aviso; "Descartar" desfaz tudo.
    page.set_viewport_size({"width": 1280, "height": 900})
    page.get_by_role("link", name="Pacientes").click()
    page.get_by_role("link", name="Escalas").click()
    expect(page.locator("[data-recuperado]")).to_contain_text("5 mudanças não salvas recuperadas")
    expect(page.get_by_label("Pacientes de 3-ter").locator(".cartao-escala")).to_have_count(3)
    rascunho = page.evaluate("Object.values(sessionStorage).join(' ')")
    assert '"turnos"' in rascunho and "Fictício" not in rascunho  # só ids e turnos, nunca nomes
    page.get_by_role("button", name="Descartar").click()
    expect(lista.locator(".cartao-escala")).to_have_count(5)
    expect(page.locator("[data-recuperado]")).to_be_hidden()
    assert page.evaluate("Object.keys(sessionStorage).filter(k => k.startsWith('sar.escalas')).length") == 0

    # Salvar libera o rascunho.
    linha[sem[0]].get_by_role("checkbox").check()
    page.get_by_label("Mover para").select_option(label="1-seg")
    page.locator("[data-mover-lote]").click()
    assert page.evaluate("Object.keys(sessionStorage).filter(k => k.startsWith('sar.escalas')).length") == 1
    page.get_by_role("button", name="Salvar alocações").click()
    expect(page.get_by_role("status")).to_contain_text("1 alocação registrada")
    assert page.evaluate("Object.keys(sessionStorage).filter(k => k.startsWith('sar.escalas')).length") == 0
    assert escalas(engine_web) == {sem[0]: 1}

    # Sair apaga o rascunho desta aba, para a próxima pessoa na estação não encontrá-lo.
    linha[sem[1]].get_by_role("checkbox").check()
    page.get_by_label("Mover para").select_option(label="1-seg")
    page.locator("[data-mover-lote]").click()
    sair_pela_barra(page)
    expect(page).to_have_url(f"{endereco}/entrar?motivo=saida")
    assert page.evaluate("Object.keys(sessionStorage).filter(k => k.startsWith('sar.')).length") == 0
    assert erros == []
