import asyncio
import datetime
import hashlib
import logging
import os
import re
import secrets
import time
from urllib.parse import urlencode
from collections import deque
from functools import wraps

import discord
import psutil
import requests
from flask import jsonify, redirect, request, send_from_directory, session

from cogs.ticket import get_opener_id, is_ticket_channel
from cogs.welcome import DEFAULT_WELCOME, MAX_ROLES, publish_selfrole

STARTED_AT = time.time()
CLIENT_SECRET = os.environ.get("DISCORD_CLIENT_SECRET", "")
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "").rstrip("/")
DISCORD_API = "https://discord.com/api/v10"
GUILD_CACHE = {}
INVITE_PERMS = discord.Permissions(
    view_channel=True, send_messages=True, embed_links=True, attach_files=True,
    read_message_history=True, manage_channels=True, manage_roles=True, manage_messages=True,
    kick_members=True, ban_members=True, moderate_members=True, move_members=True,
    connect=True, speak=True, create_instant_invite=True,
)

SETTING_TYPES = {
    "room": discord.VoiceChannel,
    "trap": discord.TextChannel,
    "punish": discord.TextChannel,
    "ticket_panel": discord.TextChannel,
    "ticket_pending": discord.CategoryChannel,
    "ticket_resolved": discord.CategoryChannel,
}


class LogBuffer(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = deque(maxlen=200)
        self.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))

    def emit(self, record):
        self.lines.append(self.format(record))


LOG_BUFFER = LogBuffer()


