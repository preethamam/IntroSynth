"""Keeps only the strongest works behind each claim, because models like to pile up citations behind a general sentence.

A work is strong if the papers of the project say about it what the claim says. Works that another check has doubted, or
that the user has marked as wrong, go first; those that the user has marked as right stay. One work always stays.
Then the whole text is looked at: a long introduction says a little about everything, so its paper would stand behind every
claim. Such a paper keeps the claims that it supports best and leaves the others to the works beside it.
"""
import re
from collections import Counter

from .check import TAG, cited, plain
from .original import places
from .support import OTHERS, OWN, WEIGHT, _alike, _words

AUTOMATIC, ALL = "auto", "all"
CHOICES = (AUTOMATIC, "1", "2", "3", ALL)
MOST = 3  # works behind one claim, with the automatic choice
NEAR = 0.9  # so strong, compared with the strongest, must the next one be
SECOND_HAND = 0.9  # a paper that only tells what another work found is weaker than that work
WORDS = 0.5  # equal words count half as much as the meaning. Of 152 citations marked by hand, both together told the right ones best from the others
OFTEN = 2  # a work may stand behind so many claims before others take its place; the user finds more too many
FAIR = 0.8  # so strong, compared with it, must a work beside it be to take its place
MOST_OFTEN = 3  # and at the very most behind so many, if no other work says the same; more are shown to the user
_MANY = r"(?:\w+[- ]){0,3}?(?:papers|studies|works|authors|groups|teams|articles|publications|reviews|surveys|researchers|investigations)"
SEVERAL = re.compile(rf"\b(?:(both|two)|(three)|(several|multiple|many|various|numerous|some|recent|other|these|most)) {_MANY}\b", re.I)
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


def least_of(claim):
    """How many works a claim needs by its own words: two for "both papers"."""
    found = SEVERAL.search(claim)
    return 1 if not found else 3 if found[2] else 2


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


def keep(works, strength, choice, doubt=lambda work: 0, sure=frozenset(), least=1):
    """Those of the works that stay, in their old order. strength: of a work. doubt: the higher, the worse. sure: these always stay. least: so many stay if there are, unless they are doubted more."""
    if choice == ALL or len(works) < 2:
        return works
    ranked = sorted(works, key=lambda work: (work not in sure, doubt(work), -strength(work)))
    most, best = max(least, MOST if choice == AUTOMATIC else int(choice)), ranked[0]
    kept = {work for work in works if work in sure} | {best}
    for work in ranked[1:]:
        if len(kept) >= most:
            break
        if doubt(work) <= doubt(best) and (choice != AUTOMATIC or len(kept) < least or strength(work) >= NEAR * strength(best)):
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


    def left(number, without=frozenset()):
        _, claim, works, sentence = found[number]
        return keep([work for work in works if work not in without], lambda work: strength[claim, work], choice, lambda work: doubt(work, sentence), {work for work in works if sure(work, sentence)}, least_of(claim))

    kept_now = {number: left(number) for number in range(len(found))}
    _balance(found, kept_now, left, strength, doubt, sure, Counter(work for sentence in _single(text, found, spans) for work in cited(sentence)))
    for number in reversed(range(len(found))):
        (start, end), claim, works, sentence = found[number]
        kept = kept_now[number]
        if kept != works:
            text = f"{text[:start]}[{', '.join(f'W{work}' for work in kept)}]{text[end:]}"
    return text


def _single(text, found, spans):
    """The sentences without the brackets that can still change."""
    for start, end in spans:
        sentence = text[start:end]
        for (first, last), *_ in reversed(found):
            if start <= first < end:
                sentence = sentence[:first - start] + sentence[last - start:]
        yield sentence


