"""Unit tests for script parsing, caption formatting, config loading, and dry-run uploaders."""

from __future__ import annotations

from pathlib import Path

from src.config import VideoConfig, load_config
from src.script_gen import (
    Scene,
    VideoScript,
    _extract_json,
    _normalize_hashtags,
    generate_script,
)
from src.tts import (
    WordTiming,
    compute_scene_durations,
    estimate_word_timings,
    write_ass_captions,
    write_srt_captions,
)
from src.upload_instagram import upload_to_instagram
from src.upload_youtube import upload_to_youtube


def test_extract_json_handles_markdown_fences() -> None:
    raw = 'Here is your script:\n```json\n{"title": "Test #Shorts", "scenes": []}\n```'
    parsed = _extract_json(raw)
    assert parsed["title"] == "Test #Shorts"


def test_normalize_hashtags_always_includes_shorts() -> None:
    tags = _normalize_hashtags(["Science", "#Tech!", "science", "mind blown"])
    assert tags[0] == "#shorts"
    assert "#science" in tags
    assert "#tech" in tags
    assert len(tags) == len(set(tags))


def test_fallback_script_when_no_api_key() -> None:
    cfg = load_config()
    script = generate_script("Airplane ki windows gol kyu hoti hain", cfg.channel, api_key="")
    assert script.source == "fallback"
    assert len(script.scenes) >= 3
    assert "#shorts" in script.title.lower()
    assert len(script.full_narration.split()) > 20
    # Spoken narration uses Hindi Devanagari while on-screen captions stay Latin Hinglish/English
    assert any("\u0900" <= ch <= "\u097f" for ch in script.scenes[0].narration)
    assert all(not ("\u0900" <= ch <= "\u097f") for ch in script.scenes[0].display_caption)


def test_word_timings_and_caption_files(tmp_path: Path) -> None:
    text = "Hello world. This is a test!"
    timings = estimate_word_timings(text, 6.0)
    assert len(timings) == 6
    assert abs(timings[-1].end - 6.0) < 0.05

    ass_path = tmp_path / "captions.ass"
    srt_path = tmp_path / "captions.srt"
    write_ass_captions(timings, ass_path, VideoConfig(words_per_caption=3))
    write_srt_captions(timings, srt_path, words_per_caption=3)

    ass_text = ass_path.read_text(encoding="utf-8")
    srt_text = srt_path.read_text(encoding="utf-8")
    assert "Dialogue:" in ass_text
    assert "HELLO" in ass_text
    assert "-->" in srt_text
    assert "1\n" in srt_text


def test_compute_scene_durations_matches_total() -> None:
    texts = ["short hook", "this is a longer explanation scene with more words", "bye now"]
    durs = compute_scene_durations(texts, 20.0)
    assert len(durs) == 3
    assert abs(sum(durs) - 20.0) < 0.05
    assert durs[1] > durs[0]


def test_uploaders_skip_safely_in_dry_run(tmp_path: Path) -> None:
    fake_mp4 = tmp_path / "short.mp4"
    fake_mp4.write_bytes(b"mp4")
    script = VideoScript(
        topic="Test",
        title="Test Short",
        description="Desc",
        hashtags=["#shorts", "#test"],
        scenes=[Scene(narration="Hi", search_query="sky")],
    )
    cfg = load_config()
    yt = upload_to_youtube(fake_mp4, script, cfg.youtube, dry_run=True)
    ig = upload_to_instagram(fake_mp4, script, cfg.instagram, dry_run=True)
    assert yt["status"] == "skipped"
    assert ig["status"] == "skipped"
