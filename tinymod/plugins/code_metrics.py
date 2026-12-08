import asyncio
import importlib.util
import logging
import os
import re
import sys

import discord
import prettytable
from discord.ext import commands
from prettytable import MARKDOWN

from tinymod.bot import TinyMod
from tinymod.common.repository import REPO_DIR, ensure_tinygrad_repo


LINE_COUNT_CHANNEL_ID = int(os.getenv("LINE_COUNT_CHANNEL_ID", "1068991125353939066"))
CI_CHANNEL_ID = 1068993556905218128
GITHUB_WEBHOOK_ID = 1068993579520884826
MAX_LINE_REGEX = re.compile(r"MAX_LINE_COUNT=(\d+)")
_sz = None


def load_sz():
  """Load tinygrad's line counter from its checkout rather than maintaining a fork."""
  global _sz
  if _sz is None:
    repo = str(REPO_DIR.resolve())
    if repo not in sys.path:
      sys.path.insert(0, repo)
    spec = importlib.util.spec_from_file_location("tinygrad_sz", REPO_DIR / "sz.py")
    if spec is None or spec.loader is None:
      raise RuntimeError(f"Unable to load {REPO_DIR / 'sz.py'}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _sz = module
  return _sz


def get_curr_metrics():
  return load_sz().gen_stats(str(REPO_DIR))


def get_curr_max_lines():
  workflow = REPO_DIR / ".github" / "workflows" / "test.yml"
  with workflow.open(encoding="utf-8") as file:
    for line in file:
      if match := MAX_LINE_REGEX.search(line):
        return int(match.group(1))
  return 0


def render_line_count(metrics) -> str:
  total_line_count = sum(row[1] for row in metrics)
  table = prettytable.PrettyTable()
  table.set_style(MARKDOWN)
  table.field_names = ["File", "Line Count"]

  def render():
    return f"# Total line count: {total_line_count}\n\n**Largest Files:**\n```{table.get_string()}```"

  for path, line_count, *_ in sorted(metrics, key=lambda row: row[1], reverse=True):
    table.add_row([path, line_count])
    if len(render()) > 1990:
      table.del_row(len(table.rows) - 1)
      break
  return render()


def line_count_topic(total_line_count: int, max_line_count: int) -> str:
  free_lines = max_line_count - total_line_count
  return f"Current line count: {total_line_count} <= {max_line_count} ({free_lines} free)"


class CodeMetrics(commands.Cog):
  def __init__(self, bot: TinyMod):
    self.bot = bot
    self.metrics_lock = asyncio.Lock()

  async def current_metrics(self):
    async with self.metrics_lock:
      await ensure_tinygrad_repo()
      metrics = await asyncio.to_thread(get_curr_metrics)
      max_lines = await asyncio.to_thread(get_curr_max_lines)
    return metrics, max_lines

  async def update_topic(self, total_line_count: int, max_line_count: int):
    channel = self.bot.get_channel(LINE_COUNT_CHANNEL_ID)
    if channel is None:
      channel = await self.bot.fetch_channel(LINE_COUNT_CHANNEL_ID)
    await channel.edit(topic=line_count_topic(total_line_count, max_line_count))

  @commands.slash_command(description="Displays the total line count and the largest files.")
  async def line_count(self, ctx: discord.ApplicationContext):
    await ctx.respond("calculating metrics...")
    metrics, _ = await self.current_metrics()
    await ctx.edit(content=render_line_count(metrics))

  @commands.slash_command(description="Updates the line count metrics.")
  async def update_line_count(self, ctx: discord.ApplicationContext):
    if ctx.user.get_role(self.bot.admin_role_id) is None:
      await ctx.respond("You must be an admin to use this command.", ephemeral=True)
      return
    await ctx.respond("updating metrics...", ephemeral=True)
    metrics, max_lines = await self.current_metrics()
    total_line_count = sum(row[1] for row in metrics)
    await self.update_topic(total_line_count, max_lines)
    await ctx.edit(content=f"Updated line count: {total_line_count}")

  @commands.Cog.listener()
  async def on_message(self, message: discord.Message):
    if message.channel.id != CI_CHANNEL_ID or message.author.id != GITHUB_WEBHOOK_ID:
      return
    if not message.embeds:
      return
    title = message.embeds[0].title or ""
    if "[tinygrad:master]" not in title or "new commit" not in title:
      return

    logging.info("Updating line count topic...")
    metrics, max_lines = await self.current_metrics()
    await self.update_topic(sum(row[1] for row in metrics), max_lines)
    logging.info("Updated line count topic.")


def setup(bot: TinyMod):
  bot.add_cog(CodeMetrics(bot))
