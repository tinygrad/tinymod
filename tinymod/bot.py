import logging
from collections.abc import Iterable
from pathlib import Path

import discord


PLUGIN_DIRECTORY = Path(__file__).parent / "plugins"


def discover_extensions() -> tuple[str, ...]:
  return tuple(
    f"tinymod.plugins.{path.stem}"
    for path in sorted(PLUGIN_DIRECTORY.glob("*.py"))
    if not path.name.startswith("_")
  )


class TinyMod(discord.Bot):
  def __init__(
    self,
    *,
    guild_id: int = 1068976834382925865,
    admin_role_id: int = 1068980562477465670,
    extensions: Iterable[str] | None = None,
  ):
    intents = discord.Intents.default()
    intents.members = True
    intents.message_content = True

    super().__init__(
      activity=discord.Activity(type=discord.ActivityType.watching, name="you..."),
      debug_guilds=[guild_id],
      intents=intents,
    )
    self.guild_id = guild_id
    self.admin_role_id = admin_role_id
    self.extensions_to_load = tuple(discover_extensions() if extensions is None else extensions)
    self._setup_complete = False

  async def setup_hook(self):
    if self._setup_complete:
      return
    for extension in self.extensions_to_load:
      self.load_extension(extension)
      logging.info("Loaded plugin: %s", extension)

    # Pycord 2.x has no async cog_load hook. Await plugin initialization in a
    # defined order instead of spawning untracked tasks during module import.
    for cog in self.cogs.values():
      setup = getattr(cog, "async_setup", None)
      if setup is not None:
        await setup()
    self._setup_complete = True

  async def start(self, token: str, *, reconnect: bool = True):
    # Unlike discord.py, Pycord 2.8 does not invoke setup_hook during login.
    # Load extensions explicitly before opening the gateway connection.
    await self.setup_hook()
    await super().start(token, reconnect=reconnect)

  async def close(self):
    for cog in self.cogs.values():
      teardown = getattr(cog, "async_teardown", None)
      if teardown is not None:
        await teardown()
    await super().close()

  async def on_ready(self):
    logging.info("%s logged in.", self.user)

  async def on_application_command_error(self, ctx: discord.ApplicationContext, error: discord.DiscordException):
    logging.error(
      "Unhandled error in application command %s",
      ctx.command,
      exc_info=(type(error), error, error.__traceback__),
    )
    try:
      await ctx.respond("Something broke! Ping <@359455849812328449>", ephemeral=True)
    except discord.HTTPException:
      logging.exception("Failed to report application command error")

  async def on_view_error(self, error: Exception, item: discord.ui.Item, interaction: discord.Interaction):
    logging.error(
      "Unhandled error in component %s",
      getattr(item, "custom_id", None),
      exc_info=(type(error), error, error.__traceback__),
    )
    message = "Something broke! Ping <@359455849812328449>"
    try:
      if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
      else:
        await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
      logging.exception("Failed to report component error")
