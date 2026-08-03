"""
Content Intelligence Engine commands — full slash command suite.
"""
import discord
from discord.ext import commands
from discord import app_commands

from content.content_database import ContentDatabase
from content.rss_engine import PRESET_SOURCES
from content.reddit_engine import MINECRAFT_SUBREDDITS, VALID_MODES
from content.github_engine import PRESET_REPOS
from content.minecraft_server import MinecraftServerEngine
from content import content_ui
from infrastructure.permissions import founder_only
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")

CONTENT_CATEGORIES = [
    "All", "News", "Snapshot", "Release", "Security",
    "Plugin", "Mod", "Server Software", "Datapack", "Resource Pack",
    "Video", "Reddit", "GitHub Release", "GitHub Commit", "Server Status",
]


class ContentCommands(commands.Cog):
    """Minecraft Content Intelligence Engine Commands."""

    def __init__(self, bot, db: ContentDatabase):
        self.bot = bot
        self.db  = db

    content_group = app_commands.Group(
        name="content", description="Minecraft Content Intelligence Engine."
    )
    server_group = app_commands.Group(
        name="server", description="Minecraft server monitoring."
    )

    # ── /content add_source ────────────────────────────────────────────────────

    @content_group.command(name="add_source", description="Add a custom RSS feed source.")
    @app_commands.describe(name="Display name", url="RSS or Atom feed URL")
    @founder_only()
    async def add_source(self, interaction: discord.Interaction, name: str, url: str):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        source_id = await self.db.add_source(interaction.guild.id, name, "rss", url)
        await interaction.response.send_message(
            embed=PremiumEmbed.success("Source Added", f"Added RSS source **{name}** (ID `{source_id}`)."),
            ephemeral=True
        )

    # ── /content preset ────────────────────────────────────────────────────────

    @content_group.command(name="preset", description="Add a pre-configured Minecraft news source.")
    @app_commands.choices(source=[
        app_commands.Choice(name=v["name"], value=k) for k, v in PRESET_SOURCES.items()
    ])
    @founder_only()
    async def add_preset(self, interaction: discord.Interaction, source: str):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        preset = PRESET_SOURCES[source]
        source_id = await self.db.add_source(
            interaction.guild.id, preset["name"], preset["type"], preset["url"]
        )
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "Preset Source Added",
                f"Added **{preset['name']}** (ID `{source_id}`).\n"
                f"Route `{preset['category']}` content to a channel with `/content route`."
            ),
            ephemeral=True
        )

    # ── /content route ─────────────────────────────────────────────────────────

    @content_group.command(name="route", description="Route a content category to a channel.")
    @app_commands.choices(category=[
        app_commands.Choice(name=c, value=c) for c in CONTENT_CATEGORIES
    ])
    @founder_only()
    async def route_content(self, interaction: discord.Interaction,
                            category: str, channel: discord.TextChannel):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        await self.db.set_route(interaction.guild.id, category, channel.id)
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "Route Updated",
                f"**{category}** content → {channel.mention}"
            ),
            ephemeral=True
        )

    # ── /content routes ────────────────────────────────────────────────────────

    @content_group.command(name="routes", description="View all configured content routing rules.")
    @founder_only()
    async def view_routes(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        routes = await self.db.get_all_routes(interaction.guild.id)
        if not routes:
            return await interaction.response.send_message(
                embed=PremiumEmbed.info("No Routes", "No routing rules configured. Use `/content route` to set one."),
                ephemeral=True
            )
        lines = [f"`{cat}` → <#{ch_id}>" for cat, ch_id in routes]
        await interaction.response.send_message(
            embed=PremiumEmbed.info("Content Routing", "\n".join(lines)),
            ephemeral=True
        )

    # ── /content status ────────────────────────────────────────────────────────

    @content_group.command(name="status", description="View content engine status and source health.")
    @founder_only()
    async def content_status(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        sources  = await self.db.get_sources(interaction.guild.id)
        yt_chs   = await self.db.get_youtube_channels(interaction.guild.id)
        reddit   = await self.db.get_reddit_feeds(interaction.guild.id)
        github   = await self.db.get_github_repos(interaction.guild.id)
        servers  = await self.db.get_mc_servers(interaction.guild.id)

        embed = PremiumEmbed.analytics(
            "📡 Content Engine Status",
            f"**{interaction.guild.name}** content pipeline overview."
        )

        if sources:
            lines = [
                f"{'✅' if s[7] == 'good' else '❌'} **{s[2]}** (`{s[3]}`)"
                for s in sources
            ]
            embed.add_field(name=f"RSS/Atom Sources ({len(sources)})", value="\n".join(lines[:10]), inline=False)

        if yt_chs:
            lines = [f"▶️ **{r[2]}** (`{r[1]}`)" for r in yt_chs]
            embed.add_field(name=f"YouTube Channels ({len(yt_chs)})", value="\n".join(lines[:5]), inline=False)

        if reddit:
            lines = [f"💬 r/**{r[1]}** [{r[2]}]" for r in reddit]
            embed.add_field(name=f"Reddit Feeds ({len(reddit)})", value="\n".join(lines[:5]), inline=False)

        if github:
            lines = [f"📦 **{r[1]}/{r[2]}**" for r in github]
            embed.add_field(name=f"GitHub Repos ({len(github)})", value="\n".join(lines[:5]), inline=False)

        if servers:
            lines = [
                f"{'🟢' if s[4] else '🔴'} **{s[1]}** `{s[2]}:{s[3]}`"
                for s in servers
            ]
            embed.add_field(name=f"MC Servers ({len(servers)})", value="\n".join(lines[:5]), inline=False)

        stats = await self.db.db.fetchall(
            "SELECT category, published_count FROM veyra_content_stats WHERE guild_id=?",
            (interaction.guild.id,)
        )
        if stats:
            lines = [f"`{s[0]}`: **{s[1]}** posts" for s in stats[:10]]
            embed.add_field(name="Publish Stats", value="\n".join(lines), inline=False)

        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── YouTube subgroup ───────────────────────────────────────────────────────

    youtube_group = app_commands.Group(
        name="youtube",
        description="YouTube channel tracking.",
        parent=content_group  # type: ignore[arg-type]
    )

    @youtube_group.command(name="add", description="Track a YouTube channel for new uploads.")
    @app_commands.describe(
        channel_id="YouTube channel ID (UCxxxxxxx) or channel URL",
        channel_name="Display name for this channel",
        post_channel="Discord channel to post new videos in"
    )
    @founder_only()
    async def yt_add(self, interaction: discord.Interaction,
                     channel_id: str, channel_name: str,
                     post_channel: discord.TextChannel):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        # Normalise: strip URL to ID if needed
        import re
        m = re.search(r'channel/(UC[\w\-]{20,})', channel_id)
        yt_id = m.group(1) if m else channel_id.strip()

        await self.db.add_youtube(interaction.guild.id, yt_id, channel_name, post_channel.id)
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "YouTube Channel Added",
                f"**{channel_name}** (`{yt_id}`) → {post_channel.mention}\n"
                f"New videos will be posted automatically."
            ),
            ephemeral=True
        )

    @youtube_group.command(name="remove", description="Stop tracking a YouTube channel.")
    @app_commands.describe(channel_id="YouTube channel ID to remove")
    @founder_only()
    async def yt_remove(self, interaction: discord.Interaction, channel_id: str):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        removed = await self.db.remove_youtube(interaction.guild.id, channel_id.strip())
        msg = f"Removed YouTube channel `{channel_id}`." if removed else "Channel not found."
        embed = PremiumEmbed.success("Removed", msg) if removed else PremiumEmbed.error("Not Found", msg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @youtube_group.command(name="list", description="List tracked YouTube channels.")
    @founder_only()
    async def yt_list(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        rows = await self.db.get_youtube_channels(interaction.guild.id)
        if not rows:
            return await interaction.response.send_message(
                embed=PremiumEmbed.info("No Channels", "No YouTube channels tracked. Use `/content youtube add`."),
                ephemeral=True
            )
        lines = [f"▶️ **{r[2]}** `{r[1]}` → <#{r[4]}>" for r in rows]
        await interaction.response.send_message(
            embed=PremiumEmbed.info("YouTube Channels", "\n".join(lines)),
            ephemeral=True
        )

    # ── Reddit subgroup ────────────────────────────────────────────────────────

    reddit_group = app_commands.Group(
        name="reddit",
        description="Reddit subreddit tracking.",
        parent=content_group  # type: ignore[arg-type]
    )

    @reddit_group.command(name="add", description="Track a subreddit for new posts.")
    @app_commands.describe(
        subreddit="Subreddit name (without r/)",
        post_channel="Discord channel to post in",
        mode="Feed type"
    )
    @app_commands.choices(mode=[
        app_commands.Choice(name=m.title(), value=m) for m in VALID_MODES
    ])
    @app_commands.choices(subreddit=[
        app_commands.Choice(name=f"r/{s}", value=s) for s in MINECRAFT_SUBREDDITS
    ])
    @founder_only()
    async def reddit_add(self, interaction: discord.Interaction,
                         subreddit: str, post_channel: discord.TextChannel,
                         mode: str = "hot"):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        await self.db.add_reddit(interaction.guild.id, subreddit, mode, post_channel.id)
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "Reddit Feed Added",
                f"r/**{subreddit}** [{mode}] → {post_channel.mention}"
            ),
            ephemeral=True
        )

    @reddit_group.command(name="remove", description="Stop tracking a subreddit.")
    @app_commands.choices(subreddit=[
        app_commands.Choice(name=f"r/{s}", value=s) for s in MINECRAFT_SUBREDDITS
    ])
    @founder_only()
    async def reddit_remove(self, interaction: discord.Interaction, subreddit: str):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        removed = await self.db.remove_reddit(interaction.guild.id, subreddit)
        msg = f"Removed r/{subreddit}." if removed else f"r/{subreddit} not found."
        embed = PremiumEmbed.success("Removed", msg) if removed else PremiumEmbed.error("Not Found", msg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── GitHub subgroup ────────────────────────────────────────────────────────

    github_group = app_commands.Group(
        name="github",
        description="GitHub repository tracking.",
        parent=content_group  # type: ignore[arg-type]
    )

    @github_group.command(name="add", description="Track a GitHub repository for releases/commits.")
    @app_commands.describe(
        repository="Format: owner/repo (e.g. PaperMC/Paper)",
        post_channel="Discord channel to post in",
        track_releases="Post new releases",
        track_commits="Post new commits"
    )
    @founder_only()
    async def github_add(self, interaction: discord.Interaction,
                         repository: str, post_channel: discord.TextChannel,
                         track_releases: bool = True, track_commits: bool = False):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        if "/" not in repository:
            return await interaction.response.send_message(
                embed=PremiumEmbed.error("Invalid Format", "Use `owner/repo` format (e.g. `PaperMC/Paper`)."),
                ephemeral=True
            )
        owner, repo = repository.split("/", 1)
        await self.db.add_github(
            interaction.guild.id, owner, repo,
            track_releases, track_commits, post_channel.id
        )
        tracks = []
        if track_releases: tracks.append("releases")
        if track_commits:  tracks.append("commits")
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "GitHub Repo Added",
                f"**{owner}/{repo}** tracking: {', '.join(tracks) or 'nothing'} → {post_channel.mention}"
            ),
            ephemeral=True
        )

    @github_group.command(name="remove", description="Stop tracking a GitHub repository.")
    @app_commands.describe(repository="Format: owner/repo")
    @founder_only()
    async def github_remove(self, interaction: discord.Interaction, repository: str):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        if "/" not in repository:
            return await interaction.response.send_message("Use `owner/repo` format.", ephemeral=True)
        owner, repo = repository.split("/", 1)
        removed = await self.db.remove_github(interaction.guild.id, owner, repo)
        msg = f"Removed `{owner}/{repo}`." if removed else f"`{owner}/{repo}` not found."
        embed = PremiumEmbed.success("Removed", msg) if removed else PremiumEmbed.error("Not Found", msg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @github_group.command(name="preset", description="Add a pre-configured Minecraft ecosystem repo.")
    @app_commands.choices(repo=[
        app_commands.Choice(name=f"{o}/{r}", value=f"{o}/{r}") for o, r in PRESET_REPOS
    ])
    @founder_only()
    async def github_preset(self, interaction: discord.Interaction,
                             repo: str, post_channel: discord.TextChannel,
                             track_commits: bool = False):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        owner, repository = repo.split("/", 1)
        await self.db.add_github(
            interaction.guild.id, owner, repository, True, track_commits, post_channel.id
        )
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "GitHub Preset Added",
                f"**{repo}** releases → {post_channel.mention}"
            ),
            ephemeral=True
        )

    @github_group.command(name="list", description="List tracked GitHub repositories.")
    @founder_only()
    async def github_list(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        rows = await self.db.get_github_repos(interaction.guild.id)
        if not rows:
            return await interaction.response.send_message(
                embed=PremiumEmbed.info("No Repos", "No repos tracked. Use `/content github add` or `/content github preset`."),
                ephemeral=True
            )
        lines = []
        for row in rows:
            # (id, owner, repo, track_releases, track_commits, last_release_id, last_commit_sha, route_channel_id)
            r_id, owner, repo, tr, tc, _, _, route_ch = row
            tags = []
            if tr: tags.append("releases")
            if tc: tags.append("commits")
            lines.append(f"📦 **{owner}/{repo}** [{', '.join(tags)}] → <#{route_ch}>")
        await interaction.response.send_message(
            embed=PremiumEmbed.info("GitHub Repos", "\n".join(lines)),
            ephemeral=True
        )

    # ── /server commands ───────────────────────────────────────────────────────

    @server_group.command(name="add", description="Add a Minecraft server to monitor.")
    @app_commands.describe(
        name="Display name", host="Server IP or hostname",
        port="Server port (default 25565)",
        alert_channel="Channel for online/offline alerts"
    )
    @founder_only()
    async def server_add(self, interaction: discord.Interaction,
                         name: str, host: str,
                         port: int = 25565,
                         alert_channel: discord.TextChannel = None):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        ch_id = alert_channel.id if alert_channel else 0
        await self.db.add_mc_server(interaction.guild.id, name, host, port, ch_id)
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "Server Added",
                f"Monitoring **{name}** (`{host}:{port}`).\n"
                f"Status alerts → {alert_channel.mention if alert_channel else 'not configured'}"
            ),
            ephemeral=True
        )

    @server_group.command(name="remove", description="Remove a monitored server.")
    @app_commands.describe(name="Server name to remove")
    @founder_only()
    async def server_remove(self, interaction: discord.Interaction, name: str):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        removed = await self.db.remove_mc_server(interaction.guild.id, name)
        msg = f"Removed **{name}**." if removed else f"Server `{name}` not found."
        embed = PremiumEmbed.success("Removed", msg) if removed else PremiumEmbed.error("Not Found", msg)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @server_group.command(name="list", description="List all monitored Minecraft servers.")
    @founder_only()
    async def server_list(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        rows = await self.db.get_mc_servers(interaction.guild.id)
        if not rows:
            return await interaction.response.send_message(
                embed=PremiumEmbed.info("No Servers", "No servers monitored. Use `/server add`."),
                ephemeral=True
            )
        lines = []
        for row in rows:
            # (id, name, host, port, last_online, last_players, last_version, last_motd, alert_channel_id)
            _, name, host, port, online, players, version, _, alert_ch = row
            icon = "🟢" if online else "🔴"
            lines.append(f"{icon} **{name}** `{host}:{port}` — {players} online — {version or 'Unknown'}")
        await interaction.response.send_message(
            embed=PremiumEmbed.info("Monitored Servers", "\n".join(lines)),
            ephemeral=True
        )

    @server_group.command(name="status", description="Check the current status of a monitored server.")
    @app_commands.describe(name="Server name")
    @founder_only()
    async def server_status(self, interaction: discord.Interaction, name: str):
        if not interaction.guild:
            return await interaction.response.send_message("Guild only.", ephemeral=True)
        rows = await self.db.get_mc_servers(interaction.guild.id)
        row = next((r for r in rows if r[1].lower() == name.lower()), None)
        if not row:
            return await interaction.response.send_message(
                embed=PremiumEmbed.error("Not Found", f"Server `{name}` not found."),
                ephemeral=True
            )
        await interaction.response.defer(ephemeral=True)
        _, srv_name, host, port, *_ = row
        try:
            connector = getattr(self.bot, "_content_connector", None)
            if not connector:
                from content.connectors import ConnectorManager
                connector = ConnectorManager()
            data = await connector.fetch_mc_status(host, port)
            status = MinecraftServerEngine.parse(data, host, port)
        except Exception as e:
            await interaction.followup.send(
                embed=PremiumEmbed.error("Check Failed", f"Could not reach `{host}:{port}`.\n`{e}`"),
                ephemeral=True
            )
            return
        embed = content_ui.mc_server_status_embed(srv_name, status)
        await interaction.followup.send(embed=embed, ephemeral=True)
