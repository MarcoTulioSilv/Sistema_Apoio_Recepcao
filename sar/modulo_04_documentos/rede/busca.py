"""Busca de scanners na rede da recepção (DD-122), sem nada configurado sobre o aparelho, só a faixa da rede.

Dois caminhos, juntos, porque nenhum basta sozinho:

- **Sondagem WS-Discovery** (UDP 3702), para o grupo multicast e, um a um, para cada endereço da faixa. Quem responde
  diz onde estão seus metadados (`XAddrs`), em qualquer porta e caminho. A sondagem endereçada a cada IP funciona
  também onde o multicast não chega (contêiner atrás de NAT).
- **Varredura HTTP**: em cada endereço com a porta aberta, os pontos de entrada padronizados, `/eSCL` e os metadados
  WSD no caminho mais comum. É o que acha a DCP-L2540DW, que não responde à sondagem.

Cada endereço que respondeu é descrito pelos dois protocolos; o eSCL é preferido quando o aparelho fala os dois. Só IPs
da faixa configurada são contatados, e sempre no IP de onde veio a resposta, nunca no nome anunciado.
"""

from __future__ import annotations

import logging
import socket
import time
import uuid
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import ThreadPoolExecutor

import httpx

from sar.modulo_04_documentos.rede import escl, wsd
from sar.modulo_04_documentos.rede.comum import (
    Aparelho,
    FalhaScanner,
    Papel,
    Protocolo,
    Rede,
    ler_xml,
    novo_cliente,
    todos,
)

log = logging.getLogger(__name__)

MULTICAST = ("239.255.255.250", 3702)
DISCOVERY = "http://schemas.xmlsoap.org/ws/2005/04/discovery"
TIPOS_SONDADOS = ("", "wscn:ScanDeviceType", "wsdp:Device")  # há aparelho que só responde à sondagem com tipo
TEMPO_CONEXAO_VARREDURA = 0.6
PARALELO = 64


def _sondagem(tipos: str) -> bytes:
    corpo = f"<wsd:Probe><wsd:Types>{tipos}</wsd:Types></wsd:Probe>" if tipos else "<wsd:Probe/>"
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" '
        'xmlns:wsa="http://schemas.xmlsoap.org/ws/2004/08/addressing" '
        f'xmlns:wsd="{DISCOVERY}" xmlns:wscn="http://schemas.microsoft.com/windows/2006/08/wdp/scan" '
        'xmlns:wsdp="http://schemas.xmlsoap.org/ws/2006/02/devprof">'
        "<soap:Header><wsa:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</wsa:To>"
        f"<wsa:Action>{DISCOVERY}/Probe</wsa:Action><wsa:MessageID>urn:uuid:{uuid.uuid4()}</wsa:MessageID>"
        f"</soap:Header><soap:Body>{corpo}</soap:Body></soap:Envelope>"
    ).encode()


def _enderecos_anunciados(dados: bytes) -> list[str]:
    try:
        raiz = ler_xml(dados)
    except FalhaScanner:
        return []  # pacote qualquer na porta: ignorado
    return [url for x in todos(raiz, "XAddrs") for url in (x.text or "").split()]


