import discord
from infrastructure.embeds import PremiumEmbed

class UnifiedDashboardEmbed(PremiumEmbed):
    @classmethod
    def create(cls, guild: discord.Guild, sys_health: dict, bot_stats: dict):
        embed = cls.analytics("🚀 Veyra Enterprise Unified Dashboard", "Final Release Candidate 1 (RC1)")
        embed.add_field(name="Bot Status", value=f"Version: 1.0.0-RC1\nLatency: {bot_stats.get('latency', 0)}ms", inline=True)
        embed.add_field(name="System Health", value=f"CPU: {sys_health.get('cpu', 0)}%\nRAM: {sys_health.get('ram_mb', 0)}MB", inline=True)
        embed.add_field(name="Database", value=f"Ping: {sys_health.get('db_ping', 0)}ms", inline=True)
        embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
        return embed

class SetupWizardView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        # Dummy button for foundational wizard
        self.add_item(discord.ui.Button(label="Start Setup", style=discord.ButtonStyle.primary, custom_id="wizard_start"))
