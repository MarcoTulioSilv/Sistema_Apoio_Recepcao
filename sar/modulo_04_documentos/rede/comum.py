"""O que os dois protocolos (WSD e eSCL) e a busca compartilham (DD-122): a faixa da rede onde o servidor pode
procurar e acionar scanners, o cliente HTTP sem proxy nem redirecionamento, a leitura com teto e o XML sem entidades.

Os endereços vêm da rede (respostas da sondagem, metadados do aparelho) e nunca são seguidos às cegas: o servidor só
conversa com um IP literal dentro da faixa configurada, por HTTP. O nome que o aparelho anuncia é descartado e
substituído pelo IP de onde ele respondeu.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

import httpx
from lxml import etree

Papel = Literal["vidro", "alimentador"]
PAPEIS: tuple[Papel, ...] = ("vidro", "alimentador")
Protocolo = Literal["wsd", "escl"]

PREFIXO_MINIMO = 24  # no máximo 256 endereços por busca
RESPOSTA_MAXIMA = 256 * 1024  # XML de controle
PAGINA_MAXIMA = 40 * 1024 * 1024  # uma resposta com página; o recebimento ainda aplica o limite da §10.1
TEMPO_CONEXAO = 3.0
TEMPO_RESPOSTA = 10.0
TEMPO_PAGINA = 120.0  # o aparelho só responde depois de passar a folha
PAGINAS_MAXIMAS = 200  # trava contra aparelho que nunca diz que acabou


class FalhaScanner(Exception):
    """O aparelho não fez o que se pediu. O código vira `RegraViolada("scanner.<codigo>")` no serviço:
    indisponivel, ocupado, sem_papel, papel (vidro ou alimentador que o aparelho não tem), formato, falha."""

    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo


@dataclass(frozen=True, slots=True)
class Aparelho:
    """Um scanner que respondeu. `endereco` é o ponto de entrada do protocolo: os metadados do dispositivo no WSD
    (`http://ip:porta/caminho`), a raiz do eSCL (`http://ip:porta/eSCL`)."""

    identidade: str  # urn:uuid do aparelho, número de série ou, sem nenhum dos dois, o endereço
    protocolo: Protocolo
    endereco: str
    modelo: str | None

    @property
    def host(self) -> str:
        return urlsplit(self.endereco).hostname or ""


class Rede:
    """A faixa IPv4 privada da rede da recepção, configurada uma vez pelo TI na instalação (`SAR_SCANNER_REDE`)."""

    def __init__(self, cidr: str) -> None:
        rede = ipaddress.ip_network(cidr.strip(), strict=False)
        if not isinstance(rede, ipaddress.IPv4Network) or not rede.is_private or rede.prefixlen < PREFIXO_MINIMO:
            raise ValueError(f"SAR_SCANNER_REDE deve ser uma faixa IPv4 privada de /{PREFIXO_MINIMO} a /32: {cidr}")
        self._rede = rede

    def __str__(self) -> str:
        return str(self._rede)

    def contem(self, host: str) -> bool:
        try:
            return ipaddress.ip_address(host) in self._rede
        except ValueError:
            return False

    def hosts(self) -> list[str]:
        if self._rede.num_addresses <= 2:  # /31 e /32: os próprios endereços
            return [str(ip) for ip in self._rede]
        return [str(ip) for ip in self._rede.hosts()]

    def no_host(self, url: str, host: str) -> str | None:
        """O mesmo caminho e porta, no IP de onde o aparelho respondeu. `None` se não for HTTP ou se o IP estiver fora
        da faixa."""
        if not self.contem(host):
            return None
        partes = urlsplit(url.strip())
        if partes.scheme.lower() != "http":
            return None
        try:
            porta = partes.port
        except ValueError:
            return None
        local = f"{host}:{porta}" if porta else host
        return urlunsplit(("http", local, partes.path or "/", partes.query, ""))

    def permitida(self, url: str) -> bool:
        partes = urlsplit(url)
        return partes.scheme == "http" and partes.username is None and self.contem(partes.hostname or "")


def novo_cliente() -> httpx.Client:
    """Sem proxy do ambiente (a conversa é na rede local), sem redirecionamento e sem cookies guardados entre
    aparelhos."""
    return httpx.Client(timeout=httpx.Timeout(TEMPO_RESPOSTA, connect=TEMPO_CONEXAO), follow_redirects=False,
                        trust_env=False)  # fmt: skip


def ler_limitado(resposta: httpx.Response, limite: int) -> bytes:
    partes: list[bytes] = []
    total = 0
    for bloco in resposta.iter_bytes():
        total += len(bloco)
        if total > limite:
            raise FalhaScanner("falha")
        partes.append(bloco)
    return b"".join(partes)


def _parser() -> etree.XMLParser:
    return etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, dtd_validation=False,
                           huge_tree=False)  # fmt: skip


def ler_xml(conteudo: bytes) -> etree._Element:
    try:
        raiz = etree.fromstring(conteudo, _parser())
    except etree.XMLSyntaxError as erro:
        raise FalhaScanner("falha") from erro
    if raiz is None:
        raise FalhaScanner("falha")
    return raiz


def todos(no: etree._Element, nome_local: str) -> list[etree._Element]:
    achados = no.xpath(".//*[local-name() = $n]", n=nome_local)
    return [a for a in achados if isinstance(a, etree._Element)] if isinstance(achados, list) else []


def texto(no: etree._Element, nome_local: str) -> str | None:
    for achado in todos(no, nome_local):
        valor = (achado.text or "").strip()
        if valor:
            return valor
    return None


def identidade(uuid: str | None, serie: str | None, endereco: str) -> str:
    """A chave que liga o apelido ao aparelho, estável quando ele troca de IP ou passa do Wi-Fi ao cabo."""
    if uuid:
        valor = uuid.strip().lower()
        return valor if valor.startswith("urn:") else f"urn:uuid:{valor}"
    if serie:
        return f"serie:{serie.strip()}"
    return f"endereco:{urlsplit(endereco).hostname}"


def partes_multipart(tipo_conteudo: str, corpo: bytes) -> Iterator[tuple[str, bytes]]:
    """As partes de um multipart (o MTOM do WSD), como (tipo, conteúdo). Sem limite declarado, nada."""
    limite = None
    for parametro in tipo_conteudo.split(";")[1:]:
        nome, _, valor = parametro.strip().partition("=")
        if nome.lower() == "boundary":
            limite = valor.strip().strip('"')
    if not limite:
        return
    separador = b"--" + limite.encode("latin-1")
    for bloco in corpo.split(separador)[1:]:
        if bloco.startswith(b"--"):
            break  # fim do multipart
        cabecalhos, achou, conteudo = bloco.partition(b"\r\n\r\n")
        if not achou:
            continue
        tipo = ""
        for linha in cabecalhos.decode("latin-1").split("\r\n"):
            nome, _, valor = linha.partition(":")
            if nome.strip().lower() == "content-type":
                tipo = valor.strip().split(";")[0].lower()
        yield tipo, conteudo.removesuffix(b"\r\n")
