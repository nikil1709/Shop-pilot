"""Adapt ShopPilot's verified inventory snapshot to the marketing handoff."""

from datetime import timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR

from app.schemas.agents import BusinessSnapshot

from .schemas import DecisionRequest, Inventory, Product


def apply_inventory_snapshot(
    request: DecisionRequest, snapshot: BusinessSnapshot
) -> DecisionRequest:
    requested_ids = {item.product_id for item in request.candidates}
    horizon = (
        request.customer_behaviour_agent.forecast_horizon_days
        if request.customer_behaviour_agent
        else 1
    )
    last_day = snapshot.as_of_date + timedelta(days=horizon - 1)
    products = []
    for item in snapshot.products:
        product_id = str(item.product_id)
        if product_id not in requested_ids or item.selling_price <= 0:
            continue
        batches = [
            batch
            for batch in item.batches
            if not batch.is_expired
            and batch.remaining_quantity
            and (batch.expiry_date is None or batch.expiry_date > last_day)
        ]
        if not batches:
            continue
        stock = min(item.sellable_stock, sum(batch.remaining_quantity for batch in batches))
        products.append(
            Product(
                product_id=product_id,
                product_name=item.name,
                unit=item.unit,
                available_stock=stock,
                safety_stock=item.reorder_threshold,
                selling_price_paise=int((item.selling_price * 100).to_integral_value(ROUND_FLOOR)),
                variable_cost_paise=int(
                    (max(batch.unit_cost for batch in batches) * 100).to_integral_value(
                        ROUND_CEILING
                    )
                ),
                expiry_date=min(
                    (batch.expiry_date for batch in batches if batch.expiry_date is not None),
                    default=None,
                ),
                stock_condition="overstock" if item.is_overstocked else "normal",
            )
        )
    return request.model_copy(
        update={
            "inventory_management_agent": Inventory(products=products),
            "as_of_date": snapshot.as_of_date,
            "business_type": snapshot.shop_type,
        }
    )
