"""Scanner da rede pela web, com o banco de testes e o scanner falso no loopback (DD-122, §8.5): busca na tela de
digitalizar sem endereço de rede, apelido na primeira escolha, captura pelo servidor, cookie do último scanner e a tela
"Scanners" (renomear e remover, por perfil)."""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Engine

from sar.modulo_04_documentos.rede.busca import BuscaRede
from sar.modulo_04_documentos.rede.comum import Rede
from testes.apoio import corpus
from testes.apoio.acesso import CriarUsuario
from testes.apoio.fabrica import Fabrica
from testes.apoio.scanner_rede import UUID_WSD, Comportamento, ScannerFalso
from testes.apoio.web import entrar, get, montar, post
from testes.web.test_documentos_web import abrir, novo_paciente

pytestmark = pytest.mark.integracao


def _paginas(n: int) -> list[bytes]:
    return [corpus.em_formato(corpus.pagina_ficticia(i), "JPEG") for i in range(1, n + 1)]


@pytest.fixture
def falso() -> Iterator[ScannerFalso]:
    scanner = ScannerFalso("wsd", Comportamento(_paginas(2))).iniciar()
    yield scanner
    scanner.parar()


@pytest.fixture
def app(engine_web: Engine, criar_usuario: CriarUsuario, cadastro_zerado: dict[str, int], falso: ScannerFalso) -> Flask:
    busca = BuscaRede(Rede("127.0.0.1/32"), portas=(falso.porta,), sondar=False)
    return montar(engine_web, busca_scanners=busca)


def cliente(app: Flask, criar_usuario: CriarUsuario, perfil: str) -> FlaskClient:
    login = f"webscn_{perfil[:6]}"
    criar_usuario(login, perfil=perfil)
    c = app.test_client()
    assert entrar(c, login).status_code == 302
    return c


def _escolher(c: FlaskClient, apelido: str = "Recepção") -> int:
    """Procura e dá o apelido ao aparelho achado, como a tela faz na primeira escolha."""
    opcoes = post(c, "/documentos/scanners/procurar", {}).get_data(as_text=True)
    assert f'value="{UUID_WSD}"' in opcoes
    gravado = post(c, "/documentos/scanners/apelidar", {"identidade": UUID_WSD, "apelido": apelido})
    assert gravado.status_code == 200, gravado.get_data(as_text=True)
    scanner_id: int = gravado.get_json()["id"]
    return scanner_id


@pytest.mark.requisito("CT-DOC-11", "CT-DOC-12", "CT-DOC-15", "CT-DOC-16", "DD-122", "RNF-611")
def test_procurar_apelidar_digitalizar_e_lembrar_o_scanner(
    app: Flask, criar_usuario: CriarUsuario, fabrica: Fabrica, falso: ScannerFalso
) -> None:
    recepcao = cliente(app, criar_usuario, "recepcao")
    pid, _ = novo_paciente(recepcao, fabrica)
    tela = get(recepcao, f"/documentos/digitalizar/{pid}").get_data(as_text=True)
    assert "Nenhum scanner foi escolhido ainda" in tela and "Procurar scanners" in tela

    opcoes = post(recepcao, "/documentos/scanners/procurar", {}).get_data(as_text=True)
    assert "Brother DCP-L2540DW" in opcoes and "data-novo" in opcoes and "Novo" in opcoes
    assert "127.0.0.1" not in opcoes and str(falso.porta) not in opcoes  # nenhum endereço de rede na tela
    recusado = post(recepcao, "/documentos/scanners/apelidar", {"identidade": UUID_WSD, "apelido": " "})
    assert recusado.status_code == 422 and "apelido" in recusado.get_json()["erro"]
    scanner_id = _escolher(recepcao)

    ingestao = abrir(recepcao, pid)
    assert ingestao["digitalizar"] == f"/documentos/ingestoes/{ingestao['id']}/digitalizar"
    feita = post(recepcao, ingestao["digitalizar"],
                 {"scanner": str(scanner_id), "papel": "alimentador", "token": ingestao["token"]})  # fmt: skip
    assert feita.status_code == 200 and feita.get_json() == {"paginas": 2}
    cookie = feita.headers["Set-Cookie"]
    assert cookie.startswith(f"__Host-sar_scanner={scanner_id};")
    for atributo in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/", "Max-Age="):
        assert atributo in cookie
    assert "Na fila para conferir o arquivo" in get(recepcao, ingestao["situacao"]).get_data(as_text=True)

    # Na volta à tela, o último scanner usado nesta estação já vem marcado, pelo cookie.
    tela = get(recepcao, f"/documentos/digitalizar/{pid}").get_data(as_text=True)
    assert re.search(rf'value="{scanner_id}" required checked', tela) and "Recepção" in tela
    assert "Procurar de novo" in tela


