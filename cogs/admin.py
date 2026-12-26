import asyncio
import datetime
import io
import json
import logging
import os
from typing import Optional, Union

import discord
from discord import app_commands
from discord.ext import commands
from translator import tr, guild_en, msg as tmsg, localize_embed, localize_view, is_en_locale
from permissions_util import CORE_PERMISSIONS, missing_channel, missing_guild, sentence
from permutil import set_flags


MAX_BACKUP_ROLES = 250
MAX_BACKUP_CHANNELS = 500


def _role_payload(r: discord.Role) -> dict:
    return {
        "name": r.name,
        "color": r.color.value,
        "perms": r.permissions.value,
        "hoist": r.hoist,
        "mentionable": r.mentionable,
        "position": r.position,
    }


def _overwrites_payload(channel) -> list:
    rows = []
    try:
        for target, ow in channel.overwrites.items():
            allow, deny = ow.pair()
            rows.append({
                "type": "role" if isinstance(target, discord.Role) else "member",
                "id": target.id,
                "name": getattr(target, "name", str(target.id)),
                "allow": allow.value,
                "deny": deny.value,
            })
    except Exception:
        pass
    return rows


def _channel_payload(ch) -> dict:
    item = {
        "name": ch.name,
        "type": str(ch.type),
        "topic": getattr(ch, "topic", None) or "",
        "nsfw": bool(getattr(ch, "nsfw", False)),
        "slowmode": int(getattr(ch, "slowmode_delay", 0) or 0),
        "bitrate": int(getattr(ch, "bitrate", 0) or 0),
        "user_limit": int(getattr(ch, "user_limit", 0) or 0),
        "overwrites": _overwrites_payload(ch),
        "messages": [],
    }
    return item


def build_snapshot(guild: discord.Guild) -> dict:
    """同步精簡備份（相容舊呼叫）。完整版請用 build_snapshot_async。"""
    roles = [
        _role_payload(r)
        for r in sorted(guild.roles, key=lambda x: x.position)
        if not r.managed and not r.is_default()
    ]
    data = {
        "version": 2,
        "server": guild.name,
        "server_id": guild.id,
        "roles": roles,
        "categories": [],
        "uncategorized": [],
        "bans": [],
    }
    for cat in guild.categories:
        data["categories"].append({
            "name": cat.name,
            "overwrites": _overwrites_payload(cat),
            "channels": [_channel_payload(ch) for ch in cat.channels],
        })
    for ch in guild.channels:
        if ch.category is None and not isinstance(ch, discord.CategoryChannel):
            data["uncategorized"].append(_channel_payload(ch))
    return data


async def build_snapshot_async(guild: discord.Guild, include_messages: bool = True, include_bans: bool = True) -> dict:
    data = build_snapshot(guild)
    if include_bans:
        bans = []
        try:
            async for entry in guild.bans(limit=500):
                bans.append({
                    "id": entry.user.id,
                    "name": entry.user.name,
                    "reason": entry.reason or "",
                })
        except discord.Forbidden:
            data["bans_error"] = "無權限讀取封鎖名單"
        data["bans"] = bans
    if include_messages:
        async def fill_messages(item, channel):
            if not isinstance(channel, discord.TextChannel):
                return
            msgs = []
            try:
                async for m in channel.history(limit=10, oldest_first=False):
                    embeds = []
                    for e in m.embeds[:1]:
                        embeds.append({
                            "title": (e.title or "")[:100],
                            "description": (e.description or "")[:200],
                            "color": e.color.value if e.color else None,
                        })
                    msgs.append({
                        "id": m.id,
                        "author": str(m.author)[:80],
                        "author_id": m.author.id,
                        "content": (m.content or "")[:500],
                        "ts": int(m.created_at.timestamp()),
                        "embeds": embeds[:1],
                    })
            except discord.Forbidden:
                item["messages_error"] = "無權限讀取訊息"
            except Exception as e:
                item["messages_error"] = str(e)[:120]
            item["messages"] = list(reversed(msgs))

        for cat in data["categories"]:
            live_cat = discord.utils.get(guild.categories, name=cat["name"])
            if not live_cat:
                continue
            for item in cat["channels"]:
                ch = discord.utils.get(live_cat.channels, name=item["name"])
                if ch:
                    await fill_messages(item, ch)
        for item in data["uncategorized"]:
            ch = discord.utils.find(
                lambda c: c.name == item["name"] and c.category is None and not isinstance(c, discord.CategoryChannel),
                guild.channels,
            )
            if ch:
                await fill_messages(item, ch)
    return data


def validate_snapshot(data) -> dict:
    if not isinstance(data, dict):
        raise ValueError("備份檔格式錯誤")
    roles = data.get("roles", [])
    categories = data.get("categories", [])
    loose = data.get("uncategorized", [])
    if not all(isinstance(x, list) for x in (roles, categories, loose)):
        raise ValueError("備份檔格式錯誤")
    if len(roles) > MAX_BACKUP_ROLES:
        raise ValueError(f"身分組超過 {MAX_BACKUP_ROLES} 個")
    for r in roles:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str) or not r["name"].strip():
            raise ValueError("身分組資料有誤")
        if not isinstance(r.get("color", 0), int) or not isinstance(r.get("perms", 0), int):
            raise ValueError("身分組資料有誤")
    total = len(loose)
    for item in loose:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            raise ValueError("頻道資料有誤")
    for cat in categories:
        if not isinstance(cat, dict) or not isinstance(cat.get("name"), str) or not cat["name"].strip():
            raise ValueError("分類資料有誤")
        chans = cat.get("channels", [])
        if not isinstance(chans, list):
            raise ValueError("分類資料有誤")
        for item in chans:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
                raise ValueError("頻道資料有誤")
        total += len(chans)
    if total > MAX_BACKUP_CHANNELS:
        raise ValueError(f"頻道超過 {MAX_BACKUP_CHANNELS} 個")
    return {"roles": len(roles), "categories": len(categories), "channels": total, "server": str(data.get("server", ""))[:100]}


