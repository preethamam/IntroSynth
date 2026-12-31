"""Runs one project at a time in the background, because a run uses all GPUs or most of the processor."""
import threading
import time
import traceback

from ..engine import extract_folder
from ..readers import ReaderUnavailable
from ..references.engine import link_project
from ..settings import Settings


class Busy(Exception):
    """Another run is active."""


class Jobs:
    def __init__(self, library, extract=extract_folder, link=link_project):
        self.library, self.extract, self.link = library, extract, link
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._state = {}

    def state(self):
        with self._lock:
            state = dict(self._state)
        if state:
            state["seconds"] = round((state.pop("ended") or time.time()) - state.pop("started"))
        return state

    def _set(self, **changes):
        with self._lock:
            self._state.update(changes)

    def start(self, project_id, mode):
        with self._lock:
            if self._state.get("active"):
                raise Busy
            self._stop.clear()
            self._state = {"project": project_id, "active": True, "step": "reading", "message": "Checking the papers", "done": 0, "total": 0,
                           "error": "", "stopping": False, "started": time.time(), "ended": None}
            self._thread = threading.Thread(target=self._run, args=(project_id, mode), daemon=True)
            self._thread.start()

    def stop(self):
        with self._lock:
            if self._state.get("active"):
                self._stop.set()
                self._state["stopping"] = True

    def wait(self, seconds=None):
        if self._thread:
            self._thread.join(seconds)

    def _run(self, project_id, mode):
        project = self.library.get(project_id)
        folder, settings = project.info()["folder"], Settings.load()
        message = "Finished"
        project.set_info(unfinished="1")  # stays if the app is closed during the run
        project.touch()
        try:
            with open(self.library.path(project_id).with_suffix(".log"), "a", encoding="utf-8") as log:
                self.extract(
                    folder, project, mode, settings=settings, log=log, stop=self._stop,
                    on_start=lambda total: self._set(total=total, message="Starting the reader" if total else "All papers have already been read"),
                    on_result=lambda result, done, total: self._set(done=done, total=total, message=result.file))
                if not self._stop.is_set():
                    self._set(step="linking", message="Linking the citations")
                    options = {"settings": settings, "log": log, "stop": self._stop}
                    self.link(project, folder, online=False, **options)  # quick, so that the citations can be seen during the lookup
                    self._set(step="lookup")
                    report = self.link(project, folder, progress=lambda text: self._set(message=text), **options)
                    if report.not_looked_up and not self._stop.is_set():
                        message = f"Finished, but some reference details could not be looked up ({report.not_looked_up}). Run it again to continue."
                    if not report.not_looked_up:
                        project.set_info(unfinished="")
        except ReaderUnavailable as error:
            self._set(error=str(error))
        except Exception as error:
            traceback.print_exc()
            self._set(error=f"{type(error).__name__}: {error}")
        project.touch()
        self._set(active=False, stopping=False, ended=time.time(), message="Stopped" if self._stop.is_set() else message)
