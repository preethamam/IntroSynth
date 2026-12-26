"""Find the reference list in a PDF's stored text and split it into entries."""
import re
from collections import Counter
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from ..extraction.pdf import lock

HEADING = re.compile(r"^\W*(?:\d+\.?\s*|[IVX]+\.\s*)?(?:references?(?: and notes| cited| list)?|bibliography|literature cited|works cited|r e f e r e n c e s)\W*$", re.I)
END = re.compile(
    r"^\W*(?:publisher.s note|disclaimer|appendi(?:x|ces)\b|supplementary (?:materials?|information)|author biograph|biograph(?:y|ies)\b"
    r"|how to cite|acknowledge?ments?\b|about the authors?|authors \(from left|open access this article|conflicts? of interest|springer nature or its licensor|author contributions?\b|additional information|data availability|competing interests?|funding\b)", re.I)
# Text that can stand between two entries or after the last one. It ends the entry above it.
FIGURE = re.compile(r"^(?:fig(?:ure)?s?|table|algorithm)\.? ?\d+\b|^\([a-z]\)(?: \([a-z]\))*$|^(?:\S+ )?(?:[-+]?\d+(?:\.\d+)?(?:±\S+)?%? ){4,}", re.I)
BIOGRAPHY = re.compile(
    r"\b(?:received|obtained|completed) (?:the|his|her|their|an?) (?:\S+ ){0,6}degrees?\b|^[A-Z]{3,}(?: [A-Z.]+)* (?:received|is|was|\((?:\w+ )?(?:Member|Fellow))\b"
    r"|\bis (?:an? |currently |a member )(?:\w+ ){0,4}(?:professor|student|researcher|fellow|engineer|assistant|mathematician)\b")
NUMBERED = tuple(re.compile(p) for p in (r"^\W?\s?\[(\d{1,3})\]\.?\s*(.*)$", r"^(\d{1,3})\.(?!\d)\s*(.*)$", r"^\((\d{1,3})\)\s*(.*)$", r"^(\d{1,3})\s+(\D.*)$"))
KEYED = re.compile(r"^\[([A-Z][\w*+\u2217-]{0,9}\d\d[a-z]?)\]\s*(.*)$")  # [BSS01], common in computer graphics
YEAR = re.compile(r"\b(?:1[89]|20)\d\d[a-z]?\b")
UNDATED = re.compile(r"\bn\.d\.|https?://\S+$")
PAGES_BEFORE = 3  # read as well, to recognise page headers and footers
LAST_ENTRY_LINES = 12
LONGEST_ENTRY = 900  # characters
NO_HEADING_ENTRIES = 5  # a list without a heading needs at least this many numbered entries


@dataclass(frozen=True)
class Line:
    page: int
    left: float
    top: float
    bottom: float
    text: str


@dataclass(frozen=True)
class Entry:
    label: str | None  # the printed label, such as "12" or "BSS01", or None in lists sorted by author
    text: str


def read_lines(page, number):
    """The lines of a page in reading order, with their positions."""
    textpage = page.get_textpage()
    lines, text, boxes = [], [], []

    def end_line():
        joined = "".join(text).encode("utf-16", "surrogatepass").decode("utf-16", "ignore")  # PDFium gives rare characters in two halves
        joined = re.sub(r"\s+", " ", joined).strip()
        if joined and boxes:
            lines.append(Line(number, boxes[0][0], max(b[3] for b in boxes), min(b[1] for b in boxes), joined))
        text.clear()
        boxes.clear()

    for i in range(textpage.count_chars()):
        code = pdfium_c.FPDFText_GetUnicode(textpage, i)
        char = chr(code) if code else ""
        if char in "\r\n":
            if char:
                end_line()
            continue
        if char in "\x02\ufffe\u00ad":  # PDFium's signs for a hyphen at the end of a line
            char = "\u00ad"
        text.append(char)
        if char.strip():
            boxes.append(textpage.get_charbox(i))
    end_line()
    return lines


def reference_lines(path):
    """The lines of the reference list, without page headers and footers.

    Some journals print no heading. Then these are the lines of the second half of the paper, if a numbered list is there.
    """
    with lock, pdfium.PdfDocument(path) as doc:
        pages = {}
        first = None
        for number in range(len(doc), 0, -1):
            pages[number] = read_lines(doc[number - 1], number)
            found = [i for i, line in enumerate(pages[number]) if HEADING.match(line.text)]
            if found:
                first = number, found[0]
            elif first and number <= first[0] - PAGES_BEFORE:
                break
            if first and number > 1 and number <= first[0] - PAGES_BEFORE:
                break
    places = {}  # a page header or footer has the same text at the same height on several pages
    for lines in pages.values():
        for line in lines:
            places.setdefault(re.sub(r"\d+", "#", line.text), []).append(line)

    def is_header(line):
        same = places[re.sub(r"\d+", "#", line.text)]
        return any(other.page != line.page and abs(other.top - line.top) < 5 for other in same)

    if first is None:
        half = max(pages, default=0) // 2
        lines = [line for number in sorted(pages) if number > half for line in pages[number] if not is_header(line)]
        numbered = _numbered(lines)
        dated = sum(bool(YEAR.search(entry.text)) for entry in split_entries(lines[numbered[0][1]:])) if numbered else 0
        return lines[numbered[0][1]:] if dated >= max(NO_HEADING_ENTRIES, 0.7 * len(numbered)) else []

    above = pages[first[0]][:first[1]]  # the PDF may store the first entries before the heading
    lines = [line for line in above if re.match(r"\W?\[[12]\] ?\D", line.text) and line.top < pages[first[0]][first[1]].bottom]
    for number in sorted(page for page in pages if page >= first[0]):
        start = first[1] + 1 if number == first[0] else 0
        lines += [line for line in pages[number][start:] if not is_header(line) and not re.fullmatch(r"\W*\d{1,4}\W*", line.text) and not HEADING.match(line.text)]
    return lines


