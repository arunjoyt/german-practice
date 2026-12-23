"""The copy of the examples to the LangSmith dataset (DESIGN-M2b §2.1). A fake stands in for the LangSmith client."""

from types import SimpleNamespace

import pytest

from evals.dataset import RunSize, run_examples


class FakeClient:
    def __init__(self, lost: int = 0):
        self.examples: list[SimpleNamespace] = []
        self.lost = lost  # the examples that the next create loses

    def has_dataset(self, *, dataset_name):
        return True

    def list_examples(self, *, dataset_name, splits=None):
        return reversed(self.examples)  # LangSmith gives no useful order

    def create_examples(self, *, dataset_name, examples):
        for ex in examples[self.lost :]:
            metadata = ex["metadata"] | {"dataset_split": [ex["split"]]}
            self.examples.append(SimpleNamespace(id=len(self.examples), inputs=ex["inputs"], metadata=metadata))

    def update_examples(self, **kwargs):
        raise AssertionError("no example changed")

    def delete_examples(self, ids):
        raise AssertionError("a run deletes no examples")


def test_a_small_run_keeps_the_examples_of_a_larger_run():
    client = FakeClient()
    assert len(run_examples(client, RunSize(2, 3))) == 6  # type: ignore[arg-type]
    small = run_examples(client, RunSize(1, 2))  # type: ignore[arg-type]
    assert [e.inputs["question"] for e in small if e.inputs] == [1, 2]
    assert len(client.examples) == 6


def test_a_missing_example_stops_the_run():
    with pytest.raises(SystemExit, match="learner-01-question-01"):
        run_examples(FakeClient(lost=1), RunSize(1, 2))  # type: ignore[arg-type]
