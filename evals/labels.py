"""The label files of the judges (DESIGN-M2a §5.1): evals/labels/<judge>.yaml. No AI call.

Each entry has an `id`, a `split` (dev or test), an `item` with the fields of the judge input, and a `label` with the
verdict fields of the judge. null in a label means "not labeled yet". `skip: true` leaves an entry out.
"""

from pathlib import Path

import yaml

from evals.judges import LABELS_DIR

SPLITS = ("dev", "test")


class LabelFile:
    def __init__(self, judge: str, labels_dir: Path = LABELS_DIR):
        self.judge = judge
        self.path = labels_dir / f"{judge}.yaml"
        self.entries: list[dict] = []
        self.problems: list[str] = []  # entries with a problem are left out of `entries`
        try:
            loaded = (yaml.safe_load(self.path.read_text()) or []) if self.path.exists() else []
        except yaml.YAMLError as e:
            self.problems.append(f"{self.path.name}: not valid YAML: {e}")
            return
        if not isinstance(loaded, list):
            self.problems.append(f"{self.path.name}: must be a list of entries, not {type(loaded).__name__}")
            return
        for n, e in enumerate(loaded, 1):
            if not isinstance(e, dict):
                self.problems.append(f"entry {n}: not a mapping: {e!r}")
            elif wrong := [f for f in ("id", "split") if isinstance(e.get(f), (list, dict, set))]:
                # The code counts and compares the IDs and the splits, so they must be single values.
                self.problems += [f"entry {n}: {f} must be one value, not {e[f]!r}" for f in wrong]
            else:
                self.entries.append(e)
