import sys

print(f"BOOT 1: Python 已啟動 {sys.version.split()[0]}", flush=True)

import os
import io
import json
import asyncio
import faulthandler
import importlib.metadata
import importlib.util
import logging
import shutil
from threading import Thread

import aiohttp
import psutil

print("BOOT 2: 標準函式庫匯入完成", flush=True)

from flask import Flask, send_from_directory, request
import discord
from discord import app_commands
from discord.ext import commands

from translator import BotTranslator, install_bilingual_responses
from dashboard import register_dashboard

print(f"BOOT 3: flask 與 discord.py {discord.__version__} 匯入完成", flush=True)

faulthandler.enable()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logging.info(f"main.py 開始執行，目前記憶體 {psutil.Process().memory_info().rss // (1024 * 1024)} MB")

app = Flask(__name__)


@app.route("/")
def home():
    return send_from_directory(os.path.join(app.root_path, "templates"), "index.html", max_age=0)


@app.route("/health")
def health():
    return {"ok": True, "status": "up"}, 200


@app.route("/lang/<path:name>")
def lang_file(name):
    return send_from_directory(os.path.join(app.root_path, "lang"), name, max_age=0)


@app.route("/terms")
@app.route("/privacy")
def legal_static():
    kind = "terms" if request.path.rstrip("/").endswith("terms") else "privacy"
    requested = request.args.get("lang")
    cookie_lang = request.cookies.get("sc_lang")
    header = (request.headers.get("Accept-Language") or "").lower()
    browser_lang = "zh" if header.startswith("zh") or ",zh" in header or ";zh" in header else "en"
    lang = requested or cookie_lang or browser_lang
    if lang not in ("zh", "en"):
        lang = "zh"
    other_path = "/privacy" if kind == "terms" else "/terms"
    if lang == "en":
        title = "Terms of Service" if kind == "terms" else "Privacy Policy"
        other_label = "Privacy Policy" if kind == "terms" else "Terms of Service"
        badge = "LEGAL"
        updated = "Last updated: December 15, 2026 · Server.cat"
        home, login, switch = "Home", "Log in with Discord", "中文"
        switch_lang = "zh"
        copy = "Copyright © 2026 Server.cat. All rights reserved."
        if kind == "terms":
            sections = [
                ("1. Acceptance", "By using Server.cat (the Discord bot and web dashboard), you agree to these Terms. If you do not agree, stop using the service and remove the bot from your servers."),
                ("2. Service", "We provide server management features such as welcome messages, role menus, tickets, voice rooms, giveaways, polls, music/TTS, moderation, backup and scheduling. Features may change over time."),
                ("3. Accounts & access", "Dashboard login uses Discord OAuth. Only the server owner, the service developers, and granted operators may change that server's settings. You are responsible for actions taken under your access."),
                ("4. Acceptable use", "Do not use the service for illegal activity, harassment, spam, circumventing Discord's rules, or harming other communities. We may limit or terminate access when reasonably necessary."),
                ("5. Backups", "Backups are created only when you trigger them or schedule them. Restore is additive (does not overwrite), but may fail due to permissions, rate limits or incomplete data. Keep your own records of important settings."),
                ("6. Third parties", "The service depends on Discord and hosting providers. Outages or policy changes outside our control may affect availability."),
                ("7. Disclaimer", "The service is provided as is. To the fullest extent permitted by law, we disclaim liability for indirect or consequential damages arising from use or inability to use the service."),
                ("8. Changes", "We may update these Terms and post the new date on this page. Continued use means you accept the updated Terms."),
                ("9. Contact", "For questions about these Terms, contact us via the official support Discord server."),
            ]
        else:
            sections = [
                ("1. What we collect", "With your authorization we may process Discord user IDs and display names, servers you can manage, channel/role/settings data needed for features, content you enter in the dashboard, and operational logs."),
                ("2. What we do not collect", "Login does not require reading your DMs. We never ask for your Discord password."),
                ("3. How we use data", "Data is used to provide and improve the service, run automations you configure, security/abuse prevention, and to comply with law."),
                ("4. Storage", "Settings are stored in the service's configured storage. Logs may be kept briefly for debugging. You can remove the bot, clear settings, or contact us to stop processing."),
                ("5. Sharing", "We do not sell personal data. We only use infrastructure providers as needed to run the service, or disclose when required by law."),
                ("6. Security", "We use reasonable safeguards, but no transmission or storage method is 100% secure."),
                ("7. Children", "The service is intended for server administrators, not for children. Contact us if you believe a minor's data was processed improperly."),
                ("8. Your rights", "You may request access or correction of settings data related to you, or stop using the service. Some requests may be limited by the Discord platform."),
                ("9. Changes & contact", "Policy updates are dated on this page. Privacy questions can be sent through the official support channels."),
            ]
    else:
        title = "服務條款" if kind == "terms" else "隱私權政策"
        other_label = "隱私權政策" if kind == "terms" else "服務條款"
        badge = "法律文件"
        updated = "最後更新：2026 年 12 月 15 日 · Server.cat"
        home, login, switch = "首頁", "用 Discord 登入", "EN"
        switch_lang = "en"
        copy = "Copyright © 2026 Server.cat 保留一切權利。"
        if kind == "terms":
            sections = [
                ("1. 接受條款", "使用 Server.cat（含 Discord 機器人與網頁控制台）即表示你同意本服務條款。若不同意，請停止使用並將機器人移出你的伺服器。"),
                ("2. 服務內容", "本服務提供歡迎訊息、身分組領取、票務、語音包廂、抽獎與投票、音樂與朗讀、成員管理、備份與還原、排程等功能。內容可能隨版本更新。"),
                ("3. 帳號與授權", "需透過 Discord OAuth 登入。僅伺服器擁有者、開發者與被授權操作人員可變更該伺服器設定。你應對以你名義進行的操作負責。"),
                ("4. 合理使用", "不得用於違法、侵權、騷擾、濫發、規避 Discord 條款或破壞他人伺服器。我們得在合理判斷下限制或終止服務。"),
                ("5. 資料與備份", "備份僅在你操作或排程時產生。還原採只新增不覆蓋原則，仍可能因權限、速率限制或資料不完整而失敗，請自行保留重要設定。"),
                ("6. 第三方", "本服務依賴 Discord 與雲端主機等第三方，其中斷或政策變更可能影響可用性。"),
                ("7. 免責", "本服務按現況提供。在法律允許範圍內，我們不對間接或衍生損害負責。"),
                ("8. 變更", "我們得更新本條款並於本頁公布日期。繼續使用即視為接受。"),
                ("9. 聯絡", "請透過官方客服 Discord 伺服器聯絡。"),
            ]
        else:
            sections = [
                ("1. 我們收集什麼", "經授權後可能處理：Discord 使用者 ID 與顯示名稱、可管理伺服器列表、功能相關的頻道／身分組／設定、你在後台輸入的內容，以及維運日誌。"),
                ("2. 我們不收集什麼", "登入不會以讀取私訊為條件，也不要求 Discord 密碼。"),
                ("3. 如何使用", "僅用於提供與改善服務、執行你設定的自動化、資安與防濫用，以及依法配合。"),
                ("4. 儲存與保留", "設定存於本服務配置的儲存空間；日誌可能短期保留。你可移除機器人、清除設定或聯絡我們停止處理。"),
                ("5. 分享", "不出售個人資料；僅在營運必要時使用基礎設施，或依法提供。"),
                ("6. 安全", "採取合理保護措施，但無法保證絕對安全。"),
                ("7. 兒童", "本服務面向伺服器管理員。若有疑慮請聯絡我們。"),
                ("8. 你的權利", "可請求查閱或更正相關設定資料，或停止使用本服務。部分請求可能受 Discord 平台限制。"),
                ("9. 變更與聯絡", "更新會標示於本頁。請透過官方客服管道聯絡。"),
            ]
    cards = "".join(
        f'<section class="card" style="animation-delay:{i * 0.04:.2f}s"><h2>{h}</h2><p>{p}</p></section>'
        for i, (h, p) in enumerate(sections)
    )
    return f"""<!doctype html>
<html lang="{'en' if lang == 'en' else 'zh-Hant'}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{title} · Server.cat</title>
<link rel="icon" href="/static/favicon.png"/>
<style>
:root {{ --bg:#0b0d12; --card:#141820; --line:#232833; --text:#e8eaf0; --mute:#93a0b4; --accent:#5865f2; --accent2:#7c8cff; }}
* {{ box-sizing:border-box }}
body {{
  margin:0; font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
  background:
    radial-gradient(ellipse 70% 45% at 85% -5%, rgba(88,101,242,.28), transparent 55%),
    radial-gradient(ellipse 50% 35% at 5% 15%, rgba(124,140,255,.1), transparent 50%),
    var(--bg);
  color:var(--text); line-height:1.75; min-height:100vh;
}}
.nav {{
  position:sticky; top:0; z-index:20;
  display:flex; align-items:center; justify-content:space-between; gap:16px;
  padding:12px 20px; border-bottom:1px solid var(--line);
  background:rgba(11,13,18,.88); backdrop-filter:blur(14px);
}}
.brand {{ display:flex; align-items:center; gap:10px; color:var(--text); text-decoration:none; font-weight:700; font-size:15px }}
.brand img {{ width:30px; height:30px; border-radius:9px; background:#5865f2 }}
.nav-actions {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap }}
.nav-actions a, .nav-actions button {{
  text-decoration:none; font-size:13px; border-radius:9px; padding:8px 12px;
  border:1px solid transparent; cursor:pointer; background:transparent; color:var(--mute);
  font-family:inherit;
}}
.nav-actions a:hover, .nav-actions button:hover {{ color:#fff; background:#1a1f2b }}
.nav-actions .ghost {{ border-color:var(--line); color:#c9ceda }}
.nav-actions .primary {{
  background:var(--accent); color:#fff; border-color:transparent; font-weight:600;
  box-shadow:0 6px 18px rgba(88,101,242,.35);
}}
.nav-actions .primary:hover {{ filter:brightness(1.06); color:#fff }}
main {{ max-width:760px; margin:0 auto; padding:40px 20px 80px }}
.hero {{ animation:up .45s ease both; margin-bottom:8px }}
.badge {{
  display:inline-block; font-size:11px; letter-spacing:.06em; color:var(--accent2);
  background:rgba(88,101,242,.12); border:1px solid rgba(88,101,242,.28);
  padding:5px 11px; border-radius:999px; margin-bottom:14px;
}}
h1 {{ font-size:clamp(28px,5vw,38px); margin:0 0 10px; letter-spacing:-.03em }}
.sub {{ color:var(--mute); font-size:14px; margin:0 0 22px }}
.card {{
  background:var(--card); border:1px solid var(--line); border-radius:16px;
  padding:18px 20px; margin:12px 0; animation:up .5s ease both;
  transition:border-color .2s, transform .2s, box-shadow .2s;
}}
.card:hover {{ border-color:#343b4d; transform:translateY(-2px); box-shadow:0 10px 28px rgba(0,0,0,.25) }}
.card h2 {{ font-size:15.5px; margin:0 0 8px; color:#f3f4f8 }}
.card p {{ margin:0; color:var(--mute); font-size:14.5px }}
.foot {{
  margin-top:40px; padding-top:18px; border-top:1px solid var(--line);
  color:#6b7280; font-size:13px; display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap;
  animation:up .55s .15s ease both;
}}
.foot a {{ color:#8b93a7; text-decoration:none }}
.foot a:hover {{ color:#fff }}
@keyframes up {{ from {{ opacity:0; transform:translateY(12px) }} to {{ opacity:1; transform:none }} }}
@media (max-width:560px) {{
  .nav {{ padding:10px 12px }}
  .nav-actions a.soft {{ display:none }}
}}
</style>
</head>
<body>
  <div class="nav">
    <a class="brand" href="/"><img src="/static/favicon.png" alt=""/>Server.cat</a>
    <div class="nav-actions">
      <a class="soft" href="/">{home}</a>
      <a class="soft" href="{other_path}?lang={lang}">{other_label}</a>
      <button type="button" class="ghost" onclick="location.href=location.pathname+'?lang={switch_lang}'">{switch}</button>
      <a class="primary" href="/login">{login}</a>
    </div>
  </div>
  <main>
    <div class="hero">
      <div class="badge">{badge}</div>
      <h1>{title}</h1>
      <p class="sub">{updated}</p>
    </div>
    {cards}
    <div class="foot">
      <span>{copy}</span>
      <span><a href="/terms?lang={lang}">{ 'Terms' if lang=='en' else '服務條款' }</a> · <a href="/privacy?lang={lang}">{ 'Privacy' if lang=='en' else '隱私權政策' }</a></span>
    </div>
  </main>
</body>
</html>"""



