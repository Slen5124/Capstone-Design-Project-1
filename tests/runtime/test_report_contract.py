import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/runtime_api"))
from report_contract import SECTIONS, validate_report


def test_report_checks_sections_length_and_numeric_facts():
    doc = {key: ["Unobserved."] for key in SECTIONS}
    doc["baseline_comparison"] = ["Observed installation was 25.4% on 2025-02-17."]
    allowed = ["25.4%", "2025-02-17"]
    assert validate_report(json.dumps(doc), allowed) == doc
    with pytest.raises(ValueError, match="number"):
        validate_report(json.dumps(doc), ["2025-02-17"])
    doc["weekly_summary"] = ["Short."]
    with pytest.raises(ValueError, match="10–240"):
        validate_report(json.dumps(doc), allowed)
    del doc["limitations"]
    with pytest.raises(ValueError, match="seven"):
        validate_report(json.dumps(doc), allowed)
