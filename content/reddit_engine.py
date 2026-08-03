"""
Reddit engine — polls subreddits via the public JSON API (no auth required).
"""
from dataclasses import dataclass
from typing import List, Optional
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")

# Pre-configured Minecraft subreddits
MINECRAFT_SUBREDDITS = [
    "Minecraft",
    "Admincraft",
    "feedthebeast",
    "MinecraftCommands",
    "MinecraftBuddies",
]

VALID_MODES = ("hot", "top", "rising", "new")


@dataclass
class RedditPost:
    post_id: str
    title: str
    url: str
    permalink: str
    subreddit: str
    author: str
    score: int
    num_comments: int
    is_self: bool
    thumbnail: str
    flair: str
    created_utc: float


class RedditEngine:
    """Parses Reddit JSON API responses into RedditPost objects."""

    @staticmethod
    def parse_listing(data: dict, subreddit: str) -> List[RedditPost]:
        posts = []
        try:
            children = data.get("data", {}).get("children", [])
        except (AttributeError, KeyError):
            return posts

        for child in children[:10]:
            try:
                p = child.get("data", {})
                post_id = p.get("id", "")
                if not post_id:
                    continue

                title   = p.get("title", "No Title")[:250]
                url     = p.get("url", "")
                perm    = "https://www.reddit.com" + p.get("permalink", "")
                author  = p.get("author", "[deleted]")
                score   = int(p.get("score", 0))
                comms   = int(p.get("num_comments", 0))
                is_self = bool(p.get("is_self", False))
                flair   = p.get("link_flair_text") or ""
                created = float(p.get("created_utc", 0))

                thumbnail = p.get("thumbnail", "")
                if thumbnail in ("self", "default", "nsfw", "spoiler", ""):
                    thumbnail = ""

                # For self posts, redirect to the permalink
                if is_self:
                    url = perm

                posts.append(RedditPost(
                    post_id=post_id,
                    title=title,
                    url=url,
                    permalink=perm,
                    subreddit=subreddit,
                    author=author,
                    score=score,
                    num_comments=comms,
                    is_self=is_self,
                    thumbnail=thumbnail,
                    flair=flair,
                    created_utc=created,
                ))
            except Exception:
                continue

        return posts
