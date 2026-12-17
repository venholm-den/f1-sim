import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from src.data_sources.fia_documents import (FIA_DOCUMENT_COLUMNS, FIA_F1_DOCUMENTS_URL,
                                           discover_fia_f1_documents_url, merge_fia_document_rows)
from src.data_sources.fia_extraction import parse_document, grid_penalty_records
from src.data_sources.fia_sync import derived_rows, refresh, extract_pdf
from src.data_sources.fia_asof import context_asof, feature_cutoff
from src.grid import _extract_fia_official_grid, build_grid_features
from tests.test_prediction_data import roster


def row(**changes):
    return {**dict.fromkeys(FIA_DOCUMENT_COLUMNS, ''), 'year':2025, 'event':'GP',
            'session':'R', 'document_type':'starting grid', 'doc_number':'Doc 20',
            'document_title':'Final Starting Grid', 'document_url':'https://www.fia.com/grid.pdf',
            'published_at':'01.03.25 12:00 CET', 'status':'metadata', **changes}


def document(text):
    return {'pages':[{'text':text, 'columns':[]}]}


def decision(text, title='Infringement - Car 1 - PU elements', reason='10 places per component, 40 places total.'):
    return grid_penalty_records(document('No / Driver 1 - Max Verstappen\nDecision '+text+'\nReason '+reason),
        row(document_title=title, document_type='infringement'), roster())


@pytest.mark.parametrize('text,kind,places,target', [
    ('Drop of 40 grid positions in the next Race in which the driver participates.', 'grid_drop',40,'R'),
    ('No penalty applied.', 'no_penalty',None,'R'),
    ('No further action.', 'no_penalty',None,'R'),
    ('Required to start the Sprint from the pit lane.', 'pit_lane',None,'S'),
    ('Required to start the Race from the pit lane.', 'pit_lane',None,'R'),
    ('Start from the back of the grid in the next Race.', 'back_of_grid',None,'R'),
    ('A 5 place grid penalty.', 'grid_drop',5,''),
    ('A drop of one grid position for the next race in which the driver competes.\nOne penalty point is imposed, making a total of 4 for the 12 month period.', 'grid_drop',1,'R'),
    ('A three-place grid penalty for the next Sprint.', 'grid_drop',3,'S'),
    ('A FIVE place starting grid penalty for the next Race.', 'grid_drop',5,'R'),
])
def test_explicit_decision_has_one_sanction_and_its_own_target(text,kind,places,target):
    result = decision(text)
    assert len(result)==1
    assert (result[0]['PenaltyType'],result[0]['GridPlaces'],result[0]['TargetSession'])==(kind,places,target)


def test_reason_and_summons_are_not_sanctions_and_wrong_identity_is_rejected():
    assert decision('A reprimand.',reason='A 10 place grid penalty was considered.')==[]
    assert decision('One penalty point is imposed.',reason='A three place grid penalty was considered.')==[]
    assert decision('A drop of twenty one grid positions for the next Race.')==[]
    assert decision('Drop of 10 grid positions in the next Race.',title='Summons - Car 1')==[]
    with pytest.raises(ValueError,match='contradicts'):
        decision('Drop of 10 grid positions in the next Race.',title='Infringement - Car 4')


def test_plural_grid_footnotes_and_original_decision_are_not_added_twice():
    doc = document('1 1 Max Verstappen\n2 4 Lando Norris\nCars 1 & 4 - 5 place grid penalties - Stewards documents no. 18 & 19')
    result = grid_penalty_records(doc,row(),roster())
    assert [(r['Driver'],r['GridPlaces']) for r in result]==[('VER',5),('NOR',5)]
    note = document('1 1 Max Verstappen\n2 4 Lando Norris\nCar 1 - 40 place grid penalty - Stewards document no. 19')
    rows,_ = derived_rows(note,row(),roster(),'sha','2025-03-01T11:01:00Z')
    original,_ = derived_rows(document('No / Driver 1 - Max Verstappen\nDecision Drop of 40 grid positions in the next Race.\nReason PU'),
        row(doc_number='Doc 19',document_type='infringement',document_title='Infringement - Car 1',
            document_url='https://www.fia.com/decision.pdf'),roster(),'other','2025-03-01T11:01:00Z')
    context = context_asof(merge_fia_document_rows(pd.DataFrame(),rows+original),2025,'GP','2025-03-01T12:00:00Z')
    assert len(context['penalties'])==1
    assert context['penalties'].iloc[0].document_type=='infringement'


