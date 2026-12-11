import fakeredis
import pytest

from adstudio.billing import Billing, BillingError, PlanError, RateLimitError

DAY = 1_765_500_000.0


def billing(clock):
    return Billing(fakeredis.FakeRedis(decode_responses=True), clock=clock)


def test_credits_are_charged_until_the_daily_limit():
    b = billing(lambda: DAY)
    for _ in range(6):
        b.charge("ana", "free", ["copy", "image"])  # 3 credits each
    assert b.usage("ana", "free")["left"] == 2
    with pytest.raises(BillingError):
        b.charge("ana", "free", ["copy", "image"])
    assert b.usage("ana", "free")["used"] == 18  # the failed charge was rolled back


def test_video_needs_the_pro_plan():
    b = billing(lambda: DAY)
    with pytest.raises(PlanError):
        b.charge("ana", "free", ["video"])
    assert b.charge("raj", "pro", ["copy", "video"]) == 11


def test_rate_limit_per_minute():
    b = billing(lambda: DAY)
    for _ in range(5):
        b.check_rate("ana", "free")
    with pytest.raises(RateLimitError):
        b.check_rate("ana", "free")


def test_credits_reset_the_next_day():
    now = [DAY]
    b = billing(lambda: now[0])
    b.charge("ana", "free", ["copy", "image"])
    now[0] += 86_400
    assert b.usage("ana", "free")["used"] == 0
