import asyncio
import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
 
import discord
from discord.ext import commands, tasks
 
from cogs.voice import voice_owners
 
TAIPEI_TZ = timezone(timedelta(hours=8))
RETENTION_DAYS = 90
FILE_PATTERN = re.compile(r"^stats_(\d+)_(\d{6})\.json$")
MARKER_TEXT = "📊 伺服器統計資料（請勿刪除此訊息）"
 
 
def now_taipei():
    return datetime.now(TAIPEI_TZ)
 
 
def hour_key(dt):
    return dt.strftime("%Y%m%d%H")
 
 
def month_key(dt):
    return dt.strftime("%Y%m")
 
 
def month_last_moment(month):
    year, mon = int(month[:4]), int(month[4:])
    first_next = datetime(year + (1 if mon == 12 else 0), 1 if mon == 12 else mon + 1, 1, tzinfo=TAIPEI_TZ)
    return first_next - timedelta(seconds=1)
 
 
class StatsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data = {}
        self.message_ids = {}
        self.dirty = set()
        self.loaded = False
        self.sampler.start()
        self.flusher.start()
        self.janitor.start()
 
    def cog_unload(self):
        self.sampler.cancel()
        self.flusher.cancel()
        self.janitor.cancel()
 
    def bucket(self, guild_id):
        dt = now_taipei()
        month = month_key(dt)
        hours = self.data.setdefault(guild_id, {}).setdefault(month, {})
        record = hours.setdefault(hour_key(dt), {"m": 0, "vs": 0, "vn": 0, "c": {}})
        return record, (guild_id, month)
 
    @commands.Cog.listener()
    async def on_ready(self):
        if self.loaded:
            return
        self.loaded = True
        await self.load_history()
 
    async def load_history(self):
        store_id = getattr(self.bot, "store_channel_id", 0)
        if not store_id:
            return
        try:
            channel = await self.bot.fetch_channel(store_id)
            seen = set()
            async for message in channel.history(limit=500):
                if message.author.id != self.bot.user.id:
                    continue
                for attachment in message.attachments:
                    match = FILE_PATTERN.match(attachment.filename)
                    if not match:
                        continue
                    guild_id, month = int(match.group(1)), match.group(2)
                    if (guild_id, month) in seen:
                        continue
                    seen.add((guild_id, month))
                    payload = json.loads((await attachment.read()).decode("utf-8"))
                    self.data.setdefault(guild_id, {})[month] = payload.get("hours", {})
                    self.message_ids[(guild_id, month)] = message.id
            logging.info(f"已載入統計資料：{len(seen)} 個月份檔")
        except Exception:
            logging.exception("讀取統計資料失敗")
 
    @commands.Cog.listener()
    async def on_app_command_completion(self, interaction: discord.Interaction, command):
        if not interaction.guild_id:
            return
        record, key = self.bucket(interaction.guild_id)
        name = command.qualified_name
        record["c"][name] = record["c"].get(name, 0) + 1
        self.dirty.add(key)
 
    @tasks.loop(minutes=10)
    async def sampler(self):
        for guild in self.bot.guilds:
            occupied = 0
            for vc in guild.voice_channels:
                if vc.id in voice_owners:
                    occupied += sum(1 for m in vc.members if not m.bot)
            record, key = self.bucket(guild.id)
            record["m"] = guild.member_count or 0
            record["vs"] += occupied
            record["vn"] += 1
            self.dirty.add(key)
 
    @sampler.before_loop
    async def before_sampler(self):
        await self.bot.wait_until_ready()
 
    @tasks.loop(minutes=30)
    async def flusher(self):
        await self.flush()
 
    @flusher.before_loop
    async def before_flusher(self):
        await self.bot.wait_until_ready()
 
    def prune(self):
        cutoff = hour_key(now_taipei() - timedelta(days=RETENTION_DAYS))
        for guild_id, months in self.data.items():
            for month, hours in months.items():
                expired = [key for key in hours if key < cutoff]
                for key in expired:
                    del hours[key]
                if expired:
                    self.dirty.add((guild_id, month))
 
    async def flush(self):
        store_id = getattr(self.bot, "store_channel_id", 0)
        if not store_id or not self.dirty:
            return
        self.prune()
        pending = list(self.dirty)
        self.dirty.clear()
        try:
            channel = await self.bot.fetch_channel(store_id)
        except Exception:
            logging.exception("統計資料頻道讀取失敗")
            self.dirty.update(pending)
            return
        for index, (guild_id, month) in enumerate(pending):
            if index:
                await asyncio.sleep(2)
            hours = self.data.get(guild_id, {}).get(month, {})
            payload = json.dumps(
                {"guild": guild_id, "month": month, "hours": hours},
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            filename = f"stats_{guild_id}_{month}.json"
            try:
                existing = self.message_ids.get((guild_id, month))
                if existing:
                    try:
                        message = await channel.fetch_message(existing)
                        await message.edit(attachments=[discord.File(io.BytesIO(payload), filename=filename)])
                        continue
                    except discord.NotFound:
                        pass
                message = await channel.send(content=MARKER_TEXT, file=discord.File(io.BytesIO(payload), filename=filename))
                self.message_ids[(guild_id, month)] = message.id
            except Exception:
                logging.exception(f"寫入統計資料失敗: {filename}")
                self.dirty.add((guild_id, month))
 
    @tasks.loop(hours=24)
    async def janitor(self):
        store_id = getattr(self.bot, "store_channel_id", 0)
        cutoff = now_taipei() - timedelta(days=RETENTION_DAYS)
        for (guild_id, month), message_id in list(self.message_ids.items()):
            if month_last_moment(month) >= cutoff:
                continue
            if store_id:
                try:
                    channel = await self.bot.fetch_channel(store_id)
                    message = await channel.fetch_message(message_id)
                    await message.delete()
                except discord.NotFound:
                    pass
                except Exception:
                    logging.exception(f"刪除過期統計資料失敗: {month}")
                    continue
            self.message_ids.pop((guild_id, month), None)
            self.data.get(guild_id, {}).pop(month, None)
            logging.info(f"已刪除過期統計資料: {guild_id} {month}")
 
    @janitor.before_loop
    async def before_janitor(self):
        await self.bot.wait_until_ready()
 
    def query(self, guild_id, days):
        days = min(max(int(days), 1), RETENTION_DAYS)
        start_key = hour_key(now_taipei() - timedelta(days=days))
        months = dict(self.data.get(guild_id, {}))
        members = []
        voice_sum = [[0] * 24 for _ in range(7)]
        voice_n = [[0] * 24 for _ in range(7)]
        daily = {}
        totals = {}
        for month in sorted(months):
            hours = dict(months[month])
            for key in sorted(hours):
                if key < start_key:
                    continue
                record = hours[key]
                dt = datetime.strptime(key, "%Y%m%d%H").replace(tzinfo=TAIPEI_TZ)
                if record.get("m"):
                    members.append({"t": key, "m": record["m"]})
                if record.get("vn"):
                    voice_sum[dt.weekday()][dt.hour] += record.get("vs", 0)
                    voice_n[dt.weekday()][dt.hour] += record["vn"]
                day_total = 0
                for name, count in dict(record.get("c", {})).items():
                    day_total += count
                    totals[name] = totals.get(name, 0) + count
                daily[key[:8]] = daily.get(key[:8], 0) + day_total
        heat = [
            [round(voice_sum[d][h] / voice_n[d][h], 1) if voice_n[d][h] else 0 for h in range(24)]
            for d in range(7)
        ]
        top = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:10]
        return {
            "days": days,
            "members": members,
            "voice": heat,
            "daily": [{"d": d, "n": n} for d, n in sorted(daily.items())],
            "commands": [{"name": name, "count": count} for name, count in top],
        }
 
 
async def setup(bot):
    await bot.add_cog(StatsCog(bot))
 