def complete_grid():
    rows,_ = derived_rows(document('1 1 Max Verstappen\n2 4 Lando Norris'),row(),roster(),'sha','2025-03-01T11:02:00Z')
    return merge_fia_document_rows(pd.DataFrame(),rows)


def test_both_publication_and_observation_must_precede_cutoff():
    frame = complete_grid()
    assert context_asof(frame,2025,'GP','2025-03-01T11:01:00Z')['official_grid'].empty
    assert len(context_asof(frame,2025,'GP','2025-03-01T11:03:00Z')['official_grid'])==2
    frame.loc[:,'published_at']='01.03.25 14:00 CET'
    assert context_asof(frame,2025,'GP','2025-03-01T12:00:00Z')['official_grid'].empty
    frame.loc[:,'published_at']='undated'
    assert context_asof(frame,2025,'GP','2025-03-01T14:00:00Z')['official_grid'].empty
    with pytest.raises(ValueError,match='timezone'):
        context_asof(frame,2025,'GP','2025-03-01 14:00')


def test_truncated_ambiguous_or_new_unparsed_grid_does_not_fall_back():
    frame = complete_grid()
    assert context_asof(frame.iloc[:1],2025,'GP','2025-03-01T12:00:00Z')['official_grid'].empty
    other = frame.copy();other['pdf_sha256']='different'
    assert context_asof(pd.concat([frame,other]),2025,'GP','2025-03-01T12:00:00Z')['official_grid'].empty
    latest = row(doc_number='Doc 21',published_at='01.03.25 12:30 CET',first_seen_at_utc='2025-03-01T11:31:00Z')
    assert context_asof(merge_fia_document_rows(frame,[latest]),2025,'GP','2025-03-01T12:00:00Z')['official_grid'].empty


def test_recalled_grid_is_excluded_only_after_recall_is_observed():
    frame = merge_fia_document_rows(complete_grid(),[row(status='recalled',first_seen_at_utc='2025-03-01T11:30:00Z')])
    assert len(context_asof(frame,2025,'GP','2025-03-01T11:15:00Z')['official_grid'])==2
    assert context_asof(frame,2025,'GP','2025-03-01T12:00:00Z')['official_grid'].empty


def test_no_penalty_and_sprint_are_retained_but_not_race_penalties():
    records=[]
    for i, text in enumerate(['No penalty applied.','Required to start the Sprint from the pit lane.']):
        extracted,_ = derived_rows(document('No / Driver 1 - Max Verstappen\nDecision '+text+'\nReason Test'),
            row(document_title='Infringement - Car 1',document_type='infringement',doc_number=f'Doc {i}'),
            roster(),'sha','2025-03-01T11:02:00Z')
        records.extend(extracted)
    assert len(records)==2
    assert context_asof(merge_fia_document_rows(pd.DataFrame(),records),2025,'GP','2025-03-01T12:00:00Z')['penalties'].empty


def test_entry_list_tla_and_car_number_must_match():
    doc = document('1 VER Max Verstappen NED Red Bull\n4 NOR Lando Norris GBR McLaren')
    assert len(parse_document(doc,row(document_title='Entry List'),roster())[1])==2
    with pytest.raises(ValueError,match='Unmapped'):
        parse_document(document('99 VER Max Verstappen NED Red Bull\n4 NOR Lando Norris GBR McLaren'),row(document_title='Entry List'),roster())


