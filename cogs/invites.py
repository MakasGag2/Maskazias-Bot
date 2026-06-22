import discord
from discord.ext import commands
import database as db
import aiosqlite
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "bot.db")

async def get_invite_count(guild_id: int, user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
        async with db_conn.execute(
            "SELECT SUM(uses) FROM invites WHERE guild_id=? AND inviter_id=?",
            (guild_id, user_id)
        ) as cur:
            row = await cur.fetchone()
            total = row[0] or 0
        async with db_conn.execute(
            "SELECT COUNT(*) FROM invite_joins WHERE guild_id=? AND inviter_id=? AND left_at IS NULL",
            (guild_id, user_id)
        ) as cur:
            row = await cur.fetchone()
            active = row[0] or 0
        async with db_conn.execute(
            "SELECT COUNT(*) FROM invite_joins WHERE guild_id=? AND inviter_id=? AND left_at IS NOT NULL",
            (guild_id, user_id)
        ) as cur:
            row = await cur.fetchone()
            left = row[0] or 0
    return {"total": total, "active": active, "left": left}

async def get_invite_leaderboard(guild_id: int, limit: int = 10):
    async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
        async with db_conn.execute(
            """SELECT inviter_id, COUNT(*) as joins
               FROM invite_joins
               WHERE guild_id=? AND left_at IS NULL
               GROUP BY inviter_id
               ORDER BY joins DESC LIMIT ?""",
            (guild_id, limit)
        ) as cur:
            return await cur.fetchall()

class Invites(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.invite_cache = {}

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            await self._cache(guild)

    async def _cache(self, guild: discord.Guild):
        try:
            invites = await guild.invites()
            self.invite_cache[guild.id] = {inv.code: inv for inv in invites}
            async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
                for inv in invites:
                    if inv.inviter:
                        await db_conn.execute(
                            "INSERT OR REPLACE INTO invites (guild_id, invite_code, inviter_id, uses) VALUES (?,?,?,?)",
                            (guild.id, inv.code, inv.inviter.id, inv.uses)
                        )
                await db_conn.commit()
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite):
        if invite.guild:
            if invite.guild.id not in self.invite_cache:
                self.invite_cache[invite.guild.id] = {}
            self.invite_cache[invite.guild.id][invite.code] = invite
            if invite.inviter:
                async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
                    await db_conn.execute(
                        "INSERT OR REPLACE INTO invites (guild_id, invite_code, inviter_id, uses) VALUES (?,?,?,?)",
                        (invite.guild.id, invite.code, invite.inviter.id, invite.uses)
                    )
                    await db_conn.commit()

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite):
        if invite.guild and invite.guild.id in self.invite_cache:
            self.invite_cache[invite.guild.id].pop(invite.code, None)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        inviter = None
        used_code = None

        try:
            new_invites = await guild.invites()
            old_cache = self.invite_cache.get(guild.id, {})
            for inv in new_invites:
                old = old_cache.get(inv.code)
                if old and inv.uses > old.uses:
                    inviter = inv.inviter
                    used_code = inv.code
                    break
                elif not old and inv.uses > 0:
                    inviter = inv.inviter
                    used_code = inv.code
                    break
            self.invite_cache[guild.id] = {inv.code: inv for inv in new_invites}
        except Exception:
            pass

        if inviter and used_code:
            async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
                await db_conn.execute(
                    "UPDATE invites SET uses = uses + 1 WHERE guild_id=? AND invite_code=?",
                    (guild.id, used_code)
                )
                await db_conn.execute(
                    "INSERT OR IGNORE INTO invite_joins (guild_id, member_id, inviter_id, invite_code) VALUES (?,?,?,?)",
                    (guild.id, member.id, inviter.id, used_code)
                )
                await db_conn.commit()

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        guild = member.guild
        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            await db_conn.execute(
                "UPDATE invite_joins SET left_at = CURRENT_TIMESTAMP WHERE guild_id=? AND member_id=? AND left_at IS NULL",
                (guild.id, member.id)
            )
            await db_conn.commit()

    @commands.command(name="invites")
    async def invites(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        data = await get_invite_count(ctx.guild.id, member.id)
        embed = discord.Embed(
            title=f"📨 Invite của {member.display_name}",
            color=discord.Color.blurple()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="✅ Còn ở lại", value=str(data["active"]))
        embed.add_field(name="❌ Đã rời đi", value=str(data["left"]))
        embed.add_field(name="📊 Tổng cộng", value=str(data["total"]))
        await ctx.send(embed=embed)

    @commands.command(name="inviteleaderboard", aliases=["invitelb", "ilb"])
    async def invitelb(self, ctx):
        rows = await get_invite_leaderboard(ctx.guild.id, 10)
        embed = discord.Embed(
            title=f"🏆 Bảng xếp hạng Invite — {ctx.guild.name}",
            color=discord.Color.gold()
        )
        medals = ["🥇", "🥈", "🥉"]
        if not rows:
            embed.description = "Chưa có dữ liệu invite nào."
        for i, (uid, count) in enumerate(rows):
            member = ctx.guild.get_member(uid)
            name = member.display_name if member else f"User {uid}"
            medal = medals[i] if i < 3 else f"#{i+1}"
            embed.add_field(name=f"{medal} {name}", value=f"**{count}** người", inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="inviteinfo")
    async def inviteinfo(self, ctx, code: str = None):
        try:
            invites = await ctx.guild.invites()
        except Exception:
            return await ctx.send("❌ Không thể lấy danh sách invite.")
        if code:
            inv = next((i for i in invites if i.code == code), None)
            if not inv:
                return await ctx.send("❌ Không tìm thấy invite code này.")
            embed = discord.Embed(title=f"📨 Invite: {inv.code}", color=discord.Color.blurple())
            embed.add_field(name="Người tạo", value=str(inv.inviter) if inv.inviter else "Không rõ")
            embed.add_field(name="Số lần dùng", value=str(inv.uses))
            embed.add_field(name="Tối đa", value=str(inv.max_uses) if inv.max_uses else "Vô hạn")
            embed.add_field(name="Kênh", value=inv.channel.mention if inv.channel else "N/A")
            embed.add_field(name="Hết hạn", value=inv.expires_at.strftime("%d/%m/%Y %H:%M") if inv.expires_at else "Không bao giờ")
            await ctx.send(embed=embed)
        else:
            embed = discord.Embed(title=f"📨 Danh sách Invite — {ctx.guild.name}", color=discord.Color.blurple())
            for inv in invites[:15]:
                inviter = str(inv.inviter) if inv.inviter else "N/A"
                embed.add_field(
                    name=f"`{inv.code}`",
                    value=f"👤 {inviter} | 🔢 {inv.uses} lần | 📌 {inv.channel.mention if inv.channel else 'N/A'}",
                    inline=False
                )
            if not invites:
                embed.description = "Không có invite nào."
            await ctx.send(embed=embed)

    @commands.command(name="resetinvites")
    @commands.has_permissions(administrator=True)
    async def resetinvites(self, ctx, member: discord.Member = None):
        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            if member:
                await db_conn.execute(
                    "DELETE FROM invite_joins WHERE guild_id=? AND inviter_id=?",
                    (ctx.guild.id, member.id)
                )
                await db_conn.execute(
                    "UPDATE invites SET uses=0 WHERE guild_id=? AND inviter_id=?",
                    (ctx.guild.id, member.id)
                )
                await ctx.send(f"✅ Đã reset invite của {member.mention}")
            else:
                await db_conn.execute("DELETE FROM invite_joins WHERE guild_id=?", (ctx.guild.id,))
                await db_conn.execute("UPDATE invites SET uses=0 WHERE guild_id=?", (ctx.guild.id,))
                await ctx.send("✅ Đã reset toàn bộ invite của server!")
            await db_conn.commit()

async def setup(bot):
    await bot.add_cog(Invites(bot))
