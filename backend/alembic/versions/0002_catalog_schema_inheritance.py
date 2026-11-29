from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "object_types",
        sa.Column("inherit_parent_schema", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_check_constraint(
        "object_types_inheritance_check", "object_types",
        "NOT inherit_parent_schema OR parent_id IS NOT NULL",
    )


def downgrade():
    op.drop_constraint("object_types_inheritance_check", "object_types", type_="check")
    op.drop_column("object_types", "inherit_parent_schema")