def test_font_verified_car_number_superscript_is_removed_without_guessing():
    from scripts.extract_fia_pdf_text import without_car_number_footnotes
    base={'text':'1','x0':40,'x1':46,'top':100,'bottom':111,'size':11}
    marker={'text':'2','x0':46.1,'x1':50,'top':99,'bottom':106,'size':7}
    fake=Mock();fake.width=600;fake.extract_words.return_value=[base,marker]
    fake.filter.return_value.extract_text.return_value='1 Max Verstappen NED Red Bull'
    clean,removed=without_car_number_footnotes(fake)
    assert removed[0]['base']=='1' and removed[0]['marker']=='2'
    predicate=fake.filter.call_args.args[0]
    assert not predicate({'object_type':'char',**marker})
    assert predicate({'object_type':'char',**base})
    doc=document('12 Max Verstappen NED Red Bull\n4 Lando Norris GBR McLaren')
    with pytest.raises(ValueError,match='Unmapped'):
        parse_document(doc,row(document_title='Entry List'),roster())
    doc['pages'][0]['entry_text']=clean+'\n4 Lando Norris GBR McLaren'
    assert len(parse_document(doc,row(document_title='Entry List'),roster())[1])==2


def test_same_size_digit_is_never_stripped_as_a_footnote():
    from scripts.extract_fia_pdf_text import without_car_number_footnotes
    fake=Mock();fake.width=600
    fake.extract_words.return_value=[{'text':'63','x0':40,'x1':52,'top':100,'bottom':111,'size':11},
                                     {'text':'1','x0':52.1,'x1':58,'top':100,'bottom':111,'size':11}]
    fake.filter.return_value.extract_text.return_value='631 George Russell'
    assert without_car_number_footnotes(fake)[1]==[]


def test_unparsed_changed_grid_is_not_replaced_by_an_older_verified_pdf():
    frame=merge_fia_document_rows(complete_grid(),[row(status='review_required',
        pdf_sha256='new_sha',extraction_version='fia_v2',first_seen_at_utc='2025-03-01T11:30:00Z')])
    assert len(context_asof(frame,2025,'GP','2025-03-01T11:15:00Z')['official_grid'])==2
    assert context_asof(frame,2025,'GP','2025-03-01T12:00:00Z')['official_grid'].empty


def test_incomplete_official_roster_cannot_partially_override_qualifying():
    from tests.test_grid import FakeQualifyingSession
    features=pd.DataFrame({'Driver':['RUS','HAM','ANT','LEC'],'Team':['A','A','A','A'],'model_pace':[0,.1,.2,.3]})
    context={'official_grid':pd.DataFrame({'Driver':['RUS','HAM'],'fia_grid_position':[2,1]})}
    result=build_grid_features(features,pd.DataFrame(),current_session_type='Q',current_session=FakeQualifyingSession(),fia_context=context)
    assert result.set_index('Driver').loc['RUS','grid_position']==1
    assert result.grid_source.eq('actual_session_results').all()


def test_explicit_pit_lane_and_withdrawal_are_not_pole_position():
    rows,_ = derived_rows(document('1 1 Max Verstappen\nDRIVERS REQUIRED TO START FROM THE PIT LANE\n4 Lando Norris'),
        row(),roster(),'sha','2025-03-01T11:02:00Z')
    context = context_asof(merge_fia_document_rows(pd.DataFrame(),rows),2025,'GP','2025-03-01T12:00:00Z')
    grid = _extract_fia_official_grid(context).set_index('Driver')
    assert grid.loc['NOR','fia_grid_position']==3 and grid.loc['NOR','fia_pit_lane_start']
    rows,_ = derived_rows(document('1 1 Max Verstappen\nCar 4 - Withdrawn - Stewards document no. 5'),
        row(),roster(),'sha','2025-03-01T11:02:00Z')
    context = context_asof(merge_fia_document_rows(pd.DataFrame(),rows),2025,'GP','2025-03-01T12:00:00Z')
    assert len(context['official_grid'])==2
    assert _extract_fia_official_grid(context).empty


