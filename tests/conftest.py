"""Main-branch contracts use the main-branch API, never the operating snapshot."""
import os,sys
from pathlib import Path
os.environ.setdefault('ALO_DATABASE_URL','sqlite://')
ROOT=Path(__file__).resolve().parents[1]
for folder in ['src','src/vision','src/reporting','src/portal','src/backend']:
    sys.path.insert(0,str(ROOT/folder))


import pytest
from protected_file_fixtures import protected_files
@pytest.fixture(autouse=True)
def enable_optional_route_for_integration_contract(request, monkeypatch):
    # These integration contracts call the opt-in route; other fixtures intentionally omit its schema.
    if request.node.name in {
        'test_resolved_frame_is_saved_and_used_in_next_model_request',
        'test_actual_rendered_answer_is_used_and_recommendations_are_saved',
        'test_new_route_uses_two_planning_calls_and_no_contradictory_self_review',
        'test_bound_task_source_keeps_rejected_original_after_replacement',
        'test_explicit_submission_version_does_not_open_the_latest_replacement',
    }:
        monkeypatch.setenv('ALO_ENABLE_COPILOT','1')
