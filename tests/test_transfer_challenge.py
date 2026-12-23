import pytest

from scripts import transfer_challenge as challenge


def example():
    def path(a, b, boost, moves):
        return [dict(assets=[a, b], boost=boost, expected_points=20,
                     transfer_penalty=0, transfers_in=moves)]

    def arm(c, d):
        values = dict(A=5, B=10, C=c, D=d)
        return [dict(drivers=[dict(code=k, points=v) for k, v in values.items()],
                     constructors=[])]

    paths = dict(keep=path('A', 'B', 'A', []), equal=path('A', 'C', 'A', ['C']),
                 direct=path('A', 'D', 'A', ['D']), form=path('A', 'B', 'A', []))
    models = dict(equal=arm(11, 13), direct=arm(11, 18), form=arm(11, 8))
    return paths, models


@pytest.mark.parametrize(('policy', 'winner'), [
    ('adaptive_opening_3', 'equal'),
    ('transfer_mean', 'direct'),
    ('transfer_cost', 'keep'),
    ('transfer_hold', 'keep'),
    ('transfer_boost', 'equal'),
])
def test_transfer_variants(policy, winner):
    paths, models = example()
    selected, gains = challenge.select(policy, paths, models, True)
    assert selected == winner
    assert gains['keep'] == dict(direct=0, form=0)
    if policy == 'transfer_boost':
        assert paths['equal'][0]['boost'] == 'C'
        assert paths['equal'][0]['expected_points'] == 26
    if policy == 'transfer_hold':
        assert paths['keep'][0]['boost'] == 'B'
        assert paths['equal'][0]['boost'] == 'A'


@pytest.mark.parametrize(('policy', 'width'), [('transfer_one', 1), ('transfer_two', 2)])
def test_horizon(monkeypatch, policy, width):
    def probe(*args):
        return args[8]

    monkeypatch.setattr(challenge, 'BASE_CHOOSE', probe)
    models = dict(equal=[1, 2, 3], direct=[4, 5, 6])
    result = challenge.choose(policy, {}, None, [], [], {}, 1, {}, models, None, {})
    assert result == {k: v[:width] for k, v in models.items()}
    assert models['equal'] == [1, 2, 3]
