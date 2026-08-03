import discord
from discord.ext import commands
from community.database import CommunityDatabase
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")


class WelcomeExperience(commands.Cog):
    """Premium welcome and goodbye experience engine."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return

        settings = await self.db.get_settings(member.guild.id)
        welcome_id = settings.get("welcome_channel_id")

        if not welcome_id:
            # Auto-discover
            ch = (
                discord.utils.get(member.guild.text_channels, name="💬・general")
                or discord.utils.get(member.guild.text_channels, name="general")
            )
            if ch:
                await self.db.update_setting(member.guild.id, "welcome_channel_id", ch.id)
                welcome_id = ch.id

        if not welcome_id:
            return

        channel = member.guild.get_channel(welcome_id)
        if not channel:
            return

        guild = member.guild
        member_count = guild.member_count

        embed = PremiumEmbed(
            title=f"👋 Welcome to {guild.name}!",
            description=(
                f"Hey {member.mention}, we're thrilled to have you here!\n\n"
                f"You are our **{member_count:,}{'th' if 11 <= member_count % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(member_count % 10, 'th')} member**. "
                "Make yourself at home and feel free to introduce yourself.\n\u200b"
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )

        # Server icon as thumbnail
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        # Member avatar
        embed.set_author(name=str(member), icon_url=member.display_avatar.url)

        embed.add_field(
            name="👤 Member Count",
            value=f"You are member **#{member_count:,}**",
            inline=True,
        )
        embed.add_field(
            name="📅 Account Created",
            value=f"<t:{int(member.created_at.timestamp())}:R>",
            inline=True,
        )
        embed.add_field(
            name="🔐 Get Started",
            value="Head to **#verification** to unlock full access to the community.",
            inline=False,
        )
        embed.add_field(
            name="📜 Server Rules",
            value="Please read **#rules** before participating in any channels.",
            inline=False,
        )

        # Server banner as image if available
        if guild.banner:
            embed.set_image(url=guild.banner.url)

        embed.set_footer(text=f"{guild.name} • Welcome!")

        try:
            await channel.send(content=member.mention, embed=embed)
        except discord.Forbidden:
            log.warning(f"WelcomeExperience: cannot send welcome in {guild.name} (Forbidden)")
        except Exception as e:
            log.error(f"WelcomeExperience: failed to send welcome for {member.id}: {e}")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        settings = await self.db.get_settings(member.guild.id)
        goodbye_id = settings.get("goodbye_channel_id")

        if not goodbye_id:
            return

        channel = member.guild.get_channel(goodbye_id)
        if not channel:
            return

        guild = member.guild
        join_duration = discord.utils.utcnow() - member.joined_at if member.joined_at else None

        if join_duration:
            days = join_duration.days
            if days == 0:
                duration_str = "Less than a day"
            elif days == 1:
                duration_str = "1 day"
            else:
                duration_str = f"{days:,} days"
        else:
            duration_str = "Unknown"

        roles = [r.mention for r in member.roles if r != guild.default_role]
        roles_str = " ".join(roles[:6]) if roles else "No roles"
        if len(roles) > 6:
            roles_str += f" *+{len(roles) - 6} more*"

        embed = PremiumEmbed(
            title="👋 Member Departed",
            description=f"**{member}** has left **{guild.name}**.\nWe hope to see you again sometime.",
            color=PremiumEmbed.WARN_COLOR,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="⏱️ Time in Server", value=duration_str, inline=True)
        embed.add_field(
            name="👥 Members Remaining",
            value=f"{guild.member_count:,}",
            inline=True,
        )
        embed.add_field(name="🏷️ Roles Held", value=roles_str or "None", inline=False)
        embed.set_footer(text=f"{guild.name} • Goodbye")

        try:
            await channel.send(embed=embed)
        except discord.Forbidden:
            log.warning(f"WelcomeExperience: cannot send goodbye in {guild.name} (Forbidden)")
        except Exception as e:
            log.error(f"WelcomeExperience: failed to send goodbye for {member.id}: {e}")
