from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/reporting'))
from report_renderer import Renderer
from report_photo_fixtures import oxblue_card, oxblue_manifest


def make_renderer(tmp_path, **values):
    if 'daily_site_photos' in values:
        values['daily_site_photos']=[oxblue_card(row,'test-costa-mesa') for row in values['daily_site_photos']]
        values['asset_manifest']=oxblue_manifest(values['daily_site_photos'])
    return Renderer({'site_code':'test-costa-mesa','week':6,'period_start':'2025-09-15',
                     'period_end':'2025-09-21','tasks':[],**values},tmp_path/'out.pdf',lambda x:x)


def test_daily_raw_photo_is_identified_without_claiming_ai_analysis(tmp_path):
    r=make_renderer(tmp_path,daily_site_photos=[{'date':'2025-09-17','file_id':'photo',
        'daily_record_id':'daily','source':'daily_record','analysis_status':'unanalyzed'}])
    messages=[];r.text=lambda x,y,t,*a,**k:messages.append(str(t));r.image=lambda *a,**k:None
    r.page=lambda *a,**k:None;r.daily(5)
    assert 'Original photo / AI not analyzed' in messages
    assert messages.count('No daily photo available')==4
    assert 'AI selected / analyzed' not in messages


def test_daily_rejected_photo_remains_visible_with_rejection_label(tmp_path):
    r=make_renderer(tmp_path,daily_site_photos=[{'date':'2025-09-17','file_id':'photo',
        'daily_record_id':'daily','source':'vision_candidate','analysis_status':'rejected'}])
    messages=[];images=[];r.text=lambda x,y,t,*a,**k:messages.append(str(t));r.image=lambda fid,*a,**k:images.append(fid)
    r.page=lambda *a,**k:None;r.daily(5)
    assert images==['photo']
    assert 'Source photo / AI rejected' in messages


def test_ai_reference_has_explicit_scope_and_suppresses_held_values(tmp_path):
    r=make_renderer(tmp_path,daily_surface_references=[{'date':'2025-09-21',
        'photo_file_id':'photo','location_code':'V07','is_task_progress':False,
        'selection_state':'held','review_state':'not_reviewed','surfaces':{
            'wall':{'installed_percent':13.99,'held':False},
            'floor':{'installed_percent':99,'held':True}}}])
    messages=[];pages=[];r.text=lambda x,y,t,*a,**k:messages.append(str(t));r.image=lambda *a,**k:None
    r.page=lambda title,kind,*a,**k:pages.append((title,kind))
    r.surface_reference_pages(5)
    assert len(pages)==1 and 'AI Vision' in pages[0][0]
    assert 'Surface installation estimate' in messages
    assert 'Wall installation' in messages and '14.0%' in messages
    assert all('not official' not in text.lower() for text in messages)
    assert 'floor: held / value excluded' in messages
    assert all('99%' not in t for t in messages if t.startswith('floor:'))


def test_overview_includes_valid_surface_analysis_without_calling_it_task_progress(tmp_path):
    from pypdf import PdfReader
    renderer=make_renderer(tmp_path,daily_surface_references=[{'date':'2025-09-17',
        'surfaces':{'wall':{'installed_percent':63.78,'held':False},
                    'floor':{'installed_percent':99,'held':True}}}])
    renderer.overview();renderer.c.save()
    text='\n'.join(page.extract_text() for page in PdfReader(tmp_path/'out.pdf').pages)
    assert 'AI Vision analysis' in text and '17 Sep: Wall' in text
    assert 'No vision analysis available' not in text
    assert 'Floor' not in text


def test_ai_report_prefers_all_surface_overlay_and_keeps_analysis_timestamp(tmp_path):
    renderer=make_renderer(tmp_path,daily_surface_references=[{'date':'2025-09-17',
        'photo_file_id':'source','generated_utc':'2026-12-02T11:21:52+00:00',
        'artifact_files':[{'file_id':'wall-only','artifact_key':'wall_installation_overlay'},
                          {'file_id':'all-surfaces','artifact_key':'installation_overlay'}],
        'surfaces':{'wall':{'installed_percent':63.78,'held':False}}}])
    images=[];messages=[]
    renderer.image=lambda file_id,*args,**kwargs:images.append(file_id)
    renderer.text=lambda x,y,text,*args,**kwargs:messages.append(str(text))
    renderer.page=lambda *args,**kwargs:None
    renderer.surface_reference_pages(5)
    assert images==['all-surfaces']
    assert any('2026-12-02' in text for text in messages)
    assert any('2025-09-17' in text for text in messages)


def test_weekday_photos_are_drawn_in_monday_to_friday_order(tmp_path):
    renderer=make_renderer(tmp_path,daily_site_photos=[{'date':f'2025-09-{day}',
        'file_id':name,'source':'daily_record','analysis_status':'unanalyzed'}
        for day,name in zip(range(15,20),('mon','tue','wed','thu','fri'))])
    images=[];messages=[]
    renderer.image=lambda file_id,*args,**kwargs:images.append(file_id)
    renderer.text=lambda x,y,text,*args,**kwargs:messages.append(str(text))
    renderer.page=lambda *args,**kwargs:None
    renderer.daily(5)
    assert images==['mon','tue','wed','thu','fri']
    assert all(day in messages for day in ('MON','TUE','WED','THU','FRI'))


@pytest.mark.parametrize('size',[(4096,1536),(1920,1080),(1200,1600)])
def test_daily_photo_keeps_all_source_edges_inside_the_card(tmp_path,size):
    from PIL import Image
    source=tmp_path/'oxblue.jpg'
    Image.new('RGB',size,'navy').save(source)
    renderer=make_renderer(tmp_path,daily_site_photos=[{'date':'2025-09-17',
        'file_id':str(source),'source':'daily_record','analysis_status':'unanalyzed'}])
    placements=[];draw_image=renderer.image
    def capture(file_id,rect,*args,**kwargs):
        placement=draw_image(file_id,rect,*args,**kwargs)
        placements.append((rect,placement))
        return placement
    renderer.image=capture
    renderer.daily(5);renderer.c.save()
    assert len(placements)==1
    (x,y,width,height),(left,top,drawn_width,drawn_height)=placements[0]
    assert left>=x-1e-8 and top>=y-1e-8
    assert left+drawn_width<=x+width+1e-8
    assert top+drawn_height<=y+height+1e-8
    assert drawn_width/drawn_height==pytest.approx(size[0]/size[1])
