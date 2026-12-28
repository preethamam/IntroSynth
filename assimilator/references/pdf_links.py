"""Follow the links that many publishers put on citations. They lead to the exact place in the reference list."""
import ctypes
import re
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from rapidfuzz import fuzz

from ..extraction.pdf import lock
from .bibliography import reference_lines
from .citations import letters

CONTEXT = 50  # letters before and after a citation, to find its place on the page
SAME_CONTEXT = 85  # percent; the reader and the PDF can differ a little
NEAR = 4  # points; entries are at least one line, about 9 points, apart
FARTHEST = 60  # points; some publishers aim a little above the entry
COLUMN = 60  # points; less than the width of a column
ENOUGH = 4  # known citations that must agree before the links of a paper are used
SAME_LINKS = 0.9
PAGES = 30


@dataclass(frozen=True)
class Target:
    page: int
    left: float | None
    top: float


def _plain(text):
    return re.sub(r"[^a-z0-9]", "", letters_and_digits(text))


def letters_and_digits(text):
    """Like letters(), but keeps the digits."""
    return "".join(char if char.isdigit() and char.isascii() else letters(char) for char in text)


class PdfLinks:
    """The links of one paper."""

    def __init__(self, path, entries):
        self.places = _places(reference_lines(path), entries)
        self.gap, self.agree, self.reliable = 0, 0, False
        self.pages = []  # (letters and digits, box of each, [(link box, target)])
        with lock, pdfium.PdfDocument(path) as doc:
            for number in range(min(len(doc), PAGES)):
                links = list(_links(doc, doc[number]))
                if links:
                    self.pages.append((*_characters(doc[number]), links))

    def targets(self, sentence, marker, start, part=""):
        """Where the links on a citation lead.

        start is where the marker is in the sentence. part, such as "2017", limits it to one year of the marker.
        """
        before, wanted, after = _plain(sentence[:start])[-CONTEXT:], _plain(marker), _plain(sentence[start + len(marker):])[:CONTEXT]
        best = (SAME_CONTEXT, None)
        for text, boxes, links in self.pages:
            for match in re.finditer(re.escape(wanted), text) if wanted else ():
                around = text[max(0, match.start() - len(before)):match.end() + len(after)]
                score = fuzz.ratio(around, before + wanted + after)
                if score > best[0]:
                    best = score, (match.start(), boxes, links)
        if best[1] is None:
            return set()
        first, boxes, links = best[1]
        inside = [m.span() for m in re.finditer(re.escape(_plain(part)), wanted)] if part else [(0, len(wanted))]
        if len(inside) != 1:
            return set()
        a, b = inside[0]
        return {target for box, target in links for place in boxes[first + a:first + b] if _covers(box, place)}

    def check(self, known):
        """Learn from citations with a known entry, [(targets, entry)], how far above an entry the links of this paper aim.

        The links can be used only if they agree with nearly all of the known citations.
        """
        gaps = [[target.top - self.places[i][2] for target in targets if target.page == self.places[i][0]] for targets, i in known if targets and i in self.places]
        self.reliable = False
        for gap in {round(gap) for some in gaps for gap in some if abs(gap) <= FARTHEST}:
            agree = sum(any(abs(other - gap) <= NEAR for other in some) for some in gaps)
            if agree >= max(ENOUGH, SAME_LINKS * len(gaps)) and agree > self.agree:
                self.agree, self.gap, self.reliable = agree, gap, True
        return self.reliable

    def leads_to(self, targets, i):
        """True if one of the targets is the entry at position i."""
        if i not in self.places:
            return False
        page, left, top = self.places[i]
        return any(
            target.page == page and abs(target.top - top - self.gap) <= NEAR and (target.left is None or abs(target.left - left) < COLUMN)
            for target in targets)


def _places(lines, entries):
    """{position of an entry: (page, left, top) of its first line}"""
    starts = [(letters(line.text), line) for line in lines]
    places = {}
    at = 0
    for i, entry in enumerate(entries):
        text = letters(entry.text)
        for j in range(at, len(starts)):
            start, line = starts[j]
            if len(start) >= 8 and (text.startswith(start[:30]) or start.startswith(text[:30])):
                places[i], at = (line.page, line.left, line.top), j + 1
                break
    return places


def _characters(page):
    """The letters and digits of a page in one string, with the middle of each."""
    textpage = page.get_textpage()
    text, boxes = [], []
    for i in range(textpage.count_chars()):
        code = pdfium_c.FPDFText_GetUnicode(textpage, i)
        plain = letters_and_digits(chr(code)) if code else ""
        if plain:
            left, bottom, right, top = textpage.get_charbox(i)
            text.append(plain)
            boxes += [((left + right) / 2, (bottom + top) / 2)] * len(plain)
    return "".join(text), boxes


def _covers(box, place):
    return box[0] - 1 <= place[0] <= box[2] + 1 and box[1] - 1 <= place[1] <= box[3] + 1


def _links(doc, page):
    """(box, target) of every link to a place in the same document."""
    position, link = ctypes.c_int(0), pdfium_c.FPDF_LINK()
    while pdfium_c.FPDFLink_Enumerate(page, position, link):
        target = pdfium_c.FPDFLink_GetDest(doc, link)
        if not target:
            action = pdfium_c.FPDFLink_GetAction(link)
            target = pdfium_c.FPDFAction_GetDest(doc, action) if action else None
        box = pdfium_c.FS_RECTF()
        if not target or not pdfium_c.FPDFLink_GetAnnotRect(link, box):
            continue
        left, top = _location(target)
        if top is not None:
            number = pdfium_c.FPDFDest_GetDestPageIndex(doc, target) + 1
            yield (min(box.left, box.right), min(box.bottom, box.top), max(box.left, box.right), max(box.bottom, box.top)), Target(number, left, top)


def _location(target):
    """(left, top) of the target, None where the PDF doesn't give it."""
    count, values = ctypes.c_ulong(), (ctypes.c_float * 4)()
    view = pdfium_c.FPDFDest_GetView(target, count, values)
    if view == pdfium_c.PDFDEST_VIEW_FITH and count.value:
        return None, values[0]
    if view == pdfium_c.PDFDEST_VIEW_FITR and count.value == 4:
        return (values[0] if values[0] > 1 else None), values[3]
    has_x, has_y, has_zoom = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    x, y, zoom = ctypes.c_float(), ctypes.c_float(), ctypes.c_float()
    pdfium_c.FPDFDest_GetLocationInPage(target, has_x, has_y, has_zoom, x, y, zoom)
    return (x.value if has_x.value and x.value > 1 else None), (y.value if has_y.value else None)
