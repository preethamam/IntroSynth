"""The citations of a draft one by one, so that the user can compare each with its source and mark it.

A mark belongs to a sentence and a work. So it also holds in other versions of the draft with the same sentence, and no longer when the sentence has changed.
"""
import re

from .check import TAG, plain
from .original import places


def citations_of(text):
    """[{at, place, work, claim, sentence}] in the order of the text. at: where the brackets begin. place: which work in them. sentence: its number in places(), or None in a heading."""
    spans, found = places(text), []
    for tag in TAG.finditer(text):
        begin = text.rfind("\n", 0, tag.start()) + 1  # of the paragraph
        # brackets after the full stop belong to the sentence before them
        number = next((number for number in reversed(range(len(spans))) if begin <= spans[number][0] <= tag.start() and re.search(r"\w", plain(text[slice(*spans[number])]))), None)
        end = text.find("\n", tag.end())
        first, last = spans[number] if number is not None else (begin, end if end >= 0 else len(text))
        claim = plain(text[first:last]).strip()
        found += [{"at": tag.start(), "place": place, "work": int(work), "claim": claim, "sentence": number} for place, work in enumerate(re.findall(r"W(\d+)", tag[0]))]
    return found
