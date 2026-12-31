"""The check that a draft is original, with a made-up comparison and made-up answers. No test here may reach the network or a paid model."""
import json
import threading

import pytest

from assimilator.drafting.closeness import Closeness, in_any_order, in_order
from assimilator.drafting.local import MODELS, PREFIX, is_small
from assimilator.drafting.material import Material, Source, collect
from assimilator.drafting.original import ROUNDS_HERE, Case, acceptable, make_original, places, subject_of
from assimilator.drafting.prompts import REWRITE, WORDINGS, read_rewritten, rewrite_messages, same_messages
from assimilator.drafting.runs import DraftRuns
from assimilator.drafting.support import read_same, read_slips, same_form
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
        return [(0.7 if "swapped" in sentence else 0.1, 0, ["swapped", "one"]) for sentence in sentences] if self.works else None

    def likeness(self, claims, others):
        return None

    def close(self):
        self.closed = True


def check(text, *answers, closeness=None, words=1000, same=None):
    """answers: {number of the sentence: the proposal, or a list of them} for each question."""
    asked, answers = [], [{number: [new] if isinstance(new, str) else new for number, new in answer.items()} for answer in answers]

    def rewrite(chosen):
        asked.append(chosen)
        return answers.pop(0) if answers else None

    new, problems = make_original(text, MATERIAL, closeness or Fake(), words, rewrite, same=same)
    return new, [problem["code"] for problem in problems], asked, problems


def test_a_draft_of_its_own_is_left_alone():
    text = "# Heading\n\nA first one [W1]. Smith et al. say more [W2].\n\n[Your contributions]"
    assert check(text)[:3] == (text, [], [])
    assert [text[start:end] for start, end in places(text)] == ["A first one [W1].", "Smith et al. say more [W2].", "[Your contributions]"]


def test_close_sentences_are_rewritten_in_place():
    text, codes, asked, _ = check("One [W1]. A swapped one [W2]. " + COPY + "\n\nLast [W1].", {1: "Quite another one [W2].", 2: "Noise defeats them [W1]."})
    assert text == "One [W1]. Quite another one [W2]. Noise defeats them [W1].\n\nLast [W1]." and codes == ["rewritten"] * 2
    copy, swapped = asked[0]  # the copied one first
    assert copy == Case(2, COPY, SOURCES[0], "A swapped one [W2].", (), "The rules are easy to apply but they fail as soon as") and swapped == Case(1, "A swapped one [W2].", SOURCES[0], "One [W1].", matching="swapped, one")


def test_what_is_still_too_close_is_tried_again_and_then_shown():
    text, codes, asked, problems = check("A swapped one [W1].", {0: "Still a swapped one [W1]."}, {0: "Again swapped [W1]."}, {0: "Never asked [W1]."})
    assert (text, codes, len(asked)) == ("A swapped one [W1].", ["close"], 2)
    assert asked[1][0].tried == (("Still a swapped one [W1].", "", "swapped, one"),) and asked[1][0].sentence == "A swapped one [W1]."
    assert problems[0]["source"] == {"paper": 7, "title": "Rules", "text": SOURCES[0]} and problems[0]["text"] == "A swapped one."


def test_a_better_sentence_is_kept_even_if_it_is_not_good_yet():
    text, codes, _, _ = check(COPY, {0: "A swapped one [W1]."})
    assert (text, codes) == ("A swapped one [W1].", ["close"])


def test_the_old_wording_is_shown():
    assert check("A swapped one [W1].", {0: "A new one [W1]."})[3][0]["before"] == "A swapped one."
    assert "before" not in check("A swapped one [W1].")[3][0]


