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

    def status(self, status: dict) -> str:
        """The words for a document's status, from its code and what varies."""
        code, details = status["code"], dict(status["details"])
        if isinstance(details.get("reason"), dict):
            details["reason"] = self.reason(details["reason"])
        words = [self(f"status.{code}", **details)]
        if details.get("items"):
            words.append(self("transcribed.not_read", count=details["items"]))
        if details.get("notes"):
            words.append(self("transcribed.notes", count=details["notes"]))
        if code == "transcribed" and details.get("document"):
            words.append(self("transcribed.same_results", **details))
        return "; ".join(words)

    def reason(self, reason: dict) -> str:
        return self(f"reason.{reason['code']}", **reason["details"])

    def checked(self, counts: dict) -> str:
        """For example, "12 of 30 checked, 1 does not match"."""
        words = self("checked", **counts)
        return words + ", " + self("checked.wrong", count=counts["wrong"]) if counts["wrong"] else words

    def size(self, count: int) -> str:
        """Of a file, in the units that the Mac shows."""
        if count < 1_000_000:
            return self("size.kb", number=max(1, round(count / 1000)))
        return self("size.mb", number=f"{count / 1_000_000:.1f}")
