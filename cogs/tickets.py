import discord
from discord.ext import commands
import database as db
import aiosqlite
import os
import io

DB_PATH   = os.path.join(os.path.dirname(os.path.dirname(__file__)), "bot.db")
ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")

# ─────────────────────────────────────────────────────────
# Modals
# ─────────────────────────────────────────────────────────
class ShopModal(discord.ui.Modal, title="🛒 Ticket Mua Hàng"):
    item       = discord.ui.TextInput(label="Mặt hàng bạn mong muốn mua")
    price_read = discord.ui.TextInput(label="Bạn đã đọc bảng giá chưa?")
    notes_read = discord.ui.TextInput(label="Đã đọc kỹ lưu ý khi mua hàng chưa?")

    async def on_submit(self, interaction: discord.Interaction):
        await create_ticket(interaction, "shop", {
            "Mặt hàng": self.item.value,
            "Đọc bảng giá": self.price_read.value,
            "Đọc lưu ý": self.notes_read.value,
        })

class TryoutModal(discord.ui.Modal, title="⚔️ Ticket Tryout"):
    bounty    = discord.ui.TextInput(label="Mức bounty/horno (tối thiểu 20m)")
    combo     = discord.ui.TextInput(label="Combo bạn dùng cho tryout")
    join_link = discord.ui.TextInput(label="Vào được link VIP/private? (có/không)")
    join_crew = discord.ui.TextInput(label="Muốn gia nhập crew nếu đủ điều kiện?")

    async def on_submit(self, interaction: discord.Interaction):
        if self.join_link.value.strip().lower() in ["không", "khong", "no", "k", "n"]:
            await interaction.response.send_message(
                "❌ Không thể tryout nếu không vào được bằng link server vip/private.",
                ephemeral=True
            )
            return
        await create_ticket(interaction, "tryout", {
            "Bounty/Horno": self.bounty.value,
            "Combo": self.combo.value,
            "Vào link server": self.join_link.value,
            "Gia nhập crew": self.join_crew.value,
        })

class SellerModal(discord.ui.Modal, title="💼 Ticket Seller"):
    product    = discord.ui.TextInput(label="Mặt hàng muốn buôn bán")
    qualified  = discord.ui.TextInput(label="Đã đủ điều kiện trở thành seller?")
    deposit    = discord.ui.TextInput(label="Số tiền cọc dự kiến")
    experience = discord.ui.TextInput(label="Kinh nghiệm / chủ server / sàn khác?")
    notes_read = discord.ui.TextInput(label="Đã đọc kỹ các lưu ý chưa?")

    async def on_submit(self, interaction: discord.Interaction):
        await create_ticket(interaction, "seller", {
            "Mặt hàng": self.product.value,
            "Đủ điều kiện": self.qualified.value,
            "Số tiền cọc": self.deposit.value,
            "Kinh nghiệm": self.experience.value,
            "Đọc lưu ý": self.notes_read.value,
        })

# ─────────────────────────────────────────────────────────
# Tạo ticket channel
# ─────────────────────────────────────────────────────────
async def create_ticket(interaction: discord.Interaction, ticket_type: str, fields: dict):
    guild  = interaction.guild
    config = await db.get_config(guild.id)

    cat_id   = config.get("ticket_category")
    category = guild.get_channel(cat_id) if cat_id else None
    if not isinstance(category, discord.CategoryChannel):
        category = None

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user:   discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        guild.me:           discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
    }

    labels   = {"shop": "mua-hang", "tryout": "tryout", "seller": "seller"}
    ch_name  = f"ticket-{labels.get(ticket_type, ticket_type)}-{interaction.user.name[:12]}"

    kwargs = {"overwrites": overwrites}
    if category:
        kwargs["category"] = category

    ticket_ch = await guild.create_text_channel(ch_name, **kwargs)

    async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
        await db_conn.execute(
            "INSERT INTO tickets (guild_id, channel_id, user_id, ticket_type) VALUES (?,?,?,?)",
            (guild.id, ticket_ch.id, interaction.user.id, ticket_type)
        )
        await db_conn.commit()

    embed = discord.Embed(
        title=f"🎫 Ticket — {ticket_type.upper()}",
        description=f"Chào {interaction.user.mention}, ticket của bạn đã được tạo!",
        color=discord.Color.blurple()
    )
    for k, v in fields.items():
        embed.add_field(name=k, value=v or "_(không điền)_", inline=False)

    pings = [interaction.user.mention]
    if ticket_type == "shop":
        rid = config.get("shop_role")
        r   = guild.get_role(rid) if rid else None
        if r: pings.append(r.mention)
    elif ticket_type == "tryout":
        rid = config.get("tryout_role")
        r   = guild.get_role(rid) if rid else None
        if r: pings.append(r.mention)
    elif ticket_type == "seller":
        if guild.owner: pings.append(guild.owner.mention)

    await ticket_ch.send(" ".join(pings), embed=embed, view=TicketControlView())
    await interaction.response.send_message(
        f"✅ Ticket đã được tạo: {ticket_ch.mention}", ephemeral=True
    )

