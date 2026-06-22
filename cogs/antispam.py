import discord
from discord.ext import commands
import database as db
import asyncio
from collections import defaultdict
import time
from datetime import timedelta

class AntiSpam(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.message_tracker = defaultdict(list)
        self.channel_create_tracker = defaultdict(list)
        self.ban_tracker = defaultdict(list)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        guild = message.guild
        config = await db.get_config(guild.id)

        antibot_ch_id = config.get("antibot_channel")
        if antibot_ch_id and message.channel.id == antibot_ch_id:
            try:
                await message.delete()
            except Exception:
                pass
            try:
                await message.author.kick(reason="Anti Bot Spam — nhắn vào kênh cảnh báo")
                async for m in message.channel.history(limit=200):
                    if m.author.id == message.author.id:
                        try:
                            await m.delete()
                        except Exception:
                            pass
            except Exception:
                pass
            return

        if message.author.guild_permissions.administrator:
            return

        if message.flags.value & (1 << 7):
            try:
                await message.delete()
            except Exception:
                pass
            try:
                await message.author.send("⚠️ Bạn không được phép sử dụng external applications trong server này.")
            except Exception:
                pass
            return

        uid = message.author.id
        gid = guild.id
        now = time.time()

        self.message_tracker[(gid, uid)] = [t for t in self.message_tracker[(gid, uid)] if now - t < 5]
        self.message_tracker[(gid, uid)].append(now)

        if len(self.message_tracker[(gid, uid)]) >= 7:
            self.message_tracker[(gid, uid)] = []
            try:
                until = discord.utils.utcnow() + timedelta(minutes=10)
                await message.author.timeout(until, reason="Auto-mute: spam tin nhắn")
            except Exception:
                pass
            config = await db.get_config(guild.id)
            log_ch_id = config.get("mod_log_channel")
            if log_ch_id:
                ch = guild.get_channel(log_ch_id)
                if ch:
                    embed = discord.Embed(
                        title="🤖 Anti-Spam kích hoạt",
                        description=f"{message.author.mention} đã bị mute 10 phút do spam",
                        color=discord.Color.red()
                    )
                    await ch.send(embed=embed)

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry: discord.AuditLogEntry):
        guild = entry.guild
        now = time.time()
        uid = entry.user_id

        if entry.action == discord.AuditLogAction.ban:
            self.ban_tracker[(guild.id, uid)] = [t for t in self.ban_tracker[(guild.id, uid)] if now - t < 30]
            self.ban_tracker[(guild.id, uid)].append(now)
            if len(self.ban_tracker[(guild.id, uid)]) >= 5:
                await self._revoke_roles(guild, uid, "Mass ban phát hiện")

        elif entry.action == discord.AuditLogAction.channel_create:
            self.channel_create_tracker[(guild.id, uid)] = [t for t in self.channel_create_tracker[(guild.id, uid)] if now - t < 30]
            self.channel_create_tracker[(guild.id, uid)].append(now)
            if len(self.channel_create_tracker[(guild.id, uid)]) >= 5:
                await self._revoke_roles(guild, uid, "Tạo kênh liên tục phát hiện")

    async def _revoke_roles(self, guild: discord.Guild, user_id: int, reason: str):
        member = guild.get_member(user_id)
        if not member or member == guild.owner:
            return
        if member.guild_permissions.administrator:
            return
        roles_to_remove = [r for r in member.roles if r.is_assignable()]
        if roles_to_remove:
            await member.remove_roles(*roles_to_remove, reason=reason)

        config = await db.get_config(guild.id)
        log_ch_id = config.get("mod_log_channel")
        if log_ch_id:
            ch = guild.get_channel(log_ch_id)
            if ch:
                embed = discord.Embed(
                    title="⚠️ CẢNH BÁO BẢO MẬT",
                    description=f"{member.mention} đã bị thu hồi toàn bộ role!\n**Lý do:** {reason}\n\n⏳ Đang chờ xét xử.",
                    color=discord.Color.dark_red()
                )
                await ch.send(f"@here", embed=embed)

    @commands.command(name="setantibot")
    @commands.has_permissions(administrator=True)
    async def setantibot(self, ctx, channel: discord.TextChannel = None):
        if channel is None:
            overwrites = {
                ctx.guild.default_role: discord.PermissionOverwrite(view_channel=True, send_messages=False),
                ctx.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_messages=True),
            }
            channel = await ctx.guild.create_text_channel(
                "⛔-anti-bot-spam",
                overwrites=overwrites,
                topic="Bất cứ ai nhắn vào đây đều sẽ bị kick và xóa toàn bộ tin nhắn"
            )

        await db.set_config(ctx.guild.id, "antibot_channel", channel.id)

        embed = discord.Embed(
            title="⛔ CẢNH BÁO — KÊNH BẢO MẬT",
            description=(
                "🚨 **Bất cứ ai nhắn vào đây đều sẽ bị KICK ngay lập tức!**\n"
                "Toàn bộ tin nhắn của người đó sẽ bị xóa khỏi server.\n\n"
                "⚠️ Kênh này dùng để chống bot spam. Không nhắn vào đây!"
            ),
            color=discord.Color.dark_red()
        )
        await channel.send(embed=embed)
        await ctx.send(f"✅ Đã thiết lập kênh Anti Bot Spam: {channel.mention}")

async def setup(bot):
    await bot.add_cog(AntiSpam(bot))
