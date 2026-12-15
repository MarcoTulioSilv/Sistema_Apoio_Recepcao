"""Escalas da enfermagem pela web, com o banco: RF-402 a RF-406, RF-503, RF-504, RF-921, DD-75, DD-140 e o pedido de
autorização quando alcança sessão confirmada (DEC-42). O relógio é o de segunda, 19/10/2026, às 10h.

Ids das escalas na migração: 1 = Primeiro turno (seg, qua, sex), 2 = Primeiro turno (ter, qui, sáb), 3 = Segundo turno
(seg, qua, sex), 4 = Segundo turno (ter, qui, sáb), 5 e 6 = Terceiro turno."""

from __future__ import annotations

import re
from datetime import date, datetime

import pytest
from flask.testing import FlaskClient
from sqlalchemy import Engine, text
from werkzeug.datastructures import MultiDict
from werkzeug.test import TestResponse

from sar.modulo_08_dados.relogio import FUSO_CLINICA
from sar.nucleo.contexto import Perfil
from testes.apoio.acesso import CriarUsuario
from testes.apoio.cadastro import INICIO, dados_completos
from testes.apoio.fabrica import Fabrica
from testes.apoio.operacao import confirmar_direto, contexto, definir_implantacao, local, pacientes_no_turno
from testes.apoio.operacao import montar as montar_operacao
from testes.apoio.relogio_controlado import RelogioControlado
from testes.apoio.web import ORIGEM, get, logado, montar, post

pytestmark = pytest.mark.integracao

NOMES = (
    "Primeiro turno (seg, qua, sex)",
    "Primeiro turno (ter, qui, sáb)",
    "Segundo turno (seg, qua, sex)",
    "Segundo turno (ter, qui, sáb)",
    "Terceiro turno (seg, qua, sex)",
    "Terceiro turno (ter, qui, sáb)",
)


@pytest.fixture
def relogio() -> RelogioControlado:
    return RelogioControlado(datetime(2026, 10, 19, 10, 0, tzinfo=FUSO_CLINICA))


@pytest.fixture
def pacientes(
    operacao_zerada: dict[str, int], engine_web: Engine, engine_migracao: Engine, fabrica: Fabrica
) -> list[tuple[int, str]]:
    definir_implantacao(engine_migracao, INICIO, operacao_zerada["ti"])
    return pacientes_no_turno(engine_web, operacao_zerada, fabrica, 2, 1, INICIO)


def cliente(engine: Engine, criar_usuario: CriarUsuario, relogio: RelogioControlado, perfil: str) -> FlaskClient:
    login = f"webesc_{perfil[:5]}"
    criar_usuario(login, perfil=perfil)
    return logado(montar(engine, relogio=relogio), login)


def enviar(c: FlaskClient, caminho: str, pares: list[tuple[str, str]], htmx: bool = False) -> TestResponse:
    """POST com campos repetidos (os marcados do lote) e, se pedido, como o htmx (fragmento)."""
    cabecalhos = {"Origin": ORIGEM} | ({"HX-Request": "true"} if htmx else {})
    return c.post(caminho, data=MultiDict(pares), base_url=ORIGEM, headers=cabecalhos)


def sem_escala(engine: Engine, usuarios: dict[str, int], fabrica: Fabrica, quantos: int,
               inicio: date = INICIO) -> list[tuple[int, str]]:  # fmt: skip
    op = montar_operacao(engine)
    recepcao = contexto(usuarios, "recepcao", Perfil.RECEPCAO)
    criados = []
    for _ in range(quantos):
        dados = dados_completos(fabrica)
        criados.append((op.cadastro.pacientes.criar(recepcao, dados, inicio), dados.nome or ""))
    return criados


def alocacoes(engine: Engine) -> list[tuple[int, object, date]]:
    with engine.connect() as c:
        sql = (
            "SELECT p.paciente_id, a.escala_id, a.vigencia_inicio FROM alocacao a"
            " JOIN periodo_tratamento p ON p.id = a.periodo_id ORDER BY a.id"
        )
        return [tuple(r) for r in c.execute(text(sql))]


