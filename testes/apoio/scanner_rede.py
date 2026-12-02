"""Scanner falso da rede (DD-122): um servidor HTTP no loopback que fala o pedaço do WSD e do eSCL que o SAR usa, com
páginas fictícias. Guarda o que recebeu (ações, tickets), para os testes conferirem o pedido."""

from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Literal

UUID_WSD = "urn:uuid:55b43f0c-c3c6-44fe-8384-94ddf870e7f5"  # o formato da DCP-L2540DW (termina com o MAC)
UUID_ESCL = "4509a320-00a0-008f-00b6-002507510eca"


@dataclass
class Comportamento:
    paginas: list[bytes]
    identidade: str | None = None  # padrão: UUID_WSD ou UUID_ESCL
    estado: str = "Idle"
    fontes: tuple[str, ...] = ("vidro", "alimentador")
    falha_criar: str | None = None  # WSD: subcódigo do Fault; eSCL: status HTTP ("503", "409")
    falha_na_pagina: int | None = None  # a página N responde com erro interno
    local_trabalho: str | None = None  # eSCL: Location devolvido (padrão: relativo, no próprio aparelho)
    esperas: int = 1  # eSCL: quantos 503 antes de cada página (a folha passando)
    anunciado: str = "localhost"  # WSD: host anunciado para o ScannerService (o SAR troca pelo IP)
    acoes: list[str] = field(default_factory=list)
    tickets: list[str] = field(default_factory=list)


def _fault(subcodigo: str) -> bytes:
    return (
        '<?xml version="1.0"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
        'xmlns:wscn="http://schemas.microsoft.com/windows/2006/08/wdp/scan"><s:Body><s:Fault><s:Code>'
        f"<s:Value>s:Receiver</s:Value><s:Subcode><s:Value>wscn:{subcodigo}</s:Value></s:Subcode></s:Code>"
        "<s:Reason><s:Text>falso</s:Text></s:Reason></s:Fault></s:Body></s:Envelope>"
    ).encode()


def _soap(corpo: str) -> bytes:
    return (
        '<?xml version="1.0"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
        'xmlns:wsa="http://schemas.xmlsoap.org/ws/2004/08/addressing" '
        'xmlns:wsx="http://schemas.xmlsoap.org/ws/2004/09/mex" '
        'xmlns:wsdp="http://schemas.xmlsoap.org/ws/2006/02/devprof" '
        'xmlns:wscn="http://schemas.microsoft.com/windows/2006/08/wdp/scan">'
        f"<s:Header><wsa:RelatesTo>urn:uuid:{uuid.uuid4()}</wsa:RelatesTo></s:Header><s:Body>{corpo}</s:Body>"
        "</s:Envelope>"
    ).encode()


