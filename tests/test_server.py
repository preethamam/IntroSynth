import hashlib
import http.server
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from assimilator.engine import Result, extract_folder
from assimilator.extraction.checks import Flag
from assimilator.readers.setup import ReaderSetup, programs
from assimilator.references.bibliography import Entry
from assimilator.references.citations import link
from assimilator.references.engine import link_project
from assimilator.references.lookup import Lookup, Service
from assimilator.server.app import STATIC, create_app
from assimilator.server.jobs import Jobs
from assimilator.server.library import Library
from assimilator.server.run import bring_to_front, running, running_file, serve
from assimilator.server.window import NoWindow, saved_size
from assimilator.settings import Settings, mark_ready, move_old_folder, reader_python, ready, recipe
from assimilator.store import Project

from fake import BODY, FakeClient, make_pdf, paper_markdown

HOME = "http://127.0.0.1:5000"


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("INTROSYNTH_SETTINGS", str(tmp_path / "settings.json"))
    monkeypatch.setattr(Settings, "has_docling", lambda self: True)
    for place in ("assimilator.settings", "assimilator.readers.setup"):
        monkeypatch.setattr(f"{place}._ask_nvidia", lambda field: [("0", "Card"), ("1", "Card")] if field == "name" else [("0", "9000"), ("1", "20000")])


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
    with TestClient(app, base_url=HOME, cookies={"introsynth": "secret"}) as client:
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


def test_rename_archive_and_trash(client, project):
    made = project.rsplit("/", 1)[1]
    client.library.get(made).set_info(changed="1000")
    assert client.patch(project, json={"place": "archive"}).json()["place"] == "archive"
    assert client.get("/api/projects").json()[0]["changed"] == 1000  # moving it is not a change of its content
    assert client.patch(project, json={"name": "  "}).status_code == client.patch(project, json={"place": "elsewhere"}).status_code == 422
    renamed = client.patch(project, json={"name": " New name "}).json()
    assert (renamed["name"], renamed["id"]) == ("New name", made) and renamed["changed"] > 1000


def test_delete_forever(client, project, folder):
    made = project.rsplit("/", 1)[1]
    assert client.delete(project).status_code == 409  # only from the trash
    client.patch(project, json={"place": "trash"})
    assert client.delete(project).status_code == 200
    assert client.get(project).status_code == 404 and client.get("/api/projects").json() == []
    assert not list(client.library.folder.glob(f"{made}*")) and len(list(folder.glob("*.pdf"))) == 3


def test_a_project_that_is_processed_stays(client, folder):
    started, hold = threading.Event(), threading.Event()

    def extract(*_, **__):
        started.set()
        hold.wait(10)

    client.jobs.extract = extract
    made = client.post("/api/projects", json={"name": "p", "folder": str(folder)}).json()["id"]
    client.post(f"/api/projects/{made}/run", json={})
    assert started.wait(10)
    try:
        assert client.patch(f"/api/projects/{made}", json={"place": "trash"}).status_code == 409
        client.library.get(made).set_info(place="trash")
        assert client.delete(f"/api/projects/{made}").status_code == 409
    finally:
        hold.set()
        client.jobs.wait(10)


def test_last_modified(client, project, tmp_path):
    made = project.rsplit("/", 1)[1]
    changed = lambda: client.get(project).json()["changed"]
    for work in (lambda paper: client.patch(f"{project}/papers/{paper}", json={"review": "accepted"}), lambda _: client.post(f"{project}/run", json={"mode": "faster"})):
        client.library.get(made).set_info(changed="1000")
        assert work(papers(client, project)["a.pdf"]["id"]).status_code == 200
        client.jobs.wait(20)
        assert changed() > 1000
    client.library.get(made)._db.execute("DELETE FROM info WHERE key = 'changed'")  # as in an earlier version
    client.library.get(made)._db.commit()
    client.library.close()
    os.utime(client.library.path(made), (2000, 2000))
    assert changed() == 2000
    client.library.close()
    assert changed() == 2000


