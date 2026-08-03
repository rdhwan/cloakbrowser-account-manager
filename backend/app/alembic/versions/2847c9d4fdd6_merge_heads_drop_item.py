"""merge_heads_drop_item

Revision ID: 2847c9d4fdd6
Revises: fe56fa70289e, a1b2c3d4e5f6
Create Date: 2026-08-03 00:30:24.627117

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '2847c9d4fdd6'
down_revision = ('fe56fa70289e', 'a1b2c3d4e5f6')
branch_labels = None
depends_on = None


def upgrade():
    # Drop item table (dead scaffold, replaced by site/account/profile)
    op.execute("DROP TABLE IF EXISTS item CASCADE")

    # Add new columns to cloakprofile that were added to the model
    with op.batch_alter_table('cloakprofile', schema=None) as batch_op:
        batch_op.add_column(sa.Column('fingerprint_seed', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('platform', sqlmodel.sql.sqltypes.AutoString(), nullable=True, server_default='windows'))
        batch_op.add_column(sa.Column('gpu_vendor', sqlmodel.sql.sqltypes.AutoString(length=128), nullable=True))
        batch_op.add_column(sa.Column('gpu_renderer', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True))
        batch_op.add_column(sa.Column('hardware_concurrency', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('humanize', sa.Boolean(), nullable=False, server_default='true'))
        batch_op.add_column(sa.Column('human_preset', sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default='default'))
        batch_op.add_column(sa.Column('headless', sa.Boolean(), nullable=False, server_default='false'))
        batch_op.add_column(sa.Column('geoip', sa.Boolean(), nullable=False, server_default='true'))
        batch_op.add_column(sa.Column('clipboard_sync', sa.Boolean(), nullable=False, server_default='true'))
        batch_op.add_column(sa.Column('color_scheme', sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default='light'))

    # Add notes column to site
    with op.batch_alter_table('site', schema=None) as batch_op:
        batch_op.add_column(sa.Column('notes', sa.Text(), nullable=True))

    # Add updated_at to account
    with op.batch_alter_table('account', schema=None) as batch_op:
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    with op.batch_alter_table('account', schema=None) as batch_op:
        batch_op.drop_column('updated_at')

    with op.batch_alter_table('site', schema=None) as batch_op:
        batch_op.drop_column('notes')

    with op.batch_alter_table('cloakprofile', schema=None) as batch_op:
        for col in ['color_scheme', 'clipboard_sync', 'geoip', 'headless', 'human_preset',
                    'humanize', 'hardware_concurrency', 'gpu_renderer', 'gpu_vendor',
                    'platform', 'fingerprint_seed']:
            batch_op.drop_column(col)
