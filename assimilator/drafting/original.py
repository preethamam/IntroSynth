"""Makes sure that a draft is original: finds sentences that copy a source or follow it too closely, has them rewritten, and checks again.

For each such sentence the model makes several proposals, and it is told which ones failed. One is taken only if it is no
longer too close (or at least no longer copied), cites the same works, has the same numbers and, in the judgement of the model, still says the same. What is still
too close after the last round is shown to the user.
"""
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

from ..references.citations import split_sentences
from .check import COPIED, OTHER_CITATION, TAG, cited, copied, plain, words_of
from .estimate import PROPOSALS, REWRITE_READS, ROUNDS, rewrite_words, tokens

CLOSE = 0.4  # in a test, every sentence with only swapped words scored more, and every sentence written anew scored less
CAREFUL = re.compile(r"\b(?:may|might|can|could|often|usually|typically|frequently|generally|commonly|sometimes|partly|likely|potential(?:ly)?|possibl[ey]|risks?|tends?|tendency|prone|report(?:s|ed|edly)|suggest(?:s|ed)?|appears?|seems?|some|not always)\b", re.I)
PERHAPS = re.compile(r"\b(?:may|might|can|could|sometimes|likely|potential(?:ly)?|possib\w+|risk\w*|prone|vulnerable|susceptib\w+|tend\w*|capab\w+|able|ability|enabl\w+|allow\w*|not always)\b", re.I)
OWN = re.compile(r"\b(?:we|our|ours|us)\b", re.I)
ESPECIALLY = re.compile(r"\b(?:especially|particularly|in particular|notably|above all|most of all|mainly|primarily)\b", re.I)
ESPECIALLY_FOR = re.compile(ESPECIALLY.pattern + r"(?= (?:for|in|when|if|on|with|where|under|at)\b)", re.I)  # "particularly good" is only emphasis
LONGER = 1.25  # a user who reviewed 52 new sentences refused nearly all that were longer than this, as roundabout
SUBJECT_WORDS, SUBJECT_LEAST, SUBJECT_SHARE = 3, 20, 0.75  # how many words can be the subject of the papers, how often they must at least be used, also compared with the most used one
COMMON = frozenset("""about after also among approach approaches based been before being between both could data dataset datasets different does during each first from have high however into like many method methods model models more most only other over paper papers proposed research result results several should show shown some study studies such than that their them then there these they this those through thus time used using various very well were what when where which while will with within work works would""".split())
ROUNDS_HERE = 6  # with a model on this computer, which costs nothing
TOGETHER_HERE = 3  # sentences in one question to it: with more, a small model does worse
JUDGED = 3  # proposals for each sentence whose meaning is compared in one round, the best first; with an online model only one
MESSAGES = {
    "copied": "These sentences copy words from one of your papers. Write them in your own way.",
    "close": "These sentences follow a sentence of your papers too closely. Write them in your own way.",
    "rewritten": "These sentences were too close to one of your papers, so the app had them written anew. Compare them with the old wording.",
    "unchecked": f"The app could look only for {COPIED} or more equal words in a row, not for sentences with swapped or moved words, because the program for the full check does not work on this computer.",
}


class Case(NamedTuple):
    """A sentence to rewrite."""
    number: int
    sentence: str  # as the model wrote it at first, so that the meaning can't drift from round to round
    source: str
    before: str = ""  # the sentence before it
    tried: tuple = ()  # the last proposals that failed: (proposal, why it is not usable, or "" if it was still too close, the words that match the source)
    copied: str = ""  # the words in a row that also stand in a source
    matching: str = ""  # the words that have the same meaning in the source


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
    """For each sentence None, or what is wrong: {code, score, source, copied if words are, or the matching words}. Also tells whether the full check worked."""
    compared = closeness.compare([plain(sentence) for sentence in sentences])
    results = []
    for number, sentence in enumerate(sentences):
        score, source, matching = compared[number] if compared else (0.0, None, [])
        if same := copied(sentence, material.introductions):
            results.append({"code": "copied", "score": 1.0 + max(len(words_of(passage)) for passage in same), "source": _source_of(same[0], material.sentences), "copied": same[0]})
        else:
            results.append({"code": "close", "score": score, "source": source, "matching": ", ".join(matching)} if score >= CLOSE else None)
    return results, compared is not None


def examine_proposals(proposals, material, closeness):
    """The same for new sentences. A proposal can be two sentences: each is examined on its own, because a long one could hide a close one."""
    pieces = [[text, *(own if len(own) > 1 else [])] for text in proposals for own in [[text[start:end] for start, end in places(text)]]]
    found = iter(examine([piece for own in pieces for piece in own], material, closeness)[0])
    return [max((problem for problem in [next(found) for _ in own] if problem), key=lambda problem: problem["score"], default=None) for own in pieces]


