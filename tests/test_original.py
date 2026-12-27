"""The check that a draft is original, with a made-up comparison and made-up answers. No test here may reach the network or a paid model."""
import threading

import pytest

from assimilator.drafting.closeness import Closeness, in_any_order, in_order
from assimilator.drafting.material import Material, Source, collect
from assimilator.drafting.original import acceptable, make_original, places
from assimilator.drafting.prompts import read_rewritten, rewrite_messages
from assimilator.drafting.runs import DraftRuns
from assimilator.settings import Settings
from test_drafting import library, project, store  # noqa: F401
from test_writing import MODEL, OPTIONS

SOURCES = ["The rules are easy to apply but they fail as soon as the images are noisy.", "Steel rusts."]
MATERIAL = Material(" ".join(SOURCES), "[W1] Adams\n[W2] Brown", 1, 2, [Source(7, "Rules", text) for text in SOURCES])
COPY = "The rules are easy to apply but they fail as soon as it rains [W1]."


class Fake:
    """Sentences with the word "swapped" are too close to the first source."""

    def __init__(self, works=True):
        self.works, self.closed = works, False

    def compare(self, sentences):
        return [(0.7 if "swapped" in sentence else 0.1, 0) for sentence in sentences] if self.works else None

    def close(self):
        self.closed = True


def check(text, *answers, closeness=None):
    asked, answers = [], list(answers)

    def rewrite(chosen):
        asked.append(chosen)
        return answers.pop(0) if answers else None

    new, problems = make_original(text, MATERIAL, closeness or Fake(), 1000, rewrite)
    return new, [problem["code"] for problem in problems], asked, problems


def test_a_draft_of_its_own_is_left_alone():
    text = "# Heading\n\nA first one [W1]. Smith et al. say more [W2].\n\n[Your contributions]"
    assert check(text)[:3] == (text, [], [])
    assert [text[start:end] for start, end in places(text)] == ["A first one [W1].", "Smith et al. say more [W2].", "[Your contributions]"]


def test_close_sentences_are_rewritten_in_place():
    text, codes, asked, _ = check("One [W1]. A swapped one [W2]. " + COPY + "\n\nLast [W1].", {1: "Quite another one [W2].", 2: "Noise defeats them [W1]."})
    assert text == "One [W1]. Quite another one [W2]. Noise defeats them [W1].\n\nLast [W1]." and codes == ["rewritten"] * 2
    assert asked == [[(2, COPY, SOURCES[0]), (1, "A swapped one [W2].", SOURCES[0])]]  # the copied one first


def test_what_is_still_too_close_is_tried_again_and_then_shown():
    text, codes, asked, problems = check("A swapped one [W1].", {0: "Still a swapped one [W1]."}, {0: "Again swapped [W1]."}, {0: "Never asked [W1]."})
    assert (text, codes, len(asked)) == ("A swapped one [W1].", ["close"], 2)
    assert problems[0]["source"] == {"paper": 7, "title": "Rules", "text": SOURCES[0]} and problems[0]["text"] == "A swapped one."


def test_a_better_sentence_is_kept_even_if_it_is_not_good_yet():
    text, codes, _, _ = check(COPY, {0: "A swapped one [W1]."})
    assert (text, codes) == ("A swapped one [W1].", ["close"])


@pytest.mark.parametrize("new", ["", "[W1]", "No citation, 0.6 to 5.", "Another work [W1, W2], 0.6 to 5.", "Other numbers [W1], 0.7 to 5.", "A number less [W1], 0.6.", "Smith (Smith et al., 2001) [W1], 0.6 to 5.", "Long [W1], 0.6 to 5. " + "word " * 40])
def test_a_rewritten_sentence_must_keep_citations_and_numbers(new):
    old = "A swapped one rose from 0.6 to 5 [W1]."
    assert not acceptable(new, old) and check(old, {0: new})[:2] == (old, ["close"])
    assert acceptable("From 0.6, it went up to 5 [W1].", old)


