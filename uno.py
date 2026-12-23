import asyncio
import random
from dataclasses import dataclass, field
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands


# ============================================================
# UNO — standalone discord.py extension
# ============================================================

CARD_EMOJIS = {
    "red": {
        "0": "<:Card_red0:1585223341864910930>",
        "1": "<:Card_red1:1585223351612350514>",
        "2": "<:Card_red2:1585223347363385394>",
        "3": "<:Card_red3:1585223363700330496>",
        "4": "<:Card_red4:1585223368875974847>",
        "5": "<:Card_red5:1585223366166446140>",
        "6": "<:Card_red6:1585223235899752579>",
        "7": "<:Card_red7:1585223233798410320>",
        "8": "<:Card_red8:1585223240417153085>",
        "9": "<:Card_red9:1585223238055764128>",
        "Draw 2": "<:Card_red_draw_2:1585223231692865546>",
        "Reverse": "<:Card_red_reverse:1585223229394522152>",
        "Skip": "<:Card_red_skip:1585223227389780069>",
    },
    "green": {
        "0": "<:Card_green0:1585223331932803162>",
        "1": "<:Card_green1:1585223317294547025>",
        "2": "<:Card_green2:1585223315100799016>",
        "3": "<:Card_green3:1585223321841311744>",
        "4": "<:Card_green4:1585223319819391116>",
        "5": "<:Card_green5:1585223311636430919>",
        "6": "<:Card_green6:1585223338895081472>",
        "7": "<:Card_green7:1585223336496201848>",
        "8": "<:Card_green8:1585223356616278016>",
        "9": "<:Card_green9:1585223353864814703>",
        "Draw 2": "<:Card_green_draw_2:1585223344557523064>",
        "Reverse": "<:Card_green_reverse:1585223361443926187>",
        "Skip": "<:Card_green_skip:1585223359078072340>",
    },
    "blue": {
        "0": "<:Card_blue0:1585223278023155773>",
        "1": "<:Card_blue1:1585223292330049688>",
        "2": "<:Card_blue2:1585223287775039629>",
        "3": "<:Card_blue3:1585223267885514782>",
        "4": "<:Card_blue4:1585223263058006076>",
        "5": "<:Card_blue5:1585223272541192305>",
        "6": "<:Card_blue6:1585223270104571974>",
        "7": "<:Card_blue7:1585223256019832863>",
        "8": "<:Card_blue8:1585223253465628673>",
        "9": "<:Card_blue9:1585223302803103765>",
        "Draw 2": "<:Card_blue_draw_2:1585223334138745004>",
        "Reverse": "<:Card_blue_reverse:1585223329487388752>",
        "Skip": "<:Card_blue_skip:1585223323896258581>",
    },
    "yellow": {
        "0": "<:Card_yellow0:1585223244766642227>",
        "1": "<:Card_yellow1:1585223242568835082>",
        "2": "<:Card_yellow2:1585223250709971065>",
        "3": "<:Card_yellow3:1585223248151318630>",
        "4": "<:Card_yellow4:1585223280103522455>",
        "5": "<:Card_yellow5:1585223275343253515>",
        "6": "<:Card_yellow6:1585223289972723742>",
        "7": "<:Card_yellow7:1585223285216641075>",
        "8": "<:Card_yellow8:1585223265662795818>",
        "9": "<:Card_yellow9:1585223260663185499>",
        "Draw 2": "<:Card_yellow_draw_2:1585223294527864893>",
        "Reverse": "<:Card_yellow_reverse:1585223309144887376>",
        "Skip": "<:Card_yellow_skip:1585223296675225682>",
    },
}
WILD_EMOJI = "<:Card_wild_color:1585223306792140850>"
WILD4_EMOJI = "<:Card_wild_draw_4:1585223298906722444>"
BACK_EMOJI = "<:Card_back:1585223282804789352>"
UNO_EMOJI = "<:UNO_Last_Card:1585223326509436939>"
COLORS = ("red", "green", "blue", "yellow")
COLOR_NAMES = {"red": "Red", "green": "Green", "blue": "Blue", "yellow": "Yellow"}


