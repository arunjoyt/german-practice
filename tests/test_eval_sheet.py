"""The labeling sheet and the question metrics in the report (DESIGN-M2b §2.2, §2.3). No AI call."""

from pathlib import Path

import pytest

from evals.report import report
from evals.results import load_results, write_results
from evals.sheet import SHEET, SheetError, read_sheet
from tests.test_eval_runner import INFO, PRICES, ROWS

IDS = {"question-01", "question-02"}
HEADER = "row;correct_german;a1;meaning_matches;comment\n"


def label(folder: Path, row_id: str, values: str) -> None:
    """Fill in the label cells of one row, as the teacher does."""
    path = folder / SHEET
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    lines = [line.removesuffix(";;;;") + f";{values}" if line.startswith(row_id) else line for line in lines]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")


def test_the_sheet_has_only_the_questions_that_passed_the_question_check(tmp_path):
    write_results(tmp_path, INFO, ROWS)
    assert (tmp_path / SHEET).read_text(encoding="utf-8-sig").splitlines() == [
        "row;learner;sentence;answer;english_meaning;correct_german;a1;meaning_matches;comment",
        "question-01;1;Ich [bin] müde.;bin;I am tired.;;;;",
        "question-02;1;Ich [bin] müde.;bin;I am tired.;;;;",
    ]


def test_the_report_from_a_labeled_sheet(tmp_path):
    write_results(tmp_path / "base", INFO, ROWS)
    label(tmp_path / "base", "question-01", "pass;pass;pass;")
    write_results(tmp_path / "run", INFO, ROWS)
    label(tmp_path / "run", "question-01", "pass;FAIL; Pass ;B1 | word")
    label(tmp_path / "run", "question-02", "pass;pass;;")
    text = report(*load_results(tmp_path / "run"), PRICES, load_results(tmp_path / "base"))
    assert "| Questions that are not correct German | Less than 2% | 0 of 2 (0%) | 0 of 1 (0%) | 0 points |" in text
    a1 = (
        "| Questions at A1 level | 90% or more | 1 of 2 (50%) | 1 of 1 (100%) | -50 points, more than the margin of 5 |"
    )
    assert a1 in text
    assert "Empty labels: 1." in text
    assert "| question-01 | Ich ___ müde. | bin | I am tired. | a1 | B1 \\| word |" in text
    assert "| question-02 | Ich" not in text
    assert text == report(*load_results(tmp_path / "run"), PRICES, load_results(tmp_path / "base"))


def test_a_run_with_no_labels(tmp_path):
    write_results(tmp_path, INFO, ROWS)
    text = report(*load_results(tmp_path), PRICES)
    assert "Not labeled. The teacher labels the questions in `labels.csv`." in text
    assert "Questions with a fail" not in text


@pytest.mark.parametrize("separator", [";", ",", "\t"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_a_sheet_from_a_different_program(tmp_path, separator, encoding):
    text = (HEADER + "question-01;pass;fail;;für B1\n;;;;\n").replace(";", separator).replace("\n", "\r\n")
    (tmp_path / SHEET).write_bytes(text.encode(encoding))
    labels = read_sheet(tmp_path, IDS)
    assert labels["question-01"].items == {"correct_german": True, "a1": False}
    assert labels["question-01"].comment == "für B1" and set(labels) == {"question-01"}


@pytest.mark.parametrize(
    "text, problem",
    [
        (HEADER + "question-01;ok;;;\n", "question-01 has the correct_german label 'ok'"),
        (HEADER + "question-09;pass;;;\n", "no row 'question-09'"),
        (HEADER + "question-01;;;;\nquestion-01;;;;\n", "question-01 is there two times"),
        ("row;a1;comment\n", "no column correct_german, meaning_matches"),
    ],
)
def test_a_wrong_sheet_stops_the_report(tmp_path, text, problem):
    (tmp_path / SHEET).write_text(text)
    with pytest.raises(SheetError, match=problem):
        read_sheet(tmp_path, IDS)


def test_a_folder_with_no_sheet_has_no_labels(tmp_path):
    assert read_sheet(tmp_path, IDS) == {}
