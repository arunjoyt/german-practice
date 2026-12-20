"""The LangSmith dataset of the quality run (DESIGN-M2b §2.1), and the copy of inputs in git to LangSmith datasets."""

from langsmith import Client

from german_practice.tutor import THEMES

DATASET = "german-practice-quality"
SPLIT = "quality"
QUESTIONS_PER_THEME = 10


def question_examples() -> dict[str, dict]:
    """One example for each question that the run asks for. The ID stays the same from run to run, so the LangSmith
    UI can compare the questions of two runs one by one."""
    ids = {f"{theme.replace(' ', '-')}-{n:02}": theme for theme in THEMES for n in range(1, QUESTIONS_PER_THEME + 1)}
    return {i: {"inputs": {"id": i, "kind": "question", "theme": theme}, "split": SPLIT} for i, theme in ids.items()}


def sync_dataset(client: Client) -> None:
    description = "The quality run. The code makes the examples from the themes of the tutor: do not edit them here."
    sync_examples(client, DATASET, description, "example", question_examples())


def sync_examples(client: Client, dataset: str, description: str, key: str, wanted: dict[str, dict]) -> None:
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