@pytest.mark.parametrize("new", ["", "[W1]", "No citation, 0.6 to 5.", "Another work [W1, W2], 0.6 to 5.", "[W1] It is first, 0.6 to 5.", "Other numbers [W1], 0.7 to 5.", "A number less [W1], 0.6.", "Smith (Smith et al., 2001) [W1], 0.6 to 5.", "Long [W1], 0.6 to 5. " + "word " * 40])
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
    question = rewrite_messages([Case(3, "A [W1].", "B.", "Before.", (("Tried [W1].", "", "tried"), ("Said [W1].", "Only steel.", "")), "too many words", "rust, steel"), Case(5, "C [W2].", "")])[1]["content"]
    assert "1: A [W1].\nToo close to: B." in question and "2: C [W2]." in question and all(text in question for text in ("Before.", "Words that match: rust, steel", "still too close because of the words tried: Tried [W1].", "not usable (Only steel.): Said [W1].", "too many words"))
    chosen = [Case(3, "A", "B"), Case(5, "C", "D")]
    assert read_rewritten("Here they are:\n\n1: New: with a colon [W1].\n**2:** Other [W2].\n7: No.", chosen) == {3: ["New: with a colon [W1]."], 5: ["Other [W2]."]}
    assert read_rewritten("1a: One.\n1b: Two.\n2 a: B. Three.\n2b) (c) no\n**2c**: A. Four.\n2d: A cat.", chosen) == {3: ["One.", "Two."], 5: ["Three.", "Four.", "A cat."]}
    slips = lambda slip, meant, text: read_slips(json.dumps({"1": {"slip": slip, "meant": meant}}), [text])[0]
    assert slips("repair prompts", "prompt repair", "One must repair prompts.") == "repair prompts" and slips("costume", "custom", "Costume images help.") == "costume"
    assert not any((slips("", "", "All is well."), slips("attractive", "popular", "It is attractive."), slips("multi-branched", "multibranched", "A multi-branched crack."), slips("recently have", "have recently", "They recently have grown."), slips("prompts", "prompt", "It is not there.")))
    assert read_slips("no JSON", ["A.", "B."]) == ["", ""]
    assert "Old: A.\nNew: B." in same_messages([("A.", "B.")])[1]["content"] and list(same_form(2)["properties"]) == ["1", "2"]
    assert read_same('{"1": {"differs": "Nothing.", "same": "yes"}, "2": {"differs": "Bridges.", "same": "no"}, "3": "?"}', 4) == [(True, "Nothing."), (False, "Bridges."), None, None]


def test_the_best_proposal_that_says_the_same_is_taken():
    judged = []

    def same(pairs):
        judged.append(pairs)
        return [(new != "Another claim [W1].", "Only steel.") for _, new in pairs]

    text, codes, _, _ = check("A swapped one [W1].", {0: ["Again swapped [W1].", "Another claim [W1].", "Its own words [W1]."]}, words=None, same=same)
    assert (text, codes) == ("Its own words [W1].", ["rewritten"]) and [new for pairs in judged for _, new in pairs] == ["Another claim [W1].", "Its own words [W1]."]
    text, codes, asked, _ = check("A swapped one [W1].", {0: "Another claim [W1]."}, {}, same=same)
    assert (text, codes, asked[1][0].tried) == ("A swapped one [W1].", ["close"], (("Another claim [W1].", "Only steel.", ""),))
    assert check("A swapped one [W1].", {0: "Its own words [W1]."}, same=lambda pairs: [None])[0] == "Its own words [W1]."  # it could not be judged


def test_the_model_is_told_why_a_proposal_is_not_usable():
    _, _, asked, _ = check("A swapped one may be 5 [W1], or more [W2].", {0: ["It may be 5 or more [W1, W2].", "It is 5 [W1], or more [W2].", "It may be [W1] more [W2]."]}, {})
    assert ["separate brackets" in why or '"may"' in why or "numbers" in why for _, why, _ in asked[1][0].tried] == [True] * 3
    assert check("A swapped one.", {0: "Another one [W1]."})[:2] == ("Another one.", ["rewritten"])  # a citation that the old sentence did not have


