from pathlib import Path


def read_prompt(name):
    return Path(__file__).with_name(f"{name}.md").read_text(encoding="utf-8").strip()
