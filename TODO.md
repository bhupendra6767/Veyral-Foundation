# 🚀 Veyra Enterprise - Final Production Checklist

> Goal: Make Veyra production-ready. Every item below must work exactly as intended before adding any new features.

---

# PHASE 1 — Infrastructure

- [ ] /setup works on a brand-new server.
- [ ] /repair repairs everything without duplicates.
- [ ] /rebuild scans then repairs everything.
- [ ] /reset completely resets the server.
- [ ] Running /repair multiple times creates nothing extra.
- [ ] Running /setup twice edits existing content instead of duplicating.
- [ ] Database mappings stay synchronized.
- [ ] Missing channels are recreated automatically.
- [ ] Missing categories are recreated automatically.
- [ ] Missing roles are recreated automatically.
- [ ] Missing panels are recreated automatically.
- [ ] Missing guide embeds are recreated automatically.

---

# PHASE 2 — Verification

- [ ] Verify button works.
- [ ] Verified role auto-created if missing.
- [ ] Verified role auto-discovered.
- [ ] Unverified role removed.
- [ ] Verification panel repaired.
- [ ] No duplicate verification embeds.
- [ ] Rejoin verification works.

---

# PHASE 3 — Ticket System

- [ ] Ticket panel works.
- [ ] Ticket dropdown works.
- [ ] Ticket creation works.
- [ ] Duplicate prevention works.
- [ ] Claim works.
- [ ] Rename works.
- [ ] Add User works.
- [ ] Remove User works.
- [ ] Transcript works.
- [ ] Close works.
- [ ] Ticket logs work.
- [ ] Ticket panel repairs correctly.

---

# PHASE 4 — Suggestions

- [ ] Suggest command works.
- [ ] Upvote works.
- [ ] Downvote works.
- [ ] Vote persistence works.
- [ ] Accept works.
- [ ] Deny works.
- [ ] Consider works.
- [ ] Staff reason modal works.
- [ ] Guide panel repairs correctly.

---

# PHASE 5 — Community

- [ ] Welcome messages.
- [ ] Goodbye messages.
- [ ] Birthday system.
- [ ] Statistics.
- [ ] Auto roles.
- [ ] Polls.

---

# PHASE 6 — Security

- [ ] AutoMod.
- [ ] Anti Raid.
- [ ] Lockdown.
- [ ] Unlock.
- [ ] Logs.
- [ ] Moderation.
- [ ] Dashboard.

---

# PHASE 7 — Content

- [ ] RSS.
- [ ] Reddit.
- [ ] GitHub.
- [ ] YouTube.
- [ ] Minecraft Server Status.
- [ ] Scheduler.
- [ ] Routing.
- [ ] Deduplication.

---

# PHASE 8 — Operations

- [ ] Dashboard.
- [ ] Reports.
- [ ] Diagnostics.
- [ ] Health.
- [ ] Recommendations.

---

# PHASE 9 — Release

- [ ] Backup.
- [ ] Restore.
- [ ] Export.
- [ ] Import.

---

# PHASE 10 — Production

- [ ] No tracebacks.
- [ ] No unhandled exceptions.
- [ ] No broken buttons.
- [ ] No broken modals.
- [ ] No broken dropdowns.
- [ ] No duplicate embeds.
- [ ] No duplicate panels.
- [ ] No stale database records.
- [ ] No orphaned Discord objects.
- [ ] Startup passes.
- [ ] Restart safe.
- [ ] Persistent views restored.
- [ ] Everything production ready.

---

# 🐞 Bug Tracker

## Bug #1
Status:
Command:
Expected:
Actual:
Cause:
Fixed:

---

## Bug #2
Status:
Command:
Expected:
Actual:
Cause:
Fixed:

---

## Bug #3
Status:
Command:
Expected:
Actual:
Cause:
Fixed:

---

## Notes

- Never rewrite working systems.
- Fix root causes only.
- Preserve database compatibility.
- Preserve slash commands.
- Preserve persistent views.
- Every repair must be idempotent.
- Every setup must be restart-safe.
- Every command should behave like a commercial Discord bot (Carl-bot, Sapphire, Arcane, Wick, Ticket Tool).