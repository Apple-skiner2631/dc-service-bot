import logging
import random
import time

import discord
from translator import tr, is_en_locale
from discord import app_commands, ui
from discord.ext import commands, tasks

MAX_OPTIONS = 10


def now() -> int:
    return int(time.time())


def poll_counts(p) -> list:
    counts = [0] * len(p["options"])
    for picks in p["votes"].values():
        for i in picks:
            if 0 <= i < len(counts):
                counts[i] += 1
    return counts


def _dash_base() -> str:
    import os
    return (os.environ.get("DASHBOARD_URL") or "").rstrip("/")


def poll_embed(p, locale=None) -> discord.Embed:
    counts = poll_counts(p)
    voters = len(p["votes"])
    lines = []
    for i, (opt, c) in enumerate(zip(p["options"], counts)):
        pct = c / voters if voters else 0
        filled = round(pct * 10)
        lines.append(f"**{i + 1}. {opt}**\n{'█' * filled}{'░' * (10 - filled)} {c} ({pct:.0%})")
    color = 0x95A5A6 if p["ended"] else 0x5865F2
    en = is_en_locale(locale)
    if p["ended"]:
        embed = discord.Embed(title=f"📊 {p['question']}"[:256], description="\n\n".join(lines), color=color)
        embed.add_field(name=tr(locale, "狀態", "Status"), value=tr(locale, "已結束", "Ended"), inline=True)
        embed.add_field(name=tr(locale, "投票人數", "Voters"), value=str(voters), inline=True)
        embed.set_footer(text=tr(locale, f"{'可複選' if p['multiple'] else '單選'} ｜ 已結束", f"{'Multiple choice' if p['multiple'] else 'Single choice'} · Ended"))
    else:
        embed = discord.Embed(title=f"📊 {p['question']}"[:256], description="\n\n".join(lines), color=color)
        if p["ends_at"]:
            embed.add_field(name=tr(locale, "剩餘時間", "Time left"), value=f"<t:{p['ends_at']}:R>", inline=True)
        else:
            embed.add_field(name=tr(locale, "剩餘時間", "Time left"), value=tr(locale, "手動結束", "Manual end"), inline=True)
        embed.add_field(name=tr(locale, "投票人數", "Voters"), value=str(voters), inline=True)
        embed.add_field(name=tr(locale, "模式", "Mode"), value=tr(locale, "可複選" if p["multiple"] else "單選", "Multiple" if p["multiple"] else "Single"), inline=True)
        if p["ends_at"]:
            embed.set_footer(text=tr(locale, f"結束於 <t:{p['ends_at']}:f>", f"Ends <t:{p['ends_at']}:f>"))
        else:
            embed.set_footer(text=tr(locale, "手動結束", "Manual end"))
    return embed


def gw_embed(g, locale=None) -> discord.Embed:
    if g["ended"]:
        winners = (", " if is_en_locale(locale) else "、").join(f"<@{u}>" for u in g["winner_ids"]) or tr(locale, "沒有符合資格的參加者", "No eligible entrants")
        embed = discord.Embed(
            title=tr(locale, "🎊 已結束！", "🎊 Giveaway ended"),
            description=f"**{g['prize']}**\n\n**{tr(locale, '中獎者', 'Winners')}**\n{winners}",
            color=0x95A5A6,
        )
        embed.add_field(name=tr(locale, "參加人數", "Entries"), value=str(len(g["entries"])), inline=True)
        embed.add_field(name=tr(locale, "中獎名額", "Winners"), value=str(g["winners"]), inline=True)
        embed.set_footer(text=tr(locale, f"{g['winners']} 位中獎者 ｜ 已結束", f"{g['winners']} winner(s) · Ended"))
        return embed
    extra = ("\n**" + tr(locale, "限定身分組", "Required role") + f"**: <@&{g['role']}>") if g.get("role") else ""
    embed = discord.Embed(
        title=f"🎉 {g['prize']}"[:256],
        description=tr(locale, "按下方按鈕參加！", "Click the button below to enter!") + extra,
        color=0x57F287,
    )
    embed.add_field(name=tr(locale, "剩餘時間", "Time left"), value=f"<t:{g['ends_at']}:R>", inline=True)
    embed.add_field(name=tr(locale, "主辦人", "Hosted by"), value=f"<@{g['host']}>", inline=True)
    embed.add_field(name=tr(locale, "中獎名額", "Winners"), value=str(g["winners"]), inline=True)
    embed.set_footer(text=tr(locale, f"{g['winners']} 位中獎者 ｜ 結束於 <t:{g['ends_at']}:f> ｜ 已有 {len(g['entries'])} 人參加", f"{g['winners']} winner(s) · Ends <t:{g['ends_at']}:f> · {len(g['entries'])} entered"))
    return embed



