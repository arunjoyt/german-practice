"""Row evaluators (DESIGN-M2a §4, §6). Slice 3 adds the code metrics of SPEC §11."""


def answered_turns(inputs: dict, outputs: dict | None) -> dict:
    """The share of the scenario turns that have a saved answer. 1.0 when the scenario played to the end."""
    if not outputs:
        return {"key": "answered_turns", "score": None, "comment": "the scenario failed"}
    played = outputs["turns"][outputs["seeded_turns"] :]
    answered = sum(t["answered_at"] is not None for t in played)
    return {"key": "answered_turns", "score": answered / inputs["turns"]}


ROW_EVALUATORS = [answered_turns]