@dataclass
class Card:
    color: Optional[str]
    value: str

    @property
    def emoji(self):
        if self.value == "Wild":
            return WILD_EMOJI
        if self.value == "Wild Draw 4":
            return WILD4_EMOJI
        return CARD_EMOJIS[self.color][self.value]

    @property
    def label(self):
        return self.value if self.color is None else f"{COLOR_NAMES[self.color]} {self.value}"


def make_deck():
    deck = []
    for color in COLORS:
        for number in range(10):
            deck.extend([Card(color, str(number)), Card(color, str(number))])
        for action in ("Reverse", "Skip", "Draw 2"):
            deck.extend([Card(color, action), Card(color, action)])
    deck.extend([Card(None, "Wild") for _ in range(4)])
    deck.extend([Card(None, "Wild Draw 4") for _ in range(4)])
    random.shuffle(deck)
    return deck


@dataclass
class UnoGame:
    players: list
    channel: discord.abc.Messageable
    message: Optional[discord.Message] = None
    hands: dict = field(default_factory=dict)
    deck: list = field(default_factory=list)
    discard: list = field(default_factory=list)
    current: int = 0
    direction: int = 1
    active_color: Optional[str] = None
    seconds: int = 20
    history: list = field(default_factory=list)
    finished: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    task: Optional[asyncio.Task] = None
    view: Optional[discord.ui.View] = None

    def start(self):
        self.deck = make_deck()
        self.hands = {p.id: [] for p in self.players}
        for _ in range(7):
            for p in self.players:
                self.hands[p.id].append(self.draw_from_deck())
        first = self.draw_from_deck()
        while first.value in ("Wild", "Wild Draw 4"):
            self.deck.append(first)
            random.shuffle(self.deck)
            first = self.draw_from_deck()
        self.discard = [first]
        self.active_color = first.color
        self.current = random.randrange(len(self.players))
        self.seconds = 20
        self.history = [f"Game started — {first.label}"]

    def draw_from_deck(self):
        if not self.deck:
            if len(self.discard) > 1:
                top = self.discard.pop()
                self.deck = self.discard[:]
                self.discard = [top]
                random.shuffle(self.deck)
            else:
                self.deck = make_deck()
        return self.deck.pop()

    @property
    def top(self):
        return self.discard[-1]

    def next_index(self, steps=1):
        return (self.current + self.direction * steps) % len(self.players)

    def legal(self, card):
        if card.value in ("Wild", "Wild Draw 4"):
            return True
        return card.color == self.active_color or card.value == self.top.value

    def advance(self, steps=1):
        self.current = self.next_index(steps)
        self.seconds = 20

    async def refresh(self):
        if self.message is None or self.finished:
            return
        try:
            await self.message.edit(embed=self.make_embed(), view=self.view)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            # A transient edit failure must not crash the game timer.
            pass

    def make_embed(self):
        current_player = self.players[self.current]
        embed = discord.Embed(
            title="🎴 UNO — GAME TABLE",
            description=(
                "**Rules:** Match the color or number/action. Wild cards change the color. "
                "Draw 2 and Wild Draw 4 make the next player draw and lose their turn. "
                "No stacking. First player to empty their hand wins.\n\n"
                f"**Top card:** {self.top.emoji}  **Active color:** "
                f"{COLOR_NAMES.get(self.active_color, '—')}\n"
                f"**Deck:** {len(self.deck)} cards  •  **Direction:** "
                f"{'Clockwise ➡️' if self.direction == 1 else 'Counter-clockwise ⬅️'}\n"
                f"**Turn timer:** `{self.seconds}` seconds"
            ),
            color=discord.Color.blurple(),
        )
        lines = []
        for i, player in enumerate(self.players):
            arrow = "➡️ " if i == self.current else ""
            count = len(self.hands.get(player.id, []))
            uno = f" {UNO_EMOJI}" if count == 1 else ""
            lines.append(f"{arrow}**{player.display_name}** — {count} cards{uno}")
        embed.add_field(name="Players", value="\n".join(lines), inline=False)
        if self.history:
            embed.add_field(name="Recent moves", value="\n".join(self.history[-7:]), inline=False)
        if self.finished:
            embed.set_footer(text="Game finished")
        else:
            embed.set_footer(text=f"It's {current_player.display_name}'s turn")
        return embed

    async def add_history(self, text):
        self.history.append(text)
        self.history = self.history[-12:]

    async def play_card(self, player_id, card_index, chosen_color=None, automatic=False):
        async with self.lock:
            if self.finished or self.players[self.current].id != player_id:
                return False, "It is not your turn."
            hand = self.hands[player_id]
            if not 0 <= card_index < len(hand):
                return False, "That card is no longer in your hand."
            card = hand[card_index]
            if not self.legal(card):
                return False, "That card cannot be played now."
            hand.pop(card_index)
            old_top = self.top
            self.discard.append(card)
            if card.color is None:
                self.active_color = chosen_color or random.choice(COLORS)
            else:
                self.active_color = card.color
            await self.add_history(
                f"{self.players[self.current].display_name}: {card.emoji} **{card.label}**"
                + (f" → **{COLOR_NAMES[self.active_color]}**" if card.color is None else "")
            )
            if not hand:
                self.finished = True
                await self.add_history(f"🏆 **{self.players[self.current].display_name} wins!**")
                self.seconds = 0
                await self.refresh()
                return True, "You won!"
            steps = 1
            if card.value == "Reverse":
                self.direction *= -1
                if len(self.players) == 2:
                    steps = 2
            elif card.value == "Skip":
                steps = 2
            elif card.value == "Draw 2":
                target = self.players[self.next_index(1)]
                self.hands[target.id].extend([self.draw_from_deck(), self.draw_from_deck()])
                await self.add_history(f"{target.display_name} draws 2 and is skipped.")
                steps = 2
            elif card.value == "Wild Draw 4":
                target = self.players[self.next_index(1)]
                self.hands[target.id].extend([self.draw_from_deck() for _ in range(4)])
                await self.add_history(f"{target.display_name} draws 4 and is skipped.")
                steps = 2
            self.advance(steps)
            await self.refresh()
            return True, "Card played."

    async def draw_turn(self, player_id, automatic=False):
        async with self.lock:
            if self.finished or self.players[self.current].id != player_id:
                return False, "It is not your turn."
            card = self.draw_from_deck()
            hand = self.hands[player_id]
            hand.append(card)
            await self.add_history(
                f"{self.players[self.current].display_name} draws {BACK_EMOJI}."
            )
            # A drawn playable card may be played immediately, as in standard UNO.
            if self.legal(card) and not automatic:
                self.seconds = 20
                await self.refresh()
                return True, "You drew a playable card. You may play it from your hand."
            self.advance(1)
            await self.refresh()
            return True, "Card drawn; turn passed."

    async def timer_loop(self):
        try:
            while not self.finished:
                await asyncio.sleep(1)
                async with self.lock:
                    if self.finished:
                        break
                    self.seconds -= 1
                    if self.seconds <= 0:
                        player_id = self.players[self.current].id
                        legal_cards = [
                            i for i, card in enumerate(self.hands[player_id])
                            if self.legal(card)
                        ]
                        if legal_cards:
                            index = random.choice(legal_cards)
                            card = self.hands[player_id][index]
                            chosen = random.choice(COLORS) if card.color is None else None
                            # Release lock before play_card acquires it.
                            auto_action = ("play", index, chosen)
                        else:
                            auto_action = ("draw", None, None)
                    else:
                        auto_action = None
                    if auto_action is None:
                        await self.refresh()
                if auto_action:
                    player_id = self.players[self.current].id
                    if auto_action[0] == "play":
                        await self.play_card(player_id, auto_action[1], auto_action[2], True)
                    else:
                        await self.draw_turn(player_id, True)
        except asyncio.CancelledError:
            pass
        except Exception:
            # Keep unexpected timer errors from taking down the bot.
            pass


