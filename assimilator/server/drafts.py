"""The part of the server for drafts."""
from collections import Counter
from pathlib import Path
from time import time
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import export
from ..drafting import edit, ideas, local, openrouter
from ..drafting import style as styles
from ..drafting.check import cited, plain
from ..drafting.compare import compare
from ..drafting.estimate import help_cost, rank
from ..drafting.follow import Change, most_given, span_of
from ..drafting.material import collect
from ..drafting.openrouter import Models, OpenRouterError
from ..drafting.original import places
from ..drafting.review import citations_of
from ..drafting.runs import Busy, DraftRuns
from ..drafting.strongest import AUTOMATIC, CHOICES, notes_on
from ..engine import find_papers
from ..settings import Settings
from . import dialog


class Key(BaseModel):
    key: str = Field(max_length=300, pattern=r"^\s*[\x21-\x7e]+\s*$")


class DraftOptions(BaseModel):
    prompt: str = Field(max_length=50_000)
    drafts: int = Field(3, ge=1, le=5)
    words: int = Field(2000, ge=300, le=6000)
    questions: bool = False  # the model also asks questions about the draft for the user to think about
    citations: Literal[CHOICES] = AUTOMATIC  # works behind one claim
    style: str = Field("", max_length=styles.LONGEST)  # how the user writes, if the drafts should follow it

    @property
    def asked(self):
        return styles.with_style(self.prompt, self.style)


class EstimateOptions(DraftOptions):
    where: Literal["online", "local"] = "online"


class Style(BaseModel):
    text: str = Field(max_length=styles.LONGEST)


class ModelFolder(BaseModel):
    folder: str = Field(max_length=1000)  # empty: the app's own folder


class NewDrafts(DraftOptions):
    model: str = Field(max_length=200)
    cost: float = Field(ge=0)  # what the page showed when the user pressed the button


class ChangeOptions(BaseModel):
    request: str = Field(max_length=5000)
    first: int | None = Field(None, ge=0)  # the selected sentences; None: the whole draft
    last: int | None = Field(None, ge=0)


class NewChange(ChangeOptions):
    request: str = Field(max_length=5000, pattern=r"\S")
    model: str = Field(max_length=200)
    cost: float = Field(ge=0)


class Help(BaseModel):
    what: Literal["wordings", "questions"]
    claim: str | None = Field(None, max_length=50_000)  # wordings only for this sentence, given without its citations
    model: str = Field(max_length=200)
    cost: float = Field(ge=0)


class Wording(BaseModel):
    claim: str = Field(max_length=50_000)  # the sentence without its citations
    text: str = Field(max_length=50_000)  # the wording, as the draft was given to the page


class Fewer(BaseModel):
    citations: Literal[CHOICES[:-1]] = AUTOMATIC


class Edited(BaseModel):
    text: str = Field(max_length=500_000)  # with the numbers of the works in place of their IDs
    works: list[int] = Field(max_length=10_000)  # the works in the order of their numbers


class Mark(BaseModel):
    work: int
    claim: str = Field(max_length=50_000)  # the sentence, as the draft was given to the page
    fits: bool | None  # None: not checked


class Keep(BaseModel):
    codes: list[str] = Field(min_length=1, max_length=20)
    claim: str = Field(min_length=1, max_length=50_000)
    kept: bool


class Export(BaseModel):
    kind: Literal["word", "latex"]
    folder: str = Field(max_length=1000)
    name: str = Field(max_length=200)
    replace: bool = False  # the user has agreed that files with these names are replaced


ROUNDING = 1.01


def key_state():
    key = openrouter.saved_key()
    return {"saved": bool(key), "ending": key[-4:]}


