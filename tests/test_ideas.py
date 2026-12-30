"""Other wordings to choose from and questions to think about, with made-up answers. No test here may reach the network or a paid model."""
import threading
import time
from collections import Counter

import pytest

from assimilator.drafting import openrouter
from assimilator.drafting.estimate import help_cost
from assimilator.drafting.ideas import ROUNDS_HERE, choose, keep_wordings, level, questions_of, suggest, with_wordings, without_wordings
from assimilator.drafting.original import make_original
from assimilator.drafting.prompts import TONES, WORDINGS
from test_drafting import library, project, store  # noqa: F401
from test_follow import ADDRESS, app, finished  # noqa: F401
from test_original import COPY, MATERIAL, SOURCES, Fake
from test_writing import MODEL

OLD = "A swapped one [W1]."
ANSWER = "1a: Quite another one [W1].\n1b: Formally another one [W1].\n1c: Still swapped, my friend [W1].\n1d: Another one."


def yes(pairs):
    return [(True, "")] * len(pairs)


def look(text, *answers, same=yes, here=True):
    _, problems = make_original(text, MATERIAL, Fake(), 0, lambda _: None)
    asked, count = [], Counter()  # the answers of each round; a local model is asked for each tone alone

    def ask(messages, words):
        question = messages[1]["content"]
        asked.append(question)
        letters = question.rpartition("1: ")[2]
        count[letters] += 1
        return answers[count[letters] - 1] if count[letters] <= len(answers) else None

    return suggest(text, problems, MATERIAL, Fake(), ask, same, here), asked, problems


def test_each_tone_is_asked_for():
    assert all(about in WORDINGS for about in TONES.values()) and "4d: ..." in WORDINGS and "proposals for each sentence that differ" not in WORDINGS and "academic English" not in WORDINGS


def test_only_wordings_that_are_original_and_cite_the_same_are_offered():
    found, asked, _ = look(OLD, ANSWER, "1c: Friendly words [W1].\n1a: Not asked for [W1].", "1d: Plain words [W1].", "1a: Too late [W1].")
    assert [(one["tone"], one["text"], one["code"]) for one in found["A swapped one."]] == [("neutral", "Quite another one [W1].", ""), ("formal", "Formally another one [W1].", ""), ("friendly", "Friendly words [W1].", ""), ("plain", "Plain words [W1].", "")]
    assert sorted(question[-4:] for question in asked) == ["1: a", "1: b", "1: c", "1: c", "1: d", "1: d", "1: d"]  # each until there is one
    friendly, plainer = ([question for question in asked if question.endswith(letter)][1] for letter in "cd")
    assert "Tried, still too close" in friendly and "exactly the same citations" not in friendly and "exactly the same citations" in plainer  # each tone learns from its own tries


def test_a_wording_that_says_something_else_or_was_not_judged_is_not_offered():
    for verdict in ((False, "Only steel."), None):
        found, asked, _ = look(OLD, *[ANSWER] * ROUNDS_HERE, same=lambda pairs: [verdict] * len(pairs))
        assert found == {"A swapped one.": []} and len(asked) == ROUNDS_HERE * len(TONES)
    online = look(OLD, ANSWER, ANSWER, here=False)[1]
    assert len(online) == 1 and online[0].endswith("1: a, b, c, d")  # an online model costs money


def test_nothing_is_asked_without_a_close_sentence_and_nothing_is_kept_without_an_answer():
    assert look("One [W1].", ANSWER)[:2] == ({}, []) and look(OLD)[0] == {}


def test_a_copied_sentence_gets_a_less_close_wording_but_never_a_copied_one():
    found, _, _ = look(COPY, f"1a: A swapped one [W1].\n1b: {COPY}")
    assert [(one["tone"], one["code"], one["score"]) for one in next(iter(found.values()))] == [("neutral", "close", 0.7)]


