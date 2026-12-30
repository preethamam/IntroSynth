"""Finds a new version of the app, downloads its setup file and starts it.

The versions are the releases of the app's own page on GitHub. The setup file is used only if it comes from there and its
checksum is the one that GitHub gives for it. It runs after the app has ended, because it replaces the files of the app.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from . import VERSION
from .download import DownloadError, download, part_of
from .settings import FROZEN, Settings

HOME = "https://github.com/preethamam/IntroSynth/releases/"
LATEST = "https://api.github.com/repos/preethamam/IntroSynth/releases/latest"  # only finished releases, no trial versions
EVERY = 24 * 3600  # seconds between two looks
CHOICES = ("ask", "auto", "off")  # tell the user, install by itself after the app is closed, or never look
STAGES = {"dev": -4, "a": -3, "b": -2, "rc": -1, None: 0}
SHUTTING_DOWN = 0x2000


class UpdateError(Exception):
    """The message can be shown to the user."""


def numbers(version):
    """A version that can be compared, or None. A trial version such as 2.1.0rc1 comes before 2.1.0."""
    found = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:[.-]?(dev|a|b|rc)\.?(\d*))?", version.strip())
    return (*(int(part) for part in found.groups()[:3]), STAGES[found[4]], int(found[5] or 0)) if found else None


def newest():
    """What GitHub says about the newest release, or None if there is none."""
    question = urllib.request.Request(LATEST, headers={"User-Agent": "IntroSynth", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(question, timeout=20) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def read_release(found):
    """{version, page, file: {url, sha256, size} or None}, or None if it is not newer than this app."""
    version = str((found or {}).get("tag_name", "")).removeprefix("v")
    if not numbers(version) or numbers(version) <= numbers(VERSION) or found.get("draft") or found.get("prerelease"):
        return None
    name, file = f"IntroSynth-{version}-setup.exe", None
    for asset in found.get("assets", []):
        url, checksum = str(asset.get("browser_download_url", "")), re.fullmatch(r"sha256:([0-9a-f]{64})", str(asset.get("digest")))
        if asset.get("name") == name and url == f"{HOME}download/{found['tag_name']}/{name}" and checksum:
            file = {"url": url, "sha256": checksum[1], "size": int(asset.get("size") or 0)}
    return {"version": version, "page": f"{HOME}tag/{found['tag_name']}", "file": file}


def can_install():
    """Only a copy that was installed with the setup file can be replaced by a newer one."""
    return FROZEN and sys.platform == "win32" and (Path(sys.executable).parent / "unins000.exe").is_file()


def _computer_is_ending():
    """Windows is shutting down. A setup that is killed halfway would leave a broken app."""
    if sys.platform != "win32":
        return False
    import ctypes

    return bool(ctypes.windll.user32.GetSystemMetrics(SHUTTING_DOWN))


class Updates:
    def __init__(self, newest=newest, fetch=download, folder=None, can_install=can_install, start=subprocess.Popen):
        self._newest, self._fetch, self._can_install, self._start = newest, fetch, can_install, start
        self._folder = Path(folder or Path(tempfile.gettempdir()) / "IntroSynth-update")
        self._lock, self._stop, self._wake = threading.Lock(), threading.Event(), threading.Event()
        self._release, self._ready, self._error, self._looked, self._again = None, None, "", False, False
        self._loading = None  # the thread of the download

    def state(self):
        with self._lock:
            release, file = self._release, (self._release or {}).get("file")
            loading = self._loading is not None and self._loading.is_alive()
            return {"version": VERSION, "new": release and release["version"], "page": release and release["page"], "can_install": bool(file) and self._can_install(), "loading": loading,
                    "percent": self._percent(file) if loading else 0, "ready": self._ready is not None, "error": self._error, "looked": self._looked}

    def _target(self):
        return self._folder / self._release["file"]["url"].rsplit("/", 1)[1]

    def _percent(self, file):
        part = part_of(self._target())
        return min(99, 100 * part.stat().st_size // file["size"]) if file["size"] and part.is_file() else 0

    def start(self):
        """Look for new versions in the background, now and once a day."""
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        while not self._stop.is_set():
            if Settings.load().updates != "off":
                self.look()
                if Settings.load().updates == "auto":
                    self.load()
            self._wake.wait(EVERY)
            self._wake.clear()

    def look(self):
        """Ask GitHub once. A problem is no reason to disturb the user, who may be offline."""
        try:
            release = read_release(self._newest())
        except (OSError, ValueError, AttributeError, TypeError, KeyError):
            return False
        with self._lock:
            if self._loading and self._loading.is_alive():
                return True
            if self._release != release:
                self._release, self._ready, self._error = release, None, ""
            self._looked = True
            wanted = self._target().name if release and release["file"] else None
        self._tidy(wanted)
        return True

    def _tidy(self, wanted):
        """Delete the setup files of other versions. They are only needed once."""
        for path in self._folder.glob("*") if self._folder.is_dir() else []:
            if wanted is None or not path.name.startswith(wanted):
                path.unlink(missing_ok=True)
        if wanted is None:
            shutil.rmtree(self._folder, ignore_errors=True)

    def load(self):
        """Download the setup file in the background and check it."""
        with self._lock:
            if self._ready or not (self._release or {}).get("file") or not self._can_install() or self._loading and self._loading.is_alive():
                return
            self._error = ""
            self._loading = threading.Thread(target=self._load, args=(self._release["file"], self._target()), daemon=True)
            self._loading.start()

    def _load(self, file, target):
        ready = error = None
        try:
            self._fetch(file, target, self._stop)
            ready = target
        except DownloadError as problem:
            error = "" if self._stop.is_set() else str(problem)
        except OSError as problem:
            error = f"The new version could not be saved: {problem}"
        with self._lock:
            self._ready, self._error = ready, error or ""

    def restart(self):
        """The user wants the new version now: the setup file runs as soon as the app has ended, and opens the new one."""
        with self._lock:
            if not self._ready:
                raise UpdateError("The new version is not downloaded yet.")
            self._again = True

    def finish(self):
        """Called when the app has ended. Starts the setup file if the user or the setting wants it."""
        self._stop.set()
        self._wake.set()
        if not self._ready or not (self._again or Settings.load().updates == "auto") or _computer_is_ending():
            return False
        try:
            self._fetch(self._release["file"], self._ready, threading.Event())  # it only compares the checksum again: the file may have been changed since
            self._start([str(self._ready), "/SILENT", "/SP-", "/NORESTART", "/UPDATE=1", f"/REOPEN={int(self._again)}"], close_fds=True, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})  # otherwise the new app takes itself for a part of this one
        except (OSError, DownloadError) as problem:
            print(f"The new version could not be installed: {problem}", flush=True)
            return False
        return True
