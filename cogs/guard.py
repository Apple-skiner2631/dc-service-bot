import collections
import copy
import datetime
import logging
import re
import time

import discord
from discord.ext import commands

from translator import guild_en

LINK_RE = re.compile(r"(https?://\S+|discord\.gg/\S+|discord(?:app)?\.com/invite/\S+)", re.IGNORECASE)
LOG_MAX = 100

# Permissions that make a role "dangerous" for the strip-roles punishment.
DANGEROUS_PERMS = (
    "administrator", "manage_guild", "manage_roles", "manage_channels", "manage_webhooks",
    "kick_members", "ban_members", "moderate_members", "mention_everyone", "manage_messages",
)


# Punishments a rule can combine. "strip" removes roles holding any of strip_perms.
PUNISH_TYPES = ("timeout", "strip", "kick", "ban")


DEFAULTS = {
    "rate": {"on": True, "count": 15, "seconds": 60, "minutes": 10, "punish": ["timeout"], "strip_perms": list(DANGEROUS_PERMS)},
    "dup": {"on": True, "count": 4, "seconds": 30, "minutes": 10, "punish": ["timeout"], "strip_perms": list(DANGEROUS_PERMS)},
    "mention": {"on": True, "minutes": 10, "punish": ["timeout"], "strip_perms": list(DANGEROUS_PERMS)},
    "newlink": {"on": True, "days": 7, "minutes": 60, "punish": ["timeout"], "strip_perms": list(DANGEROUS_PERMS)},
    "webhook": {"on": True, "allowed": []},
    "mass_create": {"on": True, "count": 5, "seconds": 60, "minutes": 60, "punish": ["timeout"], "strip_perms": list(DANGEROUS_PERMS)},
    "role_escalation": {"on": True},
    "mass_dm": {"on": True, "count": 10, "seconds": 3600},
    "bot_join": {"on": True, "allowed": []},
    "mass_kick": {"on": True, "count": 10, "seconds": 60},
}

BOUNDS = {
    "count": (2, 500), "seconds": (5, 86400), "minutes": (1, 40320), "days": (0, 365),
}


MSG_MAX = 300

def fill_template(template, values):
    out = template
    for key, value in values.items():
        out = out.replace(f"%{key}%", str(value))
    return out


def guard_db(bot):
    if not hasattr(bot, "guard_db"):
        bot.guard_db = {}
    return bot.guard_db


def normalize(data):
    """Merge user input onto defaults and clamp every value to a safe range."""
    out = copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return out
    for key, default in DEFAULTS.items():
        src = data.get(key) if isinstance(data.get(key), dict) else {}
        out[key]["on"] = bool(src.get("on", default["on"]))
        out[key]["msg"] = str(src.get("msg", "") or "").strip()[:MSG_MAX]
        for field, value in default.items():
            if field == "on":
                continue
            if field == "punish":
                if isinstance(src.get("punish"), list):
                    raw = src["punish"]
                elif "strip" in src:  # legacy boolean from older saves
                    raw = ["timeout"] + (["strip"] if src.get("strip") else [])
                else:
                    raw = value
                picked = []
                for item in raw:
                    if item in PUNISH_TYPES and item not in picked:
                        picked.append(item)
                out[key]["punish"] = picked or ["timeout"]
                continue
            if field == "strip_perms":
                raw = src.get("strip_perms", value) if isinstance(src.get("strip_perms", value), list) else []
                out[key]["strip_perms"] = [perm for perm in raw if perm in DANGEROUS_PERMS]
                continue
            if field == "allowed":
                ids = src.get("allowed", value)
                out[key]["allowed"] = [str(x) for x in (ids if isinstance(ids, list) else []) if str(x).isdigit()][:100]
                continue
            low, high = BOUNDS[field]
            try:
                n = int(src.get(field, value))
            except (TypeError, ValueError):
                n = value
            out[key][field] = min(max(n, low), high)
    return out


def cfg(bot, guild_id):
    saved = guard_db(bot).get(guild_id)
    return normalize(saved) if saved else copy.deepcopy(DEFAULTS)


def punish_channel(bot, guild):
    channel_id = bot.config_db.get(guild.id, {}).get("punish")
    channel = guild.get_channel(channel_id) if channel_id else None
    return channel if isinstance(channel, discord.TextChannel) else None


class GuardCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        guard_db(bot)
        if not hasattr(bot, "guard_log"):
            bot.guard_log = {}
        if not hasattr(bot, "guard_quarantine"):
            bot.guard_quarantine = {}
        self.msgs = collections.defaultdict(collections.deque)
        self.events = collections.defaultdict(collections.deque)
        self.dms = collections.defaultdict(collections.deque)

    # ---------- helpers ----------
    def exempt(self, member):
        if member.bot:
            return True
        g = member.guild
        if member.id == g.owner_id or member.id in self.bot.allowed_ids:
            return True
        if member.id in self.bot.whitelist_db.get(g.id, []):
            return True
        if member.id in self.bot.op_access_db.get(g.id, []):
            return True
        return member.guild_permissions.administrator

    def log(self, guild, zh, en_text):
        entries = self.bot.guard_log.setdefault(guild.id, collections.deque(maxlen=LOG_MAX))
        entries.append({"t": int(time.time()), "zh": zh, "en": en_text})

    async def report(self, guild, zh, en_text, owner=False, key=None, vars=None):
        custom = cfg(self.bot, guild.id).get(key, {}).get("msg") if key else ""
        if custom:
            zh = en_text = fill_template(custom, vars or {})
        self.log(guild, zh, en_text)
        channel = punish_channel(self.bot, guild)
        if channel:
            try:
                await channel.send(embed=discord.Embed(
                    title="🛡️ 防護系統" if not guild_en(self.bot, guild.id) else "🛡️ Guard",
                    description=en_text if guild_en(self.bot, guild.id) else zh,
                    color=discord.Color.red(),
                ))
            except discord.HTTPException:
                logging.warning("防護通告發送失敗")
        if owner and guild.owner:
            try:
                await guild.owner.send(f"**{guild.name}** 🛡️ {en_text if guild_en(self.bot, guild.id) else zh}")
            except discord.HTTPException:
                pass

    @staticmethod
    async def purge(messages):
        for m in messages:
            try:
                await m.delete()
            except discord.HTTPException:
                pass

    @staticmethod
    async def timeout(member, minutes, reason):
        try:
            await member.timeout(discord.utils.utcnow() + datetime.timedelta(minutes=minutes), reason=reason)
            return True
        except discord.HTTPException:
            return False

    async def punish(self, member, key, c, reason):
        """Apply every punishment the rule has selected (any combination)."""
        rule = c[key]
        acts = rule.get("punish") or ["timeout"]
        ok = True
        if "strip" in acts:
            perms = set(rule.get("strip_perms") or [])
            roles = [
                r for r in member.roles
                if not r.is_default() and not r.managed
                and any(getattr(r.permissions, perm) for perm in perms)
            ]
            if roles:
                try:
                    await member.remove_roles(*roles, reason=reason)
                    store = guard_db(self.bot).setdefault(member.guild.id, {}).setdefault("_quarantine", {})
                    store[str(member.id)] = [r.id for r in roles]
                    self.bot.request_save()
                except discord.HTTPException:
                    logging.warning("防護拔除權限身分組失敗")
        if "ban" in acts:
            try:
                await member.ban(reason=reason)
                return True
            except discord.HTTPException:
                return False
        if "kick" in acts:
            try:
                await member.kick(reason=reason)
                return True
            except discord.HTTPException:
                return False
        if "timeout" in acts:
            ok = await self.timeout(member, rule.get("minutes", 10), reason)
        return ok

    def count_recent(self, key, seconds, limit_store):
        now = time.time()
        dq = limit_store[key]
        dq.append(now)
        while dq and now - dq[0] > seconds:
            dq.popleft()
        return len(dq)

    async def latest_actor(self, guild, action, target_id):
        try:
            async for entry in guild.audit_logs(limit=5, action=action):
                if entry.target and getattr(entry.target, "id", None) == target_id:
                    if (discord.utils.utcnow() - entry.created_at).total_seconds() < 15:
                        return entry.user
        except discord.HTTPException:
            return None
        return None

    # ---------- messages: rate, duplicate, @everyone, new-account links, webhooks ----------
    @commands.Cog.listener()
    async def on_message(self, message):
        if not message.guild:
            return
        guild = message.guild
        c = cfg(self.bot, guild.id)

        if message.webhook_id is not None:
            if c["webhook"]["on"] and str(message.webhook_id) not in c["webhook"]["allowed"]:
                await self.purge([message])
                await self.report(guild,
                    f"已刪除未授權 Webhook 發送的訊息（Webhook ID {message.webhook_id}）",
                    f"Deleted a message from an unauthorized webhook (ID {message.webhook_id})", owner=True,
                    key="webhook", vars={"user": message.webhook_id, "id": message.webhook_id})
            return

        member = message.author
        if not isinstance(member, discord.Member) or self.exempt(member):
            return

        now = time.time()
        dq = self.msgs[(guild.id, member.id)]
        dq.append((now, message))
        horizon = max(c["rate"]["seconds"], c["dup"]["seconds"], 60)
        while dq and now - dq[0][0] > horizon:
            dq.popleft()

        if c["rate"]["on"]:
            recent = [m for t, m in dq if now - t <= c["rate"]["seconds"]]
            if len(recent) > c["rate"]["count"]:
                await self.purge(recent)
                dq.clear()
                await self.punish(member, "rate", c, "防護：防刷頻")
                await self.report(guild,
                    f"{member.name} 在 {c['rate']['seconds']} 秒內發言超過 {c['rate']['count']} 則，已禁言 {c['rate']['minutes']} 分鐘",
                    f"{member.name} sent more than {c['rate']['count']} messages in {c['rate']['seconds']}s and was timed out for {c['rate']['minutes']} min",
                    key="rate", vars={"user": member.name, "count": c["rate"]["count"], "seconds": c["rate"]["seconds"], "minutes": c["rate"]["minutes"]})
                return

        if c["dup"]["on"] and message.content:
            same = [m for t, m in dq if now - t <= c["dup"]["seconds"] and m.content == message.content]
            if len(same) >= c["dup"]["count"]:
                await self.purge(same)
                dq.clear()
                await self.punish(member, "dup", c, "防護：洗版")
                await self.report(guild,
                    f"{member.name} 短時間內重複發送相同內容，已刪除並禁言 {c['dup']['minutes']} 分鐘",
                    f"{member.name} repeated the same message; deleted and timed out for {c['dup']['minutes']} min",
                    key="dup", vars={"user": member.name, "count": c["dup"]["count"], "seconds": c["dup"]["seconds"], "minutes": c["dup"]["minutes"]})
                return

        if c["mention"]["on"] and message.mention_everyone and not member.guild_permissions.mention_everyone:
            await self.purge([message])
            await self.punish(member, "mention", c, "防護：@everyone")
            await self.report(guild,
                f"{member.name} 無權使用 @everyone / @here，已刪除並禁言 {c['mention']['minutes']} 分鐘",
                f"{member.name} used @everyone/@here without permission; deleted and timed out for {c['mention']['minutes']} min",
                key="mention", vars={"user": member.name, "minutes": c["mention"]["minutes"]})
            return

        if c["newlink"]["on"] and LINK_RE.search(message.content or ""):
            age_days = (discord.utils.utcnow() - member.created_at).total_seconds() / 86400
            if age_days < c["newlink"]["days"]:
                await self.purge([message])
                await self.punish(member, "newlink", c, "防護：新帳號連結")
                await self.report(guild,
                    f"帳號建立未滿 {c['newlink']['days']} 天的 {member.name} 發送連結，已刪除並禁言 {c['newlink']['minutes']} 分鐘",
                    f"{member.name} (account under {c['newlink']['days']} days old) posted a link; deleted and timed out for {c['newlink']['minutes']} min",
                    key="newlink", vars={"user": member.name, "days": c["newlink"]["days"], "minutes": c["newlink"]["minutes"]})

    # ---------- unknown bots ----------
    @commands.Cog.listener()
    async def on_member_join(self, member):
        c = cfg(self.bot, member.guild.id)
        if not (member.bot and c["bot_join"]["on"]):
            return
        if str(member.id) in c["bot_join"]["allowed"]:
            return
        try:
            await member.kick(reason="防護：未授權的機器人")
        except discord.HTTPException:
            return
        await self.report(member.guild,
            f"未授權的機器人 {member.name}（ID {member.id}）已被踢出。如需放行，請將其 ID 加入允許清單",
            f"Unauthorized bot {member.name} (ID {member.id}) was kicked. Add its ID to the allow list to permit it",
            owner=True, key="bot_join", vars={"user": member.name, "id": member.id})

    # ---------- mass kick ----------
    @commands.Cog.listener()
    async def on_member_remove(self, member):
        guild = member.guild
        c = cfg(self.bot, guild.id)
        if not c["mass_kick"]["on"]:
            return
        actor = await self.latest_actor(guild, discord.AuditLogAction.kick, member.id)
        if actor is None:
            return
        actor_member = guild.get_member(actor.id)
        if actor_member is None or self.exempt(actor_member):
            return
        count = self.count_recent(
            ("kick", guild.id, actor.id), c["mass_kick"]["seconds"], self.events)
        if count < c["mass_kick"]["count"]:
            return
        self.events[("kick", guild.id, actor.id)].clear()
        removed = [r for r in actor_member.roles if not r.is_default() and r.permissions.kick_members]
        if removed:
            try:
                await actor_member.remove_roles(*removed, reason="防護：大量踢人")
                guard_db(self.bot).setdefault(guild.id, {}).setdefault("_quarantine", {})[str(actor.id)] = [r.id for r in removed]
            except discord.HTTPException:
                pass
        await self.report(guild,
            f"{actor.name} 在 {c['mass_kick']['seconds']} 秒內踢出超過 {c['mass_kick']['count']} 人，已暫停其踢出權限",
            f"{actor.name} kicked more than {c['mass_kick']['count']} members in {c['mass_kick']['seconds']}s; kick permission suspended",
            owner=True, key="mass_kick", vars={"user": actor.name, "count": c["mass_kick"]["count"], "seconds": c["mass_kick"]["seconds"]})

    # ---------- mass create channels / roles ----------
    async def _mass_create(self, guild, action, target_id, label_zh, label_en):
        c = cfg(self.bot, guild.id)
        if not c["mass_create"]["on"]:
            return
        actor = await self.latest_actor(guild, action, target_id)
        if actor is None:
            return
        actor_member = guild.get_member(actor.id)
        if actor_member is None or self.exempt(actor_member):
            return
        count = self.count_recent(("create", guild.id, actor.id), c["mass_create"]["seconds"], self.events)
        if count < c["mass_create"]["count"]:
            return
        self.events[("create", guild.id, actor.id)].clear()
        await self.punish(actor_member, "mass_create", c, "防護：大量建立")
        await self.report(guild,
            f"{actor.name} 在 {c['mass_create']['seconds']} 秒內大量建立{label_zh}，已禁言 {c['mass_create']['minutes']} 分鐘",
            f"{actor.name} created many {label_en} in {c['mass_create']['seconds']}s; timed out for {c['mass_create']['minutes']} min",
            owner=True, key="mass_create", vars={"user": actor.name, "count": c["mass_create"]["count"], "seconds": c["mass_create"]["seconds"], "minutes": c["mass_create"]["minutes"]})

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        await self._mass_create(channel.guild, discord.AuditLogAction.channel_create, channel.id, "頻道", "channels")

    @commands.Cog.listener()
    async def on_guild_role_create(self, role):
        await self._mass_create(role.guild, discord.AuditLogAction.role_create, role.id, "身分組", "roles")

    # ---------- role privilege escalation ----------
    @commands.Cog.listener()
    async def on_guild_role_update(self, before, after):
        guild = after.guild
        c = cfg(self.bot, guild.id)
        if not c["role_escalation"]["on"]:
            return
        if before.permissions.administrator or not after.permissions.administrator:
            return
        actor = await self.latest_actor(guild, discord.AuditLogAction.role_update, after.id)
        actor_member = guild.get_member(actor.id) if actor else None
        if actor_member and (actor_member.id == guild.owner_id or actor_member.id in self.bot.allowed_ids):
            return
        try:
            await after.edit(permissions=before.permissions, reason="防護：還原管理員權限提升")
        except discord.HTTPException:
            return
        who = actor.name if actor else "未知"
        await self.report(guild,
            f"身分組 {after.name} 被提升為管理員（操作者：{who}），已自動還原",
            f"Role {after.name} was granted Administrator (by {who}); the change was reverted",
            owner=True, key="role_escalation", vars={"user": who, "role": after.name})

    # ---------- /dm rate limit (called from the dm command) ----------
    def dm_allowed(self, guild, user_id):
        c = cfg(self.bot, guild.id)["mass_dm"]
        if not c["on"]:
            return True
        member = guild.get_member(user_id)
        if member and self.exempt(member):
            return True
        now = time.time()
        dq = self.dms[(guild.id, user_id)]
        while dq and now - dq[0] > c["seconds"]:
            dq.popleft()
        if len(dq) >= c["count"]:
            self.log(guild, f"成員 {user_id} 的 /dm 次數已達上限", f"Member {user_id} reached the /dm limit")
            return False
        dq.append(now)
        return True


async def setup(bot):
    await bot.add_cog(GuardCog(bot))
