"""Eliminação do cadastro ao fim da guarda com o banco (DDS §6.10): CT-CAD-08, RF-112, DD-120, DEC-77.

A administração aprova pela web (sar_web); o job elimina pelo usuário do worker (sar_worker), com os privilégios da
migração 0010. O "hoje" dos testes é junho de 2047: vinte anos depois de saídas de 2026 e antes de uma de 2027.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from sar.composicao import montar_barramento, montar_executor
from sar.modulo_01_acesso.servicos import ServicoAuditoria
from sar.modulo_02_cadastro.contrato import TipoTelefone
from sar.modulo_02_cadastro.eliminacao import FonteCadastroFimGuarda, ServicoEliminacao
from sar.modulo_02_cadastro.servicos import NOME_ELIMINADO
from sar.modulo_04_documentos.executores import DocumentosDoCadastroSQL, ParticipanteAnulacaoDocumentos
from sar.modulo_08_dados.relogio import RelogioSistema
from sar.nucleo.contexto import Contexto, Perfil
from sar.nucleo.erros import AcessoNegado, NaoEncontrado, RegraViolada
from testes.apoio import corpus
from testes.apoio.cadastro import AGORA, INICIO, Cadastro, dados_completos, pessoa
from testes.apoio.cadastro import montar as montar_cadastro
from testes.apoio.documentos import Documentos
from testes.apoio.documentos import montar as montar_documentos
from testes.apoio.fabrica import Fabrica
from testes.apoio.relogio_controlado import RelogioControlado

pytestmark = pytest.mark.integracao

HOJE = datetime(2047, 6, 1, 13, 0, tzinfo=UTC)  # 10h em Jataí


def contexto(ids: dict[str, int], chave: str, perfil: Perfil, instante: datetime = HOJE) -> Contexto:
    return Contexto(ids.get(chave), perfil, None, "10.0.0.7", instante, "c" * 32)


def sistema(instante: datetime = HOJE) -> Contexto:
    return Contexto(None, Perfil.SISTEMA, None, "eliminacao_cadastros", instante, "d" * 32)


@dataclass
class Ambiente:
    cadastro: Cadastro
    docs: Documentos
    web: ServicoEliminacao  # a aprovação, pelo sar_web
    worker: ServicoEliminacao  # o job, pelo sar_worker
    fonte: FonteCadastroFimGuarda


def _eliminacao(engine: Engine, docs: Documentos) -> tuple[ServicoEliminacao, DocumentosDoCadastroSQL]:
    auditoria = ServicoAuditoria()
    documentos = DocumentosDoCadastroSQL(ParticipanteAnulacaoDocumentos(auditoria, docs.cofre, docs.quarentena))
    executar = montar_executor(engine, montar_barramento(RelogioSistema()))
    return ServicoEliminacao(executar, auditoria, documentos), documentos


@pytest.fixture
def amb(
    cadastro_zerado: dict[str, int], engine_web: Engine, engine_worker: Engine, tmp_path: Path
) -> Iterator[Ambiente]:
    docs = montar_documentos(engine_web, engine_worker, tmp_path, RelogioControlado(AGORA))
    web, documentos = _eliminacao(engine_web, docs)
    worker, _ = _eliminacao(engine_worker, docs)
    yield Ambiente(montar_cadastro(engine_web), docs, web, worker, FonteCadastroFimGuarda(documentos))


def _paciente(amb: Ambiente, ids: dict[str, int], fabrica: Fabrica) -> int:
    return amb.cadastro.pacientes.criar(pessoa(ids), dados_completos(fabrica), INICIO)


def _encerrar(engine: Engine, paciente_id: int, dia: date) -> None:
    """O evento de saída gravado direto: a data é o que importa para o prazo, e a regra do evento tem testes seus."""
    with engine.begin() as c:
        sql = ("UPDATE periodo_tratamento SET evento_tipo = 'alta', evento_data = :d, evento_registrado_em = NOW(6)"
               " WHERE paciente_id = :p AND evento_tipo IS NULL")  # fmt: skip
        c.execute(text(sql), {"d": dia, "p": paciente_id})


def _linha(engine: Engine, sql: str, **parametros: object) -> tuple[object, ...]:
    with engine.connect() as c:
        linha = c.execute(text(sql), parametros).one()
    return tuple(linha)


def _operacoes(engine: Engine, paciente_id: int) -> list[tuple[str, int | None]]:
    sql = ("SELECT operacao, autorizador_id FROM auditoria WHERE entidade = 'paciente' AND entidade_id = :p"
           " AND operacao LIKE 'cadastro.paciente.%elimina%' ORDER BY id")  # fmt: skip
    with engine.connect() as c:
        return [(str(o), a) for o, a in c.execute(text(sql), {"p": str(paciente_id)})]


@pytest.mark.requisito("CT-CAD-08", "RF-112", "DD-120", "DEC-77", "DD-01")
def test_vencido_vira_pendencia_e_so_sai_depois_da_aprovacao_na_execucao_seguinte(
    amb: Ambiente, cadastro_zerado: dict[str, int], engine_migracao: Engine, fabrica: Fabrica, sem_tesseract: None
) -> None:
    ids = cadastro_zerado
    vencido, recente, em_tratamento = (_paciente(amb, ids, fabrica) for _ in range(3))
    contato = amb.cadastro.contatos.incluir_contato(pessoa(ids), vencido, "Maria Fictícia", "Cônjuge")
    amb.cadastro.contatos.incluir_telefone(pessoa(ids), vencido, "64", "999990000", TipoTelefone.CELULAR, contato)
    documento = amb.docs.incorporado(pessoa(ids), vencido, "cartao_sus", [corpus.png()])
    _encerrar(engine_migracao, vencido, date(2026, 10, 20))
    _encerrar(engine_migracao, recente, date(2027, 7, 1))  # vence só em 2047-07-01
    admin = contexto(ids, "admin", Perfil.ADMINISTRACAO)

    [item] = amb.web.vencidos(admin)
    assert (item.paciente_id, item.ultimo_registro, item.prazo, item.aprovada_em) == (
        vencido,
        date(2026, 10, 20),
        date(2046, 10, 20),
        None,
    )
    pendencias = amb.docs.executar(lambda uow: amb.fonte.listar(uow, admin))
    assert [(p.paciente_id, p.destino) for p in pendencias] == [(vencido, "/pacientes/fim-da-guarda")]
    assert "vencida em 20/10/2046" in pendencias[0].descricao
    recepcao = contexto(ids, "recepcao", Perfil.RECEPCAO)
    assert amb.docs.executar(lambda uow: amb.fonte.listar(uow, recepcao)) == []  # só a administração vê

    assert amb.worker.executar_aprovados(sistema()) == 0  # sem aprovação, nada sai
    assert _linha(engine_migracao, "SELECT nome IS NOT NULL FROM paciente WHERE id = :p", p=vencido) == (1,)

    with pytest.raises(RegraViolada) as erro:
        amb.web.aprovar(admin, [vencido, recente])
    assert erro.value.codigo == "eliminacao.nao_vencido"  # tudo ou nada
    assert amb.web.aprovar(admin, [vencido]) == 1
    assert amb.web.aprovar(admin, [vencido]) == 0  # já aprovado
    assert amb.docs.executar(lambda uow: amb.fonte.listar(uow, admin)) == []
    [aprovado] = amb.web.vencidos(admin)
    assert aprovado.aprovada_por == ids["admin"]

    assert amb.worker.executar_aprovados(sistema()) == 1
    assert amb.worker.executar_aprovados(sistema()) == 0  # idempotente
    assert _linha(engine_migracao, "SELECT prontuario, nome, cpf, cns, nome_mae, data_nascimento, municipio_id,"
                  " eliminado_em IS NOT NULL, anulado_em FROM paciente WHERE id = :p", p=vencido) == (
        None, None, None, None, None, None, None, 1, None
    )  # fmt: skip
    assert _linha(engine_migracao, "SELECT COUNT(*) FROM contato WHERE paciente_id = :p", p=vencido) == (0,)
    assert _linha(engine_migracao, "SELECT COUNT(*) FROM telefone WHERE contato_id = :c", c=contato) == (0,)
    assert _linha(engine_migracao, "SELECT descartado_em IS NOT NULL, chave_cifrada FROM documento WHERE id = :d",
                  d=bytes.fromhex(documento)) == (1, None)  # fmt: skip
    assert _linha(engine_migracao, "SELECT COUNT(*) FROM periodo_tratamento WHERE paciente_id = :p", p=vencido) == (1,)
    assert _operacoes(engine_migracao, vencido) == [
        ("cadastro.paciente.aprovar_eliminacao", None),
        ("cadastro.paciente.eliminar_fim_guarda", ids["admin"]),  # quem aprovou é o autorizador
    ]
    assert amb.web.vencidos(admin) == []

    # Para os outros módulos o cadastro continua existindo, sem dado pessoal; para a busca e a ficha, não existe.
    leitura = amb.cadastro.leitura
    identificacao = amb.cadastro.executar(lambda uow: leitura.identificacao(uow, vencido))
    assert identificacao is not None and (identificacao.nome, identificacao.data_nascimento) == (NOME_ELIMINADO, None)
    with pytest.raises(NaoEncontrado):
        amb.cadastro.pacientes.ver_ficha(pessoa(ids), vencido)
    encontrados = {i.paciente_id for i in amb.cadastro.pacientes.listar(pessoa(ids)).itens}  # sem termo: todos
    assert encontrados == {recente, em_tratamento}


@pytest.mark.requisito("CT-CAD-08", "DD-120")
def test_aprovacao_desfeita_se_o_paciente_voltou_antes_da_execucao(
    amb: Ambiente, cadastro_zerado: dict[str, int], engine_migracao: Engine, fabrica: Fabrica
) -> None:
    ids = cadastro_zerado
    paciente = _paciente(amb, ids, fabrica)
    _encerrar(engine_migracao, paciente, date(2026, 10, 20))
    assert amb.web.aprovar(contexto(ids, "admin", Perfil.ADMINISTRACAO), [paciente]) == 1
    with engine_migracao.begin() as c:  # o retorno (RF-605): período novo
        c.execute(text("INSERT INTO periodo_tratamento (paciente_id, inicio) VALUES (:p, :i)"),
                  {"p": paciente, "i": date(2047, 5, 2)})  # fmt: skip
    assert amb.worker.executar_aprovados(sistema()) == 0
    intacto = _linha(engine_migracao, "SELECT nome IS NOT NULL, eliminado_em FROM paciente WHERE id = :p", p=paciente)
    assert intacto == (1, None)
    aprovacoes = _linha(engine_migracao, "SELECT COUNT(*) FROM eliminacao_cadastro WHERE paciente_id = :p", p=paciente)
    assert aprovacoes == (0,)
    assert [o for o, _ in _operacoes(engine_migracao, paciente)][-1] == "cadastro.paciente.eliminacao_desfeita"


@pytest.mark.requisito("DD-120", "RF-1004", "CT-ACE-01")
@pytest.mark.parametrize("perfil", [Perfil.RECEPCAO, Perfil.VISUALIZADOR, Perfil.TI, Perfil.ENFERMAGEM])
def test_so_a_administracao_ve_e_aprova_e_so_o_sistema_executa(
    amb: Ambiente, cadastro_zerado: dict[str, int], perfil: Perfil
) -> None:
    ids = cadastro_zerado
    outro = contexto(ids, "recepcao", perfil)
    with pytest.raises(AcessoNegado):
        amb.web.vencidos(outro)
    with pytest.raises(AcessoNegado):
        amb.web.aprovar(outro, [1])
    with pytest.raises(AcessoNegado):
        amb.worker.executar_aprovados(contexto(ids, "admin", Perfil.ADMINISTRACAO))
