"""The ad studio: checks the plan, builds prompts (cached), writes copy and renders creatives."""
from __future__ import annotations

import hashlib
import pathlib
import uuid

from .billing import Billing, get_redis
from .prompts import build_prompt_pack
from .providers import get_provider
from .schemas import AdBrief, AdResult, PromptPack


class PromptCache:
    """Same brief, same prompts: cache prompt packs in Redis for a day."""

    def __init__(self, r, ttl_s: int = 86_400):
        self.r, self.ttl_s = r, ttl_s

    @staticmethod
    def key(brief: AdBrief) -> str:
        return "prompts:" + hashlib.sha256(brief.model_dump_json().encode()).hexdigest()[:24]

    def get(self, brief: AdBrief) -> PromptPack | None:
        raw = self.r.get(self.key(brief))
        return PromptPack.model_validate_json(raw) if raw else None

    def set(self, brief: AdBrief, pack: PromptPack) -> None:
        self.r.set(self.key(brief), pack.model_dump_json(), ex=self.ttl_s)


class AdStudio:
    def __init__(self, provider=None, redis_client=None, out_dir: str | pathlib.Path = "outputs"):
        self.r = redis_client if redis_client is not None else get_redis()
        self.billing = Billing(self.r)
        self.cache = PromptCache(self.r)
        self.provider = provider or get_provider()
        self.out_dir = pathlib.Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def _pack(self, brief: AdBrief) -> PromptPack:
        pack = self.provider.enhance(build_prompt_pack(brief), brief)
        self.cache.set(brief, pack)
        return pack

    def prompts(self, user: str, plan: str, brief: AdBrief) -> tuple[PromptPack, bool]:
        """Prompt pack for a brief. Cache hits are free."""
        self.billing.check_rate(user, plan)
        cached = self.cache.get(brief)
        if cached is not None:
            return cached, True
        self.billing.charge(user, plan, ["prompts"])
        return self._pack(brief), False

    def ideas(self, user: str, plan: str, idea: str, brand: str) -> list[AdBrief]:
        self.billing.check_rate(user, plan)
        self.billing.charge(user, plan, ["prompts"])
        return self.provider.ideas(idea, brand)

    def create_ad(self, user: str, plan: str, brief: AdBrief, assets=("image",)) -> AdResult:
        self.billing.check_rate(user, plan)
        items = ["copy", *dict.fromkeys(assets)]
        cost = self.billing.charge(user, plan, items)
        try:
            pack = self.cache.get(brief) or self._pack(brief)
            copy = self.provider.copy(brief)
            run = uuid.uuid4().hex[:10]
            image = self.provider.image(brief, pack, copy, self.out_dir / f"{run}_poster.png") if "image" in items else None
            video = self.provider.video(brief, pack, copy, self.out_dir / f"{run}_video.mp4") if "video" in items else None
        except Exception:
            self.billing.refund(user, cost)  # don't charge for a failed generation
            raise
        usage = self.billing.usage(user, plan)
        return AdResult(brief=brief, ad_copy=copy, prompts=pack, provider=self.provider.name,
                        image_path=str(image) if image else None, video_path=str(video) if video else None,
                        credits_used=cost, credits_left=usage["left"])
