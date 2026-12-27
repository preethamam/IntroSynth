"""Writing with a model on this computer. A small made-up server takes the place of llama.cpp."""
import hashlib
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from assimilator.drafting import local
from assimilator.drafting.local import LocalModel, LocalWriter, body, cards, file_of, offer, room, share
from assimilator.drafting.openrouter import Models
from assimilator.drafting.prompts import messages
from assimilator.drafting.runs import DraftRuns
from assimilator.drafting.writer import DraftError
from assimilator.server.app import create_app
from assimilator.settings import Settings
from test_drafting import library, project, store  # noqa: F401 (fixtures; store also blocks the network)
from test_writing import MATERIAL, OPTIONS

CONTENT = b"a model"
MODEL = LocalModel("small", "Small", "MIT", "https://example.org/small.gguf", hashlib.sha256(CONTENT).hexdigest(), len(CONTENT), 100_000, 10_000, 0.1, "Good.")
OFFERED = {"id": "local/small", "name": "Small", "local": True, "thinks": True, "context": 100_000, "prices": [{"from": 0, "read": 0.0, "write": 0.0}]}

SERVER = '''
import http.server, json, os, sys, time
port = int(sys.argv[sys.argv.index("--port") + 1])
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
    def do_POST(self):
        content = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        good = self.headers["Authorization"] == "Bearer " + os.environ["LLAMA_API_KEY"]
        self.send_response(200 if good else 401); self.end_headers()
        if "SLOW" in json.dumps(content):
            time.sleep(60)
        for text, end in (("Cracks ", None), ("matter [W1] on " + os.environ["CUDA_VISIBLE_DEVICES"] + ".", "stop")):
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": end}]}).encode() + b"\\n\\n")
    def log_message(self, *_): pass
http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
'''


@pytest.fixture(autouse=True)
def computer(tmp_path, monkeypatch, store):  # noqa: F811
    """A computer with four graphics cards, on which the made-up server runs."""
    import urllib.request
    script = tmp_path / "server.py"
    script.write_text(SERVER)
    real, opened = local.subprocess.Popen, []

    def start(command, **options):
        opened.append(real([sys.executable, str(script), *command[1:]], **options))
        return opened[-1]

    def here_only(request, **options):
        address = request if isinstance(request, str) else request.full_url
        assert address.startswith("http://127.0.0.1:"), "A test tried to use the network"
        return urllib.request.build_opener().open(request, **options)

    monkeypatch.setattr(local, "MODELS", (MODEL,))
    monkeypatch.setattr(local.subprocess, "Popen", start)
    monkeypatch.setattr(local.urllib.request, "urlopen", here_only)
    monkeypatch.setattr(local, "_ask_nvidia", lambda _: [("0", "20000"), ("1", "9000"), ("2", "9000"), ("3", "2000")])
    monkeypatch.setattr(Settings, "has_paddle", lambda self, gpu: True)
    yield opened
    assert all(process.poll() is not None for process in opened), "A model still runs"


def test_cards_that_the_user_allows():
    assert cards(Settings(), "memory.free") == [(0, 20000), (1, 9000), (2, 9000)]  # the last one is too small
    assert cards(Settings(gpus="1,2"), "memory.free") == [(1, 9000), (2, 9000)] and cards(Settings(gpus="none"), "memory.free") == []


def test_the_cards_are_shared_out():
    found = [(0, 20000), (1, 9000), (2, 9000)]
    assert share(found, 15000, 3) == [[0], [1, 2]] and share(found, 15000, 1) == [[0]]
    assert share(found, 30000, 2) == [[0, 1, 2]] and share(found, 50000, 2) == [] and share([], 1, 1) == []


def test_the_memory_limits_the_text():
    assert room([(0, 11_800)], MODEL) == 10_000 and room([(0, 90_000)], MODEL) == 100_000 and room([], MODEL) == 0


def test_the_request_is_plain_text():
    content = body(messages(MATERIAL, "Cracks", 1000, 1, 3, cache=True), 1000)
    assert all(isinstance(message["content"], str) for message in content["messages"]) and MATERIAL.text in content["messages"][1]["content"]
    assert content["max_tokens"] > local.THINKING


def go(project, options=OPTIONS):  # noqa: F811
    runs = DraftRuns(lambda *_: pytest.fail("An online model was asked"))
    ids = runs.start("p", project, MATERIAL, OFFERED, options, "", 5.0)
    return runs, ids


def test_a_local_run(project, computer):  # noqa: F811
    runs, ids = go(project)
    runs.wait(60)
    drafts = [project.draft(draft_id) for draft_id in ids]
    assert not runs.active() and [draft["state"] for draft in drafts] == ["done"] * 3 and {draft["cost"] for draft in drafts} == {0.0}
    assert {draft["text"] for draft in drafts} <= {"Cracks matter [W1] on 0.", "Cracks matter [W1] on 1,2."} and len(computer) == 2


