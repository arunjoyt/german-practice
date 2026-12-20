"""Copy the inputs in git to LangSmith datasets (DESIGN-M2a §6, items 1 and 2)."""

from langsmith import Client

from evals.scenarios import SPLIT, Scenario

DATASET = "german-practice-scenarios"


def sync_dataset(client: Client, scenarios: list[Scenario]) -> None:
    wanted = {s.id: {"inputs": s.model_dump(mode="json"), "split": SPLIT} for s in scenarios}
    sync_examples(client, DATASET, "The scenarios of evals/scenarios.yaml. Edit them in git.", "scenario", wanted)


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
