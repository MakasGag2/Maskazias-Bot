import discord
from discord.ext import commands, tasks
import database as db
import aiosqlite
import random
from datetime import datetime, timedelta
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "bot.db")

def parse_duration(s: str) -> int:
    """Chuyển chuỗi như 1h, 30m, 2d, 10s thành giây"""
    s = s.strip().lower()
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    if s[-1] in units:
        return int(s[:-1]) * units[s[-1]]
    raise ValueError("Sai định dạng thời gian. Dùng: 30m, 2h, 1d, v.v.")

def fmt_conditions(row: dict, guild: discord.Guild) -> str:
    parts = []
    if row.get("required_role"):
        r = guild.get_role(row["required_role"])
        parts.append(f"🎭 Role cần có: {r.mention if r else '`đã xóa`'}")
    if row.get("required_messages", 0) > 0:
        parts.append(f"💬 Tin nhắn tối thiểu: **{row['required_messages']}**")
    if row.get("required_invites", 0) > 0:
        parts.append(f"📨 Invite cần có (trong thời gian GW): **{row['required_invites']}**")
    return "\n".join(parts) if parts else "Không có"


# ─────────────────────────────────────────────────────────
# Modal nhập cấu hình giveaway
# ─────────────────────────────────────────────────────────
class GiveawayModal(discord.ui.Modal, title="🎉 Tạo Giveaway"):
    duration_input = discord.ui.TextInput(
        label="Thời gian (VD: 30m, 2h, 1d, 7d)",
        placeholder="30m",
        max_length=10
    )
    winners_input = discord.ui.TextInput(
        label="Số người thắng",
        placeholder="1",
        max_length=3
    )
    prize_input = discord.ui.TextInput(
        label="Phần thưởng",
        placeholder="Nitro 1 tháng",
        max_length=200
    )
    conditions_input = discord.ui.TextInput(
        label="Điều kiện (tuỳ chọn — để trống nếu không có)",
        style=discord.TextStyle.paragraph,
        placeholder=(
            "role=@TênRole\n"
            "messages=100\n"
            "invites=5"
        ),
        required=False,
        max_length=300
    )

    def __init__(self, cog, channel: discord.TextChannel):
        super().__init__()
        self.cog = cog
        self.channel = channel

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        # Parse thời gian
        try:
            seconds = parse_duration(self.duration_input.value)
        except Exception:
            return await interaction.followup.send(
                "❌ Thời gian không hợp lệ. Dùng: `30m`, `2h`, `1d`", ephemeral=True
            )

        # Parse số người thắng
        try:
            winners = max(1, int(self.winners_input.value))
        except Exception:
            return await interaction.followup.send("❌ Số người thắng phải là số nguyên.", ephemeral=True)

        prize = self.prize_input.value.strip()

        # Parse điều kiện
        req_role_id = None
        req_messages = 0
        req_invites = 0

        raw_cond = self.conditions_input.value or ""
        for line in raw_cond.splitlines():
            line = line.strip()
            if not line:
                continue
            if "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip().lower()
            val = val.strip().strip("<@&>").strip()
            if key == "role":
                # Hỗ trợ mention hoặc ID hoặc tên
                role = None
                try:
                    role = interaction.guild.get_role(int(val))
                except Exception:
                    role = discord.utils.get(interaction.guild.roles, name=val)
                if role:
                    req_role_id = role.id
            elif key == "messages":
                try:
                    req_messages = int(val)
                except Exception:
                    pass
            elif key == "invites":
                try:
                    req_invites = int(val)
                except Exception:
                    pass

        now = datetime.utcnow()
        end_time = now + timedelta(seconds=seconds)
        end_str = end_time.strftime("%Y-%m-%d %H:%M:%S")
        start_str = now.strftime("%Y-%m-%d %H:%M:%S")

        # Tạo embed
        cond_text = []
        if req_role_id:
            r = interaction.guild.get_role(req_role_id)
            cond_text.append(f"🎭 Role cần có: {r.mention if r else req_role_id}")
        if req_messages:
            cond_text.append(f"💬 Tin nhắn tối thiểu: **{req_messages}**")
        if req_invites:
            cond_text.append(f"📨 Invite trong thời gian GW: **{req_invites}**")

        desc = (
            f"**React 🎉 để tham gia!**\n\n"
            f"🏆 Số người thắng: **{winners}**\n"
            f"⏰ Kết thúc: <t:{int(end_time.timestamp())}:R>\n"
            f"🎁 Phần thưởng: **{prize}**\n"
            f"👑 Host: {interaction.user.mention}"
        )
        if cond_text:
            desc += "\n\n**⚠️ Điều kiện tham gia:**\n" + "\n".join(cond_text)

        embed = discord.Embed(
            title=f"🎉 GIVEAWAY — {prize}",
            description=desc,
            color=discord.Color.gold()
        )
        embed.set_footer(text=f"Kết thúc lúc {end_time.strftime('%d/%m/%Y %H:%M')} UTC")

        msg = await self.channel.send(embed=embed)
        await msg.add_reaction("🎉")

        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            await db_conn.execute(
                """INSERT INTO giveaways
                   (guild_id, channel_id, message_id, host_id, prize, winners,
                    end_time, start_time, required_role, required_messages, required_invites)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (interaction.guild.id, self.channel.id, msg.id, interaction.user.id,
                 prize, winners, end_str, start_str,
                 req_role_id, req_messages, req_invites)
            )
            await db_conn.commit()

        await interaction.followup.send(
            f"✅ Giveaway đã được tạo trong {self.channel.mention}!", ephemeral=True
        )


# ─────────────────────────────────────────────────────────
# View chọn kênh khi dùng ?giveaway
# ─────────────────────────────────────────────────────────
class GiveawayChannelView(discord.ui.View):
    def __init__(self, cog, channels: list[discord.TextChannel]):
        super().__init__(timeout=60)
        self.cog = cog

        options = [
            discord.SelectOption(label=f"#{ch.name}", value=str(ch.id))
            for ch in channels[:25]
        ]
        select = discord.ui.Select(
            placeholder="Chọn kênh để gửi giveaway...",
            options=options
        )
        select.callback = self.select_callback
        self.add_item(select)

    async def select_callback(self, interaction: discord.Interaction):
        ch_id = int(interaction.data["values"][0])
        channel = interaction.guild.get_channel(ch_id)
        if not channel:
            return await interaction.response.send_message("❌ Không tìm thấy kênh.", ephemeral=True)
        await interaction.response.send_modal(GiveawayModal(self.cog, channel))


# ─────────────────────────────────────────────────────────
# Cog chính
# ─────────────────────────────────────────────────────────
class Giveaway(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.check_giveaways.start()

    def cog_unload(self):
        self.check_giveaways.cancel()

    # ── Background task kết thúc giveaway ──
    @tasks.loop(seconds=30)
    async def check_giveaways(self):
        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            db_conn.row_factory = aiosqlite.Row
            now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            async with db_conn.execute(
                "SELECT * FROM giveaways WHERE ended=0 AND end_time <= ?", (now,)
            ) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
        for row in rows:
            await self.end_giveaway(row)

    async def end_giveaway(self, row: dict):
        guild = self.bot.get_guild(row["guild_id"])
        if not guild:
            return
        channel = guild.get_channel(row["channel_id"])
        if not channel:
            return
        try:
            message = await channel.fetch_message(row["message_id"])
        except Exception:
            return

        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            db_conn.row_factory = aiosqlite.Row
            async with db_conn.execute(
                "SELECT user_id FROM giveaway_entries WHERE giveaway_id=?", (row["id"],)
            ) as cur:
                entries = [r["user_id"] for r in await cur.fetchall()]
            await db_conn.execute("UPDATE giveaways SET ended=1 WHERE id=?", (row["id"],))
            await db_conn.commit()

        num_winners = min(row["winners"], len(entries))
        if entries and num_winners > 0:
            winner_ids = random.sample(entries, num_winners)
            winners = [guild.get_member(uid) for uid in winner_ids if guild.get_member(uid)]
            winner_text = ", ".join(w.mention for w in winners) if winners else "Không có người đủ điều kiện"
        else:
            winner_text = "Không có người tham gia"

        embed = discord.Embed(
            title=f"🎉 {row['prize']} — Đã kết thúc",
            description=f"**🏆 Người chiến thắng:** {winner_text}",
            color=discord.Color.greyple()
        )
        embed.set_footer(text="Giveaway đã kết thúc")
        await message.edit(embed=embed, view=None)
        await channel.send(f"🎊 Chúc mừng {winner_text}! Bạn đã thắng **{row['prize']}**!")

    # ── Kiểm tra điều kiện invite trong thời gian giveaway ──
    async def check_invite_condition(self, guild_id: int, user_id: int,
                                      start_time: str, required: int) -> bool:
        if required <= 0:
            return True
        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            async with db_conn.execute(
                """SELECT COUNT(*) FROM invite_joins
                   WHERE guild_id=? AND inviter_id=? AND joined_at >= ? AND left_at IS NULL""",
                (guild_id, user_id, start_time)
            ) as cur:
                row = await cur.fetchone()
                count = row[0] if row else 0
        return count >= required

    # ─────────────────────────────────────────────────────
    # Lệnh chính: ?giveaway
    # ─────────────────────────────────────────────────────
    @commands.command(name="giveaway", aliases=["gw"])
    @commands.has_permissions(manage_guild=True)
    async def giveaway(self, ctx, channel: discord.TextChannel = None):
        """
        Tạo giveaway với modal điền đầy đủ thông tin.
        Dùng: ?giveaway [#kênh]
        Nếu không chỉ định kênh, bot sẽ cho chọn từ danh sách.
        """
        if channel:
            await ctx.message.delete()
            await ctx.send(
                f"⚙️ Đang mở form tạo giveaway cho {channel.mention}...",
                delete_after=3
            )
            # Gửi modal trực tiếp qua interaction — dùng button thay thế
            view = _OpenModalView(self, channel)
            await ctx.send(
                f"👇 Click để mở form tạo giveaway trong {channel.mention}:",
                view=view,
                delete_after=120
            )
        else:
            # Cho chọn kênh
            text_channels = [c for c in ctx.guild.text_channels
                             if c.permissions_for(ctx.guild.me).send_messages][:25]
            view = GiveawayChannelView(self, text_channels)
            await ctx.send("📢 Chọn kênh bạn muốn gửi giveaway:", view=view, delete_after=70)

    # ─────────────────────────────────────────────────────
    # Kết thúc giveaway sớm
    # ─────────────────────────────────────────────────────
    @commands.command(name="gend")
    @commands.has_permissions(manage_guild=True)
    async def gend(self, ctx, message_id: int):
        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            db_conn.row_factory = aiosqlite.Row
            async with db_conn.execute(
                "SELECT * FROM giveaways WHERE message_id=? AND guild_id=? AND ended=0",
                (message_id, ctx.guild.id)
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return await ctx.send("❌ Không tìm thấy giveaway đang chạy với ID đó.")
        await self.end_giveaway(dict(row))
        await ctx.send("✅ Đã kết thúc giveaway!")

    # ─────────────────────────────────────────────────────
    # Reroll
    # ─────────────────────────────────────────────────────
    @commands.command(name="greroll")
    @commands.has_permissions(manage_guild=True)
    async def greroll(self, ctx, message_id: int):
        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            db_conn.row_factory = aiosqlite.Row
            async with db_conn.execute(
                "SELECT * FROM giveaways WHERE message_id=? AND guild_id=?",
                (message_id, ctx.guild.id)
            ) as cur:
                row = await cur.fetchone()
            if not row:
                return await ctx.send("❌ Không tìm thấy giveaway với ID đó.")
            async with db_conn.execute(
                "SELECT user_id FROM giveaway_entries WHERE giveaway_id=?", (row["id"],)
            ) as cur:
                entries = [r["user_id"] for r in await cur.fetchall()]
        if not entries:
            return await ctx.send("❌ Không có người tham gia.")
        winner_id = random.choice(entries)
        winner = ctx.guild.get_member(winner_id)
        await ctx.send(f"🎊 Reroll! Người thắng mới: {winner.mention if winner else winner_id}!")

    # ─────────────────────────────────────────────────────
    # Xem danh sách giveaway đang chạy
    # ─────────────────────────────────────────────────────
    @commands.command(name="glist")
    async def glist(self, ctx):
        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            db_conn.row_factory = aiosqlite.Row
            async with db_conn.execute(
                "SELECT * FROM giveaways WHERE guild_id=? AND ended=0 ORDER BY end_time",
                (ctx.guild.id,)
            ) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
        if not rows:
            return await ctx.send("📭 Không có giveaway nào đang chạy.")
        embed = discord.Embed(title="🎉 Giveaway đang chạy", color=discord.Color.gold())
        for row in rows[:10]:
            ch = ctx.guild.get_channel(row["channel_id"])
            end = datetime.strptime(row["end_time"], "%Y-%m-%d %H:%M:%S")
            cond = fmt_conditions(row, ctx.guild)
            embed.add_field(
                name=f"🎁 {row['prize']}",
                value=(
                    f"Kênh: {ch.mention if ch else 'N/A'}\n"
                    f"Kết thúc: <t:{int(end.timestamp())}:R>\n"
                    f"Điều kiện: {cond}\n"
                    f"ID: `{row['message_id']}`"
                ),
                inline=False
            )
        await ctx.send(embed=embed)

    # ─────────────────────────────────────────────────────
    # Xử lý react tham gia
    # ─────────────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if str(payload.emoji) != "🎉":
            return
        if payload.user_id == self.bot.user.id:
            return

        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            db_conn.row_factory = aiosqlite.Row
            async with db_conn.execute(
                "SELECT * FROM giveaways WHERE message_id=? AND ended=0",
                (payload.message_id,)
            ) as cur:
                row = await cur.fetchone()
            if not row:
                return
            row = dict(row)

            guild = self.bot.get_guild(payload.guild_id)
            member = guild.get_member(payload.user_id) if guild else None
            if not member or member.bot:
                return

            # Kiểm tra role
            if row.get("required_role"):
                req_role = guild.get_role(row["required_role"])
                if req_role and req_role not in member.roles:
                    try:
                        ch = guild.get_channel(payload.channel_id)
                        if ch:
                            await ch.send(
                                f"⚠️ {member.mention} bạn cần có role **{req_role.name}** để tham gia!",
                                delete_after=8
                            )
                    except Exception:
                        pass
                    return

            # Kiểm tra số tin nhắn
            if row.get("required_messages", 0) > 0:
                user_data = await db.get_xp(payload.guild_id, payload.user_id)
                if user_data.get("messages", 0) < row["required_messages"]:
                    try:
                        ch = guild.get_channel(payload.channel_id)
                        if ch:
                            await ch.send(
                                f"⚠️ {member.mention} bạn cần có ít nhất **{row['required_messages']}** tin nhắn!",
                                delete_after=8
                            )
                    except Exception:
                        pass
                    return

            # Kiểm tra invite trong thời gian giveaway
            if row.get("required_invites", 0) > 0:
                start_time = row.get("start_time", "2000-01-01 00:00:00")
                ok = await self.check_invite_condition(
                    payload.guild_id, payload.user_id,
                    start_time, row["required_invites"]
                )
                if not ok:
                    try:
                        ch = guild.get_channel(payload.channel_id)
                        if ch:
                            await ch.send(
                                f"⚠️ {member.mention} bạn cần invite ít nhất **{row['required_invites']}** người "
                                f"vào server **kể từ khi giveaway bắt đầu** để tham gia!",
                                delete_after=10
                            )
                    except Exception:
                        pass
                    return

            await db_conn.execute(
                "INSERT OR IGNORE INTO giveaway_entries (giveaway_id, user_id) VALUES (?,?)",
                (row["id"], payload.user_id)
            )
            await db_conn.commit()


# ─────────────────────────────────────────────────────────
# Nút mở modal (cần interaction để gọi send_modal)
# ─────────────────────────────────────────────────────────
class _OpenModalView(discord.ui.View):
    def __init__(self, cog, channel: discord.TextChannel):
        super().__init__(timeout=120)
        self.cog = cog
        self.channel = channel

    @discord.ui.button(label="🎉 Mở form tạo Giveaway", style=discord.ButtonStyle.success)
    async def open_modal(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("❌ Bạn không có quyền.", ephemeral=True)
        await interaction.response.send_modal(GiveawayModal(self.cog, self.channel))
        self.stop()


async def setup(bot):
    await bot.add_cog(Giveaway(bot))