def draft_routes(project_of, summary, runs, downloads, models=None, reading=lambda: False):
    routes, models, exported = APIRouter(prefix="/api"), models or Models(), []

    def or_message(work, *args):
        try:
            return work(*args)
        except OpenRouterError as error:
            raise HTTPException(502, str(error)) from None

    def online(settings):
        """The online models. checker: the local model that checks their citations for nothing, if there is one."""
        found = local.checker(settings)
        return [{**model, "checker": found} for model in or_message(models.all)]

    @routes.get("/openrouter/key")
    def key():
        """Whether there is a key. The key itself never goes back to the pages."""
        return key_state()

    @routes.put("/openrouter/key")
    def save_key(new: Key):
        or_message(openrouter.save_key, new.key.strip())
        return key_state()

    @routes.delete("/openrouter/key")
    def forget_key():
        openrouter.forget_key()
        return key_state()

    @routes.get("/style")
    def style():
        """How the user writes, for all projects."""
        return styles.saved()

    @routes.post("/style")
    def learn_style(where: ModelFolder):
        """Learn it from the user's own papers, on this computer."""
        folder = Path(where.folder.strip().strip('"'))
        if not folder.is_absolute() or not folder.is_dir():
            raise HTTPException(400, "This folder was not found.")
        papers = find_papers(folder)
        if not papers:
            raise HTTPException(400, "There are no PDF files in this folder. Files in subfolders are not used.")
        try:
            styles.save(styles.learn(papers))
        except styles.NoStyle as error:
            raise HTTPException(400, str(error)) from None
        return styles.saved()

    @routes.put("/style")
    def edit_style(new: Style):
        styles.save({**styles.saved(), "text": new.text})
        return styles.saved()

    @routes.delete("/style")
    def forget_style():
        styles.forget()
        return styles.saved()

    @routes.post("/projects/{project_id}/estimate")
    def estimate_run(project_id: str, options: EstimateOptions):
        project, settings = project_of(project_id), Settings.load()
        offer, limit = local.offer(settings) if options.where == "local" else online(settings), settings.draft_limit
        found = summary(project_id)
        material = usable(project, found)
        rows = rank(offer, material, options.asked, options.drafts, options.words, limit, questions=options.questions)
        return {"models": rows, "papers": material.papers, "works": material.works, "to_review": found["counts"]["review"], "limit": limit}

    def chosen(name, material, settings):
        """The model that the user has chosen, and the key for it. Refuses what can't work."""
        here = name.startswith(local.PREFIX)
        key = "" if here else openrouter.saved_key()
        if not here and not key:
            raise HTTPException(409, "You need an OpenRouter key. Add it in the settings.")
        if not material.papers:
            raise HTTPException(409, "No paper is ready yet. Read and review your papers first.")
        model = next((model for model in (local.offer(settings) if here else online(settings)) if model["id"] == name), None)
        if model is None:
            raise HTTPException(409, "This model is not offered any more. Choose another one.")
        if here and not (settings.has_paddle(True) and local.downloaded(local.find(name), settings)):
            raise HTTPException(409, "The model is not on this computer yet. Download it first.")
        return model, key

    def check_cost(row, options, limit, too_much):
        if not row["fits"]:
            raise HTTPException(409, "This is too much text for the graphics memory of this computer." if options.model.startswith(local.PREFIX) else "This is too much text for this model.")
        if row["cost"] > options.cost * ROUNDING:
            raise HTTPException(409, "The price or the papers have changed. Look at the new cost, then press the button again.")
        if row["cost"] > limit:
            raise HTTPException(409, too_much)

    @routes.post("/projects/{project_id}/drafts")
    def write_drafts(project_id: str, options: NewDrafts):
        """Costs money. Everything is checked again here, because the prices or the papers may have changed since the page was drawn."""
        project, settings = project_of(project_id), Settings.load()
        limit, material = settings.draft_limit, usable(project, summary(project_id))
        model, key = chosen(options.model, material, settings)
        check_cost(rank([model], material, options.asked, options.drafts, options.words, limit, questions=options.questions)[0], options, limit, f"This would cost more than your limit of US$ {limit:.2f} per run.")
        try:
            return {"ids": runs.start(project_id, project, material, model, {**options.model_dump(include={"drafts", "words", "questions", "citations"}), "prompt": options.asked}, key, limit)}
        except Busy:
            raise HTTPException(409, "Other drafts are being written. Wait until they are finished, or stop them.") from None

    @routes.get("/projects/{project_id}/drafts")
    def list_drafts(project_id: str):
        last = runs.state()
        failed = last.get("failed", {}) if last.get("project") == project_id else {}
        state, comparing = last if runs.active(project_id) else {}, runs.comparing(project_id)
        rows = [{**{name: draft[name] for name in ("id", "family", "version", "parent", "change", "model_name", "created", "state", "error", "cost", "edited")}, "problems": sum(problem["code"] != "chosen" for problem in draft["problems"]) + (len(notes_on(draft["text"])) if draft["state"] != "writing" else 0), "helping": state.get("helping", {}).get(draft["id"], ""), "help_failed": failed.get(draft["id"], ""), "checking": draft["id"] in state.get("checking", ()) or draft["id"] in comparing,
                 "words": state.get("words", {}).get(draft["id"], 0) if draft["state"] == "writing" else count_words(draft["text"])} for draft in project_of(project_id).drafts()]
        return {"drafts": rows, "active": bool(state) and not runs.unasked(), "stopping": state.get("stopping", False), "busy": runs.active() and not runs.unasked()}

    def draft_of(project_id, draft_id):
        draft = project_of(project_id).draft(draft_id)
        if draft is None:
            raise HTTPException(404, "This draft was not found.")
        return draft

    @routes.get("/projects/{project_id}/drafts/{draft_id}")
    def one_draft(project_id: str, draft_id: int):
        draft = draft_of(project_id, draft_id)
        text, works = edit.to_box(draft["text"])
        shown = {"box": {"text": text, "works": works}, "sentences": [], "citations": []}
        if draft["state"] != "writing":
            marks, kept, checking = project_of(project_id).marks(draft["family"]), project_of(project_id).kept(draft["family"]), runs.previews(project_id, draft_id)
            shown["problems"] = [{**problem, "kept": (problem["code"], problem["text"]) in kept, "checking": checking.get(problem["text"], {}), "level": ideas.level(problem["code"], problem.get("score")), "sentence": (ideas.sentence_of(draft["text"], problem["text"]) or [None])[0],
                                  **({"wordings": [{**one, "level": ideas.level(one["code"], one["score"]) or 0} for one in problem["wordings"]]} if "wordings" in problem else {})} for problem in [*draft["problems"], *notes_on(draft["text"])]]
            shown["sentences"] = [[_in_browser(draft["text"], place) for place in span] for span in places(draft["text"])]
            shown["citations"] = [{**one, "at": _in_browser(draft["text"], one["at"]), "fits": marks.get((one["work"], one["claim"]))} for one in citations_of(draft["text"])]
        return {**draft, **shown}

    @routes.put("/projects/{project_id}/drafts/{draft_id}/mark")
    def mark_citation(project_id: str, draft_id: int, new: Mark):
        """The user has compared a citation with its source."""
        project, draft = project_of(project_id), finished(draft_of(project_id, draft_id))
        if not any((one["work"], one["claim"]) == (new.work, new.claim) for one in citations_of(draft["text"])):
            raise HTTPException(409, "This citation is not in the text any more. Open the draft again.")
        project.mark(draft["family"], new.work, new.claim, new.fits)
        project.touch()
        return {}

    @routes.put("/projects/{project_id}/drafts/{draft_id}/keep")
    def keep_as_it_is(project_id: str, draft_id: int, new: Keep):
        """The user has looked at what the app found about a sentence and keeps the sentence, or takes that back. Copied words can't be kept."""
        project, draft = project_of(project_id), finished(draft_of(project_id, draft_id))
        if "copied" in new.codes:
            raise HTTPException(409, "Copied words must be written anew.")
        if new.kept and not {(code, new.claim) for code in new.codes} <= {(one["code"], one["text"]) for one in [*draft["problems"], *notes_on(draft["text"])]}:
            raise HTTPException(409, "This sentence has changed. Open the draft again.")
        project.keep(draft["family"], new.codes, new.claim, new.kept)
        project.touch()
        return {}

    @routes.get("/projects/{project_id}/drafts/{draft_id}/compare/{other_id}")
    def compare_drafts(project_id: str, draft_id: int, other_id: int):
        """What is different in this draft from another one."""
        return compare(draft_of(project_id, other_id)["text"], draft_of(project_id, draft_id)["text"])

    def change_of(project_id, draft_id, options):
        """The draft, the change that the user wants, and what the changes of this draft may still cost."""
        project, draft = project_of(project_id), finished(draft_of(project_id, draft_id))
        span = None
        if options.first is not None and options.last is not None:
            span = span_of(draft["text"], options.first, options.last)
            if span is None:
                raise HTTPException(409, "The selected text was not found. Select it again.")
        earlier, versions, at = [], {one["id"]: one for one in project.drafts()}, draft
        while at:
            if at["change"]:  # empty in the first version, and in one that the user edited by hand
                earlier.insert(0, at["change"])
            at = versions.get(at["parent"])
        change = Change(draft["text"], options.request, span, draft["prompt"], earlier, draft["problems"])
        return project, draft, change, max(0.0, Settings.load().change_limit - project.spent_on_changes(draft["family"]))

    def rank_change(models, material, change, limit):
        """models: all online, or all on this computer, where a change needs only some of the papers."""
        given = most_given(material) if models and models[0].get("local") else material
        return rank(models, given, change.asked, 1, change.words, limit, change.text)

    @routes.post("/projects/{project_id}/drafts/{draft_id}/estimate")
    def estimate_change(project_id: str, draft_id: int, options: ChangeOptions):
        """The models that can make this change, with its cost: those on this computer, the one that wrote the draft and the first choices."""
        settings = Settings.load()
        project, draft, change, left = change_of(project_id, draft_id, options)
        material = usable(project, summary(project_id))
        here = [model for model in local.offer(settings) if settings.has_paddle(True) and local.downloaded(local.find(model["id"]), settings)]
        rows, note = rank_change(here, material, change, left), ""
        if openrouter.saved_key():
            try:
                found = rank_change(online(settings), material, change, left)
                rows += sorted((row for row in found if row["fits"] and (row["first"] or row["id"] == draft["model"])), key=lambda row: -row["quality"])
            except HTTPException as error:
                note = error.detail
        rows.sort(key=lambda row: row["id"] != draft["model"])  # the same model first
        return {"models": [{"id": row["id"], "name": row["name"], "cost": row["cost"], "fits": row["fits"], "local": row["id"].startswith(local.PREFIX)} for row in rows],
                "papers": material.papers, "left": left, "limit": settings.change_limit, "note": note}

    @routes.post("/projects/{project_id}/drafts/{draft_id}/change")
    def change_draft(project_id: str, draft_id: int, options: NewChange):
        """Makes a new version of the draft. Costs money with an online model, so everything is checked again here."""
        settings = Settings.load()
        project, draft, change, left = change_of(project_id, draft_id, options)
        material = usable(project, summary(project_id))
        model, key = chosen(options.model, material, settings)
        row = rank_change([model], material, change, left)[0]
        check_cost(row, options, left, f"This could cost more than what is left of your limit for the changes of one draft (US$ {left:.2f} of US$ {settings.change_limit:.2f}).")
        try:
            return {"id": runs.change(project_id, project, material, model, draft, change, row["cost"], key, left)}
        except Busy:
            raise HTTPException(409, "Other drafts are being written. Wait until they are finished, or stop them.") from None

    def finished(draft):
        if draft["state"] == "writing" or not draft["text"].strip():
            raise HTTPException(409, "This version has no finished text. Open another version.")
        return draft

    @routes.put("/projects/{project_id}/drafts/{draft_id}/text")
    def edit_draft(project_id: str, draft_id: int, new: Edited):
        """Saves the text as the user has edited it: as a new version, or in the open one if the user made it too and nothing was made from it."""
        project, draft = project_of(project_id), finished(draft_of(project_id, draft_id))
        material, versions = usable(project, summary(project_id)), project.drafts()
        known = set(material.about) | set(cited(draft["text"]))
        try:
            text = edit.from_box(new.text, new.works, known)
        except edit.Unusable as error:
            raise HTTPException(400, str(error)) from None
        if text == draft["text"]:
            return {"id": draft_id}
        here = in_place(draft, versions)
        before = next((one for one in versions if here and one["id"] == draft["parent"]), draft)  # so that all sentences by the user are compared again
        change = Change(before["text"], "", problems=before["problems"])
        works = {**project.some_works(cited(text)), **{int(work): shown for work, shown in draft["works"].items() if int(work) in cited(text)}}
        problems = ideas.keep_wordings(edit.problems_of(change, text, known, material, edit.OnlyEqualWords()), draft["problems"], text)
        if not here:
            draft_id = project.add_change(draft, 0.0, change="", part="", model=draft["model"], model_name=draft["model_name"])
        project.save_draft(draft_id, text=text, works=works, problems=[*problems, edit.UNFINISHED], state="done", cost=0.0, edited=int(time()))
        runs.edited(project_id, project, draft_id, change, known, material, draft["problems"])
        project.touch()
        return {"id": draft_id}

    def in_place(draft, versions):
        """Whether an edit goes into this version: the user made it too, and nothing was made from it."""
        return draft["edited"] and not any(one["parent"] == draft["id"] for one in versions)

    @routes.put("/projects/{project_id}/drafts/{draft_id}/wording")
    def choose_wording(project_id: str, draft_id: int, new: Wording):
        """Puts another wording in place of a sentence, and saves it like an edit by hand."""
        project, draft = project_of(project_id), finished(draft_of(project_id, draft_id))
        if draft_id in runs.comparing(project_id):
            raise HTTPException(409, "The app is still comparing your last changes with your papers. Try again in a moment.")
        found = ideas.choose(draft["text"], draft["problems"], new.claim, new.text)
        if found is None:
            raise HTTPException(409, "This sentence has changed. Open the draft again.")
        if not in_place(draft, project.drafts()):
            draft_id = project.add_change(draft, 0.0, change="", part="", model=draft["model"], model_name=draft["model_name"])
        project.save_draft(draft_id, text=found[0], works=draft["works"], problems=found[1], state="done", cost=0.0 if draft_id != draft["id"] else draft["cost"], edited=int(time()))
        project.touch()
        return {"id": draft_id}

    @routes.post("/projects/{project_id}/drafts/{draft_id}/fewer")
    def fewer_citations(project_id: str, draft_id: int, new: Fewer):
        """Keeps only the strongest citations, in a new version, and finds other sources for a work that is cited too often. It is free, and no words change. removed: 0 if there is no new version, because nothing can be better."""
        project = project_of(project_id)
        finished(draft_of(project_id, draft_id))
        runs.give_way(project_id)  # wordings that it finds now would bring the old citations back
        if runs.active(project_id) or draft_id in runs.comparing(project_id):
            raise HTTPException(409, "The app is still working on your drafts. Try again when it is finished.")
        draft = draft_of(project_id, draft_id)
        text, problems = runs.fewer(draft, usable(project, summary(project_id)), new.citations, project.marks(draft["family"]), local.checker(Settings.load()))
        removed = (Counter(one["work"] for one in citations_of(draft["text"])) - Counter(one["work"] for one in citations_of(text))).total()
        if removed:
            wish = "Keep only the strongest citations" if new.citations == AUTOMATIC else f"Keep at most {new.citations} {'citation' if new.citations == '1' else 'citations'} behind each claim"
            draft_id = project.add_change(draft, 0.0, change=wish, part="", model=draft["model"], model_name=draft["model_name"])
            project.save_draft(draft_id, text=text, works={**project.some_works(cited(text)), **{int(work): shown for work, shown in draft["works"].items() if int(work) in cited(text)}}, problems=problems, state="done", cost=0.0)
            project.touch()
        return {"id": draft_id, "removed": removed}

    def here_for(draft, settings):
        """The models on this computer that can help with a draft, the one that wrote it first."""
        here = [model for model in local.offer(settings) if settings.has_paddle(True) and local.downloaded(local.find(model["id"]), settings) and model["context"] >= local.CHECK_TOKENS]
        return sorted(here, key=lambda model: model["id"] != draft["model"])

    def helpers_for(draft, what, settings):
        """[(model, cost)] that can help with a finished draft: one on this computer, and the online model that wrote it."""
        size, found = len(draft["text"].split()), []
        found += [(model, 0.0) for model in here_for(draft, settings)[:1]]
        if not draft["model"].startswith(local.PREFIX) and openrouter.saved_key():
            found += [(model, help_cost(model, size, what)) for model in online(settings) if model["id"] == draft["model"]]
        return found

    @routes.get("/projects/{project_id}/drafts/{draft_id}/helpers")
    def list_helpers(project_id: str, draft_id: int, what: Literal["wordings", "questions"]):
        """Who can find other wordings or questions, with the cost."""
        settings, draft = Settings.load(), finished(draft_of(project_id, draft_id))
        try:
            found, note = helpers_for(draft, what, settings), ""
        except HTTPException as error:
            found, note = [], error.detail
        return {"models": [{"id": model["id"], "name": model["name"], "cost": cost, "local": bool(model.get("local"))} for model, cost in found], "note": note}

    @routes.post("/projects/{project_id}/drafts/{draft_id}/help")
    def help_with(project_id: str, draft_id: int, options: Help):
        """Can cost money, so everything is checked again here."""
        settings, project, draft = Settings.load(), project_of(project_id), finished(draft_of(project_id, draft_id))
        material = usable(project, summary(project_id))
        if draft_id in runs.comparing(project_id):
            raise HTTPException(409, "The app is still comparing your last changes with your papers. Try again in a moment.")
        if options.claim and not ideas.wanted_of(draft["text"], draft["problems"], options.claim):
            raise HTTPException(409, "This sentence has changed. Open the draft again.")
        model, key = chosen(options.model, material, settings)
        cost = 0.0 if model.get("local") else help_cost(model, len(draft["text"].split()), options.what)
        left = max(0.0, settings.change_limit - project.spent_on_changes(draft["family"]))
        if cost > options.cost * ROUNDING:
            raise HTTPException(409, "The price has changed. Look at the new cost, then press the button again.")
        if cost > left:
            raise HTTPException(409, f"This could cost more than what is left of your limit for the changes of one draft (US$ {left:.2f} of US$ {settings.change_limit:.2f}).")
        try:
            runs.help(project_id, project, draft, material, model, options.what, cost, key, left, options.claim)
        except Busy:
            raise HTTPException(409, "The app is already working on a draft. Wait until this is finished, or stop it.") from None
        return {}

    @routes.post("/projects/{project_id}/drafts/{draft_id}/fill")
    def fill(project_id: str, draft_id: int):
        """The page asks for this by itself when a draft is open: missing wordings are looked for if that is free. It never costs money."""
        settings, project, draft = Settings.load(), project_of(project_id), finished(draft_of(project_id, draft_id))
        model = next(iter(here_for(draft, settings)), None)
        if model is None or reading() or draft_id in runs.comparing(project_id):
            return {"started": False}
        try:
            return {"started": runs.fill(project_id, project, draft, usable(project, summary(project_id)), model)}
        except Busy:
            return {"started": False}

    @routes.get("/projects/{project_id}/citable")
    def citable(project_id: str):
        """The works that a draft can cite: the papers that are ready, and what their introductions cite."""
        project = project_of(project_id)
        return list(project.some_works(list(usable(project, summary(project_id)).about)).values())

    @routes.post("/projects/{project_id}/drafts/{draft_id}/export")
    def export_draft(project_id: str, draft_id: int, options: Export):
        """Saves the draft as a Word or LaTeX file. If there are files with these names, it saves nothing and gives the names."""
        draft, folder = finished(draft_of(project_id, draft_id)), Path(options.folder.strip())
        if not folder.is_absolute() or not folder.is_dir():
            raise HTTPException(400, "This folder was not found. Choose another one.")
        names = export.files_of(options.name, options.kind)
        there = [name for name in names if (folder / name).exists()]
        if there and not options.replace:
            return {"there": there, "files": [], "notes": []}
        files, notes = export.make(draft, options.kind, options.name)
        try:
            export.save(files, folder)
        except export.ExportError as error:
            raise HTTPException(409, str(error)) from None
        exported[:] = [folder / names[0]]
        return {"there": [], "files": names, "notes": notes}

    @routes.post("/exported/{what}")
    def open_exported(what: Literal["file", "folder"]):
        """Opens the file that was saved last, or its folder."""
        if not exported or not exported[0].is_file():
            raise HTTPException(404, "The file is not there any more. Export the draft again.")
        try:
            dialog.open_folder(exported[0] if what == "file" else exported[0].parent)
        except OSError:
            raise HTTPException(409, "This computer has no program to open the file. Open the folder instead.") from None
        return {}

    @routes.delete("/projects/{project_id}/drafts/{draft_id}")
    def delete_draft(project_id: str, draft_id: int, versions: bool = False):
        """versions: delete also all other versions of the draft."""
        project, draft = project_of(project_id), draft_of(project_id, draft_id)
        gone = [one for one in project.drafts() if one["family"] == draft["family"]] if versions else [draft]
        if any(one["state"] == "writing" for one in gone):
            raise HTTPException(409, "This draft is being written. Stop it first.")
        for one in gone:
            project.delete_draft(one["id"])
        return {}

    @routes.post("/drafts/stop")
    def stop_drafts():
        runs.stop()
        return {}

    @routes.get("/local-models")
    def local_models():
        """The models for this computer, and how a download is going."""
        return downloads.state()

    def model_of(name):
        model = local.find(name)
        if model is None:
            raise HTTPException(404, "This model was not found.")
        return model

    @routes.post("/local-models/{name}/download")
    def download_model(name: str):
        downloads.start(model_of(name))
        return downloads.state()

    @routes.post("/local-models/stop")
    def stop_download():
        downloads.stop()
        return downloads.state()

    @routes.delete("/local-models/{name}")
    def delete_model(name: str):
        model = model_of(name)
        if downloads.active() or runs.active():
            raise HTTPException(409, "The model is being used or downloaded. Wait until this is finished, or stop it.")
        try:
            downloads.delete(model)
        except OSError:
            raise HTTPException(409, "The model could not be deleted, because another program is using its file. Try again later.") from None
        return downloads.state()

    @routes.put("/local-models/folder")
    def model_folder(new: ModelFolder):
        """Another place for the models, for example on a drive with more space. A model that is already there is used."""
        if downloads.active() or runs.active():
            raise HTTPException(409, "The model is being used or downloaded. Wait until this is finished, or stop it.")
        if new.folder and not (Path(new.folder).is_absolute() and Path(new.folder).is_dir()):
            raise HTTPException(400, "This folder was not found.")
        Settings.save(local_folder=new.folder)
        return downloads.state()

    @routes.get("/projects/{project_id}/works/{work_id}")
    def evidence(project_id: str, work_id: int):
        """What the introductions say about a work, to check a citation of it."""
        return project_of(project_id).evidence(work_id)

    return routes


def _in_browser(text, place):
    """The same place for JavaScript, which counts some rare letters as two."""
    return len(text[:place].encode("utf-16-le")) // 2


def usable(project, found):
    return collect(project, [paper["id"] for paper in found["papers"] if paper["category"] == "ready"])


def count_words(text):
    return len(plain(text).split())
