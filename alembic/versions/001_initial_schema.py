"""Initial schema setup for templates, batches, and certificates tables.

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-07-20 12:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create templates, batches, and certificates tables."""
    # Templates table
    op.create_table(
        'templates',
        sa.Column('id', sa.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('svg_content', sa.Text(), nullable=False),
        sa.Column('field_schema', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False)
    )

    # Batches table
    op.create_table(
        'batches',
        sa.Column('id', sa.UUID(as_uuid=True), primary_key=True),
        sa.Column('template_id', sa.UUID(as_uuid=True), sa.ForeignKey('templates.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event_name', sa.String(length=255), nullable=False),
        sa.Column('column_mapping', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='draft'),
        sa.Column('total_rows', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('completed_rows', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('failed_rows', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True)
    )

    # Certificates table
    op.create_table(
        'certificates',
        sa.Column('id', sa.UUID(as_uuid=True), primary_key=True),
        sa.Column('batch_id', sa.UUID(as_uuid=True), sa.ForeignKey('batches.id', ondelete='CASCADE'), nullable=False),
        sa.Column('certificate_id', sa.String(length=255), nullable=False),
        sa.Column('field_values', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('svg_path', sa.Text(), nullable=True),
        sa.Column('pdf_path', sa.Text(), nullable=True),
        sa.Column('png_path', sa.Text(), nullable=True),
        sa.Column('qr_code_path', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='pending'),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('issued_at', sa.DateTime(timezone=True), nullable=False)
    )
    op.create_index('ix_certificates_certificate_id', 'certificates', ['certificate_id'], unique=True)


def downgrade() -> None:
    """Drop certificates, batches, and templates tables."""
    op.drop_index('ix_certificates_certificate_id', table_name='certificates')
    op.drop_table('certificates')
    op.drop_table('batches')
    op.drop_table('templates')
