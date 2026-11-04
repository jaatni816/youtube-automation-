import json
import logging
import os
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request

from agent.utils import load_config, get_env, ROOT

log = logging.getLogger("shorts-agent.uploader")

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
QUOTA_FILE = ROOT / "data" / "quota.json"


def _quota_today():
    import datetime
    today = datetime.date.today().isoformat()
    if QUOTA_FILE.exists():
        try:
            d = json.loads(QUOTA_FILE.read_text())
            if d.get("date") == today:
                return d.get("used", 0)
        except Exception:
            pass
    return 0


def _quota_add(amount):
    import datetime
    today = datetime.date.today().isoformat()
    used = _quota_today() + amount
    QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
    QUOTA_FILE.write_text(json.dumps({"date": today, "used": used}))


def can_upload():
    cfg = load_config()
    q = cfg["quota"]
    used = _quota_today()
    if used + q["upload_cost"] > q["block_threshold"]:
        log.error("Quota budget nearly used (%d/%d). Blocking upload.", used, q["daily_budget"])
        return False
    return True


def get_credentials():
    cfg = load_config()
    token_file = ROOT / get_env("YOUTUBE_TOKEN_FILE", cfg and "token.json")
    secrets_file = ROOT / get_env("YOUTUBE_CLIENT_SECRETS_FILE", "client_secret.json")
    creds = None
    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not secrets_file.exists():
                raise RuntimeError(f"Missing {secrets_file}. Place client_secret.json in project root.")
            flow = InstalledAppFlow.from_client_secrets_file(str(secrets_file), SCOPES)
            creds = flow.run_local_server(port=0)
        token_file.write_text(creds.to_json())
    return creds


def auth_only():
    get_credentials()
    log.info("YouTube auth complete. token.json saved.")


def upload_video(video_path, metadata):
    if not can_upload():
        raise RuntimeError("Quota budget exceeded; upload blocked.")
    cfg = load_config()
    creds = get_credentials()
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": metadata["title"],
            "description": metadata["description"],
            "tags": metadata.get("tags", []),
            "categoryId": cfg["youtube"]["category_id"],
        },
        "status": {
            "privacyStatus": cfg["youtube"]["privacy"],
            "selfDeclaredMadeForKids": cfg["youtube"].get("self_declared_made_for_kids", False),
        },
    }
    media = MediaFileUpload(video_path, chunksize=1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            log.info("Upload progress: %d%%", int(status.progress() * 100))
    _quota_add(cfg["quota"]["upload_cost"])
    log.info("Upload complete. Video id: %s", response.get("id"))
    return response.get("id")
