import json
import datetime
import discord
from discord.ext import commands
from discord import app_commands
from community.database import CommunityDatabase
from community.experience_ui import PollView, POLL_EMOJIS
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")


class PollSystem(commands.Cog):
    """Professional Polls System with persistent buttons, live results, and auto-close."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db

    async def cog_load(self):
        # Re-register persistent poll views for active polls after restart
        try:
            for guild in self.bot.guilds:
                polls = await self.db.get_active_polls(guild.id)
                for poll in polls:
                    poll_id, *_ = poll
                    options_raw = poll[6]  # options column
                    try:
                        options = json.loads(options_raw)
                        self.bot.add_view(PollView(poll_id, options))
                    except Exception:
                        pass
        except Exception as e:
            log.warning(f"PollSystem: could not restore persistent views: {e}")

    def cog_unload(self):
        pass

    # ── /poll command ─────────────────────────────────────────────────────────

    @app_commands.command(name="poll", description="Create a community poll with live voting.")
    @app_commands.describe(
        question="The poll question",
        option1="First option",
        option2="Second option",
        option3="Third option (optional)",
        option4="Fourth option (optional)",
        duration_minutes="How long the poll runs in minutes (default: 1440 = 24h)",
    )
    async def create_poll(
        self,
        interaction: discord.Interaction,
        question: str,
        option1: str,
        option2: str,
        option3: str = None,
        option4: str = None,
        duration_minutes: int = 1440,
    ):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        options = [o for o in [option1, option2, option3, option4] if o]
        ends_at = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=duration_minutes)).timestamp()

        # Phase 1: Create DB record
        poll_id = await self.db.create_poll(
            interaction.guild.id, interaction.channel.id, question, options, ends_at
        )

        embed = self._build_poll_embed(question, options, {}, poll_id, ends_at, closed=False)
        view = PollView(poll_id, options)

        await interaction.response.send_message(embed=embed, view=view)
        msg = await interaction.original_response()
        await self.db.set_poll_message(poll_id, msg.id)

        # Register persistent view for this poll
        self.bot.add_view(view)

    # ── Interaction handler ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        data = interaction.data
        if not data or not isinstance(data, dict):
            return
        custom_id = data.get("custom_id", "")
        if not custom_id.startswith("veyra_poll_"):
            return

        # Format: veyra_poll_<poll_id>_<option_index>
        parts = custom_id.split("_")
        if len(parts) < 4:
            return
        try:
            poll_id = int(parts[2])
            option_index = int(parts[3])
        except ValueError:
            return

        await self._handle_vote(interaction, poll_id, option_index)

    async def _handle_vote(self, interaction: discord.Interaction, poll_id: int, option_index: int):
        poll = await self.db.get_poll(poll_id)
        if not poll:
            await interaction.response.send_message("Poll not found.", ephemeral=True)
            return

        pid, guild_id, channel_id, message_id, question, options_raw, ends_at, status = poll

        if status == "closed":
            await interaction.response.send_message(
                embed=PremiumEmbed.info("Poll Closed", "This poll has already ended."),
                ephemeral=True,
            )
            return

        # Check if poll expired
        now = datetime.datetime.now(datetime.timezone.utc).timestamp()
        if ends_at and now > ends_at:
            await self.db.close_poll(poll_id)
            await interaction.response.send_message(
                embed=PremiumEmbed.info("Poll Expired", "This poll has closed."),
                ephemeral=True,
            )
            return

        options = json.loads(options_raw)
        if option_index >= len(options):
            await interaction.response.send_message("Invalid option.", ephemeral=True)
            return

        prev, new = await self.db.cast_poll_vote(poll_id, interaction.user.id, option_index)
        results = await self.db.get_poll_results(poll_id)

        changed = "changed your vote to" if prev is not None else "voted for"
        await interaction.response.send_message(
            embed=PremiumEmbed.success(
                "Vote Recorded",
                f"You {changed} **{options[option_index]}**.",
            ),
            ephemeral=True,
        )

        # Update the original message with live results
        try:
            channel = interaction.guild.get_channel(channel_id) if interaction.guild else None
            if channel and message_id:
                msg = await channel.fetch_message(message_id)
                new_embed = self._build_poll_embed(question, options, results, poll_id, ends_at, closed=False)
                await msg.edit(embed=new_embed)
        except Exception as e:
            log.warning(f"PollSystem: could not update poll embed for poll {poll_id}: {e}")

    # ── Close poll ────────────────────────────────────────────────────────────

    async def close_poll_and_announce(self, poll_id: int):
        """Closes a poll, calculates winner, and updates the message."""
        poll = await self.db.get_poll(poll_id)
        if not poll or poll[7] == "closed":
            return

        _, guild_id, channel_id, message_id, question, options_raw, ends_at, status = poll
        options = json.loads(options_raw)

        await self.db.close_poll(poll_id)
        results = await self.db.get_poll_results(poll_id)

        guild = self.bot.get_guild(guild_id)
        if not guild:
            return

        channel = guild.get_channel(channel_id)
        if not channel or not message_id:
            return

        try:
            msg = await channel.fetch_message(message_id)
            closed_embed = self._build_poll_embed(question, options, results, poll_id, ends_at, closed=True)

            # Disable all buttons
            view = PollView(poll_id, options)
            for child in view.children:
                child.disabled = True

            await msg.edit(embed=closed_embed, view=view)
            log.info(f"Poll #{poll_id} closed and results posted in guild {guild_id}.")
        except Exception as e:
            log.error(f"PollSystem: failed to close poll {poll_id}: {e}")

    # ── Embed builder ─────────────────────────────────────────────────────────

    @staticmethod
    def _build_poll_embed(
        question: str,
        options: list[str],
        results: dict[int, int],
        poll_id: int,
        ends_at: float,
        closed: bool,
    ) -> discord.Embed:
        total = sum(results.values()) or 0

        bar_filled = "█"
        bar_empty = "░"
        bar_len = 12

        description_lines = [f"**{question}**\n"]
        winner_idx = None
        if total > 0:
            winner_idx = max(results, key=results.get)

        for i, opt in enumerate(options[:4]):
            count = results.get(i, 0)
            pct = int(count / total * 100) if total else 0
            filled = int(pct / 100 * bar_len)
            bar = bar_filled * filled + bar_empty * (bar_len - filled)
            trophy = " 🏆" if closed and i == winner_idx and total > 0 else ""
            description_lines.append(
                f"{POLL_EMOJIS[i]} **{opt}**{trophy}\n`{bar}` {pct}% ({count} votes)\n"
            )

        ends_dt = datetime.datetime.fromtimestamp(ends_at, tz=datetime.timezone.utc)
        status_line = (
            f"\n📊 Total votes: **{total}**\n"
            + (f"🔒 Poll closed." if closed else f"⏰ Closes <t:{int(ends_at)}:R>")
        )
        description_lines.append(status_line)

        color = PremiumEmbed.SUCCESS_COLOR if closed else PremiumEmbed.BRAND_COLOR
        embed = PremiumEmbed(
            title="📊 Community Poll",
            description="\n".join(description_lines),
            color=color,
        )
        embed.set_footer(text=f"Poll #{poll_id} • Veyra Enterprise")
        return embed
