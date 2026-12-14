import logging
import random
import time

import discord
from discord.ext import commands


NUMBER_OF_CLICKS = 3
VERIFICATION_TIMEOUT = 60
ROLE_ID = 1068999934516408380

VERIFY_EMOJI = discord.PartialEmoji(name="verify", id=1127803062455648316, animated=True)
NEXT_EMOJI = discord.PartialEmoji(name="next", id=1128034829020180541, animated=True)
DENY_EMOJI = discord.PartialEmoji(name="deny", id=1128032112486912190, animated=True)

BUTTONS = ["red", "green", "blue"]
BUTTON_EMOJI = {"red": "🔴", "green": "🟢", "blue": "🔵"}
BUTTON_STYLES = {
  "red": discord.ButtonStyle.danger,
  "green": discord.ButtonStyle.success,
  "blue": discord.ButtonStyle.primary,
}

logger = logging.getLogger(__name__)


def has_role(member: discord.Member, role_id: int) -> bool:
  return any(role.id == role_id for role in getattr(member, "roles", ()))


def build_verification_embed(expected: list[str]) -> discord.Embed:
  embed = discord.Embed(title="Please click on the buttons in the following order")
  for color in expected:
    embed.add_field(name=f"{BUTTON_EMOJI[color]} {color.capitalize()}", value="\u200b", inline=True)
  return embed


class StartView(discord.ui.View):
  def __init__(self, bot: commands.Bot):
    super().__init__(timeout=None)
    self.bot = bot

  @discord.ui.button(
    label="Start Verification",
    emoji=VERIFY_EMOJI,
    custom_id="verification.start",
    style=discord.ButtonStyle.primary,
  )
  async def start(self, button: discord.ui.Button, interaction: discord.Interaction):
    await interaction.response.defer()
    # Ephemeral sends get a 15-minute timeout from Pycord. Do not mutate the
    # globally registered persistent fallback by sending that same instance.
    next_view = NextView(self.bot)
    await interaction.followup.send(
      "Ensure that you have read and understood everything in <#1068979651336216706>. Then press to continue...",
      view=next_view,
      ephemeral=True,
    )


class NextView(discord.ui.View):
  def __init__(self, bot: commands.Bot):
    super().__init__(timeout=None)
    self.bot = bot

  @discord.ui.button(
    label="Next",
    emoji=NEXT_EMOJI,
    custom_id="verification.next",
    style=discord.ButtonStyle.secondary,
  )
  async def next_btn(self, button: discord.ui.Button, interaction: discord.Interaction):
    member = interaction.user
    if not has_role(member, self.bot.admin_role_id) and has_role(member, ROLE_ID):
      await interaction.response.send_message("You are already verified!", ephemeral=True)
      return

    expected = random.choices(BUTTONS, k=NUMBER_OF_CLICKS)
    logger.info(
      "Serving verification request from %s (%s) with buttons %s",
      member,
      member.id,
      expected,
    )

    verify_view = VerifyView(self.bot, member, expected, interaction)
    await interaction.response.send_message(embed=verify_view.embed, view=verify_view, ephemeral=True)


