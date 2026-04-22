import os
from typing import Iterator
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import pickle

SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]


def get_api_service(api_key: str):
    return build("youtube", "v3", developerKey=api_key)


def get_oauth_service(credentials_file: str = "credentials.json", token_file: str = "token.json"):
    creds = None
    if os.path.exists(token_file):
        with open(token_file, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(credentials_file):
                raise FileNotFoundError(
                    f"OAuth credentials file not found: {credentials_file}\n"
                    "Download it from Google Cloud Console → Credentials → OAuth 2.0 Client ID (Desktop)."
                )
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_file, "wb") as f:
            pickle.dump(creds, f)

    return build("youtube", "v3", credentials=creds)


def get_channel_id(service, handle: str) -> str:
    # Strip leading @ for display but use it for forHandle lookup
    clean = handle.lstrip("@")

    # Try forHandle (works for @-prefixed handles on newer channels)
    try:
        resp = service.channels().list(part="id", forHandle=handle if handle.startswith("@") else f"@{handle}").execute()
        items = resp.get("items", [])
        if items:
            return items[0]["id"]
    except HttpError:
        pass

    # Fall back to forUsername (legacy usernames)
    try:
        resp = service.channels().list(part="id", forUsername=clean).execute()
        items = resp.get("items", [])
        if items:
            return items[0]["id"]
    except HttpError:
        pass

    # Last resort: search
    resp = service.search().list(part="snippet", q=clean, type="channel", maxResults=1).execute()
    items = resp.get("items", [])
    if not items:
        raise ValueError(
            f"Channel not found: {handle}\n"
            "Try with @ prefix (e.g. @mkbhd) or check the exact username."
        )
    return items[0]["snippet"]["channelId"]


def iter_all_videos(service, channel_id: str) -> Iterator[dict]:
    # Get uploads playlist ID
    resp = service.channels().list(part="contentDetails", id=channel_id).execute()
    items = resp.get("items", [])
    if not items:
        raise ValueError(f"No channel found for ID: {channel_id}")
    uploads_playlist = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]

    next_page_token = None
    while True:
        kwargs = dict(part="snippet", playlistId=uploads_playlist, maxResults=50)
        if next_page_token:
            kwargs["pageToken"] = next_page_token

        resp = service.playlistItems().list(**kwargs).execute()
        for item in resp.get("items", []):
            snippet = item["snippet"]
            resource = snippet["resourceId"]
            if resource["kind"] != "youtube#video":
                continue
            yield {
                "video_id": resource["videoId"],
                "title": snippet["title"],
                "published_at": snippet["publishedAt"],
            }

        next_page_token = resp.get("nextPageToken")
        if not next_page_token:
            break


def update_video_metadata(service, video_id: str, title: str, description: str) -> None:
    # Fetch current snippet to preserve required fields like categoryId
    resp = service.videos().list(part="snippet", id=video_id).execute()
    items = resp.get("items", [])
    if not items:
        raise ValueError(f"Video not found for update: {video_id}")

    snippet = items[0]["snippet"]
    snippet["title"] = title
    snippet["description"] = description

    service.videos().update(
        part="snippet",
        body={"id": video_id, "snippet": snippet},
    ).execute()
