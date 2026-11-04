# YouTube Shorts Auto-Creator Agent

## Setup
1. Python 3.10+ installed (check: `python --version`).
2. Install ffmpeg:
   - Windows: `winget install Gyan.FFmpeg`
   - Mac: `brew install ffmpeg`
   - Linux: `sudo apt install ffmpeg`
3. Install deps: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and fill keys.
5. Put `client_secret.json` (Google OAuth) in project root.
6. Add royalty-free mp3s to `assets/music/` (optional).

## API Keys
- Anthropic: https://console.anthropic.com -> API Keys. Set ANTHROPIC_API_KEY.
- Pexels: https://www.pexels.com/api/ -> get key. Set PEXELS_API_KEY.
- YouTube Data API v3: Google Cloud Console -> create project -> enable YouTube Data API v3 -> OAuth consent screen (External) -> add yourself as test user -> create OAuth client (Desktop app) -> download client_secret.json.

## Run
- `python main.py auth` (first time Google login)
- `python main.py dry-run`
- `python main.py run-once`
- `python main.py schedule`

## Scheduler / Cron / GitHub Actions
- APScheduler runs inside `schedule`. For cron: `0 10,18 * * * cd /path && python main.py run-once`.
- GitHub Actions: schedule workflow with cron, run `python main.py run-once`, store secrets.

## Troubleshooting
- ffmpeg missing: install per OS.
- Whisper slow first run: model downloads once.
- Quota: uploads cost ~1600 units; daily budget 10k. Tracker blocks near limit.
- Verify "contains synthetic/altered media" toggle manually in YouTube Studio.
- Font: place Noto Sans Devanagari TTF in assets/fonts/.
