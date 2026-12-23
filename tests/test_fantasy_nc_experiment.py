import pytest

from scripts.fantasy_nc_experiment import adjust, labels, rates


def test_late_retirement_is_not_a_fantasy_nc_and_target_is_excluded():
    def driver(code, nc, dsq=0):
        return {'abbreviation': code, 'constructorId': 'T', 'raceDnf': True,
                'raceResult': {'R': {'notClassifiedPoints': {'points': nc},
                                     'disqualifiedPoints': {'points': dsq},
                                     'totalPoints': {'points': 0}}}}
    payload = {'seasonResult': {'raceResults': {
        '1': {'drivers': [driver('LATE', 0), driver('NC', -20), driver('DSQ', 0, -20)]},
        '2': {'drivers': [driver('FUTURE', -20)]},
    }}}
    assert list(labels(payload, before_round=2)) == [
        (1, 'LATE', 'T', False, 0.0), (1, 'NC', 'T', True, 0.0)]


def test_rare_teams_shrink_towards_field():
    field, team = rates([(1, 'A', 'T', True, 0), (1, 'B', 'U', False, 0)])
    assert field == 0.5
    assert 0.5 < team['T'] < 0.55
    assert 0.45 < team['U'] < 0.5


def test_penalty_adjustment_is_applied_once_to_driver_and_constructor_without_mutating_inputs():
    drivers = [{'code': 'A', 'team': 'T', 'points': 15}, {'code': 'B', 'team': 'T', 'points': 10}]
    teams = [{'code': 'T', 'team': 'T', 'points': 30}]
    ds, ts = adjust(drivers, teams, {'A': .05, 'B': .1}, {'A': .2, 'B': .05}, -20)
    assert [d['points'] for d in ds] == pytest.approx([12, 11])
    assert ts[0]['points'] == pytest.approx(28)
    assert [d['points'] for d in drivers] == [15, 10]
    assert teams[0]['points'] == 30
