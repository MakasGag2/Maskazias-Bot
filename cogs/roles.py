import discord
from discord.ext import commands
import database as db

ROLES_CONFIG = [
    ("🛒 Stock-ping",     "stock_ping",    discord.ButtonStyle.secondary),
    ("⚔️ Tryout ping",   "tryout_ping",   discord.ButtonStyle.success),
    ("⚔️ 1v1 Ping",      "1v1_ping",      discord.ButtonStyle.success),
    ("⚔️ 2v2 Ping",      "2v2_ping",      discord.ButtonStyle.success),
    ("⚔️ War Ping",      "war_ping",      discord.ButtonStyle.danger),
    ("🎮 Roblox-ping",   "roblox_ping",   discord.ButtonStyle.primary),
    ("🔥 FreeFire-ping", "freefire_ping", discord.ButtonStyle.primary),
    ("⚡ AOV-ping",       "aov_ping",      discord.ButtonStyle.primary),
    ("⛏️ MC-ping",       "mc_ping",       discord.ButtonStyle.primary),
]


def _make_toggle(role_name: str):
    async def callback(interaction: discord.Interaction):
        guild  = interaction.guild
        member = interaction.user
        role   = discord.utils.get(guild.roles, name=role_name)
        if not role:
            await interaction.response.send_message(
                f"❌ Role **{role_name}** không tồn tại. Nhờ admin chạy lại `?pickrole`.",
                ephemeral=True
            )
            return
        if role in member.roles:
            await member.remove_roles(role, reason="Self-deassign via button")
            await interaction.response.send_message(
                f"❌ Đã **gỡ** role {role.mention}", ephemeral=True
            )
        else:
            await member.add_roles(role, reason="Self-assign via button")
            await interaction.response.send_message(
                f"✅ Đã **nhận** role {role.mention}", ephemeral=True
            )
    return callback


class RoleButtonView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        for role_name, slug, style in ROLES_CONFIG:
            btn = discord.ui.Button(
                label=role_name,
                style=style,
                custom_id=f"pickrole_{slug}"
            )
            btn.callback = _make_toggle(role_name)
            self.add_item(btn)


class Roles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        self.bot.add_view(RoleButtonView())

    @commands.command(name="pickrole")
    @commands.has_permissions(administrator=True)
    async def pickrole(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        guild   = ctx.guild

        created = []
        for role_name, _, _ in ROLES_CONFIG:
            if not discord.utils.get(guild.roles, name=role_name):
                await guild.create_role(name=role_name, mentionable=True)
                created.append(role_name)

        await db.set_config(guild.id, "pickrole_channel", channel.id)

        embed = discord.Embed(
            title="🎭 Chọn Role của bạn",
            description=(
                "Bấm vào nút bên dưới để **nhận** hoặc **gỡ** role!\n"
                "Bấm lần nữa vào role đang có để gỡ.\n\n"
                "🛒 **Stock-ping** — Thông báo hàng mới\n"
                "⚔️ **Tryout ping** — Thông báo tryout\n"
                "⚔️ **1v1 Ping** — Tìm đối 1v1\n"
                "⚔️ **2v2 Ping** — Tìm đội 2v2\n"
                "⚔️ **War Ping** — Thông báo War\n"
                "🎮 **Roblox-ping** — Sự kiện Roblox\n"
                "🔥 **FreeFire-ping** — Sự kiện Free Fire\n"
                "⚡ **AOV-ping** — Sự kiện Arena of Valor\n"
                "⛏️ **MC-ping** — Sự kiện Minecraft"
            ),
            color=discord.Color.blurple()
        )

        await channel.send(embed=embed, view=RoleButtonView())

        info = f"✅ Đã thêm hệ thống chọn role vào {channel.mention}"
        if created:
            info += f"\n📝 Đã tạo các role mới: {', '.join(created)}"
        await ctx.send(info)


async def setup(bot):
    await bot.add_cog(Roles(bot))
