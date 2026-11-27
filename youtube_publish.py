"""YouTube OAuth and resumable upload helpers for MP4MTV.

Credentials and refresh tokens remain on the local machine.  Importing this
module has no network or browser side effects.
"""
from __future__ import annotations

import json
import time
import uuid
import webbrowser
from pathlib import Path
from typing import Callable

YOUTUBE_UPLOAD_SCOPE = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def _google_modules():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError as error:
        raise RuntimeError(
            "YouTube support is not installed. Run: "
            "python -m pip install -r requirements-youtube.txt"
        ) from error
    return Request, Credentials, InstalledAppFlow, build, MediaFileUpload


def authorize(client_secret: Path, token_file: Path, authorization_url: Callable[[str], None] | None = None) -> None:
    """Run local OAuth, optionally exposing the approval URL to the caller."""
    _, _, InstalledAppFlow, _, _ = _google_modules()
    if not client_secret.exists():
        raise FileNotFoundError(
            f"YouTube OAuth client file not found: {client_secret}. "
            "Download a Desktop app OAuth client JSON and save it there."
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(client_secret), YOUTUBE_UPLOAD_SCOPE)
    flow.oauth2session.trust_env = False
    browser_name = None
    if authorization_url:
        class CallbackBrowser:
            def open(self, url, new=0, autoraise=True):
                authorization_url(url)
                return True
        browser_name = f"mp4mtv-oauth-{uuid.uuid4().hex}"
        webbrowser.register(browser_name, None, CallbackBrowser())
    credentials = flow.run_local_server(
        host="127.0.0.1", port=0, open_browser=True, browser=browser_name, prompt="consent"
    )
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(credentials.to_json(), encoding="utf-8")


def credentials(client_secret: Path, token_file: Path):
    Request, Credentials, _, _, _ = _google_modules()
    if not token_file.exists():
        raise RuntimeError("YouTube is not connected. Click CONNECT YOUTUBE first.")
    try:
        saved_scopes = set(json.loads(token_file.read_text(encoding="utf-8")).get("scopes", []))
    except (OSError, ValueError):
        saved_scopes = set()
    if not set(YOUTUBE_UPLOAD_SCOPE).issubset(saved_scopes):
        raise RuntimeError("YouTube channel scanning needs the expanded permission. Click RECONNECT YOUTUBE once, approve access, then scan again.")
    creds = Credentials.from_authorized_user_file(str(token_file), YOUTUBE_UPLOAD_SCOPE)
    if not creds.has_scopes(YOUTUBE_UPLOAD_SCOPE):
        raise RuntimeError("YouTube permissions were updated for playlist support. Click RECONNECT YOUTUBE once.")
    if creds.expired and creds.refresh_token:
        import requests
        session = requests.Session()
        session.trust_env = False
        try:
            creds.refresh(Request(session=session))
        except Exception as error:
            message = str(error)
            if "invalid_grant" in message or "expired or revoked" in message.lower():
                raise RuntimeError(
                    "YouTube authorization was expired or revoked. Click RECONNECT YOUTUBE, "
                    "approve Google access again, then retry the upload."
                ) from error
            raise
        token_file.write_text(creds.to_json(), encoding="utf-8")
    if not creds.valid:
        raise RuntimeError("YouTube authorization expired. Connect YouTube again.")
    return creds


