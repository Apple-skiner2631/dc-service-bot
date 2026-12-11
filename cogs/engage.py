import logging
import random
import time

import discord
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


def poll_embed(p) -> discord.Embed:
    counts = poll_counts(p)
    voters = len(p["votes"])
    lines = []
    for i, (opt, c) in enumerate(zip(p["options"], counts)):
        pct = c / voters if voters else 0
        filled = round(pct * 10)
        lines.append(f"**{i + 1}. {opt}**\n{'█' * filled}{'░' * (10 - filled)} {c} 票（{pct:.0%}）")
    if p["ended"]:
        status = "已結束"
    elif p["ends_at"]:
        status = f"結束：<t:{p['ends_at']}:R>"
    else:
        status = "手動結束"
    embed = discord.Embed(title=f"📊 {p['question']}"[:256], description="\n\n".join(lines), color=0x95A5A6 if p["ended"] else 0x5865F2)
    embed.add_field(name="狀態", value=status, inline=False)
    embed.set_footer(text=f"共 {voters} 人投票・{'可複選' if p['multiple'] else '單選'}")
    return embed


def gw_embed(g) -> discord.Embed:
    if g["ended"]:
        winners = "、".join(f"<@{u}>" for u in g["winner_ids"]) or "沒有符合資格的參加者"
        return discord.Embed(title=f"🎊 已結束：{g['prize']}"[:256], description=f"**中獎者**：{winners}\n**參加人數**：{len(g['entries'])}", color=0x95A5A6)
    extra = f"\n**限定身分組**：<@&{g['role']}>" if g["role"] else ""
    return discord.Embed(
        title=f"🎉 {g['prize']}"[:256],
        description=(
            f"按下方按鈕參加！\n\n**中獎人數**：{g['winners']}\n**主辦**：<@{g['host']}>\n"
            f"**結束**：<t:{g['ends_at']}:R>（<t:{g['ends_at']}:f>）\n**參加人數**：{len(g['entries'])}{extra}"
        ),
        color=0xEB459E,
    )


class PollButton(ui.Button):
    def __init__(self, index: int, label: str):
        super().__init__(label=label[:80], style=discord.ButtonStyle.secondary, custom_id=f"poll:{index}", row=index // 5)
        self.index = index

    async def callback(self, interaction: discord.Interaction):
        await interaction.client.get_cog("Engage").vote(interaction, self.index)


class PollView(ui.View):
    def __init__(self, options: list):
        super().__init__(timeout=None)
        for i, opt in enumerate(options[:MAX_OPTIONS]):
            self.add_item(PollButton(i, f"{i + 1}. {opt}"))


class GiveawayView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @ui.button(label="🎉 參加", style=discord.ButtonStyle.primary, custom_id="gw:join")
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
            return await interaction.response.send_message("❌ 這個投票已經結束。", ephemeral=True)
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
        await interaction.response.edit_message(embed=poll_embed(p))

    async def join(self, interaction: discord.Interaction):
        g = self.find(self.bot.giveaways_db, interaction.guild_id, interaction.message.id)
        if not g or g["ended"]:
            return await interaction.response.send_message("❌ 這個抽獎已經結束。", ephemeral=True)
        if g["role"] and not any(r.id == g["role"] for r in interaction.user.roles):
            return await interaction.response.send_message("❌ 你沒有參加資格（需要指定的身分組）。", ephemeral=True)
        uid = interaction.user.id
        if uid in g["entries"]:
            g["entries"].remove(uid)
            text = "已退出抽獎。"
        else:
            g["entries"].append(uid)
            text = "✅ 已成功參加抽獎！"
        self.bot.request_save()
        await interaction.response.send_message(text, ephemeral=True)
        try:
            await interaction.message.edit(embed=gw_embed(g))
        except discord.HTTPException:
            pass

    async def create_poll(self, guild, channel, question, options, minutes, multiple):
        p = {"id": 0, "channel": channel.id, "question": question[:200], "options": [o[:80] for o in options][:MAX_OPTIONS],
             "votes": {}, "multiple": bool(multiple), "ends_at": now() + minutes * 60 if minutes else 0, "ended": False}
        message = await channel.send(embed=poll_embed(p), view=PollView(p["options"]))
        p["id"] = message.id
        self.bot.polls_db.setdefault(guild.id, []).append(p)
        self.bot.request_save()
        return p

    async def end_poll(self, guild, p):
        p["ended"] = True
        message = await self.fetch_message(guild, p)
        if message:
            try:
                await message.edit(embed=poll_embed(p), view=None)
            except discord.HTTPException:
                pass
        self.bot.request_save()

    async def create_giveaway(self, guild, channel, prize, winners, minutes, host_id, role_id):
        g = {"id": 0, "channel": channel.id, "prize": prize[:100], "winners": winners, "host": host_id, "ends_at": now() + minutes * 60,
             "entries": [], "role": role_id or 0, "ended": False, "winner_ids": []}
        message = await channel.send(embed=gw_embed(g), view=GiveawayView())
        g["id"] = message.id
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
                await message.edit(embed=gw_embed(g), view=None)
            except discord.HTTPException:
                pass
        channel = guild.get_channel(g["channel"])
        if channel:
            mentions = "、".join(f"<@{u}>" for u in winners)
            text = f"🎉 恭喜 {mentions}！獲得 **{g['prize']}**" if winners else f"😢 **{g['prize']}** 沒有符合資格的參加者。"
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
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)
        items = [o.strip() for o in options.split("|") if o.strip()]
        if not 2 <= len(items) <= MAX_OPTIONS:
            return await interaction.response.send_message("❌ 請提供 2 到 10 個選項，用 | 分隔。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.create_poll(interaction.guild, interaction.channel, question, items, minutes, multiple)
        await interaction.followup.send("✅ 投票已建立。", ephemeral=True)

    @poll_group.command(name="end", description="提前結束投票")
    @app_commands.describe(message_id="投票訊息 ID")
    async def poll_end(self, interaction: discord.Interaction, message_id: str):
        if not self.allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)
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
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.create_giveaway(interaction.guild, interaction.channel, prize, winners, minutes, interaction.user.id, role.id if role else 0)
        await interaction.followup.send("✅ 抽獎已開始。", ephemeral=True)

    @giveaway_group.command(name="end", description="提前結束抽獎並抽出中獎者")
    @app_commands.describe(message_id="抽獎訊息 ID")
    async def giveaway_end(self, interaction: discord.Interaction, message_id: str):
        if not self.allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)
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
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)
        g = self.find(self.bot.giveaways_db, interaction.guild_id, int(message_id)) if message_id.isdigit() else None
        if not g or not g["ended"]:
            return await interaction.response.send_message("❌ 找不到已結束的抽獎。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.end_giveaway(interaction.guild, g, reroll=True)
        await interaction.followup.send("✅ 已重新抽出中獎者。", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Engage(bot))
