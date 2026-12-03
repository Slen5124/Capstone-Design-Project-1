import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/runtime_api"))
from schedule_ingestion import ExtractionDraft, prepare_pdf, validate_extraction


def sample():
    return {
        "pdf_sha256": "a" * 64,
        "page_count": 1,
        "visual_checked": True,
        "excluded_rows": [
            {"source_task_id": "1", "reason": "project_summary", "page": 1},
            {"source_task_id": "2", "reason": "week_summary", "page": 1},
        ],
        "tasks": [
            {"source_task_id": "38", "display_order": 1, "week": "7",
             "task_name": "In Wall Inspection", "start": "2025-02-17", "finish": "2025-02-17",
             "page": 1, "source_quote": "38 0% In Wall Inspection Mon 2/17/25 Mon 2/17/25",
             "predecessor_source_id": None, "successor_source_id": "45",
             "predecessor_status": "none", "successor_status": "confirmed"},
            {"source_task_id": "45", "display_order": 2, "week": "7",
             "task_name": "Hang Drywall", "start": "2025-02-18", "finish": "2025-02-24",
             "page": 1, "source_quote": "45 0% Hang Drywall Tue 2/18/25 Mon 2/24/25",
             "predecessor_source_id": "38", "successor_source_id": None,
             "predecessor_status": "confirmed", "successor_status": "none"},
        ],
        "links": [{"predecessor_source_id": "38", "successor_source_id": "45", "page": 1,
                   "bbox": [0.5, 0.2, 0.7, 0.6], "description": "Arrow from 38 to 45"}],
    }


def pages():
    return [{"page": 1, "text": (
        "1 0% Example Project Mon 2/17/25 Mon 2/24/25\n"
        "2 0% WEEK 7 Mon 2/17/25 Fri 2/21/25\n"
        "38 0% In Wall Inspection Mon 2/17/25 Mon 2/17/25\n"
        "45 0% Hang Drywall Tue 2/18/25 Mon 2/24/25\n"
    )}]


def checked(data=None, source=None):
    return validate_extraction(ExtractionDraft.model_validate(data or sample()), source or pages(), "a" * 64,
                               project_name="Example Project")


def test_verified_rows_and_reciprocal_link_pass():
    result = checked()
    assert result["status"] == "passed"
    assert result["task_count"] == 2
    assert result["confirmed_link_count"] == 1


@pytest.mark.parametrize("change,code", [
    ("unknown", "relationship_unresolved"),
    ("date", "source_value_mismatch"),
    ("order", "display_order_invalid"),
    ("reciprocal", "reciprocal_link_invalid"),
    ("checksum", "checksum_mismatch"),
    ("quote", "source_quote_missing"),
    ("missing_row", "row_coverage_mismatch"),
    ("missing_evidence", "link_evidence_missing"),
    ("no_visual", "visual_verification_missing"),
])
def test_registration_gate_rejects_unverified_or_wrong_values(change, code):
    data = copy.deepcopy(sample())
    if change == "unknown":
        data["tasks"][0]["predecessor_status"] = "unknown"
    elif change == "date":
        data["tasks"][0]["start"] = "2025-02-16"
    elif change == "order":
        data["tasks"][1]["display_order"] = 3
    elif change == "reciprocal":
        data["tasks"][1]["predecessor_source_id"] = None
        data["tasks"][1]["predecessor_status"] = "none"
    elif change == "checksum":
        data["pdf_sha256"] = "b" * 64
    elif change == "quote":
        data["tasks"][0]["source_quote"] = "Invented source text"
    elif change == "missing_row":
        data["excluded_rows"].pop()
    elif change == "missing_evidence":
        data["links"] = []
    else:
        data["visual_checked"] = False
    result = checked(data)
    assert result["status"] != "passed"
    assert code in {issue["code"] for issue in result["issues"]}


def test_cycle_is_blocked_even_when_reciprocal():
    data = sample()
    data["tasks"][0].update(predecessor_source_id="45", predecessor_status="confirmed")
    data["tasks"][1].update(successor_source_id="38", successor_status="confirmed")
    data["links"].append({"predecessor_source_id": "45", "successor_source_id": "38",
                          "page": 1, "bbox": [0.1, 0.1, 0.3, 0.3], "description": "Reverse arrow"})
    assert "cycle" in {issue["code"] for issue in checked(data)["issues"]}


def test_multiple_links_are_preserved_and_flagged_as_conflict():
    data = sample()
    data["links"].append({"predecessor_source_id": "38", "successor_source_id": "38",
                          "page": 1, "bbox": [0.1, 0.1, 0.3, 0.3], "description": "Another arrow"})
    codes = {issue["code"] for issue in checked(data)["issues"]}
    assert "multiple_links" in codes
    assert "self_link" in codes


def test_week_is_preserved_but_out_of_range_is_warning():
    data = sample()
    data["tasks"][0]["week"] = "14"
    assert "source_week_mismatch" in {i["code"] for i in checked(data)["issues"]}


def test_prepare_pdf_returns_pages_images_and_source_checksum(tmp_path):
    from pypdf import PdfWriter
    pdf = tmp_path / "input.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=200)
    writer.write(pdf)
    packet = prepare_pdf(pdf, tmp_path / "packet")
    assert packet["page_count"] == 1
    assert len(packet["pdf_sha256"]) == 64
    assert len(packet["pages"][0]["images"]) == 4
    for image in packet["pages"][0]["images"]:
        assert (tmp_path / "packet" / image["path"]).is_file()


def test_non_pdf_is_rejected(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a PDF")
    with pytest.raises(ValueError):
        prepare_pdf(bad, tmp_path / "packet")


def test_wrapped_source_row_cannot_be_silently_omitted():
    source = pages()
    source[0]["text"] += "46 0% Final Inspection\nTue 2/25/25 Tue 2/25/25\n"
    result = checked(source=source)
    assert result["status"] != "passed"
    assert result["source_row_count"] == 5


def test_first_actual_task_cannot_be_excluded_as_project_summary():
    data = sample()
    data["excluded_rows"] = [{"source_task_id": "38", "reason": "project_summary", "page": 1}]
    data["tasks"] = [data["tasks"][1]]
    data["tasks"][0].update(display_order=1, week=None, predecessor_source_id=None, predecessor_status="none")
    data["links"] = []
    source = [{"page": 1, "text": "\n".join(pages()[0]["text"].splitlines()[2:])}]
    assert checked(data, source)["status"] != "passed"


def test_unverified_project_summary_requires_review():
    result = validate_extraction(ExtractionDraft.model_validate(sample()), pages(), "a" * 64)
    assert result["status"] == "needs_review"
    assert "project_summary_unverified" in {i["code"] for i in result["issues"]}
