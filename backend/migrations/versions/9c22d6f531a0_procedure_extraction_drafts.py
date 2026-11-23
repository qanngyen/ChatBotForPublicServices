"""Add pending procedure extraction proposals without changing approved facts."""
from alembic import op
import sqlalchemy as sa

revision = '9c22d6f531a0'
down_revision = '86936e71a207'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('procedure_drafts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('procedure_id', sa.String(36), sa.ForeignKey('procedures.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_id', sa.String(36), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('created_by', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('method', sa.String(100), nullable=False),
        sa.Column('proposal', sa.JSON(), nullable=False),
        sa.Column('evidence', sa.JSON(), nullable=False),
        sa.Column('warnings', sa.JSON(), nullable=False),
        sa.Column('base_fingerprint', sa.String(64), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reviewed_at', sa.DateTime(timezone=True)),
        sa.Column('reviewed_by', sa.String(36), sa.ForeignKey('users.id')),
        sa.CheckConstraint("status IN ('pending','approved','rejected')", name='ck_draft_status'),
    )
    op.create_index('ix_procedure_drafts_procedure_id', 'procedure_drafts', ['procedure_id'])
    op.create_index('ix_procedure_drafts_status', 'procedure_drafts', ['status'])


def downgrade():
    op.drop_table('procedure_drafts')