@pytest.mark.requisito("RF-404", "RF-406", "DD-75", "DD-140")
def test_visao_geral_com_os_turnos_por_extenso_e_a_busca_por_post(
    pacientes: list[tuple[int, str]], criar_usuario: CriarUsuario, engine_web: Engine, relogio: RelogioControlado
) -> None:
    enfermagem = cliente(engine_web, criar_usuario, relogio, "enfermagem")
    assert 'href="/escalas"' in get(enfermagem, "/").get_data(as_text=True)
    html = get(enfermagem, "/escalas").get_data(as_text=True)
    titulos = re.findall(r'class="titulo-turno"><span>([^<]+)</span>', html)
    assert titulos == list(NOMES)  # em pares: seg, qua, sex à esquerda; ter, qui, sáb à direita
    assert not re.search(r"\b[123]-(seg|ter)\b", html)  # o código da escala não aparece na tela (DD-140)
    assert re.search(r'data-contagem="1">2<', html) and re.search(r'data-contagem="4">0<', html)
    (a, nome_a), _ = pacientes
    assert f'data-janela="/escalas/pacientes/{a}/janela?data=2026-10-19"' in html and nome_a in html
    assert 'id="lista-sem"' not in html  # ninguém sem escala: a faixa nem aparece
    assert "aguarda" not in html  # nenhuma ciência pendente: a faixa nem aparece
    titulo = html.split('class="titulo-pagina"', 1)[1].split("</p>", 1)[0]
    assert 'name="data"' in titulo and 'action="/escalas/buscar"' in titulo  # data e busca junto do título

    # Busca geral, sempre por POST (DD-81): como fragmento, os achados com o turno de cada um.
    parte = nome_a.split()[0]
    achados = enviar(enfermagem, "/escalas/buscar?data=2026-10-19", [("termo", parte)], htmx=True)
    texto = achados.get_data(as_text=True)
    assert "<html" not in texto and nome_a in texto and NOMES[0] in texto and "encontrad" in texto
    assert f"/escalas/pacientes/{a}/janela" in texto
    nada = enviar(enfermagem, "/escalas/buscar", [("termo", "zzzz-ninguem")], htmx=True).get_data(as_text=True)
    assert "Ninguém encontrado" in nada
    assert enviar(enfermagem, "/escalas/buscar", [("termo", "")], htmx=True).get_data(as_text=True).strip() == ""
    # Sem script, a página inteira volta com os achados.
    pagina = enviar(enfermagem, "/escalas/buscar", [("termo", parte), ("data", "2026-10-19")]).get_data(as_text=True)
    assert "<html" in pagina and 'class="painel-achados"' in pagina and f'value="{parte}"' in pagina


@pytest.mark.requisito("RF-404", "DD-140")
def test_cada_turno_carrega_os_nomes_por_pagina(
    operacao_zerada: dict[str, int],
    criar_usuario: CriarUsuario,
    engine_web: Engine,
    engine_migracao: Engine,
    relogio: RelogioControlado,
    fabrica: Fabrica,
) -> None:
    definir_implantacao(engine_migracao, INICIO, operacao_zerada["ti"])
    pacientes_no_turno(engine_web, operacao_zerada, fabrica, 41, 3, INICIO)
    enfermagem = cliente(engine_web, criar_usuario, relogio, "enfermagem")
    html = get(enfermagem, "/escalas").get_data(as_text=True)
    lista = html.split('id="lista-3"', 1)[1].split("</ul>", 1)[0]
    assert lista.count('class="nome-turno"') == 40 and re.search(r'data-contagem="3">41<', html)
    assert 'hx-get="/escalas/turno/3?data=2026-10-19&amp;deslocamento=40"' in lista
    resto = get(enfermagem, "/escalas/turno/3?data=2026-10-19&deslocamento=40").get_data(as_text=True)
    assert resto.count('class="nome-turno"') == 1 and "carregar-mais" not in resto
    assert get(enfermagem, "/escalas/turno/3?deslocamento=x").status_code == 400


