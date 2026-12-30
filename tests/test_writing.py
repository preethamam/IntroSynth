"""Writing drafts, with made-up answers. No test here may reach the network, a paid model or the real password store."""
import json
import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from assimilator.drafting import openrouter, writer
from assimilator.drafting.check import cited, clean, copied
from assimilator.drafting.estimate import THINKING
from assimilator.drafting.material import Material
from assimilator.drafting.openrouter import Models
from assimilator.drafting.prompts import RULES, WAYS, messages
from assimilator.drafting.runs import Busy, DraftRuns
from assimilator.drafting.writer import DraftError, body, cost_of, write
from assimilator.server.app import create_app
from assimilator.settings import Settings
from test_drafting import OFFER, library, project, store  # noqa: F401 (fixtures; store also blocks the network)

MODEL = {"id": "anthropic/m", "name": "M", "quality": 50, "context": 1_000_000, "thinks": True, "prices": [{"from": 0, "read": 2e-6, "write": 1e-5}]}
MATERIAL = Material("Cracks matter [W1].", "[W1] Adams\n[W2] Brown", 1, 2)
OPTIONS = {"prompt": "Cracks", "drafts": 3, "words": 1000}


# Checks

def test_cited():
    assert cited("A [W12]. B [W3, W12]; C [W3; W4].") == [12, 3, 4]


def test_invented_works_are_removed_and_reported():
    text, problems = clean("Cracks matter [W1, W99]. Steel rusts [W98]. Nobody knows [?].", {1})
    assert text == "Cracks matter [W1]. Steel rusts. Nobody knows."
    assert [(problem["code"], problem["text"]) for problem in problems] == [("invented", "Cracks matter."), ("invented", "Steel rusts."), ("invented", "Nobody knows.")]


@pytest.mark.parametrize("other", ["[12]", "[3, 4]", "(Adams et al., 2001)", "(Adams and Brown, 2001)", "as in W7"])
def test_other_forms_of_citation_are_reported(other):
    assert [problem["code"] for problem in clean(f"Good [W1]. Bad {other}.", {1})[1]] == ["form"]


def test_a_text_without_problems():
    assert clean("In 2001 (see above), cracks grew by 12% [W1].", {1}) == ("In 2001 (see above), cracks grew by 12% [W1].", [])
    assert [problem["code"] for problem in clean("No citation.", {1})[1]] == ["none"]


def test_copied_words():
    source = "Before. Cracks in concrete bridges are one of the first signs of damage that inspectors look for every year [W1]. After."
    problems = copied("My own start: cracks in concrete bridges are one of the first signs of damage [W2] that inspectors look for, and more.", source)
    assert problems == ["cracks in concrete bridges are one of the first signs of damage that inspectors look for"]
    assert copied("Cracks in concrete bridges are one of them. That is all.", source) == []


# What is asked

def test_each_draft_gets_the_same_material_and_a_way_of_its_own():
    first, second = (messages(MATERIAL, "Cracks", 1000, number, 3, cache=True) for number in (1, 2))
    assert first[0] == second[0] == {"role": "system", "content": RULES}
    assert first[1]["content"][0] == second[1]["content"][0] == {"type": "text", "text": MATERIAL.text, "cache_control": {"type": "ephemeral"}}
    assert WAYS[0] in first[1]["content"][1]["text"] and WAYS[1] in second[1]["content"][1]["text"]
    only = messages(MATERIAL, " ", 1000, 1, 1)[1]["content"]
    assert "cache_control" not in only[0] and WAYS[0] not in only[1]["text"] and "common subject" in only[1]["text"]


def test_the_request_limits_the_price_and_forbids_collecting():
    content = body(MODEL, [], 1000, 5000, "s")
    assert content["provider"]["data_collection"] == "deny" and content["provider"]["max_price"] == pytest.approx({"prompt": 2, "completion": 10}, rel=0.01)
    assert content["max_tokens"] > THINKING and content["reasoning"] == {"max_tokens": THINKING}
    assert "reasoning" not in body({**MODEL, "thinks": False}, [], 1000, 5000, "s")
    assert body({**MODEL, "id": "google/g"}, [], 1000, 5000, "s")["reasoning"] == {"effort": "low"}


# The answer of the model

class Answer(list):
    headers = {"X-Generation-Id": "g"}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


def part(text=None, finish=None, **more):
    return b"data: " + json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": finish}], **more}).encode() + b"\n"


def run(lines, stop=None, ask=lambda *_: {"total_cost": 0.5}):
    seen = []
    result = write("key", {}, stop or threading.Event(), lambda: seen.append("start"), seen.append, ask, open_stream=lambda *_: Answer(lines), wait=0)
    return result, seen


def test_an_answer_is_read_as_it_comes():
    result, seen = run([b": OPENROUTER PROCESSING\n", b"\n", part(""), part("Cracks "), part("matter."), part(finish="stop"), b'data: {"choices": [], "usage": {"cost": 0.25}}\n', b"data: [DONE]\n"])
    assert result == {"text": "Cracks matter.", "finish": "stop", "cost": 0.25} and seen == ["start", "Cracks ", "Cracks matter."]


