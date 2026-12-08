import pathlib

import discord
from discord.ext import commands

from tinymod.bot import TinyMod


TAGS_DIRECTORY = pathlib.Path(__file__).parent.parent.parent / "assets" / "ro_tags"
TAGS = {file.stem: file.read_text(encoding="utf-8") for file in sorted(TAGS_DIRECTORY.iterdir()) if file.is_file()}
TAG_NAMES = tuple(TAGS)


async def tags_autocomplete(ctx: discord.AutocompleteContext):
  value = (ctx.value or "").casefold()
  return [tag for tag in TAG_NAMES if tag.startswith(value)][:25]


class RoTags(commands.Cog):
  @commands.slash_command(description="Sends a short snippet of information.")
  async def tags(
    self,
    ctx: discord.ApplicationContext,
    tag: discord.Option(str, "Tag to send", autocomplete=tags_autocomplete),
  ):
    if tag not in TAGS:
      await ctx.respond(f"Tag `{tag}` not found.", ephemeral=True)
      return
    await ctx.respond(TAGS[tag])


def setup(bot: TinyMod):
  bot.add_cog(RoTags())
