import re
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request

import pytest
from fastapi.testclient import TestClient

from assimilator.engine import Result, extract_folder
from assimilator.extraction.checks import Flag
from assimilator.references.bibliography import Entry
from assimilator.references.citations import link
from assimilator.references.engine import link_project
from assimilator.references.lookup import Lookup, Service
from assimilator.server.app import create_app
from assimilator.server.jobs import Jobs
from assimilator.server.library import Library
from assimilator.server.run import running, running_file, serve
from assimilator.settings import Settings, reader_python
from assimilator.store import Project

from fake import BODY, FakeClient, make_pdf, paper_markdown

HOME = "http://127.0.0.1:5000"


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("ASSIMILATOR_SETTINGS", str(tmp_path / "settings.json"))
    monkeypatch.setattr(Settings, "has_docling", lambda self: True)
    monkeypatch.setattr("assimilator.settings._ask_nvidia", lambda field: [("0", "Card"), ("1", "Card")] if field == "name" else [("0", "9000"), ("1", "20000")])


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "papers"
    folder.mkdir()
    for name in ("a.pdf", "b.pdf", "c.pdf"):
        make_pdf(folder / name, [BODY])
    return folder


def offline_link(project, folder, **options):
    return link_project(project, folder, **{**options, "online": False})


@pytest.fixture
def client(tmp_path):
    answers = {"a.pdf": paper_markdown(), "b.pdf": "error", "c.pdf": paper_markdown()}

    def extract(folder, project, mode, **options):
        return extract_folder(folder, project, mode, **options, gpus=[], make_client=lambda *_: FakeClient(answers))

    library = Library(tmp_path / "projects")
    app = create_app(library, "secret", Jobs(library, extract, offline_link))
    with TestClient(app, base_url=HOME, cookies={"assimilator": "secret"}) as client:
        client.jobs, client.library = app.state.jobs, library
        yield client
    library.close()


@pytest.fixture
def project(client, folder):
    """A project whose papers have been read. Paper b failed."""
    made = client.post("/api/projects", json={"name": "My Cracks!", "folder": f'"{folder}"'}).json()["id"]
    assert client.post(f"/api/projects/{made}/run", json={"mode": "faster"}).status_code == 200
    client.jobs.wait(20)
    assert client.get("/api/job").json()["message"] == "Finished"
    return f"/api/projects/{made}"


def papers(client, project):
    return {paper["file"]: paper for paper in client.get(project).json()["papers"]}


# Who may use the server

def test_only_the_page_that_the_app_opened_may_ask(client):
    stranger = TestClient(client.app, base_url=HOME)
    assert stranger.get("/api/projects").status_code == 403
    assert stranger.get("/?key=wrong", follow_redirects=False).status_code == 403
    opened = stranger.get("/?key=secret", follow_redirects=False)
    assert opened.status_code == 303 and "key" not in opened.headers["location"]
    assert stranger.get("/api/projects").status_code == 200


def test_other_addresses_and_pages_are_refused(client):
    assert client.get("/api/projects", headers={"host": "evil.example"}).status_code == 403
    assert client.post("/api/job/stop", headers={"origin": "http://evil.example"}).status_code == 403
    assert client.post("/api/job/stop", headers={"origin": HOME}).status_code == 200


# Projects

def test_new_project(client, folder, tmp_path):
    new = lambda name, path: client.post("/api/projects", json={"name": name, "folder": str(path)})
    assert new("x", tmp_path / "missing").status_code == 400
    assert "no PDF" in new("x", tmp_path / "projects").json()["detail"]
    assert [new("My Cracks!", folder).json()["id"] for _ in range(2)] == ["my-cracks", "my-cracks-2"]
    first = client.get("/api/projects").json()[0]
    assert (first["name"], first["folder"]) == ("My Cracks!", str(folder)) and "papers" not in first
    assert client.get("/api/projects/my-cracks").json()["waiting"] == 3
    assert client.get("/api/projects/..%2Fsettings").status_code == 404
    assert client.get("/api/projects/missing").status_code == 404


def test_run(client, project):
    result = client.get(project).json()
    assert result["counts"] == {"review": 2, "ready": 0, "failed": 1, "excluded": 0} and result["waiting"] == 0
    assert not result["unfinished"]  # to review, because these papers cite numbers but have no reference list
    job = client.get("/api/job").json()
    assert (job["done"], job["total"], job["active"], job["error"]) == (3, 3, False, "")


