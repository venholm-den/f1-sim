"""Recompute full 2026 paths directly from archived Fantasy Tools asset/session totals."""
import argparse
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

PIN = '7d11f81cd97f3024058e32e2eaba48755d8db1b87ee49efaef19cb272f177909'
CHIPS = {'wildcard','limitless','triple_boost','no_negative','autopilot','final_fix'}


def archive():
    root = Path('data/fantasy_market')
    folder = json.loads((root/'index.json').read_bytes())['captures']['tools_2026']['folder']
    raw = (root/folder/'raw.json').read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('2026 source changed')
    return json.loads(raw)


def audit(rows):
    """Validate a single chronological replay against pinned inputs and project rules."""
    source = archive()
    events = {int(r['roundNumber']):r for r in source['races']}
    if len(rows) != 23 or len(events) != 23 or len({r['policy'] for r in rows}) != 1:
        raise ValueError('Supply one complete 23-round policy')
    expected = dict(current=[], bank=0., free_transfers=2, used=[], played=0, rounds_left=23)
    prices, output, cumulative = {}, [], 0
    previous_boost = None
    for n, row in enumerate(rows,1):
        def check(ok, label):
            if not ok:
                raise ValueError(f'Round {n} failed {label}')
        event = events[n]
        check((row['year'],row['round'],row['event']) == (2026,n,event['name']), 'identity')
        check(row['start'] == expected, 'opening team')
        if 'held_boost' in row:
            check(row['held_boost'] == previous_boost, 'carried boost')
        if row.get('source') in ('direct', 'equal'):
            check(row.get('timing') == 'timed', 'forecast timing')
        results = source['seasonResult']['raceResults'][str(n)]
        drivers = {a['abbreviation']:a for a in results['drivers'] if a['isActive']}
        teams = {a['abbreviation']:a for a in results['constructors']}
        pool = {**drivers, **teams}
        prices.update({c:a['price'] for c,a in pool.items()})
        pick, chip, fix = row['lineup'], row['chip'], row.get('fix')
        ds, cs = pick['drivers'], pick['constructors']
        held, assets = set(expected['current']), set(ds+cs)
        check(len(ds)==5 and len(cs)==2 and len(assets)==7 and set(ds)<=drivers.keys()
              and set(cs)<=teams.keys(), 'roster')
        used = set(expected['used'])
        if chip is not None:
            check(chip in CHIPS-used and (n>1 or chip not in {'wildcard','limitless','final_fix'}), 'chip')
            used.add(chip)
        check(pick['chip']==(None if chip=='final_fix' else chip) and
              (fix is not None)==(chip=='final_fix'), 'chip consistency')
        boost, triple = pick['boost'], pick['triple']
        check(boost in ds and (triple in ds and triple!=boost if chip=='triple_boost'
                               else triple is None), 'multipliers')
        incoming = assets-held if held else set()
        free = expected['free_transfers']
        unlimited = chip in ('wildcard','limitless')
        fee = 0 if unlimited else -10*max(0,len(incoming)-free)
        check(pick['penalty']==fee and pick['transfers']==len(incoming)
              and sorted(incoming)==sorted(pick['transfers_in'])
              and sorted(held-assets)==sorted(pick['transfers_out']), 'transfers')
        budget = round(expected['bank']+sum(prices[c] for c in held),6) if held else 100.
        cost = round(sum(prices[c] for c in assets),6)
        restore = chip=='limitless'
        cash = expected['bank'] if restore else round(budget-cost,6)
        carry = 2+int(bool(held) and not unlimited and len(incoming)<free)
        check(cash>=0 and cost==pick['cost'] and budget==pick['budget'] and restore==pick['restores']
              and cash==pick['next_bank'] and carry==pick['next_free'], 'funding')
        scores = {}
        for code in assets:
            asset = pool[code]
            totals = [session['totalPoints'] for session in asset['raceResult'].values()]
            check(sum(s['points'] for s in totals)==asset['totalPoints'], 'session sum')
            scores[code] = asset['nnTotalPoints'] if chip=='no_negative' else asset['totalPoints']
            if chip=='no_negative':
                check(sum(s['nnPoints'] for s in totals)==scores[code], 'protected points')
        base = sum(scores.values())
        bonus = max(scores[d] for d in ds) if chip=='autopilot' else scores[boost]
        if triple:
            bonus += 2*scores[triple]
        delta = 0
        if fix:
            old, new = fix['outgoing'], fix['incoming']
            times = {k:datetime.fromisoformat(t) for k,t in event['start_times'].items() if t}
            cutoff = times['race']-timedelta(hours=1)
            check(times['qualifying']+timedelta(hours=2)<=cutoff and
                  (not event['sprint'] or times['sprint']+timedelta(hours=1)<=cutoff), 'Fix clock')
            check(old in ds and new in drivers and new not in ds and fix['chip']=='final_fix'
                  and fix['boost']==(new if old==boost else boost)
                  and round(prices[new]-prices[old],6)<=cash
                  and round(prices[new]-prices[old],6)==round(fix['price_delta'],6),'Fix swap')
            delta = sum(sign*drivers[c]['raceResult']['R']['totalPoints']['points']
                        for sign,c in [(1,new),(-1,old)]) * (2 if old==boost else 1)
        net = base+bonus+delta+fee
        check(row['net']==net, 'net score')
        expected = dict(current=expected['current'] if restore else ds+cs, bank=cash,
                        free_transfers=carry, used=sorted(used), played=n, rounds_left=23-n)
        check(row['end']==expected, 'closing team')
        if not restore:
            previous_boost = boost
        cumulative += net
        output.append(dict(round=n,event=event['name'],chip=chip,base=base,bonus=bonus,
                           fix_delta=delta,fee=fee,net=net,cumulative=cumulative))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replay',type=Path)
    parser.add_argument('policy')
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    data = json.loads(args.replay.read_bytes())
    rows = data['decisions'] if isinstance(data,dict) else data
    checked = audit([r for r in rows if r['year']==2026 and r['policy']==args.policy])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',newline='',encoding='utf8') as file:
        writer = csv.DictWriter(file,fieldnames=checked[0])
        writer.writeheader()
        writer.writerows(checked)
    print(args.policy,checked[-1]['cumulative'])


if __name__ == '__main__':
    main()

