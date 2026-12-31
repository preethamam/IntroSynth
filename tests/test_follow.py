"""Follow-up changes of a draft, with made-up answers. No test here may reach the network or a paid model."""
import json
import threading

import pytest
from fastapi.testclient import TestClient

from assimilator.drafting import local, openrouter
from assimilator.drafting.compare import compare
from assimilator.drafting.follow import Change, Unusable, change_in_parts, problems_after, sentences_of, span_of
from assimilator.drafting.material import collect
from assimilator.drafting.openrouter import Models, OpenRouterError
from assimilator.drafting.runs import DraftRuns
from assimilator.server.app import create_app
from assimilator.settings import Settings
from assimilator.store import Project
from test_drafting import OFFER, add, library, project, store  # noqa: F401
from test_original import Fake
from test_parts import Alike, alike
from test_writing import MATERIAL, MODEL

TEXT = "Cracks matter [W1]. They grow.\n\n## Steel\n\nSteel rusts [W2]. Rust spreads."


def change(text=TEXT, request="Shorten it", first=None, last=None, **more):
    return Change(text, request, None if first is None else span_of(text, first, last), **more)


# What the model is asked, and what is done with its answer

def test_the_whole_draft_is_asked_for_by_paragraph():
    system, user = change(prompt="On cracks", earlier=["Add rust"]).messages(MATERIAL)
    source, task = user["content"]
    assert source["text"] == MATERIAL.text and "Cite only works from the list" in system["content"] and "that is plagiarism too" in system["content"]
    assert "=== 1 (4 words)\nCracks matter [W1]. They grow." in task["text"] and "=== 2" in task["text"] and "On cracks" in task["text"] and "- Add rust" in task["text"] and task["text"].endswith("Shorten it")


def test_only_the_paragraphs_in_the_answer_change():
    assert change().apply("=== 1 (4 words)\nCracks matter much [W1].\n") == TEXT.replace("Cracks matter [W1]. They grow.", "Cracks matter much [W1].")
    assert change().apply("=== 3\nSteel rusts [W2].\n\nA new one [W1].") == "Cracks matter [W1]. They grow.\n\n## Steel\n\nSteel rusts [W2].\n\nA new one [W1]."
    assert change().apply("=== 2\n(deleted)\n\n=== 3\n(deleted)") == "Cracks matter [W1]. They grow."


@pytest.mark.parametrize("answer", ["Sure, I can help.", "=== 9\nNew.", "=== 1\n\n=== 2\nNew.", "=== 1\nCracks matter [W1]. They grow.", "=== 1\n(deleted)\n=== 2\n(deleted)\n=== 3\n(deleted)", ""])
def test_an_answer_that_does_not_fit_changes_nothing(answer):
    with pytest.raises(Unusable):
        change().apply(answer)


def test_only_the_selected_sentences_change():
    one = change(first=1, last=1)
    assert "<<<PASSAGE They grow. PASSAGE>>>" in one.messages(MATERIAL)[1]["content"][1]["text"]
    assert one.apply("They grow fast [W1].") == TEXT.replace("They grow.", "They grow fast [W1].")
    assert one.apply("<<<PASSAGE They grow fast. PASSAGE>>>") == TEXT.replace("They grow.", "They grow fast.")
    assert one.apply("(deleted)") == TEXT.replace(" They grow.", "")
    assert change(first=2, last=2).apply("(deleted)") == TEXT.replace("Steel rusts [W2]. ", "")
    assert change(first=1, last=2).apply("One [W2].") == "Cracks matter [W1]. One [W2]. Rust spreads."
    with pytest.raises(Unusable):
        one.apply(" ")
    assert span_of(TEXT, 1, 9) is None and span_of(TEXT, 2, 1) is None


def test_problems_stay_with_sentences_that_stay():
    old = [{"code": "support", "message": "S", "text": "Cracks matter."}, {"code": "close", "message": "C", "text": "Steel rusts."}, {"code": "form", "message": "F", "text": "Cracks matter."}, {"code": "unsure", "message": "U", "text": ""}]
    text = TEXT.replace("Steel rusts [W2].", "Steel often rusts.")
    found = problems_after(change(problems=old), text, [{"code": "close", "message": "C", "text": "New."}])
    assert [(problem["code"], problem["text"]) for problem in found] == [("uncited", "Steel often rusts."), ("close", "New."), ("support", "Cracks matter."), ("unsure", "")]


# A small model on this computer