def test_only_one_run_at_a_time_and_stop(client, folder):
    started, hold = threading.Event(), threading.Event()

    def extract(*_, stop, **__):
        started.set()
        hold.wait(10)
        assert stop.is_set()

    client.jobs.extract = extract
    made = client.post("/api/projects", json={"name": "p", "folder": str(folder)}).json()["id"]
    assert client.post(f"/api/projects/{made}/run", json={}).status_code == 200
    started.wait(10)
    assert client.post(f"/api/projects/{made}/run", json={}).status_code == 409
    assert client.post("/api/job/stop").json()["stopping"]
    hold.set()
    client.jobs.wait(10)
    assert client.get("/api/job").json()["message"] == "Stopped"
    assert client.get(f"/api/projects/{made}").json()["unfinished"]


def test_an_error_is_shown(client, folder):
    def extract(*_, **__):
        raise RuntimeError("no space left")

    client.jobs.extract = extract
    made = client.post("/api/projects", json={"name": "p", "folder": str(folder)}).json()["id"]
    client.post(f"/api/projects/{made}/run", json={})
    client.jobs.wait(10)
    job = client.get("/api/job").json()
    assert "no space left" in job["error"] and not job["active"]


# Review

def test_review(client, project):
    found = papers(client, project)
    address = f"{project}/papers/{found['a.pdf']['id']}"
    assert client.patch(address, json={"review": "excluded"}).json()["category"] == "excluded"
    assert client.patch(address, json={"review": "maybe"}).status_code == 422
    assert client.get(project).json()["counts"]["excluded"] == 1
    assert client.get(f"{address}/pdf").content.startswith(b"%PDF")
    assert client.get(f"{project}/papers/999").status_code == 404
    failed = f"{project}/papers/{found['b.pdf']['id']}"
    assert client.patch(failed, json={"review": "accepted"}).status_code == 400
    assert client.patch(failed, json={"review": "accepted", "text": "Pasted text."}).json()["category"] == "ready"


def test_edited_text_is_linked_again_and_can_be_undone(client, project):
    paper = papers(client, project)["a.pdf"]["id"]
    entries = [Entry("1", "A. Smith, Cracks, 2001."), Entry("2", "B. Jones, Roofs, 2002.")]
    store = client.library.get("my-cracks")
    store.save_references(paper, entries, link("Old text [1].", entries))
    before = client.get(f"{project}/papers/{paper}").json()
    changed = client.patch(f"{project}/papers/{paper}", json={"text": "New text [2]. More [7]."}).json()
    assert changed["edited"] and changed["text"] == "New text [2]. More [7]."
    citations = [citation for sentence in changed["sentences"] for citation in sentence["citations"]]
    assert [bool(citation["problem"]) for citation in citations] == [False, True]
    undone = client.patch(f"{project}/papers/{paper}", json={"original": True}).json()
    assert not undone["edited"] and undone["text"] == before["text"]


def test_a_doubt_about_citations_ends_when_they_are_linked(client, project):
    store = client.library.get("my-cracks")
    store.save(Result("a.pdf", "x", "auto", "docling", "review", "Text (Smith, 2001).", [Flag("no_citations", "None.")]))
    store.save_references(papers(client, project)["a.pdf"]["id"], [], [])
    paper = papers(client, project)["a.pdf"]
    assert (paper["category"], len(paper["flags"])) == ("review", 1)
    entries = [Entry(None, "Smith, A. (2001). Cracks in walls.")]
    store.save_references(paper["id"], entries, link("Text (Smith, 2001).", entries))
    paper = papers(client, project)["a.pdf"]
    assert (paper["category"], paper["flags"]) == ("ready", [])
    assert client.get(f"{project}/papers/{paper['id']}").json()["category"] == "ready"


def test_every_cited_reference_counts_once(client, project):
    paper = papers(client, project)["a.pdf"]["id"]
    entries = [Entry(str(n), f"A. Smith, Part {n}, 2001.") for n in range(1, 9)]
    client.library.get("my-cracks").save_references(paper, entries, link("Nets [1-4]. Framework [5,6]. Again [2]. Lost [99].", entries))
    row = papers(client, project)["a.pdf"]
    assert (row["cited"], row["unclear"]) == (6, 1)
    references = client.get(f"{project}/papers/{paper}").json()["references"]
    assert [reference["label"] for reference in references if reference["cited"]] == ["1", "2", "3", "4", "5", "6"]


SHIM = [Entry(None, text) for text in ("Doe, A. (2020). Roofs.", "Shim, S., Kim, J. (2022). Cracks.", "Shim, S., Kim, J. (2022). Tunnels.")]


@pytest.fixture
def unclear(client, project):
    """Paper a has one citation that fits two references, and one that fits none. Gives its address."""
    paper = papers(client, project)["a.pdf"]["id"]
    text = "Roofs leak in many old houses (Doe, 2020). Cracks were found in many tunnels (Doe 2020; Shim and Kim, 2022). Others looked at the old floors (Lost, 2001)."
    client.patch(f"{project}/papers/{paper}", json={"text": text})
    client.library.get("my-cracks").save_references(paper, SHIM, link(text, SHIM))
    return f"{project}/papers/{paper}"


