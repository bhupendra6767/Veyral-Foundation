import discord
from discord.ext import commands
from discord import app_commands

from infrastructure.database import InfrastructureDatabase
from infrastructure.setup_engine import SetupEngine
from infrastructure.permissions import founder_only, PermissionEngine
from infrastructure.embeds import PremiumEmbed
from infrastructure.ui import UIManager
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("system")


class InfrastructureCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.infra_db = InfrastructureDatabase(self.db)
        self.setup_engine = SetupEngine(self.infra_db)

    async def cog_load(self):
        await self.infra_db.init_schema()
        # Run startup validation for all connected guilds (non-blocking)
        for guild in self.bot.guilds:
            try:
                await self.setup_engine.run_startup_validation(guild)
            except Exception as e:
                log.warning(f"[Startup Validation] Guild {guild.id} validation failed (non-fatal): {e}")

    # ── /auto group ───────────────────────────────────────────────────────────

    auto_group = app_commands.Group(name="auto", description="Automated infrastructure management commands.")

    @auto_group.command(name="setup", description="Automatically constructs the premium server infrastructure.")
    @founder_only()
    async def auto_setup(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        embed = PremiumEmbed.warning(
            title="⚙️ Auto Setup Initialization",
            description=(
                "This will deploy the full **Veyra Enterprise** server structure including categories, "
                "channels, roles, permission overwrites, and content panels.\n\n"
                "• Existing channels with matching names will be linked and repaired.\n"
                "• Nothing will be deleted — only created or fixed.\n"
                "• This operation may take a few minutes.\n\n"
                "**Do you wish to proceed?**"
            )
        )
        confirmed = await UIManager.prompt_confirmation(interaction, embed)
        if not confirmed:
            await interaction.followup.send(embed=PremiumEmbed.info("Cancelled", "Setup operation cancelled."), ephemeral=True)
            return

        msg = await interaction.followup.send(
            embed=PremiumEmbed.info("⏳ Processing", "Building infrastructure… This may take a moment depending on Discord rate limits."),
            ephemeral=True
        )

        summary = await self.setup_engine.execute_setup(interaction.guild, self.bot)

        result_embed = PremiumEmbed.success(
            title="✅ Auto Setup Complete",
            description="The **Veyra Enterprise** server structure has been successfully deployed."
        )
        result_embed.add_field(name="👑 Roles",       value=f"Created: **{summary['roles_created']}**\nRepaired: **{summary['roles_repaired']}**",         inline=True)
        result_embed.add_field(name="📁 Categories",  value=f"Created: **{summary['categories_created']}**\nRepaired: **{summary['categories_repaired']}**", inline=True)
        result_embed.add_field(name="💬 Channels",    value=f"Created: **{summary['channels_created']}**\nRepaired: **{summary['channels_repaired']}**",     inline=True)
        result_embed.add_field(name="🖼️ Panels",      value=f"Restored: **{summary['panels_restored']}**", inline=True)
        result_embed.add_field(name="⚠️ Skipped",     value=f"**{summary.get('skipped', 0)}**", inline=True)
        result_embed.add_field(name="❌ Failed",       value=f"**{summary.get('failed', 0)}**", inline=True)
        result_embed.set_footer(text=f"Completed in {summary.get('execution_time', 0)}s • Use /auto status to verify infrastructure health.")

        await msg.edit(embed=result_embed)
        log.info(f"Auto setup completed in guild {interaction.guild.id} — {summary}")

    @auto_group.command(name="status", description="Displays the current health and status of the server infrastructure.")
    @founder_only()
    async def auto_status(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        status = await self.infra_db.get_guild_setup_status(interaction.guild.id)

        roles = await self.infra_db.get_all_roles(interaction.guild.id)
        channels = await self.infra_db.get_all_channels(interaction.guild.id)

        missing_roles = [r_type for r_type, r_id in roles if not interaction.guild.get_role(r_id)]
        missing_channels = [c_purpose for c_purpose, c_id, _ in channels if not interaction.guild.get_channel(c_id)]

        embed = PremiumEmbed.info(
            title="📊 Infrastructure Status",
            description=f"Setup status: **{status.upper()}**"
        )
        embed.add_field(
            name="🗄️ Database Tracking",
            value=f"Roles tracked: **{len(roles)}**\nChannels tracked: **{len(channels)}**",
            inline=True
        )

        if missing_roles or missing_channels:
            embed.color = PremiumEmbed.WARN_COLOR
            missing_detail = ""
            if missing_roles:
                missing_detail += f"**Missing Roles ({len(missing_roles)}):**\n" + "\n".join(f"• `{r}`" for r in missing_roles[:8])
            if missing_channels:
                if missing_detail:
                    missing_detail += "\n\n"
                missing_detail += f"**Missing Channels ({len(missing_channels)}):**\n" + "\n".join(f"• `{c}`" for c in missing_channels[:8])
            embed.add_field(
                name="⚠️ Issues Detected",
                value=missing_detail + "\n\n*Run `/repair` to resolve all issues automatically.*",
                inline=False
            )
        else:
            embed.color = PremiumEmbed.SUCCESS_COLOR
            embed.add_field(
                name="✅ Health Check",
                value="All tracked infrastructure is present and in optimal condition.",
                inline=False
            )

        sys_metrics = self.bot.health.get_system_metrics()
        embed.add_field(
            name="⚙️ System Diagnostics",
            value=f"Loaded modules: **{sys_metrics['loaded_modules']}**\nRAM usage: **{sys_metrics['ram_usage_mb']:.2f} MB**",
            inline=False
        )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── /repair ───────────────────────────────────────────────────────────────

    @app_commands.command(name="repair", description="Repair all missing infrastructure, panels, and broken DB records without deleting anything.")
    @founder_only()
    async def repair(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        embed = PremiumEmbed.warning(
            title="🔧 Infrastructure Repair",
            description=(
                "This will perform a full **non-destructive repair** of the server infrastructure.\n\n"
                "**What will be repaired:**\n"
                "• Missing or broken roles and permissions\n"
                "• Missing or broken categories and channels\n"
                "• Wrong channel topics and slowmode settings\n"
                "• Missing verification, ticket, suggestion, and welcome panels\n"
                "• Stale database records with incorrect IDs\n"
                "• Missing module settings (verification, tickets, suggestions)\n\n"
                "⚠️ **Nothing will be deleted.** Only missing items will be created and broken items will be fixed.\n\n"
                "**Do you wish to proceed?**"
            )
        )
        confirmed = await UIManager.prompt_confirmation(interaction, embed)
        if not confirmed:
            await interaction.followup.send(embed=PremiumEmbed.info("Cancelled", "Repair operation cancelled."), ephemeral=True)
            return

        msg = await interaction.followup.send(
            embed=PremiumEmbed.info("⏳ Repairing", "Running full infrastructure repair… This may take a moment."),
            ephemeral=True
        )

        report = await self.setup_engine.execute_repair(interaction.guild, self.bot)

        # Build result embed
        result_embed = PremiumEmbed.success(
            title="✅ Repair Complete",
            description="Full infrastructure repair has been completed successfully."
        )

        # ── Counts row 1: structure ───────────────────────────────────────────
        result_embed.add_field(
            name="👑 Roles",
            value=f"Created: **{report['roles_created']}**\nRepaired: **{report['roles_repaired']}**\nFixed: **{report.get('roles_fixed', 0)}**",
            inline=True
        )
        result_embed.add_field(
            name="📁 Categories",
            value=f"Created: **{report['categories_created']}**\nRepaired: **{report['categories_repaired']}**",
            inline=True
        )
        result_embed.add_field(
            name="💬 Channels",
            value=f"Created: **{report['channels_created']}**\nRepaired: **{report['channels_repaired']}**",
            inline=True
        )
        # ── Counts row 2: content & data ──────────────────────────────────────
        result_embed.add_field(
            name="🖼️ Panels Restored",
            value=f"**{report['panels_restored']}**",
            inline=True
        )
        result_embed.add_field(
            name="📝 Messages Recreated",
            value=f"**{report.get('messages_recreated', 0)}**",
            inline=True
        )
        result_embed.add_field(
            name="✏️ Topics Updated",
            value=f"**{report.get('topics_updated', 0)}**",
            inline=True
        )
        # ── Counts row 3: permissions & db ────────────────────────────────────
        result_embed.add_field(
            name="🔐 Permissions Fixed",
            value=f"**{report.get('permissions_fixed', 0)}**",
            inline=True
        )
        result_embed.add_field(
            name="🗄️ Database Fixed",
            value=f"Records re-linked: **{report['db_records_fixed']}**\nSelf-healed: **{report.get('db_healed', 0)}**",
            inline=True
        )
        result_embed.add_field(
            name="⚠️ Skipped / ❌ Failed",
            value=f"Skipped: **{report.get('skipped', 0)}**\nFailed: **{report.get('failed', 0)}**",
            inline=True
        )

        # ── Issues found/fixed summary ────────────────────────────────────────
        total_issues = len(report["issues_found"])
        if total_issues > 0:
            fixed_lines = "\n".join(f"✅ {fix}" for fix in report["issues_fixed"][:10])
            if len(report["issues_fixed"]) > 10:
                fixed_lines += f"\n… and {len(report['issues_fixed']) - 10} more"
            result_embed.add_field(
                name=f"🔍 Issues Found & Fixed ({total_issues})",
                value=fixed_lines or "All items repaired successfully.",
                inline=False
            )
        else:
            result_embed.add_field(
                name="🔍 Diagnostics",
                value="✅ No structural issues found. All infrastructure was already in good health.",
                inline=False
            )

        result_embed.set_footer(text=f"Completed in {report.get('execution_time', 0)}s • Use /auto status to verify infrastructure health.")
        await msg.edit(embed=result_embed)
        log.info(f"Repair completed in guild {interaction.guild.id} — {report}")

    # ── /reset ────────────────────────────────────────────────────────────────

    @app_commands.command(name="reset", description="Completely reset all Veyra-created infrastructure. DESTRUCTIVE — requires double confirmation.")
    @founder_only()
    async def reset(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        # First confirmation
        embed_1 = PremiumEmbed.error(
            title="🚨 Infrastructure Reset — First Warning",
            description=(
                "⚠️ **This is a destructive operation.**\n\n"
                "This will **permanently delete** every channel, category, and role that was "
                "created by Veyra Enterprise, and will clear all associated database records.\n\n"
                "**What will be deleted:**\n"
                "• All Veyra-created text and voice channels\n"
                "• All Veyra-created categories\n"
                "• All Veyra-created roles\n"
                "• All infrastructure, ticket, verification, and suggestion settings\n\n"
                "**What will NOT be touched:**\n"
                "• Channels, categories, or roles not created by Veyra\n"
                "• Member data, messages, or third-party bot data\n\n"
                "**This cannot be undone.** Do you wish to continue?"
            )
        )
        confirmed_1 = await UIManager.prompt_confirmation(interaction, embed_1)
        if not confirmed_1:
            await interaction.followup.send(embed=PremiumEmbed.info("Cancelled", "Reset operation cancelled. Nothing was changed."), ephemeral=True)
            return

        # Second confirmation (double-confirm for destructive actions)
        embed_2 = PremiumEmbed.error(
            title="🚨 Final Confirmation Required",
            description=(
                f"**You are about to reset the entire Veyra Enterprise infrastructure for `{interaction.guild.name}`.**\n\n"
                "This is your **final warning**. All Veyra-created channels, categories, and roles will be permanently deleted.\n\n"
                "Click **Confirm** one more time to proceed. There is no undo."
            )
        )
        confirmed_2 = await UIManager.prompt_confirmation(interaction, embed_2)
        if not confirmed_2:
            await interaction.followup.send(embed=PremiumEmbed.info("Cancelled", "Reset operation cancelled. Nothing was changed."), ephemeral=True)
            return

        msg = await interaction.followup.send(
            embed=PremiumEmbed.warning("⏳ Resetting", "Deleting all Veyra-created infrastructure… This may take a few minutes."),
            ephemeral=True
        )

        summary = await self.setup_engine.execute_reset(interaction.guild)

        result_embed = PremiumEmbed.success(
            title="🔄 Reset Complete",
            description=f"All Veyra Enterprise infrastructure for **{interaction.guild.name}** has been removed."
        )
        result_embed.add_field(name="💬 Channels Deleted",    value=f"**{summary['channels_deleted']}**",    inline=True)
        result_embed.add_field(name="🧵 Threads Deleted",     value=f"**{summary.get('threads_deleted', 0)}**", inline=True)
        result_embed.add_field(name="📁 Categories Deleted",  value=f"**{summary['categories_deleted']}**",  inline=True)
        result_embed.add_field(name="👑 Roles Deleted",       value=f"**{summary['roles_deleted']}**",       inline=True)
        result_embed.add_field(name="⚠️ Skipped (protected)", value=f"**{summary.get('skipped', 0)}**",      inline=True)
        result_embed.add_field(name="🗄️ DB Records Cleared",  value=f"**{summary['db_records_cleared']}**",  inline=True)

        if summary.get("errors"):
            error_text = "\n".join(f"• {e}" for e in summary["errors"][:5])
            result_embed.add_field(name="❌ Errors", value=error_text, inline=False)

        result_embed.add_field(
            name="🔄 Next Steps",
            value="Run `/auto setup` to redeploy the full infrastructure from scratch.",
            inline=False
        )
        result_embed.color = PremiumEmbed.WARN_COLOR
        result_embed.set_footer(text=f"Completed in {summary.get('execution_time', 0)}s")

        await msg.edit(embed=result_embed)
        log.info(f"Reset completed in guild {interaction.guild.id} — {summary}")


    # ── /rebuild ──────────────────────────────────────────────────────────────

    @app_commands.command(name="rebuild", description="Diff the server against the Veyra structure and fix everything that is missing, broken, or wrong.")
    @founder_only()
    async def rebuild(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        embed = PremiumEmbed.warning(
            title="🔨 Infrastructure Rebuild",
            description=(
                "This will **scan** the server against the full Veyra Enterprise structure, "
                "then automatically fix every issue found.\n\n"
                "**What rebuild does:**\n"
                "• Missing roles, categories, channels → **create**\n"
                "• Broken roles or categories → **repair**\n"
                "• Wrong permissions → **fix**\n"
                "• Wrong channel topics → **fix**\n"
                "• Missing or deleted panels → **repost**\n"
                "• Wrong role hierarchy → **fix**\n\n"
                "⚠️ **Nothing will be deleted.** This is a non-destructive operation.\n\n"
                "**Do you wish to proceed?**"
            )
        )
        confirmed = await UIManager.prompt_confirmation(interaction, embed)
        if not confirmed:
            await interaction.followup.send(embed=PremiumEmbed.info("Cancelled", "Rebuild operation cancelled."), ephemeral=True)
            return

        msg = await interaction.followup.send(
            embed=PremiumEmbed.info("⏳ Scanning & Rebuilding", "Diffing server structure and repairing all issues… This may take a moment."),
            ephemeral=True
        )

        report = await self.setup_engine.execute_rebuild(interaction.guild, self.bot)
        diff = report.get("diff", {})

        result_embed = PremiumEmbed.success(
            title="✅ Rebuild Complete",
            description=(
                f"Server structure has been scanned and rebuilt. "
                f"**{report.get('total_issues_found', 0)}** issue(s) found and resolved."
            )
        )

        # Diff summary
        diff_lines = []
        if diff.get("roles_missing"):
            diff_lines.append(f"👑 **Missing roles:** {', '.join(f'`{r}`' for r in diff['roles_missing'][:5])}")
        if diff.get("roles_broken"):
            diff_lines.append(f"🔧 **Broken roles:** {', '.join(f'`{r}`' for r in diff['roles_broken'][:5])}")
        if diff.get("categories_missing"):
            diff_lines.append(f"📁 **Missing categories:** {', '.join(f'`{c}`' for c in diff['categories_missing'][:5])}")
        if diff.get("channels_missing"):
            diff_lines.append(f"💬 **Missing channels:** {len(diff['channels_missing'])} channel(s)")
        if diff.get("channels_wrong_topic"):
            diff_lines.append(f"✏️ **Wrong topics:** {len(diff['channels_wrong_topic'])} channel(s)")
        if diff.get("panels_missing"):
            diff_lines.append(f"🖼️ **Missing panels:** {', '.join(f'`{p}`' for p in diff['panels_missing'])}")
        if diff.get("hierarchy_wrong"):
            diff_lines.append("📊 **Role hierarchy:** out of order")
        if diff.get("db_stale", 0) > 0:
            diff_lines.append(f"🗄️ **Stale DB records:** {diff['db_stale']} re-linked")

        if diff_lines:
            result_embed.add_field(
                name="🔍 Issues Detected",
                value="\n".join(diff_lines) or "None",
                inline=False
            )
        else:
            result_embed.add_field(
                name="🔍 Scan Result",
                value="✅ Server structure was already fully correct. No issues found.",
                inline=False
            )

        # ── Fix summary row 1: structure ─────────────────────────────────────
        result_embed.add_field(
            name="👑 Roles",
            value=f"Created: **{report['roles_created']}**\nRepaired: **{report['roles_repaired']}**\nFixed: **{report.get('roles_fixed', 0)}**",
            inline=True
        )
        result_embed.add_field(
            name="📁 Categories",
            value=f"Created: **{report['categories_created']}**\nRepaired: **{report['categories_repaired']}**",
            inline=True
        )
        result_embed.add_field(
            name="💬 Channels",
            value=f"Created: **{report['channels_created']}**\nRepaired: **{report['channels_repaired']}**",
            inline=True
        )
        # ── Fix summary row 2: content & data ─────────────────────────────────
        result_embed.add_field(name="🖼️ Panels Reposted",    value=f"**{report['panels_restored']}**",            inline=True)
        result_embed.add_field(name="📝 Messages Recreated", value=f"**{report.get('messages_recreated', 0)}**",  inline=True)
        result_embed.add_field(name="✏️ Topics Updated",      value=f"**{report.get('topics_updated', 0)}**",      inline=True)
        # ── Fix summary row 3: permissions & db ───────────────────────────────
        result_embed.add_field(name="🔐 Permissions Fixed",   value=f"**{report.get('permissions_fixed', 0)}**",   inline=True)
        result_embed.add_field(
            name="🗄️ Database Fixed",
            value=f"Re-linked: **{report.get('db_records_fixed', 0)}**\nHealed: **{report.get('db_healed', 0)}**",
            inline=True
        )
        result_embed.add_field(
            name="⚠️ Skipped / ❌ Failed",
            value=f"Skipped: **{report.get('skipped', 0)}**\nFailed: **{report.get('failed', 0)}**",
            inline=True
        )

        result_embed.set_footer(text=f"Completed in {report.get('execution_time', 0)}s • Use /auto status to verify infrastructure health.")
        await msg.edit(embed=result_embed)
        log.info(f"Rebuild completed in guild {interaction.guild.id} — issues_found={report.get('total_issues_found', 0)} report={report}")


async def setup(bot):
    await bot.add_cog(InfrastructureCog(bot))
