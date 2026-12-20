"""排程系統：Cron 表達式、定時訊息／抽獎結束／備份／身分組，失敗通知。"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone, timedelta

import discord
from discord.ext import commands, tasks

TAIPEI = timezone(timedelta(hours=8))
MAX_SCHEDULES_PER_GUILD = 40
LOG_KEEP = 30


def now_ts() -> int:
    return int(time.time())


def taipei_now() -> datetime:
    return datetime.now(TAIPEI)


def _match_field(field: str, value: int, min_v: int, max_v: int) -> bool:
    field = field.strip()
    if field == "*":
        return True
    for part in field.split(","):
        part = part.strip()
        if not part:
            continue
        if part.startswith("*/"):
            try:
                step = int(part[2:])
            except ValueError:
                return False
            if step <= 0:
                return False
            if (value - min_v) % step == 0:
                return True
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                lo, hi = int(a), int(b)
            except ValueError:
                return False
            if lo <= value <= hi:
                return True
            continue
        try:
            if int(part) == value:
                return True
        except ValueError:
            return False
    return False


def _weekday_ok(expr: str, dt: datetime) -> bool:
    cron_wd = (dt.weekday() + 1) % 7
    candidates = {0, 7} if cron_wd == 0 else {cron_wd}
    for part in expr.split(","):
        part = part.strip()
        if not part:
            continue
        if part == "*":
            return True
        if part.startswith("*/"):
            try:
                step = int(part[2:])
            except ValueError:
                continue
            if step > 0 and cron_wd % step == 0:
                return True
            continue
        if "-" in part:
            lo_s, _, hi_s = part.partition("-")
            try:
                lo, hi = int(lo_s), int(hi_s)
            except ValueError:
                continue
            if any(lo <= c <= hi for c in candidates):
                return True
            continue
        try:
            v = int(part)
        except ValueError:
            continue
        if v == 7:
            v = 0
        if v == cron_wd:
            return True
    return False


def _day_matches(day: str, month: str, weekday: str, dt: datetime) -> bool:
    if not _match_field(month, dt.month, 1, 12):
        return False
    day_star = day.strip() == "*"
    wd_star = weekday.strip() == "*"
    day_ok = _match_field(day, dt.day, 1, 31)
    wd_ok = _weekday_ok(weekday, dt)
    if day_star and wd_star:
        return True
    if not day_star and not wd_star:
        return day_ok or wd_ok
    if not day_star:
        return day_ok
    return wd_ok


def cron_match(expr: str, dt: datetime) -> bool:
    parts = expr.split()
    if len(parts) != 5:
        return False
    minute, hour, day, month, weekday = parts
    return (
        _match_field(minute, dt.minute, 0, 59)
        and _match_field(hour, dt.hour, 0, 23)
        and _day_matches(day, month, weekday, dt)
    )


def next_cron_after(expr: str, after: datetime | None = None, limit_days: int = 400) -> int | None:
    parts = expr.split()
    if len(parts) != 5:
        return None
    minute, hour, day, month, weekday = parts
    base = (after or taipei_now()).replace(second=0, microsecond=0) + timedelta(minutes=1)
    start_day = base.replace(hour=0, minute=0)
    for offset in range(limit_days + 1):
        cur = start_day + timedelta(days=offset)
        if not _day_matches(day, month, weekday, cur):
            continue
        for h in range(24):
            if not _match_field(hour, h, 0, 23):
                continue
            for m in range(60):
                if not _match_field(minute, m, 0, 59):
                    continue
                cand = cur.replace(hour=h, minute=m)
                if cand >= base:
                    return int(cand.timestamp())
    return None


def validate_cron(expr: str) -> str:
    expr = (expr or "").strip()
    parts = expr.split()
    if len(parts) != 5:
        raise ValueError("Cron 需為 5 欄位：分 時 日 月 週，例如 0 9 * * 1-5")
    if next_cron_after(expr, taipei_now()) is None:
        raise ValueError("無法計算下次執行時間，請檢查 Cron")
    return expr


BACKUP_KEEP = 7


async def prune_backups(channel, guild_id, keep=BACKUP_KEEP):
    prefix = f"SNAPSHOT_{guild_id}_"
    found = []
    async for message in channel.history(limit=300):
        if message.author.id != channel.guild.me.id:
            continue
        if any(att.filename.startswith(prefix) for att in message.attachments):
            found.append(message)
    for old in found[keep:]:
        try:
            await old.delete()
        except discord.HTTPException:
            logging.warning("刪除舊備份失敗")


class ScheduleCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        if not hasattr(bot, "schedules_db"):
            bot.schedules_db = {}
        self._last_minute = None
        self.runner.start()

    def cog_unload(self):
        self.runner.cancel()

    def guild_jobs(self, guild_id: int) -> list:
        return self.bot.schedules_db.setdefault(guild_id, [])

    def find_job(self, guild_id: int, job_id: str) -> dict | None:
        for j in self.guild_jobs(guild_id):
            if j.get("id") == job_id:
                return j
        return None

    def append_log(self, job: dict, ok: bool, message: str):
        logs = job.setdefault("logs", [])
        logs.insert(0, {"ts": now_ts(), "ok": ok, "message": message[:300]})
        del logs[LOG_KEEP:]

    async def notify_fail(self, guild: discord.Guild, job: dict, error: str):
        ch_id = job.get("notify_channel")
        if not ch_id:
            return
        channel = guild.get_channel(int(ch_id))
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            await channel.send(
                f"⚠️ **排程失敗**\n"
                f"> 名稱：{job.get('name', job.get('id'))}\n"
                f"> 類型：{job.get('type')}\n"
                f"> 原因：{error[:200]}",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException as e:
            logging.warning("排程失敗通知發送失敗: %s", e)

    async def run_job(self, guild: discord.Guild, job: dict):
        kind = job.get("type")
        try:
            if kind == "message":
                await self._run_message(guild, job)
            elif kind == "end_giveaway":
                await self._run_end_giveaway(guild, job)
            elif kind == "end_poll":
                await self._run_end_poll(guild, job)
            elif kind == "backup":
                await self._run_backup(guild, job)
            elif kind == "role":
                await self._run_role(guild, job)
            else:
                raise ValueError(f"未知排程類型: {kind}")
            self.append_log(job, True, "執行成功")
            job["last_run"] = now_ts()
            job["last_error"] = None
        except Exception as e:
            logging.exception("排程執行失敗 %s", job.get("id"))
            msg = str(e)[:300]
            self.append_log(job, False, msg)
            job["last_run"] = now_ts()
            job["last_error"] = msg
            await self.notify_fail(guild, job, msg)
        # 單次任務執行後停用
        if job.get("once"):
            job["enabled"] = False
        elif job.get("cron"):
            job["next_run"] = next_cron_after(job["cron"])
        await self.bot.save_state()

    async def _run_message(self, guild: discord.Guild, job: dict):
        ch = guild.get_channel(int(job.get("channel_id") or 0))
        if not isinstance(ch, (discord.TextChannel, discord.VoiceChannel)):
            raise ValueError("找不到發送頻道")
        content = (job.get("content") or "").strip()
        if not content:
            raise ValueError("訊息內容是空的")
        await ch.send(content[:2000], allowed_mentions=discord.AllowedMentions(everyone=False, roles=True, users=True))

    async def _run_end_giveaway(self, guild: discord.Guild, job: dict):
        cog = self.bot.get_cog("Engage")
        if not cog:
            raise ValueError("互動模組未載入")
        mid = int(job.get("target_id") or 0)
        items = self.bot.giveaways_db.get(guild.id, [])
        g = next((x for x in items if x.get("id") == mid), None)
        if not g:
            raise ValueError("找不到抽獎")
        if g.get("ended"):
            return
        await cog.end_giveaway(guild, g)

    async def _run_end_poll(self, guild: discord.Guild, job: dict):
        cog = self.bot.get_cog("Engage")
        if not cog:
            raise ValueError("互動模組未載入")
        mid = int(job.get("target_id") or 0)
        items = self.bot.polls_db.get(guild.id, [])
        p = next((x for x in items if x.get("id") == mid), None)
        if not p:
            raise ValueError("找不到投票")
        if p.get("ended"):
            return
        await cog.end_poll(guild, p)

    async def _run_backup(self, guild: discord.Guild, job: dict):
        from cogs.admin import build_snapshot_async
        import json, io
        ch_id = job.get("channel_id")
        channel = guild.get_channel(int(ch_id)) if ch_id else None
        if not isinstance(channel, discord.TextChannel):
            raise ValueError("請設定備份要發到的頻道")
        data = await build_snapshot_async(guild, include_messages=True, include_bans=True)
        raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        filename = f"SNAPSHOT_{guild.id}_{taipei_now().strftime('%Y%m%d_%H%M')}.json"
        await channel.send(
            content=f"🗂️ 排程備份：**{guild.name}**",
            file=discord.File(io.BytesIO(raw), filename=filename),
        )
        await prune_backups(channel, guild.id)

    async def _run_role(self, guild: discord.Guild, job: dict):
        member = guild.get_member(int(job.get("member_id") or 0))
        role = guild.get_role(int(job.get("role_id") or 0))
        if not member or not role:
            raise ValueError("找不到成員或身分組")
        if role.is_default() or role.managed:
            raise ValueError("不能操作此身分組")
        if role >= guild.me.top_role:
            raise ValueError("身分組位置高於機器人")
        action = job.get("role_action") or "add"
        if action == "remove":
            await member.remove_roles(role, reason="排程撤銷身分組")
        else:
            await member.add_roles(role, reason="排程給予身分組")

    @tasks.loop(seconds=20)
    async def runner(self):
        dt = taipei_now().replace(second=0, microsecond=0)
        key = (dt.year, dt.month, dt.day, dt.hour, dt.minute)
        if key == self._last_minute:
            return
        self._last_minute = key
        for guild in list(self.bot.guilds):
            jobs = list(self.guild_jobs(guild.id))
            for job in jobs:
                if not job.get("enabled"):
                    continue
                due = False
                if job.get("once") and job.get("run_at"):
                    if int(job["run_at"]) <= int(dt.timestamp()) and (not job.get("last_run") or job["last_run"] < job["run_at"]):
                        due = True
                elif job.get("cron"):
                    try:
                        if cron_match(job["cron"], dt):
                            # 同一分鐘不重複
                            if job.get("last_run") and abs(now_ts() - int(job["last_run"])) < 50:
                                continue
                            due = True
                    except Exception:
                        continue
                if due:
                    await self.run_job(guild, job)
                    await asyncio.sleep(0.5)

    @runner.before_loop
    async def before_runner(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(ScheduleCog(bot))
