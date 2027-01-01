"""The words of the interface, by key. Each language is a file in words/."""
import json
from pathlib import Path


class Words:
    def __init__(self, language: str = "en"):
        self.language = language
        path = Path(__file__).parent / "words" / f"{language}.json"
        self.all = json.loads(path.read_text(encoding="utf-8"))

    def __call__(self, key: str, **values) -> str:
        """The words for a key. Where a number changes them, the file has a form
        for "one" and for "other", chosen by `count`."""
        words = self.all[key]
        if isinstance(words, dict):
            words = words["one" if values["count"] == 1 else "other"]
        return words.format(**values)
