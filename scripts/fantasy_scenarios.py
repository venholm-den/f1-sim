"""Compare first moves under two next-round price scenarios, without changing a team."""
import argparse
import hashlib
import json
from pathlib import Path

from src.fantasy_horizon import plan_horizon


def compare_prices(weeks, current, bank, free_transfers, *, rules=None):
    """Re-optimise round two for each first action in each price scenario."""
    first, future = weeks
    args = current, bank, free_transfers
    prices = {a['code']: a['price'] for a in first['drivers'] + first['constructors']}
    forecasts = plan_horizon(weeks, *args, rules=rules)
    flat = {**future}
    for kind in ('drivers', 'constructors'):
        flat[kind] = [{**a, 'price': prices[a['code']]} for a in future[kind]]
    plans = {
        'one_week': plan_horizon([first], *args, rules=rules),
        'flat': plan_horizon([first, flat], *args, rules=rules),
        'forecast': forecasts,
    }
    results = {}
    for name, plan in plans.items():
        move = plan['steps'][0]
        scenarios = {}
        for label, market in [('flat', flat), ('forecast', future)]:
            response = plan_horizon([market], move['assets'], move['bank'], move['next_free'], rules=rules)
            total = round(move['expected_points'] + response['expected_points'], 2)
            baseline = results['one_week']['scenarios'][label]['total'] if results else total
            scenarios[label] = dict(total=total, gain_vs_one_week=round(total - baseline, 2),
                                    next_move=response['steps'][0])
        results[name] = dict(move=move, scenarios=scenarios)
    a, b = (results[k]['move'] for k in ('flat', 'forecast'))
    return dict(activated=False, price_sensitive=(a['assets'], a['boost']) != (b['assets'], b['boost']),
                plans=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    raw = args.input.read_bytes()
    result = compare_prices(**json.loads(raw))
    result['input_sha256'] = hashlib.sha256(raw).hexdigest()
    encoded = json.dumps(result, indent=2, allow_nan=False)
    with args.output.open('x', encoding='utf8') as stream:
        stream.write(encoded)
    for name, plan in result['plans'].items():
        move = plan['move']
        print(name, 'out', move['transfers_out'], 'in', move['transfers_in'], 'boost', move['boost'],
              'bank', move['bank'], 'next free', move['next_free'],
              'two-round gains vs one-week', {k: v['gain_vs_one_week'] for k, v in plan['scenarios'].items()})


if __name__ == '__main__':
    main()
