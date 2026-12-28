"""What is different between two versions of a draft."""
import re
from difflib import SequenceMatcher

from .check import TAG

ISLAND = 5  # so few equal words between two changes are shown as changed too, because single words are hard to read


def _pieces(text):
    """Words with the space behind them, citations and ends of paragraphs."""
    return re.findall(rf"{TAG.pattern}[ ]*|\n+|[^\s\[]+[ ]*|\[[ ]*|[^\S\n]+", text)


def compare(old, new):
    """[{kind: same, removed or added, text}] in the order of the text."""
    before, after = _pieces(old), _pieces(new)
    steps = []  # (same, before from, to, after from, to)
    for kind, a, b, c, d in SequenceMatcher(None, [piece.strip(" ") for piece in before], [piece.strip(" ") for piece in after], autojunk=False).get_opcodes():
        same = kind == "equal"
        if same and steps and b < len(before) and b - a <= ISLAND and "\n" not in "".join(before[a:b]):
            same = False
        if steps and steps[-1][0] == same:
            steps[-1] = (same, steps[-1][1], b, steps[-1][3], d)
        else:
            steps.append((same, a, b, c, d))
    parts = []
    for same, a, b, c, d in steps:
        parts += [("same", "".join(after[c:d]))] if same else [("removed", "".join(before[a:b])), ("added", "".join(after[c:d]))]
    return [{"kind": kind, "text": text} for kind, text in parts if text]
