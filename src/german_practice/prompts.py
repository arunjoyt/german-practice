"""Prompt files (design §11). The first line of each file is `version: <v>`."""

from dataclasses import dataclass
from pathlib import Path

CALLS = ("check", "question", "why")


@dataclass(frozen=True)
class Prompt:
    version: str
    text: str


class Prompts(dict[str, Prompt]):
    @classmethod
    def load(cls, directory: Path) -> "Prompts":
        return cls({name: read_prompt(directory / f"{name}.md") for name in CALLS})


def read_prompt(path: Path) -> Prompt:
    """Read one prompt file. The evals also read their judge prompts with it."""
    first, _, rest = path.read_text(encoding="utf-8").partition("\n")
    key, _, version = first.partition(":")
    if key.strip() != "version" or not version.strip():
        raise ValueError(f"{path.name}: first line must be 'version: <v>'")
    return Prompt(version=f"{path.stem}-{version.strip()}", text=rest.strip())
