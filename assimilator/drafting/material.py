"""What the model gets to read: the introductions, with every citation as the ID of a work, and the list of these works.

The IDs are those of the project, so that a citation in a draft always leads to one work. The numbers that the
papers print mean something else in each paper, so they are never passed on.
"""
import re
from dataclasses import dataclass, field

from .check import plain

BEFORE = 300  # letters: a longer sentence before a citing sentence is left out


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
    about: dict = field(default_factory=dict)  # for each work: {name, own: its own sentences, others: what papers that cite it say}

    sections: dict = field(default_factory=dict)  # for each collected paper, by the ID of its work: (its introduction, the works in it)

    @property
    def text(self):
        return f"{self.introductions}\n\n{self.list}"

    def only(self, papers):
        """The same text with only these papers and the works that they cite."""
        works = set(papers).union(*(self.sections[paper][1] for paper in papers))
        return _text([self.sections[paper][0] for paper in papers], {work: self.about[work]["name"] for work in works})


def _introductions(parts):
    return "# Introductions of the collected papers\n\n" + "\n\n".join(parts)


def _list(names):
    return "# Works that can be cited\n\n" + "\n".join(f"[W{number}] {names[number]}" for number in sorted(names))


def _text(parts, names):
    return f"{_introductions(parts)}\n\n{_list(names)}"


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
    sections, cited, own, sources, said, says = {}, set(), set(), [], {}, {}
    for paper_id in paper_ids:
        paper = project.paper(paper_id)
        paragraphs, here = {}, set()
        for sentence in project.sentences(paper_id):
            before = paragraphs.setdefault(sentence["paragraph"], [])
            text = with_ids(sentence)
            for work in {work for citation in sentence["citations"] if not citation["problem"] for work in citation["works"]}:
                here.add(work)
                says.setdefault(work, []).append(f"{before[-1]} {text}" if before and len(before[-1]) < BEFORE else text)  # words like "it" need the sentence before
            before.append(text)
        cited |= here
        if paper["work_id"] is None or not paragraphs:
            continue  # its references have not been read yet, so nothing in it could be cited correctly
        own.add(paper["work_id"])
        said[paper["work_id"]] = [sentence for sentences in paragraphs.values() for sentence in sentences if not sentence.startswith("#")]
        title = paper["title"] or paper["file"]
        sources += [Source(paper_id, title, bare) for sentences in paragraphs.values() for sentence in sentences if re.search(r"\w", bare := plain(sentence).strip()) and not bare.startswith("#")]
        sections[paper["work_id"]] = f"## [W{paper['work_id']}] {title}\n\n" + "\n\n".join(" ".join(sentences) for sentences in paragraphs.values()), here
    works = project.some_works(own | cited)
    about = {number: {"name": describe(work), "own": said.get(number, []), "others": says.get(number, [])} for number, work in works.items()}
    return Material(_introductions([text for text, _ in sections.values()]), _list({number: known["name"] for number, known in about.items()}), len(sections), len(works), sources, about, sections)
