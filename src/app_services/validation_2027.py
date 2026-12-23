"""Read-only review of separate, locally pinned 2027 shadow stores."""
from collections import defaultdict
from datetime import timedelta
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import mean

from scripts import race_shadow_2027 as race
from src.app_services.fantasy_decisions import _packet_digest, TEAM_SLOTS, STANDARD_STAGES, SPRINT_STAGES
from src.fantasy_market import utc_now
from src.model_config import FANTASY_SCORING
from src.promotion_evidence import ACCURACY_GATE


def row(name, value, detail):
    return dict(name=name, value=value, detail=detail)


def section(title, note, rows):
    return dict(title=title, note=note, rows=rows)


def average(scores, key):
    values = [r[key] for r in scores]
    if not all(isfinite(v) and not isinstance(v, bool) for v in values):
        raise ValueError('Invalid score')
    return mean(values)


def races(store, now):
    pins = race.read(store/'suite.json')
    if not pins or not all(len(v) == 64 for v in pins.values()):
        raise ValueError('Missing source hashes')
    ref = json.loads(race.REFERENCE.read_bytes())
    events = {r['round']:r for r in ref['rounds']}
    groups = defaultdict(list)
    pending = {p.name for p in store.glob('R*-score.json')}
    for path in sorted(store.glob('R[0-9][0-9]-*.json')):
        if path.name.endswith('-score.json'):
            continue
        capture = race.read(path)
        packet = capture['packet']
        stage = packet['stage']
        start, stop = race.window(packet, events[packet['round']])
        stamp = race.instant(capture['captured_at'])
        if (path.stem != f"R{packet['round']:02d}-{stage}" or capture['pins'] != pins
                or type(packet['all_cause']) is not bool or stamp > now
                or not start <= race.instant(packet['as_of']) <= stamp < stop):
            raise ValueError('Mismatched race capture')
        key = stage, 'all-cause' if packet['all_cause'] else 'fallback'
        score = store/(path.stem+'-score.json')
        if score.name in pending:
            pending.remove(score.name)
            result = race.read(score)
            if (result['capture'] != race.digest(capture) or now <= race.instant(packet['race_start'])):
                raise ValueError('Mismatched race score')
            scores = result['scores']
            for metric in race.METRICS:
                for key_name, arm in [('delta','simulation'), ('vs_reference','reference')]:
                    if result[key_name][metric] != scores['ensemble'][metric]-scores[arm][metric]:
                        raise ValueError('Mismatched score components')
            groups[key].append(result)
        else:
            groups[key].append(None)
    if pending:
        raise ValueError('Orphan race scores')
    rows = []
    for stage in race.STAGES:
        for risk in ('all-cause', 'fallback'):
            items = groups.get((stage, risk), [])
            if not items:
                continue
            done = [r for r in items if r]
            details = [f'{len(items)-len(done)} waiting']
            if done:
                delta = [r['delta'] for r in done]
                ref = 'qualifying' if stage == 'Q' else 'form'
                details.extend([f"Order {average(delta,'order_mae'):+.3f}",
                                f"podium {average(delta,'podium_brier'):+.4f}",
                                f"retirement {average(delta,'dnf_brier'):+.4f}",
                                f"order vs {ref} {average([r['vs_reference'] for r in done],'order_mae'):+.3f}"])
            rows.append(row(f'{stage} · {risk}', f'{len(done)} scored', ' · '.join(details)))
        if not any(k[0] == stage for k in groups):
            rows.append(row(stage, '0 scored', 'Awaiting first capture'))
    specialist = store/'qualifying'
    if specialist.is_dir():
        suite = race.read(specialist/'suite.json')
        if suite['parent'] != pins:
            raise ValueError('Mismatched qualifying suite')
        results = []
        entries = sorted(specialist.glob('R*-Q.json'))
        for path in entries:
            record = race.read(path)
            parent = race.read(store/path.name)
            if (record['parent'] != race.digest(parent) or record['suite'] != race.digest(suite)
                    or not race.instant(parent['captured_at']) <= race.instant(record['captured_at'])
                    < race.instant(parent['packet']['race_start'])):
                raise ValueError('Mismatched specialist capture')
            filename = path.stem+'-score.json'
            if (specialist/filename).exists():
                score = race.read(specialist/filename)
                original = race.read(store/filename)
                if score['capture'] != race.digest(record) or score['result'] != original['result']:
                    raise ValueError('Mismatched specialist score')
                results.append(score['delta']['reference'])
        detail = f'{len(entries)-len(results)} waiting'
        if results:
            detail += (f" · vs qualifying order {average(results,'order_mae'):+.3f}"
                       f" · finish {average(results,'finish_mae'):+.3f}"
                       f" · podium vs slot {average(results,'podium_brier'):+.4f}")
        rows.append(row('Q specialist', f'{len(results)} scored', detail))
    return rows


