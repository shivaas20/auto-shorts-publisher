"""Instagram Reels uploader using Meta Graph API v21.0.

Instagram's Graph API requires a publicly reachable HTTPS `video_url`.
This module supports three zero-friction hosting options automatically:
1. `PUBLIC_VIDEO_URL` env var (if you already host the MP4 somewhere)
2. Cloudinary free tier (`CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`)
3. Temporary asset on a public GitHub Release (`GITHUB_TOKEN` + `GITHUB_REPOSITORY`)
"""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path
from typing import Any

import requests

from .config import InstagramPublishConfig
from .script_gen import VideoScript

GRAPH_BASE = "https://graph.facebook.com/v21.0"


def has_instagram_credentials() -> bool:
    return bool(
        os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
        and os.getenv("INSTAGRAM_USER_ID", "").strip()
    )


def _upload_to_cloudinary(video_path: Path) -> str:
    cloud = os.environ["CLOUDINARY_CLOUD_NAME"].strip()
    api_key = os.environ["CLOUDINARY_API_KEY"].strip()
    api_secret = os.environ["CLOUDINARY_API_SECRET"].strip()
    timestamp = int(time.time())
    public_id = f"auto_reels/{video_path.stem}_{timestamp}"
    to_sign = f"public_id={public_id}&timestamp={timestamp}{api_secret}"
    signature = hashlib.sha1(to_sign.encode("utf-8")).hexdigest()

    url = f"https://api.cloudinary.com/v1_1/{cloud}/video/upload"
    with video_path.open("rb") as fh:
        resp = requests.post(
            url,
            data={
                "api_key": api_key,
                "timestamp": str(timestamp),
                "public_id": public_id,
                "signature": signature,
            },
            files={"file": (video_path.name, fh, "video/mp4")},
            timeout=120,
        )
    resp.raise_for_status()
    return str(resp.json()["secure_url"])


def _upload_temp_github_release_asset(video_path: Path) -> tuple[str, int | None]:
    """Upload MP4 to a rolling `auto-reels-temp` GitHub Release and return (public_url, asset_id)."""
    repo = os.environ["GITHUB_REPOSITORY"].strip()
    token = os.environ["GITHUB_TOKEN"].strip()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    tag = "auto-reels-temp"
    rel_resp = requests.get(
        f"https://api.github.com/repos/{repo}/releases/tags/{tag}",
        headers=headers,
        timeout=20,
    )
    if rel_resp.status_code == 404:
        rel_resp = requests.post(
            f"https://api.github.com/repos/{repo}/releases",
            headers=headers,
            json={
                "tag_name": tag,
                "name": "Temporary Reels Hosting",
                "body": "Auto-managed temporary video assets for Instagram Graph API.",
                "prerelease": True,
            },
            timeout=20,
        )
    rel_resp.raise_for_status()
    release = rel_resp.json()
    upload_url = release["upload_url"].split("{", 1)[0]

    asset_name = f"reel-{int(time.time())}.mp4"
    with video_path.open("rb") as fh:
        up_resp = requests.post(
            upload_url,
            headers={**headers, "Content-Type": "video/mp4"},
            params={"name": asset_name},
            data=fh,
            timeout=120,
        )
    up_resp.raise_for_status()
    asset = up_resp.json()
    return str(asset["browser_download_url"]), int(asset["id"])


def _delete_github_asset(asset_id: int) -> None:
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not repo or not token:
        return
    try:
        requests.delete(
            f"https://api.github.com/repos/{repo}/releases/assets/{asset_id}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            timeout=15,
        )
    except Exception:
        pass


def _resolve_public_video_url(video_path: Path) -> tuple[str, int | None]:
    explicit = os.getenv("PUBLIC_VIDEO_URL", "").strip()
    if explicit:
        return explicit, None
    if all(
        os.getenv(k, "").strip()
        for k in ("CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET")
    ):
        return _upload_to_cloudinary(video_path), None
    if os.getenv("GITHUB_REPOSITORY", "").strip() and os.getenv("GITHUB_TOKEN", "").strip():
        return _upload_temp_github_release_asset(video_path)
    raise RuntimeError(
        "Instagram Graph API requires a public HTTPS video URL. "
        "Set PUBLIC_VIDEO_URL, Cloudinary credentials, or run in a public GitHub Actions repo."
    )


def upload_to_instagram(
    video_path: Path,
    script: VideoScript,
    cfg: InstagramPublishConfig,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create an Instagram Reel container, wait for processing, and publish."""
    caption = f"{script.description}\n\n{' '.join(script.hashtags)}".strip()[:2200]
    preview = {
        "platform": "instagram",
        "media_type": "REELS",
        "caption": caption,
        "share_to_feed": cfg.share_to_feed,
        "file": str(video_path),
    }

    if dry_run or not has_instagram_credentials():
        reason = "dry_run enabled" if dry_run else "missing Instagram Graph API env vars"
        print(f"[instagram] Skipped upload ({reason}). Would post Reel.")
        return {"status": "skipped", "reason": reason, "preview": preview}

    access_token = os.environ["INSTAGRAM_ACCESS_TOKEN"].strip()
    ig_user_id = os.environ["INSTAGRAM_USER_ID"].strip()

    temp_asset_id: int | None = None
    try:
        video_url, temp_asset_id = _resolve_public_video_url(video_path)
        print(f"[instagram] Creating Reel container using hosted URL...")
        create_resp = requests.post(
            f"{GRAPH_BASE}/{ig_user_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "share_to_feed": str(cfg.share_to_feed).lower(),
                "access_token": access_token,
            },
            timeout=30,
        )
        create_resp.raise_for_status()
        creation_id = create_resp.json()["id"]

        for attempt in range(1, cfg.max_poll_attempts + 1):
            status_resp = requests.get(
                f"{GRAPH_BASE}/{creation_id}",
                params={"fields": "status_code,status", "access_token": access_token},
                timeout=20,
            )
            status_resp.raise_for_status()
            info = status_resp.json()
            code = str(info.get("status_code", "")).upper()
            print(f"[instagram] Container status ({attempt}/{cfg.max_poll_attempts}): {code}")
            if code == "FINISHED":
                break
            if code in {"ERROR", "EXPIRED"}:
                raise RuntimeError(f"Instagram container failed: {info}")
            time.sleep(cfg.poll_interval_seconds)
        else:
            raise TimeoutError("Instagram Reel processing timed out before FINISHED status.")

        pub_resp = requests.post(
            f"{GRAPH_BASE}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": access_token},
            timeout=30,
        )
        pub_resp.raise_for_status()
        media_id = pub_resp.json().get("id", "")
        print(f"[instagram] Published Reel successfully! media_id={media_id}")
        return {"status": "uploaded", "media_id": media_id, "creation_id": creation_id}
    finally:
        if temp_asset_id is not None:
            _delete_github_asset(temp_asset_id)
