import os
import json
import logging
import ast
import operator
import math
from threading import Thread
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks
from flask import Flask

# =========================================================
# CONFIGURATION
# =========================================================

TOKEN = os.environ.get("DISCORD_TOKEN")
OWNER_ID = 1176149190192152626

DATA_DIR = os.environ.get("DATA_DIR", ".")
os.makedirs(DATA_DIR, exist_ok=True)
STATS_DATA_FILE = os.path.join(DATA_DIR, "stats_data.json")
STATS_CHANNEL_ID = 1542994435472760953

ONLINE_PC_STATUS = "<:Online_pc_status:1557533156322582649>"
IDLE_STATUS = "<:Idle_status:1557533355711660082>"
DND_STATUS = "<:Doesnotbother_Status:1557533152639983646>"
STREAMING_STATUS = "<:Streaming_Status:1557533349105631284>"
OFFLINE_STATUS = "<:Offline_status:1557533351546458163>"

EXTENSIONS = [
    "message",
    "ticket",
    "chests",
    "rps",
    "drops",
    "verification",
    "welcome",
    "suggest",
    "automod",
    "generates",
    "gameprofiles",
    "announcement_site",
    "status_bot",
    "voice_bot",
    "info",
    "rules",
    "economy",
    "clan",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

# =========================================================
# FLASK / RAILWAY
# =========================================================

app = Flask(__name__)


@app.route("/")
def home():
    return "System-BOT is online!"


@app.route("/health")
def health():
    return {"status": "ok"}


def run_flask():
    server_port = int(os.getenv("SERVER_PORT", "8080"))

    app.run(
        host="0.0.0.0",
        port=server_port,
        debug=False,
        use_reloader=False
    )

# =========================================================
# STATS DATA
# =========================================================

def load_stats_data():
    default_data = {
        "message_id": None,
        "channel_id": STATS_CHANNEL_ID,
        "guild_id": None,
    }

    if not os.path.exists(STATS_DATA_FILE):
        return default_data

    try:
        with open(STATS_DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            return default_data

        data["channel_id"] = STATS_CHANNEL_ID
        data.setdefault("message_id", None)
        data.setdefault("guild_id", None)

        return data

    except Exception:
        logging.exception("Failed to load stats_data.json")
        return default_data


def save_stats_data(data):
    temp_file = STATS_DATA_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    os.replace(temp_file, STATS_DATA_FILE)


stats_data = load_stats_data()


# =========================================================
# DISCORD BOT
# =========================================================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True


class TournamentBot(commands.Bot):

    async def setup_hook(self):
        for extension in EXTENSIONS:
            try:
                await self.load_extension(extension)
                logging.info("Loaded extension: %s.py", extension)

            except Exception:
                logging.exception(
                    "Failed to load extension: %s.py",
                    extension,
                )

        try:
            synced = await self.tree.sync()
            logging.info(
                "Slash commands synced: %s",
                len(synced),
            )

        except Exception:
            logging.exception("Failed to sync slash commands")


bot = TournamentBot(
    command_prefix="!",
    intents=intents,
)

bot.web_app = app


# =========================================================
# BOT PRESENCE
# =========================================================

async def set_bot_presence():
    """Restore the saved activity and keep the bot's status set to Do Not Disturb."""
    try:
        from status_bot import apply_saved_presence

        await apply_saved_presence(bot)
        saved_activity = bot.activity

        await bot.change_presence(
            status=discord.Status.dnd,
            activity=saved_activity,
        )
        logging.info("Bot presence set to DO NOT DISTURB; saved activity preserved.")

    except Exception:
        logging.exception("Failed to set DO NOT DISTURB bot presence")


# =========================================================
# STATISTICS HELPERS
# =========================================================

def format_number(number):
    return f"{number:,}"


def get_enum_name(value):
    if value is None:
        return "Unknown"

    return getattr(value, "name", str(value)).replace("_", " ").title()


def get_member_statistics(guild):
    members = guild.members

    humans = [member for member in members if not member.bot]
    bots = [member for member in members if member.bot]

    online = sum(
        member.status == discord.Status.online
        for member in humans
    )

    idle = sum(
        member.status == discord.Status.idle
        for member in humans
    )

    dnd = sum(
        member.status == discord.Status.dnd
        for member in humans
    )

    offline = sum(
        member.status in (
            discord.Status.offline,
            discord.Status.invisible,
        )
        for member in humans
    )

    streaming = sum(
        any(
            isinstance(activity, discord.Streaming)
            for activity in member.activities
        )
        for member in humans
    )

    return {
        "cached": len(members),
        "total": guild.member_count or len(members),
        "humans": len(humans),
        "bots": len(bots),
        "online": online,
        "idle": idle,
        "dnd": dnd,
        "offline": offline,
        "streaming": streaming,
    }


def get_channel_statistics(guild):
    channels = guild.channels

    text_channels = [
        channel for channel in channels
        if isinstance(channel, discord.TextChannel)
        and not channel.is_news()
    ]

    announcement_channels = [
        channel for channel in channels
        if isinstance(channel, discord.TextChannel)
        and channel.is_news()
    ]

    voice_channels = [
        channel for channel in channels
        if isinstance(channel, discord.VoiceChannel)
    ]

    stage_channels = [
        channel for channel in channels
        if isinstance(channel, discord.StageChannel)
    ]

    categories = [
        channel for channel in channels
        if isinstance(channel, discord.CategoryChannel)
    ]

    forum_channels = [
        channel for channel in channels
        if isinstance(channel, discord.ForumChannel)
    ]

    threads = guild.threads

    return {
        "text": len(text_channels),
        "announcements": len(announcement_channels),
        "voice": len(voice_channels),
        "stage": len(stage_channels),
        "categories": len(categories),
        "forums": len(forum_channels),
        "threads": len(threads),
        "total": len(channels),
    }


def get_role_statistics(guild):
    roles = guild.roles

    normal_roles = [
        role for role in roles
        if not role.is_default() and not role.managed
    ]

    managed_roles = [
        role for role in roles
        if role.managed
    ]

    members_with_roles = sum(
        len(member.roles) > 1
        for member in guild.members
    )

    return {
        "total": max(len(roles) - 1, 0),
        "normal": len(normal_roles),
        "managed": len(managed_roles),
        "members_with_roles": members_with_roles,
    }


def get_emoji_statistics(guild):
    emojis = guild.emojis

    animated = sum(emoji.animated for emoji in emojis)
    static = len(emojis) - animated

    return {
        "total": len(emojis),
        "animated": animated,
        "static": static,
        "stickers": len(guild.stickers),
    }


def get_boost_statistics(guild):
    boosts = guild.premium_subscription_count or 0
    tier = guild.premium_tier

    levels = {
        0: "No Level",
        1: "Level 1",
        2: "Level 2",
        3: "Level 3",
    }

    return {
        "count": boosts,
        "tier": levels.get(tier, f"Level {tier}"),
        "boosters": sum(
            member.premium_since is not None
            for member in guild.members
        ),
    }


def get_server_age(guild):
    now = datetime.now(timezone.utc)
    created = guild.created_at

    days = max((now - created).days, 0)
    years, remaining_days = divmod(days, 365)

    if years:
        return f"{years} years, {remaining_days} days"

    return f"{days} days"


def get_server_security(guild):
    return {
        "verification": get_enum_name(guild.verification_level),
        "content_filter": get_enum_name(guild.explicit_content_filter),
        "notifications": get_enum_name(guild.default_notifications),
        "mfa": get_enum_name(guild.mfa_level),
        "afk_timeout": f"{guild.afk_timeout // 60} minutes",
    }


# =========================================================
# COMPONENTS V2 STATISTICS
# =========================================================

def build_stats_view(guild: discord.Guild):
    members = get_member_statistics(guild)
    channels = get_channel_statistics(guild)
    roles = get_role_statistics(guild)
    emojis = get_emoji_statistics(guild)
    boosts = get_boost_statistics(guild)
    security = get_server_security(guild)

    created = f"<t:{int(guild.created_at.timestamp())}:F>"
    created_relative = f"<t:{int(guild.created_at.timestamp())}:R>"
    updated = f"<t:{int(discord.utils.utcnow().timestamp())}:F>"

    owner = guild.owner.mention if guild.owner else f"<@{guild.owner_id}>"

    icon_text = (
        f"[Server Icon]({guild.icon.url})"
        if guild.icon else "No icon"
    )

    banner_text = (
        f"[Server Banner]({guild.banner.url})"
        if guild.banner else "No banner"
    )

    features = [
        feature.replace("_", " ").title()
        for feature in guild.features
    ]

    features_text = (
        ", ".join(features[:10])
        if features else "No special features"
    )

    if len(features) > 10:
        features_text += f" and {len(features) - 10} more"

    boost_progress = (
        "Enabled"
        if guild.premium_progress_bar_enabled
        else "Disabled"
    )

    system_channel = (
        guild.system_channel.mention
        if guild.system_channel else "Not configured"
    )

    rules_channel = (
        guild.rules_channel.mention
        if guild.rules_channel else "Not configured"
    )

    updates_channel = (
        guild.public_updates_channel.mention
        if guild.public_updates_channel else "Not configured"
    )

    afk_channel = (
        guild.afk_channel.mention
        if guild.afk_channel else "Not configured"
    )

    member_info = (
        f"**Total Members:** {format_number(members['total'])}\n"
        f"**Humans:** {format_number(members['humans'])}\n"
        f"**Bots:** {format_number(members['bots'])}\n"
        f"**Cached Members:** {format_number(members['cached'])}\n"
        f"**Members with Roles:** {format_number(roles['members_with_roles'])}"
    )

    status_info = (
        f"{ONLINE_PC_STATUS} **Online:** {format_number(members['online'])}\n"
        f"{IDLE_STATUS} **Idle:** {format_number(members['idle'])}\n"
        f"{DND_STATUS} **Do Not Disturb:** {format_number(members['dnd'])}\n"
        f"{STREAMING_STATUS} **Streaming:** {format_number(members['streaming'])}\n"
        f"{OFFLINE_STATUS} **Offline:** {format_number(members['offline'])}\n"
        "-# Status counts are based on cached human members. Streaming can overlap with Online."
    )

    channel_info = (
        f"**Total Channels:** {format_number(channels['total'])}\n"
        f"**Text Channels:** {format_number(channels['text'])}\n"
        f"**Announcement Channels:** {format_number(channels['announcements'])}\n"
        f"**Voice Channels:** {format_number(channels['voice'])}\n"
        f"**Stage Channels:** {format_number(channels['stage'])}\n"
        f"**Forum Channels:** {format_number(channels['forums'])}\n"
        f"**Categories:** {format_number(channels['categories'])}\n"
        f"**Active Cached Threads:** {format_number(channels['threads'])}"
    )

    role_info = (
        f"**Total Roles:** {format_number(roles['total'])}\n"
        f"**Normal Roles:** {format_number(roles['normal'])}\n"
        f"**Managed Roles:** {format_number(roles['managed'])}"
    )

    boost_info = (
        f"**Boost Count:** {format_number(boosts['count'])}\n"
        f"**Server Level:** {boosts['tier']}\n"
        f"**Cached Boosters:** {format_number(boosts['boosters'])}\n"
        f"**Boost Progress Bar:** {boost_progress}"
    )

    emoji_info = (
        f"**Total Emojis:** {format_number(emojis['total'])}\n"
        f"**Static Emojis:** {format_number(emojis['static'])}\n"
        f"**Animated Emojis:** {format_number(emojis['animated'])}\n"
        f"**Stickers:** {format_number(emojis['stickers'])}"
    )

    security_info = (
        f"**Verification Level:** {security['verification']}\n"
        f"**Explicit Content Filter:** {security['content_filter']}\n"
        f"**Default Notifications:** {security['notifications']}\n"
        f"**2FA Requirement:** {security['mfa']}\n"
        f"**AFK Timeout:** {security['afk_timeout']}"
    )

    server_info = (
        f"**Server Name:** {guild.name}\n"
        f"**Server ID:** `{guild.id}`\n"
        f"**Owner:** {owner}\n"
        f"**Preferred Language:** {guild.preferred_locale}\n"
        f"**Server Age:** {get_server_age(guild)}\n"
        f"**Created:** {created}\n"
        f"**Created Relative:** {created_relative}\n"
        f"**Icon:** {icon_text}\n"
        f"**Banner:** {banner_text}"
    )

    channel_settings = (
        f"**System Channel:** {system_channel}\n"
        f"**Rules Channel:** {rules_channel}\n"
        f"**Community Updates:** {updates_channel}\n"
        f"**AFK Channel:** {afk_channel}"
    )

    server_features = (
        f"**Features:** {features_text}\n"
        f"**Maximum Members:** {format_number(guild.max_members or 0)}\n"
        f"**File Upload Limit:** {guild.filesize_limit // (1024 * 1024)} MB"
    )

    view = discord.ui.LayoutView(timeout=None)

    container = discord.ui.Container(
        discord.ui.TextDisplay(
            "# 📊 LEGENDS SERVER STATISTICS\n"
            f"### {guild.name}\n"
            "-# Live server information • Automatically updated every minute"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large),

        discord.ui.TextDisplay(
            "## 👥 Member Statistics\n"
            f"{member_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 🟢 Member Status\n"
            f"{status_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 📁 Channel Statistics\n"
            f"{channel_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 🎭 Role Statistics\n"
            f"{role_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 🚀 Server Boosts\n"
            f"{boost_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 😀 Emojis & Stickers\n"
            f"{emoji_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 🔐 Security Settings\n"
            f"{security_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## ⚙️ Server Information\n"
            f"{server_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 📌 Channel Configuration\n"
            f"{channel_settings}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## ✨ Server Features\n"
            f"{server_features}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large),

        discord.ui.TextDisplay(
            "### 🔄 Statistics Update\n"
            f"**Last Updated:** {updated}\n"
            "-# Powered by LEGENDS System-BOT"
        ),
        accent_colour=discord.Color.from_rgb(88, 101, 242),
    )

    view.add_item(container)

    return view


# =========================================================
# GET STATS CHANNEL
# =========================================================

async def get_stats_channel():
    try:
        channel = bot.get_channel(STATS_CHANNEL_ID)

        if channel is None:
            channel = await bot.fetch_channel(STATS_CHANNEL_ID)

        if isinstance(channel, discord.TextChannel):
            return channel

        logging.error(
            "Stats channel %s is not a text channel.",
            STATS_CHANNEL_ID,
        )

    except discord.NotFound:
        logging.error(
            "Stats channel %s does not exist.",
            STATS_CHANNEL_ID,
        )

    except discord.Forbidden:
        logging.error(
            "Bot cannot access stats channel %s.",
            STATS_CHANNEL_ID,
        )

    except discord.HTTPException:
        logging.exception("Failed to fetch stats channel")

    except Exception:
        logging.exception("Stats channel error")

    return None


# =========================================================
# UPDATE STATISTICS
# =========================================================

async def update_stats_for_guild(guild: discord.Guild):
    global stats_data

    if guild is None:
        return

    # Try to fill the member cache so the statistics are more complete.
    if not guild.chunked:
        try:
            await guild.chunk(cache=True)
        except (discord.Forbidden, discord.HTTPException):
            logging.warning("Could not fully chunk guild members.")

    channel = await get_stats_channel()

    if channel is None:
        logging.error("Statistics channel not found.")
        return

    view = build_stats_view(guild)

    message_id = stats_data.get("message_id")
    stored_guild_id = stats_data.get("guild_id")
    stored_channel_id = stats_data.get("channel_id")

    if stored_channel_id != STATS_CHANNEL_ID:
        message_id = None
        stats_data["message_id"] = None
        stats_data["channel_id"] = STATS_CHANNEL_ID

    if message_id and stored_guild_id == guild.id:
        try:
            message = await channel.fetch_message(int(message_id))

            await message.edit(
                content=None,
                embeds=[],
                view=view,
            )

            logging.info("Components V2 stats message updated.")
            return

        except discord.NotFound:
            logging.warning(
                "Old stats message not found. Creating a new one."
            )
            stats_data["message_id"] = None

        except discord.Forbidden:
            logging.error("Bot has no permission to edit stats.")
            return

        except discord.HTTPException:
            logging.exception("Failed to edit stats")
            return

    try:
        message = await channel.send(view=view)

        stats_data = {
            "message_id": message.id,
            "channel_id": STATS_CHANNEL_ID,
            "guild_id": guild.id,
        }

        save_stats_data(stats_data)

        logging.info(
            "Components V2 stats message created: %s",
            message.id,
        )

    except discord.Forbidden:
        logging.error("Bot has no permission to send stats.")

    except discord.HTTPException:
        logging.exception("Failed to create stats message")

    except Exception:
        logging.exception("Unexpected stats error")


# =========================================================
# AUTOMATIC STATS UPDATE
# =========================================================

@tasks.loop(minutes=1)
async def update_stats_message():
    guild_id = stats_data.get("guild_id")

    if not guild_id:
        return

    guild = bot.get_guild(int(guild_id))

    if guild is not None:
        await update_stats_for_guild(guild)


@update_stats_message.before_loop
async def before_stats_loop():
    await bot.wait_until_ready()


# =========================================================
# BOT READY
# =========================================================

@bot.event
async def on_ready():
    logging.info(
        "Logged in as %s (%s)",
        bot.user,
        bot.user.id if bot.user else "?",
    )

    await set_bot_presence()

    if not update_stats_message.is_running():
        update_stats_message.start()

    logging.info("Bot is ready!")


# =========================================================
# OWNER CHECK
# =========================================================

def owner_only():
    async def predicate(interaction: discord.Interaction):
        return interaction.user.id == OWNER_ID

    return app_commands.check(predicate)


# =========================================================
# PREFIX COMMANDS
# =========================================================

@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    if message.content.strip().lower() == "!my stats bot":

        if message.author.id != OWNER_ID:
            return

        if message.guild is None:
            return

        try:
            await message.delete()
        except (
            discord.NotFound,
            discord.Forbidden,
            discord.HTTPException,
        ):
            pass

        stats_data["guild_id"] = message.guild.id
        stats_data["channel_id"] = STATS_CHANNEL_ID
        stats_data["message_id"] = None

        save_stats_data(stats_data)

        logging.info(
            "Creating Components V2 stats in channel %s...",
            STATS_CHANNEL_ID,
        )

        await update_stats_for_guild(message.guild)
        return

    await bot.process_commands(message)


# =========================================================
# /open dms
# =========================================================

class OpenDMsView(discord.ui.View):

    def __init__(self, user_id: int):
        super().__init__(timeout=300)
        self.user_id = user_id

        settings_button = discord.ui.Button(
            label="Through Settings",
            emoji="⚙️",
            style=discord.ButtonStyle.link,
            url="https://discord.com/settings/privacy",
        )

        self.add_item(settings_button)

        profile_button = discord.ui.Button(
            label="Through Bot Profile",
            emoji="🤖",
            style=discord.ButtonStyle.secondary,
        )

        profile_button.callback = self.profile_callback
        self.add_item(profile_button)

        self.check_button = discord.ui.Button(
            label="Check DMs",
            emoji="🔍",
            style=discord.ButtonStyle.success,
        )

        self.check_button.callback = self.check_dms_callback
        self.add_item(self.check_button)

    async def interaction_check(
        self,
        interaction: discord.Interaction,
    ) -> bool:

        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ This panel belongs to another user.",
                ephemeral=True,
            )
            return False

        return True

    async def profile_callback(
        self,
        interaction: discord.Interaction,
    ):

        await interaction.response.send_message(
            "🤖 Open my profile and use **Add App** to add the bot to your apps.",
            ephemeral=True,
        )

    async def check_dms_callback(
        self,
        interaction: discord.Interaction,
    ):

        try:
            test_message = await interaction.user.send(
                "✅ DM check successful."
            )

            try:
                await test_message.delete()
            except (discord.Forbidden, discord.HTTPException):
                pass

            self.check_button.disabled = True

            await interaction.response.edit_message(view=self)

            await interaction.followup.send(
                "✅ Your DMs are now open!",
                ephemeral=True,
            )

        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Your DMs are still closed.",
                ephemeral=True,
            )

        except discord.HTTPException:
            await interaction.response.send_message(
                "❌ I couldn't check your DMs right now.",
                ephemeral=True,
            )


open_group = app_commands.Group(
    name="open",
    description="Open and check settings",
)


@open_group.command(
    name="dms",
    description="Check and open your DMs with the bot",
)
async def open_dms(interaction: discord.Interaction):

    try:
        test_message = await interaction.user.send(
            "✅ DM check successful."
        )

        try:
            await test_message.delete()
        except (discord.Forbidden, discord.HTTPException):
            pass

        await interaction.response.send_message(
            "✅ Your DMs are already open!",
            ephemeral=True,
        )
        return

    except discord.Forbidden:
        pass

    except discord.HTTPException:
        await interaction.response.send_message(
            "❌ I couldn't check your DMs right now.",
            ephemeral=True,
        )
        return

    embed = discord.Embed(
        title="📩 Open DMs",
        description=(
            "Your DMs are currently closed.\n\n"
            "**Choose one of the methods below:**\n\n"
            "⚙️ **Through Settings**\n"
            "Open your Discord Privacy settings and allow "
            "direct messages from server members.\n\n"
            "🤖 **Through Bot Profile**\n"
            "Open my profile and use **Add App**.\n\n"
            "🔍 **Check DMs**\n"
            "After changing the settings, press the button "
            "to check again."
        ),
        color=discord.Color.blurple(),
    )

    await interaction.response.send_message(
        embed=embed,
        view=OpenDMsView(interaction.user.id),
        ephemeral=True,
    )


bot.tree.add_command(open_group)


# =========================================================
# /send message and /send dms
# =========================================================

send_group = app_commands.Group(
    name="send",
    description="Send messages",
)


class SendMessageEditorModal(discord.ui.Modal):
    def __init__(self, panel):
        super().__init__(title="Edit Message")
        self.panel = panel

        if panel.message_type == "normal":
            self.body = discord.ui.TextInput(
                label="Message text",
                style=discord.TextStyle.paragraph,
                placeholder="Write your message...",
                max_length=4000,
                required=True,
                default=panel.body or None,
            )
            self.add_item(self.body)
            return

        self.title_input = discord.ui.TextInput(
            label="Title",
            placeholder="Optional title",
            max_length=256,
            required=False,
            default=panel.title or None,
        )
        self.body = discord.ui.TextInput(
            label="Description / content",
            style=discord.TextStyle.paragraph,
            placeholder="Write the main message...",
            max_length=4000,
            required=True,
            default=panel.body or None,
        )
        self.color_input = discord.ui.TextInput(
            label="Color (HEX, e.g. #5865F2)",
            placeholder="#5865F2",
            max_length=7,
            required=False,
            default=panel.color or "#5865F2",
        )
        self.image_input = discord.ui.TextInput(
            label="Image URL (optional)",
            placeholder="https://...",
            max_length=500,
            required=False,
            default=panel.image_url or None,
        )
        self.footer_input = discord.ui.TextInput(
            label="Footer (optional)",
            placeholder="Footer text",
            max_length=2048,
            required=False,
            default=panel.footer or None,
        )
        self.add_item(self.title_input)
        self.add_item(self.body)
        self.add_item(self.color_input)
        self.add_item(self.image_input)
        self.add_item(self.footer_input)

    async def on_submit(self, interaction: discord.Interaction):
        if self.panel.message_type == "normal":
            self.panel.body = self.body.value.strip()
        else:
            self.panel.title = self.title_input.value.strip()
            self.panel.body = self.body.value.strip()
            self.panel.color = self.color_input.value.strip() or "#5865F2"
            self.panel.image_url = self.image_input.value.strip()
            self.panel.footer = self.footer_input.value.strip()

        await interaction.response.edit_message(
            embed=self.panel.make_panel_embed(),
            view=self.panel,
        )


class SendCustomPrefixModal(discord.ui.Modal, title="Custom Message Prefix"):
    prefix_input = discord.ui.TextInput(
        label="Your prefix",
        placeholder="LEGENDS:",
        max_length=80,
        required=True,
    )

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        if panel.custom_prefix:
            self.prefix_input.default = panel.custom_prefix

    async def on_submit(self, interaction: discord.Interaction):
        self.panel.custom_prefix = self.prefix_input.value.strip()
        self.panel.prefix_mode = "custom"
        await interaction.response.edit_message(
            embed=self.panel.make_panel_embed(),
            view=self.panel,
        )


class SendMessagePanelView(discord.ui.View):
    def __init__(self, owner_id: int):
        super().__init__(timeout=600)
        self.owner_id = owner_id
        self.channel = None
        self.message_type = "normal"
        self.prefix_mode = "bot"
        self.custom_prefix = ""
        self.body = ""
        self.title = ""
        self.color = "#5865F2"
        self.image_url = ""
        self.footer = ""

        channel_select = discord.ui.ChannelSelect(
            placeholder="Choose a destination channel",
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            min_values=1,
            max_values=1,
            row=0,
        )
        channel_select.callback = self.channel_selected
        self.add_item(channel_select)

        type_select = discord.ui.Select(
            placeholder="Choose message type",
            options=[
                discord.SelectOption(label="Normal Message", value="normal", description="Plain text message"),
                discord.SelectOption(label="Embed", value="embed", description="Rich embed with title, color and image"),
                discord.SelectOption(label="Component V2", value="v2", description="Modern container-based message"),
            ],
            row=1,
        )
        type_select.callback = self.type_selected
        self.add_item(type_select)

        prefix_select = discord.ui.Select(
            placeholder="Choose message prefix",
            options=[
                discord.SelectOption(label="BOT:", value="bot", description="Add BOT: before the message"),
                discord.SelectOption(label="No Prefix", value="none", description="Send without a prefix"),
                discord.SelectOption(label="Custom", value="custom", description="Use your own prefix"),
            ],
            row=2,
        )
        prefix_select.callback = self.prefix_selected
        self.add_item(prefix_select)

        edit_button = discord.ui.Button(label="Edit Content", emoji="✏️", style=discord.ButtonStyle.primary, row=3)
        edit_button.callback = self.edit_content
        self.add_item(edit_button)

        custom_button = discord.ui.Button(label="Custom Prefix", emoji="🏷️", style=discord.ButtonStyle.secondary, row=3)
        custom_button.callback = self.edit_custom_prefix
        self.add_item(custom_button)

        preview_button = discord.ui.Button(label="Preview", emoji="👁️", style=discord.ButtonStyle.secondary, row=3)
        preview_button.callback = self.preview_message
        self.add_item(preview_button)

        send_button = discord.ui.Button(label="Send", emoji="📨", style=discord.ButtonStyle.success, row=4)
        send_button.callback = self.send_message
        self.add_item(send_button)

        cancel_button = discord.ui.Button(label="Cancel", emoji="✖️", style=discord.ButtonStyle.danger, row=4)
        cancel_button.callback = self.cancel
        self.add_item(cancel_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "❌ This control panel belongs to the bot owner.",
                ephemeral=True,
            )
            return False
        return True

    def prefix_text(self) -> str:
        if self.prefix_mode == "bot":
            return "**BOT:** "
        if self.prefix_mode == "custom" and self.custom_prefix:
            return f"**{self.custom_prefix}** "
        return ""

    def make_panel_embed(self) -> discord.Embed:
        channel_text = self.channel.mention if self.channel else "Not selected"
        type_names = {"normal": "Normal Message", "embed": "Embed", "v2": "Component V2"}
        prefix_names = {"bot": "BOT:", "none": "No Prefix", "custom": self.custom_prefix or "Custom (not configured)"}
        content_status = "Configured" if self.body else "Not configured"

        embed = discord.Embed(
            title="📨 Send Message — Control Panel",
            description=(
                "Configure your message below, preview it, then press **Send**.\n\n"
                "**Destination:** " + channel_text + "\n"
                "**Message type:** " + type_names[self.message_type] + "\n"
                "**Prefix:** " + prefix_names[self.prefix_mode] + "\n"
                "**Content:** " + content_status
            ),
            color=discord.Color.blurple(),
        )
        embed.set_footer(text="Only the bot owner can use this panel.")
        return embed

    async def channel_selected(self, interaction: discord.Interaction):
        select = next(item for item in self.children if isinstance(item, discord.ui.ChannelSelect))
        self.channel = select.values[0]
        await interaction.response.edit_message(embed=self.make_panel_embed(), view=self)

    async def type_selected(self, interaction: discord.Interaction):
        select = next(item for item in self.children if isinstance(item, discord.ui.Select) and any(o.value == "normal" for o in item.options))
        self.message_type = select.values[0]
        await interaction.response.edit_message(embed=self.make_panel_embed(), view=self)

    async def prefix_selected(self, interaction: discord.Interaction):
        select = next(item for item in self.children if isinstance(item, discord.ui.Select) and any(o.value == "bot" for o in item.options))
        self.prefix_mode = select.values[0]
        await interaction.response.edit_message(embed=self.make_panel_embed(), view=self)

    async def edit_content(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SendMessageEditorModal(self))

    async def edit_custom_prefix(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SendCustomPrefixModal(self))

    def build_embed(self):
        try:
            raw = self.color.strip().replace("#", "")
            color_value = int(raw, 16) if raw else 0x5865F2
            if len(raw) != 6:
                raise ValueError
        except ValueError:
            raise ValueError("Color must be a HEX value such as #5865F2.")

        embed = discord.Embed(
            title=self.title or None,
            description=self.body or None,
            color=discord.Color(color_value),
        )
        if self.image_url:
            embed.set_image(url=self.image_url)
        if self.footer:
            embed.set_footer(text=self.footer)
        return embed

    def build_v2_view(self):
        view = discord.ui.LayoutView(timeout=None)
        container = discord.ui.Container()
        prefix = self.prefix_text().replace("**", "")
        if prefix:
            container.add_item(discord.ui.TextDisplay(f"**{prefix}**"))
        if self.title:
            container.add_item(discord.ui.TextDisplay(f"# {self.title}"))
        if self.body:
            container.add_item(discord.ui.TextDisplay(self.body))
        if self.footer:
            container.add_item(discord.ui.Separator())
            container.add_item(discord.ui.TextDisplay(f"-# {self.footer}"))
        if not self.title and not self.body and not self.footer:
            container.add_item(discord.ui.TextDisplay("No content configured."))
        try:
            raw = self.color.strip().replace("#", "")
            if len(raw) == 6:
                container.accent_colour = discord.Color(int(raw, 16))
        except ValueError:
            pass
        view.add_item(container)
        return view

    async def preview_message(self, interaction: discord.Interaction):
        if not self.body:
            await interaction.response.send_message("❌ Add message content first using **Edit Content**.", ephemeral=True)
            return
        try:
            if self.message_type == "normal":
                await interaction.response.send_message(
                    self.prefix_text() + self.body,
                    ephemeral=True,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            elif self.message_type == "embed":
                await interaction.response.send_message(
                    content=self.prefix_text() or None,
                    embed=self.build_embed(),
                    ephemeral=True,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            else:
                await interaction.response.send_message(
                    view=self.build_v2_view(),
                    ephemeral=True,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)

    async def send_message(self, interaction: discord.Interaction):
        if self.channel is None:
            await interaction.response.send_message("❌ Choose a destination channel first.", ephemeral=True)
            return
        if not self.body:
            await interaction.response.send_message("❌ Add message content first using **Edit Content**.", ephemeral=True)
            return

        try:
            if self.message_type == "normal":
                await self.channel.send(
                    self.prefix_text() + self.body,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            elif self.message_type == "embed":
                await self.channel.send(
                    content=self.prefix_text() or None,
                    embed=self.build_embed(),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            else:
                await self.channel.send(
                    view=self.build_v2_view(),
                    allowed_mentions=discord.AllowedMentions.none(),
                )

            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(
                content="✅ Message sent successfully.",
                embed=None,
                view=self,
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ I don't have permission to send messages in that channel.",
                ephemeral=True,
            )
        except (discord.HTTPException, ValueError) as exc:
            await interaction.response.send_message(
                f"❌ Failed to send the message: {exc}",
                ephemeral=True,
            )

    async def cancel(self, interaction: discord.Interaction):
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(
            content="Message setup cancelled.",
            embed=None,
            view=self,
        )


@send_group.command(
    name="message",
    description="Open the message sending control panel",
)
@owner_only()
async def send_message(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            "❌ Use this command inside a server.",
            ephemeral=True,
        )
        return

    panel = SendMessagePanelView(interaction.user.id)
    await interaction.response.send_message(
        embed=panel.make_panel_embed(),
        view=panel,
        ephemeral=True,
    )


@send_group.command(
    name="dms",
    description="Send a direct message to a user",
)
@app_commands.describe(
    user="User to send the DM to",
    message="Message to send",
)
@owner_only()
async def send_dms(
    interaction: discord.Interaction,
    user: discord.User,
    message: str,
):

    try:
        server_name = (
            interaction.guild.name
            if interaction.guild
            else "Unknown Server"
        )

        await user.send(
            f"**BOT:** {message}\n"
            f"-# Server: {server_name}"
        )

        await interaction.response.send_message(
            "DM sent successfully.",
            ephemeral=True,
        )

    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ Could not send a DM. The user's DMs are closed.",
            ephemeral=True,
        )

    except discord.HTTPException:
        await interaction.response.send_message(
            "❌ Could not send the DM.",
            ephemeral=True,
        )


bot.tree.add_command(send_group)

# =========================================================
# /clear message
# =========================================================

clear_group = app_commands.Group(
    name="clear",
    description="Clear messages",
)


@clear_group.command(
    name="message",
    description="Delete messages from a channel",
)
@app_commands.describe(
    channel="Channel to clear",
    number_of_messages="Number of messages to delete",
)
@owner_only()
async def clear_message(
    interaction: discord.Interaction,
    channel: discord.TextChannel,
    number_of_messages: app_commands.Range[int, 1, 100],
):

    try:
        await interaction.response.defer(ephemeral=True)

        deleted = await channel.purge(
            limit=number_of_messages
        )

        await interaction.followup.send(
            f"Deleted {len(deleted)} message(s).",
            ephemeral=True,
        )

    except discord.Forbidden:
        message = (
            "❌ I don't have permission to delete messages in this channel."
        )

        if interaction.response.is_done():
            await interaction.followup.send(
                message,
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                message,
                ephemeral=True,
            )

    except discord.HTTPException:
        message = "❌ Failed to delete the messages."

        if interaction.response.is_done():
            await interaction.followup.send(
                message,
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                message,
                ephemeral=True,
            )


bot.tree.add_command(clear_group)


# =========================================================
# SLASH COMMAND ERRORS
# =========================================================

@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError,
):

    if isinstance(error, app_commands.CheckFailure):
        message = "❌ You do not have permission to use this command."
    else:
        logging.error(
            "Slash command error: %s",
            error,
            exc_info=(
                type(error),
                error,
                error.__traceback__,
            ),
        )
        message = "❌ The command failed. Please try again later."

    try:
        if interaction.response.is_done():
            await interaction.followup.send(
                message,
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                message,
                ephemeral=True,
            )

    except (discord.HTTPException, discord.InteractionResponded):
        pass


# =========================================================
# /КАЛЬКУЛЯТОР — COMPONENTS V2
# =========================================================

_CALCULATOR_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def calculate_calculator_expression(expression: str) -> str:
    # Safely evaluate basic arithmetic without eval().
    if not expression or len(expression) > 90:
        raise ValueError("Invalid expression.")

    normalized = expression.replace("×", "*").replace("÷", "/").replace("−", "-")
    tree = ast.parse(normalized, mode="eval")
    if len(list(ast.walk(tree))) > 50:
        raise ValueError("Expression is too complex.")

    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                if isinstance(node.value, int) and node.value.bit_length() > 256:
                    raise ValueError("Number is too large.")
                if isinstance(node.value, float) and not math.isfinite(node.value):
                    raise ValueError("Invalid number.")
                return node.value
            raise ValueError("Only numbers are allowed.")
        if isinstance(node, ast.BinOp):
            operation = _CALCULATOR_OPERATORS.get(type(node.op))
            if operation is None:
                raise ValueError("Unsupported operation.")
            result = operation(evaluate(node.left), evaluate(node.right))
            if isinstance(result, int) and result.bit_length() > 512:
                raise ValueError("Result is too large.")
            if isinstance(result, float) and not math.isfinite(result):
                raise ValueError("Result is out of range.")
            return result
        if isinstance(node, ast.UnaryOp):
            operation = _CALCULATOR_OPERATORS.get(type(node.op))
            if operation is None:
                raise ValueError("Unsupported operation.")
            return operation(evaluate(node.operand))
        raise ValueError("Only basic arithmetic is supported.")
import os
import json
import logging
import ast
import operator
import math
from threading import Thread
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks
from flask import Flask

# =========================================================
# CONFIGURATION
# =========================================================

TOKEN = os.environ.get("DISCORD_TOKEN")
OWNER_ID = 1176149190192152626

DATA_DIR = os.environ.get("DATA_DIR", ".")
os.makedirs(DATA_DIR, exist_ok=True)
STATS_DATA_FILE = os.path.join(DATA_DIR, "stats_data.json")
STATS_CHANNEL_ID = 1542994435472760953

ONLINE_PC_STATUS = "<:Online_pc_status:1557533156322582649>"
IDLE_STATUS = "<:Idle_status:1557533355711660082>"
DND_STATUS = "<:Doesnotbother_Status:1557533152639983646>"
STREAMING_STATUS = "<:Streaming_Status:1557533349105631284>"
OFFLINE_STATUS = "<:Offline_status:1557533351546458163>"

EXTENSIONS = [
    "message",
    "ticket",
    "chests",
    "rps",
    "drops",
    "verification",
    "welcome",
    "suggest",
    "automod",
    "generates",
    "gameprofiles",
    "announcement_site",
    "status_bot",
    "voice_bot",
    "info",
    "rules",
    "economy",
    "clan",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

# =========================================================
# FLASK / RAILWAY
# =========================================================

app = Flask(__name__)


@app.route("/")
def home():
    return "System-BOT is online!"


@app.route("/health")
def health():
    return {"status": "ok"}


def run_flask():
    server_port = int(os.getenv("SERVER_PORT", "8080"))

    app.run(
        host="0.0.0.0",
        port=server_port,
        debug=False,
        use_reloader=False
    )

# =========================================================
# STATS DATA
# =========================================================

def load_stats_data():
    default_data = {
        "message_id": None,
        "channel_id": STATS_CHANNEL_ID,
        "guild_id": None,
    }

    if not os.path.exists(STATS_DATA_FILE):
        return default_data

    try:
        with open(STATS_DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            return default_data

        data["channel_id"] = STATS_CHANNEL_ID
        data.setdefault("message_id", None)
        data.setdefault("guild_id", None)

        return data

    except Exception:
        logging.exception("Failed to load stats_data.json")
        return default_data


def save_stats_data(data):
    temp_file = STATS_DATA_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    os.replace(temp_file, STATS_DATA_FILE)


stats_data = load_stats_data()


# =========================================================
# DISCORD BOT
# =========================================================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True


class TournamentBot(commands.Bot):

    async def setup_hook(self):
        for extension in EXTENSIONS:
            try:
                await self.load_extension(extension)
                logging.info("Loaded extension: %s.py", extension)

            except Exception:
                logging.exception(
                    "Failed to load extension: %s.py",
                    extension,
                )

        try:
            synced = await self.tree.sync()
            logging.info(
                "Slash commands synced: %s",
                len(synced),
            )

        except Exception:
            logging.exception("Failed to sync slash commands")


bot = TournamentBot(
    command_prefix="!",
    intents=intents,
)

bot.web_app = app


# =========================================================
# BOT PRESENCE
# =========================================================

async def set_bot_presence():
    """Restore the saved activity and keep the bot's status set to Do Not Disturb."""
    try:
        from status_bot import apply_saved_presence

        await apply_saved_presence(bot)
        saved_activity = bot.activity

        await bot.change_presence(
            status=discord.Status.dnd,
            activity=saved_activity,
        )
        logging.info("Bot presence set to DO NOT DISTURB; saved activity preserved.")

    except Exception:
        logging.exception("Failed to set DO NOT DISTURB bot presence")


# =========================================================
# STATISTICS HELPERS
# =========================================================

def format_number(number):
    return f"{number:,}"


def get_enum_name(value):
    if value is None:
        return "Unknown"

    return getattr(value, "name", str(value)).replace("_", " ").title()


def get_member_statistics(guild):
    members = guild.members

    humans = [member for member in members if not member.bot]
    bots = [member for member in members if member.bot]

    online = sum(
        member.status == discord.Status.online
        for member in humans
    )

    idle = sum(
        member.status == discord.Status.idle
        for member in humans
    )

    dnd = sum(
        member.status == discord.Status.dnd
        for member in humans
    )

    offline = sum(
        member.status in (
            discord.Status.offline,
            discord.Status.invisible,
        )
        for member in humans
    )

    streaming = sum(
        any(
            isinstance(activity, discord.Streaming)
            for activity in member.activities
        )
        for member in humans
    )

    return {
        "cached": len(members),
        "total": guild.member_count or len(members),
        "humans": len(humans),
        "bots": len(bots),
        "online": online,
        "idle": idle,
        "dnd": dnd,
        "offline": offline,
        "streaming": streaming,
    }


def get_channel_statistics(guild):
    channels = guild.channels

    text_channels = [
        channel for channel in channels
        if isinstance(channel, discord.TextChannel)
        and not channel.is_news()
    ]

    announcement_channels = [
        channel for channel in channels
        if isinstance(channel, discord.TextChannel)
        and channel.is_news()
    ]

    voice_channels = [
        channel for channel in channels
        if isinstance(channel, discord.VoiceChannel)
    ]

    stage_channels = [
        channel for channel in channels
        if isinstance(channel, discord.StageChannel)
    ]

    categories = [
        channel for channel in channels
        if isinstance(channel, discord.CategoryChannel)
    ]

    forum_channels = [
        channel for channel in channels
        if isinstance(channel, discord.ForumChannel)
    ]

    threads = guild.threads

    return {
        "text": len(text_channels),
        "announcements": len(announcement_channels),
        "voice": len(voice_channels),
        "stage": len(stage_channels),
        "categories": len(categories),
        "forums": len(forum_channels),
        "threads": len(threads),
        "total": len(channels),
    }


def get_role_statistics(guild):
    roles = guild.roles

    normal_roles = [
        role for role in roles
        if not role.is_default() and not role.managed
    ]

    managed_roles = [
        role for role in roles
        if role.managed
    ]

    members_with_roles = sum(
        len(member.roles) > 1
        for member in guild.members
    )

    return {
        "total": max(len(roles) - 1, 0),
        "normal": len(normal_roles),
        "managed": len(managed_roles),
        "members_with_roles": members_with_roles,
    }


def get_emoji_statistics(guild):
    emojis = guild.emojis

    animated = sum(emoji.animated for emoji in emojis)
    static = len(emojis) - animated

    return {
        "total": len(emojis),
        "animated": animated,
        "static": static,
        "stickers": len(guild.stickers),
    }


def get_boost_statistics(guild):
    boosts = guild.premium_subscription_count or 0
    tier = guild.premium_tier

    levels = {
        0: "No Level",
        1: "Level 1",
        2: "Level 2",
        3: "Level 3",
    }

    return {
        "count": boosts,
        "tier": levels.get(tier, f"Level {tier}"),
        "boosters": sum(
            member.premium_since is not None
            for member in guild.members
        ),
    }


def get_server_age(guild):
    now = datetime.now(timezone.utc)
    created = guild.created_at

    days = max((now - created).days, 0)
    years, remaining_days = divmod(days, 365)

    if years:
        return f"{years} years, {remaining_days} days"

    return f"{days} days"


def get_server_security(guild):
    return {
        "verification": get_enum_name(guild.verification_level),
        "content_filter": get_enum_name(guild.explicit_content_filter),
        "notifications": get_enum_name(guild.default_notifications),
        "mfa": get_enum_name(guild.mfa_level),
        "afk_timeout": f"{guild.afk_timeout // 60} minutes",
    }


# =========================================================
# COMPONENTS V2 STATISTICS
# =========================================================

def build_stats_view(guild: discord.Guild):
    members = get_member_statistics(guild)
    channels = get_channel_statistics(guild)
    roles = get_role_statistics(guild)
    emojis = get_emoji_statistics(guild)
    boosts = get_boost_statistics(guild)
    security = get_server_security(guild)

    created = f"<t:{int(guild.created_at.timestamp())}:F>"
    created_relative = f"<t:{int(guild.created_at.timestamp())}:R>"
    updated = f"<t:{int(discord.utils.utcnow().timestamp())}:F>"

    owner = guild.owner.mention if guild.owner else f"<@{guild.owner_id}>"

    icon_text = (
        f"[Server Icon]({guild.icon.url})"
        if guild.icon else "No icon"
    )

    banner_text = (
        f"[Server Banner]({guild.banner.url})"
        if guild.banner else "No banner"
    )

    features = [
        feature.replace("_", " ").title()
        for feature in guild.features
    ]

    features_text = (
        ", ".join(features[:10])
        if features else "No special features"
    )

    if len(features) > 10:
        features_text += f" and {len(features) - 10} more"

    boost_progress = (
        "Enabled"
        if guild.premium_progress_bar_enabled
        else "Disabled"
    )

    system_channel = (
        guild.system_channel.mention
        if guild.system_channel else "Not configured"
    )

    rules_channel = (
        guild.rules_channel.mention
        if guild.rules_channel else "Not configured"
    )

    updates_channel = (
        guild.public_updates_channel.mention
        if guild.public_updates_channel else "Not configured"
    )

    afk_channel = (
        guild.afk_channel.mention
        if guild.afk_channel else "Not configured"
    )

    member_info = (
        f"**Total Members:** {format_number(members['total'])}\n"
        f"**Humans:** {format_number(members['humans'])}\n"
        f"**Bots:** {format_number(members['bots'])}\n"
        f"**Cached Members:** {format_number(members['cached'])}\n"
        f"**Members with Roles:** {format_number(roles['members_with_roles'])}"
    )

    status_info = (
        f"{ONLINE_PC_STATUS} **Online:** {format_number(members['online'])}\n"
        f"{IDLE_STATUS} **Idle:** {format_number(members['idle'])}\n"
        f"{DND_STATUS} **Do Not Disturb:** {format_number(members['dnd'])}\n"
        f"{STREAMING_STATUS} **Streaming:** {format_number(members['streaming'])}\n"
        f"{OFFLINE_STATUS} **Offline:** {format_number(members['offline'])}\n"
        "-# Status counts are based on cached human members. Streaming can overlap with Online."
    )

    channel_info = (
        f"**Total Channels:** {format_number(channels['total'])}\n"
        f"**Text Channels:** {format_number(channels['text'])}\n"
        f"**Announcement Channels:** {format_number(channels['announcements'])}\n"
        f"**Voice Channels:** {format_number(channels['voice'])}\n"
        f"**Stage Channels:** {format_number(channels['stage'])}\n"
        f"**Forum Channels:** {format_number(channels['forums'])}\n"
        f"**Categories:** {format_number(channels['categories'])}\n"
        f"**Active Cached Threads:** {format_number(channels['threads'])}"
    )

    role_info = (
        f"**Total Roles:** {format_number(roles['total'])}\n"
        f"**Normal Roles:** {format_number(roles['normal'])}\n"
        f"**Managed Roles:** {format_number(roles['managed'])}"
    )

    boost_info = (
        f"**Boost Count:** {format_number(boosts['count'])}\n"
        f"**Server Level:** {boosts['tier']}\n"
        f"**Cached Boosters:** {format_number(boosts['boosters'])}\n"
        f"**Boost Progress Bar:** {boost_progress}"
    )

    emoji_info = (
        f"**Total Emojis:** {format_number(emojis['total'])}\n"
        f"**Static Emojis:** {format_number(emojis['static'])}\n"
        f"**Animated Emojis:** {format_number(emojis['animated'])}\n"
        f"**Stickers:** {format_number(emojis['stickers'])}"
    )

    security_info = (
        f"**Verification Level:** {security['verification']}\n"
        f"**Explicit Content Filter:** {security['content_filter']}\n"
        f"**Default Notifications:** {security['notifications']}\n"
        f"**2FA Requirement:** {security['mfa']}\n"
        f"**AFK Timeout:** {security['afk_timeout']}"
    )

    server_info = (
        f"**Server Name:** {guild.name}\n"
        f"**Server ID:** `{guild.id}`\n"
        f"**Owner:** {owner}\n"
        f"**Preferred Language:** {guild.preferred_locale}\n"
        f"**Server Age:** {get_server_age(guild)}\n"
        f"**Created:** {created}\n"
        f"**Created Relative:** {created_relative}\n"
        f"**Icon:** {icon_text}\n"
        f"**Banner:** {banner_text}"
    )

    channel_settings = (
        f"**System Channel:** {system_channel}\n"
        f"**Rules Channel:** {rules_channel}\n"
        f"**Community Updates:** {updates_channel}\n"
        f"**AFK Channel:** {afk_channel}"
    )

    server_features = (
        f"**Features:** {features_text}\n"
        f"**Maximum Members:** {format_number(guild.max_members or 0)}\n"
        f"**File Upload Limit:** {guild.filesize_limit // (1024 * 1024)} MB"
    )

    view = discord.ui.LayoutView(timeout=None)

    container = discord.ui.Container(
        discord.ui.TextDisplay(
            "# 📊 LEGENDS SERVER STATISTICS\n"
            f"### {guild.name}\n"
            "-# Live server information • Automatically updated every minute"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large),

        discord.ui.TextDisplay(
            "## 👥 Member Statistics\n"
            f"{member_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 🟢 Member Status\n"
            f"{status_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 📁 Channel Statistics\n"
            f"{channel_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 🎭 Role Statistics\n"
            f"{role_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 🚀 Server Boosts\n"
            f"{boost_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 😀 Emojis & Stickers\n"
            f"{emoji_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 🔐 Security Settings\n"
            f"{security_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## ⚙️ Server Information\n"
            f"{server_info}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## 📌 Channel Configuration\n"
            f"{channel_settings}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),

        discord.ui.TextDisplay(
            "## ✨ Server Features\n"
            f"{server_features}"
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large),

        discord.ui.TextDisplay(
            "### 🔄 Statistics Update\n"
            f"**Last Updated:** {updated}\n"
            "-# Powered by LEGENDS System-BOT"
        ),
        accent_colour=discord.Color.from_rgb(88, 101, 242),
    )

    view.add_item(container)

    return view


# =========================================================
# GET STATS CHANNEL
# =========================================================

async def get_stats_channel():
    try:
        channel = bot.get_channel(STATS_CHANNEL_ID)

        if channel is None:
            channel = await bot.fetch_channel(STATS_CHANNEL_ID)

        if isinstance(channel, discord.TextChannel):
            return channel

        logging.error(
            "Stats channel %s is not a text channel.",
            STATS_CHANNEL_ID,
        )

    except discord.NotFound:
        logging.error(
            "Stats channel %s does not exist.",
            STATS_CHANNEL_ID,
        )

    except discord.Forbidden:
        logging.error(
            "Bot cannot access stats channel %s.",
            STATS_CHANNEL_ID,
        )

    except discord.HTTPException:
        logging.exception("Failed to fetch stats channel")

    except Exception:
        logging.exception("Stats channel error")

    return None


# =========================================================
# UPDATE STATISTICS
# =========================================================

async def update_stats_for_guild(guild: discord.Guild):
    global stats_data

    if guild is None:
        return

    # Try to fill the member cache so the statistics are more complete.
    if not guild.chunked:
        try:
            await guild.chunk(cache=True)
        except (discord.Forbidden, discord.HTTPException):
            logging.warning("Could not fully chunk guild members.")

    channel = await get_stats_channel()

    if channel is None:
        logging.error("Statistics channel not found.")
        return

    view = build_stats_view(guild)

    message_id = stats_data.get("message_id")
    stored_guild_id = stats_data.get("guild_id")
    stored_channel_id = stats_data.get("channel_id")

    if stored_channel_id != STATS_CHANNEL_ID:
        message_id = None
        stats_data["message_id"] = None
        stats_data["channel_id"] = STATS_CHANNEL_ID

    if message_id and stored_guild_id == guild.id:
        try:
            message = await channel.fetch_message(int(message_id))

            await message.edit(
                content=None,
                embeds=[],
                view=view,
            )

            logging.info("Components V2 stats message updated.")
            return

        except discord.NotFound:
            logging.warning(
                "Old stats message not found. Creating a new one."
            )
            stats_data["message_id"] = None

        except discord.Forbidden:
            logging.error("Bot has no permission to edit stats.")
            return

        except discord.HTTPException:
            logging.exception("Failed to edit stats")
            return

    try:
        message = await channel.send(view=view)

        stats_data = {
            "message_id": message.id,
            "channel_id": STATS_CHANNEL_ID,
            "guild_id": guild.id,
        }

        save_stats_data(stats_data)

        logging.info(
            "Components V2 stats message created: %s",
            message.id,
        )

    except discord.Forbidden:
        logging.error("Bot has no permission to send stats.")

    except discord.HTTPException:
        logging.exception("Failed to create stats message")

    except Exception:
        logging.exception("Unexpected stats error")


# =========================================================
# AUTOMATIC STATS UPDATE
# =========================================================

@tasks.loop(minutes=1)
async def update_stats_message():
    guild_id = stats_data.get("guild_id")

    if not guild_id:
        return

    guild = bot.get_guild(int(guild_id))

    if guild is not None:
        await update_stats_for_guild(guild)


@update_stats_message.before_loop
async def before_stats_loop():
    await bot.wait_until_ready()


# =========================================================
# BOT READY
# =========================================================

@bot.event
async def on_ready():
    logging.info(
        "Logged in as %s (%s)",
        bot.user,
        bot.user.id if bot.user else "?",
    )

    await set_bot_presence()

    if not update_stats_message.is_running():
        update_stats_message.start()

    logging.info("Bot is ready!")


# =========================================================
# OWNER CHECK
# =========================================================

def owner_only():
    async def predicate(interaction: discord.Interaction):
        return interaction.user.id == OWNER_ID

    return app_commands.check(predicate)


# =========================================================
# PREFIX COMMANDS
# =========================================================

@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    if message.content.strip().lower() == "!my stats bot":

        if message.author.id != OWNER_ID:
            return

        if message.guild is None:
            return

        try:
            await message.delete()
        except (
            discord.NotFound,
            discord.Forbidden,
            discord.HTTPException,
        ):
            pass

        stats_data["guild_id"] = message.guild.id
        stats_data["channel_id"] = STATS_CHANNEL_ID
        stats_data["message_id"] = None

        save_stats_data(stats_data)

        logging.info(
            "Creating Components V2 stats in channel %s...",
            STATS_CHANNEL_ID,
        )

        await update_stats_for_guild(message.guild)
        return

    await bot.process_commands(message)


# =========================================================
# /open dms
# =========================================================

class OpenDMsView(discord.ui.View):

    def __init__(self, user_id: int):
        super().__init__(timeout=300)
        self.user_id = user_id

        settings_button = discord.ui.Button(
            label="Through Settings",
            emoji="⚙️",
            style=discord.ButtonStyle.link,
            url="https://discord.com/settings/privacy",
        )

        self.add_item(settings_button)

        profile_button = discord.ui.Button(
            label="Through Bot Profile",
            emoji="🤖",
            style=discord.ButtonStyle.secondary,
        )

        profile_button.callback = self.profile_callback
        self.add_item(profile_button)

        self.check_button = discord.ui.Button(
            label="Check DMs",
            emoji="🔍",
            style=discord.ButtonStyle.success,
        )

        self.check_button.callback = self.check_dms_callback
        self.add_item(self.check_button)

    async def interaction_check(
        self,
        interaction: discord.Interaction,
    ) -> bool:

        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "❌ This panel belongs to another user.",
                ephemeral=True,
            )
            return False

        return True

    async def profile_callback(
        self,
        interaction: discord.Interaction,
    ):

        await interaction.response.send_message(
            "🤖 Open my profile and use **Add App** to add the bot to your apps.",
            ephemeral=True,
        )

    async def check_dms_callback(
        self,
        interaction: discord.Interaction,
    ):

        try:
            test_message = await interaction.user.send(
                "✅ DM check successful."
            )

            try:
                await test_message.delete()
            except (discord.Forbidden, discord.HTTPException):
                pass

            self.check_button.disabled = True

            await interaction.response.edit_message(view=self)

            await interaction.followup.send(
                "✅ Your DMs are now open!",
                ephemeral=True,
            )

        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Your DMs are still closed.",
                ephemeral=True,
            )

        except discord.HTTPException:
            await interaction.response.send_message(
                "❌ I couldn't check your DMs right now.",
                ephemeral=True,
            )


open_group = app_commands.Group(
    name="open",
    description="Open and check settings",
)


@open_group.command(
    name="dms",
    description="Check and open your DMs with the bot",
)
async def open_dms(interaction: discord.Interaction):

    try:
        test_message = await interaction.user.send(
            "✅ DM check successful."
        )

        try:
            await test_message.delete()
        except (discord.Forbidden, discord.HTTPException):
            pass

        await interaction.response.send_message(
            "✅ Your DMs are already open!",
            ephemeral=True,
        )
        return

    except discord.Forbidden:
        pass

    except discord.HTTPException:
        await interaction.response.send_message(
            "❌ I couldn't check your DMs right now.",
            ephemeral=True,
        )
        return

    embed = discord.Embed(
        title="📩 Open DMs",
        description=(
            "Your DMs are currently closed.\n\n"
            "**Choose one of the methods below:**\n\n"
            "⚙️ **Through Settings**\n"
            "Open your Discord Privacy settings and allow "
            "direct messages from server members.\n\n"
            "🤖 **Through Bot Profile**\n"
            "Open my profile and use **Add App**.\n\n"
            "🔍 **Check DMs**\n"
            "After changing the settings, press the button "
            "to check again."
        ),
        color=discord.Color.blurple(),
    )

    await interaction.response.send_message(
        embed=embed,
        view=OpenDMsView(interaction.user.id),
        ephemeral=True,
    )


bot.tree.add_command(open_group)


# =========================================================
# /send message and /send dms
# =========================================================

send_group = app_commands.Group(
    name="send",
    description="Send messages",
)


class SendMessageEditorModal(discord.ui.Modal):
    def __init__(self, panel):
        super().__init__(title="Edit Message")
        self.panel = panel

        if panel.message_type == "normal":
            self.body = discord.ui.TextInput(
                label="Message text",
                style=discord.TextStyle.paragraph,
                placeholder="Write your message...",
                max_length=4000,
                required=True,
                default=panel.body or None,
            )
            self.add_item(self.body)
            return

        self.title_input = discord.ui.TextInput(
            label="Title",
            placeholder="Optional title",
            max_length=256,
            required=False,
            default=panel.title or None,
        )
        self.body = discord.ui.TextInput(
            label="Description / content",
            style=discord.TextStyle.paragraph,
            placeholder="Write the main message...",
            max_length=4000,
            required=True,
            default=panel.body or None,
        )
        self.color_input = discord.ui.TextInput(
            label="Color (HEX, e.g. #5865F2)",
            placeholder="#5865F2",
            max_length=7,
            required=False,
            default=panel.color or "#5865F2",
        )
        self.image_input = discord.ui.TextInput(
            label="Image URL (optional)",
            placeholder="https://...",
            max_length=500,
            required=False,
            default=panel.image_url or None,
        )
        self.footer_input = discord.ui.TextInput(
            label="Footer (optional)",
            placeholder="Footer text",
            max_length=2048,
            required=False,
            default=panel.footer or None,
        )
        self.add_item(self.title_input)
        self.add_item(self.body)
        self.add_item(self.color_input)
        self.add_item(self.image_input)
        self.add_item(self.footer_input)

    async def on_submit(self, interaction: discord.Interaction):
        if self.panel.message_type == "normal":
            self.panel.body = self.body.value.strip()
        else:
            self.panel.title = self.title_input.value.strip()
            self.panel.body = self.body.value.strip()
            self.panel.color = self.color_input.value.strip() or "#5865F2"
            self.panel.image_url = self.image_input.value.strip()
            self.panel.footer = self.footer_input.value.strip()

        await interaction.response.edit_message(
            embed=self.panel.make_panel_embed(),
            view=self.panel,
        )


class SendCustomPrefixModal(discord.ui.Modal, title="Custom Message Prefix"):
    prefix_input = discord.ui.TextInput(
        label="Your prefix",
        placeholder="LEGENDS:",
        max_length=80,
        required=True,
    )

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        if panel.custom_prefix:
            self.prefix_input.default = panel.custom_prefix

    async def on_submit(self, interaction: discord.Interaction):
        self.panel.custom_prefix = self.prefix_input.value.strip()
        self.panel.prefix_mode = "custom"
        await interaction.response.edit_message(
            embed=self.panel.make_panel_embed(),
            view=self.panel,
        )


class SendMessagePanelView(discord.ui.View):
    def __init__(self, owner_id: int):
        super().__init__(timeout=600)
        self.owner_id = owner_id
        self.channel = None
        self.message_type = "normal"
        self.prefix_mode = "bot"
        self.custom_prefix = ""
        self.body = ""
        self.title = ""
        self.color = "#5865F2"
        self.image_url = ""
        self.footer = ""

        channel_select = discord.ui.ChannelSelect(
            placeholder="Choose a destination channel",
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            min_values=1,
            max_values=1,
            row=0,
        )
        channel_select.callback = self.channel_selected
        self.add_item(channel_select)

        type_select = discord.ui.Select(
            placeholder="Choose message type",
            options=[
                discord.SelectOption(label="Normal Message", value="normal", description="Plain text message"),
                discord.SelectOption(label="Embed", value="embed", description="Rich embed with title, color and image"),
                discord.SelectOption(label="Component V2", value="v2", description="Modern container-based message"),
            ],
            row=1,
        )
        type_select.callback = self.type_selected
        self.add_item(type_select)

        prefix_select = discord.ui.Select(
            placeholder="Choose message prefix",
            options=[
                discord.SelectOption(label="BOT:", value="bot", description="Add BOT: before the message"),
                discord.SelectOption(label="No Prefix", value="none", description="Send without a prefix"),
                discord.SelectOption(label="Custom", value="custom", description="Use your own prefix"),
            ],
            row=2,
        )
        prefix_select.callback = self.prefix_selected
        self.add_item(prefix_select)

        edit_button = discord.ui.Button(label="Edit Content", emoji="✏️", style=discord.ButtonStyle.primary, row=3)
        edit_button.callback = self.edit_content
        self.add_item(edit_button)

        custom_button = discord.ui.Button(label="Custom Prefix", emoji="🏷️", style=discord.ButtonStyle.secondary, row=3)
        custom_button.callback = self.edit_custom_prefix
        self.add_item(custom_button)

        preview_button = discord.ui.Button(label="Preview", emoji="👁️", style=discord.ButtonStyle.secondary, row=3)
        preview_button.callback = self.preview_message
        self.add_item(preview_button)

        send_button = discord.ui.Button(label="Send", emoji="📨", style=discord.ButtonStyle.success, row=4)
        send_button.callback = self.send_message
        self.add_item(send_button)

        cancel_button = discord.ui.Button(label="Cancel", emoji="✖️", style=discord.ButtonStyle.danger, row=4)
        cancel_button.callback = self.cancel
        self.add_item(cancel_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "❌ This control panel belongs to the bot owner.",
                ephemeral=True,
            )
            return False
        return True

    def prefix_text(self) -> str:
        if self.prefix_mode == "bot":
            return "**BOT:** "
        if self.prefix_mode == "custom" and self.custom_prefix:
            return f"**{self.custom_prefix}** "
        return ""

    def make_panel_embed(self) -> discord.Embed:
        channel_text = self.channel.mention if self.channel else "Not selected"
        type_names = {"normal": "Normal Message", "embed": "Embed", "v2": "Component V2"}
        prefix_names = {"bot": "BOT:", "none": "No Prefix", "custom": self.custom_prefix or "Custom (not configured)"}
        content_status = "Configured" if self.body else "Not configured"

        embed = discord.Embed(
            title="📨 Send Message — Control Panel",
            description=(
                "Configure your message below, preview it, then press **Send**.\n\n"
                "**Destination:** " + channel_text + "\n"
                "**Message type:** " + type_names[self.message_type] + "\n"
                "**Prefix:** " + prefix_names[self.prefix_mode] + "\n"
                "**Content:** " + content_status
            ),
            color=discord.Color.blurple(),
        )
        embed.set_footer(text="Only the bot owner can use this panel.")
        return embed

    async def channel_selected(self, interaction: discord.Interaction):
        select = next(item for item in self.children if isinstance(item, discord.ui.ChannelSelect))
        self.channel = select.values[0]
        await interaction.response.edit_message(embed=self.make_panel_embed(), view=self)

    async def type_selected(self, interaction: discord.Interaction):
        select = next(item for item in self.children if isinstance(item, discord.ui.Select) and any(o.value == "normal" for o in item.options))
        self.message_type = select.values[0]
        await interaction.response.edit_message(embed=self.make_panel_embed(), view=self)

    async def prefix_selected(self, interaction: discord.Interaction):
        select = next(item for item in self.children if isinstance(item, discord.ui.Select) and any(o.value == "bot" for o in item.options))
        self.prefix_mode = select.values[0]
        await interaction.response.edit_message(embed=self.make_panel_embed(), view=self)

    async def edit_content(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SendMessageEditorModal(self))

    async def edit_custom_prefix(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SendCustomPrefixModal(self))

    def build_embed(self):
        try:
            raw = self.color.strip().replace("#", "")
            color_value = int(raw, 16) if raw else 0x5865F2
            if len(raw) != 6:
                raise ValueError
        except ValueError:
            raise ValueError("Color must be a HEX value such as #5865F2.")

        embed = discord.Embed(
            title=self.title or None,
            description=self.body or None,
            color=discord.Color(color_value),
        )
        if self.image_url:
            embed.set_image(url=self.image_url)
        if self.footer:
            embed.set_footer(text=self.footer)
        return embed

    def build_v2_view(self):
        view = discord.ui.LayoutView(timeout=None)
        container = discord.ui.Container()
        prefix = self.prefix_text().replace("**", "")
        if prefix:
            container.add_item(discord.ui.TextDisplay(f"**{prefix}**"))
        if self.title:
            container.add_item(discord.ui.TextDisplay(f"# {self.title}"))
        if self.body:
            container.add_item(discord.ui.TextDisplay(self.body))
        if self.footer:
            container.add_item(discord.ui.Separator())
            container.add_item(discord.ui.TextDisplay(f"-# {self.footer}"))
        if not self.title and not self.body and not self.footer:
            container.add_item(discord.ui.TextDisplay("No content configured."))
        try:
            raw = self.color.strip().replace("#", "")
            if len(raw) == 6:
                container.accent_colour = discord.Color(int(raw, 16))
        except ValueError:
            pass
        view.add_item(container)
        return view

    async def preview_message(self, interaction: discord.Interaction):
        if not self.body:
            await interaction.response.send_message("❌ Add message content first using **Edit Content**.", ephemeral=True)
            return
        try:
            if self.message_type == "normal":
                await interaction.response.send_message(
                    self.prefix_text() + self.body,
                    ephemeral=True,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            elif self.message_type == "embed":
                await interaction.response.send_message(
                    content=self.prefix_text() or None,
                    embed=self.build_embed(),
                    ephemeral=True,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            else:
                await interaction.response.send_message(
                    view=self.build_v2_view(),
                    ephemeral=True,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)

    async def send_message(self, interaction: discord.Interaction):
        if self.channel is None:
            await interaction.response.send_message("❌ Choose a destination channel first.", ephemeral=True)
            return
        if not self.body:
            await interaction.response.send_message("❌ Add message content first using **Edit Content**.", ephemeral=True)
            return

        try:
            if self.message_type == "normal":
                await self.channel.send(
                    self.prefix_text() + self.body,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            elif self.message_type == "embed":
                await self.channel.send(
                    content=self.prefix_text() or None,
                    embed=self.build_embed(),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            else:
                await self.channel.send(
                    view=self.build_v2_view(),
                    allowed_mentions=discord.AllowedMentions.none(),
                )

            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(
                content="✅ Message sent successfully.",
                embed=None,
                view=self,
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ I don't have permission to send messages in that channel.",
                ephemeral=True,
            )
        except (discord.HTTPException, ValueError) as exc:
            await interaction.response.send_message(
                f"❌ Failed to send the message: {exc}",
                ephemeral=True,
            )

    async def cancel(self, interaction: discord.Interaction):
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(
            content="Message setup cancelled.",
            embed=None,
            view=self,
        )


@send_group.command(
    name="message",
    description="Open the message sending control panel",
)
@owner_only()
async def send_message(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message(
            "❌ Use this command inside a server.",
            ephemeral=True,
        )
        return

    panel = SendMessagePanelView(interaction.user.id)
    await interaction.response.send_message(
        embed=panel.make_panel_embed(),
        view=panel,
        ephemeral=True,
    )


@send_group.command(
    name="dms",
    description="Send a direct message to a user",
)
@app_commands.describe(
    user="User to send the DM to",
    message="Message to send",
)
@owner_only()
async def send_dms(
    interaction: discord.Interaction,
    user: discord.User,
    message: str,
):

    try:
        server_name = (
            interaction.guild.name
            if interaction.guild
            else "Unknown Server"
        )

        await user.send(
            f"**BOT:** {message}\n"
            f"-# Server: {server_name}"
        )

        await interaction.response.send_message(
            "DM sent successfully.",
            ephemeral=True,
        )

    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ Could not send a DM. The user's DMs are closed.",
            ephemeral=True,
        )

    except discord.HTTPException:
        await interaction.response.send_message(
            "❌ Could not send the DM.",
            ephemeral=True,
        )


bot.tree.add_command(send_group)

# =========================================================
# /clear message
# =========================================================

clear_group = app_commands.Group(
    name="clear",
    description="Clear messages",
)


@clear_group.command(
    name="message",
    description="Delete messages from a channel",
)
@app_commands.describe(
    channel="Channel to clear",
    number_of_messages="Number of messages to delete",
)
@owner_only()
async def clear_message(
    interaction: discord.Interaction,
    channel: discord.TextChannel,
    number_of_messages: app_commands.Range[int, 1, 100],
):

    try:
        await interaction.response.defer(ephemeral=True)

        deleted = await channel.purge(
            limit=number_of_messages
        )

        await interaction.followup.send(
            f"Deleted {len(deleted)} message(s).",
            ephemeral=True,
        )

    except discord.Forbidden:
        message = (
            "❌ I don't have permission to delete messages in this channel."
        )

        if interaction.response.is_done():
            await interaction.followup.send(
                message,
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                message,
                ephemeral=True,
            )

    except discord.HTTPException:
        message = "❌ Failed to delete the messages."

        if interaction.response.is_done():
            await interaction.followup.send(
                message,
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                message,
                ephemeral=True,
            )


bot.tree.add_command(clear_group)


# =========================================================
# SLASH COMMAND ERRORS
# =========================================================

@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError,
):

    if isinstance(error, app_commands.CheckFailure):
        message = "❌ You do not have permission to use this command."
    else:
        logging.error(
            "Slash command error: %s",
            error,
            exc_info=(
                type(error),
                error,
                error.__traceback__,
            ),
        )
        message = "❌ The command failed. Please try again later."

    try:
        if interaction.response.is_done():
            await interaction.followup.send(
                message,
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                message,
                ephemeral=True,
            )

    except (discord.HTTPException, discord.InteractionResponded):
        pass


# =========================================================
# /КАЛЬКУЛЯТОР — COMPONENTS V2
# =========================================================

_CALCULATOR_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def calculate_calculator_expression(expression: str) -> str:
    # Safely evaluate basic arithmetic without eval().
    if not expression or len(expression) > 90:
        raise ValueError("Invalid expression.")

    normalized = expression.replace("×", "*").replace("÷", "/").replace("−", "-")
    tree = ast.parse(normalized, mode="eval")
    if len(list(ast.walk(tree))) > 50:
        raise ValueError("Expression is too complex.")

    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                if isinstance(node.value, int) and node.value.bit_length() > 256:
                    raise ValueError("Number is too large.")
                if isinstance(node.value, float) and not math.isfinite(node.value):
                    raise ValueError("Invalid number.")
                return node.value
            raise ValueError("Only numbers are allowed.")
        if isinstance(node, ast.BinOp):
            operation = _CALCULATOR_OPERATORS.get(type(node.op))
            if operation is None:
                raise ValueError("Unsupported operation.")
            result = operation(evaluate(node.left), evaluate(node.right))
            if isinstance(result, int) and result.bit_length() > 512:
                raise ValueError("Result is too large.")
            if isinstance(result, float) and not math.isfinite(result):
                raise ValueError("Result is out of range.")
            return result
        if isinstance(node, ast.UnaryOp):
            operation = _CALCULATOR_OPERATORS.get(type(node.op))
            if operation is None:
                raise ValueError("Unsupported operation.")
            return operation(evaluate(node.operand))
        raise ValueError("Only basic arithmetic is supported.")

    result = evaluate(tree)
    if isinstance(result, float):
        if not math.isfinite(result):
            raise ValueError("Result is out of range.")
        return f"{result:.10f}".rstrip("0").rstrip(".") or "0"
    return str(result)


class CalculatorView(discord.ui.LayoutView):
    # Each user gets a private calculator panel.
    def __init__(self, owner_id: int, expression: str = "", result_text: str = ""):
        super().__init__(timeout=600)
        self.owner_id = owner_id
        self.expression = expression
        self.result_text = result_text

        container = discord.ui.Container(
            discord.ui.TextDisplay(
                "# 🧮 LEGENDS CALCULATOR\n"
                "-# Basic arithmetic • Private calculator"
            ),
            discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large),
            discord.ui.TextDisplay(
                "### Expression\n"
                f"```{self.expression or '0'}```\n"
                "### Result\n"
                f"**{self.result_text or '—'}**"
            ),
            discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large),
            accent_colour=discord.Color.from_rgb(88, 101, 242),
        )

        rows = [
            [("C", "clear", discord.ButtonStyle.danger), ("⌫", "back", discord.ButtonStyle.secondary), ("(", "(", discord.ButtonStyle.secondary), (")", ")", discord.ButtonStyle.secondary), ("÷", "÷", discord.ButtonStyle.primary)],
            [("7", "7", discord.ButtonStyle.secondary), ("8", "8", discord.ButtonStyle.secondary), ("9", "9", discord.ButtonStyle.secondary), ("×", "×", discord.ButtonStyle.primary)],
            [("4", "4", discord.ButtonStyle.secondary), ("5", "5", discord.ButtonStyle.secondary), ("6", "6", discord.ButtonStyle.secondary), ("−", "−", discord.ButtonStyle.primary)],
            [("1", "1", discord.ButtonStyle.secondary), ("2", "2", discord.ButtonStyle.secondary), ("3", "3", discord.ButtonStyle.secondary), ("+", "+", discord.ButtonStyle.primary)],
            [("0", "0", discord.ButtonStyle.secondary), (".", ".", discord.ButtonStyle.secondary), ("%", "%", discord.ButtonStyle.secondary), ("=", "equals", discord.ButtonStyle.success)],
        ]

        for row_data in rows:
            action_row = discord.ui.ActionRow()
            for label, value, style in row_data:
                button = discord.ui.Button(label=label, style=style)

                async def button_callback(interaction: discord.Interaction, selected=value):
                    await self.handle_button(interaction, selected)

                button.callback = button_callback
                action_row.add_item(button)
            container.add_item(action_row)

        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "❌ This calculator belongs to another user.",
                ephemeral=True,
            )
            return False
        return True

    async def handle_button(self, interaction: discord.Interaction, value: str):
        if value == "clear":
            self.expression = ""
            self.result_text = ""
        elif value == "back":
            self.expression = self.expression[:-1]
            self.result_text = ""
        elif value == "equals":
            try:
                self.result_text = calculate_calculator_expression(self.expression)
                self.expression = self.result_text
            except ZeroDivisionError:
                self.result_text = "Cannot divide by zero."
            except (ValueError, SyntaxError, OverflowError):
                self.result_text = "Invalid expression."
        else:
            if len(self.expression) >= 90:
                await interaction.response.send_message(
                    "❌ The expression is too long. Press C to clear it.",
                    ephemeral=True,
                )
                return
            self.expression += value
            self.result_text = ""

        await interaction.response.edit_message(
            view=CalculatorView(self.owner_id, self.expression, self.result_text)
        )


@bot.tree.command(
    name="calculator",
    description="Open the calculator",
)
async def calculator_command(interaction: discord.Interaction):
    await interaction.response.send_message(
        view=CalculatorView(interaction.user.id),
        ephemeral=True,
    )



# =========================================================
# PERSONAL CALENDAR — PRIVATE EVENTS + DM REMINDERS
# =========================================================

CALENDAR_DATA_FILE = os.path.join(DATA_DIR, "personal_calendar.json")
CALENDAR_TZ = ZoneInfo("Asia/Baku")


def load_calendar_data():
    if not os.path.exists(CALENDAR_DATA_FILE):
        return {"users": {}}
    try:
        with open(CALENDAR_DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict) or not isinstance(data.get("users"), dict):
            return {"users": {}}
        return data
    except Exception:
        logging.exception("Failed to load personal_calendar.json")
        return {"users": {}}


def save_calendar_data():
    os.makedirs(DATA_DIR, exist_ok=True)
    temporary = CALENDAR_DATA_FILE + ".tmp"
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(calendar_data, file, ensure_ascii=False, indent=2)
    os.replace(temporary, CALENDAR_DATA_FILE)


calendar_data = load_calendar_data()


def calendar_user_data(user_id: int):
    users = calendar_data.setdefault("users", {})
    return users.setdefault(str(user_id), {"notifications": True, "events": []})


def format_calendar_events(user_id: int) -> str:
    user_data = calendar_user_data(user_id)
    events = []
    now = datetime.now(CALENDAR_TZ)
    for event in user_data.get("events", []):
        try:
            when = datetime.fromisoformat(event["when"]).astimezone(CALENDAR_TZ)
        except (KeyError, TypeError, ValueError):
            continue
        if when >= now:
            events.append((when, event))
    events.sort(key=lambda item: item[0])
    if not events:
        return "No upcoming events. Press **＋ Add event** to create one."
    lines = []
    for when, event in events[:10]:
        reminder = int(event.get("reminder_minutes", 15))
        reminder_text = "At event time" if reminder == 0 else f"{reminder} min before"
        lines.append(
            f"**{discord.utils.escape_markdown(event.get('title', 'Untitled'))}**\n"
            f"`{when:%d.%m.%Y • %H:%M}` (Baku) · Reminder: {reminder_text}"
        )
        if event.get("description"):
            lines.append(f"-# {discord.utils.escape_markdown(event['description'][:180])}")
    return "\n\n".join(lines)


class CalendarEventModal(discord.ui.Modal, title="Create personal event"):
    title_input = discord.ui.TextInput(
        label="Event title", placeholder="Example: Meeting", max_length=70
    )
    date_input = discord.ui.TextInput(
        label="Date (DD.MM.YYYY)", placeholder="25.12.2026", max_length=10
    )
    time_input = discord.ui.TextInput(
        label="Time in Baku (HH:MM)", placeholder="18:30", max_length=5
    )
    reminder_input = discord.ui.TextInput(
        label="Reminder minutes before (0 = at event)",
        placeholder="15", default="15", max_length=4, required=True
    )
    description_input = discord.ui.TextInput(
        label="Description (optional)", style=discord.TextStyle.paragraph,
        required=False, max_length=300, placeholder="Additional details"
    )

    def __init__(self, owner_id: int):
        super().__init__()
        self.owner_id = owner_id

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This calendar belongs to another user.", ephemeral=True)
            return
        try:
            when = datetime.strptime(
                f"{self.date_input.value.strip()} {self.time_input.value.strip()}",
                "%d.%m.%Y %H:%M",
            ).replace(tzinfo=CALENDAR_TZ)
            reminder = int(self.reminder_input.value.strip())
            if reminder < 0 or reminder > 10080:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                "❌ Invalid date, time, or reminder. Use DD.MM.YYYY, HH:MM, and 0–10080 minutes.",
                ephemeral=True,
            )
            return
        if when <= datetime.now(CALENDAR_TZ):
            await interaction.response.send_message("❌ The event must be in the future.", ephemeral=True)
            return

        user_data = calendar_user_data(self.owner_id)
        events = user_data.setdefault("events", [])
        if len(events) >= 50:
            await interaction.response.send_message("❌ You can have up to 50 upcoming events.", ephemeral=True)
            return
        events.append({
            "id": str(int(datetime.now(timezone.utc).timestamp() * 1000)),
            "title": self.title_input.value.strip(),
            "description": self.description_input.value.strip(),
            "when": when.isoformat(),
            "reminder_minutes": reminder,
            "notified": False,
        })
        save_calendar_data()
        await interaction.response.send_message(
            f"✅ Event **{discord.utils.escape_markdown(self.title_input.value.strip())}** saved for **{when:%d.%m.%Y at %H:%M}** (Baku).",
            ephemeral=True,
        )


class PersonalCalendarView(discord.ui.LayoutView):
    def __init__(self, owner_id: int):
        super().__init__(timeout=600)
        self.owner_id = owner_id
        user_data = calendar_user_data(owner_id)
        enabled = user_data.get("notifications", True)
        container = discord.ui.Container(
            discord.ui.TextDisplay(
                "# 📅 LEGENDS PERSONAL CALENDAR\n"
                "-# Your private events • Only you can see this panel"
            ),
            discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large),
            discord.ui.TextDisplay("### Upcoming events\n" + format_calendar_events(owner_id)),
            discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large),
            discord.ui.TextDisplay(
                f"### Direct message reminders\n{'🟢 Enabled' if enabled else '🔴 Disabled'}\n"
                "-# Time zone: Asia/Baku (UTC+4)"
            ),
            accent_colour=discord.Color.from_rgb(88, 101, 242),
        )
        add_button = discord.ui.Button(label="＋ Add event", style=discord.ButtonStyle.primary)
        async def add_callback(interaction: discord.Interaction):
            await interaction.response.send_modal(CalendarEventModal(self.owner_id))
        add_button.callback = add_callback

        toggle_button = discord.ui.Button(
            label="Disable reminders" if enabled else "Enable reminders",
            style=discord.ButtonStyle.secondary,
        )
        async def toggle_callback(interaction: discord.Interaction):
            data = calendar_user_data(self.owner_id)
            data["notifications"] = not data.get("notifications", True)
            save_calendar_data()
            await interaction.response.edit_message(view=PersonalCalendarView(self.owner_id))
        toggle_button.callback = toggle_callback

        refresh_button = discord.ui.Button(label="Refresh", emoji="🔄", style=discord.ButtonStyle.secondary)
        async def refresh_callback(interaction: discord.Interaction):
            await interaction.response.edit_message(view=PersonalCalendarView(self.owner_id))
        refresh_button.callback = refresh_callback

        container.add_item(discord.ui.ActionRow(add_button, toggle_button, refresh_button))
        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("❌ This is not your personal calendar.", ephemeral=True)
            return False
        return True


@bot.tree.command(name="calendar", description="Open your private personal calendar")
async def personal_calendar_command(interaction: discord.Interaction):
    await interaction.response.send_message(
        view=PersonalCalendarView(interaction.user.id),
        ephemeral=True,
    )


@tasks.loop(seconds=30)
async def calendar_reminder_loop():
    now = datetime.now(timezone.utc)
    changed = False
    for user_id, user_data in list(calendar_data.get("users", {}).items()):
        if not user_data.get("notifications", True):
            continue
        for event in user_data.get("events", []):
            if event.get("notified"):
                continue
            try:
                event_time = datetime.fromisoformat(event["when"]).astimezone(timezone.utc)
                reminder_minutes = max(0, int(event.get("reminder_minutes", 15)))
            except (KeyError, TypeError, ValueError):
                continue
            notify_at = event_time - timedelta(minutes=reminder_minutes)
            reminder_window_end = event_time + timedelta(seconds=60)
            if notify_at <= now < reminder_window_end:
                try:
                    user = bot.get_user(int(user_id)) or await bot.fetch_user(int(user_id))
                    local_time = event_time.astimezone(CALENDAR_TZ)
                    await user.send(
                        "🔔 **Calendar reminder**\n"
                        f"**{discord.utils.escape_markdown(event.get('title', 'Untitled'))}**\n"
                        f"{local_time:%d.%m.%Y at %H:%M} (Baku)\n"
                        f"{discord.utils.escape_markdown(event.get('description', '')[:500])}"
                    )
                    event["notified"] = True
                    changed = True
                except (discord.Forbidden, discord.NotFound):
                    logging.info("Could not DM calendar reminder to user %s", user_id)
                except discord.HTTPException:
                    logging.exception("Calendar reminder DM failed for user %s", user_id)
            elif now >= event_time:
                # Expired events are marked so the scheduler will not retry them forever.
                event["notified"] = True
                changed = True
    if changed:
        save_calendar_data()


@calendar_reminder_loop.before_loop
async def before_calendar_reminder_loop():
    await bot.wait_until_ready()


@bot.listen("on_ready")
async def start_calendar_reminders():
    if not calendar_reminder_loop.is_running():
        calendar_reminder_loop.start()


# =========================================================
# START
# =========================================================

if __name__ == "__main__":

    import traceback

    try:
        logging.info("====================================")
        logging.info("LEGENDS SYSTEM-BOT STARTING")
        logging.info("====================================")

        if not TOKEN:
            raise RuntimeError(
                "DISCORD_TOKEN is missing from Altare Variables."
            )

        os.makedirs(DATA_DIR, exist_ok=True)

        logging.info("DATA_DIR: %s", DATA_DIR)
        logging.info("Starting Flask server...")

        flask_thread = Thread(
            target=run_flask,
            daemon=True,
            name="FlaskServer",
        )

        flask_thread.start()

        logging.info("Flask server thread started.")
        logging.info("Starting Discord bot...")

        bot.run(TOKEN, log_handler=None)

    except KeyboardInterrupt:
        logging.info("Bot stopped manually.")

    except Exception:
        logging.critical(
            "FATAL STARTUP ERROR:",
            exc_info=True,
        )
        traceback.print_exc()
        raise

    finally:
        logging.info("LEGENDS SYSTEM-BOT stopped.")
