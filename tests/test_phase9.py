from scripts.phase9 import PACE, VALUE, margin_choice, select_source


def test_coverage_uses_strict_majority_and_stress_flips_one():
    def choice(history, policy="coverage"):
        return select_source(policy, 2026, 1+len(history), [], history, False)
    assert choice([]) == VALUE
    assert choice([True,False]) == VALUE
    assert choice([False]) == PACE
    assert choice([False],"stress") == VALUE
    assert choice([False,False,False],"stress") == PACE


def test_qwen_trace():
    def choice(history, sprint=False):
        return select_source("qwen",2025,len(history)+1,[],history,sprint)
    assert choice([True]*8) == PACE
    assert choice([False]*8) == VALUE
    assert choice([True,False]*4) == VALUE
    assert choice([True]*8,True) == VALUE
    assert choice([True,False]+[True]*6) == VALUE
    assert choice([True]*5) == VALUE


def test_margin_ties_and_sprint():
    assert margin_choice([],False,110.,100.) == VALUE
    assert margin_choice([],True,110.,100.) == PACE
    assert margin_choice([],True,100.,100.) == VALUE


def test_limitless_restores_inactive_driver_for_second_week():
    from scripts.phase9 import sale_prices
    prior = [{"SAR":dict(asset_id="WIL_SAR",price=5.,price_change=-.2)}, {}]
    listed = [dict(code="SAR", asset_id="WIL_SAR", is_active="false", price=4.8,asset_type="driver")]
    assert sale_prices(listed,prior,{"SAR":5.},["SAR"],"continuity") == {"SAR":4.8}
