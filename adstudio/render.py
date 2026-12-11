"""Offline renderers: a poster mock-up (Pillow) and a storyboard animatic (OpenCV).

These let the whole product run without paid model APIs. With a model provider configured,
real images and videos replace them.
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .schemas import AdBrief, AdCopy, PromptPack, Shot

SIZES = {"1:1": (720, 720), "9:16": (540, 960), "16:9": (960, 540)}


def _font(size: int, bold: bool = True):
    names = (["DejaVuSans-Bold.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf"] if bold
             else ["DejaVuSans.ttf", "arial.ttf", "LiberationSans-Regular.ttf"])
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        import matplotlib

        return ImageFont.truetype(str(pathlib.Path(matplotlib.get_data_path()) / "fonts" / "ttf" / names[0]), size)
    except Exception:
        return ImageFont.load_default(size=size)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _gradient(w: int, h: int, top: str, bottom: str) -> Image.Image:
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    column = (np.array(_rgb(top), np.float32) * (1 - t) + np.array(_rgb(bottom), np.float32) * t).astype(np.uint8)
    return Image.fromarray(np.repeat(column, w, axis=1), "RGB")


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + [line] if line else lines


def _colors(brief: AdBrief) -> tuple[str, str]:
    return brief.brand_colors[0], brief.brand_colors[1] if len(brief.brand_colors) > 1 else "#111827"


def render_poster(brief: AdBrief, copy: AdCopy, out_path: str | pathlib.Path,
                  note: str = "Mock render · connect an image model for real visuals") -> pathlib.Path:
    w, h = SIZES[brief.aspect_ratio]
    base = min(w, h)
    top, bottom = _colors(brief)
    img = _gradient(w, h, top, bottom)
    d = ImageDraw.Draw(img, "RGBA")
    m = int(base * 0.08)
    if w > h:  # landscape: product on the right, text on the left
        cx, cy, r, text_w, y = int(w * 0.76), h // 2, int(h * 0.3), int(w * 0.58) - m, int(h * 0.24)
    else:
        cx, cy = w // 2, int(h * (0.30 if h > w else 0.25))
        r, text_w, y = int(w * (0.20 if h > w else 0.15)), w - 2 * m, int(h * (0.52 if h > w else 0.45))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 40), outline=(255, 255, 255, 150), width=3)
    initials = "".join(p[0] for p in brief.product.split()[:2]).upper()
    d.text((cx, cy), initials, font=_font(int(r * 0.75)), fill=(255, 255, 255, 235), anchor="mm")
    d.text((m, m), brief.brand.upper(), font=_font(int(base * 0.055)), fill=(255, 255, 255, 240))

    f_cta = _font(int(base * 0.05))
    btn_h = int(f_cta.size * 2)
    btn_y = h - m - btn_h
    f_head, f_body = _font(int(base * 0.085)), _font(int(base * 0.042), bold=False)
    for line in _wrap(d, copy.headline, f_head, text_w)[:3]:
        if y + f_head.size * 1.15 > btn_y - 10:
            break
        d.text((m, y), line, font=f_head, fill="white")
        y += int(f_head.size * 1.15)
    y += 6
    body = _wrap(d, copy.primary_text, f_body, text_w)
    room = max(0, int((btn_y - 12 - y) // (f_body.size * 1.35)))
    if len(body) > room > 0:  # cut cleanly with an ellipsis instead of mid-sentence
        body = body[:room]
        body[-1] = body[-1].rsplit(" ", 1)[0] + "…"
    for line in body[:room]:
        d.text((m, y), line, font=f_body, fill=(255, 255, 255, 225))
        y += int(f_body.size * 1.35)
    btn_w = int(d.textlength(copy.cta, font=f_cta) + 2 * f_cta.size)
    d.rounded_rectangle([m, btn_y, m + btn_w, btn_y + btn_h], radius=btn_h // 2, fill="white")
    d.text((m + btn_w // 2, btn_y + btn_h // 2), copy.cta, font=f_cta, fill=_rgb(top), anchor="mm")
    d.text((w - m, h - int(m * 0.35)), note, font=_font(int(base * 0.024), bold=False),
           fill=(255, 255, 255, 150), anchor="rs")
    out_path = pathlib.Path(out_path)
    img.save(out_path)
    return out_path


def _shot_card(brief: AdBrief, shot: Shot, w: int, h: int) -> np.ndarray:
    base = min(w, h)
    top, bottom = _colors(brief)
    img = _gradient(w, h, bottom, top)
    d = ImageDraw.Draw(img, "RGBA")
    m = int(base * 0.08)
    d.text((m, m), f"SHOT {shot.index}  ·  {shot.start_s:g}-{shot.start_s + shot.duration_s:g}s",
           font=_font(int(base * 0.045)), fill=(255, 255, 255, 230))
    d.text((m, m + int(base * 0.07)), shot.camera, font=_font(int(base * 0.035), bold=False), fill=(255, 255, 255, 190))
    y = int(h * 0.3)
    for line in _wrap(d, shot.action, _font(int(base * 0.045), bold=False), w - 2 * m)[:6]:
        d.text((m, y), line, font=_font(int(base * 0.045), bold=False), fill=(255, 255, 255, 220))
        y += int(base * 0.062)
    band_y = int(h * 0.72)
    d.rectangle([0, band_y, w, band_y + int(base * 0.16)], fill=(0, 0, 0, 90))
    d.text((w // 2, band_y + int(base * 0.08)), shot.on_screen_text, font=_font(int(base * 0.07)), fill="white",
           anchor="mm")
    d.text((w - m, h - m // 2), brief.brand.upper(), font=_font(int(base * 0.04)), fill=(255, 255, 255, 200),
           anchor="rs")
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def to_h264(src: pathlib.Path, dst: pathlib.Path) -> pathlib.Path:
    """Re-encode to H.264 so browsers can play the file. Keeps the original if ffmpeg is missing."""
    exe = shutil.which("ffmpeg")
    if exe is None:
        try:
            import imageio_ffmpeg

            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            src.replace(dst)
            return dst
    cmd = [exe, "-y", "-loglevel", "error", "-i", str(src), "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)]
    if subprocess.run(cmd, check=False).returncode == 0:
        src.unlink(missing_ok=True)
    else:
        src.replace(dst)
    return dst


def render_animatic(brief: AdBrief, pack: PromptPack, out_path: str | pathlib.Path, fps: int = 12) -> pathlib.Path:
    """A storyboard video: one card per shot with a slow push-in, timed to the shot lengths."""
    w, h = SIZES[brief.aspect_ratio]
    out_path = pathlib.Path(out_path)
    raw = out_path.with_name(out_path.stem + "_raw.mp4")
    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for shot in pack.storyboard:
        card = _shot_card(brief, shot, w, h)
        n = max(1, int(round(shot.duration_s * fps)))
        for i in range(n):
            zoom = cv2.getRotationMatrix2D((w / 2, h / 2), 0, 1.0 + 0.06 * i / n)
            writer.write(cv2.warpAffine(card, zoom, (w, h), borderMode=cv2.BORDER_REFLECT))
    writer.release()
    return to_h264(raw, out_path)
