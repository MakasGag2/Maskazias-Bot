import discord
from discord.ext import commands
import asyncio
import os
import sys
import database as db
from dotenv import load_dotenv

# Thêm đường dẫn để tìm cog
sys.path.append(os.path.dirname(__file__))

# Load .env (chỉ dùng khi chạy local, DisCloud dùng env riêng)
load_dotenv()

# Lấy token từ biến môi trường
TOKEN = os.environ.get("DISCORD_TOKEN")

COGS = [
    "cogs.moderation",
    "cogs.levels",
    "cogs.giveaway",
    "cogs.tickets",
    "cogs.welcome",
    "cogs.logs",
    "cogs.antispam",
    "cogs.roles",
    "cogs.invites",
    "cogs.verify",
]

BOTINFO_TEXT = """
╔══════════════════════════════════════════════╗
║         🤖 MASKAZIAS BOT — BOTINFO           ║
╚══════════════════════════════════════════════╝

📌 PREFIX: ?

🛡️ MOD COMMANDS
  ?kick @user [lý do]       — Kick thành viên
  ?ban @user [lý do]        — Ban thành viên
  ?unban [user_id]           — Unban thành viên
  ?massban @u1 @u2 ...       — Ban hàng loạt
  ?mute @user [phút] [lý do] — Mute thành viên
  ?unmute @user              — Unmute thành viên
  ?lock [#kênh]              — Khóa kênh
  ?unlock [#kênh]            — Mở kênh
  ?slowmode [giây]           — Slowmode kênh
  ?purge [số]                — Xóa tin nhắn
  ?nuke                      — Xóa & clone kênh
  ?nick @user [tên]          — Đổi nickname
  ?addrole @user @role       — Thêm role
  ?removerole @user @role    — Gỡ role
  ?announce #kênh [nội dung] — Thông báo
  ?role @role                — Xem thông tin role

⚠️ WARN SYSTEM
  ?warn @user [lý do]   — Cảnh cáo (tự ban sau 10 warn)
  ?warnings [@user]      — Xem warn
  ?clearwarn @user       — Xóa toàn bộ warn

📊 INFO COMMANDS
  ?serverinfo   — Thông tin server
  ?userinfo [@user] — Thông tin thành viên
  ?avatar [@user]   — Xem avatar

🎉 GIVEAWAY
  ?giveaway [#kênh]     — Tạo giveaway (alias: ?gw)
                          → Mở form điền: thời gian, số người, phần thưởng
                          → Điều kiện tuỳ chọn (để trống nếu không dùng):
                             role=@TênRole
                             messages=100
                             invites=5  ← invite trong thời gian GW
  ?gend [message_id]    — Kết thúc sớm
  ?greroll [message_id] — Reroll người thắng
  ?glist                — Xem danh sách GW đang chạy

🎫 TICKET SYSTEM
  ?addticket            — Thiết lập kênh ticket
  ?addroleshop @role    — Role có thể xem ticket mua hàng
  ?addroletryout @role  — Role có thể xem ticket tryout
  ?closeticket          — Đóng ticket
  ?renameticket [tên]   — Đổi tên ticket
  ?adduserticket @user  — Thêm người vào ticket
  ?transcript           — Lưu log ticket

📈 LEVEL SYSTEM
  ?rank [@user]     — Xem level
  ?leaderboard      — Bảng xếp hạng
  ?setxp @user [số] — Đặt XP cụ thể (Admin)
  ?addxp @user [số] — Cộng thêm XP (Admin)
  ?levelroles       — Xem các level role

🎭 ROLE PICKER
  ?pickrole [#kênh] — Thêm hệ thống chọn role vào kênh

🎉 WELCOME & LOG
  ?setwelcome #kênh — Đặt kênh chào mừng
  ?testwelcome      — Test welcome
  ?setlog #kênh     — Đặt kênh log thành viên (join/leave)
  ?setmodlog #kênh  — Đặt kênh log mod (ban/kick/mute/edit...)
  ?setuplog         — Tự tạo toàn bộ hệ thống log

🤖 ANTI-SPAM
  ?setantibot [#kênh] — Thiết lập kênh Anti Bot Spam

✅ VERIFY SYSTEM
  ?setupverify              — Thiết lập toàn bộ hệ thống verify
                              (tạo role, kênh, gán cho tất cả thành viên)
  ?verifystatus             — Xem danh sách thành viên chưa verify
  ?verifycheck              — Chạy kiểm tra verify thủ công (Admin)
  ?forceremovemember @user  — Kick thủ công người chưa verify

📨 INVITE TRACKING
  ?invites [@user]          — Xem số invite của mình/người khác
  ?inviteleaderboard        — BXH invite server (alias: ?ilb)
  ?inviteinfo [code]        — Xem thông tin invite / danh sách
  ?resetinvites [@user]     — Reset invite (Admin)

ℹ️ GENERAL
  ?botinfo — Xem danh sách lệnh này
"""

class MaskaziasBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(
            command_prefix="?",
            intents=intents,
            help_command=None,
        )

    async def setup_hook(self):
        await db.init_db()
        for cog in COGS:
            try:
                await self.load_extension(cog)
                print(f"✅ Loaded cog: {cog}")
            except Exception as e:
                print(f"❌ Failed to load {cog}: {e}")

    async def on_ready(self):
        print(f"✅ Bot đã sẵn sàng: {self.user} ({self.user.id})")
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="Maskazias Community | ?botinfo"
            )
        )

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ Bạn không có quyền sử dụng lệnh này.")
        elif isinstance(error, commands.MemberNotFound):
            await ctx.send("❌ Không tìm thấy thành viên.")
        elif isinstance(error, commands.ChannelNotFound):
            await ctx.send("❌ Không tìm thấy kênh. Hãy dùng **mention kênh** (#tên-kênh) hoặc **ID kênh** hợp lệ.")
        elif isinstance(error, commands.RoleNotFound):
            await ctx.send("❌ Không tìm thấy role. Hãy dùng **mention role** (@tên-role) hoặc **ID role** hợp lệ.")
        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"❌ Tham số không hợp lệ. Dùng `?botinfo` để xem hướng dẫn.")
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"❌ Thiếu tham số. Dùng `?botinfo` để xem hướng dẫn.")
        elif isinstance(error, commands.CommandNotFound):
            pass
        else:
            print(f"Lỗi không xác định: {error}")

bot = MaskaziasBot()

@bot.command(name="botinfo")
async def botinfo(ctx):
    chunks = [BOTINFO_TEXT[i:i+1900] for i in range(0, len(BOTINFO_TEXT), 1900)]
    for chunk in chunks:
        await ctx.send(f"```\n{chunk}\n```")

@bot.command(name="ping")
async def ping(ctx):
    await ctx.send(f"🏓 Pong! **{round(bot.latency * 1000)}ms**")

@bot.command(name="invite")
async def invite(ctx):
    perms = discord.Permissions(administrator=True)
    url = discord.utils.oauth_url(bot.user.id, permissions=perms)
    await ctx.send(f"📨 Mời bot vào server: {url}")

@bot.command(name="setvip")
@commands.has_permissions(administrator=True)
async def setvip(ctx, role: discord.Role, multiplier: float = 2.0):
    import database as db
    await db.set_config(ctx.guild.id, "vip_role", role.id)
    await db.set_config(ctx.guild.id, "vip_xp_multiplier", multiplier)
    await ctx.send(f"✅ Role {role.mention} được đặt là VIP với hệ số XP x{multiplier}")

if __name__ == "__main__":
    if not TOKEN:
        print("❌ Không tìm thấy DISCORD_TOKEN trong biến môi trường!")
        print("Vui lòng đặt DISCORD_TOKEN trong biến môi trường.")
        exit(1)
    bot.run(TOKEN)