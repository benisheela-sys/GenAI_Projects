"""Customer accounts"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    # Orders made before this version are paid at handover.
    op.add_column("orders", sa.Column("pay_method", sa.String, nullable=False, server_default="handover"))
    op.alter_column("orders", "pay_method", server_default=None)
    op.create_check_constraint("order_pay_method", "orders", "pay_method IN ('handover', 'advance')")
    op.create_table(
        "ledger", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("order_id", sa.Integer, sa.ForeignKey("orders.id")),
        sa.Column("kind", sa.String, nullable=False), sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("method", sa.String), sa.Column("note", sa.String, nullable=False),
        sa.Column("staff_id", sa.Integer, sa.ForeignKey("staff.id")),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reverses_id", sa.Integer, sa.ForeignKey("ledger.id"), unique=True),
        sa.Column("request_key", sa.String, unique=True),
        sa.CheckConstraint("kind IN ('charge', 'return', 'payment', 'topup', 'refund', 'reversal')",
                           name="ledger_kind"),
        sa.CheckConstraint("method IN ('cash', 'upi')", name="ledger_method"),
        sa.CheckConstraint("amount <> 0", name="ledger_amount"))
    op.create_index("ledger_customer", "ledger", ["customer_id"])
    op.create_index("ledger_order", "ledger", ["order_id"])
    op.execute("""CREATE FUNCTION ledger_is_fixed() RETURNS trigger LANGUAGE plpgsql AS
                  $$ BEGIN RAISE EXCEPTION 'ledger lines cannot be changed or deleted'; END $$""")
    op.execute("""CREATE TRIGGER ledger_is_fixed BEFORE UPDATE OR DELETE ON ledger
                  FOR EACH ROW EXECUTE FUNCTION ledger_is_fixed()""")


def downgrade():
    op.drop_table("ledger")
    op.execute("DROP FUNCTION ledger_is_fixed()")
    op.drop_column("orders", "pay_method")
