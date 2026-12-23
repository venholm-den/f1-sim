"""Run the Bahrain Sprint Fantasy workflow offline with synthetic timing and game feeds."""
from __future__ import annotations

import argparse
from contextlib import chdir, contextmanager, redirect_stderr, redirect_stdout
from datetime import timedelta
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import fastf1
import pandas as pd

from scripts import fp3_fantasy_shadow, fantasy_season_scorecard
from scripts.prelock_fantasy_backtest import FINAL_DECISION_LEAD
from src.app_services import beta, fantasy_decisions as decisions
from src import fantasy_market
from src.data_sources import fia_asof, fia_sync
from src.data_sources.fia_documents import FIA_DOCUMENT_COLUMNS
from src.fantasy_market import OFFICIAL, collect, fantasy_lock_session, instant
from src.sprint import FIA_SPRINT_GRID_SOURCE, FP1_GRID_SOURCE, SQ_GRID_SOURCE, SPRINT_GRID_FILE


YEAR = 2027
EVENT = 'Bahrain Grand Prix'
SCHEDULE_SOURCE = 'https://www.formula1.com/en/racing/2027/bahrain'
SESSIONS = (
    ('Practice 1', '2027-03-12T11:30:00Z'),
    ('Sprint Qualifying', '2027-03-12T15:30:00Z'),
    ('Sprint', '2027-03-13T12:00:00Z'),
    ('Qualifying', '2027-03-13T16:00:00Z'),
    ('Race', '2027-03-14T15:00:00Z'),
)
LOCK = instant(SESSIONS[2][1])
CUTOFF = LOCK - FINAL_DECISION_LEAD
RESULTS_AT = instant('2027-03-14T19:00:00Z')
CLOCK_START = instant('2027-03-12T12:50:00Z')
FP1_AT = instant('2027-03-12T13:05:00Z')
SQ_AT = instant('2027-03-12T16:45:00Z')
DRIVERS = tuple(f'D{index:02d}' for index in range(1, 23))
TEAMS = tuple(f'Rehearsal Team {index:02d}' for index in range(1, 12))
CONSTRUCTORS = tuple(f'T{index:02d}' for index in range(1, 12))
ACTUAL = {code: float((index * 17 + 11) % 53 - 8)
          for index, code in enumerate(DRIVERS + CONSTRUCTORS)}
PLAN = {'team_slot': 'T1', 'current': list(DRIVERS[9:14] + CONSTRUCTORS[4:6]),
        'bank': 9.0, 'free_transfers': 1, 'held_boost': DRIVERS[9], 'budget': None,
        'boost': True, 'include': [], 'exclude': []}
REHEARSAL = 'bahrain-2027-synthetic'
ROOT = Path(__file__).resolve().parents[1]


def fixture_schedule(year):
    if year == YEAR:
        dates = {f'Session{index}': name for index, (name, _) in enumerate(SESSIONS, 1)}
        dates.update({f'Session{index}DateUtc': pd.Timestamp(stamp)
                      for index, (_, stamp) in enumerate(SESSIONS, 1)})
        return pd.DataFrame([dict(dates, EventName=EVENT, RoundNumber=1, Location='Sakhir',
                                  Country='Bahrain', EventFormat='sprint_qualifying',
                                  EventDate=pd.Timestamp(SESSIONS[-1][1]))])
    if year == YEAR - 1:
        return pd.DataFrame([{'EventName': 'Abu Dhabi Grand Prix', 'RoundNumber': 24,
                              'EventDate': pd.Timestamp('2026-12-06T13:00:00Z')}])
    raise ValueError(f'No event fixture for {year}.')


