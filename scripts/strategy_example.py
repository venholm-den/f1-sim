"""Build a portable synthetic example from the timed United States 2026 forecast."""
import json
from pathlib import Path

from scripts.joint_replay import active, estimates, read_market, digest
from src.fantasy_rolling import plan_rolling


def sample():
    folder = Path('outputs/joint_replay/r1')
    file = folder / 'forecasts.json'
    if digest(file) != json.loads((folder / 'protocol.json').read_text())['forecasts']:
        raise ValueError('Forecast archive mismatch')
    evidence = next(e for e in json.loads(file.read_text()) if e['year']==2026 and e['round']==18)
    assert evidence['timing'] == 'timed'
    data, market, _ = read_market(Path.cwd(), 2026)
    _, prior, _ = read_market(Path.cwd(), 2025)
    history = [a for m in (prior, market) for n in sorted(m) if m is prior or n < 18 for a in active(m[n])]
    events = [e for e in data['races'] if 18 <= int(e['roundNumber']) <= 20]
    plan = dict(current=['VER','LIN','HUL','OCO','PER','RED','AUD'], bank=2.2,
                held_boost='VER', free_transfers=2)
    weeks = estimates(active(market[18]), history, events, evidence)['combined']
    args = plan['current'], plan['bank'], plan['free_transfers']
    def choice(inputs):
        first = plan_rolling(inputs, *args, triple_available=False)['steps'][0]
        return first['assets'], first['boost']
    pooled = choice(weeks)
    agreement = 0
    for i in range(3):
        first = weeks[0].copy()
        for kind in ('drivers', 'constructors'):
            first[kind] = [dict(a, points=a['seed_points'][i]) for a in evidence['combined'][kind]]
        agreement += choice([first] + weeks[1:]) == pooled
    return dict(weeks=weeks, plan=plan, season=2026, remaining=len(data['races'])-17, stage=evidence['stage'],
                confidence=f'{agreement}/3 seeds matched the pooled opening move and boost. Later rounds use estimated form and prices.')


if __name__ == '__main__':
    with Path('portable_app/web/strategy_example.json').open('x', encoding='utf8') as f:
        json.dump(sample(), f, indent=2, allow_nan=False)
