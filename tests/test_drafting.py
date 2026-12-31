"""No test here may reach the network or the real password store."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from assimilator.drafting import openrouter
from assimilator.drafting.estimate import estimate, price, rank
from assimilator.drafting.material import Material, collect, describe, with_ids
from assimilator.drafting.openrouter import Models, OpenRouterError
from assimilator.engine import Result
from assimilator.references.bibliography import Entry
from assimilator.references.citations import link
from assimilator.server.app import create_app
from assimilator.server.library import Library
from assimilator.settings import Settings


def item(name, read="0.000002", write="0.00001", context=1_000_000, output=("text",), overrides=(), quality=50):
    return {"id": name, "name": name.title(), "context_length": context, "architecture": {"output_modalities": list(output)},
            "pricing": {"prompt": read, "completion": write, "overrides": list(overrides)}, "supported_parameters": ["reasoning"], "benchmarks": {"artificial_analysis": {"intelligence_index": quality}}}


OFFER = [
    item("b/plain", quality=40), item("a/best", read="0.000004", quality=65), item("a/unknown", quality=None), item("a/free", read="0", write="0"), item("a/batch:batch"), item("a/small", context=8000),
    item("a/pictures", output=("text", "image")), {"id": "a/broken"},
    item("a/steps", overrides=[{"min_prompt_tokens": 200_000, "prompt": "0.000004", "completion": "0.00002"}]),
]


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    """A made-up password store."""
    monkeypatch.setenv("INTROSYNTH_SETTINGS", str(tmp_path / "settings.json"))
    kept = {}
    fake = SimpleNamespace(get_password=lambda *who: kept.get(who), set_password=lambda service, user, key: kept.update({(service, user): key}), delete_password=lambda *who: kept.pop(who))
    monkeypatch.setattr(openrouter, "_store", lambda: fake)
    monkeypatch.setattr(openrouter.urllib.request, "urlopen", lambda *_, **__: pytest.fail("A test tried to use the network"))
    return kept


def add(project, file, text, references):
    project.save(Result(file=file, sha256=file, mode="faster", reader="docling", state="ok", introduction=text, markdown=f"# About {file}", pages=1, pages_read=1))
    paper_id = next(paper["id"] for paper in project.overview() if paper["file"] == file)
    entries = [Entry(str(number), reference) for number, reference in enumerate(references, 1)]
    project.save_references(paper_id, entries, link(text, entries))
    return paper_id


@pytest.fixture
def library(tmp_path):
    library = Library(tmp_path / "projects")
    yield library
    library.close()


@pytest.fixture
def project(library, tmp_path):
    """Two papers that both print [1], but mean different works."""
    project = library.get(library.create("p", tmp_path))
    a = add(project, "a.pdf", "Cracks matter [1]. Steel rusts [1, 2].", ["Adams. Cracks. 2001.", "Brown. Rust. 2002."])
    b = add(project, "b.pdf", "Bridges fail [1].\n\nNobody knows why [9].", ["Clark. Bridges. 2003."])
    entries = project.entries()
    project.save_works([{"entries": [entry["id"]], "papers": [], "record": None, "text": entry["text"]} for entry in entries]
                       + [{"entries": [], "papers": [paper], "record": {"title": f"Paper {paper}", "authors": [["Doe", "J."], ["Roe", "A."], ["Poe", "E."]], "year": 2020, "source": "crossref", "type": "journal-article", "doi": f"10.1/{paper}", "arxiv": ""}, "text": ""} for paper in (a, b)])
    return project


# What the model reads

def test_the_same_number_in_two_papers_becomes_two_ids(project):
    works = {work["text"]: f"W{work['id']}" for work in project.works() if work["text"]}
    material = collect(project, [paper["id"] for paper in project.overview()])
    adams, brown, clark = works["Adams. Cracks. 2001."], works["Brown. Rust. 2002."], works["Clark. Bridges. 2003."]
    assert f"Cracks matter [{adams}]. Steel rusts [{adams}, {brown}]." in material.text
    assert f"Bridges fail [{clark}].\n\nNobody knows why [?]." in material.text  # the paper has no reference 9
    assert f"[{clark}] Clark. Bridges. 2003." in material.text and "Doe et al., Paper" in material.text
    assert (material.papers, material.works) == (2, 5)


def test_only_the_chosen_papers_and_their_works_are_sent(project):
    first = project.overview()[0]["id"]
    material = collect(project, [first])
    assert "Clark" not in material.text and "Bridges" not in material.text and (material.papers, material.works) == (1, 3)


def test_a_citation_that_is_not_settled_is_not_passed_on():
    sentence = {"text": "One [1] and two [2].", "citations": [{"marker": "[1]", "problem": "unclear", "works": [7]}, {"marker": "[2]", "problem": "", "works": [8, 8]}]}
    assert with_ids(sentence) == "One [?] and two [W8]."


def test_describe():
    assert describe({"record": {"title": "T", "authors": [["A", ""], ["B", ""]], "container": "C", "year": 1999}, "text": "x"}) == "A and B, T, C, 1999"
    assert describe({"record": {}, "text": "as printed"}) == "as printed"


# Models and prices

def test_only_models_that_can_write_drafts():
    asked = []
    models = Models(lambda path: asked.append(path) or OFFER)
    assert [model["id"] for model in models.all()] == ["a/best", "a/steps", "b/plain"]  # the best first
    assert [model["frontier"] for model in models.all()] == [True, True, False] and models.all()[0]["thinks"] and asked == ["models"]  # asked only once


def test_a_long_text_can_cost_more():
    model = Models(lambda _: OFFER).all()[1]
    assert price(model, 199_999) == (0.000002, 0.00001) and price(model, 200_000) == (0.000004, 0.00002)


def test_estimate():
    model = {"context": 100_000, "thinks": False, "checker": "local/small", "prices": [{"from": 0, "read": 1e-6, "write": 1e-5}]}
    result = estimate(model, Material("x" * 32_000, "", 2, 5), "", 3, 1000)
    assert result["fits"] and [(part["name"], part["tokens"]) for part in result["parts"]] == [("introductions", 10_000), ("prompt", 1500), ("close", 6000), ("draft", 1700), ("rewriting", 2040)]
    assert sum(part["cost"] for part in result["parts"]) == result["cost"] and (result["read_price"], result["write_price"]) == pytest.approx((1, 10))
    assert result["cost"] == pytest.approx(3 * (0.0175 + 0.0374))
    assert estimate({**model, "thinks": True}, Material("x" * 32_000, "", 2, 5), "", 3, 1000)["cost"] > result["cost"]
    checked = estimate({**model, "checker": ""}, Material("x" * 32_000, "", 2, 5), "", 3, 1000)  # by the online model
    assert checked["cost"] > result["cost"] and checked["fits"] and {part["name"] for part in checked["parts"]} - {part["name"] for part in result["parts"]} == {"evidence", "checking", "ideas", "wordings"}
    assert not estimate(model, Material("x" * 400_000, "", 2, 5), "", 1, 1000)["fits"]


def test_best_value_means_that_no_cheaper_model_is_as_good():
    def model(name, quality, read, context=100_000):
        return {"id": name, "name": name, "quality": quality, "frontier": True, "context": context, "thinks": False, "prices": [{"from": 0, "read": read, "write": 0.0}]}

    offer = [model("top", 60, 9e-4), model("same, dearer", 60, 1e-3), model("good", 50, 2e-6), model("worse, dearer", 45, 3e-6), model("cheap", 20, 1e-6), model("small", 70, 1e-7, 10)]
    rows = rank(offer, Material("x" * 3200, "", 1, 1), "", 1, 1000, limit=1)
    assert [row["id"] for row in rows if row["best_value"]] == ["top", "good", "cheap"]
    assert [row["id"] for row in rows if row["first"]] == ["good"]  # best is 70: cheap is too weak


# The server

@pytest.fixture
def client(library):
    app = create_app(library, "secret", models=Models(lambda _: OFFER))
    with TestClient(app, base_url="http://127.0.0.1:5000", cookies={"introsynth": "secret"}) as client:
        yield client


def test_the_key_is_checked_kept_safely_and_never_shown(client, store, tmp_path, monkeypatch):
    def check(path, key):
        if key != "sk-or-right-1234":
            raise OpenRouterError("no")

    monkeypatch.setattr(openrouter, "ask", check)
    assert client.get("/api/openrouter/key").json() == {"saved": False, "ending": ""}
    assert client.put("/api/openrouter/key", json={"key": "sk-or-wrong"}).status_code == 502 and not store
    assert client.put("/api/openrouter/key", json={"key": "two\r\nlines"}).status_code == 422
    answer = client.put("/api/openrouter/key", json={"key": " sk-or-right-1234\n"})
    assert answer.json() == {"saved": True, "ending": "1234"} and list(store.values()) == ["sk-or-right-1234"]
    assert not any(b"sk-or-right" in path.read_bytes() for path in tmp_path.rglob("*") if path.is_file())
    assert client.delete("/api/openrouter/key").json()["saved"] is False and not store


def test_no_password_store(client, monkeypatch):
    def broken():
        raise RuntimeError

    monkeypatch.setattr(openrouter, "ask", lambda *_: {})
    monkeypatch.setattr(openrouter, "_store", broken)
    assert client.get("/api/openrouter/key").json()["saved"] is False
    assert "password store" in client.put("/api/openrouter/key", json={"key": "k"}).json()["detail"]


def test_estimate_uses_only_papers_that_are_ready(client, project):
    address, options = "/api/projects/p/estimate", {"prompt": "Cracks", "drafts": 2, "words": 1000}
    b = project.overview()[1]["id"]  # it has a citation to check
    result = client.post(address, json=options).json()
    assert (result["papers"], result["to_review"], result["limit"]) == (1, 1, 5.0) and all(row["cost"] > 0 for row in result["models"])
    project.set_review(b, "accepted")
    Settings.save(draft_limit=3.5)
    result = client.post(address, json=options).json()
    assert (result["papers"], result["to_review"], result["limit"]) == (2, 0, 3.5)
    assert client.post(address, json={**options, "drafts": 6}).status_code == 422


def test_offline(library, project):
    def offline(_):
        raise OpenRouterError("OpenRouter could not be reached.")

    app = create_app(library, "secret", models=Models(offline))
    with TestClient(app, base_url="http://127.0.0.1:5000", cookies={"introsynth": "secret"}) as other:
        assert other.post("/api/projects/p/estimate", json={"prompt": ""}).json()["detail"] == "OpenRouter could not be reached."
