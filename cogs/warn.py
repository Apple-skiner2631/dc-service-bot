import logging
import secrets
import time
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from translator import guild_en, tr, is_en_locale
from permissions_util import missing_guild, sentence

WARN_LIMIT = 3
ORANGE = discord.Color.orange()


def warn_db(bot):
    if not hasattr(bot, "warn_db"):
        bot.warn_db = {}
    return bot.warn_db


def member_records(bot, guild_id, member_id):
    return warn_db(bot).setdefault(guild_id, {}).setdefault(str(member_id), [])


def active_count(records):
    return sum(1 for r in records if not r.get("revoked"))


def punish_channel(bot, guild):
    channel_id = bot.config_db.get(guild.id, {}).get("punish")
    channel = guild.get_channel(channel_id) if channel_id else None
    return channel if isinstance(channel, discord.TextChannel) else None


def admin_cog(bot):
    return bot.get_cog("Admin")


class WarnCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        warn_db(bot)

    async def notify_member(self, guild, member, en, title, fields, description=None, color=ORANGE):
        embed = discord.Embed(title=title, description=description, color=color)
        for name, value in fields:
            embed.add_field(name=name, value=value, inline=False)
        embed.set_footer(text="Server.cat")
        try:
            await member.send(embed=embed)
            return True
        except (discord.Forbidden, discord.HTTPException):
            return False

    async def announce(self, guild, en, title, description, color=ORANGE):
        channel = punish_channel(self.bot, guild)
        if not channel:
            return False
        embed = discord.Embed(title=title, description=description, color=color)
        embed.set_footer(text="Server.cat")
        try:
            await channel.send(embed=embed)
            return True
        except discord.HTTPException:
            return False

    async def warn_member(self, guild, member, reason, announce, actor_id):
        en = guild_en(self.bot, guild.id)
        records = member_records(self.bot, guild.id, member.id)
        records.append({"id": secrets.token_hex(4), "reason": reason[:500], "by": str(actor_id), "at": int(time.time()), "revoked": False, "revoke_reason": None})
        count = active_count(records)
        await self.bot.save_state()
        dm_ok = await self.notify_member(
            guild, member, en,
            title="⚠️ Warning" if en else "⚠️ 警告通知",
            description=(f"You have been warned in **{guild.name}**." if en else f"你在 **{guild.name}** 收到一則警告。"),
            fields=[
                ("Reason" if en else "原因", reason[:1000]),
                ("Warnings" if en else "目前警告次數", f"{count} / {WARN_LIMIT}"),
            ],
        )
        announced = False
        if announce:
            announced = await self.announce(
                guild, en,
                title="⚠️ Warning issued" if en else "⚠️ 警告通告",
                description=(f"{member.mention} has been warned.\n> **Reason:** {reason[:500]}" if en else f"{member.mention} 已被警告。\n> **原因：** {reason[:500]}"),
            )
        return {"count": count, "dm": dm_ok, "announced": announced}

    @app_commands.command(name="warn", description="警告成員並發送 embed 通知")
    @app_commands.describe(member="要警告的成員", reason="警告理由", announce="是否同時發送到通告頻道")
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str, announce: bool = False):
        admin = admin_cog(self.bot)
        if not admin or not admin.is_allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足：需要操作權限（/set 操作權限）。", "❌ Insufficient permissions: operator access is required (/set operator access)."), ephemeral=True)
        guild = interaction.guild
        en = guild_en(self.bot, guild.id)
        if member.bot or member.id == interaction.user.id:
            return await interaction.response.send_message(tr(interaction.locale, "❌ 無法警告此對象。", "❌ You cannot warn this member."), ephemeral=True)
        if member.id == guild.owner_id or (guild.me and member.top_role >= guild.me.top_role):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 機器人的身分組位置不夠高，無法處理此成員。", "❌ The bot's role is not high enough to act on this member."), ephemeral=True)

        records = member_records(self.bot, guild.id, member.id)
        records.append({"id": secrets.token_hex(4), "reason": reason[:500], "by": str(interaction.user.id), "at": int(time.time()), "revoked": False, "revoke_reason": None})
        count = active_count(records)
        await self.bot.save_state()

        dm_ok = await self.notify_member(
            guild, member, en,
            title="⚠️ Warning" if en else "⚠️ 警告通知",
            description=(f"You have been warned in **{guild.name}**." if en else f"你在 **{guild.name}** 收到一則警告。"),
            fields=[
                ("Reason" if en else "原因", reason[:1000]),
                ("Warnings" if en else "目前警告次數", f"{count} / {WARN_LIMIT}"),
                ("Please follow the server rules." if en else "請遵守伺服器規則。", "\u200b"),
            ],
        )
        announced = False
        if announce:
            announced = await self.announce(
                guild, en,
                title="⚠️ Warning issued" if en else "⚠️ 警告通告",
                description=(f"{member.mention} has been warned.\n> **Reason:** {reason[:500]}" if en else f"{member.mention} 已被警告。\n> **原因：** {reason[:500]}"),
            )

        result = discord.Embed(
            title=tr(interaction.locale, "✅ 已警告成員", "✅ Member warned"),
            color=discord.Color.green(),
        )
        result.add_field(name=tr(interaction.locale, "成員", "Member"), value=member.mention, inline=True)
        result.add_field(name=tr(interaction.locale, "警告次數", "Warnings"), value=f"{count} / {WARN_LIMIT}", inline=True)
        result.add_field(name=tr(interaction.locale, "原因", "Reason"), value=reason[:1000], inline=False)
        result.add_field(name=tr(interaction.locale, "成員通知", "Member notice"), value=tr(interaction.locale, "已發送私訊", "DM sent") if dm_ok else tr(interaction.locale, "無法私訊（對方可能關閉私訊）", "Could not DM (DMs may be closed)"), inline=True)
        if announce:
            result.add_field(name=tr(interaction.locale, "通告", "Announcement"), value=tr(interaction.locale, "已發送", "Sent") if announced else tr(interaction.locale, "未發送（尚未設定通告頻道）", "Not sent (no announcement channel set)"), inline=True)
        await interaction.response.send_message(embed=result, ephemeral=True)

        if count >= WARN_LIMIT:
            panel = discord.Embed(
                title=tr(interaction.locale, f"⚠️ 此成員已累積 {count} 次警告", f"⚠️ This member now has {count} warnings"),
                description=tr(interaction.locale,
                               "請選擇後續處理方式。選擇後會要求填寫理由，並通知成員。",
                               "Choose the next action. You will be asked for a reason, and the member will be notified."),
                color=discord.Color.red(),
            )
            try:
                await interaction.followup.send(embed=panel, view=WarnActionView(self, member.id, interaction.locale), ephemeral=True)
            except Exception:
                logging.exception("警告處置面板發送失敗")
                await interaction.followup.send(tr(interaction.locale, "❌ 無法顯示處置面板，請通知開發者查看日誌。", "❌ Could not show the action panel. Please ask the developer to check the logs."), ephemeral=True)

    async def take_action(self, guild, member_id, kind, reason, minutes, actor_locale, announce=True):
        en = guild_en(self.bot, guild.id)
        member = guild.get_member(member_id)
        if member is None:
            return False, "not_found"
        required = {"ban": ["ban_members"], "kick": ["kick_members"], "timeout": ["moderate_members"]}.get(kind, [])
        miss = missing_guild(guild, required)
        if miss:
            return False, ("missing", miss)
        reason = reason[:500]
        try:
            if kind == "ban":
                await member.ban(reason=reason, delete_message_seconds=0)
            elif kind == "kick":
                await member.kick(reason=reason)
            elif kind == "timeout":
                await member.timeout(discord.utils.utcnow() + timedelta(minutes=minutes), reason=reason)
            elif kind != "verbal":
                return False, "unknown"
        except discord.Forbidden:
            return False, "forbidden"
        except discord.HTTPException:
            return False, "failed"

        names = {
            "ban": ("Banned", "已封鎖"),
            "kick": ("Kicked", "已踢出"),
            "timeout": ("Timed out", "已禁言"),
            "verbal": ("Verbal warning", "口頭警告"),
        }
        action_name = names[kind][0] if en else names[kind][1]
        await self.notify_member(
            guild, member, en,
            title=("⚠️ Action taken" if en else "⚠️ 處置通知"),
            description=(f"**{action_name}** in **{guild.name}**." if en else f"你在 **{guild.name}** 已被 **{action_name}**。"),
            fields=[("Reason" if en else "原因", reason)],
            color=discord.Color.red(),
        )
        if announce:
            await self.announce(
                guild, en,
                title=("🚨 Notice" if en else "🚨通告"),
                description=(f"> ## User: {member.mention} ({member.name})\n> ## {action_name}: {reason}" if en else f"> ## 用戶：{member.mention} ({member.name})\n> ## {action_name}：{reason}"),
                color=discord.Color.red(),
        )
        return True, "ok"

    async def revoke(self, guild, member_id, warn_id, reason):
        records = member_records(self.bot, guild.id, member_id)
        target = next((r for r in records if r.get("id") == warn_id), None)
        if not target:
            return False, "not_found"
        if target.get("revoked"):
            return False, "already"
        target["revoked"] = True
        target["revoke_reason"] = reason[:500]
        target["revoked_at"] = int(time.time())
        await self.bot.save_state()
        member = guild.get_member(int(member_id))
        if member:
            en = guild_en(self.bot, guild.id)
            await self.notify_member(
                guild, member, en,
                title=("✅ Warning revoked" if en else "✅ 警告已撤銷"),
                description=(f"One of your warnings in **{guild.name}** has been revoked." if en else f"你在 **{guild.name}** 的一則警告已被撤銷。"),
                fields=[
                    ("Reason" if en else "撤銷理由", target["revoke_reason"]),
                    ("Warnings" if en else "目前警告次數", f"{active_count(records)} / {WARN_LIMIT}"),
                ],
                color=discord.Color.green(),
            )
        return True, "ok"