def listing_html():
    return '<html><div class="event-title">GP</div><li class="document-row"><a href="/grid.pdf"><div class="title">Final Starting Grid</div></a><div class="doc-number">20</div><div class="published">01.03.25 12:00 CET</div></li></html>'


def mocked_get(url,**kwargs):
    response=Mock()
    response.status_code=200
    response.headers={}
    response.text=listing_html()
    response.content=b'%PDF-test'
    response.iter_content.return_value=[b'%PDF-test']
    return response


def test_new_fia_season_comes_only_from_the_championship_selector():
    season = f'{FIA_F1_DOCUMENTS_URL}/season/season-2027-2510'
    option = f'<option value="{season}">SEASON 2027</option>'
    assert discover_fia_f1_documents_url(2027, '<option value="">Season</option>' + option) == season
    assert discover_fia_f1_documents_url(2027, option.replace('www.fia.com', 'example.com')) is None
    assert discover_fia_f1_documents_url(2028, option) is None
    with pytest.raises(ValueError, match='Multiple'):
        discover_fia_f1_documents_url(2027, option + option.replace('2510', '2511'))


def test_refresh_waits_for_new_season_selector_then_collects_it(tmp_path):
    homepage = mocked_get('')
    homepage.text = '<html><select></select></html>'
    season_url = f'{FIA_F1_DOCUMENTS_URL}/season/season-2027-2510'
    seen = []

    def get(url, **kwargs):
        seen.append(url)
        return homepage if url == FIA_F1_DOCUMENTS_URL else mocked_get(url, **kwargs)

    kwargs = dict(force=True, year=2027, get=get, roster_loader=lambda *args: roster(),
                  extractor=lambda *args: document('1 1 Max Verstappen\n2 4 Lando Norris'))
    blocked = refresh(tmp_path, now='2027-03-13T11:00:00Z', **kwargs)
    assert blocked['previous_index_preserved'] and 'No FIA Formula 1 archive link' in blocked['error']
    assert seen == [FIA_F1_DOCUMENTS_URL]
    homepage.text = f'<html><option value="{season_url}">SEASON 2027</option></html>'
    result = refresh(tmp_path, now='2027-03-13T11:05:00Z', **kwargs)
    assert result['status'] == 'completed' and result['source_listing_url'] == season_url
    assert seen[1:3] == [FIA_F1_DOCUMENTS_URL, season_url]


def test_refresh_is_atomic_backed_up_throttled_and_preserves_version_observation(tmp_path):
    directory=tmp_path/'data/fia_documents';directory.mkdir(parents=True)
    index=directory/'fia_document_index.csv'
    pd.DataFrame([row(document_title='Old metadata',document_url='https://www.fia.com/old.pdf')]).to_csv(index,index=False)
    before=index.read_bytes()
    kwargs=dict(force=True,year=2025,get=mocked_get,roster_loader=lambda *a:roster(),
        extractor=lambda *a:document('1 1 Max Verstappen\n2 4 Lando Norris'))
    result=refresh(tmp_path,now='2025-03-01T11:02:00Z',**kwargs)
    assert result['status']=='completed' and result['review_required']==0
    assert __import__('pathlib').Path(result['index_backup']).read_bytes()==before
    assert len(pd.read_csv(index))==4
    later=refresh(tmp_path,now='2025-03-01T11:04:00Z',**kwargs)
    context=context_asof(pd.read_csv(index).fillna(''),2025,'GP','2025-03-01T11:03:00Z')
    assert len(context['official_grid'])==2  # rechecking must not reset first seen
    (tmp_path/'config').mkdir();(tmp_path/'config/fia_sync.json').write_text('{"enabled":true}')
    assert refresh(tmp_path,now='2025-03-01T11:05:00Z')['status']=='not_due'
    assert later['rows_added']==0


