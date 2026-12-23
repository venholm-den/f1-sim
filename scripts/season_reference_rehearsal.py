"""Exercise the 2027 circuit and chip calendar with an explicitly historical price fixture."""
import argparse
from datetime import date
import json
from pathlib import Path

from scripts.dynamic_chips import active, calendar, outcomes, read_market, view
from src.venues import resolve_venue

REFERENCE = Path('data/season_reference/2027.json')
ALIASES = {'Mercedes':'MER', 'Ferrari':'FER', 'Red Bull':'RED', 'McLaren':'MCL',
           'Racing Bulls':'VRB', 'Alpine':'ALP', 'Haas':'HAA', 'Audi':'AUD',
           'Williams':'WIL', 'Aston Martin':'AST', 'Cadillac':'CAD'}


def validate(reference):
    rows = reference['rounds']
    if (reference['season'] != 2027 or [r['round'] for r in rows] != list(range(1, 25))
            or sum(r['sprint'] for r in rows) != 10 or set(reference['teams']) != set(ALIASES)
            or any(len(drivers) != 2 for drivers in reference['teams'].values())
            or len({c for pair in reference['teams'].values() for c in pair}) != 22):
        raise ValueError('Unexpected season, entrants or calendar')
    circuits = {}
    last = date(2026, 12, 31)
    for row in rows:
        start, end = date.fromisoformat(row['start']), date.fromisoformat(row['end'])
        venue = resolve_venue(2027, row['event'], location=row['venue'])
        if (not last < start <= end or end.year != 2027 or not venue['circuit_id']
                or venue['circuit_id'] in circuits or not venue['race_laps']):
            raise ValueError(f"Review date or venue for {row['event']}")
        last = end
        circuits[venue['circuit_id']] = row['round']
    return circuits


def rehearse():
    reference = json.loads(REFERENCE.read_text(encoding='utf8'))
    circuits = validate(reference)
    data, market, source = read_market(Path.cwd(), 2026)
    field = active(market[max(market)])
    roster = {c: ALIASES[t] for t, pair in reference['teams'].items() for c in pair}
    if ({a['code']:a['team'] for a in field if a['asset_type']=='driver'} != roster
            or {a['code'] for a in field if a['asset_type']=='constructor'} != set(ALIASES.values())):
        raise ValueError('Final 2026 fixture cannot represent published entries')
    quote = [dict(season=2027, round=1, **{k:a[k] for k in ('asset_type','asset_id','code','price')})
             for a in field]
    prior = [outcomes(data, n, active(market[n])) for n in sorted(market)]
    events = {r['round']:dict(name=r['event'], sprint=r['sprint']) for r in reference['rounds']}
    state = dict(current=[], bank=0, free_transfers=2, played=0, used=[], rounds_left=len(events))
    report = view(quote, prior, events[1], state, {})
    plan = calendar(report, quote, prior, events, 1, state, {})
    used = [c for c in plan['chips'] if c]
    if len(plan['chips']) != len(events) or len(set(used)) != len(used):
        raise ValueError('Invalid chip calendar')
    return dict(activated=False, fixture=True, official_fantasy_inputs=False,
                assumptions='2026 final round prices, prior scores and chip rules. No 2027 recommendations.',
                historical_source=source, reference=reference['sources'], circuits=circuits,
                drivers=len(roster), constructors=len(ALIASES), evaluated_rounds=len(plan['chips']),
                distinct_slots=len(used), valid=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    result = rehearse()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf8') as stream:
        json.dump(result, stream, indent=2)
    print(result['evaluated_rounds'], 'rounds passed')