class PollButton(ui.Button):
    def __init__(self, index: int, label: str):
        super().__init__(label=label[:80], style=discord.ButtonStyle.secondary, custom_id=f"poll:{index}", row=index // 5)
        self.index = index

    async def callback(self, interaction: discord.Interaction):
        await interaction.client.get_cog("Engage").vote(interaction, self.index)


class PollView(ui.View):
    def __init__(self, options: list, guild_id: int = 0, message_id: int = 0):
        super().__init__(timeout=None)
        for i, opt in enumerate(options[:MAX_OPTIONS]):
            self.add_item(PollButton(i, f"{i + 1}. {opt}"))
        base = _dash_base()
        if base and guild_id and message_id:
            self.add_item(ui.Button(
                label="查看投票",
                style=discord.ButtonStyle.link,
                url=f"{base}/public/poll/{guild_id}/{message_id}",
                row=4,
            ))


class GiveawayView(ui.View):
    def __init__(self, guild_id: int = 0, message_id: int = 0):
        super().__init__(timeout=None)
        base = _dash_base()
        if base and guild_id and message_id:
            self.add_item(ui.Button(
                label="View",
                style=discord.ButtonStyle.link,
                url=f"{base}/public/giveaway/{guild_id}/{message_id}",
                row=0,
            ))

    @ui.button(label="🎉 參加", style=discord.ButtonStyle.success, custom_id="gw:join", row=0)
    async def join(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.client.get_cog("Engage").join(interaction)


class Engage(commands.Cog):
    poll_group = app_commands.Group(name="poll", description="投票系統", guild_only=True)
    giveaway_group = app_commands.Group(name="giveaway", description="抽獎系統", guild_only=True)

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(PollView([str(i + 1) for i in range(MAX_OPTIONS)]))
        self.bot.add_view(GiveawayView())
        self.tick.start()

    async def cog_unload(self):
        self.tick.cancel()

    def allowed(self, interaction: discord.Interaction) -> bool:
        uid = interaction.user.id
        return uid in self.bot.allowed_ids or uid == interaction.guild.owner_id or uid in self.bot.op_access_db.get(interaction.guild_id, [])

    @staticmethod
    def find(store: dict, guild_id: int, message_id: int):
        return next((x for x in store.get(guild_id, []) if x["id"] == message_id), None)

    async def fetch_message(self, guild, item):
        channel = guild.get_channel(item["channel"])
        if not channel:
            return None
        try:
            return await channel.fetch_message(item["id"])
        except discord.HTTPException:
            return None

    async def vote(self, interaction: discord.Interaction, index: int):
        p = self.find(self.bot.polls_db, interaction.guild_id, interaction.message.id)
        if not p or p["ended"]:
            return await interaction.response.send_message(tr(interaction.locale, "❌ 這個投票已經結束。", "❌ This poll has ended."), ephemeral=True)
        uid = str(interaction.user.id)
        current = set(p["votes"].get(uid, []))
        if p["multiple"]:
            current ^= {index}
        else:
            current = set() if current == {index} else {index}
        if current:
            p["votes"][uid] = sorted(current)
        else:
            p["votes"].pop(uid, None)
        self.bot.request_save()
        await interaction.response.edit_message(embed=poll_embed(p, p.get("locale") or interaction.locale))

    async def join(self, interaction: discord.Interaction):
        g = self.find(self.bot.giveaways_db, interaction.guild_id, interaction.message.id)
        if not g or g["ended"]:
            return await interaction.response.send_message(tr(interaction.locale, "❌ 這個抽獎已經結束。", "❌ This giveaway has ended."), ephemeral=True)
        if g["role"] and not any(r.id == g["role"] for r in interaction.user.roles):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 你沒有參加資格（需要指定的身分組）。", "❌ You are not eligible (required role missing)."), ephemeral=True)
        uid = interaction.user.id
        if uid in g["entries"]:
            g["entries"].remove(uid)
            text = tr(interaction.locale, "已退出抽獎。", "You left the giveaway.")
        else:
            g["entries"].append(uid)
            text = tr(interaction.locale, "✅ 已成功參加抽獎！", "✅ You entered the giveaway!")
        self.bot.request_save()
        await interaction.response.send_message(text, ephemeral=True)
        try:
            await interaction.message.edit(embed=gw_embed(g, g.get("locale") or interaction.locale))
        except discord.HTTPException:
            pass

    async def create_poll(self, guild, channel, question, options, minutes, multiple, locale=None):
        p = {"id": 0, "channel": channel.id, "question": question[:200], "options": [o[:80] for o in options][:MAX_OPTIONS],
             "votes": {}, "multiple": bool(multiple), "ends_at": now() + minutes * 60 if minutes else 0, "ended": False,
             "locale": str(locale) if locale else ""}
        message = await channel.send(embed=poll_embed(p, locale), view=PollView(p["options"]))
        p["id"] = message.id
        # 重新附上帶連結的 View
        try:
            await message.edit(view=PollView(p["options"], guild.id, message.id))
        except discord.HTTPException:
            pass
        self.bot.polls_db.setdefault(guild.id, []).append(p)
        self.bot.request_save()
        return p

    async def end_poll(self, guild, p):
        p["ended"] = True
        message = await self.fetch_message(guild, p)
        if message:
            try:
                await message.edit(embed=poll_embed(p, p.get("locale")), view=None)
            except discord.HTTPException:
                pass
        self.bot.request_save()

    async def create_giveaway(self, guild, channel, prize, winners, minutes, host_id, role_id, locale=None):
        g = {"id": 0, "channel": channel.id, "prize": prize[:100], "winners": winners, "host": host_id, "ends_at": now() + minutes * 60,
             "entries": [], "role": role_id or 0, "ended": False, "winner_ids": [], "locale": str(locale) if locale else ""}
        message = await channel.send(embed=gw_embed(g, locale), view=GiveawayView())
        g["id"] = message.id
        try:
            await message.edit(view=GiveawayView(guild.id, message.id))
        except discord.HTTPException:
            pass
        self.bot.giveaways_db.setdefault(guild.id, []).append(g)
        self.bot.request_save()
        return g

    async def end_giveaway(self, guild, g, reroll=False):
        exclude = set(g["winner_ids"]) if reroll else set()
        pool = [u for u in g["entries"] if u not in exclude and (m := guild.get_member(u)) and not m.bot]
        if reroll and not pool:
            pool = [u for u in g["entries"] if (m := guild.get_member(u)) and not m.bot]
        winners = random.sample(pool, min(g["winners"], len(pool)))
        g["ended"] = True
        g["winner_ids"] = winners
        message = await self.fetch_message(guild, g)
        if message:
            try:
                await message.edit(embed=gw_embed(g, g.get("locale")), view=None)
            except discord.HTTPException:
                pass
        channel = guild.get_channel(g["channel"])
        if channel:
            mentions = "、".join(f"<@{u}>" for u in winners)
            text = f"🎉 {mentions} · **{g['prize']}**" if winners else f"😢 **{g['prize']}** — no entrants / 沒有符合資格的參加者"
            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions(users=True))
            except discord.HTTPException:
                pass
        self.bot.request_save()

    @tasks.loop(seconds=20)
    async def tick(self):
        t = now()
        for gid, items in list(self.bot.giveaways_db.items()):
            guild = self.bot.get_guild(gid)
            for g in items:
                if guild and not g["ended"] and g["ends_at"] <= t:
                    try:
                        await self.end_giveaway(guild, g)
                    except Exception:
                        logging.exception("結束抽獎失敗")
        for gid, items in list(self.bot.polls_db.items()):
            guild = self.bot.get_guild(gid)
            for p in items:
                if guild and not p["ended"] and p["ends_at"] and p["ends_at"] <= t:
                    try:
                        await self.end_poll(guild, p)
                    except Exception:
                        logging.exception("結束投票失敗")

    @tick.before_loop
    async def before_tick(self):
        await self.bot.wait_until_ready()

    @poll_group.command(name="create", description="建立投票")
    @app_commands.describe(question="投票題目", options="2 到 10 個選項，用 | 分隔", minutes="幾分鐘後結束，0 為手動結束", multiple="是否可複選")
    async def poll_create(self, interaction: discord.Interaction, question: str, options: str, minutes: app_commands.Range[int, 0, 43200] = 60, multiple: bool = False):
        if not self.allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Permission denied."), ephemeral=True)
        items = [o.strip() for o in options.split("|") if o.strip()]
        if not 2 <= len(items) <= MAX_OPTIONS:
            return await interaction.response.send_message("❌ 請提供 2 到 10 個選項，用 | 分隔。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.create_poll(interaction.guild, interaction.channel, question, items, minutes, multiple, interaction.locale)
        await interaction.followup.send(tr(interaction.locale, "✅ 投票已建立。", "✅ Poll created."), ephemeral=True)

    @poll_group.command(name="end", description="提前結束投票")
    @app_commands.describe(message_id="投票訊息 ID")
    async def poll_end(self, interaction: discord.Interaction, message_id: str):
        if not self.allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Permission denied."), ephemeral=True)
        p = self.find(self.bot.polls_db, interaction.guild_id, int(message_id)) if message_id.isdigit() else None
        if not p or p["ended"]:
            return await interaction.response.send_message("❌ 找不到進行中的投票。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.end_poll(interaction.guild, p)
        await interaction.followup.send("✅ 投票已結束。", ephemeral=True)

    @giveaway_group.command(name="start", description="開始抽獎")
    @app_commands.describe(prize="獎品", minutes="幾分鐘後結束", winners="中獎人數", role="限定參加的身分組（選填）")
    async def giveaway_start(self, interaction: discord.Interaction, prize: str, minutes: app_commands.Range[int, 1, 43200] = 60, winners: app_commands.Range[int, 1, 20] = 1, role: discord.Role = None):
        if not self.allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Permission denied."), ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.create_giveaway(interaction.guild, interaction.channel, prize, winners, minutes, interaction.user.id, role.id if role else 0, interaction.locale)
        await interaction.followup.send("✅ 抽獎已開始。", ephemeral=True)

    @giveaway_group.command(name="end", description="提前結束抽獎並抽出中獎者")
    @app_commands.describe(message_id="抽獎訊息 ID")
    async def giveaway_end(self, interaction: discord.Interaction, message_id: str):
        if not self.allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Permission denied."), ephemeral=True)
        g = self.find(self.bot.giveaways_db, interaction.guild_id, int(message_id)) if message_id.isdigit() else None
        if not g or g["ended"]:
            return await interaction.response.send_message("❌ 找不到進行中的抽獎。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.end_giveaway(interaction.guild, g)
        await interaction.followup.send("✅ 抽獎已結束。", ephemeral=True)

    @giveaway_group.command(name="reroll", description="重新抽出中獎者")
    @app_commands.describe(message_id="抽獎訊息 ID")
    async def giveaway_reroll(self, interaction: discord.Interaction, message_id: str):
        if not self.allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Permission denied."), ephemeral=True)
        g = self.find(self.bot.giveaways_db, interaction.guild_id, int(message_id)) if message_id.isdigit() else None
        if not g or not g["ended"]:
            return await interaction.response.send_message("❌ 找不到已結束的抽獎。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.end_giveaway(interaction.guild, g, reroll=True)
        await interaction.followup.send("✅ 已重新抽出中獎者。", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Engage(bot))