def test_refresh_keeps_sprint_recall_observation_separate_from_the_original_listing(tmp_path):
    response = mocked_get('')
    response.text = listing_html().replace('Final Starting Grid', 'Final Sprint Starting Grid')
    kwargs = dict(force=True, year=2025, get=lambda *a, **k: response, roster_loader=lambda *a: roster(),
                  extractor=lambda *a: document('1 1 Max Verstappen\n2 4 Lando Norris'))
    refresh(tmp_path, now='2025-03-01T11:02:00Z', **kwargs)
    response.text = response.text.replace('Final Sprint Starting Grid', 'Recalled: Final Sprint Starting Grid')
    refresh(tmp_path, now='2025-03-01T11:30:00Z', **kwargs)
    refresh(tmp_path, now='2025-03-01T11:40:00Z', **kwargs)
    index = pd.read_csv(tmp_path/'data/fia_documents/fia_document_index.csv').fillna('')
    assert index.status.eq('metadata').sum() == 1
    assert index.loc[index.status.eq('recalled'), 'first_seen_at_utc'].tolist() == ['2025-03-01T11:30:00+00:00']
    assert len(context_asof(index, 2025, 'GP', '2025-03-01T11:29:59Z')['sprint_grid']) == 2
    assert context_asof(index, 2025, 'GP', '2025-03-01T11:30:00Z')['sprint_grid'].empty


def test_refresh_failure_and_missing_pdf_runtime_preserve_metadata(tmp_path):
    directory=tmp_path/'data/fia_documents';directory.mkdir(parents=True)
    index=directory/'fia_document_index.csv'
    pd.DataFrame([row()]).to_csv(index,index=False)
    before=index.read_bytes()
    response=Mock();response.text='<html>unavailable</html>'
    result=refresh(tmp_path,force=True,year=2025,now='2025-03-01T11:02:00Z',get=lambda *a,**k:response)
    assert result['status']=='failed' and index.read_bytes()==before
    def missing(*a):
        raise RuntimeError('PDF parser unavailable')
    result=refresh(tmp_path,force=True,year=2025,now='2025-03-01T11:03:00Z',get=mocked_get,
                   roster_loader=lambda *a:roster(),extractor=missing)
    assert result['status']=='partial' and result['review_required']==1 and result['requires_review']
    assert 'verified_grid' not in pd.read_csv(index).status.values


def test_historical_cutoff_uses_session_end_and_live_cutoff_uses_now():
    session=SimpleNamespace(event={'Session5':'Race','Session5DateUtc':'2025-03-02T12:00:00Z'},
                            t0_date='2025-03-01T10:00:00Z',session_status=pd.DataFrame({'Time':[pd.Timedelta(hours=1)]}))
    assert pd.Timestamp(feature_cutoff(session,{},now='2025-03-01T11:02:00Z'))==pd.Timestamp('2025-03-01T11:02:00Z')
    assert pd.Timestamp(feature_cutoff(session,{},now='2025-03-03T12:00:00Z'))==pd.Timestamp('2025-03-01T11:00:00Z')
    with pytest.raises(ValueError,match='future'):
        feature_cutoff(session,{},'2025-03-04T12:00:00Z',now='2025-03-03T12:00:00Z')


def test_historical_cutoff_uses_session_start_when_timing_origin_is_unloaded():
    from fastf1.exceptions import DataNotLoadedError

    class Session:
        event = {'Session5': 'Race', 'Session5DateUtc': '2025-03-02T12:00:00Z'}
        date = pd.Timestamp('2025-03-01T10:00:00Z')
        session_status = pd.DataFrame({'Time': [pd.Timedelta(hours=1)]})

        @property
        def t0_date(self):
            raise DataNotLoadedError()

    assert pd.Timestamp(feature_cutoff(Session(), {}, now='2025-03-03T12:00:00Z')) == Session.date


