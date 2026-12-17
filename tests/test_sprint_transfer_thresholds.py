from scripts.sprint_transfer_thresholds import choose_lineup, evaluate
from src.app_services.fantasy_decisions import FREE, KEEP, PAID_ALLOWED


def lineup(policy, expected, actual, chance=None, penalty=0):
    return {'policy': policy, 'projected': expected, 'points': actual, 'win_chance': chance,
            'transfer_penalty': penalty, 'transfers': 0 if policy == KEEP else 1,
            'assets': ['AAA'], 'boost': 'AAA', 'free_transfers': 2}


def test_filter_can_use_free_option_when_higher_mean_paid_option_misses_threshold():
    keep = lineup(KEEP, 100, 130)
    free = lineup(FREE, 106, 110, .65)
    paid = lineup(PAID_ALLOWED, 109, 150, .64, -10)
    assert choose_lineup(keep, [free, paid], 0) == paid
    assert choose_lineup(keep, [free, paid], .65) == free
    assert choose_lineup(keep, [free, paid], .70) == keep
    assert choose_lineup(keep, [free, paid], None) == keep


def test_later_season_and_seed_repeat_cannot_change_threshold_selected_on_earlier_weeks():
    def weekend(year, actual):
        lineups = [lineup(KEEP, 100, 100), lineup(FREE, 108, actual, .75),
                   lineup(PAID_ALLOWED, 111, 92, .70, -10)]
        return {'year': year, 'round': 1, 'event': 'Sprint',
                'lineups': [{**row, 'stage': stage} for stage in ('SQ', 'FP1') for row in lineups]}

    primary = {'weekends': [weekend(2024, 110), weekend(2025, 120), weekend(2026, 70)],
               'simulations_per_arm': 100, 'seed': 42, 'keep_chances': True}
    repeat = {**primary, 'seed': 123, 'weekends': [weekend(2024, 50), weekend(2025, 45), weekend(2026, 80)]}
    summaries, _, selections = evaluate([primary, repeat])
    for row in summaries:
        assert row['selected_threshold'] == .75
        assert row['selection_seed'] == 42
        assert row['later_season_result']['net_vs_keep'] == (-30 if row['seed'] == 42 else -20)
    assert all(row['choice'] == FREE for row in selections)
