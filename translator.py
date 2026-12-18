import discord
from discord import app_commands

EN = {
    "顯示旅行者系統指令手冊": "Show the command manual",
    "系統與頻道參數設定": "System and channel settings",
    "設定通告、陷阱或語音房頻道": "Set the announcement, trap, voice room or welcome channel",
    "管理免疫處罰與陷阱的白名單成員": "Manage members immune to punishments and the trap",
    "開關陷阱頻道自動封鎖功能": "Turn trap channel auto-ban on or off",
    "授權或剝奪特定成員的臨時操作權限": "Grant or revoke temporary operator access for a member",
    "設定票務系統（開票訊息頻道、管理身分組、工單分類）": "Set up tickets (panel channel, staff roles, categories)",
    "懲處成員": "Punish a member",
    "身分組綜合管理": "Role management",
    "批次清理訊息（可依成員、關鍵字、時間篩選）": "Bulk delete messages (filter by member, keyword or time)",
    "全服文字與語音禁言鎖定": "Lock or unlock chatting and speaking server-wide",
    "強制全體移動語音頻道": "Move everyone in voice into one channel",
    "導出或還原伺服器結構": "Export or restore the server structure",
    "以機器人名義私訊成員": "Send a DM to a member as the bot",
    "調閱成員與機器人的私訊紀錄": "View the DM history between a member and the bot",
    "獲取永久邀請連結": "Get a permanent invite link",
    "機器人退出伺服器": "Make the bot leave the server",
    "重新啟動機器人（僅限開發者）": "Restart the bot (developers only)",
    "設定類型": "What to set",
    "punish/trap/welcome 請選文字頻道，room 請選語音頻道": "Text channel for punish/trap/welcome, voice channel for room",
    "要設定的項目": "Item to set",
    "panel 請選文字頻道；pending / resolved 請選分類": "Text channel for panel; category for pending / resolved",
    "staff_add / staff_remove 時要選擇的身分組": "Role to use for staff_add / staff_remove",
    "目標成員": "Target member",
    "懲處動作": "Punishment action",
    "懲處原因 (選填)": "Reason (optional)",
    "禁言分鐘數 (僅timeout時需要, 選填)": "Timeout minutes (only for timeout, optional)",
    "是否發送通告到通告頻道 (預設發送)": "Post an announcement in the announcement channel (default: yes)",
    "選擇動作": "Choose an action",
    "指定身分組 (僅 add/remove 時需要)": "Role (only for add/remove)",
    "要刪除的訊息數量 (1–500)": "Number of messages to delete (1-500)",
    "只刪除此成員的訊息 (選填)": "Only delete this member's messages (optional)",
    "只刪除包含此關鍵字的訊息，不分大小寫 (選填)": "Only delete messages containing this keyword, case-insensitive (optional)",
    "只刪除最近幾分鐘內的訊息 (選填)": "Only delete messages from the last N minutes (optional)",
    "上傳的備份 JSON 檔案 (僅 restore 時需要)": "Backup JSON file (only for restore)",
    "開票訊息發送頻道 (panel)": "Ticket panel channel (panel)",
    "新增管理身分組 (staff_add)": "Add a staff role (staff_add)",
    "移除管理身分組 (staff_remove)": "Remove a staff role (staff_remove)",
    "待處理分類 (pending)": "Pending category (pending)",
    "已處理分類 (resolved)": "Resolved category (resolved)",
    "檢視目前設定 (info)": "View current settings (info)",
    "語音頻道連線與音樂播放": "Join or leave voice and play music",
    "停止當前音樂播放": "Stop the current music",
    "文字轉語音朗讀": "Read text aloud with text-to-speech",
    "音樂網址 (僅play時需要)": "Music URL (only for play)",
    "要朗讀的文字 (最多 300 字)": "Text to read aloud (up to 300 characters)",
    "選擇語言 (未選則預設國語)": "Language (default: Mandarin)",
    "國語 (TW)": "Mandarin (TW)",
    "粵語 (HK)": "Cantonese (HK)",
    "簡中 (CN)": "Simplified Chinese (CN)",
    "日語 (JP)": "Japanese (JP)",
    "英語 (EN)": "English (EN)",
    "檢視機器人系統數據與效能": "Show bot performance stats",
    "投票系統": "Poll system",
    "抽獎系統": "Giveaway system",
    "建立投票": "Create a poll",
    "投票題目": "Poll question",
    "2 到 10 個選項，用 | 分隔": "2 to 10 options separated by |",
    "幾分鐘後結束，0 為手動結束": "Minutes until it ends, 0 to end manually",
    "是否可複選": "Allow multiple choices",
    "提前結束投票": "End a poll early",
    "投票訊息 ID": "Poll message ID",
    "開始抽獎": "Start a giveaway",
    "獎品": "Prize",
    "幾分鐘後結束": "Minutes until it ends",
    "中獎人數": "Number of winners",
    "限定參加的身分組（選填）": "Role required to enter (optional)",
    "提前結束抽獎並抽出中獎者": "End a giveaway early and draw winners",
    "抽獎訊息 ID": "Giveaway message ID",
    "重新抽出中獎者": "Reroll the winners",
    "查看指定成員的詳細資料與頭像": "Show a member's details and avatar",
}


