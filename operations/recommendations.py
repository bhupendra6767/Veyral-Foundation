import discord
from discord.ext import commands
from operations.ops_database import OperationsDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("operations")

class RecommendationEngine(commands.Cog):
    """Generates data-driven, rule-based recommendations for founders."""
    
    def __init__(self, bot, db: OperationsDatabase):
        self.bot = bot
        self.db = db

    async def generate_recommendations(self, guild_id: int):
        """Analyzes guild metrics to produce actionable insights."""
        
        # 1. Verification Check
        community_db = self.bot.get_cog("CommunityCog")
        if community_db:
            settings = await community_db.db.get_settings(guild_id)
            if not settings.get("verified_role_id"):
                await self.db.save_recommendation(
                    guild_id,
                    "Enterprise verification is disabled. Enable button verification to protect against automated bot raids.",
                    "High"
                )

        # 2. Staff Performance Check
        support_cog = self.bot.get_cog("SupportCog")
        if support_cog:
            staff_data = await support_cog.db.db.fetchall(
                "SELECT user_id, tickets_claimed FROM veyra_staff_performance WHERE guild_id = ?", 
                (guild_id,)
            )
            inactive = [s for s in staff_data if s[1] == 0]
            if inactive:
                await self.db.save_recommendation(
                    guild_id,
                    f"You have {len(inactive)} staff members who have not claimed any tickets recently. Consider reviewing inactive staff.",
                    "Medium"
                )

        # 3. Security Check
        sec_cog = self.bot.get_cog("SecurityCog")
        if sec_cog:
            score = await sec_cog.db.get_security_score(guild_id)
            if score < 75:
                await self.db.save_recommendation(
                    guild_id,
                    f"Guild security score is low ({score}/100). Review recent security incidents and consider increasing auto-moderation strictness.",
                    "High"
                )