def test_a_close_sentence_can_not_hide_beside_another():
    class Long(Fake):
        def compare(self, sentences):
            return [(0.7 if "swapped" in sentence and len(sentence) < 40 else 0.1, 0, []) for sentence in sentences]

    assert check("A swapped one [W1].", {0: "A swapped one [W1]. And here is much more of it."}, closeness=Long())[:2] == ("A swapped one [W1].", ["close"])


def test_a_free_model_gets_a_few_sentences_at_a_time_and_more_rounds():
    _, codes, asked, _ = check(" ".join(f"A swapped one {number}." for number in range(4)), *[{} for _ in range(20)], words=None)
    assert codes == ["close"] * 4 and len(asked) == 2 * ROUNDS_HERE and sorted(len(chosen) for chosen in asked) == [1] * ROUNDS_HERE + [3] * ROUNDS_HERE


def test_a_rewritten_sentence_may_not_claim_more_or_gather_citations():
    old = "They are reported to be better [W1] and may cost less [W2]."
    assert acceptable("Reported gains [W1] may come at a lower cost [W2].", old)
    assert not acceptable("It often fails [W1].", "It can fail [W1].") and acceptable("It is prone to fail [W1].", "It can fail [W1].")
    assert not acceptable("They are better [W1] and cost less [W2].", old) and not acceptable("They may be better and cost less [W1, W2].", old)


def test_own_work_and_special_cases_stay_what_they_are():
    assert not acceptable("Two generators were proposed.", "We proposed two generators.") and not acceptable("We tested both.", "Both were tested.")
    assert acceptable("Our two generators came first.", "We proposed two generators.")
    assert not acceptable("For rare classes, it is better.", "It is better, especially for rare classes.") and acceptable("It is better, in particular for rare classes.", "It is better, especially for rare classes.")
    assert acceptable("It needs much data.", "It is particularly hungry for data.")


def test_a_rewritten_sentence_is_direct_and_keeps_its_terms():
    old = "Manual labels also tend to be wider than the cracks they describe."
    assert acceptable("Annotators also tend to label cracks wider than they are.", old)
    assert not acceptable("It is also observed that the manual labels for cracks tend to be broader than the actual cracks they represent.", old)
    asked = check("A swapped one [W1].", *[{0: "Still a swapped one [W1]."}] * ROUNDS_HERE, words=None)[2]
    assert len(asked) == ROUNDS_HERE and all("ordinary words" not in rewrite_messages(chosen)[1]["content"] for chosen in asked)
    assert all("standard name" in rules and "Be direct" in rules for rules in (REWRITE, WORDINGS))


def test_words_in_the_same_order_and_in_any_order():
    assert in_order([[1, 0], [0, 1]]) == (2, 2) and in_order([[0, 1], [1, 0]]) == (1, 1) and in_order([[0.5]]) == (0, 0)
    assert in_any_order([[0, 1], [1, 0]]) == (2, 2, [0, 1]) and in_any_order([[1], [1]])[:2] == (1, 1) and in_any_order([[0.5]]) == (0, 0, [])


def test_no_program_on_this_computer():
    closeness = Closeness(["A."], Settings.load())
    assert closeness.compare(["B."]) is None and closeness.compare([]) == []
    closeness.close()


def test_sources_know_their_paper(project):  # noqa: F811
    material = collect(project, [paper["id"] for paper in project.overview()])
    assert [source.text for source in material.sentences] == ["Cracks matter.", "Steel rusts.", "Bridges fail.", "Nobody knows why."]
    assert material.sentences[0].title and material.sentences[0].paper != material.sentences[2].paper


# A run

