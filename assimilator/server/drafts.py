"""The part of the server for drafts. Nothing here costs money yet."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..drafting import openrouter
from ..drafting.estimate import rank
from ..drafting.material import collect
from ..drafting.openrouter import Models, OpenRouterError
from ..settings import Settings


class Key(BaseModel):
    key: str = Field(max_length=300, pattern=r"^\s*[\x21-\x7e]+\s*$")


class DraftOptions(BaseModel):
    prompt: str = Field(max_length=50_000)
    drafts: int = Field(3, ge=1, le=5)
    words: int = Field(2000, ge=300, le=6000)


def key_state():
    key = openrouter.saved_key()
    return {"saved": bool(key), "ending": key[-4:]}


def draft_routes(project_of, summary, models=None):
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
        ready = [paper["id"] for paper in found["papers"] if paper["category"] == "ready"]
        material = collect(project, ready)
        rows = rank(offer, material, options.prompt, options.drafts, options.words, limit)
        return {"models": rows, "papers": material.papers, "works": material.works, "to_review": found["counts"]["review"], "limit": limit}

    return routes
