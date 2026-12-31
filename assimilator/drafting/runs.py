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
from .estimate import CHECK_BATCH, HELP_THINKING, INSTRUCTIONS, PROPOSALS, REWRITE_READS, REWRITE_THINKING, ROUNDS, checks, estimate, rewrite_words
from .follow import PLAN, Unusable as UnusableChange, change_in_parts, most_given, problems_after, sentences_of, without_copied
from .ideas import incomplete, keep_wordings, questions_of, suggest, wanted_of, with_wordings, without_wordings
from .original import make_original
from .parts import Unusable, write_parts
from .prompts import TONES, messages, read_rewritten, rewrite_messages, same_messages, sense_messages
from .spread import spread
from .strongest import ALL, AUTOMATIC, fewer, only_strongest
from .support import make_supported, read_same, read_slips, same_form, sense_form
from .writer import SPARE, THINKING, DraftError, body, write

PROPOSED_WORDS = 400  # in one answer of a model on this computer, which gets three sentences at a time
SAME_WORDS = 150  # to judge one new sentence
SENSE_WORDS = 60  # to find a word in it that makes no sense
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


def _same_here(pairs, write, small, stop):
    """Whether each new sentence says the same as the old one, judged by a model on this computer: one at a time, which a small model does best."""
    def look(pair):
        try:
            result = write("", local.body(same_messages([pair]), SAME_WORDS, same_form(1)), stop, lambda: None, lambda _: None, openrouter.ask)
        except DraftError:
            return None
        return read_same(result["text"], 1)[0] if result["finish"] == "stop" else None

    def nonsense(sentence):
        try:
            result = write("", local.body(sense_messages([plain(sentence)]), SENSE_WORDS, sense_form(1)), stop, lambda: None, lambda _: None, openrouter.ask)
        except DraftError:
            return ""
        return read_slips(result["text"], [plain(sentence)])[0] if result["finish"] == "stop" else ""

    def one(pair):
        if small and (wrong := nonsense(pair[1])):  # it also writes words that only look like the right ones, and the comparison overlooks them
            return False, f'This makes no sense: "{wrong}".'
        verdict = look(pair)
        if verdict and verdict[0] and small:  # in a test, this found half of the changed meanings that it had overlooked
            back = look(pair[::-1])
            return (False, "") if back and not back[0] else verdict
        return verdict

    with ThreadPoolExecutor(4) as threads:
        return list(threads.map(one, pairs))


def _expected(model, material, options):
    change = options.get("change")
    if change and model.get("local"):
        material = most_given(material)
    return estimate(model, material, options["prompt"], 1, options["words"], change.text if change else "", options.get("questions", False))


def _room(parts, change):
    """How many tokens a model on this computer needs. For a change, only the longest question counts, so that more cards can hold the model."""
    count = {part["name"]: part["tokens"] for part in parts}
    if not change:
        return sum(count.values())
    return max(local.CHECK_TOKENS, sum(count.get(name, 0) for name in ("introductions", "prompt")) + 2 * count["old"] + int(SPARE * count["draft"]) + local.THINKING)


def _applied(change, result):
    """The answer of the model put into the draft. A change that is not complete is not used, because it could leave half a paragraph."""
    if result["finish"] == "stopped":
        raise DraftError("You stopped this change. The earlier version is unchanged.")
    if result["finish"] == "length":
        raise DraftError("The change became too long and was not finished. Ask for less at a time, or select a part of the text.")
    if result["finish"] != "stop":
        raise DraftError("The connection to the model broke off. The earlier version is unchanged. Try again.")
    try:
        return {**result, "text": change.apply(result["text"])}
    except UnusableChange as error:
        raise DraftError(str(error)) from None


SLOTS = 4  # short questions that one copy of a model on this computer answers at the same time


