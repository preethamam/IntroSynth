"""Helps the user to go on with a draft: other wordings to choose from for sentences that are still too close to a paper, and questions to think about.

The user chooses, the app only offers. A wording is offered only if it is not close to a paper, has the same citations and numbers
and, in the judgement of the model, says the same. For a sentence that is close itself, often because of its technical terms, it may
also be a little close, or less close than the sentence; then it is marked. A copied one is never offered.
"""
import re
from concurrent.futures import ThreadPoolExecutor

from .check import OTHER_CITATION, TAG, cited, clean, copied, plain
from .original import CLOSE, MESSAGES, Case, examine, examine_proposals, fault, places, subject_of
from .prompts import QUESTIONS, TONES, read_wordings, wording_messages

TOO_CLOSE = ("close", "copied")
STEPS = (0.5, 0.65)  # from here on, a sentence is close, and very close; below, it is a little close
CHOSEN = {"code": "chosen", "message": "You chose another wording for these sentences."}  # shown only at the sentence, because there is nothing left to do
MOST = 6  # sentences that get wordings at a time
ROUNDS_HERE, ROUNDS_ONLINE = 5, 1
TRIES = 4  # failed proposals of one tone that the model sees again
QUESTIONS_MOST = 5


def level(code, score):
    """How close a sentence is: 0 no longer, 1 a little, 2 close, 3 very close. None: this is not about closeness."""
    if code in ("rewritten", "chosen"):
        return 0
    if code not in TOO_CLOSE:
        return None
    if code == "copied":
        return 3
    return 2 if score is None else 1 + sum(score >= step for step in STEPS)  # older drafts have no score


def sentence_of(text, claim):
    """Where the sentence begins and ends that reads so without its citations, and its number, or None."""
    return next(((number, span) for number, span in enumerate(places(text)) if plain(text[slice(*span)]).strip() == claim), None) if claim else None


def without_wordings(text, problems):
    """The sentences that are too close and have no wordings to choose from yet, the closest first."""
    found = [problem for problem in problems if problem["code"] in TOO_CLOSE and "wordings" not in problem and sentence_of(text, problem["text"])]
    return sorted(found, key=lambda problem: -(problem.get("score") or 0.5 + (problem["code"] == "copied")))[:MOST]


def incomplete(text, problems):
    """[(coloured sentence, tone)] without a wording that nobody has looked for yet, the closest sentences first."""
    found = [problem for problem in problems if level(problem["code"], None) is not None and sentence_of(text, problem["text"])]
    found.sort(key=lambda problem: -level(problem["code"], problem.get("score")))
    return list(dict.fromkeys((problem["text"], tone) for problem in found for tone in TONES if tone not in problem.get("asked", {}) and all(one["tone"] != tone for one in problem.get("wordings", []))))


def wanted_of(text, problems, claim=None):
    """The problems whose sentences get wordings. claim: only this sentence, also if it has some already or is not close any more."""
    if claim is None:
        return without_wordings(text, problems)
    return [problem for problem in problems if problem["text"] == claim and level(problem["code"], None) is not None and sentence_of(text, claim)][:1]


def suggest(text, problems, material, closeness, ask, same, here, claim=None, reasons=None, tones=tuple(TONES), publish=None, preview=lambda claim, tone, new: None):
    """{sentence without its citations: [{tone, text, code, score}, ...]}, up to one wording for each tone, with those that the sentence had.

    ask: gets messages and a number of words and gives the answer, or None. same: as in make_original. here: the model costs nothing.
    reasons: gets {sentence: {tone that is still missing: "close" or "meaning", whatever its last proposal failed by}}. tones: only these. publish: gets each wording at once, as {sentence: [wording]}. preview: gets a wording that is original while its meaning is still being checked, then None."""
    wanted, spans = wanted_of(text, problems, claim), places(text)
    sentences = [text[start:end] for start, end in spans]
    numbers = [sentence_of(text, problem["text"])[0] for problem in wanted]
    if not numbers:
        return {}
    now = dict(zip(numbers, examine([sentences[number] for number in numbers], material, closeness)[0]))
    cases, subject = {}, subject_of(material.introductions)
    for number, problem in zip(numbers, wanted):
        there = now[number] or {}
        source = material.sentences[there["source"]].text if there.get("source") is not None else problem.get("source", {}).get("text", "")
        cases[number] = Case(number, sentences[number], source, sentences[number - 1] if number else "", copied=there.get("copied", ""), matching=there.get("matching", ""))
    found = {number: {one["tone"]: one for one in problem.get("wordings", []) if one["tone"] in TONES} for number, problem in zip(numbers, wanted)}
    answered, tried = set(), {}  # tried: {(number, tone): the last proposals that failed}

    def missing(number):
        return [tone for tone in tones if tone not in found[number] or found[number][tone]["code"]]

    def refuse(number, tone, new, why, matching=""):
        tried[number, tone] = (*tried.get((number, tone), ()), (new, why, matching))[-TRIES:]

    for _ in range(ROUNDS_HERE if here else ROUNDS_ONLINE):
        wishes = [(number, missing(number)) for number in numbers if missing(number)]
        # A model on this computer gets one tone at a time: it follows the reasons better, and all graphics cards have work. Online, one question is cheaper.
        groups = [[(number, [tone])] for number, tones in wishes for tone in tones] if here else [wishes] if wishes else []

        def one(group):
            asked = [cases[number]._replace(tried=tuple(one for tone in tones for one in tried.get((number, tone), ()))) for number, tones in group]
            words = sum(len(tones) * (len(cases[number].sentence.split()) + 10) for number, tones in group)
            answer = ask(wording_messages(asked, [tones for _, tones in group]), words)
            return None if answer is None else [found for found in read_wordings(answer, asked) if found[1] in dict(group)[found[0]]]

        with ThreadPoolExecutor(4) as threads:
            answers = [answer for answer in threads.map(one, groups) if answer is not None]
        if not answers:
            break
        listed = []
        for answer in answers:
            for number, tone, new in answer:
                answered.add(number)
                case = cases[number]
                new = new if cited(case.sentence) else plain(new).strip()
                if tone in missing(number) and new != case.sentence and new not in [*(other["text"] for other in found[number].values()), *(other for _, _, other in listed)]:
                    if why := fault(new, case.sentence, subject):
                        refuse(number, tone, new, why)
                    else:
                        listed.append((number, tone, new))
        usable = []
        for (number, tone, new), problem in zip(listed, examine_proposals([new for _, _, new in listed], material, closeness) if listed else []):
            if problem:
                refuse(number, tone, new, "", problem.get("matching") or problem.get("copied", ""))
                old = now[number]
                if problem["code"] == "copied" or not old or problem["score"] >= max(old["score"], STEPS[0]) or tone in found[number] and problem["score"] >= found[number][tone]["score"]:  # only for a sentence that is close itself, and only the best one
                    continue
            usable.append((number, tone, new, problem))
        for number, tone, new, _ in usable:
            preview(plain(sentences[number]).strip(), tone, new)
        verdicts = same([(cases[number].sentence, new) for number, _, new, _ in usable]) if usable else []
        for (number, tone, new, problem), verdict in zip(usable, verdicts):
            preview(plain(sentences[number]).strip(), tone, None)
            if verdict is None:  # it could not be judged, so it is not offered
                continue
            if not verdict[0]:
                refuse(number, tone, new, verdict[1] or "It says something else.")
                continue
            found[number][tone] = {"tone": tone, "text": new, "code": problem["code"] if problem else "", "score": problem["score"] if problem else 0.0}
            if publish:
                publish({plain(sentences[number]).strip(): [found[number][tone]]})
    if reasons is not None:
        reasons.update({plain(sentences[number]).strip(): {tone: "meaning" if tried[number, tone][-1][1] else "close" for tone in TONES if tone not in found[number] and (number, tone) in tried} for number in numbers if number in answered})
    return {plain(sentences[number]).strip(): [found[number][tone] for tone in TONES if tone in found[number]] for number in numbers if number in answered}


