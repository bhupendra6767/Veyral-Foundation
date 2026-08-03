import time as time_module
import discord
from discord.ext import commands
from discord import app_commands
from community.database import CommunityDatabase
from community.experience_ui import SuggestionActionView
from infrastructure.embeds import PremiumEmbed
from core.logger import LoggerSystem

log = LoggerSystem.get_logger("community")

# Common channel names tried when the stored ID is stale or missing
_SUGGESTION_CHANNEL_NAMES = (
    "💡・suggestions", "suggestions", "suggestion", "ideas", "💡・ideas"
)


# ── Staff decision modal ──────────────────────────────────────────────────────

class StaffDecisionModal(discord.ui.Modal):
    """Modal prompting staff for a reason when accepting, considering, or denying."""

    def __init__(self, bot, sug_id: int, status: str, message_id: int, channel_id: int):
        action_labels = {"accepted": "Accept", "considered": "Consider", "denied": "Deny"}
        super().__init__(
            title=f"{action_labels.get(status, 'Decide')} Suggestion #{sug_id}",
            timeout=300,
        )
        self.bot = bot
        self.sug_id = sug_id
        self.status = status
        self.message_id = message_id
        self.channel_id = channel_id
        self.reason = discord.ui.TextInput(
            label="Reason",
            placeholder="Explain your decision to the community…",
            style=discord.TextStyle.long,
            required=True,
            min_length=5,
            max_length=500,
        )
        self.add_item(self.reason)

    async def on_submit(self, interaction: discord.Interaction):
        cog = self.bot.get_cog("SuggestionSystem")
        if cog:
            await cog._execute_staff_decision(
                interaction, self.sug_id, self.status,
                self.reason.value, self.message_id, self.channel_id,
            )
        else:
            try:
                await interaction.response.send_message(
                    embed=PremiumEmbed.error("System Error", "Suggestion engine unavailable."),
                    ephemeral=True,
                )
            except Exception:
                pass

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        log.error(f"StaffDecisionModal error: {error}")
        try:
            await interaction.response.send_message(
                embed=PremiumEmbed.error("Error", f"An error occurred: {error}"),
                ephemeral=True,
            )
        except Exception:
            pass


# ── Suggestion system ─────────────────────────────────────────────────────────

