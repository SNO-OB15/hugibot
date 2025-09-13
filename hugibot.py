import discord
from discord.ext import commands
from discord import app_commands, ButtonStyle
import asyncio
import re
from datetime import datetime
import pytz
import json
from dotenv import load_dotenv
import os

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

# ─────────────────────────────────────────────
# ▒ 데이터 파일 경로
DATA_FILE = "hugibot_data.json"

# ▒ 데이터 로드
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("review_channels", {}), data.get("embed_colors", {})
        except json.JSONDecodeError:
            print("⚠️ JSON 손상: 빈 데이터로 시작합니다.")
    return {}, {}

# ▒ 데이터 저장
def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "review_channels": review_channels,
            "embed_colors": embed_colors
        }, f, ensure_ascii=False, indent=4)
# ─────────────────────────────────────────────

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix="/", intents=intents)


# ── JSON 로드 결과 적용 ──
review_channels, embed_colors = load_data()


def is_valid_hex_color(color: str) -> bool:
    return bool(re.match(r'^#[0-9A-Fa-f]{6}$', color))


class ReviewModal(discord.ui.Modal, title="후기 작성"):
    def __init__(self, guild_id: str):
        super().__init__()
        self.guild_id = guild_id
        self.content = discord.ui.TextInput(
            label="후기 내용",
            placeholder="후기를 작성해주세요...",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=1000
        )
        self.rating = discord.ui.TextInput(
            label="별점 (1~5)",
            placeholder="1에서 5 사이의 숫자를 입력해주세요",
            style=discord.TextStyle.short,
            required=True,
            max_length=1
        )
        self.add_item(self.content)
        self.add_item(self.rating)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        rating = self.rating.value

        if not rating.isdigit() or not 1 <= int(rating) <= 5:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="오류",
                    description="별점은 1에서 5 사이의 숫자여야 합니다!",
                    color=0xff0000
                ),
                ephemeral=True
            )
            return

        channel_id = review_channels.get(self.guild_id)
        if not channel_id:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="오류",
                    description="후기 채널이 설정되지 않았습니다. 관리자에게 문의하세요.",
                    color=0xff0000
                ),
                ephemeral=True
            )
            return

        channel = bot.get_channel(int(channel_id))
        if not channel:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="오류",
                    description="후기 채널을 찾을 수 없습니다. 관리자에게 문의하세요.",
                    color=0xff0000
                ),
                ephemeral=True
            )
            return

        color = int(embed_colors.get(self.guild_id, "#00FF00")[1:], 16)
        embed = discord.Embed(color=color)
        embed.add_field(
            name="새로운 후기가 도착했어요!",
            value=f"작성유저 : {interaction.user.name}\n\n"
                  f"별점 : {'⭐' * int(rating)}\n"
                  f"후기내용 : {self.content.value}",
            inline=False
        )

        kst = pytz.timezone("Asia/Seoul")
        kst_time = datetime.now(kst).strftime("%p %I:%M").replace("AM", "오전").replace("PM", "오후")
        embed.set_footer(text=f"후기시각 : {kst_time}")
        await channel.send(embed=embed)
        await interaction.followup.send(
            embed=discord.Embed(
                title="후기 전송 성공",
                description="후기가 성공적으로 전송되었습니다!",
                color=color
            ),
            ephemeral=True
        )


class ReviewButton(discord.ui.View):
    def __init__(self, guild_id: str):
        super().__init__(timeout=None)
        self.guild_id = guild_id

    @discord.ui.button(label="리뷰 남기기", style=ButtonStyle.primary)
    async def review_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ReviewModal(self.guild_id))


@bot.event
async def on_ready():
    print(f"{bot.user} has connected to Discord!")
    try:
        await bot.tree.sync()
        print("Commands synced successfully!")
    except Exception as e:
        print(f"Failed to sync commands: {e}")


def is_admin():
    async def predicate(interaction: discord.Interaction):
        if interaction.user.guild_permissions.administrator:
            return True
        await interaction.response.send_message("관리자만 이 명령어를 사용할 수 있습니다!", ephemeral=True)
        return False
    return app_commands.check(predicate)


