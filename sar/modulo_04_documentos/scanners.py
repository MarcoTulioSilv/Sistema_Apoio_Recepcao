"""Scanners da rede (DD-122): busca, apelidos e captura pelo servidor, no lugar do agente da estação (AD-17 revista).

A captura entrega cada página à ingestão já aberta, pelo token dela, exatamente como o agente fazia (§8.5): o resto do
pipeline (quarentena cifrada, worker, conferência) não muda. Uma captura por scanner de cada vez, e uma busca de cada
vez, neste processo; o próprio aparelho recusa o segundo trabalho vindo de outro lugar.
"""

from __future__ import annotations

import io
import logging
import threading
import time
from contextlib import closing, suppress
from dataclasses import replace

from sar.modulo_01_acesso.contrato import AuditService, PermissionGuard
from sar.modulo_04_documentos.contrato import PAPEIS, IngestaoService, ScannerRede
from sar.modulo_04_documentos.rede.busca import BuscaRede
from sar.modulo_04_documentos.rede.comum import Aparelho, FalhaScanner, Papel
from sar.modulo_08_dados.interfaces.documentos import RepositorioDocumentos, ScannerGravado
from sar.nucleo.contexto import Contexto
from sar.nucleo.erros import AcessoNegado, NaoEncontrado, RegraViolada
from sar.nucleo.uow import ExecutorDeOperacao, UnidadeDeTrabalho

log = logging.getLogger(__name__)

GUARDA = PermissionGuard()
ABRIR = "documento.ingestao.abrir"
PROCURAR = "documento.scanner.procurar"
APELIDAR = "documento.scanner.apelidar"
REMOVER = "documento.scanner.remover"
APELIDO_MAXIMO = 40


def _apelido(texto: str) -> str:
    apelido = " ".join(texto.split())
    if not apelido or len(apelido) > APELIDO_MAXIMO:
        raise RegraViolada("scanner.apelido")
    return apelido


def _da_lista(gravado: ScannerGravado, encontrado: bool | None) -> ScannerRede:
    return ScannerRede(gravado.id, gravado.identidade, gravado.apelido, gravado.modelo, encontrado, gravado.visto_em)


def _aparelho(gravado: ScannerGravado) -> Aparelho:
    return Aparelho(gravado.identidade, gravado.protocolo, gravado.endereco, gravado.modelo)


