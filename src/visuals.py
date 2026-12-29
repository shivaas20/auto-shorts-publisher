"""Visual asset fetcher (Pexels vertical stock videos/photos) with procedural animated fallback."""

from __future__ import annotations

import os
import random
import subprocess
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import VideoConfig
from .script_gen import Scene

PEXELS_VIDEO_SEARCH = "https://api.pexels.com/videos/search"
PEXELS_PHOTO_SEARCH = "https://api.pexels.com/v1/search"

# Modern dark creator palettes: (top_rgb, bottom_rgb, accent_rgb, orb2_rgb)
PALETTES = [
    ((10, 14, 38), (22, 42, 74), (56, 214, 255), (128, 90, 245)),
    ((22, 12, 34), (58, 22, 62), (255, 118, 178), (255, 184, 77)),
    ((8, 26, 30), (16, 56, 62), (52, 232, 184), (72, 149, 239)),
    ((28, 18, 12), (62, 34, 20), (255, 176, 66), (255, 92, 118)),
    ((12, 18, 28), (28, 36, 56), (112, 176, 255), (186, 120, 255)),
]


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _download_file(url: str, dest: Path) -> None:
    with requests.get(url, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 64):
                if chunk:
                    fh.write(chunk)


def _fetch_pexels_video(query: str, api_key: str, dest: Path) -> bool:
    headers = {"Authorization": api_key}
    params = {"query": query, "orientation": "portrait", "size": "medium", "per_page": 6}
    resp = requests.get(PEXELS_VIDEO_SEARCH, headers=headers, params=params, timeout=20)
    resp.raise_for_status()
    videos = resp.json().get("videos") or []
    if not videos:
        return False

    chosen = random.choice(videos[:4])
    files = chosen.get("video_files") or []
    # Prefer HD vertical mp4 files closest to 1080px wide
    mp4_files = [
        f for f in files if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")
    ]
    if not mp4_files:
        return False

    def score(item: dict) -> tuple[int, int]:
        w, h = int(item["width"]), int(item["height"])
        portrait_penalty = 0 if h >= w else 1
        return (portrait_penalty, abs(w - 1080))

    best = sorted(mp4_files, key=score)[0]
    _download_file(best["link"], dest)
    return dest.exists() and dest.stat().st_size > 10_000


def _fetch_pexels_photo(query: str, api_key: str, dest: Path) -> bool:
    headers = {"Authorization": api_key}
    params = {"query": query, "orientation": "portrait", "per_page": 6}
    resp = requests.get(PEXELS_PHOTO_SEARCH, headers=headers, params=params, timeout=20)
    resp.raise_for_status()
    photos = resp.json().get("photos") or []
    if not photos:
        return False
    chosen = random.choice(photos[:4])
    src = chosen.get("src") or {}
    link = src.get("large2x") or src.get("portrait") or src.get("large")
    if not link:
        return False
    _download_file(link, dest)
    return dest.exists() and dest.stat().st_size > 10_000


