"""Validação, reconstrução e extração (DDS §8.3, etapas 3, 5 e 6): CT-DOC-01 na parte da validação, CT-DOC-03,
CT-DOC-07 na parte do texto integral e CT-DOC-08; isolamento em subprocesso (DD-35)."""

from __future__ import annotations

import io
import os
import shutil
import subprocess  # nosec B404
from pathlib import Path

import pikepdf
import pytest
from PIL import Image, ImageDraw, ImageFont

from sar.modulo_04_documentos import isolamento
from sar.modulo_04_documentos.isolamento import executar
from sar.modulo_04_documentos.processamento import (
    Limites,
    Recusa,
    campos_do_texto,
    processar,
    tipo_real,
)
from sar.nucleo import subprocesso
from testes.apoio import corpus
from testes.apoio.fabrica import Fabrica, PacienteFicticio

LIMITES = Limites(pixels_por_pagina=12_000_000, paginas=30)
CAMPOS = ("cpf", "cns", "data_nascimento")


def _recusa(funcao: object, *args: object) -> str:
    with pytest.raises(Recusa) as erro:
        funcao(*args)  # type: ignore[operator]
    return erro.value.codigo


# ------------------------------------------------------------------ validação
@pytest.mark.requisito("CT-DOC-01", "SEG-02", "SEG-03", "SEG-04", "SEG-05", "SEG-10", "SEG-12", "SEG-30", "QAS-05")
@pytest.mark.parametrize("hostil", corpus.hostis(), ids=lambda h: h.nome)
def test_corpus_hostil_recusado_com_o_motivo(hostil: corpus.Hostil) -> None:
    assert _recusa(processar, [hostil.conteudo], "scanner", CAMPOS, LIMITES, False) == hostil.motivo


@pytest.mark.requisito("SEG-03")
def test_tipo_real_pela_assinatura() -> None:
    assert tipo_real(corpus.png()) == "png" and tipo_real(corpus.jpeg()) == "jpeg"
    assert tipo_real(corpus.tiff_varias_paginas(1)) == "tiff" and tipo_real(corpus.pdf_com_texto()) == "pdf"


@pytest.mark.requisito("SEG-30")
def test_paginas_somadas_entre_arquivos_respeitam_o_limite() -> None:
    limites = Limites(pixels_por_pagina=12_000_000, paginas=3)
    assert processar([corpus.png()] * 3, "scanner", (), limites, False).paginas == 3
    assert _recusa(processar, [corpus.png()] * 2 + [corpus.tiff_varias_paginas(2)], "scanner", (), limites,
                   False) == "paginas.excedido"  # fmt: skip


# ------------------------------------------------------------------ reconstrução
def _conferir_pdfa(conteudo: bytes, paginas: int) -> None:
    with pikepdf.open(io.BytesIO(conteudo)) as pdf:
        assert len(pdf.pages) == paginas
        with pdf.open_metadata() as meta:
            assert meta["pdfaid:part"] == "2" and meta["pdfaid:conformance"] == "B"
        assert pdf.Root.OutputIntents[0].S == pikepdf.Name.GTS_PDFA1
        for objeto in pdf.objects:
            if isinstance(objeto, pikepdf.Dictionary):
                assert objeto.get("/Type") not in (pikepdf.Name.Font, pikepdf.Name.Annot, pikepdf.Name.Action)
                assert "/OpenAction" not in objeto and "/AA" not in objeto and "/Names" not in objeto
        for pagina in pdf.pages:
            [(_, imagem)] = pagina.Resources.XObject.items()
            assert imagem.ColorSpace == pikepdf.Name.DeviceGray and imagem.Filter == pikepdf.Name.DCTDecode
            assert b"BT" not in pagina.Contents.read_bytes()  # nenhuma camada de texto


@pytest.mark.requisito("CT-DOC-03", "SEG-10", "DC-07")
@pytest.mark.parametrize(
    ("arquivos", "paginas"),
    [([corpus.png()], 1), ([corpus.jpeg(), corpus.png()], 2), ([corpus.tiff_varias_paginas(3)], 3),
     ([corpus.pdf_com_texto(2)], 2)],
    ids=["png", "jpeg+png", "tiff", "pdf-com-texto"],
)  # fmt: skip
def test_reconstrucao_gera_pdfa_em_cinza_sem_texto(arquivos: list[bytes], paginas: int, sem_tesseract: None) -> None:
    feito = processar(arquivos, "scanner", CAMPOS, LIMITES, True)
    assert feito.formato == "pdf" and feito.paginas == paginas and feito.campos == ()
    assert b"Maria Ficticia" not in feito.conteudo and b"Helvetica" not in feito.conteudo
    _conferir_pdfa(feito.conteudo, paginas)


