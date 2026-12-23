"""Offline paired re-score of archived race forecasts. Never writes to the archives."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd


HISTORY = Path('outputs/retirement_review/20261026T231423/retirement-verified')
TRIALS = Path('outputs/prediction_trials')
REPORT = TRIALS / 'reports/20261214T100440460515Z_4eecb88c/report.json'
HISTORY_SHA = '121989b6a2b52d48d0dd2ce113dbeccc07ac0eca417fae9f0e594f57b917b8f9'
REPORT_SHA = '95319ae1ec64a468617aed855e38823206906893f4feed139a757abea0468ff7'
KEYS = ['year', 'round', 'session']
OUTCOMES = ['actual_position', 'actual_dnf']
METRICS = ['order_mae', 'finish_mae', 'running_mae', 'podium_brier', 'dnf_brier']


def verify(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f'Changed archive file {path}')
    return path


def prospective():
    report = json.loads(verify(REPORT, REPORT_SHA).read_text())
    if report['failures']:
        raise ValueError('Incomplete trial report')
    for row in report['captures']:
        key = tuple(row[k] for k in KEYS)
        folder = TRIALS / 'captures' / Path(row['folder']).name
        score = json.loads((folder / 'score.json').read_text())
        manifest = json.loads(verify(folder / 'manifest.json', score['manifest_sha256']).read_text())
        context = manifest['context']
        if (manifest['suite_sha256'] != report['active_suite_sha256'] or
                tuple(context[k] for k in KEYS) != key or context['event'] != row['event'] or
                pd.Timestamp(manifest['created_at_utc']) >= pd.Timestamp(context['race_start_utc'])):
            raise ValueError('Wrong trial origin')
        path = Path(score['official_score_folder']) / 'actual_results.csv'
        actual = pd.read_csv(verify(path, score['actual_results_sha256'])).set_index('Driver')
        actual['actual_dnf'] = actual.actual_dnf.map({True: 1., False: 0., 'True': 1., 'False': 0.})
        for arm in ('simulation', 'stage_blend', 'qualifying_order'):
            if arm == 'qualifying_order' and row['session'] != 'Q':
                continue
            file = arm + '.csv'
            prediction = pd.read_csv(verify(folder / file, manifest['files'][file])).set_index('Driver')
            frame = prediction.join(actual[OUTCOMES], how='outer', validate='one_to_one')
            reference, = [r for r in report['race_metrics'] if tuple(r[k] for k in KEYS) == key
                          and r['variant'] == arm]
            metrics = evaluate(frame)
            for k in ('finish_mae', 'podium_brier', 'dnf_brier'):
                if not np.isclose(metrics[k], reference[k], atol=1e-10, rtol=0):
                    raise ValueError(f'Mismatch in trial score {key} {arm} {k}')
            yield frame.reset_index().assign(year=key[0], round=key[1], session=key[2],
                                             arm=arm, split='prospective_capture')


def evaluate(frame):
    n = len(frame)
    if (frame.index.has_duplicates or frame.index.hasnans or sorted(frame.actual_position) != list(range(1, n+1))
            or not frame.avg_finish.between(1, n).all() or not frame.podium_chance.between(0, 1).all()
            or not np.isclose(frame.podium_chance.sum(), 3) or not frame.dnf_chance.between(0, 1).all()
            or not frame.actual_dnf.dropna().isin([0., 1.]).all() or not frame.actual_dnf.eq(0).any()):
        raise ValueError('Invalid forecast or outcomes')
    error = (frame.avg_finish - frame.actual_position).abs()
    known = frame.actual_dnf.notna()
    return dict(order_mae=(frame.avg_finish.rank() - frame.actual_position).abs().mean(),
                finish_mae=error.mean(), running_mae=error[frame.actual_dnf.eq(0)].mean(),
                podium_brier=((frame.podium_chance - frame.actual_position.le(3))**2).mean(),
                dnf_brier=((frame.dnf_chance - frame.actual_dnf)**2).mean(),
                predicted_dnfs=frame.dnf_chance[known].sum(), observed_dnfs=frame.actual_dnf.sum(),
                known=int(known.sum()), drivers=n)


def baseline(outcomes, prior):
    """Use five previous scored races, plus ten-race field retirement prevalence."""
    n = len(outcomes)
    centre = (n+1)/2
    recent = pd.concat(prior[-5:]) if prior else pd.DataFrame(columns=OUTCOMES, dtype=float)
    positions = recent.actual_position.groupby(level=0).mean().reindex(outcomes.index)
    podiums = recent.actual_position.le(3).groupby(level=0).sum().reindex(outcomes.index).fillna(0.)
    # Distribute three podium slots per past race, plus two uniform pseudo-races.
    chance = (podiums + 6/n) / (len(prior[-5:]) + 2)
    chance += (3. - chance.sum()) / n
    dnf = pd.concat(prior[-10:]).actual_dnf.mean() if prior else .12
    return outcomes.assign(avg_finish=positions.fillna(centre).clip(1, n), podium_chance=chance,
                           dnf_chance=dnf)


def matches(data):
    history, rows = [], []
    for (year, rnd), race in data.groupby(KEYS[:2], sort=True):
        target = None
        for session, stage in race.groupby('session'):
            control = 'simulation' if stage['split'].iat[0] == 'prospective_capture' else 'established'
            models = {arm: group.set_index('Driver').sort_index() for arm, group in stage.groupby('arm')}
            if target is None:
                target = models[control][OUTCOMES]
                form = baseline(target, history)
            models['prior_form'] = form
            main = models[control]
            models['dnf_shrink'] = main.assign(dnf_chance=.25*main.dnf_chance + .75*form.dnf_chance)
            for name, frame in models.items():
                if not frame[OUTCOMES].equals(target):
                    raise ValueError('Mismatched driver outcomes')
                rows.append(dict(year=year, round=rnd, session=session, split=stage['split'].iat[0],
                                 arm=name, control=control, **evaluate(frame)))
        # PRE may predate the previous race's score. Freeze the comparison
        # history at the last historical replay throughout the trial cohort.
        if race['split'].iat[0] != 'prospective_capture':
            history.append(target)
    return pd.DataFrame(rows)


def paired(events):
    for (split, session, arm), group in events.groupby(['split', 'session', 'arm']):
        control = group.control.iat[0]
        ref = events[(events.session == session) & (events['split'] == split) & (events.arm == control)]
        a, b = [df.set_index(KEYS).sort_index() for df in (group, ref)]
        if not a.index.equals(b.index) or a.index.has_duplicates:
            raise ValueError('Unmatched races')
        n = len(a)
        draws = np.random.default_rng(20261218).integers(n, size=(5000, n))
        for metric in METRICS:
            delta = (a[metric] - b[metric]).to_numpy()
            lo, hi = np.quantile(delta[draws].mean(axis=1), [.025, .975]) if n >= 5 else (None, None)
            yield dict(split=split, session=session, arm=arm, control=control, races=n, metric=metric,
                       score=a[metric].mean(), delta=delta.mean(), low=lo, high=hi)


def run(output):
    info = json.loads(verify(HISTORY / 'report.json', HISTORY_SHA).read_text())
    past = pd.read_csv(verify(HISTORY / 'predictions.csv', info['artifact_sha256']['predictions.csv']))
    trial = pd.concat(prospective(), ignore_index=True)
    events = matches(pd.concat([past, trial], ignore_index=True))
    summary = pd.DataFrame(paired(events))
    output.mkdir(parents=True, exist_ok=False)
    events.to_csv(output / 'events.csv', index=False)
    summary.to_csv(output / 'paired.csv', index=False)
    protocol = dict(activated=False, promotion_approved=False, retrospective_sha256=HISTORY_SHA,
                    trial_report_sha256=REPORT_SHA, bootstrap_seed=20261218, draws=5000,
                    script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    hashes={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in output.glob('*.csv')})
    (output / 'protocol.json').write_text(json.dumps(protocol, indent=2), encoding='utf8')
    print(summary.pivot(index=['split', 'session', 'arm', 'races'], columns='metric', values='score')
          .round(5).to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)
