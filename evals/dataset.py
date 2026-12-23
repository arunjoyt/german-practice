"""The LangSmith dataset of the question run (DESIGN-M2b §2.1), and the copy of inputs in git to LangSmith datasets."""

from dataclasses import dataclass

from langsmith import Client
from langsmith.schemas import Example

DATASET = "german-practice-questions"
SPLIT = "questions"


@dataclass(frozen=True)
class RunSize:
    """The learners of a run, and the questions of each learner (DESIGN-M2b §2.1)."""

    learners: int = 1
    questions: int = 10

    def examples(self) -> dict[str, dict]:
        """One example for each question, in the order of the calls. The ID stays the same from run to run, so the
        LangSmith UI can compare the questions of two runs one by one."""
        found = {}
        for learner in range(1, self.learners + 1):
            for question in range(1, self.questions + 1):
                row_id = f"learner-{learner:02}-question-{question:02}"
                inputs = {"id": row_id, "kind": "question", "learner": learner, "question": question}
                found[row_id] = {"inputs": inputs, "split": SPLIT}
        return found


def run_examples(client: Client, size: RunSize) -> list[Example]:
    """The examples of a run, in the order of the calls. Stop before any AI call when LangSmith does not have all."""
    wanted = size.examples()
    description = "The question run. The code makes the examples: do not edit them here."
    # A small run keeps the examples of a larger run: they belong to its experiment.
    sync_examples(client, DATASET, description, "example", wanted, delete=False)
    found = {(e.inputs or {}).get("id"): e for e in client.list_examples(dataset_name=DATASET, splits=[SPLIT])}
    if missing := [i for i in wanted if i not in found]:
        raise SystemExit(f"LangSmith does not have the examples yet: {', '.join(missing)}. Run again.")
    return [found[i] for i in wanted]


def sync_examples(
    client: Client, dataset: str, description: str, key: str, wanted: dict[str, dict], delete: bool = True
) -> None:
    """Make the dataset match the file. `wanted` maps an ID to an example with `inputs`, `split`, and
    optional `outputs`. The ID goes to the metadata field `key`. An example keeps its LangSmith ID while
    its ID stays the same, so the LangSmith UI can compare experiments example by example."""
    if not client.has_dataset(dataset_name=dataset):
        client.create_dataset(dataset, description=description)
    examples = list(client.list_examples(dataset_name=dataset))
    existing = {eid: e for e in examples if (eid := (e.metadata or {}).get(key))}
    wanted = {eid: ex | {"metadata": {key: eid}} for eid, ex in wanted.items()}
    updates = [_changed(existing[eid], ex) for eid, ex in wanted.items() if eid in existing]
    updates = [u for u in updates if u is not None]
    if updates:
        client.update_examples(dataset_name=dataset, updates=updates)
    if new := [ex for eid, ex in wanted.items() if eid not in existing]:
        client.create_examples(dataset_name=dataset, examples=new)
    if not delete:
        return
    # Also delete examples without an ID, for example ones added in the UI: they are not in the file.
    gone = [e.id for eid, e in existing.items() if eid not in wanted]
    gone += [e.id for e in examples if not (e.metadata or {}).get(key)]
    if gone:
        client.delete_examples(gone)


def _changed(current, wanted: dict) -> dict | None:
    """The update for one example, or None when it already matches."""
    splits = (current.metadata or {}).get("dataset_split") or []
    same_outputs = "outputs" not in wanted or current.outputs == wanted["outputs"]
    if current.inputs == wanted["inputs"] and splits == [wanted["split"]] and same_outputs:
        return None
    return wanted | {"id": current.id}
