"""Direct Fantasy category projections with strictly earlier supervised examples."""
from statistics import mean

import numpy as np

CATEGORIES = ('overtakes', 'places', 'team_bonus', 'other')


def targets(asset, total):
    sessions = asset['raceResult']
    if sum(s['totalPoints']['points'] for s in sessions.values()) != total:
        raise ValueError('Outcome does not reconcile')
    passes = sum(s['overtakes']['points'] for k, s in sessions.items() if k in ('R','S'))
    places = sum(s['positionsGained']['points'] for k, s in sessions.items() if k in ('R','S'))
    bonus = sum(v['points'] for s in sessions.values() for k,v in s.items()
                if k in ('teamworkPoints','fastestPitStopPoints','overallFastestPitStopPoints','worldRecordPitStopPoints'))
    return np.array([passes, places, bonus, total - passes - places - bonus], float)


def features(origin, kind, asset, control, history):
    """Only the two model means, price, event metadata and previous results are inputs."""
    key = origin['year'], origin['round']
    if any(k >= key for k, _, _ in history):
        raise ValueError('Target or future scores in features')
    code = asset['code']
    sprint = origin['format'] == 'Sprint'
    past = [field[kind][code] for k, _, field in history if code in field[kind]][-6:]
    recent = np.mean(past, axis=0) if past else np.zeros(4)
    circuit = [mean(v[0] for v in field[kind].values()) for _, name, field in history
               if name == origin['event']]
    sim = asset['points']
    return np.array([1, sprint, asset['price']/20, sim/20, control/20, sprint*sim/20,
                     recent[0]/5, recent[1]/3, recent[2]/5, recent[3]/15,
                     mean(circuit)/5 if circuit else 0], float)


def predict(key, x, training, combined):
    """Fit four outcomes together, shrinking early rounds toward pooled simulator points."""
    if not training:
        return combined, None
    if any(k >= key for k, _, _ in training):
        raise ValueError('Training crossed projection origin')
    design = np.stack([row for _, row, _ in training])
    scores = np.stack([y for _, _, y in training])
    if not np.isfinite(design).all() or not np.isfinite(scores).all():
        raise ValueError('Invalid fitting data')
    weights = np.linalg.solve(design.T @ design + 10*np.eye(design.shape[1]), design.T @ scores)
    components = x @ weights
    components[0] = max(0., components[0])
    count = len({k for k, _, _ in training})
    return float((count * components.sum() + 8 * combined) / (count + 8)), components