def test_an_answer_that_breaks_off_keeps_its_text_and_asks_for_the_cost():
    assert run([part("Cracks"), b'data: {"error": {"message": "x"}, "choices": []}\n'])[0] == {"text": "Cracks", "finish": "error", "cost": 0.5}
    assert run([part("Cracks"), b"data: {broken\n"])[0]["finish"] == "error"
    assert run([part("Cracks")])[0]["finish"] == "error"  # no reason was given for the end


def test_stop():
    stop = threading.Event()
    stop.set()
    assert run([part("Cracks")], stop)[0] == {"text": "", "finish": "stopped", "cost": 0.5}


def test_an_unknown_cost_is_not_guessed():
    def fails(*_):
        raise openrouter.OpenRouterError("no")

    assert cost_of("key", "g", fails, wait=0) is None and cost_of("key", None, fails, wait=0) is None


@pytest.mark.parametrize("again, tries", [(True, 3), (False, 1)])
def test_only_passing_errors_are_tried_again(again, tries):
    asked = []

    def refuse(*_):
        asked.append(1)
        raise DraftError("Overloaded", again)

    with pytest.raises(DraftError):
        write("key", {}, threading.Event(), None, None, None, open_stream=refuse, wait=0)
    assert len(asked) == tries


# A run

def good(text="Cracks matter [W1].", cost=0.01):
    def answer(key, content, stop, on_start, on_text, ask):
        on_start()
        on_text(text)
        return {"text": text, "finish": "stop", "cost": cost}
    return answer


def go(project, write, options=OPTIONS, limit=5.0, material=MATERIAL):
    runs = DraftRuns(write)
    ids = runs.start("p", project, material, MODEL, options, "key", limit)
    runs.wait(20)
    assert not runs.active()
    return [project.draft(draft_id) for draft_id in ids]


def test_a_run_saves_every_draft(project):
    drafts = go(project, good("Cracks matter [W1, W2]."))
    assert [draft["state"] for draft in drafts] == ["done"] * 3 and drafts[0]["cost"] == 0.01 and drafts[0]["model_name"] == "M"
    assert drafts[0]["works"]["1"]["text"] and set(drafts[0]["works"]) == {"1", "2"}  # kept with the draft


def test_a_work_that_the_model_was_not_given_is_not_accepted(project):
    known = [work["id"] for work in project.works()]
    draft = go(project, good(f"Cracks matter [W{known[-1]}]."), {**OPTIONS, "drafts": 1})[0]
    assert draft["text"] == "Cracks matter." and [problem["code"] for problem in draft["problems"]] == ["invented", "none"]


def test_the_others_begin_after_the_first_has_read_the_material(project):
    begun, lock = [], threading.Lock()
    waiting = threading.Barrier(2, timeout=10)  # the second and the third are written at the same time

    def answer(key, content, stop, on_start, on_text, ask):
        with lock:
            begun.append(content["session_id"])
            alone = len(begun) == 1
        if alone:
            assert not stop.wait(0.2) and len(begun) == 1
            on_start()
        else:
            waiting.wait()
        return {"text": "A [W1].", "finish": "stop", "cost": 0.01}

    assert [draft["state"] for draft in go(project, answer)] == ["done"] * 3 and len(set(begun)) == 1


def test_a_run_ends_at_the_limit(project):
    drafts = go(project, lambda *_: {"text": "A [W1].", "finish": "stop", "cost": 4.99})  # dearer than expected
    assert [draft["state"] for draft in drafts] == ["done", "failed", "failed"] and "limit" in drafts[1]["error"]


def test_failures(project):
    def refuse(*_):
        raise DraftError("Not enough credit.")

    def crash(*_):
        raise ValueError("oops")

    one = {**OPTIONS, "drafts": 1}
    assert [(draft["state"], draft["error"]) for draft in go(project, refuse)] == [("failed", "Not enough credit.")] * 3
    assert go(project, crash, one)[0]["error"] == "ValueError: oops"
    assert go(project, lambda *_: {"text": "", "finish": "stop", "cost": 0.1}, one)[0]["state"] == "failed"
    thought = go(project, lambda *_: {"text": "", "finish": "length", "cost": 0.1}, one)[0]
    assert thought["state"] == "failed" and "thinking" in thought["error"] and thought["cost"] == 0.1
    cut = go(project, lambda *_: {"text": "Cracks [W1] ma", "finish": "length", "cost": 0.1}, one)[0]
    assert cut["state"] == "done" and cut["problems"][0]["code"] == "cut"
    broken = go(project, lambda *_: {"text": "Cracks [W1] ma", "finish": "error", "cost": None}, one)[0]
    assert (broken["state"], broken["text"], broken["cost"]) == ("failed", "Cracks [W1] ma", None)


def test_paid_text_is_kept_if_a_check_fails(project, monkeypatch):
    monkeypatch.setattr("assimilator.drafting.runs.make_original", lambda *_: 1 / 0)
    draft = go(project, good(), {**OPTIONS, "drafts": 1})[0]
    assert (draft["state"], draft["text"], draft["cost"]) == ("failed", "Cracks matter [W1].", 0.01)


