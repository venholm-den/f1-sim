"""Season strategy study: budget building timing and chip timing against a no-chip control.

Offline and retrospective. Reads the Fantasy Tools rows of the local
data/fantasy_market/weekly_history.csv export and replays synthetic teams from a
$100m first-round draft to the end of each season. Every decision sees only that
round's quote and earlier results. It never changes a live default or a team.

    python -m scripts.fantasy_season_strategy data/fantasy_market/weekly_history.csv outputs/season_strategy/new-run
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
from statistics import mean

import numpy as np
import pandas as pd

from src.fantasy_prices import projected_prices
from src.fantasy_season_policy import State, _optimise, advance, reserve

SEASONS = (2023, 2024, 2025, 2026)


# ---------------------------------------------------------------- data

def read(path):
    frame = pd.read_csv(path)
    frame = frame[frame.source == 'f1fantasytools'].copy()
    frame['code'] = np.where(frame.asset_type == 'driver', 'D:', 'C:') + frame.asset_id.astype(str)
    frame['label'] = frame.pop('name')
    seasons = {}
    for year, group in frame.groupby('season'):
        sprint = group.groupby('round').sprint_points.apply(lambda x: x.notna().any())
        rounds = {}
        for rnd, rows in group.groupby('round'):
            records = []
            for row in rows.to_dict('records'):
                for key in ('actual_points', 'qualifying_points', 'sprint_points', 'race_points', 'price_change'):
                    row[key] = None if pd.isna(row[key]) else float(row[key])
                row['is_active'] = bool(row['is_active']) if row['asset_type'] == 'driver' else True
                row['sprint'] = bool(sprint[rnd])
                records.append(row)
            rounds[int(rnd)] = records
        seasons[int(year)] = rounds
    return seasons


def coverage(seasons):
    out = []
    for year, rounds in seasons.items():
        rows = [r for rs in rounds.values() for r in rs]
        chain = total = 0
        order = sorted(rounds)
        for a, b in zip(order, order[1:]):
            nxt = {r['code']: r['price'] for r in rounds[b]}
            for r in rounds[a]:
                if r['code'] in nxt and r['price_change'] is not None:
                    total += 1
                    chain += abs(r['price'] + r['price_change'] - nxt[r['code']]) < .05
        out.append(dict(season=year, rounds=len(rounds), sprint_rounds=sum(rs[0]['sprint'] for rs in rounds.values()),
                        rows=len(rows), price_rows=sum(r['price'] == r['price'] for r in rows),
                        points_rows=sum(r['actual_points'] is not None for r in rows),
                        price_chain_consistent=f'{chain}/{total}'))
    return out


# ---------------------------------------------------------------- projections

def standard(row):
    return row['actual_points'] - (row['sprint_points'] or 0)


def project(quote, history, previous):
    """Form projection used by the horizon replay: price prior, last three rounds, same event last year."""
    event, sprint = quote[0]['event'], quote[0]['sprint']
    rnd = quote[0]['round']
    out = {}
    for asset in quote:
        old = history.get(asset['code'], [])
        recent = [r for r in old if r['round'] >= rnd - 3 and r['actual_points'] is not None]
        circuit = [r for r in previous.get((asset['asset_type'], asset['label']), [])
                   if r['event'] == event and r['actual_points'] is not None]
        points = mean([asset['price'], *map(standard, recent), *map(standard, circuit)])
        if sprint:
            sprints = [r['sprint_points'] for r in old if r['sprint_points'] is not None]
            points += mean([asset['price'] / 4, *sprints[-3:]])
        out[asset['code']] = points
    return out


def floored(row):
    return sum(max(0.0, row[k] or 0.0) for k in ('qualifying_points', 'sprint_points', 'race_points'))


# ---------------------------------------------------------------- one season

class Season:
    def __init__(self, year, rounds, previous_rounds):
        self.year, self.rounds = year, rounds
        self.order = sorted(rounds)
        self.previous = {}
        for rs in (previous_rounds or {}).values():
            for r in rs:
                self.previous.setdefault((r['asset_type'], r['label']), []).append(r)
        self.cache = {}

    def market(self, index):
        """Projected points, one-round price change and actual results at one lock."""
        if index in self.cache:
            return self.cache[index]
        rnd = self.order[index]
        quote = self.rounds[rnd]
        history, flat = {}, []
        for r in self.order[:index]:
            for row in self.rounds[r]:
                history.setdefault(row['code'], []).append(row)
                flat.append(dict(season=self.year, round=r, asset_type=row['asset_type'], asset_id=row['code'],
                                 code=row['code'], price=row['price'], actual_points=row['actual_points']))
        points = project(quote, history, self.previous)
        priced = [dict(season=self.year, round=rnd, asset_type=r['asset_type'], asset_id=r['code'],
                       code=r['code'], price=r['price'], actual_points=None) for r in quote]
        # The regression's rounds must be consecutive; renumber skipped rounds (2023 Imola).
        renum = {r: i + 1 for i, r in enumerate(self.order)}
        for row in flat:
            row['round'] = renum[row['round']]
        for row in priced:
            row['round'] = renum[rnd]
        nxt = projected_prices(priced, flat, 1)
        dprice = {r['code']: nxt[r['code']] - r['price'] for r in quote}
        actual = {r['code']: r['actual_points'] or 0.0 for r in quote}
        self.cache[index] = dict(round=rnd, quote=quote, points=points, dprice=dprice, actual=actual,
                                 clipped={r['code']: max(points[r['code']], floored(r) - (r['actual_points'] or 0) + points[r['code']])
                                          for r in quote},
                                 nn_actual={r['code']: floored(r) for r in quote},
                                 sprint=quote[0]['sprint'])
        return self.cache[index]


def lineup_market(m, state, value):
    held = set(state.assets)
    ds, cs = [], []
    for r in m['quote']:
        if not r['is_active'] and r['code'] not in held:
            continue
        p = m['points'][r['code']] if r['is_active'] else -50.0
        row = dict(code=r['code'], price=r['price'], points=p + value * m['dprice'][r['code']])
        (ds if r['asset_type'] == 'driver' else cs).append(row)
    return ds, cs


def settle(m, decision, chip=None):
    actual = m['nn_actual'] if chip == 'no_negative' else m['actual']
    codes = decision['drivers'] + decision['constructors']
    score = sum(actual[c] for c in codes) + decision['penalty']
    if chip == 'autopilot':
        score += max(actual[c] for c in decision['drivers'])
    elif chip == 'triple_boost':
        score += 2 * actual[decision['triple']] + actual[decision['boost']]
    else:
        score += actual[decision['boost']]
    return score


def rescore_boost(m, decision, chip):
    """Boosts follow projected points only, never the price term folded into selection."""
    pts = m['points']
    order = sorted(decision['drivers'], key=lambda c: -pts[c])
    if chip == 'triple_boost':
        return {**decision, 'triple': order[0], 'boost': order[1]}
    return {**decision, 'boost': order[0]}


def step(season, index, state, *, value=0.0, chip=None):
    m = season.market(index)
    ds, cs = lineup_market(m, state, value)
    clipped = None
    if chip == 'no_negative':
        clipped = {a['code']: a['points'] for a in ds + cs}  # selection on projections; settlement floors categories
    # Autopilot keeps the normal lineup; its boost moves to the best actual driver at settlement.
    plan_chip = None if chip == 'autopilot' else chip
    decision = rescore_boost(m, {**_optimise(ds, cs, state, plan_chip, None, clipped), 'chip': chip}, plan_chip)
    held_value = sum(r['price'] for r in m['quote'] if r['code'] in set(decision['drivers'] + decision['constructors']))
    return decision, settle(m, decision, chip), held_value


def run(season, value_fn, chips=None, start=None, start_index=0):
    """Replay from start_index. value_fn(index, rounds_total) -> points per $1m of projected rise."""
    chips = chips or {}
    state = start or State()
    total, rows = 0.0, []
    n = len(season.order)
    for index in range(start_index, n):
        chip = chips.get(index)
        decision, score, held = step(season, index, state, value=value_fn(index, n), chip=chip)
        total += score
        rows.append(dict(index=index, round=season.order[index], score=score, chip=chip,
                         transfers=decision['transfers'], penalty=decision['penalty'],
                         team_value=round(held + decision['budget'] - decision['cost'], 2)))
        state = advance(state, decision)  # restores the pre-Limitless roster and bank
    return total, rows, state


# ---------------------------------------------------------------- studies

def cash_value(season):
    """Actual points per extra $1m at each lock: best projected fresh team at B vs B+2."""
    out = []
    for index in range(1, len(season.order)):
        m = season.market(index)
        ds, cs = lineup_market(m, State(), 0.0)
        for base in (100.0, 105.0):
            got = []
            for extra in (0.0, 2.0):
                scale = (base + extra) / 100.0
                # Scale prices instead of the budget, since _optimise fixes a fresh draft at $100m.
                sd = [{**a, 'price': a['price'] / scale} for a in ds]
                sc = [{**a, 'price': a['price'] / scale} for a in cs]
                d = rescore_boost(m, _optimise(sd, sc, State(), None), None)
                got.append((d['expected_net'], settle(m, d)))
            out.append(dict(season=season.year, round=m['round'], index=index, budget=base,
                            projected_per_m=(got[1][0] - got[0][0]) / 2, actual_per_m=(got[1][1] - got[0][1]) / 2))
    return out


def price_moves(season):
    out = []
    for index, rnd in enumerate(season.order):
        rows = [r for r in season.rounds[rnd] if r['is_active'] and r['price_change'] is not None]
        ch = [r['price_change'] for r in rows]
        top = sorted(ch, reverse=True)
        out.append(dict(season=season.year, round=rnd, index=index, mean_abs=float(np.mean(np.abs(ch))),
                        share_rising=float(np.mean(np.array(ch) > 0)), best7=float(sum(top[:7]))))
    return out


def phase(index, n):
    third = n / 3
    return 'early' if index < third else 'mid' if index < 2 * third else 'late'


def budget_study(season, scales):
    n = len(season.order)
    arms = {'points_only': lambda i, n: 0.0}
    for k in scales:
        arms[f'value_all_{k}'] = lambda i, n, k=k: k * (n - 1 - i)
        arms[f'value_first_third_{k}'] = lambda i, n, k=k: k * (n - 1 - i) if i < n / 3 else 0.0
        arms[f'value_first_half_{k}'] = lambda i, n, k=k: k * (n - 1 - i) if i < n / 2 else 0.0
        arms[f'value_second_half_{k}'] = lambda i, n, k=k: k * (n - 1 - i) if i >= n / 2 else 0.0
    out, paths = [], {}
    for name, fn in arms.items():
        total, rows, _ = run(season, fn)
        paths[name] = rows
        by = {p: sum(r['score'] for r in rows if phase(r['index'], n) == p) for p in ('early', 'mid', 'late')}
        out.append(dict(season=season.year, arm=name, total=total, **by,
                        fees=sum(r['penalty'] for r in rows), peak_value=max(r['team_value'] for r in rows),
                        value_mid=rows[n // 2]['team_value'], final_value=rows[-1]['team_value']))
    return out, paths


CHIP_LIST = ('wildcard', 'limitless', 'triple_boost', 'autopilot', 'no_negative')


def chip_study(season):
    """Gain of one chip played at each eligible round, against the no-chip points-only path."""
    n = len(season.order)
    zero = lambda i, n: 0.0
    base_total, base_rows, _ = run(season, zero)
    states = [State()]
    state = State()
    for index in range(n):
        decision, _, _ = step(season, index, state)
        state = advance(state, decision)
        states.append(state)
    out = []
    for chip in CHIP_LIST:
        for index in range(n):
            st = states[index]
            if chip in ('wildcard', 'limitless') and st.played == 0:
                continue
            m = season.market(index)
            base_dec, base_score, _ = step(season, index, st)
            dec, score, _ = step(season, index, st, chip=chip)
            projected_gain = dec['expected_net'] - base_dec['expected_net']
            if chip == 'autopilot':
                # Projected extra over the fixed boost is not available without draws; report realised only.
                projected_gain = float('nan')
            if chip == 'no_negative':
                projected_gain = float('nan')
            if chip == 'wildcard':
                total, _, _ = run(season, zero, chips={index: 'wildcard'}, start=st, start_index=index)
                realised = total - sum(r['score'] for r in base_rows[index:])
                week = score - base_score
            else:
                realised = week = score - base_score
            out.append(dict(season=season.year, chip=chip, index=index, round=m['round'], sprint=m['sprint'],
                            phase=phase(index, n), rounds_left=n - index, projected_gain=projected_gain,
                            week_gain=week, realised_gain=realised,
                            passes_reserve=bool(projected_gain == projected_gain and projected_gain > reserve(chip, n - index))))
    return base_total, out


def timing_rules(rows):
    """Season-level comparison of simple chip timing rules per chip."""
    frame = pd.DataFrame(rows)
    out = []
    for (year, chip), g in frame.groupby(['season', 'chip']):
        g = g.sort_values('index')
        first = g.iloc[0]
        sprint = g[g.sprint]
        thresh = g[g.passes_reserve]
        best_projected_half = g[g['index'] >= g['index'].max() / 2]
        rules = {
            'no_chip': 0.0,
            'first_eligible': first.realised_gain,
            'first_sprint': sprint.iloc[0].realised_gain if len(sprint) else 0.0,
            'reserve_threshold': thresh.iloc[0].realised_gain if len(thresh) else g.iloc[-1].realised_gain,
            'last_round': g.iloc[-1].realised_gain,
            'any_round_average': g.realised_gain.mean(),
            'hindsight_best': g.realised_gain.max(),
        }
        for phase_name in ('early', 'mid', 'late'):
            rules[f'avg_{phase_name}'] = g[g.phase == phase_name].realised_gain.mean()
        rules['avg_sprint'] = sprint.realised_gain.mean() if len(sprint) else float('nan')
        rules['avg_standard'] = g[~g.sprint].realised_gain.mean()
        for name, v in rules.items():
            out.append(dict(season=year, chip=chip, rule=name, gain=float(v)))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('history')
    parser.add_argument('output')
    parser.add_argument('--seasons', type=int, nargs='*', default=list(SEASONS))
    parser.add_argument('--scales', type=float, nargs='*', default=[0.5, 1.0, 2.0])
    args = parser.parse_args(argv)
    out = Path(args.output)
    if out.exists() and any(out.iterdir()):
        raise SystemExit('Choose a new output directory.')
    out.mkdir(parents=True, exist_ok=True)
    data = read(args.history)
    pd.DataFrame(coverage(data)).to_csv(out / 'coverage.csv', index=False)
    budget, chips, cash, moves, rules, paths = [], [], [], [], [], {}
    for year in args.seasons:
        season = Season(year, data[year], data.get(year - 1))
        moves += price_moves(season)
        cash += cash_value(season)
        b, p = budget_study(season, args.scales)
        budget += b
        paths[year] = p
        _, c = chip_study(season)
        chips += c
        print(year, 'done', flush=True)
    rules = timing_rules(chips)
    pd.DataFrame(moves).to_csv(out / 'price_moves.csv', index=False)
    pd.DataFrame(cash).to_csv(out / 'cash_value.csv', index=False)
    pd.DataFrame(budget).to_csv(out / 'budget_arms.csv', index=False)
    pd.DataFrame(chips).to_csv(out / 'chip_rounds.csv', index=False)
    pd.DataFrame(rules).to_csv(out / 'chip_rules.csv', index=False)
    (out / 'paths.json').write_text(json.dumps({str(k): v for k, v in paths.items()}, indent=1, default=float))


if __name__ == '__main__':
    main()
