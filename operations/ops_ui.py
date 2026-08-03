import discord
from infrastructure.embeds import PremiumEmbed
import time

class RecommendationView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        # Foundation for interactable recommendations (e.g. "Apply Fix" button)
        self.add_item(discord.ui.Button(label="Mark Resolved", style=discord.ButtonStyle.secondary, custom_id="veyra_ops_rec_resolve"))

class OpsDashboardEmbed(PremiumEmbed):
    @classmethod
    def create(cls, guild: discord.Guild, health_data: dict, score: int, tickets: dict, diagnostics: dict):
        embed = cls.info("📈 Enterprise Operations Dashboard", "Live systemic overview and intelligence summary.")
        
        # System Health
        embed.add_field(
            name="System Health",
            value=(
                f"CPU: {health_data.get('cpu', 0)}%\n"
                f"RAM: {health_data.get('ram_mb', 0)}MB\n"
                f"Latency: {health_data.get('latency', 0)}ms\n"
                f"DB Ping: {health_data.get('db_ping', 0)}ms"
            ),
            inline=True
        )

        # Security & Infrastructure
        errors = diagnostics.get('errors', [])
        embed.add_field(
            name="Security & Infra",
            value=(
                f"Security Score: {score}/100\n"
                f"Active Modules: {health_data.get('active_modules', 0)}\n"
                f"Config Errors: {len(errors)}"
            ),
            inline=True
        )
        
        # Operations
        embed.add_field(
            name="Support Engine",
            value=f"Open Tickets: {tickets['open']}\nClosed Tickets: {tickets['closed']}\nTotal Handled: {tickets['total']}",
            inline=False
        )
        
        errors = diagnostics.get('errors', [])
        if errors:
            embed.color = cls.WARN_COLOR
            err_str = "\n".join(errors[:3])
            if len(errors) > 3:
                err_str += "\n..."
            embed.add_field(name="Diagnostic Warnings", value=err_str, inline=False)
            
        embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
        return embed