# ─────────────────────────────────────────────────────────
# Ticket type buttons (3 nút chính)
# ─────────────────────────────────────────────────────────
class TicketTypeView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🛒 Mua Hàng",  style=discord.ButtonStyle.primary, custom_id="ticket_shop")
    async def shop_btn(self, interaction: discord.Interaction, _):
        await interaction.response.send_modal(ShopModal())

    @discord.ui.button(label="⚔️ Tryout",    style=discord.ButtonStyle.success, custom_id="ticket_tryout")
    async def tryout_btn(self, interaction: discord.Interaction, _):
        await interaction.response.send_modal(TryoutModal())

    @discord.ui.button(label="💼 Seller",    style=discord.ButtonStyle.danger,  custom_id="ticket_seller")
    async def seller_btn(self, interaction: discord.Interaction, _):
        await interaction.response.send_modal(SellerModal())

# ─────────────────────────────────────────────────────────
# Ticket control (nút đóng)
# ─────────────────────────────────────────────────────────
class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🔒 Đóng Ticket", style=discord.ButtonStyle.danger, custom_id="ticket_close")
    async def close_btn(self, interaction: discord.Interaction, _):
        embed = discord.Embed(
            title="🔒 Ticket đã đóng",
            description=f"Đóng bởi {interaction.user.mention}",
            color=discord.Color.red()
        )
        await interaction.response.send_message(embed=embed)
        import asyncio
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason=f"Closed by {interaction.user}")
        except Exception:
            pass

