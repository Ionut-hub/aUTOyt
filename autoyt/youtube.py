"""YouTube: auth, channel analytics, trends, upload."""
import datetime as dt
import logging
import time

import httplib2

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from . import config

log = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def credentials() -> Credentials:
    creds = Credentials(
        token=None,
        refresh_token=config.YT_REFRESH_TOKEN,
        client_id=config.YT_CLIENT_ID,
        client_secret=config.YT_CLIENT_SECRET,
        token_uri="https://oauth2.googleapis.com/token",
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return creds


class YouTube:
    def __init__(self):
        self.creds = credentials()
        self.yt = build("youtube", "v3", credentials=self.creds, cache_discovery=False)
        self.ya = build("youtubeAnalytics", "v2", credentials=self.creds, cache_discovery=False)
        ch = self.yt.channels().list(part="id,contentDetails,snippet", mine=True).execute()["items"][0]
        self.channel_id = ch["id"]
        self.uploads_playlist = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        log.info("Channel: %s (%s)", ch["snippet"]["title"], self.channel_id)

    # ------------------------------------------------------------------ data
    def my_recent_titles(self, limit=100) -> list[str]:
        titles, token = [], None
        while len(titles) < limit:
            r = self.yt.playlistItems().list(part="snippet", playlistId=self.uploads_playlist,
                                             maxResults=50, pageToken=token).execute()
            titles += [i["snippet"]["title"] for i in r.get("items", [])]
            token = r.get("nextPageToken")
            if not token:
                break
        return titles[:limit]

    def my_top_videos(self, days=90, n=15) -> list[dict]:
        """Best performing own videos (views + watch time) from YouTube Analytics."""
        end = dt.date.today()
        start = end - dt.timedelta(days=days)
        try:
            r = self.ya.reports().query(
                ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat(),
                metrics="views,estimatedMinutesWatched,averageViewPercentage,subscribersGained",
                dimensions="video", sort="-views", maxResults=n,
            ).execute()
        except HttpError as e:
            log.warning("Analytics unavailable: %s", e)
            return []
        rows = r.get("rows") or []
        if not rows:
            return []
        ids = [row[0] for row in rows]
        meta = {}
        for i in range(0, len(ids), 50):
            for it in self.yt.videos().list(part="snippet", id=",".join(ids[i:i + 50])).execute()["items"]:
                meta[it["id"]] = it["snippet"]["title"]
        out = []
        for vid, views, minutes, avp, subs in rows:
            if views <= 0:
                continue
            out.append({"title": meta.get(vid, vid), "views": int(views),
                        "minutes_watched": int(minutes), "avg_view_pct": round(avp, 1),
                        "subs_gained": int(subs)})
        return out

    def channel_stats(self) -> dict:
        st = self.yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
        out = {k: int(v) for k, v in st.items() if isinstance(v, str) and v.isdigit()}
        end = dt.date.today()
        for days in (7, 28):
            try:
                r = self.ya.reports().query(
                    ids="channel==MINE", startDate=(end - dt.timedelta(days=days)).isoformat(),
                    endDate=end.isoformat(),
                    metrics="views,estimatedMinutesWatched,averageViewDuration,subscribersGained,likes",
                ).execute()
                row = (r.get("rows") or [[0, 0, 0, 0, 0]])[0]
                out[f"last_{days}d"] = dict(zip(["views", "minutes_watched", "avg_view_duration_s",
                                                 "subs_gained", "likes"], [int(x) for x in row]))
            except HttpError as e:
                log.warning("Analytics %sd failed: %s", days, e)
        return out

    def recent_video_stats(self, n=20) -> list[dict]:
        r = self.yt.playlistItems().list(part="contentDetails", playlistId=self.uploads_playlist,
                                         maxResults=n).execute()
        ids = [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        if not ids:
            return []
        out = []
        for it in self.yt.videos().list(part="snippet,statistics,status,contentDetails",
                                        id=",".join(ids)).execute()["items"]:
            s = it["statistics"]
            out.append({"id": it["id"], "title": it["snippet"]["title"],
                        "published": it["snippet"]["publishedAt"],
                        "status": it["status"]["privacyStatus"],
                        "scheduled_for": it["status"].get("publishAt"),
                        "duration": it["contentDetails"]["duration"],
                        "views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                        "comments": int(s.get("commentCount", 0))})
        return out

    def trending(self, region="US", per_category=15) -> list[dict]:
        """Trending videos in categories that fit documentaries/stories."""
        out = []
        # 1 Film & Animation, 22 People & Blogs, 24 Entertainment, 27 Education, 28 Science & Tech
        for cat in ["27", "24", "1", "22", "28"]:
            try:
                r = self.yt.videos().list(part="snippet,statistics", chart="mostPopular",
                                          regionCode=region, videoCategoryId=cat,
                                          maxResults=per_category).execute()
            except HttpError:
                continue
            for it in r.get("items", []):
                out.append({"title": it["snippet"]["title"],
                            "views": int(it["statistics"].get("viewCount", 0))})
        # Plus documentary-style search results from the last 2 weeks, sorted by views
        since = (dt.datetime.utcnow() - dt.timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for q in ["documentary", "true story", "mystery documentary", "history documentary"]:
            try:
                r = self.yt.search().list(part="snippet", q=q, type="video", order="viewCount",
                                          publishedAfter=since, videoDuration="long",
                                          relevanceLanguage="en", maxResults=10).execute()
                out += [{"title": i["snippet"]["title"], "views": None} for i in r.get("items", [])]
            except HttpError:
                pass
        return out

    # ---------------------------------------------------------------- upload
    def upload(self, path, title, description, tags, publish_at: dt.datetime | None,
               thumbnail: str | None = None, private: bool = False) -> str:
        status = {
            "selfDeclaredMadeForKids": False,      # Audience: No, it's not made for kids
            "containsSyntheticMedia": True,        # Altered / synthetic content: Yes
            "embeddable": True,
            "publicStatsViewable": True,
            "license": "youtube",
        }
        if publish_at and publish_at > dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=20):
            status["privacyStatus"] = "private"
            status["publishAt"] = publish_at.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        else:
            status["privacyStatus"] = "public"
        if private:  # held back for review: publish.py makes it public
            status.pop("publishAt", None)
            status["privacyStatus"] = "private"
        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:4900],
                "tags": _fit_tags(tags),
                "categoryId": config.CATEGORY_ID,       # Film & Animation
                "defaultLanguage": config.LANGUAGE,     # Language: English
                "defaultAudioLanguage": config.LANGUAGE,
            },
            "status": status,
            # No age restriction and no paid promotion are YouTube's defaults:
            # we simply never set contentRating.ytRating or paid product placement.
        }
        self._fresh()  # fresh connection + token: the old one may be stale after a long render
        media = MediaFileUpload(path, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
        req = self.yt.videos().insert(part="snippet,status", body=body, media_body=media,
                                      notifySubscribers=True)
        resp, retries = None, 0
        while resp is None:
            try:
                st, resp = req.next_chunk()
                if st:
                    log.info("Upload %s: %d%%", title[:40], int(st.progress() * 100))
            except HttpError as e:
                if e.resp.status in (500, 502, 503, 504) and retries < 8:
                    retries += 1
                    time.sleep(2 ** retries)
                    continue
                raise
            except (OSError, httplib2.HttpLib2Error) as e:
                # stale keep-alive socket after a long render, timeouts, resets: resumable upload continues
                if retries < 8:
                    retries += 1
                    log.warning("Upload connection error (%s), retry %d", e, retries)
                    time.sleep(2 ** retries)
                    continue
                raise
        vid = resp["id"]
        log.info("Uploaded https://youtu.be/%s  status=%s", vid, status)
        if thumbnail:
            self.thumbnail_status = self.set_thumbnail(vid, thumbnail)
        return vid

    def _fresh(self):
        """New connection + token: after a long render the old keep-alive socket is dead (BrokenPipe)."""
        for k in range(4):
            try:
                self.__init__()
                return
            except (OSError, httplib2.HttpLib2Error) as e:
                log.warning("Reconnect failed (%s), retry %d", e, k + 1)
                time.sleep(2 ** k)
        self.__init__()

    def make_public(self, vid: str) -> str:
        self._fresh()
        cur = self.yt.videos().list(part="status", id=vid).execute()["items"]
        if not cur:
            return "not found"
        if cur[0]["status"].get("privacyStatus") == "public":
            return "already public"
        body = {"id": vid, "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
                                      "containsSyntheticMedia": True, "embeddable": True,
                                      "publicStatsViewable": True, "license": "youtube"}}
        self.yt.videos().update(part="status", body=body).execute()
        log.info("Published https://youtu.be/%s", vid)
        return "public"

    def make_private(self, vid: str = None, title: str = None) -> str:
        """Take a video down to private (nothing is deleted). By id, or by exact title among our latest uploads."""
        self._fresh()
        if not vid and title:
            r = self.yt.playlistItems().list(part="snippet", playlistId=self.uploads_playlist, maxResults=50).execute()
            vid = next((i["snippet"]["resourceId"]["videoId"] for i in r.get("items", [])
                        if i["snippet"]["title"].strip() == title.strip()), None)
        if not vid:
            log.warning("make_private: %s not found", title)
            return "not found"
        cur = self.yt.videos().list(part="status", id=vid).execute()["items"]
        if not cur:
            return "not found"
        st = dict(cur[0]["status"])
        body = {"id": vid, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                                      "containsSyntheticMedia": True, "embeddable": True,
                                      "publicStatsViewable": True, "license": "youtube"}}
        self.yt.videos().update(part="status", body=body).execute()
        log.info("Made private: https://youtu.be/%s (was %s)", vid, st.get("privacyStatus"))
        return vid

    def schedule(self, vid: str, when) -> str:
        """Private now, public automatically at `when` (YouTube publishAt)."""
        self._fresh()
        body = {"id": vid, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                                      "containsSyntheticMedia": True, "embeddable": True,
                                      "publicStatsViewable": True, "license": "youtube",
                                      "publishAt": when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")}}
        self.yt.videos().update(part="status", body=body).execute()
        log.info("Scheduled https://youtu.be/%s for %s", vid, when.isoformat())
        return "scheduled " + when.isoformat()

    def unschedule(self, vid: str):
        """Take a scheduled (not yet public) video out of the schedule: it stays private, nothing is deleted."""
        self._fresh()
        try:
            cur = self.yt.videos().list(part="status", id=vid).execute()["items"]
            if not cur:
                log.warning("unschedule: %s not found", vid)
                return
            st = cur[0]["status"]
            if st.get("privacyStatus") == "public":
                log.warning("unschedule: %s is already public, left as is", vid)
                return
            body = {"id": vid, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
                                          "embeddable": True, "publicStatsViewable": True, "license": "youtube"}}
            self.yt.videos().update(part="status", body=body).execute()
            log.info("Unscheduled %s (kept private)", vid)
        except HttpError as e:
            log.warning("unschedule %s failed: %s", vid, e)

    def set_thumbnail(self, vid: str, path: str) -> str:
        for attempt in range(3):
            try:
                self.yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(path, mimetype="image/jpeg")).execute()
                log.info("Thumbnail set for %s", vid)
                return "ok"
            except HttpError as e:
                msg = f"HTTP {e.resp.status}: {e._get_reason() if hasattr(e, '_get_reason') else e}"
                log.warning("Thumbnail failed for %s: %s", vid, msg)
                if e.resp.status in (500, 502, 503, 504):
                    time.sleep(5 * (attempt + 1))
                    continue
                return msg
            except (OSError, httplib2.HttpLib2Error) as e:
                log.warning("Thumbnail connection error: %s", e)
                self.__init__()
                time.sleep(5)
        return "failed after retries"

    def comment(self, video_id: str, text: str):
        try:
            self.yt.commentThreads().insert(part="snippet", body={"snippet": {
                "videoId": video_id,
                "topLevelComment": {"snippet": {"textOriginal": text}}}}).execute()
        except HttpError as e:
            log.warning("Comment failed (normal while video is still scheduled/private): %s", e)


def _fit_tags(tags: list[str]) -> list[str]:
    """YouTube allows max ~500 characters of tags in total."""
    out, total = [], 0
    for t in tags:
        t = t.replace("#", "").replace("<", "").replace(">", "").strip()
        if not t:
            continue
        cost = len(t) + (2 if " " in t else 0) + 1
        if total + cost > 480:
            break
        out.append(t)
        total += cost
    return out
