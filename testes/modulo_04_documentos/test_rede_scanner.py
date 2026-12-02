"""Clientes WSD e eSCL e busca na rede (DD-122), contra o scanner falso no loopback. Sem banco.
CT-DOC-11 a CT-DOC-13 (revistos para a digitalização pelo servidor)."""

from __future__ import annotations

import json
import logging

import pytest

from sar.modulo_04_documentos.rede import escl, wsd
from sar.modulo_04_documentos.rede.busca import BuscaRede
from sar.modulo_04_documentos.rede.comum import FalhaScanner, Rede, ler_xml, novo_cliente, partes_multipart, texto
from sar.nucleo.logs import FormatadorJson
from testes.apoio import corpus
from testes.apoio.scanner_rede import UUID_ESCL, UUID_WSD, Comportamento, scanner_falso

LOOPBACK = Rede("127.0.0.1/32")


def _paginas(n: int) -> list[bytes]:
    return [corpus.em_formato(corpus.pagina_ficticia(i), "JPEG") for i in range(1, n + 1)]


# ------------------------------------------------------------------ faixa da rede e cuidados com o que vem dela
@pytest.mark.requisito("DD-122")
def test_rede_so_privada_e_no_maximo_256_enderecos() -> None:
    for invalida in ("8.8.8.0/24", "192.168.0.0/16", "fe80::/64", "qualquer"):
        with pytest.raises(ValueError):
            Rede(invalida)
    rede = Rede("192.168.0.77/24")  # o TI pode colar o IP do servidor com a máscara
    assert str(rede) == "192.168.0.0/24" and len(rede.hosts()) == 254
    assert rede.contem("192.168.0.134") and not rede.contem("192.168.1.134") and not rede.contem("impressora")


@pytest.mark.requisito("CT-DOC-11", "DD-122")
def test_endereco_anunciado_vira_o_ip_de_onde_veio_a_resposta() -> None:
    rede = Rede("192.168.0.0/24")
    anunciado = "http://BRW849E5698208E:80/WebServices/ScannerService"
    assert rede.no_host(anunciado, "192.168.0.134") == "http://192.168.0.134:80/WebServices/ScannerService"
    assert rede.no_host(anunciado, "10.0.0.9") is None  # resposta de fora da faixa: ignorada
    assert rede.no_host("https://192.168.0.134/eSCL", "192.168.0.134") is None  # só HTTP
    assert rede.no_host("file:///etc/passwd", "192.168.0.134") is None
    assert not rede.permitida("http://usuario@192.168.0.134/") and rede.permitida("http://192.168.0.134:8080/eSCL")


@pytest.mark.requisito("DD-122")
def test_xml_do_aparelho_sem_entidades_externas() -> None:
    hostil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///c:/windows/win.ini">]><x><y>&e;</y></x>'
    assert texto(ler_xml(hostil), "y") is None
    with pytest.raises(FalhaScanner):
        ler_xml(b"<nao-fecha>")


def test_multipart_do_mtom() -> None:
    corpo = (b"--b1\r\nContent-Type: application/xop+xml\r\n\r\n<soap/>\r\n"
             b"--b1\r\nContent-Type: application/binary\r\n\r\n\xff\xd8\r\n\xff\xd9\r\n--b1--\r\n")  # fmt: skip
    partes = list(partes_multipart('multipart/related; type="application/xop+xml"; boundary="b1"', corpo))
    assert partes == [("application/xop+xml", b"<soap/>"), ("application/binary", b"\xff\xd8\r\n\xff\xd9")]
    assert list(partes_multipart("multipart/related", corpo)) == []


# ------------------------------------------------------------------ WSD
@pytest.mark.requisito("CT-DOC-12", "CT-DOC-13", "DD-122", "DD-78", "SEG-28")
def test_wsd_alimentador_entrega_cada_pagina_em_memoria() -> None:
    paginas = _paginas(3)
    with scanner_falso("wsd", Comportamento(paginas)) as falso, novo_cliente() as cliente:
        aparelho = wsd.descrever(cliente, LOOPBACK, falso.endereco)
        assert aparelho is not None
        assert (aparelho.identidade, aparelho.protocolo, aparelho.modelo) == (UUID_WSD, "wsd", "Brother DCP-L2540DW")
        recebidas = list(wsd.digitalizar(cliente, LOOPBACK, aparelho.endereco, "alimentador"))
    assert recebidas == paginas
    [ticket] = falso.c.tickets
    for trecho in ("<sca:InputSource>ADF</sca:InputSource>", "<sca:Format>exif</sca:Format>",
                   "<sca:ColorProcessing>Grayscale8</sca:ColorProcessing>", "<sca:Width>300</sca:Width>",
                   "<sca:ImagesToTransfer>0</sca:ImagesToTransfer>"):  # fmt: skip
        assert trecho in ticket
    assert falso.c.acoes == ["Get", "Get", "GetScannerElements", "CreateScanJob", *["RetrieveImage"] * 4]


@pytest.mark.requisito("CT-DOC-13", "DD-122")
def test_wsd_vidro_uma_folha_e_erros_do_aparelho() -> None:
    with scanner_falso("wsd", Comportamento(_paginas(2))) as falso, novo_cliente() as cliente:
        assert len(list(wsd.digitalizar(cliente, LOOPBACK, falso.endereco, "vidro"))) == 1
        assert "<sca:InputSource>Platen</sca:InputSource>" in falso.c.tickets[0]

    casos = [
        (Comportamento([]), "sem_papel"),
        (Comportamento(_paginas(1), falha_criar="ServerErrorNotAcceptingJobs"), "ocupado"),
        (Comportamento(_paginas(1), estado="Stopped"), "indisponivel"),
        (Comportamento(_paginas(1), estado="Processing"), "ocupado"),
        (Comportamento(_paginas(1), fontes=("vidro",)), "papel"),
        (Comportamento(_paginas(2), falha_na_pagina=2), "falha"),
    ]
    for comportamento, codigo in casos:
        with scanner_falso("wsd", comportamento) as falso, novo_cliente() as cliente:
            with pytest.raises(FalhaScanner) as erro:
                list(wsd.digitalizar(cliente, LOOPBACK, falso.endereco, "alimentador"))
            assert erro.value.codigo == codigo, comportamento