def register_dashboard(app, bot):
    if LOG_BUFFER not in logging.getLogger().handlers:
        logging.getLogger().addHandler(LOG_BUFFER)
    secret = f"dash:{CLIENT_SECRET}:{os.environ.get('TOKEN', '')}"
    app.secret_key = hashlib.sha256(secret.encode()).hexdigest()
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=True,
        PERMANENT_SESSION_LIFETIME=43200,
    )

    def run_on_bot(coro, timeout=15):
        return asyncio.run_coroutine_threadsafe(coro, bot.loop).result(timeout=timeout)

    def redirect_uri():
        base = DASHBOARD_URL or request.url_root.rstrip("/").replace("http://", "https://")
        return base + "/callback"

    def invite_url(guild_id=None):
        params = {"client_id": bot.user.id, "scope": "bot applications.commands", "permissions": INVITE_PERMS.value}
        if guild_id:
            params.update(guild_id=guild_id, disable_guild_select="true")
        return "https://discord.com/oauth2/authorize?" + urlencode(params)

    def can_manage(uid, guild):
        return uid in bot.allowed_ids or guild.owner_id == uid or uid in bot.op_access_db.get(guild.id, [])

    AUDIT = {}
    AUDIT_LABELS = {"settings": "修改設定", "autoban": "切換陷阱自動封鎖", "staff": "調整票務管理身分組", "welcome": "儲存歡迎設定", "selfrole": "發送身分組領取訊息", "leave": "停止並離開語音頻道"}

    def audit(guild, text):
        AUDIT.setdefault(guild.id, deque(maxlen=100)).appendleft({"t": int(time.time()), "u": session.get("name", "?"), "x": text})

    def guarded(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not CLIENT_SECRET:
                return jsonify(error="尚未設定 DISCORD_CLIENT_SECRET"), 503
            uid = session.get("uid")
            if not uid:
                return jsonify(error="未登入"), 401
            if request.method == "POST" and not request.is_json:
                return jsonify(error="請求格式錯誤"), 400
            if not bot.is_ready():
                return jsonify(error="機器人尚未就緒"), 503
            guild_id = kwargs.get("guild_id")
            if guild_id is not None:
                guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
                if not guild or not can_manage(uid, guild):
                    return jsonify(error="沒有權限管理此伺服器"), 403
            res = fn(*args, **kwargs)
            if guild_id is not None and request.method == "POST":
                label = AUDIT_LABELS.get(request.path.rstrip("/").split("/")[-1])
                status = res[1] if isinstance(res, tuple) else res.status_code
                if label and status < 400:
                    audit(guild, label)
            return res
        return wrapper

    def dev_only(fn):
        inner = guarded(fn)

        @wraps(fn)
        def wrapper(*args, **kwargs):
            uid = session.get("uid")
            if not uid:
                return jsonify(error="未登入"), 401
            if uid not in bot.allowed_ids:
                return jsonify(error="僅限開發者"), 403
            return inner(*args, **kwargs)
        return wrapper

    def channel_name(guild, config, key):
        channel_id = config.get(key)
        channel = guild.get_channel(channel_id) if channel_id else None
        return channel.name if channel else None

    @app.get("/favicon.ico")
    def favicon():
        return send_from_directory(app.static_folder, "favicon.ico")

    @app.get("/login")
    def login():
        if not CLIENT_SECRET or not bot.is_ready():
            return redirect("/")
        state = secrets.token_urlsafe(16)
        session["state"] = state
        query = urlencode({
            "client_id": bot.user.id, "response_type": "code", "redirect_uri": redirect_uri(),
            "scope": "identify guilds", "state": state, "prompt": "none",
        })
        return redirect(f"https://discord.com/oauth2/authorize?{query}")

    @app.get("/callback")
    def callback():
        code = request.args.get("code")
        state = request.args.get("state")
        if not code or not state or state != session.pop("state", None):
            return redirect("/#/?error=login")
        try:
            token = requests.post(f"{DISCORD_API}/oauth2/token", data={
                "client_id": bot.user.id, "client_secret": CLIENT_SECRET, "grant_type": "authorization_code",
                "code": code, "redirect_uri": redirect_uri(),
            }, timeout=10)
            token.raise_for_status()
            headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
            user = requests.get(f"{DISCORD_API}/users/@me", headers=headers, timeout=10).json()
            guilds = requests.get(f"{DISCORD_API}/users/@me/guilds", headers=headers, timeout=10).json()
            uid = int(user["id"])
        except Exception:
            logging.exception("Discord 登入失敗")
            return redirect("/#/?error=login")
        session.clear()
        session["uid"] = uid
        session["name"] = user.get("global_name") or user.get("username", "使用者")
        session["avatar"] = user.get("avatar")
        session.permanent = True
        GUILD_CACHE[uid] = guilds if isinstance(guilds, list) else []
        return redirect("/#/servers")

    @app.get("/api/public")
    def public_stats():
        return jsonify(guilds=len(bot.guilds), members=sum(g.member_count or 0 for g in bot.guilds))

    @app.get("/api/me")
    def me():
        uid = session.get("uid")
        user = {"id": str(uid), "name": session.get("name"), "avatar": session.get("avatar")} if uid else None
        return jsonify(
            configured=bool(CLIENT_SECRET),
            user=user,
            dev=bool(uid and uid in bot.allowed_ids),
            invite=invite_url() if bot.user else None,
        )

    @app.post("/api/logout")
    def logout():
        GUILD_CACHE.pop(session.get("uid"), None)
        session.clear()
        return jsonify(ok=True)

    @app.get("/api/guilds")
    @guarded
    def my_guilds():
        uid = session["uid"]
        manage = [
            {"id": str(g.id), "name": g.name, "icon": g.icon.key if g.icon else None, "members": g.member_count,
             "role": "owner" if g.owner_id == uid else ("dev" if uid in bot.allowed_ids else "admin")}
            for g in bot.guilds if can_manage(uid, g)
        ]
        cached = GUILD_CACHE.get(uid)
        bot_ids = {g.id for g in bot.guilds}
        invite = []
        for g in cached or []:
            perms = int(g.get("permissions", 0))
            if int(g["id"]) not in bot_ids and (g.get("owner") or perms & 0x20 or perms & 0x8):
                invite.append({"id": g["id"], "name": g["name"], "icon": g.get("icon"), "url": invite_url(g["id"]), "role": "owner" if g.get("owner") else "admin"})
        return jsonify(manage=manage, invite=invite, invite_available=cached is not None)

    @app.get("/api/guilds/<guild_id>/overview")
    @guarded
    def overview(guild_id):
        guild = bot.get_guild(int(guild_id))
        config = bot.config_db.get(guild.id, {})
        welcome = bot.welcome_db.get(guild.id, {})
        music = bot.get_cog("Music")
        playing = music.sessions.get(guild.id) if music else None
        latency = bot.latency
        trap = channel_name(guild, config, "trap")
        room = channel_name(guild, config, "room")
        welcome_channel = channel_name(guild, config, "welcome")
        ticket_keys = ("ticket_panel", "ticket_pending", "ticket_resolved")
        ticket_set = sum(1 for key in ticket_keys if config.get(key))
        autoban = bool(bot.autoban_db.get(guild.id, False))
        features = [
            {"label": "陷阱頻道自動封鎖", "detail": f"#{trap}" if trap else "尚未設定陷阱頻道",
             "state": "ok" if trap and autoban else "idle", "text": "運作中" if trap and autoban else "未啟用"},
            {"label": "語音包廂", "detail": f"觸發頻道：{room}" if room else "尚未設定觸發頻道",
             "state": "ok" if room else "idle", "text": "運作中" if room else "未啟用"},
            {"label": "票務系統", "detail": "頻道與分類都已設定" if ticket_set == 3 else "需要設定開票頻道、待處理與已處理分類",
             "state": "ok" if ticket_set == 3 else ("warn" if ticket_set else "idle"),
             "text": "運作中" if ticket_set == 3 else ("需要設定" if ticket_set else "未啟用")},
            {"label": "歡迎訊息", "detail": f"#{welcome_channel}" if welcome_channel else "尚未設定歡迎頻道",
             "state": "ok" if welcome_channel and welcome.get("enabled", True) else "idle",
             "text": "運作中" if welcome_channel and welcome.get("enabled", True) else "未啟用"},
        ]
        return jsonify(
            name=guild.name,
            members=guild.member_count,
            latency=round(latency * 1000) if latency == latency and latency != float("inf") else None,
            uptime=int(time.time() - STARTED_AT),
            memory=psutil.Process().memory_info().rss // (1024 * 1024),
            voice=guild.voice_client.channel.name if guild.voice_client else None,
            playing=playing.title if playing else None,
            features=features,
        )

    @app.get("/api/guilds/<guild_id>/channels")
    @guarded
    def channels(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        items = [
            {"id": str(ch.id), "name": ch.name}
            for ch in guild.text_channels
            if ch.permissions_for(guild.me).send_messages
        ]
        return jsonify(channels=items)

    @app.post("/api/guilds/<guild_id>/autoban")
    @guarded
    def autoban(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        enabled = bool((request.get_json(silent=True) or {}).get("enabled"))
        bot.autoban_db[guild.id] = enabled
        run_on_bot(bot.save_state())
        return jsonify(ok=True, enabled=enabled)

    @app.post("/api/send")
    @guarded
    def send():
        data = request.get_json(silent=True) or {}
        content = str(data.get("content", "")).strip()
        if not content or len(content) > 2000:
            return jsonify(error="訊息長度需為 1 到 2000 字"), 400
        raw_id = str(data.get("channel_id", ""))
        channel = bot.get_channel(int(raw_id)) if raw_id.isdigit() else None
        if not isinstance(channel, discord.TextChannel):
            return jsonify(error="找不到文字頻道"), 404
        if not can_manage(session["uid"], channel.guild):
            return jsonify(error="沒有權限在此伺服器發送"), 403
        try:
            run_on_bot(channel.send(content, allowed_mentions=discord.AllowedMentions.none()))
        except Exception as e:
            return jsonify(error=f"發送失敗: {e}"), 500
        audit(channel.guild, f"以機器人身分在 #{channel.name} 發送訊息")
        return jsonify(ok=True)

    async def do_restart():
        await bot.save_state()
        await asyncio.sleep(1)
        await bot.close()
        os._exit(1)

    @app.post("/api/restart")
    @dev_only
    def restart():
        asyncio.run_coroutine_threadsafe(do_restart(), bot.loop)
        return jsonify(ok=True)

    @app.get("/api/logs")
    @dev_only
    def logs():
        return jsonify(lines=list(LOG_BUFFER.lines))

    @app.get("/api/guilds/<guild_id>/settings")
    @guarded
    def get_settings(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        config = bot.config_db.get(guild.id, {})

        def items(seq):
            return [{"id": str(c.id), "name": c.name} for c in seq]

        return jsonify(
            text=items(guild.text_channels),
            voice=items(guild.voice_channels),
            categories=items(guild.categories),
            roles=items(r for r in reversed(guild.roles) if not r.is_default() and not r.managed),
            config={key: (str(config[key]) if config.get(key) else None) for key in SETTING_TYPES},
            staff=[str(r) for r in config.get("ticket_staff", [])],
            autoban=bool(bot.autoban_db.get(guild.id, False)),
        )

    @app.post("/api/guilds/<guild_id>/settings")
    @guarded
    def set_setting(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        key = data.get("key")
        expected = SETTING_TYPES.get(key)
        if not expected:
            return jsonify(error="未知的設定項目"), 400
        config = bot.config_db.setdefault(guild.id, {})
        value = data.get("value")
        if value in (None, ""):
            config.pop(key, None)
            run_on_bot(bot.save_state())
            return jsonify(ok=True)
        channel = guild.get_channel(int(value)) if str(value).isdigit() else None
        if not isinstance(channel, expected):
            return jsonify(error="頻道類型不符"), 400
        config[key] = channel.id
        run_on_bot(bot.save_state())
        if key == "ticket_panel":
            cog = bot.get_cog("TicketCog")
            if cog:
                try:
                    run_on_bot(cog.send_panel(channel, force=True))
                except Exception as e:
                    return jsonify(ok=True, warning=f"已儲存，但發送開票訊息失敗: {e}")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/staff")
    @guarded
    def set_staff(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        raw_id = str(data.get("role_id", ""))
        role = guild.get_role(int(raw_id)) if raw_id.isdigit() else None
        if not role:
            return jsonify(error="找不到身分組"), 404
        staff = bot.config_db.setdefault(guild.id, {}).setdefault("ticket_staff", [])
        if data.get("enabled"):
            if role.id not in staff:
                staff.append(role.id)
        elif role.id in staff:
            staff.remove(role.id)
        run_on_bot(bot.save_state())
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/voice/leave")
    @guarded
    def voice_leave(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild or not guild.voice_client:
            return jsonify(error="機器人不在語音頻道中"), 404

        async def leave():
            music = bot.get_cog("Music")
            if music:
                await music._stop_playback(guild)
            await guild.voice_client.disconnect()

        run_on_bot(leave())
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/welcome")
    @guarded
    def get_welcome_settings(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        welcome = dict(DEFAULT_WELCOME)
        welcome.update(bot.welcome_db.get(guild.id, {}))
        for key in ("member_role", "bot_role"):
            welcome[key] = str(welcome[key]) if welcome.get(key) else None
        channel = bot.config_db.get(guild.id, {}).get("welcome")
        saved = bot.roles_db.get(guild.id, {})
        selfrole = {
            "channel": str(saved["channel"]) if saved.get("channel") else None,
            "type": saved.get("type", "button"),
            "title": saved.get("title", "身分組領取"),
            "content": saved.get("content", "點選下方的按鈕來領取身分組"),
            "roles": [str(r["id"]) for r in saved.get("roles", [])],
        }
        return jsonify(
            welcome=welcome,
            channel=str(channel) if channel else None,
            selfrole=selfrole,
            text=[{"id": str(c.id), "name": c.name} for c in guild.text_channels],
            roles=[{"id": str(r.id), "name": r.name} for r in reversed(guild.roles) if not r.is_default() and not r.managed],
        )

    @app.post("/api/guilds/<guild_id>/welcome")
    @guarded
    def save_welcome(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}

        def role_value(key):
            raw = str(data.get(key) or "")
            role = guild.get_role(int(raw)) if raw.isdigit() else None
            return role.id if role else None

        color = str(data.get("color", ""))
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            color = "#5865f2"
        bot.welcome_db[guild.id] = {
            "color": color,
            "enabled": bool(data.get("enabled")),
            "title": str(data.get("title", ""))[:256],
            "body": str(data.get("body", ""))[:4000],
            "thumbnail": str(data.get("thumbnail", ""))[:500],
            "image": str(data.get("image", ""))[:500],
            "member_role": role_value("member_role"),
            "bot_role": role_value("bot_role"),
        }
        config = bot.config_db.setdefault(guild.id, {})
        raw_channel = str(data.get("channel") or "")
        if raw_channel:
            channel = guild.get_channel(int(raw_channel)) if raw_channel.isdigit() else None
            if not isinstance(channel, discord.TextChannel):
                return jsonify(error="歡迎頻道必須是文字頻道"), 400
            config["welcome"] = channel.id
        else:
            config.pop("welcome", None)
        run_on_bot(bot.save_state())
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/selfrole")
    @guarded
    def save_selfrole(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        raw_channel = str(data.get("channel") or "")
        channel = guild.get_channel(int(raw_channel)) if raw_channel.isdigit() else None
        if not isinstance(channel, discord.TextChannel):
            return jsonify(error="請選擇發送頻道"), 400
        roles = []
        for raw in list(data.get("roles", []))[:MAX_ROLES]:
            role = guild.get_role(int(raw)) if str(raw).isdigit() else None
            if role and not role.is_default() and not role.managed:
                roles.append({"id": role.id, "label": role.name[:80]})
        if not roles:
            return jsonify(error="請至少選擇一個身分組"), 400
        old = bot.roles_db.get(guild.id, {})
        config = {
            "channel": channel.id,
            "type": "select" if data.get("type") == "select" else "button",
            "title": str(data.get("title", ""))[:256],
            "content": str(data.get("content", ""))[:4000],
            "roles": roles,
            "message_id": old.get("message_id") if old.get("channel") == channel.id else None,
        }
        try:
            run_on_bot(publish_selfrole(bot, guild, config))
        except Exception as e:
            return jsonify(error=f"發送失敗: {e}"), 500
        bot.roles_db[guild.id] = config
        run_on_bot(bot.save_state())
        return jsonify(ok=True)

    def target_member(guild, data):
        raw = str(data.get("member_id", ""))
        return guild.get_member(int(raw)) if raw.isdigit() else None

    @app.get("/api/guilds/<guild_id>/members")
    @guarded
    def members(guild_id):
        guild = bot.get_guild(int(guild_id))
        q = request.args.get("q", "").strip().lower()
        kind = request.args.get("f", "")
        wl = set(bot.whitelist_db.get(guild.id, []))
        op = set(bot.op_access_db.get(guild.id, []))
        out = []
        for m in guild.members:
            if (kind == "wl" and m.id not in wl) or (kind == "op" and m.id not in op):
                continue
            if q and q not in m.name.lower() and q not in m.display_name.lower() and q != str(m.id):
                continue
            out.append({
                "id": str(m.id), "name": m.name, "display": m.display_name, "avatar": m.display_avatar.url, "bot": m.bot,
                "wl": m.id in wl, "op": m.id in op,
                "roles": [r.name for r in reversed(m.roles) if not r.is_default()][:6],
            })
            if len(out) >= 30:
                break
        return jsonify(members=out)

    @app.post("/api/guilds/<guild_id>/punish")
    @guarded
    def punish(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        member = target_member(guild, data)
        action = data.get("action")
        if not member or action not in ("ban", "kick", "timeout"):
            return jsonify(error="參數錯誤"), 400
        if member.id == guild.owner_id or member.id in bot.allowed_ids or member.id == bot.user.id:
            return jsonify(error="不能處罰這個成員"), 400
        if member.top_role >= guild.me.top_role:
            return jsonify(error="機器人的身分組位置不夠高，無法處罰此成員"), 400
        reason = (str(data.get("reason", "")).strip() or "因違反相關規定")[:200]
        try:
            minutes = max(1, min(int(data.get("minutes", 10)), 40320))
        except (TypeError, ValueError):
            minutes = 10
        channel_id = bot.config_db.get(guild.id, {}).get("punish") if data.get("announce") else None

        async def go():
            if action == "ban":
                await member.ban(reason=reason)
            elif action == "kick":
                await member.kick(reason=reason)
            else:
                await member.timeout(datetime.timedelta(minutes=minutes), reason=reason)
            channel = guild.get_channel(channel_id) if channel_id else None
            if channel:
                await channel.send(f"# 🚨 通告\n> 用戶：{member.mention} ({member.name})\n> 因 {reason} 已被執行 {action}", allowed_mentions=discord.AllowedMentions.none())

        try:
            run_on_bot(go())
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        audit(guild, f"{action} {member.name}（{reason}）")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/member_role")
    @guarded
    def member_role(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        member = target_member(guild, data)
        raw = str(data.get("role_id", ""))
        role = guild.get_role(int(raw)) if raw.isdigit() else None
        if not member or not role or role.is_default() or role.managed:
            return jsonify(error="參數錯誤"), 400
        if role >= guild.me.top_role:
            return jsonify(error="該身分組的位置高於機器人"), 400
        add = bool(data.get("add"))
        try:
            run_on_bot(member.add_roles(role) if add else member.remove_roles(role))
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        audit(guild, f"{'新增' if add else '移除'} {member.name} 的身分組 {role.name}")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/access")
    @guarded
    def access(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        member = target_member(guild, data)
        kind = data.get("list")
        if not member or kind not in ("wl", "op"):
            return jsonify(error="參數錯誤"), 400
        uid = session["uid"]
        if kind == "op" and not (uid in bot.allowed_ids or guild.owner_id == uid):
            return jsonify(error="只有伺服器擁有者或開發者可以調整授權成員"), 403
        items = (bot.whitelist_db if kind == "wl" else bot.op_access_db).setdefault(guild.id, [])
        enabled = bool(data.get("enabled"))
        if enabled and member.id not in items:
            items.append(member.id)
        elif not enabled and member.id in items:
            items.remove(member.id)
        run_on_bot(bot.save_state())
        audit(guild, f"{'加入' if enabled else '移出'}{'白名單' if kind == 'wl' else '授權成員'}：{member.name}")
        return jsonify(ok=True)

    def ticket_rows(guild):
        config = bot.config_db.get(guild.id, {})
        rows = []
        for key, state in (("ticket_pending", "pending"), ("ticket_resolved", "resolved")):
            category = guild.get_channel(config.get(key)) if config.get(key) else None
            if isinstance(category, discord.CategoryChannel):
                for ch in category.text_channels:
                    if is_ticket_channel(ch):
                        opener = guild.get_member(get_opener_id(ch) or 0)
                        rows.append({"id": str(ch.id), "name": ch.name, "state": state,
                                     "opener": opener.display_name if opener else None, "created": int(ch.created_at.timestamp())})
        rows.sort(key=lambda r: r["created"], reverse=True)
        return rows

    @app.get("/api/guilds/<guild_id>/tickets")
    @guarded
    def tickets(guild_id):
        guild = bot.get_guild(int(guild_id))
        config = bot.config_db.get(guild.id, {})
        return jsonify(tickets=ticket_rows(guild), configured=bool(config.get("ticket_pending") and config.get("ticket_resolved")))

    @app.post("/api/guilds/<guild_id>/ticket_action")
    @guarded
    def ticket_action(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        action = data.get("action")
        row = next((r for r in ticket_rows(guild) if r["id"] == str(data.get("channel_id"))), None)
        if not row or action not in ("close", "reopen", "delete"):
            return jsonify(error="找不到這張工單"), 404
        channel = guild.get_channel(int(row["id"]))
        config = bot.config_db.get(guild.id, {})
        try:
            if action == "delete":
                run_on_bot(channel.delete())
            else:
                category = guild.get_channel(config.get("ticket_resolved" if action == "close" else "ticket_pending"))
                if not isinstance(category, discord.CategoryChannel):
                    return jsonify(error="尚未設定工單分類"), 400
                run_on_bot(channel.edit(category=category))
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        audit(guild, f"{ {'close': '關閉', 'reopen': '復原', 'delete': '刪除'}[action] }工單 #{row['name']}")
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/audit")
    @guarded
    def audit_log(guild_id):
        return jsonify(entries=list(AUDIT.get(int(guild_id), [])))
