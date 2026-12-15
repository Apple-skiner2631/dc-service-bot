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

from flask import Flask, send_from_directory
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
