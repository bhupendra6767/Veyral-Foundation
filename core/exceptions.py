from __future__ import annotations
import traceback
import discord
from discord import app_commands
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("errors")

# ── Custom Exception Hierarchy ─────────────────────────────────────────────────

class VeyraError(Exception):
    """Base exception for all Veyra Enterprise errors."""

class ConfigurationError(VeyraError):
    """Raised when bot or module configuration is invalid or missing."""

class DatabaseError(VeyraError):
    """Raised when a database operation fails unrecoverably."""

class PermissionDeniedError(VeyraError):
    """Raised when an operation is attempted without sufficient permissions."""

class DiscordAPIError(VeyraError):
    """Raised when a Discord API call fails in a context where it must succeed."""
    def __init__(self, message: str, original: Exception | None = None):
        super().__init__(message)
        self.original = original

class ValidationError(VeyraError):
    """Raised when input data fails a validation check (e.g. SQL key whitelist)."""

class TransactionError(VeyraError):
    """Raised when a multi-step operation fails and partial changes were made."""
    def __init__(self, message: str, compensated: bool = False):
        super().__init__(message)
        self.compensated = compensated  # True if the compensating action succeeded


# ── App-Command Error Handler ──────────────────────────────────────────────────

class ExceptionHandler:
    """Centralized exception handler for bot and slash commands."""

    @staticmethod
    async def on_app_command_error(
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        cmd_name = interaction.command.name if interaction.command else "Unknown"

        # Interaction already acknowledged (e.g. maintenance mode responded first).
        # The command may have attempted a second response — this is not an error.
        if isinstance(error, app_commands.CommandInvokeError):
            if isinstance(error.original, discord.InteractionResponded):
                return
        if isinstance(error, discord.InteractionResponded):
            return

        # ── Gather context for developer log ──────────────────────────────────
        guild_id   = interaction.guild_id or "DM"
        guild_name = interaction.guild.name if interaction.guild else "N/A"
        channel_id = interaction.channel_id or "N/A"
        channel_name = "N/A"
        category_name = "N/A"
        if interaction.channel:
            channel_name = getattr(interaction.channel, "name", "N/A")
            if hasattr(interaction.channel, "category") and interaction.channel.category:
                category_name = interaction.channel.category.name

        user_name  = str(interaction.user)
        user_roles: list[str] = []
        if isinstance(interaction.user, discord.Member):
            user_roles = [r.name for r in interaction.user.roles]

        stack_trace = "".join(
            traceback.format_exception(type(error), error, error.__traceback__)
        )

        # Unwrap CommandInvokeError to get the real exception type
        real_error = error
        if isinstance(error, app_commands.CommandInvokeError):
            real_error = error.original

        log.error(
            f"\n--- VEYRA EXCEPTION REPORT ---\n"
            f"Command:  {cmd_name}\n"
            f"Guild:    {guild_name} (ID: {guild_id})\n"
            f"Channel:  #{channel_name} (ID: {channel_id})\n"
            f"Category: {category_name}\n"
            f"User:     {user_name} (Roles: {user_roles})\n"
            f"Type:     {type(real_error).__name__}\n"
            f"Message:  {real_error}\n"
            f"Trace:\n{stack_trace}"
            f"------------------------------"
        )

        # ── User-facing message (never expose internal details) ────────────────
        if isinstance(error, app_commands.CommandOnCooldown):
            msg = f"This command is on cooldown. Try again in {error.retry_after:.2f}s."
        elif isinstance(error, app_commands.MissingPermissions):
            msg = "You do not have the required permissions to execute this command."
        elif isinstance(error, app_commands.CheckFailure):
            # CheckFailure messages are written to be user-safe
            msg = str(error)
        elif isinstance(real_error, ValidationError):
            msg = f"Invalid input: {real_error}"
        elif isinstance(real_error, ConfigurationError):
            msg = "This module is not configured yet. Ask a Founder to run `/auto setup`."
        elif isinstance(real_error, DatabaseError):
            msg = "A database error occurred. This has been logged and will be investigated."
        elif isinstance(real_error, TransactionError):
            compensated = getattr(real_error, "compensated", False)
            msg = (
                "The operation failed and was rolled back successfully."
                if compensated
                else "The operation failed. Some changes may need manual cleanup."
            )
        else:
            msg = "An unexpected error occurred. This has been logged."

        try:
            if not interaction.response.is_done():
                await interaction.response.send_message(msg, ephemeral=True)
            else:
                await interaction.followup.send(msg, ephemeral=True)
        except Exception as send_err:
            log.warning(f"Failed to deliver error message to user: {send_err}")
