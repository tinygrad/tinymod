import discord
from discord.ext import commands

from tinymod.bot import TinyMod


class ModerationMenu(commands.Cog):
  def __init__(self, bot: TinyMod):
    self.bot = bot

  @commands.user_command(name="softkick")
  async def softkick(self, ctx: discord.ApplicationContext, user: discord.Member):
    """Ban then unban a user, deleting their recent messages."""
    if ctx.user.get_role(self.bot.admin_role_id) is None:
      await ctx.respond("You must be an admin to use this command.", ephemeral=True)
      return
    await ctx.defer(ephemeral=True)
    await user.ban(delete_message_seconds=604800, reason="Softkick")
    await user.unban(reason="Softkick")
    await ctx.edit(content=f"{user.mention} has been softkicked.")


def setup(bot: TinyMod):
  bot.add_cog(ModerationMenu(bot))
