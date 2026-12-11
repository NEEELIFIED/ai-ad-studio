"""PromptReel studio UI.

Run:  streamlit run app.py
"""
from __future__ import annotations

import pathlib
import typing

import streamlit as st
from pydantic import ValidationError

from adstudio.billing import COSTS, BillingError
from adstudio.schemas import PLATFORM_LABEL, AdBrief
from adstudio.service import AdStudio

st.set_page_config(page_title="PromptReel · AI ad studio", page_icon="🎬", layout="wide")

TONES = list(typing.get_args(AdBrief.model_fields["tone"].annotation))
STYLES = list(typing.get_args(AdBrief.model_fields["visual_style"].annotation))
LANGUAGES = list(typing.get_args(AdBrief.model_fields["language"].annotation))
PLATFORMS = list(PLATFORM_LABEL)
ACCOUNTS = {"Free": ("demo-free-user", "free"), "Pro": ("demo-pro-user", "pro")}


@st.cache_resource
def get_studio() -> AdStudio:
    return AdStudio(out_dir=pathlib.Path("outputs"))


studio = get_studio()

with st.sidebar:
    st.header("👤 Account")
    user, plan = ACCOUNTS[st.radio("Plan", list(ACCOUNTS), index=1, horizontal=True)]
    usage = studio.billing.usage(user, plan)
    st.progress(usage["used"] / usage["limit"], text=f"{usage['left']} of {usage['limit']} credits left today")
    st.caption("Credit costs: " + ", ".join(f"{k} {v}" for k, v in COSTS.items()) + ". Video needs the Pro plan.")
    st.caption(f"Model provider: **{studio.provider.name}**")

st.title("🎬 PromptReel")
st.markdown(
    "Turn a **structured brief** into prompts for image and video models, ad copy, a storyboard, "
    "a poster and a short video."
)

tab_brief, tab_ideas = st.tabs(["🧩 Structured brief", "💡 Prompt ideas"])

with tab_ideas:
    c1, c2 = st.columns([3, 1])
    idea = c1.text_input("Describe the product in one line", "protein bar for college students")
    idea_brand = c2.text_input("Brand ", "FitBite")
    if st.button("💡 Suggest three briefs"):
        try:
            st.session_state["ideas"] = studio.ideas(user, plan, idea, idea_brand)
        except BillingError as err:
            st.error(str(err))
    for i, b in enumerate(st.session_state.get("ideas", [])):
        with st.container(border=True):
            st.markdown(f"**{PLATFORM_LABEL[b.platform]} · {b.format} · {b.tone} · {b.visual_style} · {b.duration_s}s**")
            st.write(b.key_message)
            if st.button("Use this brief", key=f"use_{i}"):
                st.session_state["prefill"] = b.model_dump()
                st.success("Loaded. Open the Structured brief tab to edit and generate.")

with tab_brief:
    p = st.session_state.get("prefill", {})
    colors = p.get("brand_colors", ["#FF5A1F", "#1F2937"]) + ["#1F2937"]
    with st.form("brief"):
        c1, c2 = st.columns(2)
        brand = c1.text_input("Brand", p.get("brand", "Brewly"))
        product = c2.text_input("Product", p.get("product", "cold brew coffee"))
        key_message = st.text_area("Key message", p.get("key_message", "Smooth cold brew, ready in seconds."), height=70)
        audience = st.text_input("Audience", p.get("audience", "young professionals in Indian cities"))
        c3, c4, c5 = st.columns(3)
        platform = c3.selectbox("Platform", PLATFORMS, index=PLATFORMS.index(p.get("platform", "instagram_reel")),
                                format_func=PLATFORM_LABEL.get)
        fmt = c4.radio("Format", ["image", "video"], index=["image", "video"].index(p.get("format", "video")),
                       horizontal=True)
        duration = c5.slider("Video length (seconds)", 4, 30, p.get("duration_s", 8))
        c6, c7, c8 = st.columns(3)
        tone = c6.selectbox("Tone", TONES, index=TONES.index(p.get("tone", "bold")))
        style = c7.selectbox("Visual style", STYLES, index=STYLES.index(p.get("visual_style", "cinematic")))
        language = c8.selectbox("Language", LANGUAGES, index=LANGUAGES.index(p.get("language", "English")))
        c9, c10, c11 = st.columns(3)
        cta = c9.text_input("Call to action", p.get("cta", "Shop now"))
        color1 = c10.color_picker("Brand colour 1", colors[0])
        color2 = c11.color_picker("Brand colour 2", colors[1])
        submitted = st.form_submit_button("✨ Generate ad", type="primary")
    if submitted:
        try:
            brief = AdBrief(brand=brand, product=product, key_message=key_message, audience=audience,
                            platform=platform, format=fmt, tone=tone, visual_style=style, cta=cta,
                            duration_s=duration, language=language, brand_colors=[color1, color2])
            assets = ("image", "video") if fmt == "video" else ("image",)
            with st.spinner("Writing prompts and copy, rendering the creatives…"):
                st.session_state["result"] = studio.create_ad(user, plan, brief, assets)
            st.rerun()
        except ValidationError as err:
            st.error("Please check the brief: " + "; ".join(e["msg"] for e in err.errors()))
        except BillingError as err:
            st.error(str(err))

result = st.session_state.get("result")
if result is not None:
    st.divider()
    for warning in result.prompts.warnings:
        st.warning(warning, icon="⚠️")
    left, right = st.columns([2, 3])
    with left:
        if result.image_path:
            st.image(result.image_path, caption="Poster")
        if result.video_path:
            st.video(result.video_path)
    with right:
        st.subheader(result.ad_copy.headline)
        st.write(result.ad_copy.primary_text)
        st.markdown(f"**{result.ad_copy.cta}** · " + " ".join(result.ad_copy.hashtags))
        for label, text in [("Image prompt", result.prompts.image_prompt), ("Video prompt", result.prompts.video_prompt),
                            ("Negative prompt", result.prompts.negative_prompt)]:
            st.markdown(f"**{label}**")
            st.code(text, language=None, wrap_lines=True)
        st.markdown("**Storyboard**")
        st.dataframe([s.model_dump() for s in result.prompts.storyboard], hide_index=True)
        st.caption(f"Provider: {result.provider} · {result.credits_used} credits used · "
                   f"{result.credits_left} left today")
