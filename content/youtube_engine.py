"""
YouTube engine — polls channel RSS feeds (no API key required).
YouTube exposes an Atom feed at:
  https://www.youtube.com/feeds/videos.xml?channel_id=<CHANNEL_ID>
"""
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Optional
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")

_YT_NS   = "http://www.youtube.com/xml/schemas/2015"
_MEDIA_NS = "http://search.yahoo.com/mrss/"
_ATOM_NS  = "http://www.w3.org/2005/Atom"
_YT_CHANNEL_RE = re.compile(r'(?:channel/|@)([\w\-]{2,})', re.I)


@dataclass
class YouTubeVideo:
    video_id: str
    title: str
    url: str
    channel_name: str
    channel_url: str
    published: str
    description: str
    thumbnail_url: str


def extract_channel_id(text: str) -> Optional[str]:
    """
    Extracts a YouTube channel ID (UCxxxxxxxx) from a URL or raw ID.
    Returns None if not recognised — the user may have provided a handle
    (e.g. @TechnicPackTeam); we store it as-is and attempt the feed.
    """
    text = text.strip()
    if re.match(r'^UC[\w\-]{20,}$', text):
        return text
    m = re.search(r'channel/(UC[\w\-]{20,})', text)
    if m:
        return m.group(1)
    return None


class YouTubeEngine:
    """Parses YouTube channel Atom feeds into YouTubeVideo objects."""

    @staticmethod
    def parse_feed(xml_text: str) -> List[YouTubeVideo]:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as e:
            log.warning(f"YouTube RSS parse error: {e}")
            return []

        ns = _ATOM_NS
        channel_name = ""
        title_el = root.find(f"{{{ns}}}title")
        if title_el is not None and title_el.text:
            channel_name = title_el.text.strip()

        channel_url = ""
        for link_el in root.findall(f"{{{ns}}}link"):
            if link_el.get("rel") == "alternate":
                channel_url = link_el.get("href", "")
                break

        videos = []
        for entry in root.findall(f"{{{ns}}}entry")[:10]:
            vid_id_el = entry.find(f"{{{_YT_NS}}}videoId")
            if vid_id_el is None:
                continue
            video_id = vid_id_el.text.strip() if vid_id_el.text else ""
            if not video_id:
                continue

            title_el = entry.find(f"{{{ns}}}title")
            title = title_el.text.strip() if (title_el is not None and title_el.text) else "No Title"

            url = f"https://www.youtube.com/watch?v={video_id}"

            pub_el = entry.find(f"{{{ns}}}published")
            published = pub_el.text.strip() if (pub_el is not None and pub_el.text) else ""

            # Description from media:group > media:description
            media_group = entry.find(f"{{{_MEDIA_NS}}}group")
            description = ""
            thumbnail_url = ""
            if media_group is not None:
                desc_el = media_group.find(f"{{{_MEDIA_NS}}}description")
                if desc_el is not None and desc_el.text:
                    description = desc_el.text.strip()[:500]
                thumb_el = media_group.find(f"{{{_MEDIA_NS}}}thumbnail")
                if thumb_el is not None:
                    thumbnail_url = thumb_el.get("url", "")

            videos.append(YouTubeVideo(
                video_id=video_id,
                title=title,
                url=url,
                channel_name=channel_name,
                channel_url=channel_url,
                published=published,
                description=description,
                thumbnail_url=thumbnail_url,
            ))

        return videos
