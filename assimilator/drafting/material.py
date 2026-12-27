"""What the model gets to read: the introductions, with every citation as the ID of a work, and the list of these works.

The IDs are those of the project, so that a citation in a draft always leads to one work. The numbers that the
papers print mean something else in each paper, so they are never passed on.
"""
import re
from dataclasses import dataclass, field

from .check import plain


@dataclass(frozen=True)
class Source:
    """A sentence of an introduction, to compare a draft with it."""
    paper: int
    title: str
    text: str


@dataclass
class Material:
    introductions: str
    list: str  # one line for each work
    papers: int
    works: int  # the works that can be cited, with the collected papers
    sentences: list = field(default_factory=list)  # a Source for each sentence

    @property
    def text(self):
        return f"{self.introductions}\n\n{self.list}"


def tag(works):
    return f"[{', '.join(f'W{work}' for work in dict.fromkeys(works))}]" if works else "[?]"


def with_ids(sentence):
    """The sentence with IDs in place of the printed citations. A citation that is not settled becomes [?]."""
    text, parts, at = sentence["text"], [], 0
    for citation in sentence["citations"]:
        found = text.find(citation["marker"], at)
        if found < 0:
            continue
        parts += [text[at:found], tag([] if citation["problem"] else citation["works"])]
        at = found + len(citation["marker"])
    return "".join(parts) + text[at:]


def describe(work):
    """One line about a work, enough to know what it is."""
    record = work["record"]
    if not record.get("title"):
        return work["text"]
    names = [family for family, _ in record.get("authors") or []]
    authors = f"{names[0]} et al." if len(names) > 2 else " and ".join(names)
    return ", ".join(str(part) for part in (authors, record["title"], record.get("container"), record.get("year")) if part)


def collect(project, paper_ids):
    """Collect the introductions of these papers. The papers themselves can be cited too."""
    parts, cited, own, sources = [], set(), set(), []
    for paper_id in paper_ids:
        paper = project.paper(paper_id)
        paragraphs = {}
        for sentence in project.sentences(paper_id):
            paragraphs.setdefault(sentence["paragraph"], []).append(with_ids(sentence))
            cited.update(work for citation in sentence["citations"] if not citation["problem"] for work in citation["works"])
        if paper["work_id"] is None or not paragraphs:
            continue  # its references have not been read yet, so nothing in it could be cited correctly
        own.add(paper["work_id"])
        title = paper["title"] or paper["file"]
        sources += [Source(paper_id, title, bare) for sentences in paragraphs.values() for sentence in sentences if re.search(r"\w", bare := plain(sentence).strip()) and not bare.startswith("#")]
        parts.append(f"## [W{paper['work_id']}] {title}\n\n" + "\n\n".join(" ".join(sentences) for sentences in paragraphs.values()))
    works = project.some_works(own | cited)
    lines = [f"[W{number}] {describe(works[number])}" for number in sorted(works)]
    return Material("# Introductions of the collected papers\n\n" + "\n\n".join(parts), "# Works that can be cited\n\n" + "\n".join(lines), len(parts), len(works), sources)
