"""Delivery rounds and cash checks"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cash_checks", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name", sa.String, nullable=False),
        sa.Column("expected", sa.Integer, nullable=False), sa.Column("counted", sa.Integer, nullable=False),
        sa.Column("note", sa.String, nullable=False),
        sa.Column("staff_id", sa.Integer, sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False))
    op.create_table(
        "delivery_runs", sa.Column("id", sa.Integer, primary_key=True), sa.Column("day", sa.Date, nullable=False),
        sa.Column("rider_id", sa.Integer, sa.ForeignKey("staff.id")),
        sa.Column("outside_name", sa.String, nullable=False), sa.Column("token", sa.String, unique=True),
        sa.Column("check_id", sa.Integer, sa.ForeignKey("cash_checks.id")),
        sa.CheckConstraint("(rider_id IS NULL) = (outside_name <> '')", name="run_who"))
    op.create_index("run_day", "delivery_runs", ["day"])
    op.add_column("orders", sa.Column("run_id", sa.Integer, sa.ForeignKey("delivery_runs.id", name="order_run_fk")))
    op.create_index("order_run", "orders", ["run_id"])


def downgrade():
    op.drop_column("orders", "run_id")
    op.drop_table("delivery_runs")
    op.drop_table("cash_checks")
