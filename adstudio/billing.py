"""Subscription plans, daily credits and rate limits, stored in Redis."""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

PLANS = {
    "free": {"daily_credits": 20, "video": False, "per_minute": 5},
    "pro": {"daily_credits": 200, "video": True, "per_minute": 30},
}
COSTS = {"prompts": 1, "copy": 1, "image": 2, "video": 10}


class BillingError(Exception):
    status = 402  # payment required: out of credits


class PlanError(BillingError):
    status = 403  # the plan doesn't include this feature


class RateLimitError(BillingError):
    status = 429


def get_redis():
    """Real Redis when REDIS_URL is set, otherwise an in-memory stand-in so the demo runs anywhere."""
    url = os.getenv("REDIS_URL")
    if url:
        import redis

        return redis.Redis.from_url(url, decode_responses=True)
    import fakeredis

    return fakeredis.FakeRedis(decode_responses=True)


class Billing:
    def __init__(self, r=None, clock=time.time):
        self.r = r if r is not None else get_redis()
        self.clock = clock

    def _credits_key(self, user: str) -> str:
        day = datetime.fromtimestamp(self.clock(), tz=timezone.utc).strftime("%Y%m%d")
        return f"credits:{user}:{day}"

    def usage(self, user: str, plan: str) -> dict:
        used = int(self.r.get(self._credits_key(user)) or 0)
        limit = PLANS[plan]["daily_credits"]
        return {"plan": plan, "used": used, "limit": limit, "left": max(0, limit - used)}

    def check_rate(self, user: str, plan: str) -> None:
        key = f"rate:{user}:{int(self.clock() // 60)}"
        count = self.r.incr(key)
        self.r.expire(key, 120)
        if count > PLANS[plan]["per_minute"]:
            raise RateLimitError("Too many requests. Try again in a minute.")

    def charge(self, user: str, plan: str, items: list[str]) -> int:
        """Reserve credits for ``items``. INCRBY is atomic, and we roll back if it goes over the limit."""
        if "video" in items and not PLANS[plan]["video"]:
            raise PlanError("Video ads are part of the Pro plan.")
        cost = sum(COSTS[i] for i in items)
        key = self._credits_key(user)
        used = self.r.incrby(key, cost)
        self.r.expire(key, 2 * 86_400)
        limit = PLANS[plan]["daily_credits"]
        if used > limit:
            self.r.decrby(key, cost)
            raise BillingError(f"Not enough credits: this needs {cost} and you have {max(0, limit - used + cost)} left today.")
        return cost

    def refund(self, user: str, cost: int) -> None:
        self.r.decrby(self._credits_key(user), cost)
