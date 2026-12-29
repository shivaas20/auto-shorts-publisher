"""Main CLI entrypoint orchestrating script -> TTS -> visuals -> render -> YouTube/Instagram upload."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import PROJECT_ROOT, load_config
from .renderer import render_final_video
from .script_gen import generate_script, pick_topic
from .tts import synthesize_scenes_voiceover
from .upload_instagram import upload_to_instagram
from .upload_youtube import upload_to_youtube
from .visuals import fetch_scene_clips


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auto-create vertical 9:16 videos and publish to YouTube Shorts & Instagram Reels."
    )
    parser.add_argument("--topic", type=str, default=None, help="Explicit video topic.")
    parser.add_argument("--config", type=str, default=None, help="Path to config.yaml.")
    parser.add_argument("--output-dir", type=str, default=str(PROJECT_ROOT / "output"), help="Output directory.")
    parser.add_argument("--dry-run", action="store_true", help="Force dry-run mode (never upload).")
    parser.add_argument("--publish", action="store_true", help="Override DRY_RUN=true and attempt real uploads.")
    parser.add_argument("--skip-youtube", action="store_true", help="Skip YouTube upload step.")
    parser.add_argument("--skip-instagram", action="store_true", help="Skip Instagram upload step.")
    return parser.parse_args(argv)


def run_pipeline(args: argparse.Namespace) -> dict:
    cfg = load_config(args.config)
    if args.dry_run:
        dry_run = True
    elif args.publish:
        dry_run = False
    else:
        dry_run = cfg.dry_run

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.output_dir)
    run_dir = out_dir / f"run_{stamp}"
    work_dir = run_dir / "work"
    run_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    topic = pick_topic(cfg.topics_pool, args.topic)
    print(f"[pipeline] Topic: {topic}")
    print(f"[pipeline] Mode: {'DRY-RUN' if dry_run else 'LIVE PUBLISH'}")

    # 1. Script
    script = generate_script(topic, cfg.channel)
    print(f"[pipeline] Script ready ({script.source}): {script.title} ({len(script.scenes)} scenes)")

    # 2. Voiceover (Hindi) & exact-synced Hinglish/English captions
    tts = synthesize_scenes_voiceover(script.scenes, work_dir, cfg.voice, cfg.video)
    print(f"[pipeline] Voiceover ready ({tts.engine}): {tts.duration:.2f}s, {len(tts.word_timings)} caption words")

    # 3. Visuals matched to exact spoken scene durations
    scene_durations = tts.scene_durations
    clips_with_src = fetch_scene_clips(script.scenes, scene_durations, work_dir, cfg.video)
    clip_paths = [p for p, _ in clips_with_src]
    visual_sources = [s for _, s in clips_with_src]
    print(f"[pipeline] Visual clips ready: {visual_sources}")

    # 4. Render final 9:16 MP4
    video_path = run_dir / "final_short.mp4"
    render_final_video(
        scene_clips=clip_paths,
        audio_path=tts.audio_path,
        ass_path=tts.ass_path,
        output_path=video_path,
        work_dir=work_dir,
        duration=tts.duration,
        video_cfg=cfg.video,
    )
    size_mb = video_path.stat().st_size / (1024 * 1024)
    print(f"[pipeline] Rendered video: {video_path} ({size_mb:.2f} MB)")

    # 5. Publish (or dry-run preview)
    results: dict = {}
    if cfg.youtube.enabled and not args.skip_youtube:
        results["youtube"] = upload_to_youtube(video_path, script, cfg.youtube, dry_run=dry_run)
    else:
        results["youtube"] = {"status": "skipped", "reason": "disabled"}

    if cfg.instagram.enabled and not args.skip_instagram:
        results["instagram"] = upload_to_instagram(video_path, script, cfg.instagram, dry_run=dry_run)
    else:
        results["instagram"] = {"status": "skipped", "reason": "disabled"}

    manifest = {
        "timestamp_utc": stamp,
        "dry_run": dry_run,
        "video_path": str(video_path),
        "video_size_mb": round(size_mb, 3),
        "duration_seconds": round(tts.duration, 2),
        "tts_engine": tts.engine,
        "visual_sources": visual_sources,
        "script": script.to_dict(),
        "captions_srt": str(tts.srt_path),
        "captions_ass": str(tts.ass_path),
        "publish_results": results,
    }
    manifest_path = run_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[pipeline] Manifest saved: {manifest_path}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    run_pipeline(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
