"""Settle citations that fit several references, so that the user has to look only at those that stay unclear.

The evidence, best first: the links in the PDF, the first author's full name, and what the sentence says compared
with the titles and abstracts of the works. Each settled citation keeps a note that says why.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass, field

import pypdfium2 as pdfium

from .citations import YEAR, letters, link, surnames
from .judge import MODEL, score
from .pdf_links import PdfLinks

# Measured with 935 clear citations, each offered with the most similar other reference: 148 of the 149 that passed the margin were right.
MODEL_WEIGHT, WORD_WEIGHT, MARGIN = 0.176, 0.069, 3.0
ABSTRACT = 1500  # characters
COMMON = set(
    "the and for with that this from are was were has have been its their which these those can not but also using used use based method methods "
    "approach proposed propose paper study studies results show new such more than into between other over both under most some our they who being "
    "while however where when then had may all one two three first second each via per et al".split())
ENDINGS = ("ization", "isation", "ations", "ation", "ments", "ment", "ings", "ing", "ers", "ies", "ed", "es", "er", "al", "s", "e", "y")


@dataclass
class Settled:
    """The new state of one citation."""
    sentence: str
    marker: str
    entries: list  # positions in the reference list
    note: str
    problem: str  # what is still unclear


@dataclass
class Question:
    """One part of a citation that fits several references."""
    part: object
    clause: str
    works: list = field(default_factory=list)  # the record of each candidate
    answer: int | None = None
    note: str = ""


def settle(project, papers, paths, read, lookup, settings, log=None):
    """Settle what can be settled in all papers, and save it."""
    waiting = []  # (paper, citations, [(sentence, citation, questions)])
    for paper, path, (entries, _) in zip(papers, paths, read):
        sentences = link(project.text(paper["id"]), entries)
        citations = [(sentence.text, citation, start) for sentence in sentences for citation, start in places(sentence)]
        unclear = [(text, citation, [Question(part, clause(text, citation, start, sentences)) for part in citation.open], start)
                   for text, citation, start in citations if citation.open]
        if unclear:
            _by_link(path, entries, citations, unclear)
        waiting.append((paper, entries, unclear))

    asked = []
    for paper, entries, unclear in waiting:
        if unclear:
            ids = [entry["work_id"] for entry in project.entries(paper["id"])]
            works = project.some_works({work for work in ids if work})
            for _, _, questions, _ in unclear:
                for question in questions:
                    if question.answer is None and len(question.part.candidates) > 1:
                        question.works = [works[ids[i]]["record"] if ids[i] in works else {} for i in question.part.candidates]
                        _by_full_name(question)
                        if question.answer is None and all(record.get("title") for record in question.works):
                            asked.append(question)
    if asked:
        abstracts = lookup.abstracts([record["doi"] for question in asked for record in question.works])
        _by_meaning(asked, abstracts, project, settings if lookup.online else None, log)

    for paper, entries, unclear in waiting:
        project.save_settled(paper["id"], entries, [_result(text, citation, questions) for text, citation, questions, _ in unclear if any(q.answer is not None for q in questions)])
        if unclear:
            project.save_references(paper["id"], entries, link(project.text(paper["id"]), entries))


def places(sentence):
    """Each citation of a sentence with its position in the text."""
    at = 0
    for citation in sentence.citations:
        found = sentence.text.find(citation.marker, at)
        at = found + len(citation.marker) if found >= 0 else at
        yield citation, max(found, 0)


def clause(text, citation, start, sentences):
    """The words that belong to a citation: those before "(Kim, 2019)" or after "Kim (2019)", up to the next citation."""
    sentence = next(sentence for sentence in sentences if any(other is citation for other in sentence.citations))
    spans = [(place, place + len(other.marker)) for other, place in places(sentence)]
    before = text[max([b for _, b in spans if b <= start], default=0):start]
    end = start + len(citation.marker)
    after = text[end:min([a for a, _ in spans if a >= end], default=len(text))]
    name_first = bool(re.match(rf"[^\W\d_].*[(\[]{YEAR}", citation.marker)) or not re.search(r"\w{3}", before)
    part = re.sub(r"\s+", " ", after if name_first else before).strip(" ,.;")
    if len(re.findall(r"\w{4,}", part)) >= 3:
        return part
    for a, b in reversed(spans):
        text = text[:a] + text[b:]
    return re.sub(r"\s+", " ", text).strip()


def _result(text, citation, questions):
    entries, notes, problems = list(citation.entries), [citation.note] if citation.note else [], []
    for question in questions:
        if question.answer is None:
            problems.append(question.part.problem)
        else:
            entries += [question.answer] if question.answer not in entries else []
            notes.append(question.note)
    return Settled(text, citation.marker, entries, "; ".join(dict.fromkeys(notes)), "; ".join(problems))


def _by_link(path, entries, citations, unclear):
    try:
        links = PdfLinks(path, entries)
    except (OSError, pdfium.PdfiumError):
        return
    if not links.pages:
        return
    known = [(links.targets(text, citation.marker, start), citation.entries[0]) for text, citation, start in citations if len(citation.entries) == 1 and not citation.problem]
    if not links.check(known):
        return
    for text, citation, questions, start in unclear:
        for question in questions:
            targets = links.targets(text, citation.marker, start, question.part.year)
            for options in (question.part.candidates, range(len(entries))):  # a wrong year or name can hide the right one
                found = [i for i in options if links.leads_to(targets, i)]
                if found:
                    break
            if len(found) == 1:
                question.answer, question.note = found[0], "The link in the PDF leads to this reference"


def _by_full_name(question):
    """"Hancheng Zhang et al." can only be the work whose first author is Hancheng Zhang."""
    words = [letters(name) for name in surnames(question.part.names)]
    authors = [record["authors"][0] if record.get("authors") else ["", ""] for record in question.works]
    same = [i for i, (family, given) in enumerate(authors) if len(letters(given)) > 2 and (letters(given), letters(family)) in zip(words, words[1:])]
    if len(same) == 1:
        question.answer, question.note = question.part.candidates[same[0]], "The full name of the first author agrees"


def _by_meaning(questions, abstracts, project, settings, log):
    works = [[(record["title"], abstracts.get(record["doi"], "")[:ABSTRACT]) for record in question.works] for question in questions]
    pairs = [[question.clause, f"{title}. {abstract}".strip()] for question, some in zip(questions, works) for title, abstract in some]
    key = lambda pair: f"fit:{MODEL}:{pair[0]}|{pair[1]}"
    new = [pair for pair in pairs if project.get(key(pair)) is None]
    if new and settings:
        for pair, value in zip(new, score(new, settings, log) or []):
            project.put(key(pair), value)
    weight = word_weights(project)
    for question, some in zip(questions, works):
        scores = [project.get(key([question.clause, f"{title}. {abstract}".strip()])) for title, abstract in some]
        if None in scores:
            continue
        best = choose(question.clause, some, scores, weight)
        if best is not None:
            question.answer = question.part.candidates[best]
            question.note = "Best fit of the sentence with the titles" + (" and abstracts" if any(abstract for _, abstract in some) else "") + " of the possible references"


def choose(sentence, works, scores, weight):
    """The work, a (title, abstract), that fits a sentence clearly better than the others, or None."""
    said = terms(sentence)
    complete = all(abstract for _, abstract in works)  # a longer text has more words in common, so compare like with like
    shared = [sum(weight(term) for term in said & terms(f"{title} . {abstract if complete else ''}")) for title, abstract in works]
    total = [MODEL_WEIGHT * a + WORD_WEIGHT * b for a, b in zip(scores, shared)]
    order = sorted(range(len(works)), key=lambda i: -total[i])
    return order[0] if total[order[0]] - total[order[1]] >= MARGIN else None


def terms(text):
    """The word stems of a text. "data set" also counts as "dataset"."""
    words = re.findall(r"[a-z][a-z0-9]+|\d[a-z]+", re.sub(r"\$[^$]*\$|<[^>]+>", " ", text).lower().replace("-", " ").replace("\u2010", " "))
    single = {_stem(word) for word in words if word not in COMMON}
    return single | {_stem(a + b) for a, b in zip(words, words[1:]) if a not in COMMON and b not in COMMON}


def _stem(word):
    return next((word[:-len(end)] for end in ENDINGS if word.endswith(end) and len(word) - len(end) >= 4), word)


def word_weights(project):
    """A function that gives rare words more weight than words that many sentences and titles of the project have."""
    texts = [work["record"].get("title") or work["text"] for work in project.works()]
    texts += [text for paper in project.papers() for text in re.split(r"(?<=[.!?])\s+", project.text(paper["id"])) if text]
    count = Counter(term for text in texts for term in terms(text))
    return lambda term: math.log((len(texts) + 1) / (count[term] + 0.5))