def test_missing_tones_of_one_sentence_are_added():
    known = [{"tone": "neutral", "text": "Known [W1].", "code": "", "score": 0.0}, {"tone": "before", "text": "Old [W1].", "code": "close", "score": 0.7}]
    asked = []

    def ask(messages, words):
        asked.append(messages[1]["content"])
        return ANSWER.replace("Still swapped, my friend", "Friendly words").replace("Another one.", "Plain words [W1].")

    for code, text in (("close", OLD), ("chosen", "A fine one [W1].")):  # also a sentence that is not close any more
        claim, asked[:] = text.replace(" [W1]", ""), []
        problems = [{"code": code, "message": "", "text": claim, "score": 0.7, "wordings": known}, {"code": "support", "message": "", "text": claim}]
        assert without_wordings(text, problems) == [] and suggest(text, problems, MATERIAL, Fake(), ask, yes, True) == {}
        after = with_wordings(problems, suggest(text, problems, MATERIAL, Fake(), ask, yes, True, claim))
        assert [one["tone"] for one in after[0]["wordings"]] == ["neutral", "formal", "friendly", "plain", "before"] and after[0]["wordings"][0] == known[0] and after[0]["asked"] == {} and "wordings" not in after[1]
        assert sorted(question[-4:] for question in asked) == ["1: b", "1: c", "1: d"]
    reasons = {}
    found = suggest("A fine one [W1].", [{"code": "rewritten", "message": "", "text": "A fine one."}], MATERIAL, Fake(), lambda *_: "1c: Still swapped, my friend [W1].\n1a: A fine one [W1].", yes, False, "A fine one.", reasons)
    assert found == {"A fine one.": []} and reasons == {"A fine one.": {"friendly": "close"}}  # never one that is closer to a paper than the sentence, nor the sentence itself


def test_a_wording_may_be_a_little_close_only_if_the_sentence_is_close():
    def offered(now, new):
        class Near(Fake):
            def compare(self, sentences):
                return [(now if "Old" in sentence else new, 0, []) for sentence in sentences]

        problems = [{"code": "close" if now >= 0.4 else "rewritten", "message": "", "text": "Old one."}]
        found = suggest("Old one [W1].", problems, MATERIAL, Near(), lambda *_: "1a: New one [W1].", yes, False, "Old one.")
        return [(one["code"], one["score"]) for one in found["Old one."]]

    assert offered(0.42, 0.45) == [("close", 0.45)] and offered(0.7, 0.6) == [("close", 0.6)]
    assert offered(0.42, 0.55) == offered(0.7, 0.75) == offered(0.1, 0.41) == []


def test_levels():
    assert [level("close", score) for score in (0.4, 0.5, 0.7, None)] == [1, 2, 3, 2] and level("copied", 9.0) == 3 and level("rewritten", None) == level("chosen", 0.0) == 0 and level("support", None) is None


def test_choose_and_go_back():
    text = f"First [W2].\n\n{OLD} Last."
    found, _, problems = look(text, ANSWER)
    problems = with_wordings([*problems, {"code": "support", "message": "S", "text": "A swapped one."}], found)
    assert without_wordings(text, problems) == []
    new, changed = choose(text, problems, "A swapped one.", "Quite another one [W1].")
    assert new == "First [W2].\n\nQuite another one [W1]. Last." and [(one["code"], one["text"]) for one in changed] == [("chosen", "Quite another one."), ("support", "Quite another one.")]
    assert [one["tone"] for one in changed[0]["wordings"]] == ["neutral", "formal", "before"]
    back, again = choose(new, changed, "Quite another one.", OLD)
    assert back == text and again[0]["code"] == "close" and len(again[0]["wordings"]) == 3 and again[0]["score"] == 0.7
    assert choose(text, problems, "A swapped one.", "Something else.") is None and choose("Other.", problems, "A swapped one.", "Quite another one [W1].") is None