class VerifyView(discord.ui.View):
  def __init__(
    self,
    bot: commands.Bot,
    member: discord.Member,
    expected: list[str],
    interaction: discord.Interaction,
  ):
    super().__init__(timeout=VERIFICATION_TIMEOUT)
    self.bot = bot
    self.member = member
    self.expected = expected
    self.interaction = interaction
    self.embed = build_verification_embed(expected)
    self.clicked = 0
    self.failed = False
    self.deadline = time.monotonic() + VERIFICATION_TIMEOUT

    for color in BUTTONS:
      self.add_item(self._make_button(color))

  async def _scheduled_task(self, item: discord.ui.Item, interaction: discord.Interaction):
    # Pycord normally refreshes a view's timeout after every interaction. The
    # verification limit applies to the whole challenge, so do not refresh it.
    try:
      allow = await self.interaction_check(interaction)
      if not allow:
        return await self.on_check_failure(interaction)
      await item.callback(interaction)
    except Exception as error:
      return await self.on_error(error, item, interaction)

  async def interaction_check(self, interaction: discord.Interaction) -> bool:
    if interaction.user.id == self.member.id:
      return True
    await interaction.response.send_message("This verification is not for you.", ephemeral=True)
    return False

  def _make_button(self, color: str) -> discord.ui.Button:
    async def callback(interaction: discord.Interaction):
      await self._handle_click(interaction, color)

    button = discord.ui.Button(
      label=color.capitalize(),
      emoji=BUTTON_EMOJI[color],
      custom_id=f"verification.{color}",
      style=BUTTON_STYLES[color],
    )
    button.callback = callback
    return button

  def _set_outcome(self, title: str, emoji: discord.PartialEmoji) -> None:
    self.embed.title = title
    self.embed.description = str(emoji)
    self.embed.clear_fields()

  async def _handle_click(self, interaction: discord.Interaction, color: str) -> None:
    if self.failed or self.clicked >= NUMBER_OF_CLICKS:
      await interaction.response.send_message("This verification has ended. Please restart verification.", ephemeral=True)
      return
    if time.monotonic() >= self.deadline:
      await self._expire(interaction)
      return

    if color != self.expected[self.clicked]:
      self.failed = True
      self.stop()
      self._set_outcome("Incorrect button clicked! Please restart verification.", DENY_EMOJI)
      await interaction.response.edit_message(embed=self.embed, view=None)
      logger.info("Verification failed for %s (%s)", self.member, self.member.id)
      return

    index = self.clicked
    self.clicked += 1
    self.embed.set_field_at(
      index,
      name=f"~~⚫ {color.capitalize()}~~",
      value="\u200b",
      inline=True,
    )

    if self.clicked < NUMBER_OF_CLICKS:
      await interaction.response.edit_message(embed=self.embed, view=self)
      return

    self.stop()
    self._set_outcome("Verification successful!", VERIFY_EMOJI)
    await interaction.response.edit_message(embed=self.embed, view=None)
    await self.member.add_roles(discord.Object(id=ROLE_ID))
    logger.info("Verification successful for %s (%s)", self.member, self.member.id)

  async def _expire(self, interaction: discord.Interaction | None = None) -> None:
    if self.failed or self.clicked >= NUMBER_OF_CLICKS:
      if interaction is not None:
        await interaction.response.send_message("This verification has ended. Please restart verification.", ephemeral=True)
      return
    self.failed = True
    self.stop()
    self._set_outcome("Verification timed out! Please restart verification.", DENY_EMOJI)
    if interaction is not None:
      # Acknowledge the component interaction that raced the deadline.
      await interaction.response.edit_message(embed=self.embed, view=None)
    else:
      await self.interaction.edit_original_response(embed=self.embed, view=None)
    logger.info("Verification timed out for %s (%s)", self.member, self.member.id)

  async def on_timeout(self) -> None:
    await self._expire()


class Verification(commands.Cog):
  def __init__(self, bot: commands.Bot):
    self.bot = bot
    self.init_verify.guild_ids = [bot.guild_id]
    self.unverified.guild_ids = [bot.guild_id]

    self.next_view = NextView(bot)
    self.start_view = StartView(bot)
    bot.add_view(self.start_view)
    bot.add_view(self.next_view)

  @commands.slash_command(name="init_verify", description="Creates the verification button.")
  async def init_verify(self, ctx: discord.ApplicationContext):
    if not has_role(ctx.user, self.bot.admin_role_id):
      return
    await ctx.respond(
      "Click the button below to start the verification process.",
      view=self.start_view,
    )

  @commands.slash_command(
    name="unverified",
    description="Purges unverified users if they have been unverified for a whole day.",
  )
  async def unverified(self, ctx: discord.ApplicationContext):
    if not has_role(ctx.user, self.bot.admin_role_id):
      return

    await ctx.respond("estimating...", ephemeral=True)
    estimate = await ctx.guild.estimate_pruned_members(days=1)
    await ctx.edit(content=f"Estimating that {estimate} unverified users will be purged")

    await ctx.guild.prune_members(
      days=1,
      reason="Unverified user purge",
      compute_prune_count=False,
    )
    await ctx.edit(content=f"Purged an estimated {estimate} unverified users")


def setup(bot: commands.Bot):
  bot.add_cog(Verification(bot))