def test_open_the_folder(client, project, folder, monkeypatch):
    opened = []
    monkeypatch.setattr("assimilator.server.dialog.open_folder", opened.append)
    assert client.post(f"{project}/open-folder").status_code == 200 and opened == [folder]
    client.library.get(project.rsplit("/", 1)[1]).set_info(folder=str(folder / "missing"))
    assert client.post(f"{project}/open-folder").status_code == 400 and len(opened) == 1


@pytest.mark.skipif(not STATIC.is_dir(), reason="the pages are not built")
def test_colours(client):
    assert "color-scheme:" not in client.get("/").text
    client.put("/api/view", json={"theme": "dark"})
    assert '<html style="color-scheme: dark" ' in client.get("/").text
    client.put("/api/view", json={"theme": '"><script>'})
    assert "<script>" not in client.get("/").text.split("<head>")[0]
    themes = []
    client.app.state.window = SimpleNamespace(set_theme=themes.append)
    assert client.post("/api/theme", json={"theme": "light"}).status_code == 200 and themes == ["light"]
    assert client.post("/api/theme", json={"theme": "pink"}).status_code == 422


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
        db.execute("DROP TABLE drafts")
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


READS = """import sys; print('{"markdown": "Cracks in old walls"}')"""


def install(client, monkeypatch, program, address="/api/reader"):
    """Run the setup with a small Python program in the place of every step, and without downloads."""
    calls = []
    real = subprocess.Popen

    def start(command, **options):
        calls.append(command)
        python = reader_python("paddle" if "paddle" in " ".join(command) else "docling")
        python.parent.mkdir(parents=True, exist_ok=True)
        python.touch()
        return real([sys.executable, "-c", program(command) if callable(program) else program], **options)

    def download(self, file, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "w") as archive:
            archive.writestr("llama-server.exe", "")

    monkeypatch.setattr(Settings, "has_docling", lambda self: ready("docling") is not None)
    monkeypatch.setattr("assimilator.readers.setup.CAN_INSTALL_PADDLE", True)
    monkeypatch.setattr("assimilator.readers.setup.find_uv", lambda: "uv")
    monkeypatch.setattr("assimilator.readers.setup.FREE_GB", {"docling": 0, "paddle": 0})
    monkeypatch.setattr("assimilator.readers.setup.subprocess.Popen", start)
    monkeypatch.setattr(ReaderSetup, "_download", download)
    assert client.post(address).status_code == 200
    client.app.state.setup.wait(60)
    return client.get("/api/system").json(), calls


def test_both_readers_are_installed(client, monkeypatch, tmp_path):
    system, _ = install(client, monkeypatch, READS)
    assert [(part["name"], part["state"]) for part in system["setup"]["parts"]] == [("docling", "ready"), ("paddle", "ready")]
    assert system["docling"] and system["paddle"] and not system["setup"]["active"]
    assert ready("paddle")["gpu"] and Settings.load().paddle_model == str(tmp_path / "reader" / "models" / "model.gguf")
    assert install(client, monkeypatch, READS)[1] == []  # nothing is left to do
    assert install(client, monkeypatch, READS, "/api/reader?again=true")[1]  # Repair


def test_an_update_of_the_app_updates_its_readers(client, monkeypatch):
    install(client, monkeypatch, READS)
    mark_ready("docling", "older versions")
    calls = install(client, monkeypatch, READS)[1]
    assert calls and not any("paddle" in " ".join(command) for command in calls)
    assert ready("docling")["recipe"] == recipe("docling")


def test_the_processor_reads_if_the_graphics_card_does_not_work(client, monkeypatch):
    system, _ = install(client, monkeypatch, lambda command: "import sys; sys.exit('CUDA error')" if "--gpu" in command else READS)
    assert ready("paddle")["gpu"] is False and [part["state"] for part in system["setup"]["parts"]] == ["ready", "ready"]
    assert Settings.load().has_paddle(False) and not Settings.load().has_paddle(True)


