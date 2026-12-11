"""Data models for briefs, prompts, copy and results."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Platform = Literal["instagram_reel", "instagram_feed", "youtube_short", "youtube", "facebook_feed", "linkedin"]

PLATFORM_ASPECT = {
    "instagram_reel": "9:16", "youtube_short": "9:16", "instagram_feed": "1:1",
    "facebook_feed": "1:1", "linkedin": "1:1", "youtube": "16:9",
}
PLATFORM_LABEL = {
    "instagram_reel": "Instagram Reel", "youtube_short": "YouTube Short", "instagram_feed": "Instagram feed post",
    "facebook_feed": "Facebook feed post", "linkedin": "LinkedIn post", "youtube": "YouTube pre-roll",
}


class AdBrief(BaseModel):
    """The structured prompt a user fills in instead of writing a free-form prompt."""

    brand: str = Field(..., min_length=1, max_length=60)
    product: str = Field(..., min_length=1, max_length=80)
    key_message: str = Field(..., min_length=3, max_length=160)
    audience: str = Field("young professionals in Indian cities", max_length=120)
    platform: Platform = "instagram_reel"
    format: Literal["image", "video"] = "video"
    tone: Literal["playful", "premium", "bold", "warm", "minimal"] = "bold"
    visual_style: Literal["photoreal", "cinematic", "3d render", "flat illustration", "anime"] = "cinematic"
    cta: str = Field("Shop now", min_length=1, max_length=30)
    duration_s: int = Field(8, ge=4, le=30)
    language: Literal["English", "Hindi", "Bengali", "Hinglish"] = "English"
    brand_colors: list[str] = Field(default_factory=lambda: ["#FF5A1F", "#1F2937"])

    @field_validator("brand_colors")
    @classmethod
    def _check_colors(cls, colors: list[str]) -> list[str]:
        if not 1 <= len(colors) <= 3:
            raise ValueError("Give one to three brand colours")
        for c in colors:
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", c):
                raise ValueError(f"{c!r} is not a hex colour like #FF5A1F")
        return colors

    @property
    def aspect_ratio(self) -> str:
        return PLATFORM_ASPECT[self.platform]


class Shot(BaseModel):
    index: int
    start_s: float
    duration_s: float
    camera: str
    action: str
    on_screen_text: str


class PromptPack(BaseModel):
    image_prompt: str
    video_prompt: str
    negative_prompt: str
    storyboard: list[Shot]
    warnings: list[str] = []


class AdCopy(BaseModel):
    headline: str
    primary_text: str
    cta: str
    hashtags: list[str] = []


class AdRequest(BaseModel):
    brief: AdBrief
    assets: list[Literal["image", "video"]] = ["image"]


class AdResult(BaseModel):
    brief: AdBrief
    ad_copy: AdCopy
    prompts: PromptPack
    image_path: str | None = None
    video_path: str | None = None
    provider: str
    credits_used: int
    credits_left: int
