"""Persist procedure upload ownership independently of approved source scope."""
from alembic import op
import sqlalchemy as sa

revision = 'bc8f10d427aa'
down_revision = '9c22d6f531a0'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('procedure_uploads',
        sa.Column('procedure_id', sa.String(36), sa.ForeignKey('procedures.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('document_id', sa.String(36), sa.ForeignKey('documents.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('uploaded_by', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table('procedure_uploads')
