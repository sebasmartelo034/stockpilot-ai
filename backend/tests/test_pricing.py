from decimal import Decimal as D

import pytest

from app.services.pricing_service.calc import (
    PricingRuleData,
    compare_cost,
    exceeds_variation,
    gross_margin,
    round_commercial,
    suggested_price,
    unit_cost,
)


def test_unit_cost_with_discount_and_vat_option():
    assert unit_cost(D(3), D(32000), D(6000), D("17100"), vat_is_cost=False) == D("30000.00")
    assert unit_cost(D(3), D(32000), D(6000), D("17100"), vat_is_cost=True) == D("35700.00")
    with pytest.raises(ValueError):
        unit_cost(D(0), D(1), None, None, False)


def test_margin_vs_markup_are_different():
    cost = D(70000)
    by_margin = suggested_price(cost, PricingRuleData(target_gross_margin=D("0.30")))
    by_markup = suggested_price(cost, PricingRuleData(markup_on_cost=D("0.30")))
    assert by_margin == D("100000.00")  # 70.000 / (1 - 0,30)
    assert by_markup == D("91000.00")  # 70.000 × 1,30
    assert gross_margin(by_margin, cost) == D("30.00")


def test_commercial_rounding_goes_up():
    assert round_commercial(D("4321.10"), D(100)) == D("4400.00")
    assert round_commercial(D("4400"), D(100)) == D("4400.00")
    assert round_commercial(D("4321.456"), None) == D("4321.46")


def test_price_with_vat_included():
    p = suggested_price(D(10000), PricingRuleData(target_gross_margin=D("0.20"), rounding_step=D(50)), vat_rate_if_included=D(19))
    assert p == D("14900.00")  # 12.500 × 1,19 = 14.875 -> 14.900


def test_cost_change_and_alert():
    ch = compare_cost(D(25000), D(29500))
    assert ch.difference == D("4500.00") and ch.variation_pct == D("18.00")
    assert exceeds_variation(ch, PricingRuleData(target_gross_margin=D("0.3"), max_cost_variation=D("0.15")))
    assert compare_cost(None, D(100)).variation_pct is None


def test_rule_validation():
    with pytest.raises(ValueError):
        PricingRuleData(target_gross_margin=D("0.3"), markup_on_cost=D("0.3"))
    with pytest.raises(ValueError):
        PricingRuleData(target_gross_margin=D("1"))
