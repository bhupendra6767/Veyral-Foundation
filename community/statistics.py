import discord
from discord.ext import commands, tasks
from community.database import CommunityDatabase
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")


class StatisticsSystem(commands.Cog):
    """Maintains automatic server statistics channels and activity tracking."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db
        self._voice_join_times: dict[tuple[int, int], float] = {}  # (guild_id, user_id) -> join timestamp

    async def cog_load(self):
        self.refresh_statistics.start()

    def cog_unload(self):
        self.refresh_statistics.cancel()
        self._voice_join_times.clear()

    @tasks.loop(minutes=30)
    async def refresh_statistics(self):
        """Refreshes stat channels and closes out stale voice sessions."""
        import time
        try:
            for guild in self.bot.guilds:
                await self._update_stat_channels(guild)
        except Exception as e:
            log.error(f"StatisticsSystem refresh_statistics error: {e}")

        # Flush stale voice sessions (members still in voice)
        try:
            import time
            now = time.time()
            for guild in self.bot.guilds:
                for vc in guild.voice_channels:
                    for member in vc.members:
                        if not member.bot:
                            key = (guild.id, member.id)
                            if key in self._voice_join_times:
                                minutes = int((now - self._voice_join_times[key]) / 60)
                                if minutes > 0:
                                    await self.db.record_activity(guild.id, member.id, voice_minutes=minutes)
                                    self._voice_join_times[key] = now  # Reset baseline
        except Exception as e:
            log.error(f"StatisticsSystem voice flush error: {e}")

    async def _update_stat_channels(self, guild: discord.Guild):
        """Renames configured stat channels with live counts."""
        # Look for channels named like "Members: 000" or "📊・Members: 000"
        for channel in guild.channels:
            name = channel.name.lower()
            try:
                if "members" in name and ":" in name:
                    new_name = f"👥・Members: {guild.member_count:,}"
                    if channel.name != new_name:
                        await channel.edit(name=new_name, reason="Veyra stat update")
                elif "online" in name and ":" in name:
                    online = sum(1 for m in guild.members if m.status != discord.Status.offline and not m.bot)
                    new_name = f"🟢・Online: {online:,}"
                    if channel.name != new_name:
                        await channel.edit(name=new_name, reason="Veyra stat update")
                elif "bots" in name and ":" in name:
                    bots = sum(1 for m in guild.members if m.bot)
                    new_name = f"🤖・Bots: {bots:,}"
                    if channel.name != new_name:
                        await channel.edit(name=new_name, reason="Veyra stat update")
            except (discord.Forbidden, discord.HTTPException):
                pass  # Rate-limited or no permissions — skip silently

    @refresh_statistics.before_loop
    async def before_refresh(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return
        await self.db.record_activity(message.guild.id, message.author.id, message_count=1)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ):
        if member.bot:
            return

        import time
        key = (member.guild.id, member.id)

        if before.channel is None and after.channel is not None:
            # Member joined voice — record join time
            self._voice_join_times[key] = time.time()

        elif before.channel is not None and after.channel is None:
            # Member left voice — calculate and record minutes
            join_time = self._voice_join_times.pop(key, None)
            if join_time:
                minutes = max(1, int((time.time() - join_time) / 60))
                try:
                    await self.db.record_activity(member.guild.id, member.id, voice_minutes=minutes)
                except Exception as e:
                    log.error(f"StatisticsSystem: failed to record voice activity for {member.id}: {e}")
