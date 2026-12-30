"""Writes the drafts of a run at the same time, in the background."""
import sqlite3
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor

from ..settings import Settings
from . import local, openrouter
from .check import cited, clean, plain
from .closeness import Closeness
from .edit import problems_of
from .estimate import CHECK_BATCH, INSTRUCTIONS, PROPOSALS, REWRITE_READS, REWRITE_THINKING, ROUNDS, checks, estimate, rewrite_words
from .follow import PLAN, Unusable as UnusableChange, change_in_parts, most_given, problems_after, sentences_of, without_copied
from .original import make_original
from .parts import Unusable, write_parts
from .prompts import messages, read_rewritten, rewrite_messages, same_messages
from .support import make_supported, read_same, same_form
from .writer import SPARE, THINKING, DraftError, body, write

PROPOSED_WORDS = 400  # in one answer of a model on this computer, which gets three sentences at a time
SAME_WORDS = 150  # to judge one new sentence
SAVE_EVERY = 5.0  # seconds, so that little is lost if the computer fails
NEEDS_MARK = ("anthropic/",)  # these reuse the material only if it is marked


class Busy(Exception):
    """Other drafts are being written."""


class _Stopped(Exception):
    """The user has stopped the run."""


class _Later:
    """A local model that is started when it is first needed."""

    def __init__(self, make):
        self._make, self._lock, self._writer, self._error = make, threading.Lock(), None, None

    def write(self, *args):
        with self._lock:
            if self._error:
                raise self._error
            if self._writer is None:
                try:
                    self._writer = self._make().__enter__()
                except DraftError as error:
                    self._error = error
                    raise
        return self._writer.write(*args)

    def close(self):
        if self._writer:
            self._writer.close()


def _expected(model, material, options):
    change = options.get("change")
    if change and model.get("local"):
        material = most_given(material)
    return estimate(model, material, options["prompt"], 1, options["words"], change.text if change else "")


def _room(parts, change):
    """How many tokens a model on this computer needs. For a change, only the longest question counts, so that more cards can hold the model."""
    count = {part["name"]: part["tokens"] for part in parts}
    if not change:
        return sum(count.values())
    return max(local.CHECK_TOKENS, sum(count.get(name, 0) for name in ("introductions", "prompt")) + 2 * count["old"] + int(SPARE * count["draft"]) + local.THINKING)


def _applied(change, result):
    """The answer of the model put into the draft. A change that is not complete is not used, because it could leave half a paragraph."""
    if result["finish"] == "stopped":
        raise DraftError("You stopped this change. The earlier version is as it was.")
    if result["finish"] == "length":
        raise DraftError("The change became too long and was not finished. Ask for less at a time, or select a part of the text.")
    if result["finish"] != "stop":
        raise DraftError("The connection to the model broke off. The earlier version is as it was. Try again.")
    try:
        return {**result, "text": change.apply(result["text"])}
    except UnusableChange as error:
        raise DraftError(str(error)) from None


