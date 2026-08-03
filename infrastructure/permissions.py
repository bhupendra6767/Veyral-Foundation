import discord
from discord import app_commands
from core.database import DatabaseManager

class PermissionEngine:
    """Centralized permission engine for validating module access."""
    
    def __init__(self, db: DatabaseManager):
        self.db = db

    async def get_founder_role(self, guild_id: int) -> int | None:
        """Fetch the Founder role ID from the database for a specific guild."""
        row = await self.db.fetchone("SELECT role_id FROM veyra_roles WHERE guild_id = ? AND role_type = 'Founder'", (guild_id,))
        if row:
            return row[0]
        return None

    async def is_founder(self, interaction: discord.Interaction) -> bool:
        """Check if a user is a Founder (either Guild Owner or has the Founder role)."""
        if not interaction.guild:
            return False
        if interaction.guild.owner_id == interaction.user.id:
            return True
            
        founder_role_id = await self.get_founder_role(interaction.guild.id)
        if founder_role_id:
            role = interaction.guild.get_role(founder_role_id)
            if role and role in interaction.user.roles:
                return True
                
        return False

def founder_only():
    """App command check for Founder-only commands."""
    async def predicate(interaction: discord.Interaction) -> bool:
        if not interaction.guild:
            raise app_commands.CheckFailure("This command can only be used inside a server.")

        db = getattr(interaction.client, "db", None)
        if not db:
            raise app_commands.CheckFailure("Database not accessible for permission check.")
            
        engine = PermissionEngine(db)
        is_founder = await engine.is_founder(interaction)
        
        if not is_founder:
            raise app_commands.CheckFailure("This command is restricted to Founders.")
        return True
        
    return app_commands.check(predicate)
