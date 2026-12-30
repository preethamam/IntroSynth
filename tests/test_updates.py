"""Updates of the app, with made-up releases. No test here may reach the network or start a setup file."""
import hashlib
import threading

import pytest
from fastapi.testclient import TestClient

from assimilator import VERSION, updates as module
from assimilator.download import DownloadError
from assimilator.server.app import create_app
from assimilator.server.library import Library
from assimilator.settings import Settings
from assimilator.updates import HOME, UpdateError, Updates, numbers, read_release


def release(version="99.0.0", **changes):
    name = f"IntroSynth-{version}-setup.exe"
    asset = {"name": name, "browser_download_url": f"{HOME}download/v{version}/{name}", "digest": "sha256:" + hashlib.sha256(b"setup").hexdigest(), "size": 5}
    return {"tag_name": f"v{version}", "draft": False, "prerelease": False, "assets": [{**asset, **changes}]}


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("INTROSYNTH_SETTINGS", str(tmp_path / "settings" / "settings.json"))
    monkeypatch.setattr(module, "_computer_is_ending", lambda: False)


@pytest.fixture
def make(tmp_path):
    def new(newest=release, fetch=None, **options):
        started = []

        def save(file, target, stop):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"setup")

        found = Updates(newest, fetch or save, tmp_path / "new", **{"can_install": lambda: True, "start": lambda command, **_: started.append(command), **options})
        found.started = started
        return found
    return new


def load(updates):
    updates.load()
    updates._loading.join(5)
    return updates.state()


def test_versions_are_compared_by_their_numbers():
    assert numbers("v2.10.0") > numbers("2.9.1") > numbers("2.9.1rc2") > numbers("2.9.1rc1") > numbers("2.9.1.dev5") and numbers(VERSION)
    assert numbers("latest") is numbers("2.0") is None


def test_only_a_newer_finished_release_counts():
    assert read_release(release())["version"] == "99.0.0"
    assert read_release(release("1.0.0")) is read_release(None) is read_release({}) is read_release({**release(), "prerelease": True}) is read_release({**release(), "tag_name": "nightly"}) is None


@pytest.mark.parametrize("wrong", [{"digest": None}, {"digest": "md5:1"}, {"name": "other.exe"}, {"browser_download_url": "https://example.org/IntroSynth-99.0.0-setup.exe"}, {"browser_download_url": "https://github.com/someone/IntroSynth/releases/download/v99.0.0/IntroSynth-99.0.0-setup.exe"}])
def test_a_file_that_cannot_be_checked_is_never_downloaded(make, wrong):
    updates = make(lambda: release(**wrong))
    assert updates.look() and updates.state()["new"] == "99.0.0" and not updates.state()["can_install"]
    updates.load()
    assert updates._loading is None


def test_download_then_install_after_the_end(make):
    updates = make()
    with pytest.raises(UpdateError):
        updates.restart()
    updates.look()
    assert load(updates)["ready"] and not updates.started
    updates.restart()
    assert updates.finish() and updates.started[0][0].endswith("IntroSynth-99.0.0-setup.exe") and {"/SILENT", "/UPDATE=1", "/REOPEN=1"} <= set(updates.started[0])


def test_without_a_wish_nothing_is_installed(make):
    updates = make()
    updates.look()
    load(updates)
    assert not updates.finish() and updates.started == []


def test_by_itself_when_the_app_is_closed(make, monkeypatch):
    Settings.save(updates="auto")
    updates = make()
    updates.look()
    load(updates)
    monkeypatch.setattr(module, "_computer_is_ending", lambda: True)
    assert not updates.finish()
    monkeypatch.setattr(module, "_computer_is_ending", lambda: False)
    assert updates.finish() and "/REOPEN=0" in updates.started[0]


def test_a_changed_file_is_not_started(make):
    calls = []

    def fetch(file, target, stop):
        calls.append(1)
        if len(calls) > 1:
            raise DownloadError("damaged")

    updates = make(fetch=fetch)
    updates.look()
    load(updates)
    updates.restart()
    assert not updates.finish() and updates.started == []


def test_problems(make):
    def offline():
        raise OSError

    assert not make(offline).look() and make(lambda: None).look()

    def broken(*_):
        raise DownloadError("A download did not work")

    updates = make(fetch=broken)
    updates.look()
    assert load(updates)["error"] == "A download did not work" and not updates.state()["ready"]


def test_old_setup_files_are_deleted(make, tmp_path):
    (tmp_path / "new").mkdir()
    old, part = tmp_path / "new" / "IntroSynth-98.0.0-setup.exe", tmp_path / "new" / "IntroSynth-99.0.0-setup.exe.part"
    old.write_bytes(b"x"), part.write_bytes(b"x")
    make().look()
    assert not old.exists() and part.exists()
    make(lambda: None).look()
    assert not (tmp_path / "new").exists()


def test_a_copy_without_the_setup_file_gets_the_page(make):
    updates = make(can_install=lambda: False)
    updates.look()
    updates.load()
    state = updates.state()
    assert not state["can_install"] and not state["loading"] and state["page"] == HOME + "tag/v99.0.0"


def test_the_buttons(make, tmp_path):
    class Work:
        active = True

        def state(self):
            return {"active": self.active}

    updates, work, closed = make(), Work(), threading.Event()
    app = create_app(Library(tmp_path / "projects"), "secret", jobs=work, updates=updates)
    app.state.quit = closed.set
    with TestClient(app, base_url="http://127.0.0.1:5000", cookies={"introsynth": "secret"}) as client:
        assert client.get("/api/update").json()["new"] is None
        assert client.post("/api/update/look").json()["new"] == "99.0.0"
        assert client.post("/api/update/restart").status_code == 409
        client.post("/api/update/load")
        updates._loading.join(5)
        assert client.get("/api/update").json()["ready"]
        assert "still working" in client.post("/api/update/restart").json()["detail"] and not closed.is_set()
        work.active = False
        assert client.post("/api/update/restart").status_code == 200 and closed.is_set()
        assert client.put("/api/preferences", json={"updates": "auto"}).json()["preferences"]["updates"] == "auto" and Settings.load().updates == "auto"
