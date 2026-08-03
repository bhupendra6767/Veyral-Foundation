import discord
from content.content_database import ContentDatabase
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("content")

class RoutingSystem:
    """Handles routing classified content to the correct Discord channels."""
    
    def __init__(self, bot, db: ContentDatabase):
        self.bot = bot
        self.db = db

    async def route_content(self, guild_id: int, embed: discord.Embed, category: str, content_hash: str, title: str, url: str, source_id: int):
        channel_id = await self.db.get_route(guild_id, category)
        
        if not channel_id:
            # Check if there is an 'All' route
            channel_id = await self.db.get_route(guild_id, "All")
            
        if not channel_id:
            log.info(f"No route found for category '{category}' in guild {guild_id}")
            return
            
        guild = self.bot.get_guild(guild_id)
        if not guild:
            return
            
        channel = guild.get_channel(channel_id)
        if not channel:
            log.warning(f"Routed channel {channel_id} not found in guild {guild_id}")
            return
            
        try:
            msg = await channel.send(embed=embed)
            await self.db.log_published(source_id, guild_id, content_hash, title, url, category, msg.id, channel_id)
        except discord.Forbidden:
            log.error(f"Missing permissions to send to routed channel {channel_id} in {guild_id}")
