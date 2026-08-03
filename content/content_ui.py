"""
Premium embeds and Discord UI for every content type.
Each type has a unique color palette, icon, and layout.
"""
import discord
from infrastructure.embeds import PremiumEmbed

# ── Color palette ──────────────────────────────────────────────────────────────
COLOR_NEWS       = 0x00B0F4   # Minecraft blue
COLOR_SNAPSHOT   = 0xFEE75C   # Gold
COLOR_RELEASE    = 0x57F287   # Green
COLOR_SECURITY   = 0xED4245   # Red
COLOR_MOD        = 0x9B59B6   # Purple
COLOR_PLUGIN     = 0xE67E22   # Orange
COLOR_SERVER_SW  = 0x2ECC71   # Emerald
COLOR_YOUTUBE    = 0xFF0000   # YouTube red
COLOR_REDDIT     = 0xFF4500   # Reddit orange
COLOR_GITHUB     = 0x24292E   # GitHub dark
COLOR_MC_ONLINE  = 0x57F287   # Green
COLOR_MC_OFFLINE = 0xED4245   # Red
COLOR_DATAPACK   = 0x3498DB   # Blue
COLOR_RESOURCE   = 0xF1C40F   # Yellow

CATEGORY_COLORS = {
    "News":           COLOR_NEWS,
    "Snapshot":       COLOR_SNAPSHOT,
    "Release":        COLOR_RELEASE,
    "Security":       COLOR_SECURITY,
    "Mod":            COLOR_MOD,
    "Plugin":         COLOR_PLUGIN,
    "Server Software":COLOR_SERVER_SW,
    "Video":          COLOR_YOUTUBE,
    "Reddit":         COLOR_REDDIT,
    "GitHub Release": COLOR_GITHUB,
    "GitHub Commit":  COLOR_GITHUB,
    "Datapack":       COLOR_DATAPACK,
    "Resource Pack":  COLOR_RESOURCE,
}

CATEGORY_ICONS = {
    "News":           "📰",
    "Snapshot":       "🔬",
    "Release":        "🚀",
    "Security":       "🔒",
    "Mod":            "🧩",
    "Plugin":         "🔌",
    "Server Software":"⚙️",
    "Video":          "▶️",
    "Reddit":         "💬",
    "GitHub Release": "📦",
    "GitHub Commit":  "📝",
    "Datapack":       "📦",
    "Resource Pack":  "🎨",
}


def _link_button(label: str, url: str, emoji: str = None) -> discord.ui.Button:
    btn = discord.ui.Button(
        label=label,
        url=url,
        style=discord.ButtonStyle.link,
        emoji=emoji,
    )
    return btn


class LinkView(discord.ui.View):
    """Persistent view with a single link button."""
    def __init__(self, label: str, url: str, emoji: str = None):
        super().__init__(timeout=None)
        self.add_item(_link_button(label, url, emoji))


class MultiLinkView(discord.ui.View):
    """View with up to 3 link buttons."""
    def __init__(self, buttons: list):
        super().__init__(timeout=None)
        for label, url, emoji in buttons[:3]:
            self.add_item(_link_button(label, url, emoji))


# ── RSS / News ─────────────────────────────────────────────────────────────────

def rss_embed(item, category: str, source_name: str) -> tuple[discord.Embed, discord.ui.View]:
    color = CATEGORY_COLORS.get(category, COLOR_NEWS)
    icon  = CATEGORY_ICONS.get(category, "📰")

    embed = PremiumEmbed(
        title=f"{icon} {item.title}",
        description=item.description[:1000] if item.description else "",
        color=color
    )
    embed.url = item.url
    embed.add_field(name="Category", value=category, inline=True)
    embed.add_field(name="Source",   value=source_name, inline=True)
    if item.published:
        embed.add_field(name="Published", value=item.published[:25], inline=True)
    if item.image_url:
        embed.set_image(url=item.image_url)
    if item.author:
        embed.set_author(name=item.author)

    view = LinkView("Read More", item.url, emoji="🔗")
    return embed, view


# ── YouTube ────────────────────────────────────────────────────────────────────

