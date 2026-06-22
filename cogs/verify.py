import discord
from discord.ext import commands, tasks
import aiosqlite
import database as db
import os
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "bot.db")

MEMBER_ROLE_NAME   = "member"
VERIFIED_ROLE_NAME = "Maskazias's Member"
URGENT_ROLE_NAME   = "verify-ngay-lập-tức"
TWO_WEEKS          = timedelta(weeks=2)
FOUR_WEEKS         = timedelta(weeks=4)


# ─────────────────────────────────────────────────────────
# Persistent verify button (dùng ở cả 2 kênh)
# ─────────────────────────────────────────────────────────
class VerifyButton(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="✅  Verify — Trở thành thành viên chính thức",
        style=discord.ButtonStyle.success,
        custom_id="verify_member_btn"
    )
    async def verify_btn(self, interaction: discord.Interaction, _: discord.ui.Button):
        guild  = interaction.guild
        member = interaction.user

        config           = await db.get_config(guild.id)
        member_role_id   = config.get("verify_member_role")
        verified_role_id = config.get("verify_verified_role")
        urgent_role_id   = config.get("verify_urgent_role")

        member_role   = guild.get_role(member_role_id)   if member_role_id   else None
        verified_role = guild.get_role(verified_role_id) if verified_role_id else None
        urgent_role   = guild.get_role(urgent_role_id)   if urgent_role_id   else None

        if not verified_role:
            await interaction.response.send_message(
                "❌ Hệ thống verify chưa được thiết lập. Nhờ admin chạy `?setupverify`.",
                ephemeral=True
            )
            return

        if verified_role in member.roles:
            await interaction.response.send_message("✅ Bạn đã verify rồi!", ephemeral=True)
            return

        try:
            await member.add_roles(verified_role, reason="Verified via button")
            if member_role and member_role in member.roles:
                await member.remove_roles(member_role, reason="Verified — gỡ role pending")
            if urgent_role and urgent_role in member.roles:
                await member.remove_roles(urgent_role, reason="Verified — gỡ role urgent")
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Bot thiếu quyền để gán role. Nhờ admin kiểm tra.", ephemeral=True
            )
            return
        except Exception as e:
            await interaction.response.send_message(f"❌ Lỗi: {e}", ephemeral=True)
            return

        async with aiosqlite.connect(DB_PATH, timeout=30) as conn:
            await conn.execute(
                "DELETE FROM verify_tracking WHERE guild_id=? AND user_id=?",
                (guild.id, member.id)
            )
            await conn.commit()

        await interaction.response.send_message(
            f"🎉 Chào mừng bạn chính thức gia nhập **{guild.name}**!\n"
            f"Bạn đã nhận role {verified_role.mention} và có thể truy cập tất cả kênh.",
            ephemeral=True
        )
        try:
            await member.send(
                f"✅ Bạn đã verify thành công tại **{guild.name}**!\n"
                "Chào mừng bạn đến với cộng đồng chính thức 🎉"
            )
        except Exception:
            pass