def _balance(found, kept, left, strength, doubt, sure, fixed):
    """Take a work that stands behind too many claims away from those that another work beside it supports too, the ones that it supports least first."""
    gone = {number: set() for number in kept}
    counts = lambda: fixed + Counter(work for works in kept.values() for work in works)
    for work, _ in counts().most_common():
        def ratio(number):
            """How strong the best of the others is, compared with this one. 0: none may take its place."""
            _, claim, works, sentence = found[number]
            others = [strength[claim, other] for other in works if other != work and other not in gone[number] and doubt(other, sentence) <= doubt(work, sentence)]
            return 0 if sure(work, sentence) or len(others) < least_of(claim) else max(others) / (strength[claim, work] or 1e-9)

        for number in sorted((number for number in kept if work in kept[number]), key=ratio, reverse=True):
            if counts()[work] <= OFTEN or ratio(number) < FAIR:
                break
            gone[number].add(work)
            kept[number] = left(number, gone[number])


def notes_on(text):
    """What the numbers of the citations show in a finished text. They are found anew each time, because every change of the text can settle them."""
    claims, notes = claims_of(text), []
    for (start, end), claim, works, number in claims:
        if len(works) < least_of(claim):
            sentence = next(text[first:last] for at, (first, last) in enumerate(places(text)) if at == number)
            if len(cited(sentence)) < least_of(claim):
                notes.append({"code": "count", "message": "These sentences speak of several papers but cite fewer. Add the missing ones, or change the words.", "text": plain(sentence).strip()})
    sentences = {number: set() for *_, number in claims}
    for _, _, works, number in claims:
        sentences[number].update(works)
    counts = Counter(work for works in sentences.values() for work in works)
    for work, count in counts.most_common():
        if count > max(MOST_OFTEN, 1.5 * (counts.total() - count) / max(1, len(counts) - 1)):  # with few works, each must stand in more places
            notes.append({"code": "often", "message": f"[W{work}] is cited in {count} sentences. No other paper of the project was found for them. One or two places are usual: look for another source, or join sentences.", "text": ""})
    return notes


def fewer(text, problems, about, likeness, choice, marks, spread=None):
    """The same for a finished draft, with the problems that are left. spread: finds other sources for works that are cited too often, see spread.py; it gets the text, doubt and sure. marks: {(work, sentence without citations): whether the user finds that it fits}"""
    doubts = {(one["work"], problem["text"]): WEIGHT[one["verdict"]] for problem in problems for one in problem.get("works", [])}

    def doubt(work, sentence):
        name = work, plain(sentence).strip()
        return 1 + max(WEIGHT.values()) if marks.get(name) is False else 0 if marks.get(name) else doubts.get(name, 0)

    def sure(work, sentence):
        return marks.get((work, plain(sentence).strip())) is True

    new, moved = only_strongest(text, about, likeness, choice, doubt, sure), {}
    if spread:
        new, notes = spread(new, doubt, sure)
        spans = places(new)
        moved = {plain(new[slice(*spans[number])]).strip(): note for number, note in notes.items()}
        problems = [_moved(problem, moved[problem["text"]]["taken"]) if problem["text"] in moved else problem for problem in problems if problem["code"] not in ("moved", "unsourced") or problem["text"] not in moved]
    left = {}
    for start, end in places(new):
        left.setdefault(plain(new[start:end]).strip(), set()).update(cited(new[start:end]))
    return new, [one for problem in problems if (one := _still(problem, left.get(problem["text"])))] + noted(moved)


def noted(moved):
    """The notes of spread as problems: {sentence without citations: note}"""
    return [{**{name: value for name, value in note.items() if name != "taken"}, "text": sentence} for sentence, note in moved.items()]


def _moved(problem, taken):
    """The problem with the new works also in the other wordings of its sentence."""
    if "wordings" not in problem:
        return problem
    now = lambda tag: f"[{', '.join(f'W{work}' for work in dict.fromkeys(taken.get(work) or work for work in cited(tag[0])))}]"
    return {**problem, "wordings": [{**one, "text": TAG.sub(now, one["text"])} for one in problem["wordings"]]}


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
