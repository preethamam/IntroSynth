"""Remove text that is not part of the introduction: captions, tables, contact details, publisher notices, page headers.

The same rules apply to every reader. A line is removed only on a positive sign, so doubtful text stays.
"""
import re
from collections import Counter

ORG = r"(?:Department|Dept\.|School|Faculty|Institute|College|Laborator(?:y|ies)|Universit\w+|Cent(?:er|re))\b"
CAPTION = re.compile(r"^(?:fig(?:ure)?s?|f i g u r e|table|t a b l e|scheme|algorithm)\.?\s*(?:\d+|[IVX]+)\b[a-z]?(.*)$", re.I)
EMAIL = re.compile(r"\S+@\S+\.[a-z]{2,}", re.I)  # but not the metric mAP@0.5
CONTACT = re.compile(r"^\W*(?:[a-z]\s)?(?:corresponding authors?\b|CONTACT\s|e-?mail(?: address(?:es)?)?\s*:)", re.I)
BIO = re.compile(r"\b(?:is|are) with (?:the )?(?:\w+ ){0,3}" + ORG)
AFFIL = re.compile(r"^[\W\d]*(?:[a-d]\s)?(?:the )?(?:[A-Z]\w+ ){0,3}" + ORG)
NOTICE_START = re.compile(r"^\W*(?:manuscript (?:received|submitted)|received:?\s+(?:in |\d)|accepted:?\s+\d|published online|available online|digital object identifier|"
                          r"doi\b|https?://|www\.|e?-?issn\s*:?\s*\d|copyright\s*(?:©|\(c\)|\d)|©|permission to make digital|authorized licensed use|"
                          r"see https?://|97[89]-[\d-]+|\d{4}-\d{3}[\dx]\s*(?:©|/))", re.I)
NOTICE_ANY = re.compile(r"downloaded (?:from|on)\b.*\b(?:https?:|library|xplore)|personal use is permitted|requires ieee permission|all rights reserved|creative commons|\bISBN[\s:]*97[89]|association for computing machinery", re.I)
PAGE = re.compile(r"^\W*(?:page\s+)?\d{1,5}(?:\s+of\s+\d+)?\W*$", re.I)
JOURNAL = re.compile(r"\b(?:19|20)\d\d;\s*\d+|\b\d+\s*\((?:19|20)\d\d\)\s*\d+|^\((?:19|20)\d\d\)\s*\d+|\b(?:19|20)\d\d\s*,\s*\d+,\s*\d+|\bVOL\. ?\d+")
RUNNING = re.compile(r"\bet al\.?$|^wiley$|^[A-Z][A-Z .\-]+ et al\.?: |^vol[.:]+\s*\(", re.I)


def plain(line):
    s = re.sub(r"<!--.*?-->|<[^>]+>", " ", line)
    return re.sub(r"\s+", " ", re.sub(r"[*$^{}\\#]|^\s*[-•]\s", " ", s)).strip()


def reason(line, repeated=frozenset()):
    """Why this line should go, or None to keep it."""
    s = plain(line)
    n = len(s.split())
    if re.search(r"<table|</t[drh]>", line) or re.match(r"\s*\|.*\|\s*$", line):
        return "table"
    if not s:
        return "image" if line.strip() else None
    if re.match(r'\s*<div style="text-align: center;">', line) and not (n >= 15 and s[0].islower()):   # a long line starting in lower case is body text
        return "caption"                                   # PaddleOCR-VL centres only figure and table titles
    m = CAPTION.match(s)
    if m and n <= 120 and (not m[1].strip() or re.match(r"\s*[.:|]|\s+[A-Z(]", m[1])):
        return "caption"                                   # "Fig. 1. The..." but not "Figure 1 shows..."
    if n <= 60 and (CONTACT.match(s) or EMAIL.search(s) or BIO.search(s)):
        return "contact"
    if n <= 45 and AFFIL.match(s) and s.count(",") >= 2 and not re.search(r"\b(?:is|are|was|were|has|have)\b", s):
        return "contact"
    if n <= 130 and NOTICE_START.match(s) or n <= 60 and NOTICE_ANY.search(s):
        return "notice"
    if PAGE.match(s):
        return "page"
    if re.match(r"\s*#{1,6}\s", line):
        return None                                        # a subheading, also when the page header repeats it
    if n <= 15 and (JOURNAL.search(s) or RUNNING.search(s) or s in repeated):
        return "page"
    if 2 <= n <= 15 and s.isupper() and s[-1] not in ".:;":
        return "page"
    return None


