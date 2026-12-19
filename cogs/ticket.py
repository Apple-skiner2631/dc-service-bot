import asyncio
import io
import logging
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands, ui
from discord.ext import commands
from translator import guild_en, localize_embed, localize_view, msg as tmsg


TAIPEI_TZ = timezone(timedelta(hours=8))
TICKET_PREFIXES = ("ticket-", "report-", "ask-", "suggest-")
OWNER_TOPIC_PREFIX = "ticket_owner:"
PANEL_TITLE = "📨 票務系統 | Ticket System"
PANEL_TITLES = {"📨 票務系統 | Ticket System", "📨 Ticket System"}
NOT_CONFIGURED_TEXT = "❌ 票務系統尚未完成設定，請聯絡管理人員（需要設定待處理分類與已處理分類）。"


def get_config(bot, guild_id: int) -> dict:
    return getattr(bot, "config_db", {}).get(guild_id, {})


def get_category(bot, guild: discord.Guild, key: str):
    category_id = get_config(bot, guild.id).get(key)
    if not category_id:
        return None
    channel = guild.get_channel(category_id)
    return channel if isinstance(channel, discord.CategoryChannel) else None


def get_staff_role_ids(bot, guild_id: int) -> list:
    return get_config(bot, guild_id).get("ticket_staff", [])


def is_ticket_channel(channel) -> bool:
    return any(channel.name.startswith(prefix) for prefix in TICKET_PREFIXES)


def get_opener_id(channel):
    topic = getattr(channel, "topic", None) or ""
    if topic.startswith(OWNER_TOPIC_PREFIX):
        try:
            return int(topic[len(OWNER_TOPIC_PREFIX):].strip())
        except ValueError:
            return None
    return None


def is_staff(member: discord.Member, bot) -> bool:
    if member.id in bot.allowed_ids:
        return True
    if member.guild_permissions.manage_channels:
        return True
    staff_ids = set(get_staff_role_ids(bot, member.guild.id))
    return any(role.id in staff_ids for role in member.roles)


def can_manage(interaction: discord.Interaction) -> bool:
    return is_staff(interaction.user, interaction.client)


def is_opener_or_staff(interaction: discord.Interaction) -> bool:
    return can_manage(interaction) or get_opener_id(interaction.channel) == interaction.user.id


