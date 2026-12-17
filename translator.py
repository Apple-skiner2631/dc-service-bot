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