def test_no_program_for_the_full_check():
    text, codes, _, _ = check("A swapped one [W1]. " + COPY, closeness=Fake(works=False))
    assert codes == ["copied", "unchecked"]


def test_a_passage_across_two_sentences_is_shown():
    material = Material("Look at the red door. The blue house is far away.", "", 1, 1)
    _, problems = make_original("Look at the red door. The blue house is big.", material, Fake(), 1000, lambda _: None)
    assert [(problem["code"], problem["text"]) for problem in problems] == [("copied", "Look at the red door. The blue house is")]


def test_only_as_much_is_rewritten_as_was_planned():
    asked = check(" ".join(f"Swapped {'word ' * 38}{number}." for number in range(100, 120)).replace("Swapped", "A swapped"))[2]
    assert 1 <= len(asked[0]) <= 5  # 200 words


def test_question_and_answer():
    question = rewrite_messages([(3, "A [W1].", "B."), (5, "C [W2].", "")])[1]["content"]
    assert "3: A [W1].\nToo close to: B." in question and "5: C [W2]." in question
    assert read_rewritten("Here they are:\n\n3: New: with a colon [W1].\n**5:** Other [W2].\n") == {3: "New: with a colon [W1].", 5: "Other [W2]."}


def test_words_in_the_same_order_and_in_any_order():
    assert in_order([[1, 0], [0, 1]]) == (2, 2) and in_order([[0, 1], [1, 0]]) == (1, 1) and in_order([[0.5]]) == (0, 0)
    assert in_any_order([[0, 1], [1, 0]]) == (2, 2) and in_any_order([[1], [1]]) == (1, 1) and in_any_order([[0.5]]) == (0, 0)


def test_no_program_on_this_computer():
    closeness = Closeness(["A."], Settings.load())
    assert closeness.compare(["B."]) is None and closeness.compare([]) == []
    closeness.close()


def test_sources_know_their_paper(project):  # noqa: F811
    material = collect(project, [paper["id"] for paper in project.overview()])
    assert [source.text for source in material.sentences] == ["Cracks matter.", "Steel rusts.", "Bridges fail.", "Nobody knows why."]
    assert material.sentences[0].title and material.sentences[0].paper != material.sentences[2].paper


# A run

def go(project, answers, limit=5.0, stop_at=None, model=MODEL):  # noqa: F811
    asked, fake = [], Fake()

    def write(key, content, stop, on_start, on_text, ask):
        asked.append(content)
        on_start()
        text, cost = answers[len(asked) - 1]
        if stop_at == len(asked):
            stop.set()
        return {"text": text, "finish": "stop", "cost": cost}

    runs = DraftRuns(write, lambda _: fake)
    ids = runs.start("p", project, MATERIAL, model, {**OPTIONS, "drafts": 1}, "key", limit)
    runs.wait(20)
    assert fake.closed and not runs.active()
    return project.draft(ids[0]), asked


def test_a_run_rewrites_and_adds_the_cost(project):  # noqa: F811
    draft, asked = go(project, [("A swapped one [W1].", 0.1), ("0: A new one [W1].", 0.02)])
    assert (draft["text"], draft["state"], [problem["code"] for problem in draft["problems"]]) == ("A new one [W1].", "done", ["rewritten"])
    assert draft["cost"] == pytest.approx(0.12) and asked[1]["max_tokens"] < asked[0]["max_tokens"] and asked[1]["provider"]["data_collection"] == "deny"


def test_no_rewriting_over_the_limit_or_after_stop(project):  # noqa: F811
    for options in ({"limit": 5.0, "stop_at": 1}, {"limit": 5.0}):
        draft, asked = go(project, [("A swapped one [W1].", 0.1 if "stop_at" in options else 4.99)], **options)
        assert (draft["text"], draft["state"], draft["problems"][0]["code"], len(asked)) == ("A swapped one [W1].", "done", "close", 1)


def test_an_unknown_cost_of_rewriting_is_not_hidden(project):  # noqa: F811
    assert go(project, [("A swapped one [W1].", 0.1), ("0: A new one [W1].", None)])[0]["cost"] is None