class ReadyButton(discord.ui.Button):
    def __init__(self, game, lobby):
        super().__init__(label="Ready", style=discord.ButtonStyle.success, emoji="✅")
        self.game = game
        self.lobby = lobby

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id not in [p.id for p in self.game.players]:
            return await interaction.response.send_message("You are not invited to this game.", ephemeral=True)
        self.lobby.ready.add(interaction.user.id)
        if len(self.lobby.ready) == len(self.game.players):
            await interaction.response.edit_message(
                content="✅ Everyone is ready! The game is starting…", embed=None, view=None
            )
            await self.lobby.begin()
        else:
            await interaction.response.edit_message(
                content=self.lobby.text(), embed=None, view=self.lobby
            )


class CancelLobbyButton(discord.ui.Button):
    def __init__(self, lobby):
        super().__init__(label="Cancel", style=discord.ButtonStyle.danger, emoji="✖️")
        self.lobby = lobby

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.lobby.host_id:
            return await interaction.response.send_message("Only the host can cancel this lobby.", ephemeral=True)
        self.lobby.cancelled = True
        await interaction.response.edit_message(content="UNO lobby cancelled.", embed=None, view=None)


class LobbyView(discord.ui.View):
    def __init__(self, game, host_id):
        super().__init__(timeout=300)
        self.game = game
        self.host_id = host_id
        self.ready = set()
        self.cancelled = False
        self.message = None
        self.add_item(ReadyButton(game, self))
        self.add_item(CancelLobbyButton(self))

    def text(self):
        names = "\n".join(
            f"{'✅' if p.id in self.ready else '⌛'} {p.mention}"
            for p in self.game.players
        )
        return (
            "🎴 **UNO — READY CHECK**\n"
            "**Rules:** Match color/number/action; Wild changes color; first to empty their hand wins. "
            "Turn timer: 20 seconds.\n\n"
            f"**Ready: {len(self.ready)}/{len(self.game.players)}**\n{names}\n\n"
            "Every player must press **Ready**. The game starts automatically."
        )

    async def begin(self):
        if self.cancelled:
            return
        self.game.start()
        self.game.view = BoardView(self.game)
        try:
            # Reuse the lobby message as the game board; do not create a second public message.
            if self.message is None:
                self.message = await self.game.channel.send(embed=self.game.make_embed(), view=self.game.view)
            else:
                await self.message.edit(content=None, embed=self.game.make_embed(), view=self.game.view)
            self.game.message = self.message
            self.game.task = asyncio.create_task(self.game.timer_loop())
        except (discord.Forbidden, discord.HTTPException):
            self.cancelled = True