class ScannerFalso:
    def __init__(
        self, protocolo: Literal["wsd", "escl"], comportamento: Comportamento, host: str = "127.0.0.1"
    ) -> None:
        self.protocolo = protocolo
        self.c = comportamento
        self.host = host
        self._fila: list[bytes] = []
        self._esperas = 0
        self._servidor = ThreadingHTTPServer((host, 0), self._manipulador())
        self.porta = self._servidor.server_address[1]

    @property
    def identidade(self) -> str:
        if self.c.identidade:
            return self.c.identidade
        return UUID_WSD if self.protocolo == "wsd" else f"urn:uuid:{UUID_ESCL}"

    # ---------------------------------------------------------------- WSD
    def _metadados(self) -> bytes:
        hospedado = f"http://{self.c.anunciado}:{self.porta}/WebServices/ScannerService"
        return _soap(
            "<wsx:Metadata>"
            '<wsx:MetadataSection Dialect="http://schemas.xmlsoap.org/ws/2006/02/devprof/ThisModel"><wsdp:ThisModel>'
            "<wsdp:Manufacturer>Brother</wsdp:Manufacturer><wsdp:ModelName>DCP-L2540DW</wsdp:ModelName>"
            "</wsdp:ThisModel></wsx:MetadataSection>"
            '<wsx:MetadataSection Dialect="http://schemas.xmlsoap.org/ws/2006/02/devprof/ThisDevice"><wsdp:ThisDevice>'
            "<wsdp:SerialNumber>E12345A6N789012</wsdp:SerialNumber></wsdp:ThisDevice></wsx:MetadataSection>"
            '<wsx:MetadataSection Dialect="http://schemas.xmlsoap.org/ws/2006/02/devprof/Relationship">'
            '<wsdp:Relationship Type="http://schemas.xmlsoap.org/ws/2006/02/devprof/host">'
            f"<wsdp:Host><wsa:EndpointReference><wsa:Address>{self.identidade}</wsa:Address></wsa:EndpointReference>"
            "<wsdp:Types>wsdp:Device</wsdp:Types></wsdp:Host>"
            f"<wsdp:Hosted><wsa:EndpointReference><wsa:Address>{hospedado}</wsa:Address></wsa:EndpointReference>"
            "<wsdp:Types>wscn:ScannerServiceType</wsdp:Types><wsdp:ServiceId>uri:scan</wsdp:ServiceId></wsdp:Hosted>"
            "</wsdp:Relationship></wsx:MetadataSection></wsx:Metadata>"
        )

    def _elementos(self) -> bytes:
        fontes = "".join({"vidro": "<wscn:Platen/>", "alimentador": "<wscn:ADF/>"}[f] for f in self.c.fontes)
        return _soap(
            "<wscn:GetScannerElementsResponse><wscn:ScannerElements><wscn:ElementData Name='wscn:ScannerConfiguration'>"
            "<wscn:ScannerConfiguration><wscn:DeviceSettings><wscn:FormatsSupported><wscn:FormatValue>exif"
            "</wscn:FormatValue><wscn:FormatValue>pdf-a</wscn:FormatValue></wscn:FormatsSupported></wscn:DeviceSettings>"
            f"{fontes}<wscn:ColorEntry>Grayscale8</wscn:ColorEntry><wscn:ColorEntry>RGB24</wscn:ColorEntry>"
            "</wscn:ScannerConfiguration></wscn:ElementData><wscn:ElementData Name='wscn:ScannerStatus'>"
            f"<wscn:ScannerStatus><wscn:ScannerState>{self.c.estado}</wscn:ScannerState></wscn:ScannerStatus>"
            "</wscn:ElementData></wscn:ScannerElements></wscn:GetScannerElementsResponse>"
        )

    def _wsd(self, corpo: str) -> tuple[int, str, bytes]:
        acao = re.search(r"<wsa:Action>([^<]+)</wsa:Action>", corpo) or re.search(r"Action>([^<]+)<", corpo)
        nome = acao.group(1).rsplit("/", 1)[-1] if acao else ""
        self.c.acoes.append(nome)
        xml = "application/soap+xml"
        if nome == "Get":
            return 200, xml, self._metadados()
        if nome == "GetScannerElements":
            return 200, xml, self._elementos()
        if nome == "CreateScanJob":
            self.c.tickets.append(corpo)
            if self.c.falha_criar:
                return 500, xml, _fault(self.c.falha_criar)
            self._fila = list(self.c.paginas)
            return 200, xml, _soap("<wscn:CreateScanJobResponse><wscn:JobId>7</wscn:JobId><wscn:JobToken>tok-7"
                                   "</wscn:JobToken></wscn:CreateScanJobResponse>")  # fmt: skip
        if nome == "RetrieveImage":
            numero = len(self.c.paginas) - len(self._fila) + 1
            if self.c.falha_na_pagina == numero:
                return 500, xml, _fault("ServerErrorInternalError")
            if not self._fila:
                return 500, xml, _fault("ClientErrorNoImagesAvailable")
            pagina = self._fila.pop(0)
            limite = f"limite-{uuid.uuid4().hex}"
            soap = _soap("<wscn:RetrieveImageResponse><wscn:ScanData><xop:Include "
                         'xmlns:xop="http://www.w3.org/2004/08/xop/include" href="cid:img"/></wscn:ScanData>'
                         "</wscn:RetrieveImageResponse>")  # fmt: skip
            corpo_mtom = (
                f'--{limite}\r\nContent-Type: application/xop+xml; type="application/soap+xml"\r\n\r\n'.encode()
                + soap
                + f"\r\n--{limite}\r\nContent-Type: application/binary\r\nContent-ID: <img>\r\n\r\n".encode()
                + pagina
                + f"\r\n--{limite}--\r\n".encode()
            )
            tipo = f'multipart/related; type="application/xop+xml"; boundary="{limite}"'
            return 200, tipo, corpo_mtom
        return 400, xml, _fault("ClientErrorInvalidArgs")

    # ---------------------------------------------------------------- eSCL
    def _capacidades(self) -> bytes:
        fontes = "".join(
            {"vidro": "<scan:Platen><scan:PlatenInputCaps/></scan:Platen>",
             "alimentador": "<scan:Adf><scan:AdfSimplexInputCaps/></scan:Adf>"}[f] for f in self.c.fontes
        )  # fmt: skip
        uuid_ = self.identidade.removeprefix("urn:uuid:")
        return (
            '<?xml version="1.0"?><scan:ScannerCapabilities xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" '
            'xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm"><pwg:Version>2.6</pwg:Version>'
            f"<pwg:MakeAndModel>HP LaserJet Falsa</pwg:MakeAndModel><scan:UUID>{uuid_}</scan:UUID>"
            "<scan:SettingProfiles><scan:SettingProfile><scan:ColorModes><scan:ColorMode>Grayscale8</scan:ColorMode>"
            "<scan:ColorMode>RGB24</scan:ColorMode></scan:ColorModes><scan:DocumentFormats>"
            "<pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat><pwg:DocumentFormat>application/pdf</pwg:DocumentFormat>"
            f"</scan:DocumentFormats></scan:SettingProfile></scan:SettingProfiles>{fontes}</scan:ScannerCapabilities>"
        ).encode()

    def _escl(self, metodo: str, caminho: str, corpo: str) -> tuple[int, str, bytes, dict[str, str]]:
        self.c.acoes.append(f"{metodo} {caminho}")
        xml = "text/xml"
        if metodo == "GET" and caminho == "/eSCL/ScannerCapabilities":
            return 200, xml, self._capacidades(), {}
        if metodo == "GET" and caminho == "/eSCL/ScannerStatus":
            adf = "ScannerAdfLoaded" if self.c.paginas else "ScannerAdfEmpty"
            return 200, xml, (f'<?xml version="1.0"?><scan:ScannerStatus xmlns:scan="x" xmlns:pwg="y">'
                              f"<pwg:State>{self.c.estado}</pwg:State><scan:AdfState>{adf}</scan:AdfState>"
                              "</scan:ScannerStatus>").encode(), {}  # fmt: skip
        if metodo == "POST" and caminho == "/eSCL/ScanJobs":
            self.c.tickets.append(corpo)
            if self.c.falha_criar:
                return int(self.c.falha_criar), xml, b"", {}
            self._fila = list(self.c.paginas)
            self._esperas = self.c.esperas
            return 201, xml, b"", {"Location": self.c.local_trabalho or "/eSCL/ScanJobs/trabalho-1"}
        if metodo == "GET" and caminho == "/eSCL/ScanJobs/trabalho-1/NextDocument":
            if self._fila and self._esperas:
                self._esperas -= 1
                return 503, xml, b"", {}
            numero = len(self.c.paginas) - len(self._fila) + 1
            if self.c.falha_na_pagina == numero:
                return 500, xml, b"", {}
            if not self._fila:
                return 404, xml, b"", {}
            self._esperas = self.c.esperas
            return 200, "image/jpeg", self._fila.pop(0), {}
        return 404, xml, b"", {}

    # ---------------------------------------------------------------- servidor
    def _manipulador(self) -> type[BaseHTTPRequestHandler]:
        falso = self

        class Manipulador(BaseHTTPRequestHandler):
            def _responder(self, status: int, tipo: str, corpo: bytes, extras: dict[str, str] | None = None) -> None:
                self.send_response(status)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(corpo)))
                for nome, valor in (extras or {}).items():
                    self.send_header(nome, valor)
                self.end_headers()
                self.wfile.write(corpo)

            def _corpo(self) -> str:
                tamanho = int(self.headers.get("Content-Length") or 0)
                return self.rfile.read(tamanho).decode("utf-8", "replace")

            def do_POST(self) -> None:
                corpo = self._corpo()
                if falso.protocolo == "wsd" and self.path.startswith("/WebServices/"):
                    self._responder(*falso._wsd(corpo))
                elif falso.protocolo == "escl":
                    self._responder(*falso._escl("POST", self.path, corpo))
                else:
                    self._responder(404, "text/plain", b"")

            def do_GET(self) -> None:
                if falso.protocolo == "escl":
                    self._responder(*falso._escl("GET", self.path, ""))
                else:
                    self._responder(404, "text/plain", b"")

            def log_message(self, *args: object) -> None:
                pass

        return Manipulador

    @property
    def endereco(self) -> str:
        if self.protocolo == "wsd":
            return f"http://{self.host}:{self.porta}/WebServices/Device"
        return f"http://{self.host}:{self.porta}/eSCL"

    def iniciar(self) -> ScannerFalso:
        threading.Thread(target=self._servidor.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def parar(self) -> None:
        self._servidor.shutdown()
        self._servidor.server_close()


@contextmanager
def scanner_falso(protocolo: Literal["wsd", "escl"], comportamento: Comportamento) -> Iterator[ScannerFalso]:
    falso = ScannerFalso(protocolo, comportamento).iniciar()
    try:
        yield falso
    finally:
        falso.parar()
