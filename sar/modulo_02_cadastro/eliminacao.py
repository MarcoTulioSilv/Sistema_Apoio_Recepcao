"""Eliminação do cadastro ao fim da guarda (DD-120, ERS §3.4.4, RF-112).

Cadastro, frequência e sessões acompanham o prontuário: vinte anos a contar do último registro, que é o evento de
saída mais recente ou o último documento incorporado (DD-01). Com período aberto, não há prazo. Vencido o prazo:

1. a pendência 21 aparece para a administração, calculada como as outras (DD-56), sem nada gravado;
2. a administração aprova na tela dos cadastros ao fim da guarda (a aprovação fica em `eliminacao_cadastro`);
3. a execução seguinte do job confere de novo, sob a trava do agregado, e elimina: descarta os documentos que
   restarem (DD-04, pelo MOD-04) e apaga os dados pessoais, contatos e telefones. O cadastro fica só com o id e as
   datas, e períodos, eventos, presenças e alocações continuam ligados a ele, para as contagens antigas não mudarem.
   Se o paciente voltou ao tratamento depois da aprovação, ela é desfeita.

Nenhum processo fica esperando a aprovação: cada execução do job lê o que já foi aprovado.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from functools import partial

from sar.modulo_01_acesso.contrato import AuditService, NomesUsuarios, PermissionGuard
from sar.modulo_02_cadastro.contrato import APROVAR_ELIMINACAO, ELIMINAR_FIM_GUARDA, CadastroFimGuarda, TipoEvento
from sar.modulo_02_cadastro.regras import prazo_da_guarda
from sar.modulo_08_dados.interfaces.pacientes import RepositorioPaciente
from sar.modulo_08_dados.relogio import FUSO_CLINICA
from sar.nucleo.contexto import Contexto, Perfil
from sar.nucleo.erros import RegraViolada
from sar.nucleo.portas import DocumentosDoCadastro, ItemPendencia, Prioridade
from sar.nucleo.uow import ExecutorDeOperacao, UnidadeDeTrabalho

GUARDA = PermissionGuard()
LISTAR = "cadastro.paciente.listar_fim_guarda"  # só na trilha, com a quantidade (DEC-55)
DESFAZER = "cadastro.paciente.eliminacao_desfeita"  # só na trilha: o paciente voltou antes da execução
DESTINO = "/pacientes/fim-da-guarda"


def _data_local(instante: datetime) -> date:
    return instante.astimezone(FUSO_CLINICA).date()


def prazos_vencidos(
    uow: UnidadeDeTrabalho, documentos: DocumentosDoCadastro, hoje: date
) -> dict[int, tuple[date, date]]:
    """Paciente → (último registro, prazo), dos que têm a guarda vencida até hoje, numa consulta por tabela (§11.3)."""
    encerrados = uow.repositorio(RepositorioPaciente).encerrados()
    ultimos = documentos.ultimo_documento_em(uow, sorted(encerrados))
    vencidos = {}
    for paciente_id, ultimo_evento in encerrados.items():
        documento = ultimos.get(paciente_id)
        ultimo_documento = _data_local(documento) if documento is not None else None
        prazo = prazo_da_guarda(ultimo_evento, ultimo_documento)
        if prazo <= hoje:
            vencidos[paciente_id] = (max(ultimo_evento, ultimo_documento or ultimo_evento), prazo)
    return vencidos


class ServicoEliminacao:
    """Implementa o EliminacaoService do contrato."""

    def __init__(
        self,
        executar: ExecutorDeOperacao,
        auditoria: AuditService,
        documentos: DocumentosDoCadastro,
        nomes: NomesUsuarios | None = None,  # só a tela precisa; o job não mostra nada
    ) -> None:
        self._executar = executar
        self._auditoria = auditoria
        self._documentos = documentos
        self._nomes = nomes

    def vencidos(self, contexto: Contexto) -> list[CadastroFimGuarda]:
        GUARDA.exigir(contexto, APROVAR_ELIMINACAO)

        def operacao(uow: UnidadeDeTrabalho) -> list[CadastroFimGuarda]:
            repositorio = uow.repositorio(RepositorioPaciente)
            vencidos = prazos_vencidos(uow, self._documentos, _data_local(contexto.instante))
            aprovacoes = repositorio.aprovacoes_eliminacao()
            nomes = self._nomes.nomes(uow, sorted({p for _, p in aprovacoes.values()})) if self._nomes else {}
            # o evento mais recente de cada um: a origem do marco, se não foi um documento
            eventos: dict[int, tuple[date, TipoEvento]] = {}
            for periodo in repositorio.periodos_de(sorted(vencidos)):
                if periodo.evento_data is not None and periodo.evento_tipo is not None:
                    atual = eventos.get(periodo.paciente_id)
                    if atual is None or periodo.evento_data >= atual[0]:
                        eventos[periodo.paciente_id] = (periodo.evento_data, TipoEvento(periodo.evento_tipo))
            itens = []
            for paciente in repositorio.vivos(sorted(vencidos)):
                ultimo, prazo = vencidos[paciente.id]
                evento = eventos.get(paciente.id)
                origem = evento[1] if evento is not None and evento[0] == ultimo else None
                aprovada_em, aprovada_por = aprovacoes.get(paciente.id, (None, None))
                campos = paciente.campos
                itens.append(CadastroFimGuarda(
                    paciente.id, campos.nome or "", campos.prontuario or "", ultimo, origem, prazo, aprovada_em,
                    aprovada_por, nomes.get(aprovada_por) if aprovada_por is not None else None,
                ))  # fmt: skip
            self._auditoria.registrar(uow, contexto, LISTAR, "paciente", None, {"quantidade": (None, len(itens))})
            return sorted(itens, key=lambda i: (i.prazo, i.nome, i.paciente_id))

        return self._executar(operacao)

    def aprovar(self, contexto: Contexto, paciente_ids: Sequence[int]) -> int:
        GUARDA.exigir(contexto, APROVAR_ELIMINACAO)
        aprovador = contexto.usuario_id
        if aprovador is None:  # a matriz já recusa o contexto de sistema; isto só estreita o tipo
            raise RegraViolada("eliminacao.sem_usuario")

        def operacao(uow: UnidadeDeTrabalho) -> int:
            repositorio = uow.repositorio(RepositorioPaciente)
            vencidos = prazos_vencidos(uow, self._documentos, _data_local(contexto.instante))
            aprovadas = repositorio.aprovacoes_eliminacao()
            novos = [pid for pid in dict.fromkeys(paciente_ids) if pid not in aprovadas]
            if any(pid not in vencidos for pid in novos):
                raise RegraViolada("eliminacao.nao_vencido")
            for paciente_id in novos:
                repositorio.aprovar_eliminacao(paciente_id, aprovador, contexto.instante)
                self._auditoria.registrar(uow, contexto, APROVAR_ELIMINACAO, "paciente", str(paciente_id),
                                          {"eliminacao_aprovada": (False, True)})  # fmt: skip
            return len(novos)

        return self._executar(operacao)

    def executar_aprovados(self, contexto: Contexto) -> int:
        GUARDA.exigir(contexto, ELIMINAR_FIM_GUARDA)
        aprovacoes = self._executar(lambda uow: uow.repositorio(RepositorioPaciente).aprovacoes_eliminacao())
        eliminados = 0
        for paciente_id, (_, aprovada_por) in sorted(aprovacoes.items()):  # uma transação por cadastro
            eliminados += self._executar(partial(self._eliminar, contexto=contexto, paciente_id=paciente_id,
                                                 aprovada_por=aprovada_por))  # fmt: skip
        return eliminados

    def _eliminar(self, uow: UnidadeDeTrabalho, contexto: Contexto, paciente_id: int, aprovada_por: int) -> int:
        repositorio = uow.repositorio(RepositorioPaciente)
        paciente = repositorio.por_id(paciente_id, travar=True)  # a trava do agregado: ninguém abre período agora
        if paciente is None or paciente.fora_de_uso:
            return 0
        if paciente_id not in prazos_vencidos(uow, self._documentos, _data_local(contexto.instante)):
            repositorio.desfazer_aprovacao_eliminacao(paciente_id)  # voltou ao tratamento, ou um documento novo
            self._auditoria.registrar(uow, contexto, DESFAZER, "paciente", str(paciente_id),
                                      {"eliminacao_aprovada": (True, False)})  # fmt: skip
            return 0
        self._documentos.descartar_todos(uow, contexto, paciente_id, aprovada_por)
        repositorio.eliminar(paciente_id, contexto.instante)
        # Sem os valores apagados: eles estão nos registros de criação e edição, que o expurgo já levou (5 anos).
        self._auditoria.registrar(uow, contexto, ELIMINAR_FIM_GUARDA, "paciente", str(paciente_id),
                                  {"eliminado": (False, True), "dados_pessoais": (True, False)},
                                  autorizador_id=aprovada_por)  # fmt: skip
        return 1


class FonteCadastroFimGuarda:
    """Linha 21 da §11.1: guarda vencida e eliminação ainda não aprovada. Só a administração vê; aprovado, o item
    sai, e o job elimina na execução seguinte."""

    codigo = "cadastro_fim_guarda"
    prioridade = Prioridade.NORMAL

    def __init__(self, documentos: DocumentosDoCadastro) -> None:
        self._documentos = documentos

    def contar(self, uow: UnidadeDeTrabalho, contexto: Contexto) -> int:
        return len(self.listar(uow, contexto))

    def listar(self, uow: UnidadeDeTrabalho, contexto: Contexto) -> list[ItemPendencia]:
        return self._itens(uow, contexto, None)

    def listar_por_pacientes(
        self, uow: UnidadeDeTrabalho, contexto: Contexto, paciente_ids: Sequence[int]
    ) -> list[ItemPendencia]:
        return self._itens(uow, contexto, set(paciente_ids)) if paciente_ids else []

    def _itens(self, uow: UnidadeDeTrabalho, contexto: Contexto, alvo: set[int] | None) -> list[ItemPendencia]:
        if contexto.perfil is not Perfil.ADMINISTRACAO:
            return []
        aprovadas = uow.repositorio(RepositorioPaciente).aprovacoes_eliminacao()
        itens = []
        for paciente_id, (_, prazo) in prazos_vencidos(uow, self._documentos, _data_local(contexto.instante)).items():
            if paciente_id in aprovadas or (alvo is not None and paciente_id not in alvo):
                continue
            desde = datetime.combine(prazo, datetime.min.time(), FUSO_CLINICA)
            descricao = f"Guarda legal de 20 anos vencida em {prazo:%d/%m/%Y}: aprove a eliminação dos dados pessoais"
            itens.append(ItemPendencia(self.codigo, self.prioridade, desde, descricao, DESTINO, paciente_id))
        return itens