class ChooseCardButton(discord.ui.Button):
    def __init__(self, game):
        super().__init__(label="Choose a card", style=discord.ButtonStyle.primary, emoji="🃏")
        self.game = game

    async def callback(self, interaction: discord.Interaction):
        if self.game.finished:
            return await interaction.response.send_message("This game has finished.", ephemeral=True)
        if interaction.user.id != self.game.players[self.game.current].id:
            return await interaction.response.send_message("It is not your turn.", ephemeral=True)
        view = HandView(self.game, interaction.user.id)
        await interaction.response.send_message(
            "Your hand — playable cards are enabled:", view=view, ephemeral=True
        )


class DrawButton(discord.ui.Button):
    def __init__(self, game):
        super().__init__(label="Draw card", style=discord.ButtonStyle.secondary, emoji="📥")
        self.game = game

    async def callback(self, interaction: discord.Interaction):
        if self.game.finished or interaction.user.id != self.game.players[self.game.current].id:
            return await interaction.response.send_message("It is not your turn.", ephemeral=True)
        ok, msg = await self.game.draw_turn(interaction.user.id)
        await interaction.response.send_message(msg, ephemeral=True)


class BoardView(discord.ui.View):
    def __init__(self, game):
        super().__init__(timeout=None)
        self.game = game
        self.add_item(ChooseCardButton(game))
        self.add_item(DrawButton(game))


class WildColorSelect(discord.ui.Select):
    def __init__(self, game, user_id, card_index):
        options = [
            discord.SelectOption(label=COLOR_NAMES[c], value=c, emoji=e)
            for c, e in zip(COLORS, ("🔴", "🟢", "🔵", "🟡"))
        ]
        super().__init__(placeholder="Choose the new color…", options=options, min_values=1, max_values=1)
        self.game = game
        self.user_id = user_id
        self.card_index = card_index

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("This is not your hand.", ephemeral=True)
        ok, msg = await self.game.play_card(self.user_id, self.card_index, self.values[0])
        await interaction.response.edit_message(content=msg, view=None)


