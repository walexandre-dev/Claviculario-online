"""esquema inicial

Revision ID: 0001
Revises: 
Create Date: 2026-12-29 15:31:32.274670

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('chave',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=50), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('usuario',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=100), nullable=False),
    sa.Column('senha_hash', sa.String(length=256), nullable=False),
    sa.Column('tipo', sa.String(length=20), nullable=True),
    sa.Column('aprovado', sa.Boolean(), nullable=True),
    sa.Column('is_banned', sa.Boolean(), nullable=True),
    sa.Column('criado_em', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email')
    )
    op.create_table('movimentacao',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('chave_id', sa.Integer(), nullable=True),
    sa.Column('usuario_nome', sa.String(length=100), nullable=True),
    sa.Column('data_retirada', sa.DateTime(), nullable=True),
    sa.Column('data_devolucao', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['chave_id'], ['chave.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('sessao_ativa',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('token_sessao', sa.String(length=128), nullable=False),
    sa.Column('ip_address', sa.String(length=50), nullable=True),
    sa.Column('dispositivo', sa.String(length=300), nullable=True),
    sa.Column('criado_em', sa.DateTime(), nullable=True),
    sa.Column('ultimo_acesso', sa.DateTime(), nullable=True),
    sa.Column('expira_em', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_sessao')
    )

def downgrade():
    op.drop_table('sessao_ativa')
    op.drop_table('movimentacao')
    op.drop_table('usuario')
    op.drop_table('chave')