def build_overwrites(bot, guild: discord.Guild, user: discord.Member) -> dict:
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(read_messages=False),
        user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
    }
    for role_id in get_staff_role_ids(bot, guild.id):
        staff_role = guild.get_role(role_id)
        if staff_role:
            overwrites[staff_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
    return overwrites


async def create_ticket_channel(bot, guild: discord.Guild, user: discord.Member, channel_name: str, category) -> discord.TextChannel:
    return await guild.create_text_channel(
        name=channel_name,
        category=category,
        overwrites=build_overwrites(bot, guild, user),
        topic=f"{OWNER_TOPIC_PREFIX}{user.id}",
    )


def find_existing_ticket(bot, guild: discord.Guild, channel_name: str):
    for key in ("ticket_pending", "ticket_resolved"):
        category = get_category(bot, guild, key)
        if category:
            for ch in category.text_channels:
                if ch.name.lower() == channel_name:
                    return ch
    return None


class BaseTicketModal(ui.Modal):
    def __init__(self, title_text: str, ticket_type: str, field1_label: str, field2_label: str, field3_label: str):
        super().__init__(title=title_text)
        self.ticket_type = ticket_type

        self.field1 = ui.TextInput(label=field1_label, placeholder="請輸入...", max_length=100)
        self.field2 = ui.TextInput(label=field2_label, style=discord.TextStyle.paragraph, placeholder="請詳細說明...", max_length=1000)
        self.field3 = ui.TextInput(label=field3_label, placeholder="可提供圖片或雲端連結，限10KB以內", required=False, max_length=500)

        self.add_item(self.field1)
        self.add_item(self.field2)
        self.add_item(self.field3)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        bot = interaction.client

        pending = get_category(bot, guild, "ticket_pending")
        if not pending:
            return await interaction.followup.send(NOT_CONFIGURED_TEXT, ephemeral=True)

        channel_name = f"{self.ticket_type}-{interaction.user.name.lower()}"

        existing = find_existing_ticket(bot, guild, channel_name)
        if existing:
            return await interaction.followup.send(f"**⚠️ 您已經建立過此類別的工單 ({existing.mention})，無法重複建立！**", ephemeral=True)

        try:
            ticket_channel = await create_ticket_channel(bot, guild, interaction.user, channel_name, pending)
        except discord.HTTPException as e:
            logging.warning(f"建立工單頻道失敗: {e}")
            return await interaction.followup.send("❌ 建立工單失敗，請聯絡管理人員（可能是分類頻道已滿或機器人權限不足）。", ephemeral=True)

        current_time = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M:%S")

        _en = guild_en(interaction.client, ticket_channel.guild.id)
        embed = discord.Embed(title=tmsg(_en, "ticket_ack_title"), color=discord.Color.blue())
        embed.description = (
            f"{tmsg(_en, 'ticket_ack_time')} {current_time}\n"
            f"{tmsg(_en, 'ticket_ack_user')} {interaction.user.mention}\n"
            f"{tmsg(_en, 'ticket_ack_type')} {self.ticket_type}\n"
            f"**{self.field1.label}:** {self.field1.value}\n"
            f"**{self.field2.label}:** {self.field2.value}\n"
            f"**{self.field3.label}:** {self.field3.value if self.field3.value else tmsg(_en, 'ticket_ack_none')}"
        )
        embed = localize_embed(_en, embed)
        msg = await ticket_channel.send(embed=embed, view=localize_view(_en, TicketControlView()))
        try:
            await msg.pin(reason="工單起始訊息")
        except discord.HTTPException:
            pass
        await interaction.followup.send(f"**工單已成功建立：{ticket_channel.mention}**", ephemeral=True)


class TicketSelect(ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="請選擇服務類別...", value="none", description="點擊下方選項以選擇工單類型", emoji="📌", default=True),
            discord.SelectOption(label="申訴檢舉", emoji="⚖️", value="申訴檢舉", description="回報玩家違規或對處分提出申訴"),
            discord.SelectOption(label="問題詢問", emoji="❓", value="問題詢問", description="尋求遊戲、伺服器或系統協助"),
            discord.SelectOption(label="意見回報", emoji="💡", value="意見回報", description="提供建議或反饋改善方案"),
        ]
        super().__init__(placeholder="請選擇您要進行的服務類別...", min_values=1, max_values=1, options=options, custom_id="ticket_select_menu")

    async def callback(self, interaction: discord.Interaction):
        selected_type = self.values[0]

        if selected_type == "none":
            await interaction.response.send_message("請選擇有效的服務類別！", ephemeral=True)
            return

        type_prefix_map = {
            "申訴檢舉": "report",
            "問題詢問": "ask",
            "意見回報": "suggest",
        }
        prefix = type_prefix_map.get(selected_type)
        if not prefix:
            await interaction.response.send_message("請選擇有效的服務類別！", ephemeral=True)
            return

        bot = interaction.client
        if not get_category(bot, interaction.guild, "ticket_pending"):
            await interaction.response.send_message(NOT_CONFIGURED_TEXT, ephemeral=True)
            return

        target_channel_name = f"{prefix}-{interaction.user.name.lower()}"
        existing = find_existing_ticket(bot, interaction.guild, target_channel_name)
        if existing:
            await interaction.response.send_message(f"**⚠️ 您已經建立過「{selected_type}」類別的工單 ({existing.mention})，無法重複建立！**", ephemeral=True)
            return

        if selected_type == "申訴檢舉":
            modal = BaseTicketModal("⚖️ 申訴檢舉單", "report", "被檢舉人 / 事件名稱", "詳細說明與經過", "證據連結 (選填)")
        elif selected_type == "問題詢問":
            modal = BaseTicketModal("❓ 問題詢問單", "ask", "問題主題", "詳細問題描述", "相關截圖 / 連結 (選填)")
        else:
            modal = BaseTicketModal("💡 意見回報單", "suggest", "建議主題", "詳細建議內容 / 改善方案", "參考資料 (選填)")

        await interaction.response.send_modal(modal)

        try:
            await interaction.message.edit(view=TicketLaunchView())
        except discord.HTTPException:
            pass


class TicketLaunchView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelect())


class TicketControlView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @ui.button(label="❌ 關閉工單", style=discord.ButtonStyle.blurple, custom_id="close_ticket")
    async def close(self, interaction: discord.Interaction, button: ui.Button):
        if not is_opener_or_staff(interaction):
            return await interaction.response.send_message("❌ 只有開單者或管理人員才能關閉工單。", ephemeral=True)

        resolved = get_category(interaction.client, interaction.guild, "ticket_resolved")
        if not resolved:
            return await interaction.response.send_message(NOT_CONFIGURED_TEXT, ephemeral=True)

        await interaction.response.defer()
        try:
            await interaction.channel.edit(category=resolved)
        except discord.HTTPException as e:
            return await interaction.followup.send(f"❌ 移動工單失敗: {e}", ephemeral=True)

        embed = discord.Embed(title="**📨 工單管理選項**", description="**請選擇後續處理方式：**", color=discord.Color.orange())
        await interaction.followup.send(embed=embed, view=TicketPostCloseView())


