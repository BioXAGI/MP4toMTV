"""Read public YouTube video comment threads using the existing local OAuth connection."""
import re
from urllib.parse import urlparse, parse_qs


def video_id(value):
    value = value.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        return value
    u = urlparse(value)
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or host not in ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be", "music.youtube.com"):
        raise ValueError("Enter a valid YouTube video URL or video ID.")
    parts = u.path.strip("/").split("/")
    if host.endswith("youtu.be"):
        candidate = parts[0]
    elif u.path == "/watch":
        candidate = parse_qs(u.query).get("v", [""])[0]
    elif len(parts) >= 2 and parts[0] in ("shorts", "live", "embed"):
        candidate = parts[1]
    else:
        candidate = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate):
        raise ValueError("The URL does not contain a valid YouTube video ID.")
    return candidate


def fetch_comments(url, client_secret, token_file, page_token="", service=None):
    vid = video_id(url)
    if service is None:
        import youtube_publish as yp
        import httplib2
        from google_auth_httplib2 import AuthorizedHttp
        _, _, _, build, _ = yp._google_modules()
        creds = yp.credentials(client_secret, token_file)
        service = build("youtube", "v3", http=AuthorizedHttp(creds, http=httplib2.Http(proxy_info=None, timeout=30)), cache_discovery=False)
    kwargs = dict(part="snippet", videoId=vid, maxResults=100, order="relevance", textFormat="plainText")
    if page_token:
        kwargs["pageToken"] = page_token
    try:
        response = service.commentThreads().list(**kwargs).execute()
    except Exception as exc:
        message = str(exc)
        if "commentsDisabled" in message: raise RuntimeError("Comments are disabled for this video.") from exc
        if "quotaExceeded" in message: raise RuntimeError("YouTube API quota exceeded. Try again after the quota resets.") from exc
        if "videoNotFound" in message: raise RuntimeError("Video not found or unavailable to this account.") from exc
        raise RuntimeError("Could not load comments: " + message[:400]) from exc
    items = []
    for item in response.get("items", []):
        thread = item.get("snippet", {})
        c = thread.get("topLevelComment", {})
        s = c.get("snippet", {})
        items.append({"id": c.get("id", ""), "author": s.get("authorDisplayName", ""), "text": s.get("textDisplay", ""), "published_at": s.get("publishedAt", ""), "likes": s.get("likeCount", 0), "reply_count": thread.get("totalReplyCount", 0)})
    return {"video_id": vid, "comments": items, "next_page_token": response.get("nextPageToken", "")}
