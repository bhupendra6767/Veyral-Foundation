import asyncio
import time
import discord
from discord.ext import commands
from support.ticket_database import TicketDatabase
from support.ticket_ui import (
    TicketCreationView, TicketControlsView, TicketCloseConfirmView,
    TicketModal, RenameTicketModal, AddUserModal, RemoveUserModal, TICKET_TYPES,
)
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("support")

# Cooldown period in seconds per user per guild
_TICKET_COOLDOWN = 60

# Common category names to search when the stored ID is stale
_CATEGORY_NAMES = ("🎫 Tickets", "Tickets", "Support Tickets", "Support", "ticket")


class TicketEngine(commands.Cog):
    """Enterprise Ticket Management Engine — modals, cooldown, duplicate prevention."""

    def __init__(self, bot, db: TicketDatabase):
        self.bot = bot
        self.db = db
        # In-memory cooldown: (guild_id, user_id) → last_ticket_time
        self._cooldowns: dict[tuple[int, int], float] = {}

    async def request_with_retry(self, func, *args, **kwargs):
        retries = 5
        delay = 1.0
        for attempt in range(retries):
            try:
                return await func(*args, **kwargs)
            except discord.HTTPException as e:
                if e.status == 429:
                    retry_after = getattr(e, "retry_after", delay)
                    log.warning(
                        f"[Rate Limit] HTTP 429 in TicketEngine on {func.__name__}. "
                        f"Retrying in {retry_after:.2f}s…"
                    )
                    await asyncio.sleep(retry_after)
                    delay *= 2.0
                else:
                    raise
        return await func(*args, **kwargs)

    async def cog_load(self):
        # Register persistent views so buttons/dropdowns survive restarts
        self.bot.add_view(TicketCreationView())   # static stub dropdown
        self.bot.add_view(TicketControlsView())
        self.bot.add_view(TicketCloseConfirmView())

    # ── Panel deployment ──────────────────────────────────────────────────────

    async def setup_panel(self, channel: discord.TextChannel):
        """Deploys or updates the premium ticket panel. Edits existing bot messages to avoid duplicates."""
        embed = PremiumEmbed.info(
            title="🎫 Veyra Support Center",
            description=(
                f"Welcome to the **{channel.guild.name}** Support Center.\n\n"
                "Our dedicated staff team is here to assist you. "
                "**Select your department from the dropdown below** to open a private, "
                "secure ticket. Please provide as much detail as possible for the fastest resolution."
            ),
        )
        for name, cfg in TICKET_TYPES.items():
            embed.add_field(name=f"{cfg['emoji']} {name}", value=cfg["description"][:60], inline=True)
        embed.add_field(name="\u200b", value="\u200b", inline=True)
        embed.add_field(
            name="⏱️ Response Times",
            value="Our team typically responds within **1–4 hours**. Stay patient and respectful.",
            inline=False,
        )

        # Edit existing panel message instead of sending a duplicate
        try:
            async for message in channel.history(limit=50):
                if (
                    message.author.id == self.bot.user.id
                    and message.embeds
                    and message.embeds[0].title
                    and "Support Center" in message.embeds[0].title
                ):
                    view = TicketCreationView(self.bot)
                    await message.edit(embed=embed, view=view)
                    return message
        except Exception as e:
            log.warning(f"TicketEngine: could not scan channel history for existing panel: {e}")

        view = TicketCreationView(self.bot)
        return await channel.send(embed=embed, view=view)

    async def repair_ticket_panel(self, guild: discord.Guild):
        """
        Called by /repair. Finds or recreates the ticket support channel and panel.
        Returns the channel, or None if creation failed.
        """
        try:
            settings = await self.db.get_settings(guild.id)
        except Exception:
            settings = None

        channel = None

        # Try to find support channel by common names
        for name in ("🎫・support", "support", "create-ticket", "open-ticket", "tickets"):
            channel = discord.utils.get(guild.text_channels, name=name)
            if channel:
                break

        if not channel:
            # Resolve or create a ticket category first
            category = await self._resolve_ticket_category(guild, settings)
            try:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(
                        read_messages=True, send_messages=False
                    ),
                    guild.me: discord.PermissionOverwrite(
                        read_messages=True, send_messages=True, manage_messages=True
                    ),
                }
                channel = await guild.create_text_channel(
                    name="create-ticket",
                    category=category,
                    overwrites=overwrites,
                    reason="Veyra: auto-recreated ticket panel channel via /repair",
                )
                log.info(
                    f"TicketEngine: recreated ticket channel {channel.id} in guild {guild.id}"
                )
            except discord.Forbidden:
                log.warning(
                    f"TicketEngine: cannot create ticket channel in guild {guild.id}: Forbidden"
                )
                return None
            except Exception as e:
                log.error(
                    f"TicketEngine: failed to recreate ticket channel in guild {guild.id}: {e}"
                )
                return None

        await self.setup_panel(channel)
        return channel

    # ── Category resolution helper ────────────────────────────────────────────

    async def _resolve_ticket_category(
        self,
        guild: discord.Guild,
        settings,
        interaction: discord.Interaction | None = None,
    ) -> discord.CategoryChannel | None:
        """
        Returns a valid ticket category via: stored ID → find by name → create.
        Saves new ID whenever it heals the value.
        """
        category = None

        if settings and settings[1]:
            category = guild.get_channel(int(settings[1]))
            if category and not isinstance(category, discord.CategoryChannel):
                category = None

        if not category:
            # Try to find by common names
            for name in _CATEGORY_NAMES:
                category = discord.utils.get(guild.categories, name=name)
                if category:
                    break
            if category:
                try:
                    await self.db.update_setting(guild.id, "ticket_category_id", category.id)
                    log.info(
                        f"TicketEngine: found ticket category '{category.name}' "
                        f"({category.id}) by name in guild {guild.id}"
                    )
                except Exception:
                    pass

        if not category:
            # Create it automatically
            try:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(view_channel=False),
                    guild.me: discord.PermissionOverwrite(
                        view_channel=True, manage_channels=True, manage_permissions=True
                    ),
                }
                category = await guild.create_category(
                    name="Tickets",
                    overwrites=overwrites,
                    reason="Veyra: auto-created ticket category",
                )
                await self.db.update_setting(guild.id, "ticket_category_id", category.id)
                log.info(
                    f"TicketEngine: auto-created ticket category {category.id} in guild {guild.id}"
                )
            except discord.Forbidden:
                log.warning(
                    f"TicketEngine: cannot create ticket category in guild {guild.id}: Forbidden"
                )
                if interaction:
                    try:
                        await interaction.followup.send(
                            embed=PremiumEmbed.error(
                                "⚠️ Missing Permissions",
                                "I don't have permission to create a ticket category. "
                                "Please ask an admin to create a **Tickets** category.",
                            ),
                            ephemeral=True,
                        )
                    except Exception:
                        pass
                return None
            except Exception as e:
                log.error(
                    f"TicketEngine: failed to create ticket category in guild {guild.id}: {e}"
                )
                return None

        return category

    # ── Interaction router ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        custom_id = (
            interaction.data.get("custom_id")
            if interaction.data and isinstance(interaction.data, dict)
            else None
        )
        if not custom_id:
            return

        if custom_id == "veyra_ticket_create_dropdown":
            values = interaction.data.get("values", [])
            if not values:
                return
            department = values[0]
            modal = TicketModal(self.bot, department)
            await interaction.response.send_modal(modal)

        elif custom_id == "veyra_ticket_close":
            embed = PremiumEmbed.warning(
                "🔒 Close Ticket",
                "Are you sure you want to close this ticket?\n\n"
                "A transcript will be generated automatically before the channel is deleted.",
            )
            await interaction.response.send_message(
                embed=embed, view=TicketCloseConfirmView(), ephemeral=True
            )

        elif custom_id == "veyra_ticket_confirm_close":
            await self._handle_close(interaction)

        elif custom_id == "veyra_ticket_cancel_close":
            # Must respond to the interaction before/after deleting the message
            try:
                await interaction.response.defer(ephemeral=True)
            except Exception:
                pass
            try:
                await interaction.message.delete()
            except Exception:
                pass

        elif custom_id == "veyra_ticket_claim":
            await self._handle_claim(interaction)

        elif custom_id == "veyra_ticket_transcript":
            await self._handle_transcript_req(interaction)

        elif custom_id == "veyra_ticket_rename":
            await self._handle_rename(interaction)

        elif custom_id == "veyra_ticket_add_user":
            await self._handle_add_user(interaction)

        elif custom_id == "veyra_ticket_remove_user":
            await self._handle_remove_user(interaction)

    # ── Ticket creation (from modal) ──────────────────────────────────────────

    async def _create_ticket_from_modal(
        self,
        interaction: discord.Interaction,
        department: str,
        subject: str,
        details: str,
    ):
        if not interaction.guild:
            await interaction.response.send_message(
                "Tickets can only be created inside a server.", ephemeral=True
            )
            return

        # ── Cooldown check ────────────────────────────────────────────────────
        key = (interaction.guild.id, interaction.user.id)
        last = self._cooldowns.get(key, 0.0)
        remaining = _TICKET_COOLDOWN - (time.time() - last)
        if remaining > 0:
            await interaction.response.send_message(
                embed=PremiumEmbed.warning(
                    "⏳ Cooldown Active",
                    f"Please wait **{int(remaining)} seconds** before opening another ticket.",
                ),
                ephemeral=True,
            )
            return

        # ── Per-department duplicate prevention ───────────────────────────────
        try:
            has_open = await self.db.has_open_ticket_for_department(
                interaction.guild.id, interaction.user.id, department
            )
        except Exception as e:
            log.error(f"TicketEngine: has_open_ticket_for_department failed: {e}")
            has_open = False

        if has_open:
            await interaction.response.send_message(
                embed=PremiumEmbed.warning(
                    "🎫 Ticket Already Open",
                    f"You already have an open **{department}** ticket.\n\n"
                    "Please use your existing ticket or close it before opening a new one.",
                ),
                ephemeral=True,
            )
            return

        # Defer before all long operations
        await interaction.response.defer(ephemeral=True)

        cfg = TICKET_TYPES.get(department, TICKET_TYPES["Other"])

        # ── Resolve ticket category (stored ID → find by name → create) ───────
        try:
            settings = await self.db.get_settings(interaction.guild.id)
        except Exception as e:
            log.error(f"TicketEngine: failed to fetch settings for guild {interaction.guild.id}: {e}")
            settings = None

        category = await self._resolve_ticket_category(
            interaction.guild, settings, interaction
        )
        # category may be None — ticket still creates, just uncategorised

        # ── Build permission overwrites ───────────────────────────────────────
        overwrites: dict = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
            interaction.guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True,
                manage_channels=True, read_message_history=True,
            ),
        }
        if settings and settings[3]:
            staff_role = interaction.guild.get_role(settings[3])
            if staff_role:
                overwrites[staff_role] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True
                )

        ticket_channel = None
        try:
            safe_name = interaction.user.name.lower().replace(" ", "-")[:20]
            channel_name = f"ticket-{safe_name}"
            ticket_channel = await self.request_with_retry(
                interaction.guild.create_text_channel,
                name=channel_name,
                category=category,
                topic=f"🎫 {department} — Opened by {interaction.user} ({interaction.user.id})",
                reason=f"Ticket created by {interaction.user}",
                overwrites=overwrites,
            )

            # DB record
            try:
                ticket_id = await self.db.create_ticket(
                    interaction.guild.id, ticket_channel.id,
                    interaction.user.id, department,
                )
            except Exception as db_err:
                log.error(
                    f"DB write failed for ticket channel {ticket_channel.id} — "
                    f"cleaning up. Error: {db_err}"
                )
                try:
                    await ticket_channel.delete(reason="Veyra: ticket DB insert failed")
                except Exception:
                    pass
                await interaction.followup.send(
                    embed=PremiumEmbed.error(
                        "System Error",
                        "Failed to record the ticket in the database. Please try again.",
                    ),
                    ephemeral=True,
                )
                return

            # ── Premium welcome embed ─────────────────────────────────────────
            now = discord.utils.utcnow()
            embed = PremiumEmbed(
                title=f"{cfg['emoji']} {department} — Ticket #{ticket_id}",
                description=(
                    f"Welcome {interaction.user.mention}!\n\n"
                    "A staff member will be with you shortly. "
                    "Please describe your issue in full detail — "
                    "the more information you provide, the faster we can help.\n\u200b"
                ),
                color=cfg["color"],
            )
            embed.add_field(
                name="🏷️ Ticket Type",
                value=f"**{cfg['emoji']} {department}**\n{cfg['description']}",
                inline=False,
            )
            embed.add_field(
                name="👤 Creator",
                value=f"{interaction.user.mention}\n`{interaction.user.id}`",
                inline=True,
            )
            embed.add_field(
                name="📁 Department",
                value=f"{cfg['emoji']} {department}",
                inline=True,
            )
            embed.add_field(
                name="🕐 Opened",
                value=f"<t:{int(now.timestamp())}:F>",
                inline=True,
            )
            embed.add_field(name="📋 Subject", value=subject, inline=False)
            embed.add_field(name="📝 Details", value=details[:1024], inline=False)
            embed.add_field(
                name="⏱️ Response Expectations",
                value=(
                    "Our team typically responds within **1–4 hours**.\n"
                    "Critical issues are escalated immediately."
                ),
                inline=False,
            )
            embed.add_field(
                name="📌 Support Guidelines",
                value=(
                    "• Please be **respectful** and **patient**.\n"
                    "• Provide **screenshots or evidence** when relevant.\n"
                    "• Do **not** ping staff — they will see your ticket.\n"
                    "• Use **Close** only when your issue is resolved."
                ),
                inline=False,
            )
            embed.set_footer(text=f"Ticket #{ticket_id} • {interaction.guild.name}")
            embed.set_thumbnail(url=interaction.user.display_avatar.url)

            await self.request_with_retry(
                ticket_channel.send,
                content=interaction.user.mention,
                embed=embed,
                view=TicketControlsView(),
            )

            self._cooldowns[key] = time.time()
            await interaction.followup.send(
                embed=PremiumEmbed.success(
                    "🎫 Ticket Created",
                    f"Your ticket has been opened: {ticket_channel.mention}",
                ),
                ephemeral=True,
            )
            log.info(
                f"Ticket #{ticket_id} ({department}) created by "
                f"{interaction.user.id} in guild {interaction.guild.id}"
            )

        except discord.Forbidden:
            log.error(
                f"TicketEngine: Forbidden creating ticket channel in guild {interaction.guild.id}"
            )
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "⚠️ Missing Permissions",
                    "I don't have permission to create ticket channels.\n\n"
                    "Please ensure I have **Manage Channels** permission.",
                ),
                ephemeral=True,
            )
        except discord.HTTPException as e:
            log.error(f"TicketEngine: HTTP error creating ticket channel: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", f"Failed to create ticket channel: {e}"),
                ephemeral=True,
            )
        except Exception as e:
            log.error(f"TicketEngine: unexpected error creating ticket: {e}")
            try:
                await interaction.followup.send(
                    embed=PremiumEmbed.error("System Error", "An unexpected error occurred. Please try again."),
                    ephemeral=True,
                )
            except Exception:
                pass

    # ── Close ─────────────────────────────────────────────────────────────────

    async def _handle_close(self, interaction: discord.Interaction):
        # Respond immediately to prevent "Application did not respond"
        try:
            await interaction.response.send_message(
                embed=PremiumEmbed.warning(
                    "🔒 Closing Ticket",
                    "Generating transcript and closing ticket in 5 seconds…",
                ),
                ephemeral=True,
            )
        except Exception:
            pass

        try:
            ticket = await self.db.get_ticket(interaction.channel.id)
        except Exception as e:
            log.error(f"TicketEngine: DB error fetching ticket on close: {e}")
            return

        if not ticket:
            return

        # Generate and archive transcript
        try:
            transcript_cog = self.bot.get_cog("TranscriptsSystem")
            if transcript_cog:
                await transcript_cog.generate_and_archive(
                    interaction.channel, interaction.guild, ticket[0]
                )
        except Exception as e:
            log.warning(f"Auto-transcript failed for ticket {ticket[0]}: {e}")

        await asyncio.sleep(5)

        try:
            await self.request_with_retry(interaction.channel.delete, reason="Ticket Closed")
        except discord.NotFound:
            pass
        except discord.Forbidden:
            log.warning(
                f"TicketEngine: Forbidden deleting ticket channel {interaction.channel.id}"
            )
            return
        except Exception as e:
            log.error(f"Failed to delete ticket channel {interaction.channel.id}: {e}")
            return

        try:
            await self.db.update_ticket_status(ticket[0], "closed", time.time())
            await self.db.update_staff_performance(
                interaction.guild.id, interaction.user.id, "closed"
            )
            log.info(
                f"Ticket #{ticket[0]} closed by {interaction.user.id} "
                f"in guild {interaction.guild_id}"
            )
        except Exception as db_err:
            log.error(f"DB update failed after closing ticket #{ticket[0]}: {db_err}")

    # ── Claim ─────────────────────────────────────────────────────────────────

    async def _handle_claim(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer()
        except Exception:
            return

        try:
            ticket = await self.db.get_ticket(interaction.channel.id)
        except Exception as e:
            log.error(f"TicketEngine: DB error fetching ticket on claim: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", "Database error. Please try again."),
                ephemeral=True,
            )
            return

        if not ticket:
            await interaction.followup.send(
                "This is not a valid ticket channel.", ephemeral=True
            )
            return

        if ticket[6]:  # claimed_by
            claimer = interaction.guild.get_member(ticket[6])
            name = claimer.display_name if claimer else f"<@{ticket[6]}>"
            await interaction.followup.send(
                embed=PremiumEmbed.warning(
                    "Already Claimed",
                    f"This ticket is already claimed by **{name}**.",
                ),
                ephemeral=True,
            )
            return

        try:
            await self.db.claim_ticket(ticket[0], interaction.user.id)
            await self.db.update_staff_performance(
                interaction.guild.id, interaction.user.id, "claimed"
            )
        except Exception as e:
            log.error(f"TicketEngine: DB error claiming ticket #{ticket[0]}: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", "Failed to claim ticket. Please try again."),
                ephemeral=True,
            )
            return

        embed = PremiumEmbed.success(
            "🙋 Ticket Claimed",
            f"This ticket has been claimed by {interaction.user.mention}.\n"
            "They will be assisting you shortly.",
        )
        embed.set_footer(text=f"Ticket #{ticket[0]}")
        await interaction.followup.send(embed=embed)

    # ── Transcript ────────────────────────────────────────────────────────────

    async def _handle_transcript_req(self, interaction: discord.Interaction):
        try:
            await interaction.response.send_message(
                embed=PremiumEmbed.info("📜 Generating Transcript", "Please wait…"),
                ephemeral=True,
            )
        except Exception:
            return

        try:
            transcript_cog = self.bot.get_cog("TranscriptsSystem")
            if transcript_cog:
                await transcript_cog.generate_transcript(interaction)
            else:
                await interaction.edit_original_response(
                    embed=PremiumEmbed.error("Error", "Transcript module is not loaded.")
                )
        except Exception as e:
            log.error(f"TicketEngine: transcript error: {e}")
            try:
                await interaction.edit_original_response(
                    embed=PremiumEmbed.error("System Error", f"Failed to generate transcript: {e}")
                )
            except Exception:
                pass

    # ── Rename ────────────────────────────────────────────────────────────────

    async def _handle_rename(self, interaction: discord.Interaction):
        try:
            ticket = await self.db.get_ticket(interaction.channel.id)
        except Exception:
            ticket = None

        if not ticket:
            await interaction.response.send_message(
                "This is not a valid ticket channel.", ephemeral=True
            )
            return
        await interaction.response.send_modal(RenameTicketModal(self.bot))

    async def _execute_rename(self, interaction: discord.Interaction, new_name: str):
        # Defer before the async channel edit
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return

        try:
            ticket = await self.db.get_ticket(interaction.channel.id)
        except Exception:
            ticket = None

        if not ticket:
            await interaction.followup.send(
                "This is not a valid ticket channel.", ephemeral=True
            )
            return

        safe = new_name.lower().replace(" ", "-")
        try:
            await self.request_with_retry(
                interaction.channel.edit,
                name=safe,
                reason=f"Renamed by {interaction.user}",
            )
            await interaction.followup.send(
                embed=PremiumEmbed.success("✏️ Ticket Renamed", f"Channel renamed to `{safe}`."),
                ephemeral=True,
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "⚠️ Missing Permissions",
                    "I don't have permission to rename this channel.",
                ),
                ephemeral=True,
            )
        except Exception as e:
            log.error(f"TicketEngine: rename failed: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", f"Failed to rename channel: {e}"),
                ephemeral=True,
            )

    # ── Add / Remove user ─────────────────────────────────────────────────────

    async def _handle_add_user(self, interaction: discord.Interaction):
        try:
            ticket = await self.db.get_ticket(interaction.channel.id)
        except Exception:
            ticket = None

        if not ticket:
            await interaction.response.send_message(
                "This is not a valid ticket channel.", ephemeral=True
            )
            return
        await interaction.response.send_modal(AddUserModal(self.bot))

    async def _execute_add_user(self, interaction: discord.Interaction, user_input: str):
        # Defer before any async work
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return

        member = await self._resolve_member(interaction.guild, user_input)
        if not member:
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "User Not Found",
                    "Could not find that user. Please enter a valid Discord ID.",
                ),
                ephemeral=True,
            )
            return
        try:
            await interaction.channel.set_permissions(
                member,
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                reason=f"Added to ticket by {interaction.user}",
            )
            await interaction.followup.send(
                embed=PremiumEmbed.success(
                    "➕ User Added", f"{member.mention} has been added to this ticket."
                ),
                ephemeral=True,
            )
            await interaction.channel.send(
                embed=PremiumEmbed.info(
                    "User Added",
                    f"{member.mention} has been added to this ticket by {interaction.user.mention}.",
                )
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "⚠️ Missing Permissions",
                    "I lack permission to modify this channel.",
                ),
                ephemeral=True,
            )
        except Exception as e:
            log.error(f"TicketEngine: add_user failed: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", f"Failed to add user: {e}"),
                ephemeral=True,
            )

    async def _handle_remove_user(self, interaction: discord.Interaction):
        try:
            ticket = await self.db.get_ticket(interaction.channel.id)
        except Exception:
            ticket = None

        if not ticket:
            await interaction.response.send_message(
                "This is not a valid ticket channel.", ephemeral=True
            )
            return
        await interaction.response.send_modal(RemoveUserModal(self.bot))

    async def _execute_remove_user(self, interaction: discord.Interaction, user_input: str):
        # Defer before any async work
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return

        member = await self._resolve_member(interaction.guild, user_input)
        if not member:
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "User Not Found",
                    "Could not find that user. Please enter a valid Discord ID.",
                ),
                ephemeral=True,
            )
            return

        try:
            ticket = await self.db.get_ticket(interaction.channel.id)
        except Exception:
            ticket = None

        if ticket and member.id == ticket[3]:
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "Cannot Remove",
                    "You cannot remove the ticket creator from their own ticket.",
                ),
                ephemeral=True,
            )
            return
        try:
            await interaction.channel.set_permissions(
                member,
                overwrite=None,
                reason=f"Removed from ticket by {interaction.user}",
            )
            await interaction.followup.send(
                embed=PremiumEmbed.success(
                    "➖ User Removed",
                    f"{member.mention} has been removed from this ticket.",
                ),
                ephemeral=True,
            )
            await interaction.channel.send(
                embed=PremiumEmbed.warning(
                    "User Removed",
                    f"{member.mention} has been removed from this ticket by {interaction.user.mention}.",
                )
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "⚠️ Missing Permissions",
                    "I lack permission to modify this channel.",
                ),
                ephemeral=True,
            )
        except Exception as e:
            log.error(f"TicketEngine: remove_user failed: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", f"Failed to remove user: {e}"),
                ephemeral=True,
            )

    # ── Helpers ───────────────────────────────────────────────────────────────

    async def _resolve_member(self, guild: discord.Guild, user_input: str) -> discord.Member | None:
        uid = user_input.strip().lstrip("<@!").rstrip(">")
        try:
            uid_int = int(uid)
            return guild.get_member(uid_int) or await guild.fetch_member(uid_int)
        except (ValueError, discord.NotFound, discord.HTTPException):
            return None