class TicketPostCloseView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @ui.button(label="🔄 復原工單", style=discord.ButtonStyle.secondary, custom_id="opt_reopen")
    async def opt_reopen(self, interaction: discord.Interaction, button: ui.Button):
        if not can_manage(interaction):
            return await interaction.response.send_message("❌ 只有管理人員才能復原工單。", ephemeral=True)

        pending = get_category(interaction.client, interaction.guild, "ticket_pending")
        if not pending:
            return await interaction.response.send_message(NOT_CONFIGURED_TEXT, ephemeral=True)

        await interaction.response.defer()
        try:
            await interaction.channel.edit(category=pending)
        except discord.HTTPException as e:
            return await interaction.followup.send(f"❌ 復原失敗: {e}", ephemeral=True)
        await interaction.followup.send("**🔄 工單已成功復原並移至「待處理」區域！**")

    @ui.button(label="⛔ 刪除頻道", style=discord.ButtonStyle.danger, custom_id="opt_delete")
    async def opt_delete(self, interaction: discord.Interaction, button: ui.Button):
        if not can_manage(interaction):
            return await interaction.response.send_message("❌ 只有管理人員才能刪除頻道。", ephemeral=True)

        await interaction.response.send_message("**⚠ 頻道即將在 5 秒後刪除...**")
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete()
        except discord.HTTPException as e:
            logging.warning(f"刪除工單頻道失敗: {e}")

    @ui.button(label="📥 匯出對話檔案", style=discord.ButtonStyle.success, custom_id="opt_export")
    async def opt_export(self, interaction: discord.Interaction, button: ui.Button):
        if not is_opener_or_staff(interaction):
            return await interaction.response.send_message("❌ 只有開單者或管理人員才能匯出對話。", ephemeral=True)

        await interaction.response.defer()
        lines = []
        async for message in interaction.channel.history(limit=None, oldest_first=True):
            stamp = message.created_at.astimezone(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M:%S")
            content = message.content
            if message.attachments:
                content += " " + " ".join(a.url for a in message.attachments)
            if message.embeds and not content:
                content = "[嵌入訊息]"
            lines.append(f"[{stamp}] {message.author}: {content}")

        file_buffer = io.BytesIO("\n".join(lines).encode("utf-8"))
        file_name = f"transcript-{interaction.channel.name}.txt"
        await interaction.followup.send(file=discord.File(fp=file_buffer, filename=file_name))


class TicketCog(commands.Cog):
    ticket_group = app_commands.Group(name="ticket", description="工單管理", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.panel_checked = False

    async def cog_load(self):
        self.bot.add_view(TicketLaunchView())
        self.bot.add_view(TicketControlView())
        self.bot.add_view(TicketPostCloseView())

    async def find_panel_messages(self, channel: discord.TextChannel) -> list:
        found = []
        async for message in channel.history(limit=50):
            if message.author.id == self.bot.user.id and any(e.title in PANEL_TITLES for e in message.embeds):
                found.append(message)
        return found

    async def send_panel(self, channel: discord.TextChannel, force: bool = False):
        existing = await self.find_panel_messages(channel)
        if existing and not force:
            return existing[0]

        for message in existing:
            try:
                await message.delete()
            except discord.HTTPException as e:
                logging.warning(f"刪除舊工單面板失敗: {e}")

        _en = guild_en(self.bot, channel.guild.id)
        embed = discord.Embed(
            title=tmsg(_en, "ticket_panel_title"),
            description=tmsg(_en, "ticket_panel_desc"),
            color=discord.Color.green()
        )
        return await channel.send(embed=embed, view=localize_view(_en, TicketLaunchView()))

    @commands.Cog.listener()
    async def on_ready(self):
        if self.panel_checked:
            return
        self.panel_checked = True

        for guild_id, config in list(getattr(self.bot, "config_db", {}).items()):
            channel_id = config.get("ticket_panel")
            if not channel_id:
                continue
            channel = self.bot.get_channel(channel_id)
            if not channel:
                logging.warning(f"找不到工單面板頻道 {channel_id}（伺服器 {guild_id}），請重新執行 /set ticket")
                continue
            try:
                await self.send_panel(channel)
            except discord.HTTPException as e:
                logging.warning(f"確認工單面板失敗（伺服器 {guild_id}）: {e}")

    @commands.command(name="new")
    @commands.guild_only()
    async def cmd_new(self, ctx: commands.Context):
        pending = get_category(self.bot, ctx.guild, "ticket_pending")
        if not pending:
            return await ctx.send(NOT_CONFIGURED_TEXT, delete_after=10)

        channel_name = f"ticket-{ctx.author.name.lower()}"

        existing = find_existing_ticket(self.bot, ctx.guild, channel_name)
        if existing:
            return await ctx.send(f"**⚠️ 您已經有一張工單：{existing.mention}**", delete_after=10)

        try:
            ticket_channel = await create_ticket_channel(self.bot, ctx.guild, ctx.author, channel_name, pending)
        except discord.HTTPException as e:
            logging.warning(f"建立工單頻道失敗: {e}")
            return await ctx.send(tmsg(guild_en(ctx.bot, ctx.guild.id), "ticket_create_failed"), delete_after=10)

        _en = guild_en(ctx.bot, ctx.guild.id)
        embed = discord.Embed(
            title=tmsg(_en, "ticket_open_title"),
            description=tmsg(_en, "ticket_open_desc", mention=ctx.author.mention),
            color=discord.Color.blue()
        )
        msg = await ticket_channel.send(embed=embed, view=localize_view(_en, TicketControlView()))
        try:
            await msg.pin(reason="工單起始訊息")
        except discord.HTTPException:
            pass
        await ctx.send(tmsg(_en, "ticket_open_link", channel=ticket_channel.mention))

    # 舊 !user / !close 已移除，改用 /ticket add|remove|close

    def _is_op(self, interaction: discord.Interaction) -> bool:
        uid = interaction.user.id
        return (
            uid in self.bot.allowed_ids
            or uid == interaction.guild.owner_id
            or uid in self.bot.op_access_db.get(interaction.guild_id, [])
            or is_staff(interaction.user, self.bot)
        )

    @ticket_group.command(name="add", description="將成員加入目前工單頻道")
    @app_commands.describe(member="要加入的成員")
    async def ticket_add(self, interaction: discord.Interaction, member: discord.Member):
        if not self._is_op(interaction):
            return await interaction.response.send_message("❌ 只有授權人員可以使用此指令。", ephemeral=True)
        if not is_ticket_channel(interaction.channel):
            return await interaction.response.send_message("⚠ 此指令只能在工單頻道內使用。", ephemeral=True)
        await interaction.channel.set_permissions(member, read_messages=True, send_messages=True)
        await interaction.response.send_message(f"✅ 已將 {member.mention} 加入本工單頻道。")

    @ticket_group.command(name="remove", description="將成員移出目前工單頻道")
    @app_commands.describe(member="要移出的成員")
    async def ticket_remove(self, interaction: discord.Interaction, member: discord.Member):
        if not self._is_op(interaction):
            return await interaction.response.send_message("❌ 只有授權人員可以使用此指令。", ephemeral=True)
        if not is_ticket_channel(interaction.channel):
            return await interaction.response.send_message("⚠ 此指令只能在工單頻道內使用。", ephemeral=True)
        await interaction.channel.set_permissions(member, overwrite=None)
        await interaction.response.send_message(f"✅ 已將 {member.mention} 移出本工單頻道。")

    @ticket_group.command(name="close", description="關閉工單（與按鈕相同效果）")
    async def ticket_close(self, interaction: discord.Interaction):
        if not is_ticket_channel(interaction.channel):
            return await interaction.response.send_message("⚠ 此指令只能在工單頻道內使用。", ephemeral=True)
        allowed = self._is_op(interaction) or get_opener_id(interaction.channel) == interaction.user.id
        if not allowed:
            return await interaction.response.send_message("❌ 只有開單者或授權人員才能關閉工單。", ephemeral=True)

        resolved = get_category(self.bot, interaction.guild, "ticket_resolved")
        if not resolved:
            return await interaction.response.send_message(NOT_CONFIGURED_TEXT, ephemeral=True)

        await interaction.response.defer()
        try:
            await interaction.channel.edit(category=resolved)
        except discord.HTTPException as e:
            return await interaction.followup.send(f"❌ 移動工單失敗: {e}", ephemeral=True)

        embed = discord.Embed(title="**📨 工單管理選項**", description="**請選擇後續處理方式：**", color=discord.Color.orange())
        await interaction.followup.send(embed=embed, view=TicketPostCloseView())


async def setup(bot: commands.Bot):
    await bot.add_cog(TicketCog(bot))
