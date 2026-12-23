"""Pre-lock paired Direct projection from an authenticated frozen practice run."""
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from statistics import mean

import pandas as pd

from scripts import combined_fantasy as paired
from scripts.direct_fantasy import KINDS, active, field_scores, forecast, read_market
from scripts.prelock_archive import recent_grid, apply_retirement_risk, attach_retirement_progress
from src.app_services.fantasy_decisions import _sprint_grid_evidence
from src.fantasy_market import instant, latest_tools_payload, parse_tools
from src.model_config import FANTASY_SCORING

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/'outputs/direct_fantasy/r1'
PIN = 'd032d443ee25d308282f23dba5ab5b83bb4a9c3161886da554c863cffc31e720'
SOURCES = ['scripts/direct_shadow.py', 'scripts/direct_fantasy.py', 'scripts/combined_fantasy.py',
           'scripts/combined_prelock.py', 'scripts/expanded_history.py', 'scripts/prelock_archive.py',
           'scripts/benchmark_grid_influence.py', 'src/direct_fantasy.py', 'src/retirement_risk.py',
           'src/retirement_progress.py', 'src/fantasy.py', 'src/simulate.py', 'src/sprint.py']


def verified(file, expected):
    raw = file.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f'Changed paired forecast evidence {file.name}')
    return raw


def training_set(cutoff):
    protocol = json.loads(verified(ARCHIVE/'protocol.json', PIN))
    items = json.loads(verified(ARCHIVE/'forecasts.json', protocol['forecasts']))
    lookup = {(x['year'], x['round']):x for x in items if x['timing']=='timed'}
    training, history = defaultdict(list), []
    for year in range(2023, 2027):
        data, market, source = read_market(ROOT, year)
        if source != protocol['sources'][str(year)] or instant(source['captured_at']) >= cutoff:
            raise ValueError('Unverified Direct training market')
        for rnd in sorted(market):
            key = year, rnd
            quote = active(market[rnd])
            origin = lookup.pop(key, None)
            if origin:
                _, features, _ = forecast(origin, training, history)
            field = field_scores(data, quote, rnd)
            if origin:
                for (kind, code), x in features.items():
                    training[kind].append((key, x, field[kind][code]))
            history.append((key, quote[0]['event'], field))
    if lookup or not all(training[k] for k in KINDS):
        raise ValueError('Incomplete Direct training set')
    return training, history, paired.prior_pass_model(data, 2026)


def frozen_inputs(local, workspace, packet):
    stage = packet['primary_stage']
    source = packet['projections'][stage]
    job = source['job_id']
    if not job or Path(job).name != job or job in ('.','..'):
        raise ValueError('Invalid source job')
    event = packet['weekend']
    for base in (workspace, local):
        folder = base/'outputs/app_runs'/job/'frozen'
        if (folder/'manifest.json').is_file():
            break
    manifest = json.loads(verified(folder/'manifest.json', source['forecast_manifest_sha256']))
    context = manifest['context']
    if ((context['year'], context['round'], context['event']) !=
            (event['season'], event['round'], event['event']) or
            manifest['category'] != 'prospective' or
            instant(manifest['created_at_utc']) != instant(source['created_at']) or
            (not event['sprint'] and context['session'] != stage) or instant(context['data_cutoff_utc']) != instant(source['forecast_cutoff'])):
        raise ValueError('Mismatched frozen decision context')
    def load(name):
        return verified(folder/name, manifest['files'][name])
    frame = pd.read_csv(BytesIO(load('features.csv')))
    if (frame.Driver.duplicated().any() or set(frame.Driver) != {a['code'] for a in source['drivers']}
            or not frame.grid_source.eq('estimated_model_grid').all()):
        raise ValueError('Expected an identical practice roster and estimated GP grid')
    grid = None
    if event['sprint']:
        effective, proof, checksum = _sprint_grid_evidence(
            folder, manifest, context['session'], frame, instant(source['created_at']), instant(event['lock']))
        if effective != stage or checksum != source['sprint_grid_sha256'] or proof != source['sprint_grid']:
            raise ValueError('Sprint grid changed')
        if stage != 'FP1':
            grid = proof['positions']
    options = json.loads(load('simulation_inputs.json'))
    return frame, {k:options[k] for k in ('weather_modifiers','overtaking_difficulty')}, grid, json.loads(load('venue_context.json'))


def check_pool(pool, quote):
    for kind in KINDS:
        prices = {a['code']:float(a['price']) for a in quote if a['asset_type']+'s' == kind}
        if len(prices) != len(pool[kind]) or prices != {a['code']:a['price'] for a in pool[kind]}:
            raise ValueError('Paired forecast roster or price mismatch')


def build(local, workspace, library, packet):
    event = packet['weekend']
    if event['season'] != 2027 or FANTASY_SCORING['season'] != 2027:
        raise ValueError('2027 scoring pending')
    frame, options, grid, venue = frozen_inputs(local, workspace, packet)
    training, history, passing = training_set(instant(packet['saved_at']))
    races, venues, files, _, _ = paired.load_archive(library, (2025, 2026))
    prior = races[-30:]
    if len(prior) != 30:
        raise ValueError('Need 30 pre-season races in the historical library')
    earlier = [(r.sessions['R'], dict(year=r.year, round=r.round, event=r.event, venue=venues[r.key]['R']))
               for r in prior]
    meta = dict(year=2027, round=event['round'], event=event['event'], venue=venue)
    risk = attach_retirement_progress(apply_retirement_risk(frame, earlier, meta), earlier, meta)
    arms = dict(control=frame, combined=recent_grid(risk, prior, (2027,event['round'])))
    source = packet['projections'][packet['primary_stage']]
    names = {a['code']:a['team'] for a in source['constructors']}
    quote = [dict(a, name=names.get(a['code'], a['code'])) for a in packet['quote']]
    origin = dict(year=2027, round=event['round'], event=event['event'],
                  format='Sprint' if event['sprint'] else 'Standard')
    rules = dict(FANTASY_SCORING, estimated_overtakes=passing)
    pit, prior_rounds = {}, []
    payload = latest_tools_payload(workspace, 2027, as_of=packet['saved_at'])
    if payload and event['round'] > 1:
        rows = parse_tools(payload, 2027, packet['saved_at'], 'archive')
        for rnd in range(1, event['round']):
            field = active([r for r in rows if r['round']==rnd and r['points_status']=='completed'])
            if not field:
                continue
            history.append(((2027, rnd), field[0]['event'], field_scores(payload, field, rnd)))
            prior_rounds.append(rnd)
        pit = paired.expected_pit_stop_points(payload, 2027, dict(zip(frame.Driver, frame.Team)),
                                               before_round=event['round'])
    for name, features in arms.items():
        samples = [paired.simulate(features, name, options, seed, event['sprint'], grid, pit, rules, quote)
                   for seed in paired.SEEDS]
        for sample in samples:
            check_pool(sample, quote)
        origin[name] = {}
        for kind in KINDS:
            pools = [{a['code']:a for a in sample[kind]} for sample in samples]
            origin[name][kind] = [dict(code=c, price=a['price'], points=mean(pool[c]['points'] for pool in pools))
                                  for c,a in pools[0].items()]
    direct, _, _ = forecast(origin, training, history)
    check_pool(direct, quote)
    return dict(origin, direct=direct, earlier_2027=prior_rounds, pit=pit, training_pin=PIN, seeds=list(paired.SEEDS), draws=paired.DRAWS,
                race_history=[list(r.key) for r in prior], history_sha256=sha256(
                    json.dumps(sorted(f['sha256'] for f in files)).encode()).hexdigest())
