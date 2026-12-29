"""prazo posse e senha temporaria

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-29 15:31:34.237320

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('chave', schema=None) as batch_op:
        batch_op.add_column(sa.Column('localizacao', sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column('ativa', sa.Boolean(), server_default=sa.true(), nullable=False))

    with op.batch_alter_table('movimentacao', schema=None) as batch_op:
        batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('prazo_devolucao', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('recebido_por', sa.String(length=100), nullable=True))
        batch_op.create_index(batch_op.f('ix_movimentacao_chave_id'), ['chave_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_movimentacao_usuario_id'), ['usuario_id'], unique=False)
        batch_op.create_foreign_key('fk_movimentacao_usuario', 'usuario', ['usuario_id'], ['id'], ondelete='SET NULL')

    with op.batch_alter_table('usuario', schema=None) as batch_op:
        batch_op.add_column(sa.Column('trocar_senha', sa.Boolean(), server_default=sa.false(), nullable=False))

    # Vincula o histórico antigo, que só guardava o nome. Homônimos ficam sem
    # vínculo: nesse caso só um administrador pode registrar a devolução.
    op.execute('''
        UPDATE movimentacao SET usuario_id = (
            SELECT MIN(usuario.id) FROM usuario
            WHERE usuario.nome = movimentacao.usuario_nome
            HAVING COUNT(*) = 1
        )
    ''')


def downgrade():
    with op.batch_alter_table('usuario', schema=None) as batch_op:
        batch_op.drop_column('trocar_senha')

    with op.batch_alter_table('movimentacao', schema=None) as batch_op:
        batch_op.drop_constraint('fk_movimentacao_usuario', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_movimentacao_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_movimentacao_chave_id'))
        batch_op.drop_column('recebido_por')
        batch_op.drop_column('prazo_devolucao')
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('chave', schema=None) as batch_op:
        batch_op.drop_column('ativa')
        batch_op.drop_column('localizacao')