def run():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))


def keep_alive():
    Thread(target=run, daemon=True).start()


EXTENSIONS = [
    "cogs.admin",
    "cogs.music",
    "cogs.tools",
    "cogs.security",
    "cogs.ticket",
    "cogs.voice",
    "cogs.welcome",
    "cogs.engage",
    "cogs.schedule",
    "cogs.stats",
    "cogs.warn",
    "cogs.guard",
]

ALLOWED_IDS = [1008278721007992863, 1359813653544566815]



def read_channel_id(name: str) -> int:
    raw = os.environ.get(name, "")
    digits = "".join(ch for ch in raw if ch.isdigit())
    return int(digits) if digits else 0


STORE_CHANNEL_ID = read_channel_id("STORE_CHANNEL_ID")
STATE_KEYS = ("config_db", "whitelist_db", "op_access_db", "autoban_db", "welcome_db", "roles_db", "polls_db", "giveaways_db", "schedules_db", "warn_db", "playlists_db", "guard_db")
STATE_FILENAME = "bot_state.json"


def describe_commands(tree: app_commands.CommandTree):
    lines = []
    for cmd in tree.walk_commands():
        if isinstance(cmd, app_commands.Command):
            lines.append(f"/{cmd.qualified_name}: {[p.name for p in cmd.parameters]}")
    return lines


class ServiceBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.all(), help_command=None)
        self.allowed_ids = ALLOWED_IDS
        self.guild_cleanup_done = False
        self.state_message = None
        self.store_channel_id = STORE_CHANNEL_ID
        self.state_lock = asyncio.Lock()
        self.save_pending = False
        for key in STATE_KEYS:
            setattr(self, key, {})

    def request_save(self):
        if self.save_pending:
            return
        self.save_pending = True

        async def flush():
            await asyncio.sleep(5)
            self.save_pending = False
            await self.save_state()

        asyncio.get_running_loop().create_task(flush())

    def build_state_file(self) -> discord.File:
        payload = {key: {str(k): v for k, v in getattr(self, key).items()} for key in STATE_KEYS}
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        return discord.File(io.BytesIO(data), filename=STATE_FILENAME)

    async def load_state(self):
        if not STORE_CHANNEL_ID:
            logging.warning("未設定 STORE_CHANNEL_ID，設定資料在重啟後會遺失")
            return

        try:
            channel = await self.fetch_channel(STORE_CHANNEL_ID)
            async for message in channel.history(limit=50):
                if message.author.id != self.user.id:
                    continue
                attachment = next((a for a in message.attachments if a.filename == STATE_FILENAME), None)
                if not attachment:
                    continue
                data = json.loads((await attachment.read()).decode("utf-8"))
                for key in STATE_KEYS:
                    raw = data.get(key, {})
                    setattr(self, key, {int(k): v for k, v in raw.items()})
                self.state_message = message
                counts = {key: len(getattr(self, key)) for key in STATE_KEYS}
                logging.info(f"已載入設定資料: {counts}")
                return
            logging.info("找不到既有的設定檔，第一次儲存時會自動建立")
        except Exception:
            logging.exception("讀取設定資料失敗，請確認 STORE_CHANNEL_ID 與機器人在該頻道的權限")

    async def save_state(self):
        if not STORE_CHANNEL_ID:
            return

        async with self.state_lock:
            try:
                if self.state_message:
                    try:
                        self.state_message = await self.state_message.edit(attachments=[self.build_state_file()])
                        return
                    except discord.NotFound:
                        self.state_message = None

                channel = await self.fetch_channel(STORE_CHANNEL_ID)
                self.state_message = await channel.send(
                    content="🗂️ 機器人設定資料（請勿刪除此訊息）",
                    file=self.build_state_file(),
                )
                logging.info("已建立設定檔訊息")
            except Exception:
                logging.exception("儲存設定資料失敗")

    async def setup_hook(self):
        print("BOOT 6: setup_hook 開始", flush=True)
        logging.info(f"discord.py 版本: {discord.__version__}")
        logging.info(f"davey 版本: {importlib.metadata.version('davey')}")
        logging.info(f"PyNaCl 已安裝: {importlib.util.find_spec('nacl') is not None}")
        if not discord.opus.is_loaded():
            for name in ("libopus.so.0", "libopus.so", "opus"):
                try:
                    discord.opus.load_opus(name)
                    break
                except Exception:
                    continue
        logging.info(f"Opus 已載入: {discord.opus.is_loaded()}")
        logging.info(f"ffmpeg 路徑: {shutil.which('ffmpeg')}")

        print("BOOT 7: 開始讀取設定資料", flush=True)
        await self.load_state()
        print("BOOT 8: 設定資料讀取完成", flush=True)

        for ext in EXTENSIONS:
            try:
                await self.load_extension(ext)
                logging.info(f"成功載入模組: {ext}")
            except Exception:
                logging.exception(f"載入模組 {ext} 失敗")

        await self.tree.set_translator(BotTranslator())

        for line in describe_commands(self.tree):
            logging.info(f"本機指令定義 {line}")

        try:
            synced = await self.tree.sync()
            logging.info(f"✅ 全域同步完成，共 {len(synced)} 個頂層指令: {[c.name for c in synced]}")
        except Exception:
            logging.exception("❌ 全域同步指令發生錯誤")

        logging.info(f"啟動完成，目前記憶體 {psutil.Process().memory_info().rss // (1024 * 1024)} MB")

    async def on_ready(self):
        logging.info(f"機器人已登入: {self.user} (ID: {self.user.id})，所在伺服器數: {len(self.guilds)}")

        # Rich Presence style status (bot presence — buttons require Discord Social/Game SDK, not available on bot accounts)
        try:
            site = (os.environ.get("DASHBOARD_URL") or "https://server-cat-2631.onrender.com").rstrip("/")
            activity = discord.Activity(
                type=discord.ActivityType.playing,
                name="Server.cat",
                details="👋 Pet Pet",
                state="😺 Meow ~",
                timestamps={"start": int(__import__("time").time())},
            )
            await self.change_presence(status=discord.Status.online, activity=activity)
            logging.info(f"Presence set: Playing Server.cat ({site})")
        except Exception:
            logging.exception("設定 Presence 失敗")

        if os.environ.get("CLEAN_GUILD_COMMANDS") == "1" and not self.guild_cleanup_done:
            self.guild_cleanup_done = True
            for guild in self.guilds:
                try:
                    self.tree.clear_commands(guild=guild)
                    await self.tree.sync(guild=guild)
                    logging.info(f"已清除伺服器專屬指令: {guild.name}")
                except Exception:
                    logging.exception(f"清除伺服器專屬指令失敗: {guild.name}")


install_bilingual_responses()
bot = ServiceBot()
register_dashboard(app, bot)
print("BOOT 4: ServiceBot 建立完成", flush=True)


async def wait_until_not_blocked(token: str):
    delay = 120
    while True:
        retry = None
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "https://discord.com/api/v10/users/@me",
                    headers={"Authorization": f"Bot {token}"},
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    if resp.status != 429:
                        return
                    retry = resp.headers.get("Retry-After")
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            logging.warning(f"檢查 Discord 連線失敗: {e}")

        try:
            wait = int(float(retry)) if retry else 0
        except ValueError:
            wait = 0
        wait = min(max(wait, delay), 3600)
        logging.error(f"Discord 回應 429（這個 IP 被暫時封鎖），{wait} 秒後再試，期間不會重啟")
        await asyncio.sleep(wait)
        delay = min(delay * 2, 1800)


async def main():
    print("BOOT 5: main() 開始", flush=True)
    token = os.environ.get("TOKEN")
    if not token:
        logging.error("找不到 TOKEN 環境變數！")
        return

    keep_alive()
    await wait_until_not_blocked(token)
    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())
