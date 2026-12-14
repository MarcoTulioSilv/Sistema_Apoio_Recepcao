"""Nenhum código de documentação na tela (DD-137): o texto dos modelos não cita requisito, decisão nem formulário.
Os comentários dos modelos ({# … #}) podem citar; o valor de atributo que identifica um formulário também."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

MODELOS = Path(__file__).resolve().parents[2] / "sar" / "web" / "modelos"
CODIGO = re.compile(r"\b(DEC|DD|RF|RNF|AD|INV|RN|SEG|QAS|ND|UC|P|DOC|MOD|PJ|IU|CT-[A-Z]+)-\d+")
COMENTARIO = re.compile(r"\{#.*?#\}", re.S)
EXPRESSAO = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.S)  # valores de código ("DOC-01") que não aparecem na tela


@pytest.mark.requisito("DD-137")
def test_modelos_sem_codigo_de_documentacao_no_texto() -> None:
    achados = []
    for modelo in sorted(MODELOS.glob("*.html")):
        texto = EXPRESSAO.sub("", COMENTARIO.sub("", modelo.read_text(encoding="utf-8")))
        texto = re.sub(r'data-[a-z-]+="[^"]*"', "", texto)
        achados += [f"{modelo.name}: {m.group(0)}" for m in CODIGO.finditer(texto)]
    assert achados == []
