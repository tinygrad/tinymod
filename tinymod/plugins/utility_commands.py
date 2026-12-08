import logging

import discord
from discord.ext import commands

from tinymod.bot import TinyMod


class UtilityCommands(commands.Cog):
  def __init__(self, bot: TinyMod):
    self.bot = bot

  @commands.slash_command(description="Moves everyone in your voice channel to another voice channel.")
  async def vcjump(
    self,
    ctx: discord.ApplicationContext,
    channel: discord.Option(discord.VoiceChannel, "Voice channel to jump to"),
  ):
    if ctx.user.get_role(self.bot.admin_role_id) is None:
      await ctx.respond("You must be an admin to use this command.", ephemeral=True)
      return

    voice_state = ctx.user.voice
    if voice_state is None or voice_state.channel is None:
      await ctx.respond("You must be in a voice channel to use this command.", ephemeral=True)
      return

    source_channel = voice_state.channel
    for _ in range(3):
      for member in list(source_channel.members):
        try:
          await member.move_to(channel, reason=f"Voice channel jump requested by {ctx.user}")
        except discord.HTTPException:
          logging.debug("Unable to move %s to %s", member, channel, exc_info=True)

    await ctx.respond(f"Moved all users in {source_channel.mention} to {channel.mention}.")


def setup(bot: TinyMod):
  bot.add_cog(UtilityCommands(bot))
