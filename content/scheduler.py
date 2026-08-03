"""
Content Intelligence Scheduler — multi-source poller with recovery,
dedup, retry, cache, and rate-limit awareness.
"""
import asyncio
import time
import discord
from discord.ext import commands, tasks

from content.content_database import ContentDatabase
from content.connectors import ConnectorManager
from content.rss_engine import RSSEngine
from content.youtube_engine import YouTubeEngine
from content.reddit_engine import RedditEngine, RedditPost
from content.github_engine import GitHubEngine
from content.minecraft_server import MinecraftServerEngine
from content.classification import ClassificationEngine
from content import content_ui
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")

# Max new items to post per source per poll (prevents burst spam on first run)
_MAX_NEW_PER_POLL = 3


class ContentScheduler(commands.Cog):
    """
    Runs independent polling loops for RSS, YouTube, Reddit, GitHub, and MC servers.
    Recovers after restart: uses last-seen IDs and content hashes to skip already-posted content.
    """

    def __init__(self, bot, db: ContentDatabase, routing):
        self.bot      = bot
        self.db       = db
        self.routing  = routing
        self.connector = ConnectorManager()

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    async def cog_load(self):
        await self.connector.init_session()
        self.rss_loop.start()
        self.youtube_loop.start()
        self.reddit_loop.start()
        self.github_loop.start()
        self.server_loop.start()
        self.cache_clean_loop.start()
        log.info("ContentScheduler: all polling loops started.")

    def cog_unload(self):
        self.rss_loop.cancel()
        self.youtube_loop.cancel()
        self.reddit_loop.cancel()
        self.github_loop.cancel()
        self.server_loop.cancel()
        self.cache_clean_loop.cancel()
        self.bot.loop.create_task(self.connector.close_session())

    # ── Routing helper ─────────────────────────────────────────────────────────

    async def _post(self, guild_id: int, category: str, embed: discord.Embed,
                    view: discord.ui.View, content_hash: str, title: str, url: str,
                    source_id: int = 0, route_channel_id: int = 0):
        """Posts an embed to the routed channel and records it to prevent re-posting."""
        # Dedup check
        if await self.db.is_duplicate(guild_id, content_hash):
            return

        # Determine target channel
        channel_id = route_channel_id or await self.db.get_route(guild_id, category)
        if not channel_id:
            channel_id = await self.db.get_route(guild_id, "All")
        if not channel_id:
            return

        guild = self.bot.get_guild(guild_id)
        if not guild:
            return
        channel = guild.get_channel(channel_id)
        if not channel:
            return

        try:
            msg = await channel.send(embed=embed, view=view)
            await self.db.log_published(
                source_id, guild_id, content_hash,
                title[:200], url[:500], category, msg.id, channel_id
            )
        except discord.Forbidden:
            log.warning(f"Missing send permission in {channel_id} (guild {guild_id})")
        except discord.HTTPException as e:
            log.error(f"HTTP error posting content to {channel_id}: {e}")

    # ── RSS loop ───────────────────────────────────────────────────────────────

    @tasks.loop(minutes=15)
    async def rss_loop(self):
        try:
            sources = await self.db.get_sources(source_type="rss")
            for source in sources:
                # (source_id, guild_id, name, type, url, enabled, last_fetched, health, error_count)
                source_id, guild_id, name, stype, url, *_ = source
                try:
                    xml_text = await self.connector.fetch_rss(url)
                    items = RSSEngine.parse(xml_text, name)
                    new_count = 0
                    for item in items:
                        if new_count >= _MAX_NEW_PER_POLL:
                            break
                        h = self.db.generate_hash(item.url, item.title)
                        if await self.db.is_duplicate(guild_id, h):
                            continue
                        category = ClassificationEngine.classify(item.title, item.url, name)
                        embed, view = content_ui.rss_embed(item, category, name)
                        await self._post(guild_id, category, embed, view, h, item.title, item.url, source_id)
                        new_count += 1
                    await self.db.update_source_health(source_id, "good", 0)
                except Exception as e:
                    log.error(f"RSS error [{name}]: {e}")
                    await self.db.update_source_health(source_id, "error", 1)
        except Exception as e:
            log.error(f"rss_loop error: {e}")

    @rss_loop.before_loop
    async def before_rss(self):
        await self.bot.wait_until_ready()

    # ── YouTube loop ───────────────────────────────────────────────────────────

    @tasks.loop(minutes=10)
    async def youtube_loop(self):
        try:
            rows = await self.db.get_youtube_channels()
            for row in rows:
                # (id, guild_id, yt_channel_id, channel_name, last_video_id, route_channel_id)
                row_id, guild_id, yt_id, ch_name, last_vid, route_ch = row
                try:
                    xml_text = await self.connector.fetch_youtube_rss(yt_id)
                    videos = YouTubeEngine.parse_feed(xml_text)
                    if not videos:
                        continue
                    newest = videos[0]
                    # On first run (last_vid==""), mark current as seen to avoid burst
                    if not last_vid:
                        await self.db.update_youtube_last(row_id, newest.video_id)
                        continue
                    new_count = 0
                    for video in videos:
                        if video.video_id == last_vid:
                            break
                        if new_count >= _MAX_NEW_PER_POLL:
                            break
                        h = self.db.generate_hash(guild_id, video.video_id)
                        embed, view = content_ui.youtube_embed(video)
                        await self._post(guild_id, "Video", embed, view, h,
                                         video.title, video.url, route_channel_id=route_ch)
                        new_count += 1
                    if new_count:
                        await self.db.update_youtube_last(row_id, videos[0].video_id)
                except Exception as e:
                    log.error(f"YouTube error [ch:{yt_id}]: {e}")
        except Exception as e:
            log.error(f"youtube_loop error: {e}")

    @youtube_loop.before_loop
    async def before_youtube(self):
        await self.bot.wait_until_ready()

    # ── Reddit loop ────────────────────────────────────────────────────────────

    @tasks.loop(minutes=15)
    async def reddit_loop(self):
        try:
            rows = await self.db.get_reddit_feeds()
            for row in rows:
                # (id, guild_id, subreddit, mode, last_post_id, route_channel_id)
                row_id, guild_id, subreddit, mode, last_id, route_ch = row
                try:
                    data = await self.connector.fetch_reddit(subreddit, mode)
                    posts = RedditEngine.parse_listing(data, subreddit)
                    if not posts:
                        continue
                    if not last_id:
                        await self.db.update_reddit_last(row_id, posts[0].post_id)
                        continue
                    new_count = 0
                    for post in posts:
                        if post.post_id == last_id:
                            break
                        if new_count >= _MAX_NEW_PER_POLL:
                            break
                        h = self.db.generate_hash(guild_id, "reddit", post.post_id)
                        embed, view = content_ui.reddit_embed(post)
                        await self._post(guild_id, "Reddit", embed, view, h,
                                         post.title, post.permalink, route_channel_id=route_ch)
                        new_count += 1
                    if new_count:
                        await self.db.update_reddit_last(row_id, posts[0].post_id)
                except Exception as e:
                    log.error(f"Reddit error [r/{subreddit}]: {e}")
        except Exception as e:
            log.error(f"reddit_loop error: {e}")

    @reddit_loop.before_loop
    async def before_reddit(self):
        await self.bot.wait_until_ready()

    # ── GitHub loop ────────────────────────────────────────────────────────────

    @tasks.loop(minutes=30)
    async def github_loop(self):
        try:
            rows = await self.db.get_github_repos()
            for row in rows:
                # (id, guild_id, owner, repo, track_releases, track_commits, last_release_id, last_commit_sha, route_channel_id)
                row_id, guild_id, owner, repo, track_rel, track_com, last_rel, last_sha, route_ch = row
                try:
                    if track_rel:
                        await self._poll_github_releases(row_id, guild_id, owner, repo, last_rel, route_ch)
                    if track_com:
                        await self._poll_github_commits(row_id, guild_id, owner, repo, last_sha, route_ch)
                    await asyncio.sleep(1)  # Gentle API rate limiting between repos
                except Exception as e:
                    log.error(f"GitHub error [{owner}/{repo}]: {e}")
        except Exception as e:
            log.error(f"github_loop error: {e}")

    async def _poll_github_releases(self, row_id, guild_id, owner, repo, last_rel, route_ch):
        data = await self.connector.fetch_github_releases(owner, repo)
        releases = GitHubEngine.parse_releases(data, owner, repo)
        if not releases:
            return
        if not last_rel:
            await self.db.update_github_last(row_id, last_release_id=releases[0].release_id)
            return
        new_count = 0
        for release in releases:
            if release.release_id == last_rel:
                break
            if new_count >= _MAX_NEW_PER_POLL:
                break
            h = self.db.generate_hash(guild_id, "gh_release", release.release_id)
            embed, view = content_ui.github_release_embed(release)
            await self._post(guild_id, "GitHub Release", embed, view, h,
                             release.name, release.url, route_channel_id=route_ch)
            new_count += 1
        if new_count:
            await self.db.update_github_last(row_id, last_release_id=releases[0].release_id)

    async def _poll_github_commits(self, row_id, guild_id, owner, repo, last_sha, route_ch):
        data = await self.connector.fetch_github_commits(owner, repo)
        commits = GitHubEngine.parse_commits(data, owner, repo)
        if not commits:
            return
        if not last_sha:
            await self.db.update_github_last(row_id, last_commit_sha=commits[0].sha)
            return
        new_count = 0
        for commit in commits:
            if commit.sha == last_sha:
                break
            if new_count >= _MAX_NEW_PER_POLL:
                break
            h = self.db.generate_hash(guild_id, "gh_commit", commit.sha)
            embed, view = content_ui.github_commit_embed(commit)
            await self._post(guild_id, "GitHub Commit", embed, view, h,
                             commit.message, commit.url, route_channel_id=route_ch)
            new_count += 1
        if new_count:
            await self.db.update_github_last(row_id, last_commit_sha=commits[0].sha)

    @github_loop.before_loop
    async def before_github(self):
        await self.bot.wait_until_ready()

    # ── Minecraft server loop ──────────────────────────────────────────────────

    @tasks.loop(minutes=2)
    async def server_loop(self):
        try:
            rows = await self.db.get_mc_servers()
            for row in rows:
                # (id, guild_id, name, host, port, last_online, last_players, last_version, last_motd, alert_channel_id)
                srv_id, guild_id, name, host, port, was_online, last_players, last_ver, last_motd, alert_ch = row
                try:
                    data = await self.connector.fetch_mc_status(host, port)
                    status = MinecraftServerEngine.parse(data, host, port)

                    # Alert on status change
                    if was_online and not status.online:
                        await self._send_server_alert(guild_id, name, status, alert_ch, went_offline=True)
                    elif not was_online and status.online:
                        await self._send_server_alert(guild_id, name, status, alert_ch, went_offline=False)

                    await self.db.update_mc_server_status(
                        srv_id, status.online, status.players_online,
                        status.version, status.motd
                    )
                except Exception as e:
                    log.error(f"Server monitor error [{name}]: {e}")
        except Exception as e:
            log.error(f"server_loop error: {e}")

    async def _send_server_alert(self, guild_id: int, name: str, status,
                                  alert_channel_id: int, went_offline: bool):
        guild = self.bot.get_guild(guild_id)
        if not guild:
            return
        ch_id = alert_channel_id or await self.db.get_route(guild_id, "Server Status")
        if not ch_id:
            ch_id = await self.db.get_route(guild_id, "All")
        if not ch_id:
            return
        channel = guild.get_channel(ch_id)
        if not channel:
            return
        if went_offline:
            embed = content_ui.mc_server_offline_embed(name, status.host, status.port)
        else:
            embed = content_ui.mc_server_online_embed(name, status)
        try:
            await channel.send(embed=embed)
        except Exception:
            pass

    @server_loop.before_loop
    async def before_server(self):
        await self.bot.wait_until_ready()

    # ── Cache cleanup ──────────────────────────────────────────────────────────

    @tasks.loop(hours=6)
    async def cache_clean_loop(self):
        try:
            await self.db.clean_cache()
        except Exception as e:
            log.error(f"cache_clean_loop error: {e}")

    @cache_clean_loop.before_loop
    async def before_cache_clean(self):
        await self.bot.wait_until_ready()
