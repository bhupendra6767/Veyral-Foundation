"""
GitHub engine — tracks releases, tags, and commits for Minecraft-ecosystem repos.
Uses the public GitHub API (unauthenticated: 60 req/h per IP).
"""
from dataclasses import dataclass
from typing import List, Optional
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")

# Pre-configured Minecraft ecosystem repos
PRESET_REPOS = [
    ("PaperMC",   "Paper"),
    ("PurpurMC",  "Purpur"),
    ("FabricMC",  "fabric-loader"),
    ("PaperMC",   "Velocity"),
    ("LuckPerms", "LuckPerms"),
    ("GeyserMC",  "Geyser"),
]


@dataclass
class GitHubRelease:
    release_id: str
    tag_name: str
    name: str
    url: str
    body: str
    published_at: str
    prerelease: bool
    owner: str
    repo: str
    author: str
    avatar_url: str


@dataclass
class GitHubCommit:
    sha: str
    message: str
    url: str
    author: str
    date: str
    owner: str
    repo: str


class GitHubEngine:
    """Parses GitHub API JSON into GitHubRelease and GitHubCommit objects."""

    @staticmethod
    def parse_releases(data: list, owner: str, repo: str) -> List[GitHubRelease]:
        releases = []
        if not isinstance(data, list):
            return releases
        for item in data[:5]:
            try:
                release_id = str(item.get("id", ""))
                tag        = item.get("tag_name", "")
                name       = item.get("name") or tag
                url        = item.get("html_url", "")
                body       = (item.get("body") or "")[:1200]
                pub        = item.get("published_at", "")
                prerelease = bool(item.get("prerelease", False))
                author     = item.get("author", {}).get("login", "unknown")
                avatar     = item.get("author", {}).get("avatar_url", "")

                if not release_id or not url:
                    continue

                releases.append(GitHubRelease(
                    release_id=release_id,
                    tag_name=tag,
                    name=name[:200],
                    url=url,
                    body=body,
                    published_at=pub,
                    prerelease=prerelease,
                    owner=owner,
                    repo=repo,
                    author=author,
                    avatar_url=avatar,
                ))
            except Exception:
                continue
        return releases

    @staticmethod
    def parse_commits(data: list, owner: str, repo: str) -> List[GitHubCommit]:
        commits = []
        if not isinstance(data, list):
            return commits
        for item in data[:5]:
            try:
                sha     = item.get("sha", "")[:12]
                commit  = item.get("commit", {})
                message = (commit.get("message") or "").split("\n")[0][:200]
                url     = item.get("html_url", "")
                author  = commit.get("author", {}).get("name", "unknown")
                date    = commit.get("author", {}).get("date", "")

                if not sha or not url:
                    continue

                commits.append(GitHubCommit(
                    sha=sha,
                    message=message,
                    url=url,
                    author=author,
                    date=date,
                    owner=owner,
                    repo=repo,
                ))
            except Exception:
                continue
        return commits