def _ferramenta(variavel: str, nome: str) -> str:
    """O executável da ferramenta externa; sem ela, o teste é pulado, salvo com SAR_EXIGIR_FERRAMENTAS=1 (CI)."""
    caminho = shutil.which(os.environ.get(variavel) or nome)
    if caminho:
        return caminho
    if os.environ.get("SAR_EXIGIR_FERRAMENTAS") == "1":
        pytest.fail(f"{nome} ausente, e o ambiente exige ({variavel})")
    pytest.skip(f"{nome} ausente nesta máquina ({variavel}); o CI roda este teste")


@pytest.mark.requisito("CT-DOC-03", "SEG-10", "DC-07")
def test_pdfa_aprovado_pelo_verapdf(tmp_path: Path, sem_tesseract: None) -> None:
    verapdf = _ferramenta("SAR_VERAPDF", "verapdf")
    arquivo = tmp_path / "saida.pdf"
    arquivo.write_bytes(processar([corpus.png()], "scanner", (), LIMITES, False).conteudo)
    relatorio = subprocess.run(  # noqa: S603
        [verapdf, "--flavour", "2b", "--format", "text", str(arquivo)], capture_output=True, text=True, check=False
    )
    assert relatorio.stdout.startswith("PASS"), relatorio.stdout


@pytest.mark.requisito("CT-DOC-03", "SEG-10", "DC-07")
def test_foto_reencodada_sem_metadados() -> None:
    original = corpus.foto_com_exif()
    assert Image.open(io.BytesIO(original)).getexif()  # o original tem EXIF
    feito = processar([original], "webcam", (), LIMITES, True)
    foto = Image.open(io.BytesIO(feito.conteudo))
    assert feito.formato == "jpeg" and foto.mode == "RGB" and foto.size == (640, 480)
    assert not foto.getexif() and b"Ficticia" not in feito.conteudo and "exif" not in foto.info


@pytest.mark.requisito("SEG-30")
def test_foto_tem_uma_imagem_so() -> None:
    assert _recusa(processar, [corpus.jpeg(), corpus.jpeg()], "webcam", (), LIMITES, False) == "paginas.excedido"


# ------------------------------------------------------------------ extração
@pytest.mark.requisito("DD-40", "RF-704")
def test_campos_do_texto_com_confianca_pelo_digito() -> None:
    fabrica = Fabrica(3)
    cpf, cns = fabrica.cpf(), fabrica.cns()
    errado = cpf[:-1] + str((int(cpf[-1]) + 1) % 10)
    texto = f"CPF {cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]} CNS {cns} nascido em 05/03/1961 CEP 74000-100"
    achados = {c.nome: c for c in campos_do_texto(texto, ("cpf", "cns", "data_nascimento", "cep"))}
    assert achados["cpf"].valor == cpf and achados["cpf"].confianca == "alta"
    assert achados["cns"].valor == cns and achados["cns"].confianca == "alta"
    assert achados["data_nascimento"].valor == "1961-03-05" and achados["cep"].valor == "74000100"
    assert campos_do_texto(f"CPF {errado}", ("cpf",))[0].confianca == "baixa"
    assert campos_do_texto(texto, ("cep",)) == [c for c in achados.values() if c.nome == "cep"]  # só os do tipo


@pytest.mark.requisito("CT-DOC-07", "SEG-31", "P-18", "DD-40")
def test_so_os_campos_do_tipo_saem_da_extracao(tesseract_falso: PacienteFicticio) -> None:
    feito = processar([corpus.png()], "scanner", ("cpf",), LIMITES, True)
    assert [(c.nome, c.valor) for c in feito.campos] == [("cpf", tesseract_falso.cpf)]
    assert b"SIGILOSO" not in feito.conteudo  # o texto integral não vai nem para o documento


