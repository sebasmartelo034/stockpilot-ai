import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AppSetting, PricingRule
from app.services.pricing_service.calc import PricingRuleData
from app.services.product_matching.engine import Thresholds

DEFAULTS = {
    "matching": {"high": 0.85, "medium": 0.65, "ambiguity_gap": 0.05},
    "costs": {"vat_is_cost": False},
    "new_products": {"code_prefix": "PD", "category": "1 Productos", "inventory_control": "SI"},
    "sales": {
        "pos_prefix": "FV-4-",
        "max_discount_pct": 10,
        "price_column": 1,
        "payment_methods": ["Efectivo", "Tarjeta débito", "Tarjeta crédito", "Transferencia", "Nequi", "Daviplata"],
    },
}


def get_setting(db: Session, key: str) -> dict:
    row = db.get(AppSetting, key)
    return {**DEFAULTS.get(key, {}), **(row.value if row else {})}


def set_setting(db: Session, key: str, value: dict, user_id: uuid.UUID) -> dict:
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=value, updated_by=user_id)
        db.add(row)
    else:
        row.value, row.updated_by = value, user_id
    db.commit()
    return get_setting(db, key)


def thresholds(db: Session) -> Thresholds:
    m = get_setting(db, "matching")
    return Thresholds(high=float(m["high"]), medium=float(m["medium"]), ambiguity_gap=float(m["ambiguity_gap"]))


def active_pricing_rule(db: Session) -> tuple[PricingRule | None, PricingRuleData | None]:
    rule = db.scalar(select(PricingRule).where(PricingRule.is_active.is_(True), PricingRule.scope == "global").order_by(PricingRule.updated_at.desc()))
    if rule is None:
        return None, None
    return rule, PricingRuleData(
        target_gross_margin=Decimal(rule.target_gross_margin) if rule.target_gross_margin is not None else None,
        markup_on_cost=Decimal(rule.markup_on_cost) if rule.markup_on_cost is not None else None,
        rounding_step=Decimal(rule.rounding_step) if rule.rounding_step is not None else None,
        max_cost_variation=Decimal(rule.max_cost_variation) if rule.max_cost_variation is not None else None,
    )