ENDS = re.compile(r"[.!?:;][\"”’')\]]*(?:\s*\$[^$]*\$|\s*\[[^\]]*\])?$")
GOES_ON = re.compile(r"\b(?:a|an|the|of|in|on|at|to|for|by|with|from|and|or|as|than|between|such as)$")


def join_split(text, whole):
    """Join paragraphs that a page or column break has cut in the middle of a sentence."""
    parts = re.split(r"\n\s*\n", text)
    joined = parts[:1]
    for part in parts[1:]:
        before = joined[-1].rstrip()
        prose = len(before.split()) > (4 if part[:1].islower() else 12) and not re.match(r"\s*#", before) and not ENDS.search(before)
        if not (prose and (re.match(r"[a-z]", part) or GOES_ON.search(before) and re.match(r"[A-Z]", part))):
            joined.append(part)
            continue
        word = re.search(r"([A-Za-z]+)-$", before)
        end = re.match(r"[a-z]+", part)
        if word and end:  # "ran-" and "dom" are one word, but "open-" and "source" keep the hyphen
            one = re.search(rf"\b{word[1]}{end[0]}\b", whole, re.I)
            joined[-1] = (before[:-1] if one else before) + part
        else:
            joined[-1] = f"{before} {part}"
    return "\n\n".join(joined)


def _labels(lines):
    """Places of short lines, such as the words inside a figure, that stand between two halves of one sentence."""
    for a, line in enumerate(lines):
        if len(line.split()) <= 12 or line.lstrip().startswith("#") or ENDS.search(line.rstrip()):
            continue
        b = a + 1
        while b < len(lines) and (not lines[b] or re.match(r"[A-Z(]", lines[b]) and len(lines[b].split()) <= 6 and lines[b].rstrip()[-1].isalnum()):
            b += 1
        if b < len(lines) and re.match(r"[a-z]", lines[b]) and any(lines[a + 1:b]):
            yield a + 1, b


def clean(text, whole=""):
    """Return (clean text, [(reason, line), ...]). whole = the tool's full output, used to spot repeated page headers."""
    count = Counter(plain(l) for l in whole.split("\n"))
    repeated = frozenset(s for s, c in count.items() if c >= 2 and 1 <= len(s.split()) <= 15 and s[-1] not in ".:;?!")
    lines = text.split("\n")
    why = [reason(l, repeated) for l in lines]
    full = [i for i, l in enumerate(lines) if l.strip()]
    for a, b in list(zip(full, full[1:])) + list(zip(full[1:], full))[::-1]:       # a was removed: does its neighbour b belong to it?
        if not why[a] or why[b]:
            continue
        s = plain(lines[b])
        n = len(s.split())
        touching = abs(a - b) == 1 and n <= 12 and s[-1] not in ".:;?!,"           # same block, such as a page number and its header
        name = why[a] == "contact" and n <= 5 and all(w[0].isupper() for w in s.split()) and s[-1] not in ":;?!,"
        part = why[a] in ("caption", "image") and re.match(r"\([a-z]\)", s) and n <= 8 and s[-1] not in ".:;"
        role = abs(a - b) == 1 and why[a] == "contact" and re.match(r"\W*[a-d]\s+(?:\w+\s+)?Prof|.*\bCandidate$", s) and n <= 6
        if touching or name or part or role:
            why[b] = why[a]
    for i, (a, b) in enumerate(zip(full, full[1:])):       # a table title standing between "Table 1" and the table
        if why[a] == "caption" and not why[b] and i + 2 < len(full) and why[full[i + 2]] == "table" and len(lines[b].split()) <= 25:
            why[b] = "caption"
    for a, b in _labels([lines[i] if not why[i] else "" for i in full]):
        for i in full[a:b]:
            why[i] = why[i] or "label"
    lines = [re.sub(r"</?div[^>]*>", "", l) for l in lines]   # layout tags around text that stays
    kept = "\n".join(l for l, w in zip(lines, why) if not w)
    kept = kept.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")   # Docling writes these signs as web codes
    return join_split(re.sub(r"\n{3,}", "\n\n", kept).strip(), whole), [(w, l) for l, w in zip(lines, why) if w]