class DraftRuns:
    def __init__(self, write=write, closeness=lambda sources: Closeness(sources, Settings.load()), local_writer=local.LocalWriter):
        self._write, self._closeness, self._local_writer = write, closeness, local_writer
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._thread, self._state = None, {}
        self._edits, self._edit_thread = {}, None  # the drafts whose edited sentences are being compared with the papers

    def state(self):
        with self._lock:
            return {**self._state, "words": dict(self._state.get("words", {})), "checking": set(self._state.get("checking", ()))} if self._state else {}

    def active(self, project_id=None):
        state = self.state()
        return bool(state.get("active")) and project_id in (None, state["project"])

    def start(self, project_id, project, material, model, options, key, limit):
        """Start a run and give the IDs of its drafts. options: prompt, drafts and words. A local model needs no key."""
        return self._begin(project_id, project, material, model, options, key, limit, lambda: project.add_drafts(options["drafts"], prompt=options["prompt"], length=options["words"], model=model["id"], model_name=model["name"]))

    def change(self, project_id, project, material, model, parent, change, planned, key, limit):
        """Start a follow-up change of the draft parent, and give the ID of the new version."""
        options = {"prompt": change.asked, "drafts": 1, "words": change.words, "change": change}
        part = plain(change.text[slice(*change.span)]) if change.span else ""
        return self._begin(project_id, project, material, model, options, key, limit, lambda: [project.add_change(parent, planned, change=change.request, part=part, model=model["id"], model_name=model["name"])])[0]

    def _begin(self, project_id, project, material, model, options, key, limit, add):
        with self._lock:
            if self._state.get("active"):
                raise Busy
            self._stop.clear()
            ids = add()
            self._state = {"project": project_id, "active": True, "stopping": False, "words": {}, "checking": set()}
            self._thread = threading.Thread(target=self._run, args=(project, material, model, options, key, limit, ids), daemon=True)
            self._thread.start()
        return ids

    def edited(self, project_id, project, draft_id, change, known, material):
        """Compare the sentences that the user has written with the papers, in the background. change: with the text and the problems before."""
        name, mark, text = (project_id, draft_id), object(), project.draft(draft_id)["text"]
        with self._lock:
            self._edits[name] = mark  # an earlier check of this draft is out of date now

        def check():
            closeness = self._closeness([source.text for source in material.sentences])
            try:
                problems = problems_of(change, text, known, material, closeness)
                with self._lock:
                    if self._edits.get(name) is mark:
                        project.save_draft(draft_id, problems=problems)
            except sqlite3.Error:  # the project was deleted meanwhile
                pass
            finally:
                closeness.close()
                with self._lock:
                    if self._edits.get(name) is mark:
                        del self._edits[name]

        self._edit_thread = threading.Thread(target=check, daemon=True)
        self._edit_thread.start()

    def comparing(self, project_id):
        """The IDs of the drafts whose edited sentences are being compared."""
        with self._lock:
            return {draft for project, draft in self._edits if project == project_id}

    def stop(self):
        with self._lock:
            if self._state.get("active"):
                self._stop.set()
                self._state["stopping"] = True

    def wait(self, seconds=None):
        for thread in (self._thread, self._edit_thread):
            if thread:
                thread.join(seconds)

    def _run(self, project, material, model, options, key, limit, ids):
        try:
            if not model.get("local"):
                checker = model.get("checker")
                helper = _Later(lambda: self._local_writer(checker, local.CHECK_TOKENS, len(ids), self._stop)) if checker else None
                try:
                    self._write_all(project, material, model, options, key, limit, ids, self._write, helper.write if helper else None)
                finally:
                    if helper:
                        helper.close()
                return
            tokens = _room(_expected(model, material, options)["parts"], "change" in options)
            with self._local_writer(model["id"], tokens, len(ids), self._stop) as writer:
                self._write_all(project, material, model, options, key, limit, ids, writer.write)
        except DraftError as error:  # the local model did not start
            for draft_id in ids:
                project.save_draft(draft_id, state="stopped" if self._stop.is_set() else "failed", error=str(error), cost=0.0)
        finally:
            with self._lock:
                self._state.update(active=False, stopping=False)

    def _write_all(self, project, material, model, options, key, limit, ids, write, check_write=None):
        """check_write: a model on this computer that checks the citations of an online draft."""
        here = bool(model.get("local") or check_write)  # the check costs nothing
        check_write = check_write or write
        expected, change = _expected(model, material, options), options.get("change")
        sent = sum(part["tokens"] for part in expected["parts"] if part["name"] in ("introductions", "works", "prompt", "old"))
        again = sum(part["cost"] for part in expected["parts"] if part["name"] in ("close", "rewriting")) / ROUNDS
        checking = sum(part["cost"] for part in expected["parts"] if part["name"] in ("evidence", "checking"))
        session, spent = uuid.uuid4().hex, []
        known = set(cited(material.list))  # not all works of the project: the model can only know those that it was given
        if change:
            known |= set(cited(change.text))
        closeness = self._closeness([source.text for source in material.sentences])

        thinks = bool(model.get("parts")) if change else None  # a change is a small task: the large model does it well without thinking, which takes it minutes

        def request(content, words, reads, session, thinking=THINKING):
            return local.body(content, words, thinking=thinks) if model.get("local") else body(model, content, words, reads, session, thinking)

        reading = threading.Event()  # the first draft has begun: the others can now reuse what the model has read

        def helpers(draft_id, cost):
            """Three functions that improve the text and add their cost to that of the draft: one has sentences rewritten, one asks about citations, one whether new sentences say the same as the old ones.
            They give None if that is not possible: the draft is then kept as it is."""
            adding = threading.Lock()

            def add(result, planned):
                nonlocal cost
                with adding:
                    spent.append(planned if result["cost"] is None else result["cost"])
                    cost = None if cost is None or result["cost"] is None else cost + result["cost"]
                    project.save_draft(draft_id, cost=cost)

            def rewrite(chosen):
                if self._stop.is_set() or sum(spent) + again > limit:
                    return None
                try:
                    asked = rewrite_messages(chosen)
                    content = local.body(asked, PROPOSED_WORDS, thinking=False) if model.get("local") else request(asked, PROPOSALS * rewrite_words(options["words"]), REWRITE_READS, uuid.uuid4().hex, REWRITE_THINKING)
                    result = write(key, content, self._stop, lambda: None, lambda _: None, openrouter.ask)
                except DraftError:
                    return None
                add(result, again / 2)
                return read_rewritten(result["text"], chosen) if result["finish"] == "stop" else None

            def check(content, form, words):
                if self._stop.is_set() or not here and sum(spent) + checking / 4 > limit:
                    return None
                try:
                    content = local.body(content, words, form) if here else body(model, content, words, sum(len(part["content"]) for part in content) // 3 + INSTRUCTIONS, uuid.uuid4().hex, REWRITE_THINKING)
                    result = check_write(key, content, self._stop, lambda: None, lambda _: None, openrouter.ask)
                except DraftError:
                    return None
                if not here:
                    add(result, checking / 4)
                return result["text"] if result["finish"] == "stop" else None

            def same(pairs):
                if here:  # one at a time, which a small model does best
                    def one(pair):
                        verdict = look(pair)
                        if verdict and verdict[0] and local.is_small(model.get("checker") or model["id"]):  # in a test, this found half of the changed meanings that it had overlooked
                            back = look(pair[::-1])
                            return (False, "") if back and not back[0] else verdict
                        return verdict

                    def look(pair):
                        try:
                            result = check_write(key, local.body(same_messages([pair]), SAME_WORDS, same_form(1)), self._stop, lambda: None, lambda _: None, openrouter.ask)
                        except DraftError:
                            return None
                        return read_same(result["text"], 1)[0] if result["finish"] == "stop" else None

                    with ThreadPoolExecutor(4) as threads:
                        return list(threads.map(one, pairs))
                nothing = [None] * len(pairs)
                if self._stop.is_set() or sum(spent) + again / 2 > limit:
                    return nothing
                try:
                    result = write(key, body(model, same_messages(pairs), SAME_WORDS * len(pairs), REWRITE_READS, uuid.uuid4().hex, REWRITE_THINKING), self._stop, lambda: None, lambda _: None, openrouter.ask)
                except DraftError:
                    return nothing
                add(result, again / 2)
                return read_same(result["text"], len(pairs)) if result["finish"] == "stop" else nothing

            return rewrite, check, same

        def in_parts(on_text):
            """A draft by a small model on this computer. It gives the same as write."""
            text = ""

            def ask(rules, task, form, length=600):
                content = local.body([{"role": "system", "content": rules}, {"role": "user", "content": task}], length, form, thinking=rules != PLAN and thinks is not False)
                result = write(key, content, self._stop, reading.set, lambda _: None, openrouter.ask)
                if result["finish"] == "stopped":
                    raise _Stopped
                return result["text"] if result["finish"] == "stop" else ""

            def show(new):
                nonlocal text
                text = new
                on_text(new)

            try:
                return {"text": change_in_parts(change, material, ask, closeness.alike) if change else write_parts(material, options["prompt"], options["words"], ask, closeness.alike, show), "finish": "stop", "cost": 0.0}
            except _Stopped:
                return {"text": text, "finish": "stopped", "cost": 0.0}
            except UnusableChange as error:
                raise DraftError(str(error)) from None
            except Unusable:
                raise DraftError("The model could not plan this text. Try again, or choose another model.") from None

        def one(number, draft_id):
            last = time.monotonic()

            def on_text(text):
                nonlocal last
                with self._lock:
                    self._state["words"][draft_id] = len(text.split())
                if time.monotonic() - last > SAVE_EVERY:
                    last = time.monotonic()
                    if not change:  # it is only a part of the text
                        project.save_draft(draft_id, text=text)

            try:
                if self._stop.is_set():
                    raise DraftError("Stopped before it was begun. It has cost nothing.")
                if sum(spent) + expected["cost"] > limit:
                    raise DraftError("Not written, because the drafts before it have used up your spending limit.")
                if model.get("parts") or change and model.get("local"):
                    self._finish(project, material, draft_id, in_parts(on_text), known, closeness, options["words"], here, *helpers(draft_id, 0.0), change, free=True)
                    return
                content = request(change.messages(material) if change else messages(material, options["prompt"], options["words"], number, len(ids), cache=len(ids) > 1 and model["id"].startswith(NEEDS_MARK)), options["words"], sent, session)
                result = write(key, content, self._stop, reading.set, on_text, openrouter.ask)
                spent.append(expected["cost"] if result["cost"] is None else result["cost"])
                if change:
                    project.save_draft(draft_id, cost=result["cost"])
                    result = _applied(change, result)
                self._finish(project, material, draft_id, result, known, closeness, options["words"], here, *helpers(draft_id, result["cost"]), change, free=bool(model.get("local")))
            except DraftError as error:
                project.save_draft(draft_id, state="stopped" if self._stop.is_set() else "failed", error=str(error), **({"cost": 0.0} if model.get("local") else {}))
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
            closeness.close()

    def _finish(self, project, material, draft_id, result, known, closeness, words, here, rewrite, check, same, change=None, free=False):
        project.save_draft(draft_id, text=result["text"], cost=result["cost"])  # it is paid, so keep it whatever happens next
        text, problems = clean(result["text"], known)
        if text:
            with self._lock:
                self._state["checking"].add(draft_id)
            whole, notes = result["finish"] == "stop", {}
            skip = frozenset(sentences_of(change.text)) if change else frozenset()
            if whole:
                most, corrected = (None, None) if here else checks(words)
                text, notes = make_supported(text, material.about, check, local.CHECK_BATCH if here else CHECK_BATCH, most, corrected, skip)
            text, more = make_original(text, material, closeness, None if free else words, rewrite if whole else lambda _: None, notes, skip, same)
            problems += ([notes[None]] if None in notes else []) + more
            if change:
                try:
                    text, problems = without_copied(change, text, problems)
                except UnusableChange as error:
                    project.save_draft(draft_id, text="")
                    raise DraftError(str(error)) from None
                problems = problems_after(change, text, problems)
        state, error = "done", ""
        if result["finish"] == "stopped":
            state, error = "stopped", "You stopped this draft."
        elif result["finish"] == "length" and not text:
            state, error = "failed", "The model used all its room for thinking and wrote no text. " + ("Try again." if result["cost"] == 0 else "It has still cost money. Choose another model.")
        elif result["finish"] == "error" or not text:
            state, error = "failed", "The connection to the model broke off." if text else "The model gave no text. Try again, or choose another model."
        elif result["finish"] == "length":
            problems.insert(0, {"code": "cut", "message": "The model stopped before the end, because the draft became too long.", "text": ""})
        works = project.some_works(cited(text)) if text else {}
        project.save_draft(draft_id, text=text, state=state, error=error, problems=problems if text else [], works=works)
