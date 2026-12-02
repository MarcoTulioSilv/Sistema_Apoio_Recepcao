"""Scanners da rede com apelido (DD-122): o servidor aciona o scanner pelo WSD ou pelo eSCL, sem agente na estação.

- `scanner`: um por aparelho escolhido. A identidade (urn:uuid, número de série ou, sem os dois, o endereço) liga o
  apelido ao aparelho, mesmo quando ele troca de IP ou passa do Wi-Fi ao cabo; o endereço é o último em que respondeu.
  Nada de paciente.

Privilégios (usuarios_banco.sql): o sar_web cria, renomeia, atualiza o endereço e remove.

Revision ID: 0011
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

BIGINT = mysql.BIGINT(unsigned=True)
SMALLINT = mysql.SMALLINT(unsigned=True)
INSTANTE = mysql.DATETIME(fsp=6)


def upgrade() -> None:
    op.create_table(
        "scanner",
        sa.Column("id", SMALLINT, primary_key=True, autoincrement=True),
        sa.Column("identidade", mysql.VARCHAR(160, charset="ascii", collation="ascii_bin"), nullable=False),
        sa.Column("apelido", sa.String(40), nullable=False),
        sa.Column("protocolo", sa.Enum("wsd", "escl", name="protocolo_scanner"), nullable=False),
        sa.Column("endereco", mysql.VARCHAR(255, charset="ascii", collation="ascii_bin"), nullable=False),
        sa.Column("modelo", sa.String(120), nullable=True),
        sa.Column("criado_em", INSTANTE, nullable=False),
        sa.Column("criado_por", BIGINT, sa.ForeignKey("usuario.id", name="fk_scanner__criado_por"), nullable=False),
        sa.Column("visto_em", INSTANTE, nullable=False),
        sa.UniqueConstraint("identidade", name="uq_scanner__identidade"),
        sa.UniqueConstraint("apelido", name="uq_scanner__apelido"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_0900_ai_ci",
    )  # fmt: skip


def downgrade() -> None:
    op.drop_table("scanner")