class ServicoScanners:
    def __init__(
        self, executar: ExecutorDeOperacao, auditoria: AuditService, ingestao: IngestaoService, busca: BuscaRede | None
    ) -> None:
        self._executar = executar
        self._auditoria = auditoria
        self._ingestao = ingestao
        self._busca = busca
        self._achados: dict[str, Aparelho] = {}  # a última busca: só o que respondeu pode ganhar apelido
        self._trava_busca = threading.Lock()
        self._trava_capturas = threading.Lock()
        self._capturando: set[int] = set()

    def _rede(self) -> BuscaRede:
        if self._busca is None:
            raise RegraViolada("scanner.rede")  # SAR_SCANNER_REDE não configurada
        return self._busca

    # ---------------------------------------------------------------- lista e busca
    def conhecidos(self, contexto: Contexto) -> list[ScannerRede]:
        if not GUARDA.pode(contexto, REMOVER):  # o TI vê a lista para remover; ela não tem dado de paciente
            GUARDA.exigir(contexto, ABRIR)
        gravados = self._executar(lambda uow: uow.repositorio(RepositorioDocumentos).scanners())
        return [_da_lista(g, None) for g in gravados]

    def _buscar(self) -> list[Aparelho]:
        busca = self._rede()
        with self._trava_busca:
            aparelhos = busca.procurar()
            self._achados = {a.identidade: a for a in aparelhos}
            return aparelhos

    def procurar(self, contexto: Contexto) -> list[ScannerRede]:
        GUARDA.exigir(contexto, PROCURAR)
        achados = {a.identidade: a for a in self._buscar()}

        def operacao(uow: UnidadeDeTrabalho) -> list[ScannerRede]:
            repo = uow.repositorio(RepositorioDocumentos)
            conhecidos = [
                g if g.identidade not in achados else self._atualizar(repo, g, achados[g.identidade], contexto)
                for g in repo.scanners()
            ]
            identidades = {g.identidade for g in conhecidos}
            novos = sorted((a for a in achados.values() if a.identidade not in identidades),
                           key=lambda a: (a.modelo or "", a.host))  # fmt: skip
            return [_da_lista(g, g.identidade in achados) for g in conhecidos] + [
                ScannerRede(None, a.identidade, None, a.modelo, True) for a in novos
            ]

        return self._executar(operacao)

    @staticmethod
    def _atualizar(
        repo: RepositorioDocumentos, gravado: ScannerGravado, aparelho: Aparelho, contexto: Contexto
    ) -> ScannerGravado:
        """Endereço e protocolo de hoje; mudar de IP é normal (DHCP, troca do Wi-Fi para o cabo)."""
        atualizado = replace(gravado, protocolo=aparelho.protocolo, endereco=aparelho.endereco,
                             modelo=aparelho.modelo or gravado.modelo, visto_em=contexto.instante)  # fmt: skip
        repo.salvar_scanner(atualizado)
        return atualizado

    # ---------------------------------------------------------------- apelidos
    def apelidar(self, contexto: Contexto, identidade: str, apelido: str) -> ScannerRede:
        GUARDA.exigir(contexto, APELIDAR)
        if contexto.usuario_id is None:
            raise AcessoNegado()
        autor = contexto.usuario_id
        novo_apelido = _apelido(apelido)
        aparelho = self._achados.get(identidade)

        def operacao(uow: UnidadeDeTrabalho) -> ScannerRede:
            repo = uow.repositorio(RepositorioDocumentos)
            gravado = repo.scanner_da_identidade(identidade)
            outro = repo.scanner_com_apelido(novo_apelido)
            if outro is not None and (gravado is None or outro.id != gravado.id):
                raise RegraViolada("scanner.apelido_repetido")
            if gravado is not None:
                if gravado.apelido != novo_apelido:
                    repo.salvar_scanner(replace(gravado, apelido=novo_apelido))
                    self._auditoria.registrar(uow, contexto, APELIDAR, "scanner", str(gravado.id),
                                              {"apelido": (gravado.apelido, novo_apelido)})  # fmt: skip
                return _da_lista(replace(gravado, apelido=novo_apelido), True if aparelho else None)
            if aparelho is None:
                raise RegraViolada("scanner.nao_encontrado")
            criado = ScannerGravado(0, aparelho.identidade, novo_apelido, aparelho.protocolo, aparelho.endereco,
                                    aparelho.modelo, contexto.instante, autor, contexto.instante)  # fmt: skip
            scanner_id = repo.criar_scanner(criado)
            self._auditoria.registrar(uow, contexto, APELIDAR, "scanner", str(scanner_id),
                                      {"apelido": (None, novo_apelido), "modelo": (None, aparelho.modelo)})  # fmt: skip
            return _da_lista(replace(criado, id=scanner_id), True)

        return self._executar(operacao)

    def remover(self, contexto: Contexto, scanner_id: int) -> None:
        GUARDA.exigir(contexto, REMOVER)

        def operacao(uow: UnidadeDeTrabalho) -> None:
            repo = uow.repositorio(RepositorioDocumentos)
            gravado = repo.scanner(scanner_id)
            if gravado is None:
                raise NaoEncontrado()
            repo.remover_scanner(scanner_id)
            self._auditoria.registrar(uow, contexto, REMOVER, "scanner", str(scanner_id),
                                      {"apelido": (gravado.apelido, None)})  # fmt: skip

        self._executar(operacao)

    # ---------------------------------------------------------------- captura
    def _localizar(self, contexto: Contexto, gravado: ScannerGravado) -> Aparelho:
        """O aparelho no endereço guardado, se ainda é ele; senão, procura de novo pela identidade. Atualiza o
        endereço e a hora em que respondeu."""
        busca = self._rede()
        achado = busca.descrever(gravado.protocolo, gravado.endereco)
        if achado is None or achado.identidade != gravado.identidade:
            achado = next((a for a in self._buscar() if a.identidade == gravado.identidade), None)
        if achado is None:
            raise RegraViolada("scanner.indisponivel")
        self._executar(lambda uow: self._atualizar(uow.repositorio(RepositorioDocumentos), gravado, achado, contexto))
        return achado

    def digitalizar(self, contexto: Contexto, scanner_id: int, papel: str, ingestao_id: str, token: str) -> int:
        GUARDA.exigir(contexto, ABRIR)
        if papel not in PAPEIS:
            raise RegraViolada("scanner.papel")
        fonte: Papel = "vidro" if papel == "vidro" else "alimentador"
        busca = self._rede()
        gravado = self._executar(lambda uow: uow.repositorio(RepositorioDocumentos).scanner(scanner_id))
        if gravado is None:
            raise NaoEncontrado()
        with self._trava_capturas:
            if scanner_id in self._capturando:
                raise RegraViolada("scanner.ocupado")
            self._capturando.add(scanner_id)
        inicio = time.monotonic()
        paginas = 0
        try:
            aparelho = self._localizar(contexto, gravado)
            with closing(busca.digitalizar(aparelho, fonte)) as entregues:  # fecha a conexão se a ingestão recusar
                for pagina in entregues:
                    paginas += 1
                    self._ingestao.receber_pagina(ingestao_id, token, paginas, io.BytesIO(pagina))
            if paginas == 0:
                raise FalhaScanner("sem_papel")
            self._ingestao.concluir(ingestao_id, token, paginas)
        except FalhaScanner as falha:
            self._desistir(contexto, ingestao_id)
            log.warning("documento.scanner.falhou", extra={"resultado": falha.codigo})
            raise RegraViolada(f"scanner.{falha.codigo}") from falha
        except RegraViolada, AcessoNegado:
            self._desistir(contexto, ingestao_id)
            raise
        finally:
            with self._trava_capturas:
                self._capturando.discard(scanner_id)
        log.info(
            "documento.scanner.digitalizou",
            extra={"resultado": aparelho.protocolo, "duracao_ms": (time.monotonic() - inicio) * 1000},
        )
        return paginas

    def _desistir(self, contexto: Contexto, ingestao_id: str) -> None:
        """A ingestão é cancelada, e as páginas recebidas saem da quarentena: a tela abre outra a cada tentativa, e
        nenhuma fica pendurada até expirar."""
        with suppress(RegraViolada, NaoEncontrado):  # já saiu de "aberta": nada a desfazer
            self._ingestao.cancelar(contexto, ingestao_id)