class DraftRuns:
    def __init__(self, write=write, closeness=lambda sources: Closeness(sources, Settings.load()), local_writer=local.LocalWriter):
        self._write, self._closeness, self._local_writer = write, closeness, local_writer
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._thread, self._state = None, {}
        self._previews = {}  # {(sentence, tone): a wording whose meaning is being checked}
        self._declined = set()  # (project, draft) whose missing wordings are not looked for again by itself: stopped, failed or finished
        self._edits, self._edit_thread = {}, None  # the drafts whose edited sentences are being compared with the papers

    def state(self):
        with self._lock:
            return {**self._state, "words": dict(self._state.get("words", {})), "checking": set(self._state.get("checking", ())), "failed": dict(self._state.get("failed", {}))} if self._state else {}

    def active(self, project_id=None):
        state = self.state()
        return bool(state.get("active")) and project_id in (None, state["project"])

    def previews(self, project_id, draft_id):
        """{sentence: {tone: a wording that is original, but whose meaning is still being checked}}"""
        found = {}
        with self._lock:
            if self._state.get("project") == project_id and draft_id in self._state.get("helping", {}):
                for (sentence, tone), new in self._previews.items():
                    if new:
                        found.setdefault(sentence, {})[tone] = new
        return found

    def unasked(self):
        """Whether the app is only filling in missing wordings by itself. This never keeps the user waiting."""
        state = self.state()
        return bool(state.get("active") and state.get("unasked"))

    def give_way(self, project_id=None):
        """End what the app does by itself, because the user wants something else. The wordings found so far are kept."""
        if self.unasked() and project_id in (None, self._state["project"]):
            self._stop.set()
            self._thread.join(30)

    def fill(self, project_id, project, draft, material, model):
        """Look for all missing wordings of a draft with a model on this computer, without being asked. Gives False if there is nothing to do."""
        name = (project_id, draft["id"])
        if name in self._declined or not incomplete(draft["text"], draft["problems"]):
            return False
        if self.unasked():
            with self._lock:
                helping = self._state["helping"] if self._state["project"] == project_id else {}
                if any(one == draft["id"] or (project.draft(one) or {}).get("family") == draft["family"] for one in helping):
                    helping[draft["id"]] = "wordings"  # the user has made another version meanwhile: it gets the same wordings
                    return True
        self.help(project_id, project, draft, material, model, "wordings", 0.0, "", 0.0, unasked=True)
        return True

    def start(self, project_id, project, material, model, options, key, limit):
        """Start a run and give the IDs of its drafts. options: prompt, drafts and words, and citations, one of strongest.CHOICES. A local model needs no key."""
        return self._begin(project_id, project, material, model, options, key, limit, lambda: project.add_drafts(options["drafts"], prompt=options["prompt"], length=options["words"], model=model["id"], model_name=model["name"]))

    def change(self, project_id, project, material, model, parent, change, planned, key, limit):
        """Start a follow-up change of the draft parent, and give the ID of the new version."""
        options = {"prompt": change.asked, "drafts": 1, "words": change.words, "change": change}
        part = plain(change.text[slice(*change.span)]) if change.span else ""
        return self._begin(project_id, project, material, model, options, key, limit, lambda: [project.add_change(parent, planned, change=change.request, part=part, model=model["id"], model_name=model["name"])])[0]

    def _begin(self, project_id, project, material, model, options, key, limit, add):
        self.give_way()
        with self._lock:
            if self._state.get("active"):
                raise Busy
            self._stop.clear()
            ids = add()
            self._state = {"project": project_id, "active": True, "stopping": False, "words": {}, "checking": set(), "since": time.monotonic()}
            self._thread = threading.Thread(target=self._run, args=(project, material, model, options, key, limit, ids), daemon=True)
            self._thread.start()
        return ids

    def edited(self, project_id, project, draft_id, change, known, material, earlier=()):
        """Compare the sentences that the user has written with the papers, in the background. change: with the text and the problems before. earlier: the problems of the version that the user edited."""
        name, mark, text = (project_id, draft_id), object(), project.draft(draft_id)["text"]
        with self._lock:
            self._edits[name] = mark  # an earlier check of this draft is out of date now

        def check():
            closeness = self._closeness([source.text for source in material.sentences])
            try:
                problems = keep_wordings(problems_of(change, text, known, material, closeness), earlier, text)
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

    def help(self, project_id, project, draft, material, model, what, planned, key, limit, claim=None, unasked=False):
        """Look for other wordings of the sentences that are too close, or for questions about a finished draft, in the background. what: wordings or questions. claim: only the tones that are missing for this sentence. unasked: see fill."""
        self.give_way()
        with self._lock:
            if self._state.get("active"):
                raise Busy
            self._stop.clear()
            self._state = {"project": project_id, "active": True, "stopping": False, "words": {}, "checking": set(), "helping": {draft["id"]: what}, "failed": {}, "unasked": unasked, "since": time.monotonic()}
            self._thread = threading.Thread(target=self._help, args=(project, draft, material, model, what, planned, key, limit, claim, (project_id, draft["id"]) if unasked else None), daemon=True)
            self._thread.start()

    def _help(self, project, draft, material, model, what, planned, key, limit, claim=None, unasked=None):
        here, spent, adding, saving, writer, problem = bool(model.get("local")), [], threading.Lock(), threading.Lock(), None, ""

        def ask(content, words, thinking=HELP_THINKING):
            nonlocal problem
            if self._stop.is_set() or not here and sum(spent) >= limit:
                return None
            if here:
                content = local.body(content, words, thinking=False)
            else:
                content = body(model, content, words, sum(len(part["content"]) for part in content) // 3, uuid.uuid4().hex, thinking)
            try:
                result = (writer.write if here else self._write)(key, content, self._stop, lambda: None, lambda _: None, openrouter.ask)
            except DraftError as error:
                problem = str(error)
                return None
            if not here:
                with adding:
                    spent.append(planned if result["cost"] is None else result["cost"])
                project.add_cost(draft["id"], spent[-1])
            return result["text"] if result["finish"] == "stop" else None

        def same(pairs):
            if here:
                return _same_here(pairs, writer.write, local.is_small(model["id"]), self._stop)
            answer = ask(same_messages(pairs), SAME_WORDS * len(pairs))
            return [None] * len(pairs) if answer is None else read_same(answer, len(pairs))

        closeness = self._closeness([source.text for source in material.sentences]) if what == "wordings" else None
        try:
            if closeness:
                threading.Thread(target=closeness.compare, args=([draft["text"][:200]],), daemon=True).start()  # it needs some seconds to start, like the model
            if here:
                writer = self._local_writer(model["id"], local.CHECK_TOKENS, *((len(TONES), self._stop, SLOTS) if what == "wordings" else (1, self._stop))).__enter__()
            if what == "questions":
                found = questions_of(draft["text"], draft["prompt"], material, ask)
                if found:
                    project.save_draft(draft["id"], questions=found)
            else:
                found = {}

                def save(new, reasons=None):
                    with saving:
                        with self._lock:
                            versions = list(self._state["helping"])
                        for version in versions if new else []:
                            if now := project.draft(version):  # the user may have edited it meanwhile
                                project.save_draft(version, problems=with_wordings(now["problems"], new, reasons))
                        found.update(new)

                def preview(sentence, tone, new):
                    with self._lock:
                        self._previews[sentence, tone] = new

                def look(wanted):
                    if not self._stop.is_set():
                        sentence, tones = wanted
                        reasons = {}
                        new = suggest(draft["text"], draft["problems"], material, closeness, ask, same, here, sentence, reasons, tones, save, preview)
                        save(new, {} if self._stop.is_set() else reasons)  # after a stop, it was not really looked for all tones

                if unasked:
                    wishes = [(sentence, (tone,)) for sentence, tone in incomplete(draft["text"], draft["problems"])]
                elif here:
                    wishes = [(one["text"], (tone,)) for one in wanted_of(draft["text"], draft["problems"], claim) for tone in TONES]
                else:
                    wishes = [(claim, tuple(TONES))]
                with ThreadPoolExecutor(len(TONES) * SLOTS) as threads:  # each tone goes its own way, so that none waits for another
                    list(threads.map(look, wishes))
            if not found and not self._stop.is_set():
                problem = problem or "The model gave no usable answer. Try again."
            project.touch()
        except DraftError as error:  # the local model did not start
            problem = "" if self._stop.is_set() else str(error)
        except Exception as error:
            traceback.print_exc()
            problem = f"{type(error).__name__}: {error}"
        finally:
            if writer:
                writer.close()
            if closeness:
                closeness.close()
            with self._lock:
                self._previews = {}
                if unasked and (self._state["stopping"] or not self._stop.is_set()):  # not if it only gave way
                    self._declined.add(unasked)
                self._state.update(active=False, stopping=False, helping={}, failed={draft["id"]: problem} if problem else {})

    def fewer(self, draft, material, choice, marks, checker=""):
        """The text of a finished draft with only the strongest citations behind each claim, and its problems. No words change.
        checker: the model on this computer that says whether another paper can take the place of one that is cited too often. Without it, only works that already stand beside it can."""
        closeness = self._closeness([source.text for source in material.sentences[:1]])  # only claims are compared, with what the papers say about the cited works
        try:
            thin = lambda more=None: fewer(draft["text"], draft["problems"], material.about, closeness.likeness, choice, marks, more)
            if not checker:
                return thin()
            stop = threading.Event()

            def moved(writer):
                def ask(content, form, words):
                    result = writer.write("", local.body(content, words, form), stop, lambda: None, lambda _: None, openrouter.ask)
                    return result["text"] if result["finish"] == "stop" else None

                return lambda text, doubt, sure: spread(text, material.about, closeness.likeness, ask, doubt, sure)

            try:
                with self._local_writer(checker, local.CHECK_TOKENS, SLOTS, stop) as writer:
                    return thin(moved(writer))
            except DraftError:  # there is no room for the model now
                return thin()
        finally:
            closeness.close()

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
        ideas = sum(part["cost"] for part in expected["parts"] if part["name"] in ("ideas", "wordings", "questions"))
        asks, density = bool(options.get("questions")), options.get("citations", AUTOMATIC)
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
            """Four functions that improve the text and add their cost to that of the draft: one has sentences rewritten, one asks about citations, one whether new sentences say the same as the old ones, and one asks for other wordings and questions.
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
                if here:
                    return _same_here(pairs, check_write, local.is_small(model.get("checker") or model["id"]), self._stop)
                nothing = [None] * len(pairs)
                if self._stop.is_set() or sum(spent) + again / 2 > limit:
                    return nothing
                try:
                    result = write(key, body(model, same_messages(pairs), SAME_WORDS * len(pairs), REWRITE_READS, uuid.uuid4().hex, REWRITE_THINKING), self._stop, lambda: None, lambda _: None, openrouter.ask)
                except DraftError:
                    return nothing
                add(result, again / 2)
                return read_same(result["text"], len(pairs)) if result["finish"] == "stop" else nothing

            def idea(content, words):
                if self._stop.is_set() or not here and sum(spent) + ideas / 2 > limit:
                    return None
                try:
                    asked = local.body(content, words, thinking=False) if here else body(model, content, words, sum(len(part["content"]) for part in content) // 3, uuid.uuid4().hex, HELP_THINKING)
                    result = check_write(key, asked, self._stop, lambda: None, lambda _: None, openrouter.ask)
                except DraftError:
                    return None
                if not here:
                    add(result, ideas / 2)
                return result["text"] if result["finish"] == "stop" else None

            return rewrite, check, same, idea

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
                return {"text": change_in_parts(change, material, ask, closeness.alike) if change else write_parts(material, options["prompt"], options["words"], ask, closeness.alike, show, density), "finish": "stop", "cost": 0.0}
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
                    raise DraftError("Stopped before it began. It has cost nothing.")
                if sum(spent) + expected["cost"] > limit:
                    raise DraftError("Not written, because the drafts before it have used up your spending limit.")
                if model.get("parts") or change and model.get("local"):
                    self._finish(project, material, draft_id, in_parts(on_text), known, closeness, options["words"], here, *helpers(draft_id, 0.0), change, free=True, asks=options["prompt"] if asks else None, density=density)
                    return
                content = request(change.messages(material) if change else messages(material, options["prompt"], options["words"], number, len(ids), cache=len(ids) > 1 and model["id"].startswith(NEEDS_MARK), citations=density), options["words"], sent, session)
                result = write(key, content, self._stop, reading.set, on_text, openrouter.ask)
                spent.append(expected["cost"] if result["cost"] is None else result["cost"])
                if change:
                    project.save_draft(draft_id, cost=result["cost"])
                    result = _applied(change, result)
                self._finish(project, material, draft_id, result, known, closeness, options["words"], here, *helpers(draft_id, result["cost"]), change, free=bool(model.get("local")), asks=options["prompt"] if asks else None, density=density)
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

    def _finish(self, project, material, draft_id, result, known, closeness, words, here, rewrite, check, same, idea, change=None, free=False, asks=None, density=AUTOMATIC):
        """asks: the request, if the model is also to ask questions about the draft; otherwise None. density: how many citations stay behind each claim. In a change they all stay, because the user may have asked for more."""
        project.save_draft(draft_id, text=result["text"], cost=result["cost"])  # it is paid, so keep it whatever happens next
        text, problems = clean(result["text"], known)
        if text:
            with self._lock:
                self._state["checking"].add(draft_id)
            whole, notes = result["finish"] == "stop", {}
            skip = frozenset(sentences_of(change.text)) if change else frozenset()
            if whole:
                def choose(text, doubt):
                    return only_strongest(text, material.about, closeness.likeness, density, doubt)

                most, corrected = (None, None) if here else checks(words)
                text, notes = make_supported(text, material.about, check, local.CHECK_BATCH if here else CHECK_BATCH, most, corrected, skip, None if change else choose,
                                             (lambda text: spread(text, material.about, closeness.likeness, check)) if here and not change and density != ALL else None)
            text, more = make_original(text, material, closeness, None if free else words, rewrite if whole else lambda _: None, notes, skip, same)
            problems += ([notes[None]] if None in notes else []) + more
            if change:
                try:
                    text, problems = without_copied(change, text, problems)
                except UnusableChange as error:
                    project.save_draft(draft_id, text="")
                    raise DraftError(str(error)) from None
                problems = problems_after(change, text, problems)
            if whole and text and not here and without_wordings(text, problems):  # a model on this computer looks for them after the draft is finished, see fill
                reasons = {}
                problems = with_wordings(problems, suggest(text, problems, material, closeness, idea, same, here, reasons=reasons), reasons)
            if whole and text and asks is not None and (found := questions_of(text, asks, material, idea)):
                project.save_draft(draft_id, questions=found)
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
