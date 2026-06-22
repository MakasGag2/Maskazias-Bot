import discord
from discord.ext import commands
import database as db

class Logs(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def get_log_ch(self, guild_id: int):
        config = await db.get_config(guild_id)
        ch_id = config.get("mod_log_channel")
        guild = self.bot.get_guild(guild_id)
        if guild and ch_id:
            return guild.get_channel(ch_id)
        return None

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        ch = await self.get_log_ch(message.guild.id)
        if not ch:
            return
        embed = discord.Embed(title="🗑️ Tin nhắn bị xóa", color=discord.Color.red())
        embed.add_field(name="Tác giả", value=message.author.mention)
        embed.add_field(name="Kênh", value=message.channel.mention)
        embed.add_field(name="Nội dung", value=message.content[:1024] or "*(Trống)*", inline=False)
        await ch.send(embed=embed)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if before.author.bot or not before.guild:
            return
        if before.content == after.content:
            return
        ch = await self.get_log_ch(before.guild.id)
        if not ch:
            return
        embed = discord.Embed(title="✏️ Tin nhắn được sửa", color=discord.Color.orange())
        embed.add_field(name="Tác giả", value=before.author.mention)
        embed.add_field(name="Kênh", value=before.channel.mention)
        embed.add_field(name="Trước", value=before.content[:512] or "*(Trống)*", inline=False)
        embed.add_field(name="Sau", value=after.content[:512] or "*(Trống)*", inline=False)
        embed.add_field(name="🔗 Link", value=f"[Xem tin nhắn]({after.jump_url})")
        await ch.send(embed=embed)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        ch = await self.get_log_ch(channel.guild.id)
        if not ch:
            return
        embed = discord.Embed(title="📁 Kênh mới được tạo", color=discord.Color.green())
        embed.add_field(name="Kênh", value=f"{channel.name} ({channel.mention})")
        embed.add_field(name="Loại", value=str(channel.type))
        await ch.send(embed=embed)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        ch = await self.get_log_ch(channel.guild.id)
        if not ch:
            return
        embed = discord.Embed(title="🗑️ Kênh bị xóa", color=discord.Color.red())
        embed.add_field(name="Kênh", value=channel.name)
        await ch.send(embed=embed)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.nick == after.nick and before.roles == after.roles:
            return
        ch = await self.get_log_ch(before.guild.id)
        if not ch:
            return
        embed = discord.Embed(title="👤 Thành viên được cập nhật", color=discord.Color.blurple())
        embed.add_field(name="Thành viên", value=after.mention)
        if before.nick != after.nick:
            embed.add_field(name="Nickname cũ", value=before.nick or "Không có")
            embed.add_field(name="Nickname mới", value=after.nick or "Không có")
        if before.roles != after.roles:
            added = [r.mention for r in after.roles if r not in before.roles]
            removed = [r.mention for r in before.roles if r not in after.roles]
            if added:
                embed.add_field(name="Role thêm", value=", ".join(added), inline=False)
            if removed:
                embed.add_field(name="Role xóa", value=", ".join(removed), inline=False)
        await ch.send(embed=embed)

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        ch = await self.get_log_ch(role.guild.id)
        if not ch:
            return
        embed = discord.Embed(title="🎭 Role mới được tạo", color=role.color)
        embed.add_field(name="Role", value=role.mention)
        embed.add_field(name="ID", value=role.id)
        await ch.send(embed=embed)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        ch = await self.get_log_ch(role.guild.id)
        if not ch:
            return
        embed = discord.Embed(title="🎭 Role bị xóa", color=discord.Color.red())
        embed.add_field(name="Role", value=role.name)
        embed.add_field(name="ID", value=role.id)
        await ch.send(embed=embed)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before, after):
        ch = await self.get_log_ch(member.guild.id)
        if not ch:
            return
        if before.channel == after.channel:
            return
        embed = discord.Embed(title="🔊 Voice State Update", color=discord.Color.blurple())
        embed.add_field(name="Thành viên", value=member.mention)
        if before.channel and not after.channel:
            embed.add_field(name="Rời khỏi", value=before.channel.name)
        elif after.channel and not before.channel:
            embed.add_field(name="Tham gia", value=after.channel.name)
        else:
            embed.add_field(name="Di chuyển", value=f"{before.channel.name} → {after.channel.name}")
        await ch.send(embed=embed)

    @commands.command(name="setlog")
    @commands.has_permissions(administrator=True)
    async def setlog(self, ctx, channel: discord.TextChannel):
        """Đặt kênh log chung (join/leave thành viên)."""
        await db.set_config(ctx.guild.id, "log_channel", channel.id)
        await ctx.send(f"✅ Đã đặt kênh **log thành viên** (join/leave) thành {channel.mention}")

    @commands.command(name="setmodlog")
    @commands.has_permissions(administrator=True)
    async def setmodlog(self, ctx, channel: discord.TextChannel):
        """Đặt kênh log mod (ban/kick/mute/edit/delete...)."""
        await db.set_config(ctx.guild.id, "mod_log_channel", channel.id)
        await ctx.send(f"✅ Đã đặt kênh **log mod** (ban/kick/mute...) thành {channel.mention}")

    @commands.command(name="setuplog")
    @commands.has_permissions(administrator=True)
    async def setuplog(self, ctx):
        guild = ctx.guild
        owner_overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False, send_messages=False),
            guild.owner: discord.PermissionOverwrite(view_channel=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True),
        }

        cat = await guild.create_category("📋 Server Logs", overwrites=owner_overwrites)
        mod_log = await guild.create_text_channel("mod-log", category=cat, overwrites=owner_overwrites)
        member_log = await guild.create_text_channel("member-log", category=cat, overwrites=owner_overwrites)
        alert_ch = await guild.create_text_channel("⚠️-cảnh-báo-quan-trọng", category=cat, overwrites=owner_overwrites)

        await db.set_config(guild.id, "mod_log_channel", mod_log.id)
        await db.set_config(guild.id, "log_channel", member_log.id)

        embed = discord.Embed(
            title="✅ Hệ thống log đã được thiết lập",
            color=discord.Color.green()
        )
        embed.add_field(name="Mod Log", value=mod_log.mention)
        embed.add_field(name="Member Log", value=member_log.mention)
        embed.add_field(name="Cảnh báo quan trọng", value=alert_ch.mention)
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Logs(bot))