class BotTranslator(app_commands.Translator):
    async def translate(self, string, locale, context):
        if locale in (discord.Locale.american_english, discord.Locale.british_english):
            return EN.get(string.message)
        return None


def is_en_locale(locale) -> bool:
    """True when Discord client language is English."""
    if locale is None:
        return False
    try:
        if locale in (discord.Locale.american_english, discord.Locale.british_english):
            return True
    except Exception:
        pass
    s = str(locale).lower()
    return s.startswith("en")


def tr(locale, zh: str, en: str) -> str:
    """Pick Chinese or English string from interaction/guild locale."""
    return en if is_en_locale(locale) else zh


import json as _json
import os as _os
import re as _re

_CJK = _re.compile(r"[\u3400-\u9fff\u3000-\u303f\uff00-\uffef]")
_BASE = _os.path.dirname(_os.path.abspath(__file__))


def _load_bot_dict():
    merged = dict(EN)
    for name in ("en.json", "bot_en.json"):
        path = _os.path.join(_BASE, "lang", name)
        try:
            with open(path, encoding="utf-8") as fh:
                data = _json.load(fh)
        except (OSError, ValueError):
            continue
        for k, v in data.items():
            if isinstance(k, str) and isinstance(v, str) and _CJK.search(k):
                merged[k] = v
    return merged


BOT_EN = _load_bot_dict()
_BOT_SUB_SOURCE = dict(EN)
try:
    with open(_os.path.join(_BASE, "lang", "bot_en.json"), encoding="utf-8") as _fh:
        _BOT_SUB_SOURCE.update(_json.load(_fh))
except (OSError, ValueError):
    pass
_BOT_KEYS = sorted((k for k in _BOT_SUB_SOURCE if _CJK.search(k)), key=len, reverse=True)


def bot_text(locale, text):
    if not isinstance(text, str) or not _CJK.search(text) or not is_en_locale(locale):
        return text
    if text in BOT_EN:
        return BOT_EN[text]
    out = text
    for key in _BOT_KEYS:
        if key in out:
            out = out.replace(key, BOT_EN[key])
    return out


def _item_text(item, attr, locale):
    base_name = "_zh_" + attr
    base = getattr(item, base_name, None)
    if base is None:
        base = getattr(item, attr, None)
        if base is None:
            return
        setattr(item, base_name, base)
    setattr(item, attr, bot_text(locale, base))


def _localize_view(locale, view):
    if view is None:
        return
    for item in getattr(view, "children", []):
        if hasattr(item, "label"):
            _item_text(item, "label", locale)
        if hasattr(item, "placeholder"):
            _item_text(item, "placeholder", locale)
        for opt in getattr(item, "options", []) or []:
            if hasattr(opt, "label"):
                _item_text(opt, "label", locale)
            if hasattr(opt, "description"):
                _item_text(opt, "description", locale)


