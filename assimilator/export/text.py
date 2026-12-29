"""Takes the text of a draft apart: headings, paragraphs, citations and formulas."""
import re
from dataclasses import dataclass

from ..drafting.check import TAG, cited

FORMULA = re.compile(r"\$([^$\n]+)\$")


@dataclass
class Block:
    level: int  # 0: a paragraph; 1: the main heading, 2 and 3: those below it
    parts: list  # ("text", text), ("math", LaTeX) and ("cite", [IDs of works])


def is_formula(inside):
    """Between two dollar signs can also be normal text, such as "$5 million in 2020 and $"."""
    bare = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname|boldsymbol|textbf|rm|bf)\s*\{[^{}]*\}|\\[A-Za-z]+", " ", inside)
    depth = 0
    for sign in re.findall(r"(?<!\\)[{}]", inside):
        depth += 1 if sign == "{" else -1
        if depth < 0:
            return False
    return depth == 0 and bool(inside.strip()) and not re.search(r"[A-Za-z]{4,}|\b(?:and|the|for|but|was|are|per|to|of|or|in|is|by)\b", bare)


def parts_of(text):
    """The text with its citations and formulas."""
    parts, at = [], 0

    def add(piece):
        done, search = 0, 0
        while match := FORMULA.search(piece, search):
            if not is_formula(match[1]):
                search = match.start() + 1  # the second sign may begin a formula
                continue
            parts.append(("text", piece[done:match.start()]))
            parts.append(("math", match[1].strip()))
            done = search = match.end()
        parts.append(("text", piece[done:]))

    for match in TAG.finditer(text):
        add(text[at:match.start()])
        if works := cited(match[0]):
            parts.append(("cite", works))
        at = match.end()
    add(text[at:])
    return [(kind, content) for kind, content in parts if content]


def read(text):
    """The blocks, beginning with a heading for the introduction, and the number of each cited work: {ID: number}."""
    found = []
    for piece in re.split(r"\n\s*\n|\n(?=#)|(?<=\n)(?=#)", text.strip()):
        heading, _, rest = piece.strip().partition("\n") if piece.lstrip().startswith("#") else ("", "", piece)
        if heading:
            signs, title = re.match(r"(#+)\s*(.*?)[\s#]*$", heading).groups()
            if title:
                found.append((len(signs), title))
        if rest.strip():
            found.append((0, " ".join(rest.split())))
    blocks = []
    if found and found[0][0] and re.search(r"\bintroduction\b", found[0][1], re.I):
        blocks.append(Block(1, parts_of(found.pop(0)[1])))
    else:
        blocks.append(Block(1, [("text", "Introduction")]))
    levels = {level: min(3, place) for place, level in enumerate(sorted({level for level, _ in found if level}), 2)}
    blocks += [Block(levels.get(level, 0), parts_of(content)) for level, content in found]
    return blocks, {work: number for number, work in enumerate(cited(text), 1)}


def ranges(numbers):
    """Neighbours together: 1, 2, 3, 5 becomes [(1, 3), (5, 5)]. Two in a row stay apart, as journals print them."""
    found = []
    for number in sorted(set(numbers)):
        if found and number == found[-1][1] + 1:
            found[-1] = (found[-1][0], number)
        else:
            found.append((number, number))
    return [part for first, last in found for part in ([(first, first), (last, last)] if last == first + 1 else [(first, last)])]
