"""PDF preparation and registration gate; no model calls or database writes."""

import hashlib
import re
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

PROMPT_VERSION = "schedule-v001"
MAX_PDF_BYTES = 32 * 1024 * 1024
MAX_PAGES = 20
# shortcut: ID/%/English-date tables only; add an independently verified OCR/layout reader for other formats.
ROW_PREFIX = re.compile(r"^\s*(\d+)\s+\d+(?:\.\d+)?%\s*")
SOURCE_DATE = re.compile(r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+(\d{1,2}/\d{1,2}/\d{2,4})")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TaskDraft(Input):
    source_task_id: str = Field(min_length=1, max_length=100)
    display_order: int = Field(ge=1)
    week: str | None = Field(max_length=100)
    task_name: str = Field(min_length=1, max_length=1000)
    surface_type: Literal["floor", "ceiling", "wall"] | None = None
    start: date | None
    finish: date | None
    page: int = Field(ge=1)
    source_quote: str = Field(min_length=1, max_length=4000)
    predecessor_source_id: str | None
    successor_source_id: str | None
    predecessor_status: Literal["confirmed", "none", "unknown", "conflict"]
    successor_status: Literal["confirmed", "none", "unknown", "conflict"]


class ExcludedRow(Input):
    source_task_id: str = Field(min_length=1)
    reason: Literal["week_summary", "project_summary"]
    page: int = Field(ge=1)


class LinkEvidence(Input):
    predecessor_source_id: str = Field(min_length=1)
    successor_source_id: str = Field(min_length=1)
    page: int = Field(ge=1)
    bbox: list[float] = Field(min_length=4, max_length=4)
    description: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def check_bbox(self):
        x0, y0, x1, y1 = self.bbox
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError("bbox must be normalized [left, top, right, bottom]")
        return self


class ExtractionDraft(Input):
    pdf_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    page_count: int = Field(ge=1, le=MAX_PAGES)
    visual_checked: bool
    agent_model: str | None = Field(default=None, max_length=200)
    prompt_version: Literal["schedule-v001"] = PROMPT_VERSION
    tasks: list[TaskDraft] = Field(min_length=1, max_length=10000)
    excluded_rows: list[ExcludedRow] = Field(max_length=10000)
    links: list[LinkEvidence] = Field(max_length=10000)


def read_pdf(path):
    from pypdf import PdfReader
    path = Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_PDF_BYTES:
        raise ValueError("PDF must be a regular file up to 32 MiB")
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError("Not a PDF file")
    reader = PdfReader(path)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= MAX_PAGES:
        raise ValueError("Use an unencrypted PDF with 1..20 pages")
    pages = []
    for number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if len(text) > 500000:
            raise ValueError("PDF page text exceeds the processing limit")
        pages.append({"page": number, "text": text})
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return pages, digest


def prepare_pdf(path, output_dir):
    import pypdfium2 as pdfium
    pages, digest = read_pdf(path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    doc = pdfium.PdfDocument(path)
    try:
        for item in pages:
            page = doc[item["page"] - 1]
            try:
                width, height = page.get_size()
                scale = min(4, 3200 / max(width, height))
                if min(width, height) <= 0 or width * height * scale * scale > 11000000:
                    raise ValueError("PDF page dimensions exceed the rendering limit")
                bitmap = page.render(scale=scale)
                image = bitmap.to_pil()
                item["images"] = []
                for label, top, bottom in (("full", 0, 1), ("top", 0, .38),
                                           ("middle", .30, .72), ("bottom", .64, 1)):
                    name = f"page-{item['page']:03d}-{label}.png"
                    image.crop((0, int(image.height * top), image.width,
                                int(image.height * bottom))).save(output_dir / name)
                    item["images"].append({"path": name, "bbox": [0, top, 1, bottom]})
                image.close()
                bitmap.close()
            finally:
                page.close()
    finally:
        doc.close()
    return {"pdf_sha256": digest, "page_count": len(pages), "pages": pages,
            "prompt_version": PROMPT_VERSION, "output_schema": ExtractionDraft.model_json_schema()}


def normalized(value):
    return re.sub(r"\s+", "", value).casefold()


def source_rows(pages):
    """Independently count dated ID/% rows; unsupported layouts stay unverified."""
    rows = []
    current_week = None
    for page in pages:
        for line in page["text"].splitlines():
            prefix = ROW_PREFIX.match(line)
            dates = list(SOURCE_DATE.finditer(line))
            if prefix is None:
                continue
            if len(dates) != 2:
                rows.append({"id": prefix.group(1), "page": page["page"], "name": "",
                             "start": None, "finish": None, "week": current_week,
                             "is_week": False, "quote": line, "parsed": False})
                continue
            name = line[prefix.end():dates[0].start()].strip()
            week_match = re.fullmatch(r"WEEK\s+(\d+)", name, re.I)
            if week_match:
                current_week = week_match.group(1)
            values = []
            for found in dates:
                value = found.group(2)
                values.append(datetime.strptime(value, "%m/%d/%Y" if len(value.split('/')[-1]) == 4
                                                else "%m/%d/%y").date())
            rows.append({"id": prefix.group(1), "page": page["page"], "name": name,
                         "start": values[0], "finish": values[1], "week": current_week,
                         "is_week": week_match is not None, "quote": line, "parsed": True})
    return rows


def validate_extraction(draft, pages, checksum, project_name=None):
    issues = []

    def issue(code, task=None, severity="error", detail=None):
        issues.append({"code": code, "source_task_id": task, "severity": severity, "detail": detail})

    if draft.pdf_sha256 != checksum:
        issue("checksum_mismatch")
    if draft.page_count != len(pages):
        issue("page_count_mismatch")
    if not draft.visual_checked:
        issue("visual_verification_missing", severity="review")
    rows = source_rows(pages)
    row_map = {(row["page"], row["id"]): row for row in rows}
    if not rows or len(row_map) != len(rows) or any(not row["parsed"] for row in rows):
        issue("source_layout_unverified", severity="review")
    represented = [(task.page, task.source_task_id) for task in draft.tasks]
    represented += [(row.page, row.source_task_id) for row in draft.excluded_rows]
    if len(set(represented)) != len(represented) or set(represented) != set(row_map):
        issue("row_coverage_mismatch")
    tasks = {task.source_task_id: task for task in draft.tasks}
    if len(tasks) != len(draft.tasks):
        issue("duplicate_task_id")
    if [task.display_order for task in draft.tasks] != list(range(1, len(draft.tasks) + 1)):
        issue("display_order_invalid")
    expected_order = [row["id"] for row in rows if (row["page"], row["id"]) in {
        (task.page, task.source_task_id) for task in draft.tasks}]
    if expected_order != [task.source_task_id for task in draft.tasks]:
        issue("source_order_mismatch")
    page_text = {page["page"]: page["text"] for page in pages}
    for excluded in draft.excluded_rows:
        row = row_map.get((excluded.page, excluded.source_task_id))
        if row is None or (excluded.reason == "week_summary" and not row["is_week"]):
            issue("invalid_excluded_row", excluded.source_task_id)
        elif excluded.reason == "project_summary" and (row != rows[0] or row["is_week"]):
            issue("invalid_excluded_row", excluded.source_task_id)
        elif excluded.reason == "project_summary" and (
            not project_name or normalized(row["name"]) != normalized(project_name)
        ):
            issue("project_summary_unverified", excluded.source_task_id, "review",
                  "Project summary title must match independently registered site name")
    for task in draft.tasks:
        key = task.source_task_id
        row = row_map.get((task.page, key))
        if normalized(task.source_quote) not in normalized(page_text.get(task.page, "")):
            issue("source_quote_missing", key)
        if row is None or normalized(task.source_quote) != normalized(row["quote"]):
            issue("source_quote_mismatch", key)
        if row is None or row["is_week"] or (
            normalized(task.task_name), task.start, task.finish
        ) != (normalized(row["name"]), row["start"], row["finish"]):
            issue("source_value_mismatch", key)
        if row is not None and task.week != row["week"]:
            issue("source_week_mismatch", key)
        if task.start is None or task.finish is None or task.finish < task.start:
            issue("invalid_dates", key)
        for side, opposite in (("predecessor", "successor"), ("successor", "predecessor")):
            status = getattr(task, f"{side}_status")
            other_id = getattr(task, f"{side}_source_id")
            if status in {"unknown", "conflict"}:
                issue("relationship_unresolved", key, "review", side)
            elif status == "none" and other_id is not None:
                issue("relationship_status_invalid", key, detail=side)
            elif status == "confirmed" and (
                other_id is None or other_id == key or other_id not in tasks
                or getattr(tasks[other_id], f"{opposite}_source_id") != key
                or getattr(tasks[other_id], f"{opposite}_status") != "confirmed"
            ):
                issue("reciprocal_link_invalid", key, detail=side)
    pairs = set()
    incoming, outgoing = {}, {}
    for link in draft.links:
        left, right = link.predecessor_source_id, link.successor_source_id
        pair = (left, right)
        if pair in pairs:
            issue("duplicate_link", left)
        pairs.add(pair)
        outgoing.setdefault(left, set()).add(right)
        incoming.setdefault(right, set()).add(left)
        if link.page not in page_text:
            issue("link_page_invalid", left)
        if left == right:
            issue("self_link", left)
        if left not in tasks or right not in tasks:
            issue("link_target_missing", left)
        elif tasks[left].successor_source_id != right or tasks[right].predecessor_source_id != left:
            issue("link_fields_mismatch", left)
    for key, neighbors in list(incoming.items()) + list(outgoing.items()):
        if len(neighbors) > 1:
            issue("multiple_links", key)
    for task in draft.tasks:
        if task.successor_status == "confirmed" and (task.source_task_id, task.successor_source_id) not in pairs:
            issue("link_evidence_missing", task.source_task_id)
    complete = set()
    for key in tasks:
        chain, current = set(), key
        while current in tasks and current not in complete:
            if current in chain:
                issue("cycle", current)
                break
            chain.add(current)
            current = tasks[current].successor_source_id
        complete.update(chain)
    return {"status": "errors" if any(i["severity"] == "error" for i in issues) else
            "needs_review" if issues else "passed", "issues": issues,
            "source_row_count": len(rows), "task_count": len(draft.tasks),
            "excluded_row_count": len(draft.excluded_rows), "page_count": len(pages),
            "confirmed_link_count": len(pairs), "pdf_sha256": checksum,
            "prompt_version": PROMPT_VERSION,
            "limits": ["Arrow meaning and absence are reported by the external reader; coordinates are not independently interpreted.",
                       "Independent text checks currently require dated ID/% rows; OCR-only or other layouts require review."]}
