"""The check that sources support the citations, with made-up answers. No test here may reach the network or a paid model."""
import json
import threading

import pytest

from assimilator.drafting import local, runs as runs_module
from assimilator.drafting.estimate import estimate
from assimilator.drafting.material import Material, Source, collect
from assimilator.drafting.original import make_original
from assimilator.drafting.runs import DraftRuns
from assimilator.drafting.support import allowed, correct_messages, judge_messages, make_supported, pairs_of, read_corrected, read_verdicts, verdict_form
from assimilator.drafting.writer import DraftError
from test_drafting import library, project, store  # noqa: F401
from test_original import Fake
from test_writing import MODEL, OPTIONS

ABOUT = {1: {"name": "Adams, Steel", "own": ["Steel rusts in salt water.", "We measured bridges."], "others": []},
         2: {"name": "Brown, Wood", "own": [], "others": ["[W2] studied how wood rots."]},
         3: {"name": "Unknown", "own": [], "others": []}}
GOOD, BAD = "Steel bridges rust in salt water [W1].", "Steel bridges and wood rust in salt water [W1, W2]."


def check(text, judge, correct=lambda sentence: "", **options):
    """judge: gives the verdict for (work, sentence), or None to break off. correct: gives the new sentence."""
    asked = []

    def ask(messages, form, words):
        asked.append(messages)
        lines = messages[1]["content"].split("# Citations to check\n\n")
        if len(lines) == 2:
            verdicts = {}
            for line in lines[1].splitlines():
                number, rest = line.split(": [W", 1)
                work, sentence = rest.split("] in: ", 1)
                verdicts[number] = judge(int(work), sentence)
            return None if None in verdicts.values() else json.dumps({number: {"reason": "Because.", "verdict": verdict} for number, verdict in verdicts.items()})
        found = [line.split(": ", 1) for line in messages[1]["content"].split("# Sentences to correct\n\n")[1].splitlines() if line[0].isdigit()]
        return json.dumps({number: correct(sentence) for number, sentence in found})

    return *make_supported(text, ABOUT, ask, options.pop("batch", 2), **options), asked


def test_good_citations_are_left_alone():
    text = f"# Heading\n\n{GOOD} No citation here.\n\n[Your contributions]"
    new, notes, asked = check(text, lambda *_: "yes")
    assert (new, notes, len(asked)) == (text, {}, 1)


def test_a_wrong_citation_is_taken_out_and_the_sentence_judged_again():
    new, notes, asked = check(f"First. {BAD}\n\nLast [W1].", lambda work, _: "no" if work == 2 else "yes", lambda _: GOOD)
    assert new == f"First. {GOOD}\n\nLast [W1]." and notes[GOOD]["code"] == "corrected" and len(asked) == 4  # 3 citations, a correction, 1 citation


def test_what_stays_in_doubt_is_shown_with_the_reason():
    new, notes, _ = check(BAD, lambda work, _: "partly" if work == 2 else "yes", lambda sentence: sentence)
    assert new == BAD and notes[BAD]["code"] == "support" and notes[BAD]["works"] == [{"work": 2, "verdict": "partly", "reason": "Because."}]


def test_a_correction_that_is_no_better_is_not_taken():
    new, notes, _ = check(BAD, lambda work, sentence: "yes" if sentence == BAD and work == 1 else "no", lambda _: GOOD)
    assert new == GOOD or notes[BAD]["code"] == "support"
    new, notes, _ = check(GOOD, lambda *_: "no", lambda _: "Steel bridges rust [W1].")
    assert new == GOOD and notes[GOOD]["code"] == "support"


@pytest.mark.parametrize("new", ["", "[W1]", "Steel bridges and wood rust in salt water.", "Steel bridges and wood rust in water [W1, W3].", "Steel bridges and 7 kinds of wood rust [W1].", "Steel bridges and wood rust (Adams, 2001) [W1].",
                                 "Computers read many papers quickly [W1].", "The cited work says that steel bridges rust in salt water [W1].", "Steel bridges rust [W1]. Wood does too [W2].", BAD[:-1] + " word" * 20 + "."])
def test_a_correction_may_only_take_something_away(new):
    assert not allowed(new, BAD) and allowed(GOOD, BAD)


def test_an_unread_answer_is_not_hidden():
    new, notes, _ = check(GOOD, lambda *_: None)
    assert new == GOOD and notes[None]["code"] == "unsure"


def test_only_as_much_is_checked_as_was_planned():
    text = " ".join(f"Steel bridges rust in salt water {number} [W1]." for number in range(10))
    _, notes, asked = check(text, lambda *_: "no", lambda sentence: sentence, batch=1, most=4, words=10)
    assert notes[None]["code"] == "unsure" and len(asked) == 4 + 1 + 1 and sum(note["code"] == "support" for key, note in notes.items() if key) == 4


def test_works_without_evidence_are_not_asked_about():
    assert pairs_of("A [W1, W3] b [W9].", ABOUT) == [(1, "A [W1, W3] b [W9].")]


