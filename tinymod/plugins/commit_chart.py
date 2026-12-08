import asyncio
import contextlib
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import discord
from discord.ext import commands

from tinymod.bot import TinyMod
from tinymod.common.repository import REPO_DIR, ensure_tinygrad_repo, run_process


WEEKLY_COMMITS_TABLE = Path(__file__).resolve().parents[2] / "tools" / "weekly_commits_table.py"
CHANNEL_ID = int(os.getenv("CC_CHANNEL_ID", "1215699423527698483"))
# Sunday 08:00 UTC is Saturday midnight during Pacific standard time.
POST_WEEKDAY = 6
POST_HOUR = 8
POLL_INTERVAL_SECONDS = 60


async def get_commit_table():
  await ensure_tinygrad_repo()
  logging.info("Generating commit table...")
  return await run_process(sys.executable, str(WEEKLY_COMMITS_TABLE), cwd=REPO_DIR)


def is_scheduled_time(now: datetime) -> bool:
  return now.weekday() == POST_WEEKDAY and now.hour == POST_HOUR


class CommitChart(commands.Cog):
  def __init__(self, bot: TinyMod):
    self.bot = bot
    self.last_post_date = None
    self.loop_task: asyncio.Task | None = None

  async def async_setup(self):
    if self.loop_task is None:
      self.loop_task = asyncio.create_task(self.run_schedule(), name="weekly-commit-table")

  async def async_teardown(self):
    if self.loop_task is not None:
      self.loop_task.cancel()
      with contextlib.suppress(asyncio.CancelledError):
        await self.loop_task
      self.loop_task = None

  def cog_unload(self):
    if self.loop_task is not None:
      self.loop_task.cancel()

  async def run_schedule(self):
    await self.bot.wait_until_ready()
    while not self.bot.is_closed():
      try:
        await self.post_commit_table_on_time()
      except asyncio.CancelledError:
        raise
      except Exception:
        logging.exception("Failed to post weekly commit table")
      await asyncio.sleep(POLL_INTERVAL_SECONDS)

  async def post_commit_table_on_time(self, now: datetime | None = None):
    now = now or datetime.now(timezone.utc)
    if not is_scheduled_time(now) or self.last_post_date == now.date():
      return False

    logging.info("Posting weekly commit table...")
    content = await get_commit_table()
    channel = self.bot.get_channel(CHANNEL_ID)
    if channel is None:
      channel = await self.bot.fetch_channel(CHANNEL_ID)
    await channel.send(content=content)
    self.last_post_date = now.date()
    return True

  @commands.slash_command(description="Generates the weekly commits table.")
  async def commit_table(self, ctx: discord.ApplicationContext):
    if ctx.user.get_role(self.bot.admin_role_id) is None:
      await ctx.respond("You must be an admin to use this command.", ephemeral=True)
      return
    await ctx.respond("generating commit table...")
    content = await get_commit_table()
    await ctx.edit(content=content)


def setup(bot: TinyMod):
  bot.add_cog(CommitChart(bot))
