"""YouTube Shorts uploader using YouTube Data API v3 + OAuth 2.0 refresh token."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .config import YouTubePublishConfig
from .script_gen import VideoScript

YOUTUBE_UPLOAD_SCOPE = ["https://www.googleapis.com/auth/youtube.upload"]


def has_youtube_credentials() -> bool:
    return all(
        os.getenv(k, "").strip()
        for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
    )


def upload_to_youtube(
    video_path: Path,
    script: VideoScript,
    cfg: YouTubePublishConfig,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Upload a vertical video as a YouTube Short via resumable upload."""
    title = script.title.strip()
    if "#short" not in title.lower():
        title = f"{title[:90]} #Shorts"
    title = title[:100]

    hashtags_line = " ".join(script.hashtags)
    description = f"{script.description}\n\n{hashtags_line}".strip()[:5000]
    tags = list(
        dict.fromkeys(
            [t.lstrip("#") for t in cfg.default_tags]
            + [h.lstrip("#") for h in script.hashtags]
        )
    )[:20]

    payload_preview = {
        "platform": "youtube",
        "title": title,
        "privacy_status": cfg.privacy_status,
        "category_id": cfg.category_id,
        "tags": tags,
        "file": str(video_path),
    }

    if dry_run or not has_youtube_credentials():
        reason = "dry_run enabled" if dry_run else "missing YouTube OAuth env vars"
        print(f"[youtube] Skipped upload ({reason}). Would upload: {title}")
        return {"status": "skipped", "reason": reason, "preview": payload_preview}

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"].strip(),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"].strip(),
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
        scopes=YOUTUBE_UPLOAD_SCOPE,
    )
    creds.refresh(Request())

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": str(cfg.category_id),
        },
        "status": {
            "privacyStatus": cfg.privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=5 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"[youtube] Upload progress: {int(status.progress() * 100)}%")

    video_id = response.get("id", "")
    url = f"https://youtube.com/shorts/{video_id}" if video_id else ""
    print(f"[youtube] Uploaded successfully: {url}")
    return {"status": "uploaded", "video_id": video_id, "url": url}
