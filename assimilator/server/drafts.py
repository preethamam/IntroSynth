"""The part of the server for drafts."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..drafting import openrouter
from ..drafting.check import plain
from ..drafting.estimate import rank
from ..drafting.material import collect
from ..drafting.openrouter import Models, OpenRouterError
from ..drafting.runs import Busy, DraftRuns
from ..settings import Settings


class Key(BaseModel):
    key: str = Field(max_length=300, pattern=r"^\s*[\x21-\x7e]+\s*$")


class DraftOptions(BaseModel):
    prompt: str = Field(max_length=50_000)
    drafts: int = Field(3, ge=1, le=5)
    words: int = Field(2000, ge=300, le=6000)


class NewDrafts(DraftOptions):
    model: str = Field(max_length=200)
    cost: float = Field(ge=0)  # what the page showed when the user pressed the button


ROUNDING = 1.01


def key_state():
    key = openrouter.saved_key()
    return {"saved": bool(key), "ending": key[-4:]}


def draft_routes(project_of, summary, runs, models=None):
    routes, models = APIRouter(prefix="/api"), models or Models()

    def or_message(work, *args):
        try:
            return work(*args)
        except OpenRouterError as error:
            raise HTTPException(502, str(error)) from None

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

    @routes.post("/projects/{project_id}/estimate")
    def estimate_run(project_id: str, options: DraftOptions):
        project = project_of(project_id)
        offer, limit = or_message(models.all), Settings.load().draft_limit
        found = summary(project_id)
        material = usable(project, found)
        rows = rank(offer, material, options.prompt, options.drafts, options.words, limit)
        return {"models": rows, "papers": material.papers, "works": material.works, "to_review": found["counts"]["review"], "limit": limit}

    @routes.post("/projects/{project_id}/drafts")
    def write_drafts(project_id: str, options: NewDrafts):
        """Costs money. Everything is checked again here, because the prices or the papers may have changed since the page was drawn."""
        project, key, limit = project_of(project_id), openrouter.saved_key(), Settings.load().draft_limit
        if not key:
            raise HTTPException(409, "You need an OpenRouter key. Add it in the settings.")
        material = usable(project, summary(project_id))
        if not material.papers:
            raise HTTPException(409, "No paper is ready yet. Read and review your papers first.")
        model = next((model for model in or_message(models.all) if model["id"] == options.model), None)
        if model is None:
            raise HTTPException(409, "OpenRouter does not offer this model any more. Choose another one.")
        row = rank([model], material, options.prompt, options.drafts, options.words, limit)[0]
        if not row["fits"]:
            raise HTTPException(409, "This is too much text for this model.")
        if row["cost"] > options.cost * ROUNDING:
            raise HTTPException(409, "The price or the papers have changed. Look at the new cost, then press the button again.")
        if row["cost"] > limit:
            raise HTTPException(409, f"This would cost more than your limit of US$ {limit:.2f} per run.")
        try:
            return {"ids": runs.start(project_id, project, material, model, options.model_dump(include={"prompt", "drafts", "words"}), key, limit)}
        except Busy:
            raise HTTPException(409, "Other drafts are being written. Wait until they are finished, or stop them.") from None

    @routes.get("/projects/{project_id}/drafts")
    def list_drafts(project_id: str):
        state = runs.state() if runs.active(project_id) else {}
        rows = [{**{name: draft[name] for name in ("id", "model_name", "created", "state", "error", "cost")}, "problems": len(draft["problems"]), "checking": draft["id"] in state.get("checking", ()),
                 "words": state.get("words", {}).get(draft["id"], 0) if draft["state"] == "writing" else count_words(draft["text"])} for draft in project_of(project_id).drafts()]
        return {"drafts": rows, "active": bool(state), "stopping": state.get("stopping", False), "busy": runs.active()}

    def draft_of(project_id, draft_id):
        draft = project_of(project_id).draft(draft_id)
        if draft is None:
            raise HTTPException(404, "This draft was not found.")
        return draft

    @routes.get("/projects/{project_id}/drafts/{draft_id}")
    def one_draft(project_id: str, draft_id: int):
        return draft_of(project_id, draft_id)

    @routes.delete("/projects/{project_id}/drafts/{draft_id}")
    def delete_draft(project_id: str, draft_id: int):
        if draft_of(project_id, draft_id)["state"] == "writing":
            raise HTTPException(409, "This draft is being written. Stop it first.")
        project_of(project_id).delete_draft(draft_id)
        return {}

    @routes.post("/drafts/stop")
    def stop_drafts():
        runs.stop()
        return {}

    @routes.get("/projects/{project_id}/works/{work_id}")
    def evidence(project_id: str, work_id: int):
        """What the introductions say about a work, to check a citation of it."""
        return project_of(project_id).evidence(work_id)

    return routes


def usable(project, found):
    return collect(project, [paper["id"] for paper in found["papers"] if paper["category"] == "ready"])


def count_words(text):
    return len(plain(text).split())