def test_configured_layout_worker_precedes_basic_local_pdf_fallback(monkeypatch,tmp_path):
    from src.data_sources import fia_sync
    worker=tmp_path/'python.exe';worker.touch()
    monkeypatch.setattr(fia_sync.importlib.util,'find_spec',lambda name: object() if name=='pypdf' else None)
    run=Mock(return_value=SimpleNamespace(stdout=json.dumps(document('layout-aware text'))))
    monkeypatch.setattr(fia_sync.subprocess,'run',run)
    assert extract_pdf(tmp_path/'grid.pdf',worker)==document('layout-aware text')
    assert run.call_args.args[0][0]==str(worker)


def test_failed_configured_worker_does_not_silently_downgrade_layout(monkeypatch,tmp_path):
    from src.data_sources import fia_sync
    worker=tmp_path/'python.exe';worker.touch()
    monkeypatch.setattr(fia_sync.importlib.util,'find_spec',lambda name: object() if name=='pypdf' else None)
    monkeypatch.setattr(fia_sync.subprocess,'run',Mock(side_effect=RuntimeError('Worker failed')))
    with pytest.raises(RuntimeError,match='Worker failed'):
        extract_pdf(tmp_path/'grid.pdf',worker)


def test_missing_roster_retains_evidence_and_later_retry_recovers(tmp_path):
    kwargs=dict(force=True,year=2025,get=mocked_get,
                extractor=lambda *a:document('1 1 Max Verstappen\n2 4 Lando Norris'))
    blocked=refresh(tmp_path,now='2025-03-01T11:02:00Z',roster_loader=lambda *a:pd.DataFrame(),**kwargs)
    assert blocked['status']=='partial' and blocked['waiting_for_roster']==1
    pending=blocked['documents'][0]
    assert pending['status']=='waiting_for_roster'
    assert Path(pending['pdf_path']).read_bytes()==b'%PDF-test'
    assert Path(pending['text_path']).is_file()
    (tmp_path/'config').mkdir();(tmp_path/'config/fia_sync.json').write_text('{"enabled":true}')
    throttled=refresh(tmp_path,year=2025,now='2025-03-01T11:03:00Z')
    assert throttled['status']=='not_due' and throttled['requires_review'] and throttled['waiting_for_roster']==1
    recovered=refresh(tmp_path,now='2025-03-01T11:04:00Z',roster_loader=lambda *a:roster(),**kwargs)
    assert recovered['status']=='completed' and recovered['waiting_for_roster']==0
    frame=pd.read_csv(tmp_path/'data/fia_documents/fia_document_index.csv').fillna('')
    assert context_asof(frame,2025,'GP','2025-03-01T11:03:00Z')['official_grid'].empty
    assert len(context_asof(frame,2025,'GP','2025-03-01T11:05:00Z')['official_grid'])==2


def test_reviewed_documents_cannot_starve_unprocessed_documents(tmp_path):
    html=listing_html().replace('</html>','<li class="document-row"><a href="/other.pdf"><div class="title">Infringement - Car 1 - PU elements</div></a><div class="doc-number">19</div><div class="published">01.03.25 11:00 CET</div></li></html>')
    def get(*a,**k):
        response=mocked_get(*a,**k);response.text=html
        return response
    kwargs=dict(force=True,year=2025,get=get,roster_loader=lambda *a:roster(),max_documents=1,
                extractor=lambda *a:document('Unsupported layout'))
    first=refresh(tmp_path,now='2025-03-01T11:02:00Z',**kwargs)
    assert first['documents'][0]['title']=='Final Starting Grid'
    assert first['pending_documents']==1 and first['requires_review']
    second=refresh(tmp_path,now='2025-03-01T11:04:00Z',**kwargs)
    assert second['documents'][0]['title']=='Infringement - Car 1 - PU elements'


def test_non_grid_decision_is_not_a_collection_failure(tmp_path):
    html=listing_html().replace('Final Starting Grid','Decision - Car 1 - Permission to start')
    def get(*a,**k):
        response=mocked_get(*a,**k);response.text=html
        return response
    result=refresh(tmp_path,force=True,year=2025,now='2025-03-01T11:02:00Z',get=get,
                   roster_loader=lambda *a:roster(),extractor=lambda *a:document('Decision Allowed to start the Race.\nReason Permission granted.'))
    assert result['status']=='completed' and result['review_required']==0
    assert result['documents'][0]['status']=='not_applicable'


