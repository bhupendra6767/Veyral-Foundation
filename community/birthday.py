import discord
import datetime
from discord.ext import commands
from discord import app_commands
from community.database import CommunityDatabase
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")

_MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _days_until(month: int, day: int) -> int:
    today = datetime.datetime.now()
    try:
        bday = datetime.datetime(today.year, month, day)
    except ValueError:
        return 999
    if bday.date() < today.date():
        try:
            bday = datetime.datetime(today.year + 1, month, day)
        except ValueError:
            return 999
    return (bday.date() - today.date()).days


def _validate_date(month: int, day: int) -> str | None:
    """Returns an error message string if the date is invalid, None if valid."""
    if not (1 <= month <= 12):
        return "Month must be between 1 and 12."
    max_days = [0, 31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if not (1 <= day <= max_days[month]):
        return f"{_MONTH_NAMES[month]} has at most {max_days[month]} days."
    return None


class BirthdaySystem(commands.Cog):
    """Birthday Tracking and Announcement System."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db

    # ── /setbirthday ───────────────────────────────────────────────────────────

    @app_commands.command(name="setbirthday", description="Set your birthday for community celebrations.")
    @app_commands.describe(month="Month (1–12)", day="Day of the month")
    async def set_birthday(self, interaction: discord.Interaction, month: int, day: int):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        err = _validate_date(month, day)
        if err:
            await interaction.response.send_message(
                embed=PremiumEmbed.error("Invalid Date", err), ephemeral=True,
            )
            return

        await self.db.db.execute(
            "INSERT INTO veyra_birthdays (guild_id, user_id, month, day) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(guild_id, user_id) DO UPDATE SET month=excluded.month, day=excluded.day, announced_year=0",
            (interaction.guild.id, interaction.user.id, month, day)
        )
        await self.db.db.commit()

        settings = await self.db.get_settings(interaction.guild.id)
        bday_ch_id = settings.get("birthday_channel_id")
        ch_note = f" Announcements will be sent to <#{bday_ch_id}>." if bday_ch_id else ""

        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "🎂 Birthday Set!",
                f"Your birthday has been recorded as **{_MONTH_NAMES[month]} {day}**.{ch_note}",
            ),
            ephemeral=True,
        )

    # ── /editbirthday ──────────────────────────────────────────────────────────

    @app_commands.command(name="editbirthday", description="Update your birthday to a new date.")
    @app_commands.describe(month="New month (1–12)", day="New day of the month")
    async def edit_birthday(self, interaction: discord.Interaction, month: int, day: int):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        # Check they have an existing birthday first
        row = await self.db.db.fetchone(
            "SELECT month, day FROM veyra_birthdays WHERE guild_id=? AND user_id=?",
            (interaction.guild.id, interaction.user.id)
        )
        if not row:
            await interaction.response.send_message(
                embed=PremiumEmbed.error(
                    "No Birthday Found",
                    "You haven't set a birthday yet. Use `/setbirthday` first.",
                ),
                ephemeral=True,
            )
            return

        err = _validate_date(month, day)
        if err:
            await interaction.response.send_message(
                embed=PremiumEmbed.error("Invalid Date", err), ephemeral=True,
            )
            return

        old_m, old_d = row
        await self.db.db.execute(
            "UPDATE veyra_birthdays SET month=?, day=?, announced_year=0 WHERE guild_id=? AND user_id=?",
            (month, day, interaction.guild.id, interaction.user.id)
        )
        await self.db.db.commit()

        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "🎂 Birthday Updated",
                f"Changed from **{_MONTH_NAMES[old_m]} {old_d}** → **{_MONTH_NAMES[month]} {day}**.",
            ),
            ephemeral=True,
        )

    # ── /removebirthday ────────────────────────────────────────────────────────

    @app_commands.command(name="removebirthday", description="Remove your birthday from the system.")
    async def remove_birthday(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        await self.db.db.execute(
            "DELETE FROM veyra_birthdays WHERE guild_id=? AND user_id=?",
            (interaction.guild.id, interaction.user.id)
        )
        await self.db.db.commit()

        await interaction.response.send_message(
            embed=PremiumEmbed.success("Birthday Removed", "Your birthday has been removed from this server."),
            ephemeral=True,
        )

    # ── /nextbirthdays ─────────────────────────────────────────────────────────

    @app_commands.command(name="nextbirthdays", description="See who has birthdays coming up in this server.")
    async def next_birthdays(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        rows = await self.db.db.fetchall(
            "SELECT user_id, month, day FROM veyra_birthdays WHERE guild_id=? ORDER BY month, day",
            (interaction.guild.id,)
        )
        if not rows:
            await interaction.response.send_message(
                embed=PremiumEmbed.info("🎂 No Birthdays", "No birthdays have been registered in this server yet."),
                ephemeral=True,
            )
            return

        sorted_rows = sorted(rows, key=lambda r: _days_until(r[1], r[2]))[:10]

        embed = PremiumEmbed(
            title="🎂 Upcoming Birthdays",
            description=f"The next **{len(sorted_rows)}** birthday(s) in **{interaction.guild.name}**",
            color=0xFFD700,
        )
        for user_id, month, day in sorted_rows:
            d = _days_until(month, day)
            if d == 0:
                when = "🎉 **Today!**"
            elif d == 1:
                when = "🌅 **Tomorrow!**"
            else:
                when = f"📅 In **{d}** days"
            embed.add_field(
                name=f"{_MONTH_NAMES[month]} {day}",
                value=f"<@{user_id}>\n{when}",
                inline=True,
            )
        embed.set_footer(text=f"{interaction.guild.name} • Use /setbirthday to register yours!")
        await interaction.response.send_message(embed=embed, ephemeral=True)
