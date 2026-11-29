from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("username", sa.String(50), nullable=False),
        sa.Column("password_hash", sa.LargeBinary(), nullable=False),
        sa.Column("salt", sa.LargeBinary(), nullable=False),
        sa.Column("role", sa.Enum("viewer", "editor", "admin", name="userrole", native_enum=False, create_constraint=True), nullable=False),
        sa.Column("username_key", sa.String(150), nullable=False, unique=True))
    op.create_table("object_types",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("instance_schema", JSONB(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("object_types.id", ondelete="RESTRICT")),
        sa.Column("name_key", sa.String(300), nullable=False, unique=True),
        sa.CheckConstraint("parent_id <> id", name="object_types_parent_check"))
    op.create_index("ix_object_types_parent_id", "object_types", ["parent_id"])
    op.create_table("records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("object_type_id", sa.Uuid(), sa.ForeignKey("object_types.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("data", JSONB(), nullable=False))
    op.create_index("ix_records_object_type_id", "records", ["object_type_id"])


def downgrade():
    op.drop_table("records")
    op.drop_table("object_types")
    op.drop_table("users")
