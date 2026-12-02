"""Cliente eSCL (AirScan, DD-122): REST sobre HTTP, o protocolo de digitalização da maioria dos aparelhos recentes.

1. `GET /eSCL/ScannerCapabilities`: modelo, identidade (`scan:UUID` ou número de série), fontes, formatos e cores.
2. `GET /eSCL/ScannerStatus`: estado do aparelho e do alimentador.
3. `POST /eSCL/ScanJobs` com o ScanSettings (JPEG, tons de cinza, 300 dpi, A4): 201 com o endereço do trabalho.
4. `GET <trabalho>/NextDocument` até 404: uma página por resposta; 503 enquanto a folha ainda passa.

A DCP-L2540DW não fala eSCL; o cliente é o caminho dos modelos que falam, e o preferido quando o aparelho fala os dois.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator

import httpx

from sar.modulo_04_documentos.rede.comum import (
    PAGINA_MAXIMA,
    PAGINAS_MAXIMAS,
    RESPOSTA_MAXIMA,
    TEMPO_PAGINA,
    Aparelho,
    FalhaScanner,
    Papel,
    Rede,
    identidade,
    ler_limitado,
    ler_xml,
    texto,
    todos,
)

FONTE = {"vidro": "Platen", "alimentador": "Feeder"}
ELEMENTO_FONTE = {"vidro": "Platen", "alimentador": "Adf"}
LARGURA_A4, ALTURA_A4 = 2480, 3508  # trezentos avos de polegada
INTERVALO_ESPERA = 1.0  # entre perguntas pela página que ainda está passando


def _get(cliente: httpx.Client, url: str, limite: int, tempo: float | None = None) -> tuple[int, bytes]:
    """O status e o corpo, lido com teto."""
    try:
        with cliente.stream("GET", url, timeout=tempo or cliente.timeout) as resposta:
            return resposta.status_code, ler_limitado(resposta, limite)
    except httpx.HTTPError as erro:
        raise FalhaScanner("indisponivel") from erro


def descrever(cliente: httpx.Client, rede: Rede, base: str) -> Aparelho | None:
    """O aparelho com eSCL em `base` (`http://ip:porta/eSCL`), ou `None`."""
    endereco = rede.no_host(base, httpx.URL(base).host)
    if endereco is None:
        return None
    try:
        status, corpo = _get(cliente, f"{endereco.rstrip('/')}/ScannerCapabilities", RESPOSTA_MAXIMA)
        if status != 200:
            return None
        raiz = ler_xml(corpo)
    except FalhaScanner:
        return None
    if not (todos(raiz, "Platen") or todos(raiz, "Adf")):
        return None
    return Aparelho(identidade(texto(raiz, "UUID"), texto(raiz, "SerialNumber"), endereco), "escl",
                    endereco.rstrip("/"), texto(raiz, "MakeAndModel"))  # fmt: skip


def _configuracao(papel: Papel, cor: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" '
        'xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm"><pwg:Version>2.0</pwg:Version>'
        "<pwg:ScanRegions><pwg:ScanRegion><pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>"
        f"<pwg:XOffset>0</pwg:XOffset><pwg:YOffset>0</pwg:YOffset><pwg:Width>{LARGURA_A4}</pwg:Width>"
        f"<pwg:Height>{ALTURA_A4}</pwg:Height></pwg:ScanRegion></pwg:ScanRegions>"
        f"<pwg:InputSource>{FONTE[papel]}</pwg:InputSource><scan:ColorMode>{cor}</scan:ColorMode>"
        "<scan:XResolution>300</scan:XResolution><scan:YResolution>300</scan:YResolution>"
        "<pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat><scan:DocumentFormatExt>image/jpeg</scan:DocumentFormatExt>"
        "</scan:ScanSettings>"
    ).encode()


def _trabalho(rede: Rede, base: str, local: str | None) -> str:
    """O endereço do trabalho no mesmo aparelho: o relativo é resolvido contra a base; o absoluto, só no mesmo IP."""
    if not local:
        raise FalhaScanner("falha")
    url = httpx.URL(base).join(local)
    if url.host != httpx.URL(base).host or not rede.permitida(str(url)):
        raise FalhaScanner("falha")
    return str(url).rstrip("/")


def digitalizar(
    cliente: httpx.Client, rede: Rede, base: str, papel: Papel, esperar: Callable[[float], None] = time.sleep
) -> Iterator[bytes]:
    """As páginas, uma a uma, à medida que o aparelho as entrega. Nada é gravado em disco (SEG-28)."""
    status, corpo = _get(cliente, f"{base}/ScannerCapabilities", RESPOSTA_MAXIMA)
    if status != 200:
        raise FalhaScanner("indisponivel")
    raiz = ler_xml(corpo)
    if not todos(raiz, ELEMENTO_FONTE[papel]):
        raise FalhaScanner("papel")
    formatos = {(f.text or "").strip() for nome in ("DocumentFormat", "DocumentFormatExt") for f in todos(raiz, nome)}
    if "image/jpeg" not in formatos:
        raise FalhaScanner("formato")
    cores = {(c.text or "").strip() for c in todos(raiz, "ColorMode")}
    cor = "Grayscale8" if "Grayscale8" in cores or not cores else "RGB24"

    status, corpo = _get(cliente, f"{base}/ScannerStatus", RESPOSTA_MAXIMA)
    if status == 200:
        situacao = ler_xml(corpo)
        estado = texto(situacao, "State")
        if estado in ("Stopped", "Down"):
            raise FalhaScanner("indisponivel")
        if estado in ("Processing", "Testing"):
            raise FalhaScanner("ocupado")
        if papel == "alimentador" and texto(situacao, "AdfState") == "ScannerAdfEmpty":
            raise FalhaScanner("sem_papel")

    try:
        criado = cliente.post(f"{base}/ScanJobs", content=_configuracao(papel, cor),
                              headers={"Content-Type": "text/xml"})  # fmt: skip
    except httpx.HTTPError as erro:
        raise FalhaScanner("indisponivel") from erro
    if criado.status_code == 503:
        raise FalhaScanner("ocupado")
    if criado.status_code == 409:
        raise FalhaScanner("sem_papel")
    if criado.status_code != 201:
        raise FalhaScanner("falha")
    trabalho = _trabalho(rede, base, criado.headers.get("location"))

    entregues = 0
    while entregues < PAGINAS_MAXIMAS:
        limite = time.monotonic() + TEMPO_PAGINA
        while True:
            status, pagina = _get(cliente, f"{trabalho}/NextDocument", PAGINA_MAXIMA, TEMPO_PAGINA)
            if status != 503 or time.monotonic() >= limite:
                break
            esperar(INTERVALO_ESPERA)  # a folha ainda está passando
        if status == 404:
            if entregues:
                return
            raise FalhaScanner("sem_papel")
        if status != 200 or not pagina:
            raise FalhaScanner("ocupado" if status == 503 else "falha")
        entregues += 1
        yield pagina
    raise FalhaScanner("falha")
