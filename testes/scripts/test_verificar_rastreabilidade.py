from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "verificar_rastreabilidade.py"
ERS = """| ID | Requisito | Verif. | Origem |
|---|---|---|---|
| RF-001 | Fazer algo | T | B1 |
| RF-002 | Mostrar algo | D | B1 |
"""


def marca(ident: str) -> str:
    """Marca de teste montada em partes, para a varredura deste repositório não confundir o exemplo com uma
    citação de verdade."""
    return "@pytest.mark." + "requisito" + '("' + ident + '")\n'


def executar(tmp_path: Path, teste: str, *opcoes: str, manual: str = "") -> subprocess.CompletedProcess[str]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "ers.md").write_text(ERS, encoding="utf-8")
    (tmp_path / "manual.md").write_text(manual, encoding="utf-8")
    pasta = tmp_path / "testes"
    pasta.mkdir()
    (pasta / "test_x.py").write_text(teste, encoding="utf-8")
    args = [sys.executable, str(SCRIPT), "--ers", str(tmp_path / "ers.md"), "--testes", str(pasta),
            "--manual", str(tmp_path / "manual.md"), *opcoes]  # fmt: skip
    ambiente = {**os.environ, "PYTHONIOENCODING": "utf-8"}  # o relatório tem acentos; no Windows, o padrão é cp1252
    return subprocess.run(args, capture_output=True, check=False, text=True, encoding="utf-8", env=ambiente)  # noqa: S603


def rodar(tmp_path: Path, teste: str, *opcoes: str, manual: str = "") -> int:
    return executar(tmp_path, teste, *opcoes, manual=manual).returncode


@pytest.mark.requisito("PT-7")
def test_estrito_citacoes_tolera_lacuna(tmp_path: Path) -> None:
    assert rodar(tmp_path, marca("RF-001"), "--estrito-citacoes") == 0


@pytest.mark.requisito("PT-7")
def test_estrito_citacoes_falha_com_requisito_inexistente(tmp_path: Path) -> None:
    assert rodar(tmp_path, marca("RF-999"), "--estrito-citacoes") == 1


@pytest.mark.requisito("PT-7")
def test_estrito_falha_com_lacuna(tmp_path: Path) -> None:
    assert rodar(tmp_path, marca("RF-001"), "--estrito") == 1


MANUAL = """| Requisito | Método | Roteiro | Evidência |
|---|---|---|---|
| RF-002 | D | Mostrar na tela | {evidencia} |
"""


@pytest.mark.requisito("PT-7")
def test_linha_manual_so_conta_com_evidencia(tmp_path: Path) -> None:
    """Etapa 4B: roteiro sem evidência espera a homologação e não conta como verificado."""
    for nome, vazia in (("a", "—"), ("c", "— (decisão pendente)"), ("d", "")):
        sem = executar(tmp_path / nome, marca("RF-001"), "--estrito", manual=MANUAL.format(evidencia=vazia))
        assert sem.returncode == 1 and "à espera da evidência (1)" in sem.stdout and "manual: 0" in sem.stdout
    com = executar(tmp_path / "b", marca("RF-001"), "--estrito", manual=MANUAL.format(evidencia="Visto em 07/12/2026"))
    assert com.returncode == 0 and "manual: 1" in com.stdout and "Rastreabilidade completa" in com.stdout