def test_one_reader_can_fail_without_the_other(client, monkeypatch, tmp_path):
    system, _ = install(client, monkeypatch, lambda command: "import sys; sys.exit('No connection')" if "paddle" in " ".join(command) else READS)
    docling, paddle = system["setup"]["parts"]
    assert docling["state"] == "ready" and paddle["state"] == "failed" and "No connection" in paddle["error"]
    assert (tmp_path / "reader" / "paddle.log").read_text().count("No connection") == 3  # it tried again
    assert system["docling"] and not system["paddle"]


def test_a_reader_that_can_not_read_is_not_ready(client, monkeypatch):
    system, _ = install(client, monkeypatch, """print('{"error": "A model is broken"}')""")
    assert not system["docling"] and not system["paddle"]
    assert all("A model is broken" in part["error"] for part in system["setup"]["parts"])


@pytest.mark.parametrize("memory, driver, kinds", [("20470", "621.40", ["cuda-13.5", "cuda-12.4", "cpu"]), ("20470", "560.10", ["cuda-12.4", "cpu"]), ("4096", "621.40", ["cpu"])])
def test_the_program_fits_the_graphics_card(monkeypatch, memory, driver, kinds):
    monkeypatch.setattr("assimilator.readers.setup._ask_nvidia", lambda field: [("0", driver if field == "driver_version" else memory)])
    assert [kind for kind, _ in programs()] == kinds


class Files(http.server.BaseHTTPRequestHandler):
    content = bytes(range(256)) * 9000
    cuts = 0

    def do_GET(self):
        start = int(self.headers.get("Range", "bytes=0-")[6:-1])
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(self.content) - start))
        self.end_headers()
        end = len(self.content)
        if not start:  # the connection breaks in the middle, once
            Files.cuts, end = Files.cuts + 1, end // 2
        self.wfile.write(self.content[start:end])

    def log_message(self, *_):
        pass


def test_a_download_continues_after_an_interruption(tmp_path):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    file = {"url": f"http://127.0.0.1:{server.server_port}/x", "sha256": hashlib.sha256(Files.content).hexdigest()}
    ReaderSetup()._download(file, tmp_path / "x")
    server.shutdown()
    assert (tmp_path / "x").read_bytes() == Files.content and Files.cuts == 1


def test_projects_of_an_early_version_are_taken_over(tmp_path, monkeypatch):
    monkeypatch.delenv("INTROSYNTH_SETTINGS")
    monkeypatch.setattr("assimilator.settings._base_folder", lambda: tmp_path / "data")
    old = tmp_path / "data" / "assimilator"
    (old / "projects").mkdir(parents=True)
    (old / "projects" / "a.sqlite").write_text("work")
    (old / "settings.json").write_text('{"cpu_percent": 50, "paddle_python": "old.exe"}')
    move_old_folder()
    new = tmp_path / "data" / "IntroSynth"
    assert (new / "projects" / "a.sqlite").read_text() == "work" and not old.exists()
    assert json.loads((new / "settings.json").read_text()) == {"cpu_percent": 50}
    move_old_folder()  # a second time does nothing


def test_quit(client):
    closed = []
    client.app.state.quit = lambda: closed.append(True)
    assert client.post("/api/quit").status_code == 200 and closed


def test_a_second_start_finds_the_running_app(tmp_path, monkeypatch):
    installed = []
    monkeypatch.setattr(ReaderSetup, "start", lambda self: installed.append(True))
    assert running() is None
    running_file().write_text('{"port": 1, "key": "x"}')  # left behind by a crash
    assert running() is None
    thread = threading.Thread(target=serve, args=(0, "nothing"), daemon=True)
    thread.start()
    for _ in range(100):
        if address := running():
            break
        time.sleep(0.05)
    port, key = re.fullmatch(r"http://127.0.0.1:(\d+)/\?key=(.+)", address).groups()
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/quit", method="POST", headers={"Cookie": f"introsynth={key}"})
    urllib.request.urlopen(request, timeout=5).read()
    thread.join(20)
    assert not thread.is_alive() and not running_file().exists() and installed


