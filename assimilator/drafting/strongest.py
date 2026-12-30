"""Keeps only the strongest works behind each claim, because models like to pile up citations behind a general sentence.

A work is strong if the papers of the project say about it what the claim says. Works that another check has doubted, or
that the user has marked as wrong, go first; those that the user has marked as right stay. One work always stays.
"""
import re

from .check import TAG, cited, plain
from .original import places
from .support import OTHERS, OWN, WEIGHT, _alike, _words

AUTOMATIC, ALL = "auto", "all"
CHOICES = (AUTOMATIC, "1", "2", "3", ALL)
MOST = 3  # works behind one claim, with the automatic choice
NEAR = 0.9  # so strong, compared with the strongest, must the next one be
SECOND_HAND = 0.9  # a paper that only tells what another work found is weaker than that work
WORDS = 0.5  # equal words count half as much as the meaning. Of 152 citations marked by hand, both together told the right ones best from the others
LEAST_WORDS = 4  # of a claim: a shorter piece between two citations is read with its whole sentence


def claims_of(text):
    """[(begin and end of the brackets, claim, works, number of the sentence)]. The claim is the part of the sentence that the brackets stand behind."""
    found = []
    for number, (start, end) in enumerate(places(text)):
        sentence, at = text[start:end], 0
        for tag in TAG.finditer(sentence):
            piece = plain(sentence[at:tag.start()]).strip(" ,;.")
            found.append(((start + tag.start(), start + tag.end()), piece if len(_words(piece)) >= LEAST_WORDS else plain(sentence).strip(), cited(tag[0]), number))
            at = tag.end()
    return found


def _evidence(known, claim):
    """[(sentence, how much it counts)]"""
    own = [(known["own"][at], SECOND_HAND if cited(known["own"][at]) else 1.0) for at in _alike(known["own"], claim, OWN)]
    return own + [(known["others"][at], 1.0) for at in _alike(known["others"], claim, OTHERS)]


def strengths(pairs, about, likeness):
    """{(claim, work): from 0 to 1}. likeness: as in Closeness. If it gives None, only equal words are counted."""
    pairs = list(dict.fromkeys(pairs))
    known = {(claim, work): [(plain(text), factor) for text, factor in _evidence(about[work], claim)] if work in about else [] for claim, work in pairs}
    claims, texts = list(dict.fromkeys(claim for claim, _ in pairs)), list(dict.fromkeys(text for found in known.values() for text, _ in found))
    table = likeness(claims, texts) if texts else None
    row, column = {claim: at for at, claim in enumerate(claims)}, {text: at for at, text in enumerate(texts)}

    def one(claim, text):
        wanted = _words(claim)
        same = len(wanted & _words(text)) / (len(wanted) or 1)
        return (table[row[claim]][column[text]] + WORDS * same) / (1 + WORDS) if table else same

    return {(claim, work): max((factor * one(claim, text) for text, factor in known[claim, work]), default=0.0) for claim, work in pairs}


def keep(works, strength, choice, doubt=lambda work: 0, sure=frozenset()):
    """Those of the works that stay, in their old order. strength: of a work. doubt: the higher, the worse. sure: these always stay."""
    if choice == ALL or len(works) < 2:
        return works
    ranked = sorted(works, key=lambda work: (work not in sure, doubt(work), -strength(work)))
    most, best = MOST if choice == AUTOMATIC else int(choice), ranked[0]
    kept = {work for work in works if work in sure} | {best}
    for work in ranked[1:]:
        if len(kept) >= most:
            break
        if doubt(work) <= doubt(best) and (choice != AUTOMATIC or strength(work) >= NEAR * strength(best)):
            kept.add(work)
    return [work for work in works if work in kept]


def only_strongest(text, about, likeness, choice, doubt=lambda work, sentence: 0, sure=lambda work, sentence: False, skip=frozenset()):
    """The text with only the citations that stay. about: as in Material. doubt, sure: get a work and the sentence that cites it. skip: sentences that stay as they are."""
    spans = places(text)
    found = [(span, claim, works, text[slice(*spans[number])]) for span, claim, works, number in claims_of(text) if len(works) > 1]
    found = [one for one in found if one[3] not in skip]
    if choice == ALL or not found:
        return text
    strength = strengths([(claim, work) for _, claim, works, _ in found for work in works], about, likeness)
    for (start, end), claim, works, sentence in reversed(found):
        kept = keep(works, lambda work: strength[claim, work], choice, lambda work: doubt(work, sentence), {work for work in works if sure(work, sentence)})
        if kept != works:
            text = f"{text[:start]}[{', '.join(f'W{work}' for work in kept)}]{text[end:]}"
    return text


def fewer(text, problems, about, likeness, choice, marks):
    """The same for a finished draft, with the problems that are left. marks: {(work, sentence without citations): whether the user finds that it fits}"""
    doubts = {(one["work"], problem["text"]): WEIGHT[one["verdict"]] for problem in problems for one in problem.get("works", [])}

    def doubt(work, sentence):
        name = work, plain(sentence).strip()
        return 1 + max(WEIGHT.values()) if marks.get(name) is False else 0 if marks.get(name) else doubts.get(name, 0)

    new = only_strongest(text, about, likeness, choice, doubt, lambda work, sentence: marks.get((work, plain(sentence).strip())) is True)
    left = {}
    for start, end in places(new):
        left.setdefault(plain(new[start:end]).strip(), set()).update(cited(new[start:end]))
    return new, [one for problem in problems if (one := _still(problem, left.get(problem["text"])))]


def _still(problem, works):
    """The problem without the works that its sentence cites no more, or None if nothing is left of it."""
    if works is None:
        return problem
    if "works" in problem:
        kept = [one for one in problem["works"] if one["work"] in works]
        return {**problem, "works": kept} if kept else None
    if "wordings" in problem:
        return {**problem, "wordings": [{**one, "text": _only(one["text"], works)} for one in problem["wordings"]]}
    return problem


def _only(text, works):
    def trimmed(tag):
        kept = [work for work in cited(tag[0]) if work in works]
        return f"{tag[1]}[{', '.join(f'W{work}' for work in kept)}]" if kept else ""

    return re.sub(rf"(\s*)({TAG.pattern})", trimmed, text)