def _numbers(text):
    return sorted(set(re.findall(r"\d+(?:[.,]\d+)*", plain(text))))


def _brackets(text):
    return sorted({tuple(sorted(cited(tag))) for tag in TAG.findall(text)})


def _careful(old, new):
    """The careful words of the old sentence ("may", "is reported to") if the new one has none. "Often" is more than "may"."""
    return next((found[0] for careful in (CAREFUL, PERHAPS) if (found := careful.search(plain(old))) and not careful.search(plain(new))), "")


def subject_of(text):
    """The words that the collected papers are mainly about, such as "crack", without their endings. A new sentence must keep them: a model that looks for other words writes "fissure"."""
    counts = Counter(re.sub(r"(?:e?s|e)$", "", word) for word in re.findall(r"[a-z]{4,}", plain(text).lower()) if word not in COMMON)
    most = counts.most_common(SUBJECT_WORDS)
    return [word for word, count in most if count >= max(SUBJECT_LEAST, most[0][1] * SUBJECT_SHARE)]


def _lost_term(new, old, subject):
    """A standard name in the old sentence that the new one does not have: an abbreviation or a word of the subject."""
    old, new = plain(old), plain(new)
    for short in dict.fromkeys(re.findall(r"\b[A-Z]{2,}(?=s?\b)", old)):
        full = re.search(rf"([A-Za-z-]+\s+[A-Za-z-]+)\s*\({short}s?\)", old)  # the end of the name before "(GANs)"
        begins = "".join(word[0] for word in re.findall(r"[A-Za-z]+", new)).upper()
        if not re.search(rf"\b{short}s?\b", new) and short not in begins and not (full and full[1].rstrip("s").lower() in new.lower()):
            return short
    return next((word for word in subject if re.search(rf"\b{word}", old, re.I) and not re.search(rf"\b{word}", new, re.I)), "")


def fault(new, old, subject=()):
    """What makes a new sentence unusable, in words that the model gets, or "". It must keep the numbers, the care and the citations of the old one.
    subject: words that must stay, from subject_of.
    Works that stood behind different claims may not come together in one bracket."""
    if not plain(new).strip():
        return "There is no sentence."
    if set(cited(new)) != set(cited(old)) or re.search(r"\[\s*\??\s*\]", new) or OTHER_CITATION.search(re.sub(r"\[[^\]]*\]", "", new)):
        return "It does not have exactly the same citations."
    if new.lstrip().startswith("["):
        return "It begins with a citation, which must stand behind its claim."
    if _brackets(new) != _brackets(old):
        return "The citations " + " and ".join(TAG.findall(old)) + " must stay in separate brackets, each behind its own claim."
    if _numbers(new) != _numbers(old):
        return "It does not have exactly the same numbers."
    if word := _careful(old, new):
        return f'It is surer than the old sentence, which says "{word}".'
    if bool(OWN.search(plain(new))) != bool(OWN.search(plain(old))):
        return "It must say as the old sentence does whether it is about the authors' own work (\"we\", \"our\")."
    if (word := ESPECIALLY_FOR.search(plain(old))) and not ESPECIALLY.search(plain(new)):
        return f'The old sentence says "{word[0]}", so its claim is wider than this one.'
    if word := _lost_term(new, old, subject):
        return f'It does not name "{word}", the standard term. Keep the term and change other words.'
    return "It is too long and roundabout. Say it directly." if len(plain(new).split()) > LONGER * len(plain(old).split()) + 3 else ""


def acceptable(new, old, subject=()):
    return not fault(new, old, subject)


def _choose(wrong, cases, words):
    """The worst sentences first, as many as the planned cost allows. words: of the draft, or None if there is no cost."""
    ordered = [cases[number] for number in sorted(wrong, key=lambda number: -wrong[number]["score"])]
    if words is None:
        return ordered
    chosen, room, reads = [], rewrite_words(words), REWRITE_READS // 2  # the other half is for the instructions
    for case in ordered:
        room -= len(case.sentence.split())
        reads -= tokens(" ".join((case.sentence, case.source, case.before, case.matching, *(part for one in case.tried for part in one))))
        if room < 0 or reads < 0:
            break
        chosen.append(case)
    return chosen