def waits(begun):
    def answer(key, content, stop, on_start, on_text, ask):
        on_text("Cracks matter")
        begun.set()
        assert stop.wait(10)
        return {"text": "Cracks matter", "finish": "stopped", "cost": 0.001}
    return answer


def test_stop_keeps_what_is_written(project):
    begun = threading.Event()
    runs = DraftRuns(waits(begun))
    ids = runs.start("p", project, MATERIAL, MODEL, OPTIONS, "key", 5.0)
    assert begun.wait(10) and runs.active("p") and not runs.active("q") and runs.state()["words"] == {ids[0]: 2}
    with pytest.raises(Busy):
        runs.start("p", project, MATERIAL, MODEL, OPTIONS, "key", 5.0)
    runs.stop()
    runs.wait(10)
    drafts = [project.draft(draft_id) for draft_id in ids]
    assert [draft["state"] for draft in drafts] == ["stopped"] * 3 and [draft["text"] for draft in drafts] == ["Cracks matter", "", ""] and len(project.drafts()) == 3


# The server

@pytest.fixture
def app(library, store):  # noqa: F811
    store[openrouter.SERVICE, openrouter.USER] = "sk-or"
    app = create_app(library, "secret", models=Models(lambda _: OFFER), drafts=DraftRuns(good()))
    with TestClient(app, base_url="http://127.0.0.1:5000", cookies={"introsynth": "secret"}) as client:
        client.runs = app.state.drafts
        yield client


ADDRESS = "/api/projects/p/drafts"


def shown(app, **options):
    options = {"prompt": "Cracks", "drafts": 2, "words": 1000, **options}
    model = app.post("/api/projects/p/estimate", json=options).json()["models"][0]
    return {**options, "model": model["id"], "cost": model["cost"]}


def test_write_read_and_delete(app, project):
    ids = app.post(ADDRESS, json=shown(app)).json()["ids"]
    app.runs.wait(10)
    found = app.get(ADDRESS).json()
    assert [row["id"] for row in found["drafts"]] == ids[::-1] and not found["active"] and not found["busy"]
    assert (found["drafts"][0]["state"], found["drafts"][0]["words"], found["drafts"][0]["cost"]) == ("done", 2, 0.02)  # the draft and the check of its citation
    assert app.get(f"{ADDRESS}/{ids[0]}").json()["prompt"] == "Cracks"
    assert app.delete(f"{ADDRESS}/{ids[0]}").status_code == 200 and app.get(f"{ADDRESS}/{ids[0]}").status_code == 404


def test_the_style_goes_with_the_request(app, project):
    ids = app.post(ADDRESS, json=shown(app, style="Short sentences.")).json()["ids"]
    app.runs.wait(10)
    prompt = app.get(f"{ADDRESS}/{ids[0]}").json()["prompt"]
    assert prompt.startswith("Cracks\n\n") and prompt.endswith("Short sentences.")


def test_nothing_is_spent_without_a_key_or_above_the_shown_cost_or_the_limit(app, project, store):
    order = shown(app)
    assert "have changed" in app.post(ADDRESS, json={**order, "cost": order["cost"] / 2}).json()["detail"]
    assert "any more" in app.post(ADDRESS, json={**order, "model": "gone"}).json()["detail"]
    Settings.save(draft_limit=0.01)
    assert "limit" in app.post(ADDRESS, json=order).json()["detail"]
    Settings.save(draft_limit=5.0)
    store.clear()
    assert "key" in app.post(ADDRESS, json=order).json()["detail"]
    assert app.get(ADDRESS).json()["drafts"] == []


def test_while_drafts_are_written(app, project):
    begun = threading.Event()
    app.runs._write = waits(begun)
    order = shown(app)
    ids = app.post(ADDRESS, json=order).json()["ids"]
    assert begun.wait(10)
    found = app.get(ADDRESS).json()
    assert found["active"] and found["drafts"][-1]["words"] == 2
    assert "Other drafts" in app.post(ADDRESS, json=order).json()["detail"] and app.delete(f"{ADDRESS}/{ids[0]}").status_code == 409
    app.post("/api/drafts/stop")
    app.runs.wait(10)
    assert app.get(ADDRESS).json()["drafts"][-1]["state"] == "stopped"


def test_evidence(app, project):
    adams = next(work["id"] for work in project.works() if work["text"].startswith("Adams"))
    a = project.overview()[0]
    found = app.get(f"/api/projects/p/works/{adams}").json()
    assert [sentence["text"] for sentence in found["sentences"]] == ["Cracks matter [1].", "Steel rusts [1, 2]."] and {sentence["paper"] for sentence in found["sentences"]} == {a["id"]} and found["papers"] == []
    own = project.paper(a["id"])["work_id"]
    assert [paper["id"] for paper in app.get(f"/api/projects/p/works/{own}").json()["papers"]] == [a["id"]]


def test_a_draft_that_was_being_written_when_the_app_ended(library, project):
    project.add_drafts(1, prompt="", length=1, model="m", model_name="M")
    library.close()
    assert library.get("p").drafts()[0]["state"] == "stopped"