def join(lines):
    """Join the lines of an entry. A word or link split over two lines becomes whole again."""
    text = ""
    for line in lines:
        line = line.strip()
        if text.endswith("\u00ad"):
            text = text[:-1] + line
        elif re.search(r"(?:https?:|doi)\S*[/.\-_(]$", text, re.I) or (re.search(r"https?:\S*$|doi:?\s?\S*$", text, re.I) and re.match(r"[/\d]", line)):
            text += line
        elif re.search(r"\w-$", text) and re.match(r"[a-z]", line):
            text += line  # keep the hyphen: it can belong to the word
        else:
            text = f"{text} {line}" if text else line
    return re.sub(r"\s+", " ", text.replace("\u00ad", "")).strip()


def _numbered(lines):
    """Split at 1, 2, 3 ... Return the split that finds the longest series: [(number, first line index, text)]."""
    best = []
    for pattern in NUMBERED:
        found = [(i, int(m[1]), m[2]) for i, line in enumerate(lines) if (m := pattern.match(line.text))]
        for start, (_, number, _) in enumerate(found):
            if number <= 3:  # a "1" in the text above is not the start of the list, so try them all
                best = max(best, _series(found[start:]), key=len)  # the first of equally long ones
    return best


def _series(found):
    """The numbers that follow each other. Up to two may be missing."""
    later = Counter(number for _, number, _ in found)
    starts, expected = [], found[0][1]
    for i, number, rest in found:
        later[number] -= 1
        if number == expected or (expected < number <= expected + 2 and not later[expected]):
            starts.append((number, i, rest))
            expected = number + 1
    return starts


def _columns(lines):
    """Give each line its indent from the left edge of its column."""
    indents = []
    for line in lines:
        near = [other.left for other in lines if other.page == line.page and abs(other.left - line.left) < 40]
        indents.append(line.left - min(near))
    return indents


def complete(text):
    """Every entry has a year, or is a web page. Without one, the entry goes on in the next line."""
    return bool(YEAR.search(text) or UNDATED.search(text))


def _until_foreign(lines):
    """The lines of one entry, without a figure, table or biography that follows it."""
    for i, line in enumerate(lines):
        if i and (FIGURE.search(line.text) or BIOGRAPHY.search(line.text)):
            return lines[:i]
    return lines


def _by_author(lines):
    """Entries sorted by author start at the left edge of the column, and their other lines are indented."""
    indents = _columns(lines)
    hanging = sum(indent > 4 for indent in indents) > 0.25 * len(lines)
    starts = []
    for i, line in enumerate(lines):
        if hanging:
            new = indents[i] <= 4
        else:
            new = bool(re.match(r"[A-Z\u00c0-\u017d][\w\u00ad'’-]+,? (?:[A-Z]|et al|and )", line.text)) and (i == 0 or lines[i - 1].text[-1] in ".])0123456789")
        if new and starts and not complete(join(other.text for other in lines[starts[-1]:i])):
            new = False
        if new or i == 0:
            starts.append(i)
    return starts


def split_entries(lines):
    """Split the lines of a reference list into entries."""
    for i, line in enumerate(lines):
        if i > 2 and END.match(line.text):
            lines = lines[:i]
            break
    if not lines:
        return []
    keyed = [(m[1], i, m[2]) for i, line in enumerate(lines) if (m := KEYED.match(line.text))]
    numbered = _numbered(lines)
    if len(keyed) >= 3 or (len(numbered) >= 3 and numbered[0][0] <= 3):
        labelled = keyed if len(keyed) > len(numbered) else numbered
        entries = []
        ends = [start for _, start, _ in labelled[1:]] + [_last_line(lines, labelled)]
        for (label, start, rest), end in zip(labelled, ends):
            text = join([rest, *(line.text for line in _until_foreign(lines[start:end])[1:])])
            entries.append(Entry(str(label), text[:LONGEST_ENTRY]))
        return [entry for entry in entries if entry.text]
    starts = _by_author(lines)
    entries = []
    for a, b in zip(starts, starts[1:] + [len(lines)]):
        part = _until_foreign(lines[a:b])
        text = join(line.text for line in part)
        if BIOGRAPHY.search(text) or BIOGRAPHY.search(join(line.text for line in lines[a:b])):
            if complete(text) and len(part) < b - a:
                entries.append(Entry(None, text))
            break
        if FIGURE.search(text):
            continue
        if complete(text) and len(text) > 25:
            entries.append(Entry(None, text[:LONGEST_ENTRY]))
    return entries


def _last_line(lines, labelled):
    """Where the last entry ends, because author biographies can follow it."""
    start = labelled[-1][1]
    indents = _columns(lines)
    usual = {round(indents[i] / 3) for _, first, _ in labelled[:-1] for i in (first + 1,) if i < len(lines)}
    for i in range(start + 1, min(len(lines), start + LAST_ENTRY_LINES)):
        same_column = lines[i].page == lines[i - 1].page and lines[i].top < lines[i - 1].top
        gap = lines[i - 1].bottom - lines[i].top
        height = lines[i].top - lines[i].bottom
        if (same_column and gap > height) or not any(abs(round(indents[i] / 3) - near) <= 1 for near in usual):
            return i
    return min(len(lines), start + LAST_ENTRY_LINES)


def read_bibliography(path):
    return split_entries(reference_lines(path))
