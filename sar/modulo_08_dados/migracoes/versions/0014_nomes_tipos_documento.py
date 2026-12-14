"""Nomes dos tipos de documento sem o código do formulário (DD-137).

- `tipo_documento.nome`: "Termo de cateter assinado (DOC-02)" passa a "Termo de cateter assinado", e assim os demais
  termos da 0002. O código do formulário é da documentação; a tela mostra só o nome. O `codigo` de cada tipo não muda.

Privilégios: só a migração escreve em `tipo_documento` (dado fixo).

Revision ID: 0014
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

NOMES = {  # código do tipo: (nome sem o código, nome da 0002)
    "termo_interrupcao": (
        "Termo de interrupção do tratamento assinado",
        "Termo de interrupção do tratamento assinado (DOC-06)",
    ),
    "declaracao_troca": ("Declaração de troca de turno assinada", "Declaração de troca de turno assinada (DOC-03)"),
    "termo_extra": ("Termo de diálise extra assinado", "Termo de diálise extra assinado (DOC-07)"),
    "termo_cateter": ("Termo de cateter assinado", "Termo de cateter assinado (DOC-02)"),
    "termo_alimentos": ("Termo de alimentos assinado", "Termo de alimentos assinado (DOC-04)"),
    "carta_recusa": ("Carta de recusa assinada", "Carta de recusa assinada (DOC-05)"),
}


def _renomear(qual: int) -> None:
    for codigo, nomes in NOMES.items():
        op.execute(
            f"UPDATE tipo_documento SET nome = '{nomes[qual]}' WHERE codigo = '{codigo}'"  # nosec B608: constantes
        )


def upgrade() -> None:
    _renomear(0)


def downgrade() -> None:
    _renomear(1)
