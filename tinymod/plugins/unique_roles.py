import discord
from discord.ext import commands

from tinymod.bot import TinyMod


BLUE_ROLE_ID = 1126608788674322472
PURPLE_ROLE_ID = 1068980606672850944


class UniqueRoles(commands.Cog):
  def __init__(self, bot: TinyMod):
    self.bot = bot

  @commands.Cog.listener()
  async def on_member_update(self, before: discord.Member, after: discord.Member):
    if after.guild.id != self.bot.guild_id:
      return
    before_ids = {role.id for role in before.roles}
    after_ids = {role.id for role in after.roles}
    if not {PURPLE_ROLE_ID, BLUE_ROLE_ID}.issubset(after_ids):
      return
    if {PURPLE_ROLE_ID, BLUE_ROLE_ID}.issubset(before_ids):
      return

    # The newly added color wins. Prefer purple if both were added together.
    remove_id = PURPLE_ROLE_ID if PURPLE_ROLE_ID in before_ids else BLUE_ROLE_ID
    role = after.guild.get_role(remove_id)
    if role is not None:
      await after.remove_roles(role, reason="Purple and blue roles are mutually exclusive")


def setup(bot: TinyMod):
  bot.add_cog(UniqueRoles(bot))