@bot.tree.command(name="채널지정", description="후기가 전송될 채널을 지정합니다.")
@is_admin()
async def set_channel(interaction: discord.Interaction, 채널: discord.TextChannel):
    await interaction.response.defer(ephemeral=True)
    guild_id = str(interaction.guild.id)
    review_channels[guild_id] = str(채널.id)
    save_data()  # ✅ 변경 사항 저장
    color = int(embed_colors.get(guild_id, "#00FF00")[1:], 16)
    embed = discord.Embed(
        title="후기 채널 설정 성공",
        description=f"후기가 {채널.mention} 채널로 전송됩니다.",
        color=color
    )
    await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="임베드색상", description="모든 임베드의 색상을 설정합니다. (HEX 코드, 예: #FF0000)")
@is_admin()
async def set_embed_color(interaction: discord.Interaction, 색상: str):
    await interaction.response.defer(ephemeral=True)
    guild_id = str(interaction.guild.id)
    if not is_valid_hex_color(색상):
        await interaction.followup.send(
            embed=discord.Embed(
                title="오류",
                description="유효한 6자리 HEX 색상 코드를 입력하세요. (예: #FF0000)",
                color=0xff0000
            ),
            ephemeral=True
        )
        return

    embed_colors[guild_id] = 색상
    save_data()  # ✅ 변경 사항 저장
    color = int(색상[1:], 16)
    embed = discord.Embed(
        title="임베드 색상 설정 성공",
        description=f"색상: {색상}",
        color=color
    )
    await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="후기채널조회", description="현재 설정된 후기 채널을 확인합니다.")
@is_admin()
async def check_review_channel(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    guild_id = str(interaction.guild.id)
    channel_id = review_channels.get(guild_id)
    color = int(embed_colors.get(guild_id, "#00FF00")[1:], 16)
    if not channel_id:
        embed = discord.Embed(
            title="후기 채널 미설정",
            description="현재 후기 채널이 설정되지 않았습니다. /채널지정 명령어로 설정해주세요.",
            color=color
        )
    else:
        channel = bot.get_channel(int(channel_id))
        if channel:
            embed = discord.Embed(
                title="후기 채널 확인",
                description=f"현재 후기 채널: {channel.mention}",
                color=color
            )
        else:
            embed = discord.Embed(
                title="후기 채널 확인",
                description="설정된 후기 채널을 찾을 수 없습니다. /채널지정 명령어로 다시 설정해주세요.",
                color=color
            )
    await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="전송", description="유저에게 후기 작성 DM을 전송합니다.")
@is_admin()
async def send_review(interaction: discord.Interaction, 유저: discord.Member):
    await interaction.response.defer(ephemeral=True)
    guild_id = str(interaction.guild.id)
    color = int(embed_colors.get(guild_id, "#00FF00")[1:], 16)
    embed = discord.Embed(
        title="후기 작성 요청",
        description="아래 버튼을 눌러 후기를 작성해주세요!",
        color=color
    )
    view = ReviewButton(guild_id)
    try:
        await 유저.send(embed=embed, view=view)
        await interaction.followup.send(
            embed=discord.Embed(
                title="DM 전송 성공",
                description=f"{유저.mention}님에게 후기 작성 DM을 전송했습니다.",
                color=color
            ),
            ephemeral=True
        )
    except discord.Forbidden:
        await interaction.followup.send(
            embed=discord.Embed(
                title="오류",
                description=f"{유저.mention}님에게 DM을 보낼 수 없습니다. DM이 열려 있는지 확인해주세요.",
                color=0xff0000
            ),
            ephemeral=True
        )

if TOKEN:
    try:
        bot.run(TOKEN)
    except discord.errors.LoginFailure as e:
        print(f"로그인 실패: 봇 토큰이 올바르지 않습니다. .env 파일을 확인해주세요.")
    except Exception as e:
        print(f"봇 실행 중 예상치 못한 오류 발생: {e}")
else:
    print("디스코드 토큰이 .env 파일에 설정되지 않았습니다.")