def test_stop_ends_the_model_at_once(project, computer):  # noqa: F811
    runs, ids = go(project, {**OPTIONS, "prompt": "SLOW"})
    while not computer:
        time.sleep(0.05)
    time.sleep(2)
    begun = time.monotonic()
    runs.stop()
    runs.wait(20)
    assert time.monotonic() - begun < 10 and [project.draft(draft_id)["state"] for draft_id in ids] == ["stopped"] * 3


def test_not_enough_free_memory(project, monkeypatch):  # noqa: F811
    monkeypatch.setattr(local, "_ask_nvidia", lambda _: [("0", "5000")])
    runs, ids = go(project)
    runs.wait(20)
    draft = project.draft(ids[0])
    assert (draft["state"], draft["cost"]) == ("failed", 0.0) and "graphics memory" in draft["error"] and not runs.active()


def test_a_model_that_does_not_start(monkeypatch):
    real = local.subprocess.Popen
    monkeypatch.setattr(local.subprocess, "Popen", lambda command, **options: real([command[0], "--port", "x"], **options))
    with pytest.raises(DraftError, match="could not be started"):
        LocalWriter("local/small", 1000, 1, threading.Event()).__enter__()


# The server

@pytest.fixture
def app(library, project):  # noqa: F811
    app = create_app(library, "secret", models=Models(lambda _: pytest.fail("OpenRouter was asked")))
    with TestClient(app, base_url="http://127.0.0.1:5000", cookies={"introsynth": "secret"}) as client:
        client.runs, client.downloads = app.state.drafts, app.state.downloads
        yield client


def test_download_write_and_delete(app, project, monkeypatch, store):  # noqa: F811
    options = {"prompt": "Cracks", "drafts": 1, "words": 1000}
    row = app.post("/api/projects/p/estimate", json={**options, "where": "local"}).json()["models"][0]
    order = {**options, "model": row["id"], "cost": row["cost"]}
    assert row["cost"] == 0 and row["fits"] and row["id"] == "local/small" and not store
    assert "Download it first" in app.post("/api/projects/p/drafts", json=order).json()["detail"]

    monkeypatch.setattr(local, "download", lambda file, target, stop: target.write_bytes(CONTENT))
    app.post("/api/local-models/small/download")
    app.downloads.wait(10)
    state = app.get("/api/local-models").json()
    assert state["models"][0]["downloaded"] and state["models"][0]["strong"] and not state["error"]

    draft_id = app.post("/api/projects/p/drafts", json=order).json()["ids"][0]
    app.runs.wait(60)
    assert app.get(f"/api/projects/p/drafts/{draft_id}").json()["state"] == "done"
    assert not app.delete("/api/local-models/small").json()["models"][0]["downloaded"]
    assert app.delete("/api/local-models/other").status_code == 404


def test_a_model_in_another_folder_is_found(app, tmp_path):
    other = tmp_path / "other"
    assert app.put("/api/local-models/folder", json={"folder": str(other)}).status_code == 400
    other.mkdir()
    (other / "small.gguf").write_bytes(CONTENT)
    assert app.put("/api/local-models/folder", json={"folder": str(other)}).json()["models"][0]["downloaded"]
    assert not app.put("/api/local-models/folder", json={"folder": ""}).json()["models"][0]["downloaded"]


def test_a_stopped_or_broken_download(app, monkeypatch):
    def waits(file, target, stop):
        assert stop.wait(10)
        raise local.DownloadError("Stopped")

    def breaks(*_):
        raise local.DownloadError("No connection")

    monkeypatch.setattr(local, "download", waits)
    assert app.post("/api/local-models/small/download").json()["models"][0]["downloading"]
    assert app.delete("/api/local-models/small").status_code == 409
    app.post("/api/local-models/stop")
    app.downloads.wait(10)
    assert app.get("/api/local-models").json()["error"] == ""
    monkeypatch.setattr(local, "download", breaks)
    app.post("/api/local-models/small/download")
    app.downloads.wait(10)
    assert "No connection" in app.get("/api/local-models").json()["error"]


def test_too_little_disk_space(app, monkeypatch):
    monkeypatch.setattr(local.shutil, "disk_usage", lambda _: type("Usage", (), {"free": 10**9})())
    state = app.post("/api/local-models/small/download").json()
    assert "free space" in state["error"] and not state["models"][0]["downloading"]


def test_the_offer():
    assert offer(Settings())[0]["context"] > 0 and file_of(MODEL, Settings()).name == "small.gguf"
