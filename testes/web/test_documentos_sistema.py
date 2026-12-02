"""Documentos no navegador (DDS §8.3 a §8.6): digitalização pelo scanner falso da rede, no loopback (DD-122), foto
pela câmera falsa do Chromium, conferência e ficha, com teclado e axe-core (RNF-406) e sem erro de script (DD-09)."""

from __future__ import annotations

import re
import threading
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Browser, Page, expect
from sqlalchemy import Engine

from sar.composicao import compor_worker
from sar.modulo_04_documentos.rede.busca import BuscaRede
from sar.modulo_04_documentos.rede.comum import Rede
from sar.modulo_04_documentos.worker import ProcessadorIngestoes
from testes.apoio import corpus
from testes.apoio.acesso import CriarUsuario
from testes.apoio.cadastro import INICIO, dados_completos, pessoa
from testes.apoio.cadastro import montar as montar_cadastro
from testes.apoio.documentos import AntimalwareFalso
from testes.apoio.fabrica import Fabrica
from testes.apoio.scanner_rede import Comportamento, ScannerFalso
from testes.apoio.web import PASTAS
from testes.web.conftest import entrar_no_navegador, sem_violacao

pytestmark = pytest.mark.sistema


@pytest.fixture
def scanner() -> Iterator[ScannerFalso]:
    paginas = [corpus.em_formato(corpus.pagina_ficticia(i), "JPEG") for i in (1, 2)]
    falso = ScannerFalso("wsd", Comportamento(paginas)).iniciar()
    yield falso
    falso.parar()


@pytest.fixture
def busca_scanners(scanner: ScannerFalso) -> BuscaRede:
    """O servidor de teste procura o scanner falso no loopback (substitui a fixture do conftest)."""
    return BuscaRede(Rede("127.0.0.1/32"), portas=(scanner.porta,), sondar=False)


@pytest.fixture
def worker(engine_worker: Engine) -> ProcessadorIngestoes:
    return compor_worker(engine_worker, bytes(32), PASTAS, AntimalwareFalso(assinaturas_em=datetime.now(UTC)))


@pytest.fixture
def paciente(
    criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], engine_web: Engine, fabrica: Fabrica
) -> tuple[int, str]:
    dados = dados_completos(fabrica)
    pid = montar_cadastro(engine_web).pacientes.criar(pessoa(cadastro_zerado), dados, INICIO)
    return pid, dados.nome or ""


def _vigiar(page: Page) -> list[str]:
    erros: list[str] = []
    page.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: erros.append(str(e)))
    return erros


@pytest.fixture
def fila_do_worker(worker: ProcessadorIngestoes) -> Iterator[None]:
    """O worker consome a fila enquanto o teste roda, como o `sar worker` (DD-33)."""
    parar = threading.Event()

    def consumir() -> None:
        while not parar.is_set():
            if not worker.processar_proxima():
                parar.wait(0.2)

    threading.Thread(target=consumir, daemon=True).start()
    yield
    parar.set()


@pytest.mark.requisito("RNF-406", "RF-712", "RNF-208", "DD-122", "CT-DOC-12", "CT-DOC-15")
def test_procurar_apelidar_digitalizar_conferir_e_ver_na_ficha(
    criar_usuario: CriarUsuario, paciente: tuple[int, str], endereco: str, page: Page, fila_do_worker: None,
    sem_tesseract: None,
) -> None:  # fmt: skip
    """Primeira vez: procura, escolhe o aparelho novo pelo modelo, dá o apelido e digitaliza; o servidor aciona o
    scanner e entrega as páginas; o worker processa; a conferência abre. Na volta, o scanner já vem marcado."""
    pid, nome = paciente
    erros = _vigiar(page)
    criar_usuario("sistdoc_rec")
    entrar_no_navegador(page, endereco, "sistdoc_rec")
    page.wait_for_load_state("networkidle")  # a tela inicial termina de carregar antes de sair dela
    page.goto(f"{endereco}/pacientes/{pid}")
    page.get_by_role("link", name="Digitalizar documento").click()
    expect(page.get_by_text("Nenhum scanner foi escolhido ainda")).to_be_visible()
    expect(page.get_by_label("Apelido deste scanner")).to_be_hidden()
    sem_violacao(page)
    page.get_by_role("button", name="Procurar scanners").click()
    novo = page.get_by_role("radio", name=re.compile("Brother DCP-L2540DW"))
    expect(novo).to_be_visible()
    expect(page.get_by_role("button", name="Procurar de novo")).to_be_enabled()
    expect(page.locator("#captura")).not_to_contain_text("127.0.0.1")
    novo.check()
    page.get_by_label("Apelido deste scanner").fill("Recepção")
    sem_violacao(page)
    page.get_by_label("Tipo de documento").select_option("cartao_sus")
    page.get_by_label("No alimentador (várias folhas)").check()
    page.get_by_role("button", name="Digitalizar").click()
    conferir = page.get_by_role("link", name="Conferir agora")
    expect(conferir).to_be_visible(timeout=20000)
    sem_violacao(page)
    conferir.click()

    expect(page.get_by_role("heading", name="Conferir: Cartão do SUS")).to_be_visible()
    expect(page.locator(".destaque-paciente")).to_contain_text(nome)
    expect(page.get_by_alt_text("Página 2 de 2 do documento capturado")).to_be_visible()
    sem_violacao(page)
    page.get_by_role("button", name="Guardar o documento").click()
    expect(page.get_by_role("status")).to_contain_text("Documento guardado.")
    documentos = page.get_by_role("table", name="Documentos do paciente")
    expect(documentos).to_contain_text("Cartão do SUS")
    sem_violacao(page)
    documentos.get_by_role("link", name="Abrir Cartão do SUS").click()
    expect(page.get_by_alt_text("Cartão do SUS, página 2 de 2")).to_be_visible()
    sem_violacao(page)

    # O cookie lembra o scanner nesta estação: na volta, ele vem marcado e sem o campo de apelido.
    page.goto(f"{endereco}/documentos/digitalizar/{pid}")
    expect(page.get_by_role("radio", name=re.compile("Recepção"))).to_be_checked()
    expect(page.get_by_label("Apelido deste scanner")).to_be_hidden()
    assert erros == []


