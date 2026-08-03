import discord
from discord.ext import commands
from discord import app_commands
from production.prod_database import ProductionDatabase
from production.prod_ui import PerformanceEmbed, TaskMonitorEmbed
from production.cache import global_cache
from infrastructure.permissions import founder_only
from infrastructure.embeds import PremiumEmbed

class ProductionCommands(commands.Cog):
    """Production Infrastructure Commands for Founders."""
    
    def __init__(self, bot, db: ProductionDatabase):
        self.bot = bot
        self.db = db

    prod_group = app_commands.Group(name="production", description="Production Infrastructure Engine commands.")

    @prod_group.command(name="performance", description="View production performance dashboard.")
    @founder_only()
    async def view_performance(self, interaction: discord.Interaction):
        cache_stats = global_cache.guild_settings.get_stats() # Just showing guild settings cache for now
        db_latency = await self.db.db.measure_latency()
        task_health = await self.db.get_task_health()
        
        perf_data = await self.db.db.fetchall("SELECT type, AVG(latency_ms) FROM veyra_performance_metrics GROUP BY type LIMIT 5")
        
        embed = PerformanceEmbed.create(cache_stats, db_latency, task_health, perf_data)
        
        # Add latency breakdowns
        if perf_data:
            perf_str = ""
            for p in perf_data:
                perf_str += f"{p[0]}: {p[1]:.2f}ms\n"
            embed.add_field(name="Average Latency", value=perf_str, inline=False)
            
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @prod_group.command(name="tasks", description="View supervised task monitor.")
    @founder_only()
    async def view_tasks(self, interaction: discord.Interaction):
        task_health = await self.db.get_task_health()
        embed = TaskMonitorEmbed.create(task_health)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @prod_group.command(name="cache_clear", description="Force clear all production caches.")
    @founder_only()
    async def clear_cache(self, interaction: discord.Interaction):
        global_cache.guild_settings.clear()
        global_cache.roles.clear()
        global_cache.channels.clear()
        global_cache.misc.clear()
        
        embed = PremiumEmbed.success("Cache Cleared", "All LRU caches have been successfully flushed.")
        await interaction.response.send_message(embed=embed, ephemeral=True)
