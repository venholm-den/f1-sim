"""Publication-aware FIA context; never combine grid revisions or infer sanctions."""
from __future__ import annotations

import pandas as pd
from fastf1.exceptions import DataNotLoadedError

from src.data_sources.fia_extraction import published_utc, starting_grid_document


def _deduplicate_penalties(penalties):
    """Prefer decisions, using a later grid summary when decisions are incomplete.

    A grid note can refer to multiple cars or aggregate several decisions. It
    repeats their total; it is never an additional sanction to sum on top.
    """
    footnote = penalties.document_type.eq('grid_penalty')
    decisions = penalties[~footnote].sort_values('_published',ascending=False)
    decisions = decisions.drop_duplicates(['driver','decision_reference','penalty_type'])
    notes = penalties[footnote].sort_values('_published',ascending=False)
    summaries = []
    for (driver,kind), group in notes.groupby(['driver','penalty_type']):
        # Provisional and final grid summaries are revisions, not extra drops.
        latest = group[group._published.eq(group._published.max())]
        latest = latest.drop_duplicates(['decision_reference','penalty_value'])
        prior = decisions[decisions.driver.eq(driver) & decisions.penalty_type.eq(kind)
                          & decisions._published.le(latest._published.iloc[0])]
        if prior.empty:
            summaries.append(latest)
        elif kind=='grid_drop':
            known = pd.to_numeric(prior.penalty_value,errors='coerce').sum(min_count=1)
            total = pd.to_numeric(latest.penalty_value,errors='coerce').sum(min_count=1)
            if pd.isna(known) or pd.isna(total) or known!=total:
                # The published grid documents the total even if one of its
                # source decisions has not yet been collected. Keep that total
                # in place of, rather than in addition to, earlier decisions.
                decisions = decisions.drop(index=prior.index)
                summaries.append(latest)
    return pd.concat([decisions,*summaries],ignore_index=True)


def _select_grid(latest_listing):
    grids = latest_listing[latest_listing.status.eq('verified_grid')].copy()
    if not grids.empty:
        if not latest_listing.empty and latest_listing._published.max() > grids._published.max():
            grids = grids.iloc[:0]
        unparsed = latest_listing[latest_listing.status.eq('review_required')]
        if (not grids.empty and not unparsed.empty
                and unparsed._published.max() >= grids._published.max()
                and unparsed._seen.max() >= grids._seen.max()):
            grids = grids.iloc[:0]
    if not grids.empty:
        # A publication/PDF version is indivisible. Identical publication times
        # with different PDFs are ambiguous, not arbitrarily tie-broken.
        grids = grids[grids._published.eq(grids._published.max())]
        versions = grids[['document_url','pdf_sha256']].drop_duplicates()
        valid = (len(versions)==1 and grids.roster_size.notna().all()
                 and grids.roster_size.astype(float).eq(len(grids)).all()
                 and grids.driver.ne('').all() and not grids.driver.duplicated().any())
        positions = pd.to_numeric(grids.grid_position,errors='coerce')
        positive = positions[positions.gt(0)]
        pit = grids.pit_lane_start.astype(str).str.lower().eq('true')
        withdrawn = grids.withdrawn.astype(str).str.lower().eq('true')
        valid = (valid and not positive.duplicated().any() and positive.between(1,len(grids)).all()
                 and positions.notna().all() and positions.eq(positions.round()).all()
                 and (positions.gt(0) | (positions.eq(0)&pit) | (positions.eq(-1)&withdrawn)).all())
        if valid:
            grids['Driver'] = grids.driver
            grids['fia_grid_position'] = positions
            grids['fia_grid_source'] = grids.document_title
            grids['fia_pit_lane_start'] = pit
            grids['fia_withdrawn'] = withdrawn
            return grids.drop(columns=['_published','_seen'])
    return pd.DataFrame()