def with_wordings(problems, found, reasons=None):
    """The problems with the wordings that were found for their sentences, and why some are missing."""
    def together(problem):
        now = {one["tone"]: one for one in [*problem.get("wordings", []), *found[problem["text"]]]}
        return [now[tone] for tone in (*TONES, *(tone for tone in now if tone not in TONES)) if tone in now]

    return [{**problem, "asked": {**problem.get("asked", {}), **(reasons or {}).get(problem["text"], {})}, "wordings": together(problem)} if level(problem["code"], None) is not None and problem["text"] in found else problem for problem in problems]


def choose(text, problems, claim, wanted):
    """Put one of the wordings in place of a sentence. Gives the text and the problems, or None if the sentence or the wording is not there any more.
    The earlier wording stays among the choices, so that the user can go back."""
    place = sentence_of(text, claim)
    problem = next((one for one in problems if one["text"] == claim and any(other["text"] == wanted for other in one.get("wordings", []))), None)
    if place is None or problem is None:
        return None
    start, end = place[1]
    old, taken = text[start:end], next(one for one in problem["wordings"] if one["text"] == wanted)
    choices = problem["wordings"]
    if all(one["text"] != old for one in choices):
        choices = [*choices, {"tone": "before", "text": old, "code": problem["code"], "score": problem.get("score")}]
    new, kind = plain(wanted).strip(), {"code": taken["code"], "message": MESSAGES[taken["code"]]} if taken["code"] else CHOSEN
    mine = {**problem, **kind, "text": new, "score": taken["score"], "wordings": choices}
    changed = [mine if one is problem else {**one, "text": new} if one["text"] == claim else one for one in problems]
    return text[:start] + wanted + text[end:], changed


def keep_wordings(problems, earlier, text):
    """After an edit by hand, sentences that are still there keep their wordings: they may have been paid for."""
    old = {problem["text"]: problem for problem in earlier if "wordings" in problem}
    kept = [{**problem, **{name: old[problem["text"]][name] for name in ("asked", "wordings") if name in old[problem["text"]]}} if level(problem["code"], None) is not None and problem["text"] in old else problem for problem in problems]
    there = {problem["text"] for problem in kept if level(problem["code"], None) is not None}
    return kept + [problem for claim, problem in old.items() if problem["code"] == "chosen" and claim not in there and sentence_of(text, claim)]


def questions_of(text, prompt, material, ask):
    """A few questions about the draft that only the user can answer, or None if there is no answer."""
    answer = ask([{"role": "system", "content": QUESTIONS}, {"role": "user", "content": f"# What the researcher asked for\n\n{prompt.strip() or 'Nothing special.'}\n\n# The draft\n\n{text}"}], 60 * QUESTIONS_MOST)
    if answer is None:
        return None
    known, found = set(cited(text)), []
    for line in re.findall(r"^\W*\d+\s*[.):]\W*(.+\?)\W*$", answer, re.M):
        if set(cited(line)) <= known and "[?]" not in line and not OTHER_CITATION.search(TAG.sub("", line)) and not copied(line, material.introductions):
            found.append(clean(line, known)[0])
    return found[:QUESTIONS_MOST]
