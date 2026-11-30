"""O que a web recebe de quem a monta (sar/wsgi.py): os serviços, pelos contratos, e a configuração. A web não
importa a raiz de composição, que traz o banco consigo (contrato "Rotas não acessam o banco")."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlsplit

from sar.modulo_01_acesso.contrato import (
    AuditService,
    AuthService,
    AutorizacaoService,
    IntegridadeService,
    SessionManager,
    UsuarioService,
)
from sar.modulo_02_cadastro.contrato import (
    AnulacaoService,
    CepService,
    ContatoService,
    EliminacaoService,
    EventoService,
    PacienteService,
    RascunhoService,
)
from sar.modulo_03_operacao.contrato import EscalaService, FrequenciaService, SessaoTurnoService
from sar.modulo_04_documentos.contrato import DocumentoService, IngestaoService
from sar.modulo_05_emissao.contrato import EmissaoService, ModeloService, RelatorioService
from sar.modulo_06_configuracao.contrato import ConfiguracaoService
from sar.modulo_07_pendencias.contrato import PendenciaService
from sar.modulo_09_agendamento.contrato import AgendamentoService
from sar.modulo_10_carga.contrato import CargaService
from sar.modulo_11_titular.contrato import TitularService


@dataclass(frozen=True, slots=True)
class ConfigWeb:
    origem: str  # esquema://servidor[:porta], exata (DD-80): conferida no Origin de todo POST (DD-84)
    desenvolvimento: bool = False
    superusuarios: frozenset[int] = field(default_factory=frozenset)  # ids; só em desenvolvimento (DD-85)
    proxies_confiaveis: int = 0  # Caddy na frente: 1; o endereço do cliente vem do X-Forwarded-For
    porta_agente: int = 47830  # agente de captura na estação, só no loopback (DD-98)

    def __post_init__(self) -> None:
        partes = urlsplit(self.origem)
        if partes.scheme not in ("http", "https") or not partes.netloc or partes.path not in ("", "/"):
            raise ValueError("SAR_ORIGEM deve ser esquema://servidor[:porta], sem caminho")
        if partes.scheme != "https" and not self.desenvolvimento:
            raise ValueError("fora do desenvolvimento a origem é HTTPS (DD-80)")
        if self.superusuarios and not self.desenvolvimento:
            raise ValueError("superusuário só existe em desenvolvimento (DD-85)")

    @property
    def origem_normalizada(self) -> str:
        return self.origem.rstrip("/")

    @property
    def endereco_agente(self) -> str:
        return f"http://127.0.0.1:{self.porta_agente}"


@dataclass(frozen=True, slots=True)
class ServicosWeb:
    autenticacao: AuthService
    sessoes: SessionManager
    usuarios: UsuarioService
    configuracao: ConfiguracaoService
    autorizacoes: AutorizacaoService
    auditoria: AuditService
    integridade: IntegridadeService
    pacientes: PacienteService
    contatos: ContatoService
    rascunhos: RascunhoService
    cep: CepService
    eventos: EventoService
    anulacao: AnulacaoService
    escalas: EscalaService
    turnos: SessaoTurnoService
    frequencia: FrequenciaService
    relatorios: RelatorioService
    ingestao: IngestaoService
    documentos: DocumentoService
    modelos: ModeloService
    emissao: EmissaoService
    titular: TitularService
    pendencias: PendenciaService
    agendamento: AgendamentoService
    carga: CargaService
    eliminacao: EliminacaoService