def context_asof(index, year, event, cutoff):
    empty = {name:pd.DataFrame() for name in ('official_grid','penalties','summons','classification',
                                              'sprint_grid','sprint_penalties')}
    if cutoff is None:
        return empty
    stamp = pd.Timestamp(cutoff)
    if stamp.tzinfo is None:
        raise ValueError('FIA cutoff must be timezone aware.')
    frame = index[index.year.eq(year) & index.event.str.casefold().eq(str(event).casefold())].copy()
    if frame.empty:
        return empty
    frame['_published'] = pd.to_datetime(frame.published_at.map(published_utc),utc=True,errors='coerce')
    frame['_seen'] = pd.to_datetime(frame.first_seen_at_utc,utc=True,errors='coerce',format='mixed')
    # Unobserved or undated extraction cannot qualify for a frozen forecast.
    frame = frame[frame._published.le(stamp) & frame._seen.le(stamp)]
    recalls = frame[frame.status.eq('recalled')]
    recalled_numbers = set(recalls.doc_number.dropna()) - {''}
    recalled_urls = set(recalls.document_url.dropna()) - {''}
    recalled = frame.doc_number.isin(recalled_numbers) | frame.document_url.isin(recalled_urls)
    active = frame[~recalled]
    grid_rows = active[active.session.eq('R') & active.document_title.str.contains(
        'starting grid',case=False,na=False) & ~active.document_title.str.contains('sprint',case=False,na=False)]
    empty['official_grid'] = _select_grid(grid_rows)
    penalties = active[active.status.eq('verified_decision') & active.penalty_type.isin(
        ['grid_drop','pit_lane','back_of_grid'])]
    sprint_penalties = penalties[penalties.target_session.eq('S')]
    sprint_listings = frame[frame.session.eq('S') & frame.document_title.map(
        lambda title: starting_grid_document(title, 'S'))].copy()
    if not sprint_listings.empty:
        # A recalled or superseded Sprint grid cannot reappear as an older FIA fallback.
        sprint_listings.loc[recalled.reindex(sprint_listings.index), 'status'] = 'review_required'
        sprint_grid = _select_grid(sprint_listings)
        if not sprint_grid.empty and not sprint_penalties._published.gt(sprint_listings._published.max()).any():
            empty['sprint_grid'] = sprint_grid
    if not sprint_penalties.empty:
        empty['sprint_penalties'] = _deduplicate_penalties(sprint_penalties).drop(columns=['_published','_seen'])
    penalties = penalties[penalties.target_session.eq('R')]
    if not penalties.empty:
        penalties = _deduplicate_penalties(penalties)
        empty['penalties'] = penalties.drop(columns=['_published','_seen'])
    return empty


def feature_cutoff(session, metadata, requested=None, *, now=None):
    """Live forecasts use collection time; historical replay uses session end."""
    current = pd.Timestamp(now or pd.Timestamp.now(tz='UTC'))
    if requested:
        stamp = pd.Timestamp(requested)
        if stamp.tzinfo is None or stamp > current:
            raise ValueError('Feature cutoff must be timezone aware and cannot be in the future.')
        return stamp.isoformat()
    if metadata.get('feature_cutoff_utc'):
        return feature_cutoff(session,{},metadata['feature_cutoff_utc'],now=current)
    event = getattr(session,'event',{})
    race_dates = [pd.to_datetime(event.get(f'Session{i}DateUtc'),utc=True,errors='coerce')
                  for i in range(1,6) if event.get(f'Session{i}') == 'Race']
    if any(pd.notna(date) and date>current for date in race_dates):
        return current.isoformat()
    try:
        status = session.session_status
        t0 = pd.to_datetime(session.t0_date,utc=True)
        times = pd.to_timedelta(status.Time,errors='coerce')
        if times.notna().any() and pd.notna(t0):
            return min(current,t0+times.max()).isoformat()
    except (AttributeError,KeyError,ValueError,TypeError,DataNotLoadedError):
        pass
    date = pd.to_datetime(getattr(session,'date',None),utc=True,errors='coerce')
    return min(current,date).isoformat() if pd.notna(date) else None