@pytest.mark.requisito("RF-403", "RF-405", "DD-140")
def test_sem_escala_busca_e_move_os_marcados_juntos(
    pacientes: list[tuple[int, str]],
    criar_usuario: CriarUsuario,
    engine_web: Engine,
    relogio: RelogioControlado,
    operacao_zerada: dict[str, int],
    fabrica: Fabrica,
) -> None:
    (b, nome_b), (c, _) = sem_escala(engine_web, operacao_zerada, fabrica, 2)
    enfermagem = cliente(engine_web, criar_usuario, relogio, "enfermagem")
    html = get(enfermagem, "/escalas").get_data(as_text=True)
    assert "2 pacientes sem escala" in html and 'id="mover-sem"' in html
    assert html.count('form="mover-sem"') == 2 and f'aria-label="Escala de {nome_b}"' in html

    # A busca da faixa filtra no servidor, pelo corpo do POST.
    filtrada = enviar(enfermagem, "/escalas/sem?data=2026-10-19", [("termo_sem", nome_b)], htmx=True)
    texto = filtrada.get_data(as_text=True)
    assert texto.count('class="linha-sem"') == 1 and nome_b in texto and "1 de 2" in texto

    falta = enviar(enfermagem, "/escalas/lote", [("escala_id", "4"), ("inicio", "2026-10-20")])
    assert "Marque os pacientes e escolha a escala." in falta.get_data(as_text=True)
    feito = enviar(
        enfermagem, "/escalas/lote",
        [("paciente_id", str(b)), ("paciente_id", str(c)), ("escala_id", "4"), ("inicio", "2026-10-20")],
    )  # fmt: skip
    assert feito.status_code == 302 and "resultado=2+aloca" in feito.headers["Location"]
    assert sorted(alocacoes(engine_web)[-2:]) == sorted([(b, 4, date(2026, 10, 20)), (c, 4, date(2026, 10, 20))])
    depois = get(enfermagem, "/escalas?data=2026-10-20").get_data(as_text=True)
    assert 'id="lista-sem"' not in depois and re.search(r'data-contagem="4">2<', depois)


@pytest.mark.requisito("RF-405")
def test_lote_com_erro_nao_grava_nada(
    pacientes: list[tuple[int, str]],
    criar_usuario: CriarUsuario,
    engine_web: Engine,
    relogio: RelogioControlado,
    operacao_zerada: dict[str, int],
    fabrica: Fabrica,
) -> None:
    [(cedo, _)] = sem_escala(engine_web, operacao_zerada, fabrica, 1)
    [(tardio, _)] = sem_escala(engine_web, operacao_zerada, fabrica, 1, date(2026, 10, 25))
    enfermagem = cliente(engine_web, criar_usuario, relogio, "enfermagem")
    envio = [("paciente_id", str(cedo)), ("paciente_id", str(tardio)), ("escala_id", "2"), ("inicio", "2026-10-20")]
    html = enviar(enfermagem, "/escalas/lote", envio).get_data(as_text=True)
    assert "Nada foi gravado." in html
    assert len(alocacoes(engine_web)) == 2  # só as da preparação


@pytest.mark.requisito("RF-402", "RF-503", "RF-504", "P-11", "DD-140")
def test_janela_do_paciente_muda_escala_troca_e_extra_e_volta_a_visao_geral(
    pacientes: list[tuple[int, str]], criar_usuario: CriarUsuario, engine_web: Engine, relogio: RelogioControlado
) -> None:
    enfermagem = cliente(engine_web, criar_usuario, relogio, "enfermagem")
    pid, nome = pacientes[0]
    janela = get(enfermagem, f"/escalas/pacientes/{pid}/janela?data=2026-10-19").get_data(as_text=True)
    assert "<html" not in janela and nome in janela
    assert "Escala atual:</b>" in janela and f"{NOMES[0]}, 06:00 às 10:00, desde 01/10/2026" in janela
    assert janela.count('name="voltar" value="geral"') == 3  # mudar, troca e extra
    assert "Mudar escala" in janela and "Registrar troca" in janela and "Registrar extra" in janela
    assert "0 extras planejadas neste mês (o limite mensal é de 4)" in janela
    assert f'href="/escalas/pacientes/{pid}"' in janela  # o histórico, que é a página do paciente

    volta = {"voltar": "geral", "data_tela": "2026-10-19"}
    erro = post(enfermagem, f"/escalas/pacientes/{pid}/troca",
                {**volta, "origem": "2026-10-30", "destino": "2026-11-03", "escala_destino_id": "2"})  # fmt: skip
    texto = erro.get_data(as_text=True)
    assert erro.status_code == 200 and "A troca precisa ficar no mesmo mês" in texto
    assert re.search(r'<dialog class="janela-paciente"[^>]* open data-reabrir', texto)  # a janela volta aberta

    troca = post(enfermagem, f"/escalas/pacientes/{pid}/troca",
                 {**volta, "origem": "2026-10-21", "destino": "2026-10-22", "escala_destino_id": "2"})  # fmt: skip
    assert troca.status_code == 302 and troca.headers["Location"].startswith("/escalas?data=2026-10-19&resultado=")
    extra = post(enfermagem, f"/escalas/pacientes/{pid}/extra", {**volta, "data": "2026-10-24", "escala_id": "2"})
    assert extra.status_code == 302
    janela = get(enfermagem, f"/escalas/pacientes/{pid}/janela?data=2026-10-19").get_data(as_text=True)
    assert "1 extra planejada neste mês" in janela
    mudar = post(enfermagem, f"/escalas/pacientes/{pid}/alocar", {**volta, "escala_id": "4", "inicio": "2026-10-26"})
    assert mudar.status_code == 302 and alocacoes(engine_web)[-1] == (pid, 4, date(2026, 10, 26))

    # O histórico (a página do paciente) mostra tudo pelo nome da escala.
    historico = get(enfermagem, f"/escalas/pacientes/{pid}").get_data(as_text=True)
    assert f"Desde 01/10/2026: {NOMES[0]}" in historico and f"Desde 26/10/2026: {NOMES[3]}" in historico
    assert f"De 21/10 para 22/10, {NOMES[1]}" in historico and "Declaração a emitir" in historico
    assert f"24/10, {NOMES[1]}" in historico