class WildColorView(discord.ui.View):
    def __init__(self, game, user_id, card_index):
        super().__init__(timeout=45)
        self.add_item(WildColorSelect(game, user_id, card_index))


class HandCardButton(discord.ui.Button):
    def __init__(self, game, user_id, card_index, card, disabled):
        super().__init__(
            style=discord.ButtonStyle.secondary,
            emoji=discord.PartialEmoji.from_str(card.emoji),
            disabled=disabled,
            row=(card_index % 20) // 5,
        )
        self.game = game
        self.user_id = user_id
        self.card_index = card_index

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("This is not your hand.", ephemeral=True)
        if self.game.finished or self.game.players[self.game.current].id != self.user_id:
            return await interaction.response.send_message("It is not your turn anymore.", ephemeral=True)
        hand = self.game.hands[self.user_id]
        if self.card_index >= len(hand):
            return await interaction.response.send_message("This hand has changed. Open it again.", ephemeral=True)
        card = hand[self.card_index]
        if not self.game.legal(card):
            return await interaction.response.send_message("That card cannot be played.", ephemeral=True)
        if card.color is None:
            return await interaction.response.send_message(
                "Choose the new color:", view=WildColorView(self.game, self.user_id, self.card_index), ephemeral=True
            )
        ok, msg = await self.game.play_card(self.user_id, self.card_index)
        await interaction.response.edit_message(content=msg, view=None)


class HandView(discord.ui.View):
    def __init__(self, game, user_id, page=0):
        super().__init__(timeout=120)
        self.game = game
        self.user_id = user_id
        self.page = page
        hand = game.hands.get(user_id, [])
        start = page * 20
        visible = hand[start:start + 20]
        for offset, card in enumerate(visible):
            index = start + offset
            self.add_item(HandCardButton(game, user_id, index, card, not game.legal(card)))
        if len(hand) > 20:
            if page > 0:
                self.add_item(HandPageButton(game, user_id, page - 1, "◀️", 4))
            if start + 20 < len(hand):
                self.add_item(HandPageButton(game, user_id, page + 1, "▶️", 4))


class HandPageButton(discord.ui.Button):
    def __init__(self, game, user_id, page, emoji, row):
        super().__init__(style=discord.ButtonStyle.secondary, emoji=emoji, row=row)
        self.game = game
        self.user_id = user_id
        self.page = page

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("This is not your hand.", ephemeral=True)
        await interaction.response.edit_message(view=HandView(self.game, self.user_id, self.page))


class Uno(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.active_games = {}

    @app_commands.command(name="uno", description="Start an UNO game with 2–4 players.")
    @app_commands.describe(
        player1="First opponent (required)",
        player2="Second opponent (optional)",
        player3="Third opponent (optional)",
    )
    async def uno(
        self,
        interaction: discord.Interaction,
        player1: discord.Member,
        player2: Optional[discord.Member] = None,
        player3: Optional[discord.Member] = None,
    ):
        players = [interaction.user, player1]
        for p in (player2, player3):
            if p is not None:
                players.append(p)
        if len({p.id for p in players}) != len(players):
            return await interaction.response.send_message("Each player must be different.", ephemeral=True)
        if any(p.bot for p in players):
            return await interaction.response.send_message("Bots cannot join an UNO game.", ephemeral=True)
        if interaction.guild is None:
            return await interaction.response.send_message("UNO can only be started in a server.", ephemeral=True)
        if any(p.id in self.active_games for p in players):
            return await interaction.response.send_message("One of these players is already in an UNO game.", ephemeral=True)

        game = UnoGame(players=players, channel=interaction.channel)
        lobby = LobbyView(game, interaction.user.id)
        for p in players:
            self.active_games[p.id] = game
        await interaction.response.send_message(lobby.text(), view=lobby)
        lobby.message = await interaction.original_response()

        async def cleanup():
            while not game.finished and not lobby.cancelled:
                await asyncio.sleep(2)
            for p in players:
                if self.active_games.get(p.id) is game:
                    self.active_games.pop(p.id, None)

        asyncio.create_task(cleanup())


async def setup(bot):
    await bot.add_cog(Uno(bot))