class WarnActionView(discord.ui.View):
    def __init__(self, cog, member_id, locale):
        super().__init__(timeout=900)
        self.cog = cog
        self.member_id = member_id
        en = is_en_locale(locale)
        labels = [
            ("ban", "Ban" if en else "封鎖", discord.ButtonStyle.danger),
            ("timeout", "Timeout" if en else "禁言", discord.ButtonStyle.secondary),
            ("kick", "Kick" if en else "踢出", discord.ButtonStyle.secondary),
            ("verbal", "Verbal warning + notice" if en else "口頭警告發送通告", discord.ButtonStyle.primary),
        ]
        for kind, label, style in labels:
            button = discord.ui.Button(label=label, style=style)
            button.callback = self._make(kind)
            self.add_item(button)

    def _make(self, kind):
        async def callback(interaction: discord.Interaction):
            admin = admin_cog(self.cog.bot)
            if not admin or not admin.is_allowed(interaction):
                return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Insufficient permissions."), ephemeral=True)
            await interaction.response.send_message(
                tr(interaction.locale, "要同時發送公告到通告頻道嗎？", "Also post an announcement to the announcement channel?"),
                view=AnnounceChoiceView(self.cog, self.member_id, kind, interaction.locale),
                ephemeral=True,
            )
        return callback


