"""Populate a local demo shop with explicitly fictional marketing observations."""

import uuid

from scripts.seed_demo import DEMO_OWNER_USER_ID, DEMO_SHOP_NAME
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.marketing.schemas import Campaign
from app.core.config import get_settings
from app.core.database import create_engine_from_url
from app.models.marketing import MarketingObservation
from app.models.shop import Shop, ShopMember

CAMPAIGNS = [
    Campaign(
        name="Demo · Google Ads",
        spend_paise=98500,
        attributed_revenue_paise=342000,
        incremental_revenue_paise=241000,
        incremental_variable_cost_paise=107000,
        impressions=11400,
        clicks=480,
        conversions=54,
        new_customers=38,
        provenance="fictional_demo",
    ),
    Campaign(
        name="Demo · Local flyers",
        spend_paise=48000,
        attributed_revenue_paise=158000,
        incremental_revenue_paise=129000,
        incremental_variable_cost_paise=66000,
        clicks=145,
        conversions=24,
        new_customers=16,
        provenance="fictional_demo",
    ),
    Campaign(
        name="Demo · Instagram",
        spend_paise=76000,
        attributed_revenue_paise=132000,
        incremental_revenue_paise=78000,
        incremental_variable_cost_paise=42000,
        impressions=8600,
        clicks=280,
        conversions=19,
        new_customers=13,
        provenance="fictional_demo",
    ),
]


def main():
    settings = get_settings()
    if settings.environment.lower() != "development" or not settings.auth_dev_bypass:
        raise SystemExit("Use the fictional fixture only in local development with demo auth.")
    if not settings.database_url:
        raise SystemExit("Set DATABASE_URL to the local demo database.")
    engine = create_engine_from_url(settings.database_url)
    with Session(engine) as db, db.begin():
        shop_id = db.scalar(
            select(Shop.id)
            .join(ShopMember, ShopMember.shop_id == Shop.id)
            .where(
                Shop.name == DEMO_SHOP_NAME,
                ShopMember.user_id == DEMO_OWNER_USER_ID,
                ShopMember.role == "owner",
            )
        )
        if shop_id is None:
            raise SystemExit("Run python -m scripts.seed_demo first.")
        for campaign in CAMPAIGNS:
            key = uuid.uuid5(shop_id, campaign.name)
            if db.get(MarketingObservation, key) is None:
                db.add(
                    MarketingObservation(
                        id=key,
                        shop_id=shop_id,
                        measurement=campaign.model_dump(mode="json"),
                    )
                )
    engine.dispose()
    print(f"Seeded {len(CAMPAIGNS)} fictional marketing observations.")


if __name__ == "__main__":
    main()