# ─────────────────────────────────────────────────────────
# Cog
# ─────────────────────────────────────────────────────────
class Verify(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._last_ping: dict = {}
        self.check_unverified.start()

    def cog_unload(self):
        self.check_unverified.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        self.bot.add_view(VerifyButton())

    async def _get_or_create_role(self, guild, name, **kwargs):
        role = discord.utils.get(guild.roles, name=name)
        if not role:
            role = await guild.create_role(name=name, **kwargs)
        return role

    # ───────────────────────────────────────────
    # ?setupverify
    # ───────────────────────────────────────────
    @commands.command(name="setupverify")
    @commands.has_permissions(administrator=True)
    async def setupverify(self, ctx):
        guild = ctx.guild
        msg = await ctx.send("⚙️ Đang thiết lập hệ thống verify...")

        # 1. Tạo roles
        member_role = await self._get_or_create_role(
            guild, MEMBER_ROLE_NAME,
            color=discord.Color.greyple(),
            reason="Verify system — pending role"
        )
        verified_role = await self._get_or_create_role(
            guild, VERIFIED_ROLE_NAME,
            color=discord.Color.green(),
            reason="Verify system — verified role"
        )
        urgent_role = await self._get_or_create_role(
            guild, URGENT_ROLE_NAME,
            color=discord.Color.red(),
            reason="Verify system — urgent role"
        )

        # 2. Tạo / cập nhật kênh verify-thành-viên
        verify_ow = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member_role:        discord.PermissionOverwrite(view_channel=True,  send_messages=False, read_message_history=True),
            urgent_role:        discord.PermissionOverwrite(view_channel=True,  send_messages=False, read_message_history=True),
            verified_role:      discord.PermissionOverwrite(view_channel=False),
            guild.me:           discord.PermissionOverwrite(view_channel=True,  send_messages=True,  manage_messages=True),
        }
        verify_ch = discord.utils.get(guild.text_channels, name="verify-thành-viên")
        if not verify_ch:
            verify_ch = await guild.create_text_channel(
                "verify-thành-viên", overwrites=verify_ow,
                topic="Nhấn nút bên dưới để verify và trở thành thành viên chính thức!"
            )
        else:
            await verify_ch.edit(overwrites=verify_ow)

        # 3. Tạo / cập nhật kênh verify-ngay-lập-tức
        urgent_ow = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            urgent_role:        discord.PermissionOverwrite(view_channel=True,  send_messages=False, read_message_history=True),
            verified_role:      discord.PermissionOverwrite(view_channel=False),
            guild.me:           discord.PermissionOverwrite(view_channel=True,  send_messages=True,  manage_channels=True),
        }
        urgent_ch = discord.utils.get(guild.text_channels, name="verify-ngay-lập-tức")
        if not urgent_ch:
            urgent_ch = await guild.create_text_channel(
                "verify-ngay-lập-tức", overwrites=urgent_ow,
                topic="Bạn đã ở server 2 tuần chưa verify! Verify ngay hoặc bị kick sau 2 tuần!"
            )
        else:
            await urgent_ch.edit(overwrites=urgent_ow)

        # 4. Ẩn TẤT CẢ kênh/category khác khỏi role "member"
        await msg.edit(content="⚙️ Đang cập nhật quyền kênh (có thể mất vài giây)...")
        skip_ids = {verify_ch.id, urgent_ch.id}
        for ch in guild.channels:
            if ch.id in skip_ids:
                continue
            ow = ch.overwrites_for(member_role)
            if ow.view_channel is not False:
                try:
                    await ch.set_permissions(member_role, view_channel=False)
                except Exception:
                    pass

        # 5. Lưu config
        await db.set_config(guild.id, "verify_member_role",    member_role.id)
        await db.set_config(guild.id, "verify_verified_role",  verified_role.id)
        await db.set_config(guild.id, "verify_urgent_role",    urgent_role.id)
        await db.set_config(guild.id, "verify_channel",        verify_ch.id)
        await db.set_config(guild.id, "verify_urgent_channel", urgent_ch.id)

        # 6. Gán role "member" cho tất cả chưa verify
        await msg.edit(content="⚙️ Đang gán role member cho thành viên...")
        count = 0
        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        async with aiosqlite.connect(DB_PATH, timeout=30) as conn:
            for m in guild.members:
                if m.bot or verified_role in m.roles:
                    continue
                if member_role not in m.roles:
                    try:
                        await m.add_roles(member_role, reason="Verify system setup")
                        count += 1
                    except Exception:
                        pass
                await conn.execute(
                    "INSERT OR IGNORE INTO verify_tracking (guild_id, user_id, member_role_given_at) VALUES (?,?,?)",
                    (guild.id, m.id, now_str)
                )
            await conn.commit()

        # 7. Gửi embed+button trong kênh verify
        old_id = (await db.get_config(guild.id)).get("verify_message_id")
        if old_id:
            try:
                await (await verify_ch.fetch_message(old_id)).delete()
            except Exception:
                pass

        embed_verify = discord.Embed(
            title="✅  VERIFY — TRỞ THÀNH THÀNH VIÊN CHÍNH THỨC",
            description=(
                f"Chào mừng đến với **Maskazias Community**!\n\n"
                f"Để truy cập tất cả các kênh, hãy bấm nút **Verify** bên dưới.\n\n"
                f"Sau khi verify bạn sẽ:\n"
                f"• Nhận role **{VERIFIED_ROLE_NAME}**\n"
                f"• Truy cập được tất cả kênh của server\n"
                f"• Role `member` sẽ tự động được gỡ\n\n"
                f"⚠️ Không verify trong **2 tuần** → nhận cảnh báo khẩn cấp\n"
                f"⚠️ Không verify trong **4 tuần** → bị **kick** khỏi server"
            ),
            color=discord.Color.gold()
        )
        embed_verify.set_footer(text="Maskazias Community | Hệ thống Verify")
        verify_msg = await verify_ch.send(embed=embed_verify, view=VerifyButton())
        await db.set_config(guild.id, "verify_message_id", verify_msg.id)

        # 8. Gửi embed+button trong kênh urgent
        old_urg_id = (await db.get_config(guild.id)).get("verify_urgent_message_id")
        if old_urg_id:
            try:
                await (await urgent_ch.fetch_message(old_urg_id)).delete()
            except Exception:
                pass

        embed_urgent = discord.Embed(
            title="🚨  VERIFY NGAY LẬP TỨC!",
            description=(
                "Bạn đã ở server hơn **2 tuần** mà chưa verify!\n\n"
                "**Bấm nút Verify bên dưới ngay** để nhận role thành viên.\n\n"
                "⚠️ Nếu không verify trong **2 tuần tới**, bạn sẽ bị **KICK** khỏi server!"
            ),
            color=discord.Color.red()
        )
        urgent_msg = await urgent_ch.send(embed=embed_urgent, view=VerifyButton())
        await db.set_config(guild.id, "verify_urgent_message_id", urgent_msg.id)

        await msg.edit(content=(
            f"✅ **Thiết lập xong!**\n"
            f"• Role chờ verify: {member_role.mention}\n"
            f"• Role đã verify: {verified_role.mention}\n"
            f"• Role khẩn cấp: {urgent_role.mention}\n"
            f"• Kênh verify: {verify_ch.mention}\n"
            f"• Kênh khẩn cấp: {urgent_ch.mention}\n"
            f"• Đã gán role `member` cho **{count}** thành viên\n\n"
            f"📌 Thành viên mới vào server sẽ tự động được gán role `member`!"
        ))

    # ───────────────────────────────────────────
    # Auto-assign "member" khi thành viên mới vào
    # ───────────────────────────────────────────
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        config       = await db.get_config(member.guild.id)
        role_id      = config.get("verify_member_role")
        verified_id  = config.get("verify_verified_role")
        if not role_id:
            return
        role         = member.guild.get_role(role_id)
        verified_role = member.guild.get_role(verified_id) if verified_id else None
        if role and (not verified_role or verified_role not in member.roles):
            try:
                await member.add_roles(role, reason="Auto-assign pending verify role")
            except Exception:
                pass
            now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            async with aiosqlite.connect(DB_PATH, timeout=30) as conn:
                await conn.execute(
                    "INSERT OR IGNORE INTO verify_tracking (guild_id, user_id, member_role_given_at) VALUES (?,?,?)",
                    (member.guild.id, member.id, now_str)
                )
                await conn.commit()

    # ───────────────────────────────────────────
    # Background task: chạy mỗi giờ
    # ───────────────────────────────────────────
    @tasks.loop(hours=1)
    async def check_unverified(self):
        now = datetime.utcnow()

        async with aiosqlite.connect(DB_PATH, timeout=30) as conn:
            conn.row_factory = aiosqlite.Row

            # ── A. Mới quá 2 tuần → cấp urgent role + ping lần đầu ──
            two_weeks_ago  = (now - TWO_WEEKS).strftime("%Y-%m-%d %H:%M:%S")
            four_weeks_ago = (now - FOUR_WEEKS).strftime("%Y-%m-%d %H:%M:%S")

            async with conn.execute(
                "SELECT guild_id, user_id FROM verify_tracking "
                "WHERE warned_at IS NULL AND member_role_given_at <= ?",
                (two_weeks_ago,)
            ) as cur:
                to_warn = await cur.fetchall()

            for row in to_warn:
                guild  = self.bot.get_guild(row["guild_id"])
                if not guild:
                    continue
                config = await db.get_config(guild.id)
                member = guild.get_member(row["user_id"])
                if not member:
                    continue

                verified_id   = config.get("verify_verified_role")
                verified_role = guild.get_role(verified_id) if verified_id else None
                if verified_role and verified_role in member.roles:
                    await conn.execute(
                        "DELETE FROM verify_tracking WHERE guild_id=? AND user_id=?",
                        (guild.id, member.id)
                    )
                    continue

                # Cấp urgent role
                urgent_role_id = config.get("verify_urgent_role")
                urgent_role    = guild.get_role(urgent_role_id) if urgent_role_id else None
                if urgent_role and urgent_role not in member.roles:
                    try:
                        await member.add_roles(urgent_role, reason="2 tuần chưa verify")
                    except Exception:
                        pass

                # Ping trong kênh urgent
                urgent_ch_id = config.get("verify_urgent_channel")
                urgent_ch    = guild.get_channel(urgent_ch_id) if urgent_ch_id else None
                if urgent_ch:
                    await urgent_ch.send(
                        f"⚠️ {member.mention} Bạn đã ở server **2 tuần** mà chưa verify!\n"
                        f"Bấm nút **Verify** bên trên ngay, còn **14 ngày** trước khi bị kick!",
                        delete_after=3600
                    )

                await conn.execute(
                    "UPDATE verify_tracking SET warned_at=? WHERE guild_id=? AND user_id=?",
                    (now.strftime("%Y-%m-%d %H:%M:%S"), guild.id, member.id)
                )

            # ── B. Đang trong giai đoạn khẩn cấp → ping liên tục mỗi giờ ──
            async with conn.execute(
                "SELECT guild_id, user_id, warned_at FROM verify_tracking "
                "WHERE warned_at IS NOT NULL AND member_role_given_at > ?",
                (four_weeks_ago,)
            ) as cur:
                to_ping = await cur.fetchall()

            for row in to_ping:
                guild  = self.bot.get_guild(row["guild_id"])
                if not guild:
                    continue
                config = await db.get_config(guild.id)
                member = guild.get_member(row["user_id"])
                if not member:
                    continue

                verified_id   = config.get("verify_verified_role")
                verified_role = guild.get_role(verified_id) if verified_id else None
                if verified_role and verified_role in member.roles:
                    await conn.execute(
                        "DELETE FROM verify_tracking WHERE guild_id=? AND user_id=?",
                        (guild.id, member.id)
                    )
                    continue

                warned_at  = datetime.strptime(row["warned_at"], "%Y-%m-%d %H:%M:%S")
                days_left  = max(0, 14 - (now - warned_at).days)

                urgent_ch_id = config.get("verify_urgent_channel")
                urgent_ch    = guild.get_channel(urgent_ch_id) if urgent_ch_id else None
                if urgent_ch:
                    await urgent_ch.send(
                        f"🚨 {member.mention} Còn **{days_left} ngày** để verify trước khi bị kick!\n"
                        f"Bấm nút **Verify** bên trên ngay!",
                        delete_after=3600
                    )

            # ── C. Quá 4 tuần → kick ──
            async with conn.execute(
                "SELECT guild_id, user_id FROM verify_tracking "
                "WHERE member_role_given_at <= ?",
                (four_weeks_ago,)
            ) as cur:
                to_kick = await cur.fetchall()

            for row in to_kick:
                guild  = self.bot.get_guild(row["guild_id"])
                if not guild:
                    continue
                config = await db.get_config(guild.id)
                member = guild.get_member(row["user_id"])

                if not member:
                    await conn.execute(
                        "DELETE FROM verify_tracking WHERE guild_id=? AND user_id=?",
                        (row["guild_id"], row["user_id"])
                    )
                    continue

                verified_id   = config.get("verify_verified_role")
                verified_role = guild.get_role(verified_id) if verified_id else None
                if verified_role and verified_role in member.roles:
                    await conn.execute(
                        "DELETE FROM verify_tracking WHERE guild_id=? AND user_id=?",
                        (guild.id, member.id)
                    )
                    continue

                try:
                    await member.send(
                        f"👢 Bạn đã bị kick khỏi **{guild.name}** do không verify sau 4 tuần.\n"
                        "Bạn có thể join lại và verify bất cứ lúc nào!"
                    )
                except Exception:
                    pass
                try:
                    await member.kick(reason="Không verify sau 4 tuần")
                except Exception:
                    pass

                log_ch_id = config.get("mod_log_channel")
                if log_ch_id:
                    log_ch = guild.get_channel(log_ch_id)
                    if log_ch:
                        await log_ch.send(embed=discord.Embed(
                            title="👢 Auto-kick — Không verify",
                            description=f"{member} ({member.id}) bị kick do không verify sau 4 tuần.",
                            color=discord.Color.orange()
                        ))

                await conn.execute(
                    "DELETE FROM verify_tracking WHERE guild_id=? AND user_id=?",
                    (guild.id, member.id)
                )

            await conn.commit()

    @check_unverified.before_loop
    async def before_check(self):
        await self.bot.wait_until_ready()

    # ───────────────────────────────────────────
    # Lệnh thủ công
    # ───────────────────────────────────────────
    @commands.command(name="verifycheck")
    @commands.has_permissions(administrator=True)
    async def verifycheck(self, ctx):
        await ctx.send("🔄 Đang kiểm tra danh sách chưa verify...")
        await self.check_unverified()
        await ctx.send("✅ Xong! Đã xử lý tất cả trường hợp chưa verify.")

    @commands.command(name="verifystatus")
    @commands.has_permissions(administrator=True)
    async def verifystatus(self, ctx):
        async with aiosqlite.connect(DB_PATH, timeout=30) as conn:
            conn.row_factory = aiosqlite.Row
            async with conn.execute(
                "SELECT user_id, member_role_given_at, warned_at FROM verify_tracking "
                "WHERE guild_id=? ORDER BY member_role_given_at",
                (ctx.guild.id,)
            ) as cur:
                rows = await cur.fetchall()

        if not rows:
            return await ctx.send("✅ Không có ai đang chờ verify!")

        embed = discord.Embed(
            title=f"📋 Danh sách chưa verify ({len(rows)} người)",
            color=discord.Color.orange()
        )
        now   = datetime.utcnow()
        lines = []
        for row in rows[:20]:
            m    = ctx.guild.get_member(row["user_id"])
            name = m.display_name if m else f"User {row['user_id']}"
            given = datetime.strptime(row["member_role_given_at"], "%Y-%m-%d %H:%M:%S")
            days  = (now - given).days
            status = "🚨 Khẩn cấp" if row["warned_at"] else "⏳ Chờ"
            lines.append(f"{status} **{name}** — {days} ngày")

        embed.description = "\n".join(lines)
        if len(rows) > 20:
            embed.set_footer(text=f"...và {len(rows)-20} người nữa")
        await ctx.send(embed=embed)

    @commands.command(name="forceremovemember")
    @commands.has_permissions(administrator=True)
    async def forceremovemember(self, ctx, member: discord.Member):
        config = await db.get_config(ctx.guild.id)
        role_id = config.get("verify_member_role")
        if role_id:
            role = ctx.guild.get_role(role_id)
            if role and role in member.roles:
                await member.remove_roles(role)
        await member.kick(reason=f"Force kick bởi {ctx.author} — chưa verify")
        async with aiosqlite.connect(DB_PATH, timeout=30) as conn:
            await conn.execute(
                "DELETE FROM verify_tracking WHERE guild_id=? AND user_id=?",
                (ctx.guild.id, member.id)
            )
            await conn.commit()
        await ctx.send(f"✅ Đã kick {member} và xóa khỏi danh sách verify.")


async def setup(bot):
    await bot.add_cog(Verify(bot))
