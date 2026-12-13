"""Official Age II release feed."""

import re
from datetime import UTC, datetime
from html import unescape
from urllib.parse import urlsplit

import httpx

FEED = "https://www.ageofempires.com/wp-json/wp/v2/posts"
TITLE = re.compile(
    r"^Age of Empires II:\s*Definitive Edition\s*[-–—:]\s*"
    r"(?:(?:Minor|Wololo Map) )?(?:Update|Hotfix|Patch)\s+(\d{4,9})\s*$",
    re.IGNORECASE,
)


def official_url(url):
    parsed = urlsplit(url)
    return (
        parsed.scheme == "https"
        and parsed.netloc in {"www.ageofempires.com", "ageofempires.com"}
        and parsed.path.startswith("/news/")
    )


def discover(client, *, history=False):
    """Page the official title index, excluding previews and other AoE titles."""
    releases = {}
    for page in range(1, 21):
        response = client.get(
            FEED,
            params={
                "search": "Age of Empires II",
                "search_columns[]": "post_title",
                "per_page": 100,
                "_fields": "title,date_gmt,link",
                "page": page,
            },
        )
        response.raise_for_status()
        posts = response.json()
        if not isinstance(posts, list):
            raise TypeError("Invalid Age II news feed")
        for post in posts:
            title = unescape(post["title"]["rendered"]).strip()
            match = TITLE.match(title)
            if not match or not official_url(post["link"]):
                continue
            number = int(match.group(1))
            when = datetime.fromisoformat(post["date_gmt"])
            when = when.astimezone(UTC) if when.tzinfo else when.replace(tzinfo=UTC)
            releases.setdefault(
                number,
                {
                    "number": number,
                    "released": when.date(),
                    "started_at": when,
                    "url": post["link"],
                    "description": title,
                },
            )
        if not history or page >= int(response.headers.get("x-wp-totalpages", 1)):
            break
    else:
        raise ValueError("Age II feed page limit reached")
    if not releases:
        raise ValueError("No numbered Age II release in the official feed")
    return list(releases.values())


def fetch_releases(history=False):
    with httpx.Client(
        timeout=20, headers={"User-Agent": "aoestats.io patch monitor"}
    ) as client:
        return discover(client, history=history)