def test_a_small_model_plans_first(project):  # noqa: F811
    material = collect(project, [paper["id"] for paper in project.overview()])
    work = next(iter(material.sections))
    text = f"One [W{work}].\n\nTwo here.\n\nThree now."
    asked = []

    def ask(rules, task, form, words):
        asked.append(task)
        if form:
            return json.dumps({"changes": [{"paragraph": 1, "what": "add after", "task": "On rust"}, {"paragraph": 1, "what": "rewrite", "task": "Say more"}, {"paragraph": 2, "what": "delete", "task": ""}]})
        return f"Rust [W{work}, W999]." if "On rust" in task else f"One more [W{work}]."

    assert change_in_parts(change(text), material, ask, alike) == f"One more [W{work}].\n\nRust [W{work}].\n\nThree now." and len(asked) == 3
    assert change_in_parts(change(text, first=1, last=1), material, lambda *_: "Two there.", alike) == text.replace("Two here", "Two there")
    for answer in ("", "no plan"):
        with pytest.raises(Unusable):
            change_in_parts(change(text), material, lambda *_, answer=answer: answer, alike)
    with pytest.raises(Unusable):  # an empty answer must not delete anything
        change_in_parts(change(text, first=1, last=1), material, lambda *_: "", alike)
    answers = [f"One [W{work}]. A new one [W{work}]. Another [W{work}].", f"Two [W{work}]. One [W{work}]. Three now."]  # it repeats the text around the passage
    assert change_in_parts(change(text, first=1, last=1), material, lambda *_: answers.pop(0), alike) == f"One [W{work}].\n\nA new one [W{work}]. Another [W{work}].\n\nThree now."


def test_no_request_can_remove_the_citations(project):  # noqa: F811
    material = collect(project, [paper["id"] for paper in project.overview()])
    for one, answer in ((change(first=0, last=0), "Cracks matter."), (change(), "=== 1\nCracks matter a lot.")):
        with pytest.raises(Unusable, match="citations"):
            one.apply(answer)
    with pytest.raises(Unusable, match="citations"):
        change_in_parts(change(first=0, last=0), material, lambda *_: "Cracks matter.", alike)
    assert change().apply("=== 1\n(deleted)").startswith("## Steel")


def test_a_split_sentence_is_not_reported():
    assert problems_after(change(), TEXT.replace("Steel rusts [W2].", "Steel often rusts. It does so quickly [W2]."), []) == []


# Differences

def test_compare():
    new = TEXT.replace("They grow.", "They grow very fast.")
    parts = compare(TEXT, new)
    without = lambda kind: "".join(part["text"] for part in parts if part["kind"] != kind).replace(" .", ".")
    assert without("added") == TEXT and without("removed") == new and [part["text"] for part in parts if part["kind"] != "same"] == ["very fast"]
    assert compare(TEXT, TEXT) == [{"kind": "same", "text": TEXT}]
    assert [part["kind"] for part in compare("a b c d e f [W1, W2].", "a b c d e f [W1].")] == ["same", "removed", "same"]


def test_citations_are_compared_one_by_one():
    parts = [(part["kind"], part["text"]) for part in compare("Steel rusts [W1, W2, W3]. It bends [W4].", "Steel rusts [W3, W5]. It bends [W6].")]
    assert parts == [("same", "Steel rusts [W3]"), ("added", "[W5]"), ("removed", "[W1, W2]"), ("same", ". It bends "), ("added", "[W6]"), ("removed", "[W4]"), ("same", ".")]
    assert compare("The mask matters [W1]. Steel rusts, too [W2], and bends.", "The mask matters. Steel rusts, too, and bends.") == [
        {"kind": "same", "text": "The mask matters"}, {"kind": "removed", "text": "[W1]"}, {"kind": "same", "text": ". Steel rusts, too"}, {"kind": "removed", "text": "[W2]"}, {"kind": "same", "text": ", and bends."}]  # the word before a lost citation has not changed


# A run

def finished(project, text=TEXT, model="a/best", problems=()):  # noqa: F811
    ids = {f"W{number}": f"W{work['id']}" for number, work in enumerate(project.works(), 1)}
    for old, new in ids.items():
        text = text.replace(old, new)
    draft_id = project.add_drafts(1, prompt="On cracks", length=500, model=model, model_name="Best")[0]
    project.save_draft(draft_id, text=text, state="done", cost=1.0, problems=list(problems))
    return project.draft(draft_id)


def go(project, write, parent, one, limit=2.0, closeness=None):  # noqa: F811
    material = collect(project, [paper["id"] for paper in project.overview()])
    runs = DraftRuns(write, lambda _: closeness or Fake())
    draft_id = runs.change("p", project, material, MODEL, parent, one, 0.5, "key", limit)
    runs.wait(20)
    return project.draft(draft_id)


