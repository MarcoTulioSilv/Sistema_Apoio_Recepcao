"""Scanners da rede com o banco (DD-122): apelidos, captura pelo servidor alimentando a ingestão do §8.3, falhas e
aparelho que mudou de endereço. O scanner é o falso do loopback. CT-DOC-11, CT-DOC-13, CT-DOC-14, CT-DOC-15."""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from sar.modulo_01_acesso.servicos import ServicoAuditoria
from sar.modulo_04_documentos.contrato import EstadoIngestao, IngestaoAberta
from sar.modulo_04_documentos.rede.busca import BuscaRede
from sar.modulo_04_documentos.rede.comum import Rede
from sar.modulo_04_documentos.scanners import ServicoScanners
from sar.nucleo.contexto import Contexto, Perfil
from sar.nucleo.erros import AcessoNegado, NaoEncontrado, RegraViolada
from testes.apoio import corpus
from testes.apoio.cadastro import AGORA, INICIO, dados_completos, pessoa
from testes.apoio.cadastro import montar as montar_cadastro
from testes.apoio.documentos import Documentos, montar
from testes.apoio.fabrica import Fabrica
from testes.apoio.relogio_controlado import RelogioControlado
from testes.apoio.scanner_rede import UUID_WSD, Comportamento, ScannerFalso, scanner_falso

pytestmark = pytest.mark.integracao


@pytest.fixture
def docs(
    cadastro_zerado: dict[str, int], engine_web: Engine, engine_worker: Engine, tmp_path: Path
) -> Iterator[Documentos]:
    yield montar(engine_web, engine_worker, tmp_path, RelogioControlado(AGORA))


@pytest.fixture
def paciente(cadastro_zerado: dict[str, int], engine_web: Engine, fabrica: Fabrica) -> int:
    return montar_cadastro(engine_web).pacientes.criar(pessoa(cadastro_zerado), dados_completos(fabrica), INICIO)


def _servico(docs: Documentos, *falsos: ScannerFalso) -> ServicoScanners:
    busca = BuscaRede(Rede("127.0.0.1/32"), portas=tuple(f.porta for f in falsos), sondar=False)
    return ServicoScanners(docs.executar, ServicoAuditoria(), docs.ingestao, busca)


def _paginas(n: int) -> list[bytes]:
    return [corpus.em_formato(corpus.pagina_ficticia(i), "JPEG") for i in range(1, n + 1)]


def _abrir(docs: Documentos, ids: dict[str, int], paciente: int) -> IngestaoAberta:
    return docs.ingestao.abrir(pessoa(ids), paciente, "declaracao_troca", "scanner")


def _admin(ids: dict[str, int]) -> Contexto:
    return pessoa(ids, "admin", Perfil.ADMINISTRACAO)


# ------------------------------------------------------------------ busca e apelidos
@pytest.mark.requisito("CT-DOC-15", "DD-122")
def test_apelido_na_primeira_escolha_e_lista_dos_conhecidos(
    docs: Documentos, cadastro_zerado: dict[str, int], engine_migracao: Engine
) -> None:
    ids = cadastro_zerado
    with scanner_falso("wsd", Comportamento(_paginas(1))) as falso:
        scanners = _servico(docs, falso)
        assert scanners.conhecidos(pessoa(ids)) == []
        [novo] = scanners.procurar(pessoa(ids))
        assert (novo.id, novo.apelido, novo.identidade, novo.encontrado) == (None, None, UUID_WSD, True)

        escolhido = scanners.apelidar(pessoa(ids), novo.identidade, "  Recepção   balcão ")
        assert escolhido.apelido == "Recepção balcão" and escolhido.id is not None
        [visto] = scanners.procurar(pessoa(ids))
        assert (visto.id, visto.apelido, visto.encontrado) == (escolhido.id, "Recepção balcão", True)

        renomeado = scanners.apelidar(pessoa(ids), novo.identidade, "Balcão")
        assert renomeado.id == escolhido.id
        assert [s.apelido for s in scanners.conhecidos(pessoa(ids))] == ["Balcão"]
        assert scanners.conhecidos(pessoa(ids))[0].encontrado is None  # sem procurar

    [desligado] = scanners.procurar(pessoa(ids))  # o aparelho saiu da rede: continua na lista, não encontrado
    assert (desligado.apelido, desligado.encontrado) == ("Balcão", False)
    with engine_migracao.connect() as c:
        alteracoes = c.execute(text("SELECT alteracoes FROM auditoria WHERE operacao = 'documento.scanner.apelidar'"
                                    " ORDER BY id")).scalars().all()  # fmt: skip
    assert len(alteracoes) == 2 and "Balcão" in str(alteracoes[1])


