"""Alerta de atividade incomum (DD-125, DEC-80) com o banco de testes: o alerta é aberto uma vez ao passar do limite,
vai para o log e para a trilha, vira pendência só do TI e o TI o encerra com o que apurou."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, text

from sar.composicao import montar_barramento, montar_executor
from sar.modulo_01_acesso.atividade import ServicoAtividade
from sar.modulo_01_acesso.contrato import CredencialInvalida, TipoAtividade
from sar.modulo_01_acesso.pendencias import FonteAtividadeIncomum
from sar.modulo_01_acesso.servicos import ServicoAuditoria, ServicoAutenticacao
from sar.nucleo.contexto import Contexto, Perfil
from sar.nucleo.erros import AcessoNegado, RegraViolada
from sar.nucleo.logs import FormatadorJson
from testes.apoio.acesso import HASHER, CriarUsuario, ParametrosPadrao
from testes.apoio.relogio_controlado import RelogioControlado

pytestmark = pytest.mark.integracao

LIMITES = {"alerta_requisicoes_usuario": 5, "alerta_negados_endereco": 3, "alerta_falhas_login_endereco": 3}


@pytest.fixture
def relogio() -> RelogioControlado:
    return RelogioControlado(datetime(2026, 12, 7, 13, 0, tzinfo=UTC))


def _servico(engine: Engine, relogio: RelogioControlado) -> ServicoAtividade:
    executar = montar_executor(engine, montar_barramento(relogio))
    return ServicoAtividade(executar, ServicoAuditoria(), ParametrosPadrao(**LIMITES), relogio)


def _alertas(engine: Engine) -> list[tuple[object, ...]]:
    with engine.connect() as c:
        return list(c.execute(text("SELECT tipo, usuario_id, origem, contagem FROM alerta_atividade ORDER BY id")))


def _contexto(usuario_id: int, perfil: Perfil, relogio: RelogioControlado) -> Contexto:
    return Contexto(usuario_id, perfil, None, "10.0.0.5", relogio.agora(), "a" * 32)


@pytest.mark.requisito("DD-125", "DEC-80", "CT-ACE-08", "DD-81")
def test_requisicoes_e_negados_abrem_um_alerta_por_janela(
    criar_usuario: CriarUsuario, engine_web: Engine, relogio: RelogioControlado, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    uid = criar_usuario("ativ_robo")
    atividade = _servico(engine_web, relogio)
    for _ in range(12):
        atividade.observar_requisicao("10.0.0.7", uid, negada=False, automatica=False)
        atividade.observar_requisicao("10.0.0.7", uid, negada=False, automatica=True)  # automática não conta
    for _ in range(3):
        atividade.observar_requisicao("10.0.0.66", None, negada=True, automatica=False)
    assert _alertas(engine_web) == [("requisicoes_usuario", uid, None, 5), ("negados_endereco", None, "10.0.0.66", 3)]

    relogio.avancar(timedelta(minutes=5))  # nova janela: continuar acima abre outro
    for _ in range(5):
        atividade.observar_requisicao("10.0.0.7", uid, negada=False, automatica=False)
    assert len(_alertas(engine_web)) == 3

    linhas = [json.loads(FormatadorJson("web").format(r)) for r in caplog.records if r.name.startswith("sar.")]
    eventos = [linha for linha in linhas if linha["evento"] == "acesso.atividade_incomum"]
    assert [e["resultado"] for e in eventos] == ["requisicoes_usuario", "negados_endereco", "requisicoes_usuario"]
    assert not any("10.0.0" in json.dumps(e) for e in eventos)  # DD-81: o endereço fica só no alerta
    with engine_web.connect() as c:
        registros = c.execute(text("SELECT COUNT(*) FROM auditoria WHERE operacao = 'acesso.atividade.registrar'"))
        assert registros.scalar() == 3


@pytest.mark.requisito("DD-125", "DEC-80", "CT-ACE-08")
def test_falhas_de_entrada_de_um_endereco_somam_varias_contas(
    criar_usuario: CriarUsuario, engine_web: Engine, relogio: RelogioControlado
) -> None:
    for login in ("ativ_a", "ativ_b"):
        criar_usuario(login)
    executar = montar_executor(engine_web, montar_barramento(relogio))
    atividade = _servico(engine_web, relogio)
    auth = ServicoAutenticacao(executar, ServicoAuditoria(), ParametrosPadrao(), relogio, HASHER,
                               ao_falhar=atividade.observar_falha_de_login)  # fmt: skip
    for login in ("ativ_a", "ativ_b", "nao_existe"):  # uma falha em cada conta: o bloqueio por conta não pega
        with pytest.raises(CredencialInvalida):
            auth.entrar(login, "Errada-123", "10.0.0.99")
    assert _alertas(engine_web) == [("falhas_login_endereco", None, "10.0.0.99", 3)]


@pytest.mark.requisito("DD-125", "DEC-80", "CT-ACE-08", "RF-1004")
def test_so_o_ti_ve_a_pendencia_e_encerra_o_alerta(
    criar_usuario: CriarUsuario, engine_web: Engine, relogio: RelogioControlado
) -> None:
    ti = _contexto(criar_usuario("ativ_ti", perfil="ti"), Perfil.TI, relogio)
    admin = _contexto(criar_usuario("ativ_adm", perfil="administracao"), Perfil.ADMINISTRACAO, relogio)
    robo = criar_usuario("ativ_robo2")
    atividade = _servico(engine_web, relogio)
    for _ in range(5):
        atividade.observar_requisicao("10.0.0.7", robo, negada=False, automatica=False)

    [alerta] = atividade.abertos(ti)
    assert (alerta.tipo, alerta.usuario_id, alerta.login, alerta.contagem) == (
        TipoAtividade.REQUISICOES_USUARIO, robo, "ativ_robo2", 5)  # fmt: skip
    with pytest.raises(AcessoNegado):
        atividade.abertos(admin)
    executar = montar_executor(engine_web, montar_barramento(relogio))
    fonte = FonteAtividadeIncomum()
    [item] = executar(lambda uow: fonte.listar(uow, ti))
    assert item.descricao == f"Volume anormal de requisições do usuário nº {robo}" and item.paciente_id is None
    assert executar(lambda uow: fonte.listar(uow, admin)) == []

    with pytest.raises(RegraViolada, match=r"atividade\.explicacao_obrigatoria"):
        atividade.encerrar(ti, alerta.id, "  ")
    with pytest.raises(AcessoNegado):
        atividade.encerrar(admin, alerta.id, "teste")
    atividade.encerrar(ti, alerta.id, "Script de teste do TI na estação 3")
    assert atividade.abertos(ti) == []
    assert executar(lambda uow: fonte.contar(uow, ti)) == 0
    with pytest.raises(RegraViolada, match=r"atividade\.ja_encerrado"):
        atividade.encerrar(ti, alerta.id, "de novo")


@pytest.mark.requisito("DD-125")
def test_observar_nunca_derruba_a_requisicao(engine_web: Engine, relogio: RelogioControlado) -> None:
    class ParametrosQuebrados:
        def valor(self, nome: str) -> int:
            raise RuntimeError("banco fora do ar")

    executar = montar_executor(engine_web, montar_barramento(relogio))
    atividade = ServicoAtividade(executar, ServicoAuditoria(), ParametrosQuebrados(), relogio)
    atividade.observar_requisicao("10.0.0.7", None, negada=True, automatica=False)  # não levanta
    atividade.observar_falha_de_login("10.0.0.7")