def test_recorded_las_vegas_grid_has_complete_placement_and_five_penalties():
    fixture=json.loads((Path(__file__).parent/'fixtures/fia/las_vegas_2026_grid.json').read_text(encoding='utf-8'))
    identities=pd.DataFrame(fixture['roster'])
    source=row(year=2026,event=fixture['event'],doc_number='Doc 49',document_title='Provisional Starting Grid',
               document_url=fixture['source_url'],published_at='21.11.26 08:45 CET')
    records,kind=derived_rows(fixture['document'],source,identities,fixture['pdf_sha256'],'2026-11-21T18:30:00Z')
    assert kind=='grids'
    frame=merge_fia_document_rows(pd.DataFrame(),records)
    context=context_asof(frame,2026,fixture['event'],'2026-11-21T18:31:00Z')
    grid=context['official_grid'].set_index('Driver')
    assert len(grid)==22 and set(grid.fia_grid_position)==set(range(1,23))
    assert grid.loc['ANT','fia_grid_position']==6
    assert grid.loc['SAI','fia_grid_position']==20
    assert grid.loc['STR','fia_grid_position']==21
    assert grid.loc['BEA','fia_grid_position']==22
    assert grid.loc['PIA','fia_grid_position']==17
    assert context['penalties'].set_index('driver').penalty_value.to_dict()=={'ANT':5,'SAI':10,'STR':10,'BEA':35,'PIA':10}


def test_grouped_grid_footnotes_do_not_duplicate_individual_decisions():
    rows,_=derived_rows(document('1 1 Max Verstappen\n2 4 Lando Norris\nCars 1 & 4 - 5 place grid penalties - Stewards document nos. 18 & 19'),
                        row(),roster(),'grid_sha','2025-03-01T11:02:00Z')
    for car,number,name in [(1,18,'Max Verstappen'),(4,19,'Lando Norris')]:
        records,_=derived_rows(document(f'No / Driver {car} - {name}\nDecision Drop of 5 grid positions for the next Race.\nReason PU'),
                              row(document_title=f'Infringement - Car {car}',document_type='infringement',doc_number=f'Doc {number}',
                                  document_url=f'https://www.fia.com/car{car}.pdf'),roster(),f'sha{car}','2025-03-01T11:01:00Z')
        rows.extend(records)
    penalties=context_asof(merge_fia_document_rows(pd.DataFrame(),rows),2025,'GP','2025-03-01T12:00:00Z')['penalties']
    assert len(penalties)==2 and penalties.document_type.eq('infringement').all()


@pytest.mark.parametrize('known_drops',[[40],[40,20]])
def test_aggregate_grid_summary_replaces_incomplete_decisions_without_double_counting(known_drops):
    rows,_=derived_rows(document('1 1 Max Verstappen\n2 4 Lando Norris\nCar 1 - 60 place grid penalty - Stewards document nos. 18 & 19'),
                        row(),roster(),'grid_sha','2025-03-01T11:02:00Z')
    for i,drop in enumerate(known_drops):
        records,_=derived_rows(document(f'No / Driver 1 - Max Verstappen\nDecision Drop of {drop} grid positions for the next Race.\nReason PU'),
                              row(document_title='Infringement - Car 1',document_type='infringement',doc_number=f'Doc {18+i}',
                                  document_url=f'https://www.fia.com/drop{i}.pdf',published_at='01.03.25 11:00 CET'),
                              roster(),f'sha{i}','2025-03-01T10:01:00Z')
        rows.extend(records)
    penalties=context_asof(merge_fia_document_rows(pd.DataFrame(),rows),2025,'GP','2025-03-01T12:00:00Z')['penalties']
    assert pd.to_numeric(penalties.penalty_value).sum()==60
    assert len(penalties)==(1 if len(known_drops)==1 else 2)
