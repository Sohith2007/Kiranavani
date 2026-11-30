"""Text normalisation shared by alias seeding, matching and the interpreter."""

from __future__ import annotations

import re
import unicodedata

_PUNCT = re.compile(r"[^\w.\u0900-\u097F\u0C00-\u0C7F]+", re.UNICODE)
_SPACE = re.compile(r"\s+")
_INVISIBLES = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")


def normalize(value: str | None) -> str:
    if not value:
        return ""
    text = unicodedata.normalize("NFC", value)
    text = _INVISIBLES.sub("", text)
    text = text.replace("\u200d", "").replace("\u200c", "")
    text = text.casefold()
    text = text.replace("₹", " rs ").replace("&", " and ")
    # Keep decimal points, drop grouping commas: 1,250.50 -> 1250.50.
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = _PUNCT.sub(" ", text)
    # A full stop that ends a word or number is punctuation, not a decimal.
    text = re.sub(r"(?<=\w)\.(?=\s|$)", "", text)
    return _SPACE.sub(" ", text).strip()


def tokens(value: str) -> list[str]:
    return [token for token in normalize(value).split(" ") if token]


def contains_phrase(haystack: str, needle: str) -> bool:
    if not needle:
        return False
    return f" {needle} " in f" {haystack} "


def fuzzy_token_ratio(a: str, b: str) -> float:
    """Cheap character bigram similarity, used only as a last-resort match."""
    if a == b:
        return 1.0
    if len(a) < 4 or len(b) < 4:
        return 0.0
    if abs(len(a) - len(b)) > 3:
        return 0.0
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio()


def compact(value: str) -> str:
    return normalize(value).replace(" ", "")
