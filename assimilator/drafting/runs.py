"""Writes the drafts of a run at the same time, in the background."""
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor

from . import openrouter
from .check import cited, clean, copied
from .estimate import estimate
from .prompts import messages
from .writer import DraftError, body, write

SAVE_EVERY = 5.0  # seconds, so that little is lost if the computer fails
NEEDS_MARK = ("anthropic/",)  # these reuse the material only if it is marked


class Busy(Exception):
    """Other drafts are being written."""


class DraftRuns:
    def __init__(self, write=write):
        self._write = write
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._thread, self._state = None, {}

    def state(self):
        with self._lock:
            return {**self._state, "words": dict(self._state.get("words", {}))} if self._state else {}

    def active(self, project_id=None):
        state = self.state()
        return bool(state.get("active")) and project_id in (None, state["project"])

    def start(self, project_id, project, material, model, options, key, limit):
        """Start a run and give the IDs of its drafts. options: prompt, drafts and words."""
        with self._lock:
            if self._state.get("active"):
                raise Busy
            self._stop.clear()
            ids = project.add_drafts(options["drafts"], prompt=options["prompt"], length=options["words"], model=model["id"], model_name=model["name"])
            self._state = {"project": project_id, "active": True, "stopping": False, "words": {}}
            self._thread = threading.Thread(target=self._run, args=(project, material, model, options, key, limit, ids), daemon=True)
            self._thread.start()
        return ids

    def stop(self):
        with self._lock:
            if self._state.get("active"):
                self._stop.set()
                self._state["stopping"] = True

    def wait(self, seconds=None):
        if self._thread:
            self._thread.join(seconds)

    def _run(self, project, material, model, options, key, limit, ids):
        expected = estimate(model, material, options["prompt"], 1, options["words"])
        sent = sum(part["tokens"] for part in expected["parts"] if part["name"] not in ("draft", "thinking"))
        session, spent = uuid.uuid4().hex, []
        known = set(cited(material.list))  # not all works of the project: the model can only know those that it was given
        reading = threading.Event()  # the first draft has begun: the others can now reuse what the model has read

        def one(number, draft_id):
            last = time.monotonic()

            def on_text(text):
                nonlocal last
                with self._lock:
                    self._state["words"][draft_id] = len(text.split())
                if time.monotonic() - last > SAVE_EVERY:
                    last = time.monotonic()
                    project.save_draft(draft_id, text=text)

            try:
                if self._stop.is_set():
                    raise DraftError("Stopped before it was begun. It has cost nothing.")
                if sum(spent) + expected["cost"] > limit:
                    raise DraftError("Not written, because the drafts before it have used up your spending limit.")
                content = body(model, messages(material, options["prompt"], options["words"], number, len(ids), cache=len(ids) > 1 and model["id"].startswith(NEEDS_MARK)), options["words"], sent, session)
                result = self._write(key, content, self._stop, reading.set, on_text, openrouter.ask)
                spent.append(expected["cost"] if result["cost"] is None else result["cost"])
                self._finish(project, material, draft_id, result, known)
            except DraftError as error:
                project.save_draft(draft_id, state="stopped" if self._stop.is_set() else "failed", error=str(error))
            except Exception as error:
                traceback.print_exc()
                project.save_draft(draft_id, state="failed", error=f"{type(error).__name__}: {error}")
            finally:
                reading.set()

        try:
            with ThreadPoolExecutor(len(ids)) as threads:
                threads.submit(one, 1, ids[0])
                reading.wait()
                for number, draft_id in enumerate(ids[1:], 2):
                    threads.submit(one, number, draft_id)
            project.touch()
        finally:
            with self._lock:
                self._state.update(active=False, stopping=False)

    def _finish(self, project, material, draft_id, result, known):
        project.save_draft(draft_id, text=result["text"], cost=result["cost"])  # it is paid, so keep it whatever happens next
        text, problems = clean(result["text"], known)
        problems += copied(text, material.introductions)
        state, error = "done", ""
        if result["finish"] == "stopped":
            state, error = "stopped", "You stopped this draft."
        elif result["finish"] == "length" and not text:
            state, error = "failed", "The model used all its room for thinking and wrote no text. It has still cost money. Choose another model."
        elif result["finish"] == "error" or not text:
            state, error = "failed", "The connection to the model broke off." if text else "The model gave no text. Try again, or choose another model."
        elif result["finish"] == "length":
            problems.insert(0, {"code": "cut", "message": "The model stopped before the end, because the draft became too long.", "text": ""})
        works = project.some_works(cited(text)) if text else {}
        project.save_draft(draft_id, text=text, state=state, error=error, problems=problems if text else [], works=works)
