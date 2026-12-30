"""Lets the user edit a draft by hand. In the box, citations have the numbers that the page shows, such as [3], and not the IDs of the works.

A number that no work has is refused, so that a citation can never lead to a wrong work or to none.
"""
import re

from .check import TAG, cited, clean
from .follow import problems_after, sentences_of
from .original import make_original

NUMBERS = re.compile(r"\[\s*\d+(?:\s*[-–,;]\s*\d+)*\s*\]")
MOST = 200  # works in a range such as [3-5]
UNFINISHED = {"code": "unfinished", "message": "The app is still comparing your new sentences with your papers. If this note stays, save the text again.", "text": ""}


class Unusable(Exception):
    """The text can't be saved. The message can be shown to the user."""


class OnlyEqualWords:
    """In place of the full comparison with the papers, which takes some seconds."""

    def compare(self, sentences):
        return [(0.0, None, [])] * len(sentences)


def to_box(text):
    """The text for the box, and the works in the order of their numbers. Other numbers in brackets get a backslash."""
    works = cited(text)
    numbers = {work: number for number, work in enumerate(works, 1)}
    parts, at = [], 0
    for match in TAG.finditer(text):
        own = [str(numbers[int(work)]) for work in re.findall(r"W(\d+)", match[0])]
        parts += [_marked(text[at:match.start()]), f"[{', '.join(own)}]" if own else match[0]]
        at = match.end()
    return "".join([*parts, _marked(text[at:])]), works


def _marked(text):
    return NUMBERS.sub(lambda match: "\\" + match[0], text)


def from_box(text, works, known):
    """The text with the IDs of works. works: in the order of their numbers. known: the works that may be cited."""
    if not set(works) <= set(known):
        raise Unusable("A work that you cite is no longer in this project. Take its citation out, and add another one.")

    def to_ids(match):
        if match[0].startswith("\\"):
            return match[0][1:]
        found = []
        for part in re.split(r"\s*[,;]\s*", match[0].strip("[] \t\n")):
            first, *last = (int(number) for number in re.split(r"\s*[-–]\s*", part))
            last = last[-1] if last else first
            wrong = first if not 1 <= first <= len(works) else last if not first <= last <= len(works) else None
            if wrong is not None or last - first > MOST:
                raise Unusable(f"{match[0]} is not a citation that the app knows. To cite a work, use “Add a citation”. If this is not a citation, put a \\ in front of it.")
            found += works[first - 1:last]
        return f"[{', '.join(f'W{work}' for work in dict.fromkeys(found))}]"

    new = re.sub(rf"\\?{NUMBERS.pattern}", to_ids, text.replace("\r\n", "\n"))
    new, problems = clean(re.sub(r"\n{3,}", "\n\n", new), set(known))
    if any(problem["code"] == "invented" for problem in problems):
        raise Unusable("The text cites a work that the app does not know. To cite a work, use “Add a citation”.")
    if not re.search(r"\w", TAG.sub("", new)):
        raise Unusable("There is no text to save. To remove a draft, use Delete.")
    return new


def problems_of(change, text, known, material, closeness):
    """What to check in the edited text. The user has written it, so it is never changed here. change: with the text and the problems before."""
    _, problems = clean(text, set(known))
    _, close = make_original(text, material, closeness, 0, lambda _: None, skip=frozenset(sentences_of(change.text)))
    return problems_after(change, text, problems + close)
