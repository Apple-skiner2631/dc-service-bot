import discord

CORE_PERMISSIONS = (
    "manage_channels", "manage_roles", "manage_messages", "send_messages", "embed_links",
    "read_message_history", "ban_members", "kick_members", "moderate_members",
    "move_members", "connect", "create_instant_invite", "view_audit_log",
)

LABELS = {
    "view_channel": ("檢視頻道", "View Channel"),
    "manage_channels": ("管理頻道", "Manage Channels"),
    "manage_roles": ("管理身分組", "Manage Roles"),
    "manage_messages": ("管理訊息", "Manage Messages"),
    "send_messages": ("發送訊息", "Send Messages"),
    "embed_links": ("嵌入連結", "Embed Links"),
    "read_message_history": ("讀取訊息歷史", "Read Message History"),
    "ban_members": ("封鎖成員", "Ban Members"),
    "kick_members": ("踢出成員", "Kick Members"),
    "moderate_members": ("禁言成員", "Moderate Members"),
    "move_members": ("移動成員", "Move Members"),
    "connect": ("連線", "Connect"),
    "create_instant_invite": ("建立邀請", "Create Invite"),
    "view_audit_log": ("檢視稽核日誌", "View Audit Log"),
}


def missing_guild(guild, names):
    if not guild or not guild.me:
        return list(names)
    perms = guild.me.guild_permissions
    return [n for n in names if not getattr(perms, n, False)]


def missing_channel(channel, names):
    if not channel or not channel.guild or not channel.guild.me:
        return list(names)
    perms = channel.permissions_for(channel.guild.me)
    return [n for n in names if not getattr(perms, n, False)]


def label(name, en):
    zh, english = LABELS.get(name, (name, name))
    return english if en else zh


def describe(names, en):
    labels = [label(n, en) for n in names]
    if en:
        return "Missing permissions: " + ", ".join(labels)
    return "缺少權限：" + "、".join(labels)


def sentence(names, en, where=""):
    if en:
        scope = f" in {where}" if where else ""
        return f"❌ The bot is missing permissions{scope}: " + ", ".join(label(n, True) for n in names) + "."
    scope = f"（{where}）" if where else ""
    return f"❌ 機器人缺少權限{scope}：" + "、".join(label(n, False) for n in names) + "。"