def youtube_embed(video) -> tuple[discord.Embed, discord.ui.View]:
    embed = PremiumEmbed(
        title=f"▶️ {video.title}",
        description=video.description[:800] if video.description else "",
        color=COLOR_YOUTUBE
    )
    embed.url = video.url
    embed.add_field(name="Channel",  value=f"[{video.channel_name}]({video.channel_url})", inline=True)
    if video.published:
        embed.add_field(name="Uploaded", value=video.published[:25], inline=True)
    if video.thumbnail_url:
        embed.set_image(url=video.thumbnail_url)

    view = LinkView("Watch on YouTube", video.url, emoji="▶️")
    return embed, view


# ── Reddit ─────────────────────────────────────────────────────────────────────

def reddit_embed(post) -> tuple[discord.Embed, discord.ui.View]:
    desc = f"👤 u/{post.author}"
    if post.flair:
        desc += f"  •  🏷️ {post.flair}"
    desc += f"\n⬆️ {post.score:,} points  •  💬 {post.num_comments:,} comments"

    embed = PremiumEmbed(
        title=f"💬 {post.title}",
        description=desc,
        color=COLOR_REDDIT
    )
    embed.url = post.permalink
    embed.add_field(name="Subreddit", value=f"r/{post.subreddit}", inline=True)

    if post.thumbnail and post.thumbnail.startswith("http"):
        embed.set_thumbnail(url=post.thumbnail)

    buttons = [("View Post", post.permalink, "💬")]
    if not post.is_self and post.url != post.permalink:
        buttons.append(("Open Link", post.url, "🔗"))
    view = MultiLinkView(buttons)
    return embed, view


# ── GitHub Release ─────────────────────────────────────────────────────────────

def github_release_embed(release) -> tuple[discord.Embed, discord.ui.View]:
    prerelease_tag = " `[pre-release]`" if release.prerelease else ""
    body = release.body[:900] if release.body else "*No release notes provided.*"
    # Trim markdown to avoid massive embeds
    if len(body) > 900:
        body = body[:897] + "..."

    embed = PremiumEmbed(
        title=f"📦 {release.owner}/{release.repo} — {release.name}{prerelease_tag}",
        description=body,
        color=COLOR_GITHUB
    )
    embed.url = release.url
    embed.add_field(name="Tag",       value=f"`{release.tag_name}`", inline=True)
    embed.add_field(name="Author",    value=release.author, inline=True)
    if release.published_at:
        embed.add_field(name="Released", value=release.published_at[:10], inline=True)
    if release.avatar_url:
        embed.set_thumbnail(url=release.avatar_url)

    view = LinkView("View Release", release.url, emoji="📦")
    return embed, view


def github_commit_embed(commit) -> tuple[discord.Embed, discord.ui.View]:
    embed = PremiumEmbed(
        title=f"📝 {commit.owner}/{commit.repo}",
        description=f"```{commit.message[:400]}```",
        color=COLOR_GITHUB
    )
    embed.url = commit.url
    embed.add_field(name="Commit",  value=f"`{commit.sha}`", inline=True)
    embed.add_field(name="Author",  value=commit.author, inline=True)
    if commit.date:
        embed.add_field(name="Date", value=commit.date[:10], inline=True)

    view = LinkView("View Commit", commit.url, emoji="📝")
    return embed, view


# ── Minecraft Server ───────────────────────────────────────────────────────────

def mc_server_online_embed(name: str, status) -> discord.Embed:
    embed = PremiumEmbed(
        title=f"🟢 {name} — Online",
        description=f"**MOTD:** {status.motd}" if status.motd else "Server is online.",
        color=COLOR_MC_ONLINE
    )
    embed.add_field(name="Players",  value=f"**{status.players_online}** / {status.players_max}", inline=True)
    embed.add_field(name="Version",  value=status.version or "Unknown", inline=True)
    embed.add_field(name="Address",  value=f"`{status.host}:{status.port}`", inline=True)
    if status.software:
        embed.add_field(name="Software", value=status.software, inline=True)
    if status.ping_ms:
        embed.add_field(name="Ping", value=f"{status.ping_ms}ms", inline=True)
    return embed


def mc_server_offline_embed(name: str, host: str, port: int) -> discord.Embed:
    embed = PremiumEmbed(
        title=f"🔴 {name} — Offline",
        description=f"Server `{host}:{port}` is not responding.",
        color=COLOR_MC_OFFLINE
    )
    return embed


def mc_server_status_embed(name: str, status) -> discord.Embed:
    if status.online:
        return mc_server_online_embed(name, status)
    return mc_server_offline_embed(name, status.host, status.port)
