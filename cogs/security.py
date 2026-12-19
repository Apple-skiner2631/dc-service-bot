import logging

import discord
from discord.ext import commands
from translator import guild_en, msg


class Security(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        guild_id = message.guild.id
        config = getattr(self.bot, "config_db", {}).get(guild_id, {})

        trap_channel_id = config.get("trap")
        if not trap_channel_id or message.channel.id != trap_channel_id:
            return

        if message.author.id in self.bot.allowed_ids:
            return
        if message.author.id == message.guild.owner_id:
            return

        if message.author.id in getattr(self.bot, "whitelist_db", {}).get(guild_id, []):
            return

        if not getattr(self.bot, "autoban_db", {}).get(guild_id, False):
            return

        en = guild_en(self.bot, guild_id)
        try:
            await message.delete()
        except discord.HTTPException as e:
            logging.warning(f"陷阱頻道刪除訊息失敗: {e}")

        banned = False
        try:
            await message.author.ban(reason=msg(en, "trap_reason"))
            banned = True
        except discord.HTTPException as e:
            logging.warning(f"陷阱頻道封鎖失敗 {message.author}: {e}")

        punish_channel_id = config.get("punish")
        if punish_channel_id:
            ch = message.guild.get_channel(punish_channel_id)
            if ch:
                try:
                    await ch.send(msg(en, "trap_announce", mention=message.author.mention, name=message.author.name, result=msg(en, "trap_banned") if banned else msg(en, "trap_failed")))
                except discord.HTTPException as e:
                    logging.warning(f"通告頻道發送失敗: {e}")


async def setup(bot):
    await bot.add_cog(Security(bot))
