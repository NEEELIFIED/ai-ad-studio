"""Prompt engineering: turn a structured brief into image and video prompts, a storyboard and checks."""
from __future__ import annotations

import hashlib
import re

from .schemas import PLATFORM_LABEL, AdBrief, AdCopy, PromptPack, Shot

TONE = {
    "playful": "bright colours, upbeat and playful energy",
    "premium": "elegant, refined, premium feel with soft highlights",
    "bold": "high contrast, punchy and energetic",
    "warm": "warm natural light, friendly and authentic",
    "minimal": "clean and minimal, lots of negative space",
}
STYLE = {
    "photoreal": "photorealistic product photography, 50mm lens, soft studio lighting",
    "cinematic": "cinematic lighting, shallow depth of field, subtle film grain",
    "3d render": "glossy 3D render, studio lighting, smooth materials",
    "flat illustration": "flat vector illustration, bold simple shapes",
    "anime": "anime style, cel shading, vibrant colours",
}
NEGATIVE = ("blurry, low resolution, distorted hands, extra fingers, garbled or misspelled text, watermark, "
            "other brands' logos, cluttered background, oversaturated skin")
RISKY_CLAIMS = {
    r"\bguarantee(d|s)?\b": "Avoid 'guaranteed': ad platforms and consumer law treat absolute promises as risky.",
    r"\b100 ?%": "Avoid '100%' claims unless you can prove them.",
    r"\b(best|no\.? ?1|number one) in (india|the world)\b": "Superlatives like 'best in India' need proof.",
    r"\bcures?\b|\bheals?\b": "Health claims such as 'cure' are restricted on most ad platforms.",
    r"\bweight loss\b": "Weight-loss claims are restricted on most ad platforms.",
}
BEATS_3 = [("hook", 0.3), ("hero", 0.45), ("cta", 0.25)]
BEATS_4 = [("hook", 0.2), ("problem", 0.3), ("hero", 0.3), ("cta", 0.2)]
CAMERA = {"hook": "fast handheld close-up", "problem": "medium shot, natural light",
          "hero": "slow push-in on the product", "cta": "steady wide shot, product centred"}


def check_brief(brief: AdBrief) -> list[str]:
    """Warnings a marketer should see before generating."""
    text = f"{brief.key_message} {brief.cta} {brief.product}".lower()
    warnings = [msg for pattern, msg in RISKY_CLAIMS.items() if re.search(pattern, text)]
    if len(brief.cta) > 18:
        warnings.append("Keep the call to action under 18 characters so it fits on a button.")
    if brief.format == "video" and brief.duration_s > 8:
        warnings.append("Many video models make clips of about 8 seconds; longer ads may be stitched from several clips.")
    return warnings


def make_storyboard(brief: AdBrief) -> list[Shot]:
    beats = BEATS_3 if brief.duration_s <= 10 else BEATS_4
    durations = [round(w * brief.duration_s * 2) / 2 for _, w in beats[:-1]]
    durations.append(brief.duration_s - sum(durations))
    who = brief.audience.split(" in ")[0]
    actions = {
        "hook": f"a moment from the day of {who} that grabs attention in the first second",
        "problem": f"the everyday need that {brief.product} solves for {who}",
        "hero": f"{brief.brand} {brief.product} in use, showing: {brief.key_message.rstrip('.')}",
        "cta": f"{brief.product} with the {brief.brand} logo and space for the call to action",
    }
    texts = {"hook": brief.key_message.split(".")[0][:40], "problem": f"Made for {who}"[:40],
             "hero": brief.product.title()[:40], "cta": f"{brief.cta} →"}
    shots, start = [], 0.0
    for i, ((beat, _), dur) in enumerate(zip(beats, durations), start=1):
        shots.append(Shot(index=i, start_s=start, duration_s=dur, camera=CAMERA[beat],
                          action=actions[beat], on_screen_text=texts[beat]))
        start += dur
    return shots


def build_prompt_pack(brief: AdBrief) -> PromptPack:
    colors = " and ".join(brief.brand_colors)
    look = f"{STYLE[brief.visual_style]}, {TONE[brief.tone]}, brand colours {colors}"
    image_prompt = (
        f"Advertising key visual for {brief.brand} {brief.product}. Message: {brief.key_message.rstrip('.')}. "
        f"For {brief.audience}. {look[0].upper()}{look[1:]}. {brief.aspect_ratio} composition for {PLATFORM_LABEL[brief.platform]}, "
        "with clear space at the bottom for a headline. No text in the image."
    )
    storyboard = make_storyboard(brief)
    shots = " ".join(f"Shot {s.index} ({s.duration_s:g}s, {s.camera}): {s.action}." for s in storyboard)
    video_prompt = (
        f"{brief.duration_s}-second {brief.aspect_ratio} ad for {brief.brand} {brief.product} "
        f"({PLATFORM_LABEL[brief.platform]}). {shots} Look: {look}. "
        f"Ends on the product with room for the call to action '{brief.cta}'."
    )
    if brief.language != "English":
        video_prompt += f" Any voiceover or dialogue in {brief.language}."
    return PromptPack(image_prompt=image_prompt, video_prompt=video_prompt, negative_prompt=NEGATIVE,
                      storyboard=storyboard, warnings=check_brief(brief))


def mock_copy(brief: AdBrief) -> AdCopy:
    """Template-based ad copy, so the demo runs without an LLM key."""
    seed = int(hashlib.sha1(brief.model_dump_json().encode()).hexdigest(), 16)
    who = brief.audience.split(" in ")[0]
    options = [f"Meet your new {brief.product}", f"{brief.product[:1].upper()}{brief.product[1:]}, done right",
               f"Made for {who}"]
    primary = f"{brief.key_message.rstrip('.')}. {brief.brand} {brief.product}, made for {brief.audience}."
    tags = ["#" + re.sub(r"[^A-Za-z0-9]", "", brief.brand), "#" + re.sub(r"[^A-Za-z0-9]", "", brief.product.title()),
            "#NewLaunch"]
    return AdCopy(headline=options[seed % len(options)][:40], primary_text=primary[:125].rstrip(),
                  cta=brief.cta, hashtags=tags)


def idea_to_briefs(idea: str, brand: str = "YourBrand") -> list[AdBrief]:
    """Prompt generator: three ready-to-edit structured briefs from a one-line idea."""
    product = idea.strip().rstrip(".")[:80] or "new product"
    variants = [
        ("instagram_reel", "video", "bold", "cinematic", 8, "Shop now", f"{product}, made for busy days"),
        ("instagram_feed", "image", "premium", "photoreal", 8, "Learn more", f"Quality you can see in every {product}"),
        ("youtube_short", "video", "playful", "3d render", 15, "Try it today", f"The fun way to start with {product}"),
    ]
    return [AdBrief(brand=brand, product=product, key_message=msg[:160], platform=p, format=f, tone=t,
                    visual_style=s, duration_s=d, cta=c) for p, f, t, s, d, c, msg in variants]
