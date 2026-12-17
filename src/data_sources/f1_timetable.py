"""A published calendar fallback for the 2027 Bahrain opener."""
from __future__ import annotations

import hashlib
import json
from html.parser import HTMLParser

import fastf1
import pandas as pd
import requests


YEAR = 2027
ROUND = 1
EVENT = 'Bahrain Grand Prix'
OFFICIAL_TIMETABLE = 'https://www.formula1.com/en/racing/2027/bahrain'
SOURCE = 'Formula 1 published Bahrain timetable'
SESSIONS = ('Practice 1', 'Sprint Qualifying', 'Sprint', 'Qualifying', 'Race')
PUBLISHED = ('https://schema.org/EventScheduled', 'https://schema.org/EventRescheduled')


class _StructuredEvents(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks = []
        self._block = None

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json':
            self._block = []

    def handle_data(self, data):
        if self._block is not None:
            self._block.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self._block is not None:
            self.blocks.append(''.join(self._block))
            self._block = None


def parse_bahrain_timetable(html):
    parser = _StructuredEvents()
    parser.feed(html)
    events = []
    for block in parser.blocks:
        try:
            event = json.loads(block)
        except json.JSONDecodeError:
            continue
        if (isinstance(event, dict) and event.get('@type') == 'SportsEvent'
                and event.get('@id') == OFFICIAL_TIMETABLE):
            events.append(event)
    if len(events) != 1 or events[0].get('eventStatus') not in PUBLISHED:
        raise ValueError('Formula 1 did not publish one current Bahrain timetable.')
    sessions = events[0].get('subEvent')
    if not isinstance(sessions, list) or len(sessions) != len(SESSIONS):
        raise ValueError('Formula 1 Bahrain timetable does not contain the full Sprint weekend.')
    row = {'RoundNumber': ROUND, 'EventName': EVENT, 'Location': 'Sakhir',
           'ScheduleSource': SOURCE, 'ScheduleUrl': OFFICIAL_TIMETABLE,
           'ScheduleSha256': hashlib.sha256(html.encode('utf-8')).hexdigest()}
    starts = {}
    for session in sessions:
        if not isinstance(session, dict) or session.get('eventStatus') not in PUBLISHED:
            raise ValueError('Formula 1 Bahrain timetable contains an unpublished session.')
        name, _, event = str(session.get('name', '')).partition(' - ')
        date = session.get('startDate')
        start = pd.to_datetime(date, errors='coerce') if isinstance(date, str) else pd.NaT
        if (event != EVENT or name not in SESSIONS or name in starts or pd.isna(start)
                or start.tzinfo is None or start.tz_convert('UTC').year != YEAR):
            raise ValueError('Formula 1 Bahrain timetable has an ambiguous session or missing UTC offset.')
        starts[name] = start.tz_convert('UTC').isoformat()
    for index, name in enumerate(SESSIONS, 1):
        row[f'Session{index}'] = name
        row[f'Session{index}DateUtc'] = starts[name]
    if not _valid_bahrain_row(row):
        raise ValueError('Formula 1 Bahrain timetable has duplicate or out-of-order session starts.')
    row['EventDate'] = starts['Race']
    return row


def _valid_bahrain_row(row):
    starts = [pd.to_datetime(row.get(f'Session{i}DateUtc'), errors='coerce', utc=True)
              for i in range(1, 6)]
    return (row.get('EventName') == EVENT
            and tuple(row.get(f'Session{i}') for i in range(1, 6)) == SESSIONS
            and all(pd.notna(start) and start.year == YEAR for start in starts)
            and all(first < second for first, second in zip(starts, starts[1:])))


def forecast_schedule(year, *, include_testing=None):
    """Keep FastF1 as the primary calendar and fill only the supported race."""
    try:
        schedule = (fastf1.get_event_schedule(year) if include_testing is None
                    else fastf1.get_event_schedule(year, include_testing=include_testing))
    except (ValueError, requests.RequestException):
        schedule = pd.DataFrame()
    if year != YEAR:
        return schedule
    rounds = schedule.get('RoundNumber', pd.Series(index=schedule.index, dtype=int))
    bahrain = schedule[rounds.eq(ROUND)]
    if len(bahrain) == 1 and _valid_bahrain_row(bahrain.iloc[0]):
        return schedule
    remaining = schedule[~rounds.eq(ROUND)]
    try:
        response = requests.get(OFFICIAL_TIMETABLE, timeout=10)
        response.raise_for_status()
        if response.url != OFFICIAL_TIMETABLE:
            raise ValueError('Formula 1 returned a different timetable URL.')
        row = parse_bahrain_timetable(response.text)
    except (ValueError, requests.RequestException):
        return remaining
    return pd.concat([remaining, pd.DataFrame([row])], ignore_index=True)
