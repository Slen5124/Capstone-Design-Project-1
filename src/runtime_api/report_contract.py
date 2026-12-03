"""Validate a Qwen weekly report before persisting or rendering it."""
import json
import re

SECTIONS = (
    "weekly_summary", "baseline_comparison", "weekend_comparison", "limitations",
    "change_summary", "next_week_plan", "sources_and_checks",
)
NUMBER = re.compile(r"(?<![\d.])[-+]?\d+(?:[.,:/-]\d+)*(?:\s?(?:%|pp))?")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def validate_report(raw: str, allowed_literals: list[str]) -> dict:
    allowed = {match.group().replace(" ", "") for literal in allowed_literals
               for match in NUMBER.finditer(literal)}
    doc = json.loads(raw, object_pairs_hook=_unique_object)
    if not isinstance(doc, dict) or set(doc) != set(SECTIONS):
        raise ValueError("Report must contain exactly the seven required sections")
    for key in SECTIONS:
        sentences = doc[key]
        if not isinstance(sentences, list) or not sentences:
            raise ValueError(f"{key}: expected a nonempty array of sentences")
        for sentence in sentences:
            if not isinstance(sentence, str) or not 10 <= len(sentence.strip()) <= 240:
                raise ValueError(f"{key}: sentence must be 10–240 characters")
            numbers = {match.group().replace(" ", "") for match in NUMBER.finditer(sentence)}
            if numbers - allowed:
                raise ValueError(f"{key}: contains a number absent from the approved input")
    return doc
