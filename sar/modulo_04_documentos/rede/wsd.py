"""Cliente WSD (WS-Scan, DD-122): SOAP 1.2 sobre HTTP, o protocolo que o Windows usa para digitalizar pela rede.

1. `descrever`: WS-Transfer Get nos metadados do dispositivo devolve o modelo, a identidade (o endereço do próprio
   aparelho, `urn:uuid`, que não muda com o IP) e os serviços hospedados; o de digitalização é o `ScannerServiceType`.
2. `GetScannerElements`: estado, fontes (vidro e alimentador), formatos e cores.
3. `CreateScanJob` com o ScanTicket: JPEG, tons de cinza (DD-78), 300 dpi, A4.
4. `RetrieveImage`, uma vez por página, até o aparelho dizer que não há mais imagem. A resposta é MTOM (multipart):
   a página vem crua numa parte binária.

Validado na Brother DCP-L2540DW da recepção (teste do R-43, 11/2026).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from html import escape as _escapar

import httpx

from sar.modulo_04_documentos.rede.comum import (
    PAGINA_MAXIMA,
    PAGINAS_MAXIMAS,
    RESPOSTA_MAXIMA,
    TEMPO_PAGINA,
    TEMPO_RESPOSTA,
    Aparelho,
    FalhaScanner,
    Papel,
    Rede,
    identidade,
    ler_limitado,
    ler_xml,
    partes_multipart,
    texto,
    todos,
)

SOAP = "http://www.w3.org/2003/05/soap-envelope"
WSA = "http://schemas.xmlsoap.org/ws/2004/08/addressing"
SCA = "http://schemas.microsoft.com/windows/2006/08/wdp/scan"
TRANSFER_GET = "http://schemas.xmlsoap.org/ws/2004/09/transfer/Get"
ANONIMO = f"{WSA}/role/anonymous"
CAMINHO_PADRAO = "/WebServices/Device"  # onde a Brother (e outros) atende sem ser sondada
FORMATOS = ("jfif", "exif")  # JPEG; a lista de tipos aceitos é a da SEG-02
LARGURA_A4, ALTURA_A4 = 8268, 11693  # milésimos de polegada
FONTE = {"vidro": "Platen", "alimentador": "ADF"}
OCUPADO = ("NotAcceptingJobs", "TemporaryError", "Busy", "DeviceBusy")
SEM_IMAGEM = ("NoImagesAvailable", "NoMedia", "MediaEmpty", "JobIdNotFound")


def escape(texto: str) -> str:
    """Texto dentro de elemento XML: &, < e >."""
    return _escapar(texto, quote=False)


def envelope(para: str, acao: str, corpo: str = "") -> bytes:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        f'<soap:Envelope xmlns:soap="{SOAP}" xmlns:wsa="{WSA}" xmlns:sca="{SCA}">'
        f"<soap:Header><wsa:To>{escape(para)}</wsa:To><wsa:Action>{escape(acao)}</wsa:Action>"
        f"<wsa:MessageID>urn:uuid:{uuid.uuid4()}</wsa:MessageID>"
        f"<wsa:ReplyTo><wsa:Address>{ANONIMO}</wsa:Address></wsa:ReplyTo></soap:Header>"
        f"<soap:Body>{corpo}</soap:Body></soap:Envelope>"
    ).encode()


def _falha(corpo: bytes, padrao: str) -> FalhaScanner:
    """O SOAP Fault vira um código do scanner pelo subcódigo (WS-Scan §9)."""
    try:
        raiz = ler_xml(corpo)
    except FalhaScanner:
        return FalhaScanner(padrao)
    codigos = " ".join((v.text or "") for v in todos(raiz, "Value"))
    if any(c in codigos for c in OCUPADO):
        return FalhaScanner("ocupado")
    if any(c in codigos for c in SEM_IMAGEM):
        return FalhaScanner("sem_papel")
    return FalhaScanner(padrao)


def _post(cliente: httpx.Client, url: str, acao: str, corpo: str, limite: int, tempo: float) -> tuple[str, bytes]:
    try:
        with cliente.stream("POST", url, content=envelope(url, acao, corpo), timeout=tempo,
                            headers={"Content-Type": "application/soap+xml; charset=utf-8"}) as resposta:  # fmt: skip
            conteudo = ler_limitado(resposta, limite)
            tipo = resposta.headers.get("content-type", "")
            if resposta.status_code != 200:
                raise _falha(conteudo, "falha")
            return tipo, conteudo
    except httpx.TimeoutException as erro:
        raise FalhaScanner("indisponivel") from erro
    except httpx.HTTPError as erro:
        raise FalhaScanner("indisponivel") from erro


def descrever(cliente: httpx.Client, rede: Rede, url: str) -> Aparelho | None:
    """O aparelho atrás dos metadados de `url`, se ele hospeda o serviço de digitalização. `None` se não hospeda, não
    responde ou não fala WSD."""
    host = httpx.URL(url).host
    try:
        _, conteudo = _post(cliente, url, TRANSFER_GET, "", RESPOSTA_MAXIMA, TEMPO_RESPOSTA)
        raiz = ler_xml(conteudo)
    except FalhaScanner:
        return None
    if not any("ScannerServiceType" in (t.text or "") for h in todos(raiz, "Hosted") for t in todos(h, "Types")):
        return None
    hosts = todos(raiz, "Host")
    uuid_ = texto(hosts[0], "Address") if hosts else None
    fabricante, modelo = texto(raiz, "Manufacturer"), texto(raiz, "ModelName")
    nome = " ".join(p for p in (fabricante, modelo) if p) or None
    endereco = rede.no_host(url, host)
    if endereco is None:
        return None
    return Aparelho(identidade(uuid_, texto(raiz, "SerialNumber"), endereco), "wsd", endereco, nome)


def servico_de_digitalizacao(cliente: httpx.Client, rede: Rede, url: str) -> str:
    """O endereço do `ScannerService`, no IP do aparelho (o que ele anuncia pode ser um nome ou outro IP)."""
    host = httpx.URL(url).host
    _, conteudo = _post(cliente, url, TRANSFER_GET, "", RESPOSTA_MAXIMA, TEMPO_RESPOSTA)
    raiz = ler_xml(conteudo)
    for hospedado in todos(raiz, "Hosted"):
        if any("ScannerServiceType" in (t.text or "") for t in todos(hospedado, "Types")):
            endereco = texto(hospedado, "Address")
            servico = rede.no_host(endereco, host) if endereco else None
            if servico is not None:
                return servico
    raise FalhaScanner("indisponivel")


def _ticket(papel: Papel, formato: str, cor: str) -> str:
    imagens = 1 if papel == "vidro" else 0  # 0: todas as folhas do alimentador
    return (
        "<sca:CreateScanJobRequest><sca:ScanTicket><sca:JobDescription><sca:JobName>SAR</sca:JobName>"
        "<sca:JobOriginatingUserName>SAR</sca:JobOriginatingUserName></sca:JobDescription>"
        f"<sca:DocumentParameters><sca:Format>{formato}</sca:Format><sca:ImagesToTransfer>{imagens}</sca:ImagesToTransfer>"
        f"<sca:InputSource>{FONTE[papel]}</sca:InputSource>"
        f"<sca:InputSize><sca:InputMediaSize><sca:Width>{LARGURA_A4}</sca:Width><sca:Height>{ALTURA_A4}</sca:Height>"
        "</sca:InputMediaSize></sca:InputSize>"
        f"<sca:MediaSides><sca:MediaFront><sca:ColorProcessing>{cor}</sca:ColorProcessing>"
        "<sca:Resolution><sca:Width>300</sca:Width><sca:Height>300</sca:Height></sca:Resolution></sca:MediaFront>"
        "</sca:MediaSides></sca:DocumentParameters></sca:ScanTicket></sca:CreateScanJobRequest>"
    )


ELEMENTOS = (
    "<sca:GetScannerElementsRequest><sca:RequestedElements><sca:Name>sca:ScannerConfiguration</sca:Name>"
    "<sca:Name>sca:ScannerStatus</sca:Name></sca:RequestedElements></sca:GetScannerElementsRequest>"
)


def _paginas_da_resposta(tipo: str, corpo: bytes) -> list[bytes]:
    if "multipart" not in tipo.lower():
        return []
    return [conteudo for t, conteudo in partes_multipart(tipo, corpo) if conteudo and "xml" not in t]


def digitalizar(cliente: httpx.Client, rede: Rede, url: str, papel: Papel) -> Iterator[bytes]:
    """As páginas, uma a uma, à medida que o aparelho as entrega. Nada é gravado em disco (SEG-28)."""
    servico = servico_de_digitalizacao(cliente, rede, url)
    _, conteudo = _post(cliente, servico, f"{SCA}/GetScannerElements", ELEMENTOS, RESPOSTA_MAXIMA, TEMPO_RESPOSTA)
    elementos = ler_xml(conteudo)
    estado = texto(elementos, "ScannerState")
    if estado == "Stopped":
        raise FalhaScanner("indisponivel")
    if estado == "Processing":
        raise FalhaScanner("ocupado")
    if not todos(elementos, FONTE[papel]):
        raise FalhaScanner("papel")
    formatos = {(f.text or "").strip() for f in todos(elementos, "FormatValue")}
    formato = next((f for f in FORMATOS if f in formatos), None)
    if formato is None:
        raise FalhaScanner("formato")
    cores = {(c.text or "").strip() for c in todos(elementos, "ColorEntry")}
    cor = "Grayscale8" if "Grayscale8" in cores or not cores else "RGB24"  # a reconstrução passa a cinza (§8.3)

    _, conteudo = _post(cliente, servico, f"{SCA}/CreateScanJob", _ticket(papel, formato, cor), RESPOSTA_MAXIMA,
                        TEMPO_RESPOSTA)  # fmt: skip
    trabalho = ler_xml(conteudo)
    job_id, job_token = texto(trabalho, "JobId"), texto(trabalho, "JobToken")
    if not job_id or not job_token:
        raise FalhaScanner("falha")

    entregues = 0
    for numero in range(1, PAGINAS_MAXIMAS + 1):
        pedido = (
            f"<sca:RetrieveImageRequest><sca:JobId>{escape(job_id)}</sca:JobId><sca:JobToken>{escape(job_token)}"
            f"</sca:JobToken><sca:DocumentDescription><sca:DocumentName>p{numero}</sca:DocumentName>"
            "</sca:DocumentDescription></sca:RetrieveImageRequest>"
        )
        try:
            tipo, corpo = _post(cliente, servico, f"{SCA}/RetrieveImage", pedido, PAGINA_MAXIMA, TEMPO_PAGINA)
        except FalhaScanner as falha:
            if entregues and falha.codigo == "sem_papel":
                return  # o alimentador acabou
            raise
        paginas = _paginas_da_resposta(tipo, corpo)
        if not paginas:
            if entregues:
                return
            raise FalhaScanner("sem_papel")
        for pagina in paginas:
            entregues += 1
            yield pagina
        if papel == "vidro":
            return
    raise FalhaScanner("falha")
