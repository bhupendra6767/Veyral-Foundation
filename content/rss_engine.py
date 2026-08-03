"""
Universal RSS/Atom engine for Minecraft news sources.
Supports standard RSS 2.0 and Atom feeds.
"""
import re
import xml.etree.ElementTree as ET
from typing import List, Dict, Optional, Tuple
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")

# ── Atom namespace ──────────────────────────────────────────────────────────
_ATOM_NS = "http://www.w3.org/2005/Atom"
_CONTENT_NS = "http://purl.org/rss/1.0/modules/content/"

# ── Pre-built Minecraft source presets ─────────────────────────────────────
PRESET_SOURCES = {
    "mojang": {
        "name": "Mojang News",
        "type": "rss",
        "url":  "https://www.minecraft.net/en-us/feeds/community-content/articles.xml",
        "category": "News",
    },
    "modrinth": {
        "name": "Modrinth Blog",
        "type": "rss",
        "url":  "https://modrinth.com/blog/rss.xml",
        "category": "Mod",
    },
    "spigot": {
        "name": "SpigotMC Forums",
        "type": "rss",
        "url":  "https://www.spigotmc.org/forums/-.-7/index.rss",
        "category": "Plugin",
    },
    "papermc": {
        "name": "PaperMC Releases",
        "type": "rss",
        "url":  "https://github.com/PaperMC/Paper/releases.atom",
        "category": "Server Software",
    },
    "purpur": {
        "name": "Purpur Releases",
        "type": "rss",
        "url":  "https://github.com/PurpurMC/Purpur/releases.atom",
        "category": "Server Software",
    },
    "fabric": {
        "name": "FabricMC Updates",
        "type": "rss",
        "url":  "https://fabricmc.net/feed.xml",
        "category": "Mod",
    },
    "quilt": {
        "name": "QuiltMC Loader",
        "type": "rss",
        "url":  "https://github.com/QuiltMC/quilt-loader/releases.atom",
        "category": "Mod",
    },
    "sponge": {
        "name": "SpongePowered Forums",
        "type": "rss",
        "url":  "https://forums.spongepowered.org/latest.rss",
        "category": "Plugin",
    },
}


class FeedItem:
    """Parsed and normalised RSS/Atom feed item."""
    __slots__ = ("title", "url", "description", "image_url", "published", "author", "category_hint")

    def __init__(self, title: str, url: str, description: str = "",
                 image_url: str = "", published: str = "",
                 author: str = "", category_hint: str = ""):
        self.title        = title[:250].strip() if title else "Untitled"
        self.url          = url.strip()
        self.description  = _clean_html(description)[:1500]
        self.image_url    = image_url
        self.published    = published
        self.author       = author
        self.category_hint = category_hint


def _clean_html(text: str) -> str:
    """Strips HTML tags from text."""
    if not text:
        return ""
    text = re.sub(r'<[^>]+>', '', text)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">") \
               .replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " ")
    return re.sub(r'\s+', ' ', text).strip()


def _find_text(el: ET.Element, *tags: str, ns: str = "") -> str:
    """Tries multiple tag names, returns first non-empty text found."""
    for tag in tags:
        qualified = f"{{{ns}}}{tag}" if ns else tag
        child = el.find(qualified)
        if child is not None and child.text:
            return child.text.strip()
    return ""


def _extract_image(el: ET.Element, item_url: str) -> str:
    """Tries to find an image URL from common RSS/Atom image elements."""
    # media:thumbnail / media:content
    for media_tag in [
        "{http://search.yahoo.com/mrss/}thumbnail",
        "{http://search.yahoo.com/mrss/}content",
    ]:
        m = el.find(media_tag)
        if m is not None:
            url = m.get("url") or m.text
            if url:
                return url.strip()
    # enclosure
    enc = el.find("enclosure")
    if enc is not None and enc.get("type", "").startswith("image"):
        return enc.get("url", "")
    return ""


class RSSEngine:
    """Parses RSS 2.0 and Atom feeds into a unified list of FeedItems."""

    @staticmethod
    def parse(xml_text: str, source_name: str = "") -> List[FeedItem]:
        """Parses raw XML and returns up to 20 newest items."""
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as e:
            log.warning(f"RSS parse error for {source_name}: {e}")
            return []

        # Detect format
        tag = root.tag.lower()
        if "feed" in tag or f"{{{_ATOM_NS}}}" in root.tag:
            return RSSEngine._parse_atom(root, source_name)
        return RSSEngine._parse_rss2(root, source_name)

    @staticmethod
    def _parse_rss2(root: ET.Element, source_name: str) -> List[FeedItem]:
        items = root.findall(".//item")
        result = []
        for item in items[:20]:
            title = _find_text(item, "title")
            link  = _find_text(item, "link", "guid")
            desc  = _find_text(item, "description",
                                f"{{{_CONTENT_NS}}}encoded")
            pub   = _find_text(item, "pubDate", "dc:date")
            auth  = _find_text(item, "author", "dc:creator")
            img   = _extract_image(item, link)
            if not link:
                continue
            result.append(FeedItem(title, link, desc, img, pub, auth))
        return result

    @staticmethod
    def _parse_atom(root: ET.Element, source_name: str) -> List[FeedItem]:
        ns = _ATOM_NS
        entries = root.findall(f"{{{ns}}}entry")
        result = []
        for entry in entries[:20]:
            title = _find_text(entry, "title", ns=ns)
            # Atom links: prefer type=text/html or rel=alternate
            link = ""
            for lel in entry.findall(f"{{{ns}}}link"):
                rel  = lel.get("rel", "alternate")
                href = lel.get("href", "")
                if href and rel in ("alternate", ""):
                    link = href
                    break
            if not link:
                link = _find_text(entry, "id", ns=ns)

            content = _find_text(entry, "content", "summary", ns=ns)
            pub     = _find_text(entry, "updated", "published", ns=ns)
            auth_el = entry.find(f"{{{ns}}}author")
            auth    = _find_text(auth_el, "name", ns=ns) if auth_el is not None else ""
            img     = _extract_image(entry, link)

            if not link:
                continue
            result.append(FeedItem(title, link, content, img, pub, auth))
        return result
