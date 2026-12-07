"""Atividade incomum (DD-125, DEC-80): contagem em memória numa janela de 5 minutos e alerta para o TI.

Três contagens, com o limite em parâmetro do TI:
- requisições de um usuário, sem as automáticas da tela (robô ou script numa sessão);
- acessos negados ou páginas inexistentes (403 e 404) de um endereço (alguém varrendo o sistema);
- falhas de entrada de um endereço, somando todos os logins (senha tentada em várias contas; o bloqueio da §5.2 é
  por conta).

Passou do limite: uma linha no log técnico (`acesso.atividade_incomum`, com o tipo) e um alerta guardado, uma vez por
chave a cada janela. Só alerta; nada é bloqueado. A contagem é do processo web e recomeça quando ele reinicia.
Observar nunca derruba a requisição: o erro vai para o log e a resposta segue.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import datetime, timedelta

from sar.modulo_01_acesso.contrato import AlertaAtividade, AuditService, PermissionGuard, TipoAtividade
from sar.modulo_08_dados.interfaces.trilha import RepositorioTrilha
from sar.modulo_08_dados.interfaces.usuarios import RepositorioUsuario
from sar.nucleo.contexto import Contexto
from sar.nucleo.erros import AcessoNegado, NaoEncontrado, RegraViolada
from sar.nucleo.logs import campos_do_erro
from sar.nucleo.parametros import LeitorParametros
from sar.nucleo.portas import Relogio
from sar.nucleo.uow import ExecutorDeOperacao, UnidadeDeTrabalho

log = logging.getLogger(__name__)
GUARDA = PermissionGuard()

JANELA = timedelta(minutes=5)
RELEITURA_DOS_LIMITES = timedelta(minutes=1)  # os parâmetros são lidos do banco no máximo uma vez por minuto
MAXIMO_DE_CHAVES = 10_000  # teto de memória: acima dele, a chave mais antiga sai
PARAMETRO = {
    TipoAtividade.REQUISICOES_USUARIO: "alerta_requisicoes_usuario",
    TipoAtividade.NEGADOS_ENDERECO: "alerta_negados_endereco",
    TipoAtividade.FALHAS_LOGIN_ENDERECO: "alerta_falhas_login_endereco",
}


class ContadorJanela:
    """Quantos eventos cada chave teve na janela que termina agora, e se ela já foi alertada nesta janela."""

    def __init__(self, janela: timedelta = JANELA, maximo: int = MAXIMO_DE_CHAVES) -> None:
        self._janela = janela
        self._maximo = maximo
        self._eventos: dict[str, deque[datetime]] = {}
        self._alertado: dict[str, datetime] = {}

    def contar(self, chave: str, agora: datetime) -> int:
        fila = self._eventos.pop(chave, None) or deque()
        self._eventos[chave] = fila  # reinsere no fim: a ordem do dicionário é a do uso mais recente
        fila.append(agora)
        while fila and agora - fila[0] >= self._janela:
            fila.popleft()
        if len(self._eventos) > self._maximo:
            antiga = next(iter(self._eventos))
            del self._eventos[antiga]
            self._alertado.pop(antiga, None)
        return len(fila)

    def primeiro_alerta(self, chave: str, agora: datetime) -> bool:
        """Verdadeiro uma vez por janela: a chave que continua acima do limite não gera um alerta a cada evento."""
        ultimo = self._alertado.get(chave)
        if ultimo is not None and agora - ultimo < self._janela:
            return False
        self._alertado[chave] = agora
        return True


class ServicoAtividade:
    def __init__(
        self, executar: ExecutorDeOperacao, auditoria: AuditService, parametros: LeitorParametros, relogio: Relogio
    ) -> None:
        self._executar = executar
        self._auditoria = auditoria
        self._parametros = parametros
        self._relogio = relogio
        self._trava = threading.Lock()
        self._contadores = {tipo: ContadorJanela() for tipo in TipoAtividade}
        self._limites: dict[TipoAtividade, int] = {}
        self._limites_lidos_em: datetime | None = None

    # ---------------------------------------------------------------- observação
    def observar_requisicao(self, origem: str, usuario_id: int | None, negada: bool, automatica: bool) -> None:
        try:
            if usuario_id is not None and not automatica:
                self._contar(TipoAtividade.REQUISICOES_USUARIO, f"usuario:{usuario_id}", usuario_id, None)
            if negada:
                self._contar(TipoAtividade.NEGADOS_ENDERECO, origem, None, origem)
        except Exception as erro:  # a observação nunca derruba a resposta (DD-125)
            log.warning("acesso.atividade_falhou", extra=campos_do_erro(erro))

    def observar_falha_de_login(self, origem: str) -> None:
        try:
            self._contar(TipoAtividade.FALHAS_LOGIN_ENDERECO, origem, None, origem)
        except Exception as erro:
            log.warning("acesso.atividade_falhou", extra=campos_do_erro(erro))

    def _limite(self, tipo: TipoAtividade, agora: datetime) -> int:
        if self._limites_lidos_em is None or agora - self._limites_lidos_em >= RELEITURA_DOS_LIMITES:
            lidos = {t: self._parametros.valor(nome) for t, nome in PARAMETRO.items()}
            self._limites = {t: v for t, v in lidos.items() if isinstance(v, int) and not isinstance(v, bool)}
            self._limites_lidos_em = agora
        return self._limites[tipo]

    def _contar(self, tipo: TipoAtividade, chave: str, usuario_id: int | None, origem: str | None) -> None:
        agora = self._relogio.agora()
        with self._trava:
            contagem = self._contadores[tipo].contar(chave, agora)
            limite = self._limite(tipo, agora)
            alertar = contagem >= limite and self._contadores[tipo].primeiro_alerta(chave, agora)
        if alertar:
            self._abrir(tipo, agora, usuario_id, origem, contagem)

    def _abrir(
        self, tipo: TipoAtividade, agora: datetime, usuario_id: int | None, origem: str | None, contagem: int
    ) -> None:
        log.warning("acesso.atividade_incomum", extra={"resultado": tipo.value})  # DD-81: sem endereço no log

        def operacao(uow: UnidadeDeTrabalho) -> None:
            alerta_id = uow.repositorio(RepositorioTrilha).abrir_alerta(tipo.value, agora, usuario_id, origem, contagem)
            contexto = Contexto.sistema(origem or "web", agora)
            self._auditoria.registrar(uow, contexto, "acesso.atividade.registrar", "alerta_atividade", str(alerta_id),
                                      {"tipo": (None, tipo.value), "contagem": (None, contagem)})  # fmt: skip

        self._executar(operacao)

    # ---------------------------------------------------------------- para o TI
    def abertos(self, contexto: Contexto) -> list[AlertaAtividade]:
        GUARDA.exigir(contexto, "acesso.atividade.ver")

        def operacao(uow: UnidadeDeTrabalho) -> list[AlertaAtividade]:
            alertas = uow.repositorio(RepositorioTrilha).alertas_abertos()
            usuarios = uow.repositorio(RepositorioUsuario)
            logins: dict[int, str | None] = {}
            for alerta in alertas:
                if alerta.usuario_id is not None and alerta.usuario_id not in logins:
                    dados = usuarios.por_id(alerta.usuario_id)
                    logins[alerta.usuario_id] = dados.login if dados else None
            self._auditoria.registrar(uow, contexto, "acesso.atividade.ver", "alerta_atividade", None)
            return [
                AlertaAtividade(a.id, TipoAtividade(a.tipo), a.detectado_em, a.usuario_id,
                                logins.get(a.usuario_id) if a.usuario_id is not None else None, a.origem, a.contagem)
                for a in alertas
            ]  # fmt: skip

        return self._executar(operacao)

    def encerrar(self, contexto: Contexto, alerta_id: int, explicacao: str) -> None:
        GUARDA.exigir(contexto, "acesso.atividade.encerrar")
        texto = explicacao.strip()
        if not texto:
            raise RegraViolada("atividade.explicacao_obrigatoria")
        usuario_id = contexto.usuario_id
        if usuario_id is None:
            raise AcessoNegado()

        def operacao(uow: UnidadeDeTrabalho) -> None:
            trilha = uow.repositorio(RepositorioTrilha)
            alerta = trilha.alerta(alerta_id)
            if alerta is None:
                raise NaoEncontrado()
            if alerta.encerrado_em is not None:
                raise RegraViolada("atividade.ja_encerrado")
            trilha.encerrar_alerta(alerta_id, usuario_id, contexto.instante, texto)
            alteracoes = {"encerrado_em": (None, contexto.instante), "explicacao": (None, texto)}
            self._auditoria.registrar(
                uow, contexto, "acesso.atividade.encerrar", "alerta_atividade", str(alerta_id), alteracoes
            )

        self._executar(operacao)
