import asyncio
import json
import logging
import os
import sys
import time
from subprocess import STDOUT

import discord
from discord.ext import commands

from tinymod.bot import TinyMod


INFRA_DIR = os.environ.get("INFRA_DIR", "")
TINYBOX_ACCESS_CHANNEL_ID = int(os.getenv("TINYBOX_ACCESS_CHANNEL_ID", "1212791472731201666"))
EMPLOYEE_ROLE_ID = int(os.getenv("EMPLOYEE_ROLE_ID", "1069237221384802374"))
SCRIPT = os.path.join(INFRA_DIR, "extra", "reboot_control.py") if INFRA_DIR else ""
BOX_LIST_TTL = 300


async def run_script(*args: str):
  process = await asyncio.create_subprocess_exec(
    sys.executable,
    SCRIPT,
    *args,
    stdout=asyncio.subprocess.PIPE,
    stderr=asyncio.subprocess.PIPE,
  )
  stdout, stderr = await process.communicate()
  return process.returncode, stdout.decode(errors="replace"), stderr.decode(errors="replace")


def format_reboot_output(header: str, lines: list[str], limit: int = 1800) -> str:
  output = "\n".join(lines)
  if len(output) > limit:
    output = "...\n" + output[-(limit - 4):]
  return f"{header}\n```\n{output}\n```"


async def hostname_autocomplete(ctx: discord.AutocompleteContext):
  if not isinstance(ctx.cog, InfraReboot) or not INFRA_DIR:
    return []
  boxes, _ = await ctx.cog.get_box_list()
  if boxes is None:
    return []
  hostnames = [box["hostname"] for box in boxes]
  if ctx.interaction.user.get_role(EMPLOYEE_ROLE_ID) is None:
    hostnames = [hostname for hostname in hostnames if not hostname.startswith("ci-")]
  value = (ctx.value or "").lower()
  return [hostname for hostname in hostnames if value in hostname.lower()][:25]


class InfraReboot(commands.Cog):
  def __init__(self, bot: TinyMod):
    self.bot = bot
    self.box_list_cache = None
    self.box_list_cache_time = 0.0

  async def get_box_list(self):
    if self.box_list_cache is not None and time.monotonic() - self.box_list_cache_time < BOX_LIST_TTL:
      return self.box_list_cache, None
    returncode, stdout, stderr = await run_script("--list", "--json")
    if returncode != 0:
      return None, stderr
    boxes = json.loads(stdout)
    self.box_list_cache = boxes
    self.box_list_cache_time = time.monotonic()
    return boxes, None

  @commands.slash_command(description="Reboot a tinybox via BMC reset.")
  async def infra_reboot(
    self,
    ctx: discord.ApplicationContext,
    hostname: discord.Option(str, "Hostname of the tinybox to reboot", autocomplete=hostname_autocomplete),
  ):
    if ctx.channel_id != TINYBOX_ACCESS_CHANNEL_ID:
      await ctx.respond("This command is only available in the tinybox access channel.", ephemeral=True)
      return
    if not INFRA_DIR:
      await ctx.respond("Infra control is not configured.", ephemeral=True)
      return
    if hostname.startswith("ci-") and ctx.user.get_role(EMPLOYEE_ROLE_ID) is None:
      await ctx.respond("Only employees can reboot CI boxes.", ephemeral=True)
      return

    await ctx.respond(f"Rebooting `{hostname}`...")
    process = await asyncio.create_subprocess_exec(
      sys.executable,
      "-u",
      SCRIPT,
      "--reboot",
      hostname,
      stdin=asyncio.subprocess.DEVNULL,
      stdout=asyncio.subprocess.PIPE,
      stderr=STDOUT,
    )
    if process.stdout is None:
      raise RuntimeError("Failed to capture reboot output")

    lines = []
    last_edit = 0.0
    while line := await process.stdout.readline():
      lines.append(line.decode(errors="replace").rstrip())
      if time.monotonic() - last_edit >= 0.25:
        await ctx.edit(content=format_reboot_output(f"Rebooting `{hostname}`...", lines))
        last_edit = time.monotonic()
    returncode = await process.wait()
    output = "\n".join(lines)
    if returncode != 0:
      logging.error("reboot_control.py --reboot %s failed with rc=%s: %s", hostname, returncode, output)
      await ctx.edit(content=format_reboot_output(f"Reboot failed (exit code {returncode}):", lines))
    else:
      await ctx.edit(content=format_reboot_output(f"Reboot complete for `{hostname}`.", lines))

  @commands.slash_command(description="List available tinyboxes.")
  async def infra_list(self, ctx: discord.ApplicationContext):
    if ctx.channel_id != TINYBOX_ACCESS_CHANNEL_ID:
      await ctx.respond("This command is only available in the tinybox access channel.", ephemeral=True)
      return
    if not INFRA_DIR:
      await ctx.respond("Infra control is not configured.", ephemeral=True)
      return

    await ctx.defer(ephemeral=True)
    boxes, error = await self.get_box_list()
    if boxes is None:
      await ctx.edit(content=f"Failed to fetch box list:\n```\n{error}\n```")
      return

    is_employee = ctx.user.get_role(EMPLOYEE_ROLE_ID) is not None
    by_method = {}
    for box in boxes:
      if not is_employee and box["hostname"].startswith("ci-"):
        continue
      by_method.setdefault(box["method"], []).append(box["hostname"])

    embed = discord.Embed(title="Available Tinyboxes", color=0x2ECC71)
    for method, hostnames in by_method.items():
      embed.add_field(name=method, value="\n".join(f"`{hostname}`" for hostname in hostnames), inline=True)
    await ctx.edit(embed=embed)


def setup(bot: TinyMod):
  bot.add_cog(InfraReboot(bot))
