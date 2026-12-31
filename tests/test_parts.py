"""Writing part by part, with made-up answers."""
import json

import pytest

from assimilator.drafting.material import collect
from assimilator.drafting.parts import ALIKE, CONTRIBUTIONS, GAP, NO_CONTRIBUTIONS, PART, Unusable, faults, names_contributions, write_parts
from assimilator.drafting.runs import DraftRuns
from assimilator.drafting.style import with_style
from test_drafting import library, project, store  # noqa: F401
from test_original import Fake
from test_writing import MODEL, OPTIONS

THEMES = [{"title": "Steel", "focus": "On steel."}, {"title": "Wood", "focus": "On wood."}, {"title": "Stone", "focus": "On stone."}]


def alike(sentences):
    return [[1.0 if one == other else 0.1 for other in sentences] for one in sentences]


class Model:
    """Plans three themes, puts all papers into the first and gives the answers for the parts one after another."""

    def __init__(self, *answers, contributions=True, place=1):
        self.answers, self.contributions, self.place, self.tasks = list(answers), contributions, place, []

    def __call__(self, rules, task, form, length=0):
        if form and "related" in form["properties"]:
            return json.dumps({"subject": "Cracks.", "wishes": "", "contributions": ["test a new drill on steel"] if self.contributions else ["My topic"], "related": THEMES})
        if form:
            return json.dumps({name: self.place for name in form["required"]})
        assert rules == PART
        self.tasks.append(task)
        return self.answers.pop(0) if self.answers else f"Sentence {len(self.tasks)} [W{self.work}]."


@pytest.fixture
def material(project):  # noqa: F811
    found = collect(project, [paper["id"] for paper in project.overview()])
    Model.work = next(iter(found.sections))
    return found


def write(material, model, request="My topic: I look at old steel. We test a new drill on steel."):
    return write_parts(material, request, 1000, model, alike, lambda _: None)


def test_every_part_has_its_own_task(material):
    model = Model()
    text = write(material, model)
    assert text.split("\n\n") == [f"Sentence {number} [W{Model.work}]." for number in range(1, 5)] and len(model.tasks) == 4  # themes without papers are left out
    importance, steel, gap, last = model.tasks
    assert "My topic" not in importance and "My topic" not in steel and "My topic" in gap and "My topic" in last
    assert '"Steel"' in steel and "Sentence 1" in steel and f"- {GAP}\n- {CONTRIBUTIONS}" in steel and "Introductions of the collected papers" not in last


def test_without_contributions_the_user_is_asked_for_them(material):
    text = write(material, Model(contributions=False))
    assert text.endswith(NO_CONTRIBUTIONS) and len(text.split("\n\n")) == 4


def test_a_topic_is_no_contribution():
    request = "Write an introduction on cracks in old bridges.\n\nMy paper's topic: drawing cracks as graphs, so that they can be checked.\nMy main contributions:"
    assert not names_contributions(["drawing cracks as graphs, so that they can be checked"], request) and not names_contributions(["My main contributions:"], request)
    assert not names_contributions(["a new method that nobody asked for"], request) and not names_contributions([], request)
    assert names_contributions(["A public set of labelled photographs."], f"{request} a public set of labelled photographs")


def test_a_part_that_repeats_or_cites_nothing_is_written_again(material):
    good = f"Good [W{Model.work}]."
    model = Model(good, good, "No. Citation. Here.", f"Better [W{Model.work}].")
    assert write(material, model).split("\n\n")[:2] == [good, f"Better [W{Model.work}]."]


def test_a_sentence_that_is_still_repeated_is_taken_out(material):
    tag = f"[W{Model.work}]"
    again = f"Same {tag}. New {tag}. More {tag}."
    assert write(material, Model(f"Same {tag}.", again, again, again)).split("\n\n")[1] == f"New {tag}. More {tag}."


def test_faults():
    assert faults("", "", True, alike)[0] > 100 and faults("A one.", "A one.", False, alike) == (2, [0]) and ALIKE < 1
    assert faults("", "One thing. Another thing.", True, alike) == (1, []) and faults("A one.", "A one.", False, lambda _: None) == (0, [])


def test_no_paper_fits_a_theme(material):
    assert write(material, Model(place=0)).count("Sentence") == 4


@pytest.mark.parametrize("answer", ["", "no JSON"])
def test_no_plan(material, answer):
    with pytest.raises(Unusable):
        write_parts(material, "", 1000, lambda *_: answer, alike, lambda _: None)


def test_only_some_papers(material):
    work = Model.work
    text = material.only([work])
    assert f"## [W{work}]" in text and text.count("## [W") == 1 and all(f"[W{cited}] " in text for cited in material.sections[work][1])


class Alike(Fake):
    def alike(self, sentences):
        return alike(sentences)


def test_a_run_in_parts(project, material):  # noqa: F811
    model = Model(place=1)

    def write(key, content, stop, on_start, on_text, ask):
        on_start()
        form = content.get("response_format", {}).get("json_schema", {}).get("schema")
        if form and "1" in form["properties"]:
            text = json.dumps({number: {"reason": "", "verdict": "yes"} for number in form["required"]})
        else:
            text = model(content["messages"][0]["content"], content["messages"][1]["content"], form)
        if len(model.tasks) == stop_at:
            stop.set()
        return {"text": text, "finish": "stopped" if stop.is_set() else "stop", "cost": 0.0}

    class Writer:
        def __init__(self, *_): self.write = write  # noqa: E704
        def __enter__(self): return self  # noqa: E704
        def __exit__(self, *_): pass  # noqa: E704

    for stop_at, state, sentences in ((99, "done", 4), (3, "stopped", 2)):
        model.tasks.clear()
        runs = DraftRuns(None, lambda _: Alike(), Writer)
        [draft_id] = runs.start("p", project, material, {**MODEL, "local": True, "parts": True}, {**OPTIONS, "drafts": 1, "prompt": "We test a new drill on steel."}, "", 5.0)
        runs.wait(20)
        draft = project.draft(draft_id)
        assert (draft["state"], draft["text"].count("Sentence"), draft["cost"]) == (state, sentences, 0.0)


def test_every_part_gets_the_style_but_the_plan_does_not(material):
    model, plans = Model(), []

    def ask(rules, task, form, length=0):
        if form:
            plans.append(task)
        return model(rules, task, form, length)

    write(material, ask, with_style("My topic", "Short sentences."))
    assert len(plans) == 2 and all("Short sentences." not in task for task in plans) and model.tasks and all(task.count("Short sentences.") == 1 for task in model.tasks)