def test_wordings_stay_after_an_edit():
    earlier = [{"code": "close", "text": "One.", "wordings": [1]}, {"code": "chosen", "text": "Two.", "wordings": [2]}, {"code": "chosen", "text": "Gone.", "wordings": [3]}]
    kept = keep_wordings([{"code": "close", "text": "One."}, {"code": "close", "text": "New."}], earlier, "One. Two. New.")
    assert [(one["text"], one.get("wordings")) for one in kept] == [("One.", [1]), ("New.", None), ("Two.", [2])]


def test_questions():
    asked = []
    answer = f"Here are some:\n1. Which of [W1] and [W2] convinces you?\n2) **Does steel matter?**\n3. No question.\n4. What about [W9]?\n5. Is it so that {SOURCES[0][:-1].lower()}?"
    assert questions_of("One [W1]. Two [W2].", "Cracks", MATERIAL, lambda messages, _: asked.append(messages) or answer) == ["Which of [W1] and [W2] convinces you?", "Does steel matter?"]
    assert "One [W1]." in asked[0][1]["content"] and "Cracks" in asked[0][1]["content"] and questions_of("One.", "", MATERIAL, lambda *_: None) is None


# The server

def shown(app, draft_id):  # noqa: F811
    return app.get(f"{ADDRESS}/{draft_id}").json()


def close(text, **more):
    return {"code": "close", "message": "C", "text": text, "score": 0.7, **more}


def test_help_costs_what_was_shown_and_counts_for_the_limit(app, project):  # noqa: F811
    draft = finished(project)
    models = app.get(f"{ADDRESS}/{draft['id']}/helpers?what=questions").json()["models"]
    assert [(one["id"], one["local"]) for one in models] == [("a/best", False)] and models[0]["cost"] > 0
    options = {"what": "questions", "model": "a/best", "cost": models[0]["cost"]}
    assert app.post(f"{ADDRESS}/{draft['id']}/help", json={**options, "cost": models[0]["cost"] / 2}).status_code == 409
    app.runs._write = lambda key, content, stop, on_start, *_: {"text": "1. Why?", "finish": "stop", "cost": 0.25}
    assert app.post(f"{ADDRESS}/{draft['id']}/help", json=options).status_code == 200
    app.runs.wait(10)
    assert shown(app, draft["id"])["questions"] == ["Why?"] and shown(app, draft["id"])["cost"] == 1.25 and project.spent_on_changes(draft["id"]) == 0.25
    project.add_cost(draft["id"], 5.0)
    assert "limit" in app.post(f"{ADDRESS}/{draft['id']}/help", json=options).json()["detail"]


def test_no_answer_is_told(app, project):  # noqa: F811
    draft = finished(project)
    app.runs._write = lambda *_: {"text": "Hello", "finish": "stop", "cost": 0.01}
    app.post(f"{ADDRESS}/{draft['id']}/help", json={"what": "questions", "model": "a/best", "cost": 1})
    app.runs.wait(10)
    assert "no usable answer" in app.get(ADDRESS).json()["drafts"][0]["help_failed"]


def test_a_chosen_wording_makes_a_version_and_the_next_one_stays_in_it(app, project):  # noqa: F811
    draft = finished(project, problems=[close("They grow.", wordings=[{"tone": "neutral", "text": "Growth follows.", "code": "", "score": 0.0}, {"tone": "plain", "text": "They swell.", "code": "close", "score": 0.45}])])
    problem = shown(app, draft["id"])["problems"][0]
    assert (problem["level"], problem["sentence"], [one["level"] for one in problem["wordings"]]) == (3, 1, [0, 1])
    address = f"{ADDRESS}/{draft['id']}/wording"
    new = app.put(address, json={"claim": "They grow.", "text": "Growth follows."}).json()["id"]
    assert new != draft["id"] and "Growth follows." in shown(app, new)["text"] and "They grow." in shown(app, draft["id"])["text"]
    row = app.get(ADDRESS).json()["drafts"][0]
    assert (row["id"], row["problems"], row["cost"]) == (new, 0, 0) and row["edited"]
    assert app.put(f"{ADDRESS}/{new}/wording", json={"claim": "Growth follows.", "text": "They grow."}).json()["id"] == new and shown(app, new)["text"] == draft["text"]
    assert app.put(address, json={"claim": "They grow.", "text": "Invented."}).status_code == 409


