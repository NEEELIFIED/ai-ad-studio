"""Model providers.

``MockProvider`` runs offline (templates, Pillow and OpenCV). ``GeminiProvider`` uses Google's
google-genai SDK: Gemini for copy and prompt writing, Imagen for images and Veo for video.
Pick one with ADSTUDIO_PROVIDER=mock|gemini.
"""
from __future__ import annotations

import json
import os
import pathlib
import time

from .prompts import idea_to_briefs, mock_copy
from .render import render_animatic, render_poster
from .schemas import AdBrief, AdCopy, PromptPack


class MockProvider:
    name = "mock"

    def copy(self, brief: AdBrief) -> AdCopy:
        return mock_copy(brief)

    def enhance(self, pack: PromptPack, brief: AdBrief) -> PromptPack:
        return pack

    def ideas(self, idea: str, brand: str) -> list[AdBrief]:
        return idea_to_briefs(idea, brand)

    def image(self, brief: AdBrief, pack: PromptPack, copy: AdCopy, out: pathlib.Path) -> pathlib.Path:
        return render_poster(brief, copy, out)

    def video(self, brief: AdBrief, pack: PromptPack, copy: AdCopy, out: pathlib.Path) -> pathlib.Path:
        return render_animatic(brief, pack, out)


def _json(text: str):
    """Parse JSON from a model reply, tolerating ```json fences."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(text)


class GeminiProvider(MockProvider):
    """Needs GEMINI_API_KEY. Model names are configurable because they change often."""

    name = "gemini"

    def __init__(self, api_key: str | None = None):
        from google import genai

        self.client = genai.Client(api_key=api_key or os.environ["GEMINI_API_KEY"])
        self.text_model = os.getenv("ADSTUDIO_TEXT_MODEL", "gemini-2.5-flash")
        self.image_model = os.getenv("ADSTUDIO_IMAGE_MODEL", "imagen-4.0-generate-001")
        self.video_model = os.getenv("ADSTUDIO_VIDEO_MODEL", "veo-3.0-generate-001")

    def _ask(self, prompt: str) -> str:
        return self.client.models.generate_content(model=self.text_model, contents=prompt).text

    def copy(self, brief: AdBrief) -> AdCopy:
        prompt = (
            "Write ad copy as JSON with keys headline (max 40 characters), primary_text (max 125 characters), "
            f"cta and hashtags (3 items). Language: {brief.language}. Brief: {brief.model_dump_json()}"
        )
        try:
            data = _json(self._ask(prompt))
            return AdCopy(headline=data["headline"][:40], primary_text=data["primary_text"][:125],
                          cta=data.get("cta", brief.cta)[:30], hashtags=list(data.get("hashtags", []))[:5])
        except Exception:  # fall back rather than fail the whole ad
            return mock_copy(brief)

    def enhance(self, pack: PromptPack, brief: AdBrief) -> PromptPack:
        prompt = (
            "You are a creative director. Improve these prompts for an image model and a video model. Keep every "
            "fact from the brief, add concrete visual detail, and keep each under 120 words. Reply as JSON with "
            f"keys image_prompt and video_prompt.\nBrief: {brief.model_dump_json()}\n"
            f"Image prompt: {pack.image_prompt}\nVideo prompt: {pack.video_prompt}"
        )
        try:
            data = _json(self._ask(prompt))
            return pack.model_copy(update={"image_prompt": data["image_prompt"], "video_prompt": data["video_prompt"]})
        except Exception:
            return pack

    def ideas(self, idea: str, brand: str) -> list[AdBrief]:
        prompt = (
            f"Suggest 3 different ad briefs for this idea: {idea!r}, brand {brand!r}. Reply as a JSON list of objects "
            f"that follow this JSON schema: {json.dumps(AdBrief.model_json_schema())}"
        )
        try:
            return [AdBrief.model_validate(item) for item in _json(self._ask(prompt))][:3]
        except Exception:
            return idea_to_briefs(idea, brand)

    def image(self, brief: AdBrief, pack: PromptPack, copy: AdCopy, out: pathlib.Path) -> pathlib.Path:
        from google.genai import types

        result = self.client.models.generate_images(
            model=self.image_model, prompt=pack.image_prompt,
            config=types.GenerateImagesConfig(number_of_images=1, aspect_ratio=brief.aspect_ratio,
                                              negative_prompt=pack.negative_prompt))
        result.generated_images[0].image.save(str(out))
        return out

    def video(self, brief: AdBrief, pack: PromptPack, copy: AdCopy, out: pathlib.Path,
              poll_s: int = 10, timeout_s: int = 900) -> pathlib.Path:
        from google.genai import types

        aspect = brief.aspect_ratio if brief.aspect_ratio in ("16:9", "9:16") else "9:16"
        operation = self.client.models.generate_videos(
            model=self.video_model, prompt=pack.video_prompt,
            config=types.GenerateVideosConfig(number_of_videos=1, aspect_ratio=aspect,
                                              negative_prompt=pack.negative_prompt))
        start = time.time()
        while not operation.done:
            if time.time() - start > timeout_s:
                raise TimeoutError("Video generation took too long")
            time.sleep(poll_s)
            operation = self.client.operations.get(operation)
        video = operation.response.generated_videos[0].video
        self.client.files.download(file=video)
        video.save(str(out))
        return out


def get_provider(name: str | None = None):
    name = (name or os.getenv("ADSTUDIO_PROVIDER", "mock")).lower()
    return GeminiProvider() if name == "gemini" else MockProvider()
