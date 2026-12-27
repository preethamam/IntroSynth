"""Checks of a finished draft that need no model. A problem is reported to the user, never hidden."""
import re

TAG = re.compile(r"\[\s*(?:W\d+|\?)(?:\s*[,;]\s*(?:W\d+|\?))*\s*\]")
OTHER_CITATION = re.compile(r"\[\d+(?:\s*[-–,]\s*\d+)*\]|\([A-Z][^()]{1,60}?(?:et al\.?|and [A-Z]\w+)?,? (?:19|20)\d\d[a-z]?\)|\bW\d+\b")
COPIED = 12  # words in a row


def cited(text):
    """The IDs of the works that the text cites, in the order of their first citation."""
    return list(dict.fromkeys(int(number) for tag in TAG.findall(text) for number in re.findall(r"W(\d+)", tag)))


def plain(text):
    """The text without its citations."""
    return re.sub(rf"\s*{TAG.pattern}", "", text)


def _around(text, start, end):
    """The sentence at this place, without its citations."""
    first = max((match.end() for match in re.finditer(r"[.!?]\s+|\n", text[:start])), default=0)
    last = re.search(r"[.!?](?:\s|$)|\n", text[end:])
    return plain(text[first:end + last.start() + 1 if last else len(text)]).strip()


def clean(text, known):
    """Remove citations of works that do not exist. Gives the text and the problems."""
    problems = []

    def keep(match):
        numbers = [int(number) for number in re.findall(r"W(\d+)", match[0])]
        good = list(dict.fromkeys(number for number in numbers if number in known))
        if len(good) < len(set(numbers)) or "?" in match[0]:
            problems.append({"code": "invented", "message": "The model cited a work that is not in the list it was given. The citation was removed.", "text": _around(text, match.start(), match.end())})
        return f"[{', '.join(f'W{number}' for number in good)}]" if good else ""

    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", TAG.sub(keep, text.strip()))
    rest = TAG.sub(lambda match: " " * len(match[0]), cleaned)
    for match in OTHER_CITATION.finditer(rest):
        problems.append({"code": "form", "message": f"This looks like a citation that the app can't check: {match[0]}", "text": _around(cleaned, match.start(), match.end())})
    if not cited(cleaned):
        problems.append({"code": "none", "message": "This draft cites nothing.", "text": ""})
    return cleaned, problems


def _words(text):
    return re.findall(r"\w+", TAG.sub(" ", text).lower())


def copied(text, source):
    """Passages with many words in a row that also stand in one of the introductions."""
    there = _words(source)
    known = {tuple(there[i:i + COPIED]) for i in range(len(there) - COPIED + 1)}
    problems = []
    for paragraph in text.split("\n\n"):
        bare = plain(paragraph)
        places = [(match.start(), match.end()) for match in re.finditer(r"\w+", bare)]
        words = [bare[start:end].lower() for start, end in places]
        at = 0
        while at <= len(words) - COPIED:
            end = at
            while end <= len(words) - COPIED and tuple(words[end:end + COPIED]) in known:
                end += 1
            if end > at:
                problems.append({"code": "copied", "message": "These words are also in one of the introductions. Write them in your own way.", "text": bare[places[at][0]:places[end + COPIED - 2][1]]})
                at = end + COPIED - 1
            else:
                at += 1
    return problems
