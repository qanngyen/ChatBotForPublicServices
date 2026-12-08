from pathlib import Path


def read_prompt(workflow, name):
    return (Path(__file__).parent / workflow / f"{name}.md").read_text(encoding="utf-8").strip()
