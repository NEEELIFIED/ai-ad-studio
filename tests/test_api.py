import fakeredis
import pytest
from fastapi.testclient import TestClient

from adstudio.api import create_app
from adstudio.service import AdStudio

BRIEF = {"brand": "Brewly", "product": "cold brew coffee", "key_message": "Smooth cold brew, ready in seconds",
         "platform": "instagram_reel", "format": "video", "duration_s": 8}
FREE, PRO = {"X-API-Key": "demo-free"}, {"X-API-Key": "demo-pro"}


@pytest.fixture
def client(tmp_path):
    studio = AdStudio(redis_client=fakeredis.FakeRedis(decode_responses=True), out_dir=tmp_path)
    return TestClient(create_app(studio))


def test_unknown_key_is_rejected(client):
    assert client.post("/v1/prompts", json=BRIEF, headers={"X-API-Key": "nope"}).status_code == 401


def test_prompts_are_cached_and_cache_hits_are_free(client):
    first = client.post("/v1/prompts", json=BRIEF, headers=FREE).json()
    second = client.post("/v1/prompts", json=BRIEF, headers=FREE).json()
    assert first["cached"] is False and second["cached"] is True
    assert client.get("/v1/usage", headers=FREE).json()["used"] == 1


def test_free_plan_cannot_make_video(client):
    r = client.post("/v1/ads", json={"brief": BRIEF, "assets": ["video"]}, headers=FREE)
    assert r.status_code == 403


def test_pro_plan_gets_poster_and_video(client):
    r = client.post("/v1/ads", json={"brief": BRIEF, "assets": ["image", "video"]}, headers=PRO)
    assert r.status_code == 200
    body = r.json()
    assert body["credits_used"] == 13 and body["ad_copy"]["headline"]
    assert client.get(body["image_url"]).status_code == 200
    assert client.get(body["video_url"]).status_code == 200


def test_invalid_brief_is_a_422(client):
    assert client.post("/v1/prompts", json={**BRIEF, "duration_s": 99}, headers=FREE).status_code == 422
