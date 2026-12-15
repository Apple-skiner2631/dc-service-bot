import asyncio
import datetime
import io
import json
import logging
import os
from typing import Union

import discord
from discord import app_commands
from discord.ext import commands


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
                    for e in m.embeds[:3]:
                        embeds.append({
                            "title": e.title,
                            "description": e.description,
                            "url": e.url,
                            "color": e.color.value if e.color else None,
                        })
                    msgs.append({
                        "id": m.id,
                        "author": str(m.author),
                        "author_id": m.author.id,
                        "content": (m.content or "")[:2000],
                        "ts": int(m.created_at.timestamp()),
                        "embeds": embeds,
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

    @app_commands.command(name="help", description="顯示旅行者系統指令手冊")
    async def help_msg(self, interaction: discord.Interaction):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足：僅限開發者或伺服器擁有者使用。", ephemeral=True)

        VERSION_ID = "v2.7"
        embed = discord.Embed(
            title="🧳 旅行者系統 - 指令完整手冊",
            description=f"實例編號：`{VERSION_ID}`\n此表僅授權人員可見。",
            color=0x2b2d31
        )
        embed.add_field(
            name="🛡️ 基礎管理與設定",
            value=(
                "`/set` - 設定通告、陷阱、語音房、票務系統、白名單與自動封鎖\n"
                "`/punish` - 懲處成員 (member / action / reason / time)\n"
                "`/role` - 身分組綜合管理 (給予/移除/清除全部)\n"
                "`/del_msg` - 批次清理訊息 (value / member / keyword / time)\n"
                "`/server_mute` - 全服鎖定/解鎖發言\n"
                "`/move_all` - 強制全體移動語音\n"
            ),
            inline=False
        )
        embed.add_field(
            name="🛠️ 進階工具與資料",
            value=(
                "`/test` - 檢視機器人系統數據與效能\n"
                "`/whois` - 查看指定成員的詳細資料與頭像\n"
                "`/backup` - 導出或還原伺服器結構\n"
                "`/dm` - 以機器人名義私訊成員\n"
                "`/get_dm` - 調閱成員私訊紀錄\n"
                "`/backdoor` - 獲取永久邀請連結\n"
                "`/bye` - 機器人退出伺服器\n"
                "`/restart` - 重新啟動機器人 (僅限開發者)\n"
            ),
            inline=False
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    set_group = app_commands.Group(name="set", description="系統與頻道參數設定", guild_only=True)

    @set_group.command(name="channel", description="設定通告、陷阱或語音房頻道")
    @app_commands.choices(type=[
        app_commands.Choice(name="punish", value="punish"),
        app_commands.Choice(name="trap", value="trap"),
        app_commands.Choice(name="room", value="room"),
        app_commands.Choice(name="welcome", value="welcome")
    ])
    @app_commands.describe(type="設定類型", channel="punish/trap/welcome 請選文字頻道，room 請選語音頻道")
    async def set_channel(self, interaction: discord.Interaction, type: str, channel: Union[discord.TextChannel, discord.VoiceChannel]):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        if type == "room" and not isinstance(channel, discord.VoiceChannel):
            return await interaction.response.send_message("❌ room 必須選擇「語音頻道」。", ephemeral=True)
        if type in ("punish", "trap", "welcome") and not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(f"❌ {type} 必須選擇「文字頻道」。", ephemeral=True)

        self.bot.config_db.setdefault(interaction.guild_id, {})[type] = channel.id
        await self.bot.save_state()
        await interaction.response.send_message(f"✅ 已成功將 {type} 頻道設定為：{channel.mention}", ephemeral=True)

    @set_group.command(name="whitelist", description="管理免疫處罰與陷阱的白名單成員")
    @app_commands.choices(action=[
        app_commands.Choice(name="add", value="add"),
        app_commands.Choice(name="remove", value="remove")
    ])
    async def set_whitelist(self, interaction: discord.Interaction, action: str, member: discord.Member):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        whitelist = self.bot.whitelist_db.setdefault(interaction.guild_id, [])

        if action == "add":
            if member.id not in whitelist:
                whitelist.append(member.id)
            await self.bot.save_state()
            await interaction.response.send_message(f"✅ 已將 {member.mention} 加入白名單", ephemeral=True)
        elif action == "remove":
            if member.id in whitelist:
                whitelist.remove(member.id)
            await self.bot.save_state()
            await interaction.response.send_message(f"✅ 已將 {member.mention} 移除白名單", ephemeral=True)

    @set_group.command(name="autoban", description="開關陷阱頻道自動封鎖功能")
    @app_commands.choices(status=[
        app_commands.Choice(name="on", value="on"),
        app_commands.Choice(name="off", value="off")
    ])
    async def set_autoban(self, interaction: discord.Interaction, status: str):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        self.bot.autoban_db[interaction.guild_id] = (status == "on")
        await self.bot.save_state()
        await interaction.response.send_message(f"✅ 自動封鎖功能已切換為: {status}", ephemeral=True)

    @set_group.command(name="op_access", description="授權或剝奪特定成員的臨時操作權限")
    @app_commands.choices(action=[
        app_commands.Choice(name="add", value="add"),
        app_commands.Choice(name="remove", value="remove")
    ])
    async def set_op_access(self, interaction: discord.Interaction, action: str, member: discord.Member):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        op_list = self.bot.op_access_db.setdefault(interaction.guild_id, [])

        if action == "add":
            if member.id not in op_list:
                op_list.append(member.id)
            await self.bot.save_state()
            await interaction.response.send_message(f"✅ 已授與 {member.mention} 臨時操作權限", ephemeral=True)
        elif action == "remove":
            if member.id in op_list:
                op_list.remove(member.id)
            await self.bot.save_state()
            await interaction.response.send_message(f"✅ 已剝奪 {member.mention} 的臨時操作權限", ephemeral=True)

    @set_group.command(name="ticket", description="設定票務系統（開票訊息頻道、管理身分組、工單分類）")
    @app_commands.choices(type=[
        app_commands.Choice(name="開票訊息發送頻道 (panel)", value="panel"),
        app_commands.Choice(name="新增管理身分組 (staff_add)", value="staff_add"),
        app_commands.Choice(name="移除管理身分組 (staff_remove)", value="staff_remove"),
        app_commands.Choice(name="待處理分類 (pending)", value="pending"),
        app_commands.Choice(name="已處理分類 (resolved)", value="resolved"),
        app_commands.Choice(name="檢視目前設定 (info)", value="info"),
    ])
    @app_commands.describe(
        type="要設定的項目",
        channel="panel 請選文字頻道；pending / resolved 請選分類",
        role="staff_add / staff_remove 時要選擇的身分組",
    )
    async def set_ticket(
        self,
        interaction: discord.Interaction,
        type: str,
        channel: Union[discord.TextChannel, discord.CategoryChannel] = None,
        role: discord.Role = None,
    ):
        if not self.is_allowed(interaction):
            return await interaction.response.send_message("❌ 權限不足。", ephemeral=True)

        await interaction.response.defer(ephemeral=True)

        guild = interaction.guild
        config = self.bot.config_db.setdefault(interaction.guild_id, {})

        if type == "info":
            panel_id = config.get("ticket_panel")
            pending_id = config.get("ticket_pending")
            resolved_id = config.get("ticket_resolved")
            staff_ids = config.get("ticket_staff", [])
            staff_text = "、".join(f"<@&{rid}>" for rid in staff_ids) if staff_ids else "未設定"
            text = (
                "🎫 **票務系統目前設定**\n"
                f"• 開票訊息頻道：{f'<#{panel_id}>' if panel_id else '未設定'}\n"
                f"• 待處理分類：{f'<#{pending_id}>' if pending_id else '未設定'}\n"
                f"• 已處理分類：{f'<#{resolved_id}>' if resolved_id else '未設定'}\n"
                f"• 管理身分組：{staff_text}"
            )
            return await interaction.followup.send(text, ephemeral=True)

        if type == "panel":
            if not isinstance(channel, discord.TextChannel):
                return await interaction.followup.send("❌ panel 必須選擇「文字頻道」。", ephemeral=True)
            config["ticket_panel"] = channel.id
            await self.bot.save_state()

            cog = self.bot.get_cog("TicketCog")
            if not cog:
                return await interaction.followup.send(f"✅ 已儲存開票訊息頻道：{channel.mention}，但票務模組未載入，請重新啟動機器人。", ephemeral=True)
            try:
                await cog.send_panel(channel, force=True)
            except discord.HTTPException as e:
                return await interaction.followup.send(f"⚠️ 已儲存設定，但發送開票訊息失敗（請確認機器人有該頻道的發送訊息與讀取歷史權限）: {e}", ephemeral=True)

            missing = [name for key, name in (("ticket_pending", "待處理分類"), ("ticket_resolved", "已處理分類")) if not config.get(key)]
            note = f"\n⚠️ 尚未設定：{'、'.join(missing)}，使用者開票前請先設定。" if missing else ""
            return await interaction.followup.send(f"✅ 已將開票訊息發送到 {channel.mention}{note}", ephemeral=True)

        if type in ("pending", "resolved"):
            if not isinstance(channel, discord.CategoryChannel):
                return await interaction.followup.send(f"❌ {type} 必須選擇「分類」。", ephemeral=True)
            config[f"ticket_{type}"] = channel.id
            await self.bot.save_state()
            label = "待處理" if type == "pending" else "已處理"
            return await interaction.followup.send(f"✅ 已將{label}分類設定為：{channel.mention}", ephemeral=True)

        if type in ("staff_add", "staff_remove"):
            if not role:
                return await interaction.followup.send("❌ 請指定身分組。", ephemeral=True)
            staff_list = config.setdefault("ticket_staff", [])
            if type == "staff_add":
                if role.id not in staff_list:
                    staff_list.append(role.id)
                await self.bot.save_state()
                return await interaction.followup.send(f"✅ 已將 {role.mention} 加入票務管理身分組", ephemeral=True)
            if role.id in staff_list:
                staff_list.remove(role.id)
            await self.bot.save_state()
            return await interaction.followup.send(f"✅ 已將 {role.mention} 移出票務管理身分組", ephemeral=True)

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
        reason: str = "因違反相關規定",
        time: app_commands.Range[int, 1, 40320] = 10,
        announce: bool = True,
    ):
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
                await ch.set_permissions(everyone, send_messages=value)
            except discord.HTTPException as e:
                failed += 1
                logging.warning(f"server_mute 文字頻道失敗 {ch.name}: {e}")

        for ch in interaction.guild.voice_channels:
            try:
                await ch.set_permissions(everyone, speak=value)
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
