"""Bundle a timed Direct example, prior-only outlook and dated pre-season audit."""
import json
from pathlib import Path

from scripts.joint_replay import active, digest, estimates, forecast, projected_prices, read_market


def bundle():
    folder = Path('outputs/direct_fantasy/r1')
    file = folder / 'forecasts.json'
    if digest(file) != json.loads((folder / 'protocol.json').read_text())['forecasts']:
        raise ValueError('Direct forecast archive mismatch')
    origin, = [e for e in json.loads(file.read_text()) if (e['year'], e['round']) == (2026, 18)]
    sample = json.loads(Path('portable_app/web/strategy_example.json').read_text())
    if origin['timing'] != 'timed' or origin['stage'] != sample['stage']:
        raise ValueError('Mismatched forecast stage')
    data, market, _ = read_market(Path.cwd(), 2026)
    _, prior, _ = read_market(Path.cwd(), 2025)
    history = [a for m in (prior, market) for n in sorted(m) if m is prior or n < 18 for a in active(m[n])]
    events = [e for e in data['races'] if int(e['roundNumber']) >= 18]
    quote = active(market[18])
    pair = estimates(quote, history, events[:3], origin, arms=('combined', 'direct'))
    if pair['combined'] != sample['weeks'] or len(events) != sample['remaining']:
        raise ValueError('Example differs from the paired archive')
    weeks = forecast(quote, history, events, momentum=False)
    for i, week in enumerate(weeks[3:], 3):
        prices = projected_prices(quote, history, min(i, 4))
        for asset in week['drivers'] + week['constructors']:
            asset['price'] = prices[asset['code']]
    audit = json.loads(Path('outputs/readiness_2027/r3/audit.json').read_text())
    if digest(Path('data/season_reference/2027.json')) != audit['reference_sha256']:
        raise ValueError('Season reference changed since audit')
    ref = audit['reference']
    opener = ref['opener']
    checks = [dict(name=k.replace('_', ' ').capitalize(), passed=v,
                   detail='Verified at audit' if v else 'Outstanding at audit')
              for k, v in audit['checks'].items()]
    readiness = dict(ref, season=2027, checked_at=audit['checked_at'], checks=checks,
                     opener=f"{opener['event']} · {opener['start']} to {opener['end']}",
                     message=f"Archived audit only. Scoring year {audit['scoring_year']}, "
                             f"{audit['calendar']['fantasy_rounds']} Fantasy rounds and "
                             f"{audit['market']['active']} active market assets at audit. No activation.")
    return dict(direct=pair['direct'][0], tail=weeks[3:], sprints=[bool(e['sprint']) for e in events],
                readiness=readiness)


if __name__ == '__main__':
    payload = bundle()
    with Path('portable_app/web/strategy_models.json').open('x', encoding='utf8') as file:
        json.dump(payload, file, indent=2, allow_nan=False)
