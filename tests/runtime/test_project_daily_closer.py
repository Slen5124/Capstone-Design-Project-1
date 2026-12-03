import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src/vision'))

from project_daily_closer import close_due_days  # noqa: E402


class FakeAPI:
    def __init__(self):
        self.posts=[]

    def get_json(self,path):
        assert path=='/api/v1/sites/example-site/vision-daily-closures?limit=50'
        return {'items':[{
            'daily_record_id':'00000000-0000-4000-8000-000000000001',
            'expected_selection_version':0,
            'candidates_digest':'a'*64,
        }]}

    def post_json(self,path,payload):
        self.posts.append((path,payload))
        return 200,{'selection_state':'held','selected_candidate_is_official':False,
                    'observations_created':0}


def test_daily_closer_finalizes_due_record_without_loading_vision_model():
    client=FakeAPI()
    close_due_days(client,'example-site')
    assert len(client.posts)==1
    path,payload=client.posts[0]
    assert path.endswith('/daily-records/00000000-0000-4000-8000-000000000001/finalize')
    assert payload['expected_selection_version']==0
    assert payload['candidates_digest']=='a'*64
    assert len(payload['id'])==36
