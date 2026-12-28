"""Makes sure that a draft is original: finds sentences that copy a source or follow it too closely, has them rewritten, and checks again.

A new sentence is taken only if it is better, cites the same works and has the same numbers. What is still too close is shown to the user.
"""
import re

from ..references.citations import split_sentences
from .check import COPIED, OTHER_CITATION, cited, copied, plain, words_of
from .estimate import REWRITE_READS, ROUNDS, rewrite_words, tokens

CLOSE = 0.4  # in a test, every sentence with only swapped words scored more, and every sentence written anew scored less
MESSAGES = {
    "copied": "These sentences copy words from one of your papers. Write them in your own way.",
    "close": "These sentences follow a sentence of your papers too closely. Write them in your own way.",
    "rewritten": "These sentences were too close to one of your papers, so the app had them written anew. Check that they still say what the source says.",
    "unchecked": f"The app could look only for {COPIED} or more equal words in a row, not for sentences with swapped or moved words, because the program for the full check does not work on this computer.",
}


def places(text):
    """Where each sentence begins and ends. Headings are left out."""
    found, at = [], 0
    for paragraph in re.split(r"\n+", text):
        for sentence in [] if paragraph.lstrip().startswith("#") else split_sentences(paragraph):
            start = text.index(sentence, at)
            at = start + len(sentence)
            found.append((start, at))
    return found


def _source_of(passage, sources):
    """The source sentence that has these words."""
    wanted = f" {' '.join(words_of(passage)[:COPIED])} "
    return next((number for number, source in enumerate(sources) if wanted in f" {' '.join(words_of(source.text))} "), None)


def examine(sentences, material, closeness):
    """For each sentence None, or what is wrong: {code, score, source}. Also tells whether the full check worked."""
    compared = closeness.compare([plain(sentence) for sentence in sentences])
    results = []
    for number, sentence in enumerate(sentences):
        score, source = compared[number] if compared else (0.0, None)
        if same := copied(sentence, material.introductions):
            results.append({"code": "copied", "score": 1.0 + max(len(words_of(passage)) for passage in same), "source": _source_of(same[0], material.sentences)})
        else:
            results.append({"code": "close", "score": score, "source": source} if score >= CLOSE else None)
    return results, compared is not None


def _numbers(text):
    return sorted(set(re.findall(r"\d+(?:[.,]\d+)*", plain(text))))


def acceptable(new, old):
    """Whether the new sentence keeps the citations and the numbers of the old one."""
    return (bool(plain(new).strip()) and set(cited(new)) == set(cited(old)) and _numbers(new) == _numbers(old)
            and "[?]" not in new and not OTHER_CITATION.search(re.sub(r"\[[^\]]*\]", "", new)) and len(new.split()) <= 2 * len(old.split()) + 10)


def _choose(wrong, sentences, material, words):
    """The worst sentences first, as many as the planned cost allows."""
    chosen, room, reads = [], rewrite_words(words), REWRITE_READS // 2  # the other half is for the instructions
    for number in sorted(wrong, key=lambda number: -wrong[number]["score"]):
        source = material.sentences[wrong[number]["source"]].text if wrong[number]["source"] is not None else ""
        room -= len(sentences[number].split())
        reads -= tokens(sentences[number] + source)
        if room < 0 or reads < 0:
            break
        chosen.append((number, sentences[number], source))
    return chosen


def make_original(text, material, closeness, words, rewrite, notes=None, skip=frozenset()):
    """Give the text and the problems that are left. rewrite: gets [(number, sentence, source)] and gives {number: new sentence}, or None to end.

    notes: what is already known about sentences, {sentence: problem}. They stay with their sentences when these are rewritten.
    skip: sentences that were checked before."""
    spans = places(text)
    sentences = [text[start:end] for start, end in spans]
    noted = {number: (notes or {})[sentence] for number, sentence in enumerate(sentences) if sentence in (notes or {})}
    fresh = [number for number, sentence in enumerate(sentences) if sentence not in skip]
    found, full = examine([sentences[number] for number in fresh], material, closeness) if fresh or not skip else ([], True)
    wrong, changed = {number: problem for number, problem in zip(fresh, found) if problem}, set()
    for _ in range(ROUNDS):
        chosen = _choose(wrong, sentences, material, words)
        answers = rewrite(chosen) if chosen else None
        if answers is None:
            break
        new = {number: answers[number].strip() for number, old, _ in chosen if number in answers and acceptable(answers[number], old)}
        for number, problem in zip(new, examine(list(new.values()), material, closeness)[0]):
            if problem is None or problem["score"] < wrong[number]["score"]:
                sentences[number] = new[number]
                changed.add(number)
                if problem is None:
                    del wrong[number]
                else:
                    wrong[number] = problem

    parts, at = [], 0
    for (start, end), sentence in zip(spans, sentences):
        parts += [text[at:start], sentence]
        at = end
    text = "".join(parts) + text[at:]

    def report(code, number, source=None):
        source = None if source is None else material.sentences[source]
        return {"code": code, "message": MESSAGES[code], "text": plain(sentences[number]).strip(), **({"source": {"paper": source.paper, "title": source.title, "text": source.text}} if source else {})}

    problems = [{**note, "text": plain(sentences[number]).strip()} for number, note in sorted(noted.items(), key=lambda item: item[1]["code"] != "support")]  # what the user must do comes first
    problems += [report(wrong[number]["code"], number, wrong[number]["source"]) for number in sorted(wrong)]
    known = " ".join(" ".join(words_of(sentences[number])) for number in {*wrong, *range(len(sentences))} - (set(fresh) - set(wrong)))
    problems += [{"code": "copied", "message": MESSAGES["copied"], "text": passage} for passage in copied(text, material.introductions) if " ".join(words_of(passage)) not in known]
    problems += [report("rewritten", number) for number in sorted(changed - set(wrong))]
    if not full and spans:
        problems.append({"code": "unchecked", "message": MESSAGES["unchecked"], "text": ""})
    return text, problems