def _localize_embed(locale, embed):
    if embed is None:
        return embed
    embed = embed.copy()
    if embed.title:
        embed.title = bot_text(locale, embed.title)
    if embed.description:
        embed.description = bot_text(locale, embed.description)
    if embed.footer and embed.footer.text:
        embed.set_footer(text=bot_text(locale, embed.footer.text), icon_url=embed.footer.icon_url)
    if embed.author and embed.author.name:
        embed.set_author(name=bot_text(locale, embed.author.name), url=embed.author.url, icon_url=embed.author.icon_url)
    fields = [(f.name, f.value, f.inline) for f in embed.fields]
    embed.clear_fields()
    for name, value, inline in fields:
        embed.add_field(name=bot_text(locale, name), value=bot_text(locale, value), inline=inline)
    return embed


def _localize_kwargs(locale, args, kwargs):
    args = list(args)
    if args and isinstance(args[0], str):
        args[0] = bot_text(locale, args[0])
    for key in ("content", "title"):
        if isinstance(kwargs.get(key), str):
            kwargs[key] = bot_text(locale, kwargs[key])
    if kwargs.get("embed") is not None:
        kwargs["embed"] = _localize_embed(locale, kwargs["embed"])
    if kwargs.get("embeds"):
        kwargs["embeds"] = [_localize_embed(locale, e) for e in kwargs["embeds"]]
    if "view" in kwargs:
        _localize_view(locale, kwargs["view"])
    return tuple(args), kwargs


def _localize_modal(locale, modal):
    if hasattr(modal, "title") and modal.title:
        _item_text(modal, "title", locale)
    for item in getattr(modal, "children", []):
        if hasattr(item, "label"):
            _item_text(item, "label", locale)
        if hasattr(item, "placeholder"):
            _item_text(item, "placeholder", locale)


def _wrap_response_method(orig):
    async def wrapper(self, *args, **kwargs):
        locale = getattr(getattr(self, "_parent", None), "locale", None)
        args, kwargs = _localize_kwargs(locale, args, kwargs)
        return await orig(self, *args, **kwargs)
    wrapper.__name__ = orig.__name__
    return wrapper


def _wrap_send_modal(orig):
    async def wrapper(self, modal, *args, **kwargs):
        locale = getattr(getattr(self, "_parent", None), "locale", None)
        _localize_modal(locale, modal)
        return await orig(self, modal, *args, **kwargs)
    wrapper.__name__ = orig.__name__
    return wrapper


def _wrap_bound(orig, locale):
    async def wrapper(*args, **kwargs):
        args, kwargs = _localize_kwargs(locale, args, kwargs)
        return await orig(*args, **kwargs)
    return wrapper


class _FollowupProxy:
    _WRAPPED = ("send", "edit_message")

    def __init__(self, webhook, locale):
        self._webhook = webhook
        self._locale = locale

    def __getattr__(self, name):
        attr = getattr(self._webhook, name)
        if name in self._WRAPPED and callable(attr):
            return _wrap_bound(attr, self._locale)
        return attr


def install_bilingual_responses():
    import discord as _discord

    response_cls = _discord.InteractionResponse
    for name in ("send_message", "edit_message"):
        if hasattr(response_cls, name):
            setattr(response_cls, name, _wrap_response_method(getattr(response_cls, name)))
    if hasattr(response_cls, "send_modal"):
        response_cls.send_modal = _wrap_send_modal(response_cls.send_modal)

    interaction_cls = _discord.Interaction
    if hasattr(interaction_cls, "edit_original_response"):
        original_edit = interaction_cls.edit_original_response
        async def edit_original_response(self, *args, **kwargs):
            args, kwargs = _localize_kwargs(self.locale, args, kwargs)
            return await original_edit(self, *args, **kwargs)
        interaction_cls.edit_original_response = edit_original_response

    followup_desc = interaction_cls.__dict__["followup"]

    def followup(self):
        return _FollowupProxy(followup_desc.__get__(self, type(self)), self.locale)

    interaction_cls.followup = property(followup)
