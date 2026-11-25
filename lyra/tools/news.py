"""Headlines from RSS feeds (configure NEWS_FEEDS in .env)."""
import feedparser
import requests

from .. import config, store


@store.cached(900)
def get_headlines(limit: int = 12, topic: str = "") -> list[dict]:
    feeds = list(config.NEWS_FEEDS)
    if topic:
        q = requests.utils.quote(topic)
        feeds = [f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"]
    items = []
    for url in feeds:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "lyra-assistant/1.0"})
        feed = feedparser.parse(resp.content)
        for e in feed.entries[:limit]:
            items.append({
                "title": e.get("title", ""),
                "source": (e.get("source") or {}).get("title", feed.feed.get("title", "")),
                "link": e.get("link", ""),
                "published": e.get("published", ""),
            })
    return items[:limit]
