"""Tabelas iniciais da agenda.

Inclui a restrição EXCLUDE (btree_gist) que impede dois agendamentos ativos
do mesmo profissional em horários que se cruzam.

Revision ID: 0001
Revises:
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.create_table(
        "profissionais",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.Column("bio", sa.String(length=200), nullable=True),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "servicos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.Column("duracao_min", sa.Integer(), nullable=False),
        sa.Column("preco_centavos", sa.Integer(), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.CheckConstraint("duracao_min > 0 AND duracao_min <= 480", name="ck_servicos_duracao"),
        sa.CheckConstraint("preco_centavos >= 0", name="ck_servicos_preco"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nome"),
    )
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("telefone", sa.String(length=20), nullable=True),
        sa.Column("senha_hash", sa.String(length=100), nullable=False),
        sa.Column("papel", sa.String(length=10), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("papel in ('cliente', 'admin')", name="ck_usuarios_papel"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_usuarios_email"), "usuarios", ["email"], unique=True)
    op.create_table(
        "agendamentos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=False),
        sa.Column("profissional_id", sa.Integer(), nullable=False),
        sa.Column("servico_id", sa.Integer(), nullable=False),
        sa.Column("inicio", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fim", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("preco_centavos", sa.Integer(), nullable=False),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("cancelado_em", sa.DateTime(timezone=True), nullable=True),
        postgresql.ExcludeConstraint(
            (sa.column("profissional_id"), "="),
            (sa.text("tstzrange(inicio, fim, '[)')"), "&&"),
            where=sa.text("status <> 'cancelado'"),
            using="gist",
            name="ex_agendamentos_sem_conflito",
        ),
        sa.CheckConstraint(
            "status in ('confirmado', 'cancelado', 'concluido', 'faltou')", name="ck_agendamentos_status"
        ),
        sa.CheckConstraint("fim > inicio", name="ck_agendamentos_ordem"),
        sa.ForeignKeyConstraint(["cliente_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["profissional_id"],
            ["profissionais.id"],
        ),
        sa.ForeignKeyConstraint(
            ["servico_id"],
            ["servicos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_agendamentos_cliente_id"), "agendamentos", ["cliente_id"], unique=False)
    op.create_index("ix_agendamentos_prof_inicio", "agendamentos", ["profissional_id", "inicio"], unique=False)
    op.create_table(
        "bloqueios",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("profissional_id", sa.Integer(), nullable=False),
        sa.Column("inicio", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fim", sa.DateTime(timezone=True), nullable=False),
        sa.Column("motivo", sa.String(length=120), nullable=True),
        sa.CheckConstraint("fim > inicio", name="ck_bloqueios_ordem"),
        sa.ForeignKeyConstraint(["profissional_id"], ["profissionais.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_bloqueios_profissional_id"), "bloqueios", ["profissional_id"], unique=False)
    op.create_table(
        "horarios_trabalho",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("profissional_id", sa.Integer(), nullable=False),
        sa.Column("dia_semana", sa.Integer(), nullable=False),
        sa.Column("inicio", sa.Time(), nullable=False),
        sa.Column("fim", sa.Time(), nullable=False),
        sa.CheckConstraint("dia_semana BETWEEN 0 AND 6", name="ck_horarios_dia"),
        sa.CheckConstraint("fim > inicio", name="ck_horarios_ordem"),
        sa.ForeignKeyConstraint(["profissional_id"], ["profissionais.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_horarios_trabalho_profissional_id"), "horarios_trabalho", ["profissional_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_horarios_trabalho_profissional_id"), table_name="horarios_trabalho")
    op.drop_table("horarios_trabalho")
    op.drop_index(op.f("ix_bloqueios_profissional_id"), table_name="bloqueios")
    op.drop_table("bloqueios")
    op.drop_index("ix_agendamentos_prof_inicio", table_name="agendamentos")
    op.drop_index(op.f("ix_agendamentos_cliente_id"), table_name="agendamentos")
    op.drop_table("agendamentos")
    op.drop_index(op.f("ix_usuarios_email"), table_name="usuarios")
    op.drop_table("usuarios")
    op.drop_table("servicos")
    op.drop_table("profissionais")
