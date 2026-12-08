"""Dump channel context (top videos, trends, past titles) to data/context.json for the script writer."""
import datetime as dt
import json
import sys

from .youtube import YouTube


def main(out="data/context.json"):
    yt = YouTube()
    ctx = {"updated": dt.datetime.utcnow().isoformat() + "Z",
           "top_videos_90d": yt.my_top_videos(),
           "trending": yt.trending(),
           "past_titles": yt.my_recent_titles(),
           "channel": yt.channel_stats(),
           "recent_videos": yt.recent_video_stats()}
    with open(out, "w") as f:
        json.dump(ctx, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
