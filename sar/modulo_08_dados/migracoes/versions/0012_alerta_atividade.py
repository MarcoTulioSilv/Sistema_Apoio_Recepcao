"""Alerta de atividade incomum (DD-125, DEC-80): volume anormal de requisições de um usuário, de acessos negados ou de
falhas de entrada de um endereço, em 5 minutos.

- `alerta_atividade`: um por chave (usuário ou endereço) e janela que passou do limite; o TI encerra com a
  explicação. Guarda o id do usuário ou o endereço de onde veio, a contagem e quando. Nada de paciente.

Privilégios (usuarios_banco.sql): o sar_web abre e encerra; tipo, usuário, origem e contagem nunca mudam.

Revision ID: 0012
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

BIGINT = mysql.BIGINT(unsigned=True)
INSTANTE = mysql.DATETIME(fsp=6)


def upgrade() -> None:
    op.create_table(
        "alerta_atividade",
        sa.Column("id", BIGINT, primary_key=True, autoincrement=True),
        sa.Column("tipo", sa.Enum("requisicoes_usuario", "negados_endereco", "falhas_login_endereco",
                                  name="tipo_alerta_atividade"), nullable=False),
        sa.Column("detectado_em", INSTANTE, nullable=False),
        sa.Column("usuario_id", BIGINT, sa.ForeignKey("usuario.id", name="fk_alerta_atividade__usuario"), nullable=True),
        sa.Column("origem", mysql.VARCHAR(45, charset="ascii", collation="ascii_bin"), nullable=True),
        sa.Column("contagem", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("encerrado_em", INSTANTE, nullable=True),
        sa.Column("encerrado_por", BIGINT, sa.ForeignKey("usuario.id", name="fk_alerta_atividade__encerrado_por"),
                  nullable=True),
        sa.Column("explicacao", sa.Text, nullable=True),
        sa.CheckConstraint("(encerrado_em IS NULL) = (explicacao IS NULL)", name="ck_alerta_atividade__encerramento"),
        sa.Index("ix_alerta_atividade__encerrado_em", "encerrado_em"),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_0900_ai_ci",
    )  # fmt: skip


def downgrade() -> None:
    op.drop_table("alerta_atividade")
