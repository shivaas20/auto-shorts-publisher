"""Configuration loader combining config.yaml with environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class ChannelConfig:
    niche: str = "Mind-blowing science, tech & everyday psychology facts for Indian audience"
    audience: str = "Curious 18-35 year old Indian viewers watching vertical Shorts and Reels"
    tone: str = "Punchy, energetic, conversational, hook-first"
    audio_language: str = "Hindi (Devanagari script for natural TTS pronunciation)"
    caption_style: str = "Hinglish or English (Latin script)"
    target_duration_seconds: int = 35


@dataclass
class VoiceConfig:
    name: str = "hi-IN-MadhurNeural"
    fallback_lang: str = "hi"
    rate: str = "+6%"
    pitch: str = "+0Hz"


@dataclass
class VideoConfig:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    max_duration_seconds: int = 58
    words_per_caption: int = 3
    font_name: str = "DejaVu Sans"
    font_size: int = 72
    caption_margin_v: int = 430
    primary_color: str = "&H00FFFFFF"
    highlight_color: str = "&H003CE6FF"
    outline_color: str = "&H00101010"
    bg_music_path: str = "assets/bg_music.mp3"
    bg_music_volume: float = 0.12


@dataclass
class YouTubePublishConfig:
    enabled: bool = True
    category_id: str = "27"
    privacy_status: str = "private"
    default_tags: list[str] = field(
        default_factory=lambda: ["shorts", "facts", "science", "psychology"]
    )


@dataclass
class InstagramPublishConfig:
    enabled: bool = True
    share_to_feed: bool = True
    max_poll_attempts: int = 30
    poll_interval_seconds: int = 10


@dataclass
class AppConfig:
    channel: ChannelConfig = field(default_factory=ChannelConfig)
    topics_pool: list[str] = field(default_factory=list)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    youtube: YouTubePublishConfig = field(default_factory=YouTubePublishConfig)
    instagram: InstagramPublishConfig = field(default_factory=InstagramPublishConfig)
    dry_run: bool = True


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _update_dataclass(obj: Any, data: dict[str, Any] | None) -> None:
    if not data:
        return
    for key, value in data.items():
        if hasattr(obj, key):
            setattr(obj, key, value)


def load_config(config_path: str | Path | None = None, env_path: str | Path | None = None) -> AppConfig:
    """Load YAML config and apply .env / environment variable overrides."""
    load_dotenv(env_path or PROJECT_ROOT / ".env", override=False)

    path = Path(config_path) if config_path else PROJECT_ROOT / "config.yaml"
    raw: dict[str, Any] = {}
    if path.exists():
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    cfg = AppConfig()
    _update_dataclass(cfg.channel, raw.get("channel"))
    if isinstance(raw.get("topics_pool"), list):
        cfg.topics_pool = [str(t) for t in raw["topics_pool"]]
    _update_dataclass(cfg.voice, raw.get("voice"))
    _update_dataclass(cfg.video, raw.get("video"))

    pub = raw.get("publishing") or {}
    _update_dataclass(cfg.youtube, pub.get("youtube"))
    _update_dataclass(cfg.instagram, pub.get("instagram"))

    env_privacy = os.getenv("YOUTUBE_PRIVACY_STATUS", "").strip()
    if env_privacy in {"private", "unlisted", "public"}:
        cfg.youtube.privacy_status = env_privacy

    cfg.dry_run = _bool_env("DRY_RUN", default=True)
    return cfg
