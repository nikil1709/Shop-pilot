"""Tests verifying all 18 ORM entities, constraints, and Alembic migrations."""

import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import create_engine_from_url
from app.models import (
    Base,
    Budget,
    Expense,
    InventoryBatch,
    Product,
    Shop,
)

EXPECTED_TABLES = {
    "shops",
    "shop_members",
    "products",
    "suppliers",
    "supplier_prices",
    "inventory_batches",
    "stock_movements",
    "sales",
    "sale_items",
    "expenses",
    "budgets",
    "agent_runs",
    "agent_findings",
    "recommendations",
    "action_plans",
    "action_plan_items",
    "approval_events",
    "simulation_runs",
}


def test_all_18_tables_are_registered_in_metadata() -> None:
    assert EXPECTED_TABLES.issubset(set(Base.metadata.tables.keys()))
    assert len(EXPECTED_TABLES) == 18


def test_alembic_upgrade_and_downgrade_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_roundtrip.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "head")

    engine = create_engine_from_url(db_url)
    tables_after_upgrade = set(inspect(engine).get_table_names())
    assert EXPECTED_TABLES.issubset(tables_after_upgrade)
    engine.dispose()

    command.downgrade(cfg, "base")

    engine = create_engine_from_url(db_url)
    tables_after_downgrade = set(inspect(engine).get_table_names())
    assert EXPECTED_TABLES.isdisjoint(tables_after_downgrade)
    engine.dispose()


def test_database_constraints_enforce_non_negative_stock_and_valid_finance(
    db_session: Session,
) -> None:
    shop = Shop(name="Lakshmi Kirana", shop_type="kirana")
    db_session.add(shop)
    db_session.flush()

    product = Product(
        shop_id=shop.id,
        sku="RICE-01",
        name="Rice",
        category="staples",
        unit="kg",
        selling_price=Decimal("65.00"),
        reorder_threshold=10,
        target_stock=25,
    )
    db_session.add(product)
    db_session.flush()

    bad_batch = InventoryBatch(
        shop_id=shop.id,
        product_id=product.id,
        batch_code="B-NEG",
        received_quantity=10,
        remaining_quantity=-1,
        unit_cost=Decimal("50.00"),
    )
    db_session.add(bad_batch)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Re-create shop after rollback to verify expense and budget constraints
    shop2 = Shop(id=uuid.uuid4(), name="Kaveri Mart", shop_type="grocery")
    db_session.add(shop2)
    db_session.flush()

    bad_expense = Expense(
        shop_id=shop2.id,
        category="rent",
        description="Invalid zero expense",
        amount=Decimal("0.00"),
        expense_date=date(2026, 12, 12),
    )
    db_session.add(bad_expense)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    shop3 = Shop(id=uuid.uuid4(), name="Sri Stores", shop_type="grocery")
    db_session.add(shop3)
    db_session.flush()

    bad_budget = Budget(
        shop_id=shop3.id,
        period_start=date(2026, 12, 15),
        period_end=date(2026, 12, 1),
        total_budget=Decimal("5000.00"),
        minimum_cash_reserve=Decimal("500.00"),
    )
    db_session.add(bad_budget)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
