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

from translator import BotTranslator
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


@app.route("/terms")
@app.route("/privacy")
def legal_static():
    kind = "terms" if request.path.rstrip("/").endswith("terms") else "privacy"
    title = "服務條款" if kind == "terms" else "隱私權政策"
    other_href = "/privacy" if kind == "terms" else "/terms"
    other_label = "隱私權政策" if kind == "terms" else "服務條款"
    if kind == "terms":
        sections = [
            ("1. 接受條款", "使用 Server.cat（含 Discord 機器人與網頁控制台，以下合稱「本服務」）即表示你同意本服務條款。若不同意，請停止使用並將機器人移出你的伺服器。"),
            ("2. 服務內容", "本服務提供 Discord 伺服器管理功能，包括但不限於：歡迎訊息、身分組領取、票務、語音包廂、抽獎與投票、音樂與朗讀、成員管理、備份與還原、排程等。功能可能隨版本更新增減。"),
            ("3. 帳號與授權", "你需透過 Discord OAuth 登入網頁後台。僅伺服器擁有者、本服務開發者，以及被授權的操作人員可變更該伺服器設定。你應妥善管理授權，並對以你名義進行的操作負責。"),
            ("4. 合理使用", "不得利用本服務從事違法、侵權、騷擾、濫發訊息、規避 Discord 條款或破壞他人伺服器之行為。我們得在合理判斷下限制、暫停或終止對特定伺服器或帳號的服務。"),
            ("5. 資料與備份", "備份功能僅在你主動操作或設定排程時產生。還原採「只新增不覆蓋」原則，但仍可能因 Discord 權限、速率限制或資料不完整而失敗，請自行保留重要設定紀錄。"),
            ("6. 第三方服務", "本服務依賴 Discord、雲端主機等第三方。該等平台的中斷、政策變更或不提供服務，不在我們可完全控制的範圍。"),
            ("7. 免責", "本服務按「現況」提供。在法律允許的最大範圍內，我們不保證無中斷、無錯誤，亦不對因使用或無法使用本服務所生之間接、附帶或衍生損害負責。"),
            ("8. 變更", "我們得更新本條款，並於本頁公布更新日期。繼續使用即視為接受更新後條款。"),
            ("9. 聯絡", "若有條款相關問題，請透過官方客服 Discord 伺服器或後台標示之客服管道聯絡。"),
        ]
    else:
        sections = [
            ("1. 我們收集什麼", "經你授權後，本服務可能處理：Discord 使用者 ID 與顯示名稱、你可管理的伺服器列表、伺服器內與功能相關的頻道／身分組／設定資料、你在後台主動輸入的內容，以及為維運產生的操作紀錄與技術日誌。"),
            ("2. 我們不收集什麼", "登入流程不會讀取你的 Discord 私訊內容作為登入條件。我們不會要求你的 Discord 密碼。"),
            ("3. 如何使用資料", "資料僅用於提供與改善本服務、執行你設定的自動化（例如歡迎、排程、備份）、資安與濫用防治，以及依法律要求配合。"),
            ("4. 儲存與保留", "設定資料會儲存在本服務配置的儲存空間。日誌可能短期保留供除錯。你可透過移除機器人、清除設定或聯絡我們請求停止處理。"),
            ("5. 分享", "我們不會出售你的個人資料。僅在提供服務所必要時使用基礎設施供應商，或依法令／有權機關要求時提供。"),
            ("6. 安全", "我們採取合理技術與管理措施保護資料，但無法保證任何網路傳輸或儲存方式百分之百安全。"),
            ("7. 兒童", "本服務面向伺服器管理員，不針對兒童行銷。若你認為有未成年人資料被不當處理，請聯絡我們。"),
            ("8. 你的權利", "你可要求查閱、更正與你相關之設定資料，或停止使用本服務。部分請求可能受 Discord 平台限制。"),
            ("9. 變更與聯絡", "本政策更新時會在本頁顯示日期。隱私相關詢問請透過官方客服管道聯絡。"),
        ]
    cards = "".join(
        f'<section class="card" style="animation-delay:{i * 0.05:.2f}s"><h2>{h}</h2><p>{p}</p></section>'
        for i, (h, p) in enumerate(sections)
    )
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{title} · Server.cat</title>
<style>
:root {{ --bg:#0b0d12; --card:#141820; --line:#232833; --text:#e8eaf0; --mute:#93a0b4; --accent:#7c8cff; }}
* {{ box-sizing:border-box }}
body {{
  margin:0; font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
  background:
    radial-gradient(ellipse 80% 50% at 80% -10%, rgba(88,101,242,.22), transparent 55%),
    radial-gradient(ellipse 60% 40% at 10% 20%, rgba(124,140,255,.12), transparent 50%),
    var(--bg);
  color:var(--text); line-height:1.75; min-height:100vh;
}}
.nav {{
  position:sticky; top:0; z-index:10;
  display:flex; align-items:center; justify-content:space-between; gap:12px;
  padding:14px 22px; border-bottom:1px solid var(--line);
  background:rgba(11,13,18,.82); backdrop-filter:blur(12px);
}}
.brand {{ display:flex; align-items:center; gap:10px; color:var(--text); text-decoration:none; font-weight:700 }}
.brand img {{ width:28px; height:28px; border-radius:8px }}
.nav a.link {{ color:var(--mute); text-decoration:none; font-size:14px; margin-left:14px }}
.nav a.link:hover {{ color:#fff }}
main {{ max-width:760px; margin:0 auto; padding:36px 20px 72px }}
.hero {{
  padding:28px 0 8px; animation:up .5s ease both;
}}
.badge {{
  display:inline-block; font-size:12px; color:var(--accent);
  background:rgba(124,140,255,.12); border:1px solid rgba(124,140,255,.25);
  padding:4px 10px; border-radius:999px; margin-bottom:12px;
}}
h1 {{ font-size:clamp(28px,5vw,36px); margin:0 0 8px; letter-spacing:-.02em }}
.sub {{ color:var(--mute); font-size:14px; margin:0 0 18px }}
.card {{
  background:var(--card); border:1px solid var(--line); border-radius:14px;
  padding:18px 20px; margin:12px 0;
  animation:up .55s ease both;
  transition:border-color .2s, transform .2s;
}}
.card:hover {{ border-color:#2f3545; transform:translateY(-1px) }}
.card h2 {{ font-size:16px; margin:0 0 8px; color:#f3f4f8 }}
.card p {{ margin:0; color:var(--mute); font-size:14.5px }}
.foot {{
  margin-top:36px; padding-top:18px; border-top:1px solid var(--line);
  color:#6b7280; font-size:13px; display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap;
  animation:up .6s .2s ease both;
}}
.foot a {{ color:#8b93a7; text-decoration:none }}
.foot a:hover {{ color:#fff }}
@keyframes up {{
  from {{ opacity:0; transform:translateY(10px) }}
  to {{ opacity:1; transform:none }}
}}
</style>
</head>
<body>
  <div class="nav">
    <a class="brand" href="/"><img src="/static/favicon.png" alt=""/>Server.cat</a>
    <div>
      <a class="link" href="/">首頁</a>
      <a class="link" href="{other_href}">{other_label}</a>
      <a class="link" href="/login">登入</a>
    </div>
  </div>
  <main>
    <div class="hero">
      <div class="badge">LEGAL</div>
      <h1>{title}</h1>
      <p class="sub">最後更新：2026 年 12 月 15 日 · Server.cat</p>
    </div>
    {cards}
    <div class="foot">
      <span>© 2024–2026 Server.cat. 版權所有。</span>
      <span><a href="/terms">服務條款</a> · <a href="/privacy">隱私權政策</a></span>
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
]

ALLOWED_IDS = [1008278721007992863, 1359813653544566815]



def read_channel_id(name: str) -> int:
    raw = os.environ.get(name, "")
    digits = "".join(ch for ch in raw if ch.isdigit())
    return int(digits) if digits else 0


STORE_CHANNEL_ID = read_channel_id("STORE_CHANNEL_ID")
STATE_KEYS = ("config_db", "whitelist_db", "op_access_db", "autoban_db", "welcome_db", "roles_db", "polls_db", "giveaways_db", "schedules_db")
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

        if os.environ.get("CLEAN_GUILD_COMMANDS") == "1" and not self.guild_cleanup_done:
            self.guild_cleanup_done = True
            for guild in self.guilds:
                try:
                    self.tree.clear_commands(guild=guild)
                    await self.tree.sync(guild=guild)
                    logging.info(f"已清除伺服器專屬指令: {guild.name}")
                except Exception:
                    logging.exception(f"清除伺服器專屬指令失敗: {guild.name}")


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
