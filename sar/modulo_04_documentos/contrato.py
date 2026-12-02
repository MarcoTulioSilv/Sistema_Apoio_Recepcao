"""Contrato público do MOD-04 Documentos (DDS §8.8). Fora do módulo, importe só daqui."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import IO, Protocol

from sar.nucleo.contexto import Contexto
from sar.nucleo.uow import UnidadeDeTrabalho


class EstadoIngestao(str, Enum):  # §8.4
    ABERTA = "aberta"
    RECEBIDA = "recebida"
    EM_PROCESSAMENTO = "em_processamento"
    AGUARDANDO_CONFERENCIA = "aguardando_conferencia"
    INCORPORADA = "incorporada"
    REJEITADA = "rejeitada"
    EXPIRADA = "expirada"
    CANCELADA = "cancelada"


FINAIS = frozenset({EstadoIngestao.INCORPORADA, EstadoIngestao.REJEITADA, EstadoIngestao.EXPIRADA,
                    EstadoIngestao.CANCELADA})  # fmt: skip

# Motivos da recepcionista na conferência (§8.3, etapa 7).
MOTIVOS_REJEICAO = ("ilegivel", "paciente_errado", "tipo_errado")


@dataclass(frozen=True, slots=True)
class TipoDocumento:
    codigo: str
    nome: str
    origem: str  # "scanner" ou "webcam"
    familia: str  # "cadastro" ou "prontuario"


@dataclass(frozen=True, slots=True)
class IngestaoAberta:
    id: str  # 32 hexadecimais
    token: str  # de uso único (DD-05); só existe nesta resposta, o banco guarda o hash


@dataclass(frozen=True, slots=True)
class CampoCandidato:
    nome: str  # campo do cadastro: cep, cns, cpf, carteirinha, data_nascimento
    valor: str
    confianca: str  # "alta" ou "baixa": a tela destaca a baixa (RF-704)


@dataclass(frozen=True, slots=True)
class SituacaoIngestao:
    id: str
    paciente_id: int
    tipo: str
    origem: str
    estado: EstadoIngestao
    motivo: str | None  # código da rejeição (SEG-12)
    paginas: int | None
    atualizada_em: datetime
    nova_versao: bool = False


@dataclass(frozen=True, slots=True)
class Conferencia:
    """O que a tela de conferência mostra além da imagem: os candidatos, só enquanto a ingestão espera (P-18)."""

    situacao: SituacaoIngestao
    campos: tuple[CampoCandidato, ...]
    vinculo: str | None


class IngestaoService(Protocol):
    def tipos(self, contexto: Contexto) -> list[TipoDocumento]:
        """O catálogo fixo (DEC-41, §8.2), em ordem de nome, para a tela escolher."""
        ...

    def abrir(
        self,
        contexto: Contexto,
        paciente_id: int,
        tipo: str,
        origem: str,
        vinculo: str | None = None,
        substitui_id: str | None = None,
        motivo: str | None = None,
    ) -> IngestaoAberta:
        """Etapa 1 (§8.3). `AcessoNegado`; `RegraViolada` com tipo inexistente, origem incompatível, paciente anulado
        ou versão substituída que não é a vigente do mesmo paciente e tipo. Nova versão exige motivo (RF-708)."""
        ...

    def receber_pagina(self, ingestao_id: str, token: str, numero: int, fluxo: IO[bytes]) -> None:
        """Etapa 2, uma página por chamada (§8.5). `AcessoNegado` com token inválido, vencido ou já usado;
        `RegraViolada("arquivo.tamanho")` ou `RegraViolada("pagina.numero")`."""
        ...

    def concluir(self, ingestao_id: str, token: str, paginas: int) -> None:
        """Fim do envio: a ingestão vai à fila e o token deixa de valer. `RegraViolada("paginas.faltando")`."""
        ...

    def cancelar(self, contexto: Contexto, ingestao_id: str) -> None:
        """Só a aberta; o que chegou à quarentena é apagado."""
        ...

    def situacao(self, contexto: Contexto, ingestao_id: str) -> SituacaoIngestao:
        """Para a tela acompanhar a ingestão (sem os candidatos). `NaoEncontrado`."""
        ...

    def conferir(self, contexto: Contexto, ingestao_id: str) -> Conferencia:
        """Abre a conferência (auditada). `RegraViolada("ingestao.estado")` fora de "aguardando conferência"."""
        ...

    def pagina_em_conferencia(self, contexto: Contexto, ingestao_id: str, numero: int) -> PaginaDocumento:
        """Uma página do documento reconstruído, da quarentena, como imagem. `IntegridadeViolada`, `NaoEncontrado`."""
        ...

    def a_conferir(self, contexto: Contexto) -> list[SituacaoIngestao]:
        """A fila da conferência: as que esperam, das mais antigas às mais novas."""
        ...

    def incorporar(self, contexto: Contexto, ingestao_id: str) -> str:
        """Etapa 8: guarda no cofre e devolve o id do documento. Os campos confirmados vão ao MOD-02 pela tela, pelo
        contrato de atualização do cadastro (DD-40). `RegraViolada("ingestao.estado")`;
        `RegraViolada("documento.repetido")` se o mesmo conteúdo já foi incorporado."""
        ...

    def rejeitar(self, contexto: Contexto, ingestao_id: str, motivo: str) -> None:
        """`RegraViolada("ingestao.motivo")` fora de MOTIVOS_REJEICAO; `RegraViolada("ingestao.estado")`."""
        ...


# ------------------------------------------------------------------ digitalização pela rede (§8.5, DD-122)
PAPEIS = ("vidro", "alimentador")


@dataclass(frozen=True, slots=True)
class ScannerRede:
    """Um scanner na tela de digitalizar. Sem `id` nem apelido: achado na busca, ainda não escolhido."""

    id: int | None
    identidade: str  # urn:uuid, número de série ou endereço do aparelho; é o que a tela devolve ao apelidar
    apelido: str | None
    modelo: str | None
    encontrado: bool | None  # respondeu na busca; None quando a lista veio sem procurar
    visto_em: datetime | None = None  # a última vez que respondeu (busca ou captura); None no achado ainda sem apelido


class ScannerService(Protocol):
    """Busca, apelidos e captura pelo servidor (DD-122). A captura alimenta a mesma ingestão do §8.3: abre-se a
    ingestão antes, e as páginas entram pelo token dela."""

    def conhecidos(self, contexto: Contexto) -> list[ScannerRede]:
        """Os apelidados, em ordem de apelido, sem procurar na rede. `AcessoNegado`."""
        ...

    def procurar(self, contexto: Contexto) -> list[ScannerRede]:
        """Procura na rede configurada: os apelidados (com `encontrado`) e, depois, os novos. Atualiza o endereço de
        quem mudou de IP. `RegraViolada("scanner.rede")` sem a rede configurada."""
        ...

    def apelidar(self, contexto: Contexto, identidade: str, apelido: str) -> ScannerRede:
        """Dá o apelido na primeira escolha ou troca o de um já apelidado. Só um aparelho achado na última busca pode
        ser apelidado pela primeira vez. `RegraViolada("scanner.apelido")` vazio ou com mais de 40 caracteres;
        `RegraViolada("scanner.apelido_repetido")`; `RegraViolada("scanner.nao_encontrado")`."""
        ...

    def remover(self, contexto: Contexto, scanner_id: int) -> None:
        """Recepção, administração ou TI: tira da lista um aparelho que saiu da recepção. `NaoEncontrado`."""
        ...

    def digitalizar(self, contexto: Contexto, scanner_id: int, papel: str, ingestao_id: str, token: str) -> int:
        """Aciona o scanner e entrega cada página à ingestão aberta, à medida que chega; conclui e devolve o número
        de páginas. Se o aparelho mudou de IP, procura de novo pela identidade. `RegraViolada("scanner.<código>")`:
        papel, rede, indisponivel, ocupado, sem_papel, formato, falha. Qualquer falha cancela a ingestão (as páginas
        recebidas saem da quarentena); a tela abre outra na tentativa seguinte.
        `AcessoNegado` com token inválido; `NaoEncontrado`."""
        ...


# ------------------------------------------------------------------ documentos (§8.6)
DESCARTAR = "documento.descartar_fim_retencao"  # operação autorizada (DEC-42, DD-04)
DESBLOQUEAR = "documento.desbloquear"  # operação autorizada, só do bloqueio por rescan (P-19)


@dataclass(frozen=True, slots=True)
class VersaoDocumento:
    id: str
    tipo: str
    nome_tipo: str
    versao: int
    paginas: int
    origem: str
    capturado_em: datetime
    capturado_por: int
    descartado_em: datetime | None
    bloqueio: str | None  # "rescan" ou "hash_divergente" (P-19)


@dataclass(frozen=True, slots=True)
class DocumentoDoTipo:
    """A versão vigente e as anteriores, da mais nova para a mais antiga (DD-36)."""

    tipo: str
    nome_tipo: str
    vigente: VersaoDocumento
    anteriores: tuple[VersaoDocumento, ...]


@dataclass(frozen=True, slots=True)
class PaginaDocumento:
    conteudo: bytes
    tipo_midia: str  # "image/jpeg"


class DocumentoService(Protocol):
    def listar(self, contexto: Contexto, paciente_id: int) -> list[DocumentoDoTipo]:
        """Metadados (RNF-626), auditado com a quantidade. `AcessoNegado`."""
        ...

    def pagina(self, contexto: Contexto, documento_id: str, numero: int) -> PaginaDocumento:
        """Auditada antes da entrega (RF-710); decifra em memória e confere o hash (DD-38). `IntegridadeViolada` também
        bloqueia o documento; `RegraViolada("documento.bloqueado")`, `RegraViolada("documento.descartado")`."""
        ...

    def baixar(self, contexto: Contexto, documento_id: str) -> tuple[bytes, str]:
        """Só a administração (P-17): o arquivo inteiro e o tipo de mídia. Mesmos erros de `pagina`."""
        ...

    def revincular(self, contexto: Contexto, documento_id: str, paciente_id: int, motivo: str) -> None:
        """Leva todas as versões do documento ao paciente certo (RF-713) e publica `DocumentoRevinculado`.
        `RegraViolada` com motivo vazio, paciente anulado ou o mesmo paciente."""
        ...


# ------------------------------------------------------------------ para outros módulos (§8.8)
@dataclass(frozen=True, slots=True)
class ElegivelDescarte:
    documento_id: str
    paciente_id: int
    tipo: str
    prazo: date


class LeituraDocumentos(Protocol):
    """Dentro da unidade de trabalho de quem chama, exceto as que entregam conteúdo, que auditam a entrega."""

    def tipos_presentes(self, uow: UnidadeDeTrabalho, paciente_ids: Sequence[int]) -> dict[int, set[str]]:
        """Os tipos com versão não descartada (RF-706)."""
        ...

    def ultimo_documento_em(self, uow: UnidadeDeTrabalho, paciente_id: int) -> datetime | None:
        """A captura mais recente, para o prazo de retenção (DD-01)."""
        ...

    def elegiveis_descarte(self, uow: UnidadeDeTrabalho, hoje: date) -> list[ElegivelDescarte]: ...

    def foto(self, contexto: Contexto, paciente_id: int) -> bytes | None:
        """A foto vigente em JPEG, para o crachá (MOD-05); None sem foto legível. Auditada."""
        ...

    def copia_ao_titular(self, contexto: Contexto, paciente_id: int) -> bytes:
        """Um PDF só, com a versão vigente de cada documento legível, para o MOD-11 entregar (RF-1009). Auditada."""
        ...