@pytest.mark.requisito("CT-DOC-11", "CT-DOC-13", "CT-DOC-16", "DD-122")
def test_scanner_desligado_avisa_a_recepcionista(
    criar_usuario: CriarUsuario, paciente: tuple[int, str], endereco: str, page: Page, scanner: ScannerFalso
) -> None:
    pid, _ = paciente
    erros = _vigiar(page)
    criar_usuario("sistdoc_sem")
    entrar_no_navegador(page, endereco, "sistdoc_sem")
    page.wait_for_load_state("networkidle")
    page.goto(f"{endereco}/documentos/digitalizar/{pid}")
    page.get_by_role("button", name="Procurar scanners").click()
    page.get_by_role("radio", name=re.compile("Brother DCP-L2540DW")).check()
    page.get_by_label("Apelido deste scanner").fill("Recepção")
    page.get_by_label("Tipo de documento").select_option("comprovante_endereco")
    scanner.parar()  # desligaram o scanner
    page.get_by_role("button", name="Digitalizar").click()
    expect(page.get_by_role("alert").filter(has_text="O scanner não respondeu")).to_be_visible(timeout=20000)
    expect(page.locator("#situacao")).to_be_empty()  # a ingestão foi cancelada; a próxima tentativa abre outra
    expect(page.get_by_role("button", name="Digitalizar")).to_be_enabled()
    page.get_by_role("button", name="Procurar de novo").click()
    expect(page.get_by_text("Nenhum scanner respondeu na rede da recepção")).to_be_visible(timeout=20000)
    expect(page.get_by_role("radio", name=re.compile("Recepção"))).to_be_checked()
    sem_violacao(page)
    assert [e for e in erros if "status of 422" not in e] == []  # o 422 da recusa é o esperado; erro de script, não


# ------------------------------------------------------------------ câmera (AD-18)
@pytest.mark.requisito("RF-711", "AD-18", "SEG-10")
def test_foto_pela_camera_ate_a_conferencia(
    criar_usuario: CriarUsuario, paciente: tuple[int, str], endereco: str, navegador: Browser,
    worker: ProcessadorIngestoes,
) -> None:  # fmt: skip
    pid, nome = paciente
    contexto = navegador.new_context(permissions=["camera"])
    page = contexto.new_page()
    erros = _vigiar(page)
    criar_usuario("sistdoc_cam")
    entrar_no_navegador(page, endereco, "sistdoc_cam")
    page.wait_for_load_state("networkidle")  # a tela inicial termina de carregar antes de sair dela
    page.goto(f"{endereco}/documentos/foto/{pid}")
    sem_violacao(page)
    page.get_by_role("button", name="Abrir a câmera").click()
    expect(page.get_by_role("status")).to_contain_text("Câmera aberta")
    page.get_by_role("button", name="Tirar a foto").click()
    expect(page.get_by_alt_text("Foto tirada, antes de enviar")).to_be_visible()
    page.get_by_role("button", name="Usar esta foto").click()
    expect(page.locator("[data-ingestao]")).to_be_visible()
    worker.processar_proxima()
    page.get_by_role("link", name="Conferir agora").click(timeout=15000)
    expect(page.locator(".destaque-paciente")).to_contain_text(nome)
    page.get_by_role("button", name="Guardar o documento").click()
    expect(page.get_by_role("table", name="Documentos do paciente")).to_contain_text("Foto do paciente")

    # Na edição em tela larga, a foto de verdade fica nas duas primeiras linhas. Antes, o tamanho próprio da imagem
    # esticava as linhas até a altura original dela.
    page.set_viewport_size({"width": 1400, "height": 900})
    page.goto(f"{endereco}/pacientes/{pid}/editar")
    foto = page.get_by_alt_text("Foto atual do paciente")
    expect(foto).to_be_visible()
    caixa = foto.bounding_box()
    topo = page.locator("label[for=nome]").bounding_box()
    base = page.locator("#nascimento").bounding_box()
    assert caixa and topo and base
    assert caixa["y"] + caixa["height"] <= base["y"] + base["height"] + 2
    assert caixa["height"] >= base["y"] + base["height"] - topo["y"] - 30  # e preenche as duas linhas
    sem_violacao(page)
    assert erros == []
    contexto.close()
