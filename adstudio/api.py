"""REST API.

Run:  uvicorn adstudio.api:create_app --factory --reload
"""
from __future__ import annotations

import os
import pathlib

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .billing import COSTS, PLANS, BillingError
from .schemas import AdBrief, AdRequest
from .service import AdStudio

DEMO_KEYS = {"demo-free": ("demo-free-user", "free"), "demo-pro": ("demo-pro-user", "pro")}


def load_keys() -> dict[str, tuple[str, str]]:
    """API keys from ADSTUDIO_KEYS="key:user:plan,key2:user2:plan2", or the two demo keys."""
    raw = os.getenv("ADSTUDIO_KEYS", "")
    keys = {}
    for item in filter(None, (part.strip() for part in raw.split(","))):
        key, user, plan = item.split(":")
        keys[key] = (user, plan)
    return keys or DEMO_KEYS


class IdeaRequest(BaseModel):
    idea: str
    brand: str = "YourBrand"


def create_app(studio: AdStudio | None = None) -> FastAPI:
    studio = studio or AdStudio()
    keys = load_keys()
    app = FastAPI(title="PromptReel API", version="0.1.0",
                  description="Structured briefs in; prompts, ad copy, posters and videos out.")

    def account(x_api_key: str = Header(...)) -> tuple[str, str]:
        if x_api_key not in keys:
            raise HTTPException(401, "Unknown API key")
        return keys[x_api_key]

    def run(fn, *args):
        try:
            return fn(*args)
        except BillingError as err:
            raise HTTPException(err.status, str(err)) from err

    def url(path: str | None) -> str | None:
        return f"/files/{pathlib.Path(path).name}" if path else None

    @app.get("/v1/plans")
    def plans():
        return {"plans": PLANS, "credit_costs": COSTS}

    @app.get("/v1/usage")
    def usage(acct=Depends(account)):
        return studio.billing.usage(*acct)

    @app.post("/v1/prompts")
    def prompts(brief: AdBrief, acct=Depends(account)):
        pack, cached = run(studio.prompts, *acct, brief)
        return {"prompts": pack, "cached": cached}

    @app.post("/v1/ideas")
    def ideas(req: IdeaRequest, acct=Depends(account)):
        return {"briefs": run(studio.ideas, *acct, req.idea, req.brand)}

    @app.post("/v1/ads")
    def ads(req: AdRequest, acct=Depends(account)):
        result = run(studio.create_ad, *acct, req.brief, tuple(req.assets))
        body = result.model_dump(exclude={"image_path", "video_path"})
        body.update(image_url=url(result.image_path), video_url=url(result.video_path))
        return body

    app.mount("/files", StaticFiles(directory=studio.out_dir), name="files")
    return app
