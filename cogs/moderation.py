import discord
from discord.ext import commands
import asyncio
import database as db
from datetime import timedelta

class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def log_action(self, guild: discord.Guild, embed: discord.Embed):
        config = await db.get_config(guild.id)
        ch_id = config.get("mod_log_channel")
        if ch_id:
            ch = guild.get_channel(ch_id)
            if ch:
                await ch.send(embed=embed)

    @commands.command(name="kick")
    @commands.has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason="Không có lý do"):
        await member.kick(reason=reason)
        embed = discord.Embed(title="👢 Kick", color=discord.Color.orange())
        embed.add_field(name="Thành viên", value=member.mention)
        embed.add_field(name="Mod", value=ctx.author.mention)
        embed.add_field(name="Lý do", value=reason, inline=False)
        await ctx.send(embed=embed)
        await self.log_action(ctx.guild, embed)

    @commands.command(name="ban")
    @commands.has_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason="Không có lý do"):
        await member.ban(reason=reason)
        embed = discord.Embed(title="🔨 Ban", color=discord.Color.red())
        embed.add_field(name="Thành viên", value=str(member))
        embed.add_field(name="Mod", value=ctx.author.mention)
        embed.add_field(name="Lý do", value=reason, inline=False)
        await ctx.send(embed=embed)
        await self.log_action(ctx.guild, embed)

    @commands.command(name="unban")
    @commands.has_permissions(ban_members=True)
    async def unban(self, ctx, *, user_id: int):
        user = await self.bot.fetch_user(user_id)
        await ctx.guild.unban(user)
        embed = discord.Embed(title="✅ Unban", color=discord.Color.green())
        embed.add_field(name="User", value=str(user))
        embed.add_field(name="Mod", value=ctx.author.mention)
        await ctx.send(embed=embed)
        await self.log_action(ctx.guild, embed)

    @commands.command(name="massban")
    @commands.has_permissions(ban_members=True)
    async def massban(self, ctx, *members: discord.Member):
        banned = []
        for m in members:
            try:
                await m.ban(reason=f"Massban by {ctx.author}")
                banned.append(str(m))
            except Exception:
                pass
        embed = discord.Embed(title="🔨 Mass Ban", color=discord.Color.dark_red())
        embed.add_field(name="Đã ban", value="\n".join(banned) or "Không ai", inline=False)
        embed.add_field(name="Mod", value=ctx.author.mention)
        await ctx.send(embed=embed)
        await self.log_action(ctx.guild, embed)

    @commands.command(name="mute")
    @commands.has_permissions(moderate_members=True)
    async def mute(self, ctx, member: discord.Member, duration: int = 10, *, reason="Không có lý do"):
        until = discord.utils.utcnow() + timedelta(minutes=duration)
        await member.timeout(until, reason=reason)
        embed = discord.Embed(title="🔇 Mute", color=discord.Color.greyple())
        embed.add_field(name="Thành viên", value=member.mention)
        embed.add_field(name="Thời gian", value=f"{duration} phút")
        embed.add_field(name="Lý do", value=reason, inline=False)
        await ctx.send(embed=embed)
        await self.log_action(ctx.guild, embed)

    @commands.command(name="unmute")
    @commands.has_permissions(moderate_members=True)
    async def unmute(self, ctx, member: discord.Member):
        await member.timeout(None)
        embed = discord.Embed(title="🔊 Unmute", color=discord.Color.green())
        embed.add_field(name="Thành viên", value=member.mention)
        await ctx.send(embed=embed)

    @commands.command(name="lock")
    @commands.has_permissions(manage_channels=True)
    async def lock(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        await channel.set_permissions(ctx.guild.default_role, send_messages=False)
        await ctx.send(f"🔒 Đã khóa kênh {channel.mention}")

    @commands.command(name="unlock")
    @commands.has_permissions(manage_channels=True)
    async def unlock(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        await channel.set_permissions(ctx.guild.default_role, send_messages=True)
        await ctx.send(f"🔓 Đã mở khóa kênh {channel.mention}")

    @commands.command(name="slowmode")
    @commands.has_permissions(manage_channels=True)
    async def slowmode(self, ctx, seconds: int = 0):
        await ctx.channel.edit(slowmode_delay=seconds)
        await ctx.send(f"⏱️ Đã đặt slowmode {seconds}s cho kênh này.")

    @commands.command(name="purge", aliases=["clear"])
    @commands.has_permissions(manage_messages=True)
    async def purge(self, ctx, amount: int = 10):
        deleted = await ctx.channel.purge(limit=amount + 1)
        msg = await ctx.send(f"🗑️ Đã xóa {len(deleted)-1} tin nhắn.")
        await asyncio.sleep(3)
        await msg.delete()

    @commands.command(name="warn")
    @commands.has_permissions(kick_members=True)
    async def warn(self, ctx, member: discord.Member, *, reason="Không có lý do"):
        config = await db.get_config(ctx.guild.id)
        count = await db.add_warn(ctx.guild.id, member.id, ctx.author.id, reason)
        ban_at = config.get("warn_ban_count", 10)
        embed = discord.Embed(title="⚠️ Cảnh cáo", color=discord.Color.yellow())
        embed.add_field(name="Thành viên", value=member.mention)
        embed.add_field(name="Lý do", value=reason, inline=False)
        embed.add_field(name="Tổng warn", value=f"{count}/{ban_at}")
        await ctx.send(embed=embed)
        await self.log_action(ctx.guild, embed)
        if count >= ban_at:
            await member.ban(reason=f"Đủ {ban_at} warn - Auto ban")
            await ctx.send(f"🔨 {member.mention} đã bị auto-ban do đủ {ban_at} warn!")

    @commands.command(name="warnings")
    async def warnings(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        warns = await db.get_warns(ctx.guild.id, member.id)
        embed = discord.Embed(title=f"⚠️ Warns của {member.display_name}", color=discord.Color.yellow())
        if not warns:
            embed.description = "Không có cảnh cáo nào."
        else:
            for i, w in enumerate(warns, 1):
                mod = ctx.guild.get_member(w["mod_id"])
                embed.add_field(
                    name=f"#{i} — {w['timestamp'][:10]}",
                    value=f"**Lý do:** {w['reason']}\n**Mod:** {mod.mention if mod else w['mod_id']}",
                    inline=False
                )
        await ctx.send(embed=embed)

    @commands.command(name="clearwarn")
    @commands.has_permissions(kick_members=True)
    async def clearwarn(self, ctx, member: discord.Member):
        await db.clear_warns(ctx.guild.id, member.id)
        await ctx.send(f"✅ Đã xóa toàn bộ warn của {member.mention}")

    @commands.command(name="serverinfo")
    async def serverinfo(self, ctx):
        g = ctx.guild
        embed = discord.Embed(title=f"📊 {g.name}", color=discord.Color.blurple())
        embed.set_thumbnail(url=g.icon.url if g.icon else None)
        embed.add_field(name="👑 Owner", value=g.owner.mention)
        embed.add_field(name="👥 Members", value=g.member_count)
        embed.add_field(name="📅 Tạo lúc", value=g.created_at.strftime("%d/%m/%Y"))
        embed.add_field(name="📜 Kênh", value=len(g.channels))
        embed.add_field(name="🎭 Roles", value=len(g.roles))
        embed.add_field(name="😀 Emojis", value=len(g.emojis))
        embed.add_field(name="🆔 ID", value=g.id, inline=False)
        embed.add_field(name="🔒 Xác minh", value=str(g.verification_level))
        await ctx.send(embed=embed)

    @commands.command(name="userinfo")
    async def userinfo(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        embed = discord.Embed(title=f"👤 {member}", color=member.color)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="🆔 ID", value=member.id)
        embed.add_field(name="📅 Tham gia Discord", value=member.created_at.strftime("%d/%m/%Y"))
        embed.add_field(name="📅 Vào server", value=member.joined_at.strftime("%d/%m/%Y") if member.joined_at else "N/A")
        roles = [r.mention for r in member.roles[1:]]
        embed.add_field(name=f"🎭 Roles ({len(roles)})", value=", ".join(roles) if roles else "Không có", inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="avatar")
    async def avatar(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        embed = discord.Embed(title=f"🖼️ Avatar của {member}", color=member.color)
        embed.set_image(url=member.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.command(name="addrole")
    @commands.has_permissions(manage_roles=True)
    async def addrole(self, ctx, member: discord.Member, role: discord.Role):
        await member.add_roles(role)
        await ctx.send(f"✅ Đã thêm role {role.mention} cho {member.mention}")

    @commands.command(name="removerole")
    @commands.has_permissions(manage_roles=True)
    async def removerole(self, ctx, member: discord.Member, role: discord.Role):
        await member.remove_roles(role)
        await ctx.send(f"✅ Đã xóa role {role.mention} khỏi {member.mention}")

    @commands.command(name="nick")
    @commands.has_permissions(manage_nicknames=True)
    async def nick(self, ctx, member: discord.Member, *, nickname: str):
        await member.edit(nick=nickname)
        await ctx.send(f"✅ Đã đổi nickname của {member.mention} thành **{nickname}**")

    @commands.command(name="announce")
    @commands.has_permissions(manage_messages=True)
    async def announce(self, ctx, channel: discord.TextChannel, *, message: str):
        embed = discord.Embed(description=message, color=discord.Color.gold())
        embed.set_footer(text=f"Thông báo bởi {ctx.author}")
        await channel.send(embed=embed)
        await ctx.message.add_reaction("✅")

    @commands.command(name="nuke")
    @commands.has_permissions(manage_channels=True)
    async def nuke(self, ctx):
        channel = ctx.channel
        new_ch = await channel.clone(reason=f"Nuke bởi {ctx.author}")
        await channel.delete()
        await new_ch.send(f"💥 Kênh đã được nuke bởi {ctx.author.mention}")

    @commands.command(name="role")
    @commands.has_permissions(manage_roles=True)
    async def role_info(self, ctx, role: discord.Role):
        embed = discord.Embed(title=f"🎭 {role.name}", color=role.color)
        embed.add_field(name="🆔 ID", value=role.id)
        embed.add_field(name="👥 Members", value=len(role.members))
        embed.add_field(name="📅 Tạo lúc", value=role.created_at.strftime("%d/%m/%Y"))
        embed.add_field(name="📌 Mentionable", value="Có" if role.mentionable else "Không")
        embed.add_field(name="📌 Hoisted", value="Có" if role.hoist else "Không")
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Moderation(bot))
