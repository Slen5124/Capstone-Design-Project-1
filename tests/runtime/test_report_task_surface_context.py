"""A stored surface estimate belongs beneath its matching AI Gantt task."""
import copy
import math
from pathlib import Path
import sys

import pytest
from PIL import Image
from pypdf import PdfReader

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/reporting'))
from report_renderer import Renderer
from report_photo_fixtures import oxblue_card, oxblue_manifest
from report_worker import validate_pdf


TASK45='b7b2d08d-8247-4a4f-8eb5-01262a1c9732'


@pytest.fixture
def report(tmp_path):
    tasks=[]
    for source in (36,38,39,40,41,42,45,43,44):
        tasks.append({'task_id':TASK45 if source==45 else 'task-'+str(source),
            'source_task_id':str(source),'task_name':'Hang Drywall' if source==45 else 'Task '+str(source),
            'source':'manager','processing_route':'ai' if source==45 else None,
            'surface_type':'wall' if source==45 else None,'mapping_role':'surface_context',
            'planned_start':'2025-02-18' if source==45 else '2025-02-17',
            'planned_finish':'2025-02-24' if source==45 else '2025-02-21',
            'photos':[{'file_id':'manager-'+str(source),'date':'2025-02-18',
                       'source':'manager','progress_percent':100,'description':'DEMO manager report'}],
            'analyses':[],'observation_ids':[]})
    reference={'date':'2025-02-19','photo_file_id':'original-wed','candidate_id':'actual-candidate',
        'generated_utc':'2026-12-02T11:37:52.441190+00:00','location_code':'oxblue-brea',
        'selection_state':'finalized','review_state':'auto_valid','source_type':'vision_runtime',
        'measurement_scope':'semantic_detected_surface_union','mapping_role':'surface_context',
        'is_task_progress':False,'mapping_context':{'related_task_context':[{
            'task_id':TASK45,'source_task_id':'45','surface_type':'wall',
            'context_type':'active_on_capture','mapping_role':'surface_context','is_task_progress':False}]},
        'surfaces':{'wall':{'status':'estimated','held':False,'installed_percent':88.743966783,
                            'effective_installed_fraction':.88743966783,'overlay_file_id':'wall-overlay'},
                    'ceiling':{'status':'estimated','held':True,'installed_percent':.28,'effective_installed_fraction':None},
                    'floor':{'status':'estimated','held':True,'installed_percent':.14,'effective_installed_fraction':None}},
        'artifact_files':[{'artifact_key':'installation_overlay','file_id':'all-overlay','filename':'installation_overlay.png'},
                          {'artifact_key':'wall_installation_overlay','file_id':'wall-overlay','filename':'wall_installation_overlay.png'}]}
    payload={'site_code':'brea','site_name':'Brea','schedule_version':'v001','week':7,
        'period_start':'2025-02-17','period_end':'2025-02-23','tasks':tasks,
        'daily_site_photos':[oxblue_card({'date':f'2025-02-{day}','file_id':name,'source':'daily_record',
                             'analysis_status':'unanalyzed','is_demo':False}, 'brea')
                            for day,name in zip(range(17,22),('mon','tue','original-wed','thu','fri'))],
        'daily_surface_references':[reference],'extension_requests':[],
        'next_week_tasks':[{'task_id':'task-next','source_task_id':'48','task_name':'Above Ceiling Insp',
                            'planned_start':'2025-02-24','planned_finish':'2025-02-24'}]}
    payload['asset_manifest']=oxblue_manifest(payload['daily_site_photos'])
    files={}
    for index,name in enumerate(['mon','tue','original-wed','thu','fri','wall-overlay','all-overlay',
                                 *['manager-'+str(s) for s in (36,38,39,40,41,42,45,43,44)]]):
        path=tmp_path/(name+'.png');Image.new('RGB',(160,90),(index*13%255,80,130)).save(path);files[name]=path
    return Renderer(payload,tmp_path/'report.pdf',lambda fid:files[fid]),tasks[6],reference


def test_only_stored_matching_ai_task_claims_reference_without_changing_progress(report):
    renderer,task,reference=report
    before=copy.deepcopy(renderer.p)
    assert renderer.task_surface_references(task)==[reference]
    assert all(renderer.task_surface_references(other)==[] for other in renderer.tasks if other['task_id']!=TASK45)
    assert renderer.p==before and task['source']=='manager' and task['observation_ids']==[]


