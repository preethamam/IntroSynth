"""The web pages and the data behind them.

The server listens only on this computer. Other web pages in the user's browser could still send it requests,
so every request needs the secret key from the address that the app opens, kept in a cookie.
"""
import json
import secrets
import threading
import time
from pathlib import Path
from typing import Literal

import psutil
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..combine import behind, combine, pdf_path, subjects
from ..drafting.local import Downloads
from ..drafting.runs import DraftRuns
from ..drafting.strongest import AUTOMATIC, CHOICES
from ..engine import find_papers
from ..readers.setup import ReaderSetup
from ..references.bibliography import Entry
from ..references.citations import link
from ..settings import Settings, all_gpus, busy_gpus
from ..updates import UpdateError, Updates
from . import dialog
from .drafts import draft_routes
from .jobs import Busy, Jobs

STATIC = Path(__file__).parent / "static"
COOKIE = "introsynth"
HOSTS = ("127.0.0.1", "localhost")


class NewProject(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    folder: str


class Part(BaseModel):
    project: str = Field(max_length=200)
    draft: int | None = None  # only the papers behind this draft; None: all that are ready


class Combination(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"\S")
    parts: list[Part] = Field(min_length=2, max_length=10)


class Folder(BaseModel):
    path: str = Field(max_length=2000)


class ProjectChange(BaseModel):
    name: str | None = Field(None, max_length=100, pattern=r"\S")
    place: Literal["", "archive", "trash"] | None = None


class Theme(BaseModel):
    theme: Literal["", "light", "dark"]


class Run(BaseModel):
    mode: Literal["auto", "best", "faster"] = "auto"


class PaperChange(BaseModel):
    review: Literal["", "accepted", "excluded"] | None = None
    text: str | None = Field(None, max_length=500_000)
    original: bool = False  # go back to the extracted text


class Choice(BaseModel):
    entries: list[int] | None  # the references that a citation cites; None goes back to what the app found


class Preferences(BaseModel):
    draft_limit: float = Field(5.0, ge=0.1, le=100)
    change_limit: float = Field(2.0, ge=0.1, le=100)
    contact_email: str = Field("", max_length=200, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")
    cpu_percent: int = Field(80, ge=10, le=100)
    gpus: str = Field("", pattern=r"^$|^none$|^\d+(,\d+)*$")
    updates: Literal["ask", "auto", "off"] = "ask"
    citations: Literal[CHOICES] = AUTOMATIC


def open_flags(paper, cited, unclear):
    """The doubts that remain. cited and unclear: how many references are linked, and how many citations could not be."""
    flags = [flag for flag in paper["flags"] if not (flag["code"] == "no_citations" and (cited or unclear))]  # linking recognises more kinds
    if unclear:
        flags.append({"code": "unclear", "message": f"{unclear} {'citation' if unclear == 1 else 'citations'} to check"})
    return flags


def printed(entries):
    return [Entry(entry["label"], entry["text"]) for entry in entries]


def link_again(project, paper_id):
    """After a change by the user."""
    entries = printed(project.entries(paper_id))
    if entries or project.sentences(paper_id):  # otherwise the reference lists have not been read yet
        project.save_references(paper_id, entries, link(project.text(paper_id), entries))


def add_candidates(text, entries, citations):
    """Add to each unclear, settled or chosen citation the references that may fit."""
    fresh = []
    if any(citation["problem"] or citation["chosen"] or citation["note"] for citation in citations):
        fresh = [citation for sentence in link(text, printed(entries)) for citation in sentence.citations]
    if [citation.marker for citation in fresh] != [citation["marker"] for citation in citations]:
        fresh = [None] * len(citations)
    for citation, new in zip(citations, fresh):
        places = dict.fromkeys([*new.entries, *new.candidates]) if new else []
        citation["candidates"] = [entries[i]["id"] for i in places]


def category(paper):
    """The list in which the user finds the paper."""
    if paper["review"] == "excluded":
        return "excluded"
    if paper["review"] == "accepted":
        return "ready"
    if paper["state"] == "failed":
        return "failed"
    return "review" if paper["flags"] else "ready"


def create_app(library, key, jobs=None, models=None, drafts=None, updates=None):
    app = FastAPI(title="IntroSynth", docs_url=None, redoc_url=None, openapi_url=None)
    jobs = jobs or Jobs(library)
    app.state.jobs = jobs
    drafts = app.state.drafts = drafts or DraftRuns()
    downloads = app.state.downloads = Downloads()
    app.state.quit = lambda: None  # set by run.py
    app.state.window = None  # the app's own window, if it has one; set by run.py
    setup = app.state.setup = ReaderSetup()
    updates = app.state.updates = updates or Updates()
    view_file = library.folder.parent / "view.json"
    view_lock = threading.Lock()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.url.hostname not in HOSTS:  # another name could lead here through a changed DNS entry
            return JSONResponse({"detail": "Unknown address"}, 403)
        given = request.query_params.get("key")
        if request.url.path == "/" and given and secrets.compare_digest(given, key):
            answer = RedirectResponse("/", 303)
            answer.set_cookie(COOKIE, key, httponly=True, samesite="strict")
            return answer
        if not secrets.compare_digest(request.cookies.get(COOKIE, ""), key):
            return HTMLResponse("<p>Open the app from its own icon or command.</p>", 403)
        origin = request.headers.get("origin")
        if request.method != "GET" and origin and origin != f"http://{request.headers['host']}":
            return JSONResponse({"detail": "Unknown origin"}, 403)
        answer = await call_next(request)
        answer.headers["Cache-Control"] = "no-store"
        answer.headers["X-Content-Type-Options"] = "nosniff"
        answer.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; frame-ancestors 'self'"
        return answer

    def project_of(project_id):
        project = library.get(project_id)
        if project is None:
            raise HTTPException(404, "This project was not found.")
        return project

    def paper_of(project, paper_id):
        paper = project.paper(paper_id)
        if paper is None:
            raise HTTPException(404, "This paper was not found.")
        return paper

    def summary(project_id):
        project = project_of(project_id)
        papers = [{**paper, "flags": open_flags(paper, paper["cited"], paper["unclear"])} for paper in project.overview()]
        papers = [{**paper, "category": category(paper)} for paper in papers]
        info = project.info()
        counts = {name: sum(paper["category"] == name for paper in papers) for name in ("review", "ready", "failed", "excluded")}
        return {"id": project_id, "name": info.get("name", project_id), "folder": info.get("folder", ""), "subjects": subjects(info), "mode": info.get("mode", "auto"), "unfinished": bool(info.get("unfinished")),
                "place": info.get("place", ""), "changed": int(info["changed"]), "counts": counts, "papers": papers}

    def not_running(project_id):
        drafts.give_way(project_id)
        state = jobs.state()
        if state.get("active") and state["project"] == project_id:
            raise HTTPException(409, "This project is being processed. Wait until it is finished, or stop it.")
        if drafts.active(project_id):
            raise HTTPException(409, "Drafts are being written in this project. Wait until they are finished, or stop them.")

    @app.get("/api/system")
    def system():
        settings = Settings.load()
        gpus = settings.usable_gpus()
        return {
            "gpus": all_gpus(), "usable_gpus": sorted(set(gpus)), "threads": settings.threads(), "docling": settings.has_docling(),
            "paddle": settings.has_paddle(bool(gpus)), "setup": setup.state(),
            "preferences": {"draft_limit": settings.draft_limit, "change_limit": settings.change_limit, "contact_email": settings.contact_email, "cpu_percent": settings.cpu_percent, "gpus": settings.gpus, "updates": settings.updates, "citations": settings.citations},
        }

    @app.get("/api/computer")
    def computer():
        """For the status bar: how busy the computer is, and what the models are doing."""
        memory, state, now = psutil.virtual_memory(), drafts.state(), None
        if state.get("active"):
            helping, words = state.get("helping") or {}, state["words"]
            doing = next(iter(helping.values()), "checking" if words and state["checking"] >= set(words) else "writing")
            now = {"project": state["project"], "stopping": state["stopping"], "doing": doing, "words": sum(words.values()), "seconds": int(time.monotonic() - state["since"])}
        return {"cpu": psutil.cpu_percent(), "threads": psutil.cpu_count() or 1, "memory": memory.total // 2**20, "memory_used": (memory.total - memory.available) // 2**20, "gpus": busy_gpus(), "drafts": now}

    @app.post("/api/reader")
    def install_readers(again: bool = False):
        """Install the readers that are missing, or all of them again. The progress is part of /api/system."""
        if jobs.state().get("active"):
            raise HTTPException(409, "Papers are being processed. Wait until this is finished, or stop it.")
        setup.start(again)
        return setup.state()

    @app.post("/api/reader/stop")
    def stop_reader():
        setup.stop()
        return setup.state()

    @app.get("/api/update")
    def update():
        """Whether there is a new version of the app, and how far its download is."""
        return updates.state()

    @app.post("/api/update/{what}")
    def do_update(what: Literal["look", "load", "restart"]):
        """look: ask for a new version now. load: download it. restart: install it and open the app again."""
        if what == "look" and not updates.look():
            raise HTTPException(502, "The page with the versions could not be reached. Check your internet connection.")
        if what == "load":
            updates.load()
        if what == "restart":
            drafts.give_way()
            if jobs.state().get("active") or drafts.active() or downloads.active() or setup.state()["active"]:
                raise HTTPException(409, "The app is still working. Install the new version when it has finished.")
            try:
                updates.restart()
            except UpdateError as error:
                raise HTTPException(409, str(error)) from None
            app.state.quit()
        return updates.state()

    @app.post("/api/quit")
    def quit_app():
        app.state.quit()
        return {}

    @app.post("/api/show")
    def show():
        """Used by a second start of the app."""
        if app.state.window:
            app.state.window.show()
        return {"shown": app.state.window is not None}

    @app.put("/api/preferences")
    def preferences(change: Preferences):
        Settings.save(**change.model_dump())
        return system()

    @app.get("/api/view")
    def view():
        """What the pages showed last, so that the app opens in the same way."""
        try:
            saved = json.loads(view_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return saved if isinstance(saved, dict) else {}

    @app.put("/api/view")
    def save_view(new: dict):
        with view_lock:
            part = view_file.with_suffix(".tmp")  # so that a crash can't leave half a file
            part.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
            part.replace(view_file)
        return {}

    @app.post("/api/theme")
    def theme(change: Theme):
        """Give the frame of the window the colours of the pages. The pages remember the choice themselves, in the view."""
        if app.state.window:
            app.state.window.set_theme(change.theme)
        return {}

    @app.get("/api/job")
    def job():
        return jobs.state()

    @app.post("/api/job/stop")
    def stop():
        jobs.stop()
        return jobs.state()

    @app.get("/api/places")
    def places():
        return dialog.places()

    @app.post("/api/folders")
    def folders(wanted: Folder):
        """What the folder chooser shows."""
        path = Path(wanted.path.strip().strip('"'))
        if not path.is_absolute():
            raise HTTPException(400, "This folder was not found.")
        try:
            return dialog.look_into(path)
        except (OSError, ValueError):
            raise HTTPException(400, "This folder was not found, or it can't be opened.") from None

    @app.get("/api/projects")
    def projects():
        return [{key: value for key, value in summary(project_id).items() if key != "papers"} for project_id in library.ids()]

    @app.post("/api/projects")
    def new_project(new: NewProject):
        folder = Path(new.folder.strip().strip('"'))
        if not folder.is_dir():
            raise HTTPException(400, "This folder was not found.")
        if not find_papers(folder):
            raise HTTPException(400, "There are no PDF files in this folder. Files in subfolders are not used.")
        return {"id": library.create(new.name.strip() or folder.name, folder)}

    @app.post("/api/combine")
    def combine_projects(new: Combination):
        """Make one project from the ready papers of several."""
        if len({part.project for part in new.parts}) < len(new.parts):
            raise HTTPException(400, "Choose each project once.")
        parts = []
        for part in new.parts:
            found, about = project_of(part.project), summary(part.project)
            if jobs.state().get("active") and jobs.state()["project"] == part.project:
                raise HTTPException(409, f"“{about['name']}” is being processed. Wait until it is finished, or stop it.")
            ready = [paper["id"] for paper in about["papers"] if paper["category"] == "ready"]
            if part.draft is not None:
                draft = found.draft(part.draft)
                if draft is None or not draft["text"].strip():
                    raise HTTPException(409, f"The draft of “{about['name']}” was not found. Choose again.")
                ready = behind(found, draft["text"], ready)
            if not ready:
                raise HTTPException(409, f"“{about['name']}” has no ready papers. Read and review them first, or leave this project out.")
            parts.append((found, ready))
        project_id = library.create(new.name.strip(), "")
        try:
            combine(library.get(project_id), parts)
        except Exception:
            library.delete(project_id)  # no half project
            raise
        return {"id": project_id}

    @app.get("/api/projects/{project_id}")
    def project(project_id: str):
        result = summary(project_id)
        if result["subjects"]:  # its papers were read in other projects
            return {**result, "folder_found": True, "waiting": 0}
        folder = Path(result["folder"])
        known = {paper["file"] for paper in result["papers"]}
        return {**result, "folder_found": folder.is_dir(), "waiting": sum(path.name not in known for path in find_papers(folder)) if folder.is_dir() else 0}

    @app.patch("/api/projects/{project_id}")
    def change_project(project_id: str, change: ProjectChange):
        """Rename the project, or move it to the archive, to the trash or back."""
        found = project_of(project_id)
        if change.place is not None:
            if change.place:
                not_running(project_id)
            found.set_info(place=change.place)
        if change.name is not None:
            found.set_info(name=change.name.strip())
            found.touch()
        return project(project_id)

    @app.delete("/api/projects/{project_id}")
    def delete_project(project_id: str):
        if project_of(project_id).info().get("place") != "trash":
            raise HTTPException(409, "Move the project to the trash first.")
        not_running(project_id)
        try:
            library.delete(project_id)
        except OSError:
            raise HTTPException(409, "The project could not be deleted, because another program is using its file. Try again later.") from None
        return {}

    @app.post("/api/projects/{project_id}/open-folder")
    def open_folder(project_id: str):
        folder = Path(project_of(project_id).info().get("folder", ""))
        if not folder.is_absolute() or not folder.is_dir():
            raise HTTPException(400, "The folder with the PDFs was not found. Was it moved or renamed?")
        dialog.open_folder(folder)
        return {}

    @app.post("/api/projects/{project_id}/run")
    def run(project_id: str, options: Run):
        if subjects(project_of(project_id).info()):
            raise HTTPException(409, "This project was combined from others. Its papers are read in those.")
        if not Path(project_of(project_id).info().get("folder", "")).is_dir():
            raise HTTPException(400, "The folder with the PDFs was not found. Was it moved or renamed?")
        settings = Settings.load()
        if setup.state()["active"]:
            raise HTTPException(409, "The reading tools are still being installed. You can start when they are ready.")
        if not settings.has_docling() and not settings.has_paddle(bool(settings.usable_gpus())):
            raise HTTPException(409, "The reading tools are not installed yet. Press Try again on the All projects page.")
        drafts.give_way()  # the readers need the graphics cards
        try:
            jobs.start(project_id, options.mode)
            library.get(project_id).set_info(mode=options.mode)  # another mode reads the papers again, so offer the same one next time
        except Busy:
            raise HTTPException(409, "Another project is being processed. Wait until it is finished, or stop it.") from None
        return jobs.state()

    @app.get("/api/projects/{project_id}/papers/{paper_id}")
    def paper(project_id: str, paper_id: int):
        project = project_of(project_id)
        found = paper_of(project, paper_id)
        sentences = project.sentences(paper_id)
        citations = [citation for sentence in sentences for citation in sentence["citations"]]
        entries = project.entries(paper_id)
        works = {entry["work_id"] for entry in entries if entry["work_id"]}
        found["flags"] = open_flags(found, sum(entry["cited"] for entry in entries), sum(bool(citation["problem"]) for citation in citations))
        add_candidates(project.text(paper_id), entries, citations)
        names = ("id", "file", "title", "state", "review", "flags", "removed", "pages", "pages_read", "reader", "scanned")
        return {
            **{name: found[name] for name in names}, "category": category(found), "edited": found["edited"] is not None,
            "text": found["introduction"] if found["edited"] is None else found["edited"], "sentences": sentences, "works": project.some_works(works),
            "references": [{**{name: entry[name] for name in ("id", "label", "text")}, "work": entry["work_id"], "cited": bool(entry["cited"])} for entry in entries],
        }

    @app.patch("/api/projects/{project_id}/papers/{paper_id}")
    def change_paper(project_id: str, paper_id: int, change: PaperChange):
        project = project_of(project_id)
        found = paper_of(project, paper_id)
        if change.text is not None or change.original:
            text = None if change.original or change.text.strip() == found["introduction"].strip() else change.text.strip()
            project.set_text(paper_id, text)
            link_again(project, paper_id)
        if change.review is not None:
            if change.review == "accepted" and not project.text(paper_id).strip():
                raise HTTPException(400, "This paper has no introduction yet. Use Edit to paste it in.")
            project.set_review(paper_id, change.review)
        project.touch()
        return paper(project_id, paper_id)

    @app.put("/api/projects/{project_id}/papers/{paper_id}/citations/{citation_id}")
    def choose_references(project_id: str, paper_id: int, citation_id: int, choice: Choice):
        project = project_of(project_id)
        paper_of(project, paper_id)
        place = next(((sentence["text"], citation["marker"]) for sentence in project.sentences(paper_id) for citation in sentence["citations"] if citation["id"] == citation_id), None)
        known = {entry["id"] for entry in project.entries(paper_id)}
        if place is None or not known.issuperset(choice.entries or []):
            raise HTTPException(409, "This paper has been updated meanwhile. Open it again and repeat your choice.")
        project.set_choice(paper_id, *place, choice.entries)
        link_again(project, paper_id)
        project.touch()
        return paper(project_id, paper_id)

    @app.get("/api/projects/{project_id}/papers/{paper_id}/pdf")
    def pdf(project_id: str, paper_id: int):
        project = project_of(project_id)
        path = pdf_path(project.info(), paper_of(project, paper_id)["file"])
        if not path.is_file():
            raise HTTPException(404, "The PDF was not found. Was it moved or renamed?")
        return FileResponse(path, media_type="application/pdf", content_disposition_type="inline")

    app.include_router(draft_routes(project_of, summary, drafts, downloads, models, lambda: bool(jobs.state().get("active"))))

    if STATIC.is_dir():
        @app.get("/")
        def pages():
            page = (STATIC / "index.html").read_text(encoding="utf-8")
            extra = 'class="window" ' if app.state.window else ""
            if view().get("theme") in ("light", "dark"):  # from the start, so that the page doesn't flash
                extra += f'style="color-scheme: {view()["theme"]}" '
            return HTMLResponse(page.replace("<html ", f"<html {extra}", 1))

        app.mount("/", StaticFiles(directory=STATIC, html=True))
    else:
        @app.get("/")
        def missing():
            return HTMLResponse("<p>The pages are not built yet. Run <code>python scripts/build_web.py</code>.</p>", 503)
    return app
