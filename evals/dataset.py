"""Copy evals/scenarios.yaml to the LangSmith dataset (DESIGN-M2a §6, item 1)."""

from langsmith import Client

from evals.scenarios import Scenario

DATASET = "german-practice-scenarios"


def sync_dataset(client: Client, scenarios: list[Scenario]) -> None:
    """Make the dataset match the file. An example keeps its ID while its scenario ID stays the same,
    so the LangSmith UI can compare experiments scenario by scenario."""
    if not client.has_dataset(dataset_name=DATASET):
        client.create_dataset(DATASET, description="The scenarios of evals/scenarios.yaml. Edit them in git.")
    existing = {e.metadata["scenario"]: e for e in client.list_examples(dataset_name=DATASET) if e.metadata}
    wanted = {s.id: _example(s) for s in scenarios}
    updates = [_changed(existing[sid], ex) for sid, ex in wanted.items() if sid in existing]
    updates = [u for u in updates if u is not None]
    if updates:
        client.update_examples(dataset_name=DATASET, updates=updates)
    if new := [ex for sid, ex in wanted.items() if sid not in existing]:
        client.create_examples(dataset_name=DATASET, examples=new)
    if gone := [e.id for sid, e in existing.items() if sid not in wanted]:
        client.delete_examples(gone)


def _example(s: Scenario) -> dict:
    return {"inputs": s.model_dump(mode="json"), "metadata": {"scenario": s.id}, "split": s.kind}


def _changed(current, wanted: dict) -> dict | None:
    """The update for one example, or None when it already matches."""
    splits = (current.metadata or {}).get("dataset_split") or []
    if current.inputs == wanted["inputs"] and splits == [wanted["split"]]:
        return None
    return wanted | {"id": current.id}
