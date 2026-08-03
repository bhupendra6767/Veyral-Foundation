import discord
from discord.ext import commands
from community.database import CommunityDatabase
from community.experience_ui import VerificationView
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")


class VerificationSystem(commands.Cog):
    """Enterprise Verification Engine with persistent buttons, logging, and rejoin handling."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db

    async def cog_load(self):
        self.bot.add_view(VerificationView())

    # ── Verification button ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        custom_id = (
            interaction.data.get("custom_id")
            if interaction.data and isinstance(interaction.data, dict)
            else None
        )
        if not custom_id or custom_id != "veyra_verify_btn":
            return
        if not interaction.guild:
            await interaction.response.send_message(
                "This button can only be used in a server.", ephemeral=True
            )
            return

        await self._verify_member(interaction)

    async def _verify_member(self, interaction: discord.Interaction):
        # Defer immediately — prevents "Application did not respond" on any slow path
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return  # Already responded or timed out

        guild_id = interaction.guild.id
        user_id = interaction.user.id

        # Load settings
        try:
            settings = await self.db.get_settings(guild_id)
        except Exception as e:
            log.error(f"VerificationSystem: failed to fetch settings for guild {guild_id}: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "System Error",
                    "Failed to load server configuration. Please try again.",
                ),
                ephemeral=True,
            )
            return

        role_id = settings.get("verified_role_id")

        # ── Resolve the Verified role (stored ID → find by name → create) ──────
        role = None

        if role_id:
            role = interaction.guild.get_role(int(role_id))
            if not role:
                # Stale ID — try to find by name
                role = (
                    discord.utils.get(interaction.guild.roles, name="✅・Verified")
                    or discord.utils.get(interaction.guild.roles, name="Verified")
                )
                if role:
                    await self.db.update_setting(guild_id, "verified_role_id", role.id)
                    log.warning(
                        f"VerificationSystem: healed stale verified_role_id → {role.id} "
                        f"for guild {guild_id}"
                    )
        else:
            # No ID stored — auto-discover by name
            role = (
                discord.utils.get(interaction.guild.roles, name="✅・Verified")
                or discord.utils.get(interaction.guild.roles, name="Verified")
            )
            if role:
                await self.db.update_setting(guild_id, "verified_role_id", role.id)
                log.info(
                    f"VerificationSystem: auto-discovered verified role {role.id} "
                    f"in guild {guild_id}"
                )

        # Still no role — create it automatically
        if not role:
            try:
                role = await interaction.guild.create_role(
                    name="Verified",
                    permissions=discord.Permissions(
                        read_messages=True,
                        send_messages=True,
                        read_message_history=True,
                        connect=True,
                        speak=True,
                    ),
                    color=discord.Color.green(),
                    reason="Veyra: auto-created Verified role",
                )
                await self.db.update_setting(guild_id, "verified_role_id", role.id)
                log.info(
                    f"VerificationSystem: auto-created Verified role {role.id} "
                    f"in guild {guild_id}"
                )
            except discord.Forbidden:
                await interaction.followup.send(
                    embed=PremiumEmbed.error(
                        "⚠️ Missing Permissions",
                        "I don't have permission to create roles.\n\n"
                        "Please ask a server admin to create a **Verified** role "
                        "and run `/auto setup`.",
                    ),
                    ephemeral=True,
                )
                return
            except Exception as e:
                log.error(
                    f"VerificationSystem: failed to create Verified role "
                    f"in guild {guild_id}: {e}"
                )
                await interaction.followup.send(
                    embed=PremiumEmbed.error(
                        "System Error", f"Could not create the Verified role: {e}"
                    ),
                    ephemeral=True,
                )
                return

        # ── Already verified — premium success instead of error ────────────────
        if role in interaction.user.roles:
            await interaction.followup.send(
                embed=PremiumEmbed.success(
                    "✅ Already Verified",
                    f"You're already a verified member of **{interaction.guild.name}**, "
                    f"{interaction.user.mention}!\n\n"
                    "You have full access to the community.",
                ),
                ephemeral=True,
            )
            return

        # ── Assign Verified role ───────────────────────────────────────────────
        try:
            await interaction.user.add_roles(role, reason="Veyra Enterprise Verification")
        except discord.Forbidden:
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "⚠️ Missing Permissions",
                    "I don't have permission to assign the Verified role.\n\n"
                    "Please ensure my role is positioned **above** the Verified role "
                    "in Server Settings → Roles.",
                ),
                ephemeral=True,
            )
            return
        except discord.HTTPException as e:
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", f"Failed to assign role: {e}"),
                ephemeral=True,
            )
            return

        # ── Remove Unverified role if present ─────────────────────────────────
        unverified_role = discord.utils.get(
            interaction.user.roles, name="🔒・Unverified"
        ) or discord.utils.get(interaction.user.roles, name="Unverified")
        if unverified_role:
            try:
                await interaction.user.remove_roles(
                    unverified_role,
                    reason="Veyra: removing Unverified role after verification",
                )
            except Exception as e:
                log.warning(
                    f"VerificationSystem: could not remove Unverified role "
                    f"from {user_id}: {e}"
                )

        # ── Log to database ───────────────────────────────────────────────────
        try:
            await self.db.log_verification(guild_id, user_id, "success")
        except Exception as db_err:
            log.error(
                f"DB log_verification failed for user {user_id}: {db_err}. Reversing role."
            )
            try:
                await interaction.user.remove_roles(
                    role, reason="Veyra: verification log failed"
                )
            except Exception:
                pass
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "System Error",
                    "Verification failed due to a database error. Please try again.",
                ),
                ephemeral=True,
            )
            return

        # ── Log to Discord channel ────────────────────────────────────────────
        await self._log_verification(interaction.guild, interaction.user, role, "Verified")

        await interaction.followup.send(
            embed=PremiumEmbed.success(
                "✅ Verification Successful",
                f"Welcome to **{interaction.guild.name}**, {interaction.user.mention}!\n\n"
                "You now have full access to the community.",
            ),
            ephemeral=True,
        )
        log.info(f"User {user_id} verified in guild {guild_id}")

    # ── Rejoin handling ────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Re-applies the verified role when a previously verified member rejoins."""
        if member.bot:
            return

        guild_id = member.guild.id
        user_id = member.id

        try:
            was_verified = await self.db.has_been_verified(guild_id, user_id)
        except Exception as e:
            log.error(f"VerificationSystem: on_member_join DB error for {user_id}: {e}")
            return

        if not was_verified:
            return

        try:
            settings = await self.db.get_settings(guild_id)
        except Exception:
            return

        role_id = settings.get("verified_role_id")
        if not role_id:
            return

        role = member.guild.get_role(int(role_id))
        if not role:
            return

        try:
            await member.add_roles(role, reason="Veyra: re-applying verified role on rejoin")
            await self._log_verification(member.guild, member, role, "Re-verified on Rejoin")
            log.info(
                f"Re-applied verified role to rejoining user {user_id} in guild {guild_id}"
            )
        except discord.Forbidden:
            log.warning(
                f"Cannot re-apply verified role to {user_id} in guild {guild_id}: Forbidden"
            )
        except Exception as e:
            log.error(f"Error re-applying verified role for {user_id}: {e}")

    # ── Panel deploy ──────────────────────────────────────────────────────────

    async def setup_verification_panel(self, channel: discord.TextChannel):
        """Deploys or updates the verification panel. Edits existing bot messages to avoid duplicates."""
        embed = PremiumEmbed(
            title="🛡️ Community Verification",
            description=(
                "Welcome to the server!\n\n"
                "To gain access to the rest of the community, please verify yourself "
                "by clicking the button below.\n\n"
                "This helps us keep the community safe from automated bots and raids."
            ),
            color=PremiumEmbed.SUCCESS_COLOR,
        )
        embed.add_field(
            name="🔒 Why do we verify?",
            value="Verification protects our community from bots and bad actors.",
            inline=False,
        )

        # Edit existing panel message instead of sending a duplicate
        try:
            async for message in channel.history(limit=50):
                if (
                    message.author.id == self.bot.user.id
                    and message.embeds
                    and message.embeds[0].title
                    and "Verification" in message.embeds[0].title
                ):
                    await message.edit(embed=embed, view=VerificationView())
                    return
        except Exception as e:
            log.warning(
                f"VerificationSystem: could not scan channel history for existing panel: {e}"
            )

        await channel.send(embed=embed, view=VerificationView())

    async def repair_verification_panel(self, guild: discord.Guild):
        """
        Called by /repair. Finds or recreates the verification channel and
        redeploys the panel. Returns the channel, or None if creation failed.
        """
        try:
            settings = await self.db.get_settings(guild.id)
        except Exception:
            settings = {}

        channel_id = settings.get("verification_channel_id")
        channel = None

        if channel_id:
            channel = guild.get_channel(int(channel_id))

        if not channel:
            # Try to find by common names
            channel = (
                discord.utils.get(guild.text_channels, name="✅・verify-here")
                or discord.utils.get(guild.text_channels, name="verify-here")
                or discord.utils.get(guild.text_channels, name="verification")
            )

        if not channel:
            # Recreate the channel
            try:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(
                        read_messages=True,
                        send_messages=False,
                    ),
                    guild.me: discord.PermissionOverwrite(
                        read_messages=True,
                        send_messages=True,
                        manage_messages=True,
                    ),
                }
                channel = await guild.create_text_channel(
                    name="verify-here",
                    overwrites=overwrites,
                    reason="Veyra: auto-recreated verification channel via /repair",
                )
                log.info(
                    f"VerificationSystem: recreated verification channel "
                    f"{channel.id} in guild {guild.id}"
                )
            except discord.Forbidden:
                log.warning(
                    f"VerificationSystem: cannot create verification channel "
                    f"in guild {guild.id}: Forbidden"
                )
                return None
            except Exception as e:
                log.error(
                    f"VerificationSystem: failed to recreate verification channel "
                    f"in guild {guild.id}: {e}"
                )
                return None

        # Persist channel ID
        try:
            await self.db.update_setting(guild.id, "verification_channel_id", channel.id)
        except Exception as e:
            log.warning(f"VerificationSystem: could not save verification_channel_id: {e}")

        await self.setup_verification_panel(channel)
        return channel

    # ── Discord log helper ────────────────────────────────────────────────────

    async def _log_verification(
        self,
        guild: discord.Guild,
        member: discord.Member,
        role: discord.Role,
        action: str,
    ):
        log_channel = discord.utils.get(
            guild.text_channels, name="👋・join-logs"
        ) or discord.utils.get(guild.text_channels, name="join-logs")
        if not log_channel:
            return
        try:
            now = discord.utils.utcnow()
            embed = PremiumEmbed(
                title=f"✅ {action}",
                description=f"{member.mention} (`{member}`) has been verified.",
                color=PremiumEmbed.SUCCESS_COLOR,
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            embed.add_field(name="Member", value=f"{member.mention}\n`{member.id}`", inline=True)
            embed.add_field(name="Role Given", value=role.mention, inline=True)
            embed.add_field(name="Guild", value=f"{guild.name}\n`{guild.id}`", inline=True)
            embed.add_field(
                name="Time",
                value=f"<t:{int(now.timestamp())}:F>",
                inline=True,
            )
            await log_channel.send(embed=embed)
        except Exception as e:
            log.warning(f"VerificationSystem: could not post to join-logs: {e}")
