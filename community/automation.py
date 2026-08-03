import datetime
import discord
from discord.ext import commands, tasks
from community.database import CommunityDatabase
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")

BIRTHDAY_MESSAGES = [
    "🎂 Today is {mention}'s birthday! Wishing you an amazing day!",
    "🎉 Everyone wish {mention} a happy birthday! Hope it's a great one!",
    "🥳 It's {mention}'s special day! Happy Birthday!",
    "🎈 {mention} is celebrating their birthday today! Have a wonderful day!",
]


class CommunityAutomation(commands.Cog):
    """Automation scheduler for recurring community tasks."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db

    async def cog_load(self):
        self.daily_tasks.start()

    def cog_unload(self):
        self.daily_tasks.cancel()

    @tasks.loop(hours=1)
    async def daily_tasks(self):
        """Runs hourly: checks for birthdays today and manages birthday roles."""
        try:
            await self._run_birthday_check()
        except Exception as e:
            log.error(f"CommunityAutomation daily_tasks error: {e}")

    @daily_tasks.before_loop
    async def before_tasks(self):
        await self.bot.wait_until_ready()

    # ── Birthday Engine ───────────────────────────────────────────────────────

    async def _run_birthday_check(self):
        now = datetime.datetime.now(datetime.timezone.utc)
        month, day = now.month, now.day
        current_year = now.year

        birthday_rows = await self.db.get_todays_birthdays(month, day)
        if not birthday_rows:
            return

        import random
        for guild_id, user_id in birthday_rows:
            guild = self.bot.get_guild(guild_id)
            if not guild:
                continue

            settings = await self.db.get_settings(guild_id)
            bday_channel_id = settings.get("birthday_channel_id")
            bday_role_id = settings.get("birthday_role_id")

            # Try to fetch the member
            member = guild.get_member(user_id)
            if not member:
                try:
                    member = await guild.fetch_member(user_id)
                except (discord.NotFound, discord.HTTPException):
                    # Member left the server — still mark as announced to avoid re-checking
                    await self.db.mark_birthday_announced(guild_id, user_id)
                    continue

            # Assign birthday role
            if bday_role_id:
                role = guild.get_role(bday_role_id)
                if role:
                    try:
                        await member.add_roles(role, reason="Veyra Birthday Automation")
                    except discord.Forbidden:
                        log.warning(f"Cannot assign birthday role in guild {guild_id}: Forbidden")
                    except Exception as e:
                        log.error(f"Error assigning birthday role for user {user_id}: {e}")

            # Send birthday announcement
            if bday_channel_id:
                channel = guild.get_channel(bday_channel_id)
                if channel:
                    try:
                        msg = random.choice(BIRTHDAY_MESSAGES).format(mention=member.mention)
                        embed = PremiumEmbed(
                            title="🎂 Happy Birthday!",
                            description=msg,
                            color=0xFFD700,
                        )
                        embed.set_thumbnail(url=member.display_avatar.url)
                        embed.add_field(
                            name="🎉 From everyone at the community",
                            value="We hope you have a fantastic day!",
                            inline=False,
                        )
                        await channel.send(content=member.mention, embed=embed)
                    except Exception as e:
                        log.error(f"Failed to send birthday message for user {user_id} in guild {guild_id}: {e}")

            await self.db.mark_birthday_announced(guild_id, user_id)
            log.info(f"Birthday processed for user {user_id} in guild {guild_id}")

    async def remove_expired_birthday_roles(self):
        """Called to strip birthday roles the day after — can be triggered from ops scheduler."""
        now = datetime.datetime.now(datetime.timezone.utc)
        yesterday = now - datetime.timedelta(days=1)
        for guild in self.bot.guilds:
            settings = await self.db.get_settings(guild.id)
            bday_role_id = settings.get("birthday_role_id")
            if not bday_role_id:
                continue
            role = guild.get_role(bday_role_id)
            if not role:
                continue
            for member in role.members:
                try:
                    row = await self.db.db.fetchone(
                        "SELECT month, day FROM veyra_birthdays WHERE guild_id=? AND user_id=?",
                        (guild.id, member.id)
                    )
                    if row:
                        # Remove if yesterday was their birthday
                        bday_m, bday_d = row
                        if bday_m == yesterday.month and bday_d == yesterday.day:
                            await member.remove_roles(role, reason="Veyra: birthday role expiry")
                except Exception as e:
                    log.error(f"Error removing birthday role for {member.id}: {e}")
