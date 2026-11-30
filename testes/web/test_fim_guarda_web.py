"""Cadastros ao fim da guarda pela web, com o banco (DDS §6.10, DD-120, CT-CAD-08): a pendência leva à tela, a
administração aprova, e os outros perfis não entram. O relógio é o de junho de 2047, vinte anos depois de uma saída
em outubro de 2026."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from flask.testing import FlaskClient
from sqlalchemy import Engine, text

from sar.modulo_08_dados.relogio import FUSO_CLINICA
from testes.apoio.acesso import CriarUsuario
from testes.apoio.cadastro import INICIO, dados_completos, pessoa
from testes.apoio.cadastro import montar as montar_cadastro
from testes.apoio.fabrica import Fabrica
from testes.apoio.relogio_controlado import RelogioControlado
from testes.apoio.web import get, logado, montar, post

pytestmark = pytest.mark.integracao


@pytest.fixture
def relogio() -> RelogioControlado:
    return RelogioControlado(datetime(2047, 6, 1, 10, 0, tzinfo=FUSO_CLINICA))


@pytest.fixture
def vencido(
    criar_usuario: CriarUsuario,  # antes do cadastro: na limpeza, a aprovação sai antes de quem aprovou
    cadastro_zerado: dict[str, int],
    engine_web: Engine,
    engine_migracao: Engine,
    fabrica: Fabrica,
) -> tuple[int, str]:
    dados = dados_completos(fabrica)
    pid = montar_cadastro(engine_web).pacientes.criar(pessoa(cadastro_zerado), dados, INICIO)
    with engine_migracao.begin() as c:
        sql = ("UPDATE periodo_tratamento SET evento_tipo = 'alta', evento_data = :d, evento_registrado_em = NOW(6)"
               " WHERE paciente_id = :p")  # fmt: skip
        c.execute(text(sql), {"d": date(2026, 10, 20), "p": pid})
    return pid, dados.nome or ""


def cliente(engine: Engine, criar_usuario: CriarUsuario, relogio: RelogioControlado, perfil: str) -> FlaskClient:
    login = f"webfg_{perfil[:5]}"
    criar_usuario(login, perfil=perfil)
    return logado(montar(engine, relogio=relogio), login)


@pytest.mark.requisito("RF-112", "DD-120", "CT-CAD-08")
def test_pendencia_leva_a_tela_e_a_administracao_aprova(
    vencido: tuple[int, str], engine_web: Engine, criar_usuario: CriarUsuario, relogio: RelogioControlado
) -> None:
    pid, nome = vencido
    c = cliente(engine_web, criar_usuario, relogio, "administracao")
    pendencias = get(c, "/pendencias").get_data(as_text=True)
    assert "Fim da guarda legal" in pendencias and 'href="/pacientes/fim-da-guarda"' in pendencias

    html = get(c, "/pacientes/fim-da-guarda").get_data(as_text=True)
    assert nome in html and "20/10/2026 · alta" in html and "20/10/2046" in html and "Aguardando aprovação" in html
    assert f'name="paciente" value="{pid}"' in html

    sem_escolha = post(c, "/pacientes/fim-da-guarda/aprovar", {}).get_data(as_text=True)
    assert "Selecione ao menos um cadastro" in sem_escolha

    resposta = post(c, "/pacientes/fim-da-guarda/aprovar", {"paciente": str(pid)})
    assert resposta.status_code == 302 and resposta.headers["Location"].endswith("?aprovados=1")
    depois = get(c, "/pacientes/fim-da-guarda?aprovados=1").get_data(as_text=True)
    assert "Eliminação aprovada: 1 cadastro(s)" in depois and "Aprovada em" in depois
    assert f'name="paciente" value="{pid}"' not in depois  # aprovado não se aprova de novo
    assert "Aprovar a eliminação dos selecionados" not in depois  # nada mais a aprovar
    assert "Fim da guarda legal" not in get(c, "/pendencias").get_data(as_text=True)


@pytest.mark.requisito("DD-120", "RF-1004", "CT-ACE-01")
@pytest.mark.parametrize("perfil", ["recepcao", "visualizador", "ti", "enfermagem"])
def test_so_a_administracao_entra(
    vencido: tuple[int, str], engine_web: Engine, criar_usuario: CriarUsuario, relogio: RelogioControlado, perfil: str
) -> None:
    c = cliente(engine_web, criar_usuario, relogio, perfil)
    assert get(c, "/pacientes/fim-da-guarda").status_code == 403
    assert post(c, "/pacientes/fim-da-guarda/aprovar", {"paciente": str(vencido[0])}).status_code == 403