YES, NO = (f'{{"1": {{"differs": "-", "same": "{answer}"}}}}' for answer in ("yes", "no"))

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
    draft, asked = go(project, [("A swapped one [W1].", 0.1), ("1a: A new one [W1].", 0.02), (YES, 0.01)])
    assert (draft["text"], draft["state"], [problem["code"] for problem in draft["problems"]]) == ("A new one [W1].", "done", ["rewritten"])
    assert draft["cost"] == pytest.approx(0.13) and asked[1]["max_tokens"] < asked[0]["max_tokens"] and asked[1]["provider"]["data_collection"] == "deny"


def test_no_rewriting_over_the_limit_or_after_stop(project):  # noqa: F811
    for options in ({"limit": 5.0, "stop_at": 1}, {"limit": 5.0}):
        draft, asked = go(project, [("A swapped one [W1].", 0.1 if "stop_at" in options else 4.99)], **options)
        assert (draft["text"], draft["state"], draft["problems"][0]["code"], len(asked)) == ("A swapped one [W1].", "done", "close", 1)


def test_an_unknown_cost_of_rewriting_is_not_hidden(project):  # noqa: F811
    draft = go(project, [("A swapped one [W1].", 0.1), ("1: A new one [W1].", None), (YES, 0.01)])[0]
    assert draft["cost"] is None and draft["state"] == "done"


def test_a_run_does_not_take_a_sentence_that_says_something_else(project):  # noqa: F811
    draft, asked = go(project, [("A swapped one [W1].", 0.1), ("1: A new one [W1].", 0.02), (NO, 0.01), ("1: Nothing new", 0.02), ("No wordings", 0.02)])
    assert (draft["text"], draft["state"], draft["problems"][0]["code"], len(asked)) == ("A swapped one [W1].", "done", "close", 5)


@pytest.mark.parametrize("small, back, taken", [(True, NO, False), (True, YES, True), (False, NO, True)])
def test_a_small_model_compares_the_two_sentences_also_the_other_way_round(project, monkeypatch, small, back, taken):  # noqa: F811
    judged = []

    class Here:
        def __init__(self, *_):
            pass

        def __enter__(self):
            return self

        def write(self, key, content, *_):
            asked = content["messages"][1]["content"]
            if "Old: " in asked:
                judged.append(asked)
            return {"text": back if "Old: A new one" in asked else YES, "finish": "stop", "cost": 0.0}

        def close(self):
            pass

    answers = iter(["A swapped one [W1].", "1: A new one [W1]."])
    monkeypatch.setattr("assimilator.drafting.local.is_small", lambda _: small)
    runs = DraftRuns(lambda key, content, stop, on_start, *_: on_start() or {"text": next(answers, ""), "finish": "stop", "cost": 0.1}, lambda _: Fake(), local_writer=Here)
    ids = runs.start("p", project, MATERIAL, {**MODEL, "checker": "local/one"}, {**OPTIONS, "drafts": 1}, "key", 5.0)
    runs.wait(20)
    assert (project.draft(ids[0])["text"] == "A new one [W1].") == taken and len(judged) == 1 + small


def test_only_known_small_models_get_the_second_look():
    assert [is_small(PREFIX + model.id) for model in MODELS] == [model.parts for model in MODELS] and not is_small("online/one")


def test_a_rewritten_sentence_keeps_the_standard_terms():
    subject = subject_of("Cracks harm roads. The crack grows, and cracking is seen with these images. " * 20 + "With that and with those, which were found with them. " * 40)
    assert "crack" in subject and not {"with", "that", "thos"} & set(subject)
    old = "Generative adversarial networks (GANs) [W22] have been applied widely to crack imagery."
    assert acceptable("Many studies apply GANs [W22] to crack images.", old, ["crack"]) and acceptable("Many studies apply generative adversarial networks [W22] to cracks.", old, ["crack"])
    assert not acceptable("Two-network generative models [W22] serve many crack studies.", old, ["crack"]) and not acceptable("GANs [W22] see wide use in fissure photography.", old, ["crack"])
    assert not acceptable("It is new [].", "It is novel.")
    assert subject_of("") == [] and subject_of("Crack.") == []
