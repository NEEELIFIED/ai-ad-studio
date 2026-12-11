import pytest
from pydantic import ValidationError

from adstudio.prompts import build_prompt_pack, check_brief, idea_to_briefs, mock_copy
from adstudio.schemas import AdBrief


def brief(**overrides):
    fields = dict(brand="Brewly", product="cold brew coffee", key_message="Smooth cold brew, ready in seconds",
                  platform="instagram_reel", format="video", duration_s=8)
    fields.update(overrides)
    return AdBrief(**fields)


def test_aspect_ratio_follows_platform():
    assert brief().aspect_ratio == "9:16"
    assert brief(platform="youtube").aspect_ratio == "16:9"
    assert brief(platform="instagram_feed").aspect_ratio == "1:1"


def test_prompts_carry_the_brief():
    pack = build_prompt_pack(brief())
    assert "Brewly" in pack.image_prompt and "cold brew coffee" in pack.video_prompt
    assert "No text in the image" in pack.image_prompt
    assert "watermark" in pack.negative_prompt


@pytest.mark.parametrize("seconds", [4, 8, 15, 30])
def test_storyboard_fills_the_duration(seconds):
    shots = build_prompt_pack(brief(duration_s=seconds)).storyboard
    assert abs(sum(s.duration_s for s in shots) - seconds) < 1e-9
    assert shots[-1].on_screen_text.startswith("Shop now")


def test_risky_claims_are_flagged():
    warnings = check_brief(brief(key_message="Guaranteed weight loss in 7 days"))
    assert any("guaranteed" in w.lower() for w in warnings)
    assert any("weight-loss" in w.lower() for w in warnings)


def test_bad_colour_is_rejected():
    with pytest.raises(ValidationError):
        brief(brand_colors=["red"])


def test_copy_fits_ad_limits_and_ideas_are_valid():
    copy = mock_copy(brief())
    assert len(copy.headline) <= 40 and len(copy.primary_text) <= 125
    ideas = idea_to_briefs("protein bar for college students", "FitBite")
    assert len(ideas) == 3 and {b.format for b in ideas} == {"image", "video"}