def citations_of(paper):
    return [citation for sentence in paper["sentences"] for citation in sentence["citations"]]


def choose(client, address, citation, entries):
    return client.put(f"{address}/citations/{citation['id']}", json={"entries": entries})


def test_the_user_chooses_the_reference(client, project, unclear):
    paper = client.get(unclear).json()
    doe, cracks, tunnels = [entry["id"] for entry in paper["references"]]
    assert paper["category"] == "review" and paper["flags"][-1]["message"] == "2 citations to check"
    assert papers(client, project)["a.pdf"]["category"] == "review"
    both, lost = citations_of(paper)[1:]
    assert not papers(client, project)["a.pdf"]["chosen"]
    assert both["entries"] == [doe] and both["candidates"] == [doe, cracks, tunnels] and lost["candidates"] == []
    paper = choose(client, unclear, both, [doe, tunnels]).json()
    assert paper["flags"][-1]["message"] == "1 citation to check"
    both, lost = citations_of(paper)[1:]
    assert (both["entries"], both["problem"], both["chosen"]) == ([doe, tunnels], "", True)
    assert papers(client, project)["a.pdf"]["chosen"]
    paper = choose(client, unclear, lost, []).json()  # none of the references fits
    assert paper["category"] == "ready" and papers(client, project)["a.pdf"]["category"] == "ready"
    paper = choose(client, unclear, citations_of(paper)[1], None).json()  # undo
    assert citations_of(paper)[1]["problem"] and not citations_of(paper)[1]["chosen"]


def test_choices_stay_when_the_paper_is_linked_again(client, unclear):
    paper = client.get(unclear).json()
    tunnels = paper["references"][2]["id"]
    choose(client, unclear, citations_of(paper)[1], [tunnels])
    store = client.library.get("my-cracks")
    store.save_references(paper["id"], SHIM, link(store.text(paper["id"]), SHIM))
    assert citations_of(client.get(unclear).json())[1]["entries"] == [tunnels]
    changed = client.patch(unclear, json={"text": paper["text"].replace("many tunnels", "several tunnels")}).json()
    assert citations_of(changed)[1]["entries"] == [tunnels]  # the sentence was corrected, but it is the same one
    undone = choose(client, unclear, citations_of(changed)[1], None).json()
    assert citations_of(undone)[1]["problem"]
    choose(client, unclear, citations_of(undone)[1], [tunnels])
    store.save_references(paper["id"], SHIM[:2], link(store.text(paper["id"]), SHIM[:2]))  # the chosen reference is gone
    assert not citations_of(client.get(unclear).json())[1]["chosen"]


def test_a_choice_must_belong_to_the_paper(client, unclear):
    citation = citations_of(client.get(unclear).json())[1]
    assert choose(client, unclear, citation, [9999]).status_code == 409
    assert choose(client, unclear, {"id": 9999}, []).status_code == 409


def test_another_run_keeps_the_users_work(client, project):
    found = papers(client, project)
    client.patch(f"{project}/papers/{found['a.pdf']['id']}", json={"text": "My text."})
    client.patch(f"{project}/papers/{found['b.pdf']['id']}", json={"text": "Pasted."})
    client.patch(f"{project}/papers/{found['c.pdf']['id']}", json={"review": "accepted"})
    client.jobs.extract = lambda folder, project, mode, **options: extract_folder(
        folder, project, mode, **options, gpus=[], make_client=lambda *_: FakeClient({}))
    for mode in ("faster", "auto"):
        assert client.post(f"{project}/run", json={"mode": mode}).status_code == 200
        client.jobs.wait(20)
        assert client.get("/api/job").json()["total"] == 0
    store = client.library.get("my-cracks")
    assert [store.text(found[name]["id"]) for name in ("a.pdf", "b.pdf")] == ["My text.", "Pasted."]
    assert papers(client, project)["c.pdf"]["review"] == "accepted"


# Settings

def test_the_view_is_kept(client, tmp_path):
    assert client.get("/api/view").json() == {}
    client.put("/api/view", json={"address": "#/settings", "draft:a/1": "Text \u00e9"})
    assert client.get("/api/view").json() == {"address": "#/settings", "draft:a/1": "Text \u00e9"}
    (tmp_path / "view.json").write_text("{broken")
    assert client.get("/api/view").json() == {}