def make_original(text, material, closeness, words, rewrite, notes=None, skip=frozenset(), same=None):
    """Give the text and the problems that are left.

    words: of the draft, which limits how much is rewritten, or None if the model costs nothing.
    rewrite: gets a list of Case and gives {number: [proposal, ...]}, or None to end.
    notes: what is already known about sentences, {sentence: problem}. They stay with their sentences when these are rewritten.
    skip: sentences that were checked before.
    same: gets [(old sentence, new sentence)] and gives for each (whether they say the same, what differs), or None if it could not be judged."""
    subject, spans = subject_of(material.introductions), places(text)
    sentences = [text[start:end] for start, end in spans]
    noted = {number: (notes or {})[sentence] for number, sentence in enumerate(sentences) if sentence in (notes or {})}
    fresh = [number for number, sentence in enumerate(sentences) if sentence not in skip]
    found, full = examine([sentences[number] for number in fresh], material, closeness) if fresh or not skip else ([], True)
    wrong, changed = {number: problem for number, problem in zip(fresh, found) if problem}, set()

    def source_of(problem):
        return material.sentences[problem["source"]].text if problem["source"] is not None else ""

    cases = {number: Case(number, sentences[number], source_of(problem), sentences[number - 1] if number else "", copied=problem.get("copied", ""), matching=problem.get("matching", "")) for number, problem in wrong.items()}

    def ask(chosen):
        """The usable proposals, {number: [proposal, ...]}, or None if nothing more can be asked."""
        size = TOGETHER_HERE if words is None else max(1, len(chosen))
        with ThreadPoolExecutor(4) as threads:
            answers = [answer for answer in threads.map(rewrite, [chosen[at:at + size] for at in range(0, len(chosen), size)]) if answer is not None]
        if not answers:
            return None
        given = {number: texts for answer in answers for number, texts in answer.items()}
        return {case.number: list(dict.fromkeys(new.strip() if cited(case.sentence) else plain(new).strip() for new in given.get(case.number, []))) for case in chosen}  # a small model adds citations to a sentence that has none

    for _ in range(ROUNDS_HERE if words is None else ROUNDS):
        chosen = _choose(wrong, cases, words)
        proposals = ask(chosen) if chosen else None
        if proposals is None:
            break
        listed, better = [], {}

        def failed(number, new, why, matching=""):
            cases[number] = cases[number]._replace(tried=(*cases[number].tried, (new, why, matching))[-PROPOSALS:])

        for number, texts in proposals.items():
            for new in texts:
                if why := fault(new, cases[number].sentence, subject):
                    failed(number, new, why)
                else:
                    listed.append((number, new))
        for (number, new), problem in zip(listed, examine_proposals([new for _, new in listed], material, closeness)):
            if problem:
                failed(number, new, "", problem.get("matching") or problem.get("copied", ""))
            if problem is None or problem["code"] == "close" and wrong[number]["code"] == "copied":  # one that is only a little further from the source gains nothing, and may say it worse
                better.setdefault(number, []).append((problem["score"] if problem else 0.0, new, problem))
        for place in range(JUDGED if words is None else 1):
            asked = [(number, *sorted(found, key=lambda one: one[0])[place][1:]) for number, found in better.items() if len(found) > place]
            agreed = same([(cases[number].sentence, new) for number, new, _ in asked]) if same and asked else [None] * len(asked)
            for (number, new, problem), verdict in zip(asked, agreed):
                if verdict and not verdict[0]:
                    failed(number, new, verdict[1] or "It says something else.")
                    continue
                del better[number]
                sentences[number] = new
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
        return {"code": code, "message": MESSAGES[code], "text": plain(sentences[number]).strip(), **({"before": plain(cases[number].sentence).strip()} if number in changed else {}), **({"source": {"paper": source.paper, "title": source.title, "text": source.text}} if source else {}), **({"score": wrong[number]["score"]} if number in wrong else {})}

    problems = [{**note, "text": plain(sentences[number]).strip()} for number, note in sorted(noted.items(), key=lambda item: item[1]["code"] != "support")]  # what the user must do comes first
    problems += [report(wrong[number]["code"], number, wrong[number]["source"]) for number in sorted(wrong)]
    known = " ".join(" ".join(words_of(sentences[number])) for number in {*wrong, *range(len(sentences))} - (set(fresh) - set(wrong)))
    problems += [{"code": "copied", "message": MESSAGES["copied"], "text": passage} for passage in copied(text, material.introductions) if " ".join(words_of(passage)) not in known]
    problems += [report("rewritten", number) for number in sorted(changed - set(wrong))]
    if not full and spans:
        problems.append({"code": "unchecked", "message": MESSAGES["unchecked"], "text": ""})
    return text, problems
