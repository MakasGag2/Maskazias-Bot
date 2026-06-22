import discord
from discord.ext import commands
import database as db
import os

ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")

class Welcome(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.invite_cache = {}

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            await self.cache_invites(guild)

    async def cache_invites(self, guild: discord.Guild):
        try:
            invites = await guild.invites()
            self.invite_cache[guild.id] = {inv.code: inv.uses for inv in invites}
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        config = await db.get_config(guild.id)
        ch_id = config.get("welcome_channel")

        inviter = None
        try:
            new_invites = await guild.invites()
            old_invites = self.invite_cache.get(guild.id, {})
            for inv in new_invites:
                old_uses = old_invites.get(inv.code, 0)
                if inv.uses > old_uses:
                    inviter = inv.inviter
                    break
            self.invite_cache[guild.id] = {inv.code: inv.uses for inv in new_invites}
        except Exception:
            pass

        if ch_id:
            ch = guild.get_channel(ch_id)
            if ch:
                embed = discord.Embed(
                    title="🎉 Chào mừng thành viên mới!",
                    description=(
                        f"**Chào mừng {member.mention} đến với Maskazias Community!**\n"
                        f"Chúc bạn có một trải nghiệm thật vui vẻ.\n\n"
                        f"Vui lòng chọn các role cần thiết tại kênh chọn-role của server.\n\n"
                        f"{'👤 Được mời bởi: **' + str(inviter) + '**' if inviter else ''}"
                    ),
                    color=discord.Color.green()
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text=f"Member #{guild.member_count}")

                gif_path = os.path.join(ASSETS_DIR, "welcome.gif")
                if os.path.exists(gif_path):
                    try:
                        with open(gif_path, "rb") as f:
                            file = discord.File(f, filename="welcome.gif")
                        embed.set_image(url="attachment://welcome.gif")
                        await ch.send(file=file, embed=embed)
                    except Exception:
                        await ch.send(embed=embed)
                else:
                    await ch.send(embed=embed)

        log_ch_id = config.get("log_channel")
        if log_ch_id:
            log_ch = guild.get_channel(log_ch_id)
            if log_ch:
                log_embed = discord.Embed(
                    title="📥 Thành viên tham gia",
                    description=f"{member.mention} | {member}",
                    color=discord.Color.green()
                )
                log_embed.set_thumbnail(url=member.display_avatar.url)
                log_embed.add_field(name="Account tạo lúc", value=member.created_at.strftime("%d/%m/%Y %H:%M"))
                if inviter:
                    log_embed.add_field(name="Được mời bởi", value=f"{inviter} ({inviter.id})")
                await log_ch.send(embed=log_embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        guild = member.guild
        config = await db.get_config(guild.id)
        log_ch_id = config.get("log_channel")
        if log_ch_id:
            ch = guild.get_channel(log_ch_id)
            if ch:
                embed = discord.Embed(
                    title="📤 Thành viên rời đi",
                    description=f"{member.mention} | {member}",
                    color=discord.Color.red()
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.add_field(name="Vào lúc", value=member.joined_at.strftime("%d/%m/%Y %H:%M") if member.joined_at else "N/A")
                roles = [r.mention for r in member.roles[1:]]
                embed.add_field(name="Roles", value=", ".join(roles) if roles else "Không có", inline=False)
                await ch.send(embed=embed)

    @commands.command(name="setwelcome")
    @commands.has_permissions(administrator=True)
    async def setwelcome(self, ctx, channel: discord.TextChannel):
        await db.set_config(ctx.guild.id, "welcome_channel", channel.id)
        await ctx.send(f"✅ Đã đặt kênh chào mừng là {channel.mention}")

    @commands.command(name="testwelcome")
    @commands.has_permissions(administrator=True)
    async def testwelcome(self, ctx):
        await self.on_member_join(ctx.author)
        await ctx.send("✅ Đã gửi tin nhắn chào mừng thử nghiệm!")

async def setup(bot):
    await bot.add_cog(Welcome(bot))