# The app's own window

class FakeWindow:
    """Stands for the window: closes by itself as soon as the app answers."""

    def __init__(self, address, busy):
        self.address, self.question = address, busy()
        self.shown = 0
        FakeWindow.last = self

    def run(self):
        while not (address := running()):
            time.sleep(0.05)
        bring_to_front(address)

    def show(self):
        self.shown += 1

    def close(self):
        pass


def test_the_app_ends_with_its_window(monkeypatch):
    monkeypatch.setattr(ReaderSetup, "start", lambda self: None)
    monkeypatch.setattr("assimilator.server.run.AppWindow", FakeWindow)
    monkeypatch.setattr("webbrowser.open", lambda address: pytest.fail("the browser opened"))
    serve()  # ends without help
    assert FakeWindow.last.shown == 1 and FakeWindow.last.question is None and not running_file().exists()


def test_the_browser_is_used_if_there_is_no_window(monkeypatch):
    def no_window(*_):
        raise NoWindow("a part is missing")

    opened = threading.Event()
    monkeypatch.setattr(ReaderSetup, "start", lambda self: None)
    monkeypatch.setattr("assimilator.server.run.AppWindow", no_window)
    monkeypatch.setattr("webbrowser.open", lambda address: opened.set())
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    assert opened.wait(20)
    port, key = re.fullmatch(r"http://127.0.0.1:(\d+)/\?key=(.+)", running()).groups()
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/quit", method="POST", headers={"Cookie": f"introsynth={key}"}), timeout=5).read()
    thread.join(20)
    assert not thread.is_alive()


def test_the_folder_chooser(client, folder):
    (folder / "B").mkdir()
    (folder / "a").mkdir()
    (folder / ".git").mkdir()
    found = client.post("/api/folders", json={"path": f'"{folder}"'}).json()
    assert [one["name"] for one in found["folders"]] == ["a", "B"] and found["pdfs"] == 3 and found["parent"] == str(folder.parent)
    assert client.post("/api/folders", json={"path": folder.anchor}).json()["parent"] == ""
    for wrong in ("", "papers", str(folder / "a.pdf"), str(folder / "gone")):
        assert client.post("/api/folders", json={"path": wrong}).status_code == 400
    assert all(os.path.isdir(place["path"]) for place in client.get("/api/places").json())


def test_the_app_starts_maximised_and_keeps_the_size_of_the_smaller_window(tmp_path):
    assert saved_size() == {"width": 1280, "height": 860, "maximized": True}
    (tmp_path / "window.json").write_text('{"width": 1500, "height": 10, "maximized": false}')
    assert saved_size() == {"width": 1500, "height": 520, "maximized": True}  # never too small to use
    (tmp_path / "window.json").write_text("damaged")
    assert saved_size()["height"] == 860


def test_status_bar(client, monkeypatch):
    monkeypatch.setattr("assimilator.settings._ask_nvidia", lambda field: [("0", " 7, 2048, 20470"), ("1", " [N/A], 1, 2")])
    answer = client.get("/api/computer").json()
    assert answer["gpus"] == [{"number": 0, "load": 7, "used": 2048, "memory": 20470}] and answer["drafts"] is None and 0 < answer["memory_used"] < answer["memory"]
    runs = client.app.state.drafts
    monkeypatch.setattr(runs, "state", lambda: {"active": True, "project": "cracks", "stopping": False, "words": {1: 200, 2: 30}, "checking": {1}, "since": time.monotonic() - 65})
    assert client.get("/api/computer").json()["drafts"] == {"project": "cracks", "stopping": False, "doing": "writing", "words": 230, "seconds": 65}
    monkeypatch.setattr(runs, "state", lambda: {"active": True, "project": "cracks", "stopping": True, "words": {}, "checking": set(), "helping": {1: "wordings"}, "since": 0.0})
    assert client.get("/api/computer").json()["drafts"]["doing"] == "wordings"
