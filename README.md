# Auto Shorts & Reels Publisher (Hindi Audio + Hinglish/English Captions)

Automated Python pipeline that creates **1080×1920 (9:16) vertical videos** with:
- **Spoken Voiceover:** Natural **Hindi** (`hi-IN-MadhurNeural` / `hi-IN-SwaraNeural` via Edge-TTS, with `espeak-ng:hi` offline fallback)
- **Written Captions / Title / Description:** Crisp **Hinglish or English** (Latin script, word-highlighted karaoke ASS subtitles synced exactly per scene)
- **Visuals:** **Pexels** HD portrait stock videos/photos (with animated dark-gradient bokeh fallback scenes)
- **Auto Publishing:** **YouTube Shorts** (Data API v3) + **Instagram Reels** (Graph API v21.0) on a daily **GitHub Actions** schedule

Works **immediately with zero API keys** in dry-run mode so you can verify output right away.

---

## Quick Start (Local Dry Run)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Requires ffmpeg (Ubuntu: sudo apt install ffmpeg espeak-ng | macOS: brew install ffmpeg)
python -m src.main --dry-run
```

Output lands in `output/run_<timestamp>/`:
- `final_short.mp4` — 1080×1920 H.264/AAC video with progress bar & burned-in Hinglish/English captions
- `manifest.json` — script, metadata, duration, and upload preview/result
- `work/captions.srt` & `work/captions.ass` — generated subtitles

Optional: drop any royalty-free track at `assets/bg_music.mp3` and it will automatically loop, mix gently under the Hindi voiceover, and fade out at the end.

---

## Free / Low-Cost Stack

| Step | Default Service | Fallback (zero-key) |
|------|----------------|---------------------|
| Script | **Gemini API** (`gemini-2.5-flash`, free tier) | Built-in Hindi + Hinglish scripts |
| Voiceover | **Edge-TTS** (`hi-IN-MadhurNeural` / `hi-IN-SwaraNeural`) | `espeak-ng -v hi` |
| Visuals | **Pexels API** (free HD portrait videos/photos) | Animated dark-gradient bokeh scenes |
| Video Render | **FFmpeg** (1080×1920, 30fps, ASS karaoke captions) | — |
| Publishing | **YouTube Data API v3** + **Instagram Graph API v21.0** | Dry-run preview in `manifest.json` |
| Scheduling | **GitHub Actions** (daily cron + manual run) | — |

---

## Setting Up API Keys & GitHub Secrets

Go to **GitHub Repo → Settings → Secrets and variables → Actions** and add the following secrets (for local runs, copy `.env.example` to `.env`):

### 1. Gemini API Key *(optional, free tier — unlimited fresh Hindi/Hinglish scripts)*
1. Visit Google AI Studio (`aistudio.google.com`) and create an API key.
2. Add secret `GEMINI_API_KEY`.

### 2. Pexels API Key *(optional, free tier — real HD vertical stock footage)*
1. Sign up at `pexels.com/api` and copy your API key.
2. Add secret `PEXELS_API_KEY`.

### 3. YouTube Data API v3 *(required for YouTube Shorts upload)*
1. Open Google Cloud Console → create a project → enable **YouTube Data API v3**.
2. Configure OAuth consent screen (**External**, add your Google account under **Test users**).
3. Create an **OAuth 2.0 Client ID** → Application type: **Desktop app** → download `client_secret.json`.
4. Run once on your computer:
   ```bash
   python scripts/get_youtube_token.py client_secret.json
   ```
5. Save these 3 GitHub Secrets:
   - `YOUTUBE_CLIENT_ID`
   - `YOUTUBE_CLIENT_SECRET`
   - `YOUTUBE_REFRESH_TOKEN`
6. Recommended: leave repository **Variable** `YOUTUBE_PRIVACY_STATUS` = `private` until you verify your first test upload, then change it to `public`.

### 4. Instagram Graph API *(required for Instagram Reels upload)*
Instagram publishing requires a **Creator or Business IG account** linked to a **Facebook Page**.
1. In Meta for Developers, create an app and add Instagram / Facebook Login.
2. Generate a long-lived access token with permissions:
   - `instagram_basic`
   - `instagram_content_publish`
   - `pages_show_list`
   - `pages_read_engagement`
3. Find your numeric Instagram Business/Creator Account ID (`INSTAGRAM_USER_ID`).
4. Save these 2 GitHub Secrets:
   - `INSTAGRAM_ACCESS_TOKEN`
   - `INSTAGRAM_USER_ID`

#### Public Video URL Hosting for Instagram
- **Public GitHub Repo (zero setup):** Automatically uploads the MP4 to a temporary `auto-reels-temp` pre-release asset, posts the Reel, and immediately deletes the asset.
- **Private Repo:** Add free-tier Cloudinary secrets (`CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`).

### 5. Turn On Live Auto-Posting
Under **Settings → Secrets and variables → Actions → Variables**:
- Set `DRY_RUN` = `false`
- Set `YOUTUBE_PRIVACY_STATUS` = `public` (or keep `private` first to review)

Then run manually via **Actions → Auto Create & Post Shorts/Reels → Run workflow** (or let the daily schedule at **12:30 UTC / 6:00 PM IST** run automatically).

---

## Customizing Your Channel

Edit `config.yaml`:
- `voice.name` — `"hi-IN-MadhurNeural"` (male) or `"hi-IN-SwaraNeural"` (female)
- `topics_pool` — Hindi/Hinglish topic list rotated daily
- `video.font_size`, `video.highlight_color`, `video.words_per_caption`
- `publishing.youtube.privacy_status`, `publishing.instagram.share_to_feed`