class SuggestionSystem(commands.Cog):
    """Premium Suggestion Engine with persistent voting and staff management."""

    def __init__(self, bot, db: CommunityDatabase):
        self.bot = bot
        self.db = db

    async def cog_load(self):
        # on_interaction handles all veyra_sug_* custom_ids across restarts;
        # no static view registration required for dynamic per-suggestion IDs.
        pass

    # ── Channel resolution helper ─────────────────────────────────────────────

    async def _resolve_suggestion_channel(
        self, guild: discord.Guild, guild_id: int
    ) -> discord.TextChannel | None:
        """
        Returns a valid suggestions channel via:
        stored ID → find by common names → create.
        Saves new ID whenever it heals the value.
        """
        try:
            settings = await self.db.get_settings(guild_id)
        except Exception:
            settings = {}

        channel_id = settings.get("suggestion_channel_id")
        channel = None

        if channel_id:
            channel = guild.get_channel(int(channel_id))
            if channel and not isinstance(channel, discord.TextChannel):
                channel = None

        if not channel:
            for name in _SUGGESTION_CHANNEL_NAMES:
                channel = discord.utils.get(guild.text_channels, name=name)
                if channel:
                    break
            if channel:
                try:
                    await self.db.update_setting(guild_id, "suggestion_channel_id", channel.id)
                    log.info(
                        f"SuggestionSystem: healed suggestion_channel_id → {channel.id} "
                        f"in guild {guild_id}"
                    )
                except Exception:
                    pass

        if not channel:
            try:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(
                        read_messages=True, send_messages=False
                    ),
                    guild.me: discord.PermissionOverwrite(
                        read_messages=True, send_messages=True,
                        manage_messages=True, add_reactions=True,
                    ),
                }
                channel = await guild.create_text_channel(
                    name="suggestions",
                    overwrites=overwrites,
                    reason="Veyra: auto-created suggestions channel",
                )
                await self.db.update_setting(guild_id, "suggestion_channel_id", channel.id)
                log.info(
                    f"SuggestionSystem: auto-created suggestions channel {channel.id} "
                    f"in guild {guild_id}"
                )
            except discord.Forbidden:
                log.warning(
                    f"SuggestionSystem: cannot create suggestions channel in guild {guild_id}: Forbidden"
                )
                return None
            except Exception as e:
                log.error(
                    f"SuggestionSystem: failed to create suggestions channel in guild {guild_id}: {e}"
                )
                return None

        return channel

    # ── Suggestions guide ─────────────────────────────────────────────────────

    async def setup_suggestions_guide(self, channel: discord.TextChannel):
        """Posts or edits the pinned suggestions guide in the given channel."""
        embed = PremiumEmbed(
            title="💡 How to Submit a Suggestion",
            description=(
                "Have an idea that could improve the server? We'd love to hear it!\n\n"
                "Use `/suggest` followed by your idea to submit a suggestion.\n"
                "The community will be able to vote on it and staff will review it."
            ),
            color=PremiumEmbed.BRAND_COLOR,
        )
        embed.add_field(
            name="✅ Good Suggestions",
            value=(
                "• Clear and specific ideas\n"
                "• Constructive improvements\n"
                "• Realistic and achievable"
            ),
            inline=True,
        )
        embed.add_field(
            name="❌ Avoid",
            value=(
                "• Duplicate suggestions\n"
                "• Vague or incomplete ideas\n"
                "• Off-topic requests"
            ),
            inline=True,
        )
        embed.add_field(
            name="📊 Voting",
            value=(
                "👍 **Upvote** — You support this idea.\n"
                "👎 **Downvote** — You don't think it fits.\n"
                "You can change your vote at any time."
            ),
            inline=False,
        )
        embed.set_footer(text="Staff review all suggestions before a final decision is made.")

        # Edit existing guide instead of duplicating
        try:
            async for message in channel.history(limit=30):
                if (
                    message.author.id == self.bot.user.id
                    and message.embeds
                    and message.embeds[0].title
                    and "How to Submit" in message.embeds[0].title
                ):
                    await message.edit(embed=embed)
                    return message
        except Exception as e:
            log.warning(f"SuggestionSystem: could not scan channel for existing guide: {e}")

        msg = await channel.send(embed=embed)
        try:
            await msg.pin(reason="Veyra: suggestions guide")
        except Exception:
            pass
        return msg

    async def repair_suggestions_guide(self, guild: discord.Guild):
        """
        Called by /repair. Ensures the suggestions channel and guide exist.
        Returns the channel or None on failure.
        """
        channel = await self._resolve_suggestion_channel(guild, guild.id)
        if not channel:
            return None
        try:
            await self.setup_suggestions_guide(channel)
        except Exception as e:
            log.error(f"SuggestionSystem: failed to post suggestions guide: {e}")
        return channel

    # ── /suggest ──────────────────────────────────────────────────────────────

    @app_commands.command(name="suggest", description="Submit a suggestion for the community.")
    async def suggest(self, interaction: discord.Interaction, content: str):
        if not interaction.guild:
            await interaction.response.send_message(
                "This command can only be used in a server.", ephemeral=True
            )
            return

        # Defer before all async operations
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return

        channel = await self._resolve_suggestion_channel(interaction.guild, interaction.guild.id)
        if not channel:
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "⚠️ Missing Permissions",
                    "A suggestions channel could not be found or created.\n\n"
                    "Please ask an admin to create a **#suggestions** channel or run `/auto setup`.",
                ),
                ephemeral=True,
            )
            return

        # Reserve DB slot
        try:
            suggestion_id = await self.db.create_suggestion(
                interaction.guild.id, interaction.user.id, content
            )
        except Exception as e:
            log.error(f"SuggestionSystem: DB create_suggestion failed: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", "Failed to save your suggestion. Please try again."),
                ephemeral=True,
            )
            return

        embed = self._build_suggestion_embed(suggestion_id, content, interaction.user, "pending", 0, 0)
        view = SuggestionActionView(suggestion_id, 0, 0)

        try:
            msg = await channel.send(embed=embed, view=view)
        except discord.Forbidden:
            log.error(f"SuggestionSystem: Forbidden posting suggestion #{suggestion_id} to {channel.id}")
            # Roll back the DB entry
            try:
                await self.db.db.execute(
                    "DELETE FROM veyra_suggestions WHERE suggestion_id=?", (suggestion_id,)
                )
                await self.db.db.commit()
            except Exception:
                pass
            await interaction.followup.send(
                embed=PremiumEmbed.error(
                    "⚠️ Missing Permissions",
                    "I don't have permission to post in the suggestions channel.",
                ),
                ephemeral=True,
            )
            return
        except discord.HTTPException as e:
            log.error(f"SuggestionSystem: HTTP error posting suggestion #{suggestion_id}: {e}")
            try:
                await self.db.db.execute(
                    "DELETE FROM veyra_suggestions WHERE suggestion_id=?", (suggestion_id,)
                )
                await self.db.db.commit()
            except Exception:
                pass
            await interaction.followup.send(
                embed=PremiumEmbed.error("Error", "Could not post your suggestion. Please try again."),
                ephemeral=True,
            )
            return

        try:
            await self.db.update_suggestion(suggestion_id, msg.id)
        except Exception as db_err:
            log.error(f"SuggestionSystem: failed to link suggestion #{suggestion_id} to message {msg.id}: {db_err}")
            try:
                await msg.delete()
            except Exception:
                pass
            await interaction.followup.send(
                embed=PremiumEmbed.error("Error", "Failed to save your suggestion. Please try again."),
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            embed=PremiumEmbed.success(
                "💡 Suggestion Submitted",
                f"Your suggestion (#{suggestion_id}) has been submitted to {channel.mention}.\n"
                "The community can now vote on it!",
            ),
            ephemeral=True,
        )

    # ── Interaction router ─────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        data = interaction.data
        if not data or not isinstance(data, dict):
            return
        custom_id = data.get("custom_id", "")
        if not custom_id.startswith("veyra_sug_"):
            return

        parts = custom_id.split("_")
        # Format: veyra_sug_<action>_<id>
        if len(parts) < 4:
            return

        action = parts[2]
        try:
            sug_id = int(parts[3])
        except ValueError:
            return

        if action in ("up", "down"):
            await self._handle_vote(interaction, sug_id, action)
        elif action in ("accept", "deny", "consider"):
            await self._prompt_staff_decision(interaction, sug_id, action)

    # ── Vote handler ──────────────────────────────────────────────────────────

    async def _handle_vote(self, interaction: discord.Interaction, sug_id: int, vote_type: str):
        if not interaction.guild:
            try:
                await interaction.response.send_message("Server only.", ephemeral=True)
            except Exception:
                pass
            return

        # Defer immediately — prevents "Application did not respond"
        try:
            await interaction.response.defer()
        except Exception:
            return

        try:
            row = await self.db.get_suggestion(sug_id)
            if not row:
                await interaction.followup.send(
                    embed=PremiumEmbed.error("Not Found", "Suggestion not found."),
                    ephemeral=True,
                )
                return

            _, guild_id, user_id, content, message_id, status, upvotes, downvotes, ts, reason = row

            # Don't allow voting on resolved suggestions
            if status != "pending":
                await interaction.followup.send(
                    embed=PremiumEmbed.warning(
                        "Voting Closed",
                        f"This suggestion has already been **{status}**. Voting is now closed.",
                    ),
                    ephemeral=True,
                )
                return

            prev, new = await self.db.cast_suggestion_vote(sug_id, interaction.user.id, vote_type)

            # Re-fetch updated counts
            row = await self.db.get_suggestion(sug_id)
            _, guild_id, user_id, content, message_id, status, upvotes, downvotes, ts, reason = row

        except Exception as e:
            log.error(f"SuggestionSystem: vote error for sug #{sug_id}: {e}")
            try:
                await interaction.followup.send(
                    embed=PremiumEmbed.error("System Error", "Failed to record your vote. Please try again."),
                    ephemeral=True,
                )
            except Exception:
                pass
            return

        try:
            author = (
                interaction.guild.get_member(user_id)
                or await interaction.guild.fetch_member(user_id)
            )
        except Exception:
            author = None

        new_embed = self._build_suggestion_embed(
            sug_id, content, author, status, upvotes, downvotes, reason
        )
        new_view = SuggestionActionView(sug_id, upvotes, downvotes)

        try:
            await interaction.edit_original_response(embed=new_embed, view=new_view)
        except Exception as e:
            log.warning(f"SuggestionSystem: could not edit suggestion message: {e}")

    # ── Staff decision (modal prompt) ─────────────────────────────────────────

    async def _prompt_staff_decision(
        self, interaction: discord.Interaction, sug_id: int, action: str
    ):
        if not interaction.guild:
            try:
                await interaction.response.send_message("Server only.", ephemeral=True)
            except Exception:
                pass
            return

        member = interaction.user
        if not isinstance(member, discord.Member):
            try:
                await interaction.response.send_message("Permission denied.", ephemeral=True)
            except Exception:
                pass
            return

        staff_role_names = {
            "👑・Founder", "👑・Owner", "⚙️・Manager",
            "🛡️・Administrator", "⚔️・Moderator",
        }
        is_staff = any(
            r.name in staff_role_names or r.permissions.manage_guild
            for r in member.roles
        )
        if not is_staff:
            try:
                await interaction.response.send_message(
                    embed=PremiumEmbed.error(
                        "Insufficient Permissions",
                        "Only staff members can manage suggestions.",
                    ),
                    ephemeral=True,
                )
            except Exception:
                pass
            return

        # Fetch message_id and channel_id for later editing from the modal submit
        try:
            row = await self.db.get_suggestion(sug_id)
        except Exception:
            row = None

        message_id = row[4] if row else 0
        channel_id = interaction.channel.id if interaction.channel else 0

        status_map = {"accept": "accepted", "deny": "denied", "consider": "considered"}
        status = status_map[action]

        try:
            await interaction.response.send_modal(
                StaffDecisionModal(self.bot, sug_id, status, message_id, channel_id)
            )
        except Exception as e:
            log.error(f"SuggestionSystem: failed to send staff decision modal: {e}")

    # ── Staff decision execution (called from modal submit) ───────────────────

    async def _execute_staff_decision(
        self,
        interaction: discord.Interaction,
        sug_id: int,
        status: str,
        reason: str,
        message_id: int,
        channel_id: int,
    ):
        # Defer the modal submit immediately
        try:
            await interaction.response.defer(ephemeral=True)
        except Exception:
            return

        if not interaction.guild:
            await interaction.followup.send("Server only.", ephemeral=True)
            return

        try:
            row = await self.db.get_suggestion(sug_id)
        except Exception as e:
            log.error(f"SuggestionSystem: DB error fetching suggestion #{sug_id}: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", "Database error. Please try again."),
                ephemeral=True,
            )
            return

        if not row:
            await interaction.followup.send(
                embed=PremiumEmbed.error("Not Found", "Suggestion not found."),
                ephemeral=True,
            )
            return

        _, guild_id, user_id, content, db_message_id, old_status, upvotes, downvotes, ts, _ = row

        if old_status != "pending":
            await interaction.followup.send(
                embed=PremiumEmbed.warning(
                    "Already Resolved",
                    f"This suggestion is already marked as **{old_status}**.",
                ),
                ephemeral=True,
            )
            return

        try:
            await self.db.resolve_suggestion(sug_id, status, reason)
        except Exception as e:
            log.error(f"SuggestionSystem: DB resolve_suggestion failed for #{sug_id}: {e}")
            await interaction.followup.send(
                embed=PremiumEmbed.error("System Error", "Failed to save decision. Please try again."),
                ephemeral=True,
            )
            return

        try:
            author = (
                interaction.guild.get_member(user_id)
                or await interaction.guild.fetch_member(user_id)
            )
        except Exception:
            author = None

        now = discord.utils.utcnow()
        new_embed = self._build_suggestion_embed(
            sug_id, content, author, status, upvotes, downvotes,
            reason=reason,
            moderator=interaction.user,
            decided_at=now,
        )

        # Disable all buttons after final decision (accepted/denied)
        new_view = SuggestionActionView(sug_id, upvotes, downvotes)
        if status in ("accepted", "denied"):
            for child in new_view.children:
                child.disabled = True

        # Modal submit can't edit_message — fetch and edit the suggestion message directly
        used_fallback = False
        msg_id = db_message_id or message_id
        chan_id = channel_id or (interaction.channel.id if interaction.channel else 0)

        if msg_id and chan_id:
            try:
                chan = interaction.guild.get_channel(chan_id)
                if chan:
                    msg = await chan.fetch_message(msg_id)
                    await msg.edit(embed=new_embed, view=new_view)
                    used_fallback = True
            except discord.NotFound:
                log.warning(f"SuggestionSystem: suggestion message {msg_id} not found; skipping edit")
                used_fallback = True  # Don't crash — message was deleted
            except discord.Forbidden:
                log.warning(f"SuggestionSystem: Forbidden editing suggestion message {msg_id}")
            except Exception as e:
                log.error(f"SuggestionSystem: failed to edit suggestion message: {e}")

        if not used_fallback:
            log.warning(
                f"SuggestionSystem: could not edit suggestion #{sug_id} message "
                f"(msg_id={msg_id}, chan_id={chan_id})"
            )

        status_labels = {
            "accepted": "✅ Accepted",
            "considered": "🤔 Under Consideration",
            "denied": "❌ Denied",
        }
        await interaction.followup.send(
            embed=PremiumEmbed.success(
                "Decision Recorded",
                f"Suggestion #{sug_id} has been marked as "
                f"**{status_labels.get(status, status.title())}**.",
            ),
            ephemeral=True,
        )

    # ── Embed builder ─────────────────────────────────────────────────────────

    @staticmethod
    def _build_suggestion_embed(
        suggestion_id: int,
        content: str,
        author,
        status: str,
        upvotes: int,
        downvotes: int,
        reason: str | None = None,
        moderator=None,
        decided_at=None,
    ) -> discord.Embed:
        status_colors = {
            "pending":    PremiumEmbed.BRAND_COLOR,
            "accepted":   PremiumEmbed.SUCCESS_COLOR,
            "considered": 0x5865F2,
            "denied":     PremiumEmbed.ERROR_COLOR,
        }
        status_labels = {
            "pending":    "⏳ Pending Review",
            "accepted":   "✅ Accepted",
            "considered": "🤔 Under Consideration",
            "denied":     "❌ Denied",
        }
        color = status_colors.get(status, PremiumEmbed.BRAND_COLOR)
        embed = PremiumEmbed(
            title=f"💡 Suggestion #{suggestion_id}",
            description=content,
            color=color,
        )
        if author:
            embed.set_author(
                name=getattr(author, "display_name", str(author)),
                icon_url=(
                    author.display_avatar.url
                    if hasattr(author, "display_avatar")
                    else None
                ),
            )
        embed.add_field(
            name="📊 Status",
            value=status_labels.get(status, status.title()),
            inline=True,
        )

        total = upvotes + downvotes
        ratio = f"{int(upvotes / total * 100)}%" if total else "—"
        embed.add_field(name="📈 Approval", value=ratio, inline=True)
        embed.add_field(name="👍 Upvotes", value=str(upvotes), inline=True)
        embed.add_field(name="👎 Downvotes", value=str(downvotes), inline=True)

        if reason and status != "pending":
            embed.add_field(name="📝 Staff Note", value=reason, inline=False)

        if moderator and status != "pending":
            mod_name = getattr(moderator, "display_name", str(moderator))
            mod_mention = getattr(moderator, "mention", str(moderator))
            decision_icon = {
                "accepted": "✅",
                "considered": "🤔",
                "denied": "❌",
            }.get(status, "👤")
            embed.add_field(
                name="👤 Decided By",
                value=f"{decision_icon} {mod_mention}",
                inline=True,
            )
            if decided_at:
                embed.add_field(
                    name="🕐 Decided At",
                    value=f"<t:{int(decided_at.timestamp())}:F>",
                    inline=True,
                )

        # Footer: status label + moderator name if decided
        if moderator and status != "pending":
            mod_name = getattr(moderator, "display_name", str(moderator))
            embed.set_footer(
                text=f"#{suggestion_id} • {status_labels.get(status, status.title())} by {mod_name}"
            )
        else:
            embed.set_footer(text=f"Suggestion #{suggestion_id} • Vote with the buttons below")

        return embed