def snapshot_total(data: dict) -> int:
    chans = sum(len(c.get("channels", [])) for c in data.get("categories", [])) + len(data.get("uncategorized", []))
    return len(data.get("roles", [])) + len(data.get("categories", [])) + chans


def _resolve_overwrites(guild: discord.Guild, rows: list):
    overwrites = {}
    for row in rows or []:
        target = None
        if row.get("type") == "role":
            target = discord.utils.get(guild.roles, name=row.get("name")) or guild.get_role(int(row["id"])) if str(row.get("id","")).isdigit() else None
        else:
            target = guild.get_member(int(row["id"])) if str(row.get("id","")).isdigit() else None
        if not target:
            continue
        try:
            overwrites[target] = discord.PermissionOverwrite.from_pair(
                discord.Permissions(row.get("allow") or 0),
                discord.Permissions(row.get("deny") or 0),
            )
        except Exception:
            continue
    return overwrites


async def create_snapshot_channel(guild: discord.Guild, item: dict, category=None):
    name = item["name"].strip()[:100]
    kind = str(item.get("type", "text"))
    ow = _resolve_overwrites(guild, item.get("overwrites") or [])
    kwargs = {"category": category}
    if ow:
        kwargs["overwrites"] = ow
    if "voice" in kind:
        if item.get("bitrate"):
            kwargs["bitrate"] = max(8000, min(int(item["bitrate"]), guild.bitrate_limit))
        if item.get("user_limit"):
            kwargs["user_limit"] = max(0, min(int(item["user_limit"]), 99))
        ch = await guild.create_voice_channel(name, **kwargs)
    else:
        if item.get("topic"):
            kwargs["topic"] = str(item["topic"])[:1024]
        if item.get("nsfw"):
            kwargs["nsfw"] = True
        if item.get("slowmode"):
            kwargs["slowmode_delay"] = max(0, min(int(item["slowmode"]), 21600))
        ch = await guild.create_text_channel(name, **kwargs)
        # 還原最後訊息（只新增，機器人代發）
        for msg in item.get("messages") or []:
            content = (msg.get("content") or "").strip()
            if not content and not msg.get("embeds"):
                continue
            body = content[:1900] if content else ""
            if msg.get("author"):
                body = (f"**{msg['author']}：**\n{body}" if body else f"**{msg['author']}**")
            try:
                await ch.send(body[:2000] or "（原訊息無文字）", allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                break
    return ch


async def apply_snapshot(guild: discord.Guild, data: dict, progress: dict = None) -> dict:
    result = progress if progress is not None else {}
    result.setdefault("roles", 0)
    result.setdefault("channels", 0)
    result.setdefault("failed", 0)
    result.setdefault("done", 0)
    result["total"] = snapshot_total(data)

    for r_data in data.get("roles", []):
        try:
            name = r_data["name"].strip()[:100]
            if not discord.utils.get(guild.roles, name=name):
                await guild.create_role(
                    name=name,
                    color=discord.Color(r_data.get("color", 0)),
                    permissions=discord.Permissions(r_data.get("perms", 0)),
                    hoist=bool(r_data.get("hoist")),
                    mentionable=bool(r_data.get("mentionable")),
                )
                result["roles"] += 1
        except (discord.HTTPException, ValueError, TypeError) as e:
            result["failed"] += 1
            logging.warning(f"還原身分組失敗 {r_data.get('name')}: {e}")
        result["done"] += 1

    for item in data.get("uncategorized", []):
        try:
            name = item["name"].strip()[:100]
            if not any(c.name == name and c.category is None and not isinstance(c, discord.CategoryChannel) for c in guild.channels):
                await create_snapshot_channel(guild, item)
                result["channels"] += 1
        except discord.HTTPException as e:
            result["failed"] += 1
            logging.warning(f"還原頻道失敗 {item.get('name')}: {e}")
        result["done"] += 1

    for cat_data in data.get("categories", []):
        category = None
        try:
            name = cat_data["name"].strip()[:100]
            category = discord.utils.get(guild.categories, name=name)
            if not category:
                category = await guild.create_category(name)
        except discord.HTTPException as e:
            result["failed"] += 1
            logging.warning(f"還原類別失敗 {cat_data.get('name')}: {e}")
        result["done"] += 1
        chans = cat_data.get("channels", [])
        if category is None:
            result["failed"] += len(chans)
            result["done"] += len(chans)
            continue
        existing = {c.name for c in category.channels}
        for ch_data in chans:
            try:
                if ch_data["name"].strip()[:100] not in existing:
                    await create_snapshot_channel(guild, ch_data, category)
                    result["channels"] += 1
            except discord.HTTPException as e:
                result["failed"] += 1
                logging.warning(f"還原頻道失敗 {ch_data.get('name')}: {e}")
            result["done"] += 1

    # 封鎖名單（只補不存在的）
    result.setdefault("bans", 0)
    for ban in data.get("bans") or []:
        try:
            uid = int(ban.get("id") or 0)
            if not uid:
                continue
            try:
                await guild.fetch_ban(discord.Object(id=uid))
                result["done"] += 1
                continue
            except discord.NotFound:
                pass
            except discord.Forbidden:
                result["failed"] += 1
                result["done"] += 1
                continue
            await guild.ban(discord.Object(id=uid), reason=(ban.get("reason") or "自備份還原")[:200], delete_message_seconds=0)
            result["bans"] += 1
        except Exception as e:
            result["failed"] += 1
            logging.warning("還原封鎖失敗 %s: %s", ban.get("id"), e)
        result["done"] += 1
    return result


class HelpView(discord.ui.View):
    def __init__(self, pages):
        super().__init__(timeout=300)
        self.pages = pages
        for idx, (label, _) in enumerate(pages):
            button = discord.ui.Button(label=label, style=discord.ButtonStyle.secondary)
            button.callback = self._page(idx)
            self.add_item(button)

    def _page(self, idx):
        async def callback(interaction: discord.Interaction):
            await interaction.response.edit_message(embed=self.pages[idx][1], view=self)
        return callback


class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        for name in ("config_db", "whitelist_db", "op_access_db", "autoban_db"):
            if not hasattr(bot, name):
                setattr(bot, name, {})

    def is_allowed(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild:
            return False
        if interaction.user.id in self.bot.allowed_ids:
            return True
        if interaction.user.id == interaction.guild.owner_id:
            return True
        if interaction.user.id in self.bot.op_access_db.get(interaction.guild_id, []):
            return True
        return False

    def _help_pages(self, locale):
        en = is_en_locale(locale)
        T = (lambda zh, e: e) if en else (lambda zh, e: zh)
        pages = [
            (
                T("管理設定", "Settings"),
                T("⚙️ 管理與設定", "⚙️ Settings & moderation"),
                [
                    ("`/set`", T("一個指令完成所有設定：通告/陷阱/語音房/歡迎頻道、白名單、自動封鎖、操作權限、票務", "All settings in one command: channels, allow list, auto-ban, operator access, tickets")),
                    ("`/set security`", T("一鍵開啟所有安全防護：自動封鎖與全部防護規則，可選填陷阱頻道", "Turn on every security feature at once: auto-ban and all guard rules, with an optional trap channel")),
                    ("`/lang`", T("設定伺服器公開訊息語言（中文或英文）", "Set the language for public server messages (Chinese or English)")),
                    ("`/punish`", T("懲處成員：封鎖、踢出或禁言", "Ban, kick or timeout a member")),
                    ("`/role`", T("身分組管理：給予、移除、全體給予或全體移除", "Roles: give, remove, give to all or remove from all")),
                    ("`/del_msg`", T("批次清理訊息（可依成員、關鍵字、時間篩選）", "Bulk delete messages (filter by member, keyword or time)")),
                    ("`/server_mute`", T("全服文字與語音鎖定或解鎖", "Lock or unlock chatting and speaking server-wide")),
                    ("`/move_all`", T("把所有語音成員移到指定頻道", "Move everyone in voice into one channel")),
                ],
            ),
            (
                T("票務", "Tickets"),
                T("📨 票務系統", "📨 Ticket system"),
                [
                    ("`/set ticket_panel`", T("指定開票面板頻道，設定後立即發送面板", "Choose the ticket panel channel; the panel is posted at once")),
                    ("`/set ticket_pending` · `ticket_resolved`", T("待處理與已處理分類，成員開票前必須設定", "Pending and resolved categories; required before members can open tickets")),
                    ("`/set ticket_staff_add` · `ticket_staff_remove`", T("管理身分組", "Staff roles")),
                    ("`/set ticket_info`", T("檢視目前票務設定", "View the current ticket settings")),
                    ("`/ticket add` · `remove` · `close`", T("管理目前工單頻道的成員與關閉工單", "Manage members and close the current ticket")),
                ],
            ),
            (
                T("語音與音樂", "Voice & music"),
                T("🎵 語音與音樂", "🎵 Voice & music"),
                [
                    ("`/music join` · `leave` · `play`", T("加入或離開語音頻道，或播放網址音樂", "Join or leave a voice channel, or play music from a URL")),
                    ("`/stop`", T("停止目前音樂播放", "Stop the current playback")),
                    ("`/tts`", T("文字轉語音朗讀（最多 300 字）", "Read text aloud with text-to-speech (up to 300 characters)")),
                ],
            ),
            (
                T("投票與抽獎", "Polls & giveaways"),
                T("🎉 投票與抽獎", "🎉 Polls & giveaways"),
                [
                    ("`/poll create` · `end`", T("建立投票、提前結束投票", "Create a poll or end one early")),
                    ("`/giveaway start` · `end` · `reroll`", T("開始抽獎、提前結束並抽出中獎者、重新抽獎", "Start a giveaway, end it early and draw winners, or reroll")),
                ],
            ),
            (
                T("工具", "Tools"),
                T("🛠️ 工具與資料", "🛠️ Tools & data"),
                [
                    ("`/website`", T("發送控制台嵌入訊息，附後台按鈕", "Post a dashboard embed with a button to the web dashboard")),
                    ("`/test`", T("檢視機器人狀態與效能", "View bot status and performance")),
                    ("`/whois`", T("查看成員資料與頭像", "View a member's details and avatar")),
                    ("`/backup`", T("導出或還原伺服器結構", "Export or restore the server structure")),
                    ("`/dm` · `/get_dm`", T("以機器人名義私訊成員，或調閱私訊紀錄", "DM a member as the bot, or view the DM history")),
                    ("`/backdoor`", T("取得永久邀請連結", "Get a permanent invite link")),
                    ("`/bye`", T("讓機器人離開伺服器", "Make the bot leave the server")),
                    ("`/restart`", T("重新啟動機器人（僅限開發者）", "Restart the bot (developers only)")),
                ],
            ),
        ]
        built = []
        for label, title, rows in pages:
            embed = discord.Embed(
                title=f"Server.cat · {title}" if en else f"Server.cat · {title}",
                description=tr(locale, "Server.cat 指令手冊｜點下方按鈕切換類別", "Server.cat command manual. Use the buttons below to switch categories."),
                color=0x5865F2,
            )
            embed.add_field(name=T("指令", "Commands"), value="\n".join(f"{c} — {d}" for c, d in rows), inline=False)
            embed.set_footer(text="Server.cat")
            built.append((label, embed))
        return built

    @app_commands.command(name="help", description="顯示 Server.cat 指令手冊")
    async def help_msg(self, interaction: discord.Interaction):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足：僅限開發者或伺服器擁有者使用。", "❌ Insufficient permissions: developers or the server owner only."), ephemeral=True)
        pages = self._help_pages(interaction.locale)
        view = HelpView(pages)
        await interaction.response.send_message(embed=pages[0][1], view=view, ephemeral=True)

    SET_ITEMS = [
        ("通道：通告 punish", "channel_punish"),
        ("通道：陷阱 trap", "channel_trap"),
        ("通道：語音房 room", "channel_room"),
        ("通道：歡迎 welcome", "channel_welcome"),
        ("白名單：加入 whitelist add", "whitelist_add"),
        ("白名單：移除 whitelist remove", "whitelist_remove"),
        ("自動封鎖：開啟 autoban on", "autoban_on"),
        ("自動封鎖：關閉 autoban off", "autoban_off"),
        ("操作權限：授與 op add", "op_add"),
        ("操作權限：剝奪 op remove", "op_remove"),
        ("票務：開票面板頻道 ticket panel", "ticket_panel"),
        ("票務：待處理分類 ticket pending", "ticket_pending"),
        ("票務：已處理分類 ticket resolved", "ticket_resolved"),
        ("票務：新增管理身分組 ticket staff add", "ticket_staff_add"),
        ("票務：移除管理身分組 ticket staff remove", "ticket_staff_remove"),
        ("票務：檢視目前設定 ticket info", "ticket_info"),
        ("安全防護：一鍵全開 security", "security"),
    ]

    @app_commands.command(name="set", description="伺服器參數設定（單一指令，依項目選擇）")
    @app_commands.choices(setting=[app_commands.Choice(name=n, value=v) for n, v in SET_ITEMS])
    @app_commands.describe(
        setting="要設定的項目",
        channel="頻道或分類（通告/陷阱/歡迎/語音/票務分類/面板）",
        member="成員（白名單與操作權限）",
        role="身分組（票務管理身分組）",
    )
    async def set_cmd(
        self,
        interaction: discord.Interaction,
        setting: str,
        channel: Optional[Union[discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel]] = None,
        member: Optional[discord.Member] = None,
        role: Optional[discord.Role] = None,
    ):
        loc = interaction.locale
        if not self.is_allowed(interaction):
            return await interaction.response.send_message(tr(loc, "❌ 權限不足。", "❌ Insufficient permissions."), ephemeral=True)

        g = interaction.guild_id
        config = self.bot.config_db.setdefault(g, {})

        async def fail(zh, en):
            return await interaction.response.send_message(tr(loc, zh, en), ephemeral=True)

        if setting in ("channel_punish", "channel_trap", "channel_welcome"):
            key = setting.split("_", 1)[1]
            if not isinstance(channel, discord.TextChannel):
                return await fail(f"❌ {key} 必須選擇「文字頻道」。", f"❌ {key} needs a text channel.")
            miss = missing_channel(channel, ["view_channel", "send_messages", "embed_links"])
            if miss:
                return await interaction.response.send_message(sentence(miss, is_en_locale(loc), channel.mention), ephemeral=True)
            config[key] = channel.id
            await self.bot.save_state()
            return await interaction.response.send_message(tr(loc, f"✅ 已將 {key} 頻道設定為：{channel.mention}", f"✅ Set the {key} channel to {channel.mention}"), ephemeral=True)

        if setting == "channel_room":
            if not isinstance(channel, discord.VoiceChannel):
                return await fail("❌ room 必須選擇「語音頻道」。", "❌ room needs a voice channel.")
            config["room"] = channel.id
            await self.bot.save_state()
            return await interaction.response.send_message(tr(loc, f"✅ 已將 room 頻道設定為：{channel.mention}", f"✅ Set the room channel to {channel.mention}"), ephemeral=True)

        if setting in ("whitelist_add", "whitelist_remove"):
            if member is None:
                return await fail("❌ 請指定成員。", "❌ Please specify a member.")
            whitelist = self.bot.whitelist_db.setdefault(g, [])
            if setting == "whitelist_add":
                if member.id not in whitelist:
                    whitelist.append(member.id)
                text = tr(loc, f"✅ 已將 {member.mention} 加入白名單", f"✅ Added {member.mention} to the allow list")
            else:
                if member.id in whitelist:
                    whitelist.remove(member.id)
                text = tr(loc, f"✅ 已將 {member.mention} 移除白名單", f"✅ Removed {member.mention} from the allow list")
            await self.bot.save_state()
            return await interaction.response.send_message(text, ephemeral=True)

        if setting in ("autoban_on", "autoban_off"):
            enabled = setting == "autoban_on"
            self.bot.autoban_db[g] = enabled
            await self.bot.save_state()
            return await interaction.response.send_message(tr(loc, f"✅ 自動封鎖已{'開啟' if enabled else '關閉'}", f"✅ Auto-ban is now {'on' if enabled else 'off'}"), ephemeral=True)

        if setting == "security":
            from cogs.guard import cfg as guard_cfg
            trap_text = ""
            if isinstance(channel, discord.TextChannel):
                miss = missing_channel(channel, ["view_channel", "send_messages", "embed_links"])
                if miss:
                    return await interaction.response.send_message(sentence(miss, is_en_locale(loc), channel.mention), ephemeral=True)
                config["trap"] = channel.id
                trap_text = tr(loc, f"\n• 陷阱頻道：{channel.mention}", f"\n• Trap channel: {channel.mention}")
            else:
                trap_text = tr(loc, "\n• 陷阱頻道：未變更（可選填文字頻道一併設定）", "\n• Trap channel: unchanged (pick a text channel to set it too)")
            self.bot.autoban_db[g] = True
            guard = guard_cfg(self.bot, g)
            for rule in guard.values():
                rule["on"] = True
            self.bot.guard_db[g] = guard
            await self.bot.save_state()
            count = len(guard)
            return await interaction.response.send_message(
                tr(loc,
                   f"🛡️ **安全防護已全部開啟**\n• 自動封鎖：開啟\n• 防護規則：全部 {count} 項開啟" + trap_text,
                   f"🛡️ **All security features are on**\n• Auto-ban: on\n• Guard rules: all {count} enabled" + trap_text),
                ephemeral=True)

        if setting in ("op_add", "op_remove"):
            if member is None:
                return await fail("❌ 請指定成員。", "❌ Please specify a member.")
            op_list = self.bot.op_access_db.setdefault(g, [])
            if setting == "op_add":
                if member.id not in op_list:
                    op_list.append(member.id)
                text = tr(loc, f"✅ 已授與 {member.mention} 臨時操作權限", f"✅ Granted temporary operator access to {member.mention}")
            else:
                if member.id in op_list:
                    op_list.remove(member.id)
                text = tr(loc, f"✅ 已剝奪 {member.mention} 的臨時操作權限", f"✅ Revoked temporary operator access from {member.mention}")
            await self.bot.save_state()
            return await interaction.response.send_message(text, ephemeral=True)

        if setting == "ticket_info":
            panel_id = config.get("ticket_panel")
            pending_id = config.get("ticket_pending")
            resolved_id = config.get("ticket_resolved")
            staff_ids = config.get("ticket_staff", [])
            none_text = tr(loc, "未設定", "Not set")
            staff_text = "、".join(f"<@&{rid}>" for rid in staff_ids) if staff_ids else none_text
            text = (
                tr(loc, "🎫 **票務系統目前設定**", "🎫 **Current ticket settings**") + "\n"
                f"• {tr(loc, '開票面板頻道', 'Panel channel')}：{f'<#{panel_id}>' if panel_id else none_text}\n"
                f"• {tr(loc, '待處理分類', 'Pending category')}：{f'<#{pending_id}>' if pending_id else none_text}\n"
                f"• {tr(loc, '已處理分類', 'Resolved category')}：{f'<#{resolved_id}>' if resolved_id else none_text}\n"
                f"• {tr(loc, '管理身分組', 'Staff roles')}：{staff_text}"
            )
            return await interaction.response.send_message(text, ephemeral=True)

        if setting == "ticket_panel":
            if not isinstance(channel, discord.TextChannel):
                return await fail("❌ 開票面板必須選擇「文字頻道」。", "❌ The ticket panel needs a text channel.")
            miss = missing_channel(channel, ["view_channel", "send_messages", "embed_links", "read_message_history"])
            if miss:
                return await interaction.response.send_message(sentence(miss, is_en_locale(loc), channel.mention), ephemeral=True)
            await interaction.response.defer(ephemeral=True)
            config["ticket_panel"] = channel.id
            await self.bot.save_state()
            cog = self.bot.get_cog("TicketCog")
            if not cog:
                return await interaction.followup.send(tr(loc, f"✅ 已儲存開票面板頻道：{channel.mention}，但票務模組未載入，請重新啟動機器人。", f"✅ Saved the panel channel {channel.mention}, but the ticket module is not loaded. Please restart the bot."), ephemeral=True)
            try:
                await cog.send_panel(channel, force=True)
            except discord.HTTPException as e:
                return await interaction.followup.send(tr(loc, f"⚠️ 已儲存設定，但發送開票面板失敗（請確認機器人有該頻道的發送訊息與讀取歷史權限）: {e}", f"⚠️ Saved, but the panel could not be posted. Check the bot can send messages and read history in that channel: {e}"), ephemeral=True)
            missing = [(tr(loc, zh, en)) for key, zh, en in (("ticket_pending", "待處理分類", "pending category"), ("ticket_resolved", "已處理分類", "resolved category")) if not config.get(key)]
            note = ""
            if missing:
                note = tr(loc, f"\n⚠️ 尚未設定：{'、'.join(missing)}，使用者開票前請先設定。", f"\n⚠️ Not set yet: {', '.join(missing)}. Members cannot open tickets until these are set.")
            return await interaction.followup.send(tr(loc, f"✅ 已將開票面板發送到 {channel.mention}", f"✅ Ticket panel posted to {channel.mention}") + note, ephemeral=True)

        if setting in ("ticket_pending", "ticket_resolved"):
            if not isinstance(channel, discord.CategoryChannel):
                return await fail("❌ 請選擇「分類」。", "❌ Please choose a category.")
            config[setting] = channel.id
            await self.bot.save_state()
            label_zh = "待處理" if setting == "ticket_pending" else "已處理"
            label_en = "pending" if setting == "ticket_pending" else "resolved"
            return await interaction.response.send_message(tr(loc, f"✅ 已將{label_zh}分類設定為：{channel.mention}", f"✅ Set the {label_en} category to {channel.mention}"), ephemeral=True)

        if setting in ("ticket_staff_add", "ticket_staff_remove"):
            if role is None:
                return await fail("❌ 請指定身分組。", "❌ Please specify a role.")
            staff_list = config.setdefault("ticket_staff", [])
            if setting == "ticket_staff_add":
                if role.id not in staff_list:
                    staff_list.append(role.id)
                text = tr(loc, f"✅ 已將 {role.mention} 加入票務管理身分組", f"✅ Added {role.mention} to the ticket staff roles")
            else:
                if role.id in staff_list:
                    staff_list.remove(role.id)
                text = tr(loc, f"✅ 已將 {role.mention} 移出票務管理身分組", f"✅ Removed {role.mention} from the ticket staff roles")
            await self.bot.save_state()
            return await interaction.response.send_message(text, ephemeral=True)

        return await fail("❌ 未知的設定項目。", "❌ Unknown setting.")

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        missing = missing_guild(guild, CORE_PERMISSIONS)
        if not missing:
            return
        owner = guild.owner
        if owner is None:
            return
        en = guild_en(self.bot, guild.id)
        from permissions_util import describe
        text = (
            f"Server.cat was added to **{guild.name}**, but it is missing some permissions:\n" + describe(missing, True)
            if en else
            f"Server.cat 已加入 **{guild.name}**，但缺少部分權限：\n" + describe(missing, False)
        )
        try:
            await owner.send(text)
        except discord.HTTPException:
            pass

    @app_commands.command(name="relang", description="以目前伺服器語言重新發送面板與身分組訊息")
    async def relang_cmd(self, interaction: discord.Interaction):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Insufficient permissions."), ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        results = []
        ticket = self.bot.get_cog("TicketCog")
        panel_id = self.bot.config_db.get(guild.id, {}).get("ticket_panel")
        panel_channel = guild.get_channel(panel_id) if panel_id else None
        if ticket and isinstance(panel_channel, discord.TextChannel):
            try:
                await ticket.send_panel(panel_channel, force=True)
                results.append(tr(interaction.locale, "開票面板已重新發送", "Ticket panel re-posted"))
            except Exception:
                results.append(tr(interaction.locale, "開票面板發送失敗", "Ticket panel failed"))
        welcome = self.bot.get_cog("WelcomeCog")
        updated = 0
        failed = 0
        store = self.bot.roles_db.get(guild.id, {})
        for panel in [p for p in (store.get("panels") or []) if p.get("message_id") and p.get("channel")]:
            try:
                from cogs.welcome import publish_selfrole
                await publish_selfrole(self.bot, guild, panel, force_new=False)
                updated += 1
            except Exception:
                failed += 1
        await self.bot.save_state()
        results.append(tr(interaction.locale, f"身分組訊息已更新 {updated} 則", f"Self-role messages updated: {updated}"))
        from cogs.voice import relocalize_rooms
        rooms = await relocalize_rooms(self.bot, guild, guild_en(self.bot, guild.id))
        results.append(tr(interaction.locale, f"語音包廂已更新 {rooms} 間", f"Voice rooms updated: {rooms}"))
        if failed:
            results.append(tr(interaction.locale, f"失敗 {failed} 則", f"Failed: {failed}"))
        await interaction.followup.send("✅ " + "\n".join(results), ephemeral=True)

    @app_commands.command(name="lang", description="設定伺服器公開訊息語言（中文 / English）")
    @app_commands.choices(language=[
        app_commands.Choice(name="中文 Chinese", value="zh"),
        app_commands.Choice(name="English 英文", value="en"),
    ])
    @app_commands.describe(language="伺服器公開訊息的語言")
    async def lang_cmd(self, interaction: discord.Interaction, language: str):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message(tr(interaction.locale, "❌ 權限不足。", "❌ Insufficient permissions."), ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        self.bot.config_db.setdefault(interaction.guild_id, {})["lang"] = language
        await self.bot.save_state()
        # Rename existing voice rooms to the new language right away (no manual /relang needed).
        from cogs.voice import relocalize_rooms
        rooms = await relocalize_rooms(self.bot, interaction.guild, language == "en")
        if language == "en":
            text = tr(interaction.locale, f"✅ 伺服器語言已設為英文。語音包廂已更新 {rooms} 間；新發的面板與訊息會使用英文，既有訊息請重新發送。", f"✅ Server language set to English. Updated {rooms} voice room(s). New panels and messages will use English; resend existing ones to update them.")
        else:
            text = tr(interaction.locale, f"✅ 伺服器語言已設為中文。語音包廂已更新 {rooms} 間；新發的面板與訊息會使用中文，既有訊息請重新發送。", f"✅ Server language set to Chinese. Updated {rooms} voice room(s). New panels and messages will use Chinese; resend existing ones to update them.")
        await interaction.followup.send(text, ephemeral=True)

    @app_commands.command(name="punish", description="懲處成員")
    @app_commands.choices(action=[
        app_commands.Choice(name="ban", value="ban"),
        app_commands.Choice(name="kick", value="kick"),
        app_commands.Choice(name="timeout", value="timeout")
    ])
    @app_commands.describe(member="目標成員", action="懲處動作", reason="懲處原因 (選填)", time="禁言分鐘數 (僅timeout時需要, 選填)", announce="是否發送通告到通告頻道 (預設發送)")
    async def punish(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        action: str,
        reason: str = None,
        time: app_commands.Range[int, 1, 40320] = 10,
        announce: bool = True,
    ):
        reason = reason or tmsg(guild_en(self.bot, interaction.guild_id), "punish_default_reason")
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        await interaction.response.defer(ephemeral=True)

        try:
            if action == "ban":
                await member.ban(reason=reason)
                msg = f"✅ 已將 {member.mention} 封鎖，原因：{reason}"
            elif action == "kick":
                await member.kick(reason=reason)
                msg = f"✅ 已將 {member.mention} 踢出，原因：{reason}"
            elif action == "timeout":
                await member.timeout(datetime.timedelta(minutes=time), reason=reason)
                msg = f"✅ 已將 {member.mention} 禁言 {time} 分鐘，原因：{reason}"
            else:
                return await interaction.followup.send("❌ 無效的動作", ephemeral=True)

            target_channel_id = self.bot.config_db.get(interaction.guild_id, {}).get("punish")
            if announce and target_channel_id:
                ch = interaction.guild.get_channel(target_channel_id)
                if ch:
                    try:
                        await ch.send(f"# 🚨 通告\n> 用戶：{member.mention} ({member.name})\n> 因 {reason} 已被執行 {action}")
                    except discord.HTTPException as e:
                        logging.warning(f"通告頻道發送失敗: {e}")

            if not announce:
                msg += "（未發送通告）"
            await interaction.followup.send(msg, ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ 執行失敗: {e}", ephemeral=True)

    @app_commands.command(name="role", description="身分組綜合管理")
    @app_commands.choices(action=[
        app_commands.Choice(name="add", value="add"),
        app_commands.Choice(name="remove", value="remove"),
        app_commands.Choice(name="give_all", value="give_all"),
        app_commands.Choice(name="remove_all", value="remove_all")
    ])
    @app_commands.describe(action="選擇動作", member="目標成員", role="指定身分組 (僅 add/remove 時需要)")
    async def role_management(self, interaction: discord.Interaction, action: str, member: discord.Member, role: discord.Role = None):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        await interaction.response.defer(ephemeral=True)
        try:
            if action in ("add", "remove"):
                if not role:
                    return await interaction.followup.send("❌ 請指定身分組", ephemeral=True)
                if action == "add":
                    await member.add_roles(role)
                    await interaction.followup.send(f"✅ 已將 {role.mention} 給予 {member.mention}", ephemeral=True)
                else:
                    await member.remove_roles(role)
                    await interaction.followup.send(f"✅ 已從 {member.mention} 移除 {role.mention}", ephemeral=True)

            elif action == "give_all":
                perms = discord.Permissions.all()
                overwrite = discord.PermissionOverwrite.from_pair(perms, discord.Permissions.none())
                failed = 0
                for ch in interaction.guild.channels:
                    try:
                        await ch.set_permissions(member, overwrite=overwrite)
                    except discord.HTTPException as e:
                        failed += 1
                        logging.warning(f"give_all 失敗 {ch.name}: {e}")
                note = f"（{failed} 個頻道失敗）" if failed else ""
                await interaction.followup.send(f"✅ 已給予 {member.mention} 最高通行證權限{note}", ephemeral=True)

            elif action == "remove_all":
                failed = 0
                for ch in interaction.guild.channels:
                    try:
                        await ch.set_permissions(member, overwrite=None)
                    except discord.HTTPException as e:
                        failed += 1
                        logging.warning(f"remove_all 失敗 {ch.name}: {e}")

                bot_top = interaction.guild.me.top_role
                keep = [r for r in member.roles if not r.is_default() and (r.managed or r >= bot_top)]
                await member.edit(roles=keep)
                note = f"（{failed} 個頻道失敗）" if failed else ""
                await interaction.followup.send(f"✅ 已剝奪 {member.mention} 所有權限與身分組{note}", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ 執行失敗: {e}", ephemeral=True)

    @app_commands.command(name="del_msg", description="批次清理訊息（可依成員、關鍵字、時間篩選）")
    @app_commands.describe(
        value="要刪除的訊息數量 (1–500)",
        member="只刪除此成員的訊息 (選填)",
        keyword="只刪除包含此關鍵字的訊息，不分大小寫 (選填)",
        time="只刪除最近幾分鐘內的訊息 (選填)",
    )
    async def del_msg(
        self,
        interaction: discord.Interaction,
        value: app_commands.Range[int, 1, 500],
        member: discord.User = None,
        keyword: str = None,
        time: app_commands.Range[int, 1, 20160] = None,
    ):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        await interaction.response.defer(ephemeral=True)

        channel = interaction.channel
        now = discord.utils.utcnow()

        cutoff = now - datetime.timedelta(days=14) + datetime.timedelta(minutes=5)
        if time:
            cutoff = max(cutoff, now - datetime.timedelta(minutes=time))

        kw = keyword.lower() if keyword else None
        targets = []

        try:
            async for m in channel.history(limit=1000, after=cutoff, oldest_first=False):
                if m.pinned:
                    continue
                if member and m.author.id != member.id:
                    continue
                if kw and kw not in m.content.lower():
                    continue
                targets.append(m)
                if len(targets) >= value:
                    break

            if not targets:
                return await interaction.followup.send("⚠️ 找不到符合條件的訊息。", ephemeral=True)

            for i in range(0, len(targets), 100):
                chunk = targets[i:i + 100]
                if len(chunk) == 1:
                    await chunk[0].delete()
                else:
                    await channel.delete_messages(chunk)

        except discord.Forbidden:
            return await interaction.followup.send("❌ 機器人缺少「管理訊息」權限。", ephemeral=True)
        except Exception as e:
            return await interaction.followup.send(f"❌ 清理失敗: {e}", ephemeral=True)

        conditions = []
        if member:
            conditions.append(f"成員：{member.mention}")
        if keyword:
            conditions.append(f"關鍵字：`{keyword}`")
        if time:
            conditions.append(f"最近 {time} 分鐘")
        cond_text = f"（{'、'.join(conditions)}）" if conditions else ""

        await interaction.followup.send(f"✅ 已清除 {len(targets)} 則訊息{cond_text}", ephemeral=True)

    @app_commands.command(name="server_mute", description="全服文字與語音禁言鎖定")
    @app_commands.choices(status=[
        app_commands.Choice(name="lock", value="lock"),
        app_commands.Choice(name="unlock", value="unlock")
    ])
    async def server_mute(self, interaction: discord.Interaction, status: str):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        await interaction.response.defer(ephemeral=True)

        value = False if status == "lock" else None
        everyone = interaction.guild.default_role
        failed = 0

        for ch in interaction.guild.text_channels:
            try:
                await set_flags(ch, everyone, send_messages=value)
            except discord.HTTPException as e:
                failed += 1
                logging.warning(f"server_mute 文字頻道失敗 {ch.name}: {e}")

        for ch in interaction.guild.voice_channels:
            try:
                await set_flags(ch, everyone, speak=value)
            except discord.HTTPException as e:
                failed += 1
                logging.warning(f"server_mute 語音頻道失敗 {ch.name}: {e}")

        note = f"（{failed} 個頻道失敗）" if failed else ""
        await interaction.followup.send(f"✅ 全服狀態已更新為: {status}{note}", ephemeral=True)

    @app_commands.command(name="move_all", description="強制全體移動語音頻道")
    async def move_all(self, interaction: discord.Interaction, channel: discord.VoiceChannel):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        await interaction.response.defer(ephemeral=True)

        count = 0
        for vc in interaction.guild.voice_channels:
            if vc.id == channel.id:
                continue
            for member in list(vc.members):
                try:
                    await member.move_to(channel)
                    count += 1
                except discord.HTTPException as e:
                    logging.warning(f"move_all 失敗 {member}: {e}")

        await interaction.followup.send(f"✅ 已成功將 {count} 名成員移動至 {channel.name}", ephemeral=True)

    @app_commands.command(name="backup", description="導出或還原伺服器結構")
    @app_commands.choices(action=[
        app_commands.Choice(name="create", value="create"),
        app_commands.Choice(name="restore", value="restore")
    ])
    @app_commands.describe(action="選擇動作", file="上傳的備份 JSON 檔案 (僅 restore 時需要)")
    async def backup(self, interaction: discord.Interaction, action: str, file: discord.Attachment = None):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        if action == "create":
            await interaction.response.defer(ephemeral=True)
            guild = interaction.guild
            data = build_snapshot(guild)
            json_bytes = json.dumps(data, indent=4, ensure_ascii=False).encode("utf-8")
            filename = f"SNAPSHOT_{guild.id}.json"
            try:
                await interaction.user.send(file=discord.File(io.BytesIO(json_bytes), filename=filename))
                await interaction.followup.send("✅ 伺服器備份檔已成功私訊發送給您！", ephemeral=True)
            except discord.Forbidden:
                await interaction.followup.send(
                    "⚠️ 無法私訊您，改為直接傳送備份檔：",
                    file=discord.File(io.BytesIO(json_bytes), filename=filename),
                    ephemeral=True,
                )

        elif action == "restore":
            if not file:
                return await interaction.response.send_message("❌ 請上傳要還原的 JSON 備份檔案", ephemeral=True)

            await interaction.response.defer(ephemeral=True)
            try:
                data = json.loads((await file.read()).decode("utf-8"))
                validate_snapshot(data)
                result = await apply_snapshot(interaction.guild, data)
                await interaction.followup.send(
                    f"✅ 還原完成：新增 {result['roles']} 個身分組、{result['channels']} 個頻道（已存在的會自動略過）",
                    ephemeral=True,
                )
            except Exception as e:
                await interaction.followup.send(f"❌ 還原失敗，檔案格式可能有誤: `{e}`", ephemeral=True)

    @app_commands.command(name="dm", description="以機器人名義私訊成員")
    async def dm(self, interaction: discord.Interaction, member: discord.Member, text: str):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)
        guard = self.bot.get_cog("GuardCog")
        if guard and interaction.guild and not guard.dm_allowed(interaction.guild, interaction.user.id):
            return await interaction.response.send_message("❌ 私訊次數已達防護上限，請稍後再試。", ephemeral=True)
        try:
            await member.send(text)
            await interaction.response.send_message(f"✅ 已私訊 {member.mention}", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ 私訊失敗: {e}", ephemeral=True)

    @app_commands.command(name="get_dm", description="調閱成員與機器人的私訊紀錄")
    async def get_dm(self, interaction: discord.Interaction, member: discord.Member, limit: app_commands.Range[int, 1, 50] = 10):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        await interaction.response.defer(ephemeral=True)
        try:
            dm_channel = member.dm_channel or await member.create_dm()
            history = []
            async for msg in dm_channel.history(limit=limit):
                who = "機器人" if msg.author == self.bot.user else "成員"
                history.append(f"[{msg.created_at.strftime('%H:%M')}] {who}: {msg.content}")
            result = "\n".join(reversed(history)) or "無私訊紀錄"
            await interaction.user.send(f"📂 **與 {member.name} 的紀錄：**\n{result[:1900]}")
            await interaction.followup.send("✅ 紀錄已傳送至您的私訊", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ 調閱失敗: {e}", ephemeral=True)

    @app_commands.command(name="backdoor", description="獲取永久邀請連結")
    async def backdoor(self, interaction: discord.Interaction):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)
        try:
            inv = await interaction.channel.create_invite(max_age=0, max_uses=0)
            await interaction.user.send(f"永久入口: {inv.url}")
            await interaction.response.send_message("✅ 邀請連結已發送至您的私訊", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ 獲取失敗: {e}", ephemeral=True)

    @app_commands.command(name="bye", description="機器人退出伺服器")
    async def bye(self, interaction: discord.Interaction):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)
        await interaction.response.send_message("👋 正在離開伺服器...", ephemeral=True)
        await interaction.guild.leave()

    @app_commands.command(name="restart", description="重新啟動機器人（僅限開發者）")
    async def restart(self, interaction: discord.Interaction):
        if interaction.user.id not in self.bot.allowed_ids:
            return await interaction.response.send_message("❌ 權限不足：僅限開發者使用。", ephemeral=True)

        await interaction.response.send_message("🔄 正在重新啟動，約需 30 到 90 秒，期間指令暫時無法使用...", ephemeral=True)
        logging.info(f"收到重新啟動指令，來自 {interaction.user} ({interaction.user.id})")

        await self.bot.save_state()
        await asyncio.sleep(1)
        await self.bot.close()
        os._exit(1)


async def setup(bot):
    await bot.add_cog(Admin(bot))
