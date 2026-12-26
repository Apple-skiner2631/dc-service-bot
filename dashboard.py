import binascii
import base64
import asyncio
import datetime
import hashlib
import json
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

from cogs.admin import apply_snapshot, build_snapshot, validate_snapshot
from cogs.engage import poll_counts
from cogs.ticket import get_opener_id, is_ticket_channel
from cogs.welcome import DEFAULT_WELCOME, MAX_ROLES, get_welcome, publish_selfrole
from translator import guild_en, msg as tmsg
from b2_store import B2, B2Error, MAX_UPLOAD_BYTES
from permissions_util import CORE_PERMISSIONS, missing_guild
from permutil import set_flags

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
    if not hasattr(bot, "started_at"):
        bot.started_at = time.time()
    if LOG_BUFFER not in logging.getLogger().handlers:
        logging.getLogger().addHandler(LOG_BUFFER)
    secret = f"dash:{CLIENT_SECRET}:{os.environ.get('TOKEN', '')}"
    app.secret_key = hashlib.sha256(secret.encode()).hexdigest()
    app.config.update(
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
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
    RESTORE_JOBS = {}
    AUDIT_LABELS = {"settings": "修改設定", "autoban": "切換陷阱自動封鎖", "staff": "調整票務管理身分組", "welcome": "儲存歡迎設定", "selfrole": "發送身分組領取訊息", "leave": "停止並離開語音頻道", "channel_edit": "修改頻道", "channel_create": "建立頻道", "channel_delete": "刪除頻道", "channel_move": "移動頻道", "channel_clone": "複製頻道", "role_create": "建立身分組", "role_edit": "修改身分組", "role_delete": "刪除身分組", "guild_edit": "修改伺服器設定"}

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

    def playlist_db(guild_id):
        if not hasattr(bot, "playlists_db"):
            bot.playlists_db = {}
        return bot.playlists_db.setdefault(guild_id, [])

    @app.get("/api/guilds/<guild_id>/playlist")
    @guarded
    def playlist_list(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        return jsonify(items=playlist_db(guild.id), storage=B2.configured)

    @app.post("/api/guilds/<guild_id>/playlist/add_url")
    @guarded
    def playlist_add_url(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        url = str(data.get("url", "")).strip()
        if not re.fullmatch(r"https?://\S{4,490}", url):
            return jsonify(error="請貼上 http 或 https 開頭的有效網址"), 400
        title = str(data.get("title", "")).strip()[:120] or url[:120]
        item = {"id": secrets.token_hex(6), "kind": "url", "title": title, "url": url, "added_at": int(time.time())}
        playlist_db(guild.id).append(item)
        run_on_bot(bot.save_state())
        audit(guild, f"播放單新增：{title[:40]}")
        return jsonify(ok=True, item=item)

    @app.post("/api/guilds/<guild_id>/playlist/upload")
    @guarded
    def playlist_upload(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        if not B2.configured:
            return jsonify(error="尚未設定音檔儲存（B2），請先在 Render 設定環境變數"), 503
        data = request.get_json(silent=True) or {}
        filename = str(data.get("name", ""))
        if not B2.allowed_file(filename):
            return jsonify(error="只支援 mp3、m4a、ogg、wav 格式"), 400
        try:
            raw = base64.b64decode(str(data.get("data", "")), validate=True)
        except (binascii.Error, ValueError):
            return jsonify(error="檔案內容格式錯誤"), 400
        if not raw:
            return jsonify(error="檔案是空的"), 400
        if len(raw) > MAX_UPLOAD_BYTES:
            return jsonify(error="檔案超過 10 MB，請壓縮後再上傳"), 400
        item_id = secrets.token_hex(6)
        object_name = f"music/{guild.id}/{item_id}_{B2.safe_name(filename)}"
        try:
            B2.upload(object_name, raw)
        except (B2Error, requests.RequestException) as e:
            logging.exception("音檔上傳 B2 失敗")
            return jsonify(error=f"上傳失敗：{str(e)[:150]}"), 502
        item = {"id": item_id, "kind": "file", "title": B2.safe_name(filename)[:120], "object": object_name, "added_at": int(time.time())}
        playlist_db(guild.id).append(item)
        run_on_bot(bot.save_state())
        audit(guild, f"播放單上傳：{item['title'][:40]}")
        return jsonify(ok=True, item=item)

    PLAYLIST_ZIP_MAX = 60 * 1024 * 1024
    PLAYLIST_ZIP_UNPACK_MAX = 90 * 1024 * 1024
    PLAYLIST_MAX_ITEMS = 100

    @app.get("/api/guilds/<guild_id>/playlist/export")
    @guarded
    def playlist_export(guild_id):
        import io, json as _json, zipfile
        from flask import Response
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        items = playlist_db(guild.id)
        has_files = any(i["kind"] == "file" for i in items)
        if has_files and not B2.configured:
            return jsonify(error="尚未設定音檔儲存（B2），無法匯出上傳的音檔"), 503
        buf = io.BytesIO()
        manifest = {"version": 1, "items": []}
        total = 0
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for n, item in enumerate(items):
                entry = {"title": item["title"], "kind": item["kind"]}
                if item["kind"] == "url":
                    entry["url"] = item["url"]
                else:
                    try:
                        resp = requests.get(B2.signed_url(item["object"]), timeout=60)
                        resp.raise_for_status()
                    except (B2Error, requests.RequestException):
                        logging.exception("匯出音檔失敗")
                        return jsonify(error=f"無法下載音檔：{item['title'][:40]}"), 502
                    total += len(resp.content)
                    if total > PLAYLIST_ZIP_UNPACK_MAX:
                        return jsonify(error="播放單音檔總量過大，無法匯出"), 413
                    name = f"audio/{n:03d}_{B2.safe_name(item['title'])}"
                    zf.writestr(name, resp.content)
                    entry["file"] = name
                manifest["items"].append(entry)
            zf.writestr("manifest.json", _json.dumps(manifest, ensure_ascii=False, indent=2))
        return Response(
            buf.getvalue(),
            mimetype="application/zip",
            headers={"Content-Disposition": f"attachment; filename=playlist-{guild.id}.zip"},
        )

    @app.post("/api/guilds/<guild_id>/playlist/import")
    @guarded
    def playlist_import(guild_id):
        import io, json as _json, zipfile
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        filename = str(data.get("name", ""))
        if not filename.lower().endswith(".zip"):
            return jsonify(error="請上傳 .zip 檔案"), 400
        try:
            raw = base64.b64decode(str(data.get("data", "")), validate=True)
        except (binascii.Error, ValueError):
            return jsonify(error="檔案內容格式錯誤"), 400
        if not raw or len(raw) > PLAYLIST_ZIP_MAX:
            return jsonify(error="zip 檔案大小不符（最大 60 MB）"), 400
        try:
            zf = zipfile.ZipFile(io.BytesIO(raw))
        except zipfile.BadZipFile:
            return jsonify(error="不是有效的 zip 檔案"), 400
        with zf:
            infos = zf.infolist()
            if len(infos) > PLAYLIST_MAX_ITEMS + 2:
                return jsonify(error="zip 內的檔案數量過多"), 400
            if sum(i.file_size for i in infos) > PLAYLIST_ZIP_UNPACK_MAX:
                return jsonify(error="zip 解壓後太大"), 400
            names = {i.filename for i in infos}
            if "manifest.json" not in names:
                return jsonify(error="zip 內缺少 manifest.json"), 400
            try:
                manifest = _json.loads(zf.read("manifest.json").decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return jsonify(error="manifest.json 格式錯誤"), 400
            entries = manifest.get("items") if isinstance(manifest, dict) else None
            if not isinstance(entries, list):
                return jsonify(error="manifest.json 缺少 items"), 400
            items = playlist_db(guild.id)
            if len(items) + len(entries) > PLAYLIST_MAX_ITEMS:
                return jsonify(error=f"播放單最多 {PLAYLIST_MAX_ITEMS} 首"), 400
            added, skipped = 0, 0
            for entry in entries[:PLAYLIST_MAX_ITEMS]:
                if not isinstance(entry, dict):
                    skipped += 1
                    continue
                title = str(entry.get("title", "")).strip()[:120] or "未命名"
                if entry.get("kind") == "url":
                    url = str(entry.get("url", "")).strip()
                    if not re.fullmatch(r"https?://\S{4,490}", url):
                        skipped += 1
                        continue
                    items.append({"id": secrets.token_hex(6), "kind": "url", "title": title, "url": url, "added_at": int(time.time())})
                    added += 1
                elif entry.get("kind") == "file":
                    member = str(entry.get("file", ""))
                    if member not in names or not B2.allowed_file(member):
                        skipped += 1
                        continue
                    content = zf.read(member)
                    if not content or len(content) > MAX_UPLOAD_BYTES:
                        skipped += 1
                        continue
                    if not B2.configured:
                        return jsonify(error="尚未設定音檔儲存（B2），無法匯入音檔"), 503
                    item_id = secrets.token_hex(6)
                    object_name = f"music/{guild.id}/{item_id}_{B2.safe_name(member)}"
                    try:
                        B2.upload(object_name, content)
                    except (B2Error, requests.RequestException):
                        logging.exception("匯入音檔上傳失敗")
                        skipped += 1
                        continue
                    items.append({"id": item_id, "kind": "file", "title": title, "object": object_name, "added_at": int(time.time())})
                    added += 1
                else:
                    skipped += 1
        run_on_bot(bot.save_state())
        audit(guild, f"播放單匯入：新增 {added} 首")
        return jsonify(ok=True, added=added, skipped=skipped)

    @app.post("/api/guilds/<guild_id>/playlist/remove")
    @guarded
    def playlist_remove(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        items = playlist_db(guild.id)
        item = next((i for i in items if i["id"] == str(data.get("id"))), None)
        if not item:
            return jsonify(error="找不到這首歌"), 404
        if item["kind"] == "file" and B2.configured:
            try:
                B2.delete(item["object"])
            except (B2Error, requests.RequestException):
                logging.exception("刪除 B2 音檔失敗，已從播放單移除")
        items.remove(item)
        run_on_bot(bot.save_state())
        audit(guild, f"播放單移除：{item['title'][:40]}")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/playlist/move")
    @guarded
    def playlist_move(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        items = playlist_db(guild.id)
        idx = next((n for n, i in enumerate(items) if i["id"] == str(data.get("id"))), None)
        step = 1 if int(data.get("dir", 0)) > 0 else -1
        if idx is None or not 0 <= idx + step < len(items):
            return jsonify(ok=True)
        items[idx], items[idx + step] = items[idx + step], items[idx]
        run_on_bot(bot.save_state())
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/playlist/play")
    @guarded
    def playlist_play(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        item = next((i for i in playlist_db(guild.id) if i["id"] == str(data.get("id"))), None)
        if not item:
            return jsonify(error="找不到這首歌"), 404
        raw = str(data.get("voice_id", ""))
        voice = guild.get_channel(int(raw)) if raw.isdigit() else None
        music = bot.get_cog("Music")
        if not music:
            return jsonify(error="音樂模組尚未載入"), 503
        if not isinstance(voice, discord.VoiceChannel):
            return jsonify(error="請選擇語音頻道"), 400
        try:
            source = item["url"] if item["kind"] == "url" else B2.signed_url(item["object"])
        except (B2Error, requests.RequestException) as e:
            return jsonify(error=f"無法取得音檔：{str(e)[:150]}"), 502
        text = text_channel(guild, data.get("text_id"))

        async def go():
            await music._ensure_connected(guild, voice)
            return await music.start_playback(guild, source, text)

        try:
            run_on_bot(go(), timeout=60)
        except Exception as e:
            logging.exception("播放單播放失敗")
            return jsonify(error=f"播放失敗: {str(e)[:150] or '未知錯誤'}"), 500
        audit(guild, f"播放單播放：{item['title'][:40]}")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/playlist/reorder")
    @guarded
    def playlist_reorder(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        order = [str(x) for x in (data.get("ids") or [])]
        items = playlist_db(guild.id)
        by_id = {i["id"]: i for i in items}
        new = [by_id[x] for x in order if x in by_id]
        seen = {i["id"] for i in new}
        new += [i for i in items if i["id"] not in seen]
        items[:] = new
        run_on_bot(bot.save_state())
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/playlist/start")
    @guarded
    def playlist_start(guild_id):
        from cogs.music import PlaylistRun
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        entries = [dict(i) for i in playlist_db(guild.id)]
        if not entries:
            return jsonify(error="播放單是空的，請先加入歌曲"), 400
        raw = str(data.get("voice_id", ""))
        voice = guild.get_channel(int(raw)) if raw.isdigit() else None
        if not isinstance(voice, discord.VoiceChannel):
            return jsonify(error="請選擇語音頻道"), 400
        music = bot.get_cog("Music")
        if not music:
            return jsonify(error="音樂模組尚未載入"), 503
        mode = "shuffle" if str(data.get("mode", "")) == "shuffle" else "order"
        text = text_channel(guild, data.get("text_id"))

        def resolve(entry):
            return entry["url"] if entry["kind"] == "url" else B2.signed_url(entry["object"])

        run = PlaylistRun(entries, mode, resolve)

        async def go():
            await music._ensure_connected(guild, voice)
            return await music.start_playlist(guild, run, text)

        try:
            run_on_bot(go(), timeout=60)
        except Exception as e:
            logging.exception("播放清單啟動失敗")
            return jsonify(error=f"播放失敗: {str(e)[:150] or '未知錯誤'}"), 500
        audit(guild, f"播放清單開始：{len(entries)} 首（{'隨機' if mode == 'shuffle' else '順序'}）")
        return jsonify(ok=True, count=len(entries), mode=mode)

    @app.get("/api/dev/overview")
    @dev_only
    def dev_overview():
        import psutil
        from cogs.voice import voice_owners
        from cogs.stats import now_taipei, month_key
        stats = bot.get_cog("StatsCog")
        music = bot.get_cog("Music")
        this_month = month_key(now_taipei())
        totals, by_month, per_guild = {}, 0, []
        command_total = command_month = 0
        voice_samples = 0
        for guild_id, months in (stats.data.items() if stats else []):
            guild_cmds_month = 0
            for month, hours in months.items():
                for record in hours.values():
                    counts = record.get("c", {})
                    n = sum(counts.values())
                    command_total += n
                    voice_samples += record.get("vs", 0)
                    for name, c in counts.items():
                        totals[name] = totals.get(name, 0) + c
                    if month == this_month:
                        command_month += n
                        guild_cmds_month += n
            g = bot.get_guild(guild_id)
            if g and guild_cmds_month:
                per_guild.append({"name": g.name, "commands": guild_cmds_month})
        per_guild.sort(key=lambda x: x["commands"], reverse=True)
        top_commands = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:10]

        human_in_voice = bot_voice = 0
        for g in bot.guilds:
            if g.voice_client:
                bot_voice += 1
            for vc in g.voice_channels:
                human_in_voice += sum(1 for m in vc.members if not m.bot)
        proc = psutil.Process()
        started = getattr(bot, "started_at", None)
        return jsonify(
            bot={
                "user": str(bot.user) if bot.user else None,
                "guilds": len(bot.guilds),
                "members": sum((g.member_count or 0) for g in bot.guilds),
                "latency_ms": round(bot.latency * 1000, 1) if bot.latency == bot.latency and bot.latency != float("inf") else None,
                "uptime_s": int(time.time() - started) if started else None,
                "memory_mb": proc.memory_info().rss // (1024 * 1024),
                "threads": proc.num_threads(),
            },
            usage={
                "commands_total": command_total,
                "commands_month": command_month,
                "top_commands": [{"name": n, "count": c} for n, c in top_commands],
                "top_guilds": per_guild[:10],
            },
            voice={
                "humans_now": human_in_voice,
                "bot_connections": bot_voice,
                "rooms_now": len(voice_owners),
                "occupancy_samples_total": voice_samples,
            },
            music={
                "sessions_now": len(music.sessions) if music else 0,
                "playlist_items": sum(len(v) for v in getattr(bot, "playlists_db", {}).values()),
            },
        )

    @app.get("/api/guilds/<guild_id>/guard")
    @guarded
    def guard_get(guild_id):
        from cogs.guard import cfg as guard_cfg, guard_db as guard_store
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        raw = guard_store(bot).get(guild.id, {})
        quarantine = raw.get("_quarantine", {})
        logs = list(getattr(bot, "guard_log", {}).get(guild.id, []))[-50:][::-1]
        return jsonify(
            config=guard_cfg(bot, guild.id),
            log=logs,
            quarantine=[{"member": k, "roles": v} for k, v in quarantine.items()],
        )

    @app.post("/api/guilds/<guild_id>/guard")
    @guarded
    def guard_save(guild_id):
        from cogs.guard import normalize as guard_normalize, guard_db as guard_store
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        new = guard_normalize(data.get("config", data))
        existing = guard_store(bot).get(guild.id, {})
        if "_quarantine" in existing:
            new["_quarantine"] = existing["_quarantine"]
        guard_store(bot)[guild.id] = new
        run_on_bot(bot.save_state())
        audit(guild, "更新防護設定")
        return jsonify(ok=True, config=guard_normalize(new))

    @app.post("/api/guilds/<guild_id>/guard/restore")
    @guarded
    def guard_restore(guild_id):
        from cogs.guard import guard_db as guard_store
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        raw = guard_store(bot).get(guild.id, {})
        quarantine = raw.get("_quarantine", {})
        key = str(data.get("member", ""))
        role_ids = quarantine.get(key)
        if role_ids is None:
            return jsonify(error="找不到此成員的隔離紀錄"), 404
        member = guild.get_member(int(key)) if key.isdigit() else None
        roles = [r for r in (guild.get_role(rid) for rid in role_ids) if r is not None]
        if member and roles:
            async def give_back():
                await member.add_roles(*roles, reason="防護：owner 還原權限")
            try:
                run_on_bot(give_back(), timeout=30)
            except Exception:
                logging.exception("還原隔離權限失敗")
                return jsonify(error="還原失敗，請確認機器人的身分組位置與管理身分組權限"), 500
        quarantine.pop(key, None)
        run_on_bot(bot.save_state())
        audit(guild, "還原防護隔離的權限")
        return jsonify(ok=True)

    @app.get("/manifest.webmanifest")
    def pwa_manifest():
        from flask import Response
        data = {
            "name": "Server.cat 控制台",
            "short_name": "Server.cat",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "orientation": "portrait",
            "background_color": "#0f1115",
            "theme_color": "#0f1115",
            "icons": [
                {"src": "/static/apple-touch-icon.png", "sizes": "180x180", "type": "image/png"},
                {"src": "/static/logo.png", "sizes": "any", "type": "image/png", "purpose": "any maskable"},
            ],
        }
        return Response(json.dumps(data, ensure_ascii=False), mimetype="application/manifest+json")

    @app.get("/sw.js")
    def pwa_service_worker():
        from flask import Response
        body = "self.addEventListener('install', e => self.skipWaiting());\nself.addEventListener('activate', e => self.clients.claim());\nself.addEventListener('fetch', () => {});\n"
        return Response(body, mimetype="application/javascript")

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
        from flask import request as _req
        _lang = (_req.args.get("lang") or _req.cookies.get("sc_lang") or "zh").lower()
        en = _lang.startswith("en")
        def _t(zh, eng):
            return eng if en else zh
        features = [
            {"label": _t("陷阱頻道自動封鎖", "Trap auto-ban"), "detail": (f"#{trap}" if trap else _t("尚未設定陷阱頻道", "Trap channel not set")),
             "state": "ok" if trap and autoban else "idle", "text": _t("運作中", "Active") if trap and autoban else _t("未啟用", "Off")},
            {"label": _t("語音包廂", "Voice rooms"), "detail": (_t(f"觸發頻道：{room}", f"Trigger: {room}") if room else _t("尚未設定觸發頻道", "Trigger channel not set")),
             "state": "ok" if room else "idle", "text": _t("運作中", "Active") if room else _t("未啟用", "Off")},
            {"label": _t("票務系統", "Tickets"), "detail": _t("頻道與分類都已設定", "Panel and categories set") if ticket_set == 3 else _t("需要設定開票頻道、待處理與已處理分類", "Need panel, open and closed categories"),
             "state": "ok" if ticket_set == 3 else ("warn" if ticket_set else "idle"),
             "text": _t("運作中", "Active") if ticket_set == 3 else (_t("需要設定", "Needs setup") if ticket_set else _t("未啟用", "Off"))},
            {"label": _t("歡迎訊息", "Welcome"), "detail": (f"#{welcome_channel}" if welcome_channel else _t("尚未設定歡迎頻道", "Welcome channel not set")),
             "state": "ok" if welcome_channel and welcome.get("enabled", True) else "idle",
             "text": _t("運作中", "Active") if welcome_channel and welcome.get("enabled", True) else _t("未啟用", "Off")},
        ]
        active_gw = sum(1 for g in bot.giveaways_db.get(guild.id, []) if not g["ended"])
        active_poll = sum(1 for p in bot.polls_db.get(guild.id, []) if not p["ended"])
        features += [
            {"label": _t("音樂", "Music"), "detail": (_t(f"播放中：{playing.title}", f"Playing: {playing.title}") if playing else _t("目前沒有播放", "Nothing playing")),
             "state": "ok" if playing else "idle", "text": _t("播放中", "Playing") if playing else _t("沒有播放", "Not playing")},
            {"label": _t("抽獎", "Giveaways"), "detail": _t(f"進行中 {active_gw} 個", f"{active_gw} active"), "state": "ok" if active_gw else "idle", "text": _t("進行中", "Active") if active_gw else _t("沒有進行中", "None active")},
            {"label": _t("投票", "Polls"), "detail": _t(f"進行中 {active_poll} 個", f"{active_poll} active"), "state": "ok" if active_poll else "idle", "text": _t("進行中", "Active") if active_poll else _t("沒有進行中", "None active")},
        ]
        return jsonify(
            missing_perms=missing_guild(guild, CORE_PERMISSIONS),
            name=guild.name,
            lang=config.get("lang", "zh"),
            members=guild.member_count,
            latency=round(latency * 1000) if latency == latency and latency != float("inf") else None,
            uptime=int(time.time() - STARTED_AT),
            memory=psutil.Process().memory_info().rss // (1024 * 1024),
            voice=guild.voice_client.channel.name if guild.voice_client else None,
            playing=playing.title if playing else None,
            features=features,
        )

    @app.post("/api/guilds/<guild_id>/lang")
    @guarded
    def set_guild_lang(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        target = data.get("lang")
        if target not in ("zh", "en"):
            return jsonify(error="未知的語言"), 400
        config = bot.config_db.setdefault(guild.id, {})
        previous = config.get("lang", "zh")
        changed = previous != target
        store = bot.roles_db.get(guild.id, {})
        panels = [p for p in (store.get("panels") or []) if p.get("message_id") and p.get("channel")]
        plan = {
            "from": previous,
            "to": target,
            "changed": changed,
            "ticket_panel": bool(changed and config.get("ticket_panel")),
            "selfrole_panels": len(panels) if changed else 0,
        }
        if not data.get("apply") or not changed:
            return jsonify(plan=plan, applied=False)

        config["lang"] = target
        cog = bot.get_cog("TicketCog")
        panel_channel = guild.get_channel(config["ticket_panel"]) if plan["ticket_panel"] else None
        ticket_result = None
        if isinstance(panel_channel, discord.TextChannel) and cog:
            try:
                run_on_bot(cog.send_panel(panel_channel, force=True), timeout=60)
                ticket_result = True
            except Exception:
                ticket_result = False

        updated = 0
        failed = 0
        for panel in panels:
            try:
                run_on_bot(publish_selfrole(bot, guild, panel, force_new=False), timeout=60)
                updated += 1
            except Exception:
                failed += 1
        run_on_bot(bot.save_state())
        audit(guild, "變更伺服器語言")
        return jsonify(
            plan=plan,
            applied=True,
            ticket_panel=ticket_result,
            selfrole_updated=updated,
            selfrole_failed=failed,
        )

    @app.post("/api/guilds/<guild_id>/warn")
    @guarded
    def web_warn(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        reason = str(data.get("reason", "")).strip()
        if not reason:
            return jsonify(error="請填寫警告理由"), 400
        member = guild.get_member(int(data.get("member", 0))) if str(data.get("member", "")).isdigit() else None
        if not member or member.bot:
            return jsonify(error="找不到此成員"), 404
        cog = bot.get_cog("WarnCog")
        if not cog:
            return jsonify(error="警告模組未載入"), 503
        result = run_on_bot(cog.warn_member(guild, member, reason, bool(data.get("announce")), "web"), timeout=30)
        audit(guild, "網頁警告成員")
        return jsonify(result)

    @app.post("/api/guilds/<guild_id>/warn_action")
    @guarded
    def web_warn_action(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        kind = str(data.get("kind", ""))
        reason = str(data.get("reason", "")).strip()
        if kind not in ("ban", "kick", "timeout", "verbal"):
            return jsonify(error="未知的處置方式"), 400
        if not reason:
            return jsonify(error="請填寫處置理由"), 400
        try:
            minutes = int(data.get("minutes") or 0)
        except (TypeError, ValueError):
            minutes = 0
        if kind == "timeout" and not 1 <= minutes <= 40320:
            return jsonify(error="禁言分鐘數需介於 1 到 40320 之間"), 400
        raw = str(data.get("member", ""))
        if not raw.isdigit():
            return jsonify(error="找不到此成員"), 404
        cog = bot.get_cog("WarnCog")
        if not cog:
            return jsonify(error="警告模組未載入"), 503
        announce = bool(data.get("announce", True))
        ok, status = run_on_bot(cog.take_action(guild, int(raw), kind, reason, minutes, "web", announce), timeout=30)
        if not ok:
            if isinstance(status, tuple) and status[0] == "missing":
                return jsonify(error="機器人缺少權限：" + "、".join(status[1])), 400
            return jsonify(error={
                "not_found": "找不到此成員（可能已離開伺服器）",
                "forbidden": "機器人權限不足或身分組位置不夠高",
            }.get(status, "執行失敗")), 400
        audit(guild, f"網頁處置成員：{kind}")
        from cogs.warn import punish_channel
        return jsonify(ok=True, announced=bool(announce and punish_channel(bot, guild)))

    @app.post("/api/guilds/<guild_id>/warns/revoke")
    @guarded
    def revoke_warn(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        reason = str(data.get("reason", "")).strip()
        if not reason:
            return jsonify(error="撤銷警告需要填寫理由"), 400
        cog = bot.get_cog("WarnCog")
        if not cog:
            return jsonify(error="警告模組未載入"), 503
        ok, status = run_on_bot(cog.revoke(guild, str(data.get("member", "")), str(data.get("id", "")), reason), timeout=30)
        if not ok:
            return jsonify(error="找不到這則警告或已撤銷" if status != "already" else "此警告已撤銷"), 400
        audit(guild, "撤銷成員警告")
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/stats")
    @guarded
    def guild_stats(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        cog = bot.get_cog("StatsCog")
        if not cog:
            return jsonify(error="統計模組未載入"), 503
        try:
            days = int(request.args.get("days", 7))
        except ValueError:
            days = 7
        return jsonify(cog.query(guild.id, days))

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
        welcome = get_welcome(bot, guild.id)
        for key in ("member_role", "bot_role"):
            welcome[key] = str(welcome[key]) if welcome.get(key) else None
        channel = bot.config_db.get(guild.id, {}).get("welcome")
        saved = bot.roles_db.get(guild.id, {})
        selfrole = {
            "channel": str(saved["channel"]) if saved.get("channel") else None,
            "type": saved.get("type", "button"),
            "title": saved.get("title", "身分組領取"),
            "content": saved.get("content", tmsg(guild_en(bot, guild.id), "selfrole_default_form")),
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
        raw_colors = data.get("colors")
        colors = []
        if isinstance(raw_colors, list):
            for c in raw_colors[:16]:
                s = str(c)
                if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
                    colors.append(s)
        if not colors:
            colors = list(DEFAULT_WELCOME.get("colors") or ["#5865F2", "#57F287", "#FEE75C", "#EB459E", "#ED4245", "#F26522", "#1ABC9C", "#9B59B6"])
        prev = bot.welcome_db.get(guild.id, {})
        bot.welcome_db[guild.id] = {
            "color": color,
            "cycle_colors": bool(data.get("cycle_colors")),
            "colors": colors,
            "color_index": int(prev.get("color_index") or 0),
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
        audit(guild, "儲存歡迎設定")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/welcome_test")
    @guarded
    def welcome_test(guild_id):
        guild = bot.get_guild(int(guild_id)) if guild_id.isdigit() else None
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        from cogs.welcome import get_welcome, pick_welcome_color, build_welcome_embed
        data = get_welcome(bot, guild.id)
        channel_id = bot.config_db.get(guild.id, {}).get("welcome")
        channel = guild.get_channel(channel_id) if channel_id else None
        if not isinstance(channel, discord.TextChannel):
            return jsonify(error="請先設定歡迎訊息頻道"), 400
        member = guild.me

        async def go():
            color = pick_welcome_color(bot, guild.id, data)
            await channel.send(
                content="（測試發送）",
                embed=build_welcome_embed(member, data, color),
                allowed_mentions=discord.AllowedMentions.none(),
            )

        try:
            run_on_bot(go())
        except Exception as e:
            return jsonify(error=str(e)[:200]), 500
        audit(guild, "測試發送歡迎訊息")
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

        store = bot.roles_db.setdefault(guild.id, {})
        # 相容舊結構：單一 config → panels 列表
        panels = store.get("panels")
        if panels is None:
            panels = []
            if store.get("message_id"):
                panels.append({k: store[k] for k in ("channel", "type", "title", "content", "roles", "message_id", "panel_id") if k in store})
            store["panels"] = panels

        from cogs.welcome import MAX_SELFROLE_PANELS
        if len(panels) >= MAX_SELFROLE_PANELS:
            return jsonify(error=f"此伺服器已有 {MAX_SELFROLE_PANELS} 則領取訊息，請先刪除一則再發送"), 400

        config = {
            "channel": channel.id,
            "type": "select" if data.get("type") == "select" else "button",
            "title": str(data.get("title", ""))[:256],
            "content": str(data.get("content", ""))[:4000],
            "roles": roles,
        }
        try:
            run_on_bot(publish_selfrole(bot, guild, config, force_new=True))
        except Exception as e:
            return jsonify(error=f"發送失敗: {e}"), 500
        panels.append(config)
        # 同步舊欄位（最後一則），方便其他地方讀取
        store.update({k: config.get(k) for k in ("channel", "type", "title", "content", "roles", "message_id", "panel_id")})
        store["panels"] = panels
        bot.roles_db[guild.id] = store
        run_on_bot(bot.save_state())
        audit(guild, "發送身分組領取訊息")
        return jsonify(ok=True, panels=len(panels))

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
        now_ts = discord.utils.utcnow().timestamp()
        for m in guild.members:
            timed = None
            if m.timed_out_until:
                timed = int(m.timed_out_until.timestamp())
            if kind == "wl" and m.id not in wl:
                continue
            if kind == "op" and m.id not in op:
                continue
            if kind == "timeout" and (not timed or timed <= now_ts):
                continue
            if q and q not in m.name.lower() and q not in m.display_name.lower() and q != str(m.id):
                continue
            out.append({
                "id": str(m.id), "name": m.name, "display": m.display_name, "avatar": m.display_avatar.url, "bot": m.bot,
                "warns": [dict(w) for w in bot.warn_db.get(guild.id, {}).get(str(m.id), [])],
                "wl": m.id in wl, "op": m.id in op,
                "roles": [r.name for r in reversed(m.roles) if not r.is_default()][:6],
                "timeout_until": timed,
            })
            if len(out) >= 40:
                break
        return jsonify(members=out)

    @app.get("/api/guilds/<guild_id>/bans")
    @guarded
    def bans_list(guild_id):
        guild = bot.get_guild(int(guild_id))
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        q = request.args.get("q", "").strip().lower()

        async def go():
            rows = []
            async for entry in guild.bans(limit=100):
                u = entry.user
                if q and q not in (u.name or "").lower() and q != str(u.id) and q not in (getattr(u, "global_name", None) or "").lower():
                    continue
                rows.append({
                    "id": str(u.id),
                    "name": u.name,
                    "display": getattr(u, "global_name", None) or u.name,
                    "avatar": u.display_avatar.url,
                    "reason": entry.reason or "",
                })
            return rows

        try:
            rows = run_on_bot(go(), timeout=30)
        except Exception as e:
            return jsonify(error=f"讀取封鎖名單失敗: {e}"), 500
        return jsonify(bans=rows)

    @app.post("/api/guilds/<guild_id>/unban")
    @guarded
    def unban(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        raw = str(data.get("user_id") or "")
        if not guild or not raw.isdigit():
            return jsonify(error="參數錯誤"), 400

        async def go():
            user = discord.Object(id=int(raw))
            await guild.unban(user, reason=f"由後台 {session.get('name','?')} 解除封鎖")

        try:
            run_on_bot(go())
        except Exception as e:
            return jsonify(error=f"解除封鎖失敗: {e}"), 500
        audit(guild, f"解除封鎖 {raw}")
        return jsonify(ok=True)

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
        reason = (str(data.get("reason", "")).strip() or tmsg(guild_en(bot, guild.id), "punish_default_reason"))[:200]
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
        if not row or action not in ("close", "reopen", "delete", "add", "remove"):
            return jsonify(error="找不到這張工單或動作無效"), 404
        channel = guild.get_channel(int(row["id"]))
        if not channel:
            return jsonify(error="頻道不存在"), 404
        config = bot.config_db.get(guild.id, {})
        try:
            if action == "delete":
                run_on_bot(channel.delete())
            elif action in ("add", "remove"):
                mid = data.get("member_id")
                member = guild.get_member(int(mid)) if mid else None
                if not member:
                    return jsonify(error="找不到成員"), 404
                async def go():
                    if action == "add":
                        await channel.set_permissions(member, read_messages=True, send_messages=True)
                    else:
                        await channel.set_permissions(member, overwrite=None)
                run_on_bot(go())
                audit(guild, f"{'加入' if action == 'add' else '移出'} {member} 工單 #{row['name']}")
                return jsonify(ok=True)
            else:
                category = guild.get_channel(config.get("ticket_resolved" if action == "close" else "ticket_pending"))
                if not isinstance(category, discord.CategoryChannel):
                    return jsonify(error="尚未設定工單分類"), 400
                async def go_close():
                    await channel.edit(category=category)
                    if action == "close":
                        from cogs.ticket import TicketPostCloseView
                        embed = discord.Embed(title="**📨 工單管理選項**", description="**請選擇後續處理方式：**", color=discord.Color.orange())
                        await channel.send(embed=embed, view=TicketPostCloseView())
                run_on_bot(go_close())
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        audit(guild, f"{ {'close': '關閉', 'reopen': '復原', 'delete': '刪除'}[action] }工單 #{row['name']}")
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/audit")
    @guarded
    def audit_log(guild_id):
        return jsonify(entries=list(AUDIT.get(int(guild_id), [])))

    def text_channel(guild, raw):
        channel = guild.get_channel(int(raw)) if str(raw).isdigit() else None
        # 文字頻道或語音頻道（語音內文字聊天）都可發送訊息
        if isinstance(channel, (discord.TextChannel, discord.VoiceChannel)):
            return channel
        return None

    def item_url(guild, item):
        return f"https://discord.com/channels/{guild.id}/{item['channel']}/{item['id']}"

    def to_int(value, low, high, default):
        try:
            return max(low, min(int(value), high))
        except (TypeError, ValueError):
            return default

    @app.get("/api/guilds/<guild_id>/polls")
    @guarded
    def polls(guild_id):
        guild = bot.get_guild(int(guild_id))
        return jsonify(polls=[
            {"id": str(p["id"]), "question": p["question"], "options": p["options"], "counts": poll_counts(p), "voters": len(p["votes"]),
             "multiple": p["multiple"], "ends_at": p["ends_at"], "ended": p["ended"], "url": item_url(guild, p)}
            for p in reversed(bot.polls_db.get(guild.id, []))])

    @app.post("/api/guilds/<guild_id>/poll_create")
    @guarded
    def poll_create(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        cog = bot.get_cog("Engage")
        channel = text_channel(guild, data.get("channel_id"))
        question = str(data.get("question", "")).strip()
        options = [str(o).strip() for o in data.get("options", []) if str(o).strip()]
        if not cog or not channel or not question or not 2 <= len(options) <= 10:
            return jsonify(error="請選擇頻道，輸入題目與 2 到 10 個選項"), 400
        try:
            run_on_bot(cog.create_poll(guild, channel, question, options, to_int(data.get("minutes"), 0, 43200, 60), bool(data.get("multiple"))))
        except Exception as e:
            return jsonify(error=f"建立失敗: {e}"), 500
        audit(guild, f"建立投票：{question}")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/poll_action")
    @guarded
    def poll_action(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        cog = bot.get_cog("Engage")
        p = next((x for x in bot.polls_db.get(guild.id, []) if str(x["id"]) == str(data.get("id"))), None)
        action = data.get("action")
        if not cog or not p or action not in ("end", "delete"):
            return jsonify(error="找不到這個投票"), 404

        async def go():
            if action == "end":
                await cog.end_poll(guild, p)
            else:
                message = await cog.fetch_message(guild, p)
                if message:
                    await message.delete()
                bot.polls_db[guild.id].remove(p)
                await bot.save_state()

        try:
            run_on_bot(go())
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        audit(guild, f"{'結束' if action == 'end' else '刪除'}投票：{p['question']}")
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/giveaways")
    @guarded
    def giveaways(guild_id):
        guild = bot.get_guild(int(guild_id))
        out = []
        for g in reversed(bot.giveaways_db.get(guild.id, [])):
            names = [m.display_name for m in (guild.get_member(u) for u in g["winner_ids"]) if m]
            out.append({"id": str(g["id"]), "prize": g["prize"], "winners": g["winners"], "entries": len(g["entries"]), "ends_at": g["ends_at"],
                        "ended": g["ended"], "winner_names": names, "url": item_url(guild, g)})
        return jsonify(giveaways=out)

    @app.post("/api/guilds/<guild_id>/giveaway_create")
    @guarded
    def giveaway_create(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        cog = bot.get_cog("Engage")
        channel = text_channel(guild, data.get("channel_id"))
        prize = str(data.get("prize", "")).strip()
        if not cog or not channel or not prize:
            return jsonify(error="請選擇頻道並輸入獎品"), 400
        role = guild.get_role(int(data["role_id"])) if str(data.get("role_id", "")).isdigit() else None
        try:
            run_on_bot(cog.create_giveaway(guild, channel, prize, to_int(data.get("winners"), 1, 20, 1), to_int(data.get("minutes"), 1, 43200, 60), session["uid"], role.id if role else 0))
        except Exception as e:
            return jsonify(error=f"建立失敗: {e}"), 500
        audit(guild, f"建立抽獎：{prize}")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/giveaway_action")
    @guarded
    def giveaway_action(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        cog = bot.get_cog("Engage")
        g = next((x for x in bot.giveaways_db.get(guild.id, []) if str(x["id"]) == str(data.get("id"))), None)
        action = data.get("action")
        if not cog or not g or action not in ("end", "reroll", "delete"):
            return jsonify(error="找不到這個抽獎"), 404
        if (action == "end" and g["ended"]) or (action == "reroll" and not g["ended"]):
            return jsonify(error="目前的狀態不能執行這個動作"), 400

        async def go():
            if action == "delete":
                message = await cog.fetch_message(guild, g)
                if message:
                    await message.delete()
                bot.giveaways_db[guild.id].remove(g)
                await bot.save_state()
            else:
                await cog.end_giveaway(guild, g, reroll=action == "reroll")

        try:
            run_on_bot(go())
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        audit(guild, f"{ {'end': '結束', 'reroll': '重抽', 'delete': '刪除'}[action] }抽獎：{g['prize']}")
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/music")
    @guarded
    def music_state(guild_id):
        guild = bot.get_guild(int(guild_id))
        music = bot.get_cog("Music")
        vc = guild.voice_client
        view = music.sessions.get(guild.id) if music else None
        playing = None
        if view and vc:
            playing = {
                "title": view.title, "uploader": view.uploader, "url": view.url,
                "duration": int(view.duration or 0), "elapsed": view._elapsed(),
                "paused": vc.is_paused(), "volume": int(round(view.current_volume * 100)), "loop": view.is_looping,
            }
        voices = [
            {"id": str(c.id), "name": c.name, "members": len(c.members)}
            for c in guild.voice_channels if c.permissions_for(guild.me).connect
        ]
        texts = [
            {"id": str(c.id), "name": f"# {c.name}"}
            for c in guild.text_channels if c.permissions_for(guild.me).send_messages
        ]
        # 語音頻道也可發播放面板（語音內文字聊天）
        for c in guild.voice_channels:
            if c.permissions_for(guild.me).send_messages or c.permissions_for(guild.me).connect:
                texts.append({"id": str(c.id), "name": f"🔊 {c.name}"})
        return jsonify(voice=vc.channel.name if vc else None, voice_id=str(vc.channel.id) if vc else None, playing=playing, voices=voices, texts=texts, available=music is not None)

    @app.post("/api/guilds/<guild_id>/music_play")
    @guarded
    def music_play(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        music = bot.get_cog("Music")
        raw = str(data.get("voice_id", ""))
        voice = guild.get_channel(int(raw)) if raw.isdigit() else None
        url = str(data.get("url", "")).strip()
        if not music:
            return jsonify(error="音樂模組尚未載入"), 503
        if not isinstance(voice, discord.VoiceChannel):
            return jsonify(error="請選擇語音頻道"), 400
        if not re.fullmatch(r"https?://\S{4,490}", url):
            return jsonify(error="請貼上 http 或 https 開頭的有效網址"), 400
        text = text_channel(guild, data.get("text_id"))

        async def go():
            await music._ensure_connected(guild, voice)
            return await music.start_playback(guild, url, text)

        try:
            view = run_on_bot(go(), timeout=60)
        except Exception as e:
            logging.exception("網頁播放音樂失敗")
            return jsonify(error=f"播放失敗: {str(e)[:150] or '未知錯誤'}"), 500
        audit(guild, f"播放音樂：{view.title}")
        return jsonify(ok=True, title=view.title)

    @app.post("/api/guilds/<guild_id>/music_control")
    @guarded
    def music_control(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        music = bot.get_cog("Music")
        action = data.get("action")
        if not music or action not in ("pause", "resume", "volume", "loop", "stop"):
            return jsonify(error="參數錯誤"), 400
        try:
            run_on_bot(music.control(guild, action, data.get("value")))
        except ValueError as e:
            return jsonify(error=str(e)), 400
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        if action == "stop":
            audit(guild, "停止音樂播放")
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/backup")
    @guarded
    def backup_create(guild_id):
        guild = bot.get_guild(int(guild_id))
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        from cogs.admin import build_snapshot, build_snapshot_async
        from flask import Response
        include_messages = request.args.get("messages", "1") != "0"
        try:
            data = run_on_bot(
                build_snapshot_async(guild, include_messages=include_messages, include_bans=True),
                timeout=90,
            )
        except Exception as e:
            logging.exception("backup async failed, fallback sync")
            try:
                data = build_snapshot(guild)
            except Exception as e2:
                return jsonify(error=f"備份失敗: {e2}"), 500
        try:
            raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except Exception as e:
            return jsonify(error=f"序列化失敗: {e}"), 500
        if len(raw) > 3 * 1024 * 1024:
            for cat in data.get("categories") or []:
                for ch in cat.get("channels") or []:
                    ch["messages"] = []
            for ch in data.get("uncategorized") or []:
                ch["messages"] = []
            data["messages_omitted"] = True
            raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        audit(guild, "下載伺服器備份")
        filename = f"SNAPSHOT_{guild.id}.json"
        return Response(
            raw,
            mimetype="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Backup-Filename": filename,
                "X-Backup-Bytes": str(len(raw)),
            },
        )

    @app.post("/api/guilds/<guild_id>/backup_inspect")
    @guarded
    def backup_inspect(guild_id):
        data = (request.get_json(silent=True) or {}).get("data")
        try:
            summary = validate_snapshot(data)
        except ValueError as e:
            return jsonify(error=str(e)), 400
        return jsonify(ok=True, summary=summary)

    @app.post("/api/guilds/<guild_id>/backup_restore")
    @guarded
    def backup_restore(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = (request.get_json(silent=True) or {}).get("data")
        job = RESTORE_JOBS.get(guild.id)
        if job and job["running"]:
            return jsonify(error="已有還原正在進行中"), 409
        try:
            summary = validate_snapshot(data)
        except ValueError as e:
            return jsonify(error=str(e)), 400
        job = {"running": True, "roles": 0, "channels": 0, "failed": 0, "done": 0, "total": 0, "error": None, "server": summary["server"]}
        RESTORE_JOBS[guild.id] = job

        async def go():
            try:
                await apply_snapshot(guild, data, job)
            except Exception as e:
                logging.exception("網頁還原備份失敗")
                job["error"] = str(e)[:150] or "未知錯誤"
            finally:
                job["running"] = False

        asyncio.run_coroutine_threadsafe(go(), bot.loop)
        audit(guild, f"開始還原備份（來源：{summary['server'] or '未知'}）")
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/backup_status")
    @guarded
    def backup_status(guild_id):
        return jsonify(job=RESTORE_JOBS.get(int(guild_id)))

    @app.post("/api/guilds/<guild_id>/purge")
    @guarded
    def purge(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        channel = text_channel(guild, data.get("channel_id"))
        if not channel:
            return jsonify(error="請選擇文字頻道"), 400
        value = to_int(data.get("value"), 1, 500, 10)
        minutes = to_int(data.get("minutes"), 0, 20160, 0)
        keyword = str(data.get("keyword", "")).strip().lower()

        async def go():
            after = discord.utils.utcnow() - datetime.timedelta(days=14, minutes=-5)
            if minutes:
                after = max(after, discord.utils.utcnow() - datetime.timedelta(minutes=minutes))
            targets = []
            async for m in channel.history(limit=1000, after=after, oldest_first=False):
                if m.pinned or (keyword and keyword not in m.content.lower()):
                    continue
                targets.append(m)
                if len(targets) >= value:
                    break
            for i in range(0, len(targets), 100):
                chunk = targets[i:i + 100]
                await (chunk[0].delete() if len(chunk) == 1 else channel.delete_messages(chunk))
            return len(targets)

        try:
            count = run_on_bot(go(), timeout=60)
        except Exception as e:
            return jsonify(error=f"清理失敗: {e}"), 500
        audit(guild, f"在 #{channel.name} 清理 {count} 則訊息")
        return jsonify(ok=True, count=count)

    @app.post("/api/guilds/<guild_id>/lock")
    @guarded
    def lock(guild_id):
        guild = bot.get_guild(int(guild_id))
        status = (request.get_json(silent=True) or {}).get("status")
        if status not in ("lock", "unlock"):
            return jsonify(error="參數錯誤"), 400
        value = False if status == "lock" else None

        async def go():
            for ch in guild.text_channels:
                try:
                    await set_flags(ch, guild.default_role, send_messages=value)
                except discord.HTTPException:
                    pass
            for ch in guild.voice_channels:
                try:
                    await set_flags(ch, guild.default_role, speak=value)
                except discord.HTTPException:
                    pass

        try:
            run_on_bot(go(), timeout=120)
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        audit(guild, "全服發言鎖定" if status == "lock" else "解除全服發言鎖定")
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/channel_list")
    @guarded
    def channel_list(guild_id):
        guild = bot.get_guild(int(guild_id))
        everyone = guild.default_role
        cats = [{"id": str(c.id), "name": c.name} for c in guild.categories]
        items = []
        for ch in guild.channels:
            if isinstance(ch, discord.TextChannel):
                items.append({
                    "id": str(ch.id), "name": ch.name, "type": "text",
                    "category_id": str(ch.category_id or ""), "position": ch.position, "topic": ch.topic or "", "synced": ch.permissions_synced,
                    "slowmode": ch.slowmode_delay, "nsfw": ch.nsfw,
                    "locked": ch.overwrites_for(everyone).send_messages is False,
                })
            elif isinstance(ch, discord.VoiceChannel):
                items.append({
                    "id": str(ch.id), "name": ch.name, "type": "voice",
                    "category_id": str(ch.category_id or ""), "position": ch.position, "synced": ch.permissions_synced, "user_limit": ch.user_limit,
                    "bitrate": ch.bitrate // 1000,
                })
        return jsonify(categories=cats, channels=items)

    @app.post("/api/guilds/<guild_id>/channel_edit")
    @guarded
    def channel_edit(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        raw = str(body.get("channel_id", ""))
        ch = guild.get_channel(int(raw)) if raw.isdigit() else None
        if not isinstance(ch, (discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel)):
            return jsonify(error="找不到頻道"), 404
        name = str(body.get("name", "")).strip()[:100]
        if not name:
            return jsonify(error="名稱不能空白"), 400
        kwargs = {"name": name}
        if isinstance(ch, discord.TextChannel):
            kwargs["topic"] = str(body.get("topic", ""))[:1024]
            kwargs["slowmode_delay"] = to_int(body.get("slowmode"), 0, 21600, 0)
            kwargs["nsfw"] = bool(body.get("nsfw"))
        elif isinstance(ch, discord.VoiceChannel):
            kwargs["user_limit"] = to_int(body.get("user_limit"), 0, 99, 0)
            kwargs["bitrate"] = to_int(body.get("bitrate"), 8, 96, 64) * 1000

        async def go():
            await ch.edit(**kwargs)
            if isinstance(ch, discord.TextChannel) and "locked" in body:
                await set_flags(ch, guild.default_role, send_messages=False if body.get("locked") else None)

        try:
            run_on_bot(go(), timeout=30)
        except discord.HTTPException as e:
            return jsonify(error=f"Discord 拒絕：{getattr(e, 'text', '') or e}"), 400
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/channel_create")
    @guarded
    def channel_create(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        kind = body.get("kind")
        name = str(body.get("name", "")).strip()[:100]
        if kind not in ("text", "voice", "category") or not name:
            return jsonify(error="參數錯誤"), 400
        raw = str(body.get("category_id") or "")
        cat = guild.get_channel(int(raw)) if raw.isdigit() else None
        if not isinstance(cat, discord.CategoryChannel):
            cat = None

        async def go():
            if kind == "text":
                return await guild.create_text_channel(name, category=cat)
            if kind == "category":
                return await guild.create_category(name)
            return await guild.create_voice_channel(name, category=cat)

        try:
            run_on_bot(go(), timeout=30)
        except discord.HTTPException as e:
            return jsonify(error=f"Discord 拒絕：{getattr(e, 'text', '') or e}"), 400
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/channel_delete")
    @guarded
    def channel_delete(guild_id):
        guild = bot.get_guild(int(guild_id))
        raw = str((request.get_json(silent=True) or {}).get("channel_id", ""))
        ch = guild.get_channel(int(raw)) if raw.isdigit() else None
        if not isinstance(ch, (discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel)):
            return jsonify(error="找不到頻道"), 404
        try:
            run_on_bot(ch.delete(reason="網頁後台刪除頻道"), timeout=30)
        except discord.HTTPException as e:
            return jsonify(error=f"Discord 拒絕：{getattr(e, 'text', '') or e}"), 400
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        return jsonify(ok=True)

    PERM_KEYS = {
        "text": ["view_channel", "send_messages", "send_messages_in_threads", "create_public_threads", "embed_links", "attach_files", "add_reactions", "use_external_emojis", "mention_everyone", "manage_messages", "manage_threads", "read_message_history", "use_application_commands", "create_polls", "manage_channels", "manage_permissions", "manage_webhooks"],
        "voice": ["view_channel", "connect", "speak", "stream", "use_voice_activation", "use_soundboard", "use_external_sounds", "priority_speaker", "mute_members", "deafen_members", "move_members", "create_instant_invite", "manage_channels", "manage_permissions", "manage_webhooks"],
    }

    def perm_scope(ch):
        if isinstance(ch, discord.TextChannel):
            return "text"
        if isinstance(ch, discord.VoiceChannel):
            return "voice"
        return "category"

    def perm_keys(scope):
        if scope == "category":
            names = PERM_KEYS["text"] + [k for k in PERM_KEYS["voice"] if k not in PERM_KEYS["text"]]
        else:
            names = PERM_KEYS[scope]
        probe = discord.PermissionOverwrite()
        return [k for k in names if hasattr(probe, k)]

    def find_perm_channel(guild, raw):
        raw = str(raw or "")
        ch = guild.get_channel(int(raw)) if raw.isdigit() else None
        if isinstance(ch, (discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel)):
            return ch
        return None

    def find_perm_target(guild, raw, kind):
        raw = str(raw or "")
        if not raw.isdigit():
            return None
        if kind == "role":
            return guild.get_role(int(raw))
        if kind == "member":
            return guild.get_member(int(raw))
        return None

    def perm_run(coro):
        try:
            run_on_bot(coro, timeout=30)
        except discord.HTTPException as e:
            return jsonify(error=f"Discord 拒絕：{getattr(e, 'text', '') or e}"), 400
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        return jsonify(ok=True)

    @app.get("/api/guilds/<guild_id>/channel_perms")
    @guarded
    def channel_perms(guild_id):
        guild = bot.get_guild(int(guild_id))
        ch = find_perm_channel(guild, request.args.get("channel_id"))
        if ch is None:
            return jsonify(error="找不到頻道"), 404
        scope = perm_scope(ch)
        keys = perm_keys(scope)
        overwrites = []
        for target, ow in ch.overwrites.items():
            states = {k: getattr(ow, k) for k in keys if getattr(ow, k) is not None}
            if isinstance(target, discord.Role):
                overwrites.append({"id": str(target.id), "type": "role", "name": target.name, "states": states})
            elif isinstance(target, discord.Member):
                overwrites.append({"id": str(target.id), "type": "member", "name": target.display_name, "states": states})
        roles = [{"id": str(r.id), "name": r.name} for r in guild.roles if not r.is_default()]
        return jsonify(scope=scope, keys=keys, synced=bool(ch.permissions_synced) if scope != "category" else False,
                       has_category=bool(getattr(ch, "category", None)), overwrites=overwrites, roles=roles)

    @app.post("/api/guilds/<guild_id>/channel_perm_set")
    @guarded
    def channel_perm_set(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        ch = find_perm_channel(guild, body.get("channel_id"))
        if ch is None:
            return jsonify(error="找不到頻道"), 404
        target = find_perm_target(guild, body.get("target_id"), body.get("target_type"))
        if target is None:
            return jsonify(error="找不到身分組或成員（成員需在伺服器中）"), 404
        keys = set(perm_keys(perm_scope(ch)))
        states = body.get("states") or {}
        if not isinstance(states, dict) or any(k not in keys for k in states):
            return jsonify(error="權限名稱錯誤"), 400
        clean = {k: (None if v is None else bool(v)) for k, v in states.items()}
        return perm_run(set_flags(ch, target, **clean))

    @app.post("/api/guilds/<guild_id>/channel_perm_delete")
    @guarded
    def channel_perm_delete(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        ch = find_perm_channel(guild, body.get("channel_id"))
        if ch is None:
            return jsonify(error="找不到頻道"), 404
        target = find_perm_target(guild, body.get("target_id"), body.get("target_type"))
        if target is None:
            return jsonify(error="找不到身分組或成員"), 404
        return perm_run(ch.set_permissions(target, overwrite=None))

    @app.post("/api/guilds/<guild_id>/channel_sync")
    @guarded
    def channel_sync(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        ch = find_perm_channel(guild, body.get("channel_id"))
        if ch is None or isinstance(ch, discord.CategoryChannel):
            return jsonify(error="找不到頻道"), 404
        if ch.category is None:
            return jsonify(error="此頻道不在分類中，無法同步"), 400
        return perm_run(ch.edit(sync_permissions=bool(body.get("sync"))))

    ROLE_PERM_KEYS = ["administrator", "manage_guild", "manage_roles", "manage_channels", "kick_members", "ban_members", "moderate_members", "manage_messages", "manage_nicknames", "mention_everyone", "manage_webhooks", "view_audit_log", "manage_events"]

    def role_view(r):
        return {"id": str(r.id), "name": r.name, "color": f"#{r.colour.value:06x}", "hoist": r.hoist,
                "mentionable": r.mentionable, "managed": r.managed, "position": r.position,
                "members": len(r.members), "perms": {k: getattr(r.permissions, k) for k in ROLE_PERM_KEYS},
                "member_list": [{"id": str(m.id), "name": m.display_name, "avatar": m.display_avatar.url} for m in r.members[:100]]}

    def find_role(guild, raw):
        raw = str(raw or "")
        r = guild.get_role(int(raw)) if raw.isdigit() else None
        return r if r is not None and not r.is_default() else None

    def parse_color(raw):
        raw = str(raw or "").strip().lstrip("#")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", raw):
            return None
        return discord.Colour(int(raw, 16))

    def perms_from(base, flags):
        perms = discord.Permissions(base.value if base is not None else 0)
        for k in ROLE_PERM_KEYS:
            if k in flags:
                setattr(perms, k, bool(flags[k]))
        return perms

    @app.get("/api/guilds/<guild_id>/role_list")
    @guarded
    def role_list(guild_id):
        guild = bot.get_guild(int(guild_id))
        roles = [role_view(r) for r in sorted(guild.roles, key=lambda x: x.position, reverse=True) if not r.is_default()]
        return jsonify(roles=roles, keys=ROLE_PERM_KEYS)

    @app.post("/api/guilds/<guild_id>/role_create")
    @guarded
    def role_create(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        name = str(body.get("name", "")).strip()[:100]
        colour = parse_color(body.get("color")) or discord.Colour.default()
        if not name:
            return jsonify(error="名稱不能空白"), 400
        perms = perms_from(None, body.get("perms") or {})
        return perm_run(guild.create_role(name=name, colour=colour, hoist=bool(body.get("hoist")),
                                          mentionable=bool(body.get("mentionable")), permissions=perms))

    @app.post("/api/guilds/<guild_id>/role_edit")
    @guarded
    def role_edit(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        role = find_role(guild, body.get("role_id"))
        if role is None:
            return jsonify(error="找不到身分組"), 404
        if role.managed:
            return jsonify(error="這是機器人或整合管理的身分組，無法編輯"), 400
        kwargs = {}
        name = str(body.get("name", "")).strip()[:100]
        if not name:
            return jsonify(error="名稱不能空白"), 400
        kwargs["name"] = name
        colour = parse_color(body.get("color"))
        if colour is not None:
            kwargs["colour"] = colour
        kwargs["hoist"] = bool(body.get("hoist"))
        kwargs["mentionable"] = bool(body.get("mentionable"))
        if isinstance(body.get("perms"), dict):
            kwargs["permissions"] = perms_from(role.permissions, body["perms"])
        return perm_run(role.edit(**kwargs))

    @app.post("/api/guilds/<guild_id>/role_member_set")
    @guarded
    def role_member_set(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        role = find_role(guild, body.get("role_id"))
        if role is None:
            return jsonify(error="找不到身分組"), 404
        if role.managed:
            return jsonify(error="這是機器人或整合管理的身分組，無法指派"), 400
        raw = str(body.get("member_id") or "")
        member = guild.get_member(int(raw)) if raw.isdigit() else None
        if member is None:
            return jsonify(error="找不到成員（需在伺服器中）"), 404
        if body.get("add"):
            return perm_run(member.add_roles(role, reason="網頁後台指派身分組"))
        return perm_run(member.remove_roles(role, reason="網頁後台移除身分組"))

    @app.post("/api/guilds/<guild_id>/role_delete")
    @guarded
    def role_delete(guild_id):
        guild = bot.get_guild(int(guild_id))
        role = find_role(guild, (request.get_json(silent=True) or {}).get("role_id"))
        if role is None:
            return jsonify(error="找不到身分組"), 404
        if role.managed:
            return jsonify(error="這是機器人或整合管理的身分組，無法刪除"), 400
        return perm_run(role.delete(reason="網頁後台刪除身分組"))

    @app.post("/api/guilds/<guild_id>/channel_move")
    @guarded
    def channel_move(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        ch = find_perm_channel(guild, body.get("channel_id"))
        if ch is None or isinstance(ch, discord.CategoryChannel):
            return jsonify(error="找不到頻道"), 404
        kwargs = {}
        if "category_id" in body:
            raw = str(body.get("category_id") or "")
            cat = guild.get_channel(int(raw)) if raw.isdigit() else None
            kwargs["category"] = cat if isinstance(cat, discord.CategoryChannel) else None
        pos = body.get("position")
        if pos is not None:
            kwargs["position"] = to_int(pos, 0, 500, 0)
        if not kwargs:
            return jsonify(error="沒有要變更的內容"), 400
        return perm_run(ch.edit(**kwargs))

    @app.post("/api/guilds/<guild_id>/channel_clone")
    @guarded
    def channel_clone(guild_id):
        guild = bot.get_guild(int(guild_id))
        ch = find_perm_channel(guild, (request.get_json(silent=True) or {}).get("channel_id"))
        if ch is None or isinstance(ch, discord.CategoryChannel):
            return jsonify(error="找不到頻道"), 404
        return perm_run(ch.clone(reason="網頁後台複製頻道"))

    @app.get("/api/guilds/<guild_id>/guild_info")
    @guarded
    def guild_info(guild_id):
        guild = bot.get_guild(int(guild_id))
        return jsonify(
            name=guild.name,
            verification_level=int(guild.verification_level.value),
            default_notifications=int(guild.default_notifications.value),
            explicit_content_filter=int(guild.explicit_content_filter.value),
            system_channel_id=str(guild.system_channel.id) if guild.system_channel else "",
            text_channels=[{"id": str(c.id), "name": c.name} for c in guild.text_channels],
        )

    @app.post("/api/guilds/<guild_id>/guild_edit")
    @guarded
    def guild_edit(guild_id):
        guild = bot.get_guild(int(guild_id))
        body = request.get_json(silent=True) or {}
        name = str(body.get("name", "")).strip()[:100]
        if not name:
            return jsonify(error="伺服器名稱不能空白"), 400
        sys_raw = str(body.get("system_channel_id") or "")
        sys_ch = guild.get_channel(int(sys_raw)) if sys_raw.isdigit() else None
        try:
            vl = discord.VerificationLevel(to_int(body.get("verification_level"), 0, 4, 0))
            dn = discord.NotificationLevel(to_int(body.get("default_notifications"), 0, 1, 0))
            ef = discord.ContentFilter(to_int(body.get("explicit_content_filter"), 0, 2, 0))
        except ValueError:
            return jsonify(error="設定值錯誤"), 400
        return perm_run(guild.edit(name=name, verification_level=vl, default_notifications=dn,
                                   explicit_content_filter=ef,
                                   system_channel=sys_ch if isinstance(sys_ch, discord.TextChannel) else None))

    @app.post("/api/guilds/<guild_id>/move_all")
    @guarded
    def move_all(guild_id):
        guild = bot.get_guild(int(guild_id))
        raw = str((request.get_json(silent=True) or {}).get("channel_id", ""))
        target = guild.get_channel(int(raw)) if raw.isdigit() else None
        if not isinstance(target, discord.VoiceChannel):
            return jsonify(error="請選擇語音頻道"), 400

        async def go():
            moved = 0
            for vc in guild.voice_channels:
                if vc.id == target.id:
                    continue
                for member in list(vc.members):
                    try:
                        await member.move_to(target)
                        moved += 1
                    except discord.HTTPException:
                        pass
            return moved

        try:
            count = run_on_bot(go(), timeout=60)
        except Exception as e:
            return jsonify(error=f"執行失敗: {e}"), 500
        audit(guild, f"把 {count} 位成員移到語音頻道 {target.name}")
        return jsonify(ok=True, count=count)

    # ---------- 公開頁面（抽獎 / 投票，不需登入） ----------
    def _public_html(title, body_html, theme="giveaway"):
        lang = _pub_lang()
        en = lang == "en"
        if theme == "poll":
            bg = "radial-gradient(ellipse 90% 60% at 80% -10%,rgba(34,197,94,.18),transparent 55%),radial-gradient(ellipse 70% 50% at 10% 100%,rgba(56,189,248,.12),transparent 50%),linear-gradient(165deg,#0b1220 0%,#101a2c 50%,#0c1618 100%)"
            accent = "#22c55e"
            card = "rgba(18,26,40,.88)"
        else:
            bg = "radial-gradient(ellipse 90% 55% at 85% -5%,rgba(88,101,242,.22),transparent 55%),radial-gradient(ellipse 60% 45% at 5% 90%,rgba(167,139,250,.12),transparent 50%),linear-gradient(165deg,#100e18 0%,#16122a 45%,#0f1117 100%)"
            accent = "#6d7cff"
            card = "rgba(24,27,38,.9)"
        return f"""<!DOCTYPE html>
<html lang="{'en' if en else 'zh-Hant'}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="15">
<title>{title} · Server.cat</title>
<style>
:root{{--bg:#0f1117;--card:{card};--text:#e8eaed;--mute:#9aa0a6;--accent:{accent};--ok:#57f287}}
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,"Noto Sans TC",sans-serif;background:{bg};color:var(--text);line-height:1.5;min-height:100vh}}
.wrap{{max-width:680px;margin:0 auto;padding:28px 16px 48px}}
.card{{background:var(--card);border-radius:14px;padding:22px;margin-bottom:16px;border:1px solid rgba(255,255,255,.06)}}
h1{{font-size:1.45rem;margin:0 0 8px}} .mute{{color:var(--mute);font-size:.9rem}}
.row{{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}}
.stat{{flex:1;min-width:100px;background:rgba(0,0,0,.28);border-radius:10px;padding:14px;text-align:center}}
.stat b{{display:block;font-size:1.35rem;margin-top:4px}}
.winner,.entry{{display:flex;align-items:center;gap:10px;padding:10px 0;border-bottom:1px solid rgba(255,255,255,.06)}}
.winner:last-child,.entry:last-child{{border:0}} .winner img,.entry img{{width:40px;height:40px;border-radius:50%;background:#222}}
.bar{{height:10px;background:rgba(255,255,255,.08);border-radius:6px;overflow:hidden;margin-top:6px}}
.bar i{{display:block;height:100%;background:var(--accent);border-radius:6px}}
.btn{{display:inline-block;padding:10px 16px;background:var(--accent);color:#fff;border:0;border-radius:10px;text-decoration:none;font-size:.95rem;font-weight:600;cursor:pointer}}
.promo{{display:flex;gap:16px;align-items:center;flex-wrap:wrap;padding:20px 22px;background:linear-gradient(120deg,rgba(88,101,242,.18),rgba(20,18,32,.9) 55%,rgba(36,22,48,.85));border:1px solid rgba(139,148,255,.25);box-shadow:0 12px 40px rgba(0,0,0,.35)}}
.promo .logo{{width:52px;height:52px;border-radius:14px;background:radial-gradient(circle at 30% 30%,#3a3f6a,#1a1d2e);border:1px solid rgba(255,255,255,.12);display:grid;place-items:center;overflow:hidden;flex:none}}
.promo .logo img{{width:34px;height:34px;object-fit:contain;filter:drop-shadow(0 2px 4px rgba(0,0,0,.4))}}
.promo b{{font-size:1.05rem;letter-spacing:.02em}}
.promo .btn{{margin-left:auto;background:linear-gradient(135deg,#6d7cff,#5865f2);box-shadow:0 4px 14px rgba(88,101,242,.35)}}
.foot{{text-align:center;margin-top:28px;color:var(--mute);font-size:.85rem}}
.pill{{display:inline-block;padding:3px 10px;border-radius:999px;background:rgba(88,101,242,.2);color:#aab4ff;font-size:12px;font-weight:600}}
</style></head><body><div class="wrap">{body_html}
<div class="card promo"><div class="logo"><img src="{DASHBOARD_URL}/static/favicon.png" alt="Server.cat"></div><div><b>Server.cat</b><div class="mute">{_pub_t(lang, '票務 · 語音包廂 · 歡迎訊息 · 抽獎與投票<br>一個機器人，網頁後台一次搞定', 'Tickets · Voice rooms · Welcome messages · Giveaways &amp; polls<br>One bot, managed from the web dashboard')}</div></div>
<a class="btn" href="{DASHBOARD_URL}">{_pub_t(lang, '打開控制台', 'Open dashboard')}</a></div>
<div class="foot">{_pub_t(lang, 'Server.cat · 每 15 秒自動更新', 'Server.cat · Refreshes every 15 seconds')}</div></div></body></html>"""


    def _pub_lang():
        from flask import request
        q = (request.args.get("lang") or "").lower()
        if q in ("en", "zh"):
            return q
        c = (request.cookies.get("sc_lang") or "").lower()
        if c in ("en", "zh"):
            return c
        return "zh"

    def _pub_t(lang, zh, en):
        return en if lang == "en" else zh

    @app.get("/public/giveaway/<int:guild_id>/<int:message_id>")
    def public_giveaway(guild_id, message_id):
        from flask import make_response
        lang = _pub_lang()
        T = lambda zh, en: _pub_t(lang, zh, en)
        g = next((x for x in bot.giveaways_db.get(guild_id, []) if x["id"] == message_id), None)
        if not g:
            return _public_html(T("找不到抽獎", "Giveaway not found"), f"<div class='card'><h1>{T('找不到這個抽獎','Giveaway not found')}</h1><p class='mute'>{T('可能已刪除或連結錯誤。','It may have been deleted or the link is wrong.')}</p></div>"), 404
        guild = bot.get_guild(guild_id)
        host = guild.get_member(g["host"]) if guild else None
        host_name = host.display_name if host else f"ID {g['host']}"
        host_avatar = str(host.display_avatar.url) if host else ""
        winners_html = ""
        for uid in g.get("winner_ids") or []:
            m = guild.get_member(uid) if guild else None
            name = m.display_name if m else T(f"使用者 {uid}", f"User {uid}")
            av = str(m.display_avatar.url) if m else ""
            winners_html += f"<div class='winner'><img src='{av}' alt='' onerror=\"this.style.display='none'\"><div><b>{name}</b><div class='mute'>ID: {uid}</div></div></div>"
        if not winners_html and g.get("ended"):
            winners_html = f"<p class='mute'>{T('沒有中獎者','No winners')}</p>"
        ends = g.get("ends_at") or 0
        status = T("已結束", "Ended") if g.get("ended") else T("進行中", "Live")
        entries = list(g.get("entries") or [])
        entries_html = ""
        for uid in entries[:80]:
            m = guild.get_member(uid) if guild else None
            name = m.display_name if m else T(f"使用者 {uid}", f"User {uid}")
            uname = m.name if m else str(uid)
            av = str(m.display_avatar.url) if m else ""
            entries_html += f"<div class='entry'><img src='{av}' alt='' onerror=\"this.style.display='none'\"><div><b>{name}</b><div class='mute'>@{uname} · ID {uid}</div></div></div>"
        if not entries_html:
            entries_html = f"<p class='mute'>{T('還沒有人參加','No entries yet')}</p>"
        elif len(entries) > 80:
            more = len(entries) - 80
            entries_html += f"<p class='mute'>…{T(f'還有 {more} 人', f'and {more} more')}</p>"
        ended_label = T("已結束", "Ended")
        day_unit = T("天 ", "d ")
        countdown = ""
        if ends and not g.get("ended"):
            countdown = (
                f"<script>const e={ends}*1000;function t(){{const d=e-Date.now();const el=document.getElementById('cd');"
                f"if(!el)return;if(d<=0){{el.textContent='{ended_label}';return}}"
                f"const s=Math.floor(d/1000)%60,m=Math.floor(d/60000)%60,h=Math.floor(d/3600000)%24,dy=Math.floor(d/86400000);"
                f"el.textContent=(dy?dy+'{day_unit}':'')+String(h).padStart(2,'0')+':'+String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');}}"
                f"t();setInterval(t,1000)</script>"
            )
        host_block = ""
        if host_avatar or host_name:
            host_block = (
                f"<div style='display:flex;align-items:center;gap:10px;margin:8px 0 4px'>"
                f"<img src='{host_avatar}' width='36' height='36' style='border-radius:50%' onerror=\"this.style.display='none'\">"
                f"<div><b>{host_name}</b><div class='mute'>{T('主辦','Host')} · ID {g['host']}</div></div></div>"
            )
        other = "en" if lang == "zh" else "zh"
        other_label = "English" if lang == "zh" else "中文"
        prize = g.get("prize", "")
        winners_n = g.get("winners", 1)
        winners_card = ""
        if g.get("ended"):
            winners_card = f"<div class='card'><h1>🏆 {T('中獎者','Winners')}</h1>{winners_html}</div>"
        body = f"""
<div style="text-align:right;margin-bottom:10px"><a class="btn" href="?lang={other}" style="text-decoration:none">{other_label}</a></div>
<div class="card">
  <span class="pill">{status}</span>
  <h1 style="margin-top:10px">🎉 {prize}</h1>
  {host_block}
  <div class="stats">
    <div class="stat"><span class="mute">{T('參加人數','Entries')}</span><b id="cnt">{len(entries)}</b></div>
    <div class="stat"><span class="mute">{T('中獎名額','Winners')}</span><b>{winners_n}</b></div>
    <div class="stat"><span class="mute">{T('倒數','Countdown')}</span><b id="cd">{'—' if not g.get('ended') else ended_label}</b></div>
  </div>
  {countdown}
</div>
{winners_card}
<div class="card"><h1>{T(f'參加者（{len(entries)}）', f'Entrants ({len(entries)})')}</h1>{entries_html}</div>
<div class="card"><p class="mute">{T('分享連結','Share link')}</p>
<input id="share" value="{DASHBOARD_URL}/public/giveaway/{guild_id}/{message_id}?lang={lang}" readonly style="width:100%;padding:10px;border-radius:8px;border:1px solid #2a2d3a;background:#12141c;color:#fff;margin:8px 0 12px"><br>
<button class="btn" onclick="navigator.clipboard.writeText(document.getElementById('share').value);this.textContent='{T('已複製','Copied')}'">{T('複製連結','Copy link')}</button>
<p class="mute" style="margin-top:12px">{T('請到 Discord 訊息按「參加」按鈕加入抽獎。此頁每 15 秒自動更新人數與狀態。','Enter from the Discord message button. This page refreshes every 15 seconds.')}</p></div>
"""
        resp = make_response(_public_html(prize or T("抽獎", "Giveaway"), body, theme="giveaway"))
        resp.set_cookie("sc_lang", lang, max_age=365 * 24 * 3600, samesite="Lax")
        return resp

    @app.get("/public/poll/<int:guild_id>/<int:message_id>")
    def public_poll(guild_id, message_id):
        from flask import make_response
        lang = _pub_lang()
        T = lambda zh, en: _pub_t(lang, zh, en)
        p = next((x for x in bot.polls_db.get(guild_id, []) if x["id"] == message_id), None)
        if not p:
            return _public_html(T("找不到投票", "Poll not found"), f"<div class='card'><h1>{T('找不到這個投票','Poll not found')}</h1></div>"), 404
        from cogs.engage import poll_counts
        counts = poll_counts(p)
        total = sum(counts) or 1
        bars = ""
        for opt, c in zip(p.get("options") or [], counts):
            pct = round(100 * c / total)
            bars += f"<div style='margin:10px 0'><div><b>{opt}</b> <span class='mute'>{c} {T('票','votes')}（{pct}%）</span></div><div class='bar'><i style='width:{pct}%'></i></div></div>"
        status = T("已結束", "Ended") if p.get("ended") else T("進行中", "Live")
        mode = T("可複選", "Multiple") if p.get("multiple") else T("單選", "Single")
        other = "en" if lang == "zh" else "zh"
        other_label = "English" if lang == "zh" else "中文"
        q = p.get("question", "")
        body = f"""
<div style="text-align:right;margin-bottom:10px"><a class="btn" href="?lang={other}" style="text-decoration:none">{other_label}</a></div>
<div class="card">
  <span class="pill">{status} · {mode} · {T('匿名','Anonymous')}</span>
  <h1 style="margin-top:10px">📊 {q}</h1>
  <p class="mute">{T('投票人數','Voters')}：{len(p.get('votes') or {})}（{T('不公開個別投票者','individual votes are private')}）</p>
  {bars}
</div>
<div class="card"><p class="mute">{T('請到 Discord 訊息按按鈕投票。此頁僅顯示統計，每 15 秒自動更新。','Vote on the Discord message. This page shows stats only and refreshes every 15 seconds.')}</p>
<input id="share" value="{DASHBOARD_URL}/public/poll/{guild_id}/{message_id}?lang={lang}" readonly style="width:100%;padding:10px;border-radius:8px;border:1px solid #2a2d3a;background:#12141c;color:#fff;margin:8px 0 12px"><br>
<button class="btn" onclick="navigator.clipboard.writeText(document.getElementById('share').value);this.textContent='{T('已複製','Copied')}'">{T('複製連結','Copy link')}</button></div>
"""
        resp = make_response(_public_html(q or T("投票", "Poll"), body, theme="poll"))
        resp.set_cookie("sc_lang", lang, max_age=365 * 24 * 3600, samesite="Lax")
        return resp

    @app.post("/api/guilds/<guild_id>/tts")
    @guarded
    def web_tts(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        text = str(data.get("text") or "").strip()[:500]
        lang_raw = str(data.get("lang") or "zh-TW").strip() or "zh-TW"
        # edge-tts 需要完整 Neural 語音名稱
        VOICE_MAP = {
            "zh-TW": "zh-TW-HsiaoChenNeural",
            "zh-CN": "zh-CN-XiaoxiaoNeural",
            "en-US": "en-US-JennyNeural",
            "ja-JP": "ja-JP-NanamiNeural",
            "ko-KR": "ko-KR-SunHiNeural",
        }
        lang = VOICE_MAP.get(lang_raw, lang_raw if "Neural" in lang_raw else "zh-TW-HsiaoChenNeural")
        channel_id = data.get("channel_id")
        if not text:
            return jsonify(error="請輸入要朗讀的文字"), 400
        cog = bot.get_cog("Music")
        if not cog:
            return jsonify(error="音樂模組未載入"), 503

        async def go():
            channel = None
            if channel_id:
                channel = guild.get_channel(int(channel_id))
            if not channel or not isinstance(channel, discord.VoiceChannel):
                vc = guild.voice_client
                if not vc or not vc.channel:
                    raise ValueError("請選擇語音頻道，或先讓機器人加入語音")
                channel = vc.channel
            from cogs.music import get_ffmpeg_path
            import edge_tts, io
            vc = guild.voice_client
            if not vc or vc.channel.id != channel.id:
                if vc:
                    await vc.disconnect(force=True)
                vc = await channel.connect()
            communicate = edge_tts.Communicate(text, lang)
            audio_data = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_data += chunk["data"]
            if not audio_data:
                raise ValueError("TTS 生成失敗")
            source = discord.FFmpegPCMAudio(
                io.BytesIO(audio_data), pipe=True, executable=get_ffmpeg_path(),
                before_options="-f mp3 -loglevel warning",
                options="-vn -ac 2 -ar 48000 -b:a 128k",
            )
            if vc.is_playing():
                vc.stop()
            vc.play(discord.PCMVolumeTransformer(source, volume=1.0))
            return True

        try:
            run_on_bot(go(), timeout=60)
        except Exception as e:
            return jsonify(error=str(e)[:200]), 500
        audit(guild, f"網頁 TTS：{text[:40]}")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/untimeout")
    @guarded
    def untimeout(guild_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        mid = data.get("member_id")
        if not mid:
            return jsonify(error="缺少成員"), 400
        member = guild.get_member(int(mid))
        if not member:
            return jsonify(error="找不到成員"), 404
        if not member.timed_out_until:
            return jsonify(error="此成員目前沒有禁言"), 400

        async def go():
            await member.timeout(None, reason=f"由後台 {session.get('name','?')} 解除禁言")

        try:
            run_on_bot(go())
        except Exception as e:
            return jsonify(error=str(e)[:200]), 500
        audit(guild, f"解除 {member} 的禁言")
        return jsonify(ok=True)


    # ----- 排程 -----
    @app.get("/api/guilds/<guild_id>/schedules")
    @guarded
    def schedules_list(guild_id):
        guild = bot.get_guild(int(guild_id))
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        if not hasattr(bot, "schedules_db"):
            bot.schedules_db = {}
        jobs = list(bot.schedules_db.get(guild.id, []))
        texts = [{"id": str(c.id), "name": c.name} for c in guild.text_channels if c.permissions_for(guild.me).send_messages]
        return jsonify(jobs=jobs, texts=texts)

    @app.post("/api/guilds/<guild_id>/schedules")
    @guarded
    def schedules_create(guild_id):
        guild = bot.get_guild(int(guild_id))
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        data = request.get_json(silent=True) or {}
        from cogs.schedule import validate_cron, next_cron_after, taipei_now, MAX_SCHEDULES_PER_GUILD, now_ts
        import uuid
        if not hasattr(bot, "schedules_db"):
            bot.schedules_db = {}
        jobs = bot.schedules_db.setdefault(guild.id, [])
        if len(jobs) >= MAX_SCHEDULES_PER_GUILD:
            return jsonify(error=f"每個伺服器最多 {MAX_SCHEDULES_PER_GUILD} 筆排程"), 400
        kind = str(data.get("type") or "")
        if kind not in ("message", "end_giveaway", "end_poll", "backup", "role"):
            return jsonify(error="不支援的排程類型"), 400
        job = {
            "id": uuid.uuid4().hex[:12],
            "name": str(data.get("name") or kind)[:80],
            "type": kind,
            "enabled": True,
            "created_at": now_ts(),
            "notify_channel": str(data.get("notify_channel") or "") or None,
            "logs": [],
        }
        once = bool(data.get("once"))
        job["once"] = once
        if once:
            try:
                run_at = int(data.get("run_at") or 0)
            except (TypeError, ValueError):
                return jsonify(error="請提供 run_at 時間戳"), 400
            if run_at < now_ts() - 60:
                return jsonify(error="執行時間已過"), 400
            job["run_at"] = run_at
            job["next_run"] = run_at
            job["cron"] = None
        else:
            try:
                job["cron"] = validate_cron(str(data.get("cron") or ""))
            except ValueError as e:
                return jsonify(error=str(e)), 400
            job["run_at"] = None
            job["next_run"] = next_cron_after(job["cron"])
        if kind == "message":
            job["channel_id"] = str(data.get("channel_id") or "")
            job["content"] = str(data.get("content") or "")[:2000]
            if not job["channel_id"] or not job["content"].strip():
                return jsonify(error="請填寫頻道與訊息內容"), 400
        elif kind in ("end_giveaway", "end_poll"):
            job["target_id"] = str(data.get("target_id") or "")
            if not job["target_id"]:
                return jsonify(error="請指定目標訊息 ID"), 400
        elif kind == "backup":
            job["channel_id"] = str(data.get("channel_id") or "")
            if not job["channel_id"]:
                return jsonify(error="請選擇備份要發送到的頻道"), 400
        elif kind == "role":
            job["member_id"] = str(data.get("member_id") or "")
            job["role_id"] = str(data.get("role_id") or "")
            job["role_action"] = "remove" if data.get("role_action") == "remove" else "add"
            if not job["member_id"] or not job["role_id"]:
                return jsonify(error="請指定成員與身分組"), 400
        jobs.append(job)
        run_on_bot(bot.save_state())
        audit(guild, f"新增排程：{job['name']}")
        return jsonify(ok=True, job=job)

    @app.patch("/api/guilds/<guild_id>/schedules/<job_id>")
    @guarded
    def schedules_patch(guild_id, job_id):
        guild = bot.get_guild(int(guild_id))
        data = request.get_json(silent=True) or {}
        jobs = getattr(bot, "schedules_db", {}).get(int(guild_id), [])
        job = next((j for j in jobs if j.get("id") == job_id), None)
        if not job:
            return jsonify(error="找不到排程"), 404
        if "enabled" in data:
            job["enabled"] = bool(data["enabled"])
        if "notify_channel" in data:
            job["notify_channel"] = str(data.get("notify_channel") or "") or None
        if "name" in data:
            job["name"] = str(data["name"])[:80]
        if "cron" in data and data["cron"]:
            from cogs.schedule import validate_cron, next_cron_after
            try:
                job["cron"] = validate_cron(str(data["cron"]))
                job["once"] = False
                job["next_run"] = next_cron_after(job["cron"])
            except ValueError as e:
                return jsonify(error=str(e)), 400
        run_on_bot(bot.save_state())
        return jsonify(ok=True, job=job)

    @app.delete("/api/guilds/<guild_id>/schedules/<job_id>")
    @guarded
    def schedules_delete(guild_id, job_id):
        guild = bot.get_guild(int(guild_id))
        jobs = getattr(bot, "schedules_db", {}).get(int(guild_id), [])
        keep = [j for j in jobs if j.get("id") != job_id]
        if len(keep) == len(jobs):
            return jsonify(error="找不到排程"), 404
        bot.schedules_db[int(guild_id)] = keep
        run_on_bot(bot.save_state())
        if guild:
            audit(guild, f"刪除排程 {job_id}")
        return jsonify(ok=True)

    @app.post("/api/guilds/<guild_id>/schedules/<job_id>/run")
    @guarded
    def schedules_run_now(guild_id, job_id):
        guild = bot.get_guild(int(guild_id))
        if not guild:
            return jsonify(error="找不到伺服器"), 404
        cog = bot.get_cog("ScheduleCog")
        job = None
        for j in getattr(bot, "schedules_db", {}).get(guild.id, []):
            if j.get("id") == job_id:
                job = j
                break
        if not job or not cog:
            return jsonify(error="找不到排程或模組"), 404
        try:
            run_on_bot(cog.run_job(guild, job), timeout=120)
        except Exception as e:
            return jsonify(error=str(e)[:200]), 500
        return jsonify(ok=True, job=job)