@pytest.mark.requisito("RF-503", "RF-504", "P-11", "RF-809")
def test_trocas_e_extras_pelo_historico_do_paciente(
    pacientes: list[tuple[int, str]], criar_usuario: CriarUsuario, engine_web: Engine, relogio: RelogioControlado
) -> None:
    enfermagem = cliente(engine_web, criar_usuario, relogio, "enfermagem")
    pid = pacientes[0][0]
    pagina = f"/escalas/pacientes/{pid}"
    assert "Histórico de escalas, trocas e extras" in get(enfermagem, pagina).get_data(as_text=True)
    meses = post(
        enfermagem, f"{pagina}/troca", {"origem": "2026-10-30", "destino": "2026-11-03", "escala_destino_id": "2"}
    )
    assert "A troca precisa ficar no mesmo mês" in meses.get_data(as_text=True)
    feita = post(
        enfermagem, f"{pagina}/troca", {"origem": "2026-10-21", "destino": "2026-10-22", "escala_destino_id": "2"}
    )
    assert feita.status_code == 302 and feita.headers["Location"].startswith(pagina)
    post(enfermagem, f"{pagina}/extra", {"data": "2026-10-24", "escala_id": "2"})
    extra = re.search(r'data-extra="(\d+)"', get(enfermagem, pagina).get_data(as_text=True))
    assert extra is not None
    assert post(enfermagem, f"{pagina}/extra/{extra.group(1)}/cancelar", {}).status_code == 302
    assert "Nenhuma extra neste mês ou depois." in get(enfermagem, pagina).get_data(as_text=True)


@pytest.mark.requisito("DEC-42", "RF-1008", "DD-26", "DD-140")
def test_alocacao_que_alcanca_sessao_confirmada_oferece_o_pedido_na_janela(
    pacientes: list[tuple[int, str]],
    criar_usuario: CriarUsuario,
    engine_web: Engine,
    relogio: RelogioControlado,
    operacao_zerada: dict[str, int],
) -> None:
    confirmar_direto(engine_web, date(2026, 10, 12), 1, operacao_zerada["recepcao"])
    enfermagem = cliente(engine_web, criar_usuario, relogio, "enfermagem")
    pid = pacientes[0][0]
    volta = {"voltar": "geral", "data_tela": "2026-10-19"}
    recusa = post(enfermagem, f"/escalas/pacientes/{pid}/alocar", {**volta, "escala_id": "3", "inicio": "2026-10-05"})
    html = recusa.get_data(as_text=True)
    janela = html.split('<dialog class="janela-paciente"', 1)[1]
    assert "precisa de autorização da administração" in janela and "Pedir autorização" in janela
    assert 'name="acao" value="alocar"' in janela and 'name="inicio" value="2026-10-05"' in janela
    motivo = "Escala errada desde o início"
    dados = {**volta, "acao": "alocar", "escala_id": "3", "inicio": "2026-10-05", "motivo": motivo}
    pedido = post(enfermagem, f"/escalas/pacientes/{pid}/pedir", dados)
    assert pedido.status_code == 302
    assert pedido.headers["Location"].startswith("/escalas?data=2026-10-19&resultado=Pedido")
    with engine_web.connect() as c:
        tipo = c.execute(text("SELECT tipo, estado FROM solicitacao_autorizacao")).one()
    assert tuple(tipo) == ("operacao.alocacao.registrar_retroativa", "pendente")