def test_preferences(client, tmp_path):
    (tmp_path / "settings.json").write_text('{"paddle_model": "m.gguf"}')
    send = lambda **values: client.put("/api/preferences", json=values)
    assert send(contact_email="me").status_code == 422
    assert send(cpu_percent=0).status_code == 422
    answer = send(contact_email="me@example.org", cpu_percent=50, gpus="1").json()
    assert answer["usable_gpus"] == [1] and [gpu["number"] for gpu in answer["gpus"]] == [0, 1]
    assert Settings.load().contact_email == "me@example.org" and Settings.load().paddle_model == "m.gguf"
    assert send(gpus="none").json()["usable_gpus"] == []
    assert Settings.load().contact_email == ""


def test_the_email_goes_only_to_crossref():
    assert Lookup(None, email="me@example.org").crossref.extra == {"mailto": "me@example.org"}
    assert Lookup(None, email="me@example.org").arxiv.extra == {}
    assert Lookup(None).crossref.extra == {}


def test_the_limits_of_the_service_are_followed():
    service = Service(1.0)
    service._read_limits({"x-rate-limit-limit": "10", "x-rate-limit-interval": "1s", "x-concurrency-limit": "3"})
    assert (service.pause, service.at_once) == (0.1, 3)
    service._read_limits({})
    assert (service.pause, service.at_once) == (0.1, 3)


def test_a_project_of_version_2_gets_titles(tmp_path):
    path = tmp_path / "old.sqlite"
    with Project(path) as project:
        project.save(Result(file="a.pdf", markdown="# Finding cracks in concrete walls\n\nText", introduction="Text."))
    with sqlite3.connect(path) as db:
        for column in ("title", "review", "edited"):
            db.execute(f"ALTER TABLE papers DROP COLUMN {column}")
        db.execute("DROP TABLE info")
        db.execute("DROP TABLE choices")
        db.execute("ALTER TABLE citations DROP COLUMN chosen")
        db.execute("ALTER TABLE citations DROP COLUMN note")
        db.execute("PRAGMA user_version = 2")
    db.close()
    with Project(path) as project:
        paper = project.overview()[0]
        assert (paper["title"], paper["review"], project.info()) == ("Finding cracks in concrete walls", "", {})


# The installed app

def test_papers_need_a_reading_tool(client, folder, monkeypatch):
    monkeypatch.setattr(Settings, "has_docling", lambda self: False)
    made = client.post("/api/projects", json={"name": "A", "folder": str(folder)}).json()["id"]
    answer = client.post(f"/api/projects/{made}/run", json={})
    assert answer.status_code == 409 and "not installed" in answer.json()["detail"]


def install(client, monkeypatch, program):
    """Run the setup with a small Python program in the place of every step."""
    monkeypatch.setattr("assimilator.readers.setup.find_uv", lambda: "uv")
    monkeypatch.setattr("assimilator.readers.setup.FREE_GB", 0)
    real = subprocess.Popen
    monkeypatch.setattr("assimilator.readers.setup.subprocess.Popen", lambda command, **options: real([sys.executable, "-c", program], **options))
    assert client.post("/api/reader").json()["active"]
    client.app.state.setup.wait(30)
    return client.get("/api/system").json()["setup"]


def test_the_reading_tool_is_installed(client, monkeypatch, tmp_path):
    state = install(client, monkeypatch, """print('{"markdown": "Text"}')""")
    assert (state["active"], state["error"], state["message"]) == (False, "", "Ready")
    assert (tmp_path / "reader" / "ready.txt").is_file()
    assert Settings.load().docling_python == str(reader_python())


def test_a_failed_installation_is_explained(client, monkeypatch, tmp_path):
    state = install(client, monkeypatch, "import sys; sys.exit('No connection')")
    assert (tmp_path / "reader" / "setup.log").read_text().count("No connection") == 3  # it tried again
    assert "No connection" in state["error"] and not (tmp_path / "reader" / "ready.txt").exists()


def test_a_reading_tool_that_can_not_read_is_not_ready(client, monkeypatch, tmp_path):
    state = install(client, monkeypatch, """print('{"error": "A model is broken"}')""")
    assert "reading models" in state["error"] and not (tmp_path / "reader" / "ready.txt").exists()


def test_quit(client):
    closed = []
    client.app.state.quit = lambda: closed.append(True)
    assert client.post("/api/quit").status_code == 200 and closed


def test_a_second_start_finds_the_running_app(tmp_path):
    assert running() is None
    running_file().write_text('{"port": 1, "key": "x"}')  # left behind by a crash
    assert running() is None
    thread = threading.Thread(target=serve, args=(0, False), daemon=True)
    thread.start()
    for _ in range(100):
        if address := running():
            break
        time.sleep(0.05)
    port, key = re.fullmatch(r"http://127.0.0.1:(\d+)/\?key=(.+)", address).groups()
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/quit", method="POST", headers={"Cookie": f"assimilator={key}"})
    urllib.request.urlopen(request, timeout=5).read()
    thread.join(20)
    assert not thread.is_alive() and not running_file().exists()