def scan_channel(client_secret: Path, token_file: Path) -> dict:
    """Return the connected channel's upload catalog and reusable playlists."""
    _, _, _, build, _ = _google_modules()
    import httplib2
    from google_auth_httplib2 import AuthorizedHttp

    creds = credentials(client_secret, token_file)
    http = AuthorizedHttp(creds, http=httplib2.Http(proxy_info=None, timeout=120))
    service = build("youtube", "v3", http=http, cache_discovery=False)
    channel_response = service.channels().list(
        part="snippet,contentDetails", mine=True, maxResults=1
    ).execute()
    channels = channel_response.get("items", [])
    if not channels:
        raise RuntimeError("The connected Google account does not expose a YouTube channel.")
    channel = channels[0]
    uploads_id = channel["contentDetails"]["relatedPlaylists"]["uploads"]

    video_ids: list[str] = []
    page_token = None
    while True:
        page = service.playlistItems().list(
            part="contentDetails", playlistId=uploads_id, maxResults=50, pageToken=page_token
        ).execute()
        video_ids.extend(
            item.get("contentDetails", {}).get("videoId", "") for item in page.get("items", [])
        )
        page_token = page.get("nextPageToken")
        if not page_token:
            break
    video_ids = [video_id for video_id in video_ids if video_id]

    videos: list[dict] = []
    for offset in range(0, len(video_ids), 50):
        page = service.videos().list(
            part="snippet,contentDetails,status,statistics",
            id=",".join(video_ids[offset:offset + 50]), maxResults=50,
        ).execute()
        for item in page.get("items", []):
            snippet = item.get("snippet", {})
            status = item.get("status", {})
            videos.append({
                "id": item.get("id", ""),
                "title": snippet.get("title", ""),
                "description": snippet.get("description", ""),
                "tags": snippet.get("tags", []),
                "published_at": snippet.get("publishedAt", ""),
                "duration": item.get("contentDetails", {}).get("duration", "PT0S"),
                "privacy": status.get("privacyStatus", ""),
                "made_for_kids": status.get("madeForKids", False),
                "views": int(item.get("statistics", {}).get("viewCount", 0)),
            })

    playlists: list[dict] = []
    page_token = None
    while True:
        page = service.playlists().list(
            part="snippet,status,contentDetails", mine=True, maxResults=50, pageToken=page_token
        ).execute()
        playlists.extend({
            "id": item.get("id", ""),
            "title": item.get("snippet", {}).get("title", ""),
            "privacy": item.get("status", {}).get("privacyStatus", ""),
            "item_count": item.get("contentDetails", {}).get("itemCount", 0),
        } for item in page.get("items", []))
        page_token = page.get("nextPageToken")
        if not page_token:
            break
    return {
        "channel": {"id": channel.get("id", ""), "title": channel.get("snippet", {}).get("title", "")},
        "videos": videos,
        "playlists": playlists,
    }


