"""The labeling sheet for the teacher (DESIGN-M2b §2.2): a CSV file that opens in a spreadsheet program."""

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

from german_practice.checks import GAP

SHEET = "labels.csv"
ITEMS = ("correct_german", "a1", "meaning_matches")
COLUMNS = ("row", "learner", "sentence", "answer", "english_meaning", *ITEMS, "comment")
LABELS = {"pass": True, "fail": False}


class SheetError(Exception):
    """The sheet has a row or a label that the report cannot use."""


@dataclass
class RowLabels:
    """The labels of one question. An item with an empty label is not in `items`."""

    items: dict[str, bool] = field(default_factory=dict)
    comment: str = ""


def write_sheet(folder: Path, questions: list[tuple[dict, dict]]) -> None:
    """One row for each question: its inputs, and the question that passed the question check."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\n")  # Excel with German settings needs the semicolon
    writer.writerow(COLUMNS)
    for inputs, q in questions:
        answer = q["accepted_answers"][0]
        sentence = q["prompt"].replace(GAP, f"[{answer}]", 1)
        writer.writerow([inputs["id"], inputs["learner"], sentence, answer, q["meaning_en"], *[""] * len(ITEMS), ""])
    # The byte order mark tells Excel that the file is UTF-8.
    (folder / SHEET).write_text(out.getvalue(), encoding="utf-8-sig")


def read_sheet(folder: Path, row_ids: set[str]) -> dict[str, RowLabels]:
    """The labels by row ID. A row that is not in the sheet has no labels. `row_ids` are the rows of the run."""
    path = folder / SHEET
    if not path.is_file():
        return {}
    text = _decode(path.read_bytes())
    header = text.partition("\n")[0]
    # A spreadsheet program can save the file with a different separator.
    delimiter = max(";,\t", key=header.count)
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    if missing := [c for c in ("row", *ITEMS, "comment") if c not in (reader.fieldnames or [])]:
        raise SheetError(f"{path} has no column {', '.join(missing)}.")
    found: dict[str, RowLabels] = {}
    for row in reader:
        if not any(isinstance(v, str) and v.strip() for v in row.values()):
            continue  # an empty line at the end
        row_id = (row["row"] or "").strip()
        if row_id not in row_ids:
            raise SheetError(f"{path}: the run has no row {row_id!r}.")
        if row_id in found:
            raise SheetError(f"{path}: the row {row_id} is there two times.")
        found[row_id] = RowLabels(_labels(path, row_id, row), (row["comment"] or "").strip())
    return found


def _labels(path: Path, row_id: str, row: dict[str, str | None]) -> dict[str, bool]:
    labels = {}
    for item in ITEMS:
        text = (row[item] or "").strip().lower()
        if not text:
            continue
        if text not in LABELS:
            raise SheetError(f"{path}: the row {row_id} has the {item} label {row[item]!r}. Use pass, fail, or empty.")
        labels[item] = LABELS[text]
    return labels


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # Excel on Windows can save the file like this
