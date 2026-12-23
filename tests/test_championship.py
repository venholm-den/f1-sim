from copy import deepcopy

from scripts.championship import chip_calendar, option

WEEKS = [{}, dict(drivers=[dict(code='A', price=20), dict(code='B', price=25)], constructors=[])]


def test_wealth_includes_bank_and_does_not_reward_cash_alone():
    assert option(['A'], 80., 2, WEEKS) == option(['B'], 75., 2, WEEKS) == 0.
    assert option(['A'], 81., 3, WEEKS) == 5.
    assert option(['B'], 80., 3, WEEKS[:1]) == 0.


def example():
    pick = dict(drivers=['A'], constructors=[], next_bank=80, next_free=3, restores=False)
    chip = dict(chip='wildcard', available=True, gain=10,
                lineup=dict(pick, drivers=['B'], next_bank=75, next_free=2))
    return dict(baseline=pick, alternatives=[chip], current=['A'], rounds_left=2, played=1, used=['final_fix'])


def test_saved_transfer_changes_chip_timing_without_mutation():
    report = example()
    snapshot = deepcopy(report)
    assert chip_calendar(report, WEEKS, [{'wildcard':8}])['recommended'] is None
    assert chip_calendar(report, WEEKS, [{'wildcard':6}])['recommended'] == 'wildcard'
    assert report == snapshot


def test_limitless_temporary_assets_do_not_inflate_wealth():
    report = example()
    alt = report['alternatives'][0]
    alt['chip'] = 'limitless'
    alt['lineup'].update(restores=True, next_bank=80, drivers=['TEMP'])
    assert chip_calendar(report, WEEKS, [{'limitless':8}])['recommended'] is None


def test_used_inventory_excluded():
    report = example()
    report['used'].append('wildcard')
    assert chip_calendar(report, WEEKS, [{}])['chips'] == [None, None]


def test_calendar_recovers_original_comparator_after_rolling_substitution(monkeypatch):
    from scripts import championship as c
    report = example()
    raw = report['baseline']
    report['baseline'] = dict(raw, next_free=2)
    row = dict(missing=[], rolling_steps=[{}], plan={'recommended':None})
    monkeypatch.setattr(c.u, 'choose', lambda *args: (report, row))
    monkeypatch.setattr(c.u, 'chip_strategy', lambda *args, **kwargs: {'baseline':raw})
    # A gain of 10 less 3 points of lost carry must lose to an 8-point future.
    def check(anchor, weeks, future):
        assert anchor['baseline'] == raw
        assert chip_calendar(anchor, weeks, future)['recommended'] is None
        return {'recommended':'wildcard'}
    monkeypatch.setattr(c, 'chip_calendar', check)
    c.decide('championship', {'equal':WEEKS}, {}, None, [], {}, None, [{'wildcard':8}], {}, True)


def test_untimed_uses_standard_fallback(monkeypatch):
    from scripts import championship as c
    monkeypatch.setattr(c.h, 'decide', lambda *args: 'fallback')
    assert c.decide('championship', {}, {}, None, [], {}, None, [], {}, False) == 'fallback'