def organize_playlists(client_secret: Path, token_file: Path, groups: list[dict]) -> dict:
    """Create/reuse playlists and add missing videos without deleting anything."""
    _, _, _, build, _ = _google_modules()
    import httplib2
    from google_auth_httplib2 import AuthorizedHttp

    creds = credentials(client_secret, token_file)
    service = build(
        "youtube", "v3",
        http=AuthorizedHttp(creds, http=httplib2.Http(proxy_info=None, timeout=120)),
        cache_discovery=False,
    )

    def execute_with_playlist_retry(request_factory, attempts: int = 6):
        """Retry playlist propagation, throttling and temporary service outages."""
        delays = (0, 5, 15, 30, 60, 90)
        for attempt in range(attempts):
            if delays[attempt]:
                time.sleep(delays[attempt])
            try:
                return request_factory().execute()
            except Exception as error:
                message = str(error)
                transient_not_found = "playlistNotFound" in message or "playlistId parameter cannot be found" in message
                status = getattr(getattr(error, "resp", None), "status", None)
                transient_service = status in {409, 429, 500, 502, 503, 504} or any(token in message for token in (
                    "SERVICE_UNAVAILABLE", "backendError", "internalError", "rateLimitExceeded", "The operation was aborted",
                ))
                if not (transient_not_found or transient_service) or attempt == attempts - 1:
                    raise
    existing_playlists: dict[str, dict] = {}
    page_token = None
    while True:
        page = service.playlists().list(part="snippet,status", mine=True, maxResults=50, pageToken=page_token).execute()
        for item in page.get("items", []):
            existing_playlists[item.get("snippet", {}).get("title", "").casefold()] = item
        page_token = page.get("nextPageToken")
        if not page_token:
            break

    results = []
    for group in groups[:12]:
        title = str(group.get("title", "")).strip()[:150]
        video_ids = list(dict.fromkeys(str(value).strip() for value in group.get("video_ids", []) if str(value).strip()))[:200]
        if not title or not video_ids:
            continue
        requested_privacy = str(group.get("privacy", "private"))
        if requested_privacy not in {"private", "unlisted", "public"}:
            requested_privacy = "private"
        playlist = existing_playlists.get(title.casefold())
        created = False
        privacy_updated = False
        if not playlist:
            playlist = service.playlists().insert(
                part="snippet,status",
                body={
                    "snippet": {
                        "title": title,
                        "description": str(group.get("description", "Music playlist organized by MP4MTV."))[:5000],
                    },
                    "status": {"privacyStatus": requested_privacy},
                },
            ).execute()
            existing_playlists[title.casefold()] = playlist
            created = True
        else:
            current_privacy = playlist.get("status", {}).get("privacyStatus", "private")
            if current_privacy != requested_privacy:
                playlist = service.playlists().update(
                    part="snippet,status",
                    body={
                        "id": playlist["id"],
                        "snippet": {
                            "title": playlist.get("snippet", {}).get("title", title),
                            "description": playlist.get("snippet", {}).get("description", ""),
                        },
                        "status": {"privacyStatus": requested_privacy},
                    },
                ).execute()
                existing_playlists[title.casefold()] = playlist
                privacy_updated = True
        playlist_id = playlist["id"]
        current_ids: set[str] = set()
        page_token = None
        while True:
            page = execute_with_playlist_retry(lambda: service.playlistItems().list(
                part="contentDetails", playlistId=playlist_id, maxResults=50, pageToken=page_token
            ))
            current_ids.update(item.get("contentDetails", {}).get("videoId", "") for item in page.get("items", []))
            page_token = page.get("nextPageToken")
            if not page_token:
                break
        added = 0
        skipped = 0
        for video_id in video_ids:
            if video_id in current_ids:
                skipped += 1
                continue
            execute_with_playlist_retry(lambda: service.playlistItems().insert(
                part="snippet",
                body={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
            ))
            current_ids.add(video_id)
            added += 1
        results.append({
            "title": title, "playlist_id": playlist_id,
            "url": f"https://www.youtube.com/playlist?list={playlist_id}",
            "created": created, "added": added, "already_present": skipped,
            "privacy": requested_privacy, "privacy_updated": privacy_updated,
            "item_count": len(current_ids),
        })
    return {"results": results, "deleted": 0}


def set_video_thumbnail(client_secret: Path, token_file: Path, video_id: str, thumbnail: Path) -> dict:
    """Replace the thumbnail of an existing video without uploading it again."""
    _, _, _, build, MediaFileUpload = _google_modules()
    import httplib2
    from google_auth_httplib2 import AuthorizedHttp

    if not thumbnail.is_file():
        raise FileNotFoundError(f"Thumbnail not found: {thumbnail}")
    creds = credentials(client_secret, token_file)
    service = build(
        "youtube", "v3",
        http=AuthorizedHttp(creds, http=httplib2.Http(proxy_info=None, timeout=120)),
        cache_discovery=False,
    )
    response = service.thumbnails().set(
        videoId=video_id,
        media_body=MediaFileUpload(str(thumbnail), mimetype="image/jpeg", resumable=False),
    ).execute()
    return {"video_id": video_id, "thumbnail": str(thumbnail), "response": response}


def upload_video(
    video: Path,
    thumbnail: Path | None,
    title: str,
    description: str,
    tags: list[str] | None,
    playlist_name: str,
    privacy: str,
    client_secret: Path,
    token_file: Path,
    progress: Callable[[int], None] | None = None,
) -> dict:
    """Upload one local video with a resumable YouTube Data API request."""
    if privacy not in {"private", "unlisted", "public"}:
        raise ValueError("Privacy must be private, unlisted, or public.")
    if not video.exists() or not video.is_file():
        raise FileNotFoundError(f"Finished video not found: {video}")
    _, _, _, build, MediaFileUpload = _google_modules()
    import httplib2
    from google_auth_httplib2 import AuthorizedHttp
    creds = credentials(client_secret, token_file)
    # Do not inherit an obsolete system proxy (a frequent local Windows failure
    # mode in this app). OAuth/upload traffic connects directly unless Google
    # client configuration explicitly changes this implementation.
    transport = httplib2.Http(proxy_info=None, timeout=120)
    # A resumable YouTube upload uses HTTP 308 as "Resume Incomplete" and
    # returns a Range header, not a redirect Location. httplib2 includes 308
    # in its redirect set and otherwise raises RedirectMissingLocation before
    # google-api-python-client can process the next chunk.
    transport.redirect_codes = frozenset(code for code in transport.redirect_codes if code != 308)
    http = AuthorizedHttp(creds, http=transport)
    service = build("youtube", "v3", http=http, cache_discovery=False)

    def is_transient_youtube_error(error: Exception) -> bool:
        """Recognize retryable API failures without depending on one client version."""
        status = getattr(getattr(error, "resp", None), "status", None)
        message = str(error)
        return status in {409, 429, 500, 502, 503, 504} or any(token in message for token in (
            "SERVICE_UNAVAILABLE", "backendError", "internalError", "rateLimitExceeded",
            "The operation was aborted", "temporarily unavailable",
        ))

    def video_is_in_playlist(playlist_id: str, video_id: str) -> bool:
        page_token = None
        while True:
            page = service.playlistItems().list(
                part="contentDetails", playlistId=playlist_id, maxResults=50, pageToken=page_token
            ).execute()
            if any(item.get("contentDetails", {}).get("videoId") == video_id for item in page.get("items", [])):
                return True
            page_token = page.get("nextPageToken")
            if not page_token:
                return False
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = service.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": (tags or [])[:25],
                "categoryId": "10",
            },
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
        },
        media_body=media,
    )
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status and progress:
            progress(max(0, min(99, round(status.progress() * 100))))
    video_id = response["id"]
    result = {"video_id": video_id, "url": f"https://youtu.be/{video_id}", "privacy": privacy}
    if thumbnail and thumbnail.exists():
        try:
            thumbnail_media = MediaFileUpload(str(thumbnail), mimetype="image/jpeg", resumable=False)
            service.thumbnails().set(videoId=video_id, media_body=thumbnail_media).execute()
            result.update(thumbnail_uploaded=True, thumbnail=str(thumbnail))
        except Exception as error:
            # The video has already uploaded successfully. Keep that success and
            # report thumbnail failure independently (for example, a channel
            # that is not yet eligible for custom thumbnails).
            result.update(thumbnail_uploaded=False, thumbnail_error=str(error))
    playlist_name = playlist_name.strip()[:150]
    if playlist_name:
        try:
            playlist_id = ""
            page_token = None
            while True:
                listed = service.playlists().list(
                    part="snippet", mine=True, maxResults=50, pageToken=page_token
                ).execute()
                match = next(
                    (item for item in listed.get("items", []) if item.get("snippet", {}).get("title", "").casefold() == playlist_name.casefold()),
                    None,
                )
                if match:
                    playlist_id = match["id"]
                    break
                page_token = listed.get("nextPageToken")
                if not page_token:
                    break
            created = False
            if not playlist_id:
                playlist = service.playlists().insert(
                    part="snippet,status",
                    body={
                        "snippet": {"title": playlist_name, "description": "Music videos uploaded from MP4MTV."},
                        "status": {"privacyStatus": "private"},
                    },
                ).execute()
                playlist_id = playlist["id"]
                created = True

            retry_delays = (0, 5, 15, 30, 60)
            playlist_error = None
            for attempt, delay in enumerate(retry_delays, start=1):
                if delay:
                    time.sleep(delay)
                try:
                    if video_is_in_playlist(playlist_id, video_id):
                        playlist_error = None
                        break
                    service.playlistItems().insert(
                        part="snippet",
                        body={
                            "snippet": {
                                "playlistId": playlist_id,
                                "resourceId": {"kind": "youtube#video", "videoId": video_id},
                            }
                        },
                    ).execute()
                    playlist_error = None
                    break
                except Exception as error:
                    playlist_error = error
                    if not is_transient_youtube_error(error) or attempt == len(retry_delays):
                        break
                    # An insert response can fail after YouTube committed it. The
                    # next attempt checks membership first to prevent duplicates.

            result.update(
                playlist=playlist_name,
                playlist_id=playlist_id,
                playlist_url=f"https://www.youtube.com/playlist?list={playlist_id}",
                playlist_created=created,
                playlist_attempts=attempt,
            )
            if playlist_error:
                result.update(playlist_added=False, playlist_error=str(playlist_error))
            else:
                result.update(playlist_added=True)
        except Exception as error:
            # The expensive video upload already succeeded. A playlist outage
            # must not turn that success into a failed job or invite a duplicate.
            result.update(playlist=playlist_name, playlist_added=False, playlist_error=str(error))
    if progress:
        progress(100)
    return result


def update_video_metadata(client_secret: Path, token_file: Path, video_id: str, title: str, description: str, tags: list[str]) -> dict:
    """Replace title, description and tags of an existing video; other snippet fields (category, language) are kept."""
    _, _, _, build, _ = _google_modules()
    import httplib2
    from google_auth_httplib2 import AuthorizedHttp

    creds = credentials(client_secret, token_file)
    service = build("youtube", "v3", http=AuthorizedHttp(creds, http=httplib2.Http(proxy_info=None, timeout=120)), cache_discovery=False)
    items = service.videos().list(part="snippet", id=video_id).execute().get("items", [])
    if not items:
        raise ValueError(f"Video not found on this channel: {video_id}")
    snippet = items[0]["snippet"]
    before = {"title": snippet.get("title"), "description": snippet.get("description"), "tags": snippet.get("tags", [])}
    body = {k: v for k, v in snippet.items() if k in ("categoryId", "defaultLanguage", "defaultAudioLanguage")}
    body.update(title=title[:100], description=description[:5000], tags=tags)
    body.setdefault("categoryId", "10")
    response = service.videos().update(part="snippet", body={"id": video_id, "snippet": body}).execute()
    return {"video_id": video_id, "before": before, "after": response.get("snippet", {})}
