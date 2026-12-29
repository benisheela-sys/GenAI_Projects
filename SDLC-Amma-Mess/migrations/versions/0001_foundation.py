"""Staff, meals, menu, delivery fees and settings"""
from datetime import time

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "staff", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name", sa.String, nullable=False),
        sa.Column("login", sa.String, nullable=False, unique=True),
        sa.Column("password_hash", sa.String, nullable=False), sa.Column("role", sa.String, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.CheckConstraint("role IN ('owner', 'counter', 'kitchen', 'rider')", name="staff_role"))
    meals = op.create_table(
        "meals", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name_en", sa.String, nullable=False),
        sa.Column("name_ta", sa.String, nullable=False), sa.Column("cutoff", sa.Time, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False))
    op.create_table(
        "menu_items", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name_en", sa.String, nullable=False),
        sa.Column("name_ta", sa.String, nullable=False), sa.Column("price", sa.Integer, nullable=False),
        sa.Column("available", sa.Boolean, nullable=False), sa.CheckConstraint("price > 0", name="menu_item_price"))
    op.create_table(
        "menu_item_meals", sa.Column("item_id", sa.Integer, sa.ForeignKey("menu_items.id"), primary_key=True),
        sa.Column("meal_id", sa.Integer, sa.ForeignKey("meals.id"), primary_key=True))
    op.create_table(
        "fee_bands", sa.Column("id", sa.Integer, primary_key=True), sa.Column("label", sa.String, nullable=False),
        sa.Column("up_to_km", sa.Numeric(2, 1), nullable=False, unique=True),
        sa.Column("fee", sa.Integer, nullable=False),
        sa.CheckConstraint("up_to_km > 0 AND up_to_km <= 5", name="fee_band_km"),
        sa.CheckConstraint("fee >= 0", name="fee_band_fee"))
    op.create_table(
        "settings", sa.Column("key", sa.String, primary_key=True), sa.Column("value", sa.String, nullable=False))
    op.bulk_insert(meals, [
        {"id": 1, "name_en": "Breakfast", "name_ta": "காலை உணவு", "cutoff": time(7), "active": True},
        {"id": 2, "name_en": "Lunch", "name_ta": "மதிய உணவு", "cutoff": time(11), "active": True},
        {"id": 3, "name_en": "Evening snacks", "name_ta": "மாலை சிற்றுண்டி", "cutoff": time(15), "active": True},
        {"id": 4, "name_en": "Dinner", "name_ta": "இரவு உணவு", "cutoff": time(19), "active": True}])


def downgrade():
    for table in ("settings", "fee_bands", "menu_item_meals", "menu_items", "meals", "staff"):
        op.drop_table(table)
