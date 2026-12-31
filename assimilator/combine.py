"""Makes one project from papers of several, so that an introduction can bring their subjects together.

The papers, their reviews and their linked references are copied, not read again. Every work gets a new ID, because the
same ID means another work in each project, and works that several projects know are merged. The PDFs stay where they are.
"""
import json
from itertools import count
from pathlib import Path

from .drafting.check import cited
from .references.engine import Item, _group, _work
from .references.matching import find_arxiv, find_doi


def subjects(info):
    """[{name, folder}, ...] of a combined project; empty for others."""
    return json.loads(info.get("subjects", "[]"))


def split(info, file):
    """(name of the subject, folder, name of the file). In a combined project, the subject stands before the file name."""
    folders = {subject["name"]: subject["folder"] for subject in subjects(info)}
    subject, _, name = file.partition("/")
    return (subject, folders[subject], name) if name and subject in folders else (info.get("name", ""), info.get("folder", ""), file)


def pdf_path(info, file):
    _, folder, name = split(info, file)
    return Path(folder) / name


def behind(project, text, paper_ids):
    """The papers that a draft rests on: those that it cites, and as few others as mention the rest of its works."""
    wanted, mentions, chosen = set(cited(text)), {}, set()
    for paper_id in paper_ids:
        own = project.paper(paper_id)["work_id"]
        if own in wanted:
            chosen.add(paper_id)
        mentions[paper_id] = {work for sentence in project.sentences(paper_id) for citation in sentence["citations"] if not citation["problem"] for work in citation["works"]} | {own}
    left = wanted - set().union(*(mentions[paper_id] for paper_id in chosen))
    while left:
        best = max(paper_ids, key=lambda paper_id: len(mentions[paper_id] & left), default=None)
        if best is None or not mentions[best] & left:
            break  # a paper has been taken out since the draft was written
        chosen.add(best)
        left -= mentions[best]
    return [paper_id for paper_id in paper_ids if paper_id in chosen]


def combine(target, parts):
    """Fill an empty project. parts: [(project, IDs of its papers), ...]. A PDF that is in several projects is taken once."""
    names, seen = {}, set()  # {(name, folder): the name here}
    for project, paper_ids in parts:
        info, files = project.info(), {}
        for paper in project.overview():
            if paper["id"] not in paper_ids or (known := project.paper(paper["id"])["sha256"]) in seen:
                continue
            seen.add(known)
            subject, folder, file = split(info, paper["file"])
            if (subject, folder) not in names:
                plain = subject.replace("/", "-").replace("\\", "-").strip() or "Subject"
                names[subject, folder] = next(name for number in count(1) if (name := plain if number == 1 else f"{plain} {number}") not in names.values())
            files[paper["id"]] = f"{names[subject, folder]}/{file}"
        target.add_papers(project.rows_of(list(files)), files)
    _merge(target)
    target.set_info(subjects=json.dumps([{"name": name, "folder": folder} for (_, folder), name in names.items()], ensure_ascii=False))
    target.touch()


def _merge(project):
    """Join the works that are the same, by the rules for one project."""
    entries, papers = {}, {}
    for entry in project.entries():
        entries.setdefault(entry["work_id"], []).append(entry["id"])
    for paper in project.papers():
        papers.setdefault(paper["work_id"], []).append(paper["id"])
    items = [Item(work["text"], entry_id=work["id"], record=work["record"] or None, doi=find_doi(work["text"]), arxiv=find_arxiv(work["text"])) for work in project.works()]
    project.save_works([{**_work(group), "entries": [i for item in group for i in entries.get(item.entry_id, [])], "papers": [i for item in group for i in papers.get(item.entry_id, [])]}
                        for group in _group(items)])