@pytest.mark.requisito("CT-DOC-15", "DD-122")
def test_apelido_validado_unico_e_so_de_aparelho_encontrado(docs: Documentos, cadastro_zerado: dict[str, int]) -> None:
    ids = cadastro_zerado
    with (
        scanner_falso("wsd", Comportamento(_paginas(1))) as um,
        scanner_falso("escl", Comportamento(_paginas(1))) as outro,
    ):
        scanners = _servico(docs, um)
        [aparelho] = scanners.procurar(pessoa(ids))
        for invalido in ("", "   ", "x" * 41):
            with pytest.raises(RegraViolada, match=r"scanner\.apelido"):
                scanners.apelidar(pessoa(ids), aparelho.identidade, invalido)
        with pytest.raises(RegraViolada, match=r"scanner\.nao_encontrado"):
            scanners.apelidar(pessoa(ids), "urn:uuid:inventado", "Inventado")
        scanners.apelidar(pessoa(ids), aparelho.identidade, "Recepção")

        segundo = _servico(docs, outro)
        [novo] = [s for s in segundo.procurar(pessoa(ids)) if s.id is None]
        with pytest.raises(RegraViolada, match=r"scanner\.apelido_repetido"):
            segundo.apelidar(pessoa(ids), novo.identidade, "RECEPCAO")  # sem diferença de caixa e acento


@pytest.mark.requisito("DD-122")
def test_permissoes_e_remocao(docs: Documentos, cadastro_zerado: dict[str, int]) -> None:
    ids = cadastro_zerado
    ti = pessoa(ids, "ti", Perfil.TI)
    enfermagem = pessoa(ids, "enfermagem", Perfil.ENFERMAGEM)
    with scanner_falso("wsd", Comportamento(_paginas(1))) as falso:
        scanners = _servico(docs, falso)
        for chamada in (lambda: scanners.procurar(ti), lambda: scanners.apelidar(ti, "x", "y"),
                        lambda: scanners.digitalizar(ti, 1, "vidro", "0" * 32, "x"),
                        lambda: scanners.conhecidos(enfermagem), lambda: scanners.remover(enfermagem, 1)):  # fmt: skip
            with pytest.raises(AcessoNegado):
                chamada()
        for quem in (pessoa(ids), ti, _admin(ids)):  # recepção, TI e administração removem
            [aparelho] = scanners.procurar(pessoa(ids))
            escolhido = scanners.apelidar(pessoa(ids), aparelho.identidade, "Antiga")
            assert escolhido.id is not None
            assert [s.id for s in scanners.conhecidos(quem)] == [escolhido.id]
            scanners.remover(quem, escolhido.id)
            assert scanners.conhecidos(pessoa(ids)) == []
            with pytest.raises(NaoEncontrado):
                scanners.remover(quem, escolhido.id)


def test_sem_rede_configurada(docs: Documentos, cadastro_zerado: dict[str, int]) -> None:
    scanners = ServicoScanners(docs.executar, ServicoAuditoria(), docs.ingestao, None)
    assert scanners.conhecidos(pessoa(cadastro_zerado)) == []
    with pytest.raises(RegraViolada, match=r"scanner\.rede"):
        scanners.procurar(pessoa(cadastro_zerado))


# ------------------------------------------------------------------ captura pelo servidor
@pytest.mark.requisito("CT-DOC-12", "CT-DOC-13", "DD-122", "SEG-28")
def test_captura_pelo_servidor_entra_na_ingestao_e_segue_ao_worker(
    docs: Documentos, paciente: int, cadastro_zerado: dict[str, int], sem_tesseract: None
) -> None:
    ids = cadastro_zerado
    with scanner_falso("wsd", Comportamento(_paginas(3))) as falso:
        scanners = _servico(docs, falso)
        [aparelho] = scanners.procurar(pessoa(ids))
        escolhido = scanners.apelidar(pessoa(ids), aparelho.identidade, "Recepção")
        assert escolhido.id is not None
        aberta = _abrir(docs, ids, paciente)
        assert scanners.digitalizar(pessoa(ids), escolhido.id, "alimentador", aberta.id, aberta.token) == 3
    situacao = docs.ingestao.situacao(pessoa(ids), aberta.id)
    assert situacao.estado is EstadoIngestao.RECEBIDA and situacao.paginas == 3
    assert docs.worker.processar_proxima()  # JPEG do aparelho passa pela validação e pela reconstrução (§8.3)
    assert docs.ingestao.situacao(pessoa(ids), aberta.id).estado is EstadoIngestao.AGUARDANDO_CONFERENCIA
    with pytest.raises(AcessoNegado):  # o token deixou de valer com a conclusão
        docs.ingestao.receber_pagina(aberta.id, aberta.token, 4, io.BytesIO(b"x"))


