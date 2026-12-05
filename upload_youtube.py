"""Upload a video to YouTube with a scheduled publish time.

First run opens a browser to log into the YouTube channel; the token is then kept in token.json.
Needs client_secret.json (OAuth "Desktop app" credentials from Google Cloud Console) in this folder.

    .venv/Scripts/python.exe upload_youtube.py --login          # one-time login test
    .venv/Scripts/python.exe upload_youtube.py output/race_1.mp4 --publish-at 2026-12-06T10:00:00+03:00
"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).parent
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CLIENT_SECRET = ROOT / "client_secret.json"
TOKEN = ROOT / "token.json"


def get_service():
    creds = None
    if os.environ.get("YT_TOKEN_JSON"):  # GitHub Actions secret
        creds = Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN_JSON"]), SCOPES)
    elif TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CLIENT_SECRET.exists():
                raise SystemExit("client_secret.json not found - see README.md")
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
            creds = flow.run_local_server(port=0)
        if not os.environ.get("YT_TOKEN_JSON"):
            TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def upload(video: Path, meta: dict, publish_at: datetime | None) -> str:
    yt = get_service()
    status = {"selfDeclaredMadeForKids": False}
    if publish_at:
        status["privacyStatus"] = "private"  # required for scheduled publishing
        status["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    else:
        status["privacyStatus"] = "public"
    body = {
        "snippet": {
            "title": meta["title"][:100],
            "description": meta.get("description", ""),
            "tags": meta.get("tags", []),
            "categoryId": "24",  # Entertainment
            "defaultLanguage": "en",
        },
        "status": status,
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True,
                                                        mimetype="video/mp4"))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?")
    ap.add_argument("--publish-at", help="ISO time, e.g. 2026-12-06T10:00:00+03:00")
    ap.add_argument("--login", action="store_true")
    a = ap.parse_args()
    if a.login:
        get_service()
        print("Login OK, token saved.")
    else:
        v = Path(a.video)
        meta = json.loads(v.with_suffix(".json").read_text(encoding="utf-8"))
        when = datetime.fromisoformat(a.publish_at) if a.publish_at else None
        print("uploaded: https://youtube.com/shorts/" + upload(v, meta, when))