@pytest.mark.requisito("CT-DOC-11", "DD-122")
def test_wsd_servico_anunciado_fora_da_faixa_nao_e_contatado() -> None:
    with scanner_falso("wsd", Comportamento(_paginas(1))) as falso, novo_cliente() as cliente:
        assert wsd.descrever(cliente, Rede("192.168.0.0/24"), falso.endereco) is None
        assert falso.c.acoes == ["Get"]  # respondeu, mas de fora da faixa: o SAR não segue


# ------------------------------------------------------------------ eSCL
@pytest.mark.requisito("CT-DOC-12", "CT-DOC-13", "DD-122", "DD-78", "SEG-28")
def test_escl_alimentador_espera_a_folha_passar() -> None:
    paginas = _paginas(2)
    esperas: list[float] = []
    with scanner_falso("escl", Comportamento(paginas)) as falso, novo_cliente() as cliente:
        aparelho = escl.descrever(cliente, LOOPBACK, falso.endereco)
        assert aparelho is not None
        assert (aparelho.identidade, aparelho.modelo) == (f"urn:uuid:{UUID_ESCL}", "HP LaserJet Falsa")
        recebidas = list(escl.digitalizar(cliente, LOOPBACK, aparelho.endereco, "alimentador", esperas.append))
    assert recebidas == paginas and len(esperas) == 2  # um 503 antes de cada página
    [ticket] = falso.c.tickets
    for trecho in (
        "<pwg:InputSource>Feeder</pwg:InputSource>",
        "<scan:ColorMode>Grayscale8</scan:ColorMode>",
        "<scan:XResolution>300</scan:XResolution>",
        "<pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat>",
    ):
        assert trecho in ticket  # fmt: skip


@pytest.mark.requisito("CT-DOC-11", "CT-DOC-13", "DD-122")
def test_escl_erros_e_trabalho_em_outro_endereco() -> None:
    casos = [
        (Comportamento([]), "sem_papel"),  # o estado do alimentador já diz que está vazio
        (Comportamento(_paginas(1), falha_criar="503"), "ocupado"),
        (Comportamento(_paginas(1), estado="Down"), "indisponivel"),
        (Comportamento(_paginas(1), local_trabalho="http://192.0.2.10/eSCL/ScanJobs/1"), "falha"),
        (Comportamento(_paginas(2), falha_na_pagina=2), "falha"),
    ]
    for comportamento, codigo in casos:
        with scanner_falso("escl", comportamento) as falso, novo_cliente() as cliente:
            with pytest.raises(FalhaScanner) as erro:
                list(escl.digitalizar(cliente, LOOPBACK, falso.endereco, "alimentador", lambda _s: None))
            assert erro.value.codigo == codigo, comportamento
            assert not any("192.0.2.10" in a for a in falso.c.acoes)


# ------------------------------------------------------------------ busca
@pytest.mark.requisito("DD-122")
def test_busca_acha_os_dois_protocolos_sem_configurar_o_aparelho() -> None:
    with (
        scanner_falso("wsd", Comportamento(_paginas(1))) as brother,
        scanner_falso("escl", Comportamento(_paginas(1))) as outro,
    ):
        busca = BuscaRede(LOOPBACK, portas=(brother.porta, outro.porta), sondar=False)
        achados = {a.identidade: a for a in busca.procurar()}
    # mesmo IP, portas diferentes: um aparelho por endereço; o eSCL vence quando os dois respondem no mesmo host
    assert len(achados) == 1
    [aparelho] = achados.values()
    assert aparelho.protocolo == "escl" and aparelho.endereco == outro.endereco


@pytest.mark.requisito("DD-122", "DD-81", "RNF-624")
def test_log_da_busca_e_so_codigo_sem_endereco(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    formatador = FormatadorJson("web")
    with scanner_falso("wsd", Comportamento(_paginas(1))) as falso:
        BuscaRede(LOOPBACK, portas=(falso.porta,), sondar=False).procurar()
    [registro] = [r for r in caplog.records if r.name.startswith("sar.")]
    linha = json.loads(formatador.format(registro))
    assert linha["evento"] == "documento.scanner.busca" and linha["resultado"] == "1"
    assert "127.0.0.1" not in json.dumps(linha) and str(falso.porta) not in json.dumps(linha)


@pytest.mark.requisito("DD-122")
def test_busca_wsd_e_conferencia_do_endereco_guardado() -> None:
    with scanner_falso("wsd", Comportamento(_paginas(2))) as falso:
        busca = BuscaRede(LOOPBACK, portas=(falso.porta,), sondar=False)
        [aparelho] = busca.procurar()
        assert aparelho.endereco == falso.endereco and aparelho.host == "127.0.0.1"
        assert busca.descrever("wsd", aparelho.endereco) == aparelho
        assert busca.descrever("wsd", "http://192.168.0.134/WebServices/Device") is None  # fora da faixa
        assert len(list(busca.digitalizar(aparelho, "alimentador"))) == 2
    assert busca.descrever("wsd", aparelho.endereco) is None  # desligado
    assert BuscaRede(LOOPBACK, portas=(falso.porta,), sondar=False).procurar() == []
