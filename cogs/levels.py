import discord
from discord.ext import commands
import database as db
import json
import random

def xp_needed(level: int) -> int:
    return (level + 1) * 200

LEVEL_COLORS = [
    0x99aab5, 0x2ecc71, 0x3498db, 0x9b59b6, 0xe91e63,
    0xf39c12, 0xe74c3c, 0x1abc9c, 0xff6b35, 0xc0392b
]

class Levels(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cooldowns = {}

    async def ensure_level_roles(self, guild: discord.Guild, config: dict):
        level_roles = json.loads(config.get("level_roles") or "{}")
        for milestone in range(10, 110, 10):
            key = str(milestone)
            if key not in level_roles:
                color_idx = (milestone // 10 - 1) % len(LEVEL_COLORS)
                role = await guild.create_role(
                    name=f"⭐ Level {milestone}",
                    color=discord.Color(LEVEL_COLORS[color_idx]),
                    reason="Level system auto-role"
                )
                level_roles[key] = role.id
        await db.set_config(guild.id, "level_roles", json.dumps(level_roles))
        return level_roles

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        key = (message.guild.id, message.author.id)
        import time
        now = time.time()
        if now - self.cooldowns.get(key, 0) < 60:
            return
        self.cooldowns[key] = now

        config = await db.get_config(message.guild.id)
        amount = 2
        vip_role_id = config.get("vip_role")
        if vip_role_id:
            vip_role = message.guild.get_role(vip_role_id)
            if vip_role and vip_role in message.author.roles:
                amount = int(2 * config.get("vip_xp_multiplier", 2.0))

        data = await db.add_xp(message.guild.id, message.author.id, amount)
        current_level = data["level"]
        current_xp = data["xp"]
        needed = xp_needed(current_level)

        if current_xp >= needed:
            new_level = current_level + 1
            leftover = current_xp - needed
            await db.set_level(message.guild.id, message.author.id, new_level, leftover)

            embed = discord.Embed(
                title="🎉 Lên Level!",
                description=f"{message.author.mention} đã lên **Level {new_level}**!",
                color=discord.Color.gold()
            )
            embed.set_thumbnail(url=message.author.display_avatar.url)
            await message.channel.send(embed=embed, delete_after=10)

            await self.assign_level_role(message.guild, message.author, new_level, config)

    async def assign_level_role(self, guild: discord.Guild, member: discord.Member, level: int, config: dict):
        level_roles = json.loads(config.get("level_roles") or "{}")
        if not level_roles:
            level_roles = await self.ensure_level_roles(guild, config)

        milestone = (level // 10) * 10
        if milestone > 0:
            role_id = level_roles.get(str(milestone))
            if role_id:
                role = guild.get_role(role_id)
                if role and role not in member.roles:
                    old_milestones = [str(m) for m in range(10, milestone, 10)]
                    old_roles = [guild.get_role(level_roles[m]) for m in old_milestones if m in level_roles and guild.get_role(level_roles[m])]
                    if old_roles:
                        await member.remove_roles(*old_roles, reason="Level up")
                    await member.add_roles(role, reason=f"Đạt level {milestone}")

    @commands.command(name="rank")
    async def rank(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        data = await db.get_xp(ctx.guild.id, member.id)
        level = data["level"]
        xp = data["xp"]
        needed = xp_needed(level)
        msgs = data["messages"]

        bar_filled = int((xp / needed) * 20)
        bar = "█" * bar_filled + "░" * (20 - bar_filled)

        embed = discord.Embed(title=f"📊 Rank của {member.display_name}", color=discord.Color.blurple())
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="🌟 Level", value=level)
        embed.add_field(name="✨ XP", value=f"{xp}/{needed}")
        embed.add_field(name="💬 Tin nhắn", value=msgs)
        embed.add_field(name="📈 Tiến trình", value=f"`[{bar}]`", inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="leaderboard", aliases=["lb"])
    async def leaderboard(self, ctx):
        rows = await db.get_leaderboard(ctx.guild.id, 10)
        embed = discord.Embed(title=f"🏆 Bảng xếp hạng — {ctx.guild.name}", color=discord.Color.gold())
        medals = ["🥇", "🥈", "🥉"]
        for i, row in enumerate(rows):
            member = ctx.guild.get_member(row["user_id"])
            name = member.display_name if member else f"User {row['user_id']}"
            medal = medals[i] if i < 3 else f"#{i+1}"
            embed.add_field(
                name=f"{medal} {name}",
                value=f"Level **{row['level']}** | XP: {row['xp']}",
                inline=False
            )
        if not rows:
            embed.description = "Chưa có dữ liệu nào."
        await ctx.send(embed=embed)

    @commands.command(name="setxp")
    @commands.has_permissions(administrator=True)
    async def setxp(self, ctx, member: discord.Member, amount: int):
        data = await db.set_xp_absolute(ctx.guild.id, member.id, amount)
        await ctx.send(f"✅ Đã đặt XP của {member.mention} thành **{amount}** (Level {data['level']})")

    @commands.command(name="addxp")
    @commands.has_permissions(administrator=True)
    async def addxp(self, ctx, member: discord.Member, amount: int):
        data = await db.add_xp(ctx.guild.id, member.id, amount)
        await ctx.send(f"✅ Đã cộng thêm {amount} XP cho {member.mention} (tổng: {data['xp']} XP, Level {data['level']})")

    @commands.command(name="levelroles")
    @commands.has_permissions(administrator=True)
    async def levelroles(self, ctx):
        config = await db.get_config(ctx.guild.id)
        level_roles = await self.ensure_level_roles(ctx.guild, config)
        embed = discord.Embed(title="🎭 Level Roles", color=discord.Color.blurple())
        for lvl, role_id in sorted(level_roles.items(), key=lambda x: int(x[0])):
            role = ctx.guild.get_role(role_id)
            embed.add_field(name=f"Level {lvl}", value=role.mention if role else "Đã xóa")
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Levels(bot))
