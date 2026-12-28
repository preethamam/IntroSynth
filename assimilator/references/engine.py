"""Build the references of a project: read the lists, link the sentences, look up the works and merge duplicates."""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
from rapidfuzz import fuzz

from ..extraction.pdf import stored_text
from ..settings import Settings
from .bibliography import Entry, read_bibliography
from .citations import entry_names, letters, link
from .lookup import MOST_AT_ONCE, Lookup, Offline
from .matching import find_arxiv, find_doi, fits, guess_title, years
from .scans import read_scans
from .settle import settle

SAME_TITLE = 25  # letters; shorter titles are not enough to merge two references without an identifier
SAME_SCORE = 95  # percent; titles are printed with small differences
PREPRINTS = ("preprint", "posted-content")


@dataclass
class Report:
    papers: int = 0
    entries: int = 0
    works: int = 0
    found_online: int = 0
    to_check: int = 0  # works whose online details look wrong
    citations: int = 0
    problems: int = 0
    no_list: list = field(default_factory=list)  # papers without a readable reference list
    no_citations: list = field(default_factory=list)  # papers in which no citation was recognised
    not_looked_up: str = ""  # why, if a service could not be reached


def read_paper(path):
    """(reference list, DOI printed on the first page) of one PDF."""
    try:
        first = stored_text(path, 1)
        return read_bibliography(path), find_doi(first)
    except (OSError, pdfium.PdfiumError):
        return [], ""


def _add_scans(project, papers, paths, read, settings, log, say):
    """Read the lists of scanned papers with a reader. Slow, so the result is kept until the file changes."""
    question = lambda paper: f"scanned list:{paper['sha256']}"
    scans = {path: i for i, (paper, path) in enumerate(zip(papers, paths)) if paper["scanned"] and not read[i][0] and path.is_file()}
    new = [(path, papers[i]["pages"]) for path, i in scans.items() if project.get(question(papers[i])) is None]
    if new:
        say(f"Reading the reference lists of {len(new)} scanned papers")
        for path, entries in read_scans(new, settings, log).items():
            if entries:
                project.put(question(papers[scans[path]]), [[entry.label, entry.text] for entry in entries])
    for i in scans.values():
        read[i] = [Entry(*entry) for entry in project.get(question(papers[i])) or []], read[i][1]