@pytest.mark.requisito("CT-DOC-13", "DD-122")
def test_sem_papel_cancela_e_a_tentativa_seguinte_abre_outra(
    docs: Documentos, paciente: int, cadastro_zerado: dict[str, int]
) -> None:
    ids = cadastro_zerado
    comportamento = Comportamento([])
    with scanner_falso("wsd", comportamento) as falso:
        scanners = _servico(docs, falso)
        [aparelho] = scanners.procurar(pessoa(ids))
        escolhido = scanners.apelidar(pessoa(ids), aparelho.identidade, "Recepção")
        assert escolhido.id is not None
        primeira = _abrir(docs, ids, paciente)
        with pytest.raises(RegraViolada, match=r"scanner\.sem_papel"):
            scanners.digitalizar(pessoa(ids), escolhido.id, "alimentador", primeira.id, primeira.token)
        assert docs.ingestao.situacao(pessoa(ids), primeira.id).estado is EstadoIngestao.CANCELADA
        comportamento.paginas = _paginas(1)  # a recepcionista pôs o papel
        segunda = _abrir(docs, ids, paciente)
        with pytest.raises(RegraViolada, match=r"scanner\.papel"):
            scanners.digitalizar(pessoa(ids), escolhido.id, "gaveta", segunda.id, segunda.token)
        assert scanners.digitalizar(pessoa(ids), escolhido.id, "vidro", segunda.id, segunda.token) == 1
    assert docs.ingestao.situacao(pessoa(ids), segunda.id).estado is EstadoIngestao.RECEBIDA
    assert scanners.conhecidos(pessoa(ids))[0].visto_em is not None


@pytest.mark.requisito("CT-DOC-14", "DD-122")
def test_falha_no_meio_cancela_sem_pagina_faltando_em_silencio(
    docs: Documentos, paciente: int, cadastro_zerado: dict[str, int]
) -> None:
    ids = cadastro_zerado
    with scanner_falso("wsd", Comportamento(_paginas(3), falha_na_pagina=2)) as falso:
        scanners = _servico(docs, falso)
        [aparelho] = scanners.procurar(pessoa(ids))
        escolhido = scanners.apelidar(pessoa(ids), aparelho.identidade, "Recepção")
        assert escolhido.id is not None
        aberta = _abrir(docs, ids, paciente)
        with pytest.raises(RegraViolada, match=r"scanner\.falha"):
            scanners.digitalizar(pessoa(ids), escolhido.id, "alimentador", aberta.id, aberta.token)
    assert docs.ingestao.situacao(pessoa(ids), aberta.id).estado is EstadoIngestao.CANCELADA
    assert docs.quarentena.ingestoes() == []  # a primeira página saiu da quarentena


@pytest.mark.requisito("CT-DOC-11", "CT-DOC-14", "DD-122")
def test_aparelho_que_mudou_de_endereco_e_reencontrado_pela_identidade(
    docs: Documentos, paciente: int, cadastro_zerado: dict[str, int], engine_migracao: Engine
) -> None:
    ids = cadastro_zerado
    antes = ScannerFalso("wsd", Comportamento(_paginas(1))).iniciar()
    depois = ScannerFalso("wsd", Comportamento(_paginas(2))).iniciar()  # mesmo UUID, outro endereço
    try:
        scanners = _servico(docs, antes, depois)
        busca_inicial = _servico(docs, antes)
        [aparelho] = busca_inicial.procurar(pessoa(ids))
        escolhido = busca_inicial.apelidar(pessoa(ids), aparelho.identidade, "Recepção")
        assert escolhido.id is not None
        antes.parar()  # o DHCP deu outro IP, ou passou do Wi-Fi ao cabo
        aberta = _abrir(docs, ids, paciente)
        assert scanners.digitalizar(pessoa(ids), escolhido.id, "alimentador", aberta.id, aberta.token) == 2
        with engine_migracao.connect() as c:
            endereco = c.execute(text("SELECT endereco FROM scanner WHERE id = :i"), {"i": escolhido.id}).scalar()
        assert endereco == depois.endereco
    finally:
        depois.parar()


@pytest.mark.requisito("CT-DOC-11", "DD-122")
def test_outro_aparelho_no_endereco_guardado_nao_e_usado(
    docs: Documentos, paciente: int, cadastro_zerado: dict[str, int]
) -> None:
    ids = cadastro_zerado
    with scanner_falso("wsd", Comportamento(_paginas(1))) as falso:
        scanners = _servico(docs, falso)
        [aparelho] = scanners.procurar(pessoa(ids))
        escolhido = scanners.apelidar(pessoa(ids), aparelho.identidade, "Recepção")
        assert escolhido.id is not None
        falso.c.identidade = "urn:uuid:00000000-0000-0000-0000-000000000001"  # o IP foi parar em outro aparelho
        aberta = _abrir(docs, ids, paciente)
        with pytest.raises(RegraViolada, match=r"scanner\.indisponivel"):
            scanners.digitalizar(pessoa(ids), escolhido.id, "vidro", aberta.id, aberta.token)
        assert "CreateScanJob" not in falso.c.acoes
    assert docs.ingestao.situacao(pessoa(ids), aberta.id).estado is EstadoIngestao.CANCELADA
