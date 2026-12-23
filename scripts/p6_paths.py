"""Paired path accounting. Changes in future budgets do not enter the points total."""
import pandas as pd


def paired(frame):
    results = []
    for (policy, year), rows in frame.groupby(["policy", "year"]):
        if policy in ("local_yield", "ridge_rank"):
            continue
        parent = policy.rsplit("_", 1)[0] if policy != "equal_mean" else "local_yield"
        base = frame[(frame.year == year) & (frame.policy == parent)]
        data = rows.merge(base, on="round", suffixes=("", "_base"), validate="one_to_one").sort_values("round")
        if len(data) != len(base) or len(data) != len(rows):
            raise ValueError("Unpaired weekends")
        delta = data.net - data.net_base
        changed = data.team.str.split().map(frozenset) != data.team_base.str.split().map(frozenset)
        budget = data.budget - data.budget_base
        bonus = data.bonus - data.bonus_base
        fees = data.fee - data.fee_base
        fixes = data.fix - data.fix_base
        composition = delta - bonus - fees - fixes
        first = data[changed | (data.chip != data.chip_base) | (delta != 0)]
        results.append(dict(policy=policy, reference=parent, year=year, changed_rosters=int(changed.sum()),
                            first_change=int(first.iloc[0]["round"]) if len(first) else 0,
                            avg_budget_delta=round(budget.iloc[1:].mean(), 3),
                            final_budget_delta=round(budget.iloc[-1], 3),
                            roster_including_protection=composition.sum(), bonuses=bonus.sum(),
                            fees=fees.sum(), final_fix=fixes.sum(), net=delta.sum(),
                            best_round_gain=delta.max(), without_best=delta.sum()-max(0, delta.max())))
    return pd.DataFrame(results)