def link_project(project, folder, *, online=True, lookup=None, progress=None, settings=None, log=None, stop=None):
    """Read the reference lists of all papers that have an introduction, and link everything. Can be repeated."""
    say = progress or (lambda message: None)
    settings = settings or Settings.load()
    papers = [paper for paper in project.papers() if paper["introduction"] or paper["edited"]]
    paths = [Path(folder) / paper["file"] for paper in papers]
    say(f"Reading the reference lists of {len(papers)} papers")
    processes = min(settings.threads(), len(papers) // 4)
    if processes > 1:  # PDFium can't be used by several threads
        with ProcessPoolExecutor(processes) as pool:
            read = list(pool.map(read_paper, paths))
    else:
        read = list(map(read_paper, paths))
    _add_scans(project, papers, paths, read, settings, log, say)

    report = Report(papers=len(papers))
    possible = set()  # entries that may be cited; they are looked up as well, because settling needs their details
    for paper, (entries, _) in zip(papers, read):
        sentences = link(project.text(paper["id"]), entries)  # read again, because the user may have edited it meanwhile
        project.save_references(paper["id"], entries, sentences)
        ids = [entry["id"] for entry in project.entries(paper["id"])]
        possible |= {ids[i] for sentence in sentences for citation in sentence.citations for i in citation.candidates}
        report.citations += sum(len(sentence.citations) for sentence in sentences)
        if not any(sentence.citations for sentence in sentences):
            report.no_citations.append(paper["file"])
        if not entries:
            report.no_list.append(paper["file"])

    items = _items(project, papers, [doi for _, doi in read])
    for item in items:
        item.cited = item.cited or item.entry_id in possible
    lookup = lookup or Lookup(project, stop=stop, email=settings.contact_email, online=online)
    try:
        _look_up(items, lookup, say)
    except Offline as error:
        report.not_looked_up = str(error)
        lookup.online = False  # still use every answer that was saved before
        _look_up(items, lookup, say)
    groups = _group(items)
    works = [_work(group) for group in groups]
    project.save_works(works)
    say("Settling unclear citations")
    settle(project, papers, paths, read, lookup, settings, log)
    report.problems = sum(paper["unclear"] for paper in project.overview())
    report.to_check = sum(bool(work["record"] and work["record"].get("check")) for work in works)
    report.entries = sum(item.entry_id is not None for item in items)
    report.works = len(groups)
    report.found_online = sum(any(item.record for item in group) for group in groups)
    return report


@dataclass
class Item:
    """Something that is a work: an entry of a reference list, or one of the collected papers."""
    text: str
    entry_id: int | None = None
    paper_id: int | None = None
    cited: bool = False
    doi: str = ""
    arxiv: str = ""
    record: dict | None = None


def _items(project, papers, dois):
    items = [
        Item(row["text"], entry_id=row["id"], cited=bool(row["cited"]), doi=find_doi(row["text"]), arxiv=find_arxiv(row["text"]))
        for row in project.entries()
    ]
    for paper, doi in zip(papers, dois):
        items.append(Item(paper["title"], paper_id=paper["id"], cited=True, doi=doi))
    return items


def _is_paper(record, item):
    """A collected paper has only its title to compare, so the title must be the same."""
    ours, theirs = letters(item.text), letters(record["title"])
    return len(ours) > 15 and len(theirs) > 15 and (ours.startswith(theirs) or theirs.startswith(ours) or ours == theirs)


def _look_up(items, lookup, say):
    known = {}  # (first author, year): records

    def add(records):
        for record in records:
            if record["authors"] and record["year"]:
                known.setdefault((letters(record["authors"][0][0]), record["year"]), []).append(record)

    def match_known():
        for item in items:
            if item.record or item.paper_id:
                continue
            printed = letters(item.text)
            near = {year + step for year in years(item.text) for step in range(-3, 4)}
            for (author, year), records in known.items():
                if year in near and author and author in printed:
                    item.record = next((record for record in records if fits(record, item.text)), None)
                    if item.record:
                        break

    say("Looking up the DOIs and arXiv numbers printed in the papers")
    by_doi = lookup.by_doi([item.doi for item in items])
    for item in items:
        record = by_doi.get(item.doi)
        if record and (_is_paper(record, item) if item.paper_id else fits(record, item.text, doi_printed=True)):
            item.record = record
    by_arxiv = lookup.by_arxiv([item.arxiv for item in items if not item.record])
    for item in items:
        record = by_arxiv.get(item.arxiv)
        if record and not item.record and fits(record, item.text, doi_printed=True):
            item.record = record

    say("Looking up the collected papers")
    for item in items:
        if item.paper_id and not item.record and item.text:
            item.record = next((record for record in lookup.search(item.text) if _is_paper(record, item)), None)
    add([*by_doi.values(), *by_arxiv.values()])
    add(lookup.by_doi(lookup.cited_by([item.record["doi"] for item in items if item.paper_id and item.record])).values())
    match_known()

    waiting = [item for item in items if item.cited and not item.record and len(item.text) > 30]
    done = 0
    with ThreadPoolExecutor(MOST_AT_ONCE) as pool:
        while done < len(waiting):
            say(f"Searching for cited works: {done} of {len(waiting)}")
            now = []  # as many as may be asked at the same time
            while done < len(waiting) and len(now) < lookup.crossref.at_once:
                if not waiting[done].record:
                    now.append(waiting[done])
                done += 1
            for item, records in zip(now, pool.map(lambda item: lookup.search(item.text), now)):
                item.record = item.record or next((record for record in records if fits(record, item.text)), None)
                if item.record:  # the same work in other papers needs no search of its own
                    for other in waiting[done:]:
                        if not other.record and fits(item.record, other.text):
                            other.record = item.record


def _group(items):
    """Put items that are the same work together."""
    groups, places = [], {}
    for item in items:
        keys = _keys(item)
        group = next((places[key] for key in keys if key in places), None)
        if group is None:
            group = []
            groups.append(group)
        group.append(item)
        for key in keys:
            places.setdefault(key, group)
    return _join_printed(_join_preprints(groups))


def _join_printed(groups):
    """Join references without a record to the group with nearly the same title, an author in common and the same year."""
    by_year, result = {}, []
    for group in sorted(groups, key=lambda group: _best_record(group) is None):  # known works first, so that the others can join them
        record, text = _best_record(group), group[0].text
        title = letters(record["title"] if record else guess_title(text))
        dates = [record["year"]] if record else years(text)[:1]
        if len(title) < SAME_TITLE or not dates or not dates[0]:
            result.append(group)
            continue
        near = [other for step in (0, -1, 1) for other in by_year.get(dates[0] + step, [])] if not record else []
        same = next((other for other_title, other in near if fuzz.ratio(title, other_title) >= SAME_SCORE and _share_author(group, other)), None)
        if same is not None:
            same.extend(group)
        else:
            result.append(group)
            by_year.setdefault(dates[0], []).append((title, group))
    return result


def _share_author(group, other):
    def first(some):
        record = _best_record(some)
        if record:
            return letters(record["authors"][0][0]) if record["authors"] else ""
        return (entry_names(Entry(None, some[0].text)) or [""])[0]

    a, b = first(group), first(other)
    return bool(a and a in letters(other[0].text[:200])) or bool(b and b in letters(group[0].text[:200]))


def _join_preprints(groups):
    """A preprint and its published version are one work. Two published versions, such as a conference and a journal paper, stay apart."""
    def name(record):
        return letters(record["title"]), letters(record["authors"][0][0]) if record["authors"] else ""

    published, rest = {}, []
    for group in groups:
        record = _best_record(group)
        if record and record["type"] not in PREPRINTS:
            key = name(record)
            if key not in published or record["year"] < _best_record(published[key])["year"]:
                published[key] = group
    for group in groups:
        record = _best_record(group)
        if record and record["type"] in PREPRINTS and name(record) in published:
            published[name(record)].extend(group)
        else:
            rest.append(group)
    return rest


def _best_record(group):
    records = [item.record for item in group if item.record]
    return next((r for r in records if r["type"] not in PREPRINTS), records[0] if records else None)


def _keys(item):
    """Two items with a key in common are the same work."""
    if item.record:
        return [("doi", item.record["doi"]) if item.record["doi"] else ("arxiv", item.record["arxiv"])]
    return [("printed", letters(item.text))]


def _work(group):
    """The details of a work. Without a record they stay as printed, and nothing is made up."""
    record = _best_record(group)
    if record and not record["authors"]:
        record = {**record, "check": "The online record has no authors."}
    return {
        "record": record, "text": max((item.text for item in group), key=len),
        "entries": [item.entry_id for item in group if item.entry_id], "papers": [item.paper_id for item in group if item.paper_id],
    }
