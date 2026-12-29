"""FFmpeg compositor producing 1080x1920 H.264/AAC MP4 ready for YouTube Shorts & Instagram Reels."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .config import PROJECT_ROOT, VideoConfig


def render_final_video(
    scene_clips: list[Path],
    audio_path: Path,
    ass_path: Path,
    output_path: Path,
    work_dir: Path,
    duration: float,
    video_cfg: VideoConfig,
) -> Path:
    """Concatenate normalized scene clips, overlay progress bar, mix audio, burn ASS captions."""
    if not scene_clips:
        raise ValueError("Cannot render video with no scene clips")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    concat_list = work_dir / "concat.txt"
    concat_lines = [f"file '{clip.resolve()}'" for clip in scene_clips]
    concat_list.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    # Ensure ASS file sits inside work_dir so FFmpeg filter uses a clean relative filename
    local_ass = work_dir / "captions.ass"
    if ass_path.resolve() != local_ass.resolve():
        shutil.copy2(ass_path, local_ass)

    bg_music = PROJECT_ROOT / video_cfg.bg_music_path
    has_music = bg_music.exists() and bg_music.stat().st_size > 1024

    cmd: list[str] = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_list.resolve()),
        "-i", str(audio_path.resolve()),
        "-f", "lavfi", "-i", f"color=c=#3ce6ff:s={video_cfg.width}x10:d={duration:.3f}",
    ]

    if has_music:
        cmd.extend(["-stream_loop", "-1", "-i", str(bg_music.resolve())])

    # Subtle animated top progress bar + burned-in ASS captions
    safe_dur = max(duration, 1.0)
    filter_parts = [
        f"[0:v][2:v]overlay=x='-W+(W*t/{safe_dur:.3f})':y=0:shortest=1[vbar]",
        f"[vbar]ass=captions.ass[vout]",
    ]

    if has_music:
        fade_start = max(0.0, safe_dur - 1.5)
        filter_parts.append(
            f"[3:a]volume={video_cfg.bg_music_volume:.2f},"
            f"afade=t=out:st={fade_start:.2f}:d=1.5[bg]"
        )
        filter_parts.append(
            "[1:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        audio_map = "[aout]"
    else:
        audio_map = "1:a"

    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        "-map", audio_map,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-r", str(video_cfg.fps),
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-ac", "2",
        "-movflags", "+faststart",
        str(output_path.resolve()),
    ])

    result = subprocess.run(cmd, cwd=work_dir, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed:\n{result.stderr[-2000:]}")
    return output_path