def test_missing_wordings_are_filled_in_by_themselves(app, project, monkeypatch):  # noqa: F811
    started, go_on, judged = [], threading.Event(), threading.Event()
    judged.set()

    class Here:
        def __init__(self, *_):
            started.append(1)

        def __enter__(self):
            return self

        def write(self, key, content, stop, *_):
            while not go_on.wait(0.02):
                if stop.is_set():
                    return {"text": "", "finish": "stopped", "cost": 0.0}
            question = content["messages"][1]["content"]
            letter = question[-1]
            if "Old: " in question:
                judged.wait(10)
            return {"text": '{"1": {"differs": "Nothing.", "same": "yes"}}' if "Old: " in question else f"1{letter}: Growth {letter * 3} follows.", "finish": "stop", "cost": 0.0}

        def close(self):
            pass

    app.runs._local_writer = Here
    draft = finished(project, problems=[close("They grow."), {"code": "support", "message": "S", "text": "They grow."}])
    fill = f"{ADDRESS}/{draft['id']}/fill"
    assert app.post(fill).json() == {"started": False} and not started  # no model on this computer: nothing that costs money
    monkeypatch.setattr("assimilator.server.drafts.local.offer", lambda _: [{"id": "local/one", "name": "One", "context": 10**6, "local": True}])
    monkeypatch.setattr("assimilator.server.drafts.local.find", lambda _: None)
    monkeypatch.setattr("assimilator.server.drafts.local.downloaded", lambda *_: True)
    monkeypatch.setattr("assimilator.server.drafts.local.is_small", lambda _: False)
    monkeypatch.setattr("assimilator.server.drafts.Settings.has_paddle", lambda *_: True)
    assert app.post(fill).json() == app.post(fill).json() == {"started": True} and len(started) == 1
    rows = app.get(ADDRESS).json()
    assert rows["drafts"][0]["helping"] == "wordings" and not rows["busy"] and not rows["active"]  # the user is not kept waiting
    second = project.add_change(draft, 0.0, change="", part="", model="a/best", model_name="Best")
    project.save_draft(second, text=draft["text"], state="done", problems=draft["problems"])
    assert app.post(f"{ADDRESS}/{second}/fill").json() == {"started": True} and len(started) == 1  # another version shares the search
    app.runs.give_way()
    assert not app.runs.active() and "wordings" not in shown(app, draft["id"])["problems"][0]
    go_on.set()
    judged.clear()
    assert app.post(fill).json() == app.post(f"{ADDRESS}/{second}/fill").json() == {"started": True}  # it only gave way, so it goes on later
    for _ in range(200):
        if len(seen := shown(app, second)["problems"][0]["checking"]) == 4:
            break
        time.sleep(0.02)
    assert seen["formal"] == "Growth bbb follows." and "wordings" not in shown(app, second)["problems"][0]  # to read, while the meaning is checked
    judged.set()
    app.runs.wait(20)
    assert len(shown(app, second)["problems"][0]["wordings"]) == 4 and shown(app, second)["problems"][0]["checking"] == {}
    problem = shown(app, draft["id"])["problems"][0]
    assert [one["tone"] for one in problem["wordings"]] == list(TONES) and problem["asked"] == {}
    assert app.post(fill).json() == {"started": False} and len(started) == 2


@pytest.mark.parametrize("thinks", [True, False])
def test_the_cost_of_help(thinks):
    model = {**MODEL, "thinks": thinks}
    assert 0 < help_cost(model, 1000, "questions") < help_cost(model, 5000, "questions") and help_cost(model, 1000, "wordings") < 0.1
