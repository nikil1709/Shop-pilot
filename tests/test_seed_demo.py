"""End-to-end verification of the Section 11 demo kirana seed script."""

from decimal import Decimal

from scripts.seed_demo import DEMO_OWNER_USER_ID, seed_demo_shop
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.services.analysis_service import AnalysisService
from app.services.inventory_service import InventoryService


def test_seed_demo_shop_matches_section_11_and_produces_feasible_plan(
    db_session: Session,
) -> None:
    shop = seed_demo_shop(db_session)
    # Re-running seed is idempotent
    shop_again = seed_demo_shop(db_session)
    assert shop_again.id == shop.id

    inv = InventoryService.get_inventory_overview(db_session, shop_id=shop.id)
    by_name = {p.name: p for p in inv.products}

    assert by_name["Rice"].sellable_stock == 5
    assert by_name["Rice"].target_stock == 25
    assert by_name["Milk"].sellable_stock == 3
    assert by_name["Milk"].target_stock == 30
    assert by_name["Milk"].expiring_soon_stock == 3
    assert by_name["Biscuits"].sellable_stock == 80
    assert by_name["Biscuits"].target_stock == 40
    assert by_name["Cooking oil"].sellable_stock == 5
    assert by_name["Cooking oil"].target_stock == 20

    run = AnalysisService.run_analysis(
        db_session,
        shop_id=shop.id,
        actor_user_id=DEMO_OWNER_USER_ID,
        settings=Settings(environment="test"),
    )
    assert run.status == "completed"
    assert run.action_plan is not None
    assert run.action_plan.total_proposed_spend == Decimal("7010.00")
    assert run.action_plan.feasible_spend <= Decimal("4500.00")
    assert run.action_plan.remaining_cash >= Decimal("500.00")
    assert by_name["Biscuits"].product_id not in {item.product_id for item in run.action_plan.items}