def test_questions_and_answers():
    question = judge_messages([(1, GOOD), (2, BAD)], ABOUT)[1]["content"]
    assert "Steel rusts in salt water." in question and "how wood rots" in question and f"2: [W2] in: {BAD}" in question
    assert "[W2]: Not wood." in correct_messages([(BAD, {2: ("no", "Not wood.")})], ABOUT)[1]["content"]
    assert verdict_form(2)["required"] == ["1", "2"]
    assert read_verdicts('Here:\n{"1": {"reason": "A", "verdict": "yes"}, "2": {"verdict": "maybe"}}', 3) == [("yes", "A"), None, None]
    assert read_verdicts("no JSON", 1) == [None] and read_verdicts("{broken}", 1) == [None] and read_corrected('{"1": "A\\n b", "2": 5}', 2) == ["A b", ""]


def test_a_note_follows_its_sentence_when_it_is_rewritten():
    material = Material("Other words.", "", 1, 1, [Source(1, "T", "Other words.")])
    text, problems = make_original("A swapped one [W1].", material, Fake(), 1000, lambda _: {0: ["A new one [W1]."]}, {"A swapped one [W1].": {"code": "support", "message": "M"}})
    assert text == "A new one [W1]." and problems[0] == {"code": "support", "message": "M", "text": "A new one."}


def test_the_evidence_for_each_work(project):  # noqa: F811
    material = collect(project, [paper["id"] for paper in project.overview()])
    assert any(about["own"] for about in material.about.values()) and any(about["others"] for about in material.about.values())
    assert all(f"[W{work}]" in sentence or f"W{work}" in sentence for work, about in material.about.items() for sentence in about["others"])


# A run

MATERIAL = Material("Steel rusts.", "[W1] Adams\n[W2] Brown", 1, 2, about=ABOUT)
VERDICT = '{"1": {"reason": "It fits.", "verdict": "yes"}}'


def go(project, model=MODEL, limit=5.0, local_writer=None, answers=()):  # noqa: F811
    asked, answers = [], list(answers)

    def write(key, content, stop, on_start, on_text, ask):
        asked.append(content)
        on_start()
        return {"text": answers.pop(0), "finish": "stop", "cost": 0.1}

    runs = DraftRuns(write, lambda _: Fake(), local_writer)
    ids = runs.start("p", project, MATERIAL, model, {**OPTIONS, "drafts": 1}, "key", limit)
    runs.wait(20)
    return project.draft(ids[0]), asked


def test_an_online_model_checks_and_its_cost_is_added(project):  # noqa: F811
    draft, asked = go(project, answers=[GOOD, VERDICT])
    assert draft["state"] == "done" and draft["problems"] == [] and draft["cost"] == pytest.approx(0.2) and len(asked) == 2
    assert asked[1]["provider"]["data_collection"] == "deny" and "response_format" not in asked[1]


class Here:
    """Takes the place of the model on this computer."""
    made, fails = [], False

    def __init__(self, model_id, tokens, drafts, stop):
        self.asked, self.closed, self.lock = [], False, threading.Lock()
        Here.made.append((model_id, self))

    def __enter__(self):
        if Here.fails:
            raise DraftError("No memory.")
        return self

    def write(self, key, content, stop, on_start, on_text, ask):
        self.asked.append(content)
        return {"text": VERDICT, "finish": "stop", "cost": 0.0}

    def close(self):
        self.closed = True


@pytest.mark.parametrize("fails", [False, True])
def test_a_local_model_checks_an_online_draft_for_nothing(project, monkeypatch, fails):  # noqa: F811
    monkeypatch.setattr(Here, "made", [])
    monkeypatch.setattr(Here, "fails", fails)
    draft, asked = go(project, {**MODEL, "checker": "local/small"}, local_writer=Here, answers=[GOOD])
    [(name, helper)] = Here.made
    assert name == "local/small" and len(asked) == 1 and draft["cost"] == pytest.approx(0.1) and draft["state"] == "done"
    assert [problem["code"] for problem in draft["problems"]] == (["unsure"] if fails else []) and helper.closed != fails
    assert fails or helper.asked[0]["response_format"]["json_schema"]["schema"] == verdict_form(1)


def test_no_check_over_the_limit(project):  # noqa: F811
    draft, asked = go(project, limit=0.1001, answers=[GOOD])
    assert len(asked) == 1 and [problem["code"] for problem in draft["problems"]] == ["unsure"] or draft["state"] == "failed"


def test_the_check_is_part_of_the_estimate_only_if_it_costs():
    names = lambda model: {part["name"] for part in estimate(model, MATERIAL, "", 1, 1000)["parts"]}  # noqa: E731
    assert {"evidence", "checking"} <= names(MODEL) and not {"evidence", "checking"} & (names({**MODEL, "checker": "local/small"}) | names({**MODEL, "local": True}))


def test_a_checker_needs_the_file_and_the_memory(monkeypatch):
    settings = local.Settings()
    monkeypatch.setattr(local.Settings, "has_paddle", lambda self, gpu: True)
    monkeypatch.setattr(local, "_ask_nvidia", lambda _: [("0", "24000")])
    monkeypatch.setattr(local, "downloaded", lambda *_: True)
    assert local.checker(settings).startswith(local.PREFIX)
    monkeypatch.setattr(local, "_ask_nvidia", lambda _: [("0", "4000")])
    assert local.checker(settings) == ""
    assert runs_module.local is local
