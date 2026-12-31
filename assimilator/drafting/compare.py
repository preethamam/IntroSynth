"""What is different between two versions of a draft."""
import re
from difflib import SequenceMatcher

from .check import TAG

ISLAND = 5  # so few equal words between two changes are shown as changed too, because single words are hard to read


def _pieces(text):
    """Words with the space behind them, signs at their end, citations and ends of paragraphs. The signs stand alone: when a citation before a full stop goes, the word before it stays the same."""
    return re.findall(rf"{TAG.pattern}[ ]*|\n+|[^\s\[]+?(?=[.,;:!?]+(?:\s|$))|[^\s\[]+[ ]*|\[[ ]*|[^\S\n]+", text)


def _only_citations(pieces):
    return all(TAG.fullmatch(piece.strip()) for piece in pieces)


def _citations(old, new):
    """Changed citations, work by work, so that those that stay are not shown as removed and added again."""
    before, after = re.findall(r"W\d+|\?", old), re.findall(r"W\d+|\?", new)
    tag = lambda works: f"[{', '.join(works)}]" if works else ""
    space = new[len(new.rstrip()):]
    stay, gone, come = tag([work for work in after if work in before]), tag([work for work in before if work not in after]), tag([work for work in after if work not in before])
    last = "removed" if gone else "added" if come else "same"
    return [(kind, text + (space if kind == last else "")) for kind, text in (("same", stay), ("added", come), ("removed", gone)) if text]


def compare(old, new):
    """[{kind: same, removed or added, text}] in the order of the text."""
    before, after = _pieces(old), _pieces(new)
    steps = []  # (same, before from, to, after from, to)
    for kind, a, b, c, d in SequenceMatcher(None, [piece.strip(" ") for piece in before], [piece.strip(" ") for piece in after], autojunk=False).get_opcodes():
        same = kind == "equal"
        if same and steps and b < len(before) and b - a <= ISLAND and "\n" not in "".join(before[a:b]) and not _only_citations(before[steps[-1][1]:steps[-1][2]] + after[steps[-1][3]:steps[-1][4]]):
            same = False
        if steps and steps[-1][0] == same:
            steps[-1] = (same, steps[-1][1], b, steps[-1][3], d)
        else:
            steps.append((same, a, b, c, d))
    parts = []
    for same, a, b, c, d in steps:
        if not same and b > a and d > c and _only_citations(before[a:b] + after[c:d]):
            parts += _citations("".join(before[a:b]), "".join(after[c:d]))
        else:
            parts += [("same", "".join(after[c:d]))] if same else [("removed", "".join(before[a:b])), ("added", "".join(after[c:d]))]
    joined = []
    for kind, text in parts:
        if text and joined and joined[-1]["kind"] == kind:
            joined[-1]["text"] += text
        elif text:
            joined.append({"kind": kind, "text": text})
    return joined
