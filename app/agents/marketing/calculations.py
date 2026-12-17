from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from math import ceil

from .schemas import Campaign, CampaignResult, Offer, Product, Promotion, PromotionResult


def ratio(numerator, denominator, scale=1):
    return numerator * scale / denominator if numerator is not None and denominator else None


def campaign_metrics(campaign: Campaign) -> CampaignResult:
    spend = campaign.spend_paise
    revenue = campaign.incremental_revenue_paise
    if (
        campaign.observed_campaign_revenue_paise is not None
        and campaign.comparable_baseline_revenue_paise is not None
    ):
        revenue = (
            campaign.observed_campaign_revenue_paise - campaign.comparable_baseline_revenue_paise
        )
    cost = campaign.incremental_variable_cost_paise
    profit = revenue - cost - spend if revenue is not None and cost is not None else None
    findings = []
    if profit is not None and profit < 0:
        findings.append("Incremental contribution fell short of marketing spend.")
    if profit is None:
        findings.append("Incremental revenue and variable cost are required to determine profit.")
    if campaign.impressions and campaign.clicks == 0:
        findings.append("Impressions produced zero tracked clicks. Review placement and tracking.")
    if campaign.clicks and campaign.conversions == 0:
        findings.append("Tracked clicks yielded zero conversions. Review the offer and checkout.")
    return CampaignResult(
        name=campaign.name,
        provenance=campaign.provenance,
        spend_paise=spend,
        attributed_revenue_paise=campaign.attributed_revenue_paise,
        incremental_revenue_paise=revenue,
        net_contribution_paise=profit,
        roi_percent=ratio(profit, spend, 100),
        roas=ratio(campaign.attributed_revenue_paise, spend),
        cac_paise=ratio(spend, campaign.new_customers),
        cpa_paise=ratio(spend, campaign.conversions),
        ctr_percent=ratio(campaign.clicks, campaign.impressions, 100),
        conversion_percent=ratio(campaign.conversions, campaign.clicks, 100),
        retention_percent=ratio(campaign.returning_customers, campaign.cohort_customers, 100),
        break_even_sales=ceil(Fraction(spend, campaign.contribution_per_sale_paise))
        if campaign.contribution_per_sale_paise
        else None,
        findings=findings,
    )


def offer_terms(product: Product, offer: Offer):
    regular = product.selling_price_paise * offer.paid_units
    factor = 1 - Decimal(str(offer.discount_percent)) / 100
    price = int((regular * factor).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    units = offer.paid_units + offer.free_units
    cost = product.variable_cost_paise * units + offer.reward_cost_paise
    return regular, price, units, price - cost


def margin_met(price: int, contribution: int, minimum: float) -> bool:
    return price > 0 and contribution * 100 >= price * Decimal(str(minimum))


def evaluate_promotion(request: Promotion) -> PromotionResult:
    product = request.product
    regular, price, units, contribution = offer_terms(product, request.offer)
    regular_contribution = regular - product.variable_cost_paise * request.offer.paid_units
    baseline = regular_contribution * request.baseline_orders
    minimum = Decimal(str(request.minimum_contribution_margin_percent)) / 100
    cost = price - contribution
    required_price = max(1, ceil(cost / (1 - minimum))) if minimum < 1 else 1
    maximum = (
        (1 - required_price / regular) * 100
        if (minimum < 1 or cost == 0) and required_price <= regular
        else None
    )
    target = baseline + request.campaign_spend_paise
    break_even = (
        max(0, ceil(Fraction(target, contribution)))
        if contribution > 0
        else (0 if target <= 0 else None)
    )
    orders = request.expected_orders
    return PromotionResult(
        offer_price_paise=price,
        contribution_per_order_paise=contribution,
        margin_percent=ratio(contribution, price, 100),
        regular_margin_percent=regular_contribution * 100 / regular,
        maximum_discount_percent=maximum,
        baseline_contribution_paise=baseline,
        break_even_orders=break_even,
        expected_profit_difference_paise=orders * contribution - target
        if orders is not None
        else None,
        margin_compliance=margin_met(
            price, contribution, request.minimum_contribution_margin_percent
        ),
        stock_compliance=(
            product.safe_to_sell
            and (product.expiry_date is None or product.expiry_date > date.today())
            and orders * units
            <= max(0, product.available_stock - product.reserved_stock - product.safety_stock)
        )
        if orders is not None
        else None,
    )