@pytest.mark.requisito("RF-921", "DEC-48", "DD-140")
def test_enfermagem_registra_a_ciencia_da_presenca_acrescentada(
    pacientes: list[tuple[int, str]],
    criar_usuario: CriarUsuario,
    engine_web: Engine,
    relogio: RelogioControlado,
    operacao_zerada: dict[str, int],
) -> None:
    op = montar_operacao(engine_web)
    pid, nome = pacientes[1]
    dia = date(2026, 10, 13)  # terça: fora da escala dele (segunda, quarta e sexta)
    op.turnos.acrescentar_paciente(contexto(operacao_zerada, "recepcao", Perfil.RECEPCAO, local(dia, 7)), dia, 2, pid)
    enfermagem = cliente(engine_web, criar_usuario, relogio, "enfermagem")
    html = get(enfermagem, "/escalas").get_data(as_text=True)
    achado = re.search(r'name="presenca_id" value="(\d+)"', html)
    assert achado and f"Registrar ciência: {nome}, 13/10" in html
    assert "1 presença fora da escala aguarda ciência" in html
    assert f"veio em 13/10 no {NOMES[1]}; a escala do paciente é {NOMES[0]}" in html
    assert html.index("faixa-ciencia") < html.index("grade-turnos")  # no alto, antes dos turnos
    resposta = post(enfermagem, "/escalas/ciencia", {"presenca_id": achado.group(1)})
    assert resposta.status_code == 302
    assert 'name="presenca_id"' not in get(enfermagem, "/escalas").get_data(as_text=True)  # a faixa some


@pytest.mark.requisito("RF-406", "CT-ACE-01", "RNF-625")
def test_recepcao_so_consulta_e_o_ti_nao_ve(
    pacientes: list[tuple[int, str]],
    criar_usuario: CriarUsuario,
    engine_web: Engine,
    relogio: RelogioControlado,
    operacao_zerada: dict[str, int],
    fabrica: Fabrica,
) -> None:
    sem_escala(engine_web, operacao_zerada, fabrica, 1)
    recepcao = cliente(engine_web, criar_usuario, relogio, "recepcao")
    html = get(recepcao, "/escalas").get_data(as_text=True)
    assert NOMES[0] in html and "1 paciente sem escala" in html and "ver a escala, as trocas e as extras" in html
    assert 'id="mover-sem"' not in html and "Alocar" not in html and "Presenças fora da escala" not in html
    pid = pacientes[0][0]
    janela = get(recepcao, f"/escalas/pacientes/{pid}/janela").get_data(as_text=True)
    assert "Escala atual:" in janela and "Registrar troca" not in janela and "Mudar escala" not in janela
    assert "Abrir a ficha" in janela  # a recepção vê a ficha
    assert "Registrar troca" not in get(recepcao, f"/escalas/pacientes/{pid}").get_data(as_text=True)
    lote = [("paciente_id", str(pid)), ("escala_id", "2"), ("inicio", "2026-10-20")]
    assert enviar(recepcao, "/escalas/lote", lote).status_code == 403
    assert (
        post(recepcao, f"/escalas/pacientes/{pid}/extra", {"data": "2026-10-24", "escala_id": "2"}).status_code == 403
    )
    ti = cliente(engine_web, criar_usuario, relogio, "ti")
    assert 'href="/escalas"' not in get(ti, "/").get_data(as_text=True)
    assert get(ti, "/escalas").status_code == 403
    assert get(ti, f"/escalas/pacientes/{pid}/janela").status_code == 403
    assert enviar(ti, "/escalas/buscar", [("termo", "a")], htmx=True).status_code == 403
