import discord
from discord.ext import commands

from tinymod.bot import TinyMod


class Questions(commands.Cog):
  @commands.slash_command(description="Recommends How To Ask Questions The Smart Way to a user.")
  async def questions(
    self,
    ctx: discord.ApplicationContext,
    user: discord.Option(discord.Member, "User to recommend the guide to"),
  ):
    await ctx.respond(
      f"Hello {user.mention}, I would recommend reading: "
      "[How To Ask Questions The Smart Way](http://www.catb.org/~esr/faqs/smart-questions.html)."
    )


def setup(bot: TinyMod):
  bot.add_cog(Questions())