class AnnounceChoiceView(discord.ui.View):
    def __init__(self, cog, member_id, kind, locale):
        super().__init__(timeout=300)
        self.cog = cog
        self.member_id = member_id
        self.kind = kind
        self.locale = locale
        yes = discord.ui.Button(label=tr(locale, "發送公告", "Send announcement"), style=discord.ButtonStyle.primary)
        no = discord.ui.Button(label=tr(locale, "不發送", "Don't send"), style=discord.ButtonStyle.secondary)
        yes.callback = self._choose(True)
        no.callback = self._choose(False)
        self.add_item(yes)
        self.add_item(no)

    def _choose(self, announce):
        async def callback(interaction: discord.Interaction):
            admin = admin_cog(self.cog.bot)
            if not admin or not admin.is_allowed(interaction):
                return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Insufficient permissions."), ephemeral=True)
            await interaction.response.send_modal(WarnActionModal(self.cog, self.member_id, self.kind, interaction.locale, announce))
        return callback


class WarnActionModal(discord.ui.Modal):
    def __init__(self, cog, member_id, kind, locale, announce=True):
        titles = {
            "ban": tr(locale, "封鎖成員", "Ban member"),
            "kick": tr(locale, "踢出成員", "Kick member"),
            "timeout": tr(locale, "禁言成員", "Timeout member"),
            "verbal": tr(locale, "口頭警告並發送通告", "Verbal warning and notice"),
        }
        super().__init__(title=titles[kind])
        self.cog = cog
        self.member_id = member_id
        self.kind = kind
        self.announce_flag = announce
        self.reason = discord.ui.TextInput(
            label=tr(locale, "為何被警告", "Why were they warned?"),
            style=discord.TextStyle.paragraph, required=True, max_length=500,
            placeholder=tr(locale, "請詳細說明…", "Describe in detail..."),
        )
        self.add_item(self.reason)
        self.minutes = None
        if kind == "timeout":
            self.minutes = discord.ui.TextInput(
                label=tr(locale, "禁言時間（分鐘）", "Timeout length (minutes)"),
                required=True, max_length=5, placeholder="10",
            )
            self.add_item(self.minutes)


    async def on_submit(self, interaction: discord.Interaction):
        minutes = 0
        if self.minutes is not None:
            try:
                minutes = int(self.minutes.value.strip())
                if not 1 <= minutes <= 40320:
                    raise ValueError
            except ValueError:
                return await interaction.response.send_message(tr(interaction.locale, "❌ 請輸入 1 到 40320 之間的分鐘數。", "❌ Enter a number of minutes from 1 to 40320."), ephemeral=True)
        ok, status = await self.cog.take_action(interaction.guild, self.member_id, self.kind, self.reason.value.strip(), minutes, interaction.locale, self.announce_flag)
        if ok:
            text = tr(interaction.locale, "✅ 已執行處置並通知成員。", "✅ Action applied and the member was notified.")
        elif isinstance(status, tuple) and status[0] == "missing":
            from translator import is_en_locale
            text = sentence(status[1], is_en_locale(interaction.locale))
        else:
            text = {
                "not_found": tr(interaction.locale, "❌ 找不到此成員（可能已離開伺服器）。", "❌ Member not found (they may have left)."),
                "forbidden": tr(interaction.locale, "❌ 機器人權限不足或身分組位置不夠高。", "❌ The bot lacks permission or its role is too low."),
            }.get(status, tr(interaction.locale, "❌ 執行失敗。", "❌ Action failed."))
        await interaction.response.send_message(text, ephemeral=True)


async def setup(bot):
    await bot.add_cog(WarnCog(bot))