def fixture_session(year, code, *, partial=False):
    event = fixture_schedule(year).iloc[0]
    start = pd.Timestamp('2026-12-06T13:00:00Z' if year < YEAR else
                         SESSIONS[1 if code == 'SQ' else 0][1])
    order = list(range(len(DRIVERS), 0, -1)) if code == 'SQ' else list(range(1, len(DRIVERS) + 1))
    if partial:
        order[-1] = order[-2]
    results = pd.DataFrame({'Abbreviation': DRIVERS, 'Position': order, 'Status': 'Finished',
                            'TeamName': [TEAMS[i // 2] for i in range(len(DRIVERS))]})
    laps = pd.DataFrame([
        {'Driver': driver, 'Team': TEAMS[i // 2], 'LapNumber': lap, 'Stint': 1,
         'LapTime': pd.Timedelta(seconds=94 + i * .12 + lap * .055),
         'LapStartTime': pd.Timedelta(seconds=100 * lap),
         'LapStartDate': start + pd.Timedelta(seconds=100 * lap),
         'Compound': 'MEDIUM', 'TyreLife': lap, 'FreshTyre': True,
         'IsAccurate': True, 'TrackStatus': '1'}
        for i, driver in enumerate(DRIVERS) for lap in range(1, 9)
    ])
    return SimpleNamespace(
        event=event, name=code, date=start, t0_date=start, results=results, laps=laps,
        session_status=pd.DataFrame({'Status': ['Started', 'Finished', 'Finalised'],
                                     'Time': pd.to_timedelta(['0min', '58min', '62min'])}),
        weather_data=pd.DataFrame({'AirTemp': [27.], 'TrackTemp': [34.], 'Rainfall': [False]}),
        race_control_messages=pd.DataFrame(), track_status=pd.DataFrame(), load=lambda **_: None,
    )


def fixture_feed(url, *, completed):
    if url == f'{OFFICIAL}/feeds/schedule/raceday_en.json':
        return {'Data': {'Value': [
            {'Season': YEAR, 'GamedayId': 1, 'MeetingName': EVENT, 'CountryName': 'Bahrain',
             'GDIsCurrent': 1, 'GDStatus': 4 if completed else 1, 'SessionType': name,
             'SessionStartDateISO8601': timestamp} for name, timestamp in SESSIONS
        ]}}
    if url == f'{OFFICIAL}/feeds/drivers/1_en.json':
        assets = [
            {'PositionName': 'Driver' if code in DRIVERS else 'Constructor', 'PlayerId': i + 1,
             'DriverTLA': code, 'FUllName': code if code in DRIVERS else TEAMS[i - len(DRIVERS)],
             'TeamName': TEAMS[i // 2] if code in DRIVERS else TEAMS[i - len(DRIVERS)],
             'IsActive': '1', 'Value': 6.0 + i % 9}
            for i, code in enumerate(DRIVERS + CONSTRUCTORS)
        ]
        if completed:
            for asset in assets:
                asset['GamedayPoints'] = ACTUAL[asset['DriverTLA']]
        return {'Data': {'Value': assets}}
    if url.endswith(f'/api/statistics/{YEAR}'):
        # The opener has no current-season form or completed pit-stop history.
        return {'seasonResult': {'season': YEAR, 'raceResults': {}}, 'races': []}
    raise RuntimeError(f'Unrecognised rehearsal feed: {url}')


def collect_market(workspace, now, *, completed=False):
    result = collect(workspace, [YEAR], now=now, force=True,
                     fetch=lambda url: fixture_feed(url, completed=completed))
    updated = [item['key'] for item in result['results'] if item['status'] == 'updated']
    if f'official_{YEAR}_1' not in updated:
        raise RuntimeError('The fixture market or results capture failed.')


@contextmanager
def fixture_game_rules(clock):
    """Use the 2026 points table and an assumed Sprint-start lock inside this process."""
    def lock_session(year, sessions):
        if year == YEAR:
            return next(row for row in sessions if row['SessionType'] == 'Sprint')
        return fantasy_lock_session(year, sessions)

    with (patch.dict(decisions.FANTASY_SCORING, {'season': YEAR}),
          patch.object(decisions, 'fantasy_lock_session', lock_session),
          patch.object(fantasy_market, 'fantasy_lock_session', lock_session),
          patch.object(fp3_fantasy_shadow, 'fantasy_lock_session', lock_session),
          patch.object(decisions, 'utc_now', clock)):
        yield


def verify(condition, message):
    if not condition:
        raise RuntimeError(message)


def stage_fia_grid(workspace, published, observed):
    """Publish a fixture with D01 dropped five slots and D22 in the pit lane."""
    roster = pd.DataFrame({'Abbreviation': DRIVERS, 'FullName': DRIVERS, 'BroadcastName': DRIVERS,
                           'DriverNumber': range(1, 23), 'TeamName': [TEAMS[i // 2] for i in range(22)], 'Round': 1})
    order = [*DRIVERS[1:6], DRIVERS[0], *DRIVERS[6:-1]]
    rows = [f'{slot} {int(code[1:])} {code}' for slot, code in enumerate(order, 1)]
    text = '\n'.join([*rows, 'DRIVERS REQUIRED TO START FROM THE PIT LANE',
                     '22 D22', '* PENALTIES', 'Car 1 - 5 place grid penalty for the Sprint',
                     'Car 22 - Required to start from the pit lane'])
    row = {'year': YEAR, 'event': EVENT, 'session': 'S', 'doc_number': 'Doc 30',
           'document_type': 'final starting grid', 'document_title': 'Final Sprint Starting Grid',
           'document_url': 'https://www.fia.com/system/files/decision-document/rehearsal-sprint-grid.pdf',
           'published_at': published.isoformat()}
    derived, _ = fia_sync.derived_rows({'pages': [{'text': text, 'columns': []}]}, row, roster,
                                      fia_sync.digest(text.encode()), observed.isoformat())
    path = workspace / 'data/fia_documents/fia_document_index.csv'
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(derived, columns=FIA_DOCUMENT_COLUMNS).to_csv(path, index=False)


def forecast(workspace, stamp, stage, simulations, *, partial_at_forecast=False):
    sq_reads = 0

    def session(year, event, code):
        nonlocal sq_reads
        if code == 'SQ':
            sq_reads += 1
            return fixture_session(year, code, partial=partial_at_forecast and sq_reads > 1)
        if code == 'FP1' or year < YEAR and code == 'R':
            return fixture_session(year, code)
        raise ValueError(f'Timing is unavailable for {year} {event} {code}.')

    existing_feature_cutoff = fia_asof.feature_cutoff
    folder = workspace / 'outputs/app_runs' / f'{stamp:%Y%m%dT%H%M%SZ}_{stage}'
    folder.mkdir(parents=True)
    job = {'id': folder.name, 'kind': 'forecast', 'n_sims': simulations, 'seed': 42,
           'overtaking_difficulty': .55}

    def cutoff(session, metadata, requested=None):
        return existing_feature_cutoff(session, metadata, requested, now=stamp)

    with ((folder / 'run.log').open('x', encoding='utf-8') as log,
          redirect_stdout(log), redirect_stderr(log),
          chdir(workspace), patch.object(fastf1, 'get_event_schedule', fixture_schedule),
          patch.object(fastf1, 'get_session', session), patch.object(beta, 'utc_now', lambda: stamp),
          patch.object(fia_asof, 'feature_cutoff', cutoff),
          patch('src.fantasy_market.utc_now', return_value=stamp),
          patch('src.race_weather.collect_race_weather', side_effect=ValueError('Offline rehearsal')),
          patch('main.load_dotenv', return_value=False)):
        with fixture_game_rules(lambda: stamp):
            context = beta.next_race(workspace)
            verify(context['session'] == stage, f'Expected a {stage} forecast, got {context["session"]}.')
            beta.run_forecast(folder, job, context)
    beta.dump_new(folder / 'job.json', {**job, 'status': 'completed'})
    manifest = beta.verified_snapshot(folder)
    verify('fantasy_market_prices.csv' in manifest['files'], 'Forecast did not freeze the observed fixture prices.')
    return folder


def comparison_paths(workspace):
    return sorted((workspace / 'outputs/fantasy_decisions').glob('comparison-*.json'))


def capture_at_cutoff(workspace):
    verify((workspace / 'rehearsal.json').is_file() and
           json.loads((workspace / 'rehearsal.json').read_text()) == {'fixture': REHEARSAL},
           'The capture worker requires a rehearsal workspace.')
    with fixture_game_rules(lambda: CUTOFF):
        result = decisions.capture_saved_teams(workspace, workspace, save=True, now=CUTOFF)
    return result['teams']['T1']


def restart_at_cutoff(workspace):
    command = [sys.executable, '-m', 'scripts.bahrain_rehearsal', '--capture-worker', str(workspace)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=45)
    if result.returncode:
        raise RuntimeError(f'Rehearsal capture worker failed: {result.stderr}')
    return json.loads(result.stdout)


def score(workspace, packet, expected_stage):
    collect_market(workspace, RESULTS_AT, completed=True)
    with fixture_game_rules(lambda: RESULTS_AT):
        review = decisions.comparison(workspace, workspace, PLAN, now=RESULTS_AT)
        report = fantasy_season_scorecard.scorecard(workspace, workspace / 'scorecard', YEAR, now=RESULTS_AT)
    weekend, = report['weekends']
    verify(weekend.get('primary_stage') == expected_stage,
           'The season scorecard picked a different pre-cutoff forecast.')
    audit = next(item['scores'] for item in weekend['decisions'] if item['slot'] == PLAN['team_slot'])
    checked = next(item['actual'] for item in review['saved']
                   if item['saved_at'] == packet['saved_at'] and item['primary_stage'] == expected_stage)
    for name, lineup in packet['lineups'].items():
        paid = max(len(set(lineup['assets']) - set(PLAN['current'])) - PLAN['free_transfers'], 0)
        penalty = paid * packet['team_rules']['transfer_penalty']
        boost_points = ACTUAL[lineup['boost']] * (packet['multiplier'] - 1)
        actual_total = round(sum(ACTUAL[asset] for asset in lineup['assets']) + boost_points + penalty, 2)
        verify(checked[name]['points'] == audit[name]['points'] == actual_total,
               f'Post-race fixture points did not reconcile for {name}.')
    return {name: values['points'] for name, values in checked.items()}


def run_rehearsal(output, simulations):
    output.mkdir(parents=True)
    base = output / 'shared_fp1'
    base.mkdir()
    beta.dump_new(base / 'rehearsal.json', {'fixture': REHEARSAL})
    collect_market(base, CLOCK_START)
    with patch.object(decisions, 'utc_now', return_value=CLOCK_START):
        verify(decisions.starting_team(base, base)['weekend'] is None,
               'The production game rules unexpectedly accepted the synthetic Bahrain lock.')
    with fixture_game_rules(lambda: CLOCK_START):
        weekend = decisions.starting_team(base, base)['weekend']
        decisions.starting_team(base, base, 'T1', PLAN, weekend)
        fp1 = forecast(base, FP1_AT, 'FP1', simulations)
    verify(json.loads((fp1 / 'frozen' / SPRINT_GRID_FILE).read_text())['source'] == FP1_GRID_SOURCE,
           'The FP1 forecast did not use the estimated grid.')
    fp1_points = pd.read_csv(fp1 / 'frozen/simulation_summary.csv').set_index('Driver').avg_sprint_fantasy_points
    cases = {}
    for name, expected in [('timely_sq', 'SQ'), ('late_sq', 'FP1'), ('incomplete_sq', 'FP1'),
                           ('stale_quote', 'FP1'), ('timely_fia', 'FIA'), ('fia_seen_at_lock', 'SQ')]:
        workspace = output / name
        shutil.copytree(base, workspace)
        candidate = None
        if name in {'timely_sq', 'incomplete_sq', 'timely_fia', 'fia_seen_at_lock'}:
            stamp = SQ_AT
            if name in {'timely_fia', 'fia_seen_at_lock'}:
                stamp = CUTOFF - timedelta(minutes=10)
                stage_fia_grid(workspace, stamp - timedelta(minutes=8),
                               stamp - timedelta(minutes=5) if name == 'timely_fia' else LOCK)
            candidate = forecast(workspace, stamp, 'SQ', simulations, partial_at_forecast=name == 'incomplete_sq')
            grid = json.loads((candidate / 'frozen' / SPRINT_GRID_FILE).read_text())
            expected_grid = {'FIA': FIA_SPRINT_GRID_SOURCE, 'SQ': SQ_GRID_SOURCE, 'FP1': FP1_GRID_SOURCE}[expected]
            verify(grid['source'] == expected_grid, f'{name}: wrong Sprint grid source.')
            if expected == 'FIA':
                verify(grid['positions']['D01'] == 6 and grid['published_positions']['D22'] == 0
                       and grid['positions']['D22'] == 22 and grid['pit_lane_starts'] == ['D22'],
                       'FIA penalty and pit-lane placement were not applied to the Sprint.')
            verify(beta.digest(candidate / 'position_matrix.csv') == beta.digest(fp1 / 'position_matrix.csv'),
                   f'{name}: Grand Prix position probabilities changed.')
            candidate_points = pd.read_csv(
                candidate / 'frozen/simulation_summary.csv').set_index('Driver').avg_sprint_fantasy_points
            verify(candidate_points.equals(fp1_points) == (expected == 'FP1'),
                   f'{name}: Sprint Fantasy points did not reflect the selected grid.')
        if name == 'stale_quote':
            stale = capture_at_cutoff(workspace)
            verify(stale['readiness']['prices'] == 'stale' and not comparison_paths(workspace),
                   'Stale prices allowed a decision packet to be written.')
        quote_at = CUTOFF if name == 'stale_quote' else CUTOFF - timedelta(minutes=5)
        collect_market(workspace, quote_at)
        capture = restart_at_cutoff(workspace)
        verify((capture['save_status'], capture['primary_stage']) == ('saved', expected),
               f'{name}: wrong decision at cutoff: {capture}.')
        packet_path, = comparison_paths(workspace)
        digest = beta.digest(packet_path)
        packet = json.loads(packet_path.read_text())
        verify(packet['saved_at'] == CUTOFF.isoformat(), f'{name}: wrong decision time.')
        retry = restart_at_cutoff(workspace)
        verify(retry['save_status'] == 'already_saved' and comparison_paths(workspace) == [packet_path],
               f'{name}: a retry wrote a second decision.')
        replay = decisions.replay_decision(packet_path)
        verify(replay['primary_stage'] == expected and replay['lineups'] == packet['lineups'],
               f'{name}: the frozen decision could not be replayed.')
        if name == 'late_sq':
            late = CUTOFF + timedelta(minutes=1)
            candidate = forecast(workspace, late, 'SQ', simulations)
            with fixture_game_rules(lambda: late):
                later = decisions.comparison(workspace, workspace, PLAN, now=late)
                verify(later['primary_stage'] == 'SQ', 'The late fixture failed to produce a usable SQ forecast.')
        with fixture_game_rules(lambda: LOCK):
            closed = decisions.capture_saved_teams(workspace, workspace, save=True, now=LOCK)
        verify(closed['weekend']['open'] is False and not closed['teams'], 'The capture stayed open at lock.')
        points = score(workspace, packet, expected)
        verify(beta.digest(packet_path) == digest, f'{name}: the frozen decision changed after capture.')
        cases[name] = {'stage_at_cutoff': expected, 'quote': packet['quote_time'], 'saved_at': packet['saved_at'],
                       'restart_save': capture['save_status'], 'retry': retry['save_status'],
                       'locked_capture': 'blocked', 'decision_sha256': digest,
                       'decision': packet_path.relative_to(output).as_posix(), 'reconciled_points': points}
        if candidate:
            cases[name]['sprint_grid'] = json.loads((candidate / 'frozen' / SPRINT_GRID_FILE).read_text())
        if name == 'stale_quote':
            cases[name]['stale_quote'] = 'blocked_then_saved_after_refresh'
        print(f'{name}: {expected} chosen, restart and replay verified, points reconciled.', flush=True)
    report = {'rehearsal': REHEARSAL, 'schedule_source': SCHEDULE_SOURCE, 'rules': '2026 scoring used as a fixture',
              'lock': LOCK.isoformat(), 'lock_source': 'assumed Sprint start for this rehearsal',
              'cutoff': CUTOFF.isoformat(), 'simulations_per_forecast': simulations, 'cases': cases}
    beta.dump_new(output / 'rehearsal_report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--output', type=Path, help='New directory for fixture forecasts, decisions and results.')
    mode.add_argument('--capture-worker', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--simulations', type=int, default=2_000)
    args = parser.parse_args()
    if not 100 <= args.simulations <= 100_000:
        parser.error('--simulations must be between 100 and 100,000')
    with patch('socket.socket.connect', side_effect=AssertionError('Outbound network disabled in rehearsal')):
        if args.capture_worker:
            print(json.dumps(capture_at_cutoff(args.capture_worker.resolve())))
        else:
            report_dir = args.output.resolve()
            run_rehearsal(report_dir, args.simulations)
            print(f'Rehearsal report saved to {report_dir / "rehearsal_report.json"}')


if __name__ == '__main__':
    main()
