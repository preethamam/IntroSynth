"""The details of a cited work in the IEEE style. Only what the record has is given: nothing is guessed or added."""
import html
import re

BOOKS = ("book", "monograph", "edited-book", "reference-book")
PARTS = ("proceedings-article", "book-chapter", "book-section", "reference-entry")


def tidy(value):
    """Online records sometimes have codes in place of signs, also twice over."""
    text = html.unescape(html.unescape(str(value or "")))
    text = re.sub(r"\\(?:Newline|newline|break)\b", " ", re.sub(r"</?[A-Za-z][^<>]*>", "", text))
    text = "".join(sign for sign in text if sign >= " " or sign in "\t\n")
    return re.sub(r"\s+", " ", text).strip()


def details(work):
    """The record of a work, tidied, or {} if its details were never found."""
    record = work.get("record") or {}
    if not tidy(record.get("title")):
        return {}
    found = {name: tidy(record.get(name)) for name in ("title", "container", "volume", "issue", "pages", "publisher", "year", "doi", "arxiv", "type", "check")}
    return {**found, "authors": [(tidy(family), tidy(given)) for family, given in record.get("authors") or [] if tidy(family)]}


def link_of(record):
    return f"https://doi.org/{record['doi']}" if record["doi"] else f"https://arxiv.org/abs/{record['arxiv']}" if record["arxiv"] else ""


def is_range(pages):
    return bool(re.search(r"\d\s*[-–—,]\s*\w*\d", pages))


def _initials(given):
    return " ".join("-".join(f"{part[0]}." for part in name.split("-") if part) for name in re.split(r"[\s.]+", given) if name.strip("-"))


def names(authors):
    found = [" ".join(part for part in (_initials(given), family) if part) for family, given in authors]
    if len(found) > 6:
        return f"{found[0]} et al."
    if len(found) > 2:
        return f"{', '.join(found[:-1])}, and {found[-1]}"
    return " and ".join(found)


def _pages(pages):
    if not pages:
        return ""
    if is_range(pages):
        return "pp. " + re.sub(r"\s*[-–—]+\s*", "–", pages)
    return f"p. {pages}" if re.fullmatch(r"\d{1,4}", pages) else f"Art. no. {pages}"


def ieee(work):
    """[(text, is it in italics)] and the link. A work without details is given as printed in the paper that cites it."""
    record = details(work)
    if not record:
        return [(tidy(work.get("text")) or "The details of this work are missing.", False)], ""
    parts, who, kind = [], names(record["authors"]), record["type"]
    if who:
        parts.append((f"{who}, ", False))
    end = [_pages(record["pages"]), record["year"]]
    if kind in BOOKS and not record["container"]:
        parts += [(record["title"], True), (". ", False)]
        rest = [record["publisher"], record["year"]]
    else:
        stop = "" if record["title"][-1] in "?!." else ","
        parts.append((f"“{record['title']}{stop}” ", False))
        if record["container"] and not (record["arxiv"] and record["container"] == "arXiv"):
            parts += [("in ", False)] if kind in PARTS else []
            parts += [(record["container"], True), (", ", False)]
        if kind in ("book-chapter", "book-section"):
            rest = [record["publisher"], record["year"], _pages(record["pages"])]
        elif kind in PARTS:
            rest = [record["year"], _pages(record["pages"])]
        else:
            rest = [record["volume"] and f"vol. {record['volume']}", record["issue"] and f"no. {record['issue']}", *end]
            if not record["container"]:
                rest.insert(0, record["publisher"])
    text = ", ".join(part for part in rest if part)
    code = f"doi: {record['doi']}" if record["doi"] else f"arXiv: {record['arxiv']}" if record["arxiv"] else ""
    parts.append((f"{', '.join(part for part in (text, code) if part)}.", False))
    parts = [(re.sub(r"[, ]+\.$", ".", content), italic) for content, italic in parts]
    return parts, link_of(record)


def _listed(numbers):
    return ", ".join(f"[{number}]" for number in numbers)


def missing(works):
    """What the user must complete or check in the references. works: in the order of their numbers."""
    printed = [number for number, work in enumerate(works, 1) if not details(work)]
    doubts = [(number, details(work)["check"]) for number, work in enumerate(works, 1) if details(work).get("check")]
    notes = [f"The details of these references were not found online, so they are given as they stand in your papers. Complete them yourself: {_listed(printed)}."] if printed else []
    return notes + [f"Check these references. {message} {_listed(number for number, other in doubts if other == message)}." for message in dict.fromkeys(message for _, message in doubts)]