@pytest.mark.parametrize('change',['wrong_task','context_surface','task_surface','held','rejected','not_finalized',
                                  'wrong_week','route','scope','reference_progress','context_progress',
                                  'missing_context','invalid_effective','missing_effective','nonestimated'])
def test_unapproved_or_unrelated_surface_context_is_not_claimed(report,change):
    renderer,task,reference=report
    context=reference['mapping_context']['related_task_context'][0]
    if change=='wrong_task':context['task_id']='other-task'
    elif change=='context_surface':context['surface_type']='ceiling'
    elif change=='task_surface':task['surface_type']='floor'
    elif change=='held':reference['surfaces']['wall']['held']=True
    elif change=='rejected':reference['review_state']='rejected'
    elif change=='not_finalized':reference['selection_state']='collecting'
    elif change=='wrong_week':reference['date']='2025-02-12'
    elif change=='route':task['processing_route']='manager'
    elif change=='scope':reference['measurement_scope']='fixed_target_roi'
    elif change=='reference_progress':reference['is_task_progress']=True
    elif change=='context_progress':context['is_task_progress']=True
    elif change=='missing_context':reference['mapping_context']['related_task_context']=[]
    elif change=='invalid_effective':reference['surfaces']['wall']['effective_installed_fraction']=math.nan
    elif change=='missing_effective':reference['surfaces']['wall']['effective_installed_fraction']=None
    elif change=='nonestimated':reference['surfaces']['wall']['status']='held'
    assert renderer.task_surface_references(task)==[]


def test_status_uses_approved_ai_surface_and_preserves_manager_input_separately(report):
    renderer,task,_=report
    rows=[];renderer.table_pages=lambda *a,**k:rows.extend(a[3]);renderer.status()
    row=next(r for r in rows if 'ID 45' in r[0])
    assert row[2]=='AI surface analysis'
    assert row[3]=='AI wall surface: 88.7%'
    assert row[4]=='AI observation available'
    assert task['source']=='manager' and task['photos'][0]['progress_percent']==100


def test_surface_analysis_alone_does_not_become_task_progress_or_schedule_completion(report):
    renderer,task,_=report
    task['source']='missing';renderer.photos[TASK45]=[]
    rows=[];renderer.table_pages=lambda *a,**k:rows.extend(a[3]);renderer.status()
    row=next(r for r in rows if 'ID 45' in r[0])
    assert '88.7%' in row[3] and 'Manager progress' not in row[3]
    assert row[4]=='AI observation available'


def test_task_ai_primary_pages_replace_manager_demo_and_preserve_full_pdf_contract(report):
    renderer,task,_=report
    before=copy.deepcopy(renderer.p)
    manifest=renderer.build()
    assert manifest['page_count']==18
    pages=manifest['pages'];ai=[p for p in pages if p['task_id']==TASK45]
    assert [p['kind'] for p in ai]==['task_detail','ai_surface_overlays','ai_surface_history']
    assert ai[0]['title'].startswith('06.1.1  Hang Drywall')
    position=pages.index(ai[0])
    reader=PdfReader(renderer.out)
    text=reader.pages[position].extract_text()
    assert '45' in text and '18 FEB - 24 FEB / 2025' in text and '88.7%' in text
    assert 'Wall surface' in text and 'Ceiling installation' not in text and 'Floor installation' not in text
    assert 'Surface installation estimate' in text and '2026-12-02' in text
    assert 'MANAGER-REPORTED PROGRESS' not in text and '100%' not in text
    overview=reader.pages[1].extract_text()
    assert 'Hang Drywall' in overview and 'Section 06.1' in overview and 'Section 05.AI' not in overview
    assert 'wall-overlay' in manifest['asset_ids'] and 'all-overlay' not in manifest['asset_ids']
    assert validate_pdf(renderer.out.read_bytes(),manifest,renderer.p)==18
    assert renderer.p==before and task['source']=='manager' and task['observation_ids']==[]


def test_unclaimed_reference_retains_existing_generic_page(report):
    renderer,_,reference=report
    reference['mapping_context']['related_task_context'][0]['task_id']='unrelated-task'
    manifest=renderer.build();ai=[p for p in manifest['pages'] if p['kind']=='ai_surface_reference']
    assert len(ai)==1 and ai[0]['task_id'] is None and ai[0]['title'].startswith('05.AI')
    assert 'all-overlay' in manifest['asset_ids']


def test_explicit_empty_reference_list_does_not_fall_back_to_global_references(report):
    renderer,_,_=report
    renderer.surface_reference_pages(5,references=[])
    assert renderer.pages==[]