@pytest.mark.requisito("CT-DOC-13", "CT-DOC-16", "DD-122")
def test_erro_do_scanner_vira_mensagem_e_cancela_a_ingestao(
    app: Flask, criar_usuario: CriarUsuario, fabrica: Fabrica, falso: ScannerFalso
) -> None:
    recepcao = cliente(app, criar_usuario, "recepcao")
    pid, _ = novo_paciente(recepcao, fabrica)
    scanner_id = _escolher(recepcao)
    falso.c.paginas = []
    ingestao = abrir(recepcao, pid)
    vazio = post(recepcao, ingestao["digitalizar"],
                 {"scanner": str(scanner_id), "papel": "alimentador", "token": ingestao["token"]})  # fmt: skip
    assert vazio.status_code == 422 and vazio.get_json()["erro"].startswith("O scanner não achou papel.")
    assert "Set-Cookie" not in vazio.headers
    assert "Cancelado" in get(recepcao, ingestao["situacao"]).get_data(as_text=True)
    sem_escolha = post(recepcao, ingestao["digitalizar"], {"scanner": "", "papel": "vidro", "token": "x"})
    assert sem_escolha.status_code == 422 and sem_escolha.get_json() == {"erro": "Escolha o scanner."}

    falso.parar()  # desligado
    opcoes = post(recepcao, "/documentos/scanners/procurar", {"scanner": str(scanner_id)}).get_data(as_text=True)
    assert "Não respondeu" in opcoes and "Nenhum scanner respondeu na rede da recepção" in opcoes
    assert re.search(rf'value="{scanner_id}" required checked', opcoes)  # a escolha da tela continua marcada


@pytest.mark.requisito("CT-DOC-16", "DD-122", "RF-1004")
def test_tela_scanners_por_perfil(app: Flask, criar_usuario: CriarUsuario) -> None:
    recepcao = cliente(app, criar_usuario, "recepcao")
    _escolher(recepcao, "Balcão 1")
    assert post(recepcao, "/documentos/scanners/999999/renomear", {"apelido": "x"}).status_code == 404
    [scanner_id] = re.findall(r'data-scanner="(\d+)"', get(recepcao, "/documentos/scanners").get_data(as_text=True))
    feito = post(recepcao, f"/documentos/scanners/{scanner_id}/renomear", {"apelido": "Recepção"})
    assert "resultado=renomeado" in feito.headers["Location"]
    assert "Apelido alterado." in get(recepcao, feito.headers["Location"]).get_data(as_text=True)

    ti = cliente(app, criar_usuario, "ti")
    inicio = get(ti, "/trilha").get_data(as_text=True)  # a tela inicial do TI (DD-128)
    assert 'href="/documentos/scanners"' in inicio
    tela = get(ti, "/documentos/scanners").get_data(as_text=True)
    assert "Recepção" in tela and "Brother DCP-L2540DW" in tela and "Renomear" not in tela  # o TI não renomeia
    assert post(ti, f"/documentos/scanners/{scanner_id}/renomear", {"apelido": "Outro"}).status_code == 403
    assert post(ti, "/documentos/scanners/procurar", {}).status_code == 403
    removido = post(ti, f"/documentos/scanners/{scanner_id}/remover", {})
    assert "resultado=removido" in removido.headers["Location"]
    assert "Nenhum scanner ganhou apelido ainda." in get(ti, removido.headers["Location"]).get_data(as_text=True)

    enfermagem = cliente(app, criar_usuario, "enfermagem")
    assert get(enfermagem, "/documentos/scanners").status_code == 403
    assert 'href="/documentos/scanners"' not in get(enfermagem, "/").get_data(as_text=True)
