"""Customers and orders"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "customers", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name", sa.String, nullable=False),
        sa.Column("phone", sa.String, nullable=False, unique=True), sa.Column("address", sa.String, nullable=False),
        sa.Column("pay_type", sa.String, nullable=False),
        sa.Column("band_id", sa.Integer, sa.ForeignKey("fee_bands.id")),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.CheckConstraint("pay_type IN ('handover', 'advance')", name="customer_pay_type"))
    op.create_table(
        "orders", sa.Column("id", sa.Integer, primary_key=True), sa.Column("day", sa.Date, nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("meal_id", sa.Integer, sa.ForeignKey("meals.id"), nullable=False),
        sa.Column("handover", sa.String, nullable=False), sa.Column("address", sa.String, nullable=False),
        sa.Column("delivery_fee", sa.Integer), sa.Column("status", sa.String, nullable=False),
        sa.Column("late_reason", sa.String, nullable=False), sa.Column("charged", sa.Boolean, nullable=False),
        sa.Column("request_key", sa.String, nullable=False, unique=True),
        sa.CheckConstraint("handover IN ('pickup', 'delivery')", name="order_handover"),
        sa.CheckConstraint("status IN ('received', 'cooking', 'ready', 'picked_up', 'delivered', 'cancelled')",
                           name="order_status"),
        sa.CheckConstraint("delivery_fee >= 0", name="order_fee"),
        sa.UniqueConstraint("day", "number", name="order_day_number"))
    op.create_index("order_customer", "orders", ["customer_id"])
    op.create_table(
        "order_items", sa.Column("order_id", sa.Integer, sa.ForeignKey("orders.id"), primary_key=True),
        sa.Column("item_id", sa.Integer, sa.ForeignKey("menu_items.id"), primary_key=True),
        sa.Column("name_en", sa.String, nullable=False), sa.Column("name_ta", sa.String, nullable=False),
        sa.Column("price", sa.Integer, nullable=False), sa.Column("qty", sa.Integer, nullable=False),
        sa.CheckConstraint("qty > 0", name="order_item_qty"))
    op.create_table(
        "order_events", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("order_id", sa.Integer, sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("what", sa.String, nullable=False),
        sa.Column("staff_id", sa.Integer, sa.ForeignKey("staff.id")),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("order_event_order", "order_events", ["order_id"])


def downgrade():
    for table in ("order_events", "order_items", "orders", "customers"):
        op.drop_table(table)