def test_a_change_is_a_new_version_and_only_new_sentences_are_checked(project):  # noqa: F811
    parent = finished(project)
    judged = []

    def write(key, content, stop, on_start, on_text, ask):
        on_start()
        system = content["messages"][0]["content"]
        if "check citations" in system:
            judged.append(content["messages"][1]["content"].split("# Citations to check")[1])
            return {"text": '{"1": {"reason": "", "verdict": "yes"}}', "finish": "stop", "cost": 0.01}
        on_text("=== 1 Cracks")
        return {"text": f"=== 1\nCracks matter a lot [W{project.works()[0]['id']}].", "finish": "stop", "cost": 0.1}

    new = go(project, write, parent, change(parent["text"]))
    assert (new["state"], new["family"], new["version"], new["parent"], new["change"], new["prompt"]) == ("done", parent["id"], 2, parent["id"], "Shorten it", "On cracks")
    assert new["text"].startswith("Cracks matter a lot") and new["text"].endswith("Rust spreads.") and new["cost"] == pytest.approx(0.11) and new["works"]
    assert len(judged) == 1 and "matter a lot" in judged[0] and "Steel rusts" not in judged[0]
    assert project.draft(parent["id"])["text"] == parent["text"] and project.spent_on_changes(parent["id"]) == pytest.approx(0.11)
    project.delete_draft(new["id"])
    assert project.spent_on_changes(parent["id"]) == pytest.approx(0.11)  # deleting does not give new money


@pytest.mark.parametrize("answer, words", [({"text": "Hello", "finish": "stop"}, "form"), ({"text": "=== 1\nCra", "finish": "length"}, "too long"), ({"text": "=== 1\nCra", "finish": "error"}, "broke off")])
def test_a_failed_change_is_paid_but_not_used(project, answer, words):  # noqa: F811
    parent = finished(project)
    new = go(project, lambda *_: {**answer, "cost": 0.1}, parent, change(parent["text"]))
    assert (new["state"], new["text"], new["cost"]) == ("failed", "", 0.1) and words in new["error"]


def test_invented_works_are_removed_from_a_change(project):  # noqa: F811
    parent = finished(project)
    new = go(project, lambda *_: {"text": "They grow [W999].", "finish": "stop", "cost": None}, parent, change(parent["text"], first=1, last=1))
    assert new["text"] == parent["text"] and "invented" in [problem["code"] for problem in new["problems"]] and project.spent_on_changes(parent["id"]) == 0.5  # not known, so the estimate counts


def test_a_change_cannot_copy_a_source(project):  # noqa: F811
    parent = finished(project)
    paper = add(project, "c.pdf", "Rust eats the steel of old bridges until nothing is left of them [1].", ["Clark. Bridges. 2003."])
    project.save_works([{"entries": [entry["id"]], "papers": [paper], "record": None, "text": entry["text"]} for entry in project.entries()][:1])
    quote = "They grow. Rust eats the steel of old bridges until nothing is left of them."
    new = go(project, lambda *_: {"text": quote, "finish": "stop", "cost": 0.0}, parent, change(parent["text"], first=1, last=1))
    assert new["state"] == "done" and new["text"] == parent["text"] and [problem["code"] for problem in new["problems"]] == ["left out"]


def test_an_older_project_keeps_its_drafts(project, tmp_path):  # noqa: F811
    path = tmp_path / "old.sqlite"
    with Project(path) as old:
        draft_id = old.add_drafts(1, prompt="", length=1, model="m", model_name="M")[0]
        for name in ("family", "version", "parent", "change", "part", "planned", "edited", "questions"):
            old._db.execute(f"ALTER TABLE drafts DROP COLUMN {name}")
        old._db.execute("PRAGMA user_version = 5")
    with Project(path) as old:
        draft = old.draft(draft_id)
        assert (draft["family"], draft["version"], draft["change"]) == (draft_id, 1, "")


# The server

ADDRESS = "/api/projects/p/drafts"


def answer(key, content, stop, on_start, on_text, ask):
    on_start()
    return {"text": "They grow fast.", "finish": "stop", "cost": 0.01}


@pytest.fixture
def app(library, store):  # noqa: F811
    store[openrouter.SERVICE, openrouter.USER] = "sk-or"
    app = create_app(library, "secret", models=Models(lambda _: OFFER), drafts=DraftRuns(answer, lambda _: Fake()))
    with TestClient(app, base_url="http://127.0.0.1:5000", cookies={"introsynth": "secret"}) as client:
        client.runs = app.state.drafts
        yield client


