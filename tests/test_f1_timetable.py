import json
from types import SimpleNamespace

import fastf1
import pandas as pd
import pytest

from src.app_services import beta, weekend_briefing
from src.collect import load_pre_fp1_session
from src.data_sources import f1_timetable


def published_event():
    dates = ('2027-03-12T14:30:00+03:00', '2027-03-12T15:30:00Z', '2027-03-13T12:00:00Z',
             '2027-03-13T16:00:00Z', '2027-03-14T15:00:00Z')
    status = 'https://schema.org/EventScheduled'
    return {'@type': 'SportsEvent', '@id': f1_timetable.OFFICIAL_TIMETABLE, 'eventStatus': status,
            'subEvent': [{'name': f'{name} - Bahrain Grand Prix', 'startDate': start, 'eventStatus': status}
                         for name, start in zip(f1_timetable.SESSIONS, dates)]}


def html(*events):
    return ''.join(f'<script type="application/ld+json">{json.dumps(event)}</script>' for event in events)


@pytest.fixture
def official(monkeypatch):
    def schedule(year, **kwargs):
        if year == 2026:
            raise ValueError('Provider unavailable')
        return pd.DataFrame()

    def response(url, **kwargs):
        assert url == f1_timetable.OFFICIAL_TIMETABLE
        return SimpleNamespace(url=url, text=html(published_event()), raise_for_status=lambda: None)

    monkeypatch.setattr(fastf1, 'get_event_schedule', schedule)
    monkeypatch.setattr(f1_timetable.requests, 'get', response)
    monkeypatch.setattr(fastf1.Cache, 'enable_cache', lambda _: None)


@pytest.mark.parametrize('invalid', ['wrong_page', 'missing_race', 'duplicate', 'naive', 'cancelled', 'same_start'])
def test_rejects_timetables_without_unambiguous_published_utc_sessions(invalid):
    event = published_event()
    if invalid == 'wrong_page':
        event['@id'] = 'https://www.formula1.com/en/racing/2027/australia'
    elif invalid == 'missing_race':
        event['subEvent'].pop()
    elif invalid == 'naive':
        event['subEvent'][0]['startDate'] = '2027-03-12T11:30:00'
    elif invalid == 'cancelled':
        event['subEvent'][-1]['eventStatus'] = 'https://schema.org/EventCancelled'
    elif invalid == 'same_start':
        event['subEvent'][1]['startDate'] = event['subEvent'][0]['startDate']
    payload = html(event, event) if invalid == 'duplicate' else html(event)
    with pytest.raises(ValueError):
        f1_timetable.parse_bahrain_timetable(payload)


def test_calendar_fallback_provides_pre_context_and_briefing(official, tmp_path, monkeypatch):
    monkeypatch.setattr(beta, 'utc_now', lambda: pd.Timestamp('2026-12-11T08:00:00Z'))
    monkeypatch.setattr(fastf1, 'get_session', lambda *a: pytest.fail('No future sessions should be loaded.'))
    forecast = beta.next_race(tmp_path)
    assert (forecast['year'], forecast['round'], forecast['session']) == (2027, 1, 'PRE')
    assert forecast['race_start_utc'] == '2027-03-14T15:00:00+00:00'
    assert forecast['schedule_source'] == f1_timetable.SOURCE
    assert forecast['available_sessions'] == []
    session, metadata = load_pre_fp1_session(2027, forecast['event'], timetable=forecast['timetable'])
    assert session.laps.empty and metadata['round'] == 1
    briefing = weekend_briefing.upcoming_weekend(tmp_path, pd.Timestamp('2026-12-11T08:00:00Z'))
    assert briefing['schedule_source'] == forecast['schedule_source']
    assert briefing['first_session_utc'] == '2027-03-12T11:30:00+00:00'
    assert next(row['start_utc'] for row in briefing['sessions'] if row['code'] == 'S') == '2027-03-13T12:00:00+00:00'


@pytest.mark.parametrize('timing,event,expected', [
    ('missing', f1_timetable.EVENT, 'PRE'),
    ('active', f1_timetable.EVENT, 'PRE'),
    ('complete', 'Bahrain Testing', 'PRE'),
    ('complete', f1_timetable.EVENT, 'FP1'),
])
def test_official_starts_cannot_promote_an_unconfirmed_session(official, tmp_path, monkeypatch, timing, event, expected):
    monkeypatch.setattr(beta, 'utc_now', lambda: pd.Timestamp('2027-03-12T15:00:00Z'))

    def get_session(year, name, code):
        assert (year, name, code) == (2027, f1_timetable.EVENT, 'FP1')
        if timing == 'missing':
            raise ValueError('Timing feed unavailable')
        states = ['Finished', 'Finalised'] if timing == 'complete' else ['Started']
        return SimpleNamespace(event={'EventName': event, 'RoundNumber': 1}, load=lambda **_: None,
                               session_status=pd.DataFrame({'Status': states}),
                               results=pd.DataFrame({'Abbreviation': ['AAA']}),
                               laps=pd.DataFrame({'LapTime': [pd.Timedelta(seconds=90)]}))

    monkeypatch.setattr(fastf1, 'get_session', get_session)
    context = beta.next_race(tmp_path)
    assert context['session'] == expected
    assert context['session_evidence'] == ({'FP1': 'completed_session_data'} if expected == 'FP1' else {})


def test_complete_fastf1_schedule_takes_priority(monkeypatch):
    row = f1_timetable.parse_bahrain_timetable(html(published_event()))
    schedule = pd.DataFrame([{key: value for key, value in row.items() if not key.startswith('Schedule')}])
    monkeypatch.setattr(fastf1, 'get_event_schedule', lambda year: schedule)
    monkeypatch.setattr(f1_timetable.requests, 'get', lambda *a, **k: pytest.fail('FastF1 calendar is complete.'))
    assert f1_timetable.forecast_schedule(2027) is schedule


def test_fallback_never_selects_bahrain_after_race_start(official, tmp_path, monkeypatch):
    monkeypatch.setattr(beta, 'utc_now', lambda: pd.Timestamp('2027-03-14T15:00:00Z'))
    with pytest.raises(ValueError, match='No upcoming race'):
        beta.next_race(tmp_path)
