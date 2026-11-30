"""Eliminação do cadastro ao fim da guarda (DD-120).

- `paciente.eliminado_em`: o instante em que o job apagou os dados pessoais do cadastro vencido. Como na anulação
  (DD-89), só o id, as datas e a versão ficam; a verificação `ck_paciente__minimo` passa a aceitar sem prontuário e
  nome também o eliminado.
- `eliminacao_cadastro`: a aprovação da administração, uma por paciente (a chave é o próprio paciente). O job
  elimina na execução seguinte; se o paciente voltou ao tratamento antes disso, a aprovação é desfeita (DELETE).
  A linha fica depois da eliminação, como registro de quem aprovou.

Privilégios (usuarios_banco.sql): o sar_web aprova (INSERT); o sar_worker elimina (UPDATE só das colunas pessoais
do paciente, DELETE de contatos e telefones, descarte dos documentos e DELETE da aprovação desfeita).

Revision ID: 0010
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

BIGINT = mysql.BIGINT(unsigned=True)


def upgrade() -> None:
    op.add_column("paciente", sa.Column("eliminado_em", mysql.DATETIME(fsp=6), nullable=True))
    op.drop_constraint("ck_paciente__minimo", "paciente", type_="check")
    op.create_check_constraint(
        "ck_paciente__minimo", "paciente",
        "(prontuario IS NOT NULL AND nome IS NOT NULL) OR anulado_em IS NOT NULL OR eliminado_em IS NOT NULL",
    )
    op.create_table(
        "eliminacao_cadastro",
        sa.Column("paciente_id", BIGINT, sa.ForeignKey("paciente.id", name="fk_eliminacao_cadastro__paciente_id"),
                  primary_key=True),
        sa.Column("aprovada_em", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("aprovada_por", BIGINT, sa.ForeignKey("usuario.id", name="fk_eliminacao_cadastro__aprovada_por"),
                  nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_0900_ai_ci",
    )  # fmt: skip


def downgrade() -> None:
    op.drop_table("eliminacao_cadastro")
    op.execute("UPDATE paciente SET prontuario = CONCAT('ELIMINADO-', id) WHERE prontuario IS NULL AND anulado_em IS NULL")
    op.execute("UPDATE paciente SET nome = 'Cadastro eliminado' WHERE nome IS NULL AND anulado_em IS NULL")
    op.drop_constraint("ck_paciente__minimo", "paciente", type_="check")
    op.create_check_constraint(
        "ck_paciente__minimo", "paciente",
        "(prontuario IS NOT NULL AND nome IS NOT NULL) OR anulado_em IS NOT NULL",
    )
    op.drop_column("paciente", "eliminado_em")
