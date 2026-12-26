"""Decide whether a record found online is the work that a printed reference describes."""
import re

from rapidfuzz import fuzz

from .citations import YEAR, letters

TITLE_SCORE = 92  # percent of the title that must be in the printed text
DOI_TITLE_SCORE = 80  # when the paper prints this DOI, the title may differ more
SHORT_TITLE = 20  # letters; a shorter title must fit exactly
DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>\u201d]+", re.I)
ARXIV = re.compile(r"(?:arxiv[^\d]{0,20}|arxiv\.org/(?:abs|pdf)/)(\d{4}\.\d{4,5})", re.I)


def find_doi(text):
    """The DOI printed in a text, without the punctuation around it."""
    match = DOI.search(re.sub(r"(doi\.org/|10\.\d{4,9}/) ", r"\1", text))
    if not match:
        return ""
    doi = re.split(r"(?:,|;)?(?:url:|https?:|\[)", match[0], flags=re.I)[0].rstrip(".,;:]}'\u2019")
    while doi.endswith(")") and doi.count(")") > doi.count("("):
        doi = doi[:-1].rstrip(".,;")
    return doi.lower()


def find_arxiv(text):
    match = ARXIV.search(text)
    return match[1] if match else ""


def years(text):
    return [int(year[:4]) for year in re.findall(rf"\b{YEAR}\b", text)]


def fits(record, text, doi_printed=False):
    """True if the title, an author and the year of the record agree with the printed reference."""
    places = [i for i, char in enumerate(text) for _ in letters(char)]
    printed, title = letters(text), letters(record["title"])
    if len(title) < 4 or len(title) > len(printed):
        return False
    found = fuzz.partial_ratio_alignment(title, printed)
    if found.score < (100 if len(title) < SHORT_TITLE else DOI_TITLE_SCORE if doi_printed else TITLE_SCORE):
        return False
    if doi_printed:  # some papers print the DOI of another work with the same title
        return not record["authors"] or authors_agree(record, text)
    # The title must end where the printed title ends: "Deep learning" is not "Deep learning in neural networks".
    end = places[min(found.dest_end, len(places)) - 1] + 1
    rest = re.match(r"[^\w]*", text[end:])[0]
    if text[end:] and not re.search(r"[.,;:?!\"\u201d\u2019'()\[\]\u2013\u2014-]", rest):
        return False
    names = [letters(family) for family, _ in record["authors"][:1]]
    if names and names[0] and names[0] not in printed:
        return False
    near = years(text)
    if not near or not record["year"]:
        return False
    distance = min(abs(year - record["year"]) for year in near)
    return distance <= 1 or (distance <= 3 and _same_place(record, text))  # online years before the printed one


def _same_place(record, text):
    """True if the volume and the first page are printed too."""
    numbers = set(re.findall(r"\d+", text))
    page = re.match(r"\d+", str(record["pages"]))
    return bool(page) and page[0] in numbers and str(record["volume"]) in numbers


def authors_agree(record, text):
    """True if a part of the first author's name is printed. Crossref sometimes swaps first names and surnames."""
    names = [letters(part) for name in record["authors"][:1] for part in " ".join(name).split()]
    return any(len(name) > 1 and name in letters(text) for name in names)


def guess_title(text):
    """The title in a printed reference, or "" if it can't be told apart. Used only to compare references with each other."""
    quoted = re.search(r"[\u201c\"\u2018]{1,2}(.{12,}?)[,.?!]?(?:[\u201d\"]|\u2019\u2019)", text)
    if quoted:
        return quoted[1]
    dated = re.match(rf".{{3,300}}?[(,. ]\(?{YEAR}\)?[.,:)]*\s+(.{{12,}}?)[.?!](?:\s|$)", text)
    if dated and years(text)[:1] and text.find(str(years(text)[0])) < 0.5 * len(text):
        return dated[1]
    initials = r"(?:[A-Z\u00c0-\u017d]\.[ -]?)+"
    name = r"[A-Z\u00c0-\u017d][\w'\u2019\u2010-]+(?: [A-Z\u00c0-\u017d][\w'\u2019\u2010-]+)?"
    rest = re.sub(rf"^(?:(?:{initials} ?{name}|{name},? {initials}|{name} [A-Z]{{1,3}}|et al\.?)(?:, and | and |, & | & |[,;:.] ?|(?<=\. )|$))+", "", text)
    if rest != text:
        title = re.match(r"\W*(.{12,}?)(?:[.?!](?:\s|$)|, (?=in\b|[A-Z]))", rest)
        if title:
            return title[1]
    return ""
