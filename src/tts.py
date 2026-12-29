"""Text-to-speech synthesis supporting per-scene Hindi narration synced with Hinglish/English captions."""

from __future__ import annotations

import asyncio
import math
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .config import VideoConfig, VoiceConfig
from .script_gen import Scene


@dataclass
class WordTiming:
    text: str
    start: float  # seconds
    end: float    # seconds


@dataclass
class TTSResult:
    audio_path: Path
    ass_path: Path
    srt_path: Path
    duration: float
    word_timings: list[WordTiming]
    engine: str
    scene_durations: list[float] = field(default_factory=list)


def _format_ass_time(seconds: float) -> str:
    total_cs = max(0, int(round(seconds * 100)))
    h = total_cs // 360000
    m = (total_cs % 360000) // 6000
    s = (total_cs % 6000) // 100
    cs = total_cs % 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _format_srt_time(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    h = total_ms // 3600000
    m = (total_ms % 3600000) // 60000
    s = (total_ms % 60000) // 1000
    ms = total_ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def probe_duration(media_path: Path) -> float:
    """Return media duration in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def estimate_word_timings(text: str, total_duration: float, offset: float = 0.0) -> list[WordTiming]:
    """Proportional word-timing helper placed inside [offset, offset + total_duration]."""
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    weights = [max(2, len(w.strip(".,!?;:"))) for w in words]
    total_weight = float(sum(weights))
    cursor = 0.0
    timings: list[WordTiming] = []
    for word, weight in zip(words, weights):
        dur = max(0.10, (weight / total_weight) * max(total_duration, 0.4))
        timings.append(WordTiming(text=word, start=cursor, end=cursor + dur))
        cursor += dur
    if timings and cursor > 0:
        scale = total_duration / cursor
        for t in timings:
            t.start = offset + t.start * scale
            t.end = offset + t.end * scale
    return timings


async def _synthesize_edge_tts(
    text: str,
    audio_path: Path,
    voice_cfg: VoiceConfig,
) -> list[WordTiming]:
    import edge_tts

    kwargs = {
        "text": text,
        "voice": voice_cfg.name,
        "rate": voice_cfg.rate,
        "pitch": voice_cfg.pitch,
    }
    try:
        communicator = edge_tts.Communicate(**kwargs, boundary="WordBoundary")
    except TypeError:
        communicator = edge_tts.Communicate(**kwargs)

    timings: list[WordTiming] = []
    with audio_path.open("wb") as audio_file:
        async for chunk in communicator.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_file.write(chunk["data"])
            elif ctype == "WordBoundary":
                start = chunk["offset"] / 10_000_000.0
                dur = chunk["duration"] / 10_000_000.0
                word = str(chunk.get("text", "")).strip()
                if word:
                    timings.append(WordTiming(text=word, start=start, end=start + max(dur, 0.08)))
    return timings


def _synthesize_espeak(text: str, audio_path: Path, lang: str = "hi") -> None:
    """Offline fallback using espeak-ng (supports Hindi `hi` and English `en-us`)."""
    wav_path = audio_path.with_suffix(".wav")
    if shutil.which("espeak-ng"):
        speed = "150" if lang.startswith("hi") else "165"
        subprocess.run(
            ["espeak-ng", "-s", speed, "-v", lang, "-w", str(wav_path), text],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(wav_path), "-ar", "44100", "-ac", "2", "-b:a", "128k", str(audio_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wav_path.unlink(missing_ok=True)
    else:
        est_sec = max(2.5, len(text.split()) / 2.4)
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-t", f"{est_sec:.2f}",
                "-b:a", "128k",
                str(audio_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def _normalize_audio_segment(src: Path, dest: Path) -> None:
    """Normalize sample rate/channels so scene audio concatenates glitch-free."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(src),
            "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "128k",
            str(dest),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _concat_audio_files(audio_files: list[Path], out_path: Path, work_dir: Path) -> None:
    list_file = work_dir / "audio_concat.txt"
    list_file.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in audio_files) + "\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "128k",
            str(out_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _group_words(timings: list[WordTiming], words_per_caption: int) -> list[list[WordTiming]]:
    size = max(1, words_per_caption)
    groups: list[list[WordTiming]] = []
    current: list[WordTiming] = []
    for wt in timings:
        current.append(wt)
        ends_sentence = wt.text.endswith((".", "!", "?", "।"))
        if len(current) >= size or ends_sentence:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def write_ass_captions(
    timings: list[WordTiming],
    ass_path: Path,
    video_cfg: VideoConfig,
) -> None:
    """Write punchy bold ASS subtitles with per-word highlight pop."""
    header = f"""[Script Info]
Title: Auto Shorts Captions
ScriptType: v4.00+
PlayResX: {video_cfg.width}
PlayResY: {video_cfg.height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{video_cfg.font_name},{video_cfg.font_size},{video_cfg.primary_color},{video_cfg.highlight_color},{video_cfg.outline_color},&H90000000,-1,0,0,0,100,100,1,0,1,7,3,2,70,70,{video_cfg.caption_margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    groups = _group_words(timings, video_cfg.words_per_caption)
    lines: list[str] = [header.rstrip()]

    for group in groups:
        group_end = group[-1].end
        for idx, active in enumerate(group):
            seg_start = active.start
            seg_end = group[idx + 1].start if idx + 1 < len(group) else group_end
            if seg_end <= seg_start:
                seg_end = seg_start + 0.12
            parts = []
            for j, wt in enumerate(group):
                safe = _escape_ass(wt.text.upper())
                if j == idx:
                    parts.append(
                        f"{{\\c{video_cfg.highlight_color}\\fscx108\\fscy108}}{safe}"
                        f"{{\\c{video_cfg.primary_color}\\fscx100\\fscy100}}"
                    )
                else:
                    parts.append(safe)
            text = " ".join(parts)
            lines.append(
                f"Dialogue: 0,{_format_ass_time(seg_start)},{_format_ass_time(seg_end)},Default,,0,0,0,,{text}"
            )

    ass_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_srt_captions(
    timings: list[WordTiming],
    srt_path: Path,
    words_per_caption: int,
) -> None:
    groups = _group_words(timings, words_per_caption)
    blocks: list[str] = []
    for idx, group in enumerate(groups, start=1):
        start = _format_srt_time(group[0].start)
        end = _format_srt_time(max(group[-1].end, group[0].start + 0.25))
        text = " ".join(w.text for w in group)
        blocks.append(f"{idx}\n{start} --> {end}\n{text}\n")
    srt_path.write_text("\n".join(blocks), encoding="utf-8")


def compute_scene_durations(scene_texts: list[str], total_duration: float) -> list[float]:
    """Split total audio duration across scenes proportionally to word count."""
    counts = [max(1, len(t.split())) for t in scene_texts]
    total = float(sum(counts))
    durations = [max(1.5, (c / total) * total_duration) for c in counts]
    scale = total_duration / sum(durations)
    return [round(d * scale, 3) for d in durations]


def synthesize_scenes_voiceover(
    scenes: list[Scene],
    work_dir: Path,
    voice_cfg: VoiceConfig,
    video_cfg: VideoConfig,
) -> TTSResult:
    """Synthesize each scene's spoken Hindi narration and align Hinglish/English captions exactly."""
    work_dir.mkdir(parents=True, exist_ok=True)
    seg_dir = work_dir / "audio_scenes"
    seg_dir.mkdir(parents=True, exist_ok=True)

    audio_path = work_dir / "voiceover.mp3"
    ass_path = work_dir / "captions.ass"
    srt_path = work_dir / "captions.srt"

    seg_files: list[Path] = []
    scene_durations: list[float] = []
    all_timings: list[WordTiming] = []
    engines_used: set[str] = set()
    cursor = 0.0
    edge_failed = False

    for idx, scene in enumerate(scenes):
        raw_seg = seg_dir / f"raw_{idx:02d}.mp3"
        norm_seg = seg_dir / f"seg_{idx:02d}.mp3"
        spoken = scene.narration.strip()
        caption_text = scene.display_caption

        seg_word_timings: list[WordTiming] = []
        used_engine = "edge-tts"
        if not edge_failed:
            try:
                seg_word_timings = asyncio.run(_synthesize_edge_tts(spoken, raw_seg, voice_cfg))
                if not raw_seg.exists() or raw_seg.stat().st_size < 1024:
                    raise RuntimeError("Edge-TTS produced empty audio")
            except Exception as exc:
                print(f"[tts] Edge-TTS unavailable ({exc}); falling back to espeak-ng ({voice_cfg.fallback_lang}).")
                edge_failed = True
                used_engine = f"espeak-ng:{voice_cfg.fallback_lang}"
                _synthesize_espeak(spoken, raw_seg, lang=voice_cfg.fallback_lang)
        else:
            used_engine = f"espeak-ng:{voice_cfg.fallback_lang}"
            _synthesize_espeak(spoken, raw_seg, lang=voice_cfg.fallback_lang)

        engines_used.add(used_engine)
        _normalize_audio_segment(raw_seg, norm_seg)
        dur = probe_duration(norm_seg)
        seg_files.append(norm_seg)
        scene_durations.append(round(dur, 3))

        # Use Edge-TTS word timings only when spoken text matches caption text;
        # otherwise (Hindi audio + Hinglish/English captions), align caption words across exact scene duration!
        same_text = caption_text.strip().lower() == spoken.strip().lower()
        if same_text and len(seg_word_timings) >= max(1, math.floor(len(spoken.split()) * 0.5)):
            for wt in seg_word_timings:
                all_timings.append(WordTiming(text=wt.text, start=cursor + wt.start, end=cursor + wt.end))
        else:
            all_timings.extend(estimate_word_timings(caption_text, dur, offset=cursor))

        cursor += dur

    _concat_audio_files(seg_files, audio_path, work_dir)
    total_duration = probe_duration(audio_path)

    if total_duration > video_cfg.max_duration_seconds:
        print(
            f"[tts] Warning: audio is {total_duration:.1f}s (exceeds {video_cfg.max_duration_seconds}s max)."
        )

    write_ass_captions(all_timings, ass_path, video_cfg)
    write_srt_captions(all_timings, srt_path, video_cfg.words_per_caption)

    return TTSResult(
        audio_path=audio_path,
        ass_path=ass_path,
        srt_path=srt_path,
        duration=total_duration,
        word_timings=all_timings,
        engine="+".join(sorted(engines_used)),
        scene_durations=scene_durations,
    )


def synthesize_voiceover(
    text: str,
    work_dir: Path,
    voice_cfg: VoiceConfig,
    video_cfg: VideoConfig,
) -> TTSResult:
    """Single-block helper retained for convenience."""
    return synthesize_scenes_voiceover(
        [Scene(narration=text, caption=text, search_query="")],
        work_dir,
        voice_cfg,
        video_cfg,
    )