# ─────────────────────────────────────────────────────────
# Channel select UI — dùng thay cho parse text
# ─────────────────────────────────────────────────────────
class TicketChannelSelect(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=60)
        self.cog = cog

    @discord.ui.select(
        cls=discord.ui.ChannelSelect,
        placeholder="📌 Chọn kênh để đặt panel ticket...",
        channel_types=[discord.ChannelType.text],
        min_values=1,
        max_values=1
    )
    async def select_channel(self, interaction: discord.Interaction,
                             select: discord.ui.ChannelSelect):
        # AppCommandChannel → resolve thành TextChannel thật
        resolved = interaction.guild.get_channel(select.values[0].id)
        if not isinstance(resolved, discord.TextChannel):
            await interaction.response.send_message("❌ Kênh không hợp lệ.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        await self.cog._deploy_ticket_panel(interaction.guild, resolved)
        await interaction.followup.send(
            f"✅ Panel ticket đã được gửi vào {resolved.mention}!", ephemeral=True
        )
        self.stop()

# ─────────────────────────────────────────────────────────
# Cog chính
# ─────────────────────────────────────────────────────────
class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        self.bot.add_view(TicketTypeView())
        self.bot.add_view(TicketControlView())

    # ── Gửi embed ticket vào kênh ──
    async def _deploy_ticket_panel(self, guild: discord.Guild, channel: discord.abc.GuildChannel):
        # Tạo category nếu chưa có
        cat = discord.utils.get(guild.categories, name="🎫 Tickets")
        if not cat:
            cat = await guild.create_category("🎫 Tickets")
        await db.set_config(guild.id, "ticket_category", cat.id)
        await db.set_config(guild.id, "ticket_channel", channel.id)

        embed = discord.Embed(
            title="Maskazias Community — Chúng tôi luôn sẵn lòng hỗ trợ !",
            description=(
                "👥 **Các Admin và Supporter sẽ phản hồi sớm nhất có thể**\n"
                "⚠️ Vui lòng không spam quá nhiều ticket\n\n"
                "**CHÚC CÁC BẠN CÓ TRẢI NGHIỆM THẬT TỐT TẠI MASKAZIAS COMMUNITY**\n\n"
                "Chọn dịch vụ bên dưới để bắt đầu nhé! 👇"
            ),
            color=discord.Color.gold()
        )
        embed.set_footer(text="Maskazias Community | Ticket System")

        gif_path = os.path.join(ASSETS_DIR, "welcome.gif")
        if os.path.exists(gif_path):
            try:
                with open(gif_path, "rb") as f:
                    file = discord.File(f, filename="welcome.gif")
                embed.set_image(url="attachment://welcome.gif")
                await channel.send(file=file, embed=embed, view=TicketTypeView())
            except Exception:
                await channel.send(embed=embed, view=TicketTypeView())
        else:
            await channel.send(embed=embed, view=TicketTypeView())

    # ── Lệnh ?addticket ──
    @commands.command(name="addticket")
    @commands.has_permissions(administrator=True)
    async def addticket(self, ctx):
        """Chọn kênh để đặt panel ticket qua dropdown."""
        view = TicketChannelSelect(self)
        await ctx.send(
            "📌 **Chọn kênh** bạn muốn đặt hệ thống ticket:",
            view=view
        )

    @commands.command(name="addroleshop")
    @commands.has_permissions(administrator=True)
    async def addroleshop(self, ctx, role: discord.Role):
        await db.set_config(ctx.guild.id, "shop_role", role.id)
        await ctx.send(f"✅ Role {role.mention} → xem ticket mua hàng.")

    @commands.command(name="addroletryout")
    @commands.has_permissions(administrator=True)
    async def addroletryout(self, ctx, role: discord.Role):
        await db.set_config(ctx.guild.id, "tryout_role", role.id)
        await ctx.send(f"✅ Role {role.mention} → xem ticket tryout.")

    @commands.command(name="closeticket")
    async def closeticket(self, ctx):
        async with aiosqlite.connect(DB_PATH, timeout=30) as db_conn:
            async with db_conn.execute(
                "SELECT id FROM tickets WHERE channel_id=? AND closed=0", (ctx.channel.id,)
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return await ctx.send("❌ Kênh này không phải ticket.")
        await ctx.send(embed=discord.Embed(
            title="🔒 Đóng ticket",
            description=f"Đóng bởi {ctx.author.mention}",
            color=discord.Color.red()
        ))
        import asyncio
        await asyncio.sleep(3)
        await ctx.channel.delete(reason=f"Closed by {ctx.author}")

    @commands.command(name="renameticket")
    @commands.has_permissions(manage_channels=True)
    async def renameticket(self, ctx, *, name: str):
        await ctx.channel.edit(name=name)
        await ctx.send(f"✅ Đã đổi tên thành **{name}**")

    @commands.command(name="adduserticket")
    @commands.has_permissions(manage_channels=True)
    async def adduserticket(self, ctx, member: discord.Member):
        await ctx.channel.set_permissions(
            member, view_channel=True, send_messages=True, read_message_history=True
        )
        await ctx.send(f"✅ Đã thêm {member.mention} vào ticket.")

    @commands.command(name="transcript")
    @commands.has_permissions(manage_channels=True)
    async def transcript(self, ctx):
        lines = []
        async for msg in ctx.channel.history(limit=500, oldest_first=True):
            lines.append(f"[{msg.created_at.strftime('%d/%m/%Y %H:%M')}] {msg.author}: {msg.content}")
        buf = io.StringIO("\n".join(lines))
        await ctx.author.send(
            f"📄 Transcript của **{ctx.channel.name}**:",
            file=discord.File(buf, filename=f"transcript-{ctx.channel.name}.txt")
        )
        await ctx.send("✅ Đã gửi transcript vào DM!")

async def setup(bot):
    await bot.add_cog(Tickets(bot))