@pytest.mark.requisito("CT-DOC-08", "QAS-08", "RNF-702", "DC-08")
def test_extracao_desligada_ou_sem_tesseract_nao_impede(
    tesseract_falso: PacienteFicticio, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    desligada = processar([corpus.png()], "scanner", ("cpf",), LIMITES, False)
    assert desligada.campos == () and desligada.formato == "pdf"
    monkeypatch.setenv("SAR_TESSERACT", str(tmp_path / "nao-existe"))
    ausente = processar([corpus.png()], "scanner", ("cpf",), LIMITES, True)
    assert ausente.campos == () and ausente.formato == "pdf"


# ------------------------------------------------------------------ isolamento
@pytest.mark.requisito("DD-35", "SEG-30", "CT-DOC-07")
def test_processamento_no_subprocesso(tesseract_falso: PacienteFicticio) -> None:
    feito = executar([corpus.png()], "scanner", ("cpf",), LIMITES, True, tempo_maximo=60)
    assert feito.formato == "pdf" and feito.paginas == 1 and feito.campos[0].valor == tesseract_falso.cpf
    _conferir_pdfa(feito.conteudo, 1)
    with pytest.raises(Recusa) as erro:
        executar([corpus.pdf_com_javascript()], "scanner", (), LIMITES, False, tempo_maximo=60)
    assert erro.value.codigo == "pdf.conteudo_ativo"


@pytest.mark.requisito("DD-35", "SEG-30")
def test_subprocesso_que_passa_do_tempo_e_recusado() -> None:
    with pytest.raises(Recusa) as erro:
        executar([corpus.png()], "scanner", (), LIMITES, False, tempo_maximo=0.05)
    assert erro.value.codigo == "processamento.tempo"


@pytest.mark.requisito("DD-35", "SEG-30")
def test_resposta_do_filho_fora_do_protocolo_e_falha() -> None:
    def quadro(cabecalho: dict[str, object], partes: list[bytes]) -> bytes:
        saida = io.BytesIO()
        subprocesso.escrever_quadro(saida, cabecalho, partes)
        return saida.getvalue()

    valido = {"ok": True, "formato": "pdf", "paginas": 1, "campos": []}
    assert isolamento._interpretar(*subprocesso.ler_quadro(io.BytesIO(quadro(valido, [b"x"])), 10), ()).conteudo == b"x"
    for saida in (b"lixo", quadro(valido, [b"x" * 11])):  # fora do enquadramento; passa do máximo
        with pytest.raises(ValueError):
            subprocesso.ler_quadro(io.BytesIO(saida), 10)
    estranhos = [
        {**valido, "formato": "html"},
        {**valido, "campos": [{"nome": "nome_mae", "valor": "x", "confianca": "alta"}]},
    ]
    for cabecalho in estranhos:
        with pytest.raises(ValueError):
            isolamento._interpretar(cabecalho, [b"x"], ("cpf",))


@pytest.mark.requisito("SEG-30")
def test_filho_nao_herda_credenciais(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SAR_BANCO_SENHA", "segredo")
    monkeypatch.setenv("SAR_CHAVE_MESTRA", "segredo")
    ambiente = subprocesso.ambiente(isolamento.AMBIENTE_PERMITIDO)
    assert (
        "SAR_BANCO_SENHA" not in ambiente
        and "SAR_CHAVE_MESTRA" not in ambiente
        and "PATH" in {k.upper() for k in ambiente}
    )


@pytest.mark.requisito("DD-40", "RF-703", "SEG-31")
def test_extracao_com_o_tesseract_de_verdade(monkeypatch: pytest.MonkeyPatch) -> None:
    """Folha fictícia com fonte de tamanho real: o Tesseract em português lê os números, e só os campos do tipo saem."""
    monkeypatch.setenv("SAR_TESSERACT", _ferramenta("SAR_TESSERACT", "tesseract"))
    paciente = Fabrica(11).paciente()
    cns = " ".join((paciente.cns[:3], paciente.cns[3:7], paciente.cns[7:11], paciente.cns[11:]))
    folha = Image.new("L", (2480, 3508), "white")
    desenho = ImageDraw.Draw(folha)
    fonte = ImageFont.load_default(size=60)
    for indice, linha in enumerate(("CARTAO NACIONAL DE SAUDE", f"Nome: {paciente.nome}", f"CNS {cns}",
                                    f"CPF {paciente.cpf}", "DIAGNOSTICO SIGILOSO")):  # fmt: skip
        desenho.text((200, 300 + 120 * indice), linha, fill="black", font=fonte)
    png = io.BytesIO()
    folha.save(png, format="PNG")
    feito = processar([png.getvalue()], "scanner", ("cns",), LIMITES, True)
    assert [(c.nome, c.valor, c.confianca) for c in feito.campos] == [("cns", paciente.cns, "alta")]


@pytest.mark.requisito("SEG-02", "SEG-30")
def test_imagem_truncada_recusada_mesmo_com_o_weasyprint_carregado(monkeypatch: pytest.MonkeyPatch) -> None:
    """O WeasyPrint liga ImageFile.LOAD_TRUNCATED_IMAGES ao ser importado (como aqui); o processamento desliga antes de
    decodificar."""
    from PIL import ImageFile

    monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", True)
    assert _recusa(processar, [corpus.png()[:200]], "scanner", (), LIMITES, False) == "imagem.invalida"