def _image_to_motion_clip(
    image_path: Path,
    out_path: Path,
    duration: float,
    video_cfg: VideoConfig,
    zoom_in: bool = True,
) -> None:
    """Animate a still image into a smooth vertical Ken Burns clip via FFmpeg."""
    total_frames = max(1, int(round(duration * video_cfg.fps)))
    # Render slightly oversized then smoothly zoompan for silky motion
    pre_w = video_cfg.width + 180
    pre_h = video_cfg.height + 320
    if zoom_in:
        z_expr = f"1+0.10*(on/{total_frames})"
    else:
        z_expr = f"1.10-0.10*(on/{total_frames})"

    vf = (
        f"scale={pre_w}:{pre_h}:force_original_aspect_ratio=increase,"
        f"crop={pre_w}:{pre_h},"
        f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={total_frames}:s={video_cfg.width}x{video_cfg.height}:fps={video_cfg.fps},"
        f"setsar=1,format=yuv420p"
    )
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", str(image_path),
            "-vf", vf,
            "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-an",
            str(out_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _generate_stylized_background(
    scene: Scene,
    index: int,
    image_path: Path,
    video_cfg: VideoConfig,
) -> None:
    """Create a sleek modern vertical dark-gradient card with glowing bokeh & subtle grid."""
    w, h = video_cfg.width, video_cfg.height
    top_rgb, bot_rgb, accent_rgb, orb2_rgb = PALETTES[index % len(PALETTES)]

    # Smooth vertical gradient
    grad = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(grad)
    for y in range(0, h, 2):
        ratio = y / max(1, h - 1)
        r = int(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * ratio)
        g = int(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * ratio)
        b = int(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * ratio)
        draw.rectangle([(0, y), (w, y + 1)], fill=(r, g, b))

    # Glowing soft orbs
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    rng = random.Random(index * 137 + len(scene.search_query))
    orb1_x = rng.randint(int(w * 0.12), int(w * 0.85))
    orb1_y = rng.randint(int(h * 0.18), int(h * 0.45))
    od.ellipse(
        (orb1_x - 360, orb1_y - 360, orb1_x + 360, orb1_y + 360),
        fill=(*accent_rgb, 95),
    )
    orb2_x = rng.randint(int(w * 0.15), int(w * 0.88))
    orb2_y = rng.randint(int(h * 0.52), int(h * 0.82))
    od.ellipse(
        (orb2_x - 420, orb2_y - 420, orb2_x + 420, orb2_y + 420),
        fill=(*orb2_rgb, 80),
    )
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=120))
    canvas = Image.alpha_composite(grad.convert("RGBA"), overlay)

    # Subtle geometric dot motif & floating rings on a true RGBA layer so alpha blends cleanly
    deco_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    deco = ImageDraw.Draw(deco_layer)
    step = 90
    for gx in range(step, w, step):
        for gy in range(step, h, step):
            deco.ellipse((gx - 2, gy - 2, gx + 2, gy + 2), fill=(255, 255, 255, 26))

    ring_cx = w // 2
    ring_cy = int(h * 0.40)
    for radius, alpha in ((185, 65), (265, 38), (345, 20)):
        deco.ellipse(
            (ring_cx - radius, ring_cy - radius, ring_cx + radius, ring_cy + radius),
            outline=(*accent_rgb, alpha),
            width=3,
        )

    # Scene label pill cleanly above the rings in top safe zone
    label_text = (scene.label or f"PART {index + 1}").upper()
    font = _load_font(40)
    bbox = deco.textbbox((0, 0), label_text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pad_x, pad_y = 46, 22
    pill_x0 = (w - tw) // 2 - pad_x
    pill_y0 = 195
    pill_x1 = (w + tw) // 2 + pad_x
    pill_y1 = pill_y0 + th + pad_y * 2
    deco.rounded_rectangle(
        (pill_x0, pill_y0, pill_x1, pill_y1),
        radius=48,
        fill=(12, 16, 28, 190),
        outline=(*accent_rgb, 210),
        width=3,
    )
    deco.text(
        ((w - tw) // 2 - bbox[0], pill_y0 + pad_y - bbox[1]),
        label_text,
        font=font,
        fill=(245, 248, 255, 255),
    )

    canvas = Image.alpha_composite(canvas, deco_layer)
    canvas.convert("RGB").save(image_path, quality=95)


def fetch_scene_clips(
    scenes: list[Scene],
    scene_durations: list[float],
    work_dir: Path,
    video_cfg: VideoConfig,
    pexels_api_key: str | None = None,
) -> list[tuple[Path, str]]:
    """Return list of (clip_path, source_tag) matching each scene's duration."""
    key = (pexels_api_key if pexels_api_key is not None else os.getenv("PEXELS_API_KEY", "")).strip()
    clips_dir = work_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    results: list[tuple[Path, str]] = []

    for idx, (scene, dur) in enumerate(zip(scenes, scene_durations)):
        clip_path = clips_dir / f"scene_{idx:02d}.mp4"
        raw_video = clips_dir / f"raw_{idx:02d}.mp4"
        raw_img = clips_dir / f"raw_{idx:02d}.jpg"

        source = "procedural"
        if key:
            try:
                if _fetch_pexels_video(scene.search_query, key, raw_video):
                    _normalize_video_clip(raw_video, clip_path, dur, video_cfg)
                    results.append((clip_path, "pexels-video"))
                    continue
            except Exception as exc:
                print(f"[visuals] Pexels video failed for scene {idx} ({exc})")

            try:
                if _fetch_pexels_photo(scene.search_query, key, raw_img):
                    _image_to_motion_clip(raw_img, clip_path, dur, video_cfg, zoom_in=(idx % 2 == 0))
                    results.append((clip_path, "pexels-photo"))
                    continue
            except Exception as exc:
                print(f"[visuals] Pexels photo failed for scene {idx} ({exc})")

        _generate_stylized_background(scene, idx, raw_img, video_cfg)
        _image_to_motion_clip(raw_img, clip_path, dur, video_cfg, zoom_in=(idx % 2 == 0))
        results.append((clip_path, source))

    return results


def _normalize_video_clip(
    input_path: Path,
    out_path: Path,
    duration: float,
    video_cfg: VideoConfig,
) -> None:
    """Loop/trim and crop-scale a downloaded video to exact 1080x1920 30fps."""
    vf = (
        f"scale={video_cfg.width}:{video_cfg.height}:force_original_aspect_ratio=increase,"
        f"crop={video_cfg.width}:{video_cfg.height},"
        f"fps={video_cfg.fps},setsar=1,"
        f"eq=brightness=-0.06:contrast=1.08:saturation=1.12,"
        f"format=yuv420p"
    )
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-stream_loop", "-1",
            "-i", str(input_path),
            "-vf", vf,
            "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-an",
            str(out_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