def fantasy_record(path):
    packet = json.loads(path.read_bytes())
    if packet.pop('checksum') != _packet_digest(packet):
        raise ValueError('Changed Fantasy record')
    return packet


def fantasy(store, now):
    suite = fantasy_record(store/'suite.json')
    if not suite['files'] or not suite['rules']:
        raise ValueError('Missing Fantasy pin')
    label = {'direct_form':'Direct + form', 'simulation_form':'Simulation + form'}[
        suite.get('cohort', 'simulation_form')]
    groups = defaultdict(list)
    pending = {p.name for p in (store/'scores').glob('R*-T*.json')}
    for path in sorted(store.glob('R*-T*.json')):
        capture = fantasy_record(path)
        event = capture['weekend']
        slot, stage = capture['slot'], capture['stage']
        stamp = race.instant(capture['captured'])
        lock = race.instant(event['lock'])
        if (event['season'] != 2027 or slot not in TEAM_SLOTS or not 1 <= event['round'] <= 24
                or stage not in (SPRINT_STAGES if event['sprint'] else STANDARD_STAGES)
                or path.stem != f"R{event['round']:02d}-{slot}" or stamp > now
                or not timedelta(minutes=15) <= lock-stamp <= timedelta(minutes=20)):
            raise ValueError('Mismatched Fantasy capture')
        score = None
        if path.name in pending:
            pending.remove(path.name)
            result = fantasy_record(store/'scores'/path.name)
            if (result['capture'] != sha256(path.read_bytes()).hexdigest()
                    or (result['stage'],result['slot'],result['round']) != (stage,slot,event['round'])
                    or not lock <= race.instant(result['scored']) <= now):
                raise ValueError('Mismatched Fantasy result')
            scores = result['scores']
            score = scores['Consensus']
            if round(score['points'] - scores['Keep']['points'], 2) != score['gain']:
                raise ValueError('Inconsistent Fantasy gain')
        groups[stage,slot].append(score)
    if pending:
        raise ValueError('Orphan Fantasy scores')
    rows = []
    for (stage,slot), items in sorted(groups.items()):
        done = [r for r in items if r]
        detail = f'{len(done)} scored · {len(items)-len(done)} waiting'
        value = f"{average(done,'gain'):+.2f} pts" if done else 'Pending'
        rows.append(row(f'{stage} · {slot}', value, detail))
    return label, rows or [row('Transfers', '0 scored', 'Awaiting first capture')]


def dashboard(local, pc):
    now = utc_now()
    sections, rejected = [], 0
    for kind in ('race', 'fantasy'):
        count = 0
        seen = set()
        for origin, workspace in [('Desktop',local), ('PC',pc)]:
            root = Path(workspace)/'outputs'/f'{kind}_shadow_2027'
            if not root.is_dir():
                continue
            stores = [root] if (root/'suite.json').exists() else sorted(p for p in root.iterdir() if p.is_dir())
            for store in stores:
                if store.resolve() in seen:
                    continue
                seen.add(store.resolve())
                title = f'{kind.title()} · {origin} · {store.name}'
                try:
                    if kind == 'race':
                        rows = races(store, now)
                        note = 'Ensemble minus simulation unless labelled. Lower errors are better.'
                    else:
                        label, rows = fantasy(store, now)
                        note = f'{label}. Average consensus gain over Keep after transfer fees.'
                except (KeyError, AttributeError, IndexError, OSError, TypeError, ValueError, OverflowError):
                    rejected += 1
                    rows = [row('Integrity check', 'Review required', 'Scores withheld')]
                    note = 'Check dates, source hashes and capture links before using this archive.'
                sections.append(section(title, note, rows))
                count += 1
        if not count:
            names = race.STAGES if kind == 'race' else ('Simulation + form', 'Direct + form')
            sections.append(section(kind.title()+' · 2027', 'No local shadow archive found.',
                                    [row(n,'0 scored','Awaiting first capture') for n in names]))
    required = ACCURACY_GATE['min_races']
    sections.append(section('Promotion readiness', 'A live change requires independent review of fresh evidence.', [
        row('Race models', 'Hold', f'At least {required} fresh races per stage. Shadow scores lack the full probability and noise checks.'),
        row('Fantasy rules', 'Pending' if FANTASY_SCORING['season'] != 2027 else 'Check market',
            f"Configured scoring year {FANTASY_SCORING['season']}. Verify prices and the game deadline separately."),
        row('Archives requiring review', str(rejected), 'Each team, forecast stage and model version stays separate.')]))
    return dict(checked_at=now.isoformat(), message='Local 2027 evidence only. No model or scheduling changes.',
                sections=sections)
