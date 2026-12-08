"""Responsável legal escolhido entre os contatos (DD-126, RNF-803).

- `contato.responsavel_legal`: 1 no contato escolhido como responsável legal do paciente, nulo nos demais. O índice
  único (paciente, responsável) deixa no máximo um por paciente (os nulos não contam). Vale só para o paciente menor
  de idade, o que a ficha calcula pela idade; trocar é sempre explícito.
- Os pacientes que já têm contatos ganham o primeiro, na ordem de cadastro, como responsável: a regra de quem é
  cadastrado a partir de agora.

Privilégios: o sar_web já tem UPDATE em `contato`.

Revision ID: 0013
"""
import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("contato", sa.Column("responsavel_legal", sa.Boolean, nullable=True))
    op.create_check_constraint("ck_contato__responsavel_legal", "contato", "responsavel_legal = 1")
    op.create_unique_constraint("uq_contato__paciente_responsavel", "contato", ["paciente_id", "responsavel_legal"])
    op.execute(
        "UPDATE contato c JOIN (SELECT paciente_id, MIN(id) AS id FROM contato GROUP BY paciente_id) p ON p.id = c.id "
        "SET c.responsavel_legal = 1"
    )


def downgrade() -> None:
    # Num banco novo, o índice único passou a servir à chave estrangeira do paciente, e o MySQL apagou o índice
    # automático dela. Antes de tirar o único, volta o índice com o nome que o MySQL tinha dado (o da chave), como era
    # na 0012. Num banco que já desceu e subiu, o índice continua lá.
    if "fk_contato__paciente_id" not in {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("contato")}:
        op.create_index("fk_contato__paciente_id", "contato", ["paciente_id"])
    op.drop_constraint("uq_contato__paciente_responsavel", "contato", type_="unique")
    op.drop_constraint("ck_contato__responsavel_legal", "contato", type_="check")
    op.drop_column("contato", "responsavel_legal")