def test_change_over_the_server(app, project, store):  # noqa: F811
    parent = finished(project, TEXT.replace("Cracks", "Cracks \U0001d465"))
    here = f"{ADDRESS}/{parent['id']}"
    shown = app.get(here).json()
    assert len(shown["sentences"]) == 4 and shown["sentences"][2][0] == parent["text"].index("Steel rusts") + 1  # JavaScript counts the letter x as two
    part = {"request": "Faster", "first": 1, "last": 1}
    found = app.post(f"{here}/estimate", json=part).json()
    assert found["models"][0]["id"] == "a/best" and found["left"] == found["limit"] == 2.0 and found["papers"] == 1
    whole = app.post(f"{here}/estimate", json={"request": "Faster"}).json()["models"][0]
    order = {**part, "model": "a/best", "cost": found["models"][0]["cost"]}
    assert whole["cost"] >= order["cost"] > 0
    assert app.post(f"{here}/change", json={**order, "request": "  "}).status_code == 422
    assert "Select it again" in app.post(f"{here}/change", json={**order, "last": 9}).json()["detail"]
    assert "have changed" in app.post(f"{here}/change", json={**order, "cost": order["cost"] / 2}).json()["detail"]
    Settings.save(change_limit=order["cost"] / 2)
    assert "what is left" in app.post(f"{here}/change", json=order).json()["detail"]
    Settings.save(change_limit=2.0, draft_limit=0.0001)  # the limit for new drafts is another one
    new = app.post(f"{here}/change", json=order).json()["id"]
    app.runs.wait(10)
    row = app.get(ADDRESS).json()["drafts"][0]
    assert (row["id"], row["family"], row["version"], row["change"], row["state"]) == (new, parent["id"], 2, "Faster", "done")
    assert app.get(f"{ADDRESS}/{new}").json()["part"] == "They grow."
    kinds = [one["kind"] for one in app.get(f"{ADDRESS}/{new}/compare/{parent['id']}").json()]
    assert kinds == ["same", "added", "same"]
    assert app.post(f"{here}/estimate", json=part).json()["left"] < 2.0
    store.clear()
    assert app.post(f"{here}/estimate", json=part).json()["models"] == [] and "key" in app.post(f"{here}/change", json=order).json()["detail"]
    assert app.delete(f"{ADDRESS}/{new}?versions=true").status_code == 200 and app.get(ADDRESS).json()["drafts"] == []


def test_a_model_on_this_computer_can_change_a_draft_without_internet(library, project, store, monkeypatch):  # noqa: F811
    store[openrouter.SERVICE, openrouter.USER] = "sk-or"
    monkeypatch.setattr(local, "offer", lambda _: [{**MODEL, "frontier": False, "id": "local/gemma4-e4b", "local": True, "parts": True, "prices": [{"from": 0, "read": 0.0, "write": 0.0}]}])
    monkeypatch.setattr(local, "downloaded", lambda *_: True)
    monkeypatch.setattr(Settings, "has_paddle", lambda *_: True)

    def offline(_):
        raise OpenRouterError("OpenRouter could not be reached.")

    parent = finished(project)
    with TestClient(create_app(library, "secret", models=Models(offline)), base_url="http://127.0.0.1:5000", cookies={"introsynth": "secret"}) as client:
        found = client.post(f"{ADDRESS}/{parent['id']}/estimate", json={"request": "x"}).json()
    assert [(row["id"], row["cost"], row["local"]) for row in found["models"]] == [("local/gemma4-e4b", 0, True)] and "could not be reached" in found["note"]


def test_changes_build_on_each_other(app, project):  # noqa: F811
    first = finished(project)
    second = project.add_change(first, 0.1, change="Add rust", part="", model="m", model_name="M")
    project.save_draft(second, text="They grow.", state="done", cost=0.1)
    seen = threading.Event()

    def look(key, content, *_):
        assert "- Add rust" in content["messages"][1]["content"][1]["text"]
        seen.set()
        return {"text": "They grow fast.", "finish": "stop", "cost": 0.01}

    app.runs._write = look
    part = {"request": "Faster", "first": 0, "last": 0}
    row = app.post(f"{ADDRESS}/{second}/estimate", json=part).json()["models"][0]
    third = app.post(f"{ADDRESS}/{second}/change", json={**part, "model": row["id"], "cost": row["cost"]}).json()["id"]
    app.runs.wait(10)
    assert seen.is_set() and project.draft(third)["version"] == 3 and project.draft(third)["family"] == first["id"]


def test_a_failed_change_on_this_computer_costs_nothing(project):  # noqa: F811
    class Writer:
        def __init__(self, *_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def write(self, key, content, *_):
            return {"text": "Cracks matter.", "finish": "stop", "cost": 0.0}

    parent = finished(project)
    runs = DraftRuns(None, lambda _: Alike(), Writer)
    draft_id = runs.change("p", project, collect(project, [paper["id"] for paper in project.overview()]), {**MODEL, "id": "local/m", "local": True}, parent, change(parent["text"], first=0, last=0), 0.0, "", 2.0)
    runs.wait(20)
    draft = project.draft(draft_id)
    assert (draft["state"], draft["cost"], draft["text"]) == ("failed", 0.0, "") and "citations" in draft["error"]
