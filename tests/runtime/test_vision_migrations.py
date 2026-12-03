from pathlib import Path


def test_daily_vision_representative_migration_matches_terminal_states():
    migration = (Path(__file__).resolve().parents[2] / 'src/runtime_api/sql'
                 / '011_daily_vision_representative_state.sql').read_text(encoding='utf-8')

    assert 'ALTER COLUMN captured_at DROP NOT NULL' in migration
    assert 'ALTER COLUMN photo_file_id DROP NOT NULL' in migration
    assert 'DROP CONSTRAINT IF EXISTS daily_records_completed_requires_analysis' in migration
    assert 'ADD CONSTRAINT daily_records_completed_requires_analysis' in migration
    assert 'ADD CONSTRAINT daily_records_vision_representative_consistency' in migration
    assert "selection_state = 'held'" in migration
    assert 'selected_candidate_id IS NULL' in migration
    assert 'photo_file_id IS NULL' in migration
    assert 'captured_at IS NULL' in migration
    assert 'result_file_id IS NOT NULL' in migration
    assert 'model_version_id IS NOT NULL' in migration