class BuscaRede:
    """`portas`: onde a varredura procura o HTTP do aparelho. `sondar`: liga a sondagem WS-Discovery (os testes
    desligam, porque não há aparelho de verdade na rede da máquina)."""

    def __init__(
        self,
        rede: Rede,
        portas: Sequence[int] = (80,),
        sondar: bool = True,
        espera_sondagem: float = 2.0,
        cliente: Callable[[], httpx.Client] = novo_cliente,
    ) -> None:
        self.rede = rede
        self._portas = tuple(portas)
        self._sondar = sondar
        self._espera = espera_sondagem
        self._cliente = cliente

    # ---------------------------------------------------------------- busca
    def procurar(self) -> list[Aparelho]:
        inicio = time.monotonic()
        anunciados = self._sondar_rede() if self._sondar else {}
        abertos = self._varrer()
        hosts = sorted(set(anunciados) | set(abertos), key=lambda h: tuple(int(p) for p in h.split(".")))
        with ThreadPoolExecutor(max_workers=min(PARALELO, max(len(hosts), 1))) as executor:
            achados = list(executor.map(lambda h: self._descrever_host(h, anunciados.get(h, []), abertos.get(h, [])),
                                        hosts))  # fmt: skip
        aparelhos = [a for a in achados if a is not None]
        # DD-81: só o evento, a duração e, como resultado, quantos scanners responderam; nenhum endereço
        log.info("documento.scanner.busca", extra={"resultado": str(len(aparelhos)),
                                                   "duracao_ms": (time.monotonic() - inicio) * 1000})  # fmt: skip
        return aparelhos

    def _sondar_rede(self) -> dict[str, list[str]]:
        """IP de origem → metadados WSD anunciados, já no IP de origem e dentro da faixa."""
        anunciados: dict[str, list[str]] = {}
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as s:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)  # só a rede local
                s.bind(("", 0))
                s.settimeout(0.2)
                pacotes = [_sondagem(t) for t in TIPOS_SONDADOS]
                destinos = [MULTICAST, *((h, MULTICAST[1]) for h in self.rede.hosts())]
                for pacote in pacotes:
                    for destino in destinos:
                        try:
                            s.sendto(pacote, destino)
                        except OSError:
                            continue  # sem rota para o multicast (contêiner): segue com os unicast
                fim = time.monotonic() + self._espera
                while time.monotonic() < fim:
                    try:
                        dados, (origem, _porta) = s.recvfrom(65535)
                    except TimeoutError:
                        continue
                    for url in _enderecos_anunciados(dados):
                        no_host = self.rede.no_host(url, origem)
                        if no_host is not None and no_host not in anunciados.setdefault(origem, []):
                            anunciados[origem].append(no_host)
        except OSError:
            log.warning("documento.scanner.sondagem_indisponivel")  # segue só a varredura
        return anunciados

    def _varrer(self) -> dict[str, list[int]]:
        """IP → portas abertas, entre as configuradas."""

        def aberta(alvo: tuple[str, int]) -> tuple[str, int] | None:
            try:
                with socket.create_connection(alvo, timeout=TEMPO_CONEXAO_VARREDURA):
                    return alvo
            except OSError:
                return None

        alvos = [(h, p) for h in self.rede.hosts() for p in self._portas]
        abertos: dict[str, list[int]] = {}
        with ThreadPoolExecutor(max_workers=PARALELO) as executor:
            for achado in executor.map(aberta, alvos):
                if achado is not None:
                    abertos.setdefault(achado[0], []).append(achado[1])
        return abertos

    def _descrever_host(self, host: str, anunciados: list[str], portas: list[int]) -> Aparelho | None:
        with self._cliente() as cliente:
            for porta in portas:
                aparelho = escl.descrever(cliente, self.rede, f"http://{host}:{porta}/eSCL")
                if aparelho is not None:
                    return aparelho
            candidatos = [*anunciados, *(f"http://{host}:{p}{wsd.CAMINHO_PADRAO}" for p in portas)]
            for url in dict.fromkeys(candidatos):
                aparelho = wsd.descrever(cliente, self.rede, url)
                if aparelho is not None:
                    return aparelho
        return None

    # ---------------------------------------------------------------- um aparelho
    def descrever(self, protocolo: Protocolo, endereco: str) -> Aparelho | None:
        """O aparelho que responde hoje no endereço guardado (para conferir que ainda é o mesmo)."""
        if not self.rede.permitida(endereco):
            return None
        with self._cliente() as cliente:
            if protocolo == "escl":
                return escl.descrever(cliente, self.rede, endereco)
            return wsd.descrever(cliente, self.rede, endereco)

    def digitalizar(self, aparelho: Aparelho, papel: Papel) -> Generator[bytes]:
        if not self.rede.permitida(aparelho.endereco):
            raise ValueError("endereço fora da rede configurada")
        with self._cliente() as cliente:
            if aparelho.protocolo == "escl":
                yield from escl.digitalizar(cliente, self.rede, aparelho.endereco, papel)
            else:
                yield from wsd.digitalizar(cliente, self.rede, aparelho.endereco, papel)